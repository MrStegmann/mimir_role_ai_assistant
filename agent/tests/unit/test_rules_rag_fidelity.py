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

    assert PROMPT_VERSION == "rules_rag_v5"
    assert "contradice internamente" in FIDELITY_SYSTEM_PROMPT.lower()
    assert "no cubre la entidad o regla" in FIDELITY_SYSTEM_PROMPT.lower()
    assert "cálculo aritmético" in FIDELITY_SYSTEM_PROMPT.lower()
    assert "desigualdad invertida" in FIDELITY_SYSTEM_PROMPT.lower()
    assert "no exime errores matemáticos" in FIDELITY_SYSTEM_PROMPT.lower()
    assert "abstención o datos faltantes" in FIDELITY_SYSTEM_PROMPT.lower()
    assert "debe marcarse `\"status\": \"supported\"`" in FIDELITY_SYSTEM_PROMPT.lower()
    assert "se puede inferir" in GENERATION_SYSTEM_PROMPT.lower()
    assert "no figura en el contexto" in GENERATION_SYSTEM_PROMPT.lower()
    assert "nunca inmediatamente ni duplicado" in GENERATION_SYSTEM_PROMPT.lower()
    assert "clase de dificultad" in GENERATION_SYSTEM_PROMPT.lower()
    assert "premisas restringidas" in GENERATION_SYSTEM_PROMPT.lower()
    assert "abre la respuesta" in GENERATION_SYSTEM_PROMPT.lower()
    assert "ejemplos vs. reglas normativas" in GENERATION_SYSTEM_PROMPT.lower()
    assert "ejemplo ilustrativo" in GENERATION_SYSTEM_PROMPT.lower()
    assert "no rechaces ni pidas datos personales" in GENERATION_SYSTEM_PROMPT.lower()
    assert "comparación explícita paso a paso" in GENERATION_SYSTEM_PROMPT.lower()
    assert "ipb = m + ac + n" in GENERATION_SYSTEM_PROMPT.lower()
    assert "parámetros que faltan" in GENERATION_SYSTEM_PROMPT.lower()
    assert "groserías" in GENERATION_SYSTEM_PROMPT.lower()
    assert "mímir:" in GENERATION_SYSTEM_PROMPT.lower()
    assert "nunca uses esa frase en consultas generales" in GENERATION_SYSTEM_PROMPT.lower()
    assert "revisión de diseño" in GENERATION_SYSTEM_PROMPT.lower()
    assert "infracción vinculante" in GENERATION_SYSTEM_PROMPT.lower()
    assert "no propongas ejemplos hipotéticos" in GENERATION_SYSTEM_PROMPT.lower()
    assert "1 frase breve" in FIDELITY_SYSTEM_PROMPT.lower()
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
    assert llm.calls[0]["format"]["properties"]["checks"]["maxItems"] == 8
    assert llm.calls[0]["options"] == {"num_predict": 1536}
    assert isinstance(llm.calls[1]["format"], dict)
    assert "salida anterior" in str(llm.calls[1]["user_prompt"]).lower()


