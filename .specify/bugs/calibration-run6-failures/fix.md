# Bug Fix: TC-D01 retrieval miss, TC-B02 distraction chunk contamination, and multi-var LaTeX leak (Corrida 6)

- **Slug**: calibration-run6-failures
- **Fixed**: 2026-12-22T11:07:30+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Split the rune vulnerability/Opportunity Attack rule into its own concise `### Vulnerabilidad Rúnica y Ataque de Oportunidad (Tipos 1 a 4)` subsection in the runas manual and re-ingested only that document into Qdrant Cloud `dmai_manual` (raising `TC-D01` from rank 10 / `score=0.1769` to rank 1 / `score=1.0000`), strengthened and added explicit eviction of creation-workflow distraction chunks on combat-interruption queries in `retrieval.py` (evicting `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` from `TC-B02`'s top 6), and broadened `_LATEX_SIMPLE_INLINE_RE` in `generation.py` to strip comma-separated variable assignments such as `$M = 0, N = -2$`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `docs/manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md` | modified | Added `### Vulnerabilidad Rúnica y Ataque de Oportunidad (Tipos 1 a 4)` above item 5 and `### Reglas de Duración y Restricciones de Tipo 1` above item 6; re-ingested only this document (18 chunks) into Qdrant Cloud `dmai_manual` |
| `agent/src/dmai_agent/graph/rules_rag/retrieval.py` | modified | Added `+0.12` boost for rune + AdO queries when body contains `"ataque de oportunidad"` and `"tipos 1 a 4"`; increased `_CREATION_WORKFLOW_RE` penalty from `-0.08` to `-0.25`; filtered creation-workflow chunks out of the candidate pool on combat-interruption queries when non-creation alternatives exist |
| `agent/src/dmai_agent/graph/rules_rag/generation.py` | modified | Broadened `_LATEX_SIMPLE_INLINE_RE` with `_LATEX_ASSIGN_TERM` to match comma-separated inline assignments like `$M = 0, N = -2$` while preserving currency prose |
| `agent/tests/unit/test_rules_rag_retrieval.py` | modified | Added regression tests for `TC-B02` eviction from top `total_k=6` and `TC-D01` boost above higher-scoring examples |
| `agent/tests/unit/test_rules_rag_generation.py` | modified | Added parametrized cases for comma-separated inline LaTeX assignments and currency preservation |

## Diff Highlights (optional)

- `retrieval.py` (`retrieve_and_merge`):
  - Evicts `_CREATION_WORKFLOW_RE` matches before reranking/slicing when `_QUERY_COMBAT_INTERRUPT_RE` matches and `_QUERY_CREATION_RE` does not (whenever non-creation alternatives exist).
  - Adds `+0.12` in `_rerank_score()` for rune + AdO queries when `"ataque de oportunidad"` and `"tipos 1 a 4"` appear in the chunk text.
  - Strengthens `_CREATION_WORKFLOW_RE` penalty from `-0.08` to `-0.25`.
- `generation.py`:
  - Uses `_LATEX_ASSIGN_TERM = r"[A-Za-z_]{1,4}\s*[=<>≤≥]\s*[+-]?\d+(?:[.,]\d+)?"` with `(?:\s*,\s*{_LATEX_ASSIGN_TERM})*` inside `_LATEX_SIMPLE_INLINE_RE`.
- `docs/manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md`:
  - Isolates item 5 (`Compensación por Vulnerabilidad Rúnica`) under `### Vulnerabilidad Rúnica y Ataque de Oportunidad (Tipos 1 a 4)`.

## Tests Added or Updated

- `agent/tests/unit/test_rules_rag_retrieval.py::test_tc_b02_evicts_creation_workflow_from_top_total_k_6` — verifies `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` is evicted from `total_k=6` even when few chunks clear `threshold=0.25`.
- `agent/tests/unit/test_rules_rag_retrieval.py::test_tc_d01_surfaces_vulnerability_rule_with_tipos_1_a_4_above_examples` — verifies the rune vulnerability rule enters top `total_k=6` even when `Ejemplo A/B` have higher raw scores.
- `agent/tests/unit/test_rules_rag_generation.py::test_strip_latex_math_cases` — added `$M = 0, N = -2$`, `$M = 4, AC = 1, N = -2$`, and `"Cuesta $10 y luego $20."`.

## Local Verification

- **Baseline Qdrant Cloud probe** (`limit=25, score_threshold=0.0`):
  - `TC-D01`: `1. Principios Fundamentales de Diseño y Balance (Parte 1/2)` (`len=2037`) was rank **10**, `score=0.1769` (below `threshold=0.25`); `3. Matriz Maestra de Calibración Rúnica (v1.2)` (`len=1408`) was rank **12**, `score=0.1465`.
  - `TC-B02`: Only 7 chunks scored `≥ 0.25` (`0.5244` down to `0.2540`), explaining why `-0.08` (and even `-0.25`) alone failed to evict `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` from top `total_k=6`.
- **Commands run:**
  - `pytest agent/tests/unit/test_rules_rag_retrieval.py agent/tests/unit/test_rules_rag_generation.py -q` → `37 passed, 17 warnings in 0.87s`
  - Single-document re-ingestion of `docs/manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md` (`doc_id=gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2`, 18 chunks) into `dmai_manual` → succeeded.
- **Post-reingest live `retrieve_and_merge()` verification** (`threshold=0.25, per_query_k=5, total_k=6`):
  - `TC-D01`: `1. Principios Fundamentales de Diseño y Balance` (`len=1538`, containing `### Vulnerabilidad Rúnica y Ataque de Oportunidad (Tipos 1 a 4)`) jumped to **rank 1 (`score=1.0000`)**.
  - `TC-B02`: `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` was **completely evicted** from the 6 returned chunks; `10. Silenciado / Interrumpido` ranked `sources[1]` (`score=0.3788`).

## Deviations from Assessment

- For `TC-B02`, a `-0.25` rerank penalty alone was insufficient because only 7 chunks cleared `threshold=0.25` (`0.5244 - 0.25 = 0.2744 > 0.2540`). The fix therefore uses both the `-0.25` penalty **and** explicit filtering of `_CREATION_WORKFLOW_RE` chunks when non-creation alternatives exist (the alternative explicitly noted in the assessment's Preferred remediation).

## Follow-ups

- Restart any stale `uvicorn` process on port `8000` (or run verification against a fresh server) before executing `/speckit-bug-test slug=calibration-run6-failures`.
- Re-run live E2E verification for `TC-D01` and `TC-B02` (and optionally the full watchlist) against `qwen3:4b-q4km`.
- Secondary coverage items (`TC-F01` per-attribute breakdown, `TC-E03`, `TC-B03`, `TC-B04`, `TC-D02`) remain out of scope for this fix.
