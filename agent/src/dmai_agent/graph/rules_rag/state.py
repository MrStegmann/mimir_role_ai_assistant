"""LangGraph state for the rules/lore RAG subgraph (data-model.md §1)."""

from __future__ import annotations

from typing import TypedDict

from dmai_agent.graph.rules_rag.schemas import (
    CleanTurn,
    DomainDecision,
    EvidenceBundle,
    FidelityVerdict,
    RulesRAGDecision,
    UnsupportedClaim,
)


class RulesRAGState(TypedDict, total=False):
    """Fresh per-invocation state; never persisted, strictly isolated by session_key."""

    session_key: str
    query: str
    history: list[CleanTurn]
    domain: DomainDecision
    autonomous_queries: list[str]
    used_history_for_rewrite: bool
    retrieved_per_query: list[list]
    evidence: EvidenceBundle
    has_sufficient_evidence: bool
    attempts: int
    draft: str
    fidelity: FidelityVerdict
    unsupported_claims: list[UnsupportedClaim]
    decision: RulesRAGDecision
    response: str
    sources: list[str]
    max_score: float | None
    llm_invoked: bool
    deterministic_spell_formatted: bool
    unregistered_magic_type: bool
    qdrant_chunks_used: int
    csv_rows_used: int
    csv_planner_status: str | None
    broadened_fallback: bool
    catalog_short_circuit: bool
    error_code: str | None


__all__ = ["RulesRAGState"]
