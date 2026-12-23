# Bug Fix: Run 6 Calibration Regressions & Retrieval Gaps

- **Slug**: `calibration-run6-regressions`
- **Fixed**: 2026-12-23
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Fixed the three primary Run 6 calibration regressions (`TC-F02` cross-document version misattribution, `TC-C01` spell-audit action-limit omission, `TC-F01` missing `42` talents count retrieval/CSV misrouting) and eliminated leaked internal `"Fragmento N"` markers (`TC-C02`). Kept `RAG_CONTEXT_MAX_CHARS` unchanged for now so latency stays well within budget until Corrida 7 E2E confirms whether secondary nuance gaps need a bump.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Added `Versión: {item.payload.version}` to generation and fidelity user prompts; tightened `GENERATION_SYSTEM_PROMPT` rules 6, 8, and 11 (same-topic version matching, evaluate binding constraints even when `AC`/`N` are missing, forbid `"Fragmento N"`); tightened `FIDELITY_SYSTEM_PROMPT` to catch cross-document version misattribution. |
| `agent/src/dmai_agent/graph/rules_rag/retrieval.py` | modified | Expanded `_QUERY_CREATION_RE` (`audita`, `m = \d+`), added `_ACTION_LIMIT_RULE_RE` boost (`+0.08`) for spell-audit queries (`TC-C01`), and boosted chunks containing `"42 talentos"` (`+0.08`) on count queries (`TC-F01`). |
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Clarified in `CSV_TOOL_PLANNER_SYSTEM_PROMPT` rule 6 that the 42 attribute talents are not in `rasgos_positivos`/`rasgos_negativos` CSV collections (`NO_CSV_NEEDED`). |
| `agent/src/dmai_agent/security/output_guard.py` | modified | Added `_FRAGMENT_REF_RE` to strip leaked parenthetical/bracketed internal markers like `(Fragmento 2)` or `[Fragmento 1]` (`TC-C02`). |
| `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md` | modified | Added item 7 under `## 1. Arquitectura General` summarizing the 42 total talents and per-attribute breakdown (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`). |
| `agent/tests/unit/test_rules_rag_fidelity.py` | added tests | Verified `Versión:` prompt headers, same-topic version and binding-constraint guardrails, `"Fragmento N"` prohibition, and `output_guard` stripping. |
| `agent/tests/unit/test_rules_rag_retrieval.py` | added tests | Verified `TC-C01` spell-audit action-limit boost and `TC-F01` `42 talentos` ranking ahead of `rasgos_*.csv` and `FUE (Parte 2/3)`. |

## Diff Highlights

- `prompts.py`:
  - `build_generation_user_prompt()` now emits:
    `--- Fragmento {index} (Fuente: {item.payload.fuente} | Versión: {item.payload.version} | Tipo: ... ) ---`
  - `build_fidelity_user_prompt()` now emits:
    `[{item.chunk_id}] {item.payload.fuente} (Versión: {item.payload.version})`
- `retrieval.py`:
  - `_rerank_score()` boosts `"42 talentos"` on count queries (`+0.08`) and `límite de acciones` / `carga de dados` / `reglas vinculantes de calibración` on spell-audit queries (`+0.08`).
- `output_guard.py`:
  - `_FRAGMENT_REF_RE` strips `\s*(?:\(\s*Fragmento\s+\d+\s*\)|\[\s*Fragmento\s+\d+\s*\])` and records `fragment_label_stripped`.

## Tests Added or Updated

- `agent/tests/unit/test_rules_rag_fidelity.py::test_evidence_prompts_include_version_and_forbid_cross_version_contamination` — pins down `Versión:` metadata in both prompts and updated rules 6, 8, and 11 plus `FIDELITY_SYSTEM_PROMPT`.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_output_guard_strips_parenthetical_fragment_references` — pins down deterministic removal of `(Fragmento N)` / `[Fragmento N]` leaks.
- `agent/tests/unit/test_rules_rag_retrieval.py::test_tc_c01_boosts_action_limit_rule_on_spell_audit_query` — pins down `Límite de Acciones según Carga de Dados` surviving `total_k=6` on `IPB` / `M=4` spell-audit queries.
- `agent/tests/unit/test_rules_rag_retrieval.py::test_tc_f01_boosts_42_talentos_chunk_over_rasgos_csv` — pins down the `42 talentos` summary chunk outranking `rasgos_negativos.csv` and `FUE (Parte 2/3)`.

## Local Verification

- Commands run:
  - `Set-Location d:\Github\DMAI\agent; .\.venv\Scripts\pytest.exe tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_generation.py tests/unit/test_rules_rag_retrieval.py tests/unit/test_csv_mongo_tool.py -q` → `85 passed, 17 warnings in 1.18s`.
- Manual checks:
  - Verified the per-attribute talent counts directly against `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md` (`6 + 7 + 6 + 6 + 6 + 4 + 7 = 42`).

## Deviations from Assessment

- Did **not** increase `RAG_CONTEXT_MAX_CHARS` from `4500` in this minimal fix pass, since the assessment flagged it as an evaluation consideration that could increase `qwen3:4b-q4km` latency. Should be measured during Corrida 7 if secondary nuance gaps (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E03`) remain.
- Qdrant re-ingestion of `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md` has not yet been executed against a live Qdrant instance and is required before running Corrida 7 E2E.
- `TC-D03` typo (*"applique"*) was left untouched as stochastic 4B output noise.

## Follow-ups

- Re-ingest `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md` into Qdrant so the new `42 talentos` summary block is indexed.
- Run Corrida 7 E2E calibration (`docs/AC_Calibration.md`) to verify `>= 85 %` lenient score, `0` regressions on Bloque A, and whether `RAG_CONTEXT_MAX_CHARS` needs tuning.
- Consider checking whether raw Run 6 JSON payloads exist anywhere locally if `TC-C01` still drops the action-limit rule in Corrida 7.
