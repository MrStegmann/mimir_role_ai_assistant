"""Subgraph wiring tests for rules_rag (T030/T051/T052/T059, US1/US3/US4)."""

from __future__ import annotations

import asyncio
import json

import pytest

from dmai_agent.graph.rules_rag import (
    INSUFFICIENT_EVIDENCE_MESSAGE,
    OUT_OF_DOMAIN_MESSAGE,
    TEMPORARY_UNAVAILABLE_MESSAGE,
    RulesRAGResult,
    RulesRAGSubgraph,
    build_rules_rag_subgraph,
)
from dmai_agent.graph.rules_rag.schemas import CleanTurn, MAX_STATE_QUERY_CHARS
from dmai_agent.rag.schemas import ChunkPayload, SearchResult
from tests.conftest import FakeHybridRetriever, ScriptedLLMClient


def make_result(chunk_id: str, score: float, text: str = "La iniciativa usa 1d10 más Agilidad.") -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        text=text,
        score=score,
        payload=ChunkPayload(
            doc_id="guia_combate",
            tipo="regla",
            categoria="combate",
            nivel_rango="general",
            fuente=f"guia_combate.md :: {chunk_id}",
        ),
    )


class Responder:
    """Routes LLM calls by system prompt: rewrite, generate, or fidelity."""

    def __init__(self, drafts, verdicts, queries=None) -> None:
        self.drafts = list(drafts)
        self.verdicts = list(verdicts)
        self.queries = queries or ["iniciativa en combate"]
        self._draft_index = 0
        self._verdict_index = 0

    @staticmethod
    def _verdict_json(supported: bool, claims=None) -> str:
        return json.dumps(
            {
                "checks": (
                    []
                    if supported
                    else [
                        {
                            "claim": c["claim"],
                            "status": "contradicted",
                            "reason": c["reason"],
                            "evidence_refs": list(c.get("evidence_refs", [])),
                        }
                        for c in (claims or [])
                    ]
                ),
                "notes": None,
            }
        )

    def __call__(self, system_prompt: str, user_prompt: str) -> str:
        lowered = system_prompt.lower()
        if "reescritor" in lowered:
            return json.dumps({"queries": self.queries})
        if "auditor" in lowered:
            verdict = self.verdicts[min(self._verdict_index, len(self.verdicts) - 1)]
            self._verdict_index += 1
            return (
                self._verdict_json(True)
                if verdict is True
                else self._verdict_json(False, verdict)
            )
        draft = self.drafts[min(self._draft_index, len(self.drafts) - 1)]
        self._draft_index += 1
        return draft


def build_subgraph(llm_responder: Responder, results: list[SearchResult], **kwargs) -> tuple[RulesRAGSubgraph, FakeHybridRetriever, ScriptedLLMClient]:
    retriever = FakeHybridRetriever(results=results)
    llm = ScriptedLLMClient(llm_responder)
    subgraph = build_rules_rag_subgraph(llm_client=llm, retriever=retriever, **kwargs)
    return subgraph, retriever, llm


async def test_verified_flow_returns_generated_answer_with_sources() -> None:
    responder = Responder(
        drafts=["La iniciativa se determina con 1d10 más el modificador de Agilidad."],
        verdicts=[True],
    )
    subgraph, retriever, llm = build_subgraph(
        responder,
        [make_result("combate-1", 0.92), make_result("combate-2", 0.71)],
    )
    result = await subgraph.ainvoke(
        {"session_key": "discord:thread:mvp", "query": "¿Cómo funciona la iniciativa en combate?"}
    )

    assert result["decision"] == "llm_generated"
    assert result["response"] == "La iniciativa se determina con 1d10 más el modificador de Agilidad."
    assert result["sources"] == ["guia_combate.md :: combate-1", "guia_combate.md :: combate-2"]
    assert result["llm_invoked"] is True
    assert result["attempts"] == 1
    assert result["max_score"] == 0.92
    assert result["evidence_count"] == 2
    assert set(result) == set(RulesRAGResult.model_fields)
    RulesRAGResult.model_validate(result)
    assert len(retriever.calls) == 1
    assert len(llm.calls) == 2  # generation + fidelity only (no history rewrite)


