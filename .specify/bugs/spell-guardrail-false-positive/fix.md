# Bug Fix: False-positive `unregistered_magic_type` guardrail on specific spells and "escuela arcana"

- **Slug**: spell-guardrail-false-positive
- **Fixed**: 2026-12-25
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Tightened `_SPELLS_DE_PHRASE_RE` and rule 2 of `resolve_requested_magic_school()` so an optional `escuela (de ...)` filler phrase is stripped before school matching and singular `"hechizo de <nombre>"` lookups no longer trigger a fail-closed `unregistered_magic_type` rejection. Also aligned canonical magic school labels to the confirmed 1-word lowercase convention (`arcano`, `sombra`, `nigromancia`, `naturaleza`, `vil`, `elemental`, `luz`, `elune`, `chi`) across `csv_mongo_tool.py`, `spell_formatter.py`, and `csv_catalog_store.py`, keeping legacy multi-word/capitalized labels as lookup aliases.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Updated `_MAGIC_SCHOOL_ALIASES` to canonical 1-word lowercase labels; broadened `_MAGIC_SCHOOL_SLUG_ALIASES` to legacy multi-word/plural DB labels (`magia arcana`, `magia vil`, `sombras`, `luz sagrada`); updated `_SPELLS_DE_PHRASE_RE` with named groups (`noun`, `escuela`, `phrase`) to strip optional `escuela (de ...)`; restricted rule-2 fail-closed `("unregistered", None)` to explicit `escuela <X>` or plural `hechizos/conjuros/sortilegios/spells de <X>`. |
| `agent/src/dmai_agent/graph/spell_formatter.py` | modified | Aligned `_ESCUELA_DISPLAY_LABELS` to canonical 1-word lowercase labels (`arcano`, `vil`, `sombra`, `luz`, `elune`, `chi`, `elemental`, `naturaleza`, `nigromancia`). |
| `agent/src/dmai_agent/persistence/csv_catalog_store.py` | modified | Aligned `CATEGORIA_ESCUELA_LABELS` to canonical 1-word lowercase labels. |
| `agent/tests/unit/test_csv_mongo_tool.py` | modified | Updated 3 existing school-label assertions (`sombra`, `chi`, `vil`) and added 2 regression tests for singular spell lookup and `escuela` prefix matching/rejection. |
| `agent/tests/unit/test_spell_formatter.py` | modified | Updated 2 table assertions from `Magia Vil` / `Magia Arcana` to `vil` / `arcano`. |
| `agent/tests/unit/test_ingest_cli.py` | modified | Updated 1 `Escuela` assertion from `Magia Arcana` to `arcano`. |

## Diff Highlights (optional)

```python
_SPELLS_DE_PHRASE_RE = re.compile(
    r"\b(?P<noun>hechizos?|conjuros?|sortilegios?|spells?)\s+de\s+"
    r"(?:la\s+|los\s+|las\s+|el\s+|lo\s+)?"
    r"(?P<escuela>escuela\s+(?:de\s+(?:la\s+|los\s+|las\s+|el\s+|lo\s+)?)?)?"
    r"(?P<phrase>[a-z0-9]+(?:\s+[a-z0-9]+)?)",
    re.IGNORECASE,
)
```

```python
# Only fail closed for explicit "escuela <X>" or plural "hechizos de <X>";
# singular "hechizo de <nombre>" may be a specific spell lookup (e.g. "bola de fuego").
if (has_escuela or is_plural) and re.match(r"^[a-z]+$", first_word) and len(first_word) >= 3:
    return "unregistered", None
```

## Tests Added or Updated

- `agent/tests/unit/test_csv_mongo_tool.py::test_specific_spell_lookup_does_not_trigger_unregistered_magic_type` — verifies `"Busca el hechizo de bola de fuego"` does not return `unregistered_magic_type` and retrieves `Bola de fuego` from `spells`.
- `agent/tests/unit/test_csv_mongo_tool.py::test_escuela_prefix_resolves_registered_school_and_rejects_unregistered` — verifies `"escuela arcana"` resolves to both canonical `arcano` and legacy `Magia Arcana`, `"escuela de sombra"` resolves to `sombra`, and both plural/singular `"escuela cronomancia"` still fail closed as `unregistered`.
- `agent/tests/unit/test_csv_mongo_tool.py::test_resolve_query_magia_vil_top_list_and_unregistered_magic_type` — updated `Escuela: vil` assertion while preserving all unknown-query fail-closed assertions (`"magia de sangre"`, `"hechizos de cronomancia"`, `"hechizos arcanos"`).
- `agent/tests/unit/test_csv_mongo_tool.py::test_unified_spells_collection_multiple_schools_and_scoped_delete` — updated `Escuela` assertion to `"sombra"`.
- `agent/tests/unit/test_csv_mongo_tool.py::test_magia_vil_import_distinct_values_and_catalog_summary` — updated `Escuela` assertions to `"chi"` and `"vil"`.
- `agent/tests/unit/test_spell_formatter.py::test_spell_list_hint_limit_and_escuela_column` — updated expected table value to `vil`.
- `agent/tests/unit/test_spell_formatter.py::test_format_single_and_list_spell_support_redesigned_snake_case_schema` — updated expected table value to `arcano`.
- `agent/tests/unit/test_ingest_cli.py::test_ingest_manual_directory_uses_mongodb_registry_and_indexes_md_txt_csv` — updated expected `Escuela` value to `arcano`.

## Local Verification

- Commands run:
  - `cd agent; .\.venv\Scripts\python.exe -m pytest tests/unit/test_csv_mongo_tool.py tests/unit/test_spell_formatter.py tests/unit/test_ingest_cli.py -q --tb=short` → `54 passed, 18 warnings in 1.14s`
  - `cd agent; .\.venv\Scripts\python.exe -m pytest tests/unit/test_rules_rag_subgraph.py tests/unit/test_rules_rag_domain_filter.py tests/unit/test_rules_rag_contracts.py -q --tb=short` → `86 passed, 17 warnings in 1.39s`
- Manual checks: None.

## Deviations from Assessment

- None regarding the root cause or proposed remediation. The optional telemetry enhancement in `agent/src/dmai_agent/graph/rules_rag/subgraph.py` (`guardrail_layer`/`guardrail_reason` on `unregistered_magic_type` cutoffs) was intentionally omitted to keep the change minimal.
- `_MAGIC_SCHOOL_SLUG_ALIASES` was generalized from `dict[str, str]` to `dict[str, tuple[str, ...]]` mapping canonical 1-word lowercase labels (`arcano`, `vil`, `sombra`, `luz`) to legacy multi-word/plural DB values (`magia arcana`, `magia vil`, `sombras`, `luz sagrada`) so existing MongoDB collections remain compatible without requiring an immediate migration.

## Follow-ups

- Re-ingest spell CSVs (or migrate existing MongoDB `spells` documents) if production still stores legacy multi-word capitalized `Escuela` values like `Magia Arcana`, `Magia Vil`, `Sombras`, or `Luz Sagrada`.
- Optional: populate `guardrail_layer` and `guardrail_reason` on `unregistered_magic_type` cutoffs in `agent/src/dmai_agent/graph/rules_rag/subgraph.py` for easier telemetry triage.
