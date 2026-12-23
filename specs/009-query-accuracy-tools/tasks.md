---

description: "Task list for Query Accuracy Tools (009-query-accuracy-tools)"
---

# Tasks: Query Accuracy Tools

**Input**: Design documents from `/specs/009-query-accuracy-tools/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/tools-contracts.md](contracts/tools-contracts.md), [quickstart.md](quickstart.md)

**Tests**: Included per the feature specification's independent test criteria and [quickstart.md](quickstart.md) validation suite (`pytest` + `pytest-asyncio`).

**Organization**: Tasks are grouped by user story (`US1`–`US4`) so each capability can be implemented, tested, and delivered independently on top of the existing `api-agent` service with zero reindexing or migrations.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Every task includes exact repository file paths

## Path Conventions

- Backend service: `agent/src/dmai_agent/`
- Unit tests: `agent/tests/unit/`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Verify baseline imports, existing constants, and test runner before adding the four query accuracy tools.

- [X] T001 Verify existing `dmai_agent` unit test environment by running `uv run pytest tests/unit/test_rules_rag_retrieval.py tests/unit/test_csv_mongo_tool.py -q` from `agent/`
- [X] T002 [P] Confirm reusable constants and signatures (`VALID_TIPOS`, `VALID_CATEGORIAS`, `SearchFilter` in `agent/src/dmai_agent/rag/schemas.py`, `VERSION_RE` in `agent/src/dmai_agent/rag/metadata.py`, `_DICE_RE` and `validate_filter_columns` in `agent/src/dmai_agent/persistence/csv_catalog_store.py`, and `DocumentRegistry.list_records` in `agent/src/dmai_agent/rag/document_registry.py`)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Ensure backward-compatible optional dependency injection across `RulesRAGSubgraph`, `AgentWorkflow`, and `AgentRuntime` so all four stories can be wired cleanly without breaking existing tests.

**⚠️ CRITICAL**: No story integration into `api/app.py` or `subgraph.py` should land before these optional slots are defined.

- [X] T003 Add optional keyword arguments `rules_search_tool: Any | None = None`, `catalog_info_tool: Any | None = None`, and `math_tool: Any | None = None` to `RulesRAGSubgraph.__init__` and `build_rules_rag_subgraph` in `agent/src/dmai_agent/graph/rules_rag/subgraph.py`
- [X] T004 [P] Add optional keyword argument `catalog_info_tool: Any | None = None` to `AgentWorkflow.__init__` in `agent/src/dmai_agent/graph/workflow.py`
- [X] T005 [P] Add optional fields `rules_search_tool`, `catalog_info_tool`, and `math_tool` (default `None`) to `AgentRuntime` in `agent/src/dmai_agent/api/app.py` and keep existing initialization compatible with tests constructing `AgentRuntime` directly

**Checkpoint**: Foundation ready — user stories US1, US2, US3, and US4 can now be implemented independently and in parallel.

---

## Phase 3: User Story 1 - Búsqueda filtrada de reglas del manual (Priority: P1) 🎯 MVP

**Goal**: Enable strict, validated filtered hybrid search (`search_rules_manual`) over `HybridRetriever` with automatic single-retry fallback only for automatically inferred filters.

**Independent Test**: Send valid, ambiguous (example vs. normative matrix, creation vs. combat interruption), invalid-filter, and zero-match (inferred vs. explicit) search requests and verify filtering, reranking, controlled errors, and fallback behavior without calling Qdrant on invalid filters.

### Implementation for User Story 1

- [X] T006 [P] [US1] Create `RulesSearchRequest` and `RulesSearchResponse` Pydantic v2 models (`extra="forbid"`) and `RulesSearchTool` implementing `search_rules_manual` in `agent/src/dmai_agent/tools/rules_search_tool.py`, enforcing canonical constraints from `data-model.md` for `RulesSearchRequest.query`, `RulesSearchRequest.tipo`, `RulesSearchRequest.categoria`, `RulesSearchRequest.doc_id`, `RulesSearchRequest.top_k`, and `RulesSearchRequest.filter_source`, and populating `RulesSearchResponse.query`, `RulesSearchResponse.applied_filters`, `RulesSearchResponse.filter_source`, `RulesSearchResponse.broadened_fallback`, `RulesSearchResponse.results`, `RulesSearchResponse.total_returned`, `RulesSearchResponse.error`, and `RulesSearchResponse.message` per `contracts/tools-contracts.md`
- [X] T007 [P] [US1] Extend `retrieve_and_merge` in `agent/src/dmai_agent/graph/rules_rag/retrieval.py` to accept optional `SearchFilter` and `filter_source` parameters, pass `filters` to `HybridRetriever.search`, and retry **once** with `filters=None` only when `filter_source == "inferred"` and 0 matches are returned (recording `broadened_fallback=True` without relaxing `filter_source == "explicit"`)
- [X] T008 [US1] Integrate `self.rules_search_tool` and deterministic filter inference/fallback note propagation into `RulesRAGSubgraph._node_retrieve_merge` and response generation in `agent/src/dmai_agent/graph/rules_rag/subgraph.py` (depends on T003, T006, T007)
- [X] T009 [US1] Add `get_tool_definitions()` schema for `search_rules_manual` in `agent/src/dmai_agent/tools/rules_search_tool.py` and handle Qdrant exceptions/timeouts by returning `error="service_unavailable"` with a Spanish message distinguishing service unavailability from empty results (depends on T006)
- [X] T010 [P] [US1] Write unit tests covering valid filters, invalid `tipo`/`categoria`/`doc_id` rejection (zero Qdrant calls), normative vs. example disambiguation, `filter_source="inferred"` single unfiltered retry (`broadened_fallback=True`), `filter_source="explicit"` non-relaxation, and `service_unavailable` handling in `agent/tests/unit/test_rules_search_tool.py`

**Checkpoint**: User Story 1 is independently functional and testable as the MVP increment.

---

## Phase 4: User Story 2 - Catálogo determinista de fuentes del manual (Priority: P1)

**Goal**: Provide an immediate (`< 1 s`, `llm_invoked=False`), deterministic, confidentiality-safe public inventory of narrative rule documents and tabular catalogs grouped by source type.

**Independent Test**: Request the available manual sources and verify exact grouped output (`narrative_documents` vs. `tabular_catalogs`), version fallback (`"no especificada"`), transparent `status` for error entries, zero LLM calls, and zero local paths, filenames, or error traces.

### Implementation for User Story 2

- [X] T011 [P] [US2] Create `ManualSourceEntry` and `ManualCatalogResponse` Pydantic v2 models (`extra="forbid"`) and `CatalogInfoTool` implementing `list_manual_sources` backed by `DocumentRegistry.list_records()` in `agent/src/dmai_agent/tools/catalog_info_tool.py`, enforcing canonical constraints from `data-model.md` for `ManualSourceEntry.doc_id`, `ManualSourceEntry.file_type`, `ManualSourceEntry.status`, `ManualSourceEntry.chunk_count`, and `ManualSourceEntry.version`, and populating `ManualCatalogResponse.narrative_documents`, `ManualCatalogResponse.tabular_catalogs`, `ManualCatalogResponse.total_sources`, `ManualCatalogResponse.error`, and `ManualCatalogResponse.message`
- [X] T012 [US2] Implement `VERSION_RE` extraction with `"no especificada"` fallback, strict projection omitting `filename`/paths/`error_message`, deterministic Spanish Markdown formatting grouped by **Documentos narrativos del manual** (`md`/`txt`) and **Catálogos tabulares** (`csv`), `get_tool_definitions()`, and MongoDB `service_unavailable` handling in `agent/src/dmai_agent/tools/catalog_info_tool.py` (depends on T011)
- [X] T013 [US2] Wire `catalog_info_tool` short-circuit (`llm_invoked=False`) for `DOCUMENT_CATALOG_QUERY_PATTERN` queries in `agent/src/dmai_agent/graph/workflow.py` and pass it through `security/output_guard.py` before returning (depends on T004, T012)
- [X] T014 [US2] Wire `catalog_info_tool` short-circuit for source-inventory queries entering `RulesRAGSubgraph` directly (e.g. `/admin/chat` or subgraph tests) in `agent/src/dmai_agent/graph/rules_rag/subgraph.py` and pass it through `security/output_guard.py` before returning, matching `T013` (depends on T003, T012)
- [X] T015 [P] [US2] Write unit tests covering grouping (`md`/`txt` vs `csv`), `doc_id` sorting, explicit version vs `"no especificada"`, transparent `"error"` status without traces, strict exclusion of `filename`/paths/`error_message`, `llm_invoked=False`, and MongoDB unavailability in `agent/tests/unit/test_catalog_info_tool.py`

**Checkpoint**: User Stories 1 and 2 are both independently functional and testable.

---

## Phase 5: User Story 3 - Evaluador matemático determinista (Priority: P1)

**Goal**: Delegate arithmetic, numeric comparisons, allowlisted math functions, and exact dice expected values (`3d6 -> 10.5`) to a safe AST evaluator with anti-DoS bounds and plain-text concise Spanish steps (zero LaTeX).

**Independent Test**: Evaluate valid arithmetic, comparisons, allowed functions, and dice notation; verify exact results, concise plain-text steps with zero LaTeX delimiters, and safe structured rejection of excessive lengths, huge exponents, attribute access, unknown functions, code execution attempts, and division by zero.

### Implementation for User Story 3

- [X] T016 [P] [US3] Create `MathEvalRequest` and `MathEvalResult` Pydantic v2 models (`extra="forbid"`) and safe AST-based `MathTool` implementing `math_eval` in `agent/src/dmai_agent/tools/math_tool.py`, enforcing canonical constraints from `data-model.md` for `MathEvalRequest.expression` and populating `MathEvalResult.expression`, `MathEvalResult.result`, `MathEvalResult.steps`, and `MathEvalResult.error`
- [X] T017 [US3] Implement AST allowlist evaluator (`+`, `-`, `*`, `/`, `//`, `%`, `**` with `abs(exp) <= 100`, comparisons, and `floor`, `ceil`, `round`, `min`, `max`, `abs`), dice expected-value transformation reusing `_DICE_RE` (`1 <= count <= 1000`, `1 <= sides <= 10000`), plain-text Spanish step formatting with zero LaTeX delimiters (`$`, `\[`, `\]`, `\(`), controlled error codes, and `get_tool_definitions()` in `agent/src/dmai_agent/tools/math_tool.py` (depends on T016)
- [X] T018 [US3] Expose `self.math_tool` to `RulesRAGSubgraph` via tool-calling (`call_llm_generate_with_tools`) when queries contain arithmetic/formula/dice-average signals, instructing generation to always present concise plain-text calculation steps alongside the final result without LaTeX in `agent/src/dmai_agent/graph/rules_rag/subgraph.py` (depends on T003, T017)
- [X] T019 [P] [US3] Write unit tests covering arithmetic, chained comparisons, all 6 allowed functions, dice expected values (`3d6 -> 10.5`, `2d10+4 -> 15.0`), plain-text step output with zero LaTeX, division by zero, empty/unbalanced expressions, `len > 200`, `abs(exp) > 100`, attribute access, unknown functions, and code-injection attempts in `agent/tests/unit/test_math_tool.py`

