"""Metadata-only structured query log record builder for agent turns (US4 - T028)."""

from __future__ import annotations

from typing import Any, Literal, Sequence

GUARDRAIL_DECISIONS = frozenset({"no_data_cutoff", "out_of_domain_cutoff"})
TIMEOUT_CUTOFF_DECISIONS = frozenset({"llm_timeout_fallback", "system_busy"})

TIMEOUT_WARNING_RATIO = 0.70
TIMEOUT_CRITICAL_RATIO = 0.85

TimeoutRiskLevel = Literal["ok", "warning", "critical"]
FailureType = Literal["structural", "content", "security", "validation"]
HarnessLayer = Literal["input", "tool_guard", "output_verifier", "runtime"]


def build_harness_event(
    *,
    event: str = "harness_guardrail",
    layer: HarnessLayer,
    reason: str,
    failure_type: FailureType | None = None,
    tool_call_id: str | None = None,
    latency_ms: float | None = None,
    queue_wait_ms: float | None = None,
    generation_ms: float | None = None,
    retrieval_scores: Sequence[float] | None = None,
    timeout_risk: TimeoutRiskLevel = "ok",
    session_key: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Build a metadata-only HarnessEvent dict without raw queries, prompts, secrets, or PII."""
    record: dict[str, Any] = {
        "event": str(event),
        "failure_type": failure_type,
        "layer": layer,
        "reason": str(reason),
        "tool_call_id": str(tool_call_id) if tool_call_id else None,
        "latency_ms": round(float(latency_ms), 2) if latency_ms is not None else None,
        "queue_wait_ms": round(float(queue_wait_ms), 2) if queue_wait_ms is not None else None,
        "generation_ms": round(float(generation_ms), 2) if generation_ms is not None else None,
        "retrieval_scores": [round(float(s), 6) for s in (retrieval_scores or [])],
        "timeout_risk": timeout_risk,
    }
    if session_key is not None:
        record["session_key"] = str(session_key)
    for key, value in extra.items():
        if key not in record:
            record[key] = value
    return record


def derive_query_source(session_key: str) -> Literal["discord", "admin"]:
    """Derive query source ('discord' or 'admin') from session_key prefix."""
    cleaned = (session_key or "").strip().lower()
    if cleaned.startswith("discord:"):
        return "discord"
    return "admin"


def evaluate_timeout_proximity(
    *,
    decision: str | None,
    generation_ms: float | None = None,
    queue_wait_ms: float | None = None,
    generation_timeout_seconds: float | None = 90.0,
    queue_timeout_seconds: float | None = 60.0,
) -> dict[str, Any]:
    """Compute timeout budgets (ms), utilization ratios, and risk level ('ok', 'warning', 'critical')."""
    resolved_decision = str(decision or "no_data_cutoff")

    gen_budget_ms = (
        round(float(generation_timeout_seconds) * 1000.0, 2)
        if generation_timeout_seconds is not None and generation_timeout_seconds > 0
        else None
    )
    queue_budget_ms = (
        round(float(queue_timeout_seconds) * 1000.0, 2)
        if queue_timeout_seconds is not None and queue_timeout_seconds > 0
        else None
    )

    gen_ratio: float | None = None
    if generation_ms is not None and gen_budget_ms is not None and gen_budget_ms > 0:
        gen_ratio = round(float(generation_ms) / gen_budget_ms, 4)

    queue_ratio: float | None = None
    if queue_wait_ms is not None and queue_budget_ms is not None and queue_budget_ms > 0:
        queue_ratio = round(float(queue_wait_ms) / queue_budget_ms, 4)

    max_ratio = max(
        (r for r in (gen_ratio, queue_ratio) if r is not None),
        default=0.0,
    )

    if resolved_decision in TIMEOUT_CUTOFF_DECISIONS or max_ratio >= TIMEOUT_CRITICAL_RATIO:
        risk: TimeoutRiskLevel = "critical"
    elif max_ratio >= TIMEOUT_WARNING_RATIO:
        risk = "warning"
    else:
        risk = "ok"

    return {
        "generation_timeout_budget_ms": gen_budget_ms,
        "queue_timeout_budget_ms": queue_budget_ms,
        "generation_timeout_ratio": gen_ratio,
        "queue_timeout_ratio": queue_ratio,
        "timeout_risk": risk,
    }


def build_query_record(
    *,
    session_key: str,
    latency_ms: float,
    retrieval_scores: Sequence[float] | None,
    decision: str | None,
    intent: str | None = None,
    sources: Sequence[str] | None = None,
    llm_invoked: bool | None = None,
    persistence_available: bool | None = None,
    queue_wait_ms: float | None = None,
    generation_ms: float | None = None,
    generation_timeout_seconds: float | None = None,
    queue_timeout_seconds: float | None = None,
) -> dict[str, Any]:
    """Build metadata-only QueryLogRecord dict (never includes query text, response text, URIs, or credentials)."""
    resolved_decision = str(decision or "no_data_cutoff")
    scores_list = [round(float(s), 6) for s in (retrieval_scores or [])]
    guardrail_triggered = resolved_decision in GUARDRAIL_DECISIONS

    record: dict[str, Any] = {
        "event": "agent_query",
        "source": derive_query_source(session_key),
        "session_key": session_key,
        "latency_ms": round(float(latency_ms), 2),
        "retrieval_scores": scores_list,
        "guardrail_triggered": guardrail_triggered,
        "decision": resolved_decision,
        "queue_wait_ms": round(float(queue_wait_ms), 2) if queue_wait_ms is not None else None,
    }

    if intent is not None:
        record["intent"] = str(intent)
        record["evaluated_scores"] = scores_list
    if sources is not None:
        record["sources"] = [str(s) for s in sources]
    if llm_invoked is not None:
        record["llm_invoked"] = bool(llm_invoked)
    if persistence_available is not None:
        record["persistence_available"] = bool(persistence_available)

    if generation_ms is not None:
        record["generation_ms"] = round(float(generation_ms), 2)

    if generation_timeout_seconds is not None or queue_timeout_seconds is not None:
        proximity = evaluate_timeout_proximity(
            decision=resolved_decision,
            generation_ms=generation_ms,
            queue_wait_ms=queue_wait_ms,
            generation_timeout_seconds=generation_timeout_seconds,
            queue_timeout_seconds=queue_timeout_seconds,
        )
        record.update(proximity)

    return record
