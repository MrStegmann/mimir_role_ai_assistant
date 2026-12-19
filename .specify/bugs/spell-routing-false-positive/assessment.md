# Bug Assessment: Analytical and rules queries erroneously routed to deterministic spell formatter

- **Slug**: spell-routing-false-positive
- **Created**: 2026-12-20
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

> Tras realizar 20 preguntas, 18 preguntas han pasado correctamente el test. Las dos preguntas que han fallado saltan a la consulta de lista de hechizos en lugar de responder con el manual.

Trace excerpts for the two failing queries:

1. **Query 1**: `"¿Qué ocurre con el tiempo de reutilización (CD) de un hechizo defensivo si se emplea en defensa y la tirada defensiva falla?"`
   - `dmai_agent.rag.retriever:search:133`: `evaluated_scores=[1.0, 0.666667, 0.25, 0.25, 0.25] | returned=5`
   - `dmai_agent.tools.csv_mongo_tool:resolve_query_with_llm:502`: `"Tool calling nativo no devolvió evidencia; intentando fallback JSON."`
   - `dmai_agent.graph.rules_rag.subgraph:ainvoke:546`: `max_score=0.6`, `merged_count=1`, `evidence_count=1`, `deterministic_spell_formatted=true`, `llm_invoked=false`

2. **Query 2**: `"En el catálogo de Luz Sagrada, ¿qué característica distingue a Imposición de Manos respecto a una curación convencional?"`
   - `dmai_agent.rag.retriever:search:133`: `evaluated_scores=[0.6, 0.5, 0.333333, 0.333333, 0.321429] | returned=5`
   - `dmai_agent.tools.csv_mongo_tool:_tool_executor:467`: `"MongoCsvTool ejecutó query_csv_collection -> 10 filas recuperadas"` (args truncated in log, contains `"Luz Sagrada"`, `"sort_by": "Nombr...`)
   - `dmai_agent.graph.rules_rag.subgraph:ainvoke:546`: `max_score=1.0`, `merged_count=10`, `evidence_count=10`, `deterministic_spell_formatted=true`, `llm_invoked=false`

## Symptom

When a user asks an analytical, comparative, or general-mechanics question that mentions `"hechizo"` or a spell school/name (e.g., cooldown mechanics of defensive spells, or what distinguishes *Imposición de Manos* from conventional healing), the pipeline discards the Qdrant manual chunks and bypasses the LLM entirely (`llm_invoked=false`), returning a deterministic single-spell card or spell-list table (`deterministic_spell_formatted=true`) instead of answering the question using the manual.

## Reproduction

1. Run the agent against a populated Qdrant manual index and MongoDB `spells` CSV collection.
2. Send `POST /agent/query` with:
   `"¿Qué ocurre con el tiempo de reutilización (CD) de un hechizo defensivo si se emplea en defensa y la tirada defensiva falla?"`
3. Observe `rules_rag` log emits `merged_count=1`, `max_score=0.6`, `deterministic_spell_formatted=true`, `llm_invoked=false`, and the response is a formatted spell card instead of the CD/defensive-roll rule.
4. Send `POST /agent/query` with:
   `"En el catálogo de Luz Sagrada, ¿qué característica distingue a Imposición de Manos respecto a una curación convencional?"`
5. Observe `MongoCsvTool` returns 10 rows from `Luz Sagrada`, `rules_rag` log emits `merged_count=10`, `max_score=1.0`, `deterministic_spell_formatted=true`, `llm_invoked=false`, and the response is a 10-row spell list table instead of answering what distinguishes *Imposición de Manos*.

[NEEDS CLARIFICATION: Confirm the exact `tool_args` emitted by the LLM for Query 2 (truncated in the pasted log) and which single spell row matched in Query 1.]

## Suspected Code Paths

