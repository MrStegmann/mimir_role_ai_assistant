"""Unit tests for structural Markdown chunking (User Story 1 - T008)."""

from __future__ import annotations

from pathlib import Path

from dmai_agent.rag.chunkers import (
    chunk_manual_directory,
    chunk_markdown_file,
    normalize_doc_id,
)


def test_normalize_doc_id() -> None:
    assert normalize_doc_id("gu_a_oficial_de_combate_v1_0.md") == "gu_a_oficial_de_combate_v1_0"
    assert normalize_doc_id("heroics-examples.csv") == "heroics_examples"
    assert normalize_doc_id("  Arcane-Spells (v1).CSV ") == "arcane_spells_v1"


def test_markdown_heading_hierarchy_and_table_preservation(tmp_path: Path) -> None:
    md_content = """# Guía de Combate

Introducción general al combate táctico.

## 1. Distancias

Explicación de rangos de acción.

### Tabla de Alcances

| Arma | Alcance | Notas |
| :--- | :---: | :--- |
| Escopeta | 10m | Corto alcance |
| Arco corto | 30m | Alcance medio |
| Arco largo | 40m | Largo alcance |
| Rifle | 50m | Francotirador |

## 2. Bloques de Estadísticas

```yaml
nombre: Esqueleto Guerrero
pv: 10
movimiento: 15m
defensa: +2
ataque: 1d20 + Nigromántico (1d6 + 1)
```
"""
    md_file = tmp_path / "guia_combate_test.md"
    md_file.write_text(md_content, encoding="utf-8")

    # When within max_chars, table and fenced block stay intact in single ChunkUnits
    chunks = chunk_markdown_file(md_file, max_chars=450)
    assert len(chunks) >= 3

    # Verify table chunk is intact in a single ChunkUnit and retains parent heading hierarchy + semantic header
    table_chunks = [c for c in chunks if "| Arma | Alcance |" in c.text]
    assert len(table_chunks) == 1
    table_chunk = table_chunks[0]
    assert table_chunk.text.startswith(
        f"[Fuente: {table_chunk.payload.fuente} | Tipo: {table_chunk.payload.tipo} | "
        f"Categoría: {table_chunk.payload.categoria}"
    )
    assert f"Nivel/Rango: {table_chunk.payload.nivel_rango}]" in table_chunk.text
    assert "Guía de Combate > 1. Distancias" in table_chunk.payload.fuente
    assert "### Tabla de Alcances" in table_chunk.text
    assert "| Rifle | 50m | Francotirador |" in table_chunk.text

    # Verify fenced stat block is intact in a single ChunkUnit
    fence_chunks = [c for c in chunks if "nombre: Esqueleto Guerrero" in c.text]
    assert len(fence_chunks) == 1
    assert "ataque: 1d20 + Nigromántico (1d6 + 1)" in fence_chunks[0].text
    assert "Guía de Combate > 2. Bloques de Estadísticas" in fence_chunks[0].text


def test_markdown_oversized_table_splits_with_repeated_headers_and_full_heading_fuente(tmp_path: Path) -> None:
    rows = "\n".join(
        f"| Arma {i} | {10 + i}m | Descripción detallada del arma táctica número {i} |"
        for i in range(1, 20)
    )
    md_content = f"""# Guía de Combate

## 1. Equipo

### Balance v1.0

| Arma | Alcance | Notas |
| :--- | :---: | :--- |
{rows}
"""
    md_file = tmp_path / "guia_combate_tabla_grande.md"
    md_file.write_text(md_content, encoding="utf-8")

    chunks = chunk_markdown_file(md_file, max_chars=450)
    assert len(chunks) >= 3
    for idx, chunk in enumerate(chunks, start=1):
        assert "| Arma | Alcance | Notas |" in chunk.text
        assert "| :--- | :---: | :--- |" in chunk.text
        assert (
            f"guia_combate_tabla_grande.md :: Guía de Combate > 1. Equipo > Balance v1.0 (Parte {idx}/{len(chunks)})"
            == chunk.payload.fuente
        )
    assert any("| Arma 1 |" in c.text for c in chunks)
    assert any("| Arma 19 |" in c.text for c in chunks)


