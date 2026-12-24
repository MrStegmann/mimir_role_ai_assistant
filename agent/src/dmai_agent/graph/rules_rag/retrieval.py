"""Qdrant hybrid retrieval, merge, dedup and strict threshold gate (FR-009/FR-010)."""

from __future__ import annotations

import asyncio
import math
import re
import unicodedata
from typing import Any, Sequence

from dmai_agent.graph.rules_rag.errors import RulesRAGUnavailableError
from dmai_agent.graph.rules_rag.schemas import EvidenceBundle
from dmai_agent.rag.schemas import SearchFilter, SearchResult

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
_NORMATIVE_HEADER_RE = re.compile(
    r"\b(?:matriz|vulnerabilidad(?:\s+r[uú]nica)?|principios\s+fundamentales|leyes\s+generales|"
    r"regla\s+general|reglas\s+generales|normativa|resumen\s+de\s+reglas|"
    r"acciones\s+principales|fase\s+ofensiva|fase\s+defensiva|estructura\s+del\s+turno|desplazamiento\s+forzado)\b",
    re.IGNORECASE,
)
_ADO_ABBR_RE = re.compile(r"\bado\b", re.IGNORECASE)
_ATAQUE_OP_RE = re.compile(r"\bataques?\s+de\s+oportunidad\b", re.IGNORECASE)
_RUNA_WORD_RE = re.compile(r"\brunas?\b", re.IGNORECASE)
_FORCED_MOVE_QUERY_RE = re.compile(
    r"\b(?:movimiento\s+base|moverme\s+otra\s+vez|volver\s+a\s+mover|segunda\s+accion\s+de\s+movimiento)\b",
    re.IGNORECASE,
)
_TALENT_COUNT_QUERY_RE = re.compile(
    r"\b(?:cu[aá]ntos|total\s+de|cantidad\s+de)\s+talentos\b",
    re.IGNORECASE,
)
_RUNE_PHASE_QUERY_RE = re.compile(
    r"\b(?:runas?|grabado|imbuci[oó]n)\b.*\b(?:cd|resistencia|fase|doble\s+tirada|fallo|interrupci[oó]n)\b"
    r"|\b(?:cd|resistencia|fase|doble\s+tirada)\b.*\b(?:runas?|grabado|imbuci[oó]n)\b",
    re.IGNORECASE,
)
_SANITY_QI_QUERY_RE = re.compile(
    r"\b(?:cordura|muerte\s+mental|pre[-\s]?muerte|qi\s*/\s*sha|qi\s+y\s+sha|\bqi\b|\bsha\b|\bzen\b)\b",
    re.IGNORECASE,
)
_QUERY_COUNT_RE = re.compile(
    r"\b(?:cu[aá]ntos|cu[aá]ntas|total\s+de|cantidad\s+de)\b",
    re.IGNORECASE,
)
_OVERVIEW_HEADER_RE = re.compile(
    r"\b(?:introducci[oó]n|arquitectura\s+general|resumen\s+general)\b",
    re.IGNORECASE,
)
_QUERY_COMBAT_INTERRUPT_RE = re.compile(
    r"\b(?:interrump\w*|interrupci[oó]n|silenci\w*|lanzamiento\s+prolongado|"
    r"antes\s+de\s+completar\w*|me\s+golpean|pierdo\s+el\s+recurso|activ\w+\s+el\s+cd|canalizaci[oó]n)\b",
    re.IGNORECASE,
)
_QUERY_CREATION_RE = re.compile(
    r"\b(?:crear\s+un\s+hechizo|dise[ñn]ar|balance\s+de\s+hechizos|auditor[ií]a|audita|checklist|ipb|m\s*=\s*\d+)\b",
    re.IGNORECASE,
)
_ACTION_LIMIT_RULE_RE = re.compile(
    r"\b(?:l[ií]mite\s+de\s+acciones|carga\s+de\s+dados|reglas\s+vinculantes\s+de\s+calibraci[oó]n)\b",
    re.IGNORECASE,
)
_CREATION_WORKFLOW_RE = re.compile(
    r"\b(?:flujo\s+de\s+trabajo\s+paso\s+a\s+paso|auditor[ií]a\s+de\s+seguridad)\b",
    re.IGNORECASE,
)


