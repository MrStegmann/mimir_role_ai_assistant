# Bug Verification: Calibration Suite Failures Across Rules RAG, MongoCsvTool, and Fidelity Verifier

- **Slug**: calibration-rag-failures
- **Tested**: 2026-12-21T15:21:00+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: failed

## Summary

All 7 new/updated unit tests recorded in `fix.md` pass, confirming the RRF threshold change (`0.25`), quoted-entity CSV lookup (`Eco de Serenidad`), unanchored JSON fallback block (`TC-F03`), `json_fallback_empty` status, `PROMPT_VERSION` logging, and multi-row hijack prevention. However, running the **full unit regression suite** (`306` tests) revealed **2 regressions introduced by the fix**: a genuine behavioral regression in `try_format_spell_response` when a valid single CSV spell is paired with a Qdrant chunk (`test_try_format_spell_response_ignores_qdrant_chunks`), and an un-updated threshold contract test (`test_rules_rag_score_threshold_stays_048_when_unset`). End-to-end live reproduction of the 19-case calibration suite against Ollama/Qdrant/MongoDB was not run.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix, live 19-case suite) | Discord DM / `RulesRAGSubgraph.ainvoke()` against Ollama, Qdrant, MongoDB | skipped | Requires live local services and multi-minute LLM calibration run; not executed automatically without explicit consent. |
| New / updated tests (fix.md suite) | `pytest agent/tests/unit/test_rules_rag_config.py agent/tests/unit/test_rules_rag_retrieval.py agent/tests/unit/test_rules_rag_fidelity.py agent/tests/unit/test_rules_rag_subgraph.py agent/tests/unit/test_csv_mongo_tool.py agent/tests/unit/test_spell_formatter.py -q` | fail | `84 passed, 2 failed` — all new/updated tests pass; 2 failures are pre-existing stale tests (`"dm-ai"` persona, `"strength_skills"` collection name). |
| Regression suite (full unit suite) | `pytest agent/tests/unit/ -q --tb=no` | fail | `299 passed, 7 failed` — **2 regressions from this fix** (`test_harness_security.py`, `test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks`) + 5 pre-existing stale tests. |
| Lint / type-check | `python -m ruff --version; python -m mypy --version` | not-run | Neither `ruff` nor `mypy` is installed in `agent/.venv`. |

## Output Excerpts

### Targeted suite (`fix.md` files)
```text
FAILED agent\tests\unit\test_rules_rag_subgraph.py::test_generation_and_fidelity_never_see_history
FAILED agent\tests\unit\test_csv_mongo_tool.py::test_ingest_csv_directory_imports_real_manual_csvs
2 failed, 84 passed, 17 warnings in 1.74s
```

### Full unit regression suite
```text
FAILED agent\tests\unit\test_csv_mongo_tool.py::test_ingest_csv_directory_imports_real_manual_csvs
FAILED agent\tests\unit\test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset
FAILED agent\tests\unit\test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources
FAILED agent\tests\unit\test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context
FAILED agent\tests\unit\test_rules_rag_subgraph.py::test_generation_and_fidelity_never_see_history
FAILED agent\tests\unit\test_v4_features.py::test_format_spell_list_summary_table
FAILED agent\tests\unit\test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
7 failed, 299 passed, 18 warnings in 7.53s
```

### Regressions caused by the fix
1. `agent\tests\unit\test_harness_security.py:345` — un-updated threshold contract test:
   ```text
   assert s.effective_rules_rag_score_threshold == 0.48
   E AssertionError: assert 0.25 == 0.48
   ```
2. `agent\tests\unit\test_v4_features.py:121` — genuine behavioral regression (single CSV spell lookup `"Explícame Bola de fuego"` mixed with a Qdrant chunk now returns `None` because `not spell_intent and not list_hint` rejects `not all_are_csv_spells`):
   ```text
   md = try_format_spell_response("Explícame Bola de fuego", [csv_spell, qdrant_spell_like_chunk])
   assert md is not None
   E AssertionError: assert None is not None
   ```

### Pre-existing unrelated failures (5)
- `test_rules_rag_subgraph.py::test_generation_and_fidelity_never_see_history` — checks legacy `"dm-ai"` persona string (renamed to Mímir prior to this fix).
- `test_csv_mongo_tool.py::test_ingest_csv_directory_imports_real_manual_csvs` — checks legacy `"strength_skills"` collection name (`docs/manual/` now uses `cat_logo_de_habilidades_de_fuerza.csv`).
- `test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources` — checks legacy `"NUNCA rellenes vacíos"` in `workflow.py`'s `ANTI_CONTAMINATION_SYSTEM_PROMPT`.
- `test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context` — checks legacy `"CONTRADICCIONES"` in `workflow.py`'s `ANTI_CONTAMINATION_SYSTEM_PROMPT`.
- `test_v4_features.py::test_format_spell_list_summary_table` — expects `| Hechizo | Tipo | Categoría | Coste | Utilidad |`, while output now includes `Escuela` column (`| Hechizo | Escuela | Tipo | Categoría | Coste |...`).

## Residual Risks

- The **live 19-case calibration suite** (`docs/calibration_results.md`) has not been re-run post-fix, so real-world impact on weighted AC score (`26.7%` baseline), `verify_fidelity` false positives (`TC-B01`, `B03`, `C02`, `C03`, `D01`, `E03`, `F03`), and `44.6 s`–`95.8 s` latency spikes remains unverified.
- `Eco de Serenidad` presence in the live MongoDB `spells` collection is still unconfirmed.
- `used_history_for_rewrite` cross-test leakage (shared `session_key`) is not yet fixed in the calibration runner.
- Open questions in `assessment.md` remain unresolved: `TC-A02` policy (hard cutoff vs. partial redirect) and authoritative talent count (`42` vs. `39`/`33`).
- `agent/.venv` has no configured linter/type-checker (`ruff`, `mypy`).

## Recommendation

**Hold / fix regressions before closing.** Run `/speckit-bug-fix` (or re-assess if needed with `/speckit-bug-assess`) to: (1) relax the guard in `agent/src/dmai_agent/graph/spell_formatter.py` so a single matching CSV spell is still formatted when paired with Qdrant chunks (e.g., matching the spell's `Nombre` against the query rather than requiring `all_are_csv_spells`), and (2) update `agent/tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset` to reflect the calibrated `0.25` default. Once unit regressions are green, re-run the 19-case live calibration suite with isolated `session_key` values per test case to verify end-to-end resolution.
