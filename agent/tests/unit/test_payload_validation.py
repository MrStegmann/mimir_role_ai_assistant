"""Unit tests for metadata assignment and strict payload validation (User Story 2 - T011)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from dmai_agent.rag.chunkers import chunk_manual_directory
from dmai_agent.rag.metadata import (
    build_validated_payload,
    format_fuente,
    infer_categoria,
    infer_nivel_rango,
    infer_tipo,
)
from dmai_agent.rag.schemas import VALID_CATEGORIAS, VALID_TIPOS, ChunkPayload


def test_deterministic_metadata_inference_and_fallbacks() -> None:
    assert infer_tipo("arcane_spells") == "hechizo"
    assert infer_categoria("arcane_spells") == "magia_arcana"

    assert infer_tipo("rasgos_positivos") == "rasgo"
    assert infer_categoria("rasgos_positivos") == "rasgos"

    assert infer_tipo("heroics_examples") == "heroica"
    assert infer_categoria("heroics_examples") == "aptitudes_heroicas"

    assert infer_tipo("sistema_de_profesiones_v1_0") == "profesion"
    assert infer_categoria("sistema_de_profesiones_v1_0") == "profesiones"

    assert infer_tipo("gu_a_de_armaduras_y_escudos_v1_0") == "equipo"
    assert infer_categoria("gu_a_de_armaduras_y_escudos_v1_0") == "equipo"

    assert infer_tipo("dex_skills") == "habilidad"
    assert infer_categoria("dex_skills") == "habilidades"

    # Unknown document falls back to "regla" and "general"
    assert infer_tipo("documento_desconocido_xyz") == "regla"
    assert infer_categoria("documento_desconocido_xyz") == "general"

    # Nivel/rango inference with "general" fallback
    assert infer_nivel_rango(row={"Tipo de hechizo": "Cataclismo"}) == "Cataclismo"
    assert infer_nivel_rango(row={"Niveles": "3 niveles"}) == "3 niveles"
    assert infer_nivel_rango(section_path="1. Iniciativa", text="Regla general de combate.") == "general"
    assert format_fuente("arcane_spells.csv", "Fila 3 (Bola de fuego)") == "arcane_spells.csv :: Fila 3 (Bola de fuego)"


def test_payload_validation_rejects_empty_fields_and_invalid_tipo() -> None:
    with pytest.raises(ValidationError):
        ChunkPayload(
            doc_id="",
            tipo="hechizo",
            categoria="magia_arcana",
            nivel_rango="Básico",
            fuente="arcane_spells.csv :: Fila 4",
        )

    with pytest.raises(ValidationError):
        ChunkPayload(
            doc_id="arcane_spells",
            tipo="hechizo",
            categoria="magia_arcana",
            nivel_rango="   ",
            fuente="arcane_spells.csv :: Fila 4",
        )

    with pytest.raises(ValidationError):
        ChunkPayload(
            doc_id="arcane_spells",
            tipo="monstruo_invalido",  # type: ignore[arg-type]
            categoria="magia_arcana",
            nivel_rango="Básico",
            fuente="arcane_spells.csv :: Fila 4",
        )

    with pytest.raises(ValidationError):
        build_validated_payload(
            doc_id="Invalid-Doc-ID!",
            tipo="regla",
            categoria="combate",
            nivel_rango="general",
            fuente="file.md :: Sec",
        )


def test_100_percent_manual_corpus_metadata_compliance(manual_dir: Path) -> None:
    corpus = chunk_manual_directory(manual_dir)
    expected_rag_files = len(list(manual_dir.glob("*.md"))) + len(list(manual_dir.glob("*.txt")))
    assert len(corpus) == expected_rag_files
    assert expected_rag_files > 0

    total_chunks = 0
    seen_tipos: set[str] = set()
    seen_categorias: set[str] = set()

    for doc_id, chunks in corpus.items():
        assert len(chunks) > 0, f"Document {doc_id} produced 0 chunks"
        for chunk in chunks:
            total_chunks += 1
            p = chunk.payload
            assert p.doc_id == doc_id
            assert p.tipo in VALID_TIPOS
            assert p.categoria in VALID_CATEGORIAS
            assert p.nivel_rango.strip() != ""
            assert "::" in p.fuente
            assert not p.fuente.lower().startswith(f"{doc_id}.csv")
            seen_tipos.add(p.tipo)
            seen_categorias.add(p.categoria)

    assert total_chunks > 100
    assert len(seen_tipos) >= 4
    assert len(seen_categorias) >= 12


def test_updated_metadata_mappings_and_version_status_defaults() -> None:
    from dmai_agent.rag.metadata import infer_version

    assert infer_tipo("hechizos_de_elune") == "hechizo"
    assert infer_categoria("hechizos_de_elune") == "elune"

    assert infer_tipo("hechizos_de_nigromancia") == "hechizo"
    assert infer_categoria("hechizos_de_nigromancia") == "nigromancia"

    assert infer_categoria("gu_a_de_creaci_n_y_balance_de_hechizos_v1_0") == "reglas_sistema"

    assert infer_version("gu_a_oficial_para_usuarios_de_la_luz_sagrada_v2_0") == "v2.0"
    assert infer_version("gu_a_oficial_de_combate_v1_0") == "v1.0"

    default_payload = ChunkPayload(
        doc_id="hechizos_de_elune",
        tipo="hechizo",
        categoria="elune",
        nivel_rango="Básico",
        fuente="hechizos_de_elune.csv :: Fila 2",
    )
    assert default_payload.version == "v1.0"
    assert default_payload.status == "oficial"

    v2_payload = build_validated_payload(
        doc_id="gu_a_oficial_para_usuarios_de_la_luz_sagrada_v2_0",
        tipo="clase",
        categoria="luz_sagrada",
        nivel_rango="general",
        fuente="gu_a_oficial_para_usuarios_de_la_luz_sagrada_v2_0.md :: Luz Sagrada",
        version="v2.0",
        status="oficial",
    )
    assert v2_payload.version == "v2.0"
    assert v2_payload.status == "oficial"


def test_magia_vil_and_no_chi_substring_collision(manual_dir: Path) -> None:
    import csv
    from dmai_agent.rag.chunkers import normalize_doc_id

    # Exact doc mappings for Magia Vil
    assert infer_tipo("hechizos_vil") == "hechizo"
    assert infer_categoria("hechizos_vil") == "magia_vil"
    assert infer_tipo("gu_a_oficial_para_usuarios_de_magia_vil_v1_0") == "clase"
    assert infer_categoria("gu_a_oficial_para_usuarios_de_magia_vil_v1_0") == "magia_vil"

    # Synthetic spell CSV must NEVER collide with "chi" inside "hechizos"
    assert infer_categoria("hechizos_de_sangre") == "general"
    assert infer_categoria("hechizos_de_cronomancia", row={"Nombre": "Acelerar", "Tipo": "Cronomancia"}) == "general"
    assert infer_categoria("archivo_secreto") == "general"
    assert infer_categoria("chispa_arcana") == "magia_arcana"

    # All spell CSVs in docs/manual/ must classify as hechizo with expected school category
    expected_spell_csv_categories = {
        "arcane_spells": "magia_arcana",
        "elemental_spells": "elemental",
        "grimorio_de_hechizos_de_elune": "elune",
        "hechizos_de_chi": "chi",
        "hechizos_de_elune": "elune",
        "hechizos_de_nigromancia": "nigromancia",
        "hechizos_vil": "magia_vil",
        "holy_light_spells": "luz_sagrada",
        "nature_spells": "naturaleza",
        "shadow_spells": "sombras",
    }
    for csv_path in sorted(manual_dir.glob("*.csv")):
        doc_id = normalize_doc_id(csv_path.name)
        if doc_id not in expected_spell_csv_categories:
            continue
        with csv_path.open(encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            sample_row = next(reader, None)
        assert infer_tipo(doc_id, row=sample_row) == "hechizo", f"{csv_path.name} tipo mismatch"
        assert (
            infer_categoria(doc_id, row=sample_row) == expected_spell_csv_categories[doc_id]
        ), f"{csv_path.name} categoria mismatch"
