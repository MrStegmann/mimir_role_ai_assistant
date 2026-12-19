# Bug Fix: Analytical and rules queries erroneously routed to deterministic spell formatter

- **Slug**: spell-routing-false-positive
- **Fixed**: 2026-12-20T00:18:00+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Added an accent-normalized analytical/rules query guard (`is_analytical_or_rules_query`) across `spell_formatter.py`, `rules_rag/subgraph.py`, and `csv_mongo_tool.py`, prevented low-score single-row and multi-row CSV results from silently evicting Qdrant manual chunks during merging, and clarified the CSV tool planner prompt so analytical/comparative queries mentioning a specific spell search by name instead of dumping an entire school.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/spell_formatter.py` | modified | Added `_strip_accents`, `_ANALYTICAL_QUERY_RE`, and `is_analytical_or_rules_query()`; guarded `try_format_spell_response()` to return `None` for analytical/comparative/conditional rules queries even when all docs are CSV spells. |
| `agent/src/dmai_agent/graph/rules_rag/subgraph.py` | modified | In `_node_retrieve_merge`, restricted single-spell CSV replacement to `score >= 0.85` and non-analytical queries; preserved top `total_k` Qdrant manual chunks alongside multi-row CSV results for analytical and non-listing queries. |
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Guarded `_deterministic_spell_fallback` token-level `Nombre` matching with `not is_analytical_or_rules_query(query)`, expanded `_SEARCH_STOPWORDS` with rule/mechanic terms, and clarified rule 4 of `CSV_TOOL_PLANNER_SYSTEM_PROMPT` to search specific spell names instead of dumping a school. |
| `agent/tests/unit/test_spell_formatter.py` | added test | Verified `try_format_spell_response` returns `None` for both failing queries even when all `docs` are CSV spell rows. |
| `agent/tests/unit/test_rules_rag_subgraph.py` | added test | Verified `_node_retrieve_merge` preserves Qdrant manual chunks and invokes the LLM for both a low-score (`0.6`) single CSV spell and a 10-row CSV catalog result on analytical/rules queries. |
| `agent/tests/unit/test_csv_mongo_tool.py` | updated test | Added Query 1 to the parametrized `test_deterministic_spell_fallback_ignores_rules_queries_with_spell_substrings` test with a matching `"Defensa Arcana"` row in the fixture. |

## Diff Highlights (optional)

```python
# agent/src/dmai_agent/graph/spell_formatter.py
def is_analytical_or_rules_query(query: str) -> bool:
    if not query:
        return False
    return bool(_ANALYTICAL_QUERY_RE.search(_strip_accents(query)))

def try_format_spell_response(query: str, docs: Sequence[SearchResult]) -> str | None:
    if not docs or is_analytical_or_rules_query(query):
        return None
    ...
```

```python
# agent/src/dmai_agent/graph/rules_rag/subgraph.py
is_single_spell_csv = (
    len(csv_items) == 1
    and getattr(csv_items[0].payload, "tipo", None) == "hechizo"
    and float(csv_items[0].score) >= 0.85
    and not list_query
    and not analytical_query
)
if is_single_spell_csv:
    merged_items = list(csv_items)
    merged_cap = 1
else:
    existing_ids = {item.chunk_id for item in csv_items}
    qdrant_tail = [item for item in bundle.items if item.chunk_id not in existing_ids]
    if list_query and not analytical_query and len(csv_items) >= self.total_k:
        merged_cap = len(csv_items)
        merged_items = list(csv_items)[:merged_cap]
    else:
        kept_qdrant = qdrant_tail[: self.total_k]
        merged_items = list(csv_items) + kept_qdrant
        merged_cap = max(self.total_k, len(merged_items))
```

## Tests Added or Updated

- `agent/tests/unit/test_spell_formatter.py::test_try_format_spell_response_returns_none_for_analytical_and_rules_queries_even_when_all_csv` — Pins down that Query 1 (single CSV spell) and Query 2 (10 CSV spells) bypass deterministic formatting.
- `agent/tests/unit/test_rules_rag_subgraph.py::test_low_score_single_csv_spell_preserves_qdrant_chunks_and_uses_llm` — Pins down that a `score=0.6` single CSV spell does not overwrite Qdrant evidence and invokes the LLM.
- `agent/tests/unit/test_rules_rag_subgraph.py::test_multi_row_csv_preserves_qdrant_chunks_for_analytical_query` — Pins down that 10 CSV spell rows do not truncate out Qdrant manual chunks on comparative/analytical queries and invoke the LLM.
- `agent/tests/unit/test_csv_mongo_tool.py::test_deterministic_spell_fallback_ignores_rules_queries_with_spell_substrings` — Adds Query 1 against a fixture containing `"Defensa Arcana"` to ensure the token fallback does not return a false positive.

## Local Verification

- Commands run: `.venv\Scripts\python.exe -m pytest tests/unit/test_spell_formatter.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_csv_mongo_tool.py -q` → `44 passed, 17 warnings in 1.24s` (exit code 0).
- Manual checks: None (live Qdrant/MongoDB/Ollama end-to-end replay left for `/speckit-bug-test`).

## Deviations from Assessment

- Avoided matching the bare word `regla`/`reglas` in `_ANALYTICAL_QUERY_RE` because an existing regression test (`test_single_csv_spell_not_contaminated_by_qdrant_chunks`) uses `"Explícame el hechizo Bola de fuego con todos sus datos y reglas"` as a legitimate deterministic single-spell sheet lookup.
- Left the two non-blocking `[NEEDS CLARIFICATION]` log-truncation items (exact spell row matched in Query 1 and exact truncated `tool_args` in Query 2) unresolved as they do not affect the root-cause fix.

## Follow-ups

- Re-run the 20-question evaluation suite against live Qdrant + MongoDB + Ollama via `/speckit-bug-test slug=spell-routing-false-positive` to confirm Query 1 and Query 2 now invoke the LLM and answer from the manual.
