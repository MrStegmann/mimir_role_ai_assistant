"""CLI entrypoint for corpus ingestion and hybrid search verification (User Story 4 - T022)."""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from loguru import logger
from qdrant_client import QdrantClient

from dmai_agent.config import Settings, get_settings
from dmai_agent.persistence.csv_catalog_store import (
    DUPLICATE_SPELL_DOC_IDS,
    CsvCatalogStore,
    load_csv_manifest,
)
from dmai_agent.rag import configure_rag_logging
from dmai_agent.rag.chunkers import (
    chunk_markdown_file,
    chunk_text_file,
    normalize_doc_id,
)
from dmai_agent.rag.document_registry import DocumentRegistry
from dmai_agent.rag.embeddings import BgeM3EmbeddingProvider, EmbeddingProvider
from dmai_agent.rag.qdrant_store import QdrantCorpusStore, build_qdrant_client
from dmai_agent.rag.retriever import HybridRetriever
from dmai_agent.rag.schemas import DocumentRecord, SearchFilter, SearchResult
from dmai_agent.rag.sync_service import CorpusSyncService


def _build_qdrant_client(qdrant_uri: str, qdrant_api: str | None = None) -> QdrantClient:
    return build_qdrant_client(qdrant_uri=qdrant_uri, qdrant_api=qdrant_api)


async def ingest_csv_directory(
    manual_dir: Path,
    *,
    settings: Settings | None = None,
    csv_store: CsvCatalogStore | None = None,
    registry: DocumentRegistry | None = None,
) -> list[DocumentRecord]:
    """Upload all .csv files in manual_dir directly to MongoDB collections (never Qdrant)."""
    cfg = settings or get_settings()
    if not manual_dir.exists() or not manual_dir.is_dir():
        raise FileNotFoundError(f"El directorio del manual no existe: {manual_dir}")

    owns_registry = registry is None
    doc_registry = registry or DocumentRegistry(uri=cfg.mongo_uri, db_name=cfg.mongodb_agent_db)
    owns_csv_store = csv_store is None
    catalog_store = csv_store or CsvCatalogStore(
        uri=cfg.mongo_uri,
        db_name=cfg.mongodb_agent_db,
        client=getattr(doc_registry, "_client", None),
        write_serializer=doc_registry.write_serializer,
    )

    try:
        await doc_registry.ensure_indexes()
        await catalog_store.ensure_indexes()

        manifest_by_file, excluded_paths = load_csv_manifest(manual_dir)
        csv_files = sorted(
            [
                p
                for p in manual_dir.iterdir()
                if p.is_file()
                and p.suffix.lower() == ".csv"
                and p.name.lower() not in excluded_paths
            ],
            key=lambda p: p.name.lower(),
        )
        csv_doc_ids = {normalize_doc_id(p.name) for p in csv_files}
        records: list[DocumentRecord] = []
        for file_path in csv_files:
            doc_id = normalize_doc_id(file_path.name)
            if doc_id in DUPLICATE_SPELL_DOC_IDS and "hechizos_de_elune" in csv_doc_ids:
                logger.info(
                    f"Omitiendo CSV duplicado '{file_path.name}' (cubierto por 'hechizos_de_elune.csv')."
                )
                continue
            try:
                meta = await catalog_store.import_csv_file(
                    file_path,
                    manifest_entry=manifest_by_file.get(file_path.name),
                )
                record = DocumentRecord(
                    doc_id=doc_id,
                    filename=file_path.name,
                    file_type="csv",
                    status="indexed",
                    chunk_count=int(meta.get("row_count", 0)),
                    updated_at=datetime.now(timezone.utc),
                    error_message=None,
                )
                await doc_registry.upsert_record(record)
                records.append(record)
            except Exception as exc:
                logger.error(f"Error al cargar CSV '{file_path.name}' en MongoDB: {exc}")
                error_record = DocumentRecord(
                    doc_id=doc_id,
                    filename=file_path.name,
                    file_type="csv",
                    status="error",
                    chunk_count=0,
                    updated_at=datetime.now(timezone.utc),
                    error_message=str(exc),
                )
                await doc_registry.upsert_record(error_record)
                raise
        return records
    finally:
        if owns_csv_store:
            catalog_store.close()
        if owns_registry:
            doc_registry.close()


