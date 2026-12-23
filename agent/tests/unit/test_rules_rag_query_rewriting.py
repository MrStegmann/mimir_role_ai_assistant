"""Autonomous query construction tests for rules_rag (T031/T050, US1/US3): FR-005..FR-008/FR-012."""

from __future__ import annotations

import asyncio

import pytest

from dmai_agent.concurrency.inference_gate import InferenceGate
from dmai_agent.graph.rules_rag.errors import RulesRAGUnavailableError
from dmai_agent.graph.rules_rag.query_rewriting import (
    construct_autonomous_queries,
    history_reference_required,
)
from dmai_agent.graph.rules_rag.schemas import CleanTurn
from tests.conftest import ScriptedLLMClient


class _SlowLLM:
    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        await asyncio.sleep(0.2)
        return '{"queries": ["tarde"]}'


class _BrokenLLM:
    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        raise RuntimeError("connection refused")


async def test_self_contained_query_skips_history_and_llm() -> None:
    llm = ScriptedLLMClient(lambda system, user: '{"queries": ["NO DEBE USARSE"]}')
    queries, used_history = await construct_autonomous_queries(
        llm,
        "¿Cómo funciona la iniciativa en combate?",
        history=[],
    )
    assert queries == ["¿Cómo funciona la iniciativa en combate?"]
    assert used_history is False
    assert llm.calls == []


async def test_implicit_follow_up_uses_clean_history_and_returns_structured_queries() -> None:
    llm = ScriptedLLMClient(
        lambda system, user: '{"queries": ["recuperacion de puntos de vida", "descanso largo"]}'
    )
    history = [
        CleanTurn(role="user", content="¿Cómo funciona el karma?"),
        CleanTurn(role="assistant", content="El karma mide el equilibrio del personaje."),
        CleanTurn(role="user", content="¿Y cómo se recupera?"),
    ]
    queries, used_history = await construct_autonomous_queries(
        llm,
        "¿Y cómo se recupera?",
        history=history,
    )
    assert used_history is True
    assert queries == ["recuperacion de puntos de vida", "descanso largo"]
    assert len(llm.calls) == 1
    assert "reescritor" in llm.calls[0]["system_prompt"].lower()
    assert "[HISTORIAL LIMPIO RECIENTE]" in llm.calls[0]["user_prompt"]


async def test_malformed_structured_output_falls_back_to_original_query() -> None:
    llm = ScriptedLLMClient(lambda system, user: "no soy json")
    query = "¿Y cómo se recupera?"
    queries, used_history = await construct_autonomous_queries(
        llm,
        query,
        history=[CleanTurn(role="user", content="Karma")],
    )
    assert queries == [query]
    assert used_history is True


async def test_non_self_contained_rewrite_falls_back_to_original_query() -> None:
    llm = ScriptedLLMClient(
        lambda system, user: '{"queries": ["¿Y eso?", "¿Cuánto cuesta?"]}'
    )
    query = "¿Y cómo se recupera?"
    queries, used_history = await construct_autonomous_queries(
        llm,
        query,
        history=[CleanTurn(role="user", content="Karma")],
    )
    assert queries == [query]
    assert used_history is True


async def test_rewrite_with_manual_fragment_falls_back_to_original_query() -> None:
    llm = ScriptedLLMClient(
        lambda system, user: '{"queries": ["[CONTEXTO DEL MANUAL] iniciativa"]}'
    )
    query = "¿Y cómo se recupera?"
    queries, used_history = await construct_autonomous_queries(
        llm,
        query,
        history=[CleanTurn(role="user", content="Karma")],
    )
    assert queries == [query]
    assert used_history is True


async def test_empty_query_list_in_payload_falls_back() -> None:
    llm = ScriptedLLMClient(lambda system, user: '{"queries": []}')
    query = "¿Y eso cómo va?"
    queries, used_history = await construct_autonomous_queries(
        llm,
        query,
        history=[CleanTurn(role="user", content="Iniciativa")],
    )
    assert queries == [query]
    assert used_history is True


async def test_inference_failure_maps_to_fr020() -> None:
    with pytest.raises(RulesRAGUnavailableError) as exc_info:
        await construct_autonomous_queries(
            _BrokenLLM(),
            "¿Y cómo se recupera?",
            history=[CleanTurn(role="user", content="Karma")],
        )
    assert exc_info.value.error_code == "inference_unavailable"


async def test_inference_timeout_maps_to_fr020() -> None:
    with pytest.raises(RulesRAGUnavailableError) as exc_info:
        await construct_autonomous_queries(
            _SlowLLM(),
            "¿Y cómo se recupera?",
            history=[CleanTurn(role="user", content="Karma")],
            timeout_seconds=0.01,
        )
    assert exc_info.value.error_code == "inference_timeout"


