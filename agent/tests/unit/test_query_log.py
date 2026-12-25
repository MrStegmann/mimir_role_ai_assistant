"""Unit tests for structured query logging, metadata-only fields, redaction filter, and LOG_LEVEL volume (T026)."""

from __future__ import annotations

import json

from loguru import logger

from dmai_agent.graph.workflow import AgentWorkflow
from dmai_agent.observability.logging_setup import configure_logging
from dmai_agent.observability.query_log import build_query_record, evaluate_timeout_proximity
from dmai_agent.rag.schemas import SearchResult
from tests.conftest import DeterministicFakeLLMClient, FakeHybridRetriever


def test_build_query_record_derives_source_and_guardrail_flags() -> None:
    """build_query_record sets source from session_key prefix and guardrail_triggered for cutoff decisions."""
    rec_discord = build_query_record(
        session_key="discord:thread:12345",
        latency_ms=42.567,
        retrieval_scores=[0.0321, 0.021],
        decision="llm_generated",
        queue_wait_ms=1.234,
    )
    assert rec_discord == {
        "event": "agent_query",
        "source": "discord",
        "session_key": "discord:thread:12345",
        "latency_ms": 42.57,
        "retrieval_scores": [0.0321, 0.021],
        "guardrail_triggered": False,
        "decision": "llm_generated",
        "queue_wait_ms": 1.23,
    }

    rec_admin_nodata = build_query_record(
        session_key="admin:sess-99",
        latency_ms=12.0,
        retrieval_scores=[0.001],
        decision="no_data_cutoff",
        queue_wait_ms=None,
    )
    assert rec_admin_nodata["source"] == "admin"
    assert rec_admin_nodata["guardrail_triggered"] is True
    assert rec_admin_nodata["queue_wait_ms"] is None

    rec_ood = build_query_record(
        session_key="discord:dm:777",
        latency_ms=3.1,
        retrieval_scores=[],
        decision="out_of_domain_cutoff",
    )
    assert rec_ood["source"] == "discord"
    assert rec_ood["guardrail_triggered"] is True


def test_evaluate_timeout_proximity_detects_warning_and_critical_thresholds() -> None:
    """evaluate_timeout_proximity flags warning (>=70%) and critical (>=85% or timeout decision) against 90s/60s budgets."""
    ok_prox = evaluate_timeout_proximity(
        decision="llm_generated",
        generation_ms=18_000.0,
        queue_wait_ms=3_000.0,
        generation_timeout_seconds=90.0,
        queue_timeout_seconds=60.0,
    )
    assert ok_prox["timeout_risk"] == "ok"
    assert ok_prox["generation_timeout_budget_ms"] == 90_000.0
    assert ok_prox["queue_timeout_budget_ms"] == 60_000.0
    assert ok_prox["generation_timeout_ratio"] == 0.2
    assert ok_prox["queue_timeout_ratio"] == 0.05

    warn_gen = evaluate_timeout_proximity(
        decision="llm_generated",
        generation_ms=67_500.0,  # 75% of 90s
        queue_wait_ms=1_200.0,
        generation_timeout_seconds=90.0,
        queue_timeout_seconds=60.0,
    )
    assert warn_gen["timeout_risk"] == "warning"
    assert warn_gen["generation_timeout_ratio"] == 0.75

    crit_queue = evaluate_timeout_proximity(
        decision="llm_generated",
        generation_ms=10_000.0,
        queue_wait_ms=54_000.0,  # 90% of 60s
        generation_timeout_seconds=90.0,
        queue_timeout_seconds=60.0,
    )
    assert crit_queue["timeout_risk"] == "critical"
    assert crit_queue["queue_timeout_ratio"] == 0.9

    crit_fallback = evaluate_timeout_proximity(
        decision="llm_timeout_fallback",
        generation_ms=10_000.0,
        queue_wait_ms=100.0,
        generation_timeout_seconds=90.0,
        queue_timeout_seconds=60.0,
    )
    assert crit_fallback["timeout_risk"] == "critical"

    crit_busy = evaluate_timeout_proximity(
        decision="system_busy",
        generation_ms=None,
        queue_wait_ms=60_000.0,
        generation_timeout_seconds=90.0,
        queue_timeout_seconds=60.0,
    )
    assert crit_busy["timeout_risk"] == "critical"


