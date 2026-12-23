# Bug Assessment: Run 7 Calibration High & Medium Priority Failures

- **Slug**: `calibration-run7-failures`
- **Created**: 2026-12-23
- **Source**: Local report `docs/calibration_results_7.md` (referenced context; scoped strictly to **Alta** and **Media** priorities — secondary coverage excluded)
- **Verdict**: valid
- **Severity**: high

## Report (summarized)

From `docs/calibration_results_7.md` (Corrida 7 E2E, `19/19` cases against `qwen3:4b-q4km`, post commit `a9f4914`, `prompt_version: rules_rag_v3`, `351.27 s` total, `0/19` timeouts, `0/19` LaTeX / `Fragmento N` / file leaks, `15/17` LLM cases approved on `attempts=1`, global score `25/38 (65.8 %)` strict / `33/38 (86.8 %)` lenient):

**In scope (High & Medium priorities only):**

1. **`TC-F01` (Prioridad alta — `0/1`)**: Although the chunk `Resumen total de talentos (42 en total)` is verified as indexed in Qdrant (`dmai_manual`, `387` chunks), the query *"¿Cuántos talentos tiene el sistema?"* (`max_score = 1.00`, `attempts = 1`) still retrieves `rasgos_negativos.csv`, `rasgos_positivos.csv`, and `FUE (Parte 2/3)` instead of bringing the `42 talentos` summary chunk into `top-6`. The model abstains without inventing, but omits `42 talentos`.
2. **`TC-A03` (Prioridad media — `1/1`, minor regression vs Run 6 `2/2 → 1/1`)**: The model explains the correct manual rule (*Silenciado / Interrumpido*), but omits explicitly stating that this rule **does not appear in the CSV**.
3. **`TC-C01` (Prioridad media — `1/2`, fixed violation detection vs Run 6 `0/1 → 1/2`, remaining parse error & completeness gap)**: The model now catches the `M = 4` in `1` acción violation, but:
   - Attempt 1 triggered `1` `rules_rag_fidelity_parse_error` (recovered on `attempts = 2`), raising client latency to `66.94 s`.
   - The final response omits the formula `IPB = M + AC + N` and omits explicitly noting that `AC` and `N` are missing.

