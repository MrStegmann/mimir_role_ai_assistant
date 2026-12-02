"""Unit tests for the deterministic Tool-First LangGraph workflow and dual-mode prepare_context (US1 & US2)."""

from __future__ import annotations

import pytest

from dmai_agent.graph.prefilter import NO_DATA_MESSAGE, OUT_OF_DOMAIN_MESSAGE
from dmai_agent.graph.prompts import build_mixed_greeting_out_of_domain_response
from dmai_agent.graph.workflow import AgentWorkflow
from dmai_agent.rag.schemas import ChunkPayload, SearchResult
from tests.conftest import DeterministicFakeLLMClient, FakeHybridRetriever


@pytest.mark.asyncio
async def test_mandatory_qdrant_retrieval_before_llm_and_citations_enforced(
    sample_search_results: list[SearchResult],
) -> None:
    """US1: Valid rules query MUST query Qdrant before invoking Ollama and append payload.fuente citations."""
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
    assert "Fuentes del manual:" in state["response"]
    assert "- gu_a_oficial_de_combate_v1_0.md :: 1. Iniciativa y Orden de Turnos" in state["response"]
    assert "[CONTEXTO DEL MANUAL]" in llm.calls[0]["user_prompt"]


@pytest.mark.asyncio
async def test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources() -> None:
    """US1: Ambiguous rule query injects strict anti-contamination & zero-gap-filling prompt and deduplicates sources."""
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
            "Según el manual, Bola de Fuego cuesta 15 de maná e inflige 2d6 de daño de fuego; "
            "no dispongo de información sobre su tiempo de recarga en el manual."
        )
    )
    workflow = AgentWorkflow(retriever=retriever, llm_client=llm, score_threshold=0.015)

    state = await workflow.ainvoke(
        session_key="discord:thread:105",
        query="¿Cómo funciona el hechizo Bola de Fuego y cuál es su tiempo de recarga?",
    )

    assert state["llm_invoked"] is True
    assert state["decision"] == "llm_generated"
    assert state["sources"] == ["grimorio_de_hechizos_v1_0.md :: Hechizos de Fuego"]
    system_prompt_sent = llm.calls[0]["system_prompt"]
    assert "D&D" in system_prompt_sent
    assert "Pathfinder" in system_prompt_sent
    assert "World of Warcraft" in system_prompt_sent
    assert "EXCLUSIVAMENTE" in system_prompt_sent
    assert "NUNCA rellenes vacíos" in system_prompt_sent
    assert "Fuentes del manual:" in state["response"]
    assert state["response"].count("- grimorio_de_hechizos_v1_0.md :: Hechizos de Fuego") == 1


@pytest.mark.asyncio
async def test_no_data_cutoff_when_all_results_below_threshold() -> None:
    """US1: When Qdrant returns no chunks >= score_threshold, cut deterministically without invoking Ollama."""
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
    """US1: Only chunks with score >= score_threshold are passed into the LLM prompt and sources."""
    high_chunk = sample_search_results[0]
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
async def test_pure_greeting_uses_ollama_naturally_without_qdrant_and_mixed_greeting_cuts_off() -> None:
    """US2: Pure greetings invoke Ollama naturally (no Qdrant); out-of-domain and mixed greeting+OOD cut off without Ollama."""
    retriever = FakeHybridRetriever(results=[])
    llm = DeterministicFakeLLMClient(
        canned_response="¡Hola! Qué alegría verte por aquí. ¿En qué regla del manual o personaje te ayudo hoy?"
    )
    workflow = AgentWorkflow(retriever=retriever, llm_client=llm, score_threshold=0.015)

    greeting_state = await workflow.ainvoke(
        session_key="discord:dm:200",
        query="Buenos días, ¿cómo estás?",
    )
    assert greeting_state["intent"] == "greeting"
    assert greeting_state["decision"] == "greeting_llm"
    assert greeting_state["llm_invoked"] is True
    assert len(retriever.calls) == 0
    assert len(llm.calls) == 1
    assert "Qué alegría verte" in greeting_state["response"]

    ood_state = await workflow.ainvoke(
        session_key="discord:dm:200",
        query="¿Cómo funciona el mago en D&D 5e?",
    )
    assert ood_state["intent"] == "out_of_domain"
    assert ood_state["decision"] == "out_of_domain_cutoff"
    assert ood_state["llm_invoked"] is False
    assert ood_state["response"] == OUT_OF_DOMAIN_MESSAGE
    assert len(retriever.calls) == 0
    assert len(llm.calls) == 1  # unchanged

    mixed_state = await workflow.ainvoke(
        session_key="discord:dm:200",
        query="Hola, ¿me das una receta de paella?",
    )
    assert mixed_state["intent"] == "out_of_domain"
    assert mixed_state["decision"] == "out_of_domain_cutoff"
    assert mixed_state["llm_invoked"] is False
    assert mixed_state["response"] == build_mixed_greeting_out_of_domain_response()
    assert mixed_state["response"].startswith("¡Hola!")
    assert OUT_OF_DOMAIN_MESSAGE in mixed_state["response"]
    assert len(retriever.calls) == 0
    assert len(llm.calls) == 1  # unchanged


