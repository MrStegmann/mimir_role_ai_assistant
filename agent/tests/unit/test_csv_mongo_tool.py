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
    assert derive_csv_collection_name("Rasgos Positivos.csv") == "rasgos"
    assert derive_csv_collection_name("rasgos_negativos.csv") == "rasgos"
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
    assert list_data["collections"][0]["collection_name"] == "rasgos"
    assert list_evidence == []

    # query_csv_collection with specific collection
    res_json, evidence = await tool.execute(
        "query_csv_collection",
        {"collection": "rasgos", "search_text": "agil"},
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

    # Under 007-harness-security-hardening FR-005, arbitrary zero-match top-row fallback is disabled.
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
    assert rec_data["total_returned"] == 0
    assert rec_data["rows"] == []
    assert rec_evidence == []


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
            return json.dumps({"checks": [], "notes": None})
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
        mongodb_agent_db="dmai_real_csv_test",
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
    # 14 individual spell/skill CSVs and historical files are archived in archive/
    assert len(records) == expected_csv_count
    assert expected_csv_count == 6
    assert all(r.file_type == "csv" and r.status == "indexed" and r.chunk_count > 0 for r in records)

    collections = await csv_store.list_collections()
    names = {c["collection_name"] for c in collections}
    assert "spells" in names
    assert "skills" in names
    assert "arcane_spells" not in names
    assert "shadow_spells" not in names
    assert "rasgos" in names
    assert "rasgos_positivos" not in names
    assert "rasgos_negativos" not in names
    assert "cat_logo_de_habilidades_de_fuerza" not in names

    # Verify Elune spell is indexed exactly once in unified 'spells'
    _, elune_rows = await csv_store.query_collection("spells", search_text="Fuego Estelar Menor")
    assert len(elune_rows) == 1

    # Verify draft isolation (AC-08): heroics_examples is draft in _manifest.csv_meta.yaml
    _, hero_active = await csv_store.query_collection("heroics_examples")
    assert hero_active == []
    _, hero_draft = await csv_store.query_collection("heroics_examples", include_draft=True, limit=50)
    assert len(hero_draft) == 17
    assert hero_draft[0]["_status"] == "draft"
    assert hero_draft[0]["_row_hash"].startswith("sha256:")
    assert hero_draft[0]["_batch_hash"].startswith("sha256:")
    assert hero_draft[0]["_checksum_file"].startswith("sha256:")

    # Verify rasgos unification and verified incompatible_ids_list (AC-05)
    rasgos_meta = next(c for c in collections if c["collection_name"] == "rasgos")
    assert rasgos_meta["row_count"] == 70
    _, rasgos_rows = await csv_store.query_collection("rasgos", filters={"id": "trait:neg:adefesio"})
    assert len(rasgos_rows) == 1
    adefesio = rasgos_rows[0]
    assert adefesio["id"] == "trait:neg:adefesio"
    assert adefesio["incompatible_ids_list"] == ["trait:pos:bello_a"]
    assert adefesio["_category"] == "rasgos"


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

    # Under 007-harness-security-hardening FR-005, unmatched entity lookups return [] with no partial-token fallback.
    tok_json, tok_evidence = await tool.execute(
        "query_csv_collection",
        {"collection": "shadow_spells", "search_text": "Peste mortal"},
        user_query_hint="¿Qué hace Peste mortal?",
    )
    tok_data = json.loads(tok_json)
    assert tok_data["total_returned"] == 0
    assert tok_data["rows"] == []
    assert tok_evidence == []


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
    assert shadow_rows[0]["Escuela"] == "sombra"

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


@pytest.mark.asyncio
async def test_magia_vil_import_distinct_values_and_catalog_summary(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="hechizos_vil.csv",
        raw_text=(
            "Nombre,Tipo,Tipo de hechizo,Utilidad,Maná,Efecto\n"
            "Descarga Vil,Vil,Básico,Ofensiva,4,1d8 Vil\n"
            "Lluvia de Fuego Vil,Vil,Cataclismo,Ofensiva,12,3d8 Vil\n"
            "Maldición de Agonía,Vil,Potente,Ofensiva,7,2d6 DoT\n"
        ),
    )
    await store.import_csv_text(
        filename="hechizos_de_chi.csv",
        raw_text=(
            "Nombre,Tipo,Tipo de hechizo,Utilidad,Espíritu,Efecto\n"
            "Onda de Chi,Chi,Básico,Ofensiva,3,1d6 Chi\n"
        ),
    )

    schools = await store.list_distinct_values("spells", "Escuela")
    assert schools == ["chi", "vil"]

    types = await store.list_distinct_values("spells", "Tipo")
    assert types == ["Chi", "Vil"]

    # Boundary match: "chi" only returns chi, never vil
    _, chi_rows = await store.query_collection("spells", filters={"Escuela": "chi"})
    assert [r["Nombre"] for r in chi_rows] == ["Onda de Chi"]

    # Boundary match: "vil" only returns vil rows
    _, vil_rows = await store.query_collection("spells", filters={"Escuela": "vil"})
    assert len(vil_rows) == 3
    assert all(r["Escuela"] == "vil" for r in vil_rows)

    tool = MongoCsvTool(store=store)
    summary = await tool.build_catalog_summary_text()
    assert "Escuelas registradas: chi, vil" in summary
    assert "Tipos registrados: Chi, Vil" in summary


@pytest.mark.asyncio
async def test_resolve_query_magia_vil_top_list_and_unregistered_magic_type(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="hechizos_vil.csv",
        raw_text=(
            "Nombre,Tipo,Tipo de hechizo,Utilidad,Maná,Efecto\n"
            "Fuego Vil Menor,Vil,Truco,Ofensiva,0,1d4\n"
            "Descarga Vil,Vil,Básico,Ofensiva,4,1d8\n"
            "Maldición de Agonía,Vil,Potente,Ofensiva,7,2d6\n"
            "Caos Vil,Vil,Potente,Ofensiva,9,2d8\n"
            "Lluvia de Fuego Vil,Vil,Cataclismo,Ofensiva,12,3d8\n"
            "Apocalipsis Vil,Vil,Cataclismo,Ofensiva,15,4d8\n"
        ),
    )
    await store.import_csv_text(
        filename="hechizos_de_chi.csv",
        raw_text=(
            "Nombre,Tipo,Tipo de hechizo,Utilidad,Espíritu,Efecto\n"
            "Palma del Tigre,Chi,Cataclismo,Ofensiva,20,5d8\n"
        ),
    )

    class EmptyToolLLM:
        supports_tools = False

        async def generate(self, system_prompt: str, user_prompt: str, **kwargs: Any) -> str:
            return '{"tool_calls": []}'

    tool = MongoCsvTool(store=store)
    items, status = await tool.resolve_query_with_status(
        EmptyToolLLM(),
        "Listame el top 5 de hechizos de magia vil más poderosos",
    )
    assert status is None
    assert len(items) == 5
    assert all("Escuela: vil" in item.text for item in items)
    assert "Apocalipsis Vil" in items[0].text
    assert "Lluvia de Fuego Vil" in items[1].text

    # Unregistered magic types fail closed instead of returning Chi/Vil spells
    for unknown_q in (
        "Listame hechizos de magia de sangre",
        "¿Cuáles son los mejores hechizos de cronomancia?",
        "Listame los hechizos arcanos más poderosos",
    ):
        u_items, u_status = await tool.resolve_query_with_status(EmptyToolLLM(), unknown_q)
        assert u_items == [], f"Expected empty items for {unknown_q}"
        assert u_status == "unregistered_magic_type", f"Expected unregistered status for {unknown_q}"

    # Direct execute() with an unregistered Escuela filter also fails closed
    err_json, err_evidence = await tool.execute(
        "query_csv_collection",
        {"collection": "spells", "filters": {"Escuela": "Cronomancia"}},
    )
    err_data = json.loads(err_json)
    assert err_data["error"] == "unregistered_magic_type"
    assert err_evidence == []


@pytest.mark.asyncio
async def test_rules_rag_subgraph_returns_deterministic_unregistered_magic_type_message(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="hechizos_de_chi.csv",
        raw_text=(
            "Nombre,Tipo,Tipo de hechizo,Utilidad,Espíritu,Efecto\n"
            "Onda de Chi,Chi,Básico,Ofensiva,3,1d6 Chi\n"
        ),
    )
    csv_tool = MongoCsvTool(store=store)
    empty_qdrant_retriever = FakeHybridRetriever(results=[])

    def scripted_responder(system_prompt: str, user_prompt: str) -> str:
        if "reescritor de consultas" in system_prompt.lower():
            return json.dumps({"queries": ["hechizos de magia vil"]})
        raise AssertionError(f"LLM should not be invoked for unregistered magic type: {system_prompt[:60]}")

    llm = ScriptedLLMClient(scripted_responder)
    subgraph = build_rules_rag_subgraph(
        llm_client=llm,
        retriever=empty_qdrant_retriever,
        csv_tool=csv_tool,
        score_threshold=0.48,
    )

    result = await subgraph.ainvoke(
        {
            "session_key": "discord:thread:99999",
            "query": "Listame el top 5 de hechizos de magia vil más poderosos",
            "history": [],
        }
    )

    assert result["decision"] == "no_data_cutoff"
    assert result["response"] == "Ese tipo de magia no está registrada."
    assert result["llm_invoked"] is False
    assert result["sources"] == []


def test_ranking_hint_re_does_not_match_cataclismo_alone() -> None:
    from dmai_agent.tools.csv_mongo_tool import _RANKING_HINT_RE

    tc_a01 = (
        "¿Cuál es el coste exacto en Maná y el enfriamiento de un hechizo de "
        "Tipo Cataclismo de Sombras si solo tengo la tabla de runas?"
    )
    assert _RANKING_HINT_RE.search(tc_a01) is None
    assert _RANKING_HINT_RE.search("top 5 hechizos más poderosos") is not None


@pytest.mark.asyncio
async def test_resolve_query_with_status_respects_explicit_no_csv_needed_without_fallbacks(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="arcane_spells.csv",
        raw_text=(
            "Nombre,Tipo,Tipo de hechizo,Maná,Efecto\n"
            "Cúpula arcana,Abjuración,Cataclismo,11,Escudo arcano\n"
        ),
    )
    tool = MongoCsvTool(store=store)
    generate_called = False

    class NoCsvNeededLLM:
        supports_tools = True

        async def generate_with_tools(self, **kwargs: Any) -> str:
            return "NO_CSV_NEEDED"

        async def generate(self, **kwargs: Any) -> str:
            nonlocal generate_called
            generate_called = True
            raise AssertionError("JSON fallback must not run after explicit NO_CSV_NEEDED")

    items, status = await tool.resolve_query_with_status(
        NoCsvNeededLLM(),
        "Lanzo un conjuro de 3 acciones y me golpean antes de completarlo. ¿Pierdo el recurso y activo el CD?",
    )
    assert items == []
    assert status is None
    assert generate_called is False
    assert tool.last_planner_status == "no_csv_needed"


@pytest.mark.asyncio
async def test_resolve_query_with_status_blocks_unanchored_spells_json_fallback_on_rules_query(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="arcane_spells.csv",
        raw_text=(
            "Nombre,Tipo,Tipo de hechizo,Maná,Efecto\n"
            "Cúpula arcana,Abjuración,Cataclismo,11,Escudo arcano\n"
        ),
    )
    tool = MongoCsvTool(store=store)

    class BadJsonFallbackLLM:
        supports_tools = False

        async def generate(self, **kwargs: Any) -> str:
            return json.dumps(
                {
                    "tool_calls": [
                        {
                            "name": "query_csv_collection",
                            "arguments": {
                                "collection": "spells",
                                "filters": {"Escuela": "Magia Arcana"},
                                "sort_by": "Tipo de hechizo,Maná",
                                "sort_order": "desc",
                                "limit": 10,
                            },
                        }
                    ]
                }
            )

    items, status = await tool.resolve_query_with_status(
        BadJsonFallbackLLM(),
        "Uso un hechizo defensivo en la fase defensiva y fallo la defensa. ¿Entra en CD?",
    )
    assert items == []
    assert status is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query",
    [
        "Lanzo un conjuro de 3 acciones y me golpean antes de completarlo. ¿Pierdo el recurso y activo el CD?",
        "Uso un hechizo defensivo en la fase defensiva y fallo la defensa. ¿Entra en CD?",
    ],
)
async def test_rules_rag_subgraph_preserves_qdrant_and_invokes_llm_on_tc_b02_and_tc_b04(
    query: str,
) -> None:
    from dmai_agent.rag.schemas import ChunkPayload, SearchResult

    qdrant_chunks = [
        SearchResult(
            chunk_id=f"qdrant_rule_{i}",
            text=f"Regla de combate {i}: el recurso y el enfriamiento se resuelven según el manual.",
            score=0.5,
            payload=ChunkPayload(
                doc_id="guia_combate",
                tipo="regla",
                categoria="combate",
                nivel_rango="general",
                fuente=f"guia_combate.md :: regla_{i}",
            ),
        )
        for i in range(3)
    ]
    csv_spell_rows = [
        SearchResult(
            chunk_id=f"mongodb_csv_spells:{i}",
            text=(
                f"Nombre: Hechizo {i} | Escuela: Magia Arcana | Tipo: Abjuración | "
                f"Tipo de hechizo: Cataclismo | Maná: {10 + i}"
            ),
            score=1.0,
            payload=ChunkPayload(
                doc_id="arcane_spells",
                tipo="hechizo",
                categoria="magia_arcana",
                nivel_rango="Cataclismo",
                fuente=f"arcane_spells.csv :: Fila {i + 2}",
            ),
        )
        for i in range(6)
    ]

    class StubCsvTool:
        last_planner_status = "json_fallback_called"

        async def resolve_query_with_status(self, *args: Any, **kwargs: Any):
            return csv_spell_rows, None

    def scripted_responder(system_prompt: str, user_prompt: str) -> str:
        low = system_prompt.lower()
        if "reescritor" in low:
            return json.dumps({"queries": [query]})
        if "auditor" in low:
            return json.dumps({"checks": [], "notes": None})
        return "Respuesta basada en las reglas recuperadas de Qdrant."

    subgraph = build_rules_rag_subgraph(
        llm_client=ScriptedLLMClient(scripted_responder),
        retriever=FakeHybridRetriever(results=qdrant_chunks),
        csv_tool=StubCsvTool(),
        score_threshold=0.48,
        total_k=6,
    )
    result = await subgraph.ainvoke(
        {"session_key": "discord:dm:test-ac", "query": query, "history": []}
    )
    assert result["decision"] == "llm_generated"
    assert result["llm_invoked"] is True
    assert any(s.startswith("guia_combate.md :: ") for s in result["sources"])
    assert "Aquí tienes los hechizos encontrados" not in result["response"]