**Explicitly out of scope:** All secondary coverage nuances (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E03`) are excluded from this bug assessment and will not be addressed here.

## Symptom

On the Run 7 E2E calibration suite (`rules_rag_v3`, `qwen3:4b-q4km`), three high/medium-priority defects remain:

1. **`TC-F01`**: A talent-count question (`"¿Cuántos talentos tiene el sistema?"`) pulls CSV `rasgos_*` rows and `FUE (Parte 2/3)` with `max_score = 1.00` instead of surfacing the indexed `Resumen total de talentos (42 en total)` chunk in `top-6`, causing abstention.
2. **`TC-A03`**: When asked under a CSV-restricted premise, the answer provides the manual rule without explicitly declaring that the rule is absent from the CSV.
3. **`TC-C01`**: Spell-audit verification suffers a `rules_rag_fidelity_parse_error` on attempt 1 (pushing latency to `66.94 s` across 2 attempts) and omits the `IPB = M + AC + N` formula and missing parameters (`AC`, `N`).

## Reproduction

Run the E2E calibration suite against `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app` without `--reload`, `qwen3:4b-q4km`, `OLLAMA_THINK=false`, `OLLAMA_TEMPERATURE=0.2`, `RAG_CONTEXT_MAX_CHARS=4500`, `RULES_RAG_VERIFY_TIMEOUT_SECONDS=90.0`, `RULES_RAG_SCORE_THRESHOLD=0.25`, `PER_QUERY_K=5`, `TOTAL_K=6`):

1. **`TC-F01`**: Query *"¿Cuántos talentos tiene el sistema?"* → observe `max_score=1.00`, retrieved sources include `rasgos_negativos.csv`, `rasgos_positivos.csv`, and `FUE (Parte 2/3)`; response omits `42 talentos`.
2. **`TC-A03`**: Query the CSV-restricted interruption/silenced prompt from Run 7 → observe correct *Silenciado / Interrumpido* explanation from the manual without an explicit statement that the rule is absent from the CSV.
3. **`TC-C01`**: Query *"Calcula el IPB y audita un hechizo de 1 acción con M=4 y sin compensación."* → observe `attempts=2` (`66.94 s`), `1` `rules_rag_fidelity_parse_error` log event on attempt 1, violation detected (`M = 4` requires `2–3` acciones), but `IPB = M + AC + N` and missing `AC`/`N` omitted.

Note: `[NEEDS CLARIFICATION: Exact raw JSON request/response payloads and the raw_preview/error fields from the TC-C01 rules_rag_fidelity_parse_error log entry are not saved in docs/calibration_results_7.md.]`

## Suspected Code Paths

- `agent/src/dmai_agent/tools/csv_mongo_tool.py:39-63` — `CSV_TOOL_PLANNER_SYSTEM_PROMPT` (rule 6) explicitly excludes attribute *talentos* from CSV collections, **but** `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT` (lines 51–63) does **not** include that exclusion. Because `TC-F01` still retrieved `rasgos_negativos.csv` and `rasgos_positivos.csv` with `max_score = 1.00`, the CSV planner (either in tool-calling mode or JSON fallback mode) is still injecting CSV rows into `retrieve_merge`.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:322-375` — `_node_retrieve_merge()` merges `csv_items` ahead of `qdrant_tail` (`candidate_items = list(csv_items) + qdrant_tail`) and then calls `validate_and_merge_evidence()` which sorts purely by raw `score` descending and caps at `total_k = 6`. CSV rows (typically high/exact scores up to `1.00`) displace Qdrant chunks like `Resumen total de talentos (42 en total)`.
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:121-127, 249, 313-320` — `retrieve_and_merge()` only fetches `candidate_k = max(per_query_k * 3, 15)` candidates from Qdrant before reranking, and `_rerank_score()` only adds `+0.08` for `"42 talentos"` / overview headers (plus `+0.055` only if `_NORMATIVE_HEADER_RE` matches). It cannot recover the chunk if it ranks below position 15 in raw semantic search or loses to higher-scoring CSV items after merge.
- `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py:56-98` — `_split_compound_query()` handles forced-movement expansion and version splits, but has no query expansion/synonym query for talent-count questions (`"Resumen total de talentos 42"`).
- `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md:45` — Contains `**Resumen total de talentos (42 en total):**` with `"42 talentos"` under `## 1. Arquitectura General`, confirming the chunk text matches the retrieval boost predicate in `retrieval.py:123` (so the miss is routing/ranking/candidate window, not missing corpus text).
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:52` — `GENERATION_SYSTEM_PROMPT` rule 7 (*Tablas huérfanas y premisas restringidas*) instructs stating that the rule does not appear in the restricted source, but does not require placing that explicit disclaimer *first* when supplementary manual context is also present (`TC-A03`).
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:53` — `GENERATION_SYSTEM_PROMPT` rule 8 tells the model to evaluate binding constraints *"antes de señalar qué datos faltan"*. On `qwen3:4b-q4km`, focusing on the `M = 4` action-limit violation caused it to omit explicitly citing `IPB = M + AC + N` and listing the missing parameters (`AC`, `N`) (`TC-C01`).
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py:25, 134-169` — `_FIDELITY_NUM_PREDICT = 1024` caps the fidelity verifier's JSON output for up to 8 `checks` (each with `claim`, `status`, `reason`, `evidence_refs`). On verbose multi-constraint audits like `TC-C01`, output truncation or malformed JSON triggers `StructuredOutputError` / `rules_rag_fidelity_parse_error` and forces a repair LLM call (`+` latency to `66.94 s`).
- `agent/src/dmai_agent/graph/rules_rag/schemas.py:253-274` — `parse_model_json()` extracts the first valid JSON object strictly; if the LLM truncates mid-JSON (hitting `num_predict`), parsing fails cleanly and triggers the repair prompt.

## Root Cause Hypothesis

Confidence: **high** for `TC-F01` and `TC-A03`; **medium-high** for `TC-C01` (`parse_error` exact raw text unverified without server log).

1. **`TC-F01` (High)**: Two compounding gaps prevent `Resumen total de talentos (42 en total)` from entering the final `top-6` bundle:
   - `csv_mongo_tool` is still returning `rasgos_negativos.csv` / `rasgos_positivos.csv` rows for `"¿Cuántos talentos tiene el sistema?"` (note: `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT` lacks rule 6's *talentos* exclusion, and the 4B planner can still pick `rasgos_*` collections despite rule 6 in the tool-calling prompt). In `subgraph.py`, those CSV rows merge with high scores (up to `1.00`) and crowd out Qdrant slots before generation.
   - Independently, `retrieve_and_merge()` limits raw Qdrant candidates to `candidate_k = 15` and only applies a small `+0.08` boost inside `_rerank_score()`, which is insufficient if the summary chunk sits outside the raw top-15 or is outscored by `FUE (Parte 2/3)` / CSV rows.
2. **`TC-A03` (Media)**: Rule 7 in `GENERATION_SYSTEM_PROMPT` is present, but when the retrieved manual context *does* contain the rule (*Silenciado / Interrumpido*), the 4B model prioritizes answering the rule directly and drops the explicit disclaimer that it is **absent from the CSV**.
3. **`TC-C01` (Media)**:
   - *Completeness*: Rule 8's phrasing focuses on evaluating binding constraints *"antes de señalar qué datos faltan"*, which swung the 4B model from Run 6's failure (formula/missing params only, no violation) to Run 7's partial success (violation only, no `IPB = M + AC + N` formula or missing `AC`/`N`).
   - *Parse error*: A verbose multi-claim fidelity audit on `TC-C01` likely either emitted malformed JSON or hit `_FIDELITY_NUM_PREDICT = 1024` during attempt 1, causing `rules_rag_fidelity_parse_error` and a costly repair retry (`66.94 s`).

## Proposed Remediation

**Preferred** (targeted, minimal fixes across retrieval/routing, prompts, and fidelity reliability — no hardcoded test-case answers and no secondary-coverage changes):

1. **Fix `TC-F01` talent-count routing and retrieval**:
   - Add the explicit *talentos* exclusion (`NO_CSV_NEEDED` / `{"tool_calls": []}`) to `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT` in `agent/src/dmai_agent/tools/csv_mongo_tool.py`, and consider a lightweight deterministic guard in `csv_mongo_tool` (or `resolve_query_with_status`) so pure attribute-talent count queries (*"¿cuántos talentos...?"* without explicit *rasgo*/*hechizo*/*runa* mention) do not pull `rasgos_negativos.csv` / `rasgos_positivos.csv`.
   - In `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py`, expand talent-count queries (`_TALENT_COUNT_QUERY_RE`) with a second autonomous query targeting `"Resumen total de talentos atributos principales 42"` (mirroring the existing `_FORCED_MOVEMENT_EXPANSION_RE` pattern) so Qdrant reliably retrieves the summary chunk inside `candidate_k`.
   - In `agent/src/dmai_agent/graph/rules_rag/retrieval.py`, ensure the `"42 talentos"` / `"resumen total de talentos"` boost is strong enough to reliably place that chunk inside `top-6` (and consider raising `candidate_k` slightly for count queries if needed).
2. **Reinforce `TC-A03` CSV-restriction disclaimer in prompt**:
   - In `agent/src/dmai_agent/graph/rules_rag/prompts.py`, tighten `GENERATION_SYSTEM_PROMPT` rule 7 so that whenever the user restricts the source (e.g. CSV/tabla), the response **must open** with an explicit sentence stating that the rule does not appear in that restricted source before offering any related manual context (if applicable).
3. **Improve `TC-C01` audit completeness and fidelity JSON stability**:
   - In `agent/src/dmai_agent/graph/rules_rag/prompts.py`, update `GENERATION_SYSTEM_PROMPT` rule 8 so spell/rune audits explicitly include **all three** when present in evidence: (1) the binding constraint evaluation (e.g. action limits for `M >= 4`), (2) the governing formula (e.g. `IPB = M + AC + N`), and (3) a brief explicit list of missing parameters (e.g. `AC`, `N`).
   - In `agent/src/dmai_agent/graph/rules_rag/fidelity.py`, check whether bumping `_FIDELITY_NUM_PREDICT` (e.g. from `1024` to `1536`) and/or instructing `FIDELITY_SYSTEM_PROMPT` to keep `reason` concise (1 short sentence per check) prevents JSON truncation/parse errors on multi-constraint audits.

**Alternatives**:
- *Always reserve Qdrant slots on count queries in `subgraph.py`*: Helps `TC-F01` even if CSV returns rows, but keeping the root cause fix in `csv_mongo_tool.py` + `query_rewriting.py` is cleaner because `rasgos_*` CSV rows are genuinely irrelevant to attribute talents.
- *Reduce `max_length` of `checks` in `_FidelityAuditOutput` from 8 to 5–6*: Reduces truncation risk without increasing `num_predict`, at the trade-off of slightly less granular auditing on long answers.

**Files likely to change**:
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py`
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py`
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py`
- `agent/tests/unit/test_rules_rag_retrieval.py`
- `agent/tests/unit/test_rules_rag_fidelity.py`
- `agent/tests/unit/test_csv_mongo_tool.py` (or equivalent unit test covering `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT` / *talentos* exclusion)

**Tests to add or update**:
- Unit test verifying `csv_mongo_tool` skips `rasgos_negativos.csv` / `rasgos_positivos.csv` for `"¿Cuántos talentos tiene el sistema?"` in both planner and JSON-fallback paths (`TC-F01`).
- Unit test verifying `construct_autonomous_queries()` expands talent-count queries to include `"Resumen total de talentos"` and `retrieve_and_merge()` keeps the `42 talentos` chunk in `top-6` even alongside higher-scoring non-summary chunks (`TC-F01`).
- Unit test verifying `GENERATION_SYSTEM_PROMPT` rule 7 requires an explicit opening absence statement for restricted sources (`TC-A03`) and rule 8 requires both binding constraints and formula/missing parameters (`TC-C01`).
- Unit test verifying `verify_fidelity()` config/prompt constraints and handling of multi-check audit responses (`TC-C01`).

## Risks & Considerations

- **Deterministic CSV guard false negatives**: A guard skipping CSV for *talentos* queries must be narrow so queries that explicitly ask for *rasgos positivos/negativos*, *hechizos*, *runas*, or *habilidades* still route to MongoDB CSV normally.
- **Latency on `qwen3:4b-q4km`**: Increasing `_FIDELITY_NUM_PREDICT` only adds latency if the verifier actually generates more tokens; pairing it with a concise-`reason` instruction keeps average latency flat while preventing truncation retries (which cost ~30–40 s each, as seen in `TC-C01`).
- **Prompt length**: Keep edits to rules 7 and 8 concise so `GENERATION_SYSTEM_PROMPT` stays compact and does not dilute existing rules.
- **Out-of-scope discipline**: Secondary nuances (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E03`) are intentionally excluded; do not alter retrieval/prompt behavior specifically for them in `/speckit-bug-fix`.

## Open Questions

- [NEEDS CLARIFICATION: Are the server logs containing the `rules_rag_fidelity_parse_error` (`error` and `raw_preview`) from Run 7's `TC-C01` attempt 1 available to confirm whether the failure was token truncation vs. malformed JSON syntax?]
- [NEEDS CLARIFICATION: In Run 7's `TC-F01`, did `rasgos_negativos.csv` / `rasgos_positivos.csv` come from the primary tool-calling planner or the JSON fallback path?]
