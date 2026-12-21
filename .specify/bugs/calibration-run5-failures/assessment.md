# Bug Assessment: Retrieval misses, hallucinated rule exception, and LaTeX leaks in Corrida 5 (Mimir RAG)

- **Slug**: calibration-run5-failures
- **Created**: 2026-12-21
- **Source**: [docs/calibration_results_5.md](../../../docs/calibration_results_5.md) and current session telemetry (`corrida5_results.json`, `uvicorn_c5.log`)
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

Full `19/19` E2E calibration Corrida 5 against `qwen3:4b-q4km` (`rules_rag_v2`, `937.6 s`) completely unblocked the verification pipeline (`0/19` `no_data_cutoff`, `0/19` `temporary_unavailable`, `0` `rules_rag_fidelity_parse_error`, `15/17` first-attempt approvals, `0/3` zeros in Block A). However, global quality remains **Calibración parcial / NO-GO** (`23/38 = 60.5%` strict, `31/38 = 81.6%` lenient) due to three high-impact content failures and one confirmed formatting leak:

- **TC-D01 (`0/0`, retrieval miss):** Asked whether a Tipo 1 rune provokes an Attack of Opportunity (AdO) when engraved next to an enemy; retrieval returned `Ejemplo A` and `Ejemplo B` instead of the normative vulnerability rule, so the model answered **"No"** (contradicting the manual: all rune types 1–4 provoke AdO).
- **TC-B02 (`0/1`, hallucinated exception):** Answered correctly at first (*"No pierdes el recurso ni activas el CD"*), then conflated *Auditoría de Seguridad* from Spell Creation (`M ≥ 4` / `14 daño promedio`) to invent an exception where resource and CD *are* lost on interruption.
- **TC-F01 (`0/1`, retrieval miss):** Only retrieved `FUE (Parte 2/3)` and `Resumen de Cambios`, omitted `Voluntad`, and abstained instead of answering **`42` talentos**.
- **LaTeX leak (minor polish):** `TC-D03` emitted **`$3\text{d}6$`** once, `TC-A03` emitted **`$1\text{ turno}$`** once, and `TC-A01`/`TC-A03`/`TC-B02` emitted bare `$2$`/`$4$` math wrappers.
- **Secondary partial omissions:** `TC-E03` (omitted Cordura=100, Pre-muerte/pifia/Muerte Mental, Qi/Sha `-20..+20 (0 Zen)`), `TC-B03` (omitted `1d20 + Fuerza + Atletismo` bands), `TC-B04` (omitted 1/turn limit and persistence on success), `TC-D02` (did not contrast Fase 1 Grabado vs Fase 2 Imbución).

## Symptom

On `qwen3:4b-q4km`, the `rules_rag` subgraph now passes fidelity verification reliably, but retrieval still drops normative/introductory chunks in favor of examples or mid-document sections (`TC-D01`, `TC-F01`), generation occasionally extrapolates an unrelated rule chunk into a fabricated combat exception that slips past `fidelity_verify` (`TC-B02`), and Discord-targeted responses still leak raw LaTeX (`$3\text{d}6$`, `$1\text{ turno}$`) copied from the manual despite prompt prohibitions. Expected: normative rules and overview counts beat illustrative examples, `TC-B02` states only the prolonged-casting interruption rule without inventing exceptions, and output contains plain text with no LaTeX syntax.

## Reproduction

