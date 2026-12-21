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
        return '{"checks": [], "notes": null}'


class _BrokenLLM:
    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        raise RuntimeError("inference down")


async def test_supported_verdict_accepts_fully_grounded_draft() -> None:
    llm = ScriptedLLMClient(
        lambda system, user: (
            '{"checks": [{"claim": "La iniciativa usa 1d10 más Agilidad", '
            '"status": "supported", "reason": "Coincide literalmente con la evidencia", '
            '"evidence_refs": ["chunk-iniciativa"]}], "notes": null}'
        )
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
            '{"checks": ['
            '{"claim": "La iniciativa suma Agilidad", "status": "supported", '
            '"reason": "Consta en la evidencia", "evidence_refs": ["chunk-iniciativa"]},'
            '{"claim": "La iniciativa usa 1d20", "status": "contradicted", '
            '"reason": "La evidencia indica 1d10", "evidence_refs": ["chunk-iniciativa"]}], '
            '"notes": "Cifra inventada"}'
        )
    )
    verdict = await verify_fidelity(
        llm, "¿Iniciativa?", EVIDENCE, "La iniciativa usa 1d20 más Agilidad."
    )
    assert verdict.supported is False
    assert len(verdict.unsupported_claims) == 1
    assert verdict.unsupported_claims[0].claim == "La iniciativa usa 1d20"
    assert verdict.unsupported_claims[0].evidence_refs == ["chunk-iniciativa"]


async def test_invalid_json_is_fail_closed_fr020() -> None:
    llm = ScriptedLLMClient(lambda system, user: "supported: true")
    with pytest.raises(RulesRAGUnavailableError) as exc_info:
        await verify_fidelity(llm, "q", EVIDENCE, "borrador")
    assert exc_info.value.error_code == "invalid_structured_output"


async def test_legacy_supported_field_is_rejected_by_wire_schema() -> None:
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
    llm = ScriptedLLMClient(lambda system, user: '{"checks": [], "notes": null}')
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
    assert "des" in GENERATION_SYSTEM_PROMPT.lower()
    assert "sab" in GENERATION_SYSTEM_PROMPT.lower()
    assert "car" in GENERATION_SYSTEM_PROMPT.lower()
    assert "meta-instrucciones" in GENERATION_SYSTEM_PROMPT.lower()


async def test_verify_fidelity_passes_json_schema_format_and_repairs_once() -> None:
    class _FormatCapturingLLM:
        def __init__(self) -> None:
            self.calls: list[dict[str, object]] = []
            self._responses = [
                '{"checks": [{"claim": "truncado',
                '{"checks": [{"claim": "x", "status": "invented", "reason": "y", "evidence_refs": []}], "notes": "reparado"}',
            ]

        async def generate(
            self,
            system_prompt: str,
            user_prompt: str,
            *,
            temperature: float | None = None,
            think: bool | None = None,
            options: dict[str, object] | None = None,
            format: object = None,
        ) -> str:
            self.calls.append(
                {
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                    "temperature": temperature,
                    "think": think,
                    "options": options,
                    "format": format,
                }
            )
            return self._responses.pop(0)

    llm = _FormatCapturingLLM()
    verdict = await verify_fidelity(llm, "q", EVIDENCE, "borrador con error")
    assert verdict.supported is False
    assert verdict.notes == "reparado"
    assert len(llm.calls) == 2
    assert isinstance(llm.calls[0]["format"], dict)
    assert "checks" in llm.calls[0]["format"].get("properties", {})
    assert "violations" not in llm.calls[0]["format"].get("properties", {})
    assert "supported" not in llm.calls[0]["format"].get("properties", {})
    assert llm.calls[0]["options"] == {"num_predict": 768}
    assert isinstance(llm.calls[1]["format"], dict)
    assert "salida anterior" in str(llm.calls[1]["user_prompt"]).lower()


def test_min_repair_timeout_threshold_is_raised() -> None:
    from dmai_agent.graph.rules_rag.fidelity import _MIN_REPAIR_TIMEOUT_SECONDS

    assert _MIN_REPAIR_TIMEOUT_SECONDS == 15.0


def test_evidence_prompts_respect_context_max_chars() -> None:
    from dmai_agent.graph.rules_rag.prompts import (
        build_fidelity_user_prompt,
        build_generation_user_prompt,
    )

    long_items = [
        SearchResult(
            chunk_id=f"chunk-{i}",
            text=f"Regla {i}. " + ("Detalle de mecánica normativa. " * 20),
            score=0.9 - i * 0.05,
            payload=ChunkPayload(
                doc_id="guia",
                tipo="regla",
                categoria="combate",
                nivel_rango="general",
                fuente=f"guia.md :: Seccion {i}",
            ),
        )
        for i in range(4)
    ]
    gen_prompt = build_generation_user_prompt("¿Cómo funciona?", long_items, context_max_chars=700)
    fid_prompt = build_fidelity_user_prompt("¿Cómo funciona?", long_items, "borrador", context_max_chars=700)

    assert "Regla 0." in gen_prompt
    assert "Regla 3." not in gen_prompt
    assert "Regla 0." in fid_prompt
    assert "Regla 3." not in fid_prompt
