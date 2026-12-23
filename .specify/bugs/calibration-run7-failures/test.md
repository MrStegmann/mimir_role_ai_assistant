# Bug Verification: Run 7 Calibration High & Medium Priority Failures

- **Slug**: `calibration-run7-failures`
- **Tested**: 2026-12-23T13:02:33+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

All 96 unit tests covering the modified files (`csv_mongo_tool.py`, `query_rewriting.py`, `retrieval.py`, `prompts.py`, `fidelity.py`) pass, confirming the deterministic routing, query expansion, reranking boost, prompt updates, and fidelity token budget changes. However, the result is **partial** because the live E2E reproduction suite against `POST http://127.0.0.1:8000/agent/query` (`qwen3:4b-q4km`, Qdrant, MongoDB) was not executed — none of those local services are running — and 5 pre-existing, unrelated unit test failures appear in the broader `tests/unit` suite.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | Check ports `8000` (API), `11434` (Ollama), `6333` (Qdrant), `27017` (MongoDB) for Run 8 E2E (`TC-F01`, `TC-A03`, `TC-C01`) | skipped | All 4 ports returned `False`; live E2E reproduction against `qwen3:4b-q4km` could not be executed in this session. |
| New / updated tests | `agent\.venv\Scripts\pytest.exe tests/unit/test_csv_mongo_tool.py tests/unit/test_rules_rag_query_rewriting.py tests/unit/test_rules_rag_retrieval.py tests/unit/test_rules_rag_fidelity.py -v` | pass | 96 passed, 17 warnings in 1.12s. Covers `TC-F01` CSV bypass, query expansion, `candidate_k = 25` + `42 talentos` boost, rules 7/8 prompt guardrails, concise `reason` rule, and `_FIDELITY_NUM_PREDICT = 1536`. |
| Regression suite | `agent\.venv\Scripts\pytest.exe tests/unit -q` | fail | 431 passed, 5 failed, 18 warnings in 8.42s. All 5 failures are in files untouched by this fix (`test_harness_security.py`, `test_langgraph_flow.py`, `test_v4_features.py`). |
| Lint / type-check | Check `agent\.venv\Scripts\` for `ruff`, `mypy`, `pyright`, `flake8` | not-run | None of these tools are installed in `agent\.venv`. |

## Output Excerpts

Targeted unit tests:
```text
======================= 96 passed, 17 warnings in 1.12s =======================
```

Full unit regression suite (`tests/unit`):
```text
FAILED tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset
FAILED tests/unit/test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources
FAILED tests/unit/test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context
FAILED tests/unit/test_v4_features.py::test_format_spell_list_summary_table
FAILED tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
5 failed, 431 passed, 18 warnings in 8.42s
```

Local service port check:
```text
port 8000 : False
port 11434 : False
port 6333 : False
port 27017 : False
```

## Residual Risks

- **Unverified LLM/E2E behavior (`TC-F01`, `TC-A03`, `TC-C01`)**: Unit tests verify the deterministic guards, candidate pool, boost, prompts, and `_FIDELITY_NUM_PREDICT = 1536`, but cannot guarantee that `qwen3:4b-q4km` follows tightened rules 7/8 or avoids `rules_rag_fidelity_parse_error` on `TC-C01` without running Run 8 E2E.
- **Uninspected `TC-C01` raw parse error**: If `TC-C01` still emits `rules_rag_fidelity_parse_error` in Run 8, server log `error` and `raw_preview` fields are needed to distinguish JSON syntax errors from token truncation.
- **Pre-existing unrelated unit failures**: 5 tests fail in `test_harness_security.py`, `test_langgraph_flow.py`, and `test_v4_features.py` (threshold default `0.25` vs `0.48`, `workflow.py` prompt/timeout behavior, and spell summary table column formatting). None were caused by the files modified in `fix.md`.

## Recommendation

Hold — unit-level remediation is verified (`96/96` targeted tests pass with no regressions attributable to the fix), but live E2E reproduction against Ollama (`qwen3:4b-q4km`), Qdrant, MongoDB, and the FastAPI server (`port 8000`) has not been exercised. Start the local stack and run E2E calibration Run 8 to confirm `TC-F01`, `TC-A03`, and `TC-C01` pass end-to-end (and check server logs for zero `rules_rag_fidelity_parse_error` events on `TC-C01`) before closing this bug.