def test_markdown_oversized_prose_splits_on_paragraph_boundaries(tmp_path: Path) -> None:
    p1 = "Primer párrafo extenso de reglas narrativas sobre la canalización arcana. " * 6
    p2 = "Segundo párrafo extenso sobre las consecuencias de la fatiga mágica en combate. " * 6
    md_content = f"""# Magia Arcana

## Fatiga Mágica

{p1.strip()}

{p2.strip()}
"""
    md_file = tmp_path / "magia_arcana_prose.md"
    md_file.write_text(md_content, encoding="utf-8")

    chunks = chunk_markdown_file(md_file, max_chars=500)
    assert len(chunks) == 2
    for idx, chunk in enumerate(chunks):
        assert chunk.chunk_index == idx
        assert "Magia Arcana > Fatiga Mágica" in chunk.text
    assert "Primer párrafo extenso" in chunks[0].text
    assert "Segundo párrafo extenso" in chunks[1].text


def test_markdown_empty_headings_do_not_produce_empty_chunks(tmp_path: Path) -> None:
    md_content = """# Título Principal

## Sección Vacía

### Subsección con Contenido

Texto real de la subsección.
"""
    md_file = tmp_path / "empty_sections.md"
    md_file.write_text(md_content, encoding="utf-8")

    chunks = chunk_markdown_file(md_file)
    assert len(chunks) == 1
    assert "Título Principal > Sección Vacía > Subsección con Contenido" in chunks[0].text
    assert "Texto real de la subsección." in chunks[0].text


def test_real_manual_markdown_files_zero_split_tables(manual_dir: Path) -> None:
    md_files = sorted(manual_dir.glob("*.md"))
    assert len(md_files) > 0

    for md_file in md_files:
        chunks = chunk_markdown_file(md_file)
        assert len(chunks) > 0, f"No chunks extracted from {md_file.name}"
        for idx, chunk in enumerate(chunks):
            assert chunk.chunk_index == idx
            assert chunk.text.strip() != ""
            # Check no unclosed fenced code blocks inside any chunk
            fence_count = chunk.text.count("```")
            assert fence_count % 2 == 0, f"Split fenced block in {md_file.name} chunk {idx}"
            # If a chunk has a GFM table separator line (| :--- |), it must also have its header line above it
            lines = [line.strip() for line in chunk.text.splitlines() if line.strip()]
            for line_idx, line in enumerate(lines):
                if line.startswith("|") and "---" in line:
                    assert line_idx > 0 and lines[line_idx - 1].startswith("|"), (
                        f"Orphaned table separator without table header in {md_file.name} chunk {idx}"
                    )

    all_grouped = chunk_manual_directory(manual_dir)
    assert len(all_grouped) == len(list(manual_dir.glob("*.md"))) + len(list(manual_dir.glob("*.txt")))


def test_markdown_coalesces_small_h3_subsections_under_h2_parent(manual_dir: Path) -> None:
    """Cohesive mechanics split across ### subsections under one ## parent stay in one ChunkUnit."""
    shadow_manual = manual_dir / "gu_a_oficial_para_usuarios_de_sombras_v1_0.md"
    if not shadow_manual.exists():
        return
    chunks = chunk_markdown_file(shadow_manual, max_chars=1800)
    abrazo_chunks = [c for c in chunks if "3. Mecánica de Clase: Abrazar las Sombras" in c.payload.fuente]
    assert len(abrazo_chunks) <= 2, f"Expected <= 2 coalesced chunks for Section 3, got {len(abrazo_chunks)}"
    primary = abrazo_chunks[0]
    assert "Procedimiento de Resolución" in primary.text
    assert "Tabla de Abrazar las Sombras" in primary.text
    assert "1\\text{d}10" in primary.text
    assert any("Clarificaciones y Límites de Abrazar las Sombras" in c.text for c in abrazo_chunks)
