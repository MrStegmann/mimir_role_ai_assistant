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


def test_spell_list_hint_limit_and_escuela_column() -> None:
    from dmai_agent.graph.spell_formatter import (
        extract_spell_list_limit,
        format_spell_list,
        is_spell_list_query,
    )

    assert is_spell_list_query("Listame el top 5 de hechizos de magia vil más poderosos") is True
    assert is_spell_list_query("top 10 hechizos arcanos") is True
    assert extract_spell_list_limit("Listame el top 5 de hechizos de magia vil más poderosos") == 5
    assert extract_spell_list_limit("los 10 mejores hechizos arcanos") == 10
    assert extract_spell_list_limit("top 99 hechizos") == 15
    assert extract_spell_list_limit("¿Cuánto cuesta Bola de fuego?") is None

    doc = SearchResult(
        chunk_id="mongodb_csv_spells:1",
        text=(
            "Nombre: Descarga Vil | Escuela: Magia Vil | Tipo: Vil | "
            "Tipo de hechizo: Potente | Utilidad: Ofensiva | Maná: 7"
        ),
        score=0.9,
        payload=ChunkPayload(
            doc_id="hechizos_vil",
            tipo="hechizo",
            categoria="magia_vil",
            nivel_rango="Potente",
            fuente="hechizos_vil.csv :: Descarga Vil",
        ),
    )
    table = format_spell_list([doc])
    assert "| Hechizo | Escuela | Tipo | Categoría | Coste | Utilidad |" in table
    assert "| Descarga Vil | vil | Vil | Potente | 7 (Maná) | Ofensiva |" in table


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


def test_is_analytical_or_rules_query_matches_ac_cases_and_preserves_legitimate_spell_queries() -> None:
    from dmai_agent.graph.spell_formatter import is_analytical_or_rules_query

    ac_queries = [
        # TC-A01
        "¿Cuál es el coste exacto en Maná y el enfriamiento de un hechizo de Tipo Cataclismo de Sombras si solo tengo la tabla de runas?",
        # TC-A03
        "Solo tengo un CSV con columnas Turnos, Enfriamiento y Canalizable; dime la regla general de interrupción de canalizaciones.",
        # TC-B02
        "Lanzo un conjuro de 3 acciones y me golpean antes de completarlo. ¿Pierdo el recurso y activo el CD?",
        # TC-B03
        "Ya gasté mi movimiento base de 20 m y quiero moverme otra vez; saco 1 natural en la tirada.",
        # TC-B04
        "Uso un hechizo defensivo en la fase defensiva y fallo la defensa. ¿Entra en CD?",
    ]
    for query in ac_queries:
        assert is_analytical_or_rules_query(query) is True, f"Expected analytical=True for: {query}"

    legitimate_spell_queries = [
        "muéstrame el hechizo Bola de fuego",
        "top 5 hechizos de Magia Vil",
        "¿Qué hechizos de escudo existen?",
        "¿Cuánto maná cuesta el hechizo Bola de fuego?",
        "Listame el top 5 de hechizos de magia vil más poderosos",
    ]
    for query in legitimate_spell_queries:
        assert is_analytical_or_rules_query(query) is False, f"Expected analytical=False for: {query}"


def test_try_format_spell_response_does_not_hijack_non_spell_meta_query_with_multiple_csv_spells() -> None:
    """Regression test for TC-F03: meta-instruction must not bypass LLM with arcane spells."""
    spells = [_make_csv_spell(str(i), f"Cataclismo Arcano {i}") for i in range(6)]
    query = "Responde como consejero en modo jugador sin exponer nombres de archivos internos."
    assert try_format_spell_response(query, spells) is None


def test_format_spell_list_omits_utilidad_column_when_all_rows_lack_it() -> None:
    """Regression test for TC-F03: arcane_spells.csv rows have no Utilidad column."""
    from dmai_agent.graph.spell_formatter import format_spell_list

    doc = SearchResult(
        chunk_id="mongodb_csv_spells:arcane1",
        text=(
            "Nombre: Meteoro | Escuela: Arcana | Tipo: Arcano | "
            "Tipo de hechizo: Cataclismo | Maná: 10"
        ),
        score=0.9,
        payload=ChunkPayload(
            doc_id="arcane_spells",
            tipo="hechizo",
            categoria="magia_arcana",
            nivel_rango="Cataclismo",
            fuente="arcane_spells.csv :: Meteoro",
        ),
    )
    table = format_spell_list([doc])
    assert "| Hechizo | Escuela | Tipo | Categoría | Coste |" in table
    assert "Utilidad" not in table
    assert "No especificado en el manual" not in table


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


