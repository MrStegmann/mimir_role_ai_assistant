# Bug Fix: Calibration Runs 8–11 Ceiling (Deterministic Code/Prompt Fixes)

- **Slug**: calibration-run8-11-ceiling
- **Fixed**: 2026-12-23
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Applied the preferred deterministic code and prompt remediations from the assessment to eliminate `generate_draft()` stochastic temperature drift, enforce the missing-in-CSV notice (`TC-A03`) deterministically instead of relying solely on LLM compliance, clarify user-premise-violation handling in `FIDELITY_SYSTEM_PROMPT` while trimming `GENERATION_SYSTEM_PROMPT` Rule #8, and log bounded evidence-budget truncation diagnostics. Model switching (`8B–14B`) and fail-closed `no_data_cutoff` relaxation were intentionally left unchanged pending calibration re-measurement.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/rules_rag/generation.py` | modified | Lowered `generate_draft()` default `temperature` from hardcoded `0.25` to `0.0` (now an overridable parameter) and removed `top_k=40, top_p=0.9` to match `regenerate_once()` deterministic sampling. |
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Added explicit user-premise-violation clause to `FIDELITY_SYSTEM_PROMPT` Rule #2; trimmed `GENERATION_SYSTEM_PROMPT` Rule #8 while preserving required constraints; added `summarize_evidence_budget()` diagnostic helper. |
| `agent/src/dmai_agent/graph/rules_rag/subgraph.py` | modified | Added `_apply_csv_restriction_notice()` invoked in `_node_respond_verified()` for CSV-only queries with `csv_rows_used == 0`; logged `evidence_budget_chunks` in the final `rules_rag` event. |
| `agent/tests/unit/test_rules_rag_generation.py` | added test | Verified `generate_draft()` uses `temperature=0.0` and omits `top_k`/`top_p` by default. |
| `agent/tests/unit/test_rules_rag_fidelity.py` | updated / added test | Checked `FIDELITY_SYSTEM_PROMPT` contains the user-premise-violation rule and added `test_summarize_evidence_budget_reports_truncation`. |
| `agent/tests/unit/test_rules_rag_subgraph.py` | updated / added test | Updated `test_subgraph_forces_deterministic_temperature_for_every_llm_step` to expect `[0.0, 0.0, 0.0]`; added tests for CSV restriction notice prepend and de-duplication. |

## Diff Highlights

- `generation.py`:
  ```python
  async def generate_draft(
      ...,
      context_max_chars: int | None = None,
      temperature: float = 0.0,
  ) -> str:
      ...
      raw = await _invoke(
          ...,
          temperature=temperature,
          think=False,
          options={"num_predict": 1024, "repeat_penalty": 1.08},
      )
  ```
- `subgraph.py`:
  ```python
  def _apply_csv_restriction_notice(query: str, response_text: str, csv_rows_used: int) -> str:
      if csv_rows_used != 0:
          return response_text
      if not _CSV_ONLY_QUERY_RE.search(query or ""):
          return response_text
      cleaned = (response_text or "").strip()
      if _CSV_MISSING_NOTICE_RE.search(cleaned):
          return cleaned
      return f"{_CSV_MISSING_NOTICE}\n\n{cleaned}" if cleaned else _CSV_MISSING_NOTICE
  ```
- `prompts.py`:
  Added to `FIDELITY_SYSTEM_PROMPT` Rule #2:
  `Señalar que una propuesta del usuario viola la evidencia ("X viola la regla Y porque Y exige Z") DEBE marcarse "supported" siempre que la evidencia confirme que Y exige Z.`

## Tests Added or Updated

- `agent/tests/unit/test_rules_rag_generation.py::test_generate_draft_uses_deterministic_temperature_by_default` — confirms `temperature=0.0` and removal of `top_k`/`top_p` in `generate_draft()`.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_prompts_define_version_and_hardened_guardrails` — asserts the user-premise-violation clause in `FIDELITY_SYSTEM_PROMPT` and preserves all existing prompt guardrails after trimming Rule #8.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_summarize_evidence_budget_reports_truncation` — verifies chunk-level `truncated`, `chars`, and `full_chars` diagnostics.
- `agent/tests/unit/test_rules_rag_subgraph.py::test_subgraph_forces_deterministic_temperature_for_every_llm_step` — updated expectation from `[0.0, 0.25, 0.0]` to `[0.0, 0.0, 0.0]`.
- `agent/tests/unit/test_rules_rag_subgraph.py::test_csv_restricted_query_prepends_notice_when_csv_rows_zero` — pins deterministic `"Esa regla no consta en el CSV."` prefix for CSV-restricted queries with `csv_rows_used == 0`.
- `agent/tests/unit/test_rules_rag_subgraph.py::test_csv_restricted_query_does_not_duplicate_existing_notice` — ensures the notice is not duplicated when the LLM already includes it.

## Local Verification

- Commands run: `Set-Location d:\Github\DMAI\agent; .venv\Scripts\pytest.exe tests/unit/test_rules_rag_generation.py tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_subgraph.py -q` → `58 passed, 17 warnings in 1.43s`
- Manual checks: none (live E2E calibration against Ollama deferred to `/speckit-bug-test`).

## Deviations from Assessment

- None against the Preferred remediation. The optional alternative items (upgrading the verifier/generator model to `8B–14B` and relaxing fail-closed `no_data_cutoff` when `unsupported_count == 1`) were intentionally not applied so the deterministic fixes can be measured cleanly first.
- `test_subgraph_forces_deterministic_temperature_for_every_llm_step` asserted the old `[0.0, 0.25, 0.0]` temperatures and was updated to `[0.0, 0.0, 0.0]`.

## Follow-ups

- Run a back-to-back `19/19` E2E calibration pair via `/speckit-bug-test slug=calibration-run8-11-ceiling` to measure variance reduction, `TC-A03` compliance, `TC-C01` verifier false-positive rate, and inspect `evidence_budget_chunks` for `TC-B03`, `TC-D02`, `TC-E03`, and `TC-F01`.
- Based on those results, decide whether to evaluate a stronger verifier/generator model (`8B–14B`) to clear the `>= 70 %` strict threshold.
