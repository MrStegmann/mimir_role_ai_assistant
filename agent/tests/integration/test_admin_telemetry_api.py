"""Integration tests for telemetry capture and /admin/telemetry/* Backoffice endpoints."""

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
from dmai_agent.api.schemas import TelemetryRecord, TelemetrySourceRef
from dmai_agent.config import Settings
from dmai_agent.persistence.admin_store import AdminStore
from dmai_agent.persistence.mongo_store import MongoPersistenceService
from dmai_agent.persistence.telemetry_store import TelemetryStore
from dmai_agent.rag.document_registry import DocumentRegistry
from dmai_agent.rag.qdrant_store import QdrantCorpusStore
from dmai_agent.rag.schemas import SearchResult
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

    def aggregate(self, _pipeline):
        raise NotImplementedError("Use Python fallback in unit/integration fake")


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
    telemetry_store = TelemetryStore(client=mongo_client, db_name=cfg.mongodb_agent_db)
    telemetry_store.collection = _InMemoryTelemetryCollection()  # type: ignore[assignment]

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
    source: str = "discord",
    decision: str = "llm_generated",
    query: str = "Consulta de prueba",
    response: str | None = "Respuesta de prueba",
    latency_ms: float | None = 150.0,
    timeout_risk: str = "ok",
    guardrail_triggered: bool = False,
) -> TelemetryRecord:
    return TelemetryRecord(
        interaction_id=interaction_id,
        created_at=created_at,
        source=source,  # type: ignore[arg-type]
        session_key="discord:thread:10" if source == "discord" else "admin:sess-1",
        query=query,
        response=response,
        intent="rules_query",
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
async def test_capture_paths_for_agent_query_and_admin_chat_and_db_failure_resilience(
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
            "retrieved_docs": [
                SimpleNamespace(
                    chunk_id="c1",
                    text="texto secreto chunk",
                    score=0.91,
                    payload=SimpleNamespace(fuente="manual.md"),
                )
            ],
        }

    cfg, runtime, telemetry_store, admin_store = _make_runtime(tmp_path, _handler)
    app = create_app(settings=cfg, runtime_factory=lambda _c: runtime)
    app.state.runtime = runtime
    session = await admin_store.create_session(title="Test")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Normal /agent/query
        r1 = await client.post(
            "/agent/query",
            headers={"X-Agent-Service-Token": SERVICE_TOKEN},
            json={
                "session_key": "discord:thread:1001",
                "query": "¿Cómo funciona la iniciativa?",
                "user_id": "111222333444555666",
            },
        )
        assert r1.status_code == 200

        # 2. Out-of-domain /agent/query
        r2 = await client.post(
            "/agent/query",
            headers={"X-Agent-Service-Token": SERVICE_TOKEN},
            json={"session_key": "discord:thread:1001", "query": "OOD"},
        )
        assert r2.status_code == 200

        # 3. Runtime error /agent/query still captures record
        with pytest.raises(RuntimeError):
            await client.post(
                "/agent/query",
                headers={"X-Agent-Service-Token": SERVICE_TOKEN},
                json={"session_key": "discord:thread:1001", "query": "BOOM"},
            )

        # 4. Cancellation /agent/query still captures record
        with pytest.raises(asyncio.CancelledError):
            await client.post(
                "/agent/query",
                headers={"X-Agent-Service-Token": SERVICE_TOKEN},
                json={"session_key": "discord:thread:1001", "query": "CANCEL"},
            )

        # 5. Backoffice test chat
        r5 = await client.post(
            f"/admin/sessions/{session.session_id}/chat",
            cookies=_admin_cookie(runtime),
            json={"query": "Prueba desde backoffice"},
        )
        assert r5.status_code == 200

        await runtime.telemetry_pipeline.flush(timeout_seconds=2.0)  # type: ignore[union-attr]

        listed = await telemetry_store.list_records(page=1, page_size=25)
        assert listed.total == 5
        decisions = {item.decision for item in listed.items}
        assert decisions == {"llm_generated", "out_of_domain_cutoff", "runtime_error", "cancelled"}
        sources = {item.source for item in listed.items}
        assert sources == {"discord", "backoffice"}

        # 6. Induced MongoDB write failure must NOT affect HTTP response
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
async def test_admin_telemetry_summary_list_filters_detail_and_errors(tmp_path: Path):
    async def _noop(_s: str, _q: str) -> dict[str, Any]:
        return {"response": "ok", "decision": "llm_generated"}

    cfg, runtime, telemetry_store, _ = _make_runtime(tmp_path, _noop)
    base_time = datetime(2026, 12, 20, 12, 0, 0, tzinfo=timezone.utc)
    records = [
        _seed_record(
            interaction_id="i-1",
            created_at=base_time,
            source="discord",
            decision="llm_generated",
            query="reglas de combate",
            latency_ms=100.0,
        ),
        _seed_record(
            interaction_id="i-2",
            created_at=base_time + timedelta(minutes=10),
            source="backoffice",
            decision="llm_timeout_fallback",
            query="consulta lenta",
            response=None,
            latency_ms=500.0,
            timeout_risk="critical",
        ),
        _seed_record(
            interaction_id="i-3",
            created_at=base_time + timedelta(minutes=20),
            source="discord",
            decision="out_of_domain_cutoff",
            query="clima hoy",
            latency_ms=50.0,
            guardrail_triggered=True,
        ),
    ]
    for rec in records:
        await telemetry_store.insert_record(rec)

    app = create_app(settings=cfg, runtime_factory=lambda _c: runtime)
    app.state.runtime = runtime
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Unauthenticated -> 401
        assert (await client.get("/admin/telemetry")).status_code == 401
        assert (await client.get("/admin/telemetry/summary")).status_code == 401
        assert (await client.get("/admin/telemetry/i-1")).status_code == 401

        cookies = _admin_cookie(runtime)

        # Inverted dates -> 422
        inv = await client.get(
            "/admin/telemetry",
            cookies=cookies,
            params={
                "from_date": "2026-12-22T00:00:00Z",
                "to_date": "2026-12-20T00:00:00Z",
            },
        )
        assert inv.status_code == 422

        # Summary (uses Python fallback automatically on FakeAsyncMongoClient)
        summary_resp = await client.get("/admin/telemetry/summary", cookies=cookies)
        assert summary_resp.status_code == 200
        summary = summary_resp.json()
        assert summary["total_interactions"] == 3
        assert summary["error_fallback_count"] == 1
        assert summary["guardrail_triggered_count"] == 1
        assert summary["timeout_risk_counts"]["critical"] == 1
        assert summary["source_counts"] == {"discord": 2, "backoffice": 1}
        assert summary["p95_latency_ms"] == 500.0

        # Combined filter + pagination
        list_resp = await client.get(
            "/admin/telemetry",
            cookies=cookies,
            params={"source": "discord", "guardrail_triggered": "true", "page": 1, "page_size": 10},
        )
        assert list_resp.status_code == 200
        data = list_resp.json()
        assert data["total"] == 1
        assert data["page"] == 1
        assert data["total_pages"] == 1
        assert data["items"][0]["interaction_id"] == "i-3"

        # Detail 200 and 404
        detail_ok = await client.get("/admin/telemetry/i-1", cookies=cookies)
        assert detail_ok.status_code == 200
        assert detail_ok.json()["query"] == "reglas de combate"

        detail_404 = await client.get("/admin/telemetry/missing", cookies=cookies)
        assert detail_404.status_code == 404

        # 503 when MongoDB unavailable
        telemetry_store.list_records = AsyncMock(side_effect=PyMongoError("down"))  # type: ignore[method-assign]
        err_503 = await client.get("/admin/telemetry", cookies=cookies)
        assert err_503.status_code == 503


@pytest.mark.asyncio
async def test_admin_telemetry_export_csv_formula_safety_json_and_truncation(tmp_path: Path):
    async def _noop(_s: str, _q: str) -> dict[str, Any]:
        return {"response": "ok", "decision": "llm_generated"}

    cfg, runtime, telemetry_store, _ = _make_runtime(tmp_path, _noop, export_limit=2)
    base_time = datetime(2026, 12, 20, 12, 0, 0, tzinfo=timezone.utc)
    for idx, q_text in enumerate(["=SUM(A1:A2)", "+cmd|test", "@danger"]):
        await telemetry_store.insert_record(
            _seed_record(
                interaction_id=f"exp-{idx}",
                created_at=base_time + timedelta(minutes=idx),
                query=q_text,
            )
        )

    app = create_app(settings=cfg, runtime_factory=lambda _c: runtime)
    app.state.runtime = runtime
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        cookies = _admin_cookie(runtime)

        # CSV export truncated to 2 of 3
        csv_resp = await client.get(
            "/admin/telemetry/export",
            cookies=cookies,
            params={"format": "csv"},
        )
        assert csv_resp.status_code == 200
        assert csv_resp.headers["X-Telemetry-Export-Count"] == "2"
        assert csv_resp.headers["X-Telemetry-Total-Matching"] == "3"
        assert csv_resp.headers["X-Telemetry-Limit"] == "2"
        assert csv_resp.headers["X-Telemetry-Truncated"] == "true"

        rows = list(csv.reader(io.StringIO(csv_resp.text)))
        assert len(rows) == 3  # header + 2 rows
        query_idx = rows[0].index("query")
        assert rows[1][query_idx].startswith("'")
        assert rows[2][query_idx].startswith("'")

        # JSON export structure
        json_resp = await client.get(
            "/admin/telemetry/export",
            cookies=cookies,
            params={"format": "json"},
        )
        assert json_resp.status_code == 200
        report = json_resp.json()
        assert report["total_matching"] == 3
        assert report["exported_count"] == 2
        assert report["truncated"] is True
        assert report["scope"] == "filtered"
        assert report["summary"]["total_interactions"] == 3
        assert len(report["items"]) == 2

        # 404 when no matches
        empty_resp = await client.get(
            "/admin/telemetry/export",
            cookies=cookies,
            params={"format": "csv", "q": "NO_MATCH_AT_ALL_XYZ"},
        )
        assert empty_resp.status_code == 404


@pytest.mark.asyncio
async def test_admin_telemetry_query_performance_under_2s(tmp_path: Path):
    """Lightweight SC-004 timing check on synthetic telemetry volume."""
    async def _noop(_s: str, _q: str) -> dict[str, Any]:
        return {"response": "ok", "decision": "llm_generated"}

    cfg, runtime, telemetry_store, _ = _make_runtime(tmp_path, _noop)
    base_time = datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)
    for i in range(500):
        await telemetry_store.insert_record(
            _seed_record(
                interaction_id=f"perf-{i}",
                created_at=base_time + timedelta(seconds=i),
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


@pytest.mark.asyncio
async def test_admin_telemetry_single_and_selection_exports_and_markdown_report(tmp_path: Path):
    async def _noop(_s: str, _q: str) -> dict[str, Any]:
        return {"response": "ok", "decision": "llm_generated"}

    cfg, runtime, telemetry_store, _ = _make_runtime(
        tmp_path,
        _noop,
        export_limit=10,
        report_limit=2,
    )
    base_time = datetime(2026, 12, 22, 10, 0, 0, tzinfo=timezone.utc)
    records = [
        _seed_record(
            interaction_id="sel-1",
            created_at=base_time,
            source="discord",
            decision="llm_generated",
            query="=FORMULA_TEST",
            response="Respuesta con ```codigo``` y | pipe",
            latency_ms=100.0,
        ),
        _seed_record(
            interaction_id="sel-2",
            created_at=base_time + timedelta(minutes=5),
            source="backoffice",
            decision="llm_timeout_fallback",
            query="Segunda consulta",
            response=None,
            latency_ms=400.0,
            timeout_risk="critical",
            guardrail_triggered=True,
        ),
        _seed_record(
            interaction_id="sel-3",
            created_at=base_time + timedelta(minutes=10),
            source="discord",
            decision="out_of_domain_cutoff",
            query="Tercera consulta",
            response="Fuera de dominio",
            latency_ms=50.0,
            timeout_risk="ok",
            guardrail_triggered=True,
        ),
    ]
    for rec in records:
        await telemetry_store.insert_record(rec)

    app = create_app(settings=cfg, runtime_factory=lambda _c: runtime)
    app.state.runtime = runtime
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Unauthenticated -> 401
        assert (await client.get("/admin/telemetry/sel-1/export", params={"format": "json"})).status_code == 401
        assert (
            await client.post(
                "/admin/telemetry/export",
                json={"format": "md", "interaction_ids": ["sel-1"]},
            )
        ).status_code == 401

        cookies = _admin_cookie(runtime)

        # Single export 404
        assert (
            await client.get(
                "/admin/telemetry/no-existe/export",
                cookies=cookies,
                params={"format": "md"},
            )
        ).status_code == 404

        # Single export JSON
        s_json = await client.get(
            "/admin/telemetry/sel-1/export",
            cookies=cookies,
            params={"format": "json"},
        )
        assert s_json.status_code == 200
        assert s_json.headers["X-Telemetry-Export-Count"] == "1"
        assert s_json.headers["X-Telemetry-Total-Matching"] == "1"
        assert s_json.headers["X-Telemetry-Truncated"] == "false"
        s_json_body = s_json.json()
        assert s_json_body["scope"] == "individual"
        assert s_json_body["summary"]["total_interactions"] == 1
        assert s_json_body["items"][0]["interaction_id"] == "sel-1"

        # Single export CSV (formula-safe)
        s_csv = await client.get(
            "/admin/telemetry/sel-1/export",
            cookies=cookies,
            params={"format": "csv"},
        )
        assert s_csv.status_code == 200
        csv_rows = list(csv.reader(io.StringIO(s_csv.text)))
        assert len(csv_rows) == 2
        q_idx = csv_rows[0].index("query")
        assert csv_rows[1][q_idx] == "'=FORMULA_TEST"

        # Single export Markdown (.md)
        s_md = await client.get(
            "/admin/telemetry/sel-1/export",
            cookies=cookies,
            params={"format": "md"},
        )
        assert s_md.status_code == 200
        assert "text/markdown" in s_md.headers["content-type"]
        assert "Individual (1 interacción)" in s_md.text
        assert "````text" in s_md.text

        # Selection export validation (empty / whitespace IDs -> 422)
        assert (
            await client.post(
                "/admin/telemetry/export",
                cookies=cookies,
                json={"format": "json", "interaction_ids": ["   "]},
            )
        ).status_code == 422

        # Selection export when none exist -> 404
        assert (
            await client.post(
                "/admin/telemetry/export",
                cookies=cookies,
                json={"format": "json", "interaction_ids": ["missing-1"]},
            )
        ).status_code == 404

        # Selection export JSON with deduplicated IDs & exact subset summary
        sel_json = await client.post(
            "/admin/telemetry/export",
            cookies=cookies,
            json={"format": "json", "interaction_ids": ["sel-1", "sel-1", "sel-2"]},
        )
        assert sel_json.status_code == 200
        assert sel_json.headers["X-Telemetry-Export-Count"] == "2"
        assert sel_json.headers["X-Telemetry-Total-Matching"] == "2"
        assert sel_json.headers["X-Telemetry-Truncated"] == "false"
        sj_body = sel_json.json()
        assert sj_body["scope"] == "selection"
        assert sj_body["summary"]["total_interactions"] == 2
        assert sj_body["summary"]["avg_latency_ms"] == 250.0
        assert sj_body["summary"]["error_fallback_count"] == 1
        assert sj_body["summary"]["error_fallback_rate"] == 50.0
        assert [item["interaction_id"] for item in sj_body["items"]] == ["sel-2", "sel-1"]

        # Selection export CSV (formula-safe)
        sel_csv = await client.post(
            "/admin/telemetry/export",
            cookies=cookies,
            json={"format": "csv", "interaction_ids": ["sel-1", "sel-2"]},
        )
        assert sel_csv.status_code == 200
        sel_rows = list(csv.reader(io.StringIO(sel_csv.text)))
        assert len(sel_rows) == 3
        id_idx = sel_rows[0].index("interaction_id")
        sel_q_idx = sel_rows[0].index("query")
        row_by_id = {r[id_idx]: r for r in sel_rows[1:]}
        assert row_by_id["sel-1"][sel_q_idx] == "'=FORMULA_TEST"

        # Selection export Markdown truncated by TELEMETRY_REPORT_MAX_RECORDS=2
        sel_md = await client.post(
            "/admin/telemetry/export",
            cookies=cookies,
            json={"format": "md", "interaction_ids": ["sel-1", "sel-2", "sel-3"]},
        )
        assert sel_md.status_code == 200
        assert sel_md.headers["X-Telemetry-Export-Count"] == "2"
        assert sel_md.headers["X-Telemetry-Total-Matching"] == "3"
        assert sel_md.headers["X-Telemetry-Limit"] == "2"
        assert sel_md.headers["X-Telemetry-Truncated"] == "true"
        assert "Advertencia de truncado" in sel_md.text
        assert "sel-3" in sel_md.text
        assert "sel-2" in sel_md.text
        assert "sel-1" not in sel_md.text
