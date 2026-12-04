"""Deterministic LangGraph subgraph for rules/lore queries (FR-001…FR-020)."""

from __future__ import annotations

import time
from typing import Any, Literal

from langgraph.graph import END, START, StateGraph
from loguru import logger

from dmai_agent.concurrency.inference_gate import InferenceGate
from dmai_agent.graph.rules_rag.domain_filter import RulesDomainFilter
from dmai_agent.graph.rules_rag.errors import RulesRAGUnavailableError
from dmai_agent.graph.rules_rag.fidelity import verify_fidelity
from dmai_agent.graph.rules_rag.generation import generate_draft, regenerate_once
from dmai_agent.graph.rules_rag.messages import (
    INSUFFICIENT_EVIDENCE_MESSAGE,
    OUT_OF_DOMAIN_MESSAGE,
    TEMPORARY_UNAVAILABLE_MESSAGE,
)
from dmai_agent.graph.rules_rag.query_rewriting import construct_autonomous_queries
from dmai_agent.graph.rules_rag.retrieval import evidence_gate, retrieve_and_merge
from dmai_agent.graph.rules_rag.schemas import CleanTurn
from dmai_agent.graph.rules_rag.state import RulesRAGState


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
            clean.append(CleanTurn(role=role, content=text.strip()))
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
        rewrite_timeout_seconds: float = 8.0,
        verify_timeout_seconds: float = 20.0,
        retrieval_timeout_seconds: float = 15.0,
        generation_timeout_seconds: float = 90.0,
        domain_filter: RulesDomainFilter | None = None,
    ) -> None:
        self.llm_client = llm_client
        self.retriever = retriever
        self.inference_gate = inference_gate
        self.history_turns = max(2, min(int(history_turns), 4))
        self.score_threshold = float(score_threshold)
        self.per_query_k = int(per_query_k)
        self.total_k = int(total_k)
        self.max_generation_attempts = max(1, min(int(max_generation_attempts), 2))
        self.max_answer_chars = int(max_answer_chars)
        self.rewrite_timeout_seconds = float(rewrite_timeout_seconds)
        self.verify_timeout_seconds = float(verify_timeout_seconds)
        self.retrieval_timeout_seconds = float(retrieval_timeout_seconds)
        self.generation_timeout_seconds = float(generation_timeout_seconds)
        self.domain_filter = domain_filter or RulesDomainFilter()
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
            {"accept": "query_construction", "cutoff": END},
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
        decision = self.domain_filter.classify(state.get("query", ""))
        history = _coerce_clean_history(state.get("history"))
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

    async def _node_query_construction(self, state: RulesRAGState) -> dict[str, Any]:
        queries, used_history = await construct_autonomous_queries(
            self.llm_client,
            state.get("query", ""),
            state.get("history", []),
            inference_gate=self.inference_gate,
            timeout_seconds=self.rewrite_timeout_seconds,
        )
        return {
            "autonomous_queries": queries,
            "used_history_for_rewrite": used_history,
        }

    async def _node_retrieve_merge(self, state: RulesRAGState) -> dict[str, Any]:
        queries = list(state.get("autonomous_queries", []))
        bundle, per_query = await retrieve_and_merge(
            self.retriever,
            queries,
            threshold=self.score_threshold,
            per_query_k=self.per_query_k,
            total_k=self.total_k,
            timeout_seconds=self.retrieval_timeout_seconds,
        )
        return {
            "retrieved_per_query": per_query,
            "evidence": bundle,
            "max_score": bundle.max_score,
        }

    async def _node_evidence_gate(self, state: RulesRAGState) -> dict[str, Any]:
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
        draft = await generate_draft(
            self.llm_client,
            state.get("query", ""),
            items,
            inference_gate=self.inference_gate,
            timeout_seconds=self.generation_timeout_seconds,
            max_answer_chars=self.max_answer_chars,
        )
        return {"draft": draft, "attempts": attempts, "llm_invoked": True}

    async def _node_fidelity_verify(self, state: RulesRAGState) -> dict[str, Any]:
        bundle = state.get("evidence")
        items = list(bundle.items) if bundle is not None else []
        verdict = await verify_fidelity(
            self.llm_client,
            state.get("query", ""),
            items,
            state.get("draft", ""),
            inference_gate=self.inference_gate,
            timeout_seconds=self.verify_timeout_seconds,
        )
        update: dict[str, Any] = {
            "fidelity": verdict,
            "unsupported_claims": list(verdict.unsupported_claims),
        }
        if verdict.supported:
            update.update(
                {
                    "decision": "llm_generated",
                    "response": self._sources_safe_response(state.get("draft", "")),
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
        draft = await regenerate_once(
            self.llm_client,
            state.get("query", ""),
            items,
            list(state.get("unsupported_claims", [])),
            inference_gate=self.inference_gate,
            timeout_seconds=self.generation_timeout_seconds,
            max_answer_chars=self.max_answer_chars,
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
        return {
            "decision": "llm_generated",
            "response": self._sources_safe_response(state.get("draft", "")),
            "sources": sources,
            "max_score": bundle.max_score if bundle is not None else None,
            "evidence_count": len(bundle.items) if bundle is not None else 0,
        }

    async def _node_respond_insufficient(self, state: RulesRAGState) -> dict[str, Any]:
        return {
            "decision": "no_data_cutoff",
            "response": INSUFFICIENT_EVIDENCE_MESSAGE,
            "sources": [],
        }

    # --------------------------------------------------------------- routing
    @staticmethod
    def _route_after_domain(state: RulesRAGState) -> Literal["accept", "cutoff"]:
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
    def _sources_safe_response(draft: str) -> str:
        text = (draft or "").strip()
        if "Fuentes del manual:" in text:
            text = text.split("Fuentes del manual:", 1)[0].rstrip()
        return text

    # ------------------------------------------------------------ public API
    async def ainvoke(self, state: RulesRAGState | dict[str, Any]) -> dict[str, Any]:
        """Execute the subgraph; any failure maps deterministically to FR-020."""
        start = time.perf_counter()
        initial: dict[str, Any] = dict(state or {})
        session_key = str(initial.get("session_key", ""))
        initial.setdefault("history", [])
        initial.setdefault("attempts", 0)
        initial.setdefault("llm_invoked", False)
        initial.setdefault("sources", [])
        try:
            result = await self.graph.ainvoke(initial)
        except Exception as exc:  # noqa: BLE001 - fail-closed boundary
            error_code = (
                exc.error_code
                if isinstance(exc, RulesRAGUnavailableError)
                else "internal_error"
            )
            logger.bind(
                event="rules_rag",
                session_key=session_key,
                decision="temporary_unavailable",
                error_code=error_code,
            ).warning("rules_rag unavailable")
            result = {
                **initial,
                "decision": "temporary_unavailable",
                "response": TEMPORARY_UNAVAILABLE_MESSAGE,
                "sources": [],
                "llm_invoked": bool(initial.get("llm_invoked", False)),
                "error_code": error_code,
            }
        result.setdefault("decision", "temporary_unavailable")
        result.setdefault("response", TEMPORARY_UNAVAILABLE_MESSAGE)
        result.setdefault("sources", [])
        result.setdefault("max_score", None)
        result.setdefault("llm_invoked", False)
        result.setdefault("attempts", 0)
        result.setdefault("autonomous_queries", [])
        bundle = result.get("evidence")
        result["evidence_count"] = len(bundle.items) if bundle is not None else 0
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        logger.bind(
            event="rules_rag",
            session_key=session_key,
            decision=result.get("decision"),
            error_code=result.get("error_code"),
            domain_reason=getattr(result.get("domain"), "reason_code", None),
            n_queries=len(result.get("autonomous_queries", [])),
            queries_used=result.get("autonomous_queries", []),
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
            max_score=result.get("max_score"),
            merged_count=len(bundle.items) if bundle is not None else 0,
            dedup_removed=getattr(bundle, "dedup_removed", 0),
            evidence_count=result["evidence_count"],
            attempts=result.get("attempts", 0),
            supported=getattr(result.get("fidelity"), "supported", None),
            unsupported_count=len(result.get("unsupported_claims", [])),
            llm_invoked=bool(result.get("llm_invoked", False)),
            queue_wait_ms=0.0,
            generation_ms=latency_ms,
            latency_ms=latency_ms,
        ).info("rules_rag")
        return result


def build_rules_rag_subgraph(
    llm_client: Any,
    retriever: Any,
    **kwargs: Any,
) -> RulesRAGSubgraph:
    """Factory used by the top-level router and by tests."""
    return RulesRAGSubgraph(llm_client=llm_client, retriever=retriever, **kwargs)


__all__ = ["RulesRAGSubgraph", "build_rules_rag_subgraph"]
