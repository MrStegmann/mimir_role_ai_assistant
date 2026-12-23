# Bug Verification: Calibration Runs 8–11 Ceiling (Deterministic Code/Prompt Fixes)

- **Slug**: calibration-run8-11-ceiling
- **Tested**: 2026-12-23
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

All 58 targeted unit tests covering the deterministic fixes in `generation.py`, `prompts.py`, and `subgraph.py` pass, and the changes match the preferred remediation from `assessment.md`. However, the fix is marked `partial` because the live back-to-back `19/19` E2E calibration reproduction against `http://127.0.0.1:8000/agent/query` (`qwen3:4b-q4km`) could not be executed (the local API was not running), and the broader unit suite reported 5 unrelated failures in untouched modules.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | `Invoke-WebRequest http://127.0.0.1:8000/health -TimeoutSec 2` + `19/19` E2E calibration pair | not-run | Local API at `http://127.0.0.1:8000` timed out (not running); live stochastic-variance, `TC-A03`, and `TC-C01` checks require Ollama + API. |
| New / updated tests | `pytest tests/unit/test_rules_rag_generation.py tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_subgraph.py -v --tb=short` | pass | `58 passed, 17 warnings in 1.40s` (includes deterministic `temperature=0.0`, CSV restriction notice prepend/dedup, user-premise-violation prompt clause, and `summarize_evidence_budget()`). |
| Regression suite | `pytest tests/unit -q --tb=short` | fail | `5 failed, 437 passed, 18 warnings in 8.48s`; all 5 failures are in untouched modules (`test_harness_security.py`, `test_langgraph_flow.py`, `test_v4_features.py`). |
| Lint / type-check | `Test-Path .venv\Scripts\ruff.exe; Test-Path .venv\Scripts\mypy.exe` | not-run | Neither `ruff` nor `mypy` is installed in `agent\.venv\Scripts`. |
| Diff inspection | `git status -s; git diff --stat; git diff agent/src/` | pass | Only the 3 source files and 3 unit test files listed in `fix.md` were modified (`164 insertions(+), 5 deletions(-)`). |

## Output Excerpts

- Targeted unit tests:
  ```text
  ======================= 58 passed, 17 warnings in 1.40s =======================
  ```
- Local API health check:
  ```text
  La operación sobrepasó el tiempo de espera.
  ```
- Full agent unit suite (`5 failed, 437 passed`):
  ```text
  FAILED tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset
  FAILED tests/unit/test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources
  FAILED tests/unit/test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context
  FAILED tests/unit/test_v4_features.py::test_format_spell_list_summary_table
  FAILED tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
  5 failed, 437 passed, 18 warnings in 8.48s
  ```

## Residual Risks

- Live E2E behavior on `qwen3:4b-q4km` is unverified: stochastic drift reduction (`temperature=0.0`), `TC-A03` opening disclaimer compliance, `TC-C01` verifier false-positive rate, and `TC-D03` / Rule #8 trimming side effects have not yet been measured end-to-end.
- `evidence_budget_chunks` diagnostics are wired in `subgraph.py` but not yet inspected on real retrieved bundles for `TC-B03`, `TC-D02`, `TC-E03`, and `TC-F01`.
- As noted in `assessment.md`, deterministic code/prompt fixes alone are unlikely to break the `>= 70 %` strict threshold on `qwen3:4b-q4km` without evaluating a stronger verifier/generator model (`8B–14B`).
- The 5 failing unit tests in `test_harness_security.py`, `test_langgraph_flow.py`, and `test_v4_features.py` reflect pre-existing drift between code/env defaults (e.g., `effective_rules_rag_score_threshold == 0.25` vs `0.48`, `ANTI_CONTAMINATION_SYSTEM_PROMPT`, and spell table columns) and their assertions, unrelated to this fix.

## Recommendation

Hold — unit verification passed (`58/58`), but the live E2E reproduction was not exercised. Start the local agent API + Ollama and run a back-to-back `19/19` calibration pair to confirm variance reduction, `TC-A03`/`TC-C01` behavior, and `evidence_budget_chunks` truncation diagnostics; then decide whether to close this bug or evaluate a stronger verifier/generator model (`8B–14B`). Separately, triage the 5 unrelated failures in `tests/unit`.