1. Start `uvicorn dmai_agent.api.app:app --host 127.0.0.1 --port 8000` with `OLLAMA_MODEL=qwen3:4b-q4km`, `OLLAMA_THINK=false`, `OLLAMA_TEMPERATURE=0.2`, `RAG_CONTEXT_MAX_CHARS=4500`, `RULES_RAG_VERIFY_TIMEOUT_SECONDS=90.0`, `RULES_RAG_SCORE_THRESHOLD=0.25`, `RULES_RAG_PER_QUERY_K=5`, `RULES_RAG_TOTAL_K=6`.
2. Send `POST /agent/query` with clean `session_key` values for the 19 cases in `docs/AC_Calibration.md` (specifically `TC-D01`, `TC-B02`, `TC-F01`, `TC-D03`, `TC-A03`).
3. Observe:
   - `TC-D01`: `sources` list contains `Ejemplo B` and `Ejemplo A` from `gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md`, missing `1. Principios Fundamentales de Diseño y Balance`; response answers `"No"`.
   - `TC-B02`: `sources` includes `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo`; response appends an invented `M >= 4` / `14` damage interruption exception, and `fidelity_verify` reports `supported=true`.
   - `TC-F01`: `sources` includes `FUE (Parte 2/3)` and `Resumen de Cambios`, missing the intro chunk with `42 Talentos`.
   - `TC-D03` / `TC-A03`: response contains `$3\text{d}6$` / `$1\text{ turno}$`.

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:25-46` — `_NORMATIVE_HEADER_RE` does not match `Principios Fundamentales`, and `_expand_domain_synonyms()` lacks expansions for rune vulnerability (`vulnerabilidad rúnica`, `tipos 1 a 4`) and total talent counts (`42 talentos`), so `Compensación por Vulnerabilidad Rúnica` does not receive the `+0.055` normative rerank boost over `Ejemplo A`/`Ejemplo B`.
- `docs/manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md:21-22` — The binding rule that **all** rune types (1–4) provoke AdO lives under `1. Principios Fundamentales de Diseño y Balance` (and contains LaTeX like `$2\text{d}4$`, `$3\text{d}6$`, `$1\text{ turno}$` throughout the file).
- `docs/manual/gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md:111-114` — `Paso 5 — Auditoría de Seguridad (Checklist)` contains `¿Si inflige más de $14$ de daño promedio ($M \ge 4$), exige al menos 2 acciones y 3 ranuras?`, which `TC-B02` retrieved and conflated into an interruption exception.
- `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md:4` — The authoritative `42 Talentos` count appears only in the opening paragraph, which was not retrieved by `TC-F01`.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:62` — Prohibits LaTeX only as an LLM instruction (`Prohibida cualquier sintaxis LaTeX`), which `qwen3:4b-q4km` intermittently ignores when manual chunks themselves contain LaTeX.
- `agent/src/dmai_agent/graph/rules_rag/generation.py:101,132` — Returns `truncate_answer(str(raw), max_answer_chars)` without any deterministic post-generation LaTeX sanitization.
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py` / `prompts.py:24-34` — `FIDELITY_SYSTEM_PROMPT` caught zero violations on `TC-B02`'s fabricated `M >= 4` interruption exception because the underlying numbers (`14`, `M >= 4`, `2 acciones y 3 ranuras`) *do* appear verbatim in the retrieved Spell Creation chunk.

## Root Cause Hypothesis

Confidence: **high**. All four defects are directly reproduced and traceable to concrete gaps between manual structure and `rules_rag`: (1) `retrieval.py`'s normative reranking heuristic (`_NORMATIVE_HEADER_RE` and `_expand_domain_synonyms`) misses `Principios Fundamentales de Diseño y Balance` (`TC-D01`) and introductory overview paragraphs (`TC-F01`), allowing illustrative examples or partial mid-doc chunks to fill `total_k=6`; (2) `TC-B02`'s retrieval surfaces `Paso 5 — Auditoría de Seguridad` alongside `Silenciado / Interrumpido`, and `qwen3:4b-q4km` merges the two unrelated rules (which also fools `fidelity_verify` because the numbers exist in context); and (3) `generation.py` relies solely on prompt compliance to suppress LaTeX, even though the source manual chunks themselves are rich in `$...\text{...}$` notation.

## Proposed Remediation

**Preferred**: Address retrieval precision, cross-rule conflation, and LaTeX output deterministically in small, isolated changes:

1. **Retrieval reranking (`retrieval.py`):**
   - Extend `_NORMATIVE_HEADER_RE` to boost `principios\s+fundamentales`, `leyes\s+generales`, and `vulnerabilidad\s+r[uú]nica` so `TC-D01`'s binding AdO rule outranks `Ejemplo A` and `Ejemplo B` even before cutoff.
   - Add domain synonym expansions in `_expand_domain_synonyms()` for rune AdO queries (e.g., `runa` + `ataque de oportunidad` → `vulnerabilidad runica tipos 1 a 4`) and talent-count queries (`cuantos talentos` / `cantidad de talentos` → `7 atributos principales 42 talentos`).
   - Consider boosting introductory/overview chunks slightly when a query asks for totals/counts (`cuántos`, `total de`) or adding a light penalty to `flujo de trabajo paso a paso` / `auditoría de seguridad` when the query asks about combat interruption (`TC-B02`).
2. **Deterministic LaTeX sanitizer (`generation.py`):**
   - Add a small pure helper (e.g. `_strip_latex_math(text: str) -> str`) applied before `truncate_answer()` in both `generate_draft` and `regenerate_draft` that unwraps inline `$...$` / `$$...$$`, removes `\text{...}` keeping its inner content, and normalizes common tokens (`\times` → `×`, `\ge` → `≥`, `\le` → `≤`) without touching literal currency or non-math `$`.
3. **Fidelity prompt precision (optional minimal tweak in `prompts.py`):**
   - Clarify in `FIDELITY_SYSTEM_PROMPT` rule `1` (`"invented"`) that applying a *creation/balance checklist* rule (e.g., spell-design `M >= 4`) to a different mechanic (e.g., combat interruption) counts as an unsupported extrapolation.

**Alternatives**:
- *Re-chunking / enriching manual Markdown headers:* Adding a dedicated summary table of `42 talentos` in `gu_a_oficial_de_atributos_y_talentos_v1_0.md` and plain-texting LaTeX in `docs/manual/` would fix the root corpus noise too, **trade-off:** requires re-ingesting Qdrant and touches manual source files.
- *Raising `RULES_RAG_TOTAL_K` from `6` to `8`:* Gives more chance for normative chunks to survive cutoff, **trade-off:** increases context length and latency on `qwen3:4b-q4km` CPU/local inference and may add more distracting chunks like `Auditoría de Seguridad`.

**Files likely to change**:
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py`
- `agent/src/dmai_agent/graph/rules_rag/generation.py`
- `agent/src/dmai_agent/graph/rules_rag/prompts.py` (optional minimal tweak for cross-rule conflation)
- `agent/tests/unit/test_rules_rag_retrieval.py`
- `agent/tests/unit/test_rules_rag_generation.py` (or existing generation test module)

