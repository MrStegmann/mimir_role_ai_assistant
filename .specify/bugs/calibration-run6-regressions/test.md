# Bug Verification: Run 6 Calibration Regressions & Retrieval Gaps

- **Slug**: calibration-run6-regressions
- **Tested**: 2026-12-23
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

All targeted unit tests added and related to the fix commit (`a9f4914`) pass (`85 passed`), confirming the prompt `Versión:` metadata, same-topic version guardrails, `TC-C01` action-limit rerank boost, `TC-F01` `42 talentos` rerank boost, and `TC-C02` `(Fragmento N)` stripping. However, the result is **partial** because the live E2E reproduction (Corrida 7 against `http://127.0.0.1:8000/agent/query` with Qdrant and `qwen3:4b-q4km`) could not be executed — local services on ports `8000`, `6333`, and `11434` are down, and `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md` has not yet been re-ingested into Qdrant. Additionally, the broader `tests/unit` suite reports 5 pre-existing failures outside the files changed by `a9f4914`.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | Check ports `8000`, `6333`, `11434` via `Test-NetConnection`; live E2E from `assessment.md` (`docs/AC_Calibration.md`) | skipped | All three services are offline (`TcpTestSucceeded: False`), and Qdrant re-ingestion of `gu_a_oficial_de_atributos_y_talentos_v1_0.md` is still pending. |
| New / updated tests | `pytest tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_generation.py tests/unit/test_rules_rag_retrieval.py tests/unit/test_csv_mongo_tool.py -q` | pass | `85 passed, 17 warnings in 1.00s` (includes all 4 new regression tests from `fix.md`). |
| Regression suite | `pytest tests/unit -q` | fail | `5 failed, 427 passed, 18 warnings in 8.27s`. All 5 failures are in unrelated files not touched by `a9f4914` (`test_harness_security.py`, `test_langgraph_flow.py`, `test_v4_features.py`). |
| Lint / type-check | Checked `agent/.venv/Scripts` for linters/type-checkers | not-run | No `ruff`, `flake8`, or `mypy` installed in the project virtualenv. |
| Manual doc & commit check | `git show --stat a9f4914` and read `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md:25-65` | pass | Item 7 (`Resumen total de talentos (42 en total)`) with per-attribute breakdown is present on disk (lines 43–50); note the manual file itself was not part of commit `a9f4914`. |

## Output Excerpts

- **Targeted unit tests**:
  ```text
  85 passed, 17 warnings in 1.00s
  ```
- **Full unit suite (`tests/unit`)**:
  ```text
  FAILED tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset
  FAILED tests/unit/test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources
  FAILED tests/unit/test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context
  FAILED tests/unit/test_v4_features.py::test_format_spell_list_summary_table
  FAILED tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
  5 failed, 427 passed, 18 warnings in 8.27s
  ```
- **Local service availability**:
  ```text
  Port 8000 open: False
  Port 6333 open: False
  Port 11434 open: False
  ```

## Residual Risks

- **E2E unverified**: Without running Corrida 7 against the live stack (`qwen3:4b-q4km`, Qdrant, FastAPI), it is not yet proven that the `>= 85 %` lenient GO threshold in `docs/AC_Calibration.md` is met or that `TC-F02`, `TC-C01`, `TC-F01`, and `TC-C02` resolve end-to-end.
- **Pending Qdrant re-ingestion**: The new `42 talentos` summary block in `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md` is not yet indexed in Qdrant, and that manual file is not committed in `a9f4914`.
- **Secondary nuances deferred**: `RAG_CONTEXT_MAX_CHARS` remains at `4500`, so the secondary nuance gaps (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E03`) may persist until evaluated in Corrida 7.
- **Pre-existing unit test drift**: 5 unrelated tests in `tests/unit` currently fail (`test_harness_security.py`, `test_langgraph_flow.py`, `test_v4_features.py`) and should be reconciled separately so CI/local regression runs stay green.

## Recommendation

Hold — do not close the bug yet. Unit-level fixes are verified, but end-to-end calibration reproduction (Corrida 7) has not been executed. Re-ingest `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md` into Qdrant, start Ollama (`qwen3:4b-q4km`), Qdrant, and the FastAPI server, and run Corrida 7 against `docs/AC_Calibration.md` to confirm `TC-F02`, `TC-C01`, `TC-F01`, `TC-C02`, and the `>= 85 %` lenient threshold before closing.
