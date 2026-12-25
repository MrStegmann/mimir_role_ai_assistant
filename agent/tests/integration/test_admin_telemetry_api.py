"""Integration tests for telemetry capture, dmai_telemetry separation, and /admin/telemetry/* endpoints."""

from __future__ import annotations

import asyncio
import csv
import io
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from pymongo.errors import PyMongoError
from qdrant_client import QdrantClient

from dmai_agent.api.admin_auth import ADMIN_COOKIE_NAME, AdminAuthService
from dmai_agent.api.app import AgentRuntime, create_app
from dmai_agent.api.schemas import ORIGIN_TO_RECORD_TYPE, TelemetryRecord, TelemetrySourceRef
from dmai_agent.config import Settings
from dmai_agent.persistence.admin_store import AdminStore
from dmai_agent.persistence.mongo_store import MongoPersistenceService
from dmai_agent.persistence.telemetry_store import TelemetryStore
from dmai_agent.rag.document_registry import DocumentRegistry
from dmai_agent.rag.qdrant_store import QdrantCorpusStore
from dmai_agent.rag.sync_service import CorpusSyncService
from tests.conftest import (
    DeterministicFakeEmbeddingProvider,
    DeterministicFakeLLMClient,
    FakeAsyncMongoClient,
    FakeHybridRetriever,
)

SERVICE_TOKEN = "integration-service-token-at-least-32-chars"


class _InMemoryCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = list(docs)

    def sort(self, field: str, direction: int = 1) -> _InMemoryCursor:
        self._docs.sort(key=lambda d: d.get(field), reverse=direction < 0)
        return self

    def skip(self, n: int) -> _InMemoryCursor:
        self._docs = self._docs[n:]
        return self

    def limit(self, n: int) -> _InMemoryCursor:
        self._docs = self._docs[:n]
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        if length is None:
            return [dict(d) for d in self._docs]
        return [dict(d) for d in self._docs[:length]]


def _match_filter(doc: dict[str, Any], flt: dict[str, Any]) -> bool:
    for key, cond in flt.items():
        if key == "$or":
            if not any(_match_filter(doc, sub) for sub in cond):
                return False
            continue
        val = doc.get(key)
        if isinstance(cond, dict):
            if "$in" in cond and val not in cond["$in"]:
                return False
            if "$gte" in cond and (val is None or val < cond["$gte"]):
                return False
            if "$lte" in cond and (val is None or val > cond["$lte"]):
                return False
            if "$regex" in cond:
                if val is None:
                    return False
                flags = re.IGNORECASE if "i" in str(cond.get("$options", "")) else 0
                if not re.search(cond["$regex"], str(val), flags):
                    return False
        else:
            if val != cond:
                return False
    return True


class _InMemoryTelemetryCollection:
    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []

    async def create_index(self, _keys, **_kwargs):
        return "ok"

    async def index_information(self):
        return {}

    async def insert_one(self, doc: dict[str, Any]):
        self.docs.append(dict(doc))
        return SimpleNamespace(inserted_id=doc.get("interaction_id"))

    async def find_one(self, flt: dict[str, Any]):
        for d in self.docs:
            if _match_filter(d, flt):
                return dict(d)
        return None

    async def count_documents(self, flt: dict[str, Any]) -> int:
        return sum(1 for d in self.docs if _match_filter(d, flt))

    def find(self, flt: dict[str, Any], projection: dict[str, int] | None = None) -> _InMemoryCursor:
        matched = [d for d in self.docs if _match_filter(d, flt)]
        if projection:
            include_keys = [k for k, v in projection.items() if v]
            if include_keys:
                matched = [{k: d.get(k) for k in include_keys} for d in matched]
        return _InMemoryCursor(matched)


class _FakeWorkflow:
    def __init__(self, handler):
        self._handler = handler

    async def ainvoke(self, *, session_key: str, query: str) -> dict[str, Any]:
        return await self._handler(session_key, query)


