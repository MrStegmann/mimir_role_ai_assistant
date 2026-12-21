"""LangGraph deterministic Tool-First conversational workflow with dual-mode context preparation and loguru tracing."""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any, Literal

from langgraph.graph import END, START, StateGraph
from loguru import logger

from dmai_agent.concurrency.inference_gate import InferenceBusyError, InferenceGate
from dmai_agent.graph.character_flow import format_character_sheet_summary, resolve_character_turn
from dmai_agent.graph.spell_formatter import try_format_spell_response
from dmai_agent.tools.history_search_tool import HistorySearchTool, should_search_history
from dmai_agent.graph.prefilter import (
    NO_DATA_MESSAGE,
    OUT_OF_DOMAIN_MESSAGE,
    PERSISTENCE_UNAVAILABLE_SUFFIX,
    DomainPreFilter,
    _normalize,
)
from dmai_agent.graph.prompts import (
    ANTI_CONTAMINATION_SYSTEM_PROMPT,
    GREETING_SYSTEM_PROMPT,
    QUERY_REWRITER_SYSTEM_PROMPT,
    build_greeting_user_prompt,
    build_mixed_greeting_out_of_domain_response,
    build_query_rewriter_prompt,
    build_user_context_prompt,
    extract_unique_sources,
)
from dmai_agent.graph.state import AgentGraphState
from dmai_agent.llm.ollama_client import LLMClient, call_llm_generate
from dmai_agent.observability.query_log import (
    GUARDRAIL_DECISIONS,
    build_harness_event,
    build_query_record,
    evaluate_timeout_proximity,
)
from dmai_agent.persistence.schemas import ConversationTurn, compute_next_suggested_step
from dmai_agent.security.output_guard import verify_output

SYSTEM_BUSY_MESSAGE = "El sistema está ocupado, inténtalo de nuevo en unos momentos."
DEFAULT_LLM_GENERATION_TIMEOUT_SECONDS = 90.0
DEFAULT_INFERENCE_QUEUE_TIMEOUT_SECONDS = 60.0
DEFAULT_REWRITE_TIMEOUT_SECONDS = 8.0

DOCUMENT_CATALOG_QUERY_PATTERN = re.compile(
    r"\b(que|cuales|lista|listar|mostrar|muestrame|tienes|hay)\b.*\b(documentos|manuales|archivos|fuentes)\b"
)


