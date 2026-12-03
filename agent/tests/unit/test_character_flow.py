"""Unit tests for non-linear character sheet updates, compute_next_suggested_step, and reset confirmation flow (US3)."""

from __future__ import annotations

import pytest

from dmai_agent.graph.character_flow import apply_non_linear_updates, resolve_character_turn
from dmai_agent.graph.prefilter import PERSISTENCE_UNAVAILABLE_SUFFIX
from dmai_agent.graph.workflow import AgentWorkflow
from dmai_agent.persistence.schemas import CharacterSheet, compute_next_suggested_step
from dmai_agent.rag.schemas import SearchResult
from tests.conftest import DeterministicFakeLLMClient, FakeHybridRetriever
from tests.unit.test_mongo_store import FakeMotorClient, MongoPersistenceService


def test_non_linear_updates_and_suggested_next_step_sequence() -> None:
    """US3: Player can fill fields in any order and compute_next_suggested_step explains purpose and expected format."""
    sheet = CharacterSheet(session_key="discord:thread:nonlinear-1")
    step0 = compute_next_suggested_step(sheet)
    assert "raza_linaje" in step0
    assert "Formato esperado" in step0
    assert "raza:" in step0

    # Step 1: User chooses profession and spells BEFORE race or attributes
    sheet, changes1 = apply_non_linear_updates(
        sheet,
        "Quiero elegir profesion: Alquimia y hechizos: Bola de Fuego, Escudo Arcano",
    )
    assert sheet.profesion == "Alquimia"
    assert sheet.hechizos == ["Bola de Fuego", "Escudo Arcano"]
    assert len(changes1) >= 2
    # Since raza_linaje is still empty, next suggested step recommends raza_linaje
    assert "raza_linaje" in compute_next_suggested_step(sheet)

    # Step 2: User sets race -> next step is atributos with explanation and format
    sheet, _ = apply_non_linear_updates(sheet, "Mi raza: Enano")
    step_attr = compute_next_suggested_step(sheet)
    assert "atributos" in step_attr
    assert "Formato esperado" in step_attr
    assert "Fuerza" in step_attr

    # Step 2b: User sets official manual attributes -> next incomplete step in recommended sequence is talentos
    sheet, _ = apply_non_linear_updates(sheet, "atributos: Fuerza 3, Inteligencia 2")
    assert sheet.raza_linaje == "Enano"
    assert sheet.atributos == {"Fuerza": 3, "Inteligencia": 2}
    step_tal = compute_next_suggested_step(sheet)
    assert "talentos" in step_tal
    assert "Formato esperado" in step_tal

    # Step 3: User fills remaining fields and overwrites profession non-linearly
    sheet, _ = apply_non_linear_updates(
        sheet,
        "talentos: Puntería; rasgos positivos: Valiente; profesion: Herrería; aptitudes heroicas: Golpe Titánico",
    )
    assert sheet.profesion == "Herrería"
    assert sheet.talentos == ["Puntería"]
    assert sheet.rasgos_positivos == ["Valiente"]
    assert sheet.aptitudes_heroicas == ["Golpe Titánico"]
    step_done = compute_next_suggested_step(sheet)
    assert "Ficha completa" in step_done
    assert "clave: valor" in step_done


@pytest.mark.asyncio
async def test_character_creation_rule_consultation_connects_with_active_sheet(
    sample_search_results: list[SearchResult],
) -> None:
    """Connecting rules with active sheet: warns if field/item is already assigned and shows how query fits existing sheet."""
    client = FakeMotorClient()
    persistence = MongoPersistenceService(client=client)
    retriever = FakeHybridRetriever(results=sample_search_results)
    llm = DeterministicFakeLLMClient(
        canned_response="Según el manual, Herrería permite forjar armas y armaduras pesadas."
    )
    workflow = AgentWorkflow(
        retriever=retriever,
        llm_client=llm,
        persistence=persistence,
        score_threshold=0.015,
    )

    session_key = "discord:thread:char-consult-1"
    # Turn 1: Register race, attributes, profession, and a positive trait
    await workflow.ainvoke(
        session_key=session_key,
        query="Crear personaje con raza: Enano, Fuerza 15, rasgos positivos: Valiente y profesion: Herrería",
    )

    # Turn 2: Consult about a profession/trait/spell during character_creation
    turn2 = await workflow.ainvoke(
        session_key=session_key,
        query="¿Cómo encaja la profesión Herrería y qué hechizos o rasgos me sirven en mi ficha?",
    )
    assert turn2["intent"] == "character_creation"
    assert turn2["llm_invoked"] is True
    prompt_sent = llm.calls[-1]["user_prompt"]
    assert "[CONEXIÓN DE LA CONSULTA CON LA FICHA ACTIVA]" in prompt_sent
    assert "Ya tienes asignado el campo Profesión: **Herrería**" in turn2["response"]
    assert "Ya tienes rasgos asignados en tu ficha (Positivos: **Valiente**" in turn2["response"]
    assert "Tu lista de **Hechizos** está pendiente" in turn2["response"]
    assert "### Conexión con tu Ficha Activa" in turn2["response"]
    assert "Raza/Linaje=Enano" in turn2["response"]
    assert "Atributos=(Fuerza 15)" in turn2["response"]