def _expand_domain_synonyms(text: str) -> str:
    """Expand common tabletop abbreviations for lexical overlap scoring."""
    expanded = text
    has_ado = bool(_ADO_ABBR_RE.search(text))
    has_ataque_op = bool(_ATAQUE_OP_RE.search(text))
    if has_ado:
        expanded += " ataque de oportunidad"
    if has_ataque_op:
        expanded += " ado"
    if _RUNA_WORD_RE.search(text) and (has_ado or has_ataque_op):
        expanded += " vulnerabilidad runica tipos 1 a 4 grabado"
    if _FORCED_MOVE_QUERY_RE.search(text):
        expanded += " desplazamiento forzado pifia natural atletismo"
    if _TALENT_COUNT_QUERY_RE.search(text):
        expanded += " atributos principales talentos asociados arquitectura general fue des con int vol sab car"
    if _RUNE_PHASE_QUERY_RE.search(text):
        expanded += " fase 1 grabado fase 2 imbucion doble tirada cd resistencia"
    if _SANITY_QI_QUERY_RE.search(text):
        expanded += " cordura pre-muerte muerte mental pifia qi sha zen"
    return expanded


def _norm_tokens(text: str) -> set[str]:
    decomposed = "".join(
        ch
        for ch in unicodedata.normalize("NFD", _expand_domain_synonyms(text).lower())
        if unicodedata.category(ch) != "Mn"
    )
    return {
        tok
        for tok in re.findall(r"[a-z0-9]{4,}", decomposed)
        if tok not in _STOPWORDS
    }


