# Implementation Plan: Query Accuracy Tools

**Branch**: `009-query-accuracy-tools` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/009-query-accuracy-tools/spec.md`

## Summary

Add four deterministic, zero-downtime query accuracy tools inside `api-agent` (`dmai_agent`) to improve rules precision, source transparency, arithmetic exactness, and tabular count accuracy without requiring Qdrant reindexing or MongoDB migrations:

1. **`search_rules_manual`** (P1): Explicit filtered hybrid search over `HybridRetriever` validating `tipo`/`categoria`/`doc_id`, with single unfiltered fallback retry for automatically inferred filters only.
2. **`list_manual_sources`** (P1): Deterministic public catalog from MongoDB `DocumentRegistry` grouped by narrative (`md`/`txt`) vs. tabular (`csv`) sources, omitting internal paths/filenames/errors and answering with `llm_invoked=False` in `< 1 s`.
3. **`math_eval`** (P1): Safe AST-based arithmetic/comparison evaluator with closed function allowlist, anti-DoS bounds (`len <= 200`, `abs(exp) <= 100`), deterministic dice expected value (`3d6 -> 10.5`), and plain-text concise steps with zero LaTeX.
4. **`count_catalog_stats`** (P2): Exact total counts, allowlisted `group_by_column` aggregations, and distinct values on existing MongoDB CSV collections via `CsvCatalogStore` and `MongoCsvTool`.

## Technical Context

**Language/Version**: Python 3.11+ (managed with `uv`)

**Primary Dependencies**: FastAPI, LangGraph, Pydantic v2, `pydantic-settings`, `motor` / `pymongo`, `qdrant-client`, `httpx`, `loguru`, stdlib `ast` & `math`

**Storage**: Existing MongoDB collections (`documents`, `csv_catalog_metadata`, `spells`, `rasgos`, and per-CSV collections) via `MONGO_URI`/`MONGODB_DB`, and existing Qdrant collection (`dmai_manual` with `doc_id`, `tipo`, `categoria` indices) via `QDRANT_URI` — **zero new collections or migrations**

**Testing**: `pytest` + `pytest-asyncio` (unit tests with fakes/in-memory doubles + integration/regression tests)

**Target Platform**: Linux/Windows server (`api-agent` service, Docker Compose compatible)

**Project Type**: Backend API service (`agent/src/dmai_agent/`)

**Performance Goals**:
- `list_manual_sources`: `< 1 s` (`llm_invoked=False`)
- `count_catalog_stats`: `< 1.5 s` (deterministic tool execution; end-to-end chat latency includes LLM planner/synthesis unless short-circuited)
- Reference 19-case calibration suite: `>= 30/38` strict (from `23/38`), `>= 35/38` benevolent (from `31/38`), total duration `<= 840 s` (from `937.6 s`)

**Constraints**:
- Zero mandatory Qdrant reindex or MongoDB migration (FR-014, SC-007)
- Zero arbitrary code execution in `math_eval` (`len <= 200`, `abs(exp) <= 100`, allowlist only)
- Zero LaTeX delimiters in player-facing math responses
- Zero local paths, filenames, or secrets exposed by `list_manual_sources` or any tool
- Plain natural Spanish responses preserving existing confidentiality/output guardrails

**Scale/Scope**: 4 tools in `api-agent`, ~34 manual documents / 744 chunks, existing CSV catalogs (~hundreds of rows per collection), uniform player role

## Constitution Check

*GATE: Evaluated before Phase 0 research and re-evaluated post-Phase 1 design.*

| Principle | Status | Verification |
| :--- | :---: | :--- |
| **I. Unified Flow in `api-agent`, Mandatory RAG & Fidelity** | PASS | All 4 tools live inside `api-agent` (`dmai_agent/tools/`) and integrate with `RulesRAGSubgraph`/`AgentWorkflow`. Strict evidence/tool fidelity, plain Spanish, deterministic fallback rules. |
| **II. Uniform Player Role & Access Isolation** | PASS | No Master/admin privileges added. `list_manual_sources` strips `filename`, paths, and error traces. |
| **III. Light Backoffice & MongoDB Auth** | PASS | No backoffice or auth changes required. |
| **IV. Ollama via `.env` (Zero Hardcoding), ~8k Context & URI Persistence** | PASS | Zero hardcoded URLs/models; reuses existing `HybridRetriever`, `DocumentRegistry`, `CsvCatalogStore`, and `OllamaLLMClient`. No TinyDB. |
| **V. Typed Contracts, Confidentiality & Verifiable Quality** | PASS | All requests/responses defined as strict Pydantic v2 models (`extra="forbid"`). No sensitive data in specs/design docs. Full `pytest` + `pytest-asyncio` validation plan. |

**Post-Design Re-Check**: All 5 principles remain **PASS** with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/009-query-accuracy-tools/
├── spec.md                    # Feature specification (existing)
├── plan.md                    # This file
├── research.md                # Phase 0 architectural decisions
├── data-model.md              # Phase 1 Pydantic entities & state transitions
├── quickstart.md              # Phase 1 validation guide
└── contracts/
    └── tools-contracts.md     # Phase 1 Ollama/OpenAI tool schemas & error contracts
```

### Source Code (repository root)

```text
agent/src/dmai_agent/
├── tools/
│   ├── rules_search_tool.py   # NEW — Feature 1: search_rules_manual
│   ├── catalog_info_tool.py   # NEW — Feature 2: list_manual_sources
│   ├── math_tool.py           # NEW — Feature 3: math_eval (AST + dice avg)
│   └── csv_mongo_tool.py      # EDIT — Feature 4: count_catalog_stats
├── persistence/
│   └── csv_catalog_store.py   # EDIT — Add aggregate_collection()
├── graph/
│   ├── workflow.py            # EDIT — Wire catalog_info_tool short-circuit
│   └── rules_rag/
│       ├── retrieval.py       # EDIT — Optional SearchFilter + single fallback retry
│       └── subgraph.py        # EDIT — Optional rules_search_tool, catalog_info_tool, math_tool
└── api/
    └── app.py                 # EDIT — Instantiate and inject new tools in build_default_runtime

agent/tests/unit/
├── test_rules_search_tool.py  # NEW — Validation, filtering, inferred vs explicit fallback
├── test_catalog_info_tool.py  # NEW — Grouping, version fallback, no internal path leaks
├── test_math_tool.py          # NEW — Arithmetic, comparisons, dice avg, security/DoS bounds, no LaTeX
└── test_csv_mongo_tool.py     # EDIT — Exact counts, group_by, filters, distinct, invalid columns
```

**Structure Decision**: Reuse the existing single-service `agent/src/dmai_agent/` layout. Optional keyword injection preserves 100% compatibility with existing unit and integration tests.

## Complexity Tracking

No Constitution violations require justification.