def test_character_flow_official_attributes_and_manual_scales() -> None:
    """Only the 7 official manual attributes are extracted (including Inteligencia); external RPG attributes are ignored."""
    from dmai_agent.graph.character_flow import build_character_consultation_notes

    sheet = CharacterSheet(session_key="discord:thread:attrs-official")
    updated, _ = apply_non_linear_updates(
        sheet,
        "atributos: Inteligencia 5, Destreza 3, Agilidad 12, Intelecto 14, Espíritu 10, Aguante 9, Percepción 8",
    )
    assert updated.atributos == {"Inteligencia": 5, "Destreza": 3}

    empty_notes = build_character_consultation_notes(
        CharacterSheet(session_key="discord:thread:attrs-empty"),
        "¿Qué atributos me recomiendas asignar?",
    )
    joined_empty = " ".join(empty_notes)
    assert "Agilidad" not in joined_empty
    assert "Intelecto" not in joined_empty
    assert "14" not in joined_empty
    assert "Novato" in joined_empty

    filled_notes = build_character_consultation_notes(updated, "¿Cómo subo mi Inteligencia?")
    joined_filled = " ".join(filled_notes)
    assert "Intelecto" not in joined_filled
    assert "15" not in joined_filled
    assert "Inteligencia" in joined_filled


def test_reset_confirmation_flow_protects_active_sheet() -> None:
    """US3: Requesting a new character when an active sheet has progress requires explicit confirmation."""
    session_key = "discord:thread:reset-test"
    active_sheet = CharacterSheet(session_key=session_key, raza_linaje="Humano", profesion="Herrería")

    # 1. Requesting reset triggers confirmation prompt without wiping active_sheet
    res1 = resolve_character_turn(
        session_key=session_key,
        query="Quiero crear un nuevo personaje desde cero",
        current_sheet=active_sheet,
        pending_reset_confirmation=False,
    )
    assert res1.pending_reset_confirmation is True
    assert res1.requires_reset_Archive is False
    assert res1.is_pure_sheet_action is True
    assert res1.sheet.raza_linaje == "Humano"
    assert "confirmo nuevo personaje" in (res1.direct_response or "").lower()

    # 2. Confirming reset archives previous sheet and returns blank sheet
    res2 = resolve_character_turn(
        session_key=session_key,
        query="Confirmo nuevo personaje",
        current_sheet=active_sheet,
        pending_reset_confirmation=True,
    )
    assert res2.pending_reset_confirmation is False
    assert res2.requires_reset_Archive is True
    assert res2.is_pure_sheet_action is True
    assert res2.sheet.raza_linaje is None


@pytest.mark.asyncio
async def test_workflow_persists_multi_turn_character_and_degrades_gracefully_when_mongo_down(
    sample_search_results: list[SearchResult],
) -> None:
    """US3: Multi-turn workflow persists character sheet in MongoDB and appends notice if MongoDB fails."""
    client = FakeMotorClient()
    persistence = MongoPersistenceService(client=client)
    retriever = FakeHybridRetriever(results=sample_search_results)
    llm = DeterministicFakeLLMClient(
        canned_response="Perfecto, según el manual los Enanos pueden aprender Herrería."
    )
    workflow = AgentWorkflow(
        retriever=retriever,
        llm_client=llm,
        persistence=persistence,
        score_threshold=0.015,
    )

    session_key = "discord:thread:char-e2e"
    turn1 = await workflow.ainvoke(
        session_key=session_key,
        query="Quiero crear mi personaje con raza: Enano y profesion: Herrería",
    )
    assert turn1["intent"] == "character_creation"
    assert turn1["persistence_available"] is True
    assert turn1["character_sheet"] is not None
    assert turn1["character_sheet"].raza_linaje == "Enano"
    assert turn1["character_sheet"].profesion == "Herrería"

    # Simulate MongoDB outage on next query
    client.set_failure( RuntimeError_or_PyMongoError())
    turn2 = await workflow.ainvoke(
        session_key=session_key,
        query="¿Cómo funciona la iniciativa en combate?",
    )
    assert turn2["persistence_available"] is False
    assert PERSISTENCE_UNAVAILABLE_SUFFIX in turn2["response"]


def RuntimeError_or_PyMongoError():
    from pymongo.errors import PyMongoError

    return PyMongoError("Simulated MongoDB outage")