async def ingest_manual_directory(
    manual_dir: Path,
    *,
    settings: Settings | None = None,
    client: QdrantClient | None = None,
    embedding_provider: EmbeddingProvider | None = None,
    registry: DocumentRegistry | None = None,
    csv_store: CsvCatalogStore | None = None,
) -> list[DocumentRecord]:
    """Index .md and .txt files into Qdrant and upload .csv files to MongoDB collections."""
    cfg = settings or get_settings()
    if not manual_dir.exists() or not manual_dir.is_dir():
        raise FileNotFoundError(f"El directorio del manual no existe: {manual_dir}")

    owns_qdrant = client is None
    qdrant = client or _build_qdrant_client(cfg.qdrant_uri, cfg.qdrant_api)
    provider = embedding_provider or BgeM3EmbeddingProvider(
        model_name=cfg.embedding_model_name,
        device=cfg.embedding_device,
        max_length=cfg.embedding_max_length,
    )
    store = QdrantCorpusStore(client=qdrant, collection_name=cfg.qdrant_collection)
    owns_registry = registry is None
    doc_registry = registry or DocumentRegistry(uri=cfg.mongo_uri, db_name=cfg.mongodb_agent_db)
    owns_csv_store = csv_store is None
    catalog_store = csv_store or CsvCatalogStore(
        uri=cfg.mongo_uri,
        db_name=cfg.mongodb_agent_db,
        client=getattr(doc_registry, "_client", None),
        write_serializer=doc_registry.write_serializer,
    )

    try:
        sync_service = CorpusSyncService(
            store=store,
            registry=doc_registry,
            embedding_provider=provider,
            batch_size=cfg.qdrant_upsert_batch_size,
        )

        store.ensure_collection()
        await doc_registry.ensure_indexes()
        await catalog_store.ensure_indexes()

        manifest_by_file, excluded_paths = load_csv_manifest(manual_dir)
        rag_files = sorted(
            [p for p in manual_dir.iterdir() if p.is_file() and p.suffix.lower() in (".md", ".txt")],
            key=lambda p: p.name.lower(),
        )
        csv_files = sorted(
            [
                p
                for p in manual_dir.iterdir()
                if p.is_file()
                and p.suffix.lower() == ".csv"
                and p.name.lower() not in excluded_paths
            ],
            key=lambda p: p.name.lower(),
        )

        records: list[DocumentRecord] = []
        for file_path in rag_files:
            doc_id = normalize_doc_id(file_path.name)
            ext = file_path.suffix.lower().lstrip(".")
            file_type: Literal["md", "txt"] = "txt" if ext == "txt" else "md"
            if file_type == "txt":
                chunks = chunk_text_file(file_path, max_chars=cfg.chunk_max_chars)
            else:
                chunks = chunk_markdown_file(file_path, max_chars=cfg.chunk_max_chars)

            record = await sync_service.reindex_document(
                doc_id=doc_id,
                filename=file_path.name,
                file_type=file_type,
                chunks=chunks,
            )
            records.append(record)

        # CSV files are intentionally excluded from Qdrant and uploaded to MongoDB collections.
        csv_doc_ids = {normalize_doc_id(p.name) for p in csv_files}
        for file_path in csv_files:
            doc_id = normalize_doc_id(file_path.name)
            store.delete_by_doc_id(doc_id)
            if doc_id in DUPLICATE_SPELL_DOC_IDS and "hechizos_de_elune" in csv_doc_ids:
                logger.info(
                    f"Omitiendo CSV duplicado '{file_path.name}' (cubierto por 'hechizos_de_elune.csv')."
                )
                continue
            meta = await catalog_store.import_csv_file(
                file_path,
                manifest_entry=manifest_by_file.get(file_path.name),
            )
            csv_record = DocumentRecord(
                doc_id=doc_id,
                filename=file_path.name,
                file_type="csv",
                status="indexed",
                chunk_count=int(meta.get("row_count", 0)),
                updated_at=datetime.now(timezone.utc),
                error_message=None,
            )
            await doc_registry.upsert_record(csv_record)
            records.append(csv_record)

        return records
    finally:
        if owns_csv_store:
            catalog_store.close()
        if owns_registry:
            doc_registry.close()
        if owns_qdrant and hasattr(qdrant, "close"):
            qdrant.close()


