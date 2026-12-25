"""Integration tests for HybridRetriever RRF search, metadata filters, and score_threshold (User Story 3 - T015)."""

from __future__ import annotations

from pathlib import Path

from loguru import logger
from qdrant_client import QdrantClient

from dmai_agent.config import Settings
from dmai_agent.rag.document_registry import DocumentRegistry
from dmai_agent.rag.ingest import ingest_manual_directory, run_query
from dmai_agent.rag.qdrant_store import QdrantCorpusStore
from dmai_agent.rag.retriever import HybridRetriever
from dmai_agent.rag.schemas import (
    ChunkPayload,
    ChunkUnit,
    SearchFilter,
    build_chunk_id,
)


def _seed_sample_chunks(
    store: QdrantCorpusStore,
    fake_embedding_provider,
) -> list[ChunkUnit]:
    store.ensure_collection()
    chunks = [
        ChunkUnit(
            chunk_id=build_chunk_id("arcane_spells", 0),
            chunk_index=0,
            text=(
                "Documento: arcane_spells.csv | Entrada: Bola de fuego\n"
                "Nombre: Bola de fuego\nTipo: Conjuración\nTipo de hechizo: Básico\n"
                "Efecto: 1d8 + Arcano\nDescripción: Una bola de fuego ardiente. Aplica Incendiado 4 turnos."
            ),
            payload=ChunkPayload(
                doc_id="arcane_spells",
                tipo="hechizo",
                categoria="magia_arcana",
                nivel_rango="Básico",
                fuente="arcane_spells.csv :: Fila 4 (Bola de fuego)",
            ),
        ),
        ChunkUnit(
            chunk_id=build_chunk_id("arcane_spells", 1),
            chunk_index=1,
            text=(
                "Documento: arcane_spells.csv | Entrada: Pica glacial\n"
                "Nombre: Pica glacial\nTipo: Conjuración\nTipo de hechizo: Potente\n"
                "Efecto: 1d10 + Arcano\nDescripción: Una gigantesca estalactita de hielo que aplica Congelado."
            ),
            payload=ChunkPayload(
                doc_id="arcane_spells",
                tipo="hechizo",
                categoria="magia_arcana",
                nivel_rango="Potente",
                fuente="arcane_spells.csv :: Fila 13 (Pica glacial)",
            ),
        ),
        ChunkUnit(
            chunk_id=build_chunk_id("gu_a_oficial_de_combate_v1_0", 0),
            chunk_index=0,
            text=(
                "[Guía Oficial de Combate > 1. Iniciativa y Orden de Turnos]\n\n"
                "Cuando comienza un combate, todos los personajes involucrados lanzan 1D100 "
                "para determinar el orden de actuación de mayor a menor."
            ),
            payload=ChunkPayload(
                doc_id="gu_a_oficial_de_combate_v1_0",
                tipo="regla",
                categoria="combate",
                nivel_rango="general",
                fuente="gu_a_oficial_de_combate_v1_0.md :: 1. Iniciativa y Orden de Turnos",
            ),
        ),
        ChunkUnit(
            chunk_id=build_chunk_id("rasgos_positivos", 0),
            chunk_index=0,
            text=(
                "Documento: rasgos_positivos.csv | Entrada: Ágil\n"
                "Rasgo: Ágil\nDescripcion: Mejora Def. Ágil (+1 por nivel, y a nivel 3 también Acrobacias +1)."
            ),
            payload=ChunkPayload(
                doc_id="rasgos_positivos",
                tipo="rasgo",
                categoria="rasgos",
                nivel_rango="3 niveles",
                fuente="rasgos_positivos.csv :: Fila 3 (Ágil)",
            ),
        ),
    ]
    embeddings = fake_embedding_provider.embed_documents([c.text for c in chunks])
    store.upsert_chunks(chunks, embeddings)
    return chunks


def test_hybrid_rrf_search_exact_and_conceptual(
    qdrant_memory_client: QdrantClient,
    fake_embedding_provider,
) -> None:
    store = QdrantCorpusStore(client=qdrant_memory_client, collection_name="dmai_hybrid_test")
    _seed_sample_chunks(store, fake_embedding_provider)

    retriever = HybridRetriever(
        store=store,
        embedding_provider=fake_embedding_provider,
        default_top_k=3,
    )

    # Exact spell name query
    results = retriever.search("Bola de fuego Incendiado")
    assert len(results) >= 1
    assert results[0].payload.doc_id == "arcane_spells"
    assert "Bola de fuego" in results[0].text
    assert results[0].score > 0.0

    # Conceptual combat rule query
    rule_results = retriever.search("iniciativa combate orden de actuación 1D100")
    assert len(rule_results) >= 1
    assert rule_results[0].payload.tipo == "regla"
    assert rule_results[0].payload.categoria == "combate"


