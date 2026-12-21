# Bug Verification: Retrieval misses, hallucinated rule exception, and LaTeX leaks in Corrida 5 (Mimir RAG)

- **Slug**: calibration-run5-failures
- **Tested**: 2026-12-21T18:30:30+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

All unit tests covering the fix pass (`152/152` across `test_rules_rag_*.py`, including the 6 new tests for `TC-D01`, `TC-F01`, `TC-B02`, and `_strip_latex_math()`). However, the live E2E reproduction from `assessment.md` (`uvicorn` + `ollama` `qwen3:4b-q4km` + `qdrant`) could not be exercised because all three local services are currently down, so the fix is marked **partial** pending a live Corrida 6 check.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | Probe `127.0.0.1:8000/health`, `127.0.0.1:11434/api/tags`, `127.0.0.1:6333/collections` and run E2E `POST /agent/query` for `TC-D01`, `TC-B02`, `TC-F01`, `TC-D03`, `TC-A03` | not-run | All three local services are down/unreachable (timed out). |
| New / updated tests | `agent\.venv\Scripts\pytest.exe agent\tests\unit\test_rules_rag_generation.py -v` | pass | `10 passed, 17 warnings in 0.31s` (includes `_strip_latex_math`, `generate_draft`, `regenerate_once`). |
| `rules_rag` regression suite | `$files = (Get-ChildItem "agent\tests\unit\test_rules_rag_*.py").FullName; agent\.venv\Scripts\pytest.exe $files -v` | pass | `152 passed, 17 warnings in 1.77s` across all 8 `rules_rag` unit test modules (including new `TC-D01`, `TC-F01`, `TC-B02` reranking tests). |
| Broader unit suite | `agent\.venv\Scripts\pytest.exe agent\tests\unit -q` | fail (unrelated) | `5 failed, 328 passed, 18 warnings in 7.90s`; all 5 failures are pre-existing/unrelated (`test_harness_security.py`, `test_langgraph_flow.py`, `test_v4_features.py`). |
| Lint / type-check | Check `agent\.venv\Scripts\` for `ruff`/`mypy`/`flake8`/`pyright`/`black` | not-run | No linter or type-checker installed in `agent\.venv\Scripts\`. |

## Output Excerpts

- `rules_rag` unit suite:
  ```text
  agent\tests\unit\test_rules_rag_retrieval.py::test_pre_cutoff_reranking_prefers_principios_fundamentales_for_tc_d01 PASSED [ 84%]
  agent\tests\unit\test_rules_rag_retrieval.py::test_pre_cutoff_reranking_retains_overview_talent_count_for_tc_f01 PASSED [ 84%]
  agent\tests\unit\test_rules_rag_retrieval.py::test_pre_cutoff_reranking_penalizes_spell_creation_checklist_on_tc_b02 PASSED [ 85%]
  ====================== 152 passed, 17 warnings in 1.77s =======================
  ```
- Generation LaTeX sanitizer tests:
  ```text
  ====================== 10 passed, 17 warnings in 0.31s =======================
  ```
- Broader unit suite (5 unrelated failures):
  ```text
  FAILED agent\tests\unit\test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset
  FAILED agent\tests\unit\test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources
  FAILED agent\tests\unit\test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context
  FAILED agent\tests\unit\test_v4_features.py::test_format_spell_list_summary_table
  FAILED agent\tests\unit\test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
  5 failed, 328 passed, 18 warnings in 7.90s
  ```
- Live service probe:
  ```text
  api_down: La operación sobrepasó el tiempo de espera.
  ollama_down: La operación sobrepasó el tiempo de espera.
  qdrant_down: La operación sobrepasó el tiempo de espera.
  ```

## Residual Risks

- **Live LLM & Qdrant behavior unverified:** Unit tests prove reranking heuristics and deterministic LaTeX stripping on synthetic chunks, but do not exercise actual Qdrant RRF scores or `qwen3:4b-q4km` compliance with the updated `FIDELITY_SYSTEM_PROMPT` on `TC-B02`.
- **Pre-existing unit test drift:** 5 tests in `test_harness_security.py`, `test_langgraph_flow.py`, and `test_v4_features.py` currently fail in the broader `agent\tests\unit` suite (e.g., `effective_rules_rag_score_threshold` is `0.25` instead of `0.48`, prompt/table wording changed in earlier work).
- **Secondary partial omissions:** `TC-E03`, `TC-B03`, `TC-B04`, and `TC-D02` noted in `assessment.md` were not modified by this fix and remain to be monitored in Corrida 6.

## Recommendation

Hold — deterministic unit verification passed (`152/152` in `rules_rag`, clean diff), but the live E2E reproduction against `qwen3:4b-q4km` and Qdrant could not be run while the local services are down. Start Qdrant, Ollama (`qwen3:4b-q4km`), and `uvicorn`, then run a targeted or full Corrida 6 against `TC-D01`, `TC-B02`, `TC-F01`, `TC-D03`, and `TC-A03` to confirm whether the bug can be closed and whether the GO threshold (`>= 85%` global, `0` zeros in Block A) is met.
