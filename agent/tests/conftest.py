"""Shared pytest fixtures and deterministic doubles for DMAI RAG and conversational agent tests."""

from __future__ import annotations

import asyncio
import hashlib
import math
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

# Synthesized test-only defaults so importing dmai_agent.api.app succeeds offline under fail-closed Settings.
os.environ.setdefault("AGENT_SERVICE_TOKEN", "s" * 40)
os.environ.setdefault("JWT_SECRET", "j" * 40)
os.environ.setdefault("ADMIN_PASSWORD_HASH", "$2b$12$" + ("a" * 53))

import pytest
from pymongo.errors import DuplicateKeyError
from qdrant_client import QdrantClient

from dmai_agent.rag.schemas import ChunkPayload, SearchFilter, SearchResult

TOKEN_RE = re.compile(r"[a-záéíóúüñ0-9]+", re.IGNORECASE)


@dataclass(frozen=True)
class FakeHybridEmbedding:
    """Lightweight hybrid embedding matching HybridEmbedding contract."""

    dense: list[float]
    sparse_indices: list[int]
    sparse_values: list[float]


class DeterministicFakeEmbeddingProvider:
    """Deterministic local test double producing 1024-d L2-normalized dense + lexical sparse vectors."""

    def __init__(self, dim: int = 1024) -> None:
        self.dim = dim

    def _encode_one(self, text: str) -> FakeHybridEmbedding:
        tokens = TOKEN_RE.findall(text.lower())
        if not tokens:
            tokens = ["_empty_"]

        dense = [0.0] * self.dim
        sparse_map: dict[int, float] = {}

        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            # Map token into multiple dense dimensions for semantic overlap
            for offset in range(0, 16, 4):
                idx = int.from_bytes(digest[offset : offset + 2], "big") % self.dim
                sign = 1.0 if (digest[offset + 2] % 2 == 0) else -1.0
                dense[idx] += sign * (1.0 + (digest[offset + 3] / 255.0))

            # Map token into a deterministic 250,000-vocab sparse index
            sparse_idx = (int.from_bytes(digest[16:20], "big") % 250000) + 1
            sparse_map[sparse_idx] = sparse_map.get(sparse_idx, 0.0) + 1.0

        norm = math.sqrt(sum(v * v for v in dense)) or 1.0
        dense_normalized = [v / norm for v in dense]

        sorted_items = sorted(sparse_map.items(), key=lambda item: item[0])
        sparse_indices = [k for k, _ in sorted_items]
        sparse_values = [float(v) for _, v in sorted_items]

        return FakeHybridEmbedding(
            dense=dense_normalized,
            sparse_indices=sparse_indices,
            sparse_values=sparse_values,
        )

    def embed_documents(self, texts: Sequence[str]) -> list[FakeHybridEmbedding]:
        return [self._encode_one(t) for t in texts]

    def embed_query(self, text: str) -> FakeHybridEmbedding:
        return self._encode_one(text)


class FakeHybridRetriever:
    """Configurable test double for HybridRetriever recording calls and returning canned SearchResults."""

    def __init__(
        self,
        results: list[SearchResult] | None = None,
        default_score_threshold: float | None = 0.015,
    ) -> None:
        self.results = list(results or [])
        self.default_score_threshold = default_score_threshold
        self.calls: list[dict[str, object]] = []

    def search(
        self,
        query: str,
        filters: SearchFilter | None = None,
        limit: int | None = None,
        score_threshold: float | None = None,
    ) -> list[SearchResult]:
        self.calls.append(
            {
                "query": query,
                "filters": filters,
                "limit": limit,
                "score_threshold": score_threshold,
            }
        )
        return list(self.results)


class DeterministicFakeLLMClient:
    """Deterministic LLMClient double with asyncio.Lock serialization and optional simulated latency."""

    def __init__(
        self,
        canned_response: str = "Según el manual oficial, la iniciativa se determina con 1d10 más Agilidad.",
        delay_seconds: float = 0.0,
        model_id: str = "test-ollama-model",
        quantization_active: str = "ollama",
    ) -> None:
        self.canned_response = canned_response
        self.delay_seconds = delay_seconds
        self.model_id = model_id
        self.quantization_active = quantization_active
        self._lock = asyncio.Lock()
        self.closed = False
        self.calls: list[dict[str, str]] = []

    @property
    def is_loaded(self) -> bool:
        return not self.closed

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        async with self._lock:
            self.calls.append({"system_prompt": system_prompt, "user_prompt": user_prompt})
            if self.delay_seconds > 0:
                await asyncio.sleep(self.delay_seconds)
            return self.canned_response

    def close(self) -> None:
        self.closed = True


class ScriptedLLMClient:
    """Deterministic LLMClient double whose output depends on the system prompt.

    Used by rules_rag tests to emulate query-construction JSON, free-text generation,
    and fidelity JSON in the same subgraph invocation without any network access.
    """

    def __init__(self, responder: Any) -> None:
        self.responder = responder
        self.calls: list[dict[str, str]] = []
        self.closed = False

    @property
    def is_loaded(self) -> bool:
        return not self.closed

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append({"system_prompt": system_prompt, "user_prompt": user_prompt})
        return str(self.responder(system_prompt, user_prompt))

    def close(self) -> None:
        self.closed = True


