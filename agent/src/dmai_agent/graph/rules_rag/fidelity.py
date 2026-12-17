"""Strict fail-closed fidelity verification against retrieved evidence (FR-014/FR-020)."""

from __future__ import annotations

import asyncio
from typing import Any, Sequence

from dmai_agent.concurrency.inference_gate import (
    InferenceBusyError,
    InferenceGate,
    timed_inference_slot,
)
from dmai_agent.graph.rules_rag.errors import RulesRAGUnavailableError
from dmai_agent.graph.rules_rag.prompts import FIDELITY_SYSTEM_PROMPT, build_fidelity_user_prompt
from dmai_agent.graph.rules_rag.schemas import FidelityVerdict, UnsupportedClaim
from dmai_agent.llm.ollama_client import call_llm_generate
from dmai_agent.graph.rules_rag.structured_output import StructuredOutputError, extract_structured_output
from dmai_agent.rag.schemas import SearchResult


async def verify_fidelity(
    llm_client: Any,
    query: str,
    evidence: Sequence[SearchResult],
    draft: str,
    *,
    inference_gate: InferenceGate | None = None,
    timeout_seconds: float = 20.0,
) -> FidelityVerdict:
    """Audit every rule/number/cost/roll/effect against the evidence; invalid output is FR-020."""
    if not isinstance(draft, str) or not draft.strip():
        return FidelityVerdict(
            supported=False,
            unsupported_claims=[
                UnsupportedClaim(
                    claim="El borrador está vacío.",
                    reason="No hay contenido que pueda respaldarse con la evidencia.",
                )
            ],
            notes="Borrador vacío; se tratará como no respaldado.",
        )

    prompt = build_fidelity_user_prompt(query, evidence, draft)

    async def _invoke() -> str:
        async with timed_inference_slot(inference_gate):
            return await call_llm_generate(
                llm_client,
                FIDELITY_SYSTEM_PROMPT,
                prompt,
                temperature=0.0,
                think=False,
                options={"num_predict": 512},
            )

    try:
        raw = await asyncio.wait_for(_invoke(), timeout=timeout_seconds)
    except InferenceBusyError as exc:
        raise RulesRAGUnavailableError("inference_busy", str(exc)) from exc
    except asyncio.TimeoutError as exc:
        raise RulesRAGUnavailableError("inference_timeout", "fidelity timeout") from exc
    except RulesRAGUnavailableError:
        raise
    except Exception as exc:  # noqa: BLE001 - fail-closed FR-020
        raise RulesRAGUnavailableError("inference_unavailable", str(exc)) from exc

    try:
        verdict = extract_structured_output(raw, FidelityVerdict)
    except StructuredOutputError as exc:
        # Invalid/unparseable verdict: never approve, never consume the retry (FR-020).
        raise RulesRAGUnavailableError("invalid_structured_output", str(exc)) from exc
    return verdict  # type: ignore[return-value]


__all__ = ["verify_fidelity"]