def _build_settings(
    tmp_path: Path,
    pw_hash: str,
    *,
    export_limit: int = 5000,
    report_limit: int = 500,
) -> Settings:
    return Settings(
        qdrant_uri="http://localhost:6333",
        qdrant_collection="dmai_telemetry_test",
        manual_dir=tmp_path / "manual",
        embedding_model_name="BAAI/bge-m3",
        embedding_device="cpu",
        chunk_max_chars=1800,
        rag_top_k=5,
        rag_score_threshold=0.015,
        qdrant_upsert_batch_size=64,
        ollama_base_url="http://localhost:11434",
        ollama_model="test-ollama-model",
        mongo_uri="mongodb://localhost:27017",
        mongodb_agent_db="dmai_agent",
        mongodb_telemetry_db="dmai_telemetry",
        session_history_window=10,
        agent_service_token=SERVICE_TOKEN,
        admin_username="admin",
        admin_password_hash=pw_hash,
        jwt_secret="integration-test-secret-key-at-least-32-chars",
        jwt_expire_minutes=60,
        cookie_secure=False,
        telemetry_export_max_records=export_limit,
        telemetry_report_max_records=report_limit,
    )


def _make_runtime(
    tmp_path: Path,
    workflow_handler,
    *,
    export_limit: int = 5000,
    report_limit: int = 500,
) -> tuple[Settings, AgentRuntime, TelemetryStore, AdminStore]:
    bootstrap = AdminAuthService(_build_settings(tmp_path, "$2b$12$" + "a" * 53))
    pw_hash = bootstrap.hash_password("AdminPass123!")
    cfg = _build_settings(
        tmp_path,
        pw_hash,
        export_limit=export_limit,
        report_limit=report_limit,
    )

    mongo_client = FakeAsyncMongoClient()
    qdrant_client = QdrantClient(":memory:")
    qdrant_store = QdrantCorpusStore(client=qdrant_client, collection_name=cfg.qdrant_collection)
    registry = DocumentRegistry(client=mongo_client, db_name=cfg.mongodb_agent_db)
    corpus_sync = CorpusSyncService(
        store=qdrant_store,
        registry=registry,
        embedding_provider=DeterministicFakeEmbeddingProvider(),
    )
    retriever = FakeHybridRetriever(results=[])
    llm = DeterministicFakeLLMClient(canned_response="Respuesta test.")
    persistence = MongoPersistenceService(client=mongo_client, db_name=cfg.mongodb_agent_db)
    admin_store = AdminStore(client=mongo_client, db_name=cfg.mongodb_agent_db)
    telemetry_store = TelemetryStore(client=mongo_client, db_name=cfg.mongodb_telemetry_db)
    telemetry_store.logs_collection = _InMemoryTelemetryCollection()  # type: ignore[assignment]
    telemetry_store.errors_collection = _InMemoryTelemetryCollection()  # type: ignore[assignment]

    runtime = AgentRuntime(
        settings=cfg,
        qdrant_client=qdrant_client,
        retriever=retriever,
        llm_client=llm,
        persistence=persistence,
        workflow=_FakeWorkflow(workflow_handler),  # type: ignore[arg-type]
        model_id="test-model",
        quantization_active="none",
        admin_store=admin_store,
        admin_auth=AdminAuthService(cfg),
        corpus_sync=corpus_sync,
        telemetry_store=telemetry_store,
    )
    return cfg, runtime, telemetry_store, admin_store


def _admin_cookie(runtime: AgentRuntime) -> dict[str, str]:
    token, _ = runtime.admin_auth.create_access_token("admin")  # type: ignore[union-attr]
    return {ADMIN_COOKIE_NAME: token}


def _seed_record(
    *,
    interaction_id: str,
    created_at: datetime,
    source: str | None = "discord",
    decision: str = "llm_generated",
    origin: str | None = None,
    query: str = "Consulta de prueba",
    response: str | None = "Respuesta de prueba",
    latency_ms: float | None = 150.0,
    timeout_risk: str = "ok",
    guardrail_triggered: bool = False,
) -> TelemetryRecord:
    if origin is None:
        is_err = decision in {
            "llm_timeout_fallback",
            "system_busy",
            "temporary_unavailable",
            "cancelled",
            "runtime_error",
            "component_error",
        }
        origin = "error_agent_api" if is_err else "log_interaction"
    record_type = ORIGIN_TO_RECORD_TYPE[origin]  # type: ignore[index]
    return TelemetryRecord(
        interaction_id=interaction_id,
        created_at=created_at,
        record_type=record_type,
        origin=origin,  # type: ignore[arg-type]
        source=source,  # type: ignore[arg-type]
        session_key="discord:thread:10" if source == "discord" else ("admin:sess-1" if source == "backoffice" else "system"),
        query=query,
        response=response,
        intent="rules_query" if origin == "log_interaction" else "system_event",
        decision=decision,
        llm_invoked=decision == "llm_generated",
        latency_ms=latency_ms,
        timeout_risk=timeout_risk,  # type: ignore[arg-type]
        guardrail_triggered=guardrail_triggered,
        retrieved_count=1 if decision == "llm_generated" else 0,
        sources=[TelemetrySourceRef(doc_id="d1", fuente="manual.md", score=0.9)]
        if decision == "llm_generated"
        else [],
        executed_tools=["rules_rag"] if decision == "llm_generated" else [],
    )


