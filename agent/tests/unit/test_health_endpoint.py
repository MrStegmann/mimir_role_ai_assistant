"""Unit tests for GET /health and GET /health/live endpoints (T021)."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi.testclient import TestClient

from dmai_agent.api.app import AgentRuntime, create_app
from dmai_agent.config import Settings
from dmai_agent.graph.workflow import AgentWorkflow
from dmai_agent.persistence.mongo_store import MongoPersistenceService
from dmai_agent.rag.qdrant_store import QdrantCorpusStore
from dmai_agent.rag.schemas import SearchResult
from tests.conftest import (
    DeterministicFakeLLMClient,
    FakeAsyncMongoClient,
    FakeHybridRetriever,
)


def _test_settings() -> Settings:
    return Settings(
        qdrant_uri="http://localhost:6333",
        qdrant_collection="dmai_manual",
        mongo_uri="mongodb://localhost:27017",
        mongodb_agent_db="dmai_test",
        ollama_base_url="http://localhost:11434",
        ollama_model="test-ollama-model",
        health_component_timeout_seconds=1.0,
    )


def _build_client(
    *,
    qdrant_client: object,
    llm_loaded: bool = True,
    mongo_fail: Exception | None = None,
    sample_search_results: list[SearchResult] | None = None,
) -> TestClient:
    settings = _test_settings()
    fake_mongo = FakeAsyncMongoClient()
    if mongo_fail is not None:
        fake_mongo.set_failure(mongo_fail)

    persistence = MongoPersistenceService(
        uri=settings.mongo_uri,
        db_name=settings.mongodb_agent_db,
        client=fake_mongo,
    )
    llm_client = DeterministicFakeLLMClient()
    if not llm_loaded:
        llm_client.close()

    retriever = FakeHybridRetriever(results=sample_search_results or [])
    workflow = AgentWorkflow(
        retriever=retriever,
        llm_client=llm_client,
        persistence=persistence,
    )
    runtime = AgentRuntime(
        settings=settings,
        qdrant_client=qdrant_client,
        retriever=retriever,
        llm_client=llm_client,
        persistence=persistence,
        workflow=workflow,
        model_id=llm_client.model_id,
        quantization_active=llm_client.quantization_active,
        model_loaded=llm_client.is_loaded,
    )
    app = create_app(settings=settings, runtime_factory=lambda _cfg: runtime)
    return TestClient(app)


def test_health_live_returns_200_immediately_even_when_components_down(
    qdrant_memory_client: object,
) -> None:
    """GET /health/live returns 200 with {'status': 'alive'} without authentication even if model is unloaded."""
    with _build_client(qdrant_client=qdrant_memory_client, llm_loaded=False) as client:
        resp = client.get("/health/live")
        assert resp.status_code == 200
        assert resp.json() == {"status": "alive"}


def test_health_returns_200_with_all_4_keys_when_all_healthy(
    qdrant_memory_client: object,
) -> None:
    """GET /health returns 200 and status='ok' with all 4 component keys when model, storage, database, and vector collection exist."""
    store = QdrantCorpusStore(client=qdrant_memory_client, collection_name="dmai_manual")  # type: ignore[arg-type]
    store.ensure_collection()

    with _build_client(qdrant_client=qdrant_memory_client, llm_loaded=True) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["model_loaded"] is True
        assert body["qdrant_connected"] is True
        assert body["mongodb_connected"] is True
        assert set(body["components"].keys()) == {"model", "storage", "database", "vector"}
        for comp in body["components"].values():
            assert comp == {"status": "healthy", "reason": "ok"}


def test_health_returns_503_when_model_not_loaded_or_collection_missing(
    qdrant_memory_client: object,
) -> None:
    """GET /health returns 503 with status='unavailable' when model is not loaded or vector collection is missing."""
    # Neither collection created nor model loaded -> 503 with both unhealthy
    with _build_client(qdrant_client=qdrant_memory_client, llm_loaded=False) as client:
        resp = client.get("/health")
        assert resp.status_code == 503
        body = resp.json()
        assert body["status"] == "unavailable"
        assert body["model_loaded"] is False
        assert body["qdrant_connected"] is False
        assert body["mongodb_connected"] is True
        assert set(body["components"].keys()) == {"model", "storage", "database", "vector"}
        assert body["components"]["model"] == {"status": "unhealthy", "reason": "not_loaded"}
        assert body["components"]["vector"] == {
            "status": "unhealthy",
            "reason": "collection_missing",
        }
        assert body["components"]["storage"] == {"status": "healthy", "reason": "ok"}
        assert body["components"]["database"] == {"status": "healthy", "reason": "ok"}
