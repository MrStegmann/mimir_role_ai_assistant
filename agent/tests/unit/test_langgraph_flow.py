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


@pytest.mark.asyncio
async def test_query_rewriter_receives_only_last_4_clean_messages_excluding_qdrant_chunks() -> None:
    """AC-1.1: Query rewriter receives at most the last 2-4 clean messages and zero Qdrant chunks or sources."""
    from dmai_agent.graph.prompts import QUERY_REWRITER_SYSTEM_PROMPT
    from dmai_agent.persistence.schemas import ConversationTurn
    from tests.unit.test_mongo_store import FakeMotorClient, MongoPersistenceService

    persistence = MongoPersistenceService(client=FakeMotorClient())
    session_key = "discord:dm:user10:chan20"

    # Seed 3 prior turns (6 messages) with embedded Qdrant chunks / sources markers in assistant responses
    await persistence.save_turn(
        session_key=session_key,
        user_query="Turno antiguo 1 sobre Espadas",
        assistant_response="Las espadas infligen 1d8.\n\nFuentes del manual:\n- armas.md :: Espadas",
        sources=["armas.md :: Espadas"],
        character_sheet=None,
    )
    await persistence.save_turn(
        session_key=session_key,
        user_query="Turno 2 sobre Armaduras",
        assistant_response=(
            "La armadura ligera reduce 2 puntos de daño.\n\n"
            "[CONTEXTO DEL MANUAL]\n--- Fragmento 1 (Fuente: armaduras.md) ---\nChunk crudo secreto"
        ),
        sources=["armaduras.md :: Ligeras"],
        character_sheet=None,
    )
    await persistence.save_turn(
        session_key=session_key,
        user_query="¿Qué es el Karma?",
        assistant_response="El Karma mide la resonancia espiritual.\n\nFuentes del manual:\n- karma.md :: 1. Karma",
        sources=["karma.md :: 1. Karma"],
        character_sheet=None,
    )

    karma_recovery_chunk = SearchResult(
        chunk_id="chunk-karma-rec",
        text="El Karma se recupera descansando en un santuario o realizando actos virtuosos.",
        score=0.051,
        payload=ChunkPayload(
            doc_id="sistema_de_karma",
            tipo="regla",
            categoria="reglas_sistema",
            nivel_rango="general",
            fuente="sistema_de_karma.md :: 2. Recuperación de Karma",
        ),
    )

    class RewriterAwareLLM(DeterministicFakeLLMClient):
        async def generate(self, system_prompt: str, user_prompt: str) -> str:
            self.calls.append({"system_prompt": system_prompt, "user_prompt": user_prompt})
            if system_prompt == QUERY_REWRITER_SYSTEM_PROMPT:
                return "¿Cómo se recupera el Karma?"
            return "El Karma se recupera descansando en un santuario."

    retriever = FakeHybridRetriever(results=[karma_recovery_chunk])
    llm = RewriterAwareLLM()
    workflow = AgentWorkflow(
        retriever=retriever,
        llm_client=llm,
        persistence=persistence,
        score_threshold=0.015,
    )

    state = await workflow.ainvoke(session_key=session_key, query="¿y cómo se recupera?")

    assert len(llm.calls) == 2
    rewriter_call = llm.calls[0]
    generation_call = llm.calls[1]

    # AC-1.1: Only last 4 clean messages (Turns 2 & 3), no Turn 1, no Qdrant chunks/sources
    assert rewriter_call["system_prompt"] == QUERY_REWRITER_SYSTEM_PROMPT
    assert "Turno antiguo 1 sobre Espadas" not in rewriter_call["user_prompt"]
    assert "Turno 2 sobre Armaduras" in rewriter_call["user_prompt"]
    assert "¿Qué es el Karma?" in rewriter_call["user_prompt"]
    assert "[CONTEXTO DEL MANUAL]" not in rewriter_call["user_prompt"]
    assert "--- Fragmento" not in rewriter_call["user_prompt"]
    assert "Chunk crudo secreto" not in rewriter_call["user_prompt"]
    assert "Fuentes del manual:" not in rewriter_call["user_prompt"]

    # AC-1.2 & AC-2.1: Follow-up rewritten with subject and sent to Qdrant
    assert state["rewritten_query"] == "¿Cómo se recupera el Karma?"
    assert retriever.calls[0]["query"] == "¿Cómo se recupera el Karma?"

    # AC-2.2: Final generation payload is completely stateless (no chat history block)
    assert "[HISTORIAL RECIENTE DE LA SESIÓN]" not in generation_call["user_prompt"]
    assert "Turno 2 sobre Armaduras" not in generation_call["user_prompt"]
    assert "armaduras" not in generation_call["user_prompt"].lower()
    assert "[CONSULTA DEL JUGADOR]\n¿Cómo se recupera el Karma?" in generation_call["user_prompt"]
    assert "[HISTORIAL RECIENTE DE LA SESIÓN]" not in generation_call["system_prompt"]


