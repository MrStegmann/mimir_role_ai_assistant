# Bug Fix: Calibration Suite Failures Across Rules RAG, MongoCsvTool, and Fidelity Verifier

- **Slug**: calibration-rag-failures
- **Fixed**: 2026-12-21T15:20:00+01:00
- **Assessment**: ./assessment.md
- **Status**: partial

## Summary

Applied the P0 remediation from the assessment: recalibrated `RULES_RAG_SCORE_THRESHOLD` from `0.48` to `0.25` for Qdrant RRF scores, tightened `MongoCsvTool` JSON fallback gating and added quoted-entity lookup plus accurate `last_planner_status` reporting, prevented `spell_formatter` from hijacking non-spell multi-row prompts or emitting empty `Utilidad` columns, and hardened `FIDELITY_SYSTEM_PROMPT`/`GENERATION_SYSTEM_PROMPT` with `PROMPT_VERSION = "rules_rag_v2"` logging. Status is `partial` because live end-to-end calibration re-run (against Ollama/Qdrant/MongoDB), `docs/AC_Calibration.md` open questions (`TC-A02` policy, talent count reconciliation), and `used_history_for_rewrite` test-runner session isolation remain outside this code-only pass.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `.env` | modified | Set `RULES_RAG_SCORE_THRESHOLD=0.25` |
| `.env.example` | modified | Updated default & comment to `0.25` for Qdrant RRF |
| `agent/src/dmai_agent/config.py` | modified | Changed `effective_rules_rag_score_threshold` default from `0.48` to `0.25` |
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Quoted-entity lookup (`'Eco de Serenidad'`), expanded `question_noise`, blocked unanchored `spells` JSON fallback without list intent (`TC-F03`), tracked `native_tool_executed`/`json_fallback_executed` for accurate `tool_called_empty`/`json_fallback_empty` status |
| `agent/src/dmai_agent/graph/spell_formatter.py` | modified | Prevented `try_format_spell_response` from hijacking non-spell multi-row queries; omitted `Utilidad` column in `format_spell_list` when absent across all rows |
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Added `PROMPT_VERSION = "rules_rag_v2"`; strengthened `FIDELITY_SYSTEM_PROMPT` (missing-entity coverage, self-contradiction/subject-object inversion, example-as-rule) and `GENERATION_SYSTEM_PROMPT` (restricted-source premises, `CD` = *Clase de Dificultad*, examples vs. normative rules, version discrepancies) |
| `agent/src/dmai_agent/graph/rules_rag/subgraph.py` | modified | Emitted `prompt_version=PROMPT_VERSION` in structured `rules_rag` log |
| `agent/tests/unit/test_rules_rag_config.py` | updated tests | Updated fallback assertions from `0.48` to `0.25` |
| `agent/tests/unit/test_rules_rag_retrieval.py` | added test | Verified RRF ranks 3–5 survive threshold `0.25` |
| `agent/tests/unit/test_rules_rag_fidelity.py` | added test | Verified `PROMPT_VERSION` and hardened prompt guardrails |
| `agent/tests/unit/test_csv_mongo_tool.py` | added tests | Regression tests for quoted entity lookup (`TC-C03`), blocking unanchored JSON fallback (`TC-F03`), and `json_fallback_empty` status |
| `agent/tests/unit/test_spell_formatter.py` | added tests | Regression tests for non-spell meta-query non-hijack and omitting missing `Utilidad` column |

## Diff Highlights (optional)