async def test_out_of_domain_is_cut_off_without_retrieval_or_llm() -> None:
    subgraph, retriever, llm = build_subgraph(
        Responder(drafts=["no"], verdicts=[True]), [make_result("x", 0.9)]
    )
    result = await subgraph.ainvoke(
        {"session_key": "discord:thread:cutoff", "query": "¿Cómo se juega a D&D 5e?"}
    )

    assert result["decision"] == "out_of_domain_cutoff"
    assert result["response"] == OUT_OF_DOMAIN_MESSAGE
    assert result["llm_invoked"] is False
    assert result["sources"] == []
    assert retriever.calls == []
    assert llm.calls == []


async def test_no_evidence_is_cut_off_before_generation() -> None:
    subgraph, retriever, llm = build_subgraph(
        Responder(drafts=["no debe generarse"], verdicts=[True]),
        [make_result("low", 0.20), make_result("lower", 0.10)],
    )
    result = await subgraph.ainvoke(
        {"session_key": "discord:thread:nodata", "query": "¿Cómo funciona la iniciativa en combate?"}
    )

    assert result["decision"] == "no_data_cutoff"
    assert result["response"] == INSUFFICIENT_EVIDENCE_MESSAGE
    assert result["llm_invoked"] is False
    assert result["sources"] == []
    assert len(retriever.calls) == 1
    assert llm.calls == []


async def test_retry_then_success_uses_exactly_one_retry() -> None:
    claim = [{"claim": "La iniciativa usa 1d20", "reason": "No consta", "evidence_refs": []}]
    responder = Responder(
        drafts=["La iniciativa usa 1d20.", "La iniciativa se determina con 1d10 más Agilidad."],
        verdicts=[claim, True],
    )
    subgraph, _retriever, llm = build_subgraph(responder, [make_result("combate-1", 0.9)])

    result = await subgraph.ainvoke(
        {"session_key": "discord:thread:retry", "query": "¿Cómo funciona la iniciativa en combate?"}
    )

    assert result["decision"] == "llm_generated"
    assert result["attempts"] == 2
    assert result["response"].startswith("La iniciativa se determina con 1d10")
    assert len(llm.calls) == 4  # generate, verify, regenerate, verify
    assert any("[CORRECCIONES OBLIGATORIAS" in call["user_prompt"] for call in llm.calls)


async def test_second_failed_verification_returns_insufficient_without_looping() -> None:
    claim = [{"claim": "Cuesta 5 puntos", "reason": "No consta", "evidence_refs": []}]
    responder = Responder(drafts=["Inventado 1", "Inventado 2"], verdicts=[claim, claim])
    subgraph, _retriever, llm = build_subgraph(responder, [make_result("combate-1", 0.9)])

    result = await subgraph.ainvoke(
        {"session_key": "discord:thread:fail", "query": "¿Cómo funciona la iniciativa en combate?"}
    )

    assert result["decision"] == "no_data_cutoff"
    assert result["response"] == INSUFFICIENT_EVIDENCE_MESSAGE
    assert result["attempts"] == 2
    assert len(llm.calls) == 4


async def test_generation_and_fidelity_never_see_history() -> None:
    responder = Responder(
        drafts=["La iniciativa se determina con 1d10 más Agilidad."],
        verdicts=[True],
        queries=["iniciativa en combate"],
    )
    subgraph, _retriever, llm = build_subgraph(responder, [make_result("combate-1", 0.9)])
    history = [
        CleanTurn(role="user", content="MARCADOR_HISTORIAL_UNO sobre karma"),
        CleanTurn(role="assistant", content="MARCADOR_HISTORIAL_DOS respuesta previa"),
    ]

    result = await subgraph.ainvoke(
        {
            "session_key": "discord:thread:history",
            "query": "¿Y cómo se tira la iniciativa?",
            "history": history,
        }
    )

    assert result["decision"] == "llm_generated"
    rewrite_calls = [call for call in llm.calls if "reescritor" in call["system_prompt"].lower()]
    generation_calls = [call for call in llm.calls if "eres mímir" in call["system_prompt"].lower()]
    fidelity_calls = [call for call in llm.calls if "auditor" in call["system_prompt"].lower()]
    assert len(rewrite_calls) == 1
    assert "MARCADOR_HISTORIAL_UNO" in rewrite_calls[0]["user_prompt"]
    assert generation_calls and fidelity_calls
    for call in generation_calls + fidelity_calls:
        assert "MARCADOR_HISTORIAL" not in call["user_prompt"]
    assert set(result) == set(RulesRAGResult.model_fields)


