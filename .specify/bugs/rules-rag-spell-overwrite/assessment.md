# Bug Assessment: Rules RAG hijacked by deterministic spell formatter and spurious CSV fallback

- **Slug**: rules-rag-spell-overwrite
- **Created**: 2026-12-19T21:23:51+01:00
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: critical

## Report (verbatim or summarized)

Diagnóstico reportado sobre una batería de 5 preguntas de reglas, estados alterados y equipo:

1. Desplazamiento forzado (1 natural en 2.ª acción) → Esperado: `0 metros` (no avanza). Observado: Tabla de hechizos de Nigromancia (*Espora de Putrefacción*, *Atracción Letal*). Log: `decision: llm_generated`, `supported: true`, `latency_ms: 22317.28`.
2. Estado *Aturdido* + daño directo → Esperado: Se rompe al instante; el impacto no es crítico. Observado: Tabla de hechizos con "Golpe" (*Golpe Arcano*, *Golpe de Punto Vital*, etc.). Log: `decision: llm_generated`, `supported: true`, `latency_ms: 5638.8`.
3. *Alteración Mental* + daño directo → Esperado: Salvación reactiva con Ventaja (excluye DoTs). Observado: Tabla de hechizos elementales con columnas desplazadas. Log: `decision: llm_generated`, `supported: true`, `latency_ms: 5841.22`.
4. Bloqueo con escudo / *Defensa Robusta* fallida → Esperado: Absorbe el escudo tras restar su Red. Física (y evalúa rotura). Observado: Tabla de hechizos "Escudo..." con columnas desplazadas. Log: `decision: llm_generated`, `supported: true`, `latency_ms: 5498.38`.
5. Combinación prohibida de capas de armadura → Esperado: Malla y Placas (en una misma pieza). Observado: Tabla de hechizos de Abjuración/Encantamiento (*Armadura de arrabio*, *Armadura arcana*, etc.). Log: `decision: llm_generated`, `supported: true`, `latency_ms: 18855.85`.

Adicionalmente, el reporte señala:
- Mensajes de `"Tool calling nativo no devolvió evidencia; intentando fallback JSON."` en las 5 consultas.
- Columnas desplazadas/corrompidas en Q3 (*Comunión Elemental*, *Purgar Espíritu Elemental*) y Q4 (*Escudo de Relámpagos*, *Escudo de Tierra*).
- Un corte `out_of_domain_cutoff` (`domain_reason: "out_of_domain_general"`, `n_queries: 0`, `latency_ms: 7.67`) previo a la batería.
- `used_history_for_rewrite: true` en Q5 (frente a `false` en Q1–Q4).

## Symptom

When a user asks a rules, combat, status-effect, or equipment question that contains any 4+ character word matching a spell name substring in MongoDB (e.g., `golpe`, `escudo`, `armadura`, `elemental`), the system discards the valid Qdrant rules evidence and returns a deterministic spell catalog table (`"Aquí tienes los hechizos encontrados en el manual según tu consulta:"`) while still logging `decision: "llm_generated"` and `supported: true`. Separately, malformed unquoted commas in `docs/manual/elemental_spells.csv` (and 3 other CSVs) shift columns in rendered spell tables.

## Reproduction

