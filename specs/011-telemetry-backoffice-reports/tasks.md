---

description: "Task list for 011-telemetry-backoffice-reports implementation"
---

# Tasks: Sección de Telemetría en Backoffice y Pipeline de Registro de Interacciones LLM

**Input**: Design documents from `/specs/011-telemetry-backoffice-reports/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/telemetry-api.yaml](contracts/telemetry-api.yaml), [quickstart.md](quickstart.md)

**Tests**: Included per feature acceptance scenarios, `plan.md`, `quickstart.md`, and Constitution Principle V (`pytest` + `pytest-asyncio` in `agent/`, `vitest` in `backoffice/`).

**Organization**: Tasks are grouped by user story (`US1`–`US5`) to enable independent implementation and verification of each increment.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`US1`, `US2`, `US3`, `US4`, `US5`)
- Include exact file paths in descriptions

---

## Phase 1: Setup (Shared Configuration & Contracts)

**Purpose**: Add environment configuration and Pydantic v2 schemas required by all telemetry components.

- [X] T001 Add telemetry settings (`TELEMETRY_ENABLED`, `TELEMETRY_RETENTION_DAYS`, `TELEMETRY_MAX_QUERY_CHARS`, `TELEMETRY_MAX_RESPONSE_CHARS`, `TELEMETRY_WRITE_TIMEOUT_SECONDS`, `TELEMETRY_EXPORT_MAX_RECORDS`, `TELEMETRY_HASH_SALT`) with `pydantic-settings` aliases and bounds per `data-model.md` (Configuration Variables) in `agent/src/dmai_agent/config.py`
- [X] T002 [P] Add Pydantic v2 schemas (`TelemetrySourceRef`, `TelemetryRecord`, `TelemetryListItem`, `TelemetryListResponse`, `TelemetrySummary`, `TelemetryExportReport`) matching `contracts/telemetry-api.yaml` and citing canonical field constraints from `data-model.md` (`TelemetrySourceRef.doc_id`, `TelemetrySourceRef.fuente`, `TelemetrySourceRef.score`, `TelemetryRecord.interaction_id`, `TelemetryRecord.created_at`, `TelemetryRecord.source`, `TelemetryRecord.session_key`, `TelemetryRecord.user_id_hash`, `TelemetryRecord.query`, `TelemetryRecord.query_truncated`, `TelemetryRecord.response`, `TelemetryRecord.response_truncated`, `TelemetryRecord.intent`, `TelemetryRecord.decision`, `TelemetryRecord.llm_invoked`, `TelemetryRecord.persistence_available`, `TelemetryRecord.latency_ms`, `TelemetryRecord.queue_wait_ms`, `TelemetryRecord.generation_ms`, `TelemetryRecord.timeout_risk`, `TelemetryRecord.generation_timeout_budget_ms`, `TelemetryRecord.queue_timeout_budget_ms`, `TelemetryRecord.generation_timeout_ratio`, `TelemetryRecord.queue_timeout_ratio`, `TelemetryRecord.retrieved_count`, `TelemetryRecord.max_score`, `TelemetryRecord.sources`, `TelemetryRecord.executed_tools`, `TelemetryRecord.guardrail_triggered`, `TelemetryRecord.failure_type`, `TelemetryRecord.guardrail_layer`, `TelemetryRecord.guardrail_reason`, `TelemetryRecord.error_code`, `TelemetrySummary.error_fallback_count`, `TelemetrySummary.error_fallback_rate`, `TelemetryListResponse.page`, `TelemetryListResponse.page_size`, `TelemetryListResponse.total_pages`) in `agent/src/dmai_agent/api/schemas.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core MongoDB telemetry repository, non-blocking capture pipeline, and FastAPI lifespan wiring that block all user stories.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T003 Implement `TelemetryStore` in `agent/src/dmai_agent/persistence/telemetry_store.py` managing the `interaction_telemetry` collection over `MONGO_URI`/`MONGODB_DB` (`motor`), with `ensure_indexes()` creating `uq_interaction_id`, `ttl_created_at` (synced via `collMod` when `TELEMETRY_RETENTION_DAYS` changes), `idx_created_at_desc`, `idx_source_created_at`, `idx_decision_created_at`, `idx_timeout_risk_created_at`, and `idx_guardrail_created_at` per `data-model.md`, plus idempotent `insert_record(record: TelemetryRecord)`
- [X] T004 Implement `TelemetryPipeline` in `agent/src/dmai_agent/observability/telemetry_pipeline.py` with secret redaction via `sanitize_log_text` (reused from `dmai_agent.observability.logging_setup`), character truncation honoring `TELEMETRY_MAX_QUERY_CHARS` and `TELEMETRY_MAX_RESPONSE_CHARS` (setting `TelemetryRecord.query_truncated` and `TelemetryRecord.response_truncated` per `data-model.md`), stable `HMAC-SHA256` pseudonymization for `TelemetryRecord.user_id_hash` (using `TELEMETRY_HASH_SALT` or a purpose-derived key from `JWT_SECRET`), extraction of `TelemetrySourceRef` summaries (without raw chunk text) and `executed_tools`, and non-blocking `asyncio.create_task` `enqueue()` with `TELEMETRY_WRITE_TIMEOUT_SECONDS` timeout, `_pending_tasks` tracking, and `flush()` on shutdown
- [X] T005 Wire `TelemetryStore` and `TelemetryPipeline` creation, startup `ensure_indexes()` (resilient if MongoDB is temporarily unavailable), and shutdown `flush()` into `AgentRuntime` and FastAPI lifespan in `agent/src/dmai_agent/api/app.py` (depends on T001, T002, T003, T004)