def test_hybrid_search_metadata_filters(
    qdrant_memory_client: QdrantClient,
    fake_embedding_provider,
) -> None:
    store = QdrantCorpusStore(client=qdrant_memory_client, collection_name="dmai_filter_test")
    _seed_sample_chunks(store, fake_embedding_provider)

    retriever = HybridRetriever(
        store=store,
        embedding_provider=fake_embedding_provider,
        default_top_k=5,
    )

    # Filter by tipo="rasgo"
    rasgo_results = retriever.search(
        "Defensa Ágil",
        filters=SearchFilter(tipo="rasgo"),
    )
    assert len(rasgo_results) == 1
    assert rasgo_results[0].payload.tipo == "rasgo"
    assert rasgo_results[0].payload.categoria == "rasgos"

    # Filter by categoria="combate" and doc_id
    combate_results = retriever.search(
        "combate",
        filters=SearchFilter(categoria="combate", doc_id="gu_a_oficial_de_combate_v1_0"),
    )
    assert len(combate_results) == 1
    assert combate_results[0].payload.doc_id == "gu_a_oficial_de_combate_v1_0"


def test_hybrid_search_score_threshold_returns_empty_and_logs_scores(
    qdrant_memory_client: QdrantClient,
    fake_embedding_provider,
) -> None:
    store = QdrantCorpusStore(client=qdrant_memory_client, collection_name="dmai_threshold_test")
    _seed_sample_chunks(store, fake_embedding_provider)

    retriever = HybridRetriever(
        store=store,
        embedding_provider=fake_embedding_provider,
        default_top_k=3,
        default_score_threshold=1.5,  # RRF scores are <= 1.0 (0.5 per rank-1 branch), so > 1.0 rejects all
    )

    captured_logs: list[str] = []
    sink_id = logger.add(lambda msg: captured_logs.append(str(msg)), level="INFO")
    try:
        results = retriever.search("consulta fuera de dominio sobre naves espaciales")
    finally:
        logger.remove(sink_id)

    assert results == []
    assert any("score_threshold" in entry or "evaluated_scores" in entry for entry in captured_logs)


async def test_end_to_end_full_manual_ingestion_and_bola_de_fuego_query(
    manual_dir: Path,
    qdrant_memory_client: QdrantClient,
    fake_embedding_provider,
    fake_mongo_client,
) -> None:
    import time

    settings = Settings(
        qdrant_uri=":memory:",
        qdrant_collection="dmai_manual",
        mongo_uri="mongodb://localhost:27017",
        mongodb_agent_db="dmai_e2e_test",
        ollama_base_url="http://localhost:11434",
        ollama_model="test-ollama-model",
        manual_dir=manual_dir,
    )
    registry = DocumentRegistry(client=fake_mongo_client, db_name="dmai_e2e_test")

    records = await ingest_manual_directory(
        manual_dir,
        settings=settings,
        client=qdrant_memory_client,
        embedding_provider=fake_embedding_provider,
        registry=registry,
    )
    expected_total = (
        len(list(manual_dir.glob("*.md")))
        + len(list(manual_dir.glob("*.txt")))
        + len(list(manual_dir.glob("*.csv")))
    )
    assert len(records) == expected_total
    assert all(r.status == "indexed" and r.chunk_count > 0 for r in records)

    persisted_records = await registry.list_records()
    assert len(persisted_records) == expected_total

    # Markdown rules are searchable in Qdrant
    t0 = time.perf_counter()
    results = run_query(
        "iniciativa combate orden de turnos",
        tipo="regla",
        settings=settings,
        client=qdrant_memory_client,
        embedding_provider=fake_embedding_provider,
    )
    elapsed_seconds = time.perf_counter() - t0
    assert elapsed_seconds < 1.0
    assert len(results) >= 1
    assert all(not r.payload.fuente.lower().startswith(f"{r.payload.doc_id}.csv") for r in results)

    # CSV spells are NOT in Qdrant; they are stored in MongoDB and retrieved via MongoCsvTool
    qdrant_csv_results = run_query(
        "Bola de fuego",
        doc_id="arcane_spells",
        settings=settings,
        client=qdrant_memory_client,
        embedding_provider=fake_embedding_provider,
    )
    assert qdrant_csv_results == []

    from dmai_agent.persistence.csv_catalog_store import CsvCatalogStore
    from dmai_agent.tools.csv_mongo_tool import MongoCsvTool

    csv_store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_e2e_test")
    csv_tool = MongoCsvTool(store=csv_store)
    _, csv_evidence = await csv_tool.execute(
        "query_csv_collection",
        {"collection": "arcane_spells", "search_text": "Bola de fuego"},
    )
    assert len(csv_evidence) >= 1
    assert any("Bola de fuego" in r.text and r.payload.doc_id == "arcane_spells" for r in csv_evidence)