@pytest.mark.asyncio
async def test_topic_switch_karma_to_cordura_is_stateless_and_clean_in_logs() -> None:
    """AC-1.3, AC-2.1, AC-2.2, AC-2.3: Explicit topic switch (Karma -> Cordura) discards Karma from query, final prompt, and logs."""
    from loguru import logger
    from dmai_agent.graph.prompts import QUERY_REWRITER_SYSTEM_PROMPT
    from tests.unit.test_mongo_store import FakeMotorClient, MongoPersistenceService

    persistence = MongoPersistenceService(client=FakeMotorClient())
    session_key = "discord:dm:player42:chan77"

    karma_chunk = SearchResult(
        chunk_id="chunk-karma-1",
        text="El Karma refleja el equilibrio espiritual del personaje y otorga puntos de destino.",
        score=0.055,
        payload=ChunkPayload(
            doc_id="sistema_de_karma",
            tipo="regla",
            categoria="reglas_sistema",
            nivel_rango="general",
            fuente="sistema_de_karma.md :: 1. Qué es el Karma",
        ),
    )
    cordura_chunk = SearchResult(
        chunk_id="chunk-cordura-1",
        text="La Cordura mide la estabilidad mental ante horrores sobrenaturales y se reduce al fallar tiradas de Voluntad.",
        score=0.062,
        payload=ChunkPayload(
            doc_id="sistema_de_cordura",
            tipo="regla",
            categoria="reglas_sistema",
            nivel_rango="general",
            fuente="sistema_de_cordura.md :: 1. Qué es la Cordura",
        ),
    )

    class TopicAwareRetriever(FakeHybridRetriever):
        def search(self, query: str, filters=None, limit: int = 5, score_threshold=None):  # type: ignore[override]
            self.calls.append({"query": query, "filters": filters, "limit": limit, "score_threshold": score_threshold})
            if "cordura" in query.lower():
                return [cordura_chunk]
            return [karma_chunk]

    class TopicAwareLLM(DeterministicFakeLLMClient):
        async def generate(self, system_prompt: str, user_prompt: str) -> str:
            self.calls.append({"system_prompt": system_prompt, "user_prompt": user_prompt})
            if system_prompt == QUERY_REWRITER_SYSTEM_PROMPT:
                if "cordura" in user_prompt.lower().split("[consulta actual]")[-1]:
                    return "¿Cómo funciona la Cordura en el manual?"
                return "¿Cómo funciona el Karma en el manual?"
            if "cordura" in user_prompt.lower():
                return "La Cordura mide la estabilidad mental ante horrores sobrenaturales."
            return "El Karma refleja el equilibrio espiritual del personaje."

    retriever = TopicAwareRetriever(results=[])
    llm = TopicAwareLLM()
    workflow = AgentWorkflow(
        retriever=retriever,
        llm_client=llm,
        persistence=persistence,
        score_threshold=0.015,
    )

    # Turn 1: Karma
    turn1 = await workflow.ainvoke(session_key=session_key, query="Explícame las reglas del Karma")
    assert "Karma" in turn1["response"]

    # Capture debug logs for Turn 2
    captured_final_prompts: list[str] = []
    sink_id = logger.add(
        lambda msg: captured_final_prompts.append(str(msg.record["extra"].get("final_user_prompt", "")))
        if msg.record["message"] == "llm_final_prompt"
        else None,
        level="DEBUG",
    )
    try:
        # Turn 2: Explicit topic switch to Cordura
        turn2 = await workflow.ainvoke(session_key=session_key, query="Ahora explícame cómo funciona la Cordura")
    finally:
        logger.remove(sink_id)

    assert turn2["rewritten_query"] == "¿Cómo funciona la Cordura en el manual?"
    assert retriever.calls[-1]["query"] == "¿Cómo funciona la Cordura en el manual?"
    assert "karma" not in retriever.calls[-1]["query"].lower()

    final_gen_call = llm.calls[-1]
    assert "[HISTORIAL RECIENTE DE LA SESIÓN]" not in final_gen_call["user_prompt"]
    assert "karma" not in final_gen_call["user_prompt"].lower()
    assert "cordura" in final_gen_call["user_prompt"].lower()
    assert "karma" not in turn2["response"].lower()
    assert "cordura" in turn2["response"].lower()
    assert turn2["sources"] == ["sistema_de_cordura.md :: 1. Qué es la Cordura"]

    # AC-2.3: Execution logs of the final prompt contain zero references to Karma
    assert len(captured_final_prompts) == 1
    assert "karma" not in captured_final_prompts[0].lower()
    assert "cordura" in captured_final_prompts[0].lower()