async def test_verify_fidelity_rejects_numeric_contradiction_in_massive_damage_example() -> None:
    massive_damage_evidence = [
        SearchResult(
            chunk_id="chunk-dano-masivo",
            text=(
                "Daño Neto = Daño Entrante - Mitigación (Armadura / Escudo / Fortaleza / Red. Mágica). "
                "Herida Leve en personajes: daño neto de un único impacto superior a CON, mínimo absoluto de 5."
            ),
            score=0.95,
            payload=ChunkPayload(
                doc_id="guia_heridas",
                tipo="regla",
                categoria="combate",
                nivel_rango="general",
                fuente="gu_a_oficial_de_heridas_y_sanaci_n_v1_0.md :: Daño Masivo",
            ),
        )
    ]
    bad_draft = (
        "Con CON 5, daño entrante 10 y mitigación 3, el daño neto es 7. "
        "No te causa herida, porque el umbral es 5 y el daño neto no alcanza ese umbral. "
        "Si el daño neto fuera 6 o más, sí generaría una herida."
    )
    llm = ScriptedLLMClient(
        lambda system, user: (
            '{"checks": ['
            '{"claim": "10 - 3 = 7", "status": "supported", '
            '"reason": "La resta es correcta: 10 - 3 = 7.", "evidence_refs": ["chunk-dano-masivo"]},'
            '{"claim": "Con umbral 5 y daño neto 7 no se produce herida", "status": "contradicted", '
            '"reason": "7 > 5 supera el umbral de CON 5 (mín. 5), por lo que sí produce Herida Leve; '
            'además contradice la frase siguiente que indica que 6 o más sí genera herida.", '
            '"evidence_refs": ["chunk-dano-masivo"]}'
            '], "notes": "Error de comparación numérica y autocontradicción"}'
        )
    )
    verdict = await verify_fidelity(
        llm,
        "ponme un ejemplo de daño masivo",
        massive_damage_evidence,
        bad_draft,
    )
    assert verdict.supported is False
    assert len(verdict.unsupported_claims) == 1
    assert "7" in verdict.unsupported_claims[0].claim
    assert "5" in verdict.unsupported_claims[0].claim
    assert verdict.unsupported_claims[0].evidence_refs == ["chunk-dano-masivo"]
    assert "cálculo aritmético" in llm.calls[0]["system_prompt"].lower()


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


def test_evidence_prompts_include_version_and_forbid_cross_version_contamination() -> None:
    from dmai_agent.graph.rules_rag.prompts import (
        FIDELITY_SYSTEM_PROMPT,
        GENERATION_SYSTEM_PROMPT,
        build_fidelity_user_prompt,
        build_generation_user_prompt,
    )

    items = [
        SearchResult(
            chunk_id="chunk-v10",
            text="Los Jefes tienen protección contra emboscada en Supercrítico.",
            score=0.88,
            payload=ChunkPayload(
                doc_id="guia_reglas",
                tipo="regla",
                categoria="combate",
                nivel_rango="general",
                fuente="gu_a_oficial_de_reglas_del_sistema_versi_n_1_0.md :: Jefes",
                version="v1.0",
            ),
        ),
        SearchResult(
            chunk_id="chunk-v12",
            text="Las runas se graban antes del combate.",
            score=0.82,
            payload=ChunkPayload(
                doc_id="guia_runas",
                tipo="regla",
                categoria="reglas_sistema",
                nivel_rango="general",
                fuente="gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: Grabado",
                version="v1.2",
            ),
        ),
    ]
    gen_prompt = build_generation_user_prompt("Compara v1.0 y v1.2", items)
    fid_prompt = build_fidelity_user_prompt("Compara v1.0 y v1.2", items, "borrador")

    assert "Versión: v1.0" in gen_prompt
    assert "Versión: v1.2" in gen_prompt
    assert "(Versión: v1.0)" in fid_prompt
    assert "(Versión: v1.2)" in fid_prompt
    assert "misma mecánica" in GENERATION_SYSTEM_PROMPT.lower()
    assert "fragmento 1" in GENERATION_SYSTEM_PROMPT.lower()
    assert "restricciones vinculantes" in GENERATION_SYSTEM_PROMPT.lower()
    assert "versión:" in FIDELITY_SYSTEM_PROMPT.lower()


def test_output_guard_strips_parenthetical_fragment_references() -> None:
    from dmai_agent.security.output_guard import verify_output

    result = verify_output(
        "El enfriamiento debe superar la duración (Fragmento 2). No es acumulable [Fragmento 1]."
    )
    assert result.action == "sanitized"
    assert "Fragmento 2" not in result.final_text
    assert "Fragmento 1" not in result.final_text
    assert "fragment_label_stripped" in result.redacted_reasons


