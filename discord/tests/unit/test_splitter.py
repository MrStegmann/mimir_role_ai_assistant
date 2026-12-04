"""Unit tests for split_discord_message (User Story 4)."""

from __future__ import annotations

import pytest

from dmai_discord.splitter import split_discord_message


def _has_balanced_fences(chunk: str) -> bool:
    """Return True if the number of ``` fence markers in chunk is even."""
    count = 0
    for line in chunk.split("\n"):
        stripped = line.strip()
        if stripped.startswith("```"):
            count += stripped.count("```")
    return count % 2 == 0


def test_splitter_passthrough_short_message() -> None:
    """Messages <= 2000 characters are returned in a single unmodified chunk."""
    text = "Regla oficial: La iniciativa se tira con 1d10 + Agilidad."
    chunks = split_discord_message(text, max_len=2000)
    assert chunks == [text]

    exact_text = "X" * 2000
    assert split_discord_message(exact_text, max_len=2000) == [exact_text]


def test_splitter_prefers_paragraph_and_line_breaks() -> None:
    """Long text with paragraphs and lines splits cleanly at paragraph/line boundaries under 2000 chars."""
    p1 = "Párrafo 1: " + ("reglas de combate y talentos. " * 40)
    p2 = "Párrafo 2: " + ("descripción detallada de linajes élficos. " * 40)
    p3 = "Párrafo 3: " + ("tabla de equipo y armaduras pesadas. " * 40)
    full_text = f"{p1}\n\n{p2}\n\n{p3}"
    assert len(full_text) > 4000

    chunks = split_discord_message(full_text, max_len=2000)
    assert len(chunks) >= 3
    assert all(1 <= len(c) <= 2000 for c in chunks)
    assert chunks[0] == p1
    assert chunks[1] == p2
    assert chunks[2] == p3


def test_splitter_word_boundary_and_hard_cut_fallback() -> None:
    """When a single line exceeds max_len, splits on spaces first, or hard-cuts unbroken tokens."""
    words_line = " ".join(["palabra"] * 400)  # > 2000 chars without newlines
    chunks = split_discord_message(words_line, max_len=2000)
    assert len(chunks) == 2
    assert all(1 <= len(c) <= 2000 for c in chunks)
    assert not chunks[0].endswith("pal")  # Not mid-word

    unbroken = "Z" * 4500
    hard_chunks = split_discord_message(unbroken, max_len=2000)
    assert len(hard_chunks) == 3
    assert all(1 <= len(c) <= 2000 for c in hard_chunks)
    assert "".join(hard_chunks) == unbroken


def test_splitter_balances_code_fences_with_language_tag() -> None:
    """Multi-chunk response crossing a ```python code block closes and reopens the fence in every chunk."""
    intro = "Aquí tienes el bloque de ficha y reglas de más de 4000 caracteres:\n\n"
    code_lines = [f"linea_regla_{i:03d} = 'valor_determinista_del_manual_oficial_{i:03d}'" for i in range(90)]
    code_block = "```python\n" + "\n".join(code_lines) + "\n```"
    outro = "\n\nFin de la referencia oficial."
    full_text = intro + code_block + outro
    assert len(full_text) > 4500

    chunks = split_discord_message(full_text, max_len=2000)
    assert len(chunks) >= 3
    for idx, chunk in enumerate(chunks):
        assert 1 <= len(chunk) <= 2000, f"Chunk {idx} exceeded max_len: {len(chunk)}"
        assert _has_balanced_fences(chunk), f"Chunk {idx} has unbalanced ``` fences:\n{chunk}"

    # First chunk should end with closing fence ```
    assert chunks[0].rstrip().endswith("```")
    # Second chunk should reopen with ```python
    assert chunks[1].startswith("```python\n")


def test_splitter_balances_unbroken_token_inside_code_fence() -> None:
    """Even a 4500-char unbroken line inside a ```markdown block stays <= 2000 chars with balanced fences."""
    text = "```markdown\n" + ("M" * 4500) + "\n```"
    chunks = split_discord_message(text, max_len=2000)
    assert len(chunks) >= 3
    for chunk in chunks:
        assert 1 <= len(chunk) <= 2000
        assert _has_balanced_fences(chunk)


def test_splitter_validates_minimum_max_len() -> None:
    """max_len < 20 raises ValueError."""
    with pytest.raises(ValueError):
        split_discord_message("Texto", max_len=10)


def test_splitter_preserves_gfm_tables_with_repeated_headers() -> None:
    """Oversized messages containing a GFM table split on row boundaries and repeat header + separator."""
    header = "| Arma | Daño | Notas |"
    sep = "| :--- | :---: | :--- |"
    rows = [
        f"| Espada Táctica {i:02d} | 1d8+{i} | Descripción detallada del arma de combate número {i:02d} |"
        for i in range(1, 35)
    ]
    full_text = "Resumen de armas:\n\n" + "\n".join([header, sep, *rows]) + "\n\nFin de tabla."
    assert len(full_text) > 2000

    chunks = split_discord_message(full_text, max_len=1000)
    assert len(chunks) >= 3
    for idx, chunk in enumerate(chunks):
        assert 1 <= len(chunk) <= 1000, f"Chunk {idx} exceeded max_len: {len(chunk)}"
        lines = [ln.strip() for ln in chunk.splitlines() if ln.strip()]
        table_lines = [ln for ln in lines if ln.startswith("|")]
        if table_lines:
            # Every chunk containing table rows must start its table with header + separator
            assert table_lines[0] == header, f"Chunk {idx} missing repeated header:\n{chunk}"
            assert len(table_lines) >= 3 and table_lines[1] == sep, (
                f"Chunk {idx} missing separator or data rows:\n{chunk}"
            )
    assert any("Espada Táctica 01" in c for c in chunks)
    assert any("Espada Táctica 34" in c for c in chunks)