**Checkpoint**: Foundation ready — user story implementation can now proceed.

---

## Phase 3: User Story 1 - Registro Automático de Preguntas, Respuestas y Telemetría en MongoDB (Priority: P1) 🎯 MVP

**Goal**: Automatically capture every interaction from `discord` and `backoffice` (including cutoffs, guardrails, cancellations, timeouts, and runtime errors) into MongoDB without blocking or degrading user responses.

**Independent Test**: Send successful, out-of-domain, blocked, and timed-out queries to `POST /agent/query` and `POST /admin/sessions/{session_id}/chat`, and verify each produces exactly one `TelemetryRecord` in `interaction_telemetry` with zero impact on user response delivery when MongoDB writes fail.

### Implementation for User Story 1

- [X] T006 [US1] Instrument `POST /agent/query` in `agent/src/dmai_agent/api/app.py` to derive `TelemetryRecord.source` (`discord` or `backoffice`) and call `runtime.telemetry_pipeline.enqueue(...)` after `runtime.workflow.ainvoke(...)` inside `try/except asyncio.CancelledError` and `try/except Exception` blocks, capturing latencies, timeout risk/budgets, sources, executed tools, and guardrail/error fields per `data-model.md` (`TelemetryRecord`)
- [X] T007 [US1] Instrument `POST /admin/sessions/{session_id}/chat` in `agent/src/dmai_agent/api/admin_chat.py` to call `runtime.telemetry_pipeline.enqueue(...)` with `TelemetryRecord.source` set to `"backoffice"` inside `try/except asyncio.CancelledError` and `try/except Exception` blocks, capturing latencies, sources, executed tools, and guardrail/error fields per `data-model.md` (`TelemetryRecord`)

### Tests for User Story 1

- [X] T008 [P] [US1] Create unit tests in `agent/tests/unit/test_telemetry_pipeline.py` covering `TelemetryPipeline` source/tool extraction, truncation flags (`TelemetryRecord.query_truncated`, `TelemetryRecord.response_truncated` per `data-model.md`), stable `HMAC-SHA256` `TelemetryRecord.user_id_hash`, optional missing fields for non-RAG flows, and non-blocking resilience when `TelemetryStore.insert_record` times out or raises
- [X] T009 [US1] Create integration tests in `agent/tests/integration/test_admin_telemetry_api.py` verifying `POST /agent/query` and `POST /admin/sessions/{session_id}/chat` each record exactly one `TelemetryRecord` (normal, `no_data_cutoff`, `out_of_domain_cutoff`, timeout/error, and cancellation paths) and that induced MongoDB write failures do not alter HTTP responses

**Checkpoint**: User Story 1 is independently functional and testable (MVP capture pipeline).

---

