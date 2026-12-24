"""Unit tests for TelemetryPipeline and TelemetryStore index/TTL management."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from loguru import logger

from dmai_agent.api.schemas import TelemetryRecord, TelemetrySourceRef
from dmai_agent.observability.telemetry_pipeline import TelemetryPipeline
from dmai_agent.observability.telemetry_report import render_telemetry_markdown_report
from dmai_agent.persistence.telemetry_store import TelemetryStore, compute_summary_from_records


class _FakeCollection:
    def __init__(self, *, index_info: dict | None = None, fail_insert: Exception | None = None):
        self.indexes: list[dict] = []
        self._index_info = index_info or {}
        self.fail_insert = fail_insert
        self.inserted: list[dict] = []
        self.dropped: list[str] = []

    async def create_index(self, keys, **kwargs):
        self.indexes.append({"keys": keys, **kwargs})
        name = kwargs.get("name")
        if name:
            self._index_info[name] = dict(kwargs)
        return name

    async def index_information(self):
        return dict(self._index_info)

    async def drop_index(self, name: str):
        self.dropped.append(name)
        self._index_info.pop(name, None)

    async def insert_one(self, doc: dict):
        if self.fail_insert is not None:
            raise self.fail_insert
        self.inserted.append(doc)
        return SimpleNamespace(inserted_id=doc.get("interaction_id"))


class _FakeDb:
    def __init__(self, collection: _FakeCollection):
        self.collection = collection
        self.commands: list[dict] = []

    def __getitem__(self, name: str):
        return self.collection

    async def command(self, cmd: dict):
        self.commands.append(cmd)
        if cmd.get("collMod") == "interaction_telemetry":
            idx = cmd.get("index", {})
            if idx.get("name") in self.collection._index_info:
                self.collection._index_info[idx["name"]]["expireAfterSeconds"] = idx.get(
                    "expireAfterSeconds"
                )
        return {"ok": 1}


class _FakeClient:
    def __init__(self, db: _FakeDb):
        self.db = db

    def __getitem__(self, name: str):
        return self.db


def test_build_record_redacts_secrets_truncates_and_hashes_user_id():
    store = TelemetryStore(client=_FakeClient(_FakeDb(_FakeCollection())), db_name="test_db")
    pipeline = TelemetryPipeline(
        store=store,
        max_query_chars=200,
        max_response_chars=200,
        hash_salt="unit-test-salt-value",
    )

    secret_query = (
        "Revisa mongodb://fakeuser:fakepass@example.invalid/db "
        "y Bearer abc123SECRETtoken "
        + ("a" * 250)
    )
    secret_response = "Respuesta con sk-1234567890abcdefghijklmnop " + ("b" * 250)

    state = {
        "response": secret_response,
        "intent": "rules_query",
        "decision": "llm_generated",
        "llm_invoked": True,
        "latency_ms": 123.4,
        "max_score": 0.85,
        "retrieved_docs": [
            SimpleNamespace(
                chunk_id="doc_1",
                score=0.85,
                text="TEXTO INTEGRO NO DEBE PERSISTIRSE",
                payload=SimpleNamespace(fuente="manual_reglas.md"),
            )
        ],
        "executed_tools": ["rules_rag"],
        "guardrail_triggered": True,
        "guardrail_reason": "token Bearer should_be_redacted",
    }

    rec1 = pipeline.build_record(
        source="discord",
        session_key="discord:dm:123456789012345678",
        query=secret_query,
        user_id="123456789012345678",
        state=state,
    )
    rec2 = pipeline.build_record(
        source="discord",
        session_key="discord:dm:123456789012345678",
        query="otra pregunta",
        user_id="123456789012345678",
        state={"response": "ok", "decision": "llm_generated"},
    )

    assert "fakeuser" not in rec1.query
    assert "fakepass" not in rec1.query
    assert "abc123SECRETtoken" not in rec1.query
    assert rec1.query_truncated is True
    assert len(rec1.query) == 200

    assert rec1.response is not None
    assert "sk-1234567890abcdefghijklmnop" not in rec1.response
    assert rec1.response_truncated is True
    assert len(rec1.response) == 200

    assert rec1.guardrail_reason is not None
    assert "should_be_redacted" not in rec1.guardrail_reason

    assert rec1.user_id_hash is not None
    assert len(rec1.user_id_hash) == 64
    assert "123456789012345678" not in rec1.user_id_hash
    assert rec1.user_id_hash == rec2.user_id_hash

    assert rec1.retrieved_count == 1
    assert rec1.sources[0].fuente == "manual_reglas.md"
    assert rec1.sources[0].doc_id == "doc_1"
    assert rec1.sources[0].score == 0.85
    assert "TEXTO INTEGRO" not in rec1.model_dump_json()
    assert rec1.executed_tools == ["rules_rag"]


def test_build_record_handles_missing_optional_fields_for_non_rag_flow():
    store = TelemetryStore(client=_FakeClient(_FakeDb(_FakeCollection())), db_name="test_db")
    pipeline = TelemetryPipeline(store=store, jwt_secret="x" * 32)

    rec = pipeline.build_record(
        source="backoffice",
        session_key="admin:sess-abc",
        query="hola",
        state={"intent": "greeting", "decision": "greeting_llm"},
    )

    assert rec.source == "backoffice"
    assert rec.user_id_hash is None
    assert rec.response is None
    assert rec.retrieved_count == 0
    assert rec.sources == []
    assert rec.executed_tools == []
    assert rec.timeout_risk == "ok"


@pytest.mark.asyncio
async def test_enqueue_is_non_blocking_on_store_failure_and_timeout_and_logs_no_raw_text():
    captured_logs: list[str] = []
    handler_id = logger.add(lambda msg: captured_logs.append(str(msg)), level="DEBUG")
    try:
        # Failure case
        failing_store = TelemetryStore(
            client=_FakeClient(_FakeDb(_FakeCollection())), db_name="test_db"
        )
        failing_store.insert_record = AsyncMock(side_effect=RuntimeError("mongo down"))  # type: ignore[method-assign]

        pipeline = TelemetryPipeline(store=failing_store, write_timeout_seconds=0.2)
        task = pipeline.enqueue(
            source="discord",
            session_key="discord:thread:99",
            query="PREGUNTA_SENSIBLE_UNICA_123",
            user_id="999888777666555444",
            state={"response": "RESPUESTA_SENSIBLE_UNICA_456", "decision": "llm_generated"},
        )
        assert task is not None
        await pipeline.flush(timeout_seconds=2.0)

        # Timeout case
        async def _slow_insert(_record: TelemetryRecord) -> bool:
            await asyncio.sleep(0.5)
            return True

        slow_store = TelemetryStore(
            client=_FakeClient(_FakeDb(_FakeCollection())), db_name="test_db"
        )
        slow_store.insert_record = _slow_insert  # type: ignore[method-assign]
        slow_pipeline = TelemetryPipeline(store=slow_store, write_timeout_seconds=0.05)
        slow_pipeline.enqueue(
            source="backoffice",
            session_key="admin:slow",
            query="OTRA_PREGUNTA_PRIVADA",
            state={"response": "OTRA_RESPUESTA_PRIVADA", "decision": "llm_generated"},
        )
        await slow_pipeline.flush(timeout_seconds=2.0)

        joined = "\n".join(captured_logs)
        assert "PREGUNTA_SENSIBLE_UNICA_123" not in joined
        assert "RESPUESTA_SENSIBLE_UNICA_456" not in joined
        assert "999888777666555444" not in joined
        assert "OTRA_PREGUNTA_PRIVADA" not in joined
        assert "OTRA_RESPUESTA_PRIVADA" not in joined
    finally:
        logger.remove(handler_id)


@pytest.mark.asyncio
async def test_ensure_indexes_creates_and_updates_ttl_via_collmod():
    col = _FakeCollection(index_info={"ttl_created_at": {"expireAfterSeconds": 30 * 86400}})
    db = _FakeDb(col)
    store = TelemetryStore(client=_FakeClient(db), db_name="test_db", retention_days=90)

    ok = await store.ensure_indexes()
    assert ok is True

    names = {idx["name"] for idx in col.indexes}
    assert "uq_interaction_id" in names
    assert "idx_created_at_desc" in names
    assert "idx_source_created_at" in names
    assert "idx_decision_created_at" in names
    assert "idx_timeout_risk_created_at" in names
    assert "idx_guardrail_created_at" in names

    assert db.commands == [
        {
            "collMod": "interaction_telemetry",
            "index": {
                "name": "ttl_created_at",
                "expireAfterSeconds": 90 * 86400,
            },
        }
    ]
    assert col._index_info["ttl_created_at"]["expireAfterSeconds"] == 90 * 86400


def test_compute_summary_from_records_empty_and_subset():
    empty_summary = compute_summary_from_records([])
    assert empty_summary.total_interactions == 0
    assert empty_summary.avg_latency_ms is None
    assert empty_summary.p95_latency_ms is None
    assert empty_summary.error_fallback_count == 0
    assert empty_summary.error_fallback_rate == 0.0
    assert empty_summary.guardrail_triggered_count == 0

    base = datetime(2026, 12, 24, 10, 0, 0, tzinfo=timezone.utc)
    records = [
        TelemetryRecord(
            interaction_id="r1",
            created_at=base,
            source="discord",
            session_key="discord:thread:1",
            query="q1",
            response="a1",
            decision="llm_generated",
            latency_ms=100.0,
            timeout_risk="ok",
        ),
        TelemetryRecord(
            interaction_id="r2",
            created_at=base,
            source="backoffice",
            session_key="admin:1",
            query="q2",
            response=None,
            decision="llm_timeout_fallback",
            latency_ms=500.0,
            timeout_risk="critical",
            guardrail_triggered=True,
        ),
        TelemetryRecord(
            interaction_id="r3",
            created_at=base,
            source="discord",
            session_key="discord:thread:2",
            query="q3",
            response="a3",
            decision="out_of_domain_cutoff",
            latency_ms=200.0,
            timeout_risk="warning",
            guardrail_triggered=True,
        ),
    ]

    summary = compute_summary_from_records(records)
    assert summary.total_interactions == 3
    assert summary.avg_latency_ms == round((100.0 + 500.0 + 200.0) / 3, 2)
    assert summary.p95_latency_ms == 500.0
    assert summary.error_fallback_count == 1
    assert summary.error_fallback_rate == round(1 / 3 * 100.0, 2)
    assert summary.guardrail_triggered_count == 2
    assert summary.timeout_risk_counts == {"ok": 1, "warning": 1, "critical": 1}
    assert summary.source_counts == {"discord": 2, "backoffice": 1}
    assert summary.decision_counts == {
        "llm_generated": 1,
        "llm_timeout_fallback": 1,
        "out_of_domain_cutoff": 1,
    }


def test_render_telemetry_markdown_report_escaping_and_truncation():
    base = datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc)
    rec = TelemetryRecord(
        interaction_id="md-1",
        created_at=base,
        source="discord",
        session_key="discord:thread:42",
        query="Pregunta con ```bloque``` y | pipe\ny salto",
        response=None,
        decision="llm_timeout_fallback",
        latency_ms=320.5,
        timeout_risk="critical",
        sources=[
            TelemetrySourceRef(doc_id="d1", fuente="manual | v2\nparte1", score=0.7777),
        ],
        executed_tools=["rules_rag"],
        guardrail_triggered=True,
        failure_type="runtime",
        guardrail_layer="runtime",
        guardrail_reason="motivo | con pipe",
        error_code="TIMEOUT",
    )
    summary = compute_summary_from_records([rec])
    md = render_telemetry_markdown_report(
        [rec],
        summary,
        scope="selection",
        generated_at=base,
        total_matching=5,
        limit_applied=1,
        truncated=True,
    )

    assert "# Reporte Profesional de Telemetría LLM — DMAI" in md
    assert "Selección manual" in md
    assert "Advertencia de truncado" in md
    # Dynamic fence must be longer than internal ``` (4 backticks)
    assert "````text" in md
    # Pipe and newline inside table cell must be escaped
    assert "manual \\| v2 parte1" in md
    assert "motivo \\| con pipe" in md
    assert "_Sin respuesta generada" in md
    assert "rules_rag" in md
    assert "TIMEOUT" in md