async def test_workflow_emits_structured_json_query_log_without_query_response_or_sensitive_uris(
    sample_search_results: list[SearchResult],
) -> None:
    """AgentWorkflow.ainvoke emits serialized JSON record with all required metadata and never leaks query/response text or URIs."""
    captured: list[str] = []
    configure_logging(level="INFO", sink=lambda msg: captured.append(str(msg)), serialize=True)

    secret_question = "¿Cuál es el conjuro ultrasecreto de nivel 99 XyZ987?"
    secret_answer = "Respuesta exclusiva secreta AbC654 del manual."
    retriever = FakeHybridRetriever(results=sample_search_results)
    llm_client = DeterministicFakeLLMClient(canned_response=secret_answer)
    workflow = AgentWorkflow(
        retriever=retriever,
        llm_client=llm_client,
        persistence=None,
    )

    await workflow.ainvoke(
        session_key="discord:dm:4242",
        query=secret_question,
    )
    # Also test no_data_cutoff guardrail trigger from admin
    empty_workflow = AgentWorkflow(
        retriever=FakeHybridRetriever(results=[]),
        llm_client=llm_client,
        persistence=None,
    )
    await empty_workflow.ainvoke(
        session_key="admin:backoffice-1",
        query=secret_question,
    )

    assert len(captured) >= 2
    raw_joined = "\n".join(captured)
    assert "XyZ987" not in raw_joined
    assert "AbC654" not in raw_joined
    assert secret_question not in raw_joined
    assert secret_answer not in raw_joined

    parsed_records = [json.loads(line)["record"] for line in captured]
    query_events = [r for r in parsed_records if r["extra"].get("event") == "agent_query"]
    assert len(query_events) == 2

    first_extra = query_events[0]["extra"]
    assert first_extra["source"] == "discord"
    assert first_extra["session_key"] == "discord:dm:4242"
    assert isinstance(first_extra["latency_ms"], float)
    assert first_extra["retrieval_scores"] == [0.032, 0.028]
    assert first_extra["guardrail_triggered"] is False
    assert first_extra["decision"] == "llm_generated"
    assert first_extra["queue_wait_ms"] is not None
    assert isinstance(first_extra["generation_ms"], float)
    assert first_extra["generation_timeout_budget_ms"] == 120_000.0
    assert first_extra["queue_timeout_budget_ms"] == 60_000.0
    assert first_extra["timeout_risk"] == "ok"

    second_extra = query_events[1]["extra"]
    assert second_extra["source"] == "admin"
    assert second_extra["session_key"] == "admin:backoffice-1"
    assert second_extra["retrieval_scores"] == []
    assert second_extra["guardrail_triggered"] is True
    assert second_extra["decision"] == "no_data_cutoff"
    assert second_extra["timeout_risk"] == "ok"


def test_configure_logging_redacts_uris_and_respects_log_level() -> None:
    """Sanitizing filter redacts credential URIs, mongodb(+srv)://, and Bearer tokens; LOG_LEVEL filters out lower levels."""
    captured_info: list[str] = []
    configure_logging(level="INFO", sink=lambda m: captured_info.append(str(m)), serialize=True)

    logger.debug("debug message should not appear at INFO")
    logger.bind(
        conn="mongodb+srv://root:mySecretPass@cluster.internal.net/dmai",
        api="https://user:token123@qdrant.internal.net:6333",
    ).info(
        "Connecting to mongodb://admin:pass123@10.0.0.5:27017 with Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.secret"
    )

    assert len(captured_info) == 1
    line = captured_info[0]
    assert "mySecretPass" not in line
    assert "pass123" not in line
    assert "token123" not in line
    assert "eyJhbGciOiJIUzI1NiJ9.secret" not in line
    assert "mongodb+srv://" not in line
    assert "mongodb://" not in line

    # Switching to WARNING suppresses INFO logs
    captured_warn: list[str] = []
    configure_logging(level="WARNING", sink=lambda m: captured_warn.append(str(m)), serialize=True)
    logger.info("info message suppressed at WARNING")
    logger.warning("warning message emitted")

    assert len(captured_warn) == 1
    assert "warning message emitted" in captured_warn[0]