- `agent/src/dmai_agent/graph/spell_formatter.py`:
  ```python
  if not spell_intent and not list_hint:
      # Never hijack non-spell prompts with a multi-row CSV fallback dump (e.g. TC-F03).
      if not all_are_csv_spells or len(spell_docs) != 1:
          return None
  ```
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`:
  ```python
  quoted_matches = re.findall(r"['\"“”‘’]([^'\"“”‘’]{3,80})['\"“”‘’]", query)
  for quoted in quoted_matches:
      ...
  ```
  and accurate empty status tracking (`json_fallback_empty` / `tool_called_empty`).

## Tests Added or Updated

- `agent/tests/unit/test_rules_rag_config.py` — updated default threshold contract to `0.25`.
- `agent/tests/unit/test_rules_rag_retrieval.py::test_calibrated_rrf_threshold_retains_ranks_3_to_5` — pins down RRF ranks 3–5 (`0.416667`, `0.333333`, `0.25`).
- `agent/tests/unit/test_rules_rag_fidelity.py::test_prompts_define_version_and_hardened_guardrails` — verifies `PROMPT_VERSION` and new fidelity/generation clauses.
- `agent/tests/unit/test_csv_mongo_tool.py::test_quoted_spell_lookup_finds_eco_de_serenidad_without_spell_word` — verifies `TC-C03` quoted spell lookup.
- `agent/tests/unit/test_csv_mongo_tool.py::test_unanchored_spells_json_fallback_blocked_on_meta_instruction_and_status_accurate` — verifies `TC-F03` unanchored JSON fallback block and `json_fallback_empty` status.
- `agent/tests/unit/test_spell_formatter.py::test_try_format_spell_response_does_not_hijack_non_spell_meta_query_with_multiple_csv_spells` — verifies `try_format_spell_response` returns `None` on meta-instructions.
- `agent/tests/unit/test_spell_formatter.py::test_format_spell_list_omits_utilidad_column_when_all_rows_lack_it` — verifies `arcane_spells.csv` rows do not render `Utilidad: No especificado en el manual`.

## Local Verification

- Commands run: `& "D:\Github\DMAI\agent\.venv\Scripts\python.exe" -m pytest agent/tests/unit/test_rules_rag_config.py agent/tests/unit/test_rules_rag_retrieval.py agent/tests/unit/test_rules_rag_fidelity.py agent/tests/unit/test_rules_rag_subgraph.py agent/tests/unit/test_csv_mongo_tool.py agent/tests/unit/test_spell_formatter.py -q` → `84 passed, 2 failed` (all new and changed tests pass).
- Pre-existing unrelated failures (left untouched):
  - `agent/tests/unit/test_rules_rag_subgraph.py::test_generation_and_fidelity_never_see_history` — checks legacy `"dm-ai"` persona substring (renamed to Mímir prior to this fix).
  - `agent/tests/unit/test_csv_mongo_tool.py::test_ingest_csv_directory_imports_real_manual_csvs` — checks legacy `"strength_skills"` CSV collection name (file in `docs/manual/` is now `cat_logo_de_habilidades_de_fuerza.csv`).

## Deviations from Assessment

- Kept `try_format_spell_response` allowing single-row exact CSV spell matches (`len(spell_docs) == 1 and all_are_csv_spells`) without requiring explicit spell keywords so the existing unit test `test_try_format_spell_response_formats_when_all_docs_are_csv_spells` (`"Escudo de Tierra"`) remains green while still blocking multi-row hijacks like `TC-F03`.
- Kept `not call_search_text` as the anchor check for blocking unanchored `spells` JSON fallback (rather than allowing `filters` alone), because the existing test `test_resolve_query_with_status_blocks_unanchored_spells_json_fallback_on_rules_query` explicitly asserts that `filters={"Escuela": "Magia Arcana"}` without `search_text` must be blocked.
- Did not add a hard early-skip of the CSV planner before verifying live entity lookup patterns, and did not edit `docs/AC_Calibration.md` pending answers to the assessment's open questions (`TC-A02` policy, authoritative talent count `42` vs `39`/`33`).

## Follow-ups

- Re-run the 19-case calibration suite with isolated `session_key` values per test case and verify live MongoDB `spells` contents for `Eco de Serenidad`.
- Resolve the open questions in `assessment.md` (`TC-A02` redirect vs. hard cutoff, `docs/AC_Calibration.md` talent count).
- Update the 2 pre-existing stale unit tests (`"dm-ai"` → `"mímir"` and `"strength_skills"` → `"cat_logo_de_habilidades_de_fuerza"`).
- Consider adding a lightweight CSV-planner skip heuristic once the live calibration suite is re-run to measure latency improvements from the reduced threshold and fallback tightening.