## Phase 4: User Story 2 - Consulta y Filtrado de Telemetría en el Backoffice (Priority: P1)

**Goal**: Add a protected **Telemetría** section (`/telemetry`) in the Backoffice showing aggregated KPIs and a paginated, filterable table of recorded interactions.

**Independent Test**: Sign in as admin, open **Telemetría**, verify KPI cards match seeded MongoDB records, combine date/source/decision/timeout-risk/guardrail/text filters, verify empty and error states, and verify unauthenticated requests receive `401 Unauthorized`.

### Implementation for User Story 2

- [X] T010 [US2] Implement shared MongoDB filter builder, `ERROR_FALLBACK_DECISIONS` constant (per `data-model.md` `TelemetrySummary.error_fallback_count` / `TelemetrySummary.error_fallback_rate`), `PREVIEW_MAX_CHARS = 160` projection truncation, `get_summary(filters)` (using `$facet` with `$percentile` and automatic Python fallback for `p95_latency_ms`), and paginated `list_records(filters, page, page_size)` returning `TelemetryListResponse` (respecting `data-model.md` for `TelemetryListResponse.page`, `TelemetryListResponse.page_size`, `TelemetryListResponse.total_pages`) in `agent/src/dmai_agent/persistence/telemetry_store.py`
- [X] T011 [US2] Create protected FastAPI router `agent/src/dmai_agent/api/admin_telemetry.py` with `Depends(get_current_admin)` exposing `GET /admin/telemetry/summary` and `GET /admin/telemetry` per `contracts/telemetry-api.yaml`, validating `from_date <= to_date` (`422`) and returning `503` on MongoDB unavailability, then mount it in `agent/src/dmai_agent/api/app.py`
- [X] T012 [P] [US2] Create typed API client in `backoffice/src/api/telemetry.ts` with `fetchTelemetrySummary` and `fetchTelemetryList` using `credentials: "include"` and matching `contracts/telemetry-api.yaml`
- [X] T013 [P] [US2] Create `backoffice/src/components/TelemetrySummaryCards.tsx` rendering KPI cards (total interacciones, latencia media, p95, tasa de incidencias, guardrails, alertas `warning`/`critical`) and compact Tailwind distributions by decision and source
- [X] T014 [P] [US2] Create `backoffice/src/components/TelemetryFiltersBar.tsx` with combinable filters (rango de fechas, origen, decisión, riesgo timeout, guardrail, búsqueda `q`), client-side inverted-date validation, and "Limpiar filtros" button
- [X] T015 [US2] Create `backoffice/src/pages/TelemetryPage.tsx` integrating `TelemetrySummaryCards`, `TelemetryFiltersBar`, paginated table with truncated previews, loading/empty/error states with retry, and register route `/telemetry` in `backoffice/src/App.tsx` plus the **Telemetría** `NavLink` in `backoffice/src/components/Layout.tsx`

### Tests for User Story 2

- [X] T016 [US2] Add integration tests for `GET /admin/telemetry/summary` and `GET /admin/telemetry` (unauthenticated `401`, combined filters, pagination metadata, `422` on inverted date range, `503` on storage error, `p95_latency_ms` fallback, and a lightweight timing check validating `SC-004` `< 2 s` on synthetic telemetry volume) in `agent/tests/integration/test_admin_telemetry_api.py`

**Checkpoint**: User Stories 1 and 2 are both independently functional and testable.

---

## Phase 5: User Story 3 - Inspección Detallada de una Interacción del LLM (Priority: P2)

**Goal**: Let the administrator open any row in the Telemetry table to inspect the full query, full LLM response, latencies, timeout budgets, sources with scores, executed tools, and guardrail/failure metadata without losing table filters or page.

**Independent Test**: Click a row in the Telemetry table, verify full query/response (with copy buttons), metadata, sources/scores, and guardrails display accurately, then close the drawer and confirm filters and pagination remain intact.

### Implementation for User Story 3

