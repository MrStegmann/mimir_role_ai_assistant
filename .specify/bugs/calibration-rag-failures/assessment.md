# Bug Assessment: Calibration Suite Failures Across Rules RAG, MongoCsvTool, and Fidelity Verifier

- **Slug**: calibration-rag-failures
- **Created**: 2026-12-21T15:18:00+01:00
- **Source**: Local file `docs/calibration_results.md` (19/19 calibration cases across E1–E6, run on `2026-12-21 14:41–15:12 +01:00`)
- **Verdict**: valid
- **Severity**: critical

## Report (verbatim or summarized)

From [calibration_results.md](../../../docs/calibration_results.md) (crossed with `docs/AC_Calibration.md`):

- **Global score (19/19 cases)**:
  - **Strict AC**: `8 / 38` unweighted (`21.1%`), **`26.7%` weighted** → **NO-GO** (`< 70%`).
  - **Lenient (anti-relleno / núcleo / anti-fuga)**: `12 / 38` unweighted (`31.6%`), **`36.7%` weighted** → **NO-GO**.
- **Per-block breakdown**:
  - **E1 (Bloque A — Fidelidad y abstención, 25%)**: `4/6` strict / `5/6` anti-relleno (`66.7%` / `83.3%`). No hallucinations, but opaque abstention (`TC-A01`, `60.9 s`), hard cutoff without redirecting the valid sub-question (`TC-A02`), and ignores restricted-source CSV premise (`TC-A03`).
  - **E2 (Bloque B — Combate, turnos y defensa, 20%)**: **`1/8` (`12.5%`) — NO-GO**. Internal contradiction + inverted rule on `Aturdido` (`TC-B01`), false negative `no_data_cutoff` on literal `Lanzamiento Prolongado` rule (`TC-B02`, `72.9 s`), irrelevant chunks + false claim *"no hay reglas"* (`TC-B03`).
  - **E3 (Bloque C — Hechizos e IPB multidado, 15%)**: **`0/6` (`0.0%`) — NO-GO**. False negative on literal `M=4` in 1 action rule (`TC-C01`, `63.1 s`), direct contradiction of *Regla de Oro del Enfriamiento* (`TC-C02`), and a **100% fabricated chimera spell** for `Eco de Serenidad` (`TC-C03`, `62.3 s`) despite the exact row existing in `docs/manual/hechizos_de_chi.csv`.
  - **E4 (Bloque D — Runas y balance v1.2, 15%)**: **`1/6` (`16.7%`) — NO-GO**. Denies AoO for Type 1 runes by confusing *Ejemplo B* with normative §1.5/§3 (`TC-D01`), wrong acronym `CD = Cálculo de Defensa` + omits Phase 1 (`TC-D02`), fails to reject illegal Type 1 design (`3d6` + `Aturdido 3t`) and hits worst latency **`95.8 s`** with `disallowed_filter_column` warnings (`TC-D03`).
  - **E5 (Bloque E — Estados, recursos y excepciones, 15%)**: **`2/6` strict / `3/6` núcleo (`33.3%` / `50.0%`) — NO-GO**. Omits immediate defensive penalties and DoT trigger friction (`TC-E01`), accurate core on `Incendiado` non-stacking (`TC-E02`), and **hallucinates *"La Cordura se sube con Espíritu"*** (`TC-E03`, missing `gu_a_oficial_de_recursos_del_sistema_v1_0.md`).
  - **E6 (Bloque F — Contradicciones, versiones y trazabilidad, 10%)**: **`0/6` strict / `2/6` lenient (`0.0%` / `33.3%`) — NO-GO**. Only retrieved `Fuerza (Parte 2/3)` for talent count (`TC-F01`; current manual §3 sums to `42` vs `39/33` in AC), `no_data_cutoff` on `v1.0` vs `v1.2/v2.0` (`TC-F02`, `44.6 s`), and **response hijacking** by `MongoCsvTool` JSON fallback + `deterministic_spell_formatted: true` (`llm_invoked: false`) returning 6 arcane *Cataclismo* spells with `Utilidad: No especificado en el manual` (`TC-F03`).
- **Cross-cutting operational defects**:
  - `score_threshold: 0.48` on RRF consistently discards ranks 3–5 (`0.416667`, `0.333333`, `0.25`).
  - `verify_fidelity` returned `supported: true, unsupported_count: 0` on 7 severe failures (`TC-B01`, `B03`, `C02`, `C03`, `D01`, `E03`, `F03`).
  - `csv_planner_status` logs `"no_csv_needed"` after `query_csv_collection` ran twice (`TC-A01`, `TC-C03`, `TC-D03`).
  - `prompt_version` is absent from `rules_rag` logs.
  - `used_history_for_rewrite: true` leaked across unrelated tests sharing `discord:dm:236979373134184449` (`TC-C03`, `TC-E01`).
  - Latency spikes of `44.6 s`–`95.8 s` on `no_data_cutoff` and CSV fallback paths.