@pytest.mark.asyncio
async def test_capture_paths_route_separately_to_logs_and_errors_and_tolerate_db_failure(
    tmp_path: Path,
):
    async def _handler(_session_key: str, query: str) -> dict[str, Any]:
        if query == "BOOM":
            raise RuntimeError("boom")
        if query == "CANCEL":
            raise asyncio.CancelledError()
        if query == "OOD":
            return {
                "response": "Fuera de dominio.",
                "intent": "out_of_domain",
                "decision": "out_of_domain_cutoff",
                "llm_invoked": False,
                "guardrail_triggered": True,
                "latency_ms": 12.0,
            }
        return {
            "response": "Regla explicada.",
            "intent": "rules_query",
            "decision": "llm_generated",
            "llm_invoked": True,
            "sources": ["manual.md"],
            "max_score": 0.91,
            "latency_ms": 220.0,
        }

    cfg, runtime, telemetry_store, admin_store = _make_runtime(tmp_path, _handler)
    app = create_app(settings=cfg, runtime_factory=lambda _c: runtime)
    app.state.runtime = runtime
    session = await admin_store.create_session(title="Test")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r1 = await client.post(
            "/agent/query",
            headers={"X-Agent-Service-Token": SERVICE_TOKEN},
            json={"session_key": "discord:thread:1001", "query": "¿Iniciativa?"},
        )
        assert r1.status_code == 200

        r2 = await client.post(
            "/agent/query",
            headers={"X-Agent-Service-Token": SERVICE_TOKEN},
            json={"session_key": "discord:thread:1001", "query": "OOD"},
        )
        assert r2.status_code == 200

        with pytest.raises(RuntimeError):
            await client.post(
                "/agent/query",
                headers={"X-Agent-Service-Token": SERVICE_TOKEN},
                json={"session_key": "discord:thread:1001", "query": "BOOM"},
            )

        with pytest.raises(asyncio.CancelledError):
            await client.post(
                "/agent/query",
                headers={"X-Agent-Service-Token": SERVICE_TOKEN},
                json={"session_key": "discord:thread:1001", "query": "CANCEL"},
            )

        r5 = await client.post(
            f"/admin/sessions/{session.session_id}/chat",
            cookies=_admin_cookie(runtime),
            json={"query": "Prueba backoffice"},
        )
        assert r5.status_code == 200

        await runtime.telemetry_pipeline.flush(timeout_seconds=2.0)  # type: ignore[union-attr]

        assert len(telemetry_store.logs_collection.docs) == 3  # type: ignore[attr-defined]
        assert len(telemetry_store.errors_collection.docs) == 2  # type: ignore[attr-defined]

        listed = await telemetry_store.list_records(page=1, page_size=25)
        assert listed.total == 5
        assert {item.record_type for item in listed.items} == {"log", "error"}

        telemetry_store.insert_record = AsyncMock(side_effect=PyMongoError("write failed"))  # type: ignore[method-assign]
        r6 = await client.post(
            "/agent/query",
            headers={"X-Agent-Service-Token": SERVICE_TOKEN},
            json={"session_key": "discord:thread:1002", "query": "Sigue respondiendo"},
        )
        assert r6.status_code == 200
        assert r6.json()["response"] == "Regla explicada."
        await runtime.telemetry_pipeline.flush(timeout_seconds=2.0)  # type: ignore[union-attr]


