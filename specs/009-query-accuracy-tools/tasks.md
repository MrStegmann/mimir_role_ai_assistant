---

description: "Task list for Query Accuracy Tools (009-query-accuracy-tools)"
---

# Tasks: Query Accuracy Tools

**Input**: Design documents from `/specs/009-query-accuracy-tools/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/tools-contracts.md](contracts/tools-contracts.md), [quickstart.md](quickstart.md)

**Tests**: Included per the feature specification's independent test criteria and [quickstart.md](quickstart.md) validation suite (`pytest` + `pytest-asyncio`).

**Organization**: Tasks are grouped by user story (`US1`–`US5`) so each capability can be implemented, tested, and delivered independently on top of the existing `api-agent` service with zero reindexing, migrations, or edits to `docs/manual/*.csv`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`, `[US4]`, `[US5]`)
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

## Phase 7: User Story 5 - Alineación canónica y prevención de falsos positivos en búsquedas tabulares (Priority: P1)

**Goal**: Align `CsvCatalogStore`, `MongoCsvTool`, and `spell_formatter` exclusively to the 6 canonical CSV schemas declared in `docs/manual/_manifest.csv_meta.yaml` (`spells`, `skills`, `runes`, `rasgos`, `heroics_examples`), eliminating false positives via exact/token match modes, converging magic school aliases to `snake_case`, validating `spells.escuela` vs. `runes.escuela`/`runes.dominio`, strictly rejecting legacy column names (`invalid_column`), excluding superseded `magic_runes` / `catalogo_runas_magicas`, and gating `draft` catalog `heroics_examples` behind `include_draft=True`.

**Independent Test**: Run `test_csv_mongo_tool.py` and `test_chunkers_csv.py` asserting: zero active legacy headers in prompts/schemas, strict `invalid_column` on legacy column filters, exact numeric/boolean/categorical matching (`"1"` does not match `"10"`/`"11"`/`"12"`), whole-token matching on `|` and `;` columns, canonical `snake_case` alias convergence (`luz_sagrada`, `sombras`), `runes` accepting `agua`/`aire`/`fuego`/`tierra` on `escuela` and `elemental` on `dominio` while rejecting `escuela: "elemental"` with a `dominio` hint, `magic_runes`/`catalogo_runas_magicas` returning `collection_not_found`, and `heroics_examples` returning `0` rows with `catalog_status="draft"` unless `include_draft=True`.

### Implementation for User Story 5

- [X] T028 [US5] Define the declarative `CanonicalCatalogSchema` registry (`spells`, `skills`, `runes`, `rasgos`, `heroics_examples`) with canonical column sets, match modes (`exact`, `multivalue_token` for `|` and `;` delimited columns, `free_text`), delimiters, controlled enumerations (`spells.escuela` / `runes.dominio` [9] and `runes.escuela` [12]), and `active`/`draft` status per `data-model.md` (`CanonicalCatalogSchema`), plus `SUPERSEDED_CATALOG_IDS = frozenset({"magic_runes", "catalogo_runas_magicas"})` (extending `SUPERSEDED_RUNE_DOC_IDS`) in `agent/src/dmai_agent/persistence/csv_catalog_store.py`
- [X] T029 [US5] Converge `CATEGORIA_ESCUELA_LABELS` to canonical `snake_case` targets (`luz_sagrada`, `sombras`, `arcano`, `vil`, `chi`, `elemental`, `elune`, `naturaleza`, `nigromancia`), narrow `_SORT_COLUMN_ALIASES` and `pick_power_sort_columns()` exclusively to canonical columns (`tipo_hechizo`, `coste_recurso`, `ranuras_hechizo`) with rank order `truco < rapido < basico < potente < cataclismo`, and ensure `validate_filter_columns()` accepts only canonical headers (case-/accent-insensitive) so legacy names (`Tipo de hechizo`, `Maná`, `Ranuras de hechizo`) fail strictly in `agent/src/dmai_agent/persistence/csv_catalog_store.py` (depends on T028)
- [X] T030 [US5] Update `_build_mongo_filter` / `_filter_rows_in_python` (and MongoDB aggregation matching) in `agent/src/dmai_agent/persistence/csv_catalog_store.py` to enforce the three `CanonicalCatalogSchema` match modes identically in Motor and `Fake*` doubles: full-string accent-/case-insensitive `exact` matching (`^{body}$`), whole-token `multivalue_token` matching (`etiquetas` on `|`, `incompatible_ids` and `iconos_trp3` on `;`, supporting parsed list fields when present), and substring `free_text` matching (depends on T028)
- [X] T031 [US5] Exclude `SUPERSEDED_CATALOG_IDS` from `list_collections()`, `resolve_collection_metadata()`, `build_catalog_summary_text()`, `query_collection()`, and `aggregate_collection()`, and add `include_draft: bool = False` handling (defaulting to `0` rows/`total_count=0` with `catalog_status="draft"` metadata, while annotating `draft` catalogs visibly in `build_catalog_summary_text()`) in `agent/src/dmai_agent/persistence/csv_catalog_store.py` (depends on T028, T030)
- [X] T032 [P] [US5] Converge `_ESCUELA_DISPLAY_LABELS` to canonical `snake_case` targets (`luz_sagrada`, `sombras`) and prefer canonical CSV header lookups (`escuela`, `tipo_hechizo`, `coste_recurso`, `recurso_tipo`, `ranuras_hechizo`) in `agent/src/dmai_agent/graph/spell_formatter.py`
- [X] T033 [US5] Extend `CatalogStatsRequest` and `CatalogStatsResult` (`extra="forbid"`) in `agent/src/dmai_agent/tools/csv_mongo_tool.py` to add `CatalogStatsRequest.include_draft` and `CatalogStatsResult.catalog_status` citing `data-model.md`, preserving canonical constraints on `CatalogStatsRequest.collection`, `CatalogStatsRequest.group_by_column`, `CatalogStatsRequest.filters`, `CatalogStatsRequest.include_distinct`, `CatalogStatsResult.collection`, `CatalogStatsResult.total_count`, `CatalogStatsResult.group_by_column`, `CatalogStatsResult.filters`, `CatalogStatsResult.breakdown`, `CatalogStatsResult.distinct_values`, `CatalogStatsResult.error`, and `CatalogStatsResult.message`
- [X] T034 [US5] Update `_MAGIC_SCHOOL_ALIASES`, `_MAGIC_SCHOOL_SLUG_ALIASES`, `_match_school_against_registered()`, and `resolve_requested_magic_school()` in `agent/src/dmai_agent/tools/csv_mongo_tool.py` to converge aliases to canonical `snake_case` (`luz_sagrada`, `sombras`, `arcano`, `vil`) and perform collection-aware validation against `spells.escuela` [9], `runes.escuela` [12] (including `agua`, `aire`, `fuego`, `tierra`), and `runes.dominio` [9], rejecting `escuela="elemental"` on `runes` strictly with `error="unregistered_magic_type"` and a Spanish hint pointing to `dominio` per `contracts/tools-contracts.md`
- [X] T035 [US5] Update `query_csv_collection` and `count_catalog_stats` schemas in `MongoCsvTool.get_tool_definitions()`, plus `CSV_TOOL_PLANNER_SYSTEM_PROMPT` and `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT`, in `agent/src/dmai_agent/tools/csv_mongo_tool.py` to expose `include_draft` (`bool`, default `false`) and remove all active references to legacy headers (`Tipo de hechizo`, `Maná`, `Ranuras de hechizo`) and superseded collections per `contracts/tools-contracts.md` (depends on T033)
- [X] T036 [US5] Wire strict `invalid_column` rejection with `rejected_columns` (never auto-mapping or silently dropping obsolete headers), `SUPERSEDED_CATALOG_IDS` rejection (`error="collection_not_found"` with active `available_collections`), `include_draft` forwarding, and explicit Spanish `draft` status notices (`catalog_status="draft"`, `rows: []` / `total_count=0`) across `MongoCsvTool.execute()` handlers for `list_csv_collections`, `query_csv_collection`, and `count_catalog_stats` in `agent/src/dmai_agent/tools/csv_mongo_tool.py` (depends on T031, T033, T034, T035)
- [X] T037 [P] [US5] Add US5 regression tests in `agent/tests/unit/test_csv_mongo_tool.py` covering SC-005..SC-008: zero legacy headers in prompts/schemas, strict `invalid_column` for `Tipo de hechizo`/`Maná`/`Ranuras de hechizo`, exact numeric (`"1"` vs `"10"`/`"11"`/`"12"`), boolean (`true`/`false`), and categorical matching, whole-token `etiquetas` (`|`), `incompatible_ids` (`;`), and `iconos_trp3` (`;`) matching, canonical `snake_case` alias convergence (`luz_sagrada`, `sombras`), `runes` `escuela` (`agua`, `aire`, `fuego`, `tierra`) and `dominio` (`elemental`), `runes` `escuela="elemental"` rejection with `dominio` hint, `magic_runes`/`catalogo_runas_magicas` `collection_not_found` and exclusion from listings/wildcards, `heroics_examples` `draft` exclusion & `include_draft=True` opt-in, empty `niveles_max` preserved as `"(sin especificar)"`, and canonical `spells` power sorting (depends on T036)
- [X] T038 [P] [US5] Verify and update canonical catalog/header assertions in `agent/tests/unit/test_chunkers_csv.py` if affected by `luz_sagrada`/`sombras` or `SUPERSEDED_CATALOG_IDS` updates (depends on T028, T029)

**Checkpoint**: User Story 5 is independently functional and testable; all canonical CSV normalization rules and false-positive regressions are enforced.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Wire all four tools into the live runtime, run full offline unit and regression suites including US5, and validate quickstart/live smoke checks.

- [X] T025 Instantiate `RulesSearchTool`, `CatalogInfoTool`, and `MathTool` inside `build_default_runtime` and `AgentRuntime.__post_init__` in `agent/src/dmai_agent/api/app.py`, injecting them into `AgentWorkflow` and `RulesRAGSubgraph` alongside `csv_tool` (depends on T005, T008, T013, T014, T018, T022)
- [X] T026 Run the targeted new unit test suite from `agent/`: `uv run pytest tests/unit/test_rules_search_tool.py tests/unit/test_catalog_info_tool.py tests/unit/test_math_tool.py tests/unit/test_csv_mongo_tool.py -v`
- [X] T027 Run the existing workflow and `rules_rag` regression suite from `agent/`: `uv run pytest tests/unit/test_rules_rag_retrieval.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_langgraph_flow.py -v` (133/135 passed; 2 pre-existing `ANTI_CONTAMINATION_SYSTEM_PROMPT` string assertions in `test_langgraph_flow.py` unrelated to this feature)
- [X] T039 Re-run the full targeted offline unit & US5 regression suite from `agent/`: `uv run pytest tests/unit/test_rules_search_tool.py tests/unit/test_catalog_info_tool.py tests/unit/test_math_tool.py tests/unit/test_csv_mongo_tool.py tests/unit/test_chunkers_csv.py -v` (depends on T037, T038)
- [X] T040 Re-run the related `rules_rag` and workflow regression suite from `agent/`: `uv run pytest tests/unit/test_rules_rag_retrieval.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_langgraph_flow.py -v` (depends on T032, T036)
- [ ] T041 [P] Execute [quickstart.md](quickstart.md) verification checklist (including section 3 live smoke checks against running Ollama/MongoDB/Qdrant stack for `runes`, `spells`, `heroics_examples`, and `magic_runes`) and document any Calibration Run 6 follow-up notes (no secrets/internal paths)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Complete (`T001`–`T002`).
- **Foundational (Phase 2)**: Complete (`T003`–`T005`).
- **User Stories 1–4 (Phases 3–6)**: Complete (`T006`–`T024`).
- **User Story 5 (Phase 7)**: Builds on existing `csv_catalog_store.py` and `csv_mongo_tool.py` (`T028`–`T038`).
  - `T028` starts immediately; `T029` and `T030` depend on `T028`; `T031` depends on `T028`, `T030`.
  - `T032` (`spell_formatter.py`) and `T033`–`T034` (`csv_mongo_tool.py` models/aliases) can run in parallel with `T028`–`T031`.
  - `T035` depends on `T033`; `T036` wires handlers and depends on `T031`, `T033`, `T034`, `T035`.
  - `T037` and `T038` run in parallel once `T036` / `T029` land.
- **Polish (Phase 8)**: `T025`–`T027` already complete; `T039`–`T040` verify US5 offline regressions; `T041` covers live stack smoke checks.

### Parallel Opportunities

- **Within US5 (Phase 7)**:
  - `T032` (`spell_formatter.py`) runs in parallel with `T028`–`T031` (`csv_catalog_store.py`).
  - `T033` (`CatalogStatsRequest`/`Result` updates in `csv_mongo_tool.py`) and `T034` (school/domain aliases in `csv_mongo_tool.py`) can proceed alongside `T028`–`T031` before merging in `T036`.
  - `T037` (`test_csv_mongo_tool.py`) and `T038` (`test_chunkers_csv.py`) run in parallel.
- **Within Polish (Phase 8)**: `T041` (live quickstart checklist) is independent once US5 passes `T039`–`T040`.

### Parallel Example: Launching User Story 5 Core Work Together

```text
Task T028 [US5]:     CanonicalCatalogSchema + SUPERSEDED_CATALOG_IDS in agent/src/dmai_agent/persistence/csv_catalog_store.py
Task T032 [P] [US5]: Converge _ESCUELA_DISPLAY_LABELS & canonical header lookup in agent/src/dmai_agent/graph/spell_formatter.py
Task T033 [US5]:     Add include_draft & catalog_status to CatalogStats models in agent/src/dmai_agent/tools/csv_mongo_tool.py
```

---

## Implementation Strategy

### Completed Baseline (US1–US4)

- **US1 (`search_rules_manual`)**, **US2 (`list_manual_sources`)**, **US3 (`math_eval`)**, and **US4 (`count_catalog_stats`)** plus `api/app.py` runtime wiring (`T001`–`T027`) are implemented and verified offline.

### Incremental Delivery for US5 (Next Priority)

1. Implement `CanonicalCatalogSchema`, match modes, alias convergence, superseded exclusion, and `include_draft` in `csv_catalog_store.py` (`T028`–`T031`).
2. Update `spell_formatter.py` (`T032`) in parallel.
3. Update `CatalogStats*` models, per-catalog `spells`/`runes` validation, prompts/schemas, and strict handler rejections in `csv_mongo_tool.py` (`T033`–`T036`).
4. Add and execute US5 regression tests (`T037`–`T040`), verifying SC-005..SC-008.
5. Complete live smoke validation (`T041`).

---

## Notes

- Zero mandatory Qdrant reindexing, zero MongoDB migrations, and zero edits to `docs/manual/*.csv` or `_manifest.csv_meta.yaml`.
- Optional tool parameters (`include_draft=False`) preserve backward compatibility with existing callers.
- Every constrained field cites its canonical definition in `data-model.md` (`Entity.field`).
- Commit after each completed phase or logical story increment.


## Phase 9: Convergence

- [X] T042 [US5] Update `MongoCsvTool.resolve_query_with_status` in `agent/src/dmai_agent/tools/csv_mongo_tool.py` to detect rune-targeted queries (`runa`/`runas`) and validate them against `runes.escuela`/`runes.dominio` instead of pre-checking exclusively against `spells.escuela` per FR-005, SC-007 (partial)
- [X] T043 [US5] Expand `MongoCsvTool._has_csv_planner_signal` in `agent/src/dmai_agent/tools/csv_mongo_tool.py` to include canonical tabular catalog keywords (`runa`, `runas`, `dominio`, `habilidad`, `habilidades`, `rasgo`, `rasgos`, `heroica`, `heroicas`, `heroicos`) so queries for `runes`, `skills`, `rasgos`, and `heroics_examples` do not bypass the CSV planner per US5/AC4, FR-005 (partial)
- [X] T044 [US5] Replace remaining capitalized `"Escuela"` / `"Tipo"` defaults in `agent/src/dmai_agent/tools/csv_mongo_tool.py` (`_match_school_against_registered`, `resolve_requested_magic_school`, `_get_registered_spell_values`) and `agent/src/dmai_agent/persistence/csv_catalog_store.py` (`import_csv_text`) with canonical lowercase `"escuela"` (and update unit tests asserting `"Escuela"` dict keys if needed) per SC-005 (partial)

## Phase 10: Convergence

- [X] T045 [US4] [US5] Validate `spells.escuela`, `runes.escuela` (including `escuela="elemental"` rejecting with a Spanish `dominio` hint), and `runes.dominio` inside `MongoCsvTool._execute_count_catalog_stats` in `agent/src/dmai_agent/tools/csv_mongo_tool.py` by sharing the validation helper with `query_csv_collection`, returning `error="unregistered_magic_type"` when unregistered, and update `test_count_catalog_stats_totals_breakdown_filters_distinct_and_validation` in `agent/tests/unit/test_csv_mongo_tool.py` accordingly per US4/AC3, FR-005 (missing)
- [X] T046 [US5] Update `_SPELLS_DE_PHRASE_RE` / prefix stripping in `resolve_requested_magic_school` in `agent/src/dmai_agent/tools/csv_mongo_tool.py` so queries containing `"runas de dominio <valor>"` (e.g. `"runas de dominio elemental"`) resolve against `runes.dominio` instead of failing closed as `unregistered_magic_type`, and add a regression assertion in `agent/tests/unit/test_csv_mongo_tool.py` per FR-005, US5/AC4, SC-007 (partial)