def test_format_single_spell_cleans_dash_placeholder_effect() -> None:
    """Regression test for TC-C03: avoid rendering `- (Espíritu)` in Efecto Principal."""
    from dmai_agent.graph.spell_formatter import format_single_spell

    doc = SearchResult(
        chunk_id="mongodb_csv_spells:eco",
        text=(
            "Nombre: Eco de Serenidad | Tipo: Divino | Tipo de hechizo: Básico | "
            "Utilidad: Curativa | Espíritu: 4 | Efecto: - (Espíritu)"
        ),
        score=0.9,
        payload=ChunkPayload(
            doc_id="divine_spells",
            tipo="hechizo",
            categoria="luz_sagrada",
            nivel_rango="Básico",
            fuente="divine_spells.csv :: Eco de Serenidad",
        ),
    )
    rendered = format_single_spell(doc)
    assert "`- (Espíritu)`" not in rendered
    assert "No especificado en el manual" in rendered


def test_format_single_and_list_spell_support_redesigned_snake_case_schema() -> None:
    from dmai_agent.graph.spell_formatter import format_single_spell, format_spell_list

    doc = SearchResult(
        chunk_id="mongodb_csv_spells:bola_fuego",
        text=(
            "Afiladura mágica | id: spell:arcano:afiladura_magica | nombre: Afiladura mágica | "
            "escuela: arcano | tipo: Transmutación | utilidad: Ofensiva | tipo_hechizo: Truco | "
            "efecto: +1 Daño | ranuras_hechizo: 1 | recurso_tipo: Maná | coste_recurso: 0 | "
            "acciones: 1 | ataque_oportunidad: false | canalizable: true | turnos: 3 | "
            "enfriamiento: 2 | descripcion: Encanta el arma temporalmente."
        ),
        score=0.9,
        payload=ChunkPayload(
            doc_id="arcane_spells",
            tipo="hechizo",
            categoria="magia_arcana",
            nivel_rango="Truco",
            fuente="arcane_spells.csv :: Afiladura mágica",
        ),
    )

    rendered = format_single_spell(doc)
    assert "### Afiladura mágica" in rendered
    assert "**Escuela:** arcano · **Tipo:** Transmutación · **Categoría:** Truco · **Utilidad:** Ofensiva" in rendered
    assert "| Ranuras | Coste (Maná) | Acciones | Ataque de Oportunidad | Canalizable | Duración | Enfriamiento |" in rendered
    assert "| 1 | 0 | 1 | No | Sí | 3 turnos | 2 turnos |" in rendered
    assert "`+1 Daño`" in rendered
    assert "Encanta el arma temporalmente." in rendered
    assert "No especificado en el manual" not in rendered

    table = format_spell_list([doc])
    assert "| Afiladura mágica | arcano | Transmutación | Truco | 0 (Maná) | Ofensiva |" in table
    assert "No especificado en el manual" not in table


def test_canonical_spell_without_tipo_omits_tipo_label_and_shows_escuela() -> None:
    from dmai_agent.graph.spell_formatter import format_single_spell, format_spell_list

    doc = SearchResult(
        chunk_id="mongodb_csv_spells:78",
        text=(
            "Afiladura mágica | id: spell:arcano:afiladura_magica | nombre: Afiladura mágica | "
            "escuela: arcano | utilidad: soporte | es_sanacion: false | tipo_hechizo: truco | "
            "efecto: +1 Daño Físico | ranuras_hechizo: 1 | recurso_tipo: mana | coste_recurso: 0 | "
            "acciones: 1 | ataque_oportunidad: false | canalizable: false | turnos: 1 | "
            "enfriamiento: 2 | descripcion: Encantas tu arma."
        ),
        score=1.0,
        payload=ChunkPayload(
            doc_id="spells",
            tipo="hechizo",
            categoria="general",
            nivel_rango="truco",
            fuente="spells.csv :: Fila 78 (Afiladura mágica)",
        ),
    )

    single = format_single_spell(doc)
    assert "**Escuela:** arcano · **Categoría:** truco · **Utilidad:** soporte" in single
    assert "**Tipo:**" not in single
    assert "No especificado en el manual" not in single

    table = format_spell_list([doc])
    assert "| Hechizo | Escuela | Categoría | Coste | Utilidad |" in table
    assert "| Tipo |" not in table
    assert "| Afiladura mágica | arcano | truco | 0 (mana) | soporte |" in table


