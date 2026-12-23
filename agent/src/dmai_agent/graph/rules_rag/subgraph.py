"""Deterministic LangGraph subgraph for rules/lore queries (FR-001…FR-020)."""

from __future__ import annotations

import contextvars
import re
import time
from typing import Any, Literal

from langgraph.graph import END, START, StateGraph
from loguru import logger

from dmai_agent.concurrency.inference_gate import (
    InferenceGate,
    begin_inference_timing,
    end_inference_timing,
)
from dmai_agent.graph.rules_rag.domain_filter import RulesDomainFilter
from dmai_agent.graph.rules_rag.errors import RulesRAGUnavailableError
from dmai_agent.graph.rules_rag.fidelity import verify_fidelity
from dmai_agent.graph.rules_rag.generation import generate_draft, regenerate_once
from dmai_agent.graph.rules_rag.messages import (
    INSUFFICIENT_EVIDENCE_MESSAGE,
    OUT_OF_DOMAIN_MESSAGE,
    TEMPORARY_UNAVAILABLE_MESSAGE,
    UNREGISTERED_MAGIC_TYPE_MESSAGE,
)
from dmai_agent.graph.rules_rag.prompts import (
    FIDELITY_SYSTEM_PROMPT,
    GENERATION_SYSTEM_PROMPT,
    PROMPT_VERSION,
    QUERY_CONSTRUCTION_SYSTEM_PROMPT,
    STRICT_REGENERATION_SYSTEM_PROMPT,
    summarize_evidence_budget,
)
from dmai_agent.security.output_guard import verify_output
from dmai_agent.graph.rules_rag.query_rewriting import construct_autonomous_queries
from dmai_agent.graph.rules_rag.retrieval import (
    evidence_gate,
    retrieve_and_merge,
    validate_and_merge_evidence,
)
from dmai_agent.observability.query_log import build_harness_event
from dmai_agent.graph.rules_rag.schemas import (
    MAX_CLEAN_TURN_CHARS,
    MAX_STATE_QUERY_CHARS,
    CleanTurn,
    FidelityVerdict,
    RulesRAGResult,
)
from dmai_agent.graph.spell_formatter import (
    extract_spell_list_limit,
    is_analytical_or_rules_query,
    is_spell_list_query,
    try_format_spell_response,
)
from dmai_agent.graph.rules_rag.state import RulesRAGState
from dmai_agent.llm.ollama_client import DeterministicLLMClient, call_llm_generate_with_tools
from dmai_agent.persistence.schemas import SESSION_KEY_PATTERN
from dmai_agent.tools.math_tool import has_math_signal
from dmai_agent.tools.rules_search_tool import infer_rules_filter

_CATALOG_QUERY_RE = re.compile(
    r"\b(que|cuales|lista|listar|mostrar|muestrame|tienes|hay|disponibles)\b"
    r".*\b(documentos|manuales|archivos|fuentes|catalogos|catálogos)\b",
    re.IGNORECASE,
)

_CSV_ONLY_QUERY_RE = re.compile(
    r"\bsolo\s+(?:tengo|tenemos|cuento\s+con|hay|disponible|tienes)\s+(?:un|el|la|este|ese)?\s*csv\b"
    r"|\búnicamente\s+(?:en\s+)?(?:el|un)\s*csv\b"
    r"|\bunicamente\s+(?:en\s+)?(?:el|un)\s*csv\b",
    re.IGNORECASE,
)

_CSV_MISSING_NOTICE_RE = re.compile(
    r"\b(?:no\s+(?:consta|figura|aparece|está|esta)\s+en\s+(?:el|ese|dicho)\s+csv"
    r"|csv\s+no\s+(?:contiene|incluye|tiene|recoge)\b)",
    re.IGNORECASE,
)

_CSV_MISSING_NOTICE = "Esa regla no consta en el CSV."


def _apply_csv_restriction_notice(query: str, response_text: str, csv_rows_used: int) -> str:
    """Deterministically prepend the missing-in-CSV notice for CSV-restricted queries."""
    if csv_rows_used != 0:
        return response_text
    if not _CSV_ONLY_QUERY_RE.search(query or ""):
        return response_text
    cleaned = (response_text or "").strip()
    if _CSV_MISSING_NOTICE_RE.search(cleaned):
        return cleaned
    if not cleaned:
        return _CSV_MISSING_NOTICE
    return f"{_CSV_MISSING_NOTICE}\n\n{cleaned}"

_MATH_SYSTEM_PROMPT_SUFFIX = (
    "\n\nTienes disponible la herramienta `math_eval` para cálculos aritméticos, "
    "comparaciones numéricas, funciones (floor, ceil, round, min, max, abs) y valor esperado "
    "de dados (ej. 3d6 -> 10.5). Úsala siempre que necesites calcular o comparar números. "
    "En la respuesta final, incluye siempre los pasos concisos del cálculo en texto plano "
    "junto al resultado final, sin usar sintaxis LaTeX (prohibido $, \\[, \\], \\()."
)