def _rerank_score(item: SearchResult, queries: Sequence[str]) -> float:
    """Apply a lexical/normative adjustment to prioritize rules over illustrative examples."""
    base = float(item.score)
    if not queries:
        return base
    joined_query = " ".join(queries)
    query_tokens = _norm_tokens(joined_query)
    if not query_tokens:
        return base
    fuente = item.payload.fuente or ""
    fuente_tokens = _norm_tokens(fuente)
    text_tokens = _norm_tokens(item.text or "")
    header_overlap = len(query_tokens & fuente_tokens) / len(query_tokens)
    body_overlap = len(query_tokens & text_tokens) / len(query_tokens)
    adjustment = min(0.06, header_overlap * 0.045 + body_overlap * 0.025)

    if _NORMATIVE_HEADER_RE.search(fuente):
        adjustment += 0.055

    raw_text = item.text or ""
    raw_lower = raw_text.lower()
    if _TALENT_COUNT_QUERY_RE.search(joined_query) and (
        "resumen total de talentos" in raw_lower
        or "42 en total" in raw_lower
        or "42 talentos" in raw_lower
    ):
        adjustment += 0.16
    elif _QUERY_COUNT_RE.search(joined_query) and (
        _OVERVIEW_HEADER_RE.search(fuente)
        or "42 talentos" in raw_lower
        or (
            "atributos principales" in raw_lower
            and "talentos asociados" in raw_lower
        )
    ):
        adjustment += 0.08

    if _QUERY_CREATION_RE.search(joined_query) and (
        _ACTION_LIMIT_RULE_RE.search(fuente)
        or _ACTION_LIMIT_RULE_RE.search(raw_text)
    ):
        adjustment += 0.08

    if _RUNE_PHASE_QUERY_RE.search(joined_query) and (
        ("fase 1" in raw_lower and "grabado" in raw_lower)
        or ("fase 2" in raw_lower and ("imbuci" in raw_lower))
        or "doble tirada" in raw_lower
    ):
        adjustment += 0.14

    if _SANITY_QI_QUERY_RE.search(joined_query) and (
        ("cordura" in raw_lower and ("pre-muerte" in raw_lower or "muerte mental" in raw_lower or "100" in raw_lower))
        or ("qi" in raw_lower and "sha" in raw_lower and ("-20" in raw_lower or "zen" in raw_lower))
    ):
        adjustment += 0.14

    if (
        _RUNA_WORD_RE.search(joined_query)
        and (_ADO_ABBR_RE.search(joined_query) or _ATAQUE_OP_RE.search(joined_query))
        and "ataque de oportunidad" in raw_text.lower()
        and "tipos 1 a 4" in raw_text.lower()
    ):
        adjustment += 0.12

    if (
        _QUERY_COMBAT_INTERRUPT_RE.search(joined_query)
        and not _QUERY_CREATION_RE.search(joined_query)
        and (
            _CREATION_WORKFLOW_RE.search(fuente)
            or _CREATION_WORKFLOW_RE.search(raw_text)
        )
    ):
        adjustment -= 0.25

    asks_for_example = bool(_QUERY_EXAMPLE_RE.search(joined_query))
    if not asks_for_example and (
        _EXAMPLE_MARKER_RE.search(fuente)
        or _EXAMPLE_MARKER_RE.search(raw_text[:120])
    ):
        adjustment -= 0.08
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
    filters: SearchFilter | None = None,
) -> list[SearchResult]:
    try:
        results = await asyncio.wait_for(
            asyncio.to_thread(
                retriever.search,
                query=query,
                filters=filters,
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
    filters: SearchFilter | None = None,
    filter_source: str = "explicit",
    broadened_out: list[bool] | None = None,
) -> tuple[EvidenceBundle, list[list[SearchResult]]]:
    """Retrieve per query (k≤5), merge, dedup by chunk_id (best score) and cap total to 6.

    When `filters` is provided and `filter_source == "inferred"`, retries ONCE without filters
    if 0 valid results are returned across all queries (setting `broadened_out[0] = True` if given).
    Explicit filters are never relaxed.
    """
    queries_used = [q for q in (queries or []) if isinstance(q, str) and q.strip()][:2]
    if not queries_used:
        raise RulesRAGUnavailableError("retrieval_error", "No hay consultas autónomas.")

    joined_query_for_pool = " ".join(queries_used)
    candidate_k = (
        max(per_query_k * 5, 25)
        if _TALENT_COUNT_QUERY_RE.search(joined_query_for_pool)
        else max(per_query_k * 3, 15)
    )
    per_query: list[list[SearchResult]] = []
    for query in queries_used:
        raw_results = await _search_one(
            retriever,
            query,
            limit=candidate_k,
            threshold=threshold,
            timeout_seconds=timeout_seconds,
            filters=filters,
        )
        per_query.append([item for item in raw_results if _valid_result(item, threshold)])

    has_any_valid = any(per_query)
    if not has_any_valid and filters is not None and filter_source == "inferred":
        per_query = []
        for query in queries_used:
            raw_results = await _search_one(
                retriever,
                query,
                limit=candidate_k,
                threshold=threshold,
                timeout_seconds=timeout_seconds,
                filters=None,
            )
            per_query.append([item for item in raw_results if _valid_result(item, threshold)])
        if broadened_out is not None:
            if broadened_out:
                broadened_out[0] = True
            else:
                broadened_out.append(True)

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

    # Evict spell/rune-creation workflow distraction chunks on combat-interruption queries
    # when non-creation alternatives exist (otherwise they can survive top-k when few chunks >= threshold).
    joined_query = " ".join(queries_used)
    candidates = list(merged.values())
    if _QUERY_COMBAT_INTERRUPT_RE.search(joined_query) and not _QUERY_CREATION_RE.search(joined_query):
        non_creation = [
            item
            for item in candidates
            if not (
                _CREATION_WORKFLOW_RE.search(item.payload.fuente or "")
                or _CREATION_WORKFLOW_RE.search(item.text or "")
            )
        ]
        if non_creation:
            candidates = non_creation

    # Select top total_k using normative reranking BEFORE cutoff so rules beat illustrative examples,
    # then sort the selected items by raw descending score to satisfy EvidenceBundle's invariant.
    reranked_pool = sorted(
        candidates,
        key=lambda item: _rerank_score(item, queries_used),
        reverse=True,
    )[:total_k]
    ordered = sorted(reranked_pool, key=lambda item: float(item.score), reverse=True)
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