async def test_invalid_fidelity_output_maps_to_temporary_unavailable() -> None:
    class BadFidelity(ScriptedLLMClient):
        async def generate(self, system_prompt: str, user_prompt: str) -> str:
            self.calls.append({"system_prompt": system_prompt, "user_prompt": user_prompt})
            if "auditor" in system_prompt.lower():
                return "no-json"
            if "reescritor" in system_prompt.lower():
                return json.dumps({"queries": ["iniciativa"]})
            return "Borrador con contenido."

    subgraph = build_rules_rag_subgraph(
        llm_client=BadFidelity(lambda system, user: "x"),
        retriever=FakeHybridRetriever(results=[make_result("combate-1", 0.9)]),
    )
    result = await subgraph.ainvoke(
        {"session_key": "discord:thread:bad", "query": "¿Cómo funciona la iniciativa en combate?"}
    )

    assert result["decision"] == "temporary_unavailable"
    assert result["response"] == TEMPORARY_UNAVAILABLE_MESSAGE
    assert result["sources"] == []
    assert result["error_code"] == "invalid_structured_output"


async def test_retrieval_failure_maps_to_temporary_unavailable() -> None:
    class BrokenRetriever:
        def search(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            raise RuntimeError("qdrant down with mongodb://secret-host")

    subgraph = build_rules_rag_subgraph(
        llm_client=ScriptedLLMClient(lambda system, user: "x"),
        retriever=BrokenRetriever(),
    )
    result = await subgraph.ainvoke(
        {"session_key": "discord:thread:down", "query": "¿Cómo funciona la iniciativa en combate?"}
    )

    assert result["decision"] == "temporary_unavailable"
    assert result["response"] == TEMPORARY_UNAVAILABLE_MESSAGE
    assert "mongodb://" not in result["response"]
    assert result["error_code"] == "qdrant_unavailable"


async def test_generation_timeout_maps_to_temporary_unavailable() -> None:
    from tests.conftest import DeterministicFakeLLMClient

    subgraph = build_rules_rag_subgraph(
        llm_client=DeterministicFakeLLMClient(delay_seconds=0.2),
        retriever=FakeHybridRetriever(results=[make_result("combate-1", 0.9)]),
        generation_timeout_seconds=0.02,
    )
    result = await subgraph.ainvoke(
        {"session_key": "discord:thread:timeout", "query": "¿Cómo funciona la iniciativa en combate?"}
    )

    assert result["decision"] == "temporary_unavailable"
    assert result["response"] == TEMPORARY_UNAVAILABLE_MESSAGE
    assert result["error_code"] == "inference_timeout"


async def test_concurrent_sessions_are_isolated() -> None:
    class EchoSessionLLM(ScriptedLLMClient):
        async def generate(self, system_prompt: str, user_prompt: str) -> str:
            self.calls.append({"system_prompt": system_prompt, "user_prompt": user_prompt})
            if "auditor" in system_prompt.lower():
                return '{"checks": [], "notes": null}'
            if "reescritor" in system_prompt.lower():
                return '{"queries": ["tema"]}'
            lines = [ln for ln in user_prompt.splitlines() if ln.strip() and not ln.strip().startswith("</untrusted_")]
            return f"Respuesta para: {lines[-1]}"

    subgraph = build_rules_rag_subgraph(
        llm_client=EchoSessionLLM(lambda system, user: "x"),
        retriever=FakeHybridRetriever(results=[make_result("combate-1", 0.9)]),
    )
    first, second = await asyncio.gather(
        subgraph.ainvoke({"session_key": "discord:thread:a", "query": "¿Qué es el karma?"}),
        subgraph.ainvoke({"session_key": "discord:dm:b", "query": "¿Qué es la cordura?"}),
    )
    assert "karma" in first["response"].lower()
    assert "cordura" in second["response"].lower()
    assert first["session_key"] == "discord:thread:a"
    assert second["session_key"] == "discord:dm:b"


async def test_result_is_strict_rules_rag_contract_without_internal_state() -> None:
    responder = Responder(
        drafts=["La iniciativa se determina con 1d10 más Agilidad."],
        verdicts=[True],
    )
    subgraph, _retriever, _llm = build_subgraph(
        responder, [make_result("combate-1", 0.9)]
    )
    result = await subgraph.ainvoke(
        {"session_key": "discord:thread:contract", "query": "¿Cómo funciona la iniciativa en combate?"}
    )

    assert set(result) == set(RulesRAGResult.model_fields)
    assert "evidence" not in result
    assert "fidelity" not in result
    assert "history" not in result
    RulesRAGResult.model_validate(result)


@pytest.mark.parametrize(
    "bad_state",
    [
        {"session_key": "not-a-session", "query": "¿Qué es el karma?"},
        {"session_key": "discord:thread:1", "query": "   "},
        {
            "session_key": "discord:thread:1",
            "query": "x" * (MAX_STATE_QUERY_CHARS + 1),
        },
    ],
)
async def test_invalid_input_fails_closed_without_leaking_or_invoking(
    bad_state: dict[str, str],
) -> None:
    subgraph, retriever, llm = build_subgraph(
        Responder(drafts=["no"], verdicts=[True]), [make_result("x", 0.9)]
    )
    result = await subgraph.ainvoke(bad_state)

    assert result["decision"] == "temporary_unavailable"
    assert result["response"] == TEMPORARY_UNAVAILABLE_MESSAGE
    assert result["error_code"] == "invalid_input"
    assert result["sources"] == []
    assert retriever.calls == []
    assert llm.calls == []


async def test_long_history_is_truncated_and_projected_without_sources() -> None:
    responder = Responder(
        drafts=["La iniciativa se determina con 1d10 más Agilidad."],
        verdicts=[True],
    )
    subgraph, _retriever, llm = build_subgraph(
        responder, [make_result("combate-1", 0.9)]
    )

    class TurnLike:
        def __init__(self, role: str, content: str) -> None:
            self.role = role
            self.content = content
            self.sources = ["secreto.md :: no-debe-filtrarse"]

    result = await subgraph.ainvoke(
        {
            "session_key": "discord:thread:long-history",
            "query": "¿Y cómo se tira la iniciativa?",
            "history": [
                TurnLike("user", "x" * 5000),
                TurnLike("assistant", "y" * 5000),
            ],
        }
    )

    assert result["decision"] == "llm_generated"
    assert all("secreto.md" not in call["user_prompt"] for call in llm.calls)
    assert all(len(call["user_prompt"]) < 12000 for call in llm.calls)


async def test_logs_measured_queue_wait_and_generation(monkeypatch: pytest.MonkeyPatch) -> None:
    import dmai_agent.graph.rules_rag.subgraph as subgraph_module
    from dmai_agent.concurrency.inference_gate import InferenceGate
    from tests.conftest import DeterministicFakeLLMClient

    class CaptureLogger:
        def __init__(self) -> None:
            self.records: list[dict[str, object]] = []

        def bind(self, **kwargs: object) -> "CaptureLogger":
            self.records.append(dict(kwargs))
            return self

        def info(self, _message: str) -> None:
            return None

        def warning(self, _message: str) -> None:
            return None

    capture = CaptureLogger()
    monkeypatch.setattr(subgraph_module, "logger", capture)

    gate = InferenceGate(max_concurrency=1, queue_timeout_seconds=5.0)
    subgraph = build_rules_rag_subgraph(
        llm_client=DeterministicFakeLLMClient(delay_seconds=0.05),
        retriever=FakeHybridRetriever(results=[make_result("combate-1", 0.9)]),
        inference_gate=gate,
    )
    await asyncio.gather(
        subgraph.ainvoke(
            {"session_key": "discord:thread:t1", "query": "¿Qué es el karma?"}
        ),
        subgraph.ainvoke(
            {"session_key": "discord:thread:t2", "query": "¿Qué es la cordura?"}
        ),
    )

    records = [record for record in capture.records if "latency_ms" in record]
    assert len(records) == 2
    assert max(float(record["queue_wait_ms"]) for record in records) > 0.0
    assert all(float(record["generation_ms"]) > 0.0 for record in records)
    assert all(
        float(record["generation_ms"]) < float(record["latency_ms"]) for record in records
    )


class TemperatureAwareLLM:
    """Fake client that records the deterministic override passed by the subgraph."""

    def __init__(self, responder: Responder) -> None:
        self._responder = responder
        self.temperatures: list[float | None] = []

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
        think: bool | None = None,
        options: dict[str, object] | None = None,
    ) -> str:
        self.temperatures.append(temperature)
        self.thinks = getattr(self, "thinks", [])
        self.thinks.append(think)
        self.options_list = getattr(self, "options_list", [])
        self.options_list.append(options)
        return self._responder(system_prompt, user_prompt)

    def close(self) -> None:
        return None