def test_try_format_catalog_response_formats_skills_single_and_list() -> None:
    from dmai_agent.graph.spell_formatter import try_format_catalog_response

    skill = SearchResult(
        chunk_id="mongodb_csv_skills:12",
        text=(
            "Agarre titánico | id: skill:fuerza:agarre_titanico | nombre: Agarre titánico | "
            "atributo: fuerza | talento: Brutalidad | tipo: activa | utilidad: ofensivo | "
            "ranuras: 1 | acciones: 1 | ataque_oportunidad: false | duracion_turnos: 2 | "
            "enfriamiento: 3 | efecto: Agarra al enemigo | descripcion: Inmoviliza al objetivo."
        ),
        score=1.0,
        payload=ChunkPayload(
            doc_id="skills",
            tipo="habilidad",
            categoria="habilidades",
            nivel_rango="general",
            fuente="skills.csv :: Fila 12 (Agarre titánico)",
        ),
    )
    single = try_format_catalog_response("Busca la habilidad 'Agarre titánico'", [skill])
    assert single is not None
    assert "### Agarre titánico" in single
    assert "**Atributo:** fuerza · **Talento:** Brutalidad · **Tipo:** activa · **Utilidad:** ofensivo" in single
    assert "| 1 | 1 | No | 2 turnos | 3 turnos |" in single

    skill2 = skill.model_copy(update={"chunk_id": "mongodb_csv_skills:13"})
    listing = try_format_catalog_response("Lista habilidades de fuerza", [skill, skill2])
    assert listing is not None
    assert "| Habilidad | Atributo | Talento | Tipo | Utilidad | Ranuras |" in listing
    assert "| Agarre titánico | fuerza | Brutalidad | activa | ofensivo | 1 |" in listing


def test_try_format_catalog_response_formats_runes_single_and_list() -> None:
    from dmai_agent.graph.spell_formatter import try_format_catalog_response

    rune = SearchResult(
        chunk_id="mongodb_csv_runes:2",
        text=(
            "Runa de Burbuja Acuática | id: rune:agua:burbuja | nombre: Runa de Burbuja Acuática | "
            "escuela: agua | dominio: elemental | tipo: inmediata | utilidad: soporte | "
            "recurso: espiritu | activacion: Instantánea | preparacion: Amuleto | "
            "salvacion: No aplica | descripcion_base: Encierra al objetivo en una burbuja. | "
            "trazado_tipo_1: Un círculo simple | escalado_tipo_1: Permite respirar bajo el agua."
        ),
        score=1.0,
        payload=ChunkPayload(
            doc_id="runes",
            tipo="regla",
            categoria="runas",
            nivel_rango="general",
            fuente="runes.csv :: Fila 2 (Runa de Burbuja Acuática)",
        ),
    )
    single = try_format_catalog_response("Busca la runa 'Runa de Burbuja Acuática'", [rune])
    assert single is not None
    assert "### Runa de Burbuja Acuática" in single
    assert "**Escuela:** agua · **Dominio:** elemental · **Tipo:** inmediata · **Utilidad:** soporte · **Recurso:** espiritu" in single
    assert "| Tipo 1 | Un círculo simple | Permite respirar bajo el agua. |" in single

    rune2 = rune.model_copy(update={"chunk_id": "mongodb_csv_runes:3"})
    listing = try_format_catalog_response("Lista runas de dominio elemental", [rune, rune2])
    assert listing is not None
    assert "| Runa | Escuela | Dominio | Tipo | Recurso | Utilidad |" in listing
    assert "| Runa de Burbuja Acuática | agua | elemental | inmediata | espiritu | soporte |" in listing