def run_query(
    query: str,
    *,
    tipo: str | None = None,
    categoria: str | None = None,
    doc_id: str | None = None,
    top_k: int | None = None,
    score_threshold: float | None = None,
    settings: Settings | None = None,
    client: QdrantClient | None = None,
    embedding_provider: EmbeddingProvider | None = None,
) -> list[SearchResult]:
    """Execute a hybrid search query against Qdrant and return matching SearchResult items."""
    cfg = settings or get_settings()
    owns_qdrant = client is None
    qdrant = client or _build_qdrant_client(cfg.qdrant_uri, cfg.qdrant_api)
    try:
        provider = embedding_provider or BgeM3EmbeddingProvider(
            model_name=cfg.embedding_model_name,
            device=cfg.embedding_device,
            max_length=cfg.embedding_max_length,
        )
        store = QdrantCorpusStore(client=qdrant, collection_name=cfg.qdrant_collection)
        retriever = HybridRetriever(
            store=store,
            embedding_provider=provider,
            default_top_k=cfg.rag_top_k,
            default_score_threshold=cfg.rag_score_threshold,
        )

        search_filter = (
            SearchFilter(
                tipo=tipo,  # type: ignore[arg-type]
                categoria=categoria,  # type: ignore[arg-type]
                doc_id=doc_id,
            )
            if any(v is not None for v in (tipo, categoria, doc_id))
            else None
        )

        return retriever.search(
            query=query,
            filters=search_filter,
            limit=top_k,
            score_threshold=score_threshold,
        )
    finally:
        if owns_qdrant and hasattr(qdrant, "close"):
            qdrant.close()


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="DMAI RAG Corpus Ingestion & Hybrid Search Verification CLI",
    )
    parser.add_argument(
        "--manual-dir",
        type=Path,
        default=None,
        help="Ruta al directorio docs/manual/ para indexar .md/.txt en Qdrant y subir .csv a MongoDB.",
    )
    parser.add_argument(
        "--csv-only",
        action="store_true",
        default=False,
        help="Subir únicamente los archivos .csv a MongoDB sin cargar el modelo de embeddings ni Qdrant.",
    )
    parser.add_argument(
        "--query",
        type=str,
        default=None,
        help="Consulta de prueba para búsqueda híbrida RRF.",
    )
    parser.add_argument(
        "--tipo",
        type=str,
        default=None,
        help="Filtro opcional por tipo (regla, hechizo, clase, profesion, equipo, heroica, rasgo, habilidad).",
    )
    parser.add_argument(
        "--categoria",
        type=str,
        default=None,
        help="Filtro opcional por categoria del vocabulario controlado.",
    )
    parser.add_argument(
        "--doc-id",
        type=str,
        default=None,
        help="Filtro opcional por doc_id normalizado.",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=None,
        help="Cantidad máxima de resultados a recuperar.",
    )
    parser.add_argument(
        "--score-threshold",
        type=float,
        default=None,
        help="Umbral mínimo de score RRF.",
    )
    return parser


def _resolve_default_manual_dir(configured_dir: Path) -> Path:
    """Resolve configured manual_dir relative to CWD or parent directory when running from agent/."""
    if configured_dir.exists() and configured_dir.is_dir():
        return configured_dir
    if not configured_dir.is_absolute():
        parent_candidate = Path("..") / configured_dir
        if parent_candidate.exists() and parent_candidate.is_dir():
            return parent_candidate
    return configured_dir


async def _async_main(args: argparse.Namespace) -> int:
    configure_rag_logging()
    settings = get_settings()

    manual_dir: Path | None = args.manual_dir
    if manual_dir is None and args.query is None:
        resolved_default = _resolve_default_manual_dir(settings.manual_dir)
        if resolved_default.exists() and resolved_default.is_dir():
            logger.info(
                "No se especificaron argumentos CLI; usando directorio del manual por defecto: {}",
                resolved_default,
            )
            manual_dir = resolved_default
        else:
            build_arg_parser().print_help()
            logger.error(
                "Debe especificar al menos --manual-dir o --query (directorio por defecto no encontrado: {}).",
                settings.manual_dir,
            )
            return 1

    if getattr(args, "csv_only", False) and manual_dir is not None:
        csv_records = await ingest_csv_directory(manual_dir, settings=settings)
        total_rows = sum(r.chunk_count for r in csv_records)
        print(
            f"Ingesta CSV en MongoDB completada: {len(csv_records)} colecciones actualizadas ({total_rows} filas totales)."
        )
        return 0

    client = _build_qdrant_client(settings.qdrant_uri, settings.qdrant_api)
    try:
        provider = BgeM3EmbeddingProvider(
            model_name=settings.embedding_model_name,
            device=settings.embedding_device,
            max_length=settings.embedding_max_length,
        )

        if manual_dir is not None:
            records = await ingest_manual_directory(
                manual_dir,
                settings=settings,
                client=client,
                embedding_provider=provider,
            )
            rag_records = [r for r in records if r.file_type != "csv"]
            csv_records = [r for r in records if r.file_type == "csv"]
            total_chunks = sum(r.chunk_count for r in rag_records)
            total_rows = sum(r.chunk_count for r in csv_records)
            print(
                f"Ingesta completada: {len(rag_records)} documentos en Qdrant ({total_chunks} chunks) "
                f"y {len(csv_records)} archivos CSV en MongoDB ({total_rows} filas)."
            )

        if args.query is not None:
            results = run_query(
                args.query,
                tipo=args.tipo,
                categoria=args.categoria,
                doc_id=args.doc_id,
                top_k=args.top_k,
                score_threshold=args.score_threshold,
                settings=settings,
                client=client,
                embedding_provider=provider,
            )
            print(f"Resultados para '{args.query}' ({len(results)} encontrados):")
            for idx, res in enumerate(results, start=1):
                p = res.payload
                print(
                    f"[{idx}] score={res.score:.4f} | doc_id={p.doc_id} | tipo={p.tipo} | "
                    f"categoria={p.categoria} | nivel_rango={p.nivel_rango} | fuente={p.fuente}"
                )
                print(f"    {res.text[:240].replace(chr(10), ' ')}...")

        return 0
    finally:
        if hasattr(client, "close"):
            client.close()


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_async_main(args)))


if __name__ == "__main__":
    main()