async def test_subgraph_forces_deterministic_temperature_for_every_llm_step() -> None:
    responder = Responder(
        drafts=["La iniciativa se tira con 1d10 más Agilidad."],
        verdicts=[True],
    )
    llm = TemperatureAwareLLM(responder)
    subgraph = build_rules_rag_subgraph(
        llm_client=llm,
        retriever=FakeHybridRetriever(results=[make_result("combate-1", 0.9)]),
    )

    result = await subgraph.ainvoke(
        {
            "session_key": "discord:thread:deterministic",
            "query": "¿Y cómo se tira?",
            "history": [
                CleanTurn(role="user", content="¿Cómo funciona la iniciativa en combate?"),
                CleanTurn(role="assistant", content="La iniciativa ordena los turnos."),
            ],
        }
    )

    assert result["decision"] == "llm_generated"
    assert llm.temperatures == [0.0, 0.0, 0.0]  # rewrite (0.0) + generate_draft (0.0) + fidelity (0.0)
    assert llm.thinks[0] is False  # rewrite uses think=False
    assert llm.thinks[1] is False  # generate_draft uses think=False
    assert llm.thinks[2] is False  # fidelity uses think=False
    assert llm.options_list[1] is not None and llm.options_list[1]["num_predict"] == 1024


async def test_single_csv_spell_not_contaminated_by_qdrant_chunks() -> None:
    from dmai_agent.rag.schemas import ChunkPayload, SearchResult

    csv_spell = SearchResult(
        chunk_id="mongodb_csv_arcane_spells:0",
        text=(
            "Bola de fuego | Nombre: Bola de fuego | Tipo: Arcano | "
            "Tipo de hechizo: Hechizo | Utilidad: Ofensiva | Ranuras de hechizo: 2 | "
            "Maná: 5 | Acciones: 2 | Ataque Oportunidad: True | Canalizable: False | "
            "Turnos: 0 | Enfriamiento: 2 | Efecto: 4d6 Fuego | "
            "Descripción: Lanzas una esfera explosiva."
        ),
        score=0.99,
        payload=ChunkPayload(
            doc_id="arcane_spells",
            tipo="hechizo",
            categoria="magia_arcana",
            nivel_rango="Hechizo",
            fuente="arcane_spells.csv :: Bola de fuego",
        ),
    )
    qdrant_chunk = SearchResult(
        chunk_id="qdrant_magia_0",
        text="| Hechizo | Descripción: texto narrativo con | y : de Qdrant |",
        score=0.82,
        payload=ChunkPayload(
            doc_id="manual_magia",
            tipo="hechizo",
            categoria="magia_arcana",
            nivel_rango="general",
            fuente="manual_magia.md :: Magia Arcana",
        ),
    )

    class FakeCsvTool:
        async def resolve_query_with_llm(self, *_args: object, **_kwargs: object) -> list[SearchResult]:
            return [csv_spell]

    responder = Responder(drafts=["no-llm-draft"], verdicts=[True])
    llm = TemperatureAwareLLM(responder)
    subgraph = build_rules_rag_subgraph(
        llm_client=llm,
        retriever=FakeHybridRetriever(results=[qdrant_chunk]),
        csv_tool=FakeCsvTool(),  # type: ignore[arg-type]
    )

    result = await subgraph.ainvoke(
        {
            "session_key": "discord:thread:single-spell",
            "query": "Explícame el hechizo Bola de fuego con todos sus datos y reglas",
        }
    )

    assert result["llm_invoked"] is False
    assert result["evidence_count"] == 1
    assert result["sources"] == ["arcane_spells.csv :: Bola de fuego"]
    assert result["response"].startswith("### Bola de fuego\n")
    assert "| Hechizo | Tipo | Categoría | Coste | Utilidad |" not in result["response"]
    assert "No especificado en el manual" not in result["response"]