- [X] T017 [US3] Implement `get_record_by_id(interaction_id)` in `agent/src/dmai_agent/persistence/telemetry_store.py` and add `GET /admin/telemetry/{interaction_id}` (returning `TelemetryRecord`, `404` if missing, `401` if unauthenticated) in `agent/src/dmai_agent/api/admin_telemetry.py` per `contracts/telemetry-api.yaml`
- [X] T018 [P] [US3] Add `fetchTelemetryDetail(interactionId)` to `backoffice/src/api/telemetry.ts`
- [X] T019 [US3] Create `backoffice/src/components/TelemetryDetailDrawer.tsx` displaying full `query` and `response` (rendered with `react-markdown` and quick copy buttons), truncation indicators, UTC timestamp, origin, `session_key`, `user_id_hash`, latencies, timeout budgets/ratios, `sources` with scores, `executed_tools`, and guardrail/error fields (showing "No aplica" for absent optional metadata)
- [X] T020 [US3] Wire row click selection and `TelemetryDetailDrawer` state (via TanStack Query) in `backoffice/src/pages/TelemetryPage.tsx` preserving active filters and current page on close

### Tests for User Story 3

- [X] T021 [US3] Add integration tests for `GET /admin/telemetry/{interaction_id}` (`200`, `404`, `401`) in `agent/tests/integration/test_admin_telemetry_api.py`

**Checkpoint**: User Stories 1, 2, and 3 are independently functional.

---

## Phase 6: User Story 4 - Generación y Exportación de Informes Detallados (Priority: P2)

**Goal**: Export detailed production reports matching active filters in `CSV` (formula-injection safe) and `JSON` (including report metadata and aggregated summary), bounded by `TELEMETRY_EXPORT_MAX_RECORDS`.

**Independent Test**: Filter telemetry records, export both CSV and JSON reports, verify exact filter match, CSV formula escaping, truncation headers when capped, and clear feedback when zero records match.

### Implementation for User Story 4

- [X] T022 [US4] Implement `export_records(filters, limit)` in `agent/src/dmai_agent/persistence/telemetry_store.py` returning `(records, total_matching, truncated)` ordered by `created_at` descending and bounded by `TELEMETRY_EXPORT_MAX_RECORDS`
- [X] T023 [US4] Add `GET /admin/telemetry/export?format=csv|json` in `agent/src/dmai_agent/api/admin_telemetry.py` per `contracts/telemetry-api.yaml`, implementing CSV cell escaping against formula injection (`=`, `+`, `-`, `@`, `\t`, `\r` prefixed with `'`), `TelemetryExportReport` JSON output, headers `X-Telemetry-Export-Count`, `X-Telemetry-Total-Matching`, `X-Telemetry-Limit`, `X-Telemetry-Truncated`, and `404` when zero records match
- [X] T024 [P] [US4] Add `exportTelemetryReport(format, filters)` helper in `backoffice/src/api/telemetry.ts` triggering browser file download and returning truncation metadata from response headers
- [X] T025 [US4] Add CSV/JSON export buttons, client-side empty-result guard (short-circuiting when `summary.total_interactions === 0` to avoid unnecessary `404`), and truncation alert banner in `backoffice/src/components/TelemetryFiltersBar.tsx` and `backoffice/src/pages/TelemetryPage.tsx`

### Tests for User Story 4

- [X] T026 [US4] Add integration tests for `GET /admin/telemetry/export` covering CSV formula-injection protection, JSON `TelemetryExportReport` structure and summary, `TELEMETRY_EXPORT_MAX_RECORDS` truncation headers, and `404` on empty filter matches in `agent/tests/integration/test_admin_telemetry_api.py`

**Checkpoint**: User Stories 1–4 are independently functional.

---

## Phase 7: User Story 5 - Privacidad, Retención y Sanitización de Secretos (Priority: P3)

**Goal**: Ensure secrets/credentials in user prompts or LLM responses are redacted before persistence, console logs remain free of raw prompt/response text and raw user IDs, and the configurable TTL retention policy automatically expires old records.

**Independent Test**: Submit a prompt with a synthetic URI/token secret, verify the stored MongoDB document redacts the secret, verify captured `loguru` logs contain no raw prompt/response/user ID, and verify `ttl_created_at` matches `TELEMETRY_RETENTION_DAYS * 86400`.

### Implementation & Tests for User Story 5

