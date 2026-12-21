"""Fidelity verification tests for rules_rag (T058/T061/T062, US4): FR-014/FR-018/FR-020."""

from __future__ import annotations

import asyncio

import pytest

from dmai_agent.graph.rules_rag.errors import RulesRAGUnavailableError
from dmai_agent.graph.rules_rag.fidelity import verify_fidelity
from dmai_agent.rag.schemas import ChunkPayload, SearchResult
from tests.conftest import ScriptedLLMClient

EVIDENCE = [
    SearchResult(
        chunk_id="chunk-iniciativa",
        text="La iniciativa se determina con 1d10 más el modificador de Agilidad.",
        score=0.9,
        payload=ChunkPayload(
            doc_id="guia_combate",
            tipo="regla",
            categoria="combate",
            nivel_rango="general",
            fuente="guia_combate.md :: Iniciativa",
        ),
    )
]


class _SlowLLM:
    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        await asyncio.sleep(0.2)
        return '{"supported": true, "unsupported_claims": [], "notes": null}'


class _BrokenLLM:
    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        raise RuntimeError("inference down")


async def test_supported_verdict_accepts_fully_grounded_draft() -> None:
    llm = ScriptedLLMClient(
        lambda system, user: '{"supported": true, "unsupported_claims": [], "notes": null}'
    )
    verdict = await verify_fidelity(
        llm,
        "¿Cómo funciona la iniciativa?",
        EVIDENCE,
        "La iniciativa se determina con 1d10 más Agilidad.",
    )
    assert verdict.supported is True
    assert verdict.unsupported_claims == []
    assert "auditor" in llm.calls[0]["system_prompt"].lower()
    assert "[EVIDENCIA]" in llm.calls[0]["user_prompt"]
    assert "chunk-iniciativa" in llm.calls[0]["user_prompt"]


async def test_unsupported_claims_are_preserved() -> None:
    llm = ScriptedLLMClient(
        lambda system, user: (
            '{"supported": false, "unsupported_claims": ['
            '{"claim": "La iniciativa usa 1d20", "reason": "La evidencia indica 1d10", '
            '"evidence_refs": ["chunk-iniciativa"]}], "notes": "Cifra inventada"}'
        )
    )
    verdict = await verify_fidelity(
        llm, "¿Iniciativa?", EVIDENCE, "La iniciativa usa 1d20 más Agilidad."
    )
    assert verdict.supported is False
    assert verdict.unsupported_claims[0].claim == "La iniciativa usa 1d20"
    assert verdict.unsupported_claims[0].evidence_refs == ["chunk-iniciativa"]


async def test_invalid_json_is_fail_closed_fr020() -> None:
    llm = ScriptedLLMClient(lambda system, user: "supported: true")
    with pytest.raises(RulesRAGUnavailableError) as exc_info:
        await verify_fidelity(llm, "q", EVIDENCE, "borrador")
    assert exc_info.value.error_code == "invalid_structured_output"


async def test_schema_inconsistent_verdict_is_fail_closed_fr020() -> None:
    llm = ScriptedLLMClient(
        lambda system, user: (
            '{"supported": true, "unsupported_claims": ['
            '{"claim": "x", "reason": "y", "evidence_refs": []}], "notes": null}'
        )
    )
    with pytest.raises(RulesRAGUnavailableError) as exc_info:
        await verify_fidelity(llm, "q", EVIDENCE, "borrador")
    assert exc_info.value.error_code == "invalid_structured_output"


async def test_empty_draft_is_treated_as_unsupported_without_llm_call() -> None:
    llm = ScriptedLLMClient(lambda system, user: '{"supported": true, "unsupported_claims": [], "notes": null}')
    verdict = await verify_fidelity(llm, "q", EVIDENCE, "   ")
    assert verdict.supported is False
    assert verdict.unsupported_claims
    assert llm.calls == []


async def test_timeout_maps_to_fr020() -> None:
    with pytest.raises(RulesRAGUnavailableError) as exc_info:
        await verify_fidelity(_SlowLLM(), "q", EVIDENCE, "borrador", timeout_seconds=0.01)
    assert exc_info.value.error_code == "inference_timeout"


async def test_inference_failure_maps_to_fr020() -> None:
    with pytest.raises(RulesRAGUnavailableError) as exc_info:
        await verify_fidelity(_BrokenLLM(), "q", EVIDENCE, "borrador")
    assert exc_info.value.error_code == "inference_unavailable"


def test_prompts_define_version_and_hardened_guardrails() -> None:
    from dmai_agent.graph.rules_rag.prompts import (
        FIDELITY_SYSTEM_PROMPT,
        GENERATION_SYSTEM_PROMPT,
        PROMPT_VERSION,
    )

    assert PROMPT_VERSION == "rules_rag_v2"
    assert "contradice internamente" in FIDELITY_SYSTEM_PROMPT.lower()
    assert "no cubre la entidad o regla" in FIDELITY_SYSTEM_PROMPT.lower()
    assert "clase de dificultad" in GENERATION_SYSTEM_PROMPT.lower()
    assert "premisas restringidas" in GENERATION_SYSTEM_PROMPT.lower()
    assert "ejemplos vs. reglas normativas" in GENERATION_SYSTEM_PROMPT.lower()
