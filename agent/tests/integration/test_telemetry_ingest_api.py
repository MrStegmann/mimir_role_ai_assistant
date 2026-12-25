"""Integration tests for centralized POST /telemetry/events ingestion endpoint."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from qdrant_client import QdrantClient

from dmai_agent.api.admin_auth import AdminAuthService
from dmai_agent.api.app import AgentRuntime, create_app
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

SERVICE_TOKEN = "ingest-service-token-at-least-32-characters"


class _InMemoryCol:
    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []

    async def create_index(self, _keys, **_kwargs):
        return "ok"

    async def index_information(self):
        return {}

    async def insert_one(self, doc: dict[str, Any]):
        self.docs.append(dict(doc))
        return SimpleNamespace(inserted_id=doc.get("interaction_id"))


def _make_app(tmp_path: Path):
    bootstrap = AdminAuthService(
        Settings(
            qdrant_uri="http://localhost:6333",
            mongo_uri="mongodb://localhost:27017",
            ollama_base_url="http://localhost:11434",
            ollama_model="test-model",
            agent_service_token=SERVICE_TOKEN,
            admin_password_hash="$2b$12$" + "a" * 53,
            jwt_secret="ingest-test-jwt-secret-at-least-32-chars",
        )
    )
    cfg = Settings(
        qdrant_uri="http://localhost:6333",
        qdrant_collection="dmai_ingest_test",
        manual_dir=tmp_path / "manual",
        ollama_base_url="http://localhost:11434",
        ollama_model="test-model",
        mongo_uri="mongodb://localhost:27017",
        mongodb_agent_db="dmai_agent",
        mongodb_telemetry_db="dmai_telemetry",
        agent_service_token=SERVICE_TOKEN,
        admin_password_hash=bootstrap.hash_password("AdminPass123!"),
        jwt_secret="ingest-test-jwt-secret-at-least-32-chars",
    )
    mongo_client = FakeAsyncMongoClient()
    qdrant_client = QdrantClient(":memory:")
    qdrant_store = QdrantCorpusStore(client=qdrant_client, collection_name=cfg.qdrant_collection)
    registry = DocumentRegistry(client=mongo_client, db_name=cfg.mongodb_agent_db)
    telemetry_store = TelemetryStore(client=mongo_client, db_name=cfg.mongodb_telemetry_db)
    telemetry_store.logs_collection = _InMemoryCol()  # type: ignore[assignment]
    telemetry_store.errors_collection = _InMemoryCol()  # type: ignore[assignment]

    runtime = AgentRuntime(
        settings=cfg,
        qdrant_client=qdrant_client,
        retriever=FakeHybridRetriever(results=[]),
        llm_client=DeterministicFakeLLMClient(),
        persistence=MongoPersistenceService(client=mongo_client, db_name=cfg.mongodb_agent_db),
        workflow=SimpleNamespace(ainvoke=None),  # type: ignore[arg-type]
        model_id="test-model",
        quantization_active="none",
        admin_store=AdminStore(client=mongo_client, db_name=cfg.mongodb_agent_db),
        admin_auth=AdminAuthService(cfg),
        corpus_sync=CorpusSyncService(
            store=qdrant_store,
            registry=registry,
            embedding_provider=DeterministicFakeEmbeddingProvider(),
        ),
        telemetry_store=telemetry_store,
    )
    app = create_app(settings=cfg, runtime_factory=lambda _c: runtime)
    app.state.runtime = runtime
    return app, runtime, telemetry_store


@pytest.mark.asyncio
async def test_ingest_telemetry_events_auth_catalog_and_routing(tmp_path: Path):
    app, runtime, telemetry_store = _make_app(tmp_path)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Missing token -> 401
        r_no_auth = await client.post(
            "/telemetry/events",
            json={"origin": "error_discord_bot", "message": "Timeout"},
        )
        assert r_no_auth.status_code == 401

        # Invalid token -> 401
        r_bad_auth = await client.post(
            "/telemetry/events",
            headers={"Authorization": "Bearer wrong-token"},
            json={"origin": "error_discord_bot", "message": "Timeout"},
        )
        assert r_bad_auth.status_code == 401

        # Invalid origin (outside closed catalog) -> 422
        r_bad_origin = await client.post(
            "/telemetry/events",
            headers={"X-Agent-Service-Token": SERVICE_TOKEN},
            json={"origin": "error_unknown_service", "message": "Oops"},
        )
        assert r_bad_origin.status_code == 422

        # Valid error_discord_bot with X-Agent-Service-Token -> 202 into telemetry_errors
        r_ok = await client.post(
            "/telemetry/events",
            headers={"X-Agent-Service-Token": SERVICE_TOKEN},
            json={
                "origin": "error_discord_bot",
                "source": "discord",
                "session_key": "discord:dm:12345",
                "user_id": "12345",
                "message": "=CMD_INJECT Bearer SECRET_TOKEN_999",
                "detail": "Fallo de red con ```ticks``` | pipe",
                "error_code": "timeout",
            },
        )
        assert r_ok.status_code == 202
        body = r_ok.json()
        assert body == {"accepted": True, "record_type": "error", "origin": "error_discord_bot"}

        await runtime.telemetry_pipeline.flush(timeout_seconds=2.0)  # type: ignore[union-attr]

        assert len(telemetry_store.logs_collection.docs) == 0  # type: ignore[attr-defined]
        assert len(telemetry_store.errors_collection.docs) == 1  # type: ignore[attr-defined]
        doc = telemetry_store.errors_collection.docs[0]  # type: ignore[attr-defined]
        assert doc["record_type"] == "error"
        assert doc["origin"] == "error_discord_bot"
        assert "SECRET_TOKEN_999" not in doc["query"]
        assert doc["error_code"] == "timeout"
