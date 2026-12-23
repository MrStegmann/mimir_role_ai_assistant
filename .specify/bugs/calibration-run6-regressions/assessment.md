# Bug Assessment: Run 6 Calibration Regressions & Retrieval Gaps

- **Slug**: `calibration-run6-regressions`
- **Created**: 2026-12-23
- **Source**: Local report `docs/calibration_results_6.md` (pasted/referenced context)
- **Verdict**: valid
- **Severity**: high

## Report (summarized)

From `docs/calibration_results_6.md` (Corrida 6 E2E, `19/19` cases against `qwen3:4b-q4km`, `prompt_version: rules_rag_v3`, `334.62 s` total, `-64 %` vs Corrida 5, `0/19` timeouts, `0/19` LaTeX leaks, `16/17` LLM cases approved on `attempts=1`):

- **Global score**: `24/38 (63.2 %)` strict / `32/38 (84.2 %)` lenient — **NO-GO** (just below the `85 %` lenient threshold in `docs/AC_Calibration.md`).
- **3 primary failures / regressions**:
  1. **`TC-F02` (High — `0/0`, regression)**: Cross-contaminated version attribution — attributed the *Jefes / Supercrítico* ambush protection rule to **v1.2**, when it actually lives in `gu_a_oficial_de_reglas_del_sistema_versi_n_1_0.md` (**v1.0**, line 99). Triggered by a chunk from `gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md` appearing in the same context.
  2. **`TC-C01` (High — `0/1`, regression vs Corrida 5)**: When computing `IPB = M + AC + N` and noting missing `AC`/`N`, the model omitted the binding action-limit violation (`M = 3` max for 1 action; `M >= 4` requires 2–3 actions).
  3. **`TC-F01` (Medium — `0/1`)**: Retrieved `rasgos_negativos.csv`, `rasgos_positivos.csv`, and `FUE (Parte 2/3)` instead of a chunk stating the official count of **`42` talentos** (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`), causing the model to abstain.
- **Secondary nuance gaps (`1/2` or `1/1`)**:
  - `TC-B02`: said *"no se pierde el esfuerzo invertido"* instead of clarifying that spent *actions* are lost (even though resource and CD are not).
  - `TC-B03`: returned `1 natural = 0 m` but omitted the `1d20 + Fuerza + Atletismo` distance bands.
  - `TC-B04`: confirmed no CD on failed defense, omitted `1` defensive use/turn limit and persistence on success.
  - `TC-D02`: identified Phase 2 (Imbución) without explicitly contrasting Phase 1 (Grabado: physical integrity).
  - `TC-E03`: denied Cordura scaling with INT/VOL and explained `+1 Qi / -1 Sha`, omitted Pre-muerte/pifia/Muerte Mental details and the `-20..+20` (`0` Zen) bar.
- **Micro-polish**:
  - `TC-C02`: leaked internal prompt label *"Fragmento 2"*.
  - `TC-D03`: typo *"applique"*.

## Symptom

The Rules RAG pipeline (`rules_rag_v3`) is fast, stable, and free of LaTeX leaks, but fails 3 benchmark cases (`TC-F02`, `TC-C01`, `TC-F01`) and drops secondary nuances on 5 others (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E03`), leaving overall accuracy at `63.2 %` strict / `84.2 %` lenient instead of meeting the `>= 85 %` GO bar. In addition, `TC-C02` leaks the internal evidence marker `"Fragmento 2"` to the user.

## Reproduction

