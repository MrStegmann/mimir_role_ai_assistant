"""Unit tests for deterministic HITL intent disambiguation logic."""

from __future__ import annotations

import re

import pytest
from pydantic import ValidationError

from dmai_agent.graph.disambiguation import (
    build_disambiguation_options,
    detect_explicit_source,
    extract_search_term,
    format_disambiguation_question,
    format_disambiguation_retry,
    resolve_disambiguation_reply,
)
from dmai_agent.persistence.schemas import DisambiguationOption, PendingDisambiguation
from dmai_agent.rag.schemas import ChunkPayload, SearchResult


def _make_rules_doc(fuente: str, text: str = "Texto de regla del manual.", score: float = 0.85) -> SearchResult:
    return SearchResult(
        chunk_id=f"q_{hash(fuente) & 0xFFFF}",
        score=score,
        text=text,
        payload=ChunkPayload(
            doc_id="manual_reglas",
            tipo="regla",
            categoria="reglas_sistema",
            nivel_rango="general",
            fuente=fuente,
        ),
    )


def _make_spell_row(name: str, collection_name: str = "spells") -> tuple[dict, dict]:
    return (
        {"collection_name": collection_name, "columns": ["Nombre", "Maná", "Efecto"]},
        {"Nombre": name, "Maná": "30", "Efecto": "Inflige 45 de daño arcano durante 2 turnos."},
    )


def _make_pending_karma(multiple_spells: bool = False) -> PendingDisambiguation:
    options = [
        DisambiguationOption(
            option_id=1,
            category="rules",
            label="Regla / mecánica del manual: Karma de los usuarios de Chi",
            target_ref="karma",
            source_hint="qdrant_rules",
        ),
        DisambiguationOption(
            option_id=2,
            category="spell_ability",
            label="Hechizo: Toque de Karma",
            target_ref="Toque de Karma",
            collection_name="spells",
            source_hint="mongodb_csv:spells",
        ),
    ]
    if multiple_spells:
        options.append(
            DisambiguationOption(
                option_id=3,
                category="spell_ability",
                label="Hechizo: Karma Oscuro",
                target_ref="Karma Oscuro",
                collection_name="spells",
                source_hint="mongodb_csv:spells",
            )
        )
    return PendingDisambiguation(
        original_query="explícame el karma",
        search_term="karma",
        options=options,
        additional_matches_count=0,
        retry_count=0,
    )


# --- US1: Term extraction, option building & question formatting ---


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("explícame el karma", "karma"),
        ("¿Qué es el Karma?", "karma"),
        ("háblame sobre la iniciativa", "iniciativa"),
        ("dime cómo funciona el escudo arcano", "escudo arcano"),
        ("info de toque de karma", "toque de karma"),
    ],
)
def test_extract_search_term(query: str, expected: str) -> None:
    assert extract_search_term(query) == expected


def test_build_disambiguation_options_two_options() -> None:
    rules_docs = [_make_rules_doc("manual.md :: Karma de los usuarios de Chi")]
    spell_rows = [_make_spell_row("Toque de Karma")]

    options, additional = build_disambiguation_options(rules_docs, spell_rows, "karma")

    assert len(options) == 2
    assert additional == 0
    assert options[0].option_id == 1
    assert options[0].category == "rules"
    assert options[1].option_id == 2
    assert options[1].category == "spell_ability"
    assert options[1].target_ref == "Toque de Karma"
    assert options[1].collection_name == "spells"


def test_build_disambiguation_options_caps_at_five_and_counts_overflow() -> None:
    rules_docs = [_make_rules_doc("manual.md :: Fuego")]
    spell_rows = [
        _make_spell_row("Bola de Fuego"),
        _make_spell_row("Muro de Fuego"),
        _make_spell_row("Aliento de Fuego"),
        _make_spell_row("Flecha de Fuego"),
        _make_spell_row("Tormenta de Fuego"),
        _make_spell_row("Escudo de Fuego"),
    ]

    options, additional = build_disambiguation_options(rules_docs, spell_rows, "fuego", max_total=5)

    assert len(options) == 5
    assert additional == 2
    assert [opt.option_id for opt in options] == [1, 2, 3, 4, 5]
    assert sum(1 for opt in options if opt.category == "rules") == 1
    assert sum(1 for opt in options if opt.category == "spell_ability") == 4