async def test_inference_busy_maps_to_fr020() -> None:
    gate = InferenceGate(max_concurrency=1, queue_timeout_seconds=0.01)
    async with gate.slot():
        with pytest.raises(RulesRAGUnavailableError) as exc_info:
            await construct_autonomous_queries(
                ScriptedLLMClient(lambda system, user: '{"queries": ["x"]}'),
                "¿Y cómo se recupera?",
                history=[CleanTurn(role="user", content="Karma")],
                inference_gate=gate,
            )
    assert exc_info.value.error_code == "inference_busy"


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("¿Y cómo se recupera?", True),
        ("¿Y eso?", True),
        ("¿Cuánto cuesta?", True),
        ("¿Qué es la iniciativa?", False),
        ("¿Cómo funciona el combate?", False),
        ("¿Qué es el karma?", False),
        ("Explícame con detalle el funcionamiento del karma y la cordura en el manual.", False),
    ],
)
def test_history_reference_detection(query: str, expected: bool) -> None:
    assert history_reference_required(query) is expected


async def test_short_self_contained_query_does_not_use_history() -> None:
    llm = ScriptedLLMClient(lambda system, user: '{"queries": ["NO DEBE USARSE"]}')
    queries, used_history = await construct_autonomous_queries(
        llm,
        "¿Qué es la iniciativa?",
        history=[CleanTurn(role="user", content="¿Cómo funciona el karma?")],
    )
    assert queries == ["¿Qué es la iniciativa?"]
    assert used_history is False
    assert llm.calls == []


async def test_compound_query_splits_deterministically_without_llm() -> None:
    llm = ScriptedLLMClient(lambda system, user: '{"queries": ["NO DEBE USARSE"]}')
    queries, used_history = await construct_autonomous_queries(
        llm,
        "¿Cómo funciona la Cordura y cómo se diferencia del Qi o Sha?",
        history=[],
    )
    assert used_history is False
    assert llm.calls == []
    assert len(queries) == 2
    assert "Cordura" in queries[0]
    assert "Qi" in queries[1]


async def test_compound_query_splits_on_question_boundary_tc_e03() -> None:
    llm = ScriptedLLMClient(lambda system, user: '{"queries": ["NO DEBE USARSE"]}')
    queries, used_history = await construct_autonomous_queries(
        llm,
        "¿Escala la Cordura máxima con INT/VOL? ¿Cómo sube el Qi en combate?",
        history=[],
    )
    assert used_history is False
    assert llm.calls == []
    assert len(queries) == 2
    assert "Cordura" in queries[0]
    assert "Qi" in queries[1]


async def test_version_comparison_query_splits_deterministically_tc_f02() -> None:
    llm = ScriptedLLMClient(lambda system, user: '{"queries": ["NO DEBE USARSE"]}')
    queries, used_history = await construct_autonomous_queries(
        llm,
        "¿Qué cambia en la v2.0 respecto a la v1.0 sobre la recuperación de Cordura?",
        history=[],
    )
    assert used_history is False
    assert llm.calls == []
    assert len(queries) == 2
    assert "v2.0" in queries[0]
    assert "v1.0" in queries[1]
    assert "Cordura" in queries[0]
    assert "Cordura" in queries[1]


async def test_forced_movement_query_adds_canonical_synonym_query_tc_b03() -> None:
    llm = ScriptedLLMClient(lambda system, user: '{"queries": ["NO DEBE USARSE"]}')
    queries, used_history = await construct_autonomous_queries(
        llm,
        "Ya gasté mi movimiento base de 20 m y quiero moverme otra vez; saco 1 natural en la tirada.",
        history=[],
    )
    assert used_history is False
    assert llm.calls == []
    assert len(queries) == 2
    assert "Desplazamiento Forzado" in queries[1]
    assert "Atletismo" in queries[1]


async def test_talent_count_query_adds_summary_expansion_tc_f01() -> None:
    llm = ScriptedLLMClient(lambda system, user: '{"queries": ["NO DEBE USARSE"]}')
    queries, used_history = await construct_autonomous_queries(
        llm,
        "¿Cuántos talentos tiene el sistema?",
        history=[],
    )
    assert used_history is False
    assert llm.calls == []
    assert len(queries) == 2
    assert queries[0] == "¿Cuántos talentos tiene el sistema?"
    assert "Resumen total de talentos" in queries[1]
    assert "42" in queries[1]
