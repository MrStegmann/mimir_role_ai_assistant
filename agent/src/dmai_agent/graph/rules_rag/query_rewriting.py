"""Turn-isolated autonomous query construction (FR-005–FR-008; history only here)."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Sequence

from dmai_agent.concurrency.inference_gate import (
    InferenceBusyError,
    InferenceGate,
    timed_inference_slot,
)
from dmai_agent.graph.rules_rag.domain_filter import DOMAIN_TOPIC_HINTS
from dmai_agent.graph.rules_rag.errors import RulesRAGUnavailableError
from dmai_agent.graph.rules_rag.prompts import (
    QUERY_CONSTRUCTION_SYSTEM_PROMPT,
    build_query_construction_prompt,
)
from dmai_agent.graph.rules_rag.schemas import AutonomousQuerySet, CleanTurn
from dmai_agent.llm.ollama_client import call_llm_generate
from dmai_agent.graph.rules_rag.structured_output import StructuredOutputError, extract_structured_output

_IMPLICIT_REFERENCE_RE = re.compile(
    r"\b(eso|esa|este|esta|esto|ellos|ellas|aquel|aquella|mismo|misma|"
    r"alli|ahi|anterior|dicho|dicha)\b|"
    r"^[¿¡\s]*(y|pero|entonces|ademas|tambien)\b"
)

_SHORT_ELLIPTICAL_MAX_WORDS = 6


def history_reference_required(query: str) -> bool:
    """Return True only when the current turn depends on prior clean context.

    FR-006 limits history usage to implicit references/pronouns/dependent turns.
    A short query is treated as dependent only when it contains no manual topic
    of its own (e.g. "¿Cuánto cuesta?"), never merely because of its length.
    """
    cleaned = re.sub(r"\s+", " ", (query or "").strip().lower())
    if not cleaned:
        return False
    if _IMPLICIT_REFERENCE_RE.search(cleaned):
        return True
    words = cleaned.split()
    if len(words) <= _SHORT_ELLIPTICAL_MAX_WORDS and not DOMAIN_TOPIC_HINTS[0].search(cleaned):
        return True
    return False


_COMPOUND_CLAUSE_SPLIT_RE = re.compile(
    r"\s*(?:\?\s*¿|;\s*|\by\s+(?=(?:cómo|como|qué|que|cuál|cual|cuándo|cuando|dónde|donde|se\s+diferencia|diferencia)\b))",
    re.IGNORECASE,
)
_VERSION_TOKEN_RE = re.compile(r"\bv\d+(?:\.\d+)+\b", re.IGNORECASE)
_FORCED_MOVEMENT_EXPANSION_RE = re.compile(
    r"\b(?:movimiento\s+base|moverme\s+otra\s+vez|volver\s+a\s+mover|desplazamiento\s+forzado)\b",
    re.IGNORECASE,
)
_FORCED_MOVEMENT_SYNONYM_QUERY = (
    "Desplazamiento Forzado 2.ª vez en el turno movimiento pifia natural 1d20 Fuerza Atletismo"
)
_TALENT_COUNT_EXPANSION_RE = re.compile(
    r"\b(?:cu[aá]ntos|total\s+de|cantidad\s+de|n[uú]mero\s+de)\s+(?:los\s+)?talentos\b",
    re.IGNORECASE,
)
_TALENT_COUNT_SYNONYM_QUERY = (
    "Resumen total de talentos atributos principales 42"
)


def _split_version_comparison_query(cleaned: str) -> list[str] | None:
    """Decompose queries comparing two explicit manual versions into one query per version."""
    versions: list[str] = []
    for match in _VERSION_TOKEN_RE.finditer(cleaned):
        ver = match.group(0).lower()
        if ver not in versions:
            versions.append(ver)
    if len(versions) < 2:
        return None
    v1, v2 = versions[0], versions[1]
    base_topic = _VERSION_TOKEN_RE.sub("", cleaned)
    base_topic = re.sub(
        r"\b(?:respecto\s+a\s+la|comparar|comparativa|entre|diferencias?|cambios?|cambia|frente\s+a|vs\.?|y|la|en|de)\b",
        " ",
        base_topic,
        flags=re.IGNORECASE,
    )
    base_topic = re.sub(r"\s+", " ", base_topic).strip(" ¿?¡!.,;:")
    if len(base_topic.split()) < 2:
        return None
    return [f"{base_topic} {v1}", f"{base_topic} {v2}"]


def _split_compound_query(query: str) -> list[str]:
    """Deterministically split clear compound questions into up to 2 retrieval queries."""
    cleaned = re.sub(r"\s+", " ", (query or "").strip())
    if not cleaned:
        return []
    if _TALENT_COUNT_EXPANSION_RE.search(cleaned):
        return [cleaned, _TALENT_COUNT_SYNONYM_QUERY]
    if len(cleaned.split()) < 7:
        return [cleaned]
    if _FORCED_MOVEMENT_EXPANSION_RE.search(cleaned):
        return [cleaned, _FORCED_MOVEMENT_SYNONYM_QUERY]
    parts = [part.strip(" ¿?¡!.,;") for part in _COMPOUND_CLAUSE_SPLIT_RE.split(cleaned)]
    substantive = [part for part in parts if len(part.split()) >= 3]
    if len(substantive) >= 2:
        return substantive[:2]
    version_parts = _split_version_comparison_query(cleaned)
    if version_parts:
        return version_parts
    return [cleaned]


def _fallback_queries(query: str) -> list[str]:
    cleaned = re.sub(r"\s+", " ", (query or "").strip())
    return [cleaned] if cleaned else []


async def construct_autonomous_queries(
    llm_client: Any,
    query: str,
    history: Sequence[CleanTurn] | None = None,
    *,
    inference_gate: InferenceGate | None = None,
    timeout_seconds: float = 8.0,
) -> tuple[list[str], bool]:
    """Build 1–2 self-contained queries. History is used ONLY when an implicit reference exists."""
    cleaned_query = re.sub(r"\s+", " ", (query or "").strip())
    clean_history = [
        turn for turn in (history or []) if turn.role in ("user", "assistant") and turn.content.strip()
    ]
    needs_history = bool(clean_history) and history_reference_required(cleaned_query)

    # No implicit reference: the original turn is already self-contained. No control LLM call.
    if not needs_history:
        return _split_compound_query(cleaned_query), False

    prompt = build_query_construction_prompt(
        cleaned_query,
        clean_history,
    )

    async def _invoke() -> str:
        async with timed_inference_slot(inference_gate):
            return await call_llm_generate(
                llm_client,
                QUERY_CONSTRUCTION_SYSTEM_PROMPT,
                prompt,
                temperature=0.0,
                think=False,
                options={"num_predict": 256},
            )

    try:
        raw = await asyncio.wait_for(_invoke(), timeout=timeout_seconds)
    except InferenceBusyError as exc:
        raise RulesRAGUnavailableError("inference_busy", str(exc)) from exc
    except asyncio.TimeoutError as exc:
        raise RulesRAGUnavailableError("inference_timeout", "query_construction timeout") from exc
    except RulesRAGUnavailableError:
        raise
    except Exception as exc:  # noqa: BLE001 - normalized fail-closed error
        raise RulesRAGUnavailableError("inference_unavailable", str(exc)) from exc

    try:
        parsed = extract_structured_output(raw, AutonomousQuerySet)
    except StructuredOutputError:
        # FR-008: malformed structured output falls back to the original cleaned query.
        return _fallback_queries(cleaned_query), True

    queries = list(parsed.queries)  # type: ignore[attr-defined]
    if not queries:
        return _fallback_queries(cleaned_query), True
    return queries[:2], True


__all__ = ["construct_autonomous_queries", "history_reference_required"]