def test_build_disambiguation_options_requires_both_sources() -> None:
    rules_docs = [_make_rules_doc("manual.md :: Karma")]
    spell_rows = [_make_spell_row("Toque de Karma")]

    assert build_disambiguation_options(rules_docs, [], "karma") == ([], 0)
    assert build_disambiguation_options([], spell_rows, "karma") == ([], 0)


def test_format_disambiguation_question_has_no_emojis_or_leaked_stats() -> None:
    rules_docs = [_make_rules_doc("manual.md :: Karma")]
    spell_rows = [_make_spell_row("Toque de Karma")]
    options, additional = build_disambiguation_options(rules_docs, spell_rows, "karma")

    prompt = format_disambiguation_question(options, additional_matches_count=additional)

    assert "Karma" in prompt
    assert "Toque de Karma" in prompt
    assert "30" not in prompt
    assert "45" not in prompt
    assert "daño" not in prompt.lower()
    # Ensure no common emoji Unicode ranges
    assert not re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", prompt)


def test_format_disambiguation_question_numbered_list_with_overflow() -> None:
    rules_docs = [_make_rules_doc("manual.md :: Fuego")]
    spell_rows = [_make_spell_row(f"Hechizo {i}") for i in range(1, 7)]
    options, additional = build_disambiguation_options(rules_docs, spell_rows, "fuego", max_total=5)

    prompt = format_disambiguation_question(options, additional_matches_count=additional)

    assert "1." in prompt
    assert "5." in prompt
    assert "2 coincidencias adicionales" in prompt
    assert not re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", prompt)


def test_pending_disambiguation_schema_validation() -> None:
    pending = _make_pending_karma()
    assert pending.retry_count == 0

    with pytest.raises(ValidationError):
        PendingDisambiguation(
            original_query="karma",
            search_term="karma",
            options=[pending.options[0], pending.options[0].model_copy(update={"option_id": 2})],
        )


# --- US2 & US4: Reply resolution ---


@pytest.mark.parametrize(
    ("reply", "expected_action"),
    [
        ("Sobre la mecánica", "select_rules"),
        ("la mecanica", "select_rules"),
        ("las reglas del manual", "select_rules"),
        ("la primera", "select_rules"),
        ("1", "select_rules"),
        ("El hechizo", "select_spell"),
        ("el hechizo de karma", "select_spell"),
        ("Toque de Karma", "select_spell"),
        ("la segunda", "select_spell"),
        ("el 2", "select_spell"),
        ("ambas", "select_both"),
        ("las dos", "select_both"),
        ("cancelar", "cancel"),
        ("déjalo", "cancel"),
        ("no sé, tú dime", "ambiguous_reply"),
        ("cualquiera", "ambiguous_reply"),
        ("¿cómo se calcula el daño por caída?", "new_query"),
    ],
)
def test_resolve_disambiguation_reply_variants(reply: str, expected_action: str) -> None:
    pending = _make_pending_karma()
    res = resolve_disambiguation_reply(reply, pending)
    assert res.action == expected_action


def test_bare_hechizo_with_multiple_spells_is_ambiguous() -> None:
    pending = _make_pending_karma(multiple_spells=True)
    res = resolve_disambiguation_reply("el hechizo", pending)
    assert res.action == "ambiguous_reply"
    assert res.reason == "multiple_spell_options_unspecified"


def test_format_disambiguation_retry_lists_options() -> None:
    pending = _make_pending_karma()
    retry_msg = format_disambiguation_retry(pending.options)
    assert "1." in retry_msg
    assert "2." in retry_msg
    assert "Toque de Karma" in retry_msg


# --- US3: Explicit source detection ---


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("muéstrame el hechizo Toque de Karma", "spells"),
        ("qué hace la habilidad Sigilo", "spells"),
        ("¿cuáles son las reglas de iniciativa?", "rules"),
        ("explícame la mecánica de cordura", "rules"),
        ("explícame el karma", None),
        ("karma", None),
    ],
)
def test_detect_explicit_source(query: str, expected: str | None) -> None:
    assert detect_explicit_source(query) == expected