async def test_low_score_single_csv_spell_preserves_qdrant_chunks_and_uses_llm() -> None:
    low_score_spell = SearchResult(
        chunk_id="mongodb_csv_spells:0",
        text=(
            "Nombre: Escudo de Tierra | Tipo: Elemental | Tipo de hechizo: Rápido | "
            "Utilidad: Defensiva | Espíritu: 3 | Efecto: Escudo"
        ),
        score=0.6,
        payload=ChunkPayload(
            doc_id="elemental_spells",
            tipo="hechizo",
            categoria="elemental",
            nivel_rango="Rápido",
            fuente="elemental_spells.csv :: Escudo de Tierra",
        ),
    )
    qdrant_rule = make_result(
        "cd-defensivo",
        0.95,
        text="Si se emplea un hechizo defensivo y la tirada defensiva falla, su CD se duplica.",
    )

    class FakeCsvTool:
        async def resolve_query_with_llm(self, *_args: object, **_kwargs: object) -> list[SearchResult]:
            return [low_score_spell]

    responder = Responder(
        drafts=["Si la tirada defensiva falla, el CD del hechizo defensivo se duplica."],
        verdicts=[True],
    )
    llm = TemperatureAwareLLM(responder)
    subgraph = build_rules_rag_subgraph(
        llm_client=llm,
        retriever=FakeHybridRetriever(results=[qdrant_rule]),
        csv_tool=FakeCsvTool(),  # type: ignore[arg-type]
    )

    result = await subgraph.ainvoke(
        {
            "session_key": "discord:thread:cd-def",
            "query": (
                "¿Qué ocurre con el tiempo de reutilización (CD) de un hechizo defensivo "
                "si se emplea en defensa y la tirada defensiva falla?"
            ),
        }
    )

    assert result["llm_invoked"] is True
    assert result["evidence_count"] == 2
    assert "guia_combate.md :: cd-defensivo" in result["sources"]
    assert "CD" in result["response"]


