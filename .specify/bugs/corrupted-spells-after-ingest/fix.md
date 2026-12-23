# Bug Fix: Spell fields render as "No especificado en el manual" and ranking fails after CSV redesign ingest

- **Slug**: corrupted-spells-after-ingest
- **Fixed**: 2026-12-22
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Added schema-agnostic, case/accent/underscore-normalized field resolution across spell formatting, MongoDB CSV ingestion/sorting, tool prompts/school matching, RAG metadata inference, and CSV chunking so the redesigned lowercase `snake_case` CSV schema works alongside legacy Title Case headers. Re-ingestion of the CSVs into MongoDB/Qdrant is required in live environments to remove the previously duplicated `Escuela` column and refresh chunk labels.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/spell_formatter.py` | modified | Added `_norm_key`, `_get_field`, and `_humanize_escuela`; updated `_detect_cost` to prefer `recurso_tipo` + `coste_recurso` before legacy cost keys; updated `format_single_spell` and `format_spell_list` to use normalized aliases. |
| `agent/src/dmai_agent/persistence/csv_catalog_store.py` | modified | Added `tipo_hechizo`, `coste_recurso`, `ranuras_hechizo` to `pick_power_sort_columns`; made `escuela` detection case-insensitive in `import_csv_text` (no duplicate `Escuela`); added `_SORT_COLUMN_ALIASES` resolution in `query_collection`. |
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Updated planner/fallback prompts to mention `escuela`/`Escuela` and `tipo_hechizo,coste_recurso`; updated `_norm_school_token` to normalize underscores to spaces and added bidirectional slug matching (`magia arcana` ↔ `arcano`, `magia vil` ↔ `vil`). |
| `agent/src/dmai_agent/rag/metadata.py` | modified | Updated `infer_tipo` to recognize `tipo_hechizo` and `ranuras_hechizo`; made `infer_nivel_rango` accent/case/underscore-insensitive with `tipo_hechizo`. |
| `agent/src/dmai_agent/rag/chunkers.py` | modified | Made `primary_label` lookup case-insensitive (`nombre`, `rasgo`, `personaje`). |
| `agent/tests/unit/test_spell_formatter.py` | added test | Added `test_format_single_and_list_spell_support_redesigned_snake_case_schema`. |
| `agent/tests/unit/test_csv_mongo_tool.py` | added test | Added `test_redesigned_snake_case_spell_csv_no_duplicate_escuela_and_ranks_by_power`. |
| `agent/tests/unit/test_chunkers_csv.py` | modified + added test | Updated `test_real_manual_csv_files_complete_rows` assertions to lowercase `snake_case` headers matching `docs/manual/`; added `test_csv_chunking_uses_lowercase_nombre_and_tipo_hechizo_for_redesigned_schema`. |

## Diff Highlights

- **Normalized field lookup (`spell_formatter.py`)**: `_get_field(fields, *aliases)` checks exact keys first and falls back to accent/case/underscore-normalized keys; `_detect_cost()` reads `recurso_tipo` + `coste_recurso` before legacy `Maná`/`Espíritu`/`Cordura`/`Chi`/`Coste`.
- **No duplicate `Escuela` (`csv_catalog_store.py`)**: `escuela_col = next((c for c in columns if c.lower() == "escuela"), None)` preserves existing lowercase `escuela` and only appends `"Escuela"` for legacy CSVs missing it.
- **Power sort aliasing (`csv_catalog_store.py`)**: `pick_power_sort_columns()` prioritizes `tipo_hechizo`, `coste_recurso`, `ranuras_hechizo`; `query_collection()` maps legacy `sort_by` tokens (e.g. `"Tipo de hechizo,Maná"`) onto live columns.
- **School slug matching (`csv_mongo_tool.py`)**: `_norm_school_token()` normalizes underscores to spaces (so `luz_sagrada` matches `"luz sagrada"`), and `_MAGIC_SCHOOL_SLUG_ALIASES` maps `"magia arcana"` → `"arcano"` and `"magia vil"` → `"vil"`.

## Tests Added or Updated

- `agent/tests/unit/test_spell_formatter.py::test_format_single_and_list_spell_support_redesigned_snake_case_schema` — pins down single-spell and list rendering for `recurso_tipo`/`coste_recurso`, `tipo_hechizo`, `ranuras_hechizo`, `ataque_oportunidad`, `canalizable`, `turnos`, `enfriamiento`, `efecto`, `descripcion`, and humanized `escuela`.
- `agent/tests/unit/test_csv_mongo_tool.py::test_redesigned_snake_case_spell_csv_no_duplicate_escuela_and_ranks_by_power` — verifies no duplicate `Escuela` column on lowercase `escuela`, `pick_power_sort_columns` priority, `"magia arcana"` matching raw `"arcano"`, and descending power ranking under both canonical and legacy `sort_by`.
- `agent/tests/unit/test_chunkers_csv.py::test_csv_chunking_uses_lowercase_nombre_and_tipo_hechizo_for_redesigned_schema` — verifies `primary_label` uses lowercase `nombre` instead of `id`, `tipo == "hechizo"`, and `nivel_rango == "Cataclismo"`.
- `agent/tests/unit/test_chunkers_csv.py::test_real_manual_csv_files_complete_rows` — updated legacy header assertions (`Nombre`, `Tipo de hechizo`, `Efecto`) to redesigned `snake_case` headers (`nombre`, `tipo_hechizo`, `efecto`) against live `docs/manual/*.csv`.

## Local Verification

- Commands run: `agent\.venv\Scripts\pytest.exe tests/unit/test_spell_formatter.py tests/unit/test_csv_mongo_tool.py tests/unit/test_chunkers_csv.py tests/unit/test_payload_validation.py tests/unit/test_ingest_cli.py -q` → `55 passed, 18 warnings in 2.44s`.
- Manual checks: Verified actual headers across all 18 CSVs in `docs/manual/` and distinct `escuela` values across all 9 spell CSVs (`arcano`, `chi`, `elemental`, `elune`, `luz_sagrada`, `naturaleza`, `nigromancia`, `sombras`, `vil`).

## Deviations from Assessment

- Added `_SORT_COLUMN_ALIASES` resolution inside `CsvCatalogStore.query_collection()` (in addition to `pick_power_sort_columns()`) so legacy LLM-generated `sort_by` strings like `"Tipo de hechizo,Maná"` still rank redesigned rows accurately.
- Added `_MAGIC_SCHOOL_SLUG_ALIASES` and underscore-to-space normalization in `csv_mongo_tool.py::_norm_school_token()` because removing the duplicate `"Escuela"` column leaves raw CSV slugs (`arcano`, `vil`, `luz_sagrada`) in MongoDB.
- Humanized raw `escuela` slugs for display in `spell_formatter.py` (`_ESCUELA_DISPLAY_LABELS`) while preserving the raw CSV slug in MongoDB, resolving the assessment's display-label open question with backwards-compatible output (`Magia Arcana`, `Sombras`, `Magia Vil`, `Luz Sagrada`).
- Updated existing assertions in `test_chunkers_csv.py::test_real_manual_csv_files_complete_rows` which still asserted legacy Title Case keys against the redesigned live CSVs in `docs/manual/`.

## Follow-ups

- Re-ingest the CSVs into MongoDB and Qdrant in the running environment so stored documents drop the previously duplicated `"Escuela"` field and Qdrant chunks get proper `nombre` labels and `tipo_hechizo` `nivel_rango`.
- Run `/speckit-bug-test slug=corrupted-spells-after-ingest` to verify end-to-end against live Discord/API queries (including single-spell detail cards like `Bola de fuego` and `top 5 hechizos más poderosos`).
