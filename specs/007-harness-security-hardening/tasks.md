---

description: "Task list for feature 007-harness-security-hardening"
---

# Tasks: Endurecimiento de Seguridad y Guardrails del Arnés IA

**Input**: Design documents from `/specs/007-harness-security-hardening/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/harness-security-contracts.md`, `quickstart.md`

**Tests**: Deterministic offline test tasks are explicitly required by the specification (`FR-020`, User Story 6, `SC-008`) and are organized under Phase 8 (`US6`) plus regression checks in the Polish phase.

**Organization**: Tasks are grouped by user story (`US1`–`US6`) so each increment can be implemented and validated independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US6]`) for user story phases only
- Exact file paths are included in every task description
- Constrained fields cite `data-model.md` using exact `Entity.field` notation

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Create the new security guardrail package structure and document the sanitized environment variables referenced by the feature.

- [X] T001 Create the deterministic security package initializer in `agent/src/dmai_agent/security/__init__.py` exporting the planned isolation and output verification interfaces.
- [X] T002 [P] Create the sanitized placeholder entries for `AGENT_SERVICE_TOKEN`, `COOKIE_SECURE`, and `RULES_RAG_SCORE_THRESHOLD` in `.env.example` (if present) or document them in `agent/.env.example` and `discord/.env.example` without real secrets.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared structured event taxonomy and core configuration foundations required across multiple user stories.

**⚠️ CRITICAL**: Complete Phase 2 before starting user story phases that depend on structured telemetry or hardened settings.

- [X] T003 Add the `build_harness_event` structured metadata helper in `agent/src/dmai_agent/observability/query_log.py` implementing the canonical `HarnessEvent` fields from `data-model.md` (`HarnessEvent.event`, `HarnessEvent.failure_type`, `HarnessEvent.layer`, `HarnessEvent.reason`, `HarnessEvent.tool_call_id`, `HarnessEvent.latency_ms`, `HarnessEvent.queue_wait_ms`, `HarnessEvent.generation_ms`, `HarnessEvent.retrieval_scores`, `HarnessEvent.timeout_risk`).
- [X] T004 [P] Add backward-compatible optional fields (`failure_type`, `guardrail_layer`, `guardrail_reason`) to `ChatDebugMetadata` in `agent/src/dmai_agent/api/schemas.py` matching `contracts/harness-security-contracts.md` section 5.
- [X] T005 [P] Add the `prompt_isolation.py` module skeleton with `generate_request_nonce()` and `wrap_untrusted_data(label, content, *, nonce)` in `agent/src/dmai_agent/security/prompt_isolation.py` modeling `UntrustedDataBlock` from `data-model.md` (`UntrustedDataBlock.label`, `UntrustedDataBlock.nonce`, `UntrustedDataBlock.sanitized_content`, `UntrustedDataBlock.rendered`).
- [X] T006 [P] Add the `output_guard.py` module skeleton with `OutputVerificationResult` and `verify_output(text, *, system_prompts=())` in `agent/src/dmai_agent/security/output_guard.py` modeling `OutputVerificationResult` from `data-model.md` (`OutputVerificationResult.action`, `OutputVerificationResult.final_text`, `OutputVerificationResult.blocked_reasons`, `OutputVerificationResult.redacted_reasons`, `OutputVerificationResult.failure_type`).

**Checkpoint**: Shared event taxonomy, schema extensions, and pure security module skeletons are in place.

---

## Phase 3: User Story 1 - Protección de acceso y arranque seguro del servicio del agente (Priority: P1) 🎯 MVP

**Goal**: Require constant-time shared service authentication on all `/agent/*` endpoints, enforce `owner_user_id` ownership checks on player-scoped resources, fail closed on weak/missing startup secrets, rate-limit admin login attempts, and restrict CORS.

**Independent Test**: Invoke `/agent/*` endpoints without or with an invalid `X-Agent-Service-Token` (`401`), request another owner's campaign/note (`403`), initialize `Settings` with empty/short/placeholder `JWT_SECRET` or malformed `ADMIN_PASSWORD_HASH` (startup error), and send 6 consecutive failed logins to `POST /admin/auth/login` (`429` with `Retry-After`).

### Implementation for User Story 1

- [X] T007 [US1] Implement fail-closed Pydantic validators in `agent/src/dmai_agent/config.py` for `Settings.agent_service_token`, `Settings.jwt_secret`, `Settings.admin_password_hash`, and `Settings.cookie_secure` per `data-model.md` (Section 1) and `contracts/harness-security-contracts.md` (Sections 1–2).
- [X] T008 [P] [US1] Add `agent_service_token` setting in `discord/src/dmai_discord/config.py` referencing `data-model.md` (`Settings.agent_service_token`).
- [X] T009 [US1] Implement the constant-time `hmac.compare_digest` service-token dependency (`X-Agent-Service-Token`), apply it to all `/agent/*` routes (`POST /agent/query`, `POST /agent/context`, `GET /agent/sessions/{session_key}/character`, `POST /agent/sessions/{session_key}/history/search`, `POST /agent/campaigns`, `GET /agent/campaigns`, `PATCH /agent/campaigns/{campaign_id}`, `POST /agent/notes`, `GET /agent/notes`), enforce `owner_user_id` ownership checks returning `403`, and restrict CORS `allow_methods` and `allow_headers` in `agent/src/dmai_agent/api/app.py` (depends on T007).
- [X] T010 [US1] Implement the in-memory sliding-window `LoginRateLimiter` in `agent/src/dmai_agent/api/admin_auth.py` using `LoginRateLimiter.max_attempts` and `LoginRateLimiter.window_seconds` from `data-model.md` (Section 2), returning `429` with `Retry-After` on lockout, clearing attempts on successful login, and setting `Secure=settings.cookie_secure` on the session cookie (depends on T007).
- [X] T011 [P] [US1] Attach the `X-Agent-Service-Token` header on outbound HTTP requests to `api-agent` and omit `user_id` when `None` (`exclude_none=True`, never sending `"None"`) in `discord/src/dmai_discord/agent_client.py` (depends on T008).

**Checkpoint**: Service-to-service authentication, ownership isolation, fail-closed startup, login rate limiting, and restricted CORS are enforced.

---

## Phase 4: User Story 2 - Cumplimiento estricto de evidencia y prevención de alucinaciones en fuentes estructuradas (Priority: P1)

**Goal**: Enforce strict evidence invariants across both Qdrant and merged `MongoCsvTool` rows, eliminate arbitrary unrelated fallback rows, preserve deterministic table formatting safety, and keep `RULES_RAG_SCORE_THRESHOLD` strictly at `0.48` when unset.

**Independent Test**: Merge simulated CSV rows below `0.48`, duplicates, and invalid scores verifying all are filtered/deduplicated/sorted/capped; query a nonexistent specific entity expecting zero unrelated rows; verify unset `RULES_RAG_SCORE_THRESHOLD` resolves to `0.48` even when legacy `RAG_SCORE_THRESHOLD` is lower; verify pipes/newlines in deterministic spell output are escaped.

### Implementation for User Story 2

- [X] T012 [US2] Harden `Settings.effective_rules_rag_score_threshold` in `agent/src/dmai_agent/config.py` per `data-model.md` (Section 1) so unset/empty `RULES_RAG_SCORE_THRESHOLD` always resolves to `0.48` without inheriting legacy `RAG_SCORE_THRESHOLD`.
- [X] T013 [P] [US2] Implement `validate_and_merge_evidence(items, *, threshold, total_k)` in `agent/src/dmai_agent/graph/rules_rag/retrieval.py` enforcing finite score range `[threshold, 1.0]`, complete 5-field payload, highest-score deduplication by `chunk_id`, descending sort, and `total_k` cap per `contracts/harness-security-contracts.md` (Section 4.4).
- [X] T014 [US2] Update `agent/src/dmai_agent/graph/rules_rag/subgraph.py` to invoke `validate_and_merge_evidence` after Qdrant retrieval and again after merging `MongoCsvTool` structured rows, emitting a structured `HarnessEvent` (`evidence_below_threshold`) when items are dropped (depends on T003, T012, T013).
- [X] T015 [P] [US2] Remove any arbitrary top-row fallback in `agent/src/dmai_agent/tools/csv_mongo_tool.py` when a query names a specific entity without a literal match, returning empty rows instead of unrelated catalog entries.
- [X] T016 [P] [US2] Add pipe (`|`) and newline escaping plus structural Markdown validation in `agent/src/dmai_agent/graph/spell_formatter.py` to preserve table integrity and prevent empty internal markers or broken layouts.

**Checkpoint**: Evidence quality gates, strict `0.48` threshold, no-fallback entity lookup, and deterministic spell formatter integrity are enforced.

---

## Phase 5: User Story 3 - Aislamiento de datos no fiables y guardrails deterministas de salida (Priority: P1)

**Goal**: Isolate all untrusted data with per-request nonce boundaries across every prompt builder, re-validate rewritten queries against domain/safety checks before retrieval, and run the hybrid deterministic output verifier on every final response including deterministic formatters.

**Independent Test**: Inject fake section markers and instructions into queries, manual chunks, CSV rows, and drafts verifying nonce encapsulation and neutralization; simulate an out-of-domain or injected rewritten query verifying retrieval is blocked; run `verify_output` against secrets, connection strings, bcrypt hashes, system prompt leaks (full safe block), emails/phones (in-place redaction), and mixed-case `Fuentes:` headers (stripped).

### Implementation for User Story 3

- [X] T017 [US3] Complete `wrap_untrusted_data` neutralization rules in `agent/src/dmai_agent/security/prompt_isolation.py` to neutralize fake section markers (`[CONTEXTO DEL MANUAL]`, `[EVIDENCIA]`, `[EVIDENCIA DEL MANUAL]`, `[BORRADOR A AUDITAR]`, `[CONSULTA]`, `Fuentes del manual:`, and `<untrusted_` tags) and wrap content with per-request hex nonces per `contracts/harness-security-contracts.md` (Section 4.1) and `data-model.md` (Section 3).
- [X] T018 [P] [US3] Complete the hybrid `verify_output` implementation in `agent/src/dmai_agent/security/output_guard.py` per `contracts/harness-security-contracts.md` (Section 4.2) and `data-model.md` (Section 4): full safe Spanish fallback block for secrets/credentials/connection strings/bcrypt hashes/system prompt leaks (≥ 40 normalized chars); in-place redaction for emails (`[correo redactado]`) and phones (`[teléfono redactado]`); case-insensitive stripping of internal source headers (`Fuentes del manual:`, `Fuentes:`, `Sources:`).
- [X] T019 [US3] Update prompt builders in `agent/src/dmai_agent/graph/prompts.py` to wrap player queries, clean history, and untrusted context with `wrap_untrusted_data` and a fresh per-request nonce (depends on T017).
- [X] T020 [P] [US3] Update prompt builders in `agent/src/dmai_agent/graph/rules_rag/prompts.py` to wrap manual evidence, CSV rows, player queries, clean history, and drafts for generation, rewriting, and fidelity auditing with `wrap_untrusted_data` and per-request nonces (depends on T017).
- [X] T021 [US3] Update `agent/src/dmai_agent/graph/rules_rag/subgraph.py` to re-validate rewritten queries through domain and safety checks before executing retrieval, apply `verify_output` to final and deterministically formatted responses, and log blocks/redactions via `build_harness_event` with `layer="output_verifier"` or `layer="input"` and `failure_type="security"` (depends on T003, T018, T020).
- [X] T022 [US3] Apply `verify_output` uniformly at the exits of `AgentWorkflow.ainvoke` and `AgentWorkflow.prepare_context` in `agent/src/dmai_agent/graph/workflow.py`, ensuring deterministic spell formatter outputs and delegated `rules_rag` responses pass the hybrid output guard and emit `HarnessEvent` records on block/redaction (depends on T003, T018, T019, T021).

**Checkpoint**: Indirect prompt injection isolation, rewritten-query validation, and hybrid deterministic output verification protect all agent response paths.

---

## Phase 6: User Story 4 - Ejecución segura de herramientas y respeto de confirmaciones humanas (Priority: P2)

**Goal**: Correlate every tool call with a unique `tool_call_id`, fail closed on malformed tool arguments, strictly allowlist CSV filter columns, evaluate pending human confirmations before routing to `rules_rag`, and validate `session_key` format before persistence writes/resets.

**Independent Test**: Pass malformed JSON tool arguments verifying an `invalid_arguments` structured error payload carrying `tool_call_id` and `rows: []`; pass `_id`, `$where`, and unknown filter keys verifying they are rejected/dropped and logged; send `"cancelar"` on a session with a pending character reset confirmation verifying cancellation without routing to `rules_rag`; pass an invalid `session_key` to write/reset methods verifying rejection before MongoDB access.

### Implementation for User Story 4

- [X] T023 [US4] Update `agent/src/dmai_agent/llm/ollama_client.py` to ensure every tool invocation generates or propagates a unique `tool_call_id` (via `uuid.uuid4().hex` when omitted by Ollama) and fails closed with a structured error payload instead of replacing malformed JSON/non-dict tool arguments with `{}`.
- [X] T024 [P] [US4] Implement strict column allowlist validation against collection metadata in `agent/src/dmai_agent/persistence/csv_catalog_store.py`, rejecting/dropping unknown keys and any keys starting with `_` or `$`.
- [X] T025 [US4] Update `MongoCsvTool.execute` in `agent/src/dmai_agent/tools/csv_mongo_tool.py` to accept/generate `tool_call_id`, return `ToolExecutionError` from `data-model.md` (`ToolExecutionError.error`, `ToolExecutionError.tool_call_id`, `ToolExecutionError.rows`) on malformed arguments or disallowed filters, enforce the column allowlist via `csv_catalog_store.py`, and log violations with `build_harness_event(failure_type="security", layer="tool_guard", ...)` (depends on T003, T023, T024).
- [X] T026 [US4] Move/enforce the pending human-in-the-loop confirmation check (e.g., pending character sheet archive/reset handling `"cancelar"`) before routing to `rules_rag` in both `ainvoke` and `prepare_context` entry points of `agent/src/dmai_agent/graph/workflow.py` so shared controls never diverge (depends on T022).
- [X] T027 [P] [US4] Validate `session_key` against `SESSION_KEY_PATTERN` before every write or reset operation in `agent/src/dmai_agent/persistence/mongo_store.py`, raising a validation error before touching MongoDB.

**Checkpoint**: Tool calls are traced and fail closed, CSV filters are strictly allowlisted, human confirmations take precedence, and persistence rejects invalid session keys.

---

## Phase 7: User Story 5 - Observabilidad estructurada sin fugas de contenido y operación segura de documentos (Priority: P2)

**Goal**: Propagate structured guardrail and latency/timeout metrics to `ChatDebugMetadata`, eliminate raw query/prompt/secret/PII leaks from `agent` and `discord` logs at all levels (including `DEBUG`), and harden Backoffice document CRUD with path containment, atomic writes with rollback, generic errors, and audit logging.

**Independent Test**: Emit `DEBUG`/`INFO` logs with simulated queries, prompts, tokens, bcrypt hashes, emails, and phones in both services verifying zero leakage; inspect `ChatDebugMetadata` after a delegated `rules_rag` run verifying latency, scores, timeout risk, and guardrail fields are populated; trigger a document traversal path, a failing upload/edit, and a permanent delete verifying rollback, no orphan temp files, generic error text, and `admin_document_audit` emission.

### Implementation for User Story 5

- [X] T028 [US5] Expand the sanitizing loguru filter in `agent/src/dmai_agent/observability/logging_setup.py` to redact raw queries, full prompts, sensitive argument values, tokens, passwords, bcrypt hashes (`$2a$/$2b$/$2y$`), connection strings, emails, and phones at every log level including `DEBUG`.
- [X] T029 [P] [US5] Add a matching sanitizing loguru filter for tokens, secrets, queries, and PII and configure it in `discord/src/dmai_discord/main.py`.
- [X] T030 [US5] Propagate `latency_ms`, `queue_wait_ms`, `generation_ms`, `retrieval_scores`, `timeout_risk`, `guardrail_triggered`, `failure_type`, `guardrail_layer`, and `guardrail_reason` from `RulesRAGSubgraph` through `AgentWorkflow` into `ChatDebugMetadata` in `agent/src/dmai_agent/api/admin_chat.py` (depends on T003, T004, T021, T022).
- [X] T031 [US5] Harden `agent/src/dmai_agent/api/admin_documents.py` with: (a) strict `is_relative_to(manual_dir.resolve())` path containment before every read/write/delete, (b) atomic temp-file writes + `os.replace` with rollback and cleanup on chunking/indexing/MongoDB failure, (c) generic Spanish error messages without raw exception strings, and (d) permanent delete (disk, MongoDB, Qdrant) emitting `AdminDocumentAuditRecord` from `data-model.md` (`AdminDocumentAuditRecord.event`, `AdminDocumentAuditRecord.action`, `AdminDocumentAuditRecord.file_type`, `AdminDocumentAuditRecord.outcome`) via `loguru` (depends on T003).

**Checkpoint**: Structured telemetry is propagated cleanly, logs never leak sensitive payloads at any level, and document management is contained, atomic, generic-error-safe, and audited.

---

## Phase 8: User Story 6 - Suite de pruebas deterministas de seguridad del arnés (Priority: P3)

**Goal**: Provide a reproducible, 100% offline, deterministic pytest suite verifying every guardrail, auth rule, evidence invariant, tool control, human confirmation, log sanitization rule, and atomic document flow with zero external services.

**Independent Test**: Run `uv run pytest tests/unit/test_harness_security.py -v` in `agent/` and `uv run pytest tests/unit/test_agent_client_security.py -v` in `discord/` with no network/Ollama/Qdrant/MongoDB running and verify 100% pass rate.

### Implementation for User Story 6

- [X] T032 [P] [US6] Create `agent/tests/unit/test_harness_security.py` covering: `/agent/*` `401` and cross-owner `403`, fail-closed `Settings` validators (`JWT_SECRET`, `ADMIN_PASSWORD_HASH`, `AGENT_SERVICE_TOKEN`), `LoginRateLimiter` `429` + `Retry-After`, CORS restriction, strict `0.48` `effective_rules_rag_score_threshold`, `validate_and_merge_evidence` filtering/dedup/sort/cap, no arbitrary fallback in `MongoCsvTool`, `spell_formatter` escaping, `wrap_untrusted_data` nonce & marker neutralization, rewritten-query safety block, hybrid `verify_output` (block secrets/prompt leaks, redact PII, strip mixed-case `Fuentes:`), `tool_call_id` correlation & `invalid_arguments` fail-closed error, CSV filter column allowlist, `"cancelar"` pending confirmation precedence, invalid `session_key` rejection, `DEBUG`/`INFO` log redaction, `ChatDebugMetadata` propagation, and `admin_documents` path containment/atomic rollback/generic errors/audit log.
- [X] T033 [P] [US6] Create `discord/tests/unit/test_agent_client_security.py` covering outbound `X-Agent-Service-Token` header attachment, omission of `user_id` when `None` (never `"None"`), and Discord loguru sanitization of secrets/queries/PII.
- [ ] T034 [US6] Update existing unit tests in `agent/tests/unit/` only where required by the newly enforced `X-Agent-Service-Token` header, strict `0.48` rules threshold, or fail-closed startup secret validators (depends on T032).

**Checkpoint**: Offline deterministic security suite passes completely and protects all remediation invariants against regression.

---

## Phase 9: Polish & Cross-Cutting Concerns

**Purpose**: Final regression verification across both services and quickstart validation.

- [X] T035 Execute the offline security and regression suites (`uv run pytest tests/unit/ -v` in `agent/` and `uv run pytest tests/unit/ -v` in `discord/`) per `specs/007-harness-security-hardening/quickstart.md` and confirm 0 failures and 0 sensitive leaks in captured test logs.
- [X] T036 [P] Verify `agent/src/dmai_agent/api/app.py`, `agent/src/dmai_agent/config.py`, and `discord/src/dmai_discord/agent_client.py` contain zero hardcoded secrets, URLs, or placeholder defaults violating the constitution.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — blocks downstream phases using `build_harness_event`, `ChatDebugMetadata`, `prompt_isolation.py`, and `output_guard.py`.
- **Phase 3 (US1 - P1)**: Depends on Phase 2 (or Phase 1 for `config.py`). MVP critical path.
- **Phase 4 (US2 - P1)**: Depends on Phase 2 (`T003`). Can run in parallel with US1 after Phase 2.
- **Phase 5 (US3 - P1)**: Depends on Phase 2 (`T003`, `T005`, `T006`) and shares `subgraph.py` with US2 (`T014` before `T021`).
- **Phase 6 (US4 - P2)**: Depends on `T003`, `T022` (for `workflow.py` ordering), and `T015` (for `csv_mongo_tool.py`).
- **Phase 7 (US5 - P2)**: Depends on `T003`, `T004`, `T021`, `T022` for `admin_chat.py`; `logging_setup.py` and `admin_documents.py` can proceed in parallel.
- **Phase 8 (US6 - P3)**: Depends on implementation of US1–US5 for full green execution (tests can be authored in parallel earlier if desired).
- **Phase 9 (Polish)**: Depends on US6 completion.

### Parallel Opportunities

- Phase 2: `T004`, `T005`, `T006` run in parallel alongside `T003`.
- Phase 3 (US1): `T008` (`discord/config.py`) runs in parallel with `T007` (`agent/config.py`); `T011` runs in parallel with `T009`/`T010`.
- Phase 4 (US2): `T013`, `T015`, `T016` touch separate files and run in parallel.
- Phase 5 (US3): `T017` and `T018` run in parallel; `T019` and `T020` run in parallel.
- Phase 6 (US4): `T024` and `T027` touch separate persistence files and run in parallel with `T023`.
- Phase 7 (US5): `T028` and `T029` run in parallel.
- Phase 8 (US6): `T032` (`agent/`) and `T033` (`discord/`) run in parallel.

### Parallel Example: User Story 3

```text
T017 [US3] Complete wrap_untrusted_data in agent/src/dmai_agent/security/prompt_isolation.py
T018 [P] [US3] Complete verify_output in agent/src/dmai_agent/security/output_guard.py
```

After `T017`:
```text
T019 [US3] Update prompt builders in agent/src/dmai_agent/graph/prompts.py
T020 [P] [US3] Update prompt builders in agent/src/dmai_agent/graph/rules_rag/prompts.py
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (Setup) and Phase 2 (Foundational).
2. Complete Phase 3 (`US1`: service token auth, owner isolation, fail-closed startup, login rate limiting, restricted CORS).
3. Validate `US1` independently before moving forward.

### Incremental Delivery

1. Setup + Foundational → core security package & event taxonomy ready.
2. `US1` (P1) → access control & fail-closed startup secured.
3. `US2` (P1) → evidence invariants & strict `0.48` threshold enforced.
4. `US3` (P1) → prompt isolation & hybrid deterministic output guard active.
5. `US4` (P2) → tool tracing, filter allowlist, confirmation precedence & session key validation.
6. `US5` (P2) → log sanitization, debug telemetry propagation & atomic audited document CRUD.
7. `US6` (P3) + Polish → full offline deterministic security & regression suite green.

---

## Notes

- Tasks sharing the same file (e.g., `config.py`: `T007` then `T012`; `subgraph.py`: `T014` then `T021`; `workflow.py`: `T022` then `T026`; `csv_mongo_tool.py`: `T015` then `T025`) are intentionally ordered sequentially without `[P]` to avoid merge conflicts.
- Never commit real credentials, tokens, hashes, or private URIs during implementation or testing.
- Validate each phase with targeted `pytest` runs before proceeding when implementing incrementally.
