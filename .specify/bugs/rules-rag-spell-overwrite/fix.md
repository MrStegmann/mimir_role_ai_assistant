# Bug Fix: Rules RAG hijacked by deterministic spell formatter and spurious CSV fallback

- **Slug**: rules-rag-spell-overwrite
- **Fixed**: 2026-12-19T21:27:45+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Gated `MongoCsvTool._deterministic_spell_fallback`'s token-level `Nombre` lookup on explicit spell intent, guarded `try_format_spell_response` so mixed Qdrant rules + CSV spell results are never overwritten by the deterministic spell table without explicit spell intent, added `deterministic_spell_formatted` to the `rules_rag` structured log for observability, and repaired RFC-4180 quoting in `docs/manual/elemental_spells.csv` (33 rows) and `docs/manual/hechizos_de_chi.csv` (2 rows).

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Expanded spell keyword regex (`truco`/`sortilegio`) and gated token-level `Nombre` fallback on `has_spell_word`. |
| `agent/src/dmai_agent/graph/spell_formatter.py` | modified | Added `has_spell_intent()` and returned `None` from `try_format_spell_response()` when docs mix CSV spells with non-CSV chunks and the query lacks spell intent. |
| `agent/src/dmai_agent/graph/rules_rag/subgraph.py` | modified | Logged `deterministic_spell_formatted` boolean in the structured `rules_rag` log event. |
| `docs/manual/elemental_spells.csv` | modified | RFC-4180 quoted `Descripción` fields containing commas across 33 malformed rows (all 50 rows now have 13 columns). |
| `docs/manual/hechizos_de_chi.csv` | modified | RFC-4180 quoted `Nombre` fields containing commas on rows 34 and 35 (`Tormenta, Tierra y Fuego`, `Invocar a Xuen, el Tigre Blanco`). |
| `agent/tests/unit/test_spell_formatter.py` | added test | Unit tests for `has_spell_intent`, `try_format_spell_response` mixed vs. pure/intent cases, and repaired CSV column counts. |
| `agent/tests/unit/test_csv_mongo_tool.py` | added test | Parametrized tests verifying `_deterministic_spell_fallback` returns `[]` for all 5 reported rules queries while preserving spell-intent lookups. |
| `agent/tests/integration/test_rules_rag_subgraph_integration.py` | added test | End-to-end subgraph test confirming a rules query containing `escudo` with a populated `csv_tool` invokes the LLM and does not return the spell catalog table. |

## Diff Highlights (optional)

```python
# agent/src/dmai_agent/tools/csv_mongo_tool.py
has_spell_word = bool(
    re.search(
        r"\b(hechizo|hechizos|spell|spells|conjuro|conjuros|truco|trucos|sortilegio|sortilegios)\b",
        norm_q,
    )
)
...
# Token-level fallback on 'Nombre' only when the query expresses explicit spell intent
if not has_spell_word:
    return []
```

```python
# agent/src/dmai_agent/graph/spell_formatter.py
all_are_csv_spells = len(spell_docs) == len(docs)
list_hint = is_spell_list_query(query)
spell_intent = has_spell_intent(query)
if not all_are_csv_spells and not spell_intent:
    return None
```

## Tests Added or Updated

- `agent/tests/unit/test_spell_formatter.py::test_has_spell_intent_detects_explicit_keywords` — verifies spell keyword detection vs. non-spell rules queries.
- `agent/tests/unit/test_spell_formatter.py::test_try_format_spell_response_returns_none_for_mixed_rules_and_csv_without_intent` — prevents deterministic spell table overwrite on mixed evidence without spell intent.
- `agent/tests/unit/test_spell_formatter.py::test_try_format_spell_response_formats_when_all_docs_are_csv_spells` — preserves single-card and multi-spell formatting for pure CSV spell results.
- `agent/tests/unit/test_spell_formatter.py::test_try_format_spell_response_formats_mixed_when_query_has_spell_intent` — preserves spell formatting when the user explicitly asks for spells.
- `agent/tests/unit/test_spell_formatter.py::test_repaired_spell_csvs_have_consistent_column_counts` — verifies every row in `elemental_spells.csv` and `hechizos_de_chi.csv` matches its header column count.
- `agent/tests/unit/test_csv_mongo_tool.py::test_deterministic_spell_fallback_ignores_rules_queries_with_spell_substrings` — ensures the 5 reported rules/status/equipment queries return `[]` from `_deterministic_spell_fallback`.
- `agent/tests/unit/test_csv_mongo_tool.py::test_deterministic_spell_fallback_still_allows_spell_intent_token_lookup` — preserves recall for spell-intent token lookups.
- `agent/tests/integration/test_rules_rag_subgraph_integration.py::test_rules_query_with_spell_substring_not_hijacked_by_csv_tool` — confirms `RulesRAGSubgraph` answers a rules query mentioning `escudo` using the LLM rather than the deterministic spell table.

## Local Verification

- Commands run: `.\.venv\Scripts\pytest.exe tests/unit/test_spell_formatter.py tests/unit/test_csv_mongo_tool.py tests/unit/test_rules_rag_subgraph.py tests/integration/test_rules_rag_subgraph_integration.py -v` (from `d:\Github\DMAI\agent`) → **48 passed, 0 failed** (1.38s).
- CSV audit check: `elemental_spells.csv` (`rows=50, hdr=13, bad_len=[], bad_desc=[]`) and `hechizos_de_chi.csv` (`rows=40, hdr=13, bad_len=[], bad_desc=[]`).
- Note: The integration test initially used `"¿Qué ocurre al bloquear con escudo si fallo Defensa Robusta?"`, which triggered `out_of_domain_cutoff` because it lacked a domain keyword; adding `"En combate, ..."` allowed it to reach retrieval and LLM generation.

## Deviations from Assessment

- `docs/manual/magic_runes.csv` and `docs/manual/cat_logo_completo_de_runas_m_gicas_12_escuelas.csv` (125 malformed rows each) were **not** modified in this pass because the assessment flagged them as `[NEEDS CLARIFICATION]`.
- `agent/src/dmai_agent/graph/workflow.py` did not require an edit because it delegates directly to `try_format_spell_response`, which now enforces the mixed-evidence guard for all callers.
- In `docs/manual/hechizos_de_chi.csv`, rows 34 and 35 had unquoted commas inside `Nombre` (not `Descripción`), which were quoted properly while keeping `Descripción` intact.

## Follow-ups

- Re-run the CSV ingestion script so the repaired `elemental_spells.csv` and `hechizos_de_chi.csv` rows replace the previously shifted rows in MongoDB.
- Decide whether to repair `docs/manual/magic_runes.csv` and `docs/manual/cat_logo_completo_de_runas_m_gicas_12_escuelas.csv` (125 malformed rows each) in a separate fix pass.
- Investigate `out_of_domain_cutoff` (`domain_reason: "out_of_domain_general"`) separately with the exact input message if queries like `"¿Qué ocurre al bloquear con escudo si fallo Defensa Robusta?"` should be accepted by the domain filter.
