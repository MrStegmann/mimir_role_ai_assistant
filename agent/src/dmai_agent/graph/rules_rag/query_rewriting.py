"""Turn-isolated autonomous query construction (FR-005–FR-008; history only here)."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Sequence

from dmai_agent.concurrency.inference_gate import InferenceBusyError, InferenceGate
from dmai_agent.graph.rules_rag.errors import RulesRAGUnavailableError
from dmai_agent.graph.rules_rag.prompts import (
    QUERY_CONSTRUCTION_SYSTEM_PROMPT,
    build_query_construction_prompt,
)
from dmai_agent.graph.rules_rag.schemas import AutonomousQuerySet, CleanTurn
from dmai_agent.graph.rules_rag.structured_output import StructuredOutputError, extract_structured_output

_IMPLICIT_REFERENCE_RE = re.compile(
    r"\b(eso|esa|este|esta|esto|ellos|ellas|aquel|aquella|mismo|misma|"
    r"alli|ahi|anterior|dicho|dicha)\b|"
    r"^[¿¡\s]*(y|pero|entonces|ademas|tambien|cuanto|cuanta|cuantos|cuantas|"
    r"como|que|quien|quienes|donde|cuando)\b"
)


def history_reference_required(query: str) -> bool:
    """Return True when the current turn likely depends on prior clean context."""
    cleaned = re.sub(r"\s+", " ", (query or "").strip().lower())
    if not cleaned:
        return False
    if len(cleaned.split()) <= 6:
        return True
    return bool(_IMPLICIT_REFERENCE_RE.search(cleaned))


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
        return _fallback_queries(cleaned_query), False

    prompt = build_query_construction_prompt(
        cleaned_query,
        clean_history,
    )

    async def _invoke() -> str:
        if inference_gate is None:
            return await llm_client.generate(
                system_prompt=QUERY_CONSTRUCTION_SYSTEM_PROMPT,
                user_prompt=prompt,
            )
        async with inference_gate.slot():
            return await llm_client.generate(
                system_prompt=QUERY_CONSTRUCTION_SYSTEM_PROMPT,
                user_prompt=prompt,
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