@pytest.mark.asyncio
async def test_session_isolation_across_distinct_user_and_channel_keys() -> None:
    """AC-3.1: Distinct session keys (user_id + channel_id / thread_id) never leak history across sessions."""
    from dmai_agent.graph.prompts import QUERY_REWRITER_SYSTEM_PROMPT
    from tests.unit.test_mongo_store import FakeMotorClient, MongoPersistenceService

    persistence = MongoPersistenceService(client=FakeMotorClient())
    session_a = "discord:dm:userA:chan1"
    session_b = "discord:dm:userB:chan2"

    await persistence.save_turn(
        session_key=session_a,
        user_query="¿Cómo funciona el Karma?",
        assistant_response="El Karma es exclusivo de la sesión A.",
        sources=[],
        character_sheet=None,
    )

    chunk = SearchResult(
        chunk_id="chunk-gen",
        text="Regla general del manual.",
        score=0.05,
        payload=ChunkPayload(
            doc_id="reglas",
            tipo="regla",
            categoria="general",
            nivel_rango="general",
            fuente="reglas.md :: General",
        ),
    )
    llm = DeterministicFakeLLMClient(canned_response="Respuesta aislada para sesión B.")
    workflow = AgentWorkflow(
        retriever=FakeHybridRetriever(results=[chunk]),
        llm_client=llm,
        persistence=persistence,
        score_threshold=0.015,
    )

    # First turn in session_b must see ZERO history from session_a (rewriter skipped, only 1 LLM call)
    state_b = await workflow.ainvoke(session_key=session_b, query="¿Cómo funciona la Cordura?")
    assert len(llm.calls) == 1
    assert llm.calls[0]["system_prompt"] != QUERY_REWRITER_SYSTEM_PROMPT
    assert "karma" not in llm.calls[0]["user_prompt"].lower()
    assert "sesión a" not in llm.calls[0]["user_prompt"].lower()
    assert state_b["rewritten_query"] == "¿Cómo funciona la Cordura?"