async def test_verify_fidelity_rejects_mismatched_ipb_arithmetic() -> None:
    llm = ScriptedLLMClient(lambda system, user: '{"checks": [], "notes": null}')

    bad = await verify_fidelity(
        llm,
        "Audita esta runa",
        EVIDENCE,
        "Ejemplo hipotético: M=2 (1d6, promedio 3.5) + AC=0 + N=0 = IPB 1.",
    )
    assert bad.supported is False
    assert any("Error aritmético" in c.reason and "2 + 0 + 0 = 2" in c.reason for c in bad.unsupported_claims)

    good = await verify_fidelity(
        llm,
        "Audita esta runa",
        EVIDENCE,
        "Cálculo válido: M=2 + AC=0 + N=0 = IPB 2.",
    )
    assert good.supported is True
    assert good.unsupported_claims == []


def test_generation_user_prompt_omits_fragment_label_and_adds_conditional_reminders() -> None:
    from dmai_agent.graph.rules_rag.prompts import build_generation_user_prompt

    items = [
        SearchResult(
            chunk_id="chunk-v10",
            text="Regla v1.0.",
            score=0.9,
            payload=ChunkPayload(
                doc_id="guia_reglas",
                tipo="regla",
                categoria="combate",
                nivel_rango="general",
                fuente="reglas.md :: Jefes",
                version="v1.0",
            ),
        ),
        SearchResult(
            chunk_id="chunk-v12",
            text="Regla v1.2.",
            score=0.85,
            payload=ChunkPayload(
                doc_id="guia_runas",
                tipo="regla",
                categoria="reglas_sistema",
                nivel_rango="general",
                fuente="runas.md :: Grabado",
                version="v1.2",
            ),
        ),
    ]

    plain = build_generation_user_prompt("¿Qué es el Karma?", items)
    assert "Fragmento " not in plain
    assert "--- Registro (" in plain
    assert "[DETALLES CLAVE A VERIFICAR]" not in plain

    ver_cmp = build_generation_user_prompt(
        "Compara una regla de v1.0 con su revisión v1.2/v2.0.", items
    )
    assert "Fragmento " not in ver_cmp
    assert "v1.0, v1.2" in ver_cmp
    assert "Esa regla no consta en el CSV." in ver_cmp

    talents = build_generation_user_prompt("¿Cuántos talentos tiene el sistema?", items)
    assert "7 atributos" in talents

    runes = build_generation_user_prompt("¿Cómo funciona la CD en las runas al grabarlas?", items)
    assert "Fase 1 (Grabado)" in runes
    assert "Fase 2 (Imbución)" in runes

    sanity = build_generation_user_prompt("¿Cómo funciona la Cordura y el Qi/Sha?", items)
    assert "Muerte Mental" in sanity
    assert "Zen" in sanity

    forced_move = build_generation_user_prompt("¿Puedo usar una segunda acción de movimiento?", items)
    assert "1d20 + Fuerza + Atletismo" in forced_move

    defensive = build_generation_user_prompt(
        "Uso un hechizo defensivo en la fase defensiva y fallo. ¿Entra en CD?", items
    )
    assert "usos defensivos por turno" in defensive

    ipb_audit = build_generation_user_prompt(
        "Calcula el IPB y audita un hechizo de 1 acción con M=4 y sin compensación.", items
    )
    assert "Auditoría IPB (Regla 9)" in ipb_audit
    assert "infracción vinculante de acciones" in ipb_audit
    assert "IPB = M + AC + N" in ipb_audit
    assert "AC`, `N" in ipb_audit

    combat_interrupt = build_generation_user_prompt(
        "Si me golpean y me interrumpen un lanzamiento prolongado de M=4 antes de completarlo, ¿pierdo el recurso?",
        items,
    )
    assert "Auditoría IPB (Regla 9)" not in combat_interrupt
    assert "Auditoría IPB (Regla 9)" not in talents
    assert "Auditoría IPB (Regla 9)" not in plain
