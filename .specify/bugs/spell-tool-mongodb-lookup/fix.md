# Bug Fix: Unificar hechizos en MongoDB (`spells`) y blindar invocación de `MongoCsvTool`

- **Slug**: spell-tool-mongodb-lookup
- **Fixed**: 2026-12-17
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Se unificaron todos los CSV de hechizos en una única colección MongoDB (`spells`) con trazabilidad por `_doc_id` y campo normalizado `Escuela`, deduplicando `grimorio_de_hechizos_de_elune.csv` frente a `hechizos_de_elune.csv`. Además, se blindó `MongoCsvTool` para ejecutar el fallback JSON y un fallback determinista directo sobre `spells` cuando el LLM no emite `tool_calls`, y se restringió `is_structured_csv_spell` exclusivamente a resultados con `chunk_id` `mongodb_csv_*`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/persistence/csv_catalog_store.py` | modified | Unifica los CSV de hechizos en `spells`, añade `_doc_id` y `Escuela`, reemplaza/elimina por `_doc_id`, consolida `list_collections` y `resolve_collection_metadata`, y deduplica `grimorio_de_hechizos_de_elune`. |
| `agent/src/dmai_agent/rag/ingest.py` | modified | Omite el CSV duplicado `grimorio_de_hechizos_de_elune.csv` en `ingest_csv_directory` e `ingest_manual_directory` cuando `hechizos_de_elune.csv` está presente. |
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Actualiza prompts y definiciones de tool hacia `spells`, usa `_doc_id`/`_source_file` y `chunk_id` `mongodb_csv_<doc_id>:<row>` en `build_csv_row_search_result`, soporta `collection="*"` con `filters`/`sort_by`, y añade fallback JSON + `_deterministic_spell_fallback` cuando no hay `tool_calls`. |
| `agent/src/dmai_agent/graph/spell_formatter.py` | modified | Exige `chunk_id.startswith("mongodb_csv_")` en `is_structured_csv_spell` para impedir que chunks de Qdrant activen la plantilla de hechizo. |
| `agent/src/dmai_agent/rag/metadata.py` | modified | Añade `elemental_spells`, `holy_light_spells` y `nature_spells` a `DOC_TIPO_MAP` y `DOC_CATEGORIA_MAP`. |
| `agent/tests/unit/test_csv_mongo_tool.py` | modified | Actualiza aserciones a `spells`, verifica deduplicación de Elune y añade `test_unified_spells_collection_multiple_schools_and_scoped_delete` y `test_resolve_query_with_llm_falls_back_when_no_native_tool_calls`. |
| `agent/tests/unit/test_ingest_cli.py` | modified | Actualiza verificación de colección MongoDB para CSV de hechizos a `spells`. |
| `agent/tests/unit/test_v4_features.py` | modified | Usa `chunk_id` `mongodb_csv_*` en tests de formato de hechizos y añade test explícito contra chunks Qdrant con `fuente` tipo `.csv ::`. |

## Diff Highlights (optional)

```python
# csv_catalog_store.py: todos los CSV de hechizos van a 'spells'
def derive_csv_collection_name(
    filename: str,
    sample_row: Mapping[str, Any] | None = None,
) -> str:
    base = normalize_doc_id(filename)
    str_row = {str(k): str(v) for k, v in sample_row.items()} if sample_row else None
    if infer_tipo(base, row=str_row) == "hechizo":
        return UNIFIED_SPELLS_COLLECTION
    if base in RESERVED_COLLECTIONS:
        return f"csv_{base}"
    return base
```

```python
# csv_mongo_tool.py: fallback encadenado en resolve_query_with_llm
await asyncio.wait_for(_run_native(), timeout=timeout_seconds)
if collected_evidence:
    return collected_evidence
# ... intenta fallback JSON y, si sigue vacío, _deterministic_spell_fallback(cleaned_query)
```

## Tests Added or Updated

- `agent/tests/unit/test_csv_mongo_tool.py::test_unified_spells_collection_multiple_schools_and_scoped_delete` — Verifica almacenamiento conjunto de múltiples escuelas en `spells` y borrado/reimportación aislada por `_doc_id`.
- `agent/tests/unit/test_csv_mongo_tool.py::test_resolve_query_with_llm_falls_back_when_no_native_tool_calls` — Verifica recuperación determinista desde `spells` cuando el LLM no emite `tool_calls` ni JSON válido, sin falsos positivos en preguntas generales de reglas.
- `agent/tests/unit/test_csv_mongo_tool.py::test_ingest_csv_directory_imports_real_manual_csvs` — Verifica unificación en `spells` y no duplicación de `Fuego Estelar Menor`.
- `agent/tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks` — Verifica que un chunk de Qdrant con `fuente` `.csv ::` no dispara el formateador determinista.

## Local Verification

- Commands run: `uv run --directory agent pytest tests/unit -q` → `253 passed, 18 warnings in 6.59s`.
- Manual checks: Ninguno contra instancia real de MongoDB/Ollama (verificado con `FakeAsyncMongoClient` y mocks deterministas).

## Deviations from Assessment

- En `build_csv_row_search_result` (`csv_mongo_tool.py`), `chunk_id` usaba `build_chunk_id(f"mongodb_csv_{doc_id}", chunk_index)` (que generaba un UUIDv5), lo que hacía que `chunk_id.startswith("mongodb_csv_")` en `spell_formatter.py` fuera siempre falso. Se cambió a `f"mongodb_csv_{doc_id}:{chunk_index}"` para que el contrato de `is_structured_csv_spell` funcione de extremo a extremo.
- Se incluyó `agent/src/dmai_agent/rag/ingest.py` en el alcance para omitir el archivo duplicado `grimorio_de_hechizos_de_elune.csv` durante la ingesta de directorio, además de proteger `import_csv_text`.

## Follow-ups

- Reingestar los CSVs del manual en la base de datos MongoDB (`dmai_characters`) y eliminar las antiguas colecciones por escuela (`arcane_spells`, `shadow_spells`, `grimorio_de_hechizos_de_elune`, etc.) para limpiar datos previos a la unificación.