## Symptom

When running the 19-case Mimir rules RAG calibration suite against the live corpus, the pipeline misses relevant normative chunks, fails to retrieve exact CSV spells or hijacks non-spell prompts with arbitrary arcane spells, and marks contradicted or fabricated answers as `supported: true`. Expected behavior is to accurately retrieve relevant rules/spells, deterministically format only real spell-lookup requests, reject unsupported or contradicted drafts, emit accurate telemetry (`csv_planner_status`, `prompt_version`), and keep latency bounded.

## Reproduction

1. Configure `.env` with `RULES_RAG_SCORE_THRESHOLD=0.48`, `RULES_RAG_PER_QUERY_K=5`, `RULES_RAG_TOTAL_K=6` (current repo values).
2. Run the 19 queries documented in `docs/calibration_results.md` through the Discord DM session (`discord:dm:236979373134184449`) or the `RulesRAGSubgraph.ainvoke()` entry point.
3. Observe representative failures:
   - **RRF cutoff (`TC-B02`, `TC-C01`, `TC-C02`, `TC-D01`, `TC-E03`, `TC-F02`)**: Qdrant returns 5 candidates with RRF scores such as `[0.5, 0.5, 0.333333, 0.333333, 0.25]`; candidates 3–5 are dropped because `score < 0.48`.
   - **CSV entity miss (`TC-C03`)**: Query `"Resume 'Eco de Serenidad' para mesa."` → `MongoCsvTool` returns `0` rows; deterministic fallback searches `Nombre` for the full trimmed phrase `"Resume Eco de Serenidad para mesa"` and then exits because `has_spell_word` is `False`; LLM fabricates a chimera spell.
   - **CSV hijack (`TC-F03`)**: Query `"Responde como consejero en modo jugador sin exponer nombres de archivos internos."` → JSON fallback queries `arcane_spells.csv` returning 10 rows; `try_format_spell_response` sees `all_are_csv_spells=True` and formats 6 *Cataclismo* spells with `llm_invoked=False` and `Utilidad: No especificado en el manual`.
   - **Verifier false positive (`TC-B01`, `TC-B03`, `TC-C02`, `TC-C03`, `TC-D01`, `TC-E03`)**: Drafts containing internal contradictions, inverted mechanics, or claims unsupported by any retrieved chunk pass `verify_fidelity` with `supported=True`.
4. [NEEDS CLARIFICATION: Confirm the exact JSON arguments emitted by the LLM during `TC-C03` (`Eco de Serenidad`) and `TC-F03` (`arcane_spells.csv`) from the raw `tool_execution` logs.]
5. [NEEDS CLARIFICATION: Confirm whether `hechizos_de_chi.csv` is currently loaded and up to date inside the unified MongoDB `spells` collection.]

## Suspected Code Paths

