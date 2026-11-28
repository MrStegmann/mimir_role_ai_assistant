"""LangGraph AgentGraphState TypedDict definition per data-model.md."""

from __future__ import annotations

from typing import Literal, TypedDict

from dmai_agent.persistence.schemas import CharacterSheet, ConversationTurn
from dmai_agent.rag.schemas import SearchResult

IntentType = Literal["greeting_help", "out_of_domain", "character_creation", "rules_query"]
DecisionType = Literal[
    "help_template",
    "out_of_domain_cutoff",
    "no_data_cutoff",
    "llm_generated",
    "llm_timeout_fallback",
    "sheet_action",
    "system_busy",
]


class AgentGraphState(TypedDict, total=False):
    """TypedDict representing state across the deterministic Tool-First LangGraph workflow."""

    session_key: str
    query: str
    intent: IntentType
    history: list[ConversationTurn]
    character_sheet: CharacterSheet | None
    pending_reset_confirmation: bool
    retrieved_docs: list[SearchResult]
    valid_docs: list[SearchResult]
    evaluated_scores: list[float]
    max_score: float | None
    sources: list[str]
    decision: DecisionType
    response: str
    llm_invoked: bool
    persistence_available: bool
    next_suggested_step: str | None
    queue_wait_ms: float | None
    generation_ms: float | None
    latency_ms: float | None
    retrieval_scores: list[float]
    guardrail_triggered: bool
    generation_timeout_budget_ms: float | None
    queue_timeout_budget_ms: float | None
    generation_timeout_ratio: float | None
    queue_timeout_ratio: float | None
    timeout_risk: Literal["ok", "warning", "critical"]
