# Bug Verification: False-positive `unregistered_magic_type` guardrail on specific spells and "escuela arcana"

- **Slug**: spell-guardrail-false-positive
- **Tested**: 2026-12-25
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

The original symptoms no longer reproduce locally: `"Busca el hechizo de bola de fuego"` no longer triggers `unregistered_magic_type`, and `"Listame 5 hechizos de la escuela arcana que sean de 1 ranura de hechizo"` resolves correctly against both canonical (`arcano`) and legacy (`Magia Arcana`) school values while unknown schools (`cronomancia`, `magia de sangre`) still fail closed. All targeted unit tests and rules RAG regression tests pass, though the result is marked `partial` because 5 unrelated pre-existing failures exist in the full `tests/unit` suite, lint/type-check tools are not installed, and live MongoDB/Discord end-to-end verification was not performed.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | `python.exe -c "... resolve_requested_magic_school(...) ..."` in `agent/` | pass | Tested all 8 query/school combinations covering specific spell lookup, canonical/legacy `escuela arcana`, `escuela cronomancia`, `magia de sangre`, `hechizos de cronomancia`, and `hechizos arcanos`. |
| New / updated tests | `cd agent; .\.venv\Scripts\python.exe -m pytest tests/unit/test_csv_mongo_tool.py tests/unit/test_spell_formatter.py tests/unit/test_ingest_cli.py -q --tb=short` | pass | `54 passed, 18 warnings in 0.95s` |
| Rules RAG regression suite | `cd agent; .\.venv\Scripts\python.exe -m pytest tests/unit/test_rules_rag_subgraph.py tests/unit/test_rules_rag_domain_filter.py tests/unit/test_rules_rag_contracts.py -q --tb=short` | pass | `86 passed, 17 warnings in 1.35s` |
| Full unit regression suite | `cd agent; .\.venv\Scripts\python.exe -m pytest tests/unit -q --tb=short` | fail | `5 failed, 450 passed, 18 warnings in 19.10s` — all 5 failures are pre-existing and unrelated to this fix (details below). |
| Lint / type-check | Checked `.\.venv\Scripts\` for `ruff`, `mypy`, `pyright` | not-run | None of `ruff`, `mypy`, or `pyright` are installed in `agent\.venv`. |
| Live MongoDB / Discord E2E | Production query via Discord bot against live MongoDB | skipped | Requires live production/staging environment and MongoDB instance. |

## Output Excerpts

Post-fix reproduction check (`resolve_requested_magic_school`):

```text
'Busca el hechizo de bola de fuego' | schools=['arcano', 'vil', 'sombra'] => (None, None)
'Listame 5 hechizos de la escuela arcana que sean de 1 ranura de hechizo' | schools=['arcano', 'vil'] => ('registered', {'Escuela': 'arcano'})
'Listame 5 hechizos de la escuela arcana que sean de 1 ranura de hechizo' | schools=['Magia Arcana', 'Magia Vil'] => ('registered', {'Escuela': 'Magia Arcana'})
'Listame 5 hechizos de la escuela cronomancia' | schools=['arcano', 'vil'] => ('unregistered', None)
'hechizos de magia de sangre' | schools=['arcano', 'vil'] => ('unregistered', None)
'hechizos de cronomancia' | schools=['arcano', 'vil'] => ('unregistered', None)
'hechizos arcanos' | schools=['vil'] => ('unregistered', None)
'hechizos arcanos' | schools=['arcano'] => ('registered', {'Escuela': 'arcano'})
```

Targeted and Rules RAG suites:

```text
54 passed, 18 warnings in 0.95s
86 passed, 17 warnings in 1.35s
```

Full `tests/unit` suite summary (all 5 failures confirmed unrelated to the diff in `csv_mongo_tool.py`, `spell_formatter.py`, `csv_catalog_store.py`):

```text
FAILED tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset  (assert 0.25 == 0.48)
FAILED tests/unit/test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources  (missing "NUNCA rellenes vacíos" in Mimir prompt)
FAILED tests/unit/test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context  (missing "CONTRADICCIONES" in Mimir prompt)
FAILED tests/unit/test_v4_features.py::test_format_spell_list_summary_table  (expects table without Escuela column)
FAILED tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks  (assert md is not None)
5 failed, 450 passed, 18 warnings in 19.10s
```

## Residual Risks

- Live MongoDB `spells` collection values and Discord end-to-end flow were not exercised in this run; re-ingesting or migrating legacy capitalized/multi-word `Escuela` values (e.g., `Magia Arcana`, `Magia Vil`, `Sombras`, `Luz Sagrada`) is still recommended when convenient, though `_MAGIC_SCHOOL_SLUG_ALIASES` provides backward compatibility.
- The 5 pre-existing failures in `tests/unit` (`test_harness_security.py`, `test_langgraph_flow.py`, `test_v4_features.py`) were not addressed by this fix and remain failing.
- Telemetry `guardrail_layer` / `guardrail_reason` remain `null` on `unregistered_magic_type` cutoffs (intentionally deferred in `fix.md`).

## Recommendation

Hold pending quick live verification in Discord/staging against the production MongoDB `spells` collection — locally, the bug fix itself is verified and no longer reproduces either reported symptom. Once live queries for `"Busca el hechizo de bola de fuego"` and `"Listame 5 hechizos de la escuela arcana que sean de 1 ranura de hechizo"` succeed in Discord, close the bug. Track the 5 pre-existing unit test failures separately.