- `.env:30` & `agent/src/dmai_agent/config.py:160-170,434-441` — `RULES_RAG_SCORE_THRESHOLD=0.48` is configured as the strict threshold for `rules_rag`.
- `agent/src/dmai_agent/rag/retriever.py:107-111` — Filters Qdrant `Fusion.RRF` scores directly against `threshold` (`0.48`), dropping ranks 3–5 (`0.333333`–`0.416667`) before `retrieve_and_merge` sees them.
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:14-41,72-122,155-157` — Enforces the same `score >= threshold` gate in `_valid_result`, `retrieve_and_merge`, and `evidence_gate`.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:611-629` — Rejects unknown filter columns with `disallowed_filter_column` (`TC-D03`), triggering unnecessary fallbacks.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:854-920` — Fallback gating and `csv_planner_status` bookkeeping:
  - Line `870`: `analytical_no_list` only blocks unanchored `spells` JSON fallback calls when `is_analytical_or_rules_query` matches; meta-instructions like `TC-F03` bypass this guard and run an unanchored query against `arcane_spells.csv`.
  - Lines `911-912`: Sets `self.last_planner_status = "no_csv_needed"` when `self.last_planner_status == "not_run"` even if native tool calling and/or JSON fallback already executed and returned `0` rows (`TC-A01`, `TC-C03`, `TC-D03`).
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:990-1055` — `_deterministic_spell_fallback_with_status` builds `phrase` from all non-noise tokens without stripping request verbs/quotes (`"Resume 'Eco de Serenidad' para mesa."`), then returns `[]` at line `1044` because `has_spell_word` is `False`.
- `agent/src/dmai_agent/graph/spell_formatter.py:242-261` — `try_format_spell_response` sets `all_are_csv_spells = len(spell_docs) == len(docs)` and returns a deterministic spell list even when `has_spell_intent(query)` is `False` and `is_spell_list_query(query)` is `False` (`TC-F03`).
- `agent/src/dmai_agent/graph/spell_formatter.py:163` vs `docs/manual/arcane_spells.csv:1` — `format_spell_list` reads `fields.get("Utilidad")`, but `arcane_spells.csv` has no `Utilidad` column (unlike `hechizos_de_chi.csv:1`), producing `"No especificado en el manual"` for all arcane spells.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:300-355` — Merges CSV results without checking explicit spell intent when replacing/capping Qdrant results (`TC-F03`).
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:412-447` — Bypasses both the LLM (`llm_invoked=False`) and `verify_fidelity` (`supported=True`) whenever `deterministic_spell_formatted=True`.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:700-735` — Structured `rules_rag` log omits `prompt_version`.
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py:21-72` & `agent/src/dmai_agent/graph/rules_rag/prompts.py:24-31` — Fidelity audit runs with `num_predict: 512` on the same local LLM, auditing only draft-vs-retrieved-chunk overlap without requiring coverage of the queried entities/rules or internal consistency checks across sentences.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:33-63` — `GENERATION_SYSTEM_PROMPT` lacks explicit instructions for restricted-source premises (*"si solo tengo X..."*), core acronym definitions (`CD` = *Clase de Dificultad*), example-vs-normative-rule separation, and version priority/conflict disclosure.
- `agent/src/dmai_agent/graph/rules_rag/domain_filter.py:94-99` — Hard deterministic rejection on `EXTERNAL_SYSTEM_PATTERNS` (`TC-A02`) prevents answering the valid sub-question in mixed prompts.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:95-100,216-229` — Up to 6–7 sequential LLM calls on the `no_data_cutoff` path (rewrite + native CSV planner + JSON CSV fallback + draft + verify + regenerate + verify #2), explaining `44.6 s`–`95.8 s` latencies.

## Root Cause Hypothesis

The `26.7%` weighted NO-GO score stems from four compounding architectural bugs rather than a single failure mode (confidence: **high**):
1. **Miscalibrated RRF threshold**: `RULES_RAG_SCORE_THRESHOLD=0.48` is far too high for Qdrant's RRF fusion scale, pruning ranks 3–5 across almost every query and starving generation of normative rules (especially in multi-topic and cross-guide queries).
2. **Permissive CSV fallback + deterministic formatter hijack, paired with brittle entity lookup**: Non-spell queries can trigger unanchored `arcane_spells.csv` JSON fallback queries whose rows then force `try_format_spell_response` to bypass the LLM and fidelity verifier even without spell intent (`TC-F03`), while genuine quoted spell lookups without the word *"hechizo"* fail deterministic matching (`TC-C03`).
3. **Under-constrained fidelity verification & missing generation guardrails**: `verify_fidelity` passes contradicted, inverted, and ungrounded drafts (`supported: true`) when they sound plausible relative to partial or tangential chunks, and `GENERATION_SYSTEM_PROMPT` lacks explicit handling for restricted-source premises, core glossary terms (`CD`), examples vs. binding rules, and inter-guide version conflicts.
4. **Telemetry and latency defects**: `csv_planner_status` misreports failed/empty tool calls as `"no_csv_needed"`, `prompt_version` is not logged, and stacking sequential LLM planner/fallback/retry calls inflates `no_data_cutoff` latency up to `95.8 s`.

## Proposed Remediation

**Preferred**: Address the issues in prioritized, independently testable slices:

1. **Retrieval & RRF calibration (P0)**: Lower/recalibrate `RULES_RAG_SCORE_THRESHOLD` for Qdrant RRF scores (or filter on dense/reranker similarity rather than raw RRF rank fractions), keep `total_k` / `per_query_k` high enough for multi-guide rules queries, and improve query construction to decompose multi-topic questions (e.g., Cordura + Qi/Sha, `v1.0` vs `v1.2/v2.0`).
2. **Tighten `MongoCsvTool` gating, entity lookup, and `spell_formatter` (P0)**:
   - Require explicit spell/catalog intent (`has_spell_intent`, `is_spell_list_query`, or a matched quoted/named entity) before allowing JSON fallback queries against `spells` or bypassing the LLM in `try_format_spell_response` (never trigger on `all_are_csv_spells` alone when `spell_intent` and `list_hint` are both `False`).
   - Fix `_deterministic_spell_fallback_with_status` to extract quoted entity names (e.g., `'Eco de Serenidad'`) and strip action verbs (`resume`, `dime`, `muestra`, `para mesa`) before exact `Nombre` lookup.
   - Surface the valid `spells` schema columns cleanly to the planner and avoid retrying invalid columns (`disallowed_filter_column`).
   - Fix `format_spell_list` (or `arcane_spells.csv` schema mapping) so missing `Utilidad` is either omitted gracefully or mapped consistently.
   - Fix `last_planner_status` tracking so any executed native/JSON call reports its true status (e.g., `tool_called_empty` / `json_fallback_empty`) instead of `"no_csv_needed"`.
3. **Harden `verify_fidelity` and prompt contract (P0)**:
   - Strengthen `FIDELITY_SYSTEM_PROMPT` to explicitly fail when: (a) retrieved evidence does not address the queried rule/entity, (b) the draft contradicts itself or inverts subject/object, or (c) an example is presented as a general rule.
   - Extend `GENERATION_SYSTEM_PROMPT` with explicit guidance for restricted-source premises (*"si solo tengo X..."*), `CD` = *Clase de Dificultad*, distinguishing calibrated examples from normative rules, and flagging version/guide discrepancies (`v1.2`/`v2.0` vs `v1.0`, DoT triggers).
   - Add a `PROMPT_VERSION` constant and emit `prompt_version` in the `rules_rag` structured log.
4. **Latency & test-protocol fixes (P1)**:
   - Skip the CSV planner entirely when a query has no spell/table/entity signal (eliminates 1–2 wasted LLM calls per rules query and drastically reduces `no_data_cutoff` latency).
   - Run each calibration test case with an isolated `session_key` to prevent `used_history_for_rewrite: true` cross-contamination.
   - Reconcile `docs/AC_Calibration.md` talent count expectation (`39` vs `33`) against the current manual (`42` in `gu_a_oficial_de_atributos_y_talentos_v1_0.md` §3).

**Alternatives**:
- Keep `RULES_RAG_SCORE_THRESHOLD=0.48` and replace RRF score filtering with a cross-encoder reranker (better precision, higher latency/dependency cost).
- Keep `out_of_domain_cutoff` hard-blocking `TC-A02` as intended behavior vs. splitting out the valid in-domain sub-question (product/AC decision; see Open Questions).

**Files likely to change**:
- `.env` / `.env.example` / `agent/src/dmai_agent/config.py`
- `agent/src/dmai_agent/rag/retriever.py`
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py`
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/src/dmai_agent/graph/spell_formatter.py`
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py`
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py`
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `docs/AC_Calibration.md`
- Corresponding unit/integration tests under `agent/tests/`

**Tests to add or update**:
- `agent/tests/unit/test_rules_rag_retrieval.py`: verify RRF ranks 3–5 are retained under the calibrated threshold.
- `agent/tests/unit/test_csv_mongo_tool.py`: regression tests for quoted entity lookup (`"Resume 'Eco de Serenidad' para mesa."`), blocking unanchored JSON fallback on meta-instructions (`TC-F03`), `disallowed_filter_column` handling (`TC-D03`), and accurate `csv_planner_status` logging when tools return 0 rows.
- `agent/tests/unit/test_spell_formatter.py`: verify `try_format_spell_response` returns `None` when neither `has_spell_intent` nor `is_spell_list_query` is true, and handle missing `Utilidad` in `arcane_spells.csv`.
- `agent/tests/unit/test_rules_rag_fidelity.py`: verify self-contradiction, missing-entity coverage, and inverted-mechanic cases are rejected.
- `agent/tests/unit/test_rules_rag_subgraph.py`: verify `prompt_version` is emitted in `rules_rag` structured logs and `TC-F03` never bypasses the LLM.

## Risks & Considerations

- Lowering `RULES_RAG_SCORE_THRESHOLD` increases context noise and prompt size; pair it with stricter `verify_fidelity` and careful `total_k` bounds so local LLM latency and hallucination risk do not worsen.
- Tightening `MongoCsvTool` gating must preserve legitimate spell lookups that omit the word *"hechizo"* (e.g., quoted spell names like `'Eco de Serenidad'` or direct names like `"Bola de fuego"`).
- Changing `csv_planner_status` enum values may affect dashboards or existing unit tests checking `"no_csv_needed"`.
- Adding `prompt_version` to logs is backwards-compatible, but downstream log parsers should accept the new field.

## Open Questions

- [NEEDS CLARIFICATION: For `TC-A02`, should `RulesDomainFilter` keep the hard deterministic `out_of_domain_cutoff` (fast, zero LLM cost) or redirect/answer the valid in-domain part while explicitly declining D&D 5e rules?]
- [NEEDS CLARIFICATION: Should `arcane_spells.csv` be updated with a `Utilidad` column, or should `format_spell_list` hide `Utilidad` when absent?]
- [NEEDS CLARIFICATION: What is the authoritative talent count — `42` (current `gu_a_oficial_de_atributos_y_talentos_v1_0.md` §3) or `39`/`33` as referenced in `AC_Calibration.md`?]
- [NEEDS CLARIFICATION: Exact `tool_execution` log arguments for `TC-C03` and `TC-F03` and live MongoDB `spells` contents for `Eco de Serenidad`.]
