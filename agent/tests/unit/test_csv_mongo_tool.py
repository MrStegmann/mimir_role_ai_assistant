"""Unit tests for MongoDB CSV catalog storage, Qdrant CSV exclusion, and LLM MongoCsvTool."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from dmai_agent.graph.rules_rag.subgraph import build_rules_rag_subgraph
from dmai_agent.llm.ollama_client import OllamaLLMClient
from dmai_agent.persistence.csv_catalog_store import (
    CsvCatalogStore,
    derive_csv_collection_name,
)
from dmai_agent.rag.ingest import ingest_csv_directory
from dmai_agent.tools.csv_mongo_tool import MongoCsvTool
from tests.conftest import (
    FakeAsyncMongoClient,
    FakeHybridRetriever,
    ScriptedLLMClient,
)


def test_derive_csv_collection_name_matches_filename_and_protects_reserved() -> None:
    assert derive_csv_collection_name("arcane_spells.csv") == "spells"
    assert derive_csv_collection_name("shadow_spells.csv") == "spells"
    assert derive_csv_collection_name("hechizos_de_elune.csv") == "spells"
    assert derive_csv_collection_name("elemental_spells.csv") == "spells"
    assert derive_csv_collection_name("heroics-examples.csv") == "heroics_examples"
    assert derive_csv_collection_name("Rasgos Positivos.csv") == "rasgos_positivos"
    # Reserved system collection names get a safe csv_ prefix
    assert derive_csv_collection_name("users.csv") == "csv_users"
    assert derive_csv_collection_name("documents.csv") == "csv_documents"


@pytest.mark.asyncio
async def test_csv_catalog_store_import_query_update_delete(
    tmp_path: Path,
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    csv_file = tmp_path / "arcane_spells.csv"
    csv_file.write_text(
        "Nombre,Tipo,Tipo de hechizo,Efecto,Maná,Descripción\n"
        "Explosión de fuego,Conjuración,Truco,1d4 + Arcano,0,Chispa ardiente.\n"
        "Bola de fuego,Conjuración,Básico,1d8 + Arcano,5,Aplica Incendiado 4 turnos.\n",
        encoding="utf-8",
    )

    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    meta = await store.import_csv_file(csv_file)
    assert meta["collection_name"] == "spells"
    assert meta["row_count"] == 2
    assert "Maná" in meta["columns"]
    assert "Escuela" in meta["columns"]

    # Collection exists with exact rows
    listed = await store.list_collections()
    assert len(listed) == 1
    assert listed[0]["collection_name"] == "spells"

    # Accent-insensitive and case-insensitive search_text
    _, rows = await store.query_collection("spells", search_text="explosion de fuego")
    assert len(rows) == 1
    assert rows[0]["Nombre"] == "Explosión de fuego"

    # Column filter (even without accent on column name)
    _, rows_mana = await store.query_collection("spells", filters={"mana": "5"})
    assert len(rows_mana) == 1
    assert rows_mana[0]["Nombre"] == "Bola de fuego"

    # Atomic re-import replaces rows without duplicates
    csv_file.write_text(
        "Nombre,Tipo,Tipo de hechizo,Efecto,Maná,Descripción\n"
        "Meteoro,Conjuración,Cataclismo,1d10 + Arcano,10,Meteorito llameante.\n",
        encoding="utf-8",
    )
    meta2 = await store.import_csv_file(csv_file)
    assert meta2["row_count"] == 1
    assert len(fake_mongo_client["dmai_test"]["spells"].docs) == 1

    # Delete removes data and metadata
    deleted = await store.delete_csv_collection("arcane_spells")
    assert deleted is True
    assert await store.list_collections() == []
    assert fake_mongo_client["dmai_test"]["spells"].docs == []


@pytest.mark.asyncio
async def test_mongo_csv_tool_list_and_query_actions(
    tmp_path: Path,
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="rasgos_positivos.csv",
        raw_text=(
            "Rasgo,Descripcion,Niveles,Incompatibilidades\n"
            "Ágil,Mejora Def. Ágil (+1 por nivel),3 niveles,Mastodonte\n"
            "Corredor/a,Aumenta movimiento base,3 niveles,Cojera\n"
        ),
    )

    tool = MongoCsvTool(store=store)

    # list_csv_collections
    list_json, list_evidence = await tool.execute("list_csv_collections", {})
    list_data = json.loads(list_json)
    assert len(list_data["collections"]) == 1
    assert list_data["collections"][0]["collection_name"] == "rasgos_positivos"
    assert list_evidence == []

    # query_csv_collection with specific collection
    res_json, evidence = await tool.execute(
        "query_csv_collection",
        {"collection": "rasgos_positivos", "search_text": "agil"},
    )
    res_data = json.loads(res_json)
    assert res_data["total_returned"] == 1
    assert res_data["rows"][0]["Rasgo"] == "Ágil"
    assert len(evidence) == 1
    assert evidence[0].score == 1.0
    assert evidence[0].payload.fuente == "rasgos_positivos.csv :: Fila 2 (Ágil)"

    # wildcard '*' search across all collections
    star_json, star_evidence = await tool.execute(
        "query_csv_collection",
        {"collection": "*", "search_text": "Cojera"},
    )
    star_data = json.loads(star_json)
    assert star_data["total_returned"] == 1
    assert len(star_evidence) == 1
    assert "Corredor/a" in star_evidence[0].text


@pytest.mark.asyncio
async def test_ollama_generate_with_tools_executes_tool_loop(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="arcane_spells.csv",
        raw_text=(
            "Nombre,Maná,Efecto\n"
            "Bola de fuego,5,1d8 + Arcano\n"
        ),
    )
    tool = MongoCsvTool(store=store)
    request_payloads: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        request_payloads.append(body)
        if len(request_payloads) == 1:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "function": {
                                    "name": "query_csv_collection",
                                    "arguments": {
                                        "collection": "arcane_spells",
                                        "search_text": "Bola de fuego",
                                    },
                                }
                            }
                        ],
                    },
                    "done_reason": "stop",
                },
            )
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": "Bola de fuego cuesta 5 de Maná e inflige 1d8 + Arcano.",
                },
                "done_reason": "stop",
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        llm = OllamaLLMClient(
            base_url="http://localhost:11434",
            model="qwen2.5:7b",
            http_client=http_client,
        )
        evidence = await tool.resolve_query_with_llm(llm, "¿Cuánto maná cuesta Bola de fuego?")

    assert len(request_payloads) == 1
    assert "tools" in request_payloads[0]
    assert len(evidence) == 1
    assert "Bola de fuego" in evidence[0].text
    assert "Maná: 5" in evidence[0].text


@pytest.mark.asyncio
async def test_mongo_csv_tool_sorting_and_zero_match_recovery_for_power_ranking(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="arcane_spells.csv",
        raw_text=(
            "Nombre,Tipo,Tipo de hechizo,Efecto,Maná\n"
            "Explosión de fuego,Conjuración,Truco,1d4 + Arcano,0\n"
            "Bola de fuego,Conjuración,Básico,1d8 + Arcano,5\n"
            "Piroexplosión,Conjuración,Cataclismo,1d10 + Arcano,10\n"
            "Cúpula arcana,Abjuración,Cataclismo,1d10 + Arcano,11\n"
        ),
    )
    tool = MongoCsvTool(store=store)

    # Numeric + tier sorting works properly ("11" > "10" > "5" > "0")
    sorted_json, sorted_evidence = await tool.execute(
        "query_csv_collection",
        {
            "collection": "arcane_spells",
            "sort_by": "Tipo de hechizo,Maná",
            "sort_order": "desc",
            "limit": 2,
        },
    )
    sorted_data = json.loads(sorted_json)
    assert [r["Nombre"] for r in sorted_data["rows"]] == ["Cúpula arcana", "Piroexplosión"]
    assert len(sorted_evidence) == 2

    # Regression test: if a small LLM passes redundant search_text='Tipo: arcano',
    # zero-match recovery still returns the most powerful spells instead of empty []!
    rec_json, rec_evidence = await tool.execute(
        "query_csv_collection",
        {
            "collection": "arcane_spells",
            "search_text": "Tipo: arcano",
            "limit": 2,
        },
        user_query_hint="listar 10 hechizos arcanos mas poderosos",
    )
    rec_data = json.loads(rec_json)
    assert rec_data["total_returned"] == 2
    assert [r["Nombre"] for r in rec_data["rows"]] == ["Cúpula arcana", "Piroexplosión"]
    assert len(rec_evidence) == 2


@pytest.mark.asyncio
async def test_rules_rag_subgraph_answers_csv_query_even_when_qdrant_returns_empty(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="arcane_spells.csv",
        raw_text=(
            "Nombre,Tipo,Tipo de hechizo,Efecto,Maná,Acciones\n"
            "Bola de fuego,Conjuración,Básico,1d8 + Arcano,5,2\n"
        ),
    )
    csv_tool = MongoCsvTool(store=store)

    # Qdrant returns 0 results because CSVs are no longer indexed in Qdrant!
    empty_qdrant_retriever = FakeHybridRetriever(results=[])

    def scripted_responder(system_prompt: str, user_prompt: str) -> str:
        if "reescritor de consultas" in system_prompt.lower():
            return json.dumps({"queries": ["Bola de fuego coste mana efecto"]})
        if "selector de herramienta mongodb" in system_prompt.lower():
            return json.dumps(
                {
                    "tool_calls": [
                        {
                            "name": "query_csv_collection",
                            "arguments": {
                                "collection": "arcane_spells",
                                "search_text": "Bola de fuego",
                            },
                        }
                    ]
                }
            )
        if "auditor documental" in system_prompt.lower():
            return json.dumps({"supported": True, "unsupported_claims": [], "notes": None})
        return "Bola de fuego es un hechizo Básico que cuesta 5 de Maná, 2 acciones y hace 1d8 + Arcano."

    llm = ScriptedLLMClient(scripted_responder)
    subgraph = build_rules_rag_subgraph(
        llm_client=llm,
        retriever=empty_qdrant_retriever,
        csv_tool=csv_tool,
        score_threshold=0.48,
    )

    result = await subgraph.ainvoke(
        {
            "session_key": "discord:thread:12345",
            "query": "¿Cuánto maná cuesta el hechizo Bola de fuego?",
            "history": [],
        }
    )

    assert result["decision"] == "llm_generated"
    assert "### Bola de fuego" in result["response"]
    assert "| Coste (Maná) |" in result["response"]
    assert "| No especificado en el manual | 5 | 2 |" in result["response"]
    assert result["sources"] == ["arcane_spells.csv :: Fila 2 (Bola de fuego)"]
    assert result["max_score"] == 1.0


@pytest.mark.asyncio
async def test_ingest_csv_directory_imports_real_manual_csvs(
    manual_dir: Path,
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    from dmai_agent.config import Settings
    from dmai_agent.rag.document_registry import DocumentRegistry

    settings = Settings(
        qdrant_uri=":memory:",
        mongo_uri="mongodb://localhost:27017",
        mongodb_db="dmai_real_csv_test",
        ollama_base_url="http://localhost:11434",
        ollama_model="test-model",
        manual_dir=manual_dir,
    )
    registry = DocumentRegistry(client=fake_mongo_client, db_name="dmai_real_csv_test")
    csv_store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_real_csv_test")

    records = await ingest_csv_directory(
        manual_dir,
        settings=settings,
        csv_store=csv_store,
        registry=registry,
    )
    expected_csv_count = len(list(manual_dir.glob("*.csv")))
    # grimorio_de_hechizos_de_elune.csv is deduplicated against hechizos_de_elune.csv
    assert len(records) == expected_csv_count - 1
    assert expected_csv_count > 0
    assert all(r.file_type == "csv" and r.status == "indexed" and r.chunk_count > 0 for r in records)

    collections = await csv_store.list_collections()
    names = {c["collection_name"] for c in collections}
    assert "spells" in names
    assert "arcane_spells" not in names
    assert "shadow_spells" not in names
    assert "rasgos_positivos" in names
    assert "strength_skills" in names

    # Verify Elune spells were not duplicated in 'spells'
    _, elune_rows = await csv_store.query_collection("spells", search_text="Fuego Estelar Menor")
    assert len(elune_rows) == 1


@pytest.mark.asyncio
async def test_mongo_csv_tool_no_top_n_fallback_on_unmatched_entity_and_scores_partial_tokens(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="shadow_spells.csv",
        raw_text=(
            "Nombre,Tipo,Utilidad,Efecto,Maná\n"
            "Toque corruptor,Sombras,Ofensiva,1d4 (Daño DoT),0\n"
            "Palabra de las Sombras: Dolor,Sombras,Ofensiva,1d6 (Daño DoT),3\n"
            "Peste devoradora,Sombras,Ofensiva,1d10 (DoT + Curación),8\n"
        ),
    )
    tool = MongoCsvTool(store=store)

    # Unmatched specific mechanic lookup must return [] (never top-N arbitrary spells)
    empty_json, empty_evidence = await tool.execute(
        "query_csv_collection",
        {"collection": "shadow_spells", "search_text": "Abrazar las sombras"},
        user_query_hint="¿Cómo funciona el abrazo de las sombras?",
    )
    empty_data = json.loads(empty_json)
    assert empty_data["total_returned"] == 0
    assert empty_data["rows"] == []
    assert empty_evidence == []

    # Partial token match ("Peste" -> "Peste devoradora") must have score < 1.0
    tok_json, tok_evidence = await tool.execute(
        "query_csv_collection",
        {"collection": "shadow_spells", "search_text": "Peste mortal"},
        user_query_hint="¿Qué hace Peste mortal?",
    )
    tok_data = json.loads(tok_json)
    assert tok_data["total_returned"] == 1
    assert len(tok_evidence) == 1
    assert tok_evidence[0].score < 1.0


@pytest.mark.asyncio
async def test_unified_spells_collection_multiple_schools_and_scoped_delete(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="arcane_spells.csv",
        raw_text="Nombre,Tipo,Tipo de hechizo,Maná,Efecto\nBola de fuego,Conjuración,Básico,5,1d8 + Arcano\n",
    )
    await store.import_csv_text(
        filename="shadow_spells.csv",
        raw_text="Nombre,Tipo,Utilidad,Espíritu,Efecto\nToque corruptor,Sombras,Ofensiva,2,1d4 DoT\n",
    )

    listed = await store.list_collections()
    assert len(listed) == 1
    assert listed[0]["collection_name"] == "spells"
    assert listed[0]["row_count"] == 2
    assert "Maná" in listed[0]["columns"]
    assert "Espíritu" in listed[0]["columns"]
    assert "Escuela" in listed[0]["columns"]

    # Both schools live in the same 'spells' collection
    _, shadow_rows = await store.query_collection("spells", search_text="Toque corruptor")
    assert len(shadow_rows) == 1
    assert shadow_rows[0]["Escuela"] == "Sombras"

    # Deleting arcane_spells only removes arcane rows, keeping shadow_spells intact
    deleted = await store.delete_csv_collection("arcane_spells")
    assert deleted is True
    listed_after = await store.list_collections()
    assert len(listed_after) == 1
    assert listed_after[0]["row_count"] == 1
    _, remaining = await store.query_collection("spells", search_text="Toque corruptor")
    assert len(remaining) == 1


@pytest.mark.asyncio
async def test_resolve_query_with_llm_falls_back_when_no_native_tool_calls(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="shadow_spells.csv",
        raw_text="Nombre,Tipo,Tipo de hechizo,Maná,Efecto\nPeste devoradora,Sombras,Potente,8,1d10 DoT\n",
    )
    tool = MongoCsvTool(store=store)

    class SilentToolLLM:
        supports_tools = True

        async def generate_with_tools(self, **kwargs: Any) -> str:
            # Simulates a model that ignores tools and returns plain text without tool_calls
            return "Aquí tienes la ficha del hechizo."

        async def generate(self, system_prompt: str, user_prompt: str, **kwargs: Any) -> str:
            # JSON fallback also returns empty tool_calls
            return '{"tool_calls": []}'

    llm = SilentToolLLM()
    evidence = await tool.resolve_query_with_llm(llm, "¿Cuánto maná cuesta Peste devoradora?")
    assert len(evidence) == 1
    assert "Peste devoradora" in evidence[0].text
    assert evidence[0].chunk_id.startswith("mongodb_csv_shadow_spells:")

    # General rules question must NOT trigger false-positive spell fallback
    rules_evidence = await tool.resolve_query_with_llm(llm, "¿Cómo funciona la iniciativa en combate?")
    assert rules_evidence == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query",
    [
        "Si tengo un 1 natural en la 2.ª acción de desplazamiento forzado, ¿cuánto avanzo?",
        "Si estoy Aturdido y recibo un golpe con daño directo, ¿es crítico?",
        "¿Qué pasa con Alteración Mental si recibo daño directo?",
        "Si fallo Defensa Robusta bloqueando con escudo, ¿qué absorbe?",
        "¿Qué combinación de capas de armadura está prohibida?",
        "¿Qué ocurre con el tiempo de reutilización (CD) de un hechizo defensivo si se emplea en defensa y la tirada defensiva falla?",
    ],
)
async def test_deterministic_spell_fallback_ignores_rules_queries_with_spell_substrings(
    fake_mongo_client: FakeAsyncMongoClient,
    query: str,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="elemental_spells.csv",
        raw_text=(
            "Nombre,Tipo,Tipo de hechizo,Utilidad,Espíritu,Efecto\n"
            "Golpe de Punto Vital,Chi,Truco,Ofensiva,0,1d4\n"
            "Escudo de Tierra,Elemental,Rápido,Defensiva,3,2d4\n"
            "Armadura de arrabio,Abjuración,Básico,Defensiva,4,+2\n"
            "Atracción Letal,Nigromancia,Básico,Ofensiva,5,2d6\n"
            "Comunión Elemental,Elemental,Truco,Utilidad,0,Detección\n"
            "Defensa Arcana,Arcano,Rápido,Defensiva,2,+2\n"
        ),
    )
    tool = MongoCsvTool(store=store)
    assert await tool._deterministic_spell_fallback(query) == []


@pytest.mark.asyncio
async def test_deterministic_spell_fallback_still_allows_spell_intent_token_lookup(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="elemental_spells.csv",
        raw_text=(
            "Nombre,Tipo,Tipo de hechizo,Utilidad,Espíritu,Efecto\n"
            "Escudo de Tierra,Elemental,Rápido,Defensiva,3,2d4\n"
        ),
    )
    tool = MongoCsvTool(store=store)
    results = await tool._deterministic_spell_fallback("¿Qué hechizo de escudo existe?")
    assert len(results) == 1
    assert "Escudo de Tierra" in results[0].text