1. Ingest the manual corpus including `docs/manual/elemental_spells.csv` and unified `spells` collection in MongoDB.
2. Send any rules/equipment question via `RulesRAGSubgraph` (or `DMAIAPP` / API `/agent/query`) containing a common Spanish word `>= 4` chars that appears in a spell's `Nombre` column (for example, questions mentioning *golpe*, *escudo*, *armadura*, or *atracción*).
3. Observe `MongoCsvTool.resolve_query_with_llm()` logging `"Tool calling nativo no devolvió evidencia; intentando fallback JSON."` and then invoking `_deterministic_spell_fallback()`.
4. Observe the final response starting with `"Aquí tienes los hechizos encontrados en el manual según tu consulta:"` instead of answering the rules question, while the `rules_rag` log emits `decision: "llm_generated"` and `supported: true`.
5. Validate `docs/manual/elemental_spells.csv` with Python's `csv.reader` and observe 33 of 50 rows with column counts not equal to the header's 13 columns.

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:196-226` (`_node_retrieve_merge`) — Unconditionally invokes `self.csv_tool.resolve_query_with_llm(...)` for every rules/lore query and prepends any returned CSV items ahead of Qdrant chunks (`(list(csv_items) + qdrant_tail)[:merged_cap]`), displacing valid manual evidence.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:494-530` (`resolve_query_with_llm`) — After native tool calling and JSON fallback both return no evidence (which is the *correct* outcome for non-spell rules questions), line 525 unconditionally calls `self._deterministic_spell_fallback(cleaned_query)`.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:614-627` (`_deterministic_spell_fallback`) — Token-level fallback queries MongoDB's `spells` collection `Nombre` field for **every** distinctive token `>= 4` chars, even when the query contains no spell keyword (`hechizo`, `spell`, `conjuro`). Any substring hit returns up to 5 spell rows with `chunk_id` prefixed `mongodb_csv_` and `payload.tipo == "hechizo"`.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:250-260` (`_node_generate_draft`) — Calls `try_format_spell_response(query, items)` unconditionally before LLM generation; when non-`None`, skips LLM generation entirely (`llm_invoked: False`, `deterministic_spell_formatted: True`).
- `agent/src/dmai_agent/graph/spell_formatter.py:142-151` (`try_format_spell_response`) — Filters `docs` down to only `is_structured_csv_spell(d)` rows and, even when only a subset of `items` are CSV spells alongside valid Qdrant rules chunks, silently discards all Qdrant rules evidence and emits the spell catalog table (`format_spell_list`, line 108).
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:278-284` (`_node_fidelity_verify`) and `331-345` (`_node_respond_verified`) — When `deterministic_spell_formatted` is `True`, bypasses fidelity verification with a hard-coded `FidelityVerdict(supported=True, ...)` and logs `decision="llm_generated"`, masking the fact that no LLM rules answer was generated.
- `agent/src/dmai_agent/graph/workflow.py:625-639` (`_node_generate_response`) — Contains the same unconditional `try_format_spell_response(effective_query, prompt_docs)` path in the legacy non-subgraph workflow.
- `docs/manual/elemental_spells.csv` (33/50 malformed rows, e.g. lines 2, 3, 7, 8, 9, 12, 15, 17, 18, 19, 31) — Unquoted commas inside `Descripción` shift values into `Tipo`, `Utilidad`, `Tipo de hechizo`, etc. Also affected: `docs/manual/hechizos_de_chi.csv` (2/34+ rows: lines 34, 35), `docs/manual/magic_runes.csv` (125 malformed rows), and `docs/manual/cat_logo_completo_de_runas_m_gicas_12_escuelas.csv` (125 malformed rows).

## Root Cause Hypothesis

**High confidence.** The report's hypothesis #1 (late overwrite in `workflow.py`, `api/app.py`, or Discord `bot.py`) is **disproved** — `rules_rag` itself produces the spell table and logs `decision="llm_generated"` / `supported=True` because of a four-stage chain inside `rules_rag` + `MongoCsvTool`: (1) `RulesRAGSubgraph._node_retrieve_merge` always calls `csv_tool.resolve_query_with_llm`; (2) when native tool calling and JSON fallback correctly return no evidence for non-spell questions, `resolve_query_with_llm` falls through to `_deterministic_spell_fallback`, whose token-level loop matches any `>= 4`-char word against `spells.Nombre` without requiring spell intent; (3) those spurious `mongodb_csv_*` spell rows are prepended to `bundle.items`, and `_node_generate_draft` calls `try_format_spell_response`, which silently drops all Qdrant rules chunks whenever *any* `mongodb_csv_*` spell row is present; (4) `_node_fidelity_verify` hard-codes `supported=True` when `deterministic_spell_formatted` is `True`, and `_node_respond_verified` emits `decision="llm_generated"`, creating the illusion that a valid rules answer was generated and later overwritten. Independently, the shifted columns in Q3 and Q4 are caused by unquoted commas inside the `Descripción` column of `docs/manual/elemental_spells.csv` (33 malformed rows), not by `spell_formatter.py`.

## Proposed Remediation

**Preferred**: Fix all three contributing layers cleanly:
1. **Gate `_deterministic_spell_fallback` on explicit spell intent** in `agent/src/dmai_agent/tools/csv_mongo_tool.py`: do not run the token-level `Nombre` fallback when the query lacks spell intent (no spell keyword such as `hechizo`/`spell`/`conjuro`/`truco`/`sortilegio` and no explicit spell-name/cost/effect lookup pattern), and never match generic single tokens inside long rules sentences.
2. **Prevent `try_format_spell_response` from hijacking mixed rules+CSV results** in `agent/src/dmai_agent/graph/spell_formatter.py` (and callers in `rules_rag/subgraph.py` and `workflow.py`): only return the deterministic spell table when *all* retrieved items are structured CSV spells OR when the user query explicitly asks for a spell/spell list. Otherwise, fall through to normal LLM generation using the combined evidence (or keep Qdrant rules evidence intact).
3. **Improve observability accuracy** in `agent/src/dmai_agent/graph/rules_rag/subgraph.py`: emit a distinct field or log marker (e.g. `deterministic_spell_formatted=True` in the `rules_rag` structured log) so deterministic formatter outputs are immediately distinguishable from actual LLM-generated answers (`llm_invoked=True`).
4. **Repair malformed CSV files** (starting with `docs/manual/elemental_spells.csv` and `docs/manual/hechizos_de_chi.csv`, and reviewing `magic_runes.csv` / `cat_logo_completo_de_runas_m_gicas_12_escuelas.csv`): properly RFC-4180 quote fields containing commas (or fix during re-ingestion) and add a CSV integrity validation test.

**Alternatives**:
- *Only fix `try_format_spell_response` without fixing `_deterministic_spell_fallback`*: avoids table hijacking when Qdrant chunks are present, but still pollutes the LLM prompt with spurious spells and adds unnecessary MongoDB + LLM fallback latency (5–22 s per query).
- *Disable `csv_tool` inside `RulesRAGSubgraph`*: breaks legitimate spell lookup queries in Discord/API.

**Files likely to change**:
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/src/dmai_agent/graph/spell_formatter.py`
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py`
- `agent/src/dmai_agent/graph/workflow.py`
- `docs/manual/elemental_spells.csv`
- `docs/manual/hechizos_de_chi.csv`
- `agent/tests/unit/test_spell_formatter.py` (or existing unit test file)
- `agent/tests/unit/test_csv_mongo_tool.py` (or existing unit test file)
- `agent/tests/integration/test_rules_rag_subgraph_integration.py`

**Tests to add or update**:
- Unit test: `MongoCsvTool._deterministic_spell_fallback` returns `[]` for rules/states/equipment queries containing words like `golpe`, `escudo`, `armadura`, `desplazamiento`, `alteración`.
- Unit test: `try_format_spell_response` returns `None` when `docs` mixes Qdrant rules chunks with CSV spell rows and the query does not express spell intent.
- Unit/data test: validate all CSVs in `docs/manual/*.csv` have consistent column counts matching their headers (`csv.reader`).
- Integration test in `agent/tests/integration/`: assert that rules/combat/status/equipment queries (with a mocked/populated `csv_tool`) do **not** return `"Aquí tienes los hechizos encontrados en el manual según tu consulta:"` and preserve `llm_invoked=True`.

## Risks & Considerations

- **Recall regression on legitimate spell lookups**: Tightening `_deterministic_spell_fallback` must still allow bare spell-name queries (e.g., `"Bola de Fuego"`, `"¿Cuánto cuesta Descarga de Relámpagos?"`) when the user is genuinely asking about a spell by exact/phrase match rather than embedding a generic word in a rules question.
- **Re-ingestion required after CSV fix**: Fixing `docs/manual/elemental_spells.csv` and `docs/manual/hechizos_de_chi.csv` on disk will not repair already-ingested rows in MongoDB or Qdrant until the CSV ingestion script is re-run.
- **Latency**: Avoiding spurious tool-calling fallback work on non-spell queries is expected to *reduce* latency on rules queries, while keeping `rules_rag` observability honest.
- **Separate minor observations not blocking the main fix**:
  - `out_of_domain_cutoff` (`domain_reason: "out_of_domain_general"`) prior to the 5 queries should be inspected separately with the exact input message if considered a false positive.
  - `used_history_for_rewrite: true` in Q5 is expected behavior when session history is present and was not the cause of the spell table overwrite.

## Open Questions

- [NEEDS CLARIFICATION: Should `docs/manual/magic_runes.csv` and `docs/manual/cat_logo_completo_de_runas_m_gicas_12_escuelas.csv` (125 malformed rows each) be repaired in the same fix pass or tracked separately?]
- [NEEDS CLARIFICATION: What was the exact text of the message at `21:06:37` that triggered `out_of_domain_cutoff` (`domain_reason: "out_of_domain_general"`), to verify whether it was a false positive?]
