"""Hybrid RRF retriever over Qdrant with metadata filters, score_threshold, and loguru score tracing."""

from __future__ import annotations

from loguru import logger
from qdrant_client.http import models

from dmai_agent.rag.embeddings import EmbeddingProvider
from dmai_agent.rag.qdrant_store import QdrantCorpusStore
from dmai_agent.rag.schemas import ChunkPayload, SearchFilter, SearchResult


class HybridRetriever:
    """Executes dense + sparse Prefetch with RRF fusion and strict score_threshold filtering."""

    def __init__(
        self,
        store: QdrantCorpusStore,
        embedding_provider: EmbeddingProvider,
        default_top_k: int = 5,
        default_score_threshold: float | None = None,
    ) -> None:
        self.store = store
        self.embedding_provider = embedding_provider
        self.default_top_k = default_top_k
        self.default_score_threshold = default_score_threshold

    @staticmethod
    def _build_qdrant_filter(filters: SearchFilter | None) -> models.Filter | None:
        if filters is None:
            return None

        conditions: list[models.Condition] = []
        if filters.tipo is not None:
            conditions.append(
                models.FieldCondition(
                    key="tipo",
                    match=models.MatchValue(value=filters.tipo),
                )
            )
        if filters.categoria is not None:
            conditions.append(
                models.FieldCondition(
                    key="categoria",
                    match=models.MatchValue(value=filters.categoria),
                )
            )
        if filters.doc_id is not None:
            conditions.append(
                models.FieldCondition(
                    key="doc_id",
                    match=models.MatchValue(value=filters.doc_id),
                )
            )

        if not conditions:
            return None
        return models.Filter(must=conditions)

    def search(
        self,
        query: str,
        filters: SearchFilter | None = None,
        limit: int | None = None,
        score_threshold: float | None = None,
    ) -> list[SearchResult]:
        """Execute dense + sparse Prefetch with RRF fusion, apply optional filters & score_threshold."""
        clean_query = query.strip()
        if not clean_query:
            return []

        top_k = limit if (limit is not None and limit > 0) else self.default_top_k
        threshold = score_threshold if score_threshold is not None else self.default_score_threshold
        prefetch_limit = max(top_k * 3, 15)

        query_emb = self.embedding_provider.embed_query(clean_query)
        qdrant_filter = self._build_qdrant_filter(filters)

        response = self.store.client.query_points(
            collection_name=self.store.collection_name,
            prefetch=[
                models.Prefetch(
                    query=list(query_emb.dense),
                    using="dense",
                    filter=qdrant_filter,
                    limit=prefetch_limit,
                ),
                models.Prefetch(
                    query=models.SparseVector(
                        indices=list(query_emb.sparse_indices),
                        values=list(query_emb.sparse_values),
                    ),
                    using="sparse",
                    filter=qdrant_filter,
                    limit=prefetch_limit,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            query_filter=qdrant_filter,
            limit=top_k,
            with_payload=True,
        )

        evaluated_scores: list[float] = []
        results: list[SearchResult] = []

        for point in response.points:
            score_val = float(point.score or 0.0)
            evaluated_scores.append(round(score_val, 6))
            if threshold is not None and score_val < threshold:
                continue

            raw_payload = dict(point.payload or {})
            text = str(raw_payload.get("text", "")).strip()
            payload = ChunkPayload(
                doc_id=str(raw_payload["doc_id"]),
                tipo=raw_payload["tipo"],
                categoria=raw_payload["categoria"],
                nivel_rango=str(raw_payload["nivel_rango"]),
                fuente=str(raw_payload["fuente"]),
                version=str(raw_payload.get("version") or "v1.0"),
                status=raw_payload.get("status") or "oficial",
            )
            results.append(
                SearchResult(
                    chunk_id=str(point.id),
                    text=text,
                    score=score_val,
                    payload=payload,
                )
            )

        logger.info(
            f"Consulta híbrida RRF completada | score_threshold={threshold} | evaluated_scores={evaluated_scores} | returned={len(results)}",
            query=clean_query,
            filters=filters.model_dump(exclude_none=True) if filters else {},
            top_k=top_k,
            score_threshold=threshold,
            evaluated_scores=evaluated_scores,
            returned_count=len(results),
        )

        return results
