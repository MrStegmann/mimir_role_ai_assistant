"""Unit tests for MongoDB-backed DocumentRegistry and CorpusSyncService (User Story 4 - T019)."""

from __future__ import annotations

import asyncio
from typing import Sequence
from unittest.mock import MagicMock

import pytest
from qdrant_client import QdrantClient

from dmai_agent.rag.document_registry import DocumentRegistry
from dmai_agent.rag.qdrant_store import QdrantCorpusStore
from dmai_agent.rag.schemas import (
    ChunkPayload,
    ChunkUnit,
    DocumentRecord,
    build_chunk_id,
)
from dmai_agent.rag.sync_service import CorpusSyncService
from tests.conftest import FakeAsyncMongoClient, FakeAsyncMongoCollection


def _make_chunks(doc_id: str, count: int) -> list[ChunkUnit]:
    return [
        ChunkUnit(
            chunk_id=build_chunk_id(doc_id, idx),
            chunk_index=idx,
            text=f"Contenido de prueba {idx} para {doc_id}",
            payload=ChunkPayload(
                doc_id=doc_id,
                tipo="hechizo",
                categoria="magia_arcana",
                nivel_rango="Básico",
                fuente=f"{doc_id}.csv :: Fila {idx + 2}",
            ),
        )
        for idx in range(count)
    ]


async def test_document_registry_mongodb_indexes_and_crud(
    fake_documents_collection: FakeAsyncMongoCollection,
) -> None:
    registry = DocumentRegistry(collection=fake_documents_collection)
    assert await registry.ensure_indexes() is True
    assert any(idx.get("name") == "uq_doc_id" and idx.get("unique") is True for idx in fake_documents_collection.indexes)

    async def _write_doc(i: int) -> None:
        record = DocumentRecord(
            doc_id=f"doc_{i:02d}",
            filename=f"doc_{i:02d}.md",
            file_type="md",
            status="indexed",
            chunk_count=i + 1,
        )
        await registry.upsert_record(record)

    await asyncio.gather(*[_write_doc(i) for i in range(12)])

    records = await registry.list_records()
    assert len(records) == 12
    assert [r.doc_id for r in records] == sorted(r.doc_id for r in records)

    doc_5 = await registry.get_record("doc_05")
    assert doc_5 is not None
    assert doc_5.chunk_count == 6

    # Upsert updates existing doc_id without duplicating
    updated_5 = DocumentRecord(
        doc_id="doc_05",
        filename="doc_05.md",
        file_type="md",
        status="indexed",
        chunk_count=99,
    )
    await registry.upsert_record(updated_5)
    assert len(await registry.list_records()) == 12
    reloaded_5 = await registry.get_record("doc_05")
    assert reloaded_5 is not None
    assert reloaded_5.chunk_count == 99

    assert await registry.delete_record("doc_05") is True
    assert await registry.get_record("doc_05") is None
    assert await registry.delete_record("doc_05") is False


def test_document_registry_requires_uri_when_no_client_or_collection() -> None:
    with pytest.raises(ValueError, match="MONGO_URI"):
        DocumentRegistry()


async def test_sync_service_reindex_replaces_old_points_and_updates_mongodb(
    fake_mongo_client: FakeAsyncMongoClient,
    qdrant_memory_client: QdrantClient,
    fake_embedding_provider,
) -> None:
    registry = DocumentRegistry(client=fake_mongo_client, db_name="dmai_sync_db")
    store = QdrantCorpusStore(client=qdrant_memory_client, collection_name="dmai_sync_test")
    sync = CorpusSyncService(
        store=store,
        registry=registry,
        embedding_provider=fake_embedding_provider,
        batch_size=2,
    )

    # Initial indexing with 4 chunks
    initial_chunks = _make_chunks("arcane_spells", 4)
    rec1 = await sync.reindex_document(
        doc_id="arcane_spells",
        filename="arcane_spells.csv",
        file_type="csv",
        chunks=initial_chunks,
    )
    assert rec1.status == "indexed"
    assert rec1.chunk_count == 4
    assert qdrant_memory_client.count("dmai_sync_test").count == 4

    # Reindex same doc_id with only 2 chunks -> must delete old 4 points and leave exactly 2 (0 orphans)
    updated_chunks = _make_chunks("arcane_spells", 2)
    rec2 = await sync.reindex_document(
        doc_id="arcane_spells",
        filename="arcane_spells.csv",
        file_type="csv",
        chunks=updated_chunks,
    )
    assert rec2.status == "indexed"
    assert rec2.chunk_count == 2
    assert qdrant_memory_client.count("dmai_sync_test").count == 2

    stored_rec = await registry.get_record("arcane_spells")
    assert stored_rec is not None
    assert stored_rec.status == "indexed"
    assert stored_rec.chunk_count == 2
    assert stored_rec.error_message is None


async def test_sync_service_delete_document_and_noop_when_absent(
    fake_mongo_client: FakeAsyncMongoClient,
    qdrant_memory_client: QdrantClient,
    fake_embedding_provider,
) -> None:
    registry = DocumentRegistry(client=fake_mongo_client, db_name="dmai_delete_db")
    store = QdrantCorpusStore(client=qdrant_memory_client, collection_name="dmai_delete_test")
    sync = CorpusSyncService(
        store=store,
        registry=registry,
        embedding_provider=fake_embedding_provider,
    )

    chunks = _make_chunks("shadow_spells", 3)
    await sync.reindex_document(
        doc_id="shadow_spells",
        filename="shadow_spells.csv",
        file_type="csv",
        chunks=chunks,
    )
    assert qdrant_memory_client.count("dmai_delete_test").count == 3
    assert await registry.get_record("shadow_spells") is not None

    # Delete existing document
    await sync.delete_document("shadow_spells")
    assert qdrant_memory_client.count("dmai_delete_test").count == 0
    assert await registry.get_record("shadow_spells") is None

    # Deleting absent document is a safe no-op
    await sync.delete_document("non_existent_doc_id")
    assert await registry.get_record("non_existent_doc_id") is None


async def test_sync_service_records_error_status_on_simulated_upsert_failure(
    fake_mongo_client: FakeAsyncMongoClient,
    qdrant_memory_client: QdrantClient,
    fake_embedding_provider,
) -> None:
    registry = DocumentRegistry(client=fake_mongo_client, db_name="dmai_error_db")
    store = QdrantCorpusStore(client=qdrant_memory_client, collection_name="dmai_error_test")
    store.upsert_chunks = MagicMock(side_effect=RuntimeError("Fallo simulado de escritura en Qdrant"))  # type: ignore[method-assign]

    sync = CorpusSyncService(
        store=store,
        registry=registry,
        embedding_provider=fake_embedding_provider,
    )

    chunks: Sequence[ChunkUnit] = _make_chunks("broken_doc", 2)
    with pytest.raises(RuntimeError, match="Fallo simulado de escritura en Qdrant"):
        await sync.reindex_document(
            doc_id="broken_doc",
            filename="broken_doc.md",
            file_type="md",
            chunks=chunks,
        )

    err_record = await registry.get_record("broken_doc")
    assert err_record is not None
    assert err_record.status == "error"
    assert err_record.chunk_count == 0
    assert err_record.error_message is not None
    assert "Fallo simulado" in err_record.error_message
