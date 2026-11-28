"""RAG corpus preparation, Qdrant hybrid retrieval, and MongoDB document synchronization module."""

from __future__ import annotations

import sys

from loguru import logger

from dmai_agent.rag.chunkers import (
    chunk_csv_file,
    chunk_manual_directory,
    chunk_markdown_file,
    normalize_doc_id,
)
from dmai_agent.rag.document_registry import DocumentRegistry
from dmai_agent.rag.embeddings import (
    BgeM3EmbeddingProvider,
    EmbeddingProvider,
    HybridEmbedding,
)
from dmai_agent.rag.metadata import (
    build_validated_payload,
    format_fuente,
    infer_categoria,
    infer_nivel_rango,
    infer_tipo,
)
from dmai_agent.rag.qdrant_store import QdrantCorpusStore, build_qdrant_client
from dmai_agent.rag.retriever import HybridRetriever
from dmai_agent.rag.schemas import (
    VALID_CATEGORIAS,
    VALID_TIPOS,
    CategoriaDominio,
    ChunkPayload,
    ChunkUnit,
    DocumentRecord,
    SearchFilter,
    SearchResult,
    TipoContenido,
    build_chunk_id,
)
from dmai_agent.rag.sync_service import CorpusSyncService


def configure_rag_logging(level: str = "INFO") -> None:
    """Configure structured loguru handler for RAG operations and score tracing."""
    logger.remove()
    logger.add(
        sys.stderr,
        level=level,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
            "<level>{message}</level> | {extra}"
        ),
    )


__all__ = [
    "BgeM3EmbeddingProvider",
    "CategoriaDominio",
    "ChunkPayload",
    "ChunkUnit",
    "CorpusSyncService",
    "DocumentRecord",
    "DocumentRegistry",
    "EmbeddingProvider",
    "HybridEmbedding",
    "HybridRetriever",
    "QdrantCorpusStore",
    "SearchFilter",
    "SearchResult",
    "TipoContenido",
    "VALID_CATEGORIAS",
    "VALID_TIPOS",
    "build_chunk_id",
    "build_qdrant_client",
    "build_validated_payload",
    "chunk_csv_file",
    "chunk_manual_directory",
    "chunk_markdown_file",
    "configure_rag_logging",
    "format_fuente",
    "infer_categoria",
    "infer_nivel_rango",
    "infer_tipo",
    "logger",
    "normalize_doc_id",
]
