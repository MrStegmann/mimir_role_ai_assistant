"""Qdrant collection lifecycle, payload indexing, and batch point persistence."""

from __future__ import annotations

from typing import Sequence

from loguru import logger
from qdrant_client import QdrantClient
from qdrant_client.http import models

from dmai_agent.rag.embeddings import HybridEmbedding
from dmai_agent.rag.schemas import ChunkUnit

PAYLOAD_INDEX_FIELDS: tuple[str, ...] = ("doc_id", "tipo", "categoria")


def build_qdrant_client(qdrant_uri: str, qdrant_api: str | None = None) -> QdrantClient:
    """Instantiate a QdrantClient for cloud/remote URI (with API key) or in-memory test mode."""
    if qdrant_uri == ":memory:":
        return QdrantClient(location=":memory:")
    return QdrantClient(
        url=qdrant_uri,
        api_key=qdrant_api,
        check_compatibility=False,
    )


class QdrantCorpusStore:
    """Manages Qdrant collection schema (dense + sparse) and document point operations."""

    def __init__(
        self,
        client: QdrantClient,
        collection_name: str,
        dense_size: int = 1024,
    ) -> None:
        self.client = client
        self.collection_name = collection_name
        self.dense_size = dense_size

    def ensure_collection(self) -> None:
        """Idempotently create the collection (dense + sparse) and KEYWORD payload indexes."""
        exists = self.client.collection_exists(self.collection_name)
        if not exists:
            logger.info(
                "Creando colección híbrida en Qdrant",
                collection=self.collection_name,
                dense_size=self.dense_size,
            )
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config={
                    "dense": models.VectorParams(
                        size=self.dense_size,
                        distance=models.Distance.COSINE,
                    )
                },
                sparse_vectors_config={
                    "sparse": models.SparseVectorParams(
                        modifier=models.Modifier.NONE,
                    )
                },
            )
        else:
            logger.debug(
                "La colección Qdrant ya existe; preservando datos existentes",
                collection=self.collection_name,
            )

        for field_name in PAYLOAD_INDEX_FIELDS:
            self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name=field_name,
                field_schema=models.PayloadSchemaType.KEYWORD,
            )

    def delete_by_doc_id(self, doc_id: str) -> None:
        """Delete all points matching doc_id (idempotent no-op if none exist)."""
        if not self.client.collection_exists(self.collection_name):
            return
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="doc_id",
                            match=models.MatchValue(value=doc_id),
                        )
                    ]
                )
            ),
            wait=True,
        )

    def upsert_chunks(
        self,
        chunks: Sequence[ChunkUnit],
        embeddings: Sequence[HybridEmbedding],
        batch_size: int = 64,
    ) -> None:
        """Upsert validated chunks and their hybrid vectors in batches."""
        if len(chunks) != len(embeddings):
            raise ValueError(
                f"La cantidad de chunks ({len(chunks)}) no coincide con embeddings ({len(embeddings)})."
            )
        if not chunks:
            return

        points: list[models.PointStruct] = []
        for chunk, emb in zip(chunks, embeddings):
            payload_dict = chunk.payload.model_dump()
            payload_dict["text"] = chunk.text
            payload_dict["chunk_index"] = chunk.chunk_index

            points.append(
                models.PointStruct(
                    id=chunk.chunk_id,
                    vector={
                        "dense": list(emb.dense),
                        "sparse": models.SparseVector(
                            indices=list(emb.sparse_indices),
                            values=list(emb.sparse_values),
                        ),
                    },
                    payload=payload_dict,
                )
            )

        step = max(1, batch_size)
        for start in range(0, len(points), step):
            batch = points[start : start + step]
            self.client.upsert(
                collection_name=self.collection_name,
                points=batch,
                wait=True,
            )
