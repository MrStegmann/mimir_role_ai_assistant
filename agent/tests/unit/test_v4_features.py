"""Unit tests for v4.0.0 features: deterministic spell formatter, ~8k history search, node character flow, campaigns & notes."""

from __future__ import annotations

import pytest

from dmai_agent.graph.character_flow import advance_character_node, get_active_character_node
from dmai_agent.graph.spell_formatter import format_single_spell, format_spell_list, try_format_spell_response
from dmai_agent.persistence.mongo_store import MongoPersistenceService
from dmai_agent.persistence.schemas import (
    Campaign,
    CharacterSheet,
    ConversationTurn,
    SavedNote,
)
from dmai_agent.rag.schemas import ChunkPayload, SearchResult
from dmai_agent.tools.history_search_tool import HistorySearchTool, should_search_history


def _make_spell_doc(
    chunk_id: str,
    nombre: str,
    *,
    tipo: str = "Nigromancia",
    categoria: str = "Truco",
    utilidad: str = "Ofensiva",
    mana: str = "0",
    turnos: str = "0",
    omit_cooldown: bool = False,
) -> SearchResult:
    parts = [
        nombre,
        f"Nombre: {nombre}",
        f"Tipo: {tipo}",
        f"Tipo de hechizo: {categoria}",
        f"Utilidad: {utilidad}",
        "Ranuras de hechizo: 1",
        f"Maná: {mana}",
        "Acciones: 1",
        "Ataque Oportunidad: False",
        "Canalizable: False",
        f"Turnos: {turnos}",
    ]
    if not omit_cooldown:
        parts.append("Enfriamiento: 1")
    parts.extend(
        [
            "Efecto: 1d4 + Nigromántico (Muerte)",
            "Descripción: Proyectas un dardo necrótico hasta 15m.",
        ]
    )
    return SearchResult(
        chunk_id=chunk_id,
        text=" | ".join(parts),
        score=0.95,
        payload=ChunkPayload(
            doc_id="hechizos_de_nigromancia",
            tipo="hechizo",
            categoria="nigromancia",
            nivel_rango=categoria,
            fuente=f"hechizos_de_nigromancia.csv :: {nombre}",
        ),
    )


def test_format_single_spell_exact_markdown_structure() -> None:
    doc = _make_spell_doc("mongodb_csv_hechizos_de_nigromancia:1", "Descarga Necrótica Menor", omit_cooldown=True)
    md = try_format_spell_response("¿Cómo funciona Descarga Necrótica Menor?", [doc])
    assert md is not None
    assert md.startswith("### Descarga Necrótica Menor\n\n> **Escuela:** No especificado en el manual · **Tipo:** Nigromancia · **Categoría:** Truco · **Utilidad:** Ofensiva")
    assert "| Ranuras | Coste (Maná) | Acciones | Ataque de Oportunidad | Canalizable | Duración | Enfriamiento |" in md
    assert "| 1 | 0 | 1 | No | No | Instantáneo (0 turnos) | No especificado en el manual |" in md
    assert "**Efecto Principal:**\n`1d4 + Nigromántico (Muerte)`" in md
    assert "**Descripción y Reglas:**\nProyectas un dardo necrótico hasta 15m." in md


def test_format_spell_list_summary_table() -> None:
    docs = [
        _make_spell_doc("mongodb_csv_hechizos_de_nigromancia:1", "Descarga Necrótica Menor"),
        _make_spell_doc("mongodb_csv_hechizos_de_nigromancia:2", "Espora de Putrefacción", mana="2", turnos="2"),
    ]
    md = try_format_spell_response("Lista hechizos de nigromancia", docs)
    assert md is not None
    assert "| Hechizo | Escuela | Tipo | Categoría | Coste | Utilidad |" in md
    assert "| Descarga Necrótica Menor | No especificado en el manual | Nigromancia | Truco | 0 (Maná) | Ofensiva |" in md
    assert "| Espora de Putrefacción | No especificado en el manual | Nigromancia | Truco | 2 (Maná) | Ofensiva |" in md
    assert "dime su nombre y te la muestro" in md


