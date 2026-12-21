# Bug Fix: Spell Listing Failure for Magia Vil & Systemic Spell Catalog Audit

- **Slug**: magia-vil-spell-listing
- **Fixed**: 2026-12-21
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Fixed the misclassification of `hechizos_vil.csv` as `chi` caused by raw substring matching in `infer_categoria()`, added `magia_vil` to the metadata vocabulary and document maps, enabled live discovery of registered `Escuela`/`Tipo` values from MongoDB `spells` in the LLM tool prompt, and enforced fail-closed deterministic handling (`"Ese tipo de magia no está registrada."`) for unregistered magic categories. Also added `Escuela` to formatted spell list tables, expanded `listame` / `top N` limit handling, and added sanitized argument logging for `MongoCsvTool`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/rag/schemas.py` | modified | Added `"magia_vil"` to `CategoriaDominio` and `VALID_CATEGORIAS`. |
| `agent/src/dmai_agent/rag/metadata.py` | modified | Registered `hechizos_vil` and `gu_a_oficial_para_usuarios_de_magia_vil_v1_0` in `DOC_TIPO_MAP`/`DOC_CATEGORIA_MAP`; replaced substring matching with token-boundary regex (`_match_keyword_tokens`) prioritizing `doc_id`/`section_path` over row text; added `magia_vil` and `"arcana"` keywords. |
| `agent/src/dmai_agent/persistence/csv_catalog_store.py` | modified | Exported `CATEGORIA_ESCUELA_LABELS` with `"magia_vil": "Magia Vil"`; added `list_distinct_values()` with graceful fallback for in-memory test doubles; added warning when a spell CSV falls back to `"general"`; enabled word-boundary regex matching for `Escuela` filters. |
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Exposed live `Escuela`/`Tipo` values in `build_catalog_summary_text()`; updated system prompts to use live catalog values; added `resolve_requested_magic_school()` and `resolve_query_with_status()` for fail-closed unregistered magic type detection; validated `filters["Escuela"]` in `execute()`; added `vil`, `viles`, `magia`, `listame`, `listarme`, `listado` to `_SEARCH_STOPWORDS`; logged sanitized `arguments` and `fallback_used`; guarded `_get_registered_spell_values()` with `hasattr` for fake stores. |
| `agent/src/dmai_agent/graph/rules_rag/messages.py` | modified | Added `UNREGISTERED_MAGIC_TYPE_MESSAGE = "Ese tipo de magia no está registrada."`. |
| `agent/src/dmai_agent/graph/rules_rag/state.py` | modified | Added `unregistered_magic_type: bool` to `RulesRAGState`. |
| `agent/src/dmai_agent/graph/rules_rag/subgraph.py` | modified | Short-circuited `unregistered_magic_type` to return `UNREGISTERED_MAGIC_TYPE_MESSAGE` with `decision="no_data_cutoff"` and `llm_invoked=False`; raised spell-list merge cap to honor explicit `"top N"` limits up to 15 while keeping Qdrant context capped at `total_k`. |
| `agent/src/dmai_agent/graph/spell_formatter.py` | modified | Expanded `_SPELL_LIST_HINT_RE` with `listame|listarme|top\s+\d+`; added `extract_spell_list_limit()`; added `Escuela` column to `format_spell_list()`. |
| `agent/tests/unit/test_payload_validation.py` | added test | Verified all 10 spell CSVs in `docs/manual/`, `hechizos_vil` → `magia_vil`, and no `"chi"` substring collisions. |
| `agent/tests/unit/test_csv_mongo_tool.py` | added tests | Verified `list_distinct_values`, `Escuela="Magia Vil"` labeling, boundary matching, live catalog summary, `"top 5"` Magia Vil listing, fail-closed unregistered magic types, and end-to-end subgraph cutoff. |
| `agent/tests/unit/test_spell_formatter.py` | added test | Verified `listame`/`top N` detection, limit extraction, and `Escuela` column rendering. |

## Diff Highlights

- `metadata.py`: `_match_keyword_tokens()` treats `_` as a token boundary and applies `(?<![a-z0-9])...(?![a-z0-9])`, eliminating `"chi"` matching inside `"hechizos"`, `"archivo"`, or `"chispa"`.
- `csv_catalog_store.py`: `list_distinct_values("spells", "Escuela")` returns live registered schools from MongoDB (using `distinct()` when supported and falling back cleanly for in-memory test fakes).
- `csv_mongo_tool.py`: `resolve_query_with_status()` validates requested magic schools against live registered `Escuela`/`Tipo` values before LLM/fallback querying and returns `([], "unregistered_magic_type")` instead of falling back to an unfiltered query.
- `subgraph.py`: Checks `csv_status == "unregistered_magic_type"` and returns `UNREGISTERED_MAGIC_TYPE_MESSAGE` deterministically without invoking generation LLM.

## Tests Added or Updated

- `agent/tests/unit/test_payload_validation.py::test_magia_vil_and_no_chi_substring_collision` — pins exact classification of all spell CSVs in `docs/manual/` and prevents `"chi"` substring collisions.
- `agent/tests/unit/test_csv_mongo_tool.py::test_magia_vil_import_distinct_values_and_catalog_summary` — pins `Escuela="Magia Vil"` import, `list_distinct_values()`, word-boundary matching, and catalog prompt exposure.
- `agent/tests/unit/test_csv_mongo_tool.py::test_resolve_query_magia_vil_top_list_and_unregistered_magic_type` — pins `"top 5"` Magia Vil ranking and fail-closed `unregistered_magic_type` responses across both fallback and direct `execute()`.
- `agent/tests/unit/test_csv_mongo_tool.py::test_rules_rag_subgraph_returns_deterministic_unregistered_magic_type_message` — pins end-to-end subgraph cutoff returning `"Ese tipo de magia no está registrada."` with `llm_invoked=False`.
- `agent/tests/unit/test_spell_formatter.py::test_spell_list_hint_limit_and_escuela_column` — pins `listame`/`top N` detection, limit extraction, and `Escuela` table column.

## Local Verification

- Commands run:
  - `agent\.venv\Scripts\python.exe -m pytest agent/tests/unit/test_payload_validation.py agent/tests/unit/test_csv_mongo_tool.py agent/tests/unit/test_spell_formatter.py agent/tests/unit/test_rules_rag_subgraph.py agent/tests/unit/test_chunkers_csv.py agent/tests/unit/test_harness_security.py -k "not test_ingest_csv_directory_imports_real_manual_csvs and not test_generation_and_fidelity_never_see_history" -v` → **70 passed, 2 deselected, 17 warnings in 2.58s**.
- Pre-existing unrelated failures observed in initial run (not modified by this fix):
  - `test_ingest_csv_directory_imports_real_manual_csvs`: asserts `"strength_skills" in names`, but `docs/manual/` now contains `cat_logo_de_habilidades_de_fuerza.csv` (all Magia Vil rows ingested cleanly into `spells`).
  - `test_generation_and_fidelity_never_see_history`: asserts `"dm-ai"` in `generation_calls` system prompt.

## Deviations from Assessment

- Used `decision="no_data_cutoff"` (existing `RulesRAGDecision` literal) when returning `UNREGISTERED_MAGIC_TYPE_MESSAGE`, keeping the strict Pydantic `RulesRAGResult` contract intact without introducing a breaking schema change.
- Kept `resolve_query_with_llm()` backwards-compatible by adding `resolve_query_with_status()` alongside it.

## Follow-ups

- Re-run ingestion on `docs/manual/` (especially `hechizos_vil.csv` and `gu_a_oficial_para_usuarios_de_magia_vil_v1_0.md`) so existing MongoDB `spells` rows (`Escuela: "Chi"` → `"Magia Vil"`) and Qdrant chunks (`categoria: "general"` → `"magia_vil"`) are updated.
- Separately update the two pre-existing failing unit tests (`test_ingest_csv_directory_imports_real_manual_csvs` and `test_generation_and_fidelity_never_see_history`) to match current corpus filenames/prompts.