- `agent/src/dmai_agent/tools/csv_mongo_tool.py:536-637` (`_deterministic_spell_fallback`) — When native tool calling and JSON fallback return no evidence for Query 1, the presence of the word `"hechizo"` sets `has_spell_word=True` and enables the token-level `Nombre` fallback (lines 625–635). Because `question_noise` and `_SEARCH_STOPWORDS` do not filter generic rule words (e.g. `ocurre`, `tiempo`, `reutilizacion`, `defensivo`, `emplea`, `defensa`, `tirada`, `defensiva`, `falla`), a single incidental token matches a spell name and returns it with `score=0.6`.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:210-224` (`_node_retrieve_merge`) —
  - For Query 1: `is_single_spell_csv` (lines 210–217) is `True` whenever `len(csv_items) == 1`, `tipo == "hechizo"`, and `not is_spell_list_query(csv_query)`. It **replaces** all Qdrant manual results with only that single CSV row (`merged_cap = 1`), regardless of `score` or whether the query is asking for a spell statblock vs. a rule mechanic.
  - For Query 2: the `else` branch (lines 218–223) sets `merged_cap = max(self.total_k, len(csv_items))` and computes `(list(csv_items) + qdrant_tail)[:merged_cap]`. When `len(csv_items) == 10 >= self.total_k` (default `6`), **all Qdrant manual chunks are silently truncated out**.
- `agent/src/dmai_agent/graph/spell_formatter.py:155-171` (`try_format_spell_response`) — Computes `all_are_csv_spells = len(spell_docs) == len(docs)`. Because `_node_retrieve_merge` discarded/truncated all Qdrant chunks in both cases, `all_are_csv_spells` becomes `True` even when `is_spell_list_query(query)` and `has_spell_intent(query)` are both `False`. It then short-circuits generation with `format_single_spell` (Query 1) or `format_spell_list` (Query 2).
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:34-43` (`CSV_TOOL_PLANNER_SYSTEM_PROMPT`) — Rule 1 instructs the planner to call `query_csv_collection` if a question mentions a spell or compares CSV items, without clearly distinguishing analytical/comparative questions about a specific named spell (which need `search_text: "Imposición de Manos"` or manual prose) from listing/browsing requests (which filter by `Escuela` and return 10 rows).

## Root Cause Hypothesis

Confidence: **high**.

The failure is caused by a three-stage compounding flaw across `csv_mongo_tool.py`, `rules_rag/subgraph.py`, and `spell_formatter.py`:

1. **Over-eager CSV retrieval**: In Query 1, `_deterministic_spell_fallback` treats any query containing `"hechizo"` as a spell-name lookup and performs unguarded token substring matching against `Nombre`, returning a false-positive row (`score=0.6`) on a general rules question about defensive cooldowns. In Query 2, the native tool caller queried 10 rows filtered by `"Luz Sagrada"` instead of isolating `"Imposición de Manos"` (or declining the catalog dump for a conceptual comparison).
2. **Destructive evidence merging**: In `RulesRAGSubgraph._node_retrieve_merge`, both branches allow CSV rows to completely evict Qdrant manual chunks—the single-row branch unconditionally sets `merged_cap = 1`, and the multi-row branch sets `merged_cap = max(self.total_k, len(csv_items))`, leaving zero slots for `qdrant_tail` whenever `len(csv_items) >= total_k`.
3. **Unconditional deterministic bypass**: Because `bundle.items` ends up containing 100% CSV spell rows, `try_format_spell_response` evaluates `all_are_csv_spells=True` and bypasses the LLM without checking whether the user actually asked for a spell card/list vs. a rule explanation or comparison (`¿qué ocurre...?`, `¿qué característica distingue...?`).

## Proposed Remediation

**Preferred**: Address all three stages with minimal, targeted guards:

1. **Preserve Qdrant evidence in `RulesRAGSubgraph._node_retrieve_merge` (`subgraph.py`)**:
   - Do not replace Qdrant chunks when `csv_items` is a low-confidence token fallback (e.g., require exact/high-score match such as `score >= 0.85` for the single-spell replacement, and only when the query does not express an analytical/rule-question pattern).
   - In the multi-row merge branch, reserve slots for top Qdrant chunks (e.g., always retain `qdrant_tail` up to `self.total_k` or merge as `csv_items[:limit] + qdrant_tail` with `merged_cap = len(csv_items) + len(qdrant_tail)` capped reasonably) so Qdrant evidence is never silently dropped just because MongoDB returned 10 rows.
