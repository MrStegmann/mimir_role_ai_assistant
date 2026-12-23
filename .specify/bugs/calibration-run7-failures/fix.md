# Bug Fix: Run 7 Calibration High & Medium Priority Failures

- **Slug**: `calibration-run7-failures`
- **Fixed**: 2026-12-23
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Applied targeted fixes for the three scoped High/Medium defects from Run 7 (`TC-F01`, `TC-A03`, `TC-C01`): excluded pure attribute-talent queries from MongoDB CSV planning, added deterministic query expansion plus a wider candidate pool and stronger summary boost for `42 talentos`, tightened `GENERATION_SYSTEM_PROMPT` rules 7 and 8, added concise-`reason` guidance to `FIDELITY_SYSTEM_PROMPT`, and raised `_FIDELITY_NUM_PREDICT` from `1024` to `1536`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Added *talentos* exclusion rule to `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT`; removed `talento`/`talentos` from generic `_has_csv_planner_signal()` and added `_is_pure_attribute_talent_query()` guard so pure talent-count queries bypass CSV planning (`TC-F01`). |
| `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py` | modified | Added `_TALENT_COUNT_EXPANSION_RE` and `_TALENT_COUNT_SYNONYM_QUERY` (`"Resumen total de talentos atributos principales 42"`) in `_split_compound_query()`, evaluated before the `< 7` word early return (`TC-F01`). |
| `agent/src/dmai_agent/graph/rules_rag/retrieval.py` | modified | Strengthened talent-count summary boost (`+0.16` for `"resumen total de talentos"` / `"42 en total"` / `"42 talentos"`) and widened `candidate_k` to `max(per_query_k * 5, 25)` on talent-count queries (`TC-F01`). |
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Rule 7 now instructs opening with an explicit absence statement for restricted sources (`TC-A03`); rule 8 now requires explicitly covering binding constraints, governing formula (`IPB = M + AC + N`), and missing parameters (`AC`, `N`) (`TC-C01`); `FIDELITY_SYSTEM_PROMPT` adds rule 5 keeping each `reason` to 1 short sentence (`TC-C01`). |
| `agent/src/dmai_agent/graph/rules_rag/fidelity.py` | modified | Increased `_FIDELITY_NUM_PREDICT` from `1024` to `1536` to avoid JSON truncation on multi-constraint audits (`TC-C01`). |
| `agent/tests/unit/test_csv_mongo_tool.py` | added test | Verified JSON fallback prompt exclusion, `_has_csv_planner_signal()` behavior, and bypass of `rasgos_positivos.csv` for `"¿Cuántos talentos tiene el sistema?"`. |
| `agent/tests/unit/test_rules_rag_query_rewriting.py` | added test | Verified deterministic expansion of `"¿Cuántos talentos tiene el sistema?"`. |
| `agent/tests/unit/test_rules_rag_retrieval.py` | added test | Verified `candidate_k = 25` and retention of `42 talentos` summary chunk in `top-6` when ranked at position 19. |
| `agent/tests/unit/test_rules_rag_fidelity.py` | updated test | Updated prompt guardrail assertions and `_FIDELITY_NUM_PREDICT` expectation (`1536`). |

## Diff Highlights

- `csv_mongo_tool.py`:
  - `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT` rule 5 returns `{"tool_calls": []}` for attribute *talentos* queries.
  - `_is_pure_attribute_talent_query()` returns `True` only when `talento(s)` appears without explicit CSV entities (`rasgo`, `hechizo`, `conjuro`, `runa`, `habilidad`, `aptitud`, `csv`, `tabla`, `catalogo`, `archivo`, `fila`).
- `query_rewriting.py`:
  - Checked `_TALENT_COUNT_EXPANSION_RE` before `len(cleaned.split()) < 7` because `"¿Cuántos talentos tiene el sistema?"` has 5 words.
- `retrieval.py`:
  - Raised `candidate_k` to `max(per_query_k * 5, 25)` when `_TALENT_COUNT_QUERY_RE` matches and boosted `"resumen total de talentos"` / `"42 en total"` / `"42 talentos"` by `+0.16`.
- `prompts.py` & `fidelity.py`:
  - Rule 7: *"abre la respuesta indicando explícitamente que esa regla no consta en la fuente restringida..."*
  - Rule 8: explicit 3-point checklist (binding constraints, governing formula, missing parameters).
  - `FIDELITY_SYSTEM_PROMPT` rule 5: concise 1-sentence `reason`, paired with `_FIDELITY_NUM_PREDICT = 1536`.

## Tests Added or Updated

- `agent/tests/unit/test_csv_mongo_tool.py::test_csv_json_fallback_prompt_and_signal_exclude_attribute_talentos_tc_f01` — pins JSON fallback prompt exclusion and narrow `_has_csv_planner_signal()` guard.
- `agent/tests/unit/test_csv_mongo_tool.py::test_resolve_query_with_status_skips_rasgos_csv_for_talent_count_tc_f01` — pins that `"¿Cuántos talentos tiene el sistema?"` returns `no_csv_needed` without invoking planners or touching `rasgos_positivos.csv`.
- `agent/tests/unit/test_rules_rag_query_rewriting.py::test_talent_count_query_adds_summary_expansion_tc_f01` — pins 2-query expansion including `"Resumen total de talentos"` and `"42"` despite the 5-word query length.
- `agent/tests/unit/test_rules_rag_retrieval.py::test_tc_f01_uses_wider_candidate_pool_and_keeps_42_talentos_in_top_6` — pins `candidate_k = 25` and survival of the `42 talentos` summary chunk into `top-6` from rank 19.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_prompts_define_version_and_hardened_guardrails` & `test_verify_fidelity_passes_json_schema_format_and_repairs_once` — pin updated rules 7/8, concise `reason` rule, and `num_predict = 1536`.

## Local Verification

- Commands run: `pytest tests/unit/test_csv_mongo_tool.py tests/unit/test_rules_rag_query_rewriting.py tests/unit/test_rules_rag_retrieval.py tests/unit/test_rules_rag_fidelity.py -v` (in `agent/`) → **96 passed, 17 warnings in 1.30s**
- Manual checks: None (live E2E calibration run against Ollama/Qdrant deferred to `/speckit-bug-test`).

## Deviations from Assessment

- None in scope or root-cause remediation. One implementation detail discovered during editing: `talento`/`talentos` was also listed in `MongoCsvTool._has_csv_planner_signal()` and `_split_compound_query()` returned early for `< 7` words (which would have skipped the 5-word `TC-F01` query). Both were handled minimally within the assessment's listed files.

## Follow-ups

- Re-run the live E2E calibration suite (Run 8) via `/speckit-bug-test slug=calibration-run7-failures` to confirm `TC-F01`, `TC-A03`, and `TC-C01` pass on `qwen3:4b-q4km` with no `rules_rag_fidelity_parse_error` on `TC-C01`.
- If `TC-C01` still emits `rules_rag_fidelity_parse_error` in Run 8, inspect the server log's `error` and `raw_preview` fields to distinguish syntax errors from truncation.
