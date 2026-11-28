"""Unit tests for HealthChecker per-component failures, timeouts, generic reason codes, and zero URI leakage (T020)."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any

from pymongo.errors import PyMongoError

from dmai_agent.observability.health import HealthChecker
from tests.conftest import DeterministicFakeLLMClient, FakeAsyncMongoClient


@dataclass
class _FakeCollectionDesc:
    name: str


@dataclass
class _FakeCollectionsResponse:
    collections: list[_FakeCollectionDesc]


class FakeQdrantHealthDouble:
    def __init__(
        self,
        collections: list[str] | None = None,
        fail_with: Exception | None = None,
        hang_seconds: float = 0.0,
    ) -> None:
        self.collections = ["dmai_manual"] if collections is None else collections
        self.fail_with = fail_with
        self.hang_seconds = hang_seconds

    def get_collections(self) -> _FakeCollectionsResponse:
        if self.hang_seconds > 0:
            time.sleep(self.hang_seconds)
        if self.fail_with is not None:
            raise self.fail_with
        return _FakeCollectionsResponse(
            collections=[_FakeCollectionDesc(name=c) for c in self.collections]
        )


class FakePersistenceHealthDouble:
    def __init__(
        self,
        mongo_client: FakeAsyncMongoClient,
        ping_ok: bool = True,
        ping_hang_seconds: float = 0.0,
        ping_exc: Exception | None = None,
    ) -> None:
        self._client = mongo_client
        self._db = mongo_client["dmai_test"]
        self.ping_ok = ping_ok
        self.ping_hang_seconds = ping_hang_seconds
        self.ping_exc = ping_exc

    async def ping(self) -> bool:
        if self.ping_hang_seconds > 0:
            await asyncio.sleep(self.ping_hang_seconds)
        if self.ping_exc is not None:
            raise self.ping_exc
        return self.ping_ok


async def test_health_checker_all_components_healthy() -> None:
    """When all 4 components are operational, HealthChecker returns status='ok' and all 4 reasons='ok'."""
    mongo_client = FakeAsyncMongoClient()
    persistence = FakePersistenceHealthDouble(mongo_client=mongo_client, ping_ok=True)
    llm_client = DeterministicFakeLLMClient()
    qdrant_client = FakeQdrantHealthDouble(collections=["dmai_manual"])

    checker = HealthChecker(
        llm_client=llm_client,
        persistence=persistence,
        qdrant_client=qdrant_client,
        collection_name="dmai_manual",
        component_timeout_seconds=0.5,
    )
    report = await checker.check()

    assert report.status == "ok"
    assert report.model_loaded is True
    assert report.qdrant_connected is True
    assert report.mongodb_connected is True
    assert report.components.model.status == "healthy"
    assert report.components.model.reason == "ok"
    assert report.components.storage.status == "healthy"
    assert report.components.storage.reason == "ok"
    assert report.components.database.status == "healthy"
    assert report.components.database.reason == "ok"
    assert report.components.vector.status == "healthy"
    assert report.components.vector.reason == "ok"


async def test_health_checker_identifies_each_degraded_component_with_generic_reason_and_no_sensitive_leaks() -> None:
    """Each failing component marks status='unavailable' and maps exceptions to generic codes without str(exc) or URIs."""
    secret_uri = "mongodb+srv://admin:supersecretpassword@cluster0.private.example.net/dmai"
    secret_qdrant = "https://qdrant-secret-token@private-qdrant.example.com:6333"

    # 1. Model not loaded
    mongo_client = FakeAsyncMongoClient()
    persistence = FakePersistenceHealthDouble(mongo_client=mongo_client)
    unloaded_llm = DeterministicFakeLLMClient()
    unloaded_llm.close()
    qdrant_ok = FakeQdrantHealthDouble(collections=["dmai_manual"])

    report_model = await HealthChecker(
        llm_client=unloaded_llm,
        persistence=persistence,
        qdrant_client=qdrant_ok,
        collection_name="dmai_manual",
    ).check()
    assert report_model.status == "unavailable"
    assert report_model.components.model.status == "unhealthy"
    assert report_model.components.model.reason == "not_loaded"
    assert report_model.components.storage.status == "healthy"
    assert report_model.components.database.status == "healthy"
    assert report_model.components.vector.status == "healthy"

    # 2. Storage (documents collection) failure with sensitive URI in exception
    mongo_client["dmai_test"]["documents"].fail_with = PyMongoError(
        f"Failed connecting to {secret_uri}"
    )
    report_storage = await HealthChecker(
        llm_client=DeterministicFakeLLMClient(),
        persistence=persistence,
        qdrant_client=qdrant_ok,
        collection_name="dmai_manual",
    ).check()
    assert report_storage.status == "unavailable"
    assert report_storage.components.storage.status == "unhealthy"
    assert report_storage.components.storage.reason == "unreachable"
    assert report_storage.components.database.status == "healthy"
    serialized_storage = report_storage.model_dump_json()
    assert "supersecretpassword" not in serialized_storage
    assert "mongodb+srv://" not in serialized_storage

    # 3. Database ping failure
    mongo_client_2 = FakeAsyncMongoClient()
    persistence_db_down = FakePersistenceHealthDouble(
        mongo_client=mongo_client_2,
        ping_ok=False,
    )
    report_db = await HealthChecker(
        llm_client=DeterministicFakeLLMClient(),
        persistence=persistence_db_down,
        qdrant_client=qdrant_ok,
        collection_name="dmai_manual",
    ).check()
    assert report_db.status == "unavailable"
    assert report_db.components.database.status == "unhealthy"
    assert report_db.components.database.reason == "unreachable"
    assert report_db.components.storage.status == "healthy"

    # 4. Vector collection missing
    qdrant_missing = FakeQdrantHealthDouble(collections=["other_collection"])
    report_vec_missing = await HealthChecker(
        llm_client=DeterministicFakeLLMClient(),
        persistence=FakePersistenceHealthDouble(mongo_client=mongo_client_2),
        qdrant_client=qdrant_missing,
        collection_name="dmai_manual",
    ).check()
    assert report_vec_missing.status == "unavailable"
    assert report_vec_missing.components.vector.status == "unhealthy"
    assert report_vec_missing.components.vector.reason == "collection_missing"

    # 5. Vector exception with sensitive URI
    qdrant_err = FakeQdrantHealthDouble(
        fail_with=ConnectionError(f"Cannot reach {secret_qdrant}")
    )
    report_vec_err = await HealthChecker(
        llm_client=DeterministicFakeLLMClient(),
        persistence=FakePersistenceHealthDouble(mongo_client=mongo_client_2),
        qdrant_client=qdrant_err,
        collection_name="dmai_manual",
    ).check()
    assert report_vec_err.status == "unavailable"
    assert report_vec_err.components.vector.status == "unhealthy"
    assert report_vec_err.components.vector.reason == "unreachable"
    serialized_vec = report_vec_err.model_dump_json()
    assert "qdrant-secret-token" not in serialized_vec
    assert "private-qdrant.example.com" not in serialized_vec


async def test_health_checker_enforces_per_component_timeout_in_parallel() -> None:
    """Hanging component times out with reason='timeout' within component_timeout_seconds (< 5 s per SC-005)."""
    mongo_client = FakeAsyncMongoClient()
    persistence = FakePersistenceHealthDouble(
        mongo_client=mongo_client,
        ping_hang_seconds=0.3,
    )
    qdrant_hang = FakeQdrantHealthDouble(hang_seconds=0.3)

    checker = HealthChecker(
        llm_client=DeterministicFakeLLMClient(),
        persistence=persistence,
        qdrant_client=qdrant_hang,
        collection_name="dmai_manual",
        component_timeout_seconds=0.05,
    )
    start = time.perf_counter()
    report = await checker.check()
    elapsed = time.perf_counter() - start

    assert elapsed < 0.5
    assert report.status == "unavailable"
    assert report.components.database.status == "unhealthy"
    assert report.components.database.reason == "timeout"
    assert report.components.vector.status == "unhealthy"
    assert report.components.vector.reason == "timeout"
    assert report.components.model.status == "healthy"
    assert report.components.storage.status == "healthy"