@dataclass(frozen=True)
class _FakeDeleteResult:
    deleted_count: int


@dataclass(frozen=True)
class _FakeUpdateResult:
    matched_count: int
    modified_count: int
    upserted_id: str | None = None


class FakeAsyncCursor:
    """In-memory async Motor cursor supporting .sort(), async iteration, and .to_list()."""

    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = [dict(d) for d in docs]
        self._idx = 0

    def sort(self, key_or_list: str | Sequence[tuple[str, int]], direction: int = 1) -> FakeAsyncCursor:
        if isinstance(key_or_list, str):
            specs = [(key_or_list, direction)]
        else:
            specs = list(key_or_list)
        for field_name, dir_val in reversed(specs):
            reverse = dir_val < 0
            self._docs.sort(key=lambda d: d.get(field_name), reverse=reverse)
        return self

    def __aiter__(self) -> FakeAsyncCursor:
        self._idx = 0
        return self

    async def __anext__(self) -> dict[str, Any]:
        if self._idx >= len(self._docs):
            raise StopAsyncIteration
        item = dict(self._docs[self._idx])
        self._idx += 1
        return item

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        if length is None or length < 0:
            return [dict(d) for d in self._docs]
        return [dict(d) for d in self._docs[:length]]


class FakeAsyncMongoCollection:
    """In-memory async Motor collection double supporting CRUD, sorting cursors, and unique indexes."""

    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []
        self.indexes: list[dict[str, Any]] = []
        self.fail_with: Exception | None = None

    def _check_fail(self) -> None:
        if self.fail_with is not None:
            raise self.fail_with

    @staticmethod
    def _matches(doc: dict[str, Any], flt: dict[str, Any]) -> bool:
        return all(doc.get(k) == v for k, v in flt.items())

    def _check_unique_indexes(self, candidate: dict[str, Any], ignore_doc: dict[str, Any] | None = None) -> None:
        for idx in self.indexes:
            if not idx.get("unique"):
                continue
            partial = idx.get("partialFilterExpression")
            if isinstance(partial, dict) and not self._matches(candidate, partial):
                continue
            keys = idx.get("keys", [])
            key_fields = [k[0] if isinstance(k, tuple) else k for k in keys]
            if not key_fields:
                continue
            for existing in self.docs:
                if existing is ignore_doc:
                    continue
                if isinstance(partial, dict) and not self._matches(existing, partial):
                    continue
                if all(existing.get(f) == candidate.get(f) for f in key_fields):
                    raise DuplicateKeyError(f"Duplicate key for unique index {idx.get('name', key_fields)}")

    async def create_index(self, keys: Any, **kwargs: Any) -> str:
        self._check_fail()
        name = kwargs.get("name", "idx")
        existing_names = {i.get("name") for i in self.indexes}
        if name not in existing_names:
            self.indexes.append({"keys": keys, **kwargs})
        return str(name)

    async def find_one(self, flt: dict[str, Any] | None = None) -> dict[str, Any] | None:
        self._check_fail()
        query = flt or {}
        for doc in self.docs:
            if self._matches(doc, query):
                return dict(doc)
        return None

    def find(self, flt: dict[str, Any] | None = None, projection: dict[str, Any] | None = None) -> FakeAsyncCursor:
        self._check_fail()
        query = flt or {}
        matched = [dict(doc) for doc in self.docs if self._matches(doc, query)]
        return FakeAsyncCursor(matched)

    async def insert_one(self, doc: dict[str, Any]) -> None:
        self._check_fail()
        copy_doc = dict(doc)
        self._check_unique_indexes(copy_doc)
        self.docs.append(copy_doc)

    async def update_one(
        self,
        flt: dict[str, Any],
        update: dict[str, Any],
        upsert: bool = False,
    ) -> _FakeUpdateResult:
        self._check_fail()
        set_data = dict(update.get("$set", {}))
        set_on_insert = dict(update.get("$setOnInsert", {}))
        for doc in self.docs:
            if self._matches(doc, flt):
                merged = dict(doc)
                merged.update(set_data)
                self._check_unique_indexes(merged, ignore_doc=doc)
                doc.update(set_data)
                return _FakeUpdateResult(matched_count=1, modified_count=1)
        if upsert:
            new_doc = dict(flt)
            new_doc.update(set_on_insert)
            new_doc.update(set_data)
            self._check_unique_indexes(new_doc)
            self.docs.append(new_doc)
            return _FakeUpdateResult(matched_count=0, modified_count=0, upserted_id="upserted")
        return _FakeUpdateResult(matched_count=0, modified_count=0)

    async def update_many(self, flt: dict[str, Any], update: dict[str, Any]) -> _FakeUpdateResult:
        self._check_fail()
        set_data = dict(update.get("$set", {}))
        matched = 0
        for doc in self.docs:
            if self._matches(doc, flt):
                doc.update(set_data)
                matched += 1
        return _FakeUpdateResult(matched_count=matched, modified_count=matched)

    async def delete_one(self, flt: dict[str, Any]) -> _FakeDeleteResult:
        self._check_fail()
        for idx, doc in enumerate(self.docs):
            if self._matches(doc, flt):
                del self.docs[idx]
                return _FakeDeleteResult(deleted_count=1)
        return _FakeDeleteResult(deleted_count=0)

    async def delete_many(self, flt: dict[str, Any]) -> _FakeDeleteResult:
        self._check_fail()
        query = flt or {}
        kept: list[dict[str, Any]] = []
        deleted = 0
        for doc in self.docs:
            if self._matches(doc, query):
                deleted += 1
            else:
                kept.append(doc)
        self.docs = kept
        return _FakeDeleteResult(deleted_count=deleted)