class AgentWorkflow:
    """Deterministic Tool-First LangGraph workflow enforcing mandatory Qdrant retrieval before Ollama generation."""

    def __init__(
        self,
        retriever: Any,
        llm_client: LLMClient,
        persistence: Any | None = None,
        prefilter: DomainPreFilter | None = None,
        score_threshold: float = 0.015,
        top_k: int = 5,
        session_history_window: int = 10,
        rewriter_history_window: int = 4,
        rewrite_timeout_seconds: float | None = None,
        generation_timeout_seconds: float | None = None,
        llm_generation_timeout_seconds: float | None = None,
        context_max_chars: int | None = None,
        inference_gate: InferenceGate | None = None,
        rules_rag_subgraph: Any | None = None,
        csv_tool: Any | None = None,
    ) -> None:
        self.retriever = retriever
        self.llm_client = llm_client
        self.persistence = persistence
        self.prefilter = prefilter or DomainPreFilter()
        self.score_threshold = score_threshold
        self.top_k = top_k
        self.session_history_window = session_history_window
        self.rewriter_history_window = max(2, min(int(rewriter_history_window), 4))
        self.rewrite_timeout_seconds = rewrite_timeout_seconds
        self.generation_timeout_seconds = generation_timeout_seconds
        self.llm_generation_timeout_seconds = llm_generation_timeout_seconds
        self.context_max_chars = context_max_chars
        self.inference_gate = inference_gate or InferenceGate()
        self.rules_rag_subgraph = rules_rag_subgraph
        self.csv_tool = csv_tool
        self._graph = self._build_graph()

    def _resolve_generation_budget_seconds(self) -> float:
        """Resolve nominal LLM_GENERATION_TIMEOUT_SECONDS budget (default 90.0 s) for observability ratios."""
        if self.llm_generation_timeout_seconds is not None and self.llm_generation_timeout_seconds > 0:
            return float(self.llm_generation_timeout_seconds)
        if self.generation_timeout_seconds is not None and self.generation_timeout_seconds > 0:
            return float(self.generation_timeout_seconds)
        return DEFAULT_LLM_GENERATION_TIMEOUT_SECONDS

    def _resolve_queue_budget_seconds(self) -> float:
        """Resolve INFERENCE_QUEUE_TIMEOUT_SECONDS budget (default 60.0 s) from InferenceGate."""
        gate_timeout = getattr(self.inference_gate, "queue_timeout_seconds", None)
        if isinstance(gate_timeout, (int, float)) and gate_timeout > 0:
            return float(gate_timeout)
        return DEFAULT_INFERENCE_QUEUE_TIMEOUT_SECONDS

    @staticmethod
    def _is_document_catalog_query(query: str) -> bool:
        return bool(DOCUMENT_CATALOG_QUERY_PATTERN.search(_normalize(query)))

    def _build_graph(self) -> Any:
        builder = StateGraph(AgentGraphState)

        builder.add_node("validate_and_route", self._node_validate_and_route)
        builder.add_node("generate_greeting", self._node_generate_greeting)
        builder.add_node("fixed_out_of_domain_response", self._node_fixed_out_of_domain_response)
        builder.add_node("rewrite_query", self._node_rewrite_query)
        builder.add_node("retrieve_from_qdrant", self._node_retrieve_from_qdrant)
        builder.add_node("evaluate_threshold", self._node_evaluate_threshold)
        builder.add_node("fixed_no_data_response", self._node_fixed_no_data_response)
        builder.add_node("generate_response", self._node_generate_response)

        builder.add_edge(START, "validate_and_route")
        builder.add_conditional_edges(
            "validate_and_route",
            self._route_after_validation,
            {
                "greeting": "generate_greeting",
                "out_of_domain": "fixed_out_of_domain_response",
                "retrieve": "rewrite_query",
            },
        )
        builder.add_edge("generate_greeting", END)
        builder.add_edge("fixed_out_of_domain_response", END)
        builder.add_edge("rewrite_query", "retrieve_from_qdrant")
        builder.add_edge("retrieve_from_qdrant", "evaluate_threshold")
        builder.add_conditional_edges(
            "evaluate_threshold",
            self._route_after_threshold,
            {
                "no_data": "fixed_no_data_response",
                "generate": "generate_response",
            },
        )
        builder.add_edge("fixed_no_data_response", END)
        builder.add_edge("generate_response", END)

        return builder.compile()

    async def _node_validate_and_route(self, state: AgentGraphState) -> dict[str, Any]:
        query = state.get("query", "").strip()
        session_key = state.get("session_key", "admin:default")

        history = list(state.get("history", []))
        character_sheet = state.get("character_sheet")
        pending_reset = bool(state.get("pending_reset_confirmation", False))
        persistence_available = state.get("persistence_available", True)
        document_catalog: list[dict[str, str]] = []

        if self.persistence is not None:
            loaded_hist, loaded_sheet, loaded_pending, ok = await self.persistence.load_session_context(
                session_key,
                window=self.session_history_window,
            )
            persistence_available = ok
            if ok:
                history = loaded_hist
                character_sheet = loaded_sheet
                pending_reset = loaded_pending

        intent, mixed_greeting = self.prefilter.classify_with_flags(query)
        # If session is waiting for reset confirmation and user replies "confirmo" or "cancelar", treat as character_creation
        if pending_reset and intent == "rules_query":
            intent = "character_creation"

        if (
            intent == "rules_query"
            and self.persistence is not None
            and persistence_available
            and self._is_document_catalog_query(query)
            and hasattr(self.persistence, "list_document_metadata")
        ):
            catalog, catalog_ok = await self.persistence.list_document_metadata()
            if catalog_ok:
                document_catalog = catalog

        return {
            "query": query,
            "intent": intent,
            "mixed_greeting": mixed_greeting,
            "history": history,
            "character_sheet": character_sheet,
            "document_catalog": document_catalog,
            "pending_reset_confirmation": pending_reset,
            "persistence_available": persistence_available,
            "retrieved_docs": [],
            "valid_docs": [],
            "evaluated_scores": [],
            "max_score": None,
            "sources": [],
            "allow_llm": False,
            "system_prompt": None,
            "user_prompt": None,
            "llm_invoked": False,
        }

    @staticmethod
    def _route_after_validation(
        state: AgentGraphState,
    ) -> Literal["greeting", "out_of_domain", "retrieve"]:
        intent = state.get("intent", "rules_query")
        if intent == "greeting":
            return "greeting"
        if intent == "out_of_domain":
            return "out_of_domain"
        return "retrieve"

    async def _node_generate_greeting(self, state: AgentGraphState) -> dict[str, Any]:
        """Delegate pure greetings to Ollama naturally without Qdrant retrieval."""
        query = state.get("query", "")
        history = list(state.get("history", []))
        user_prompt = build_greeting_user_prompt(query=query, history=history)

        queue_start = time.perf_counter()
        gen_start: float | None = None
        generation_ms: float | None = None
        try:
            async with self.inference_gate.slot():
                queue_wait_ms = round((time.perf_counter() - queue_start) * 1000.0, 2)
                gen_start = time.perf_counter()
                raw_llm_output = await asyncio.wait_for(
                    call_llm_generate(
                        self.llm_client,
                        GREETING_SYSTEM_PROMPT,
                        user_prompt,
                        think=False,
                        options={"num_predict": 256, "repeat_penalty": 1.1},
                    ),
                    timeout=self.generation_timeout_seconds,
                )
                generation_ms = round((time.perf_counter() - gen_start) * 1000.0, 2)
        except InferenceBusyError:
            queue_wait_ms = round((time.perf_counter() - queue_start) * 1000.0, 2)
            return {
                "decision": "system_busy",
                "response": SYSTEM_BUSY_MESSAGE,
                "allow_llm": False,
                "llm_invoked": False,
                "sources": [],
                "max_score": None,
                "queue_wait_ms": queue_wait_ms,
                "generation_ms": None,
            }
        except asyncio.TimeoutError:
            if gen_start is not None:
                generation_ms = round((time.perf_counter() - gen_start) * 1000.0, 2)
            return {
                "decision": "llm_timeout_fallback",
                "response": "¡Hola! Soy tu asistente de rol. ¿En qué regla del manual o ficha de personaje te puedo ayudar hoy?",
                "allow_llm": True,
                "system_prompt": GREETING_SYSTEM_PROMPT,
                "user_prompt": user_prompt,
                "llm_invoked": True,
                "sources": [],
                "max_score": None,
                "queue_wait_ms": queue_wait_ms,
                "generation_ms": generation_ms,
            }

        return {
            "decision": "greeting_llm",
            "response": raw_llm_output.strip(),
            "allow_llm": True,
            "system_prompt": GREETING_SYSTEM_PROMPT,
            "user_prompt": user_prompt,
            "llm_invoked": True,
            "sources": [],
            "max_score": None,
            "queue_wait_ms": queue_wait_ms,
            "generation_ms": generation_ms,
        }

    async def _node_fixed_out_of_domain_response(self, state: AgentGraphState) -> dict[str, Any]:
        mixed_greeting = bool(state.get("mixed_greeting", False))
        response_text = (
            build_mixed_greeting_out_of_domain_response()
            if mixed_greeting
            else OUT_OF_DOMAIN_MESSAGE
        )
        return {
            "decision": "out_of_domain_cutoff",
            "response": response_text,
            "allow_llm": False,
            "llm_invoked": False,
            "sources": [],
            "max_score": None,
        }

    def _resolve_rewrite_timeout_seconds(self) -> float:
        """Resolve tight timeout budget for the pre-retrieval standalone query rewriter."""
        if self.rewrite_timeout_seconds is not None and self.rewrite_timeout_seconds > 0:
            return float(self.rewrite_timeout_seconds)
        if self.generation_timeout_seconds is not None and self.generation_timeout_seconds > 0:
            return min(float(self.generation_timeout_seconds), DEFAULT_REWRITE_TIMEOUT_SECONDS)
        return DEFAULT_REWRITE_TIMEOUT_SECONDS

    @staticmethod
    def _clean_rewritten_query(raw_output: str, fallback: str) -> str:
        """Normalize single-line rewritten query output, falling back to raw query if empty."""
        if not isinstance(raw_output, str):
            return fallback
        lines = [line.strip() for line in raw_output.splitlines() if line.strip()]
        if not lines:
            return fallback
        candidate = lines[0].strip().strip("\"'`").strip()
        return candidate or fallback

    async def _node_rewrite_query(self, state: AgentGraphState) -> dict[str, Any]:
        """Rewrite user query into a standalone search query using only the last 2-4 clean messages."""
        raw_query = state.get("query", "").strip()
        history = list(state.get("history", []))
        clean_history = [t for t in history if getattr(t, "role", None) in ("user", "assistant")][
            -self.rewriter_history_window :
        ]
        if not raw_query or not clean_history:
            return {"rewritten_query": raw_query}

        rewriter_prompt = build_query_rewriter_prompt(
            query=raw_query,
            history=clean_history,
            max_messages=self.rewriter_history_window,
        )
        timeout_s = self._resolve_rewrite_timeout_seconds()
        try:
            async with self.inference_gate.slot():
                raw_rewritten = await asyncio.wait_for(
                    call_llm_generate(
                        self.llm_client,
                        QUERY_REWRITER_SYSTEM_PROMPT,
                        rewriter_prompt,
                        temperature=0.0,
                        think=False,
                        options={"num_predict": 128},
                    ),
                    timeout=timeout_s,
                )
            rewritten = self._clean_rewritten_query(raw_rewritten, fallback=raw_query)
            logger.bind(
                session_key=state.get("session_key", "admin:default"),
                history_messages_used=len(clean_history),
                rewritten_length=len(rewritten),
            ).debug("query_rewritten")
            return {"rewritten_query": rewritten}
        except (InferenceBusyError, asyncio.TimeoutError, Exception) as exc:
            logger.warning(
                "Query rewriter falló o superó el timeout; usando consulta original",
                session_key=state.get("session_key", "admin:default"),
                error=str(exc),
            )
            return {"rewritten_query": raw_query}

    async def _node_retrieve_from_qdrant(self, state: AgentGraphState) -> dict[str, Any]:
        raw_query = (state.get("query") or "").strip()
        search_query = (state.get("rewritten_query") or raw_query).strip()
        results = list(
            await asyncio.to_thread(
                self.retriever.search,
                query=search_query,
                filters=None,
                limit=self.top_k,
                score_threshold=None,
            )
        )
        if self.csv_tool is not None and (raw_query or search_query):
            csv_timeout = max(float(self.generation_timeout_seconds or 45.0), 45.0)
            csv_items = await self.csv_tool.resolve_query_with_llm(
                self.llm_client,
                raw_query or search_query,
                inference_gate=self.inference_gate,
                timeout_seconds=csv_timeout,
            )
            if csv_items:
                csv_ids = {item.chunk_id for item in csv_items}
                results = list(csv_items) + [r for r in results if r.chunk_id not in csv_ids]
        evaluated_scores = [round(float(r.score), 6) for r in results]
        return {
            "retrieved_docs": results,
            "evaluated_scores": evaluated_scores,
        }

    async def _node_evaluate_threshold(self, state: AgentGraphState) -> dict[str, Any]:
        retrieved = list(state.get("retrieved_docs", []))
        threshold = self.score_threshold
        valid_docs = [doc for doc in retrieved if doc.score >= threshold]
        max_score = max((float(doc.score) for doc in retrieved), default=None)
        sources = extract_unique_sources(valid_docs)
        return {
            "valid_docs": valid_docs,
            "max_score": max_score,
            "sources": sources,
        }

    @staticmethod
    def _route_after_threshold(state: AgentGraphState) -> Literal["no_data", "generate"]:
        valid_docs = state.get("valid_docs", [])
        intent = state.get("intent", "rules_query")
        document_catalog = state.get("document_catalog") or []
        if intent == "character_creation":
            resolution = resolve_character_turn(
                session_key=state.get("session_key", "admin:default"),
                query=state.get("query", ""),
                current_sheet=state.get("character_sheet"),
                pending_reset_confirmation=bool(state.get("pending_reset_confirmation", False)),
            )
            if resolution.is_pure_sheet_action:
                return "generate"
        if valid_docs or document_catalog:
            return "generate"
        return "no_data"

    async def _node_fixed_no_data_response(self, state: AgentGraphState) -> dict[str, Any]:
        return {
            "decision": "no_data_cutoff",
            "response": NO_DATA_MESSAGE,
            "allow_llm": False,
            "llm_invoked": False,
            "sources": [],
        }

    @staticmethod
    def _is_csv_doc(doc: Any) -> bool:
        payload = getattr(doc, "payload", None)
        fuente = str(getattr(payload, "fuente", "") or "")
        return ".csv ::" in fuente

    @staticmethod
    def _take_within_budget(docs: list[Any], budget: int) -> tuple[list[Any], int, list[Any]]:
        remaining = budget
        kept: list[Any] = []
        skipped: list[Any] = []
        for idx, doc in enumerate(docs):
            if remaining <= 0:
                skipped.extend(docs[idx:])
                break
            text = doc.text
            if len(text) > remaining:
                doc = doc.model_copy(update={"text": text[:remaining].rstrip() + "..."})
            remaining -= len(doc.text)
            kept.append(doc)
        return kept, budget - remaining, skipped

    def _truncate_docs(self, docs: list[Any]) -> list[Any]:
        """Trim retrieved chunks to context_max_chars, reserving >=50% for Qdrant when CSV and Qdrant coexist."""
        if self.context_max_chars is None or not docs:
            return docs

        qdrant_docs = [d for d in docs if not self._is_csv_doc(d)]
        csv_docs = [d for d in docs if self._is_csv_doc(d)]

        if qdrant_docs and csv_docs:
            qdrant_reserved = max(1, self.context_max_chars // 2)
            qdrant_kept, qdrant_used, qdrant_skipped = self._take_within_budget(qdrant_docs, qdrant_reserved)
            csv_budget = max(0, self.context_max_chars - qdrant_used)
            csv_kept, csv_used, _ = self._take_within_budget(csv_docs, csv_budget)
            extra_budget = max(0, self.context_max_chars - qdrant_used - csv_used)
            if extra_budget > 0 and qdrant_skipped:
                extra_qdrant, _, _ = self._take_within_budget(qdrant_skipped, extra_budget)
                qdrant_kept.extend(extra_qdrant)
            return qdrant_kept + csv_kept

        kept, _, _ = self._take_within_budget(docs, self.context_max_chars)
        return kept

    @staticmethod
    def _extract_chunk_title_and_excerpt(doc: Any, index: int, max_chars: int = 500) -> tuple[str, str]:
        """Extract a human-readable section title and clean literal manual excerpt from a retrieved chunk."""
        raw_text = (getattr(doc, "text", "") or "").strip()
        lines = raw_text.splitlines()

        if lines and lines[0].strip().startswith("[Fuente:") and lines[0].strip().endswith("]"):
            lines = lines[1:]
            while lines and not lines[0].strip():
                lines = lines[1:]

        heading_title: str | None = None
        csv_entry_title: str | None = None

        if lines:
            first_line = lines[0].strip()
            if first_line.startswith("[") and first_line.endswith("]") and not first_line.startswith("[Fuente:"):
                raw_path = first_line[1:-1].strip()
                parts = [p.strip() for p in raw_path.split(">") if p.strip()]
                if parts:
                    dedup_parts: list[str] = []
                    for part in parts:
                        if not dedup_parts or dedup_parts[-1].lower() != part.lower():
                            dedup_parts.append(part)
                    heading_title = " — ".join(dedup_parts)
                lines = lines[1:]
            elif first_line.startswith("Documento:") and "| Entrada:" in first_line:
                _, entry_part = first_line.split("| Entrada:", 1)
                csv_entry_title = entry_part.strip() or None
                lines = lines[1:]

        cleaned_body = "\n".join(lines).strip() or raw_text

        payload = getattr(doc, "payload", None)
        fuente = (getattr(payload, "fuente", "") or "").strip() if payload is not None else ""
        doc_part = ""
        section_part = ""
        if "::" in fuente:
            doc_part, section_part = [p.strip() for p in fuente.split("::", 1)]
        elif fuente:
            section_part = fuente

        row_match = re.match(r"^Fila\s+(\d+)\s*\((.+)\)$", section_part, flags=re.IGNORECASE)
        if row_match:
            row_num, row_label = row_match.group(1), row_match.group(2).strip()
            section_title = f"{row_label} (Fila {row_num})"
        elif csv_entry_title:
            section_title = csv_entry_title
        else:
            section_title = section_part

        if heading_title:
            title = heading_title
            part_match = re.search(r"\(Parte\s+\d+/\d+\)$", section_part, flags=re.IGNORECASE)
            if part_match and part_match.group(0).lower() not in title.lower():
                title = f"{title} {part_match.group(0)}"
        elif section_title:
            title = section_title
        elif doc_part:
            stem = re.sub(r"\.(md|txt|csv)$", "", doc_part, flags=re.IGNORECASE)
            stem = re.sub(r"_?v\d+([._]\d+)*$", "", stem, flags=re.IGNORECASE)
            title = stem.replace("_", " ").replace("-", " ").strip().title() or f"Fragmento {index}"
        else:
            title = f"Fragmento {index}"

        if len(cleaned_body) > max_chars:
            candidate = cleaned_body[:max_chars].rstrip()
            last_space = candidate.rfind(" ")
            if last_space > int(max_chars * 0.6):
                candidate = candidate[:last_space].rstrip()
            cleaned_body = f"{candidate}..."

        return title, cleaned_body

    @classmethod
    def _build_timeout_fallback(cls, docs: list[Any]) -> str:
        """Deterministic degraded answer: formatted top-2 manual excerpts with readable titles and timeout notice."""
        top_docs = docs[:2]
        extracted = [
            cls._extract_chunk_title_and_excerpt(doc, index=idx)
            for idx, doc in enumerate(top_docs, start=1)
        ]

        title_counts: dict[str, int] = {}
        for title, _ in extracted:
            title_counts[title] = title_counts.get(title, 0) + 1

        seen_titles: dict[str, int] = {}
        formatted_blocks: list[str] = []
        for title, excerpt in extracted:
            if title_counts.get(title, 0) > 1:
                seen_titles[title] = seen_titles.get(title, 0) + 1
                display_title = f"{title} (Extracto {seen_titles[title]})"
            else:
                display_title = title
            formatted_blocks.append(f"### {display_title}\n{excerpt}")

        excerpts_section = "\n\n".join(formatted_blocks)
        notice = (
            "⚠️ **Aviso por tiempo de generación**: El asistente superó el tiempo límite para redactar "
            "una respuesta elaborada. A continuación se muestra el **texto literal del manual** "
            "correspondiente a los fragmentos más relevantes:"
        )
        body = f"{notice}\n\n{excerpts_section}" if excerpts_section else notice
        return body

    async def _node_generate_response(self, state: AgentGraphState) -> dict[str, Any]:
        session_key = state.get("session_key", "admin:default")
        query = state.get("query", "")
        intent = state.get("intent", "rules_query")
        valid_docs = list(state.get("valid_docs", []))
        sources = list(state.get("sources", []))
        history = list(state.get("history", []))
        current_sheet = state.get("character_sheet")
        pending_reset = bool(state.get("pending_reset_confirmation", False))
        document_catalog = list(state.get("document_catalog") or [])

        sheet_updates_summary: str | None = None
        sheet_consultation_notes: list[str] = []
        if intent == "character_creation":
            resolution = resolve_character_turn(
                session_key=session_key,
                query=query,
                current_sheet=current_sheet,
                pending_reset_confirmation=pending_reset,
            )
            if resolution.requires_reset_Archive and self.persistence is not None:
                archived_new = await self.persistence.archive_and_reset_character(session_key)
                if archived_new is not None:
                    resolution.sheet = archived_new

            current_sheet = resolution.sheet
            pending_reset = resolution.pending_reset_confirmation
            sheet_consultation_notes = list(resolution.consultation_notes)
            if resolution.applied_changes:
                sheet_updates_summary = ", ".join(resolution.applied_changes)

            if resolution.is_pure_sheet_action and resolution.direct_response is not None:
                next_step = compute_next_suggested_step(current_sheet)
                return {
                    "decision": "sheet_action",
                    "response": resolution.direct_response,
                    "allow_llm": False,
                    "llm_invoked": False,
                    "character_sheet": current_sheet,
                    "pending_reset_confirmation": pending_reset,
                    "next_suggested_step": next_step,
                    "sources": [],
                }

        prompt_docs = self._truncate_docs(valid_docs)
        dropped_docs_count = max(0, len(valid_docs) - len(prompt_docs))
        prompt_sources = extract_unique_sources(prompt_docs)
        effective_query = (state.get("rewritten_query") or query).strip()

        if intent == "rules_query":
            deterministic_spell = try_format_spell_response(effective_query, prompt_docs)
            if deterministic_spell is not None:
                return {
                    "decision": "llm_generated",
                    "response": deterministic_spell,
                    "allow_llm": False,
                    "llm_invoked": False,
                    "sources": prompt_sources,
                    "character_sheet": current_sheet,
                    "pending_reset_confirmation": pending_reset,
                    "next_suggested_step": (
                        compute_next_suggested_step(current_sheet) if current_sheet is not None else None
                    ),
                }

        recalled_history: list[ConversationTurn] | None = None
        if (
            self.persistence is not None
            and should_search_history(query)
            and hasattr(self.persistence, "search_session_history")
        ):
            search_res = await HistorySearchTool(self.persistence).search(
                session_key=session_key,
                query=query,
                limit=3,
            )
            recalled_history = search_res.matches or None

        user_prompt = build_user_context_prompt(
            query=effective_query,
            valid_docs=prompt_docs,
            history=recalled_history,
            character_sheet=current_sheet if intent == "character_creation" else None,
            sheet_updates_summary=sheet_updates_summary,
            sheet_consultation_notes=sheet_consultation_notes if intent == "character_creation" else None,
            document_catalog=document_catalog or None,
        )
        logger.bind(
            session_key=session_key,
            prompt_chars=len(user_prompt),
            doc_count=len(prompt_docs),
        ).debug("llm_final_prompt")

        queue_start = time.perf_counter()
        gen_start: float | None = None
        generation_ms: float | None = None
        try:
            async with self.inference_gate.slot():
                queue_wait_ms = round((time.perf_counter() - queue_start) * 1000.0, 2)
                gen_start = time.perf_counter()
                raw_llm_output = await asyncio.wait_for(
                    call_llm_generate(
                        self.llm_client,
                        ANTI_CONTAMINATION_SYSTEM_PROMPT,
                        user_prompt,
                        think=False,
                        options={"repeat_penalty": 1.1, "top_k": 40, "top_p": 0.9},
                    ),
                    timeout=self.generation_timeout_seconds,
                )
                generation_ms = round((time.perf_counter() - gen_start) * 1000.0, 2)
        except InferenceBusyError:
            queue_wait_ms = round((time.perf_counter() - queue_start) * 1000.0, 2)
            return {
                "decision": "system_busy",
                "response": SYSTEM_BUSY_MESSAGE,
                "allow_llm": False,
                "llm_invoked": False,
                "sources": [],
                "character_sheet": current_sheet,
                "pending_reset_confirmation": pending_reset,
                "next_suggested_step": (
                    compute_next_suggested_step(current_sheet) if current_sheet is not None else None
                ),
                "queue_wait_ms": queue_wait_ms,
                "generation_ms": None,
            }
        except asyncio.TimeoutError:
            if gen_start is not None:
                generation_ms = round((time.perf_counter() - gen_start) * 1000.0, 2)
            logger.warning(
                "Generacion LLM excedio el presupuesto; devolviendo respuesta degradada con fuentes",
                budget_seconds=self.generation_timeout_seconds,
                prompt_chars=len(user_prompt),
                generation_ms=generation_ms,
            )
            timeout_sources = extract_unique_sources(prompt_docs[:2])
            fallback_body = self._build_timeout_fallback(prompt_docs)
            if timeout_sources:
                fallback_body = (
                    f"{fallback_body}\n\nFuentes del manual:\n"
                    + "\n".join(f"- {source}" for source in timeout_sources)
                )
            return {
                "decision": "llm_timeout_fallback",
                "response": fallback_body,
                "allow_llm": True,
                "system_prompt": ANTI_CONTAMINATION_SYSTEM_PROMPT,
                "user_prompt": user_prompt,
                "llm_invoked": True,
                "sources": timeout_sources,
                "character_sheet": current_sheet,
                "pending_reset_confirmation": pending_reset,
                "next_suggested_step": (
                    compute_next_suggested_step(current_sheet) if current_sheet is not None else None
                ),
                "queue_wait_ms": queue_wait_ms,
                "generation_ms": generation_ms,
            }

        cleaned_llm_output = raw_llm_output.strip()
        if "Fuentes del manual:" in cleaned_llm_output:
            cleaned_llm_output = cleaned_llm_output.split("Fuentes del manual:", 1)[0].rstrip()

        if intent == "character_creation" and current_sheet is not None:
            sheet_block = format_character_sheet_summary(current_sheet)
            if sheet_consultation_notes:
                notes_block = "### Conexión con tu Ficha Activa\n" + "\n".join(
                    f"- {note}" for note in sheet_consultation_notes
                )
                combined_output = f"{cleaned_llm_output}\n\n{notes_block}\n\n{sheet_block}"
            else:
                combined_output = f"{cleaned_llm_output}\n\n{sheet_block}"
            next_step = compute_next_suggested_step(current_sheet)
        else:
            combined_output = cleaned_llm_output
            next_step = compute_next_suggested_step(current_sheet) if current_sheet is not None else None

        final_response = combined_output
        if intent == "rules_query" and prompt_sources:
            final_response = (
                f"{final_response}\n\nFuentes del manual:\n"
                + "\n".join(f"- {source}" for source in prompt_sources)
            )

        return {
            "decision": "llm_generated",
            "response": final_response,
            "allow_llm": True,
            "system_prompt": ANTI_CONTAMINATION_SYSTEM_PROMPT,
            "user_prompt": user_prompt,
            "llm_invoked": True,
            "sources": prompt_sources,
            "character_sheet": current_sheet,
            "pending_reset_confirmation": pending_reset,
            "next_suggested_step": next_step,
            "queue_wait_ms": queue_wait_ms,
            "generation_ms": generation_ms,
        }

    async def prepare_context(
        self,
        session_key: str,
        query: str,
        recent_history: list[ConversationTurn] | None = None,
    ) -> dict[str, Any]:
        """Dual-mode FR-001 preparation: execute pre-filter, standalone rewrite, Qdrant retrieval, and MongoDB scope."""
        start_perf = time.perf_counter()
        state: AgentGraphState = {
            "session_key": session_key,
            "query": query,
        }
        state.update(await self._node_validate_and_route(state))
        if recent_history and not state.get("history"):
            state["history"] = list(recent_history)[-self.rewriter_history_window :]
        intent = state["intent"]
        persistence_available = bool(state.get("persistence_available", True))
        current_sheet = state.get("character_sheet")
        pending_reset = bool(state.get("pending_reset_confirmation", False))
        document_catalog = list(state.get("document_catalog") or [])

        result: dict[str, Any]
        if intent == "greeting":
            user_prompt = build_greeting_user_prompt(query=state["query"])
            result = {
                "session_key": session_key,
                "intent": intent,
                "decision": "ready_for_ollama",
                "allow_llm": True,
                "cutoff_message": None,
                "system_prompt": GREETING_SYSTEM_PROMPT,
                "user_prompt": user_prompt,
                "rewritten_query": state["query"],
                "sources": [],
                "max_score": None,
                "persistence_available": persistence_available,
                "character_sheet": current_sheet,
                "next_suggested_step": (
                    compute_next_suggested_step(current_sheet) if current_sheet is not None else None
                ),
            }
        elif intent == "out_of_domain":
            cutoff = await self._node_fixed_out_of_domain_response(state)
            result = {
                "session_key": session_key,
                "intent": intent,
                "decision": "out_of_domain_cutoff",
                "allow_llm": False,
                "cutoff_message": cutoff["response"],
                "system_prompt": None,
                "user_prompt": None,
                "rewritten_query": None,
                "sources": [],
                "max_score": None,
                "persistence_available": persistence_available,
                "character_sheet": current_sheet,
                "next_suggested_step": (
                    compute_next_suggested_step(current_sheet) if current_sheet is not None else None
                ),
            }
        else:
            state.update(await self._node_rewrite_query(state))
            state.update(await self._node_retrieve_from_qdrant(state))
            state.update(await self._node_evaluate_threshold(state))
            valid_docs = list(state.get("valid_docs", []))
            sources = list(state.get("sources", []))
            max_score = state.get("max_score")
            effective_query = (state.get("rewritten_query") or state["query"]).strip()

            sheet_updates_summary: str | None = None
            sheet_consultation_notes: list[str] = []
            if intent == "character_creation":
                resolution = resolve_character_turn(
                    session_key=session_key,
                    query=state["query"],
                    current_sheet=current_sheet,
                    pending_reset_confirmation=pending_reset,
                )
                if resolution.requires_reset_Archive and self.persistence is not None:
                    archived_new = await self.persistence.archive_and_reset_character(session_key)
                    if archived_new is not None:
                        resolution.sheet = archived_new

                current_sheet = resolution.sheet
                pending_reset = resolution.pending_reset_confirmation
                sheet_consultation_notes = list(resolution.consultation_notes)
                if resolution.applied_changes:
                    sheet_updates_summary = ", ".join(resolution.applied_changes)

                if resolution.is_pure_sheet_action and resolution.direct_response is not None:
                    if self.persistence is not None:
                        saved_ok = await self.persistence.save_turn(
                            session_key=session_key,
                            user_query=state["query"],
                            assistant_response=resolution.direct_response,
                            sources=[],
                            character_sheet=current_sheet,
                            pending_reset_confirmation=pending_reset,
                        )
                        persistence_available = persistence_available and saved_ok
                    msg = resolution.direct_response
                    if not persistence_available and PERSISTENCE_UNAVAILABLE_SUFFIX not in msg:
                        msg = f"{msg}{PERSISTENCE_UNAVAILABLE_SUFFIX}"
                    result = {
                        "session_key": session_key,
                        "intent": intent,
                        "decision": "sheet_action",
                        "allow_llm": False,
                        "cutoff_message": msg,
                        "system_prompt": None,
                        "user_prompt": None,
                        "sources": [],
                        "max_score": max_score,
                        "persistence_available": persistence_available,
                        "character_sheet": current_sheet,
                        "next_suggested_step": compute_next_suggested_step(current_sheet),
                    }
                    self._log_turn(
                        session_key=session_key,
                        start_perf=start_perf,
                        evaluated_scores=state.get("evaluated_scores") or [],
                        decision="sheet_action",
                        intent=intent,
                        sources=[],
                        llm_invoked=False,
                        persistence_available=persistence_available,
                    )
                    return result

            if not valid_docs and not document_catalog:
                cutoff_msg = NO_DATA_MESSAGE
                if not persistence_available and PERSISTENCE_UNAVAILABLE_SUFFIX not in cutoff_msg:
                    cutoff_msg = f"{cutoff_msg}{PERSISTENCE_UNAVAILABLE_SUFFIX}"
                result = {
                    "session_key": session_key,
                    "intent": intent,
                    "decision": "no_data_cutoff",
                    "allow_llm": False,
                    "cutoff_message": cutoff_msg,
                    "system_prompt": None,
                    "user_prompt": None,
                    "sources": [],
                    "max_score": max_score,
                    "persistence_available": persistence_available,
                    "character_sheet": current_sheet,
                    "next_suggested_step": (
                        compute_next_suggested_step(current_sheet) if current_sheet is not None else None
                    ),
                }
            else:
                prompt_docs = self._truncate_docs(valid_docs)
                dropped_docs_count = max(0, len(valid_docs) - len(prompt_docs))
                prompt_sources = extract_unique_sources(prompt_docs)
                user_prompt = build_user_context_prompt(
                    query=effective_query,
                    valid_docs=prompt_docs,
                    character_sheet=current_sheet if intent == "character_creation" else None,
                    sheet_updates_summary=sheet_updates_summary,
                    sheet_consultation_notes=sheet_consultation_notes if intent == "character_creation" else None,
                    document_catalog=document_catalog or None,
                )
                logger.bind(
                    session_key=session_key,
                    prompt_chars=len(user_prompt),
                    doc_count=len(prompt_docs),
                ).debug("llm_final_prompt")
                result = {
                    "session_key": session_key,
                    "intent": intent,
                    "decision": "ready_for_ollama",
                    "allow_llm": True,
                    "cutoff_message": None,
                    "system_prompt": ANTI_CONTAMINATION_SYSTEM_PROMPT,
                    "user_prompt": user_prompt,
                    "rewritten_query": effective_query,
                    "sources": prompt_sources,
                    "dropped_docs_count": dropped_docs_count,
                    "max_score": max_score,
                    "persistence_available": persistence_available,
                    "character_sheet": current_sheet,
                    "next_suggested_step": (
                        compute_next_suggested_step(current_sheet) if current_sheet is not None else None
                    ),
                }

        if result.get("cutoff_message"):
            guard = verify_output(
                str(result["cutoff_message"]),
                system_prompts=(ANTI_CONTAMINATION_SYSTEM_PROMPT, GREETING_SYSTEM_PROMPT, QUERY_REWRITER_SYSTEM_PROMPT),
            )
            if guard.action != "allow":
                result["cutoff_message"] = guard.final_text
                reasons = guard.blocked_reasons or guard.redacted_reasons
                result["failure_type"] = guard.failure_type
                result["guardrail_layer"] = "output_verifier"
                result["guardrail_reason"] = ",".join(reasons) if reasons else "output_sanitized"
                logger.bind(
                    **build_harness_event(
                        event="harness_guardrail",
                        failure_type=guard.failure_type or "security",
                        layer="output_verifier",
                        reason=result["guardrail_reason"],
                        session_key=session_key,
                    )
                ).warning("prepare_context output verifier intervened")

        self._log_turn(
            session_key=session_key,
            start_perf=start_perf,
            evaluated_scores=state.get("evaluated_scores") or [],
            decision=result["decision"],
            intent=intent,
            sources=result["sources"],
            llm_invoked=False,
            persistence_available=persistence_available,
            dropped_docs_count=int(result.get("dropped_docs_count") or 0),
        )
        return result

    def _log_turn(
        self,
        *,
        session_key: str,
        start_perf: float,
        evaluated_scores: list[float],
        decision: str,
        intent: str,
        sources: list[str],
        llm_invoked: bool,
        persistence_available: bool,
        queue_wait_ms: float | None = None,
        generation_ms: float | None = None,
        dropped_docs_count: int = 0,
    ) -> dict[str, Any]:
        latency_ms = round((time.perf_counter() - start_perf) * 1000.0, 2)
        gen_budget_s = self._resolve_generation_budget_seconds()
        queue_budget_s = self._resolve_queue_budget_seconds()
        record = build_query_record(
            session_key=session_key,
            latency_ms=latency_ms,
            retrieval_scores=evaluated_scores,
            decision=decision,
            intent=intent,
            sources=sources,
            llm_invoked=llm_invoked,
            persistence_available=persistence_available,
            queue_wait_ms=queue_wait_ms,
            generation_ms=generation_ms,
            generation_timeout_seconds=gen_budget_s,
            queue_timeout_seconds=queue_budget_s,
        )
        record["dropped_docs_count"] = dropped_docs_count
        logger.bind(**record).info("agent_query")
        return record

    async def ainvoke(self, session_key: str, query: str) -> AgentGraphState:
        """Execute the deterministic workflow, persist turn if available, and emit structured loguru trace."""
        start_perf = time.perf_counter()
        if self.rules_rag_subgraph is not None:
            intent, _mixed = self.prefilter.classify_with_flags(query)
            pending_reset = False
            if self.persistence is not None and intent not in ("greeting", "character_creation"):
                _h, _s, loaded_pending, ok = await self.persistence.load_session_context(
                    session_key,
                    window=self.session_history_window,
                )
                if ok:
                    pending_reset = bool(loaded_pending)
            # Always evaluate pending human confirmation (e.g., "cancelar") before delegating to rules_rag.
            if not pending_reset and intent not in ("greeting", "character_creation"):
                return await self._ainvoke_rules_rag(
                    session_key=session_key, query=query, intent=intent
                )
        initial_state: AgentGraphState = {
            "session_key": session_key,
            "query": query,
        }
        result: AgentGraphState = await self._graph.ainvoke(initial_state)

        persistence_available = bool(result.get("persistence_available", True))
        response_text = result.get("response", "")
        guard = verify_output(
            response_text,
            system_prompts=(ANTI_CONTAMINATION_SYSTEM_PROMPT, GREETING_SYSTEM_PROMPT, QUERY_REWRITER_SYSTEM_PROMPT),
        )
        if guard.action != "allow":
            response_text = guard.final_text
            result["response"] = response_text
            reasons = guard.blocked_reasons or guard.redacted_reasons
            result["failure_type"] = guard.failure_type
            result["guardrail_layer"] = "output_verifier"
            result["guardrail_reason"] = ",".join(reasons) if reasons else "output_sanitized"
            logger.bind(
                **build_harness_event(
                    event="harness_guardrail",
                    failure_type=guard.failure_type or "security",
                    layer="output_verifier",
                    reason=result["guardrail_reason"],
                    session_key=session_key,
                )
            ).warning("workflow output verifier intervened")
        character_sheet = result.get("character_sheet")
        pending_reset = bool(result.get("pending_reset_confirmation", False))
        sources = list(result.get("sources", []))

        if self.persistence is not None:
            saved_ok = await self.persistence.save_turn(
                session_key=session_key,
                user_query=query,
                assistant_response=response_text,
                sources=sources,
                character_sheet=character_sheet if result.get("intent") == "character_creation" else None,
                pending_reset_confirmation=pending_reset,
            )
            persistence_available = persistence_available and saved_ok

        if not persistence_available and PERSISTENCE_UNAVAILABLE_SUFFIX not in response_text:
            response_text = f"{response_text}{PERSISTENCE_UNAVAILABLE_SUFFIX}"
            result["response"] = response_text

        result["persistence_available"] = persistence_available
        if character_sheet is not None and result.get("next_suggested_step") is None:
            result["next_suggested_step"] = compute_next_suggested_step(character_sheet)

        latency_ms = round((time.perf_counter() - start_perf) * 1000.0, 2)
        evaluated_scores = [round(float(s), 6) for s in (result.get("evaluated_scores") or [])]
        decision = str(result.get("decision") or "no_data_cutoff")
        intent = str(result.get("intent") or "rules_query")
        guardrail_triggered = decision in GUARDRAIL_DECISIONS
        queue_wait_ms = result.get("queue_wait_ms")
        generation_ms = result.get("generation_ms")
        gen_budget_s = self._resolve_generation_budget_seconds()
        queue_budget_s = self._resolve_queue_budget_seconds()

        proximity = evaluate_timeout_proximity(
            decision=decision,
            generation_ms=generation_ms,
            queue_wait_ms=queue_wait_ms,
            generation_timeout_seconds=gen_budget_s,
            queue_timeout_seconds=queue_budget_s,
        )

        result["latency_ms"] = latency_ms
        result["retrieval_scores"] = evaluated_scores
        result["guardrail_triggered"] = guardrail_triggered
        result["generation_timeout_budget_ms"] = proximity["generation_timeout_budget_ms"]
        result["queue_timeout_budget_ms"] = proximity["queue_timeout_budget_ms"]
        result["generation_timeout_ratio"] = proximity["generation_timeout_ratio"]
        result["queue_timeout_ratio"] = proximity["queue_timeout_ratio"]
        result["timeout_risk"] = proximity["timeout_risk"]

        self._log_turn(
            session_key=session_key,
            start_perf=start_perf,
            evaluated_scores=evaluated_scores,
            decision=decision,
            intent=intent,
            sources=sources,
            llm_invoked=bool(result.get("llm_invoked", False)),
            persistence_available=persistence_available,
            queue_wait_ms=queue_wait_ms,
            generation_ms=generation_ms,
        )

        return result

    async def _ainvoke_rules_rag(
        self, session_key: str, query: str, intent: str = "rules_query"
    ) -> AgentGraphState:
        """Delegate rules/lore turns to the isolated rules_rag subgraph (FR-019)."""
        start_perf = time.perf_counter()
        history: list[Any] = []
        persistence_available = True
        if self.persistence is not None:
            loaded_history, _sheet, _pending, ok = await self.persistence.load_session_context(
                session_key,
                window=self.session_history_window,
            )
            persistence_available = ok
            if ok:
                history = loaded_history

        subgraph_result = await self.rules_rag_subgraph.ainvoke(
            {
                "session_key": session_key,
                "query": query,
                "history": history[-self.rewriter_history_window :],
            }
        )

        response_text = str(subgraph_result.get("response", "")).strip()
        guard = verify_output(
            response_text,
            system_prompts=(ANTI_CONTAMINATION_SYSTEM_PROMPT, GREETING_SYSTEM_PROMPT, QUERY_REWRITER_SYSTEM_PROMPT),
        )
        failure_type = None
        guardrail_layer = None
        guardrail_reason = None
        if guard.action != "allow":
            response_text = guard.final_text
            reasons = guard.blocked_reasons or guard.redacted_reasons
            failure_type = guard.failure_type
            guardrail_layer = "output_verifier"
            guardrail_reason = ",".join(reasons) if reasons else "output_sanitized"
            logger.bind(
                **build_harness_event(
                    event="harness_guardrail",
                    failure_type=failure_type or "security",
                    layer="output_verifier",
                    reason=guardrail_reason,
                    session_key=session_key,
                )
            ).warning("delegated rules_rag output verifier intervened")

        sources = list(subgraph_result.get("sources", []))
        if self.persistence is not None:
            saved_ok = await self.persistence.save_turn(
                session_key=session_key,
                user_query=query,
                assistant_response=response_text,
                sources=sources,
                character_sheet=None,
            )
            persistence_available = persistence_available and saved_ok
        if not persistence_available and PERSISTENCE_UNAVAILABLE_SUFFIX not in response_text:
            response_text = f"{response_text}{PERSISTENCE_UNAVAILABLE_SUFFIX}"

        decision = str(subgraph_result.get("decision", "temporary_unavailable"))
        latency_ms = round((time.perf_counter() - start_perf) * 1000.0, 2)
        max_score = subgraph_result.get("max_score")
        retrieval_scores = [round(float(max_score), 6)] if max_score is not None else []
        gen_budget_s = self._resolve_generation_budget_seconds()
        queue_budget_s = self._resolve_queue_budget_seconds()
        proximity = evaluate_timeout_proximity(
            decision=decision,
            generation_ms=None,
            queue_wait_ms=None,
            generation_timeout_seconds=gen_budget_s,
            queue_timeout_seconds=queue_budget_s,
        )
        guardrail_triggered = decision in GUARDRAIL_DECISIONS or guard.action != "allow"

        return {
            "session_key": session_key,
            "query": query,
            "intent": intent,
            "decision": decision,
            "response": response_text,
            "sources": sources,
            "max_score": max_score,
            "llm_invoked": bool(subgraph_result.get("llm_invoked", False)),
            "persistence_available": persistence_available,
            "character_sheet": None,
            "next_suggested_step": None,
            "attempts": int(subgraph_result.get("attempts", 0)),
            "autonomous_queries": list(subgraph_result.get("autonomous_queries", [])),
            "error_code": subgraph_result.get("error_code"),
            "latency_ms": latency_ms,
            "queue_wait_ms": None,
            "generation_ms": None,
            "retrieval_scores": retrieval_scores,
            "guardrail_triggered": guardrail_triggered,
            "generation_timeout_budget_ms": proximity["generation_timeout_budget_ms"],
            "queue_timeout_budget_ms": proximity["queue_timeout_budget_ms"],
            "generation_timeout_ratio": proximity["generation_timeout_ratio"],
            "queue_timeout_ratio": proximity["queue_timeout_ratio"],
            "timeout_risk": proximity["timeout_risk"],
            "failure_type": failure_type,
            "guardrail_layer": guardrail_layer,
            "guardrail_reason": guardrail_reason,
        }