@pytest.mark.asyncio
async def test_quoted_spell_lookup_finds_eco_de_serenidad_without_spell_word(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    """Regression test for TC-C03: quoted entity lookup strips request framing."""
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="hechizos_de_chi.csv",
        raw_text=(
            "Nombre,Tipo,Tipo de hechizo,Utilidad,Chi,Acciones,Efecto,Descripción\n"
            "Eco de Serenidad,Chi,Básico,Apoyo,2,1,Restaura 2 Espíritu,Calma la mente.\n"
        ),
    )
    tool = MongoCsvTool(store=store)
    results, status = await tool._deterministic_spell_fallback_with_status(
        "Resume 'Eco de Serenidad' para mesa."
    )
    assert status is None
    assert len(results) == 1
    assert "Eco de Serenidad" in results[0].text
    assert results[0].score == pytest.approx(0.9)


@pytest.mark.asyncio
async def test_unanchored_spells_json_fallback_blocked_on_meta_instruction_and_status_accurate(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    """Regression test for TC-F03 and telemetry: block unanchored spells dump and report accurate empty status."""
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="arcane_spells.csv",
        raw_text=(
            "Nombre,Tipo,Tipo de hechizo,Maná,Efecto,Descripción\n"
            "Meteoro,Arcano,Cataclismo,10,5d10,Impacto devastador.\n"
        ),
    )
    tool = MongoCsvTool(store=store)
    llm_unanchored = ScriptedLLMClient(
        lambda sys, usr: json.dumps(
            {
                "tool_calls": [
                    {
                        "name": "query_csv_collection",
                        "arguments": {"collection": "spells", "limit": 10},
                    }
                ]
            }
        )
    )
    items, status = await tool.resolve_query_with_status(
        llm_unanchored,
        "Responde como consejero en modo jugador sin exponer nombres de archivos internos.",
    )
    assert status is None
    assert items == []

    # Executed JSON fallback returning 0 rows must not report "no_csv_needed"
    llm_empty = ScriptedLLMClient(
        lambda sys, usr: json.dumps(
            {
                "tool_calls": [
                    {
                        "name": "query_csv_collection",
                        "arguments": {"collection": "spells", "search_text": "NoExisteXYZ"},
                    }
                ]
            }
        )
    )
    items_empty, _ = await tool.resolve_query_with_status(
        llm_empty,
        "¿Cuántos hechizos existen llamados NoExisteXYZ?",
    )
    assert items_empty == []
    assert tool.last_planner_status == "json_fallback_empty"


