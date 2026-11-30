"""Unit tests for the deterministic Tool-First LangGraph workflow (US1 & US2)."""

from __future__ import annotations

import pytest

from dmai_agent.graph.prefilter import HELP_TEMPLATE, NO_DATA_MESSAGE, OUT_OF_DOMAIN_MESSAGE
from dmai_agent.graph.workflow import AgentWorkflow
from dmai_agent.rag.schemas import ChunkPayload, SearchResult
from tests.conftest import DeterministicFakeLLMClient, FakeHybridRetriever


@pytest.mark.asyncio
async def test_mandatory_qdrant_retrieval_before_llm_and_no_visible_sources(
    sample_search_results: list[SearchResult],
) -> None:
    """US1: Valid rules query MUST query Qdrant before invoking LLM and respond grounded without exposing sources."""
    call_order: list[str] = []

    class OrderTrackingRetriever(FakeHybridRetriever):
        def search(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            call_order.append("qdrant_search")
            return super().search(*args, **kwargs)

    class OrderTrackingLLM(DeterministicFakeLLMClient):
        async def generate(self, system_prompt: str, user_prompt: str) -> str:
            call_order.append("llm_generate")
            return await super().generate(system_prompt, user_prompt)

    retriever = OrderTrackingRetriever(results=sample_search_results[:1])
    llm = OrderTrackingLLM(
        canned_response="La iniciativa se calcula lanzando 1d10 y sumando el modificador de Agilidad."
    )
    workflow = AgentWorkflow(retriever=retriever, llm_client=llm, score_threshold=0.015)

    state = await workflow.ainvoke(
        session_key="discord:thread:101",
        query="¿Cómo funciona la iniciativa en combate?",
    )

    assert call_order == ["qdrant_search", "llm_generate"]
    assert state["intent"] == "rules_query"
    assert state["decision"] == "llm_generated"
    assert state["llm_invoked"] is True
    assert state["max_score"] == pytest.approx(0.032)
    assert state["sources"] == ["gu_a_oficial_de_combate_v1_0.md :: 1. Iniciativa y Orden de Turnos"]
    assert state["response"] == "La iniciativa se calcula lanzando 1d10 y sumando el modificador de Agilidad."
    assert "Fuentes del manual:" not in state["response"]
    assert "- gu_a_oficial_de_combate_v1_0.md" not in state["response"]
    assert "[CONTEXTO DEL MANUAL]" in llm.calls[0]["user_prompt"]


@pytest.mark.asyncio
async def test_ambiguous_query_anti_contamination_prompt_and_deterministic_sources(
    sample_search_results: list[SearchResult],
) -> None:
    """US1-AS3: Ambiguous rule query matching external RPG terms injects strict anti-contamination prompt and deduplicates sources."""
    chunk_1 = SearchResult(
        chunk_id="chunk-bola-fuego-1",
        text="Bola de Fuego (Rango 2): Inflige 2d6 de daño de fuego en un área de 3 metros. Coste: 15 de maná.",
        score=0.041,
        payload=ChunkPayload(
            doc_id="grimorio_de_hechizos_v1_0",
            tipo="hechizo",
            categoria="elemental",
            nivel_rango="2",
            fuente="grimorio_de_hechizos_v1_0.md :: Hechizos de Fuego",
        ),
    )
    chunk_2_dup_source = SearchResult(
        chunk_id="chunk-bola-fuego-2",
        text="Los hechizos de fuego no requieren componentes materiales ni espacios de conjuro.",
        score=0.025,
        payload=ChunkPayload(
            doc_id="grimorio_de_hechizos_v1_0",
            tipo="hechizo",
            categoria="elemental",
            nivel_rango="2",
            fuente="grimorio_de_hechizos_v1_0.md :: Hechizos de Fuego",
        ),
    )
    retriever = FakeHybridRetriever(results=[chunk_1, chunk_2_dup_source])
    llm = DeterministicFakeLLMClient(
        canned_response=(
            "Según el manual, Bola de Fuego es de Rango 2, cuesta 15 de maná e inflige 2d6 de daño de fuego "
            "sin usar componentes materiales."
        )
    )
    workflow = AgentWorkflow(retriever=retriever, llm_client=llm, score_threshold=0.015)

    state = await workflow.ainvoke(
        session_key="discord:thread:105",
        query="¿Cómo funciona el hechizo Bola de Fuego y cuánto daño hace?",
    )

    assert state["llm_invoked"] is True
    assert state["decision"] == "llm_generated"
    assert state["sources"] == ["grimorio_de_hechizos_v1_0.md :: Hechizos de Fuego"]
    system_prompt_sent = llm.calls[0]["system_prompt"]
    assert "D&D" in system_prompt_sent
    assert "Pathfinder" in system_prompt_sent
    assert "World of Warcraft" in system_prompt_sent
    assert "EXCLUSIVAMENTE" in system_prompt_sent
    assert "mentor" in system_prompt_sent.lower()
    assert state["response"].endswith("sin usar componentes materiales.")
    assert "Fuentes del manual:" not in state["response"]
    assert "cita_antigua_reemplazada" not in state["response"]


@pytest.mark.asyncio
async def test_no_data_cutoff_when_all_results_below_threshold() -> None:
    """US2: When Qdrant returns no chunks >= score_threshold, cut deterministically without invoking LLM."""
    low_score_chunk = SearchResult(
        chunk_id="chunk-low-1",
        text="Fragmento irrelevante de prueba.",
        score=0.004,
        payload=ChunkPayload(
            doc_id="gu_a_oficial_de_combate_v1_0",
            tipo="regla",
            categoria="combate",
            nivel_rango="general",
            fuente="gu_a_oficial_de_combate_v1_0.md :: Anexo",
        ),
    )
    retriever = FakeHybridRetriever(results=[low_score_chunk])
    llm = DeterministicFakeLLMClient()
    workflow = AgentWorkflow(retriever=retriever, llm_client=llm, score_threshold=0.015)

    state = await workflow.ainvoke(
        session_key="discord:thread:102",
        query="¿Cómo funcionan los viajes espaciales en naves?",
    )

    assert len(retriever.calls) == 1
    assert len(llm.calls) == 0
    assert state["llm_invoked"] is False
    assert state["decision"] == "no_data_cutoff"
    assert state["response"] == NO_DATA_MESSAGE
    assert state["max_score"] == pytest.approx(0.004)
    assert state["sources"] == []


@pytest.mark.asyncio
async def test_partial_threshold_filtering_only_passes_valid_docs_to_llm(
    sample_search_results: list[SearchResult],
) -> None:
    """US2: Only chunks with score >= score_threshold are passed into the LLM prompt and sources."""
    high_chunk = sample_search_results[0]  # score=0.032
    low_chunk = SearchResult(
        chunk_id="chunk-low-2",
        text="Texto que NO debe inyectarse al LLM por tener score bajo.",
        score=0.005,
        payload=ChunkPayload(
            doc_id="doc_descartado",
            tipo="regla",
            categoria="general",
            nivel_rango="general",
            fuente="doc_descartado.md :: Seccion Descartada",
        ),
    )
    retriever = FakeHybridRetriever(results=[high_chunk, low_chunk])
    llm = DeterministicFakeLLMClient()
    workflow = AgentWorkflow(retriever=retriever, llm_client=llm, score_threshold=0.015)

    state = await workflow.ainvoke(
        session_key="discord:thread:103",
        query="¿Cómo se tira iniciativa?",
    )

    assert state["llm_invoked"] is True
    assert len(state["retrieved_docs"]) == 2
    assert len(state["valid_docs"]) == 1
    assert state["sources"] == [high_chunk.payload.fuente]
    assert "Texto que NO debe inyectarse" not in llm.calls[0]["user_prompt"]
    assert "doc_descartado.md" not in state["response"]


@pytest.mark.asyncio
async def test_out_of_domain_and_help_cutoffs_skip_qdrant_and_llm() -> None:
    """US2: Out-of-domain queries and greetings return fixed templates without calling Qdrant or LLM."""
    retriever = FakeHybridRetriever(results=[])
    llm = DeterministicFakeLLMClient()
    workflow = AgentWorkflow(retriever=retriever, llm_client=llm, score_threshold=0.015)

    ood_state = await workflow.ainvoke(
        session_key="discord:dm:200",
        query="¿Cómo funciona el mago en D&D 5e?",
    )
    assert ood_state["intent"] == "out_of_domain"
    assert ood_state["decision"] == "out_of_domain_cutoff"
    assert ood_state["llm_invoked"] is False
    assert ood_state["response"] == OUT_OF_DOMAIN_MESSAGE
    assert len(retriever.calls) == 0
    assert len(llm.calls) == 0

    help_state = await workflow.ainvoke(
        session_key="discord:dm:200",
        query="Hola, ¿qué puedes hacer?",
    )
    assert help_state["intent"] == "greeting_help"
    assert help_state["decision"] == "help_template"
    assert help_state["llm_invoked"] is False
    assert help_state["response"] == HELP_TEMPLATE
    assert len(retriever.calls) == 0
    assert len(llm.calls) == 0

@pytest.mark.asyncio
async def test_slow_llm_returns_degraded_fallback_within_budget(
    sample_search_results: list[SearchResult],
) -> None:
    """agent-query-timeout-cpu: a slow LLM yields a deterministic fallback with readable titles, literal text notice, and no visible sources."""
    enriched_chunk = SearchResult(
        chunk_id="chunk-karma-1",
        text=(
            "[Fuente: sistema_de_karma.md :: 1. Qué es el Karma | Tipo: regla | "
            "Categoría: reglas_sistema (reglas sistema) | Nivel/Rango: general]\n"
            "[Sistema de Karma > 1. Qué es el Karma]\n\n"
            "El Karma mide la resonancia espiritual de las decisiones del personaje."
        ),
        score=0.040,
        payload=ChunkPayload(
            doc_id="sistema_de_karma",
            tipo="regla",
            categoria="reglas_sistema",
            nivel_rango="general",
            fuente="sistema_de_karma.md :: 1. Qué es el Karma",
        ),
    )
    llm = DeterministicFakeLLMClient(delay_seconds=2.0)
    workflow = AgentWorkflow(
        retriever=FakeHybridRetriever(results=[enriched_chunk, sample_search_results[0]]),
        llm_client=llm,
        score_threshold=0.015,
        generation_timeout_seconds=0.05,
    )
    state = await workflow.ainvoke(session_key="discord:thread:202", query="¿Cómo funciona la iniciativa en combate?")
    assert state["decision"] == "llm_timeout_fallback"
    assert "tiempo de generación" in state["response"]
    assert "texto literal del manual" in state["response"]
    assert "### Sistema de Karma — 1. Qué es el Karma" in state["response"]
    assert "### 1. Iniciativa y Orden de Turnos" in state["response"]
    assert "[Fuente:" not in state["response"]
    assert "El Karma mide la resonancia espiritual" in state["response"]
    assert "Fuentes del manual:" not in state["response"]
    assert state["sources"]


@pytest.mark.asyncio
async def test_prompt_context_truncated_to_char_budget(
    sample_search_results: list[SearchResult],
) -> None:
    """agent-query-timeout-cpu: retrieved context beyond context_max_chars is truncated."""
    big = sample_search_results[0].model_copy(update={"text": "x" * 5000})
    llm = DeterministicFakeLLMClient()
    workflow = AgentWorkflow(
        retriever=FakeHybridRetriever(results=[big]),
        llm_client=llm,
        score_threshold=0.015,
        context_max_chars=300,
    )
    await workflow.ainvoke(session_key="discord:thread:203", query="¿Cómo funciona la iniciativa en combate?")
    assert "x" * 301 not in llm.calls[0]["user_prompt"]
    assert "x" * 300 in llm.calls[0]["user_prompt"]
