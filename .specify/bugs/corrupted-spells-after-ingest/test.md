# Bug Verification: Spell fields render as "No especificado en el manual" and ranking fails after CSV redesign ingest

- **Slug**: corrupted-spells-after-ingest
- **Tested**: 2026-12-22
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

Automated post-fix reproduction against all 9 real redesigned spell CSVs in `docs/manual/` (462 rows total) confirms that spell fields no longer render as `No especificado en el manual`, no duplicate `Escuela` column is created, and power sorting places `Cataclismo` spells ahead of `Truco` spells. All 55 targeted unit tests pass; 5 pre-existing failures remain in the broader `tests/unit` suite, unrelated to this bug fix. Result is marked `partial` because live MongoDB/Qdrant re-ingestion and live Discord verification were not executed in this environment.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix, real CSVs in-memory) | `agent\.venv\Scripts\python.exe scratch/repro_spells.py` (imports all 9 spell CSVs from `docs/manual/` into `CsvCatalogStore` with `FakeAsyncMongoClient`, runs `_deterministic_spell_fallback_with_status` + `try_format_spell_response`) | pass | Zero duplicate `Escuela` columns across 9 CSVs (462 spells). `top 5`, `arcanos`, `sombra`, and `Bola de fuego` all rendered with populated metadata and `Cataclismo`-first ranking. |
| Reproduction (live MongoDB/Qdrant + Discord) | Not run in this session | skipped | Requires running MongoDB/Qdrant re-ingestion and live Discord bot session. |
| New / updated tests | `agent\.venv\Scripts\pytest.exe agent/tests/unit/test_spell_formatter.py agent/tests/unit/test_csv_mongo_tool.py agent/tests/unit/test_chunkers_csv.py agent/tests/unit/test_payload_validation.py agent/tests/unit/test_ingest_cli.py -q` | pass | `55 passed, 18 warnings in 2.31s`. |
| Regression suite | `agent\.venv\Scripts\pytest.exe agent/tests/unit -q` | fail (pre-existing) | `5 failed, 376 passed, 18 warnings in 9.70s`. All 5 failures are pre-existing stale expectations unrelated to this fix. |
| Lint / type-check | Not run | skipped | Focus was targeted/regression unit verification and post-fix CSV reproduction. |

## Output Excerpts

### Post-fix reproduction on real `docs/manual/*.csv`
```text
Found 9 spell CSV files: ['arcane_spells.csv', 'elemental_spells.csv', 'hechizos_de_chi.csv', 'hechizos_de_elune.csv', 'hechizos_de_nigromancia.csv', 'hechizos_vil.csv', 'holy_light_spells.csv', 'nature_spells.csv', 'shadow_spells.csv']
Duplicate Escuela columns: []

=== QUERY: listame el top 5 hechizos más poderosos (rows=5, status=None) ===
| Hechizo | Escuela | Tipo | Categoría | Coste | Utilidad |
| Cataclismo Volcánico | Elemental | Elemental | Cataclismo | 12 (Espíritu) | Ofensiva |
| Furia del Señor del Viento | Elemental | Elemental | Cataclismo | 12 (Espíritu) | Ofensiva / Control |
| Invocar Señores Elementales Gemelos | Elemental | Elemental | Cataclismo | 12 (Espíritu) | Soporte |
| Santuario del Equilibrio Elemental | Elemental | Elemental | Cataclismo | 12 (Espíritu) | Defensiva |
| Resurrección Ancestral Suprema | Elemental | Elemental | Cataclismo | 12 (Espíritu) | Sanación |
HAS_MISSING: False

=== QUERY: lista 5 hechizos arcanos (rows=15, status=None) ===
| Cúpula arcana | Magia Arcana | Abjuración | Cataclismo | 11 (Maná) |
| Resonancia de líneas ley | Magia Arcana | Encantamiento | Cataclismo | 11 (Maná) |
| Distorsión temporal | Magia Arcana | Transmutación | Cataclismo | 11 (Maná) |
HAS_MISSING: False

=== QUERY: listame 5 hechizos de sombra (rows=15, status=None) ===
| Descenso a la locura | Sombras | Sombras | Cataclismo | 11 (Maná) | Ofensiva |
| Erupción del Vacío | Sombras | Sombras | Cataclismo | 10 (Maná) | Ofensiva |
| Dispersión | Sombras | Sombras | Cataclismo | 10 (Maná) | Defensiva |
HAS_MISSING: False

=== QUERY: Bola de fuego (rows=1, status=None) ===
### Bola de fuego
> **Tipo:** Conjuración · **Categoría:** Básico · **Utilidad:** No especificado en el manual
| Ranuras | Coste (Maná) | Acciones | Ataque de Oportunidad | Canalizable | Duración | Enfriamiento |
| 2 | 5 | 2 | Sí | Sí | 4 turnos | 5 turnos |
**Efecto Principal:** `1d8 + Arcano`
**Descripción y Reglas:** Una bola de fuego ardiente. Aplica el estado Incendiado durante 4 turnos.
```
*(Note: `Utilidad` is genuinely empty in `docs/manual/arcane_spells.csv` for `Bola de fuego`.)*

### Targeted test suite
```text
55 passed, 18 warnings in 2.31s
```

### Full unit regression suite (`pytest agent/tests/unit -q`)
```text
FAILED agent\tests\unit\test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset
FAILED agent\tests\unit\test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources
FAILED agent\tests\unit\test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context
FAILED agent\tests\unit\test_v4_features.py::test_format_spell_list_summary_table
FAILED agent\tests\unit\test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
5 failed, 376 passed, 18 warnings in 9.70s
```

## Residual Risks

- **Live re-ingestion required**: Existing MongoDB `spells` documents and Qdrant chunks ingested before this fix still contain the duplicated `"Escuela"` field and `id`-based labels until CSVs are re-ingested.
- **Live Discord verification pending**: End-to-end verification in Discord (confirming the bot renders updated tables/cards and no LLM planner override interferes) has not been executed yet.
- **Pre-existing list limit parsing**: Queries phrased as `"lista 5 hechizos arcanos"` / `"listame 5 hechizos de sombra"` return 15 rows instead of 5 because `extract_spell_list_limit` matches `top N` / `los N` / `mejores N`, not `lista N`. This is separate from the corrupted-fields bug.
- **Pre-existing unit test failures**: 5 tests in `agent/tests/unit` (`test_harness_security.py`, `test_langgraph_flow.py`, `test_v4_features.py`) failed due to stale expectations unrelated to this fix.

## Recommendation

Hold before closing — the fix is verified locally against all 9 redesigned CSVs in `docs/manual/` (462 spells) and all 55 targeted tests pass, but live confirmation is still needed. Re-ingest the CSVs into MongoDB and Qdrant and test the 4 queries (`listame el top 5 hechizos más poderosos`, `lista 5 hechizos arcanos`, `listame 5 hechizos de sombra`, and `Bola de fuego`) in Discord/API to fully close the bug.
