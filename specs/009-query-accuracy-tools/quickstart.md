# Quickstart Validation Guide: Query Accuracy Tools (`009-query-accuracy-tools`)

**Date**: 2026-12-23 | **Spec**: [spec.md](spec.md) | **Contracts**: [contracts/tools-contracts.md](contracts/tools-contracts.md)

## Prerequisites

- Python environment managed with `uv` inside `agent/`.
- For end-to-end calibration only: running Ollama (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`), MongoDB (`MONGO_URI`, `MONGODB_DB`), and Qdrant (`QDRANT_URI`) configured in `.env`.
- **No reingestion or migration required** (works directly on the existing Qdrant collection and MongoDB CSV catalogs).

## 1. Run Targeted Unit & Regression Tests (Offline)

From `agent/`:

```powershell
uv run pytest tests/unit/test_rules_search_tool.py tests/unit/test_catalog_info_tool.py tests/unit/test_math_tool.py tests/unit/test_csv_mongo_tool.py -v
```

### Expected Outcomes
1. **`search_rules_manual`**:
   - Valid `tipo`/`categoria`/`doc_id` pass strict `SearchFilter` to `HybridRetriever.search`.
   - Invalid `tipo`/`categoria`/`doc_id` return `error="invalid_filter"` without calling Qdrant.
   - `filter_source="inferred"` with 0 results retries **once** unfiltered and sets `broadened_fallback=True`.
   - `filter_source="explicit"` with 0 results does **not** retry and returns empty results.
2. **`list_manual_sources`**:
   - Returns narrative (`md`/`txt`) and tabular (`csv`) sources grouped separately.
   - Contains only `doc_id`, `file_type`, `status`, `chunk_count`, and `version` (`"vX.Y"` or `"no especificada"`).
   - Never leaks `filename`, local paths, or `error_message`; runs with `llm_invoked=False`.
3. **`math_eval`**:
   - Evaluates arithmetic, comparisons, allowed functions (`floor`, `ceil`, `round`, `min`, `max`, `abs`), and dice expected values (`3d6` → `10.5`).
   - Always populates plain-text `steps` with zero LaTeX delimiters (`$`, `\[`, `\]`, `\(`).
   - Safely rejects `len > 200`, `abs(exp) > 100`, attribute access, unknown functions, code execution attempts, and division by zero.
4. **`count_catalog_stats`**:
   - Exact `total_count` and `breakdown` match stored records across the full collection (including with filters and 0-match cases).
   - `include_distinct=True` returns exact sorted deduplicated values.
   - Unknown or `_`/`$`-prefixed columns return `error="invalid_column"`.

## 2. Run Existing `rules_rag` & Workflow Test Suite

From `agent/`:

```powershell
uv run pytest tests/unit/test_rules_rag_retrieval.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_langgraph_flow.py -v
```

### Expected Outcome
- All existing tests pass without modification (backward compatibility of optional tool parameters preserved).

## 3. End-to-End Verification (Live Stack — Calibration Run 6)

After deployment with the live stack:
1. Ask a source-inventory question (*"¿Qué manuales y fuentes tienes disponibles?"*) → verify grouped deterministic response in `< 1 s` with no paths or filenames.
2. Ask a rule vs. example collision question (equivalent to `TC-D01`) and a combat-interruption question (equivalent to `TC-B02`) → verify normative rules are cited without contamination.
3. Ask a formula/dice-average question (equivalent to `TC-C01` / `TC-C02` / `TC-D03`) → verify exact result with concise plain-text steps and no LaTeX.
4. Ask a global catalog count question (equivalent to `TC-F01`) → verify exact total and grouped breakdown, with deterministic `count_catalog_stats` tool execution completing in `< 1.5 s` (end-to-end latency includes LLM planner/synthesis unless short-circuited).
5. Run the 19-case calibration suite and compare against Corrida 5 baseline (`23/38` strict, `31/38` benevolent, `937.6 s`) to verify **SC-001** (`>= 30/38` strict, `>= 35/38` benevolent) and **SC-005** (`<= 840 s`).