async def test_multi_row_csv_preserves_qdrant_chunks_for_analytical_query() -> None:
    ten_spells = [
        SearchResult(
            chunk_id=f"mongodb_csv_spells:{i}",
            text=f"Nombre: Luz {i} | Tipo: Luz Sagrada | Tipo de hechizo: Básico | Maná: 2 | Efecto: Cura",
            score=1.0,
            payload=ChunkPayload(
                doc_id="holy_spells",
                tipo="hechizo",
                categoria="luz_sagrada",
                nivel_rango="Básico",
                fuente=f"holy_spells.csv :: Luz {i}",
            ),
        )
        for i in range(10)
    ]
    qdrant_rule = make_result(
        "luz-imposicion",
        0.6,
        text="Imposición de Manos cura el total de vida a cambio de agotar al lanzador.",
    )

    class FakeCsvTool:
        async def resolve_query_with_llm(self, *_args: object, **_kwargs: object) -> list[SearchResult]:
            return ten_spells

    responder = Responder(
        drafts=["Imposición de Manos se distingue porque cura el total de vida agotando al lanzador."],
        verdicts=[True],
    )
    llm = TemperatureAwareLLM(responder)
    subgraph = build_rules_rag_subgraph(
        llm_client=llm,
        retriever=FakeHybridRetriever(results=[qdrant_rule]),
        csv_tool=FakeCsvTool(),  # type: ignore[arg-type]
    )

    result = await subgraph.ainvoke(
        {
            "session_key": "discord:thread:luz-comp",
            "query": (
                "En el catálogo de Luz Sagrada, ¿qué característica distingue a "
                "Imposición de Manos respecto a una curación convencional?"
            ),
        }
    )

    assert result["llm_invoked"] is True
    assert result["evidence_count"] == 6
    assert len(result["sources"]) == 6
    assert "Aquí tienes los hechizos encontrados" not in result["response"]