@pytest.mark.asyncio
async def test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context() -> None:
    """Citations in ainvoke(), prepare_context(), and timeout fallback must only include chunks surviving _truncate_docs()."""
    import asyncio
    from dmai_agent.graph.prompts import ANTI_CONTAMINATION_SYSTEM_PROMPT

    docs = [
        SearchResult(
            chunk_id=f"chunk-{i}",
            text=f"Contenido largo del fragmento {i}. " + ("Regla detallada del manual. " * 25),
            score=0.09 - (i * 0.01),
            payload=ChunkPayload(
                doc_id=f"doc_{i}",
                tipo="regla",
                categoria="combate",
                nivel_rango="general",
                fuente=f"doc_{i}.md :: Sección {i}",
            ),
        )
        for i in range(1, 6)
    ]

    llm = DeterministicFakeLLMClient(canned_response="Respuesta basada únicamente en los fragmentos recibidos.")
    workflow = AgentWorkflow(
        retriever=FakeHybridRetriever(results=docs),
        llm_client=llm,
        score_threshold=0.015,
        context_max_chars=900,
    )

    # 1. ainvoke(): only surviving chunks (first 2) are cited, never dropped chunks 3-5
    state = await workflow.ainvoke(session_key="admin:trunc-1", query="¿Cómo funciona el combate?")
    assert len(state["sources"]) <= 2
    assert "doc_1.md :: Sección 1" in state["sources"]
    assert "doc_5.md :: Sección 5" not in state["sources"]
    assert "doc_5.md :: Sección 5" not in state["response"]

    # 2. prepare_context(): matches the exact same post-truncation sources
    ctx = await workflow.prepare_context(session_key="admin:trunc-2", query="¿Cómo funciona el combate?")
    assert ctx["sources"] == state["sources"]
    assert "doc_5.md :: Sección 5" not in ctx["sources"]

    # 3. Timeout fallback cites only prompt_docs[:2]
    class SlowLLM(DeterministicFakeLLMClient):
        async def generate(self, system_prompt: str, user_prompt: str) -> str:
            await asyncio.sleep(0.5)
            return "nunca"

    slow_workflow = AgentWorkflow(
        retriever=FakeHybridRetriever(results=docs),
        llm_client=SlowLLM(),
        score_threshold=0.015,
        generation_timeout_seconds=0.05,
        context_max_chars=5000,
    )
    timeout_state = await slow_workflow.ainvoke(session_key="admin:trunc-3", query="¿Cómo funciona el combate?")
    assert timeout_state["decision"] == "llm_timeout_fallback"
    assert timeout_state["sources"] == ["doc_1.md :: Sección 1", "doc_2.md :: Sección 2"]
    assert "doc_3.md :: Sección 3" not in timeout_state["response"]

    # 4. Verify hardened prompt rules
    assert "CONTRADICCIONES" in ANTI_CONTAMINATION_SYSTEM_PROMPT
    assert "v2.0" in ANTI_CONTAMINATION_SYSTEM_PROMPT
    assert "OMITE SECCIONES QUE NO APLIQUEN" in ANTI_CONTAMINATION_SYSTEM_PROMPT
    assert "ABSTENCIÓN ANTE TABLAS NO RELACIONADAS" in ANTI_CONTAMINATION_SYSTEM_PROMPT


@pytest.mark.asyncio
async def test_context_budget_reserves_half_for_qdrant_and_logs_dropped_docs_count() -> None:
    """CSV rows must not starve Qdrant narrative chunks under RAG_CONTEXT_MAX_CHARS, and dropped_docs_count is logged."""
    from loguru import logger

    csv_docs = [
        SearchResult(
            chunk_id=f"csv-{i}",
            text=f"Hechizo {i} | Nombre: Hechizo {i} | Descripción: " + ("Texto largo de hechizo. " * 10),
            score=1.0,
            payload=ChunkPayload(
                doc_id="shadow_spells",
                tipo="hechizo",
                categoria="sombras",
                nivel_rango="general",
                fuente=f"shadow_spells.csv :: Fila {i + 1} (Hechizo {i})",
            ),
        )
        for i in range(1, 10)
    ]
    qdrant_doc = SearchResult(
        chunk_id="qdrant-abrazo",
        text="Mecánica de Clase: Abrazar las Sombras. Acción Adicional, tirada 1d10 y salvación de Voluntad.",
        score=0.55,
        payload=ChunkPayload(
            doc_id="gu_a_oficial_para_usuarios_de_sombras_v1_0",
            tipo="clase",
            categoria="sombras",
            nivel_rango="general",
            fuente="gu_a_oficial_para_usuarios_de_sombras_v1_0.md :: 3. Mecánica de Clase: Abrazar las Sombras",
        ),
    )

    workflow = AgentWorkflow(
        retriever=FakeHybridRetriever(results=csv_docs + [qdrant_doc]),
        llm_client=DeterministicFakeLLMClient(),
        score_threshold=0.015,
        context_max_chars=1000,
    )

    captured_records: list[dict[str, Any]] = []
    sink_id = logger.add(
        lambda msg: captured_records.append(dict(msg.record["extra"]))
        if msg.record["message"] == "agent_query"
        else None,
        level="INFO",
    )
    try:
        ctx = await workflow.prepare_context(
            session_key="discord:dm:budget-test",
            query="¿Cómo funciona el abrazo de las sombras?",
        )
    finally:
        logger.remove(sink_id)

    assert "gu_a_oficial_para_usuarios_de_sombras_v1_0.md :: 3. Mecánica de Clase: Abrazar las Sombras" in ctx["sources"]
    assert len(captured_records) == 1
    assert captured_records[0]["dropped_docs_count"] > 0
