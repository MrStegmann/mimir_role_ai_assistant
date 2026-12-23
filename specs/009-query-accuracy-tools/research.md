# Phase 0 Research: Query Accuracy Tools (`009-query-accuracy-tools`)

**Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

No unresolved `NEEDS CLARIFICATION` items remain from the specification or technical context. Below are the verified architectural decisions grounded in the existing `dmai_agent` codebase.

## Decision 1: Filtered Rules Search (`search_rules_manual`)

- **Decision**: Create `agent/src/dmai_agent/tools/rules_search_tool.py` wrapping the existing `HybridRetriever.search(query, filters=SearchFilter(...), limit=..., score_threshold=...)` and integrate deterministic filter inference + single fallback retry inside `RulesRAGSubgraph._node_retrieve_merge` and `graph/rules_rag/retrieval.py`.
- **Rationale**:
  - `qdrant_store.py` already indexes `doc_id`, `tipo`, and `categoria` as `KEYWORD` payload indices, so zero reindexing or migration is required (satisfies FR-014 and SC-007).
  - `rag/schemas.py` already defines `VALID_TIPOS`, `VALID_CATEGORIAS`, and `SearchFilter(extra="forbid")`.
  - Tracking `filter_source: Literal["explicit", "inferred"]` cleanly implements the clarified fallback rule: retry **once** without the inferred filter when `filter_source == "inferred"` and 0 matches return, surfacing `broadened_fallback=True` so the response explicitly notes the broadened search; never relax `filter_source == "explicit"`.
- **Alternatives considered**:
  - *Adding `version` and `status` to `PAYLOAD_INDEX_FIELDS` now*: Rejected for this feature because it requires full Qdrant reingestion, explicitly excluded from mandatory scope.
  - *Replacing `HybridRetriever` with a new Qdrant client*: Rejected to avoid duplicating connection/RRF/logging logic.

## Decision 2: Deterministic Public Catalog (`list_manual_sources`)

- **Decision**: Create `agent/src/dmai_agent/tools/catalog_info_tool.py` backed by `DocumentRegistry.list_records()` (MongoDB `documents` collection) and wire a deterministic short-circuit (`llm_invoked=False`, latency < 1 s) in `AgentWorkflow` / `RulesRAGSubgraph` when a source-inventory query is detected.
- **Rationale**:
  - `DocumentRegistry` already stores `doc_id`, `filename`, `file_type`, `status`, `chunk_count`, `updated_at`, and `error_message`.
  - Public output strictly projects `doc_id`, `file_type`, `status`, `chunk_count`, and `version`, omitting `filename`, filesystem paths, and `error_message` details to prevent internal leakage.
  - Sources are grouped deterministically into `narrative_documents` (`file_type` in `{"md", "txt"}`) and `tabular_catalogs` (`file_type == "csv"`).
  - Version inference reuses `VERSION_RE` from `rag/metadata.py` directly: if an explicit version matches, emit `vX.Y`; otherwise emit `"no especificada"` (instead of `infer_version`'s default `"v1.0"`), matching the spec edge case without altering existing `infer_version()` behavior.
  - Output remains compatible with `security/output_guard.py`.
- **Alternatives considered**:
  - *Scanning `docs/manual/` on disk*: Rejected because it couples responses to server filesystem layout and risks leaking local paths.
  - *Answering via LLM over RAG chunks*: Rejected because it is slow (~45 s), non-deterministic, and incomplete.

## Decision 3: Safe AST Math Evaluator (`math_eval`)

- **Decision**: Create `agent/src/dmai_agent/tools/math_tool.py` using Python's `ast.parse(..., mode="eval")` with a strict allowlist of AST nodes, operators, and functions (`floor`, `ceil`, `round`, `min`, `max`, `abs`), plus deterministic dice expected-value evaluation reusing `_DICE_RE` from `persistence/csv_catalog_store.py`.
- **Rationale**:
  - Zero external dependencies and zero risk of arbitrary code execution (`eval`/`exec` prohibited).
  - Enforces hard anti-DoS bounds before and during evaluation: `len(expression) <= 200`, `abs(exponent) <= 100`, safe division-by-zero handling, no attribute access, no comprehensions, no lambdas, no unknown names/calls.
  - Dice notation (`NdS`, e.g., `3d6`) is transformed deterministically to its exact expected value `N * (S + 1) / 2` (`10.5` for `3d6`), recording the calculation step in plain Spanish text without LaTeX delimiters (`$`, `\[`, `\]`, `\(`).
  - Returns a structured Pydantic v2 result (`expression`, `result`, `steps`, `error`) and is exposed to `RulesRAGSubgraph` via `call_llm_generate_with_tools` when queries contain arithmetic/formula signals.
- **Alternatives considered**:
  - *`sympy` or `numexpr`*: Rejected as heavy dependencies with broader attack surfaces than needed for tabletop arithmetic and comparisons.
  - *Pure LLM calculation*: Rejected due to frequent arithmetic/comparison errors in `qwen3:4b-q4km` (baseline `TC-C01`, `TC-C02`, `TC-D03`).

## Decision 4: Exact Tabular Aggregations (`count_catalog_stats`)

- **Decision**: Extend `CsvCatalogStore` (`persistence/csv_catalog_store.py`) with `aggregate_collection(...)` and expose `count_catalog_stats` inside `MongoCsvTool` (`tools/csv_mongo_tool.py`), reusing `validate_filter_columns`, `list_distinct_values`, and `resolve_collection_metadata`.
- **Rationale**:
  - Operates directly on existing MongoDB CSV collections (`spells`, `rasgos`, skills, heroics, etc.) with zero reingestion/migration.
  - Uses MongoDB aggregation pipeline (`$match` + `$group` + `$sort`) on real Motor collections and mirrors identical Python aggregation semantics when `_collection_supports_regex(col)` is `False` (lightweight `Fake*` test doubles), matching existing repository conventions.
  - Column names for both `group_by_column` and `filters` are strictly allowlisted against `meta["columns"]` via `validate_filter_columns`; unknown or `_`/`$`-prefixed columns are rejected with a controlled error.
  - Excludes non-active statuses (`_status` in `NON_ACTIVE_STATUSES`) by default, consistent with `query_collection`.
- **Alternatives considered**:
  - *Fetching all rows through `query_csv_collection` and counting in the LLM*: Rejected due to the 50-row cap and context limits causing incomplete counts (`TC-F01`).
  - *Separate new tool class outside `MongoCsvTool`*: Rejected because `MongoCsvTool.get_tool_definitions()` is already wired in `app.py` and `subgraph.py`.

## Decision 5: Integration & Zero-Downtime Rollout

- **Decision**: Wire `rules_search_tool`, `catalog_info_tool`, and `math_tool` alongside the existing `csv_tool` in `api/app.py` (`build_default_runtime`), passing them as optional keyword dependencies to `RulesRAGSubgraph` and `AgentWorkflow` with safe defaults (`None`).
- **Rationale**:
  - Preserves backward compatibility with all existing unit/integration tests that construct `RulesRAGSubgraph` or `AgentWorkflow` without the new optional parameters.
  - Keeps single-load lifespan initialization in `api/app.py` unchanged.
  - Requires zero changes to `ingest.py`, `chunkers.py`, `qdrant_store.py`, or `discord-bot`.
- **Alternatives considered**:
  - *Making the new tools required constructor arguments*: Rejected because it would break existing test suites unnecessarily.
