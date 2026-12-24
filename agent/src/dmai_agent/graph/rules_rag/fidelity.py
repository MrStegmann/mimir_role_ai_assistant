"""Strict fail-closed fidelity verification against retrieved evidence (FR-014/FR-020)."""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any, Literal, Sequence

from loguru import logger

from pydantic import BaseModel, ConfigDict, Field

from dmai_agent.concurrency.inference_gate import (
    InferenceBusyError,
    InferenceGate,
    timed_inference_slot,
)
from dmai_agent.graph.rules_rag.errors import RulesRAGUnavailableError
from dmai_agent.graph.rules_rag.prompts import FIDELITY_SYSTEM_PROMPT, build_fidelity_user_prompt
from dmai_agent.graph.rules_rag.schemas import FidelityVerdict, UnsupportedClaim
from dmai_agent.graph.rules_rag.structured_output import StructuredOutputError, extract_structured_output
from dmai_agent.llm.ollama_client import call_llm_generate
from dmai_agent.rag.schemas import SearchResult

_FIDELITY_NUM_PREDICT = 1536
_RAW_PREVIEW_MAX_CHARS = 300
_MIN_REPAIR_TIMEOUT_SECONDS = 15.0

_IPB_EQUATION_RE = re.compile(
    r"\bM\s*=\s*(-?\d+(?:[.,]\d+)?)"
    r"(?:\s*\([^)\n]{0,60}\))?"
    r"\s*\+\s*AC\s*=\s*(-?\d+(?:[.,]\d+)?)"
    r"(?:\s*\([^)\n]{0,60}\))?"
    r"\s*\+\s*N\s*=\s*(-?\d+(?:[.,]\d+)?)"
    r"(?:\s*\([^)\n]{0,60}\))?"
    r"\s*=\s*(?:IPB\s*=?\s*)?(-?\d+(?:[.,]\d+)?)",
    re.IGNORECASE,
)
_SIMPLE_SUM3_RE = re.compile(
    r"(?<![A-Za-z0-9_])(-?\d+(?:[.,]\d+)?)\s*\+\s*(-?\d+(?:[.,]\d+)?)\s*\+\s*(-?\d+(?:[.,]\d+)?)"
    r"\s*=\s*(?:IPB\s*=?\s*)?(-?\d+(?:[.,]\d+)?)(?![A-Za-z0-9_dD])",
    re.IGNORECASE,
)


def _parse_num(raw: str) -> float:
    return float(raw.replace(",", "."))


def _check_arithmetic_consistency(draft: str) -> list[UnsupportedClaim]:
    """Deterministically detect mismatched M+AC+N=IPB and simple a+b+c=d equations."""
    text = str(draft or "")
    if "+" not in text or "=" not in text:
        return []
    errors: list[UnsupportedClaim] = []
    matched_spans: list[tuple[int, int]] = []
    for match in _IPB_EQUATION_RE.finditer(text):
        matched_spans.append(match.span())
        a, b, c, d = (_parse_num(match.group(i)) for i in (1, 2, 3, 4))
        expected = a + b + c
        if abs(expected - d) > 1e-6:
            errors.append(
                UnsupportedClaim(
                    claim=match.group(0).strip(),
                    reason=f"Error aritmético: {a:g} + {b:g} + {c:g} = {expected:g}, no {d:g}.",
                    evidence_refs=[],
                )
            )
    for match in _SIMPLE_SUM3_RE.finditer(text):
        start, end = match.span()
        if any(s <= start and end <= e for s, e in matched_spans):
            continue
        a, b, c, d = (_parse_num(match.group(i)) for i in (1, 2, 3, 4))
        expected = a + b + c
        if abs(expected - d) > 1e-6:
            errors.append(
                UnsupportedClaim(
                    claim=match.group(0).strip(),
                    reason=f"Error aritmético: {a:g} + {b:g} + {c:g} = {expected:g}, no {d:g}.",
                    evidence_refs=[],
                )
            )
    return errors


class _ClaimAuditItem(BaseModel):
    """Per-claim classification emitted by the verifier LLM."""

    model_config = ConfigDict(extra="forbid")

    claim: str = Field(..., min_length=1)
    status: Literal["supported", "contradicted", "invented"]
    reason: str = Field(..., min_length=1)
    evidence_refs: list[str] = Field(default_factory=list)


class _FidelityAuditOutput(BaseModel):
    """Wire-only LLM schema for per-claim fidelity auditing; supported is derived in Python."""

    model_config = ConfigDict(extra="forbid")

    checks: list[_ClaimAuditItem] = Field(default_factory=list, max_length=8)
    notes: str | None = None


