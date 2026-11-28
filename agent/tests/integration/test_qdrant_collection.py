"""Integration tests for idempotent Qdrant collection & payload indexes (User Story 3 - T014)."""

from __future__ import annotations

from qdrant_client import QdrantClient

from dmai_agent.rag.qdrant_store import QdrantCorpusStore
from dmai_agent.rag.schemas import ChunkPayload, ChunkUnit, build_chunk_id


def test_idempotent_collection_and_payload_indexes_preserve_existing_points(
    qdrant_memory_client: QdrantClient,
    fake_embedding_provider,
) -> None:
    store = QdrantCorpusStore(
        client=qdrant_memory_client,
        collection_name="dmai_manual_test",
    )

    # First ensure_collection creates collection and payload indexes
    store.ensure_collection()
    assert qdrant_memory_client.collection_exists("dmai_manual_test")

    info = qdrant_memory_client.get_collection("dmai_manual_test")
    vectors_cfg = info.config.params.vectors
    assert isinstance(vectors_cfg, dict)
    assert "dense" in vectors_cfg
    assert vectors_cfg["dense"].size == 1024

    sparse_cfg = info.config.params.sparse_vectors
    assert isinstance(sparse_cfg, dict)
    assert "sparse" in sparse_cfg

    # Insert one point
    chunk = ChunkUnit(
        chunk_id=build_chunk_id("arcane_spells", 0),
        chunk_index=0,
        text="Nombre: Bola de fuego\nEfecto: 1d8 + Arcano",
        payload=ChunkPayload(
            doc_id="arcane_spells",
            tipo="hechizo",
            categoria="magia_arcana",
            nivel_rango="Básico",
            fuente="arcane_spells.csv :: Fila 4 (Bola de fuego)",
        ),
    )
    embeddings = fake_embedding_provider.embed_documents([chunk.text])
    store.upsert_chunks([chunk], embeddings)

    assert qdrant_memory_client.count("dmai_manual_test").count == 1

    # Second ensure_collection must be idempotent and preserve existing point
    store.ensure_collection()
    assert qdrant_memory_client.count("dmai_manual_test").count == 1
