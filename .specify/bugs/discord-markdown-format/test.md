# Bug Verification: Limpieza de formato Markdown/LaTeX en respuestas de Discord

- **Slug**: `discord-markdown-format`
- **Tested**: `2026-12-21`
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

The deterministic fix holds on every exact LaTeX, GFM table, and nested-list sample from the assessment, and all new/updated tests pass (`36 passed` in `discord`, `30 passed` in `agent/tests/unit/test_rules_rag_contracts.py`). However, the verdict is **partial** rather than **verified** because live end-to-end reproduction in a running Discord thread/DM with the live LLM was not executed in this environment, and unrelated pre-existing failures appear in the broader `discord` and `agent` unit suites.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix, deterministic) | Temporary Python script calling `dmai_discord.formatter.format_for_discord` on all 5 verbatim LaTeX strings, single-row and multi-row GFM tables, 5-level nested list, and currency prose | pass | All assertions passed (`0 PV`, `0 Espíritu`, `30 × 20 c = 600 c, y como 100 c = 1 p, entonces 600 c = 6 p.`, `20 c`, `6 p`; tables without `|`; list clamped to max 4 spaces / 3 levels; currency `$10`/`$20`/`$50` preserved). |
| Reproduction (live Discord + LLM) | Send live rule/spell/list queries in a Discord DM or private thread | skipped | Requires a running Discord bot and live LLM service; not exercised here. |
| New / updated tests (`discord`) | `discord\.venv\Scripts\python.exe -m pytest discord\tests\unit\test_formatter.py discord\tests\unit\test_splitter.py discord\tests\integration\test_bot_handlers.py -v` | pass | `36 passed in 0.39s`. Covers unit tests for `formatter.py`, `splitter.py` compatibility, and `_dispatch_authorized_query` integration. |
| New / updated tests (`agent`) | `agent\.venv\Scripts\python.exe -m pytest agent\tests\unit\test_rules_rag_contracts.py -v` | pass | `30 passed, 17 warnings in 0.33s`. Confirms anti-LaTeX, anti-table, and 2–3 level list constraints in both prompts. |
| Regression suite (`discord`) | `discord\.venv\Scripts\python.exe -m pytest discord\tests -q` | fail | `1 failed, 97 passed in 0.78s`. Failure is unrelated (`test_config.py::test_static_anti_hardcoding_audit_across_discord_src_and_compose` checks `docker-compose.yml`). |
| Regression suite (`agent`) | `agent\.venv\Scripts\python.exe -m pytest agent\tests\unit -q` | fail | `5 failed, 284 passed, 18 warnings in 7.32s`. Failures are unrelated/pre-existing (`test_csv_mongo_tool.py`, `test_v4_features.py`, and 3 prompt assertions checking pre-Mimir strings `"dm-ai"`, `"NUNCA rellenes vacíos"`, `"CONTRADICCIONES"` already absent in `HEAD`). |
| Lint / type-check | `discord\.venv\Scripts\python.exe -m ruff --version`; `agent\.venv\Scripts\python.exe -m ruff --version` | not-run | `ruff` is not installed in either virtual environment. |

## Output Excerpts

Deterministic post-fix reproduction:
```text
OK LATEX: '$0\\text{ PV}$' -> '0 PV'
OK LATEX: '$0$ Espíritu' -> '0 Espíritu'
OK LATEX: '$ 30 \\times 20\\text{ c} = 600\\text{ c} $, y como $100\\text{ c} = 1\\text{ p}$, entonces $600\\text{ c} = 6\\text{ p}$.' -> '30 × 20 c = 600 c, y como 100 c = 1 p, entonces 600 c = 6 p.'
OK LATEX: '$20\\text{ c}$' -> '20 c'
OK LATEX: '$6\\text{ p}$' -> '6 p'
OK SINGLE TABLE:
- **Ranuras:** 1
- **Coste (PV/Espíritu):** 0 PV / 0 Espíritu
- **Alcance:** Toque
- **Duración:** 1 hora
OK MULTI TABLE:
- **Escudo de Tierra**
  - **Tipo:** Defensa · **Categoría:** Tierra · **Coste:** 2 Espíritu · **Utilidad:** +2 armadura
- **Muro de Piedra**
  - **Tipo:** Defensa · **Categoría:** Tierra · **Coste:** 4 Espíritu · **Utilidad:** Bloquea paso
OK NESTED (max_indent=4 / 3 levels):
- L1
  - L2
    - L3
    - L4
    - L5
OK CURRENCY: Cuesta $10 o $20, pero no $50.
```

Targeted test suites:
```text
discord: 36 passed in 0.39s
agent:   30 passed, 17 warnings in 0.33s
```

Broader regression suites (unrelated failures):
```text
FAILED discord\tests\unit\test_config.py::test_static_anti_hardcoding_audit_across_discord_src_and_compose
1 failed, 97 passed in 0.78s

FAILED agent\tests\unit\test_csv_mongo_tool.py::test_ingest_csv_directory_imports_real_manual_csvs
FAILED agent\tests\unit\test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources
FAILED agent\tests\unit\test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context
FAILED agent\tests\unit\test_rules_rag_subgraph.py::test_generation_and_fidelity_never_see_history
FAILED agent\tests\unit\test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
5 failed, 284 passed, 18 warnings in 7.32s
```

## Residual Risks

- **Live Discord + LLM behavior not exercised**: Prompt compliance by the actual configured LLM and visual rendering inside a real Discord client (DM and private thread) still need a quick manual smoke test.
- **Unrelated pre-existing suite failures**: `docker-compose.yml` anti-hardcoding test in `discord`, CSV/spell tests in `agent`, and three `agent` tests expecting older prompt phrasing (`"dm-ai"`, `"NUNCA rellenes vacíos"`, `"CONTRADICCIONES"`) should be tracked separately.
- **No static linter configured in venvs**: `ruff` is not installed in `discord\.venv` or `agent\.venv`, so style/lint verification was not run.
- **Backoffice channel**: `agent/src/dmai_agent/graph/spell_formatter.py` intentionally still emits GFM tables (converted only in `dmai_discord`).

## Recommendation

Hold — the fix is verified in automated tests and deterministic reproduction with no regressions caused by the change, but run one live smoke test in Discord (cost/conversion query, spell query, and nested-list query) before closing the bug. Track the unrelated pre-existing failures in `discord\tests\unit\test_config.py` and `agent\tests\unit` separately.