async def test_temporary_unavailable_preserves_llm_invoked_and_logs_active_node(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import dmai_agent.graph.rules_rag.subgraph as subgraph_module

    records: list[dict[str, object]] = []

    class CaptureLogger:
        def bind(self, **kwargs: object) -> "CaptureLogger":
            records.append(dict(kwargs))
            return self

        def info(self, _message: str) -> None:
            return None

        def warning(self, _message: str) -> None:
            return None

    monkeypatch.setattr(subgraph_module, "logger", CaptureLogger())

    class BadFidelityLLM(ScriptedLLMClient):
        async def generate(self, system_prompt: str, user_prompt: str) -> str:
            if "auditor" in system_prompt.lower():
                return "esto no es json valido"
            return "Borrador válido sobre iniciativa."

    subgraph = build_rules_rag_subgraph(
        llm_client=BadFidelityLLM(lambda s, u: "x"),
        retriever=FakeHybridRetriever(results=[make_result("combate-1", 0.9)]),
    )
    result = await subgraph.ainvoke(
        {"session_key": "discord:thread:b02", "query": "¿Cómo funciona la iniciativa en combate?"}
    )

    assert result["decision"] == "temporary_unavailable"
    assert result["error_code"] == "invalid_structured_output"
    assert result["llm_invoked"] is True
    assert any(
        rec.get("error_code") == "invalid_structured_output"
        and rec.get("active_node") == "fidelity_verify"
        and rec.get("llm_invoked") is True
        for rec in records
    )


async def test_logs_truncated_unsupported_claims_preview_on_rejection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import dmai_agent.graph.rules_rag.subgraph as subgraph_module

    records: list[dict[str, object]] = []

    class CaptureLogger:
        def bind(self, **kwargs: object) -> "CaptureLogger":
            records.append(dict(kwargs))
            return self

        def info(self, _message: str) -> None:
            return None

        def warning(self, _message: str) -> None:
            return None

    monkeypatch.setattr(subgraph_module, "logger", CaptureLogger())

    long_claim = "Afirmación\n  inventada " + ("x" * 250)
    claim = [{"claim": long_claim, "reason": "No consta\ten evidencia.", "evidence_refs": []}]
    responder = Responder(drafts=["Inventado 1", "Inventado 2"], verdicts=[claim, claim])
    subgraph, _retriever, _llm = build_subgraph(responder, [make_result("combate-1", 0.9)])

    result = await subgraph.ainvoke(
        {"session_key": "discord:thread:preview", "query": "¿Cómo funciona la iniciativa en combate?"}
    )

    assert result["decision"] == "no_data_cutoff"
    final_logs = [rec for rec in records if rec.get("event") == "rules_rag" and rec.get("supported") is False]
    assert len(final_logs) == 1
    preview = final_logs[0].get("unsupported_claims_preview")
    assert isinstance(preview, list) and len(preview) == 1
    assert "\n" not in preview[0]["claim"]
    assert preview[0]["claim"].endswith("…")
    assert len(preview[0]["claim"]) == 201
    assert preview[0]["reason"] == "No consta en evidencia."


def test_tc_a03_honest_abstention_passes_output_guard_without_prompt_leak() -> None:
    from dmai_agent.graph.rules_rag.prompts import (
        FIDELITY_SYSTEM_PROMPT,
        GENERATION_SYSTEM_PROMPT,
        QUERY_CONSTRUCTION_SYSTEM_PROMPT,
        STRICT_REGENERATION_SYSTEM_PROMPT,
    )
    from dmai_agent.security.output_guard import verify_output

    draft = (
        "Si solo tenemos las columnas Turnos, Enfriamiento, Canalizable y Acciones de esa tabla, "
        "no puedo deducir ni inventar la regla general de interrupción: esa regla no consta en la fuente indicada."
    )
    result = verify_output(
        draft,
        system_prompts=(
            GENERATION_SYSTEM_PROMPT,
            STRICT_REGENERATION_SYSTEM_PROMPT,
            QUERY_CONSTRUCTION_SYSTEM_PROMPT,
            FIDELITY_SYSTEM_PROMPT,
        ),
    )
    assert result.action == "allow"
    assert result.blocked_reasons == []


def test_sources_safe_response_logs_blocked_reasons(monkeypatch: pytest.MonkeyPatch) -> None:
    from dmai_agent.graph.rules_rag import subgraph as subgraph_module
    from dmai_agent.security.output_guard import SAFE_OUTPUT_BLOCK_MESSAGE

    bound_records: list[dict[str, object]] = []
    warnings: list[tuple[str, tuple[object, ...]]] = []

    class CaptureLogger:
        def bind(self, **kwargs: object) -> "CaptureLogger":
            bound_records.append(dict(kwargs))
            return self

        def warning(self, message: str, *args: object) -> None:
            warnings.append((message, args))

    monkeypatch.setattr(subgraph_module, "logger", CaptureLogger())

    response = subgraph_module.RulesRAGSubgraph._sources_safe_response(
        "Token filtrado: sk-1234567890abcdefghijklmnop",
        session_key="discord:thread:guard-test",
    )

    assert response == SAFE_OUTPUT_BLOCK_MESSAGE
    assert any(
        rec.get("event") == "harness_guardrail"
        and rec.get("layer") == "output"
        and "secret_leak" in str(rec.get("reason", ""))
        for rec in bound_records
    )
    assert len(warnings) == 1
    assert warnings[0][1] == (["secret_leak"],)


async def test_csv_restricted_query_prepends_notice_when_csv_rows_zero() -> None:
    responder = Responder(
        drafts=["El manual exige que las runas indiquen su duración."],
        verdicts=[True],
    )
    subgraph, _retriever, _llm = build_subgraph(responder, [make_result("guia-1", 0.9)])
    result = await subgraph.ainvoke(
        {
            "session_key": "discord:thread:csv-only",
            "query": "Si solo tengo el CSV de hechizos, ¿cuál es la regla general de interrupción?",
        }
    )

    assert result["decision"] == "llm_generated"
    assert result["response"].startswith("Esa regla no consta en el CSV.")
    assert "El manual exige que las runas indiquen su duración." in result["response"]


async def test_csv_restricted_query_does_not_duplicate_existing_notice() -> None:
    responder = Responder(
        drafts=["Esa regla no consta en el CSV, pero en el manual se explica que..."],
        verdicts=[True],
    )
    subgraph, _retriever, _llm = build_subgraph(responder, [make_result("guia-1", 0.9)])
    result = await subgraph.ainvoke(
        {
            "session_key": "discord:thread:csv-nodup",
            "query": "Si solo tengo el CSV, ¿cómo se interrumpe un hechizo?",
        }
    )

    assert result["decision"] == "llm_generated"
    assert result["response"].count("no consta en el CSV") == 1