@pytest.mark.asyncio
async def test_admin_telemetry_filters_record_type_origin_asymmetry_and_backoffice_ingest(
    tmp_path: Path,
):
    async def _noop(_s: str, _q: str) -> dict[str, Any]:
        return {"response": "ok", "decision": "llm_generated"}

    cfg, runtime, telemetry_store, _ = _make_runtime(tmp_path, _noop)
    app = create_app(settings=cfg, runtime_factory=lambda _c: runtime)
    app.state.runtime = runtime

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        cookies = _admin_cookie(runtime)

        # Unauthenticated ingest -> 401
        assert (
            await client.post(
                "/admin/telemetry/events",
                json={"origin": "error_backoffice", "message": "UI error"},
            )
        ).status_code == 401

        # Invalid origin -> 422
        assert (
            await client.post(
                "/admin/telemetry/events",
                cookies=cookies,
                json={"origin": "invalid_origin", "message": "UI error"},
            )
        ).status_code == 422

        # Incoherent record_type & origin -> 422
        assert (
            await client.get(
                "/admin/telemetry",
                cookies=cookies,
                params={"record_type": "log", "origin": "error_discord_bot"},
            )
        ).status_code == 422

        # Seed asymmetric scenario: ONLY logs first
        base_time = datetime(2026, 12, 25, 10, 0, 0, tzinfo=timezone.utc)
        await telemetry_store.insert_record(
            _seed_record(interaction_id="log-1", created_at=base_time, source="discord", query="regla")
        )
        asym_summary = (await client.get("/admin/telemetry/summary", cookies=cookies)).json()
        assert asym_summary["total_interactions"] == 1
        assert asym_summary["log_count"] == 1
        assert asym_summary["error_count"] == 0

        # Report a backoffice error via POST /admin/telemetry/events
        r_ev = await client.post(
            "/admin/telemetry/events",
            cookies=cookies,
            json={
                "origin": "error_backoffice",
                "source": "backoffice",
                "message": "=EXCEL_BAD Fallo renderizado | pipe",
                "error_code": "UI_CRASH",
            },
        )
        assert r_ev.status_code == 202
        await runtime.telemetry_pipeline.flush(timeout_seconds=2.0)  # type: ignore[union-attr]

        # Seed a discord bot error without source or RAG metadata
        await telemetry_store.insert_record(
            _seed_record(
                interaction_id="err-bot-1",
                created_at=base_time + timedelta(minutes=5),
                source=None,
                origin="error_discord_bot",
                decision="component_error",
                query="Bot connection lost",
                response=None,
                latency_ms=None,
            )
        )

        # Unified summary
        full_summary = (await client.get("/admin/telemetry/summary", cookies=cookies)).json()
        assert full_summary["total_interactions"] == 3
        assert full_summary["log_count"] == 1
        assert full_summary["error_count"] == 2
        assert full_summary["origin_counts"]["log_interaction"] == 1
        assert full_summary["origin_counts"]["error_backoffice"] == 1
        assert full_summary["origin_counts"]["error_discord_bot"] == 1

        # Filter by record_type=error and origin=error_discord_bot
        flt_resp = await client.get(
            "/admin/telemetry",
            cookies=cookies,
            params={"record_type": "error", "origin": "error_discord_bot"},
        )
        assert flt_resp.status_code == 200
        items = flt_resp.json()["items"]
        assert len(items) == 1
        assert items[0]["interaction_id"] == "err-bot-1"
        assert items[0]["source"] is None

        # Detail for error record without RAG/LLM fields
        detail_resp = await client.get("/admin/telemetry/err-bot-1", cookies=cookies)
        assert detail_resp.status_code == 200
        detail = detail_resp.json()
        assert detail["record_type"] == "error"
        assert detail["origin"] == "error_discord_bot"
        assert detail["sources"] == []

        # Mixed selection export (log + error) CSV and JSON
        err_bo_id = telemetry_store.errors_collection.docs[0]["interaction_id"]  # type: ignore[attr-defined]
        sel_json = await client.post(
            "/admin/telemetry/export",
            cookies=cookies,
            json={"format": "json", "interaction_ids": ["log-1", "err-bot-1", err_bo_id]},
        )
        assert sel_json.status_code == 200
        sj = sel_json.json()
        assert sj["summary"]["log_count"] == 1
        assert sj["summary"]["error_count"] == 2

        sel_csv = await client.post(
            "/admin/telemetry/export",
            cookies=cookies,
            json={"format": "csv", "interaction_ids": ["log-1", err_bo_id]},
        )
        assert sel_csv.status_code == 200
        rows = list(csv.reader(io.StringIO(sel_csv.text)))
        assert "record_type" in rows[0]
        assert "origin" in rows[0]
        q_idx = rows[0].index("query")
        id_idx = rows[0].index("interaction_id")
        by_id = {r[id_idx]: r for r in rows[1:]}
        assert by_id[err_bo_id][q_idx].startswith("'=EXCEL_BAD")


