# Bug Fix: Retrieval recall misses, TC-B02 distraction chunk, and TC-A03 output-guard false positive (Corrida 6 / Reopened)

- **Slug**: calibration-run5-failures
- **Fixed**: 2026-12-21T18:45:00+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Applied the three targeted fixes from the reopened Corrida 6 assessment: (1) decoupled Qdrant candidate fetch depth (`candidate_k = max(per_query_k * 3, 15)`) from `total_k=6` inside `retrieve_and_merge()` so `_rerank_score()` can surface normative/overview chunks beyond rank 5, (2) broadened `_QUERY_COMBAT_INTERRUPT_RE` to match natural-language interruption phrasing from `TC-B02`, and (3) removed verbatim test-case column names from `GENERATION_SYSTEM_PROMPT` Rule 7 and added `output_guard` block-reason logging in `RulesRAGSubgraph._sources_safe_response()`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/rules_rag/retrieval.py` | modified | Set `candidate_k = max(per_query_k * 3, 15)` when calling `_search_one()` while keeping `EvidenceBundle.per_query_k` intact; broadened `_QUERY_COMBAT_INTERRUPT_RE` with `antes\s+de\s+completar\w*`, `me\s+golpean`, `pierdo\s+el\s+recurso`, `activ\w+\s+el\s+cd`, and `canalizaci[oó]n`. |
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Removed literal `(como \`Turnos\`, \`Enfriamiento\`, \`Canalizable\`, \`Acciones\`)` list from `GENERATION_SYSTEM_PROMPT` Rule 7 and replaced it with generic phrasing (`columnas sueltas sin la regla general pedida`). |
| `agent/src/dmai_agent/graph/rules_rag/subgraph.py` | modified | Updated `_sources_safe_response()` to accept optional `session_key` and log `result.blocked_reasons` via `logger.bind(**evt).warning(...)` using `build_harness_event()` when `result.action == "blocked"`; passed `state.get("session_key")` from `_node_respond_generated()`. |
| `agent/tests/unit/test_rules_rag_retrieval.py` | modified | Updated `test_retrieves_per_query_threshold_merge_dedup_and_cap` to assert `limit == 15` and `bundle.per_query_k == 5`; added tests for wider `candidate_k` rescue and exact `TC-B02` wording penalty. |
| `agent/tests/unit/test_rules_rag_subgraph.py` | modified | Added tests verifying `TC-A03`-style honest abstention passes `verify_output()` without `system_prompt_leak` and that `_sources_safe_response()` logs `blocked_reasons` on block. |

## Diff Highlights (optional)

- `retrieval.py`:
  - `candidate_k = max(per_query_k * 3, 15)` passed as `limit=candidate_k` to `_search_one()`, leaving `bundle.per_query_k = per_query_k` and slicing the reranked pool to `total_k`.
  - `_QUERY_COMBAT_INTERRUPT_RE` now matches `interrump\w*|interrupci[oó]n|silenci\w*|lanzamiento\s+prolongado|antes\s+de\s+completar\w*|me\s+golpean|pierdo\s+el\s+recurso|activ\w+\s+el\s+cd|canalizaci[oó]n`.
- `prompts.py`:
  - Rule 7 changed from `filas/columnas sin la regla general pedida (como \`Turnos\`, \`Enfriamiento\`, \`Canalizable\`, \`Acciones\`)` to `columnas sueltas sin la regla general pedida`.
- `subgraph.py`:
  - `_sources_safe_response()` logs `build_harness_event(event="harness_guardrail", failure_type=..., layer="output", reason=",".join(result.blocked_reasons) or "output_blocked", session_key=session_key)` when `result.action == "blocked"`.

## Tests Added or Updated

- `agent/tests/unit/test_rules_rag_retrieval.py::test_retrieves_per_query_threshold_merge_dedup_and_cap` — asserts retriever receives `limit=15` while `bundle.per_query_k` remains `5`.
- `agent/tests/unit/test_rules_rag_retrieval.py::test_retrieve_and_merge_fetches_wider_candidate_pool_before_cutoff` — confirms a normative chunk initially ranked at position 8 is rescued by `candidate_k=15` before slicing to `total_k=6`.
- `agent/tests/unit/test_rules_rag_retrieval.py::test_pre_cutoff_reranking_penalizes_spell_creation_checklist_on_tc_b02_natural_phrasing` — confirms the exact `TC-B02` wording penalizes `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo`.
- `agent/tests/unit/test_rules_rag_subgraph.py::test_tc_a03_honest_abstention_passes_output_guard_without_prompt_leak` — confirms `TC-A03`-style honest abstention mentioning `Turnos`, `Enfriamiento`, `Canalizable`, and `Acciones` returns `action == "allow"` with `blocked_reasons == []`.
- `agent/tests/unit/test_rules_rag_subgraph.py::test_sources_safe_response_logs_blocked_reasons` — confirms `harness_guardrail` warning with `blocked_reasons` is emitted when `verify_output()` blocks a response.

## Local Verification

- Commands run:
  - `d:\Github\DMAI\agent\.venv\Scripts\pytest.exe d:\Github\DMAI\agent\tests\unit\test_rules_rag_config.py d:\Github\DMAI\agent\tests\unit\test_rules_rag_contracts.py d:\Github\DMAI\agent\tests\unit\test_rules_rag_domain_filter.py d:\Github\DMAI\agent\tests\unit\test_rules_rag_fidelity.py d:\Github\DMAI\agent\tests\unit\test_rules_rag_generation.py d:\Github\DMAI\agent\tests\unit\test_rules_rag_query_rewriting.py d:\Github\DMAI\agent\tests\unit\test_rules_rag_retrieval.py d:\Github\DMAI\agent\tests\unit\test_rules_rag_subgraph.py -q` → **156 passed, 17 warnings in 1.82s**
- Manual checks: none (live Qdrant Cloud / Ollama E2E verification is deferred to `/speckit-bug-test`).

## Deviations from Assessment

- **Candidate depth configuration:** Per user confirmation, hardcoded `candidate_k = max(per_query_k * 3, 15)` in `retrieval.py` instead of exposing a new `RULES_RAG_CANDIDATE_K` setting in `config.py` (minimal change).
- **Live Qdrant probe deferred:** Skipped running a live `limit=15` Qdrant Cloud probe during this unit-fix pass to avoid initializing BGE-M3 / network calls locally. Live verification via `/speckit-bug-test` will confirm whether the `TC-D01` (`1. Principios Fundamentales`) and `TC-F01` (`42 Talentos asociados` preamble) chunks appear within ranks 6–15 above `score >= 0.25`.

## Follow-ups

- Run `/speckit-bug-test slug=calibration-run5-failures` against `qwen3:4b-q4km` and Qdrant Cloud (`dmai_manual`) to verify `TC-D01`, `TC-F01`, `TC-B02`, `TC-A03`, and `TC-D03`.
- If `TC-D01` or `TC-F01` still misses after increasing `candidate_k` to `15`, inspect the live Qdrant scores beyond rank 15 and consider adding an explicit overview heading / splitting `1. Principios Fundamentales` before re-ingesting.
- If `TC-A03` still hits `SAFE_OUTPUT_BLOCK_MESSAGE`, inspect the newly logged `rules_rag blocked response via output_guard: reasons=...` warning to identify the exact trigger.
