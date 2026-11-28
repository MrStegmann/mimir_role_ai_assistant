"""Atomic document synchronization service between Qdrant and MongoDB 'documents' (User Story 4 - T021)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Sequence

from loguru import logger

from dmai_agent.rag.document_registry import DocumentRegistry
from dmai_agent.rag.embeddings import EmbeddingProvider
from dmai_agent.rag.qdrant_store import QdrantCorpusStore
from dmai_agent.rag.schemas import ChunkUnit, DocumentRecord


class CorpusSyncService:
    """Coordinates reindex_document and delete_document across QdrantCorpusStore and MongoDB DocumentRegistry."""

    def __init__(
        self,
        store: QdrantCorpusStore,
        registry: DocumentRegistry,
        embedding_provider: EmbeddingProvider,
        batch_size: int = 64,
    ) -> None:
        self.store = store
        self.registry = registry
        self.embedding_provider = embedding_provider
        self.batch_size = batch_size

    async def reindex_document(
        self,
        doc_id: str,
        filename: str,
        file_type: Literal["md", "txt", "csv"],
        chunks: Sequence[ChunkUnit],
    ) -> DocumentRecord:
        """Delete prior Qdrant points for doc_id, embed and batch-upsert new chunks, and update MongoDB 'documents'."""
        try:
            # Validate all chunks belong to doc_id before touching Qdrant
            validated_chunks = [ChunkUnit.model_validate(c) for c in chunks]
            for chunk in validated_chunks:
                if chunk.payload.doc_id != doc_id:
                    raise ValueError(
                        f"Inconsistencia de doc_id en chunk {chunk.chunk_id}: "
                        f"esperado '{doc_id}', recibido '{chunk.payload.doc_id}'."
                    )

            self.store.ensure_collection()
            await self.registry.ensure_indexes()
            texts = [c.text for c in validated_chunks]
            embeddings = self.embedding_provider.embed_documents(texts) if texts else []

            # Delete prior points for doc_id first to guarantee 0 orphan points
            self.store.delete_by_doc_id(doc_id)

            # Upsert new chunks in batches
            if validated_chunks:
                self.store.upsert_chunks(
                    chunks=validated_chunks,
                    embeddings=embeddings,
                    batch_size=self.batch_size,
                )

            record = DocumentRecord(
                doc_id=doc_id,
                filename=filename,
                file_type=file_type,
                status="indexed",
                chunk_count=len(validated_chunks),
                updated_at=datetime.now(timezone.utc),
                error_message=None,
            )
            await self.registry.upsert_record(record)
            logger.info(
                f"Documento '{doc_id}' indexado con éxito ({len(validated_chunks)} chunks)",
                doc_id=doc_id,
                filename=filename,
                chunk_count=len(validated_chunks),
            )
            return record

        except Exception as exc:
            logger.error(
                f"Error al sincronizar documento '{doc_id}': {exc}",
                doc_id=doc_id,
                filename=filename,
                error=str(exc),
            )
            error_record = DocumentRecord(
                doc_id=doc_id,
                filename=filename,
                file_type=file_type,
                status="error",
                chunk_count=0,
                updated_at=datetime.now(timezone.utc),
                error_message=str(exc),
            )
            await self.registry.upsert_record(error_record)
            raise

    async def delete_document(self, doc_id: str) -> None:
        """Remove all Qdrant points and MongoDB 'documents' record for doc_id (idempotent no-op if absent)."""
        self.store.delete_by_doc_id(doc_id)
        removed = await self.registry.delete_record(doc_id)
        logger.info(
            f"Documento '{doc_id}' eliminado de Qdrant y MongoDB (existía={removed})",
            doc_id=doc_id,
            removed_from_mongodb=removed,
        )