@pytest.mark.asyncio
async def test_admin_telemetry_edge_cases_auth_dates_503_and_md_truncation(tmp_path: Path):
    async def _noop(_s: str, _q: str) -> dict[str, Any]:
        return {"response": "ok", "decision": "llm_generated"}

    cfg, runtime, telemetry_store, _ = _make_runtime(tmp_path, _noop, report_limit=2)
    base_time = datetime(2026, 12, 25, 10, 0, 0, tzinfo=timezone.utc)
    for i in range(3):
        await telemetry_store.insert_record(
            _seed_record(
                interaction_id=f"md-{i}",
                created_at=base_time + timedelta(minutes=i),
                query=f"Pregunta {i}",
                response=f"Respuesta {i}",
            )
        )

    app = create_app(settings=cfg, runtime_factory=lambda _c: runtime)
    app.state.runtime = runtime

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        cookies = _admin_cookie(runtime)

        # 401 without admin session on all /admin/telemetry* routes
        assert (await client.get("/admin/telemetry")).status_code == 401
        assert (await client.get("/admin/telemetry/summary")).status_code == 401
        assert (await client.get("/admin/telemetry/export", params={"format": "csv"})).status_code == 401
        assert (await client.get("/admin/telemetry/md-0")).status_code == 401
        assert (await client.get("/admin/telemetry/md-0/export", params={"format": "md"})).status_code == 401
        assert (
            await client.post(
                "/admin/telemetry/export",
                json={"format": "md", "interaction_ids": ["md-0"]},
            )
        ).status_code == 401

        # 422 on inverted dates
        inverted = {
            "from_date": "2026-12-26T00:00:00Z",
            "to_date": "2026-12-25T00:00:00Z",
        }
        assert (await client.get("/admin/telemetry", cookies=cookies, params=inverted)).status_code == 422
        assert (await client.get("/admin/telemetry/summary", cookies=cookies, params=inverted)).status_code == 422
        assert (
            await client.get(
                "/admin/telemetry/export",
                cookies=cookies,
                params={**inverted, "format": "json"},
            )
        ).status_code == 422

        # Single .md export
        single_md = await client.get(
            "/admin/telemetry/md-0/export",
            cookies=cookies,
            params={"format": "md"},
        )
        assert single_md.status_code == 200
        assert "text/markdown" in single_md.headers["content-type"]
        assert single_md.headers["x-telemetry-export-count"] == "1"
        assert single_md.headers["x-telemetry-truncated"] == "false"

        # Selection .md export truncation (report_limit=2, requesting 3 records)
        sel_md = await client.post(
            "/admin/telemetry/export",
            cookies=cookies,
            json={"format": "md", "interaction_ids": ["md-0", "md-1", "md-2"]},
        )
        assert sel_md.status_code == 200
        assert sel_md.headers["x-telemetry-export-count"] == "2"
        assert sel_md.headers["x-telemetry-total-matching"] == "3"
        assert sel_md.headers["x-telemetry-limit"] == "2"
        assert sel_md.headers["x-telemetry-truncated"] == "true"

        # 503 when telemetry storage is unavailable
        original_store = runtime.telemetry_store
        runtime.telemetry_store = None
        try:
            assert (await client.get("/admin/telemetry", cookies=cookies)).status_code == 503
            assert (await client.get("/admin/telemetry/summary", cookies=cookies)).status_code == 503
            assert (await client.get("/admin/telemetry/md-0", cookies=cookies)).status_code == 503
        finally:
            runtime.telemetry_store = original_store


@pytest.mark.asyncio
async def test_admin_telemetry_query_performance_under_2s(tmp_path: Path):
    async def _noop(_s: str, _q: str) -> dict[str, Any]:
        return {"response": "ok", "decision": "llm_generated"}

    cfg, runtime, telemetry_store, _ = _make_runtime(tmp_path, _noop)
    base_time = datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)
    for i in range(500):
        await telemetry_store.insert_record(
            _seed_record(
                interaction_id=f"perf-{i}",
                created_at=base_time + timedelta(seconds=i),
                decision="llm_timeout_fallback" if i % 10 == 0 else "llm_generated",
                latency_ms=float((i % 200) + 50),
            )
        )

    app = create_app(settings=cfg, runtime_factory=lambda _c: runtime)
    app.state.runtime = runtime
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        cookies = _admin_cookie(runtime)
        t0 = time.perf_counter()
        s_resp = await client.get("/admin/telemetry/summary", cookies=cookies)
        l_resp = await client.get("/admin/telemetry", cookies=cookies, params={"page": 1, "page_size": 25})
        elapsed = time.perf_counter() - t0

        assert s_resp.status_code == 200
        assert l_resp.status_code == 200
        assert s_resp.json()["total_interactions"] == 500
        assert elapsed < 2.0
