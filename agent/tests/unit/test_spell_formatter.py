"""Unit tests for deterministic spell formatting and spell CSV integrity."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from dmai_agent.graph.spell_formatter import (
    has_spell_intent,
    try_format_spell_response,
)
from dmai_agent.rag.schemas import ChunkPayload, SearchResult


def _make_csv_spell(chunk_id: str, nombre: str) -> SearchResult:
    return SearchResult(
        chunk_id=f"mongodb_csv_spells:{chunk_id}",
        text=(
            f"Nombre: {nombre} | Tipo: Elemental | Tipo de hechizo: Rápido | "
            f"Utilidad: Defensiva | Espíritu: 3 | Acciones: 1 | Efecto: Escudo"
        ),
        score=0.6,
        payload=ChunkPayload(
            doc_id="elemental_spells",
            tipo="hechizo",
            categoria="elemental",
            nivel_rango="general",
            fuente=f"elemental_spells.csv :: {nombre}",
        ),
    )


def _make_qdrant_rule(chunk_id: str, text: str) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        text=text,
        score=0.82,
        payload=ChunkPayload(
            doc_id="manual_combate",
            tipo="regla",
            categoria="combate",
            nivel_rango="general",
            fuente=f"manual_combate.md :: {chunk_id}",
        ),
    )


def test_has_spell_intent_detects_explicit_keywords() -> None:
    assert has_spell_intent("¿Qué hechizos de fuego existen?") is True
    assert has_spell_intent("Muéstrame conjuros de escudo") is True
    assert has_spell_intent("¿Cuál es el mejor truco elemental?") is True
    assert has_spell_intent("¿Cómo funciona el bloqueo con escudo?") is False
    assert has_spell_intent("¿Se rompe el estado Aturdido al recibir daño directo?") is False


def test_try_format_spell_response_returns_none_for_mixed_rules_and_csv_without_intent() -> None:
    docs = [
        _make_csv_spell("1", "Escudo de Relámpagos"),
        _make_csv_spell("2", "Escudo de Tierra"),
        _make_qdrant_rule("combate-escudo", "El escudo absorbe el daño tras restar su Red. Física."),
    ]
    result = try_format_spell_response(
        "Si fallo Defensa Robusta bloqueando con escudo, ¿qué ocurre?",
        docs,
    )
    assert result is None


def test_try_format_spell_response_formats_when_all_docs_are_csv_spells() -> None:
    single = [_make_csv_spell("1", "Escudo de Tierra")]
    formatted_single = try_format_spell_response("Escudo de Tierra", single)
    assert formatted_single is not None
    assert "### Escudo de Tierra" in formatted_single

    multiple = [_make_csv_spell("1", "Escudo de Tierra"), _make_csv_spell("2", "Escudo de Relámpagos")]
    formatted_list = try_format_spell_response("hechizos de escudo", multiple)
    assert formatted_list is not None
    assert "Aquí tienes los hechizos encontrados en el manual según tu consulta:" in formatted_list


def test_try_format_spell_response_formats_mixed_when_query_has_spell_intent() -> None:
    docs = [
        _make_csv_spell("1", "Escudo de Tierra"),
        _make_csv_spell("2", "Escudo de Relámpagos"),
        _make_qdrant_rule("combate-escudo", "Texto auxiliar del manual."),
    ]
    result = try_format_spell_response("¿Qué hechizos de escudo existen?", docs)
    assert result is not None
    assert "Aquí tienes los hechizos encontrados en el manual según tu consulta:" in result


def test_try_format_spell_response_returns_none_for_analytical_and_rules_queries_even_when_all_csv() -> None:
    single = [_make_csv_spell("1", "Escudo de Tierra")]
    q1 = (
        "¿Qué ocurre con el tiempo de reutilización (CD) de un hechizo defensivo "
        "si se emplea en defensa y la tirada defensiva falla?"
    )
    assert try_format_spell_response(q1, single) is None

    ten_spells = [_make_csv_spell(str(i), f"Hechizo de Luz {i}") for i in range(10)]
    q2 = (
        "En el catálogo de Luz Sagrada, ¿qué característica distingue a "
        "Imposición de Manos respecto a una curación convencional?"
    )
    assert try_format_spell_response(q2, ten_spells) is None


@pytest.mark.parametrize("filename", ["elemental_spells.csv", "hechizos_de_chi.csv"])
def test_repaired_spell_csvs_have_consistent_column_counts(manual_dir: Path, filename: str) -> None:
    csv_path = manual_dir / filename
    with csv_path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))
    assert len(rows) > 1
    header_len = len(rows[0])
    bad_rows = [
        (line_no, len(row))
        for line_no, row in enumerate(rows[1:], start=2)
        if len(row) != header_len
    ]
    assert bad_rows == [], f"{filename} has malformed rows: {bad_rows}"