def _to_verdict(
    audit: _FidelityAuditOutput,
    *,
    arithmetic_errors: Sequence[UnsupportedClaim] = (),
) -> FidelityVerdict:
    failing = [
        UnsupportedClaim(
            claim=item.claim,
            reason=item.reason,
            evidence_refs=list(item.evidence_refs),
        )
        for item in audit.checks
        if item.status in ("contradicted", "invented")
    ]
    if arithmetic_errors:
        failing.extend(arithmetic_errors)
    return FidelityVerdict(
        supported=len(failing) == 0,
        unsupported_claims=failing,
        notes=audit.notes,
    )


def _sanitize_raw_preview(raw: str) -> str:
    collapsed = " ".join(str(raw or "").split())
    if len(collapsed) <= _RAW_PREVIEW_MAX_CHARS:
        return collapsed
    return collapsed[:_RAW_PREVIEW_MAX_CHARS] + "…"


async def verify_fidelity(
    llm_client: Any,
    query: str,
    evidence: Sequence[SearchResult],
    draft: str,
    *,
    inference_gate: InferenceGate | None = None,
    timeout_seconds: float = 20.0,
    context_max_chars: int | None = None,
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

    prompt = build_fidelity_user_prompt(
        query,
        evidence,
        draft,
        context_max_chars=context_max_chars,
    )
    verdict_schema = _FidelityAuditOutput.model_json_schema()

    async def _invoke(user_prompt: str, call_timeout: float) -> str:
        async def _call() -> str:
            async with timed_inference_slot(inference_gate):
                return await call_llm_generate(
                    llm_client,
                    FIDELITY_SYSTEM_PROMPT,
                    user_prompt,
                    temperature=0.0,
                    think=False,
                    options={"num_predict": _FIDELITY_NUM_PREDICT},
                    format=verdict_schema,
                )

        try:
            return await asyncio.wait_for(_call(), timeout=call_timeout)
        except InferenceBusyError as exc:
            raise RulesRAGUnavailableError("inference_busy", str(exc)) from exc
        except asyncio.TimeoutError as exc:
            raise RulesRAGUnavailableError("inference_timeout", "fidelity timeout") from exc
        except RulesRAGUnavailableError:
            raise
        except Exception as exc:  # noqa: BLE001 - fail-closed FR-020
            raise RulesRAGUnavailableError("inference_unavailable", str(exc)) from exc

    arithmetic_errors = _check_arithmetic_consistency(draft)
    started = time.monotonic()
    raw = await _invoke(prompt, timeout_seconds)
    try:
        parsed = extract_structured_output(raw, _FidelityAuditOutput)
        return _to_verdict(parsed, arithmetic_errors=arithmetic_errors)  # type: ignore[arg-type]
    except StructuredOutputError as first_exc:
        logger.bind(
            event="rules_rag_fidelity_parse_error",
            stage="fidelity_verify",
            attempt=1,
            error=str(first_exc),
            raw_preview=_sanitize_raw_preview(raw),
        ).warning("fidelity structured output parse failed")

        elapsed = time.monotonic() - started
        remaining_timeout = timeout_seconds - elapsed
        if remaining_timeout < _MIN_REPAIR_TIMEOUT_SECONDS:
            raise RulesRAGUnavailableError("invalid_structured_output", str(first_exc)) from first_exc

        repair_prompt = (
            "Tu salida anterior no fue un JSON válido que cumpla el esquema exigido.\n"
            f"Error de validación: {first_exc}\n\n"
            "Devuelve EXCLUSIVAMENTE un objeto JSON válido con la forma:\n"
            '{"checks": [{"claim": "...", "status": "supported", "reason": "...", "evidence_refs": []}], "notes": null}\n'
            'Valores permitidos para status: "supported", "contradicted" o "invented".\n'
            "Limita checks a un máximo de 8 afirmaciones clave.\n\n"
            f"{prompt}"
        )
        repaired_raw = await _invoke(repair_prompt, remaining_timeout)
        try:
            repaired_parsed = extract_structured_output(repaired_raw, _FidelityAuditOutput)
            return _to_verdict(repaired_parsed, arithmetic_errors=arithmetic_errors)  # type: ignore[arg-type]
        except StructuredOutputError as second_exc:
            logger.bind(
                event="rules_rag_fidelity_parse_error",
                stage="fidelity_verify",
                attempt=2,
                error=str(second_exc),
                raw_preview=_sanitize_raw_preview(repaired_raw),
            ).warning("fidelity repair structured output parse failed")
            raise RulesRAGUnavailableError("invalid_structured_output", str(second_exc)) from second_exc


__all__ = ["verify_fidelity"]
