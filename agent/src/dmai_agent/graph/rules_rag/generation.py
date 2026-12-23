"""Verified draft generation and the single controlled retry (FR-011…FR-016)."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Sequence

from dmai_agent.concurrency.inference_gate import (
    InferenceBusyError,
    InferenceGate,
    timed_inference_slot,
)
from dmai_agent.graph.rules_rag.errors import RulesRAGUnavailableError
from dmai_agent.graph.rules_rag.prompts import (
    GENERATION_SYSTEM_PROMPT,
    STRICT_REGENERATION_SYSTEM_PROMPT,
    build_generation_user_prompt,
    build_regeneration_user_prompt,
)
from dmai_agent.graph.rules_rag.schemas import UnsupportedClaim
from dmai_agent.llm.ollama_client import call_llm_generate
from dmai_agent.rag.schemas import SearchResult

_DRAFT_NUM_PREDICT = 1536


_LATEX_TEXT_CMD_RE = re.compile(r"\\(?:text|mathrm|mathbf|mathit)\{([^{}]*)\}")
_LATEX_SYMBOL_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    (r"\times", "×"),
    (r"\geq", "≥"),
    (r"\ge", "≥"),
    (r"\leq", "≤"),
    (r"\le", "≤"),
    (r"\rightarrow", "→"),
    (r"\to", "→"),
    (r"\pm", "±"),
    (r"\cdot", "·"),
)
_LATEX_DISPLAY_MATH_RE = re.compile(r"\$\$(.+?)\$\$", re.DOTALL)
_LATEX_CMD_INLINE_RE = re.compile(r"\$([^$\n]*\\[a-zA-Z]+[^$\n]*)\$")
_LATEX_ASSIGN_TERM = r"[A-Za-z_]{1,4}\s*[=<>≤≥]\s*[+-]?\d+(?:[.,]\d+)?"
_LATEX_SYMBOLIC_EQ = r"[A-Za-z_]{1,6}(?:\s*[=<>≤≥+\-×·/]\s*[+-]?[A-Za-z0-9_.,]+)+"
_LATEX_SYMBOLIC_VAR = r"[A-Z][A-Za-z0-9_]{0,3}"
_LATEX_SIMPLE_INLINE_RE = re.compile(
    rf"\$([+-]?\d+(?:[.,]\d+)?(?:[dD]\d+)?(?:\s*[+\-×=<>≤≥]\s*[+-]?[\w.,]+)*"
    rf"|{_LATEX_ASSIGN_TERM}(?:\s*,\s*{_LATEX_ASSIGN_TERM})*"
    rf"|{_LATEX_SYMBOLIC_EQ}"
    rf"|{_LATEX_SYMBOLIC_VAR})\$"
)


def _normalize_latex_inner(expr: str) -> str:
    cleaned = expr
    while True:
        updated = _LATEX_TEXT_CMD_RE.sub(r"\1", cleaned)
        if updated == cleaned:
            break
        cleaned = updated
    for token, replacement in _LATEX_SYMBOL_REPLACEMENTS:
        cleaned = re.sub(re.escape(token) + r"(?![a-zA-Z])", replacement, cleaned)
    return cleaned.strip()


def _strip_latex_math(text: str) -> str:
    """Deterministically unwrap LaTeX math spans while preserving plain prose and currency."""
    if not text or ("$" not in text and "\\" not in text):
        return text
    cleaned = _LATEX_DISPLAY_MATH_RE.sub(lambda m: _normalize_latex_inner(m.group(1)), text)
    cleaned = _LATEX_CMD_INLINE_RE.sub(lambda m: _normalize_latex_inner(m.group(1)), cleaned)
    cleaned = _LATEX_SIMPLE_INLINE_RE.sub(lambda m: _normalize_latex_inner(m.group(1)), cleaned)
    if "\\text{" in cleaned or "\\mathrm{" in cleaned or "\\mathbf{" in cleaned:
        cleaned = _LATEX_TEXT_CMD_RE.sub(r"\1", cleaned)
    return cleaned


def truncate_answer(text: str, max_chars: int) -> str:
    """Keep the answer within max_chars at a sentence or word boundary (never mid-word)."""
    cleaned = (text or "").strip()
    if len(cleaned) <= max_chars:
        return cleaned
    window = cleaned[: max(1, max_chars - 1)]
    for delimiter in (". ", ".\n", "! ", "? ", "\n"):
        idx = window.rfind(delimiter)
        if idx >= int(max_chars * 0.5):
            return window[: idx + 1].rstrip()
    idx = window.rfind(" ")
    if idx > 0:
        return window[:idx].rstrip() + "…"
    return window.rstrip() + "…"


async def _invoke(
    llm_client: Any,
    system_prompt: str,
    user_prompt: str,
    *,
    inference_gate: InferenceGate | None,
    timeout_seconds: float,
    temperature: float | None = None,
    think: bool | None = None,
    options: dict[str, Any] | None = None,
) -> str:
    async def _call() -> str:
        async with timed_inference_slot(inference_gate):
            return await call_llm_generate(
                llm_client,
                system_prompt,
                user_prompt,
                temperature=temperature,
                think=think,
                options=options,
            )

    try:
        return await asyncio.wait_for(_call(), timeout=timeout_seconds)
    except InferenceBusyError as exc:
        raise RulesRAGUnavailableError("inference_busy", str(exc)) from exc
    except asyncio.TimeoutError as exc:
        raise RulesRAGUnavailableError("inference_timeout", "generation timeout") from exc
    except RulesRAGUnavailableError:
        raise
    except Exception as exc:  # noqa: BLE001 - fail-closed FR-020
        raise RulesRAGUnavailableError("inference_unavailable", str(exc)) from exc


async def generate_draft(
    llm_client: Any,
    query: str,
    evidence: Sequence[SearchResult],
    *,
    inference_gate: InferenceGate | None = None,
    timeout_seconds: float = 120.0,
    max_answer_chars: int = 1800,
    context_max_chars: int | None = None,
    temperature: float = 0.0,
    num_predict: int = _DRAFT_NUM_PREDICT,
) -> str:
    """Generate the first draft using ONLY the current query and retrieved evidence (no history)."""
    prompt = build_generation_user_prompt(
        query,
        evidence,
        context_max_chars=context_max_chars,
    )
    raw = await _invoke(
        llm_client,
        GENERATION_SYSTEM_PROMPT,
        prompt,
        inference_gate=inference_gate,
        timeout_seconds=timeout_seconds,
        temperature=temperature,
        think=False,
        options={"num_predict": int(num_predict), "repeat_penalty": 1.08},
    )
    return truncate_answer(_strip_latex_math(str(raw)), max_answer_chars)


async def regenerate_once(
    llm_client: Any,
    query: str,
    evidence: Sequence[SearchResult],
    unsupported_claims: Sequence[UnsupportedClaim],
    *,
    inference_gate: InferenceGate | None = None,
    timeout_seconds: float = 120.0,
    max_answer_chars: int = 1800,
    context_max_chars: int | None = None,
    num_predict: int = _DRAFT_NUM_PREDICT,
) -> str:
    """Exactly one stricter regeneration using the same evidence and mandatory corrections."""
    prompt = build_regeneration_user_prompt(
        query,
        evidence,
        unsupported_claims,
        context_max_chars=context_max_chars,
    )
    raw = await _invoke(
        llm_client,
        STRICT_REGENERATION_SYSTEM_PROMPT,
        prompt,
        inference_gate=inference_gate,
        timeout_seconds=timeout_seconds,
        temperature=0.0,
        think=False,
        options={"num_predict": int(num_predict), "repeat_penalty": 1.08},
    )
    return truncate_answer(_strip_latex_math(str(raw)), max_answer_chars)


__all__ = ["_strip_latex_math", "generate_draft", "regenerate_once", "truncate_answer"]