- [X] T027 [US5] Audit and tighten redaction in `agent/src/dmai_agent/observability/telemetry_pipeline.py` so `query`, `response`, `guardrail_reason`, and `session_key` are always passed through `sanitize_log_text` (per `data-model.md` Validation Rules) and operational `loguru` statements log only technical metadata (no raw text or Discord user IDs)
- [X] T028 [P] [US5] Add unit tests in `agent/tests/unit/test_telemetry_pipeline.py` verifying redaction of synthetic URIs/tokens/hashes, absence of raw prompt/response text in captured `loguru` logs, and `TelemetryStore.ensure_indexes()` creating/updating `ttl_created_at` for `TELEMETRY_RETENTION_DAYS`

**Checkpoint**: All five user stories are implemented and verified independently.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Frontend automated tests, environment template documentation, and end-to-end validation.

- [X] T029 [P] Create `vitest` test suite in `backoffice/src/__tests__/telemetry.test.tsx` covering navigation to **Telemetría**, `TelemetrySummaryCards`, `TelemetryFiltersBar` (combined filters + inverted date validation), empty/error states, `TelemetryDetailDrawer` (full text + copy action), and CSV/JSON export controls
- [X] T030 [P] Document optional `TELEMETRY_*` environment variables (sanitized placeholders only, no real secrets) in `agent/.env.example` (or root `.env.example` if present)
- [X] T031 Run backend and frontend verification commands from `specs/011-telemetry-backoffice-reports/quickstart.md`: `uv run pytest tests/unit/test_telemetry_pipeline.py tests/integration/test_admin_telemetry_api.py -v` in `agent/` and `npm test; npm run build` in `backoffice/`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — starts immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 (`T001`, `T002`) — blocks all user stories.
- **Phase 3 (US1 - P1 MVP)**: Depends on Phase 2 (`T003`–`T005`).
- **Phase 4 (US2 - P1)**: Depends on Phase 2 (`T003`–`T005`). Can run in parallel with US1 after Phase 2.
- **Phase 5 (US3 - P2)**: Depends on US2 router/page scaffolding (`T011`, `T012`, `T015`).
- **Phase 6 (US4 - P2)**: Depends on US2 filter builder, router, and filters bar (`T010`, `T011`, `T014`, `T015`).
- **Phase 7 (US5 - P3)**: Depends on Foundational `T003`, `T004` (and benefits from US1 tests).
- **Phase 8 (Polish)**: Depends on desired user stories completing (`T029` after US2–US4; `T031` last).

### Parallel Opportunities

- **Setup**: `T001` and `T002` touch different files (`config.py` vs `api/schemas.py`).
- **US1**: `T008` (unit tests) can run in parallel with `T006`/`T007`.
- **US2**: `T012`, `T013`, and `T014` touch independent frontend files and can run in parallel with backend `T010`/`T011`.
- **US3**: `T018` can run in parallel with backend `T017`.
- **US4**: `T024` can run in parallel with backend `T022`/`T023`.
- **US5 & Polish**: `T028`, `T029`, and `T030` touch independent files and can run in parallel.

---

## Parallel Example: User Story 2

```bash
# Backend + Frontend independent files in parallel after Phase 2:
Task T010: "Implement filter builder, get_summary(), list_records() in agent/src/dmai_agent/persistence/telemetry_store.py"
Task T012: "Create typed API client in backoffice/src/api/telemetry.ts"
Task T013: "Create TelemetrySummaryCards in backoffice/src/components/TelemetrySummaryCards.tsx"
Task T014: "Create TelemetryFiltersBar in backoffice/src/components/TelemetryFiltersBar.tsx"
```

---

## Implementation Strategy

### MVP First (User Story 1)

1. Complete Phase 1 (Setup) + Phase 2 (Foundational).
2. Complete Phase 3 (US1 — automatic capture in MongoDB).
3. Validate with `T008` and `T009` before proceeding.

### Incremental Delivery

1. Setup + Foundational → Core pipeline and `interaction_telemetry` store ready.
2. Add US1 → Production interaction logging active with 0% user-facing failure impact.
3. Add US2 → Backoffice **Telemetría** KPIs, filters, and paginated table live.
4. Add US3 → Full interaction detail drawer with copy & metadata audit.
5. Add US4 → Safe CSV & JSON report exports.
6. Add US5 + Polish → Redaction/TTL hardening, `vitest` suite, and full quickstart validation.