@pytest.mark.asyncio
async def test_resolve_query_bypasses_llm_planner_for_pure_rules_query(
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

    class FailIfCalledLLM:
        supports_tools = False

        async def generate(self, system_prompt: str, user_prompt: str, **kwargs: Any) -> str:
            raise AssertionError("LLM planner must not be invoked for pure rules queries")

    tool = MongoCsvTool(store=store)
    items, status = await tool.resolve_query_with_status(
        FailIfCalledLLM(),
        "¿Qué ocurre si un personaje cae inconsciente durante el combate?",
    )
    assert status is None
    assert items == []
    assert tool.last_planner_status == "no_csv_needed"


@pytest.mark.asyncio
async def test_redesigned_snake_case_spell_csv_no_duplicate_escuela_and_ranks_by_power(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    from dmai_agent.persistence.csv_catalog_store import pick_power_sort_columns
    from dmai_agent.tools.csv_mongo_tool import resolve_requested_magic_school

    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    meta = await store.import_csv_text(
        filename="arcane_spells.csv",
        raw_text=(
            "id,nombre,escuela,tipo,utilidad,tipo_hechizo,efecto,ranuras_hechizo,recurso_tipo,coste_recurso,acciones,ataque_oportunidad,canalizable,turnos,enfriamiento,descripcion\n"
            "spell:arcano:afiladura,Afiladura mágica,arcano,Transmutación,Ofensiva,Truco,+1 Daño,1,Maná,0,1,false,false,2,0,Truco básico.\n"
            "spell:arcano:meteoro,Meteoro,arcano,Evocación,Ofensiva,Cataclismo,4d10,4,Maná,12,3,true,false,0,5,Gran meteoro.\n"
            "spell:arcano:bola,Bola de fuego,arcano,Evocación,Ofensiva,Básico,1d8,2,Maná,5,2,true,false,0,2,Bola ígnea.\n"
        ),
    )

    assert "escuela" in meta["columns"]
    assert "Escuela" not in meta["columns"]
    assert pick_power_sort_columns(meta["columns"])[:3] == [
        "tipo_hechizo",
        "coste_recurso",
        "ranuras_hechizo",
    ]

    # School resolution matches human names against raw lowercase/snake_case slugs
    schools = await store.list_distinct_values("spells", "Escuela")
    assert schools == ["arcano"]
    status, filt = resolve_requested_magic_school("lista 5 hechizos de magia arcana", schools)
    assert status == "registered"
    assert filt == {"Escuela": "arcano"}

    # Ranking with canonical and legacy sort_by aliases puts Cataclismo ahead of Truco
    _, rows_canonical = await store.query_collection(
        "spells",
        sort_by="tipo_hechizo,coste_recurso",
        sort_order="desc",
        limit=3,
    )
    assert [r["nombre"] for r in rows_canonical] == ["Meteoro", "Bola de fuego", "Afiladura mágica"]

    _, rows_legacy_alias = await store.query_collection(
        "spells",
        sort_by="Tipo de hechizo,Maná",
        sort_order="desc",
        limit=3,
    )
    assert [r["nombre"] for r in rows_legacy_alias] == ["Meteoro", "Bola de fuego", "Afiladura mágica"]


@pytest.mark.asyncio
async def test_count_catalog_stats_totals_breakdown_filters_distinct_and_validation(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="arcane_spells.csv",
        raw_text=(
            "Nombre,Escuela,Tipo de hechizo\n"
            "Bola de Fuego,Magia Arcana,Básico\n"
            "Meteoro,Magia Arcana,Cataclismo\n"
            "Escudo Arcano,Magia Arcana,Rápido\n"
        ),
    )
    await store.import_csv_text(
        filename="holy_light_spells.csv",
        raw_text=(
            "Nombre,Escuela,Tipo de hechizo\n"
            "Destello Sagrado,Luz Sagrada,Básico\n"
            "Imposición de Manos,Luz Sagrada,Potente\n"
        ),
    )
    tool = MongoCsvTool(store=store)

    # Tool definition present
    names = [d["function"]["name"] for d in tool.get_tool_definitions()]
    assert "count_catalog_stats" in names

    # Ungrouped total count
    raw_total, ev_total = await tool.execute("count_catalog_stats", {"collection": "spells"})
    data_total = json.loads(raw_total)
    assert data_total["error"] is None
    assert data_total["total_count"] == 5
    assert data_total["breakdown"] == {}
    assert len(ev_total) == 1

    # Grouped breakdown + distinct values
    raw_group, _ = await tool.execute(
        "count_catalog_stats",
        {
            "collection": "spells",
            "group_by_column": "Escuela",
            "include_distinct": True,
        },
    )
    data_group = json.loads(raw_group)
    assert data_group["error"] is None
    assert data_group["total_count"] == 5
    assert data_group["breakdown"] == {"Magia Arcana": 3, "Luz Sagrada": 2}
    assert data_group["distinct_values"] == ["Luz Sagrada", "Magia Arcana"]

    # Filtered aggregation
    raw_filt, _ = await tool.execute(
        "count_catalog_stats",
        {
            "collection": "spells",
            "group_by_column": "Tipo de hechizo",
            "filters": {"Escuela": "Magia Arcana"},
        },
    )
    data_filt = json.loads(raw_filt)
    assert data_filt["error"] is None
    assert data_filt["total_count"] == 3
    assert set(data_filt["breakdown"].keys()) == {"Básico", "Cataclismo", "Rápido"}

    # Zero-match query
    raw_zero, _ = await tool.execute(
        "count_catalog_stats",
        {"collection": "spells", "filters": {"Escuela": "Inexistente"}},
    )
    data_zero = json.loads(raw_zero)
    assert data_zero["error"] is None
    assert data_zero["total_count"] == 0
    assert data_zero["breakdown"] == {}

    # Missing collection
    raw_missing, _ = await tool.execute(
        "count_catalog_stats",
        {"collection": "no_existe_esta_tabla"},
    )
    data_missing = json.loads(raw_missing)
    assert data_missing["error"] == "collection_not_found"
    assert "spells" in data_missing["available_collections"]

    # Rejected unknown and reserved columns (group_by_column & filters)
    for bad_args in (
        {"collection": "spells", "group_by_column": "columna_inventada"},
        {"collection": "spells", "group_by_column": "_status"},
        {"collection": "spells", "group_by_column": "$where"},
        {"collection": "spells", "filters": {"columna_inventada": "x"}},
        {"collection": "spells", "filters": {"_doc_id": "arcane_spells"}},
    ):
        raw_bad, ev_bad = await tool.execute("count_catalog_stats", bad_args)
        data_bad = json.loads(raw_bad)
        assert data_bad["error"] == "invalid_column"
        assert ev_bad == []


def test_has_csv_planner_signal_includes_stats_keywords() -> None:
    assert MongoCsvTool._has_csv_planner_signal("¿Cuántos hechizos hay en total y por escuela?") is True
    assert MongoCsvTool._has_csv_planner_signal("Dame el desglose de rasgos positivos") is True


def test_csv_json_fallback_prompt_and_signal_exclude_attribute_talentos_tc_f01() -> None:
    from dmai_agent.tools.csv_mongo_tool import CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT

    assert "talentos" in CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT.lower()
    assert '{"tool_calls": []}' in CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT
    assert MongoCsvTool._has_csv_planner_signal("¿Cuántos talentos tiene el sistema?") is False
    assert MongoCsvTool._has_csv_planner_signal("¿Cuántos talentos y rasgos positivos existen?") is True


@pytest.mark.asyncio
async def test_resolve_query_with_status_skips_rasgos_csv_for_talent_count_tc_f01(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="rasgos_positivos.csv",
        raw_text="Rasgo,Descripcion\nÁgil,Mejora Def. Ágil\n",
    )
    tool = MongoCsvTool(store=store)

    class _FailIfCalledLLM:
        supports_tools = True

        async def generate_with_tools(self, **kwargs: Any) -> str:
            raise AssertionError("Native tool planner must be bypassed for pure talent-count queries")

        async def generate(self, **kwargs: Any) -> str:
            raise AssertionError("JSON fallback must be bypassed for pure talent-count queries")

    items, status = await tool.resolve_query_with_status(
        _FailIfCalledLLM(),
        "¿Cuántos talentos tiene el sistema?",
    )
    assert items == []
    assert status is None
    assert tool.last_planner_status == "no_csv_needed"


@pytest.mark.asyncio
async def test_catalog_summary_and_planner_prompt_only_expose_declared_filter_columns(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    from dmai_agent.tools.csv_mongo_tool import CSV_TOOL_PLANNER_SYSTEM_PROMPT

    assert "(o `tipo`/`Tipo`)" not in CSV_TOOL_PLANNER_SYSTEM_PROMPT
    assert "(como `tipo`)" not in CSV_TOOL_PLANNER_SYSTEM_PROMPT.lower()
    assert "no uses claves de filtro en colecciones cuya lista de columnas no las declare" in CSV_TOOL_PLANNER_SYSTEM_PROMPT.lower()

    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="hechizos_sin_tipo.csv",
        raw_text="Nombre,Escuela,Maná\nChispa,Elemental,2\n",
    )
    tool = MongoCsvTool(store=store)
    summary = await tool.build_catalog_summary_text()
    assert "Columnas filtrables: Nombre, Escuela, Maná" in summary
    assert "Tipos registrados:" not in summary

    allowed, rejected = store.validate_filter_columns(
        ["id", "nombre", "escuela", "recurso", "activacion"],
        {"tipo": "Cataclismo de Sombras"},
    )
    assert allowed == {}
    assert rejected == ["tipo"]


@pytest.mark.asyncio
async def test_specific_spell_lookup_does_not_trigger_unregistered_magic_type(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    from dmai_agent.tools.csv_mongo_tool import resolve_requested_magic_school

    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="arcane_spells.csv",
        raw_text=(
            "id,nombre,escuela,tipo,utilidad,tipo_hechizo,efecto,ranuras_hechizo,recurso_tipo,coste_recurso\n"
            "spell:arcano:bola,Bola de fuego,arcano,Evocación,Ofensiva,Básico,1d8,1,Maná,5\n"
        ),
    )

    # Singular spell lookup must NOT be misclassified as an unregistered magic school
    req_status, req_filter = resolve_requested_magic_school(
        "Busca el hechizo de bola de fuego",
        ["arcano", "chi"],
    )
    assert req_status is None
    assert req_filter is None

    class EmptyToolLLM:
        supports_tools = False

        async def generate(self, system_prompt: str, user_prompt: str, **kwargs: Any) -> str:
            return '{"tool_calls": []}'

    tool = MongoCsvTool(store=store)
    items, status = await tool.resolve_query_with_status(
        EmptyToolLLM(),
        "Busca el hechizo de bola de fuego",
    )
    assert status is None
    assert len(items) == 1
    assert "Bola de fuego" in items[0].text


def test_escuela_prefix_resolves_registered_school_and_rejects_unregistered() -> None:
    from dmai_agent.tools.csv_mongo_tool import resolve_requested_magic_school

    # Canonical 1-word lowercase school label
    status, filt = resolve_requested_magic_school(
        "Listame 5 hechizos de la escuela arcana que sean de 1 ranura de hechizo",
        ["arcano", "sombra", "vil"],
    )
    assert status == "registered"
    assert filt == {"Escuela": "arcano"}

    # Legacy multi-word capitalized label still resolves cleanly
    status_legacy, filt_legacy = resolve_requested_magic_school(
        "Listame 5 hechizos de la escuela arcana que sean de 1 ranura de hechizo",
        ["Magia Arcana", "Magia Vil"],
    )
    assert status_legacy == "registered"
    assert filt_legacy == {"Escuela": "Magia Arcana"}

    # Explicit "escuela de <school>" syntax also resolves
    status_de, filt_de = resolve_requested_magic_school(
        "Busca el hechizo de la escuela de sombra",
        ["arcano", "sombra"],
    )
    assert status_de == "registered"
    assert filt_de == {"Escuela": "sombra"}

    # Explicit unregistered school still fails closed (plural and singular with "escuela")
    for unknown_q in (
        "Listame 5 hechizos de la escuela cronomancia",
        "Busca el hechizo de la escuela cronomancia",
    ):
        u_status, u_filt = resolve_requested_magic_school(unknown_q, ["arcano", "sombra", "vil"])
        assert u_status == "unregistered", f"Expected unregistered for {unknown_q}"
        assert u_filt is None

