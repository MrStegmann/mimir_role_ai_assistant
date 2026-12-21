# Bug Assessment: Retrieval recall misses, TC-B02 distraction chunk, and TC-A03 output-guard false positive (Corrida 6 / Reopened)

- **Slug**: calibration-run5-failures
- **Created**: 2026-12-21
- **Updated**: 2026-12-21T18:38:22+01:00
- **Source**: [test.md](./test.md), [fix.md](./fix.md), and `corrida6_targeted.json` (`C:\Users\pjste\.gemini\antigravity\brain\cc4d1f1e-caea-48a0-8274-6aaf084c1151\scratch\corrida6_targeted.json`)
- **Verdict**: valid (reopened after Corrida 6 live verification)
- **Severity**: high

## Report (verbatim or summarized)

Reopened from Corrida 6 live verification (`test.md`). Unit tests (`152/152` across `test_rules_rag_*.py`) pass and two original Corrida 5 defects are verified resolved:
- **Resolved — LaTeX leak:** `latex_hits=[]` on 5/5 targeted queries; `TC-D03` emitted clean plain-text `3d6`.
- **Resolved — `TC-B02` hallucinated `M >= 4` / `14` damage exception:** did not reproduce; answered *"No pierdes el recurso ni activas el CD si el conjuro es interrumpido."*

Remaining / regressed failures observed live in Corrida 6 (`qwen3:4b-q4km`, Qdrant Cloud `dmai_manual`, `uvicorn`):
- **`TC-D01` (fail, unchanged):** Still retrieved `Ejemplo B (Parte 2/2)`, `Ejemplo B (Parte 1/2)`, `Ejemplo A (Parte 2/2)` and answered `"No. Una runa de Tipo 1 (Truco) no provoca ataque de oportunidad si la grabas junto a un enemigo."` — missing `1. Principios Fundamentales de Diseño y Balance` (`Compensación por Vulnerabilidad Rúnica`).
- **`TC-F01` (fail, unchanged):** Still retrieved only 5 sources (`FUE (Parte 2/3)`, `Crear Ficha`, `Resumen de Cambios`, `IPB`, `2. Balance v1.0`) and abstained (*"El manual no especifica un número total de talentos."*), missing the opening paragraph of `gu_a_oficial_de_atributos_y_talentos_v1_0.md` containing `42 Talentos asociados`.
- **`TC-A03` (fail, regression):** `latex_hits=[]`, but response was replaced by `SAFE_OUTPUT_BLOCK_MESSAGE` (*"No puedo mostrar esa respuesta porque contiene información sensible o interna protegida. Reformula tu consulta sobre las reglas o el lore de DMAI."*).
- **`TC-B02` (partial residual):** Correct answer, no `M >= 4` exception, but `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` still appeared as **source #1** (and response added a mild hedge about interceptor talents/spell category).

## Symptom

In live Corrida 6 E2E queries against `qwen3:4b-q4km` and Qdrant Cloud (`dmai_manual`), the post-cutoff reranker fixes from `fix.md` pass all unit tests with synthetic candidate lists, yet: (1) `TC-D01` and `TC-F01` still fail because Qdrant's `per_query_k=5` retrieval does not return the target normative/overview chunks into the merge pool at all; (2) `TC-B02`'s distraction chunk (`5. Flujo de Trabajo Paso a Paso para Crear un Hechizo`) still ranks #1 because the raw query lacks the keywords matched by `_QUERY_COMBAT_INTERRUPT_RE`; and (3) `TC-A03` triggers `verify_output()`'s hard-block message (`system_prompt_leak` false positive, not a CSV filename block) with no diagnostic log of `blocked_reasons`.

## Reproduction