**Checkpoint**: User Stories 1, 2, and 3 (all P1 stories) are independently functional and testable.

---

## Phase 6: User Story 4 - Conteos y agregaciones exactas sobre catálogos tabulares (Priority: P2)

**Goal**: Provide exact total counts, allowlisted `group_by_column` breakdowns, filtered aggregations, and deduplicated distinct values across full MongoDB CSV collections (`count_catalog_stats`) without row-cap truncation.

**Independent Test**: Execute ungrouped totals, grouped breakdowns, filtered aggregations, 0-match queries, `include_distinct=True`, and invalid/reserved column requests against stored CSV collections and verify exact parity with underlying records.

### Implementation for User Story 4

- [X] T020 [US4] Implement `aggregate_collection(collection, *, group_by_column=None, filters=None, include_distinct=False)` in `agent/src/dmai_agent/persistence/csv_catalog_store.py`, supporting both Motor MongoDB aggregation pipelines (`$match` + `$group` + `$sort`) and equivalent Python aggregation for lightweight fake collections (`_collection_supports_regex(col)` is `False`), excluding `NON_ACTIVE_STATUSES` by default
- [X] T021 [P] [US4] Create `CatalogStatsRequest` and `CatalogStatsResult` Pydantic v2 models (`extra="forbid"`) in `agent/src/dmai_agent/tools/csv_mongo_tool.py`, enforcing canonical constraints from `data-model.md` for `CatalogStatsRequest.collection`, `CatalogStatsRequest.group_by_column`, `CatalogStatsRequest.filters`, and `CatalogStatsRequest.include_distinct`, and populating `CatalogStatsResult.collection`, `CatalogStatsResult.total_count`, `CatalogStatsResult.group_by_column`, `CatalogStatsResult.filters`, `CatalogStatsResult.breakdown`, `CatalogStatsResult.distinct_values`, `CatalogStatsResult.error`, and `CatalogStatsResult.message`
- [X] T022 [US4] Add the `count_catalog_stats` tool definition to `MongoCsvTool.get_tool_definitions()` and implement its handler in `MongoCsvTool.execute()` in `agent/src/dmai_agent/tools/csv_mongo_tool.py`, strictly rejecting unknown or `_`/`$`-prefixed `group_by_column` or filter keys with `error="invalid_column"` (never silently dropping invalid columns in stats mode) and returning `total_count=0`, `breakdown={}` on zero matches (depends on T020, T021)
- [X] T023 [US4] Update `CSV_TOOL_PLANNER_SYSTEM_PROMPT`, `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT`, and `_has_csv_planner_signal` in `agent/src/dmai_agent/tools/csv_mongo_tool.py` so global count/distribution/distinct queries route to `count_catalog_stats` instead of capped `query_csv_collection` (noting in tests/benchmarks that `SC-004`'s `< 1.5 s` target measures the deterministic tool execution when routed through the LLM planner) (depends on T022)
- [X] T024 [P] [US4] Extend unit tests in `agent/tests/unit/test_csv_mongo_tool.py` covering total counts, `group_by_column` breakdowns, filtered aggregations, zero-match responses, `include_distinct=True`, missing collection (`collection_not_found`), and rejected unknown/`_`/`$`-prefixed columns (`invalid_column`)

**Checkpoint**: All four user stories (`US1`–`US4`) are independently functional and testable.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Wire all four tools into the live runtime, run full regression tests, and validate compatibility and quickstart steps.

- [X] T025 Instantiate `RulesSearchTool`, `CatalogInfoTool`, and `MathTool` inside `build_default_runtime` and `AgentRuntime.__post_init__` in `agent/src/dmai_agent/api/app.py`, injecting them into `AgentWorkflow` and `RulesRAGSubgraph` alongside `csv_tool` (depends on T005, T008, T013, T014, T018, T022)
- [X] T026 Run the targeted new unit test suite from `agent/`: `uv run pytest tests/unit/test_rules_search_tool.py tests/unit/test_catalog_info_tool.py tests/unit/test_math_tool.py tests/unit/test_csv_mongo_tool.py -v`
- [X] T027 Run the existing workflow and `rules_rag` regression suite from `agent/`: `uv run pytest tests/unit/test_rules_rag_retrieval.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_langgraph_flow.py -v` (133/135 passed; 2 pre-existing `ANTI_CONTAMINATION_SYSTEM_PROMPT` string assertions in `test_langgraph_flow.py` unrelated to this feature)
- [ ] T028 [P] Execute [quickstart.md](quickstart.md) verification checklist and document any live Calibration Run 6 follow-up notes (no secrets/internal paths) — offline sections 1–2 complete; live Calibration Run 6 pending running Ollama/MongoDB/Qdrant stack

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — starts immediately.
- **Foundational (Phase 2)**: Depends on Setup — defines optional tool slots on `RulesRAGSubgraph`, `AgentWorkflow`, and `AgentRuntime`.
- **User Stories (Phases 3–6)**: All depend on Phase 2 completion; `US1`, `US2`, `US3`, and `US4` can then run in parallel across separate tool modules (merging only when editing `subgraph.py`).
  - **US1 (P1)**: `rules_search_tool.py` + `retrieval.py` + `subgraph.py`
  - **US2 (P1)**: `catalog_info_tool.py` + `workflow.py` + `subgraph.py`
  - **US3 (P1)**: `math_tool.py` + `subgraph.py`
  - **US4 (P2)**: `csv_catalog_store.py` + `csv_mongo_tool.py`
- **Polish (Phase 7)**: Depends on all desired stories being complete (`T025` wires `api/app.py`, followed by unit/regression runs).

### Parallel Opportunities

- **Within Phase 2**: `T004` (`workflow.py`) and `T005` (`app.py`) run in parallel with `T003` (`subgraph.py`).
- **Across Stories (post-Phase 2)**: Tool implementations `T006` (`rules_search_tool.py`), `T011` (`catalog_info_tool.py`), `T016` (`math_tool.py`), and `T020` (`csv_catalog_store.py`) touch completely separate files and can be built simultaneously.
- **Tests**: `T010`, `T015`, `T019`, and `T024` write to distinct test files and can run in parallel.

### Parallel Example: Launching All 4 Core Tools Together

```text
Task T006 [P] [US1]: RulesSearchRequest/Response + RulesSearchTool in agent/src/dmai_agent/tools/rules_search_tool.py
Task T011 [P] [US2]: ManualSourceEntry/CatalogResponse + CatalogInfoTool in agent/src/dmai_agent/tools/catalog_info_tool.py
Task T016 [P] [US3]: MathEvalRequest/Result + MathTool in agent/src/dmai_agent/tools/math_tool.py
Task T020     [US4]: aggregate_collection() in agent/src/dmai_agent/persistence/csv_catalog_store.py
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (Setup) and Phase 2 (Foundational).
2. Complete Phase 3 (User Story 1: `search_rules_manual`).
3. Run `test_rules_search_tool.py` and existing `rules_rag` tests to validate independently.

### Incremental Delivery

1. Setup + Foundational → backward-compatible tool slots ready.
2. Add **US1 (`search_rules_manual`)** → filtered rules precision & inferred fallback.
3. Add **US2 (`list_manual_sources`)** → `< 1 s` deterministic public source catalog.
4. Add **US3 (`math_eval`)** → exact AST arithmetic & dice averages, zero LaTeX.
5. Add **US4 (`count_catalog_stats`)** → exact MongoDB CSV aggregations & distinct values.
6. Phase 7 (`api/app.py` wiring + full offline test suites + Calibration Run 6 verification).

---

## Notes

- Zero mandatory Qdrant reindexing or MongoDB migrations (FR-014, SC-007).
- Optional tool parameters preserve 100% backward compatibility with existing tests.
- Every constrained field cites its canonical definition in `data-model.md` (`Entity.field`).
- Commit after each completed phase or logical story increment.