class _FakeMongoAdmin:
    def __init__(self, client: FakeAsyncMongoClient) -> None:
        self._client = client

    async def command(self, cmd: str) -> dict[str, int]:
        if self._client.fail_with is not None:
            raise self._client.fail_with
        return {"ok": 1}


class FakeAsyncMongoDatabase:
    """In-memory database mapping collection names to FakeAsyncMongoCollection."""

    def __init__(self, client: FakeAsyncMongoClient) -> None:
        self._client = client
        self.collections: dict[str, FakeAsyncMongoCollection] = {}

    def __getitem__(self, name: str) -> FakeAsyncMongoCollection:
        if name not in self.collections:
            col = FakeAsyncMongoCollection()
            col.fail_with = self._client.fail_with
            self.collections[name] = col
        return self.collections[name]


class FakeAsyncMongoClient:
    """In-memory async Motor client double for isolated unit and integration tests."""

    def __init__(self) -> None:
        self.databases: dict[str, FakeAsyncMongoDatabase] = {}
        self.fail_with: Exception | None = None
        self.admin = _FakeMongoAdmin(self)
        self.closed = False

    def __getitem__(self, db_name: str) -> FakeAsyncMongoDatabase:
        if db_name not in self.databases:
            self.databases[db_name] = FakeAsyncMongoDatabase(self)
        return self.databases[db_name]

    def set_failure(self, exc: Exception | None) -> None:
        self.fail_with = exc
        for db in self.databases.values():
            for col in db.collections.values():
                col.fail_with = exc

    def close(self) -> None:
        self.closed = True


@pytest.fixture()
def manual_dir() -> Path:
    """Return path to the repository docs/manual directory."""
    repo_root = Path(__file__).resolve().parents[2]
    path = repo_root / "docs" / "manual"
    assert path.exists(), f"Expected manual directory at {path}"
    return path


@pytest.fixture()
def fake_embedding_provider() -> DeterministicFakeEmbeddingProvider:
    """Return deterministic embedding provider for fast unit & integration tests."""
    return DeterministicFakeEmbeddingProvider(dim=1024)


@pytest.fixture()
def qdrant_memory_client() -> QdrantClient:
    """Return an isolated in-memory QdrantClient instance."""
    client = QdrantClient(location=":memory:")
    yield client
    client.close()


@pytest.fixture()
def fake_mongo_client() -> FakeAsyncMongoClient:
    """Return an isolated in-memory Motor client double."""
    return FakeAsyncMongoClient()


@pytest.fixture()
def fake_documents_collection(fake_mongo_client: FakeAsyncMongoClient) -> FakeAsyncMongoCollection:
    """Return an isolated in-memory MongoDB 'documents' collection double."""
    return fake_mongo_client["dmai_test"]["documents"]


@pytest.fixture()
def sample_search_results() -> list[SearchResult]:
    """Return sample SearchResult chunks from the official manual."""
    return [
        SearchResult(
            chunk_id="chunk-iniciativa-1",
            text="La iniciativa en combate se determina lanzando 1d10 y sumando el modificador de Agilidad.",
            score=0.032,
            payload=ChunkPayload(
                doc_id="gu_a_oficial_de_combate_v1_0",
                tipo="regla",
                categoria="combate",
                nivel_rango="general",
                fuente="gu_a_oficial_de_combate_v1_0.md :: 1. Iniciativa y Orden de Turnos",
            ),
        ),
        SearchResult(
            chunk_id="chunk-razas-1",
            text="Razas disponibles: Humano, Enano, Elfo de la Noche y Orco. Profesiones: Herrería, Alquimia y Encantamiento.",
            score=0.028,
            payload=ChunkPayload(
                doc_id="manual_de_creaci_n_de_personaje_v1_0",
                tipo="regla",
                categoria="razas_linajes",
                nivel_rango="general",
                fuente="manual_de_creaci_n_de_personaje_v1_0.md :: 2. Razas y Linajes",
            ),
        ),
    ]


@pytest.fixture()
def fake_llm_client() -> DeterministicFakeLLMClient:
    """Return a fast deterministic LLMClient test double."""
    return DeterministicFakeLLMClient()
