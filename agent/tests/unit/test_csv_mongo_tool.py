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
    assert "escuela" in meta["columns"]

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
    assert "escuela" in listed[0]["columns"]

    # Both schools live in the same 'spells' collection
    _, shadow_rows = await store.query_collection("spells", search_text="Toque corruptor")
    assert len(shadow_rows) == 1
    assert shadow_rows[0]["escuela"] == "sombras"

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
    _, vil_rows = await store.query_collection("spells", filters={"escuela": "vil"})
    assert len(vil_rows) == 3
    assert all(r["escuela"] == "vil" for r in vil_rows)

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
            "Nombre,Tipo,tipo_hechizo,Utilidad,coste_recurso,Efecto\n"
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
            "Nombre,Tipo,tipo_hechizo,Utilidad,coste_recurso,Efecto\n"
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
    assert all("escuela: vil" in item.text for item in items)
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
    assert filt == {"escuela": "arcano"}

    # Ranking with canonical sort_by puts Cataclismo ahead of Truco; legacy headers no longer auto-map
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
    assert [r["nombre"] for r in rows_legacy_alias] == ["Afiladura mágica", "Meteoro", "Bola de fuego"]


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

    # Unregistered magic school fails closed in count_catalog_stats
    raw_unreg, ev_unreg = await tool.execute(
        "count_catalog_stats",
        {"collection": "spells", "filters": {"Escuela": "Inexistente"}},
    )
    data_unreg = json.loads(raw_unreg)
    assert data_unreg["error"] == "unregistered_magic_type"
    assert data_unreg["total_count"] == 0
    assert ev_unreg == []

    # Zero-match query with valid registered filters
    raw_zero, _ = await tool.execute(
        "count_catalog_stats",
        {
            "collection": "spells",
            "filters": {"Escuela": "Luz Sagrada", "Tipo de hechizo": "Cataclismo"},
        },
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
    assert filt == {"escuela": "arcano"}

    # Legacy multi-word capitalized label still resolves cleanly
    status_legacy, filt_legacy = resolve_requested_magic_school(
        "Listame 5 hechizos de la escuela arcana que sean de 1 ranura de hechizo",
        ["Magia Arcana", "Magia Vil"],
    )
    assert status_legacy == "registered"
    assert filt_legacy == {"escuela": "Magia Arcana"}

    # Explicit "escuela de <school>" syntax also resolves
    status_de, filt_de = resolve_requested_magic_school(
        "Busca el hechizo de la escuela de sombra",
        ["arcano", "sombra"],
    )
    assert status_de == "registered"
    assert filt_de == {"escuela": "sombra"}

    # Explicit unregistered school still fails closed (plural and singular with "escuela")
    for unknown_q in (
        "Listame 5 hechizos de la escuela cronomancia",
        "Busca el hechizo de la escuela cronomancia",
    ):
        u_status, u_filt = resolve_requested_magic_school(unknown_q, ["arcano", "sombra", "vil"])
        assert u_status == "unregistered", f"Expected unregistered for {unknown_q}"
        assert u_filt is None



# ---------------------------------------------------------------------------
# US5 Regression Tests: Canonical CSV Normalization & False-Positive Prevention
# ---------------------------------------------------------------------------


def test_us5_no_legacy_headers_in_prompts_or_tool_schemas() -> None:
    """SC-005: Prompts and tool schemas must contain zero active legacy headers."""
    from dmai_agent.tools.csv_mongo_tool import (
        CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT,
        CSV_TOOL_PLANNER_SYSTEM_PROMPT,
    )

    legacy_headers = ("Tipo de hechizo", "Maná", "Ranuras de hechizo")
    schema_blob = json.dumps(MongoCsvTool.get_tool_definitions(), ensure_ascii=False)
    for surface_name, text in (
        ("planner_prompt", CSV_TOOL_PLANNER_SYSTEM_PROMPT),
        ("json_fallback_prompt", CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT),
        ("tool_definitions", schema_blob),
    ):
        for header in legacy_headers:
            assert header not in text, f"Legacy header '{header}' leaked into {surface_name}"


@pytest.mark.asyncio
async def test_us5_strict_invalid_column_rejection_for_legacy_and_reserved_keys(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    """Legacy column names and _/$-prefixed keys must fail with invalid_column."""
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="spells.csv",
        raw_text=(
            "id,nombre,escuela,tipo_hechizo,coste_recurso,ranuras_hechizo,es_sanacion,etiquetas\n"
            "spell:luz_sagrada:destello,Destello,luz_sagrada,basico,1,1,true,luz|curacion\n"
        ),
    )
    tool = MongoCsvTool(store=store)

    for bad_col in ("Tipo de hechizo", "Maná", "Ranuras de hechizo", "_doc_id", "$where"):
        q_raw, q_ev = await tool.execute(
            "query_csv_collection",
            {"collection": "spells", "filters": {bad_col: "1"}},
        )
        q_data = json.loads(q_raw)
        assert q_data["error"] == "invalid_column", f"Expected invalid_column for {bad_col}"
        assert bad_col in q_data["rejected_columns"]
        assert q_ev == []

        s_raw, s_ev = await tool.execute(
            "count_catalog_stats",
            {"collection": "spells", "filters": {bad_col: "1"}},
        )
        s_data = json.loads(s_raw)
        assert s_data["error"] == "invalid_column", f"Expected invalid_column in stats for {bad_col}"
        assert s_ev == []


@pytest.mark.asyncio
async def test_us5_exact_matching_numeric_boolean_categorical_and_multivalue_tokens(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    """SC-006: Prevent substring false positives on exact and delimited multivalue columns."""
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="spells.csv",
        raw_text=(
            "id,nombre,escuela,tipo_hechizo,coste_recurso,ranuras_hechizo,es_sanacion,etiquetas\n"
            "spell:luz_sagrada:a,Toque de Luz,luz_sagrada,truco,1,1,true,luz|curacion\n"
            "spell:luz_sagrada:b,Pilar Solar,luz_sagrada,cataclismo,10,4,false,luz_radiante|fuego\n"
            "spell:sombras:c,Dolor,sombras,basico,11,2,false,sombra|dot\n"
            "spell:sombras:d,Plaga,sombras,potente,12,3,false,sombras|area\n"
        ),
    )
    await store.import_csv_text(
        filename="rasgos_positivos.csv",
        raw_text=(
            "id,nombre,polaridad,niveles_max,incompatible_ids\n"
            "trait:pos:agil,Ágil,positivo,3,trait:neg:torpe;trait:neg:lento\n"
            "trait:pos:rapido,Rápido,positivo,,trait:neg:lento_extremo\n"
        ),
    )
    tool = MongoCsvTool(store=store)

    # Numeric exact match: "1" must NOT match "10", "11", or "12"
    raw_cost1, _ = await tool.execute(
        "query_csv_collection",
        {"collection": "spells", "filters": {"coste_recurso": "1"}},
    )
    data_cost1 = json.loads(raw_cost1)
    assert [r["nombre"] for r in data_cost1["rows"]] == ["Toque de Luz"]

    # Boolean exact match
    raw_heal, _ = await tool.execute(
        "query_csv_collection",
        {"collection": "spells", "filters": {"es_sanacion": "true"}},
    )
    assert [r["nombre"] for r in json.loads(raw_heal)["rows"]] == ["Toque de Luz"]

    # Multivalue token match on pipe-delimited 'etiquetas': "luz" must NOT match "luz_radiante"
    raw_tag_luz, _ = await tool.execute(
        "query_csv_collection",
        {"collection": "spells", "filters": {"etiquetas": "luz"}},
    )
    assert [r["nombre"] for r in json.loads(raw_tag_luz)["rows"]] == ["Toque de Luz"]

    # Multivalue token match on semicolon-delimited 'incompatible_ids':
    # "trait:neg:lento" must NOT match "trait:neg:lento_extremo"
    raw_inc, _ = await tool.execute(
        "query_csv_collection",
        {"collection": "rasgos", "filters": {"incompatible_ids": "trait:neg:lento"}},
    )
    assert [r["nombre"] for r in json.loads(raw_inc)["rows"]] == ["Ágil"]

    # Empty niveles_max preserved as "(sin especificar)" in count_catalog_stats breakdown
    raw_stats, _ = await tool.execute(
        "count_catalog_stats",
        {"collection": "rasgos", "group_by_column": "niveles_max"},
    )
    stats_data = json.loads(raw_stats)
    assert stats_data["total_count"] == 2
    assert stats_data["breakdown"] == {"(sin especificar)": 1, "3": 1}

    # Canonical snake_case alias convergence for escuela ("luz" -> luz_sagrada, "sombra" -> sombras)
    raw_alias_luz, _ = await tool.execute(
        "query_csv_collection",
        {"collection": "spells", "filters": {"escuela": "luz"}},
    )
    assert len(json.loads(raw_alias_luz)["rows"]) == 2
    raw_alias_sombra, _ = await tool.execute(
        "query_csv_collection",
        {"collection": "spells", "filters": {"escuela": "sombra"}},
    )
    assert len(json.loads(raw_alias_sombra)["rows"]) == 2


@pytest.mark.asyncio
async def test_us5_runes_escuela_vs_dominio_and_elemental_hint(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    """SC-007: runes accepts agua/aire/fuego/tierra on escuela and elemental on dominio; rejects escuela=elemental."""
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="runes.csv",
        raw_text=(
            "id,nombre,escuela,dominio,tipo,utilidad,es_sanacion,recurso\n"
            "rune:fuego:ignis,Runa de Ignis,fuego,elemental,activa,ofensiva,false,mana\n"
            "rune:agua:marea,Runa de Marea,agua,elemental,trampa,control,false,mana\n"
            "rune:aire:brisa,Runa de Brisa,aire,elemental,activa,movilidad,false,mana\n"
            "rune:tierra:roca,Runa de Roca,tierra,elemental,activa,defensiva,false,mana\n"
            "rune:arcano:sello,Sello Arcano,arcano,arcano,activa,utilidad,false,mana\n"
        ),
    )
    tool = MongoCsvTool(store=store)

    for elem in ("agua", "aire", "fuego", "tierra"):
        raw_ok, _ = await tool.execute(
            "query_csv_collection",
            {"collection": "runes", "filters": {"escuela": elem}},
        )
        data_ok = json.loads(raw_ok)
        assert data_ok["total_returned"] == 1
        assert data_ok["rows"][0]["escuela"] == elem

    # dominio="elemental" returns all 4 elemental runes
    raw_dom, _ = await tool.execute(
        "query_csv_collection",
        {"collection": "runes", "filters": {"dominio": "elemental"}},
    )
    assert json.loads(raw_dom)["total_returned"] == 4

    # escuela="elemental" on runes fails closed with hint pointing to 'dominio'
    raw_err, ev_err = await tool.execute(
        "query_csv_collection",
        {"collection": "runes", "filters": {"escuela": "elemental"}},
    )
    err_data = json.loads(raw_err)
    assert err_data["error"] == "unregistered_magic_type"
    assert "dominio" in err_data["details"].lower()
    assert ev_err == []

    # count_catalog_stats shares validation for runes.escuela / runes.dominio
    raw_stats_ok, _ = await tool.execute(
        "count_catalog_stats",
        {"collection": "runes", "filters": {"dominio": "elemental"}},
    )
    stats_ok = json.loads(raw_stats_ok)
    assert stats_ok["error"] is None
    assert stats_ok["total_count"] == 4

    raw_stats_err, ev_stats_err = await tool.execute(
        "count_catalog_stats",
        {"collection": "runes", "filters": {"escuela": "elemental"}},
    )
    stats_err = json.loads(raw_stats_err)
    assert stats_err["error"] == "unregistered_magic_type"
    assert "dominio" in stats_err["details"].lower()
    assert stats_err["total_count"] == 0
    assert ev_stats_err == []


@pytest.mark.asyncio
async def test_us5_superseded_catalogs_excluded_and_draft_catalog_gated(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    """SC-008: magic_runes/catalogo_runas_magicas excluded; heroics_examples draft gated by include_draft."""
    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="runes.csv",
        raw_text="id,nombre,escuela,dominio\nrune:fuego:a,Ignis,fuego,elemental\n",
    )
    await store.import_csv_text(
        filename="heroics-examples.csv",
        raw_text=(
            "id,nombre,personaje,tipo,iconos_trp3\n"
            "hero:1,Salto Heroico,Alden,activa,ability_leap;spell_fire\n"
        ),
        manifest_entry={"doc_id": "heroics_examples", "status": "draft", "version": "1.0"},
    )
    # Simulate leftover superseded metadata entry in MongoDB
    await store.metadata_col.insert_one(
        {
            "doc_id": "catalogo_runas_magicas",
            "collection_name": "catalogo_runas_magicas",
            "filename": "catalogo_runas_magicas.csv",
            "columns": ["nombre"],
            "row_count": 10,
            "status": "superseded",
        }
    )

    tool = MongoCsvTool(store=store)

    # Excluded from listings
    list_raw, _ = await tool.execute("list_csv_collections", {})
    listed_names = {c["collection_name"] for c in json.loads(list_raw)["collections"]}
    assert "runes" in listed_names
    assert "magic_runes" not in listed_names
    assert "catalogo_runas_magicas" not in listed_names

    # Direct queries return collection_not_found
    for old_id in ("magic_runes", "catalogo_runas_magicas"):
        raw_old, _ = await tool.execute("query_csv_collection", {"collection": old_id})
        data_old = json.loads(raw_old)
        assert data_old["error"] == "collection_not_found"
        assert "runes" in data_old["available_collections"]

    # Draft catalog returns 0 rows / total_count=0 with catalog_status="draft" by default
    draft_q_raw, _ = await tool.execute("query_csv_collection", {"collection": "heroics_examples"})
    draft_q = json.loads(draft_q_raw)
    assert draft_q["error"] is None
    assert draft_q["catalog_status"] == "draft"
    assert draft_q["total_returned"] == 0
    assert draft_q["rows"] == []
    assert "draft" in draft_q["message"].lower()

    draft_s_raw, _ = await tool.execute("count_catalog_stats", {"collection": "heroics_examples"})
    draft_s = json.loads(draft_s_raw)
    assert draft_s["error"] is None
    assert draft_s["catalog_status"] == "draft"
    assert draft_s["total_count"] == 0
    assert "draft" in draft_s["message"].lower()

    # Opt-in include_draft=True returns draft rows and matches whole ';' token in iconos_trp3
    optin_raw, _ = await tool.execute(
        "query_csv_collection",
        {
            "collection": "heroics_examples",
            "filters": {"iconos_trp3": "ability_leap"},
            "include_draft": True,
        },
    )
    optin = json.loads(optin_raw)
    assert optin["total_returned"] == 1
    assert optin["rows"][0]["nombre"] == "Salto Heroico"

    optin_stats_raw, _ = await tool.execute(
        "count_catalog_stats",
        {"collection": "heroics_examples", "include_draft": True},
    )
    assert json.loads(optin_stats_raw)["total_count"] == 1


@pytest.mark.asyncio
async def test_us5_convergence_rune_validation_signals_and_canonical_defaults(
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    """T042–T044: rune-targeted pre-checks, canonical planner keywords, and lowercase 'escuela'."""
    for kw_query in (
        "¿Qué runas de fuego hay?",
        "Muéstrame las runas del dominio elemental",
        "Lista habilidades de fuerza",
        "¿Qué rasgos negativos existen?",
        "¿Hay aptitudes heroicas de ejemplo?",
        "Dame los ejemplos heroicos",
    ):
        assert MongoCsvTool._has_csv_planner_signal(kw_query) is True, f"Missing signal for: {kw_query}"

    store = CsvCatalogStore(client=fake_mongo_client, db_name="dmai_test")
    await store.import_csv_text(
        filename="spells.csv",
        raw_text=(
            "id,nombre,escuela,tipo_hechizo\n"
            "s1,Descarga Arcana,arcano,basico\n"
        ),
    )
    await store.import_csv_text(
        filename="runes.csv",
        raw_text=(
            "id,nombre,escuela,dominio,tipo\n"
            "r1,Runa de Llama,fuego,elemental,inmediata\n"
            "r2,Runa de Agua,agua,elemental,aura\n"
        ),
    )
    tool = MongoCsvTool(store=store)

    class _NoopLLM:
        supports_tools = False

        async def generate(self, system_prompt: str, user_prompt: str, **kwargs: Any) -> str:
            return '{"tool_calls": []}'

    # Rune queries with rune school (fuego) and rune domain (elemental) must NOT fail as unregistered
    _, status_fuego = await tool.resolve_query_with_status(_NoopLLM(), "Muéstrame runas de fuego")
    assert status_fuego is None

    _, status_elem = await tool.resolve_query_with_status(_NoopLLM(), "¿Qué runas elementales existen?")
    assert status_elem is None

    # T046: "runas de dominio elemental" resolves against runes.dominio instead of failing closed
    from dmai_agent.tools.csv_mongo_tool import resolve_requested_magic_school

    dom_status, dom_filter = resolve_requested_magic_school(
        "runas de dominio elemental",
        ["fuego", "agua", "elemental"],
    )
    assert dom_status == "registered"
    assert dom_filter == {"dominio": "elemental"}

    _, status_dom_phrase = await tool.resolve_query_with_status(
        _NoopLLM(), "Muéstrame las runas de dominio elemental"
    )
    assert status_dom_phrase is None

    bad_dom_status, bad_dom_filter = resolve_requested_magic_school(
        "runas de dominio inexistente",
        ["fuego", "agua", "elemental"],
    )
    assert bad_dom_status == "unregistered"
    assert bad_dom_filter is None

    # Truly unregistered rune magic type fails closed
    _, status_unknown = await tool.resolve_query_with_status(_NoopLLM(), "Lista runas de cronomancia")
    assert status_unknown == "unregistered_magic_type"

    # Canonical lowercase 'escuela' default when importing spell CSV without an escuela column
    meta_no_escuela = await store.import_csv_text(
        filename="hechizos_arcano_min.csv",
        raw_text="nombre,coste_recurso\nChispa Arcana,2\n",
    )
    assert "escuela" in meta_no_escuela["columns"]
    assert "Escuela" not in meta_no_escuela["columns"]