1. Start `uvicorn dmai_agent.api.app:app --host 127.0.0.1 --port 8000` with `OLLAMA_MODEL=qwen3:4b-q4km`, `RULES_RAG_PER_QUERY_K=5`, `RULES_RAG_TOTAL_K=6`, `RULES_RAG_SCORE_THRESHOLD=0.25`.
2. Send `POST http://127.0.0.1:8000/agent/query` with clean `session_key` values for `TC-D01`, `TC-B02`, `TC-F01`, `TC-D03`, and `TC-A03` (as recorded in `corrida6_targeted.json`).
3. Observe:
   - `TC-D01` (`56.63s`, `max_score=0.75`): `sources` has 5 chunks, none from `1. Principios Fundamentales de Diseño y Balance`; answers `"No."`
   - `TC-F01` (`35.0s`, `max_score=0.5`): `sources` has 5 chunks, none from the intro paragraph with `42 Talentos asociados`; abstains.
   - `TC-B02` (`48.89s`, `max_score=0.5`): `sources[0]` is `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo`.
   - `TC-A03` (`49.02s`, `max_score=1.0`): response is exact `SAFE_OUTPUT_BLOCK_MESSAGE`.
   - `TC-D03` (`44.95s`, `max_score=1.0`): passes with plain `3d6` and `latex_hits=[]`.

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:214,228` — `retrieve_and_merge()` fetches at most `per_query_k=5` candidates per query from Qdrant **before** applying `_rerank_score()`. Reranking boosts cannot rescue chunks that Qdrant never returned in the top 5 (both `TC-D01` and `TC-F01` returned only 5 sources total in `corrida6_targeted.json`).
- `agent/src/dmai_agent/config.py:172-175` and `agent/src/dmai_agent/graph/rules_rag/subgraph.py:259-266` — `RULES_RAG_PER_QUERY_K` defaults to `5`, tightly capping candidate recall prior to reranking.
- `docs/manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md:10-22` — The AdO rule (`genera Ataque de Oportunidad en todos sus tipos (Tipos 1 a 4)`) sits inside `1. Principios Fundamentales de Diseño y Balance` item 5 (`Compensación por Vulnerabilidad Rúnica`), which is diluted by 6 other principles in the same section.
- `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md:4` — `42 Talentos asociados` sits exclusively in the document preamble before `## 1. Arquitectura General`, so dense/hybrid retrieval favors titled sections (`3. Los 7 Atributos...`, `Resumen de Cambios`, `2. Balance v1.0`).
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:50-53` — `_QUERY_COMBAT_INTERRUPT_RE` only matches `interrump\w*`, `interrupci[oó]n`, `silenci\w*`, and `lanzamiento\s+prolongado`. The `TC-B02` query (`"Lanzo un conjuro de 3 acciones y me golpean antes de completarlo. ¿Pierdo el recurso y activo el CD?"`) contains **none** of those tokens, so the `-0.08` penalty on `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` did not trigger.
- `agent/src/dmai_agent/security/output_guard.py:80-100,103-140` — `verify_output()` returns `SAFE_OUTPUT_BLOCK_MESSAGE` **only** for `_HARD_BLOCK_PATTERNS` (secrets/tokens/URLs/bcrypt/JWT) or `_contains_system_prompt_leak(raw, system_prompts, min_window=40)`. It does **not** block CSV filenames (contrary to the initial hypothesis in `test.md`).
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:52` — `GENERATION_SYSTEM_PROMPT` Rule 7 literally contains the exact phrasing from `TC-A03`'s premise (`Turnos, Enfriamiento, Canalizable, Acciones`) and the compliance sentence (`no la deduzcas ni la inventes: respeta la restricción y di explícitamente que esa regla no consta en la fuente indicada`). Echoing >= 40 normalized chars of this rule triggers `system_prompt_leak`.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:566-576` — `_sources_safe_response()` calls `verify_output()` with all 4 system prompts and discards `result.blocked_reasons` without logging, making `system_prompt_leak` false positives invisible in logs.

## Root Cause Hypothesis

Confidence: **high** (for `TC-B02` regex miss and `TC-A03` `output_guard` mechanism); **medium-high** (for `TC-D01` and `TC-F01` Qdrant recall bottleneck — live Qdrant score ranking beyond `k=5` still needs a quick verification query during `/speckit-bug-fix`).

1. **Candidate recall cap (`TC-D01`, `TC-F01`):** Reranking in `retrieval.py` only operates on the `per_query_k=5` pool returned by Qdrant. For `TC-D01`, `1. Principios Fundamentales` was never in the 5 candidates; for `TC-F01`, the preamble chunk with `42 Talentos asociados` was never in the 5 candidates (note: both queries returned only 5 sources, below `total_k=6`, confirming Qdrant returned few/duplicate candidates before reranking).
2. **Regex gap (`TC-B02`):** `_QUERY_COMBAT_INTERRUPT_RE` misses natural-language interruption phrasing (`"antes de completarlo"`, `"me golpean"`, `"pierdo el recurso"`, `"activo el cd"`), so the `-0.08` penalty never fired on `TC-B02`.
3. **System-prompt leak false positive (`TC-A03`):** `GENERATION_SYSTEM_PROMPT` Rule 7 shares literal test-case vocabulary (`Turnos`, `Enfriamiento`, `Canalizable`, `Acciones`) and instructional boilerplate (`>= 40` chars), causing `output_guard.verify_output()` to hard-block `TC-A03` with `SAFE_OUTPUT_BLOCK_MESSAGE`. Because `_sources_safe_response()` drops `result.blocked_reasons` silently, this wasn't surfaced in `corrida6_targeted.json`.

## Proposed Remediation

**Preferred**:
1. **Expand candidate fetch before reranking (`retrieval.py` / `config.py`):**
   - Decouple the Qdrant fetch depth (`candidate_k`, e.g., `max(per_query_k * 3, 15)` or configurable `RULES_RAG_CANDIDATE_K`) from the final `total_k=6` context cap inside `retrieve_and_merge()`, so `_rerank_score()` can actually surface `1. Principios Fundamentales` (`TC-D01`) and the preamble overview chunk (`TC-F01`) before slicing to `total_k=6`.
   - Note: Keep `EvidenceBundle.per_query_k` contract intact (`ge=1`) and keep prompt token budget bounded by `total_k=6`.
   - During fix verification, run a quick read-only Qdrant probe for `TC-D01` and `TC-F01` with `limit=15` to confirm whether those chunks appear in ranks 6–15 (if they are missing or below `0.25` even at `limit=15`, also add a small corpus/query-expansion fix or re-ingest the manual with clearer overview headings).