2. **Tighten `try_format_spell_response` (`spell_formatter.py`)**:
   - Only trigger `format_single_spell` or `format_spell_list` when the query genuinely asks for a spell sheet/lookup or spell list/ranking—not merely because `all_are_csv_spells` happened to be `True` after merging.
   - Add a conservative analytical/mechanics guard (e.g., questions asking `qué ocurre`, `qué pasa`, `qué característica distingue`, `diferencia`, `por qué`, `regla`, `si se emplea`, `cuando`, etc.) that returns `None` so the RAG LLM synthesizes an answer from both CSV facts and Qdrant manual chunks.
3. **Tighten `_deterministic_spell_fallback` and planner prompt (`csv_mongo_tool.py`)**:
   - Avoid token-level substring matching on `Nombre` from arbitrary rule words when the query contains rule/mechanic phrasing (or expand `question_noise` and require `has_spell_intent` to mean a lookup rather than a generic mention like `"un hechizo defensivo"`).
   - Clarify `CSV_TOOL_PLANNER_SYSTEM_PROMPT` so comparative/descriptive questions mentioning a specific spell name use `search_text` with that exact name rather than dumping 10 rows of its entire school.

**Alternatives**:
- *Only change `spell_formatter.py` to stop bypassing the LLM*: Reduces wrong formatting, but Query 1 would still have its Qdrant chunks wiped out (`merged_count=1`) and Query 2 would still lack Qdrant manual context (`merged_count=10`), causing `no_data_cutoff` or incomplete answers.
- *Disable `_deterministic_spell_fallback` entirely*: Eliminates Query 1's false positive, but risks regressions on direct spell lookups when the local LLM fails to invoke tools natively or via JSON fallback.

**Files likely to change**:
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py`
- `agent/src/dmai_agent/graph/spell_formatter.py`
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/tests/unit/test_rules_rag_subgraph.py`
- `agent/tests/unit/test_spell_formatter.py`
- `agent/tests/unit/test_csv_mongo_tool.py`

**Tests to add or update**:
- Unit test in `test_spell_formatter.py`: `try_format_spell_response` returns `None` for Query 1 (single CSV spell + rule question about CD/defensive roll) and Query 2 (10 CSV spells + question asking what distinguishes *Imposición de Manos* from conventional healing), even when `docs` contains only CSV spell rows.
- Unit test in `test_rules_rag_subgraph.py`: `_node_retrieve_merge` preserves Qdrant manual chunks when `csv_tool` returns 1 low-score fallback item (`score=0.6`) or 10 multi-row catalog items (`len(csv_items) >= total_k`).
- Unit test in `test_csv_mongo_tool.py`: `_deterministic_spell_fallback` does not match arbitrary rule words (e.g. `"defensivo"`, `"defensa"`, `"falla"`, `"tiempo"`) as a spell name when querying general defensive-spell CD mechanics.
- Verify existing deterministic spell-sheet and spell-list tests still pass.

## Risks & Considerations

- **LLM latency / timeout**: Routing these two analytical queries through `generate_draft` + `verify_fidelity` increases latency compared to the deterministic formatter (`llm_invoked=true`), though that is the intended behavior when the user asks a reasoning/rules question.
- **Over-restricting spell lookup**: If the analytical guard in `try_format_spell_response` is too broad, legitimate spell-card queries (e.g. `"¿Qué hace Bola de fuego?"`) could stop using the deterministic template. Keep the guard focused on clear rule/comparison/conditional phrasing and preserve direct `"¿Qué hace X?"` / `"lista de hechizos de X"` flows.
- **Prompt context size**: Retaining Qdrant chunks alongside 10 CSV spell rows increases prompt tokens passed to the LLM; keep a sensible combined cap or trim CSV rows when Qdrant context is present for non-listing queries.
- **Existing tests**: Check `test_rules_rag_subgraph.py` and `test_spell_formatter.py` for any assertions expecting `merged_cap = 1` or `all_are_csv_spells` to override non-list queries (e.g. from the previous `rules-rag-spell-overwrite` bug fix).

## Open Questions

- [NEEDS CLARIFICATION: In Query 1, which exact spell row from MongoDB matched a token with `score=0.6`?]
- [NEEDS CLARIFICATION: In Query 2, what were the exact `tool_args` passed by the LLM to `query_csv_collection` before log truncation?]