def test_try_format_spell_response_ignores_qdrant_chunks() -> None:
    qdrant_spell_like_chunk = SearchResult(
        chunk_id="qdrant_chunk_1",
        text="| Tabla de magia | Coste: variable | Nota: no es CSV |",
        score=0.80,
        payload=ChunkPayload(
            doc_id="manual_magia",
            tipo="hechizo",
            categoria="magia_arcana",
            nivel_rango="general",
            fuente="manual_magia.md :: Magia",
        ),
    )
    assert try_format_spell_response("Explícame Bola de fuego", [qdrant_spell_like_chunk]) is None

    qdrant_csv_like_chunk = SearchResult(
        chunk_id="6b29fc40-ca47-1067-b31d-00dd010662da",
        text="Bola de fuego | Nombre: Bola de fuego | Tipo: Conjuración | Efecto: 1d8",
        score=0.80,
        payload=ChunkPayload(
            doc_id="arcane_spells",
            tipo="hechizo",
            categoria="magia_arcana",
            nivel_rango="Básico",
            fuente="arcane_spells.csv :: Fila 4 (Bola de fuego)",
        ),
    )
    assert try_format_spell_response("Explícame Bola de fuego", [qdrant_csv_like_chunk]) is None

    csv_spell = _make_spell_doc("mongodb_csv_arcane_spells:0", "Bola de fuego")
    md = try_format_spell_response("Explícame el hechizo Bola de fuego", [csv_spell, qdrant_spell_like_chunk])
    assert md is not None
    assert md.startswith("### Bola de fuego\n")
    assert "| Hechizo | Escuela | Tipo | Categoría | Coste | Utilidad |" not in md


def test_node_based_character_workflow_progression() -> None:
    sheet = CharacterSheet(session_key="discord:thread:100")
    assert get_active_character_node(sheet) == "raza_linaje"
    sheet.raza_linaje = "Elfo"
    node, _ = advance_character_node(sheet)
    assert node == "atributos"
    sheet.atributos = {"Fuerza": 12}
    assert get_active_character_node(sheet) == "talentos"


@pytest.mark.asyncio
async def test_history_search_tool_isolated_by_session(fake_mongo_client) -> None:
    store = MongoPersistenceService(client=fake_mongo_client, db_name="test_db")
    await store.save_turn(
        "discord:thread:1",
        user_query="Mi personaje tiene Cordura 10 y miedo a las arañas",
        assistant_response="Anotado el miedo a las arañas.",
        sources=[],
        character_sheet=None,
    )
    await store.save_turn(
        "discord:thread:2",
        user_query="Mi personaje secreto tiene una espada rúnica",
        assistant_response="Anotada la espada rúnica.",
        sources=[],
        character_sheet=None,
    )
    tool = HistorySearchTool(store)
    assert should_search_history("¿Te acuerdas de lo que dijimos antes sobre las arañas?")
    res = await tool.search(session_key="discord:thread:1", query="espada rúnica")
    assert res.matches == []
    res_own = await tool.search(session_key="discord:thread:1", query="arañas")
    assert len(res_own.matches) == 2
    assert any("arañas" in m.content for m in res_own.matches)


@pytest.mark.asyncio
async def test_session_summary_campaigns_and_notes_isolation(fake_mongo_client) -> None:
    store = MongoPersistenceService(client=fake_mongo_client, db_name="test_db")
    summary = await store.upsert_session_summary(
        "discord:thread:10",
        summary_text="El jugador eligió Elfo Explorador.",
        active_topic="creacion_personaje",
        summarized_turn_count=8,
    )
    assert summary is not None
    loaded_summary = await store.get_session_summary("discord:thread:10")
    assert loaded_summary is not None
    assert loaded_summary.active_topic == "creacion_personaje"

    campaign = Campaign(
        owner_user_id="user_1",
        session_key="discord:thread:10",
        title="La Sombra de Elune",
        description="Campaña inicial",
    )
    await store.create_campaign(campaign)
    assert len(await store.list_campaigns(owner_user_id="user_1")) == 1
    assert len(await store.list_campaigns(owner_user_id="user_2")) == 0

    with pytest.raises(PermissionError):
        await store.update_campaign(campaign.campaign_id, owner_user_id="user_2", title="Hack")

    note = SavedNote(
        owner_user_id="user_1",
        session_key="discord:thread:10",
        title="Pista del bosque",
        content="El altar requiere 3 runas.",
        tags=["runas", "mision"],
    )
    await store.create_note(note)
    assert len(await store.list_notes(owner_user_id="user_1", query="runas")) == 1
    assert len(await store.list_notes(owner_user_id="user_2", query="runas")) == 0
