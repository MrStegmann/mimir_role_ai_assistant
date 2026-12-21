"""Qdrant hybrid retrieval, merge, dedup and strict threshold gate (FR-009/FR-010)."""

from __future__ import annotations

import asyncio
import math
import re
import unicodedata
from typing import Any, Sequence

from dmai_agent.graph.rules_rag.errors import RulesRAGUnavailableError
from dmai_agent.graph.rules_rag.schemas import EvidenceBundle
from dmai_agent.rag.schemas import SearchResult

_STOPWORDS = frozenset(
    {
        "como", "para", "sobre", "entre", "desde", "hasta", "donde", "cuando", "cual",
        "cuales", "quien", "este", "esta", "esto", "esos", "esas", "pero", "porque",
        "siempre", "nunca", "puede", "pueden", "funciona", "funcionan", "regla", "reglas",
        "manual", "sistema", "tiene", "tienen", "diferencia", "respecto",
    }
)
_EXAMPLE_MARKER_RE = re.compile(r"\bejemplo\s*(?:[a-z0-9]+|\:)", re.IGNORECASE)
_QUERY_EXAMPLE_RE = re.compile(r"\bejemplo|ejemplos|ilustracion\b", re.IGNORECASE)


def _norm_tokens(text: str) -> set[str]:
    decomposed = "".join(
        ch for ch in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(ch) != "Mn"
    )
    return {
        tok
        for tok in re.findall(r"[a-z0-9]{4,}", decomposed)
        if tok not in _STOPWORDS
    }


def _rerank_score(item: SearchResult, queries: Sequence[str]) -> float:
    """Apply a gentle lexical/normative adjustment without overriding base relevance."""
    base = float(item.score)
    if not queries:
        return base
    joined_query = " ".join(queries)
    query_tokens = _norm_tokens(joined_query)
    if not query_tokens:
        return base
    fuente_tokens = _norm_tokens(item.payload.fuente or "")
    text_tokens = _norm_tokens(item.text or "")
    header_overlap = len(query_tokens & fuente_tokens) / len(query_tokens)
    body_overlap = len(query_tokens & text_tokens) / len(query_tokens)
    adjustment = min(0.03, header_overlap * 0.025 + body_overlap * 0.015)

    asks_for_example = bool(_QUERY_EXAMPLE_RE.search(joined_query))
    if not asks_for_example and (
        _EXAMPLE_MARKER_RE.search(item.payload.fuente or "")
        or _EXAMPLE_MARKER_RE.search((item.text or "")[:120])
    ):
        adjustment -= 0.03
    return base + adjustment


def _valid_result(item: Any, threshold: float) -> bool:
    """Reject fragments with invalid payload/text or score below the strict threshold."""
    if not isinstance(item, SearchResult):
        return False
    if not isinstance(item.chunk_id, str) or not item.chunk_id.strip():
        return False
    if not isinstance(item.text, str) or not item.text.strip():
        return False
    try:
        score = float(item.score)
    except (TypeError, ValueError):
        return False
    if not math.isfinite(score) or score <= 0.0 or score > 1.0:
        return False
    if score < float(threshold):
        return False
    payload = item.payload
    if (
        not payload.doc_id
        or not payload.tipo
        or not payload.categoria
        or not payload.nivel_rango
        or not payload.fuente
    ):
        return False
    return True


async def _search_one(
    retriever: Any,
    query: str,
    *,
    limit: int,
    threshold: float,
    timeout_seconds: float,
) -> list[SearchResult]:
    try:
        results = await asyncio.wait_for(
            asyncio.to_thread(
                retriever.search,
                query=query,
                filters=None,
                limit=limit,
                score_threshold=threshold,
            ),
            timeout=timeout_seconds,
        )
    except asyncio.TimeoutError as exc:
        raise RulesRAGUnavailableError("qdrant_timeout", "retrieval timeout") from exc
    except RulesRAGUnavailableError:
        raise
    except Exception as exc:  # noqa: BLE001 - fail-closed FR-020
        raise RulesRAGUnavailableError("qdrant_unavailable", str(exc)) from exc
    return list(results or [])


def rerank_evidence_for_prompt(
    items: Sequence[SearchResult],
    query: str,
) -> list[SearchResult]:
    """Reorder already-validated evidence for prompt context without mutating scores."""
    if not items or not query:
        return list(items)
    return sorted(items, key=lambda item: _rerank_score(item, (query,)), reverse=True)


async def retrieve_and_merge(
    retriever: Any,
    queries: Sequence[str],
    *,
    threshold: float,
    per_query_k: int = 5,
    total_k: int = 6,
    timeout_seconds: float = 15.0,
) -> tuple[EvidenceBundle, list[list[SearchResult]]]:
    """Retrieve per query (k≤5), merge, dedup by chunk_id (best score) and cap total to 6."""
    queries_used = [q for q in (queries or []) if isinstance(q, str) and q.strip()][:2]
    if not queries_used:
        raise RulesRAGUnavailableError("retrieval_error", "No hay consultas autónomas.")

    per_query: list[list[SearchResult]] = []
    for query in queries_used:
        raw_results = await _search_one(
            retriever,
            query,
            limit=per_query_k,
            threshold=threshold,
            timeout_seconds=timeout_seconds,
        )
        per_query.append([item for item in raw_results if _valid_result(item, threshold)])

    merged: dict[str, SearchResult] = {}
    dedup_removed = 0
    for results in per_query:
        for item in results:
            previous = merged.get(item.chunk_id)
            if previous is None:
                merged[item.chunk_id] = item
            else:
                dedup_removed += 1
                if float(item.score) > float(previous.score):
                    merged[item.chunk_id] = item

    ordered = sorted(merged.values(), key=lambda item: float(item.score), reverse=True)[:total_k]
    max_score = max((float(item.score) for item in ordered), default=None)

    bundle = EvidenceBundle(
        items=ordered,
        per_query_k=per_query_k,
        total_k=total_k,
        threshold=threshold,
        queries_used=queries_used,
        max_score=max_score,
        dedup_removed=dedup_removed,
    )
    return bundle, per_query


def validate_and_merge_evidence(
    items: Sequence[Any],
    *,
    threshold: float,
    total_k: int,
) -> tuple[list[SearchResult], int, int]:
    """Validate score range [threshold, 1.0] & payload, deduplicate by chunk_id, sort desc, and cap.

    Returns (ordered_items, dropped_count, dedup_removed_count).
    """
    valid: list[SearchResult] = []
    dropped = 0
    for item in items or []:
        if _valid_result(item, threshold):
            valid.append(item)
        else:
            dropped += 1

    merged: dict[str, SearchResult] = {}
    dedup_removed = 0
    for item in valid:
        previous = merged.get(item.chunk_id)
        if previous is None:
            merged[item.chunk_id] = item
        else:
            dedup_removed += 1
            if float(item.score) > float(previous.score):
                merged[item.chunk_id] = item

    cap = max(1, int(total_k))
    ordered = sorted(merged.values(), key=lambda item: float(item.score), reverse=True)[:cap]
    return ordered, dropped, dedup_removed


def evidence_gate(bundle: EvidenceBundle) -> bool:
    """Tool-First gate: at least one fragment explicitly above the strict threshold."""
    return bool(bundle.items) and all(float(item.score) >= bundle.threshold for item in bundle.items)


__all__ = [
    "evidence_gate",
    "rerank_evidence_for_prompt",
    "retrieve_and_merge",
    "validate_and_merge_evidence",
]
