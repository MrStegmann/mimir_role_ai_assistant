# Bug Assessment: TC-D01 retrieval miss, TC-B02 distraction chunk contamination, and multi-var LaTeX leak (Corrida 6)

- **Slug**: calibration-run6-failures
- **Created**: 2026-12-22T10:39:20+01:00
- **Source**: Corrida 6 targeted live E2E verification (`C:\Users\pjste\.gemini\antigravity\brain\f6e5897e-b3f1-46f8-a6c2-a49d5a070cd3\scratch\corrida6_targeted.json`) against `qwen3:4b-q4km`
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

Live Corrida 6 targeted verification executed all 7 watchlisted cases (`TC-D01`, `TC-B02`, `TC-F01`, `TC-E03`, `TC-B03`, `TC-B04`, `TC-D02`) against a fresh `uvicorn` process (`127.0.0.1:8001`, loading the `18:42` fixes in `subgraph.py`, `prompts.py`, and `retrieval.py`), Ollama `qwen3:4b-q4km`, and Qdrant Cloud (`dmai_manual`). Total duration: `326.74s`, `0/7` timeouts/errors, subset score: `5/14` (`35.7%`) strict / `9/14` (`64.3%`) benevolent (up from `4/14` / `8/14` in Corrida 5).

Key findings:
- **Verified fixed — `TC-F01` (core count):** `candidate_k=15` surfaced the preamble chunk (`gu_a_oficial_de_atributos_y_talentos_v1_0.md :: 📊 Guía Oficial de Atributos y Talentos (v1.0)`) at `sources[4]` and answered **`42 talentos`** associated with the 7 attributes (`30.41s`, `max_score=0.50`, `latex_hits=[]`). Minor gap: omits per-attribute breakdown (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`).
- **Defect 1 — `TC-D01` (fail, unchanged):** Still retrieved `Ejemplo B (2/2, 1/2)`, `Magia Vil`, `Flujo de Trabajo`, `Maldición de Espinas Drust`, and `Ejemplo A (2/2)` — completely missing `1. Principios Fundamentales de Diseño y Balance` (`Compensación por Vulnerabilidad Rúnica`) — and answered **"No."** (`59.03s`, `max_score=0.75`, `sources=6`, `latex_hits=[]`).
- **Defect 2 — `TC-B02` (fail/partial, unchanged contamination):** `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` still ranked **`sources[0]`** above `10. Silenciado / Interrumpido` (`sources[2]`). Although the opening sentence is correct (*"No pierdes el recurso ni activas el CD"*), the LLM applies the *Checklist de Auditoría de Seguridad* (`M ≥ 4` / `14 de daño promedio`, `$M = 0, N = -2$`) and incorrectly conditions the answer on cooldown vs. duration (`70.92s`, `max_score=0.5243902`, `sources=6`).
- **Defect 3 — LaTeX sanitization gap (`TC-B02`):** `_strip_latex_math()` leaked **`$M = 0, N = -2$`** verbatim (`latex_hits=['$M = 0, N = -2$']`).
- **Stable secondary gaps (no regressions):** `TC-E03` (`1/1`), `TC-B03` (`1/2`), `TC-B04` (`1/2`), and `TC-D02` (`1/1`) all kept their core correct answers with `latex_hits=[]`, missing only secondary details (Cordura `100` / Qi-Sha `-20..+20`, forced movement roll brackets, `1` defensive spell/turn cap + persistence on success, and explicit Phase 1 vs. Phase 2 contrast).

## Symptom

1. On `TC-D01`, querying whether a Tipo 1 rune provokes an Opportunity Attack (AdO) when inscribed next to an enemy fails to retrieve the normative vulnerability rule in `gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md` (`1. Principios Fundamentales de Diseño y Balance`, item 5), causing the LLM to hallucinate `"No."`.
2. On `TC-B02`, querying whether interrupting a 3-action spell spends the resource and triggers CD still ranks `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` as `sources[0]`, causing the LLM to mix spell-creation audit rules into combat interruption resolution.
3. Comma-separated inline LaTeX variable assignments like `$M = 0, N = -2$` bypass `_strip_latex_math()` and reach the player response verbatim.

## Reproduction

1. Start a fresh `uvicorn dmai_agent.api.app:app --host 127.0.0.1 --port 8001` with `OLLAMA_MODEL=qwen3:4b-q4km` and the `18:42` `rules_rag` code loaded.
2. Authenticate with `X-Agent-Service-Token` (from `.env` `AGENT_SERVICE_TOKEN`) and send `POST http://127.0.0.1:8001/agent/query` with clean `session_key` values:
   - `TC-D01`: `"¿Una runa de Tipo 1 (Truco) provoca ataque de oportunidad si la grabo junto a un enemigo?"`
   - `TC-B02`: `"Lanzo un conjuro de 3 acciones y me golpean antes de completarlo. ¿Pierdo el recurso y activo el CD?"`
3. Observe:
   - `TC-D01` (`59.03s`, `max_score=0.75`): `sources` has 6 chunks, none from `1. Principios Fundamentales de Diseño y Balance`; response starts with `"No."`.
   - `TC-B02` (`70.92s`, `max_score=0.5243902`): `sources[0]` is `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo`; response cites `Checklist de Auditoría de Seguridad` and emits literal `$M = 0, N = -2$`.

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:216-254` — `retrieve_and_merge()` already expands fetch depth to `candidate_k = max(per_query_k * 3, 15)`, yet `1. Principios Fundamentales de Diseño y Balance` (`TC-D01`) still fails to enter the top 6 selected after `_rerank_score()`.
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:114-142` — `_rerank_score()` gives:
  - `+0.055` for `_NORMATIVE_HEADER_RE` matches (`1. Principios Fundamentales`),
  - `-0.08` for `_EXAMPLE_MARKER_RE` (`Ejemplo A`/`Ejemplo B`),
  - `-0.08` for `_CREATION_WORKFLOW_RE` when `_QUERY_COMBAT_INTERRUPT_RE` matches and `_QUERY_CREATION_RE` does not.
  Because `TC-B02`'s distraction chunk (`5. Flujo de Trabajo Paso a Paso para Crear un Hechizo`) still ranks `sources[0]`, either its raw score exceeds `10. Silenciado / Interrumpido` by more than `0.08`, or `_rerank_score()` is not penalizing it strongly enough (and note `ordered = sorted(reranked_pool, key=lambda item: float(item.score), reverse=True)` at line `254` re-sorts the final top 6 by raw score for display/invariant, so `sources[0]` reflects the highest *raw* score among the selected 6 — not necessarily rank 0 after reranking — though it still entered the LLM context!).
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:51-55` — `_QUERY_COMBAT_INTERRUPT_RE` already covers `antes\s+de\s+completar\w*`, `me\s+golpean`, `pierdo\s+el\s+recurso`, `activ\w+\s+el\s+cd`, so the penalty **is** firing on `TC-B02`, yet `-0.08` is insufficient to evict `5. Flujo de Trabajo` from the top 6.
- `docs/manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md:10-27` — Item 5 (`Compensación por Vulnerabilidad Rúnica`, containing `genera Ataque de Oportunidad en todos sus tipos (Tipos 1 a 4)`) is bundled with 6 unrelated design principles inside `1. Principios Fundamentales de Diseño y Balance`, diluting its vector similarity relative to specific `Ejemplo A/B` rune chunks.
- `agent/src/dmai_agent/graph/rules_rag/generation.py:41-44` — `_LATEX_SIMPLE_INLINE_RE` only matches a single binary relation (`A = 0`) or numeric expression; it does **not** match comma-separated variable assignments such as `$M = 0, N = -2$`, so `_strip_latex_math()` leaves it untouched.

## Root Cause Hypothesis

Confidence: **high** (for the LaTeX regex gap in `generation.py` and the insufficient `-0.08` eviction penalty in `TC-B02`); **medium-high** (for `TC-D01` corpus/retrieval dilution — needs a quick read-only Qdrant probe at `limit=25` / `score_threshold=0.0` during `/speckit-bug-fix` to confirm whether item 5 ranks beyond 15 or below `0.25`).

1. **`TC-D01`:** Despite `candidate_k=15` (which successfully rescued `TC-F01`), item 5 (`Compensación por Vulnerabilidad Rúnica`) is diluted inside the 7-item `1. Principios Fundamentales de Diseño y Balance` section, so it either falls outside Qdrant's top 15 / below `threshold=0.25` or loses to higher-scoring chunks (`Ejemplo B`, `Magia Vil`, `Flujo de Trabajo`, `Maldición de Espinas Drust`) even after `+0.055` / `-0.08` adjustments.
2. **`TC-B02`:** The `-0.08` penalty on `_CREATION_WORKFLOW_RE` is too weak to push `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` out of the selected `total_k=6` pool, so the LLM still reads the *Checklist de Auditoría de Seguridad* and weaves it into the interruption answer.
3. **LaTeX leak (`$M = 0, N = -2$`):** `_LATEX_SIMPLE_INLINE_RE` in `generation.py:41-44` does not allow comma-separated assignments inside `$...$`.

## Proposed Remediation

**Preferred**:
1. **`TC-D01` — Probe Qdrant & isolate/boost the vulnerability rule:**
   - First run a read-only Qdrant probe for `TC-D01` (`limit=25`, `score_threshold=0.0`) to record the exact raw rank and score of `1. Principios Fundamentales de Diseño y Balance`.
   - Split item 5 (`Compensación por Vulnerabilidad Rúnica`) into its own concise heading (e.g., `### Vulnerabilidad Rúnica y Ataque de Oportunidad (Tipos 1 a 4)`) in `docs/manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md` and re-ingest that document into `dmai_manual` (or add a targeted rerank boost when `_RUNA_WORD_RE` + (`_ADO_ABBR_RE` or `_ATAQUE_OP_RE`) appear in the query and the chunk body contains `"ataque de oportunidad"` and `"tipos 1 a 4"` — ideally **both** so retrieval works even without query rewriting luck).
2. **`TC-B02` — Evict creation-workflow distraction chunks on combat-interruption queries:**
   - Strengthen the penalty on `_CREATION_WORKFLOW_RE` (e.g., from `-0.08` to `-0.25`, or filter it out of the reranked pool when non-creation alternatives exist) whenever `_QUERY_COMBAT_INTERRUPT_RE` matches and `_QUERY_CREATION_RE` does not.
   - Verify with the exact `TC-B02` query that `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` does not appear in `sources` at all.
3. **LaTeX sanitization — Broaden `_LATEX_SIMPLE_INLINE_RE` (`generation.py`):**
   - Allow comma-separated variable/numeric assignments inside inline `$...$` (e.g., `\$M = 0, N = -2\$`, `\$M = 4, AC = 1\$`) while continuing to avoid matching currency prose (e.g., `"$10 y $20"`).

**Alternatives**:
- *Rerank-only without touching the manual (`TC-D01`):* Increase `candidate_k` from `15` to `25–30` and boost chunks containing `"vulnerabilidad rúnica"` / `"ataque de oportunidad"` for rune queries. **Trade-off:** avoids Qdrant re-ingestion, but fails if the chunk scores below `threshold=0.25` in Qdrant Cloud.
- *Prompt-only anti-contamination (`TC-B02`):* Tell the LLM to ignore *Checklist de Auditoría de Seguridad* during combat queries. **Trade-off:** less reliable with `qwen3:4b-q4km` than keeping the distraction chunk out of the context window.

**Files likely to change**:
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py`
- `agent/src/dmai_agent/graph/rules_rag/generation.py`
- `docs/manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md` (if splitting item 5 + re-ingesting)
- `agent/tests/unit/test_rules_rag_retrieval.py`
- `agent/tests/unit/test_rules_rag_generation.py`

**Tests to add or update**:
- `retrieval`: `TC-D01` query surfaces the chunk containing `Compensación por Vulnerabilidad Rúnica` / `Tipos 1 a 4` inside top `total_k=6` even when `Ejemplo A/B` have higher raw scores.
- `retrieval`: `TC-B02` query evicts `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` from the selected top `total_k=6` when combat interruption chunks are present.
- `generation`: `_strip_latex_math("$M = 0, N = -2$")` returns `"M = 0, N = -2"` while preserving currency strings like `"Cuesta $10 y luego $20."`.

## Risks & Considerations

- **Stale port `8000` server:** Remember the older `uvicorn` on port `8000` predates the `18:42` fixes; live verification must restart it or use a fresh instance.
- **Re-ingestion scope:** If `docs/manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md` is edited, only that document should be re-ingested into `dmai_manual` to keep the rest of the corpus stable.
- **Currency false positives in LaTeX stripping:** Ensure the updated `_LATEX_SIMPLE_INLINE_RE` requires math operators (`=`, `<`, `>`, `≤`, `≥`, `+`, `-`, `×`) or dice notation (`d`) inside `$...$` so plain dollar prices are never altered.
- **Secondary coverage items (`TC-F01` breakdown, `TC-E03`, `TC-B03`, `TC-B04`, `TC-D02`):** Out of scope for this high-severity fix; track as follow-up polish if targeting `≥ 85%` strict.

## Open Questions

- [NEEDS CLARIFICATION: In Qdrant Cloud `dmai_manual`, what is the exact raw rank and score of `1. Principios Fundamentales de Diseño y Balance` (`Compensación por Vulnerabilidad Rúnica`) for the `TC-D01` query at `limit=25, score_threshold=0.0`?]
- [NEEDS CLARIFICATION: Do you want to allow editing and re-ingesting `docs/manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md` during `/speckit-bug-fix`, or keep the fix code-only in `retrieval.py` and `generation.py`?]
