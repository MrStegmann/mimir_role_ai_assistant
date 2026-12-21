"""Unit tests for Discord message formatter (LaTeX cleanup, GFM table conversion, list depth cap)."""

from __future__ import annotations

import pytest

from dmai_discord.formatter import format_for_discord


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (r"$0\text{ PV}$", "0 PV"),
        (r"$0$ Espíritu", "0 Espíritu"),
        (
            r"$ 30 \times 20\text{ c} = 600\text{ c} $, y como $100\text{ c} = 1\text{ p}$, entonces $600\text{ c} = 6\text{ p}$.",
            "30 × 20 c = 600 c, y como 100 c = 1 p, entonces 600 c = 6 p.",
        ),
        (r"$20\text{ c}$", "20 c"),
        (r"$6\text{ p}$", "6 p"),
        (r"$$\frac{10}{2} \leq 5 \pm 1$$", "10/2 ≤ 5 ± 1"),
        (r"$a \div b \geq c \neq d \cdot e$", "a ÷ b ≥ c ≠ d · e"),
        (r"$\mathrm{PV} + \mathbf{Espíritu}$", "PV + Espíritu"),
    ],
)
def test_format_for_discord_strips_latex(raw: str, expected: str) -> None:
    """Known LaTeX report cases and math commands convert cleanly to plain text."""
    assert format_for_discord(raw) == expected


def test_format_for_discord_preserves_currency_and_code() -> None:
    """Currency dollar signs and LaTeX inside code fences or inline code are left untouched."""
    assert format_for_discord("La espada cuesta $50.") == "La espada cuesta $50."
    assert format_for_discord("Cuesta $10 o $20 según la tienda.") == "Cuesta $10 o $20 según la tienda."
    assert format_for_discord(r"Ejemplo literal: `$0\text{ PV}$` y $20\text{ c}$.") == (
        r"Ejemplo literal: `$0\text{ PV}$` y 20 c."
    )

    fenced = (
        "Texto fuera: $0\\text{ PV}$.\n"
        "```latex\n"
        "$0\\text{ PV}$\n"
        "| A | B |\n"
        "| --- | --- |\n"
        "| 1 | 2 |\n"
        "        - Nivel profundo en codigo\n"
        "```\n"
        "Fin: $6\\text{ p}$."
    )
    formatted = format_for_discord(fenced)
    assert "Texto fuera: 0 PV." in formatted
    assert "```latex\n$0\\text{ PV}$\n| A | B |\n| --- | --- |\n| 1 | 2 |\n        - Nivel profundo en codigo\n```" in formatted
    assert "Fin: 6 p." in formatted


def test_format_for_discord_converts_single_row_table() -> None:
    """Single-row GFM table (e.g., format_single_spell) becomes '- **Col:** val' lines without pipes."""
    raw = (
        "### Escudo de Tierra\n\n"
        "| Ranuras | Coste (PV) | Acciones | Duración |\n"
        "| :---: | :---: | :---: | :---: |\n"
        "| 1 | 0 PV | 1 | 2 turnos |"
    )
    result = format_for_discord(raw)
    assert "| ---" not in result
    assert "| :---:" not in result
    assert "| Ranuras" not in result
    assert (
        "- **Ranuras:** 1\n"
        "- **Coste (PV):** 0 PV\n"
        "- **Acciones:** 1\n"
        "- **Duración:** 2 turnos"
    ) in result


def test_format_for_discord_converts_multi_row_table_with_escaped_pipe_and_empty_cell() -> None:
    """Multi-row GFM tables become compact depth-2 bullet blocks handling \\| and empty cells."""
    raw = (
        "| Hechizo | Tipo | Coste | Notas |\n"
        "| --- | --- | --- | --- |\n"
        "| Escudo de Tierra | Defensa | $0\\text{ PV}$ | Reduce daño \\| físico |\n"
        "| Muro de Piedra | Defensa | $20\\text{ c}$ | |"
    )
    result = format_for_discord(raw)
    assert "| --- |" not in result
    assert "| Hechizo |" not in result
    assert (
        "- **Escudo de Tierra**\n"
        "  - **Tipo:** Defensa · **Coste:** 0 PV · **Notas:** Reduce daño | físico\n"
        "- **Muro de Piedra**\n"
        "  - **Tipo:** Defensa · **Coste:** 20 c"
    ) == result


def test_format_for_discord_clamps_list_nesting_to_three_levels() -> None:
    """Nested lists deeper than 3 levels are flattened to 3 levels (0 / 2 / 4 spaces)."""
    raw = (
        "- Nivel 1\n"
        "  - Nivel 2\n"
        "    - Nivel 3\n"
        "      - Nivel 4\n"
        "        - Nivel 5\n"
        "  - Vuelta a nivel 2\n"
        "- Otro nivel 1"
    )
    expected = (
        "- Nivel 1\n"
        "  - Nivel 2\n"
        "    - Nivel 3\n"
        "    - Nivel 4\n"
        "    - Nivel 5\n"
        "  - Vuelta a nivel 2\n"
        "- Otro nivel 1"
    )
    assert format_for_discord(raw) == expected


def test_format_for_discord_clamps_four_space_indented_lists() -> None:
    """Lists using 4-space indentation per level normalize cleanly to 0 / 2 / 4 spaces max."""
    raw = (
        "1. Primero\n"
        "    * Segundo\n"
        "        • Tercero\n"
        "            - Cuarto"
    )
    expected = (
        "1. Primero\n"
        "  * Segundo\n"
        "    • Tercero\n"
        "    - Cuarto"
    )
    assert format_for_discord(raw) == expected