@pytest.mark.asyncio
async def test_prepare_context_dual_mode_for_direct_ollama_consumers(
    sample_search_results: list[SearchResult],
) -> None:
    """US1 / FR-001: prepare_context returns ready_for_ollama prompts or deterministic cutoffs without calling Ollama."""
    retriever = FakeHybridRetriever(results=sample_search_results[:1])
    llm = DeterministicFakeLLMClient()
    workflow = AgentWorkflow(retriever=retriever, llm_client=llm, score_threshold=0.015)

    # 1. Valid rules query
    ctx_ok = await workflow.prepare_context("discord:thread:300", "¿Cómo funciona la iniciativa?")
    assert ctx_ok["allow_llm"] is True
    assert ctx_ok["decision"] == "ready_for_ollama"
    assert ctx_ok["cutoff_message"] is None
    assert ctx_ok["system_prompt"] is not None
    assert "[CONTEXTO DEL MANUAL]" in (ctx_ok["user_prompt"] or "")
    assert ctx_ok["sources"] == [sample_search_results[0].payload.fuente]
    assert len(llm.calls) == 0

    # 2. Pure greeting
    ctx_greet = await workflow.prepare_context("discord:thread:300", "¡Hola!")
    assert ctx_greet["allow_llm"] is True
    assert ctx_greet["intent"] == "greeting"
    assert ctx_greet["decision"] == "ready_for_ollama"
    assert ctx_greet["sources"] == []

    # 3. Out of domain
    ctx_ood = await workflow.prepare_context("discord:thread:300", "Dame una receta de paella")
    assert ctx_ood["allow_llm"] is False
    assert ctx_ood["decision"] == "out_of_domain_cutoff"
    assert ctx_ood["cutoff_message"] == OUT_OF_DOMAIN_MESSAGE

    # 4. No data cutoff
    retriever.results = []
    ctx_none = await workflow.prepare_context("discord:thread:300", "¿Cuánto cuesta el hechizo Megalaser Cuántico?")
    assert ctx_none["allow_llm"] is False
    assert ctx_none["decision"] == "no_data_cutoff"
    assert ctx_none["cutoff_message"] == NO_DATA_MESSAGE
    assert len(llm.calls) == 0


@pytest.mark.asyncio
async def test_slow_llm_returns_degraded_fallback_within_budget(
    sample_search_results: list[SearchResult],
) -> None:
    """Timeout fallback yields readable titles, literal text notice, and deterministic manual citations."""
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
    assert "Fuentes del manual:" in state["response"]
    assert state["sources"]


@pytest.mark.asyncio
async def test_prompt_context_truncated_to_char_budget(
    sample_search_results: list[SearchResult],
) -> None:
    """Retrieved context beyond context_max_chars is truncated."""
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
