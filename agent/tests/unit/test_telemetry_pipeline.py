"""Unit tests for TelemetryPipeline, TelemetryStore (dmai_telemetry), and Settings anti-collision."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from loguru import logger
from pydantic import ValidationError

from dmai_agent.api.schemas import TelemetryEventIngestRequest, TelemetryRecord, TelemetrySourceRef
from dmai_agent.config import Settings
from dmai_agent.observability.telemetry_pipeline import TelemetryPipeline
from dmai_agent.observability.telemetry_report import render_telemetry_markdown_report
from dmai_agent.persistence.telemetry_store import (
    ERRORS_COLLECTION_NAME,
    LOGS_COLLECTION_NAME,
    TelemetryStore,
    compute_summary_from_records,
)


class _FakeCollection:
    def __init__(self, *, index_info: dict | None = None, fail_insert: Exception | None = None):
        self.indexes: list[dict] = []
        self._index_info = dict(index_info) if index_info else {}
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
    def __init__(self, collections: dict[str, _FakeCollection] | None = None):
        self.collections: dict[str, _FakeCollection] = collections or {
            LOGS_COLLECTION_NAME: _FakeCollection(),
            ERRORS_COLLECTION_NAME: _FakeCollection(),
        }
        self.commands: list[dict] = []

    def __getitem__(self, name: str):
        if name not in self.collections:
            self.collections[name] = _FakeCollection()
        return self.collections[name]

    async def command(self, cmd: dict):
        self.commands.append(cmd)
        col_name = cmd.get("collMod")
        if col_name in self.collections:
            col = self.collections[col_name]
            idx = cmd.get("index", {})
            if idx.get("name") in col._index_info:
                col._index_info[idx["name"]]["expireAfterSeconds"] = idx.get("expireAfterSeconds")
        return {"ok": 1}


class _FakeClient:
    def __init__(self, db: _FakeDb):
        self.db = db
        self.requested_db_names: list[str] = []

    def __getitem__(self, name: str):
        self.requested_db_names.append(name)
        return self.db


def _make_valid_settings_kwargs(**overrides):
    base = {
        "qdrant_uri": "http://localhost:6333",
        "mongo_uri": "mongodb://localhost:27017",
        "mongodb_agent_db": "dmai_agent",
        "mongodb_discord_db": "dmai_discord",
        "mongodb_telemetry_db": "dmai_telemetry",
        "ollama_base_url": "http://localhost:11434",
        "ollama_model": "test-model",
        "agent_service_token": "service-token-at-least-32-characters-long",
        "admin_password_hash": "$2b$12$" + "a" * 53,
        "jwt_secret": "jwt-secret-at-least-32-characters-long-ok",
    }
    base.update(overrides)
    return base


def test_settings_validates_mongodb_telemetry_db_domain_separation():
    ok_cfg = Settings(**_make_valid_settings_kwargs())
    assert ok_cfg.mongodb_telemetry_db == "dmai_telemetry"

    with pytest.raises(ValidationError, match="MONGODB_TELEMETRY_DB"):
        Settings(**_make_valid_settings_kwargs(mongodb_telemetry_db="dmai_agent"))

    with pytest.raises(ValidationError, match="MONGODB_TELEMETRY_DB"):
        Settings(**_make_valid_settings_kwargs(mongodb_telemetry_db="dmai_discord"))


def test_build_record_redacts_secrets_truncates_and_hashes_user_id():
    store = TelemetryStore(client=_FakeClient(_FakeDb()), db_name="dmai_telemetry")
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

    assert rec1.record_type == "log"
    assert rec1.origin == "log_interaction"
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


@pytest.mark.asyncio
async def test_strict_routing_logs_vs_errors_without_duplication():
    db = _FakeDb()
    client = _FakeClient(db)
    store = TelemetryStore(client=client, db_name="dmai_telemetry")
    pipeline = TelemetryPipeline(store=store, jwt_secret="x" * 32)

    assert client.requested_db_names == ["dmai_telemetry"]

    log_decisions = ["llm_generated", "no_data_cutoff", "out_of_domain_cutoff"]
    error_decisions = [
        "llm_timeout_fallback",
        "system_busy",
        "temporary_unavailable",
        "cancelled",
        "runtime_error",
    ]

    for dec in log_decisions:
        rec = pipeline.build_record(
            source="discord",
            session_key="discord:thread:1",
            query=f"q-{dec}",
            state={"decision": dec, "guardrail_triggered": dec == "out_of_domain_cutoff"},
        )
        assert rec.record_type == "log"
        assert rec.origin == "log_interaction"
        await store.insert_record(rec)

    for dec in error_decisions:
        rec = pipeline.build_record(
            source="discord",
            session_key="discord:thread:1",
            query=f"q-{dec}",
            state={"decision": dec},
        )
        assert rec.record_type == "error"
        assert rec.origin == "error_agent_api"
        await store.insert_record(rec)

    assert len(db.collections[LOGS_COLLECTION_NAME].inserted) == len(log_decisions)
    assert len(db.collections[ERRORS_COLLECTION_NAME].inserted) == len(error_decisions)

    # Incoherent (record_type, origin) must be rejected
    incoherent = TelemetryRecord(
        interaction_id="bad-1",
        created_at=datetime.now(timezone.utc),
        record_type="log",
        origin="error_discord_bot",
        source="discord",
        session_key="system",
        query="invalid",
        decision="component_error",
    )
    with pytest.raises(ValueError, match="Incoherencia"):
        await store.insert_record(incoherent)


@pytest.mark.asyncio
async def test_enqueue_event_sanitizes_and_pseudonymizes_into_target_collection():
    db = _FakeDb()
    store = TelemetryStore(client=_FakeClient(db), db_name="dmai_telemetry")
    pipeline = TelemetryPipeline(store=store, hash_salt="event-salt")

    event = TelemetryEventIngestRequest(
        origin="error_discord_bot",
        source="discord",
        session_key="discord:dm:123456789012345678",
        user_id="123456789012345678",
        message="Fallo con Bearer SUPERSECRETTOKEN123",
        detail="uri=mongodb://u:p@example.invalid/db",
        error_code="timeout",
        latency_ms=42.5,
    )
    pipeline.enqueue_event(event)
    await pipeline.flush(timeout_seconds=2.0)

    assert len(db.collections[LOGS_COLLECTION_NAME].inserted) == 0
    assert len(db.collections[ERRORS_COLLECTION_NAME].inserted) == 1
    stored = db.collections[ERRORS_COLLECTION_NAME].inserted[0]
    assert stored["record_type"] == "error"
    assert stored["origin"] == "error_discord_bot"
    assert "SUPERSECRETTOKEN123" not in stored["query"]
    assert "u:p@" not in stored["response"]
    assert "123456789012345678" not in (stored["user_id_hash"] or "")
    assert len(stored["user_id_hash"]) == 64


@pytest.mark.asyncio
async def test_enqueue_is_non_blocking_on_store_failure_and_timeout_and_logs_no_raw_text():
    captured_logs: list[str] = []
    handler_id = logger.add(lambda msg: captured_logs.append(str(msg)), level="DEBUG")
    try:
        failing_store = TelemetryStore(client=_FakeClient(_FakeDb()), db_name="dmai_telemetry")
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

        async def _slow_insert(_record: TelemetryRecord) -> bool:
            await asyncio.sleep(0.5)
            return True

        slow_store = TelemetryStore(client=_FakeClient(_FakeDb()), db_name="dmai_telemetry")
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
async def test_ensure_indexes_creates_and_updates_ttl_on_both_collections():
    logs_col = _FakeCollection(index_info={"ttl_created_at": {"expireAfterSeconds": 30 * 86400}})
    errors_col = _FakeCollection()
    db = _FakeDb({LOGS_COLLECTION_NAME: logs_col, ERRORS_COLLECTION_NAME: errors_col})
    store = TelemetryStore(client=_FakeClient(db), db_name="dmai_telemetry", retention_days=90)

    ok = await store.ensure_indexes()
    assert ok is True

    for col in (logs_col, errors_col):
        names = {idx["name"] for idx in col.indexes}
        assert "uq_interaction_id" in names
        assert "idx_created_at_desc" in names
        assert "idx_origin_created_at" in names
        assert "idx_source_created_at" in names
        assert "idx_decision_created_at" in names
        assert "idx_timeout_risk_created_at" in names
        assert "idx_guardrail_created_at" in names
        assert col._index_info["ttl_created_at"]["expireAfterSeconds"] == 90 * 86400

    assert db.commands == [
        {
            "collMod": LOGS_COLLECTION_NAME,
            "index": {
                "name": "ttl_created_at",
                "expireAfterSeconds": 90 * 86400,
            },
        }
    ]


def test_compute_summary_from_records_includes_log_error_and_origin_counts():
    base = datetime(2026, 12, 25, 10, 0, 0, tzinfo=timezone.utc)
    records = [
        TelemetryRecord(
            interaction_id="r1",
            created_at=base,
            record_type="log",
            origin="log_interaction",
            source="discord",
            session_key="discord:thread:1",
            query="q1",
            response="a1",
            decision="llm_generated",
            latency_ms=100.0,
        ),
        TelemetryRecord(
            interaction_id="r2",
            created_at=base,
            record_type="error",
            origin="error_discord_bot",
            source="discord",
            session_key="system",
            query="discord error",
            response=None,
            decision="component_error",
            latency_ms=None,
        ),
        TelemetryRecord(
            interaction_id="r3",
            created_at=base,
            record_type="error",
            origin="error_agent_api",
            source="backoffice",
            session_key="admin:1",
            query="q3",
            response=None,
            decision="llm_timeout_fallback",
            latency_ms=500.0,
            timeout_risk="critical",
            guardrail_triggered=True,
        ),
    ]

    summary = compute_summary_from_records(records)
    assert summary.total_interactions == 3
    assert summary.log_count == 1
    assert summary.error_count == 2
    assert summary.origin_counts == {
        "log_interaction": 1,
        "error_discord_bot": 1,
        "error_agent_api": 1,
    }
    assert summary.error_fallback_count == 2
    assert summary.error_fallback_rate == round(2 / 3 * 100.0, 2)
    assert summary.source_counts == {"discord": 2, "backoffice": 1}


def test_render_telemetry_markdown_report_handles_component_error_without_rag_fields():
    base = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
    rec = TelemetryRecord(
        interaction_id="err-md-1",
        created_at=base,
        record_type="error",
        origin="error_discord_bot",
        source=None,
        session_key="system",
        query="Error con ```bloque``` y | pipe\ny salto",
        response=None,
        intent="system_event",
        decision="component_error",
        error_code="CONNECTION_ERROR",
        failure_type="runtime",
        guardrail_layer="runtime",
    )
    summary = compute_summary_from_records([rec])
    md = render_telemetry_markdown_report(
        [rec],
        summary,
        scope="individual",
        generated_at=base,
        total_matching=1,
        limit_applied=500,
        truncated=False,
    )

    assert "Logs (`telemetry_logs`) | 0" in md
    assert "Errores (`telemetry_errors`) | 1" in md
    assert "`error_discord_bot`" in md
    assert "No aplica" in md
    assert "````text" in md
    assert "CONNECTION_ERROR" in md
