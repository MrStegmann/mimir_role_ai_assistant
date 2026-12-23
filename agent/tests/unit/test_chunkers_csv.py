"""Unit tests for structural CSV chunking (User Story 1 - T009)."""

from __future__ import annotations

from pathlib import Path

from dmai_agent.rag.chunkers import chunk_csv_file, chunk_markdown_file


def test_csv_chunking_handles_quotes_commas_multiline_and_empty_rows(tmp_path: Path) -> None:
    csv_content = (
        "Nombre,Tipo,Tipo de hechizo,Efecto,Descripción\n"
        'Explosión de fuego,Conjuración,Truco,1d4 + Arcano,"Una chispa ardiente, aplica Incendiado 1 turno."\n'
        "   ,   ,   ,   ,   \n"
        'Al Valhalla,Pasivo,Heroica,Bonificador,"Línea 1 de descripción.\n\nLínea 2 con ""comillas"" internas."\n'
    )
    csv_file = tmp_path / "test_spells.csv"
    csv_file.write_text(csv_content, encoding="utf-8")

    chunks = chunk_csv_file(csv_file)
    # 2 valid rows, 1 empty row skipped
    assert len(chunks) == 2

    first = chunks[0]
    assert first.chunk_index == 0
    assert first.text.startswith(
        f"[Fuente: {first.payload.fuente} | Tipo: {first.payload.tipo} | "
        f"Categoría: {first.payload.categoria}"
    )
    assert f"Nivel/Rango: {first.payload.nivel_rango}]" in first.text
    assert "Nombre: Explosión de fuego" in first.text
    assert "Tipo de hechizo: Truco" in first.text
    assert "Descripción: Una chispa ardiente, aplica Incendiado 1 turno." in first.text

    second = chunks[1]
    assert second.chunk_index == 1
    assert "Nombre: Al Valhalla" in second.text
    assert 'Línea 2 con "comillas" internas.' in second.text


def test_real_manual_csv_files_complete_rows(manual_dir: Path) -> None:
    csv_files = sorted(manual_dir.glob("*.csv"))
    assert len(csv_files) > 0

    for csv_file in csv_files:
        chunks = chunk_csv_file(csv_file)
        assert len(chunks) > 0, f"Expected chunks for {csv_file.name}"
        for idx, chunk in enumerate(chunks):
            assert chunk.chunk_index == idx
            assert ":" in chunk.text

    # Specific check for Bola de fuego in arcane_spells.csv
    arcane_chunks = chunk_csv_file(manual_dir / "arcane_spells.csv")
    bola_chunks = [c for c in arcane_chunks if "nombre: Bola de fuego" in c.text]
    assert len(bola_chunks) == 1
    assert "tipo_hechizo: Básico" in bola_chunks[0].text
    assert "efecto: 1d8 + Arcano" in bola_chunks[0].text

    # Specific check for hechizos_de_nigromancia.csv
    nigro_chunks = chunk_csv_file(manual_dir / "hechizos_de_nigromancia.csv")
    assert len(nigro_chunks) >= 30
    assert any("nombre: Descarga Necrótica Menor" in c.text for c in nigro_chunks)


def test_csv_chunking_uses_lowercase_nombre_and_tipo_hechizo_for_redesigned_schema(
    tmp_path: Path,
) -> None:
    csv_content = (
        "id,nombre,escuela,tipo,utilidad,tipo_hechizo,efecto,ranuras_hechizo,recurso_tipo,coste_recurso\n"
        "spell:arcano:explosion_de_fuego,Explosión de fuego,arcano,Evocación,Ofensiva,Cataclismo,4d10,4,Maná,12\n"
    )
    csv_file = tmp_path / "arcane_spells.csv"
    csv_file.write_text(csv_content, encoding="utf-8")

    chunks = chunk_csv_file(csv_file)
    assert len(chunks) == 1
    chunk = chunks[0]
    assert "Entrada: Explosión de fuego" in chunk.text
    assert "spell:arcano:explosion_de_fuego)" not in chunk.payload.fuente
    assert "(Explosión de fuego)" in chunk.payload.fuente
    assert chunk.payload.tipo == "hechizo"
    assert chunk.payload.nivel_rango == "Cataclismo"