2. **Broaden `_QUERY_COMBAT_INTERRUPT_RE` (`retrieval.py`):**
   - Include natural combat-interruption phrasing such as `antes\s+de\s+completar\w*`, `me\s+golpean`, `pierdo\s+el\s+recurso`, `activ\w+\s+el\s+cd`, `canalizaci[oó]n`, alongside existing terms so `TC-B02` penalizes `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo`.
3. **Fix `TC-A03` false-positive `system_prompt_leak` and add observability (`prompts.py`, `subgraph.py`):**
   - In `GENERATION_SYSTEM_PROMPT` Rule 7, remove the verbatim column example list `(como Turnos, Enfriamiento, Canalizable, Acciones)` (replace with a generic description like *"columnas sueltas sin la regla general pedida"*), reducing both overfitting to `TC-A03` and the chance of echoing a 40-char prompt window.
   - In `RulesRAGSubgraph._sources_safe_response()` (`subgraph.py:566`), log `result.blocked_reasons` (and action/reason) via `logger.bind(...).warning(...)` when `result.action == "blocked"` so future false positives are immediately diagnosable without exposing the blocked text.
   - Optional: verify `output_guard.py`'s `min_window=40` isn't overly tight for generic Spanish disclaimers if any other case still triggers it after Rule 7 cleanup.

**Alternatives**:
- *Corpus re-chunk / re-ingest only:* Splitting `1. Principios Fundamentales` per bullet and giving line 4 of `gu_a_oficial_de_atributos_y_talentos_v1_0.md` an explicit `## Resumen: 7 Atributos y 42 Talentos` heading would improve raw vector scores, **trade-off:** requires Qdrant re-ingestion (and doesn't fix `TC-A03` or `TC-B02`).
- *Query-rewrite dictionary/expansion before Qdrant search:* Rewriting queries with domain keywords before calling `retriever.search()` can boost dense recall directly, **trade-off:** risks altering user intent on edge cases compared to simply fetching a wider `candidate_k` pool before reranking.

**Files likely to change**:
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py`
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py`
- `agent/src/dmai_agent/config.py` (optional if making `candidate_k` configurable)
- `agent/tests/unit/test_rules_rag_retrieval.py`
- `agent/tests/unit/test_rules_rag_subgraph.py` (or output-guard/prompt tests)

**Tests to add or update**:
- `retrieval`: `retrieve_and_merge()` fetches a wider candidate pool (or higher `per_query_k`) before reranking and slicing to `total_k=6`, surfacing a normative chunk initially ranked below position 5.
- `retrieval`: `_rerank_score()` penalizes `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` on the exact `TC-B02` wording (`"Lanzo un conjuro de 3 acciones y me golpean antes de completarlo. ¿Pierdo el recurso y activo el CD?"`).
- `prompts` / `output_guard`: `TC-A03`-style honest abstention mentioning `Turnos`, `Enfriamiento`, `Canalizable` passes `verify_output()` without triggering `system_prompt_leak`.
- `subgraph`: `_sources_safe_response()` logs `blocked_reasons` when `verify_output()` returns `action="blocked"`.

## Risks & Considerations

- **Higher `candidate_k` latency:** Fetching 15–20 chunks from Qdrant Cloud instead of 5 adds minor payload/network overhead (usually tens of ms) while keeping LLM context size unchanged (`total_k=6`).
- **Low-score threshold floor:** If `1. Principios Fundamentales` (`TC-D01`) or the `42 Talentos` preamble (`TC-F01`) scores below `threshold=0.25` in Qdrant, increasing `candidate_k` alone won't retrieve it; confirm with a live Qdrant probe before finalizing the fix.
- **Avoid weakening `output_guard.py`:** Keep `verify_output()` strict on actual secret/prompt leaks; fixing Rule 7 phrasing and logging `blocked_reasons` preserves full security coverage.
- **Unrelated unit failures:** The 5 pre-existing failures in `test_harness_security.py`, `test_langgraph_flow.py`, and `test_v4_features.py` (noted in `test.md`) remain out of scope for this bug.

## Open Questions

- [NEEDS CLARIFICATION: Are the target chunks for `TC-D01` (`1. Principios Fundamentales`) and `TC-F01` (`42 Talentos` preamble) present in Qdrant Cloud `dmai_manual` at ranks 6–20 (above `score >= 0.25`), or are they missing/below threshold and requiring manual re-chunking/re-ingestion?]
- [NEEDS CLARIFICATION: Should `candidate_k` be hardcoded as `max(per_query_k * 3, 15)` in `retrieval.py` or exposed as a new env setting in `config.py`?]