Run the E2E calibration suite against `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, `qwen3:4b-q4km`, `OLLAMA_THINK=false`, `OLLAMA_TEMPERATURE=0.2`, `RAG_CONTEXT_MAX_CHARS=4500`, `RULES_RAG_VERIFY_TIMEOUT_SECONDS=90.0`, `RULES_RAG_SCORE_THRESHOLD=0.25`, `PER_QUERY_K=5`, `TOTAL_K=6`) using the prompts in `docs/AC_Calibration.md`:

1. **`TC-F02`**: *"Compara una regla de v1.0 con su revisión v1.2/v2.0."* — observes a `v1.0` rule (*Jefes / Supercrítico* ambush protection) attributed to `v1.2` due to a co-retrieved runes `v1.2` chunk.
2. **`TC-C01`**: *"Calcula el IPB y audita un hechizo de 1 acción con M=4 y sin compensación."* — observes `IPB = M + AC + N` with missing `AC`/`N` noted, but no mention of the `1 acción` / `M = 3` limit violation.
3. **`TC-F01`**: *"¿Cuántos talentos tiene el sistema?"* — observes retrieval of `rasgos_negativos.csv`, `rasgos_positivos.csv`, and `FUE (Parte 2/3)`, followed by abstention instead of `42 talentos`.
4. **`TC-C02`**: *"¿Puede un efecto con duración de 3 turnos tener enfriamiento de 3 turnos?"* — observes accurate rule answer containing the leaked reference *"Fragmento 2"*.
5. **`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E03`**: execute the corresponding prompts in `docs/AC_Calibration.md` to confirm partial-detail omissions.

Note: `[NEEDS CLARIFICATION: exact raw request/response JSON payloads for Run 6 are not saved in the repo, only summarized in docs/calibration_results_6.md.]`

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/prompts.py:169-174` — `build_generation_user_prompt()` formats evidence headers as `--- Fragmento {index} (Fuente: ... | Tipo: ... | Categoría: ... | Nivel/Rango: ...) ---` **without** `item.payload.version`, even though `ChunkPayload.version` is populated by `infer_version()` (`agent/src/dmai_agent/rag/metadata.py:249`). Also introduces the literal `"Fragmento {index}"` label that leaked in `TC-C02`.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:204-212` — `build_fidelity_user_prompt()` formats evidence as `[{item.chunk_id}] {item.payload.fuente}` **without** `version`, so the fidelity auditor cannot deterministically catch cross-document version misattribution in `TC-F02`.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:25-39` — `FIDELITY_SYSTEM_PROMPT` checks factual claims and numbers, but has no rule requiring `(source document, version)` alignment before approving a claim about a change between `v1.0` and `v1.2`/`v2.0`.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:41-68` — `GENERATION_SYSTEM_PROMPT` rule 6 (*Contradicciones y versiones*) instructs prioritizing newer versions, which without explicit per-chunk `version` metadata and same-topic requirement encourages conflating rules from unrelated `v1.2` chunks (`TC-F02`). Rule 11 (*Sin metadatos*) does not forbid echoing `"Fragmento N"`.
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:36-45, 107-113` — `_TALENT_COUNT_QUERY_RE` and `_OVERVIEW_HEADER_RE` boost headers matching `introducción|arquitectura general|resumen general`, missing the H1 intro chunk of `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md:28-31` where **`42 Talentos asociados`** actually sits (line 31, above `## 1. Arquitectura General` on line 35).
- `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md:31` — states `42 Talentos asociados`, but does not include the per-attribute breakdown (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`) in an explicit summary block or under `## 1. Arquitectura General`.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:39-48` — `CSV_TOOL_PLANNER_SYSTEM_PROMPT` tells the planner to call `count_catalog_stats` for count questions mentioning traits/talents/etc.; `TC-F01` pulled `rasgos_negativos.csv` and `rasgos_positivos.csv` into context, competing with Qdrant chunks for `TOTAL_K=6`.
- `docs/manual/gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md:117-118, 137` — contains the binding `M = 3` max in 1 action / `M >= 4` requires 2+ actions rule, which was likely displaced or under-prioritized against `IPB = M + AC + N` formula chunks in `TC-C01` (prompt budget `RAG_CONTEXT_MAX_CHARS=4500`).
- `agent/src/dmai_agent/graph/rules_rag/generation.py:130-165` — `generate_draft()` and `regenerate_once()` apply `_strip_latex_math()`, which eliminated LaTeX leaks, but do not strip echoed `"Fragmento N"` markers (`TC-C02`).

## Root Cause Hypothesis

Confidence: **high** for `TC-F02`, `TC-F01`, and `TC-C02`; **medium** for `TC-C01` and the secondary nuance omissions.

1. **`TC-F02` (version cross-contamination)**: Neither `build_generation_user_prompt()` nor `build_fidelity_user_prompt()` surfaces `item.payload.version` (or explicit document-boundary guidance), while `GENERATION_SYSTEM_PROMPT` rule 6 tells the model to prefer `v1.2`/`v2.0` over `v1.0`. When a query retrieves both a `v1.0` core-rules chunk (`gu_a_oficial_de_reglas_del_sistema_versi_n_1_0.md:99`) and an unrelated `v1.2` runes chunk (`gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md`), the 4B model conflates them and attributes the `v1.0` ambush boss rule to `v1.2`, and the verifier has no version field or cross-document rule to catch it.
2. **`TC-F01` (missing `42` talents count)**: Two compounding issues occur: (a) `csv_mongo_tool` treats *"¿Cuántos talentos tiene el sistema?"* as a CSV catalog question and injects `rasgos_negativos.csv`/`rasgos_positivos.csv` rows; (b) the only mention of `42` in `gu_a_oficial_de_atributos_y_talentos_v1_0.md` is in the H1 intro paragraph (line 31), without the per-attribute breakdown, so `_OVERVIEW_HEADER_RE` fails to boost it above `FUE (Parte 2/3)`.
3. **`TC-C01` (action-limit regression)**: On `qwen3:4b-q4km` with `RAG_CONTEXT_MAX_CHARS=4500`, the model prioritized calculating `IPB = M + AC + N` and flagging missing `AC`/`N`, dropping the separate *Límite de Acciones según Carga de Dados* constraint (`gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md:117-118`). Without a prompt/audit cue for spell-audit queries (or stronger retrieval/reranking of section 3), the 4B model stops after noting missing variables.
4. **Secondary nuances & micro-polish**: A `4500`-char context budget combined with `qwen3:4b-q4km` brevity yields accurate-but-terse answers on `TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, and `TC-E03`. `"Fragmento 2"` in `TC-C02` directly mirrors the `--- Fragmento {index} (...) ---` delimiter in `build_generation_user_prompt()`.

## Proposed Remediation

**Preferred**: Address each root cause cleanly at its proper layer (minimal, targeted changes — no hardcoded test-case answers):

1. **Expose `version` explicitly and enforce same-topic version matching (`TC-F02`)**:
   - In `build_generation_user_prompt()` and `build_fidelity_user_prompt()` (`agent/src/dmai_agent/graph/rules_rag/prompts.py`), include `Versión: {item.payload.version}` (and a clean document ID/title without internal fragment numbering where possible, or forbid citing `Fragmento N` explicitly).
   - Update `GENERATION_SYSTEM_PROMPT` rule 6 to state: *"Solo declara un cambio o prioridad entre versiones cuando ambos fragmentos traten exactamente la misma mecánica; nunca atribuyas la versión de un documento a una regla que aparece en otro."*
   - Update `FIDELITY_SYSTEM_PROMPT` to mark as `"contradicted"` / `"invented"` any claim that attributes a rule to a version different from the chunk's `Versión:` metadata or merges unrelated documents into a single version-change claim.
2. **Fix talent-count retrieval and CSV routing (`TC-F01`)**:
   - Add a concise summary block (or table-free bullet list) under `## 1. Arquitectura General` in `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md` stating the total `42 talentos` and per-attribute breakdown (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`), then re-ingest the document.
   - Tighten `_OVERVIEW_HEADER_RE` / `_rerank_score` in `agent/src/dmai_agent/graph/rules_rag/retrieval.py` so chunks containing `"42 talentos"` / `"atributos principales"` and `"talentos asociados"` get boosted even when the heading is the document H1 title.
   - Clarify in `CSV_TOOL_PLANNER_SYSTEM_PROMPT` (`agent/src/dmai_agent/tools/csv_mongo_tool.py`) that *talentos* (the 42 attribute talents) are **not** stored in `rasgos_positivos`/`rasgos_negativos` CSV collections (`NO_CSV_NEEDED`).
3. **Ensure binding action-limit rules stay in context and get checked (`TC-C01`)**:
   - In `agent/src/dmai_agent/graph/rules_rag/retrieval.py`, add a lexical/normative boost for `límite de acciones` / `carga de dados` when a query audits a spell (`audita`, `ipb`, `acción`, `M=`).
   - In `GENERATION_SYSTEM_PROMPT` rule 8 (or a concise audit bullet), instruct that when auditing a spell/rune design with missing parameters (like `AC`/`N`), the assistant must still evaluate every explicit constraint present in the evidence (such as action limits for `M >= 4`) before concluding what is missing.
4. **Strip/suppress `"Fragmento N"` leaks (`TC-C02`) & improve secondary completeness**:
   - Update `GENERATION_SYSTEM_PROMPT` rule 11 to explicitly forbid citing `"Fragmento N"`, and optionally strip parenthetical `Fragmento \d+` references in output sanitization (`output_guard.py` or `generation.py`).
   - Consider evaluating a slight context budget bump (`RAG_CONTEXT_MAX_CHARS` from `4500` to `5500`–`6000`) or prompt hint for key rule completeness on `TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, and `TC-E03` without increasing timeout risk.

**Alternatives**:
- *Switch to a larger LLM model* — would likely fix `TC-C01` and secondary omissions immediately, but trades away latency and local VRAM constraints.
- *Post-hoc regex/deterministic answer patches per TC* — rejected because it overfits to the calibration suite instead of fixing general RAG behavior.

**Files likely to change**:
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py`
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/src/dmai_agent/security/output_guard.py` (optional strip of `"Fragmento N"`)
- `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md` (plus Qdrant re-ingest)
- `agent/tests/unit/test_rules_rag_retrieval.py`
- `agent/tests/unit/test_rules_rag_generation.py`
- `agent/tests/unit/test_rules_rag_fidelity.py`

**Tests to add or update**:
- Unit test verifying `build_generation_user_prompt()` and `build_fidelity_user_prompt()` include `Versión:` metadata for every chunk (`TC-F02`).
- Unit test verifying `FIDELITY_SYSTEM_PROMPT` / `GENERATION_SYSTEM_PROMPT` encode the same-topic version attribution rule and forbid `"Fragmento N"` citations (`TC-F02`, `TC-C02`).
- Unit test in `test_rules_rag_retrieval.py` verifying a `"¿Cuántos talentos tiene el sistema?"` query ranks the `42 talentos` intro chunk ahead of `FUE (Parte 2/3)` and `rasgos_*.csv` (`TC-F01`).
- Unit test verifying a spell-audit query (`IPB`, `1 acción`, `M=4`) boosts the `Límite de Acciones según Carga de Dados` chunk into the top prompt window (`TC-C01`).
- E2E calibration re-run (Corrida 7) confirming `>= 85 %` lenient score and `0` regressions on Bloque A.

## Risks & Considerations

- **Latency / prompt budget**: Adding `Versión:` adds ~12–15 chars per chunk (~90 chars total — negligible). Bumping `RAG_CONTEXT_MAX_CHARS` above `4500` could raise latency on `qwen3:4b-q4km`, so measure before keeping.
- **Re-ingestion required**: Editing `gu_a_oficial_de_atributos_y_talentos_v1_0.md` requires re-ingesting that manual into Qdrant before running Corrida 7.
- **Strictness vs false rejections**: Tightening `FIDELITY_SYSTEM_PROMPT` on version attribution could increase `attempts=2` retries if the verifier becomes overly picky; test against the full 19-case suite.

## Open Questions

- [NEEDS CLARIFICATION: Confirm whether raw Run 6 response JSONs (especially retrieved chunk IDs/scores for `TC-C01` and `TC-F02`) are available locally to verify whether `TC-C01` was a retrieval omission or purely a 4B generation omission.]
- [NEEDS CLARIFICATION: Should `TC-D03` typo (*"applique"*) be treated purely as stochastic 4B output noise rather than a code fix?]
