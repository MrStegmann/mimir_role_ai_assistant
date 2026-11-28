"""Unit tests for .txt chunking, filename sanitization, and atomic document sync."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import HTTPException
from qdrant_client import QdrantClient

from dmai_agent.api.admin_documents import _decode_utf8, _sanitize_filename
from dmai_agent.rag.chunkers import chunk_text_file
from dmai_agent.rag.document_registry import DocumentRegistry
from dmai_agent.rag.qdrant_store import QdrantCorpusStore
from dmai_agent.rag.sync_service import CorpusSyncService
from tests.conftest import DeterministicFakeEmbeddingProvider, FakeAsyncMongoClient


def test_sanitize_filename_rejects_traversal_and_invalid_extensions() -> None:
    """Filename sanitizer rejects path traversal, control chars, and non-manual extensions."""
    assert _sanitize_filename("reglas_nuevas.txt") == ("reglas_nuevas.txt", "txt")
    assert _sanitize_filename("Hechizos.MD") == ("Hechizos.MD", "md")
    assert _sanitize_filename("equipo.csv") == ("equipo.csv", "csv")

    for bad_name in ("../secret.md", "sub/file.md", "sub\\file.txt", "manual.pdf", ".hidden.md", ""):
        with pytest.raises(HTTPException) as exc_info:
            _sanitize_filename(bad_name)
        assert exc_info.value.status_code == 400


def test_decode_utf8_rejects_invalid_bytes() -> None:
    """Non-UTF8 binary payloads are rejected with 400."""
    with pytest.raises(HTTPException) as exc_info:
        _decode_utf8(b"\xff\xfe\x00\x80")
    assert exc_info.value.status_code == 400


def test_chunk_text_file_splits_paragraphs_cleanly(tmp_path: Path) -> None:
    """Plain .txt files without headings are chunked on paragraph boundaries with valid metadata."""
    txt_file = tmp_path / "reglas_viaje.txt"
    txt_file.write_text(
        "Primer párrafo sobre las reglas de viaje en el mundo.\n\n"
        "Segundo párrafo sobre descanso largo y raciones de comida.",
        encoding="utf-8",
    )

    chunks = chunk_text_file(txt_file, max_chars=70)
    assert len(chunks) == 2
    assert chunks[0].payload.doc_id == "reglas_viaje"
    assert chunks[0].payload.fuente.startswith("reglas_viaje.txt :: ")
    assert chunks[1].chunk_index == 1


@pytest.mark.asyncio
async def test_sync_service_preserves_error_state_and_prevents_duplicates(tmp_path: Path) -> None:
    """Reindexing .txt replaces prior Qdrant points (zero duplicates) and records error on failure."""
    client = QdrantClient(":memory:")
    store = QdrantCorpusStore(client=client, collection_name="test_admin_docs")
    registry = DocumentRegistry(client=FakeAsyncMongoClient(), db_name="dmai_test")
    provider = DeterministicFakeEmbeddingProvider()
    sync = CorpusSyncService(store=store, registry=registry, embedding_provider=provider)

    txt_file = tmp_path / "notas_combate.txt"
    txt_file.write_text("Regla uno.\n\nRegla dos.", encoding="utf-8")
    chunks_v1 = chunk_text_file(txt_file, max_chars=25)
    rec1 = await sync.reindex_document("notas_combate", "notas_combate.txt", "txt", chunks_v1)
    assert rec1.status == "indexed"
    assert rec1.file_type == "txt"
    assert rec1.chunk_count == len(chunks_v1)

    # Reindex with shorter content -> Qdrant must have only 1 point, not len(chunks_v1) + 1
    txt_file.write_text("Regla única actualizada.", encoding="utf-8")
    chunks_v2 = chunk_text_file(txt_file, max_chars=500)
    rec2 = await sync.reindex_document("notas_combate", "notas_combate.txt", "txt", chunks_v2)
    assert rec2.chunk_count == 1
    assert client.count(collection_name="test_admin_docs", exact=True).count == 1

    # Simulate embedding failure -> MongoDB stores status='error'
    class FailingProvider(DeterministicFakeEmbeddingProvider):
        def embed_documents(self, texts):  # type: ignore[override]
            raise RuntimeError("Qdrant connection lost")

    failing_sync = CorpusSyncService(store=store, registry=registry, embedding_provider=FailingProvider())
    with pytest.raises(RuntimeError, match="Qdrant connection lost"):
        await failing_sync.reindex_document("notas_combate", "notas_combate.txt", "txt", chunks_v2)

    err_rec = await registry.get_record("notas_combate")
    assert err_rec is not None
    assert err_rec.status == "error"
    assert "Qdrant connection lost" in (err_rec.error_message or "")