_INVOCATION_TRACKER: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "rules_rag_invocation_tracker",
    default=None,
)


def _track_stage(active_node: str, *, llm_invoked: bool = False) -> None:
    tracker = _INVOCATION_TRACKER.get()
    if tracker is None:
        return
    tracker["active_node"] = active_node
    if llm_invoked:
        tracker["llm_invoked"] = True


def _coerce_clean_history(history: Any) -> list[CleanTurn]:
    """Project any conversation-like history to CleanTurn without fragments/sources."""
    clean: list[CleanTurn] = []
    for item in list(history or []):
        role = getattr(item, "role", None)
        content = getattr(item, "content", None)
        if role not in ("user", "assistant") or not isinstance(content, str) or not content.strip():
            continue
        # Never carry retrieved-manual markers into the only stage that sees history.
        text = content
        for marker in ("[CONTEXTO DEL MANUAL]", "--- Fragmento ", "Fuentes del manual:"):
            index = text.find(marker)
            if index != -1:
                text = text[:index].rstrip()
        if text.strip():
            clean.append(
                CleanTurn(
                    role=role,
                    content=text.strip()[:MAX_CLEAN_TURN_CHARS],
                )
            )
    return clean


class RulesRAGSubgraph:
    """Compiled subgraph plus a fail-closed outer boundary for FR-020."""

    def __init__(
        self,
        llm_client: Any,
        retriever: Any,
        *,
        inference_gate: InferenceGate | None = None,
        history_turns: int = 4,
        score_threshold: float = 0.48,
        per_query_k: int = 5,
        total_k: int = 6,
        max_generation_attempts: int = 2,
        max_answer_chars: int = 1800,
        context_max_chars: int = 6000,
        rewrite_timeout_seconds: float = 8.0,
        verify_timeout_seconds: float = 20.0,
        retrieval_timeout_seconds: float = 15.0,
        generation_timeout_seconds: float = 90.0,
        draft_num_predict: int = 1536,
        fidelity_num_predict: int = 2048,
        domain_filter: RulesDomainFilter | None = None,
        csv_tool: Any | None = None,
        rules_search_tool: Any | None = None,
        catalog_info_tool: Any | None = None,
        math_tool: Any | None = None,
    ) -> None:
        self.llm_client = (
            llm_client
            if isinstance(llm_client, DeterministicLLMClient)
            else DeterministicLLMClient(llm_client)
        )
        self.retriever = retriever
        self.inference_gate = inference_gate
        self.history_turns = max(2, min(int(history_turns), 4))
        self.score_threshold = float(score_threshold)
        self.per_query_k = int(per_query_k)
        self.total_k = int(total_k)
        self.max_generation_attempts = max(1, min(int(max_generation_attempts), 2))
        self.max_answer_chars = int(max_answer_chars)
        self.context_max_chars = max(500, int(context_max_chars))
        self.rewrite_timeout_seconds = float(rewrite_timeout_seconds)
        self.verify_timeout_seconds = float(verify_timeout_seconds)
        self.retrieval_timeout_seconds = float(retrieval_timeout_seconds)
        self.generation_timeout_seconds = float(generation_timeout_seconds)
        self.draft_num_predict = max(128, int(draft_num_predict))
        self.fidelity_num_predict = max(256, int(fidelity_num_predict))
        self.domain_filter = domain_filter or RulesDomainFilter()
        self.csv_tool = csv_tool
        self.rules_search_tool = rules_search_tool
        self.catalog_info_tool = catalog_info_tool
        self.math_tool = math_tool
        self.graph = self._build_graph()

    # ------------------------------------------------------------------ graph
    def _build_graph(self) -> Any:
        builder = StateGraph(RulesRAGState)
        builder.add_node("domain_filter", self._node_domain_filter)
        builder.add_node("query_construction", self._node_query_construction)
        builder.add_node("retrieve_merge", self._node_retrieve_merge)
        builder.add_node("evidence_gate", self._node_evidence_gate)
        builder.add_node("generate_draft", self._node_generate_draft)
        builder.add_node("fidelity_verify", self._node_fidelity_verify)
        builder.add_node("regenerate_once", self._node_regenerate_once)
        builder.add_node("respond_verified", self._node_respond_verified)
        builder.add_node("respond_insufficient", self._node_respond_insufficient)

        builder.add_edge(START, "domain_filter")
        builder.add_conditional_edges(
            "domain_filter",
            self._route_after_domain,
            {"accept": "query_construction", "cutoff": END, "catalog": END},
        )
        builder.add_edge("query_construction", "retrieve_merge")
        builder.add_edge("retrieve_merge", "evidence_gate")
        builder.add_conditional_edges(
            "evidence_gate",
            self._route_after_gate,
            {"generate": "generate_draft", "cutoff": END},
        )
        builder.add_edge("generate_draft", "fidelity_verify")
        builder.add_conditional_edges(
            "fidelity_verify",
            self._route_after_fidelity,
            {
                "verified": "respond_verified",
                "retry": "regenerate_once",
                "insufficient": "respond_insufficient",
            },
        )
        builder.add_edge("regenerate_once", "fidelity_verify")
        builder.add_edge("respond_verified", END)
        builder.add_edge("respond_insufficient", END)
        return builder.compile()

    # ----------------------------------------------------------------- nodes
    async def _node_domain_filter(self, state: RulesRAGState) -> dict[str, Any]:
        history = _coerce_clean_history(state.get("history"))
        decision = self.domain_filter.classify(
            state.get("query", ""),
            has_history=bool(history),
        )
        base: dict[str, Any] = {
            "domain": decision,
            "history": history[-self.history_turns :],
            "llm_invoked": False,
            "sources": [],
            "max_score": None,
            "attempts": 0,
        }
        if not decision.accepted:
            base.update(
                {
                    "decision": "out_of_domain_cutoff",
                    "response": OUT_OF_DOMAIN_MESSAGE,
                    "autonomous_queries": [],
                    "evidence_count": 0,
                }
            )
            return base

        raw_query = str(state.get("query", "")).strip()
        if self.catalog_info_tool is not None and _CATALOG_QUERY_RE.search(raw_query):
            _, catalog_md = await self.catalog_info_tool.render_markdown()
            safe_md = self._sources_safe_response(
                catalog_md,
                session_key=state.get("session_key"),
            )
            base.update(
                {
                    "decision": "llm_generated",
                    "response": safe_md,
                    "autonomous_queries": [],
                    "evidence_count": 0,
                    "llm_invoked": False,
                    "catalog_short_circuit": True,
                }
            )
        return base

    async def _node_query_construction(self, state: RulesRAGState) -> dict[str, Any]:
        _track_stage("query_construction")
        queries, used_history = await construct_autonomous_queries(
            self.llm_client,
            state.get("query", ""),
            state.get("history", []),
            inference_gate=self.inference_gate,
            timeout_seconds=self.rewrite_timeout_seconds,
        )
        # Re-validate every rewritten query through domain/safety checks before retrieval.
        validated_queries: list[str] = []
        blocked_reason: str | None = None
        for q in queries:
            verdict = self.domain_filter.classify(q, has_history=False)
            if verdict.accepted:
                validated_queries.append(q)
            else:
                blocked_reason = verdict.reason_code or "rewritten_query_blocked"
        if not validated_queries and queries:
            evt = build_harness_event(
                event="harness_guardrail",
                failure_type="security",
                layer="input",
                reason="rewritten_query_blocked",
                session_key=state.get("session_key"),
            )
            logger.bind(**evt).warning("rules_rag blocked rewritten query failing domain/safety check")
            return {
                "autonomous_queries": [],
                "used_history_for_rewrite": used_history,
                "decision": "out_of_domain_cutoff",
                "response": OUT_OF_DOMAIN_MESSAGE,
                "evidence_count": 0,
            }
        return {
            "autonomous_queries": validated_queries or queries,
            "used_history_for_rewrite": used_history,
        }

    async def _node_retrieve_merge(self, state: RulesRAGState) -> dict[str, Any]:
        _track_stage("retrieve_merge")
        if state.get("decision") == "out_of_domain_cutoff":
            return {
                "retrieved_per_query": [],
                "evidence": None,
                "max_score": None,
            }
        queries = list(state.get("autonomous_queries", []))
        raw_query_for_filter = str(state.get("query", "")).strip()
        inferred_filter = (
            infer_rules_filter(raw_query_for_filter)
            if self.rules_search_tool is not None
            else None
        )
        broadened_flags: list[bool] = []
        bundle, per_query = await retrieve_and_merge(
            self.retriever,
            queries,
            threshold=self.score_threshold,
            per_query_k=self.per_query_k,
            total_k=self.total_k,
            timeout_seconds=self.retrieval_timeout_seconds,
            filters=inferred_filter,
            filter_source="inferred" if inferred_filter is not None else "explicit",
            broadened_out=broadened_flags,
        )
        broadened_fallback = bool(broadened_flags and broadened_flags[0])
        # Re-validate Qdrant bundle invariants
        qdrant_valid, qdrant_dropped, qdrant_dedup = validate_and_merge_evidence(
            bundle.items,
            threshold=self.score_threshold,
            total_k=self.total_k,
        )
        if qdrant_dropped > 0:
            evt = build_harness_event(
                event="harness_guardrail",
                failure_type="content",
                layer="runtime",
                reason="evidence_below_threshold",
                dropped_count=qdrant_dropped,
                session_key=state.get("session_key"),
            )
            logger.bind(**evt).info("rules_rag dropped invalid qdrant evidence")
        bundle = bundle.model_copy(
            update={
                "items": qdrant_valid,
                "max_score": max((float(item.score) for item in qdrant_valid), default=None),
                "dedup_removed": bundle.dedup_removed + qdrant_dedup,
            }
        )

        csv_planner_status: str | None = None
        if self.csv_tool is not None:
            raw_user_query = str(state.get("query", "")).strip()
            csv_query = raw_user_query or (queries[0] if queries else "").strip()
            if hasattr(self.csv_tool, "resolve_query_with_status"):
                csv_items, csv_status = await self.csv_tool.resolve_query_with_status(
                    self.llm_client,
                    csv_query,
                    inference_gate=self.inference_gate,
                    timeout_seconds=max(self.retrieval_timeout_seconds, 45.0),
                )
                csv_planner_status = getattr(self.csv_tool, "last_planner_status", None)
            else:
                csv_items = await self.csv_tool.resolve_query_with_llm(
                    self.llm_client,
                    csv_query,
                    inference_gate=self.inference_gate,
                    timeout_seconds=max(self.retrieval_timeout_seconds, 45.0),
                )
                csv_status = None
                csv_planner_status = "tool_called" if csv_items else "no_csv_needed"
            if csv_status == "unregistered_magic_type":
                return {
                    "retrieved_per_query": per_query,
                    "evidence": None,
                    "max_score": None,
                    "unregistered_magic_type": True,
                    "decision": "no_data_cutoff",
                    "response": UNREGISTERED_MAGIC_TYPE_MESSAGE,
                    "llm_invoked": False,
                    "sources": [],
                    "qdrant_chunks_used": len(bundle.items),
                    "csv_rows_used": 0,
                    "csv_planner_status": "unregistered_magic_type",
                }
            if csv_items:
                analytical_query = is_analytical_or_rules_query(csv_query)
                list_query = is_spell_list_query(csv_query)
                requested_limit = extract_spell_list_limit(csv_query) if list_query else None
                is_single_spell_csv = (
                    len(csv_items) == 1
                    and getattr(csv_items[0].payload, "tipo", None) == "hechizo"
                    and float(csv_items[0].score) >= 0.85
                    and not list_query
                    and not analytical_query
                )
                if is_single_spell_csv:
                    candidate_items = list(csv_items)
                    merged_cap = 1
                else:
                    existing_ids = {item.chunk_id for item in csv_items}
                    qdrant_tail = [item for item in bundle.items if item.chunk_id not in existing_ids]
                    if list_query and not analytical_query:
                        effective_cap = max(self.total_k, min(requested_limit or self.total_k, 15))
                        if len(csv_items) >= effective_cap or (requested_limit and len(csv_items) <= effective_cap):
                            merged_cap = effective_cap
                            candidate_items = list(csv_items)
                        else:
                            candidate_items = list(csv_items) + qdrant_tail
                            merged_cap = effective_cap
                    elif analytical_query and qdrant_tail:
                        reserved_qdrant = qdrant_tail[: min(len(qdrant_tail), max(2, self.total_k // 2))]
                        remaining_slots = max(0, self.total_k - len(reserved_qdrant))
                        candidate_items = list(csv_items)[:remaining_slots] + reserved_qdrant
                        merged_cap = self.total_k
                    else:
                        candidate_items = list(csv_items) + qdrant_tail
                        merged_cap = self.total_k

                merged_items, dropped, dedup_removed = validate_and_merge_evidence(
                    candidate_items,
                    threshold=self.score_threshold,
                    total_k=merged_cap,
                )
                if dropped > 0:
                    evt = build_harness_event(
                        event="harness_guardrail",
                        failure_type="content",
                        layer="runtime",
                        reason="evidence_below_threshold",
                        dropped_count=dropped,
                        session_key=state.get("session_key"),
                    )
                    logger.bind(**evt).info("rules_rag dropped merged CSV evidence below threshold")
                max_score = max((float(item.score) for item in merged_items), default=None)
                bundle = bundle.model_copy(
                    update={
                        "items": merged_items,
                        "total_k": merged_cap,
                        "max_score": max_score,
                        "dedup_removed": bundle.dedup_removed + dedup_removed,
                    }
                )
        final_items = list(bundle.items)
        csv_rows_used = sum(
            1 for item in final_items if str(getattr(item, "chunk_id", "")).startswith("mongodb_csv_")
        )
        qdrant_chunks_used = len(final_items) - csv_rows_used
        return {
            "retrieved_per_query": per_query,
            "evidence": bundle,
            "max_score": bundle.max_score,
            "qdrant_chunks_used": qdrant_chunks_used,
            "csv_rows_used": csv_rows_used,
            "csv_planner_status": csv_planner_status,
            "broadened_fallback": broadened_fallback,
        }

    async def _node_evidence_gate(self, state: RulesRAGState) -> dict[str, Any]:
        if state.get("unregistered_magic_type"):
            return {
                "has_sufficient_evidence": False,
                "decision": "no_data_cutoff",
                "response": UNREGISTERED_MAGIC_TYPE_MESSAGE,
                "llm_invoked": False,
                "sources": [],
            }
        if state.get("decision") == "out_of_domain_cutoff":
            return {
                "has_sufficient_evidence": False,
                "decision": "out_of_domain_cutoff",
                "response": state.get("response") or OUT_OF_DOMAIN_MESSAGE,
                "llm_invoked": False,
                "sources": [],
            }
        bundle = state.get("evidence")
        sufficient = bool(bundle is not None and evidence_gate(bundle))
        update: dict[str, Any] = {"has_sufficient_evidence": sufficient}
        if not sufficient:
            update.update(
                {
                    "decision": "no_data_cutoff",
                    "response": INSUFFICIENT_EVIDENCE_MESSAGE,
                    "llm_invoked": False,
                    "sources": [],
                }
            )
        return update

    async def _node_generate_draft(self, state: RulesRAGState) -> dict[str, Any]:
        bundle = state.get("evidence")
        items = list(bundle.items) if bundle is not None else []
        attempts = int(state.get("attempts", 0)) + 1
        query = state.get("query", "")
        deterministic_spell = try_format_spell_response(query, items)
        if deterministic_spell is not None:
            return {
                "draft": deterministic_spell,
                "attempts": attempts,
                "llm_invoked": False,
                "deterministic_spell_formatted": True,
            }
        _track_stage("generate_draft", llm_invoked=True)
        if self.math_tool is not None and has_math_signal(query):
            supports_tools = callable(getattr(self.llm_client, "generate_with_tools", None))
            if supports_tools:
                from dmai_agent.graph.rules_rag.generation import _strip_latex_math, truncate_answer
                from dmai_agent.graph.rules_rag.prompts import build_generation_user_prompt

                prompt = build_generation_user_prompt(
                    query,
                    items,
                    context_max_chars=self.context_max_chars,
                )

                async def _math_executor(
                    name: str,
                    arguments: dict[str, Any],
                    *,
                    tool_call_id: str | None = None,
                ) -> str:
                    _ = tool_call_id
                    if name == "math_eval":
                        return await self.math_tool.execute(arguments)
                    return '{"error": "unknown_tool"}'

                try:
                    raw = await call_llm_generate_with_tools(
                        self.llm_client,
                        GENERATION_SYSTEM_PROMPT + _MATH_SYSTEM_PROMPT_SUFFIX,
                        prompt,
                        tools=self.math_tool.get_tool_definitions(),
                        tool_executor=_math_executor,
                        max_tool_rounds=3,
                        temperature=0.1,
                        think=False,
                        options={"num_predict": self.draft_num_predict, "repeat_penalty": 1.08},
                    )
                    draft = truncate_answer(_strip_latex_math(str(raw)), self.max_answer_chars)
                    return {
                        "draft": draft,
                        "attempts": attempts,
                        "llm_invoked": True,
                        "deterministic_spell_formatted": False,
                    }
                except Exception as exc:  # noqa: BLE001 - fall back to standard draft
                    logger.warning(f"math_eval tool-calling fallback to standard draft: {exc}")

        draft = await generate_draft(
            self.llm_client,
            query,
            items,
            inference_gate=self.inference_gate,
            timeout_seconds=self.generation_timeout_seconds,
            max_answer_chars=self.max_answer_chars,
            context_max_chars=self.context_max_chars,
            num_predict=self.draft_num_predict,
        )
        return {
            "draft": draft,
            "attempts": attempts,
            "llm_invoked": True,
            "deterministic_spell_formatted": False,
        }

    async def _node_fidelity_verify(self, state: RulesRAGState) -> dict[str, Any]:
        if state.get("deterministic_spell_formatted"):
            verdict = FidelityVerdict(
                supported=True,
                unsupported_claims=[],
                notes="Deterministic spell formatter",
            )
            return {"fidelity": verdict, "unsupported_claims": []}
        bundle = state.get("evidence")
        items = list(bundle.items) if bundle is not None else []
        _track_stage("fidelity_verify", llm_invoked=True)
        verdict = await verify_fidelity(
            self.llm_client,
            state.get("query", ""),
            items,
            state.get("draft", ""),
            inference_gate=self.inference_gate,
            timeout_seconds=self.verify_timeout_seconds,
            context_max_chars=self.context_max_chars,
            num_predict=self.fidelity_num_predict,
        )
        update: dict[str, Any] = {
            "fidelity": verdict,
            "unsupported_claims": list(verdict.unsupported_claims),
        }
        if verdict.supported:
            update.update(
                {
                    "decision": "llm_generated",
                    "response": self._sources_safe_response(
                        state.get("draft", ""),
                        session_key=state.get("session_key"),
                        query=state.get("query"),
                    ),
                }
            )
        elif int(state.get("attempts", 0)) >= self.max_generation_attempts:
            update.update(
                {
                    "decision": "no_data_cutoff",
                    "response": INSUFFICIENT_EVIDENCE_MESSAGE,
                }
            )
        return update

    async def _node_regenerate_once(self, state: RulesRAGState) -> dict[str, Any]:
        bundle = state.get("evidence")
        items = list(bundle.items) if bundle is not None else []
        _track_stage("regenerate_once", llm_invoked=True)
        draft = await regenerate_once(
            self.llm_client,
            state.get("query", ""),
            items,
            list(state.get("unsupported_claims", [])),
            inference_gate=self.inference_gate,
            timeout_seconds=self.generation_timeout_seconds,
            max_answer_chars=self.max_answer_chars,
            context_max_chars=self.context_max_chars,
            num_predict=self.draft_num_predict,
        )
        return {
            "draft": draft,
            "attempts": int(state.get("attempts", 0)) + 1,
            "llm_invoked": True,
        }

    async def _node_respond_verified(self, state: RulesRAGState) -> dict[str, Any]:
        bundle = state.get("evidence")
        sources: list[str] = []
        seen: set[str] = set()
        if bundle is not None:
            for item in bundle.items:
                fuente = item.payload.fuente.strip()
                if fuente and fuente not in seen:
                    seen.add(fuente)
                    sources.append(fuente)
        response_text = self._sources_safe_response(
            state.get("draft", ""),
            session_key=state.get("session_key"),
        )
        response_text = _apply_csv_restriction_notice(
            str(state.get("query", "")),
            response_text,
            int(state.get("csv_rows_used", 0) or 0),
        )
        if state.get("broadened_fallback"):
            note = (
                "\n\n*Nota: No hubo coincidencias exactas con el filtro inferido; "
                "se amplió la búsqueda una vez sin filtros para incluir resultados relacionados.*"
            )
            response_text = response_text + note
        return self._validated_result(
            state,
            decision="llm_generated",
            response=response_text,
            sources=sources,
        )

    async def _node_respond_insufficient(self, state: RulesRAGState) -> dict[str, Any]:
        return self._validated_result(
            state,
            decision="no_data_cutoff",
            response=INSUFFICIENT_EVIDENCE_MESSAGE,
            sources=[],
        )

    # --------------------------------------------------------------- routing
    @staticmethod
    def _route_after_domain(state: RulesRAGState) -> Literal["accept", "cutoff", "catalog"]:
        if state.get("catalog_short_circuit"):
            return "catalog"
        domain = state.get("domain")
        return "accept" if domain is not None and domain.accepted else "cutoff"

    @staticmethod
    def _route_after_gate(state: RulesRAGState) -> Literal["generate", "cutoff"]:
        return "generate" if bool(state.get("has_sufficient_evidence")) else "cutoff"

    def _route_after_fidelity(
        self, state: RulesRAGState
    ) -> Literal["verified", "retry", "insufficient"]:
        verdict = state.get("fidelity")
        if verdict is not None and verdict.supported:
            return "verified"
        if int(state.get("attempts", 0)) < self.max_generation_attempts:
            return "retry"
        return "insufficient"

    # --------------------------------------------------------------- helpers
    @staticmethod
    def _sources_safe_response(
        draft: str,
        *,
        session_key: str | None = None,
        query: str | None = None,
    ) -> str:
        result = verify_output(
            draft or "",
            system_prompts=(
                GENERATION_SYSTEM_PROMPT,
                STRICT_REGENERATION_SYSTEM_PROMPT,
                QUERY_CONSTRUCTION_SYSTEM_PROMPT,
                FIDELITY_SYSTEM_PROMPT,
            ),
            query=query,
        )
        if result.action == "blocked":
            evt = build_harness_event(
                event="harness_guardrail",
                failure_type=result.failure_type or "security",
                layer="output",
                reason=",".join(result.blocked_reasons) or "output_blocked",
                session_key=session_key,
            )
            logger.bind(**evt).warning(
                "rules_rag blocked response via output_guard: reasons={}",
                result.blocked_reasons,
            )
        return result.final_text.strip()

    def _result_payload(
        self,
        state: dict[str, Any],
        *,
        decision: str | None = None,
        response: str | None = None,
        sources: list[str] | None = None,
        error_code: str | None = None,
    ) -> dict[str, Any]:
        """Project internal state to the exact RulesRAGResult contract (extra=forbid)."""
        bundle = state.get("evidence")
        evidence_count = (
            len(bundle.items)
            if bundle is not None
            else int(state.get("evidence_count", 0) or 0)
        )
        max_score = state.get("max_score")
        if max_score is None and bundle is not None:
            max_score = bundle.max_score
        return {
            "session_key": str(state.get("session_key", "")),
            "response": str(
                response
                if response is not None
                else state.get("response") or TEMPORARY_UNAVAILABLE_MESSAGE
            ),
            "decision": (
                decision
                if decision is not None
                else state.get("decision") or "temporary_unavailable"
            ),
            "sources": list(sources if sources is not None else state.get("sources", [])),
            "max_score": max_score,
            "llm_invoked": bool(state.get("llm_invoked", False)),
            "attempts": int(state.get("attempts", 0) or 0),
            "autonomous_queries": list(state.get("autonomous_queries", []) or []),
            "evidence_count": evidence_count,
            "error_code": error_code if error_code is not None else state.get("error_code"),
        }

    def _validated_result(self, state: dict[str, Any], **overrides: Any) -> dict[str, Any]:
        return RulesRAGResult.model_validate(self._result_payload(state, **overrides)).model_dump()

    def _prepare_input(self, state: RulesRAGState | dict[str, Any]) -> dict[str, Any]:
        """Validate and normalize the only inputs the subgraph accepts (T080)."""
        if not isinstance(state, dict):
            raise ValueError("El estado de entrada debe ser un objeto.")

        raw_session_key = state.get("session_key")
        if not isinstance(raw_session_key, str):
            raise ValueError("session_key debe ser una cadena.")
        session_key = raw_session_key.strip()
        if not SESSION_KEY_PATTERN.match(session_key):
            raise ValueError("session_key no cumple el patrón permitido.")

        raw_query = state.get("query")
        if not isinstance(raw_query, str):
            raise ValueError("query debe ser una cadena.")
        query = raw_query.strip()
        if not query or len(query) > MAX_STATE_QUERY_CHARS:
            raise ValueError("query debe contener entre 1 y 4000 caracteres.")

        history = _coerce_clean_history(state.get("history"))
        return {
            "session_key": session_key,
            "query": query,
            "history": history[-self.history_turns :],
            "attempts": 0,
            "llm_invoked": False,
            "sources": [],
        }

    # ------------------------------------------------------------ public API
    async def ainvoke(self, state: RulesRAGState | dict[str, Any]) -> dict[str, Any]:
        """Execute the subgraph; any failure maps deterministically to FR-020."""
        start = time.perf_counter()
        timing, timing_token = begin_inference_timing()
        tracker: dict[str, Any] = {"active_node": None, "llm_invoked": False}
        tracker_token = _INVOCATION_TRACKER.set(tracker)
        session_key = ""
        try:
            try:
                initial = self._prepare_input(state)
                session_key = initial["session_key"]
            except (TypeError, ValueError):
                logger.bind(
                    event="rules_rag",
                    session_key="",
                    decision="temporary_unavailable",
                    error_code="invalid_input",
                ).warning("rules_rag invalid input")
                invalid_state = {
                    "session_key": "",
                    "response": TEMPORARY_UNAVAILABLE_MESSAGE,
                    "decision": "temporary_unavailable",
                    "sources": [],
                    "attempts": 0,
                    "llm_invoked": False,
                    "error_code": "invalid_input",
                }
                return self._validated_result(invalid_state)

            try:
                result = await self.graph.ainvoke(initial)
            except Exception as exc:  # noqa: BLE001 - fail-closed boundary
                error_code = (
                    exc.error_code
                    if isinstance(exc, RulesRAGUnavailableError)
                    else "internal_error"
                )
                active_node = tracker.get("active_node")
                llm_invoked = bool(tracker.get("llm_invoked", False)) or bool(
                    initial.get("llm_invoked", False)
                )
                logger.bind(
                    event="rules_rag",
                    session_key=session_key,
                    decision="temporary_unavailable",
                    error_code=error_code,
                    active_node=active_node,
                    llm_invoked=llm_invoked,
                ).warning("rules_rag unavailable")
                result = {
                    **initial,
                    "decision": "temporary_unavailable",
                    "response": TEMPORARY_UNAVAILABLE_MESSAGE,
                    "sources": [],
                    "llm_invoked": llm_invoked,
                    "error_code": error_code,
                }
        finally:
            _INVOCATION_TRACKER.reset(tracker_token)
            end_inference_timing(timing_token)

        validated = self._validated_result(result)
        guard_result = verify_output(
            validated.get("response", ""),
            system_prompts=(
                GENERATION_SYSTEM_PROMPT,
                STRICT_REGENERATION_SYSTEM_PROMPT,
                QUERY_CONSTRUCTION_SYSTEM_PROMPT,
                FIDELITY_SYSTEM_PROMPT,
            ),
            query=str(result.get("query") or state.get("query") or ""),
        )
        if guard_result.action != "allow":
            validated["response"] = guard_result.final_text
            reasons = guard_result.blocked_reasons or guard_result.redacted_reasons
            evt = build_harness_event(
                event="harness_guardrail",
                failure_type=guard_result.failure_type or "security",
                layer="output_verifier",
                reason=",".join(reasons) if reasons else "output_sanitized",
                session_key=session_key,
            )
            logger.bind(**evt).warning("rules_rag output verifier intervened")
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        bundle = result.get("evidence")
        logger.bind(
            event="rules_rag",
            prompt_version=PROMPT_VERSION,
            session_key=session_key,
            decision=validated.get("decision"),
            error_code=validated.get("error_code"),
            domain_reason=getattr(result.get("domain"), "reason_code", None),
            n_queries=len(validated.get("autonomous_queries", [])),
            queries_used=validated.get("autonomous_queries", []),
            used_history_for_rewrite=bool(result.get("used_history_for_rewrite", False)),
            retrieval_scores=[
                round(float(item.score), 6)
                for group in result.get("retrieved_per_query", [])
                for item in group
            ],
            evaluated_scores=[
                round(float(item.score), 6)
                for group in result.get("retrieved_per_query", [])
                for item in group
            ],
            score_threshold=self.score_threshold,
            max_score=validated.get("max_score"),
            merged_count=validated.get("evidence_count", 0),
            dedup_removed=getattr(bundle, "dedup_removed", 0),
            evidence_count=validated.get("evidence_count", 0),
            sources=validated.get("sources", []),
            qdrant_chunks_used=int(result.get("qdrant_chunks_used", 0)),
            csv_rows_used=int(result.get("csv_rows_used", 0)),
            csv_planner_status=result.get("csv_planner_status"),
            evidence_budget_chunks=(
                summarize_evidence_budget(
                    bundle.items,
                    self.context_max_chars,
                    query=str(result.get("query", "")),
                )
                if bundle is not None and bundle.items
                else []
            ),
            attempts=validated.get("attempts", 0),
            supported=getattr(result.get("fidelity"), "supported", None),
            unsupported_count=len(result.get("unsupported_claims", [])),
            unsupported_claims_preview=(
                _sanitize_unsupported_claims_preview(result.get("unsupported_claims", []))
                if getattr(result.get("fidelity"), "supported", None) is False
                else []
            ),
            deterministic_spell_formatted=bool(result.get("deterministic_spell_formatted", False)),
            llm_invoked=bool(validated.get("llm_invoked", False)),
            queue_wait_ms=round(timing["queue_wait_ms"], 2),
            generation_ms=round(timing["generation_ms"], 2),
            latency_ms=latency_ms,
        ).info("rules_rag")
        return validated


_UNSUPPORTED_PREVIEW_MAX_ITEMS = 3
_UNSUPPORTED_PREVIEW_MAX_CHARS = 200


def _sanitize_unsupported_claims_preview(
    claims: Sequence[Any],
    *,
    max_items: int = _UNSUPPORTED_PREVIEW_MAX_ITEMS,
    max_chars: int = _UNSUPPORTED_PREVIEW_MAX_CHARS,
) -> list[dict[str, str]]:
    """Return a bounded, whitespace-collapsed preview of unsupported claims for logging."""
    previews: list[dict[str, str]] = []
    for item in list(claims or [])[:max_items]:
        raw_claim = item.get("claim") if isinstance(item, dict) else getattr(item, "claim", None)
        raw_reason = item.get("reason") if isinstance(item, dict) else getattr(item, "reason", None)
        c_text = " ".join(str(raw_claim or "").split())
        r_text = " ".join(str(raw_reason or "").split())
        if len(c_text) > max_chars:
            c_text = c_text[:max_chars] + "…"
        if len(r_text) > max_chars:
            r_text = r_text[:max_chars] + "…"
        previews.append({"claim": c_text, "reason": r_text})
    return previews


def build_rules_rag_subgraph(
    llm_client: Any,
    retriever: Any,
    *,
    rules_search_tool: Any | None = None,
    catalog_info_tool: Any | None = None,
    math_tool: Any | None = None,
    **kwargs: Any,
) -> RulesRAGSubgraph:
    """Factory used by the top-level router and by tests."""
    return RulesRAGSubgraph(
        llm_client=llm_client,
        retriever=retriever,
        rules_search_tool=rules_search_tool,
        catalog_info_tool=catalog_info_tool,
        math_tool=math_tool,
        **kwargs,
    )


__all__ = ["RulesRAGSubgraph", "build_rules_rag_subgraph"]
