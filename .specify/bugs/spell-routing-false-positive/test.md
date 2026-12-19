# Bug Verification: Analytical and rules queries erroneously routed to deterministic spell formatter

- **Slug**: spell-routing-false-positive
- **Tested**: 2026-12-20T00:20:00+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

All 44 targeted unit tests added/updated for the fix pass, confirming that the new analytical/rules guard, merge preservation logic, and deterministic fallback filters handle both reported queries as intended. However, the result is marked **partial** because (1) live end-to-end reproduction against `POST /agent/query` with Qdrant, MongoDB, and Ollama could not be exercised (services are not running locally), and (2) the full unit regression suite reported 1 pre-existing failure in `tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks` (unrelated to the diff introduced by this fix).

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | `POST /agent/query` for Query 1 and Query 2 against live Qdrant + MongoDB + Ollama | skipped | Local ports `8000`, `6333`, `27017`, `11434` are not listening (`TcpTestSucceeded: False`). |
| New / updated tests | `Set-Location "d:\Github\DMAI\agent"; .venv\Scripts\python.exe -m pytest tests/unit/test_spell_formatter.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_csv_mongo_tool.py -v` | pass | `44 passed, 17 warnings in 1.16s` (exit code 0). |
| Regression suite | `Set-Location "d:\Github\DMAI\agent"; .venv\Scripts\python.exe -m pytest tests/unit -q` | fail | `1 failed, 270 passed, 18 warnings in 6.53s` — pre-existing failure in `test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks` (confirmed via `git diff` that the failing guard existed before this fix). |
| Lint / type-check | Check `agent/.venv/Scripts` for `ruff`, `mypy`, `flake8`, `pyright` | not-run | None of these tools are installed in `agent/.venv/Scripts`. |

## Output Excerpts

Targeted unit tests:
```text
tests/unit/test_spell_formatter.py::test_try_format_spell_response_returns_none_for_analytical_and_rules_queries_even_when_all_csv PASSED [ 11%]
tests/unit/test_rules_rag_subgraph.py::test_low_score_single_csv_spell_preserves_qdrant_chunks_and_uses_llm PASSED [ 59%]
tests/unit/test_rules_rag_subgraph.py::test_multi_row_csv_preserves_qdrant_chunks_for_analytical_query PASSED [ 61%]
tests/unit/test_csv_mongo_tool.py::test_deterministic_spell_fallback_ignores_rules_queries_with_spell_substrings[query5] PASSED [ 95%]
======================= 44 passed, 17 warnings in 1.16s =======================
```

Full unit regression suite:
```text
FAILED tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
1 failed, 270 passed, 18 warnings in 6.53s
```

Failing assertion in `tests/unit/test_v4_features.py:121`:
```python
    csv_spell = _make_spell_doc("mongodb_csv_arcane_spells:0", "Bola de fuego")
    md = try_format_spell_response("Explícame Bola de fuego", [csv_spell, qdrant_spell_like_chunk])
>   assert md is not None
E   assert None is not None
```

Local service port check:
```text
port 8000 : False
port 6333 : False
port 27017 : False
port 11434 : False
```

## Residual Risks

- Live end-to-end behavior against populated Qdrant, MongoDB, and Ollama instances has not been exercised; the native LLM tool caller may still emit unexpected `tool_args` for Query 2 even though Qdrant chunks are now preserved and deterministic formatting is bypassed.
- The two `[NEEDS CLARIFICATION]` items from `assessment.md` (exact MongoDB row matched in Query 1 and exact truncated `tool_args` in Query 2) remain unconfirmed from live logs.
- Pre-existing failure `tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks` stems from `if not all_are_csv_spells and not spell_intent: return None` already present in `agent/src/dmai_agent/graph/spell_formatter.py` before this fix (not introduced by this change). It expects `"Explícame Bola de fuego"` with a mixed CSV+Qdrant list to return formatted Markdown even though `"hechizo"` is absent.
- No static lint/type-check verification ran because `ruff`/`mypy`/`flake8`/`pyright` are not installed in the virtual environment.

## Recommendation

Hold — unit-level validation of the fix passed, but live reproduction against `POST /agent/query` with Qdrant, MongoDB, and Ollama running is still needed before closing the bug. Once the stack is up, re-run the 20-question evaluation suite (specifically Query 1 and Query 2) and confirm `llm_invoked=true` and `deterministic_spell_formatted=false` with answers grounded in the manual. Separately, triage the pre-existing `test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks` test expectation against the `rules-rag-spell-overwrite` behavior.
