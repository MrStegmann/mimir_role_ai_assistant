# Bug Verification: Rules RAG hijacked by deterministic spell formatter and spurious CSV fallback

- **Slug**: rules-rag-spell-overwrite
- **Tested**: 2026-12-19T21:30:00+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: failed

## Summary

The original symptom is fixed in the targeted tests and the repaired CSVs (`elemental_spells.csv` and `hechizos_de_chi.csv`) now have zero malformed rows, **but the full unit regression suite fails** with 1 regression directly caused by the new mixed-evidence guard in `try_format_spell_response`: `tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks` asserts that `"Explícame Bola de fuego"` with `[csv_spell, qdrant_spell_like_chunk]` returns formatted Markdown rather than `None`.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix, unit/integration) | Targeted pytest suite covering all 5 reported rules queries and mixed evidence | pass | All 48 targeted tests pass; rules queries with `golpe`/`escudo`/`armadura`/etc. no longer trigger deterministic spell fallback or overwrite. Live MongoDB/Qdrant/LLM reproduction was not executed (requires live services and re-ingestion). |
| Reproduction (post-fix, CSV integrity) | `.\.venv\Scripts\python.exe -c "import csv, pathlib; ..."` on `docs/manual/*.csv` | pass | `elemental_spells.csv`: 50 rows, 13 hdr, `bad=0`. `hechizos_de_chi.csv`: 40 rows, 13 hdr, `bad=0`. Note: `magic_runes.csv` and `cat_logo_completo_de_runas_m_gicas_12_escuelas.csv` remain `bad=125` each (deferred per assessment). |
| New / updated tests | `.\.venv\Scripts\pytest.exe tests/unit/test_spell_formatter.py tests/unit/test_csv_mongo_tool.py tests/unit/test_rules_rag_subgraph.py tests/integration/test_rules_rag_subgraph_integration.py -v` | pass | 48 passed, 18 warnings in 1.28s. |
| Regression suite | `.\.venv\Scripts\pytest.exe tests/unit -q` | fail | 1 failed, 264 passed, 18 warnings in 6.69s. Failure: `tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks`. |
| Syntax check | `.\.venv\Scripts\python.exe -m py_compile src/dmai_agent/graph/rules_rag/subgraph.py src/dmai_agent/graph/spell_formatter.py src/dmai_agent/tools/csv_mongo_tool.py` | pass | Exit code 0. |
| Lint / type-check | Check for `ruff.exe` / `mypy.exe` in `agent/.venv/Scripts` | not-run | Neither `ruff` nor `mypy` is installed or configured in `agent/pyproject.toml`. |

## Output Excerpts

Targeted tests:
```text
======================= 48 passed, 18 warnings in 1.28s =======================
```

CSV integrity check (excerpt):
```text
cat_logo_completo_de_runas_m_gicas_12_escuelas.csv: rows=131, hdr=17, bad=125
elemental_spells.csv: rows=50, hdr=13, bad=0
hechizos_de_chi.csv: rows=40, hdr=13, bad=0
magic_runes.csv: rows=131, hdr=17, bad=125
```

Full unit regression suite (`tests/unit`):
```text
FAILED tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
1 failed, 264 passed, 18 warnings in 6.69s
```

Failing assertion in `agent/tests/unit/test_v4_features.py:121`:
```python
csv_spell = _make_spell_doc("mongodb_csv_arcane_spells:0", "Bola de fuego")
md = try_format_spell_response("Explícame Bola de fuego", [csv_spell, qdrant_spell_like_chunk])
> assert md is not None
E assert None is not None
```

## Residual Risks

- **Regression in existing contract (`test_v4_features.py`)**: A pre-existing unit test explicitly expects `try_format_spell_response("Explícame Bola de fuego", [csv_spell, qdrant_spell_like_chunk])` to return the formatted spell card even without an explicit spell keyword (`hechizo`/`spell`/`conjuro`). Either the test needs updating to match the new contract, or `try_format_spell_response` should be refined (e.g., detect exact spell-name match vs. generic rules query).
- **Unrepaired rune CSVs**: `docs/manual/magic_runes.csv` and `docs/manual/cat_logo_completo_de_runas_m_gicas_12_escuelas.csv` still have 125 malformed rows each (deferred as `[NEEDS CLARIFICATION]` in `assessment.md`).
- **Stale ingested data**: Repairing `elemental_spells.csv` and `hechizos_de_chi.csv` on disk does not fix already-ingested rows in MongoDB/Qdrant until the CSV ingestion script is re-run.
- **Live end-to-end verification not run**: Checks were executed via pytest and local CSV validation without hitting a live MongoDB/Qdrant/LLM deployment.
- **Domain cutoff unchanged**: The `out_of_domain_cutoff` (`domain_reason: "out_of_domain_general"`) observation from the assessment remains unaddressed.

## Recommendation

Reopen / hold before closing — the regression suite is broken by the fix (`1 failed` in `tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks`). Decide whether the contract for `"Explícame Bola de fuego"` with mixed CSV + Qdrant docs should return a spell card (refine `try_format_spell_response` to allow exact spell-name matches) or return `None` (update `test_v4_features.py` and confirm recall on bare spell-name queries), and re-run `/speckit-bug-assess` or `/speckit-bug-fix` with the evidence captured here before re-verifying.