**Tests to add or update**:
- `retrieval`: normative `1. Principios Fundamentales de Diseño y Balance` (`Compensación por Vulnerabilidad Rúnica`) outranks `Ejemplo A` / `Ejemplo B` for `TC-D01`.
- `retrieval`: intro chunk containing `42 Talentos` survives cutoff for `TC-F01` (`"¿Cuántos talentos tiene el sistema?"`).
- `retrieval`: `TC-B02` combat-interruption query prefers combat/state rules over `Flujo de Trabajo Paso a Paso` / `Auditoría de Seguridad`.
- `generation`: `_strip_latex_math` converts `$3\text{d}6$` → `3d6`, `$1\text{ turno}$` → `1 turno`, `$2$` → `2`, while leaving normal text and non-LaTeX prose untouched.

## Risks & Considerations

- **Over-boosting `Principios Fundamentales`:** could occasionally pull the intro section into unrelated specific-rune queries if the boost exceeds normal header overlap; keep adjustment moderate (same band as existing `+0.055`) and verify with regression tests.
- **Over-aggressive LaTeX regex:** a naive `\$...\$` stripper could corrupt literal prices if any appear; constrain matching to math-like spans (digits, `\text{...}`, operators, short variables) and unit-test edge cases.
- **Hardcoding `42` in query expansion:** synonym expansion should avoid injecting factual answers into the retriever if the manual count ever changes; prefer lexical anchors like `atributos principales talentos asociados` instead of embedding the literal number `42` if preferred.
- **Real-model validation required:** unit tests confirm reranking and sanitization, but a targeted/full Corrida 6 against `qwen3:4b-q4km` is required to confirm `TC-D01`, `TC-B02`, `TC-F01`, and the GO threshold (`>= 85%` global, `0` zeros in Block A).

## Open Questions

- [NEEDS CLARIFICATION: Should we avoid putting the literal number `42` inside `retrieval.py`'s synonym expansion (using structural keywords like `atributos principales talentos asociados` instead), or re-ingest an explicit summary chunk in `docs/manual/`?]
- [NEEDS CLARIFICATION: Should the LaTeX sanitizer live inside `rules_rag/generation.py` only, or as a shared helper used by other LLM answer paths too (e.g., `graph/prompts.py` callers)?]
