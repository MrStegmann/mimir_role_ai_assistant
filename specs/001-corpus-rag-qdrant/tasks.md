---

description: "Task list for Preparación del Corpus, Catálogos CSV, Infraestructura de Búsqueda Híbrida y Separación MongoDB por Dominio"
---

# Tasks: Preparación del Corpus, Catálogos CSV, Infraestructura de Búsqueda Híbrida y Separación MongoDB por Dominio

**Input**: Design documents from `/specs/001-corpus-rag-qdrant/`
**Prerequisites**: `plan.md` (required), `spec.md` (required), `research.md`, `data-model.md`, `contracts/rag-corpus-contracts.md`, `quickstart.md`

**Tests**: Included per `plan.md` and `quickstart.md` (`pytest` + `pytest-asyncio` unit and integration suites in `agent/` and `discord/`).

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`US1`, `US2`, `US3`, `US4`, `US5`)
- Include exact file paths in descriptions

## Path Conventions

- Repository root: `docker-compose.yml`, `.env.example`, `docs/manual/`, `scripts/`
- Agent package (`uv`): `agent/pyproject.toml`, `agent/src/dmai_agent/`, `agent/tests/`
- Discord package (`uv`): `discord/pyproject.toml`, `discord/src/dmai_discord/`, `discord/tests/`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Initialize project structure, Python dependencies (`uv`), URI-based external storage configuration, and environment template without TinyDB.

- [X] T001 Create directory structure (`agent/src/dmai_agent/rag/`, `agent/tests/unit/`, `agent/tests/integration/`) per `plan.md`
- [X] T002 Update Python 3.11+ package dependencies (`markdown-it-py`, `pydantic`, `pydantic-settings`, `qdrant-client`, `motor`, `pymongo`, `torch`, `transformers`, `loguru`, removing `tinydb`; dev: `pytest`, `pytest-asyncio`) in `agent/pyproject.toml`
- [X] T003 [P] Configure `docker-compose.yml` to inject `QDRANT_URI`, `QDRANT_API`, and `MONGO_URI` via environment without mandatory local `qdrant` or `mongodb` containers
- [X] T004 [P] Update sanitized environment variables template (`QDRANT_URI`, `QDRANT_API`, `QDRANT_COLLECTION`, `MONGO_URI`, `MONGODB_DB`, `MANUAL_DIR`, `EMBEDDING_MODEL_NAME`, `EMBEDDING_DEVICE`, `CHUNK_MAX_CHARS`, `RAG_TOP_K`, `RAG_SCORE_THRESHOLD`, `QDRANT_UPSERT_BATCH_SIZE`, removing `TINYDB_PATH`) in `.env.example`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core configuration, Pydantic v2 data contracts, logging setup, and shared test fixtures that all user stories depend on.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T005 Implement `Settings` (`pydantic-settings`) in `agent/src/dmai_agent/config.py` and package marker in `agent/src/dmai_agent/__init__.py` enforcing `data-model.md` constraints (`Settings.qdrant_uri`, `Settings.qdrant_api`, `Settings.qdrant_collection`) and matching `contracts/rag-corpus-contracts.md` (`mongo_uri`, `mongodb_db`, `manual_dir`, `embedding_model_name`, `embedding_device`, `chunk_max_chars`, `rag_top_k`, `rag_score_threshold`, `qdrant_upsert_batch_size`, without `tinydb_path`)
- [X] T006 [P] Implement Pydantic v2 schemas in `agent/src/dmai_agent/rag/schemas.py`: `TipoContenido`, `CategoriaDominio`, `ChunkPayload` (per `data-model.md`: `ChunkPayload.doc_id`, `ChunkPayload.tipo`, `ChunkPayload.categoria`, `ChunkPayload.nivel_rango`, `ChunkPayload.fuente`), `ChunkUnit` (per `data-model.md`: `ChunkUnit.chunk_id`, `ChunkUnit.chunk_index`, `ChunkUnit.text`, `ChunkUnit.payload`), `SearchFilter` (per `data-model.md`: `SearchFilter.tipo`, `SearchFilter.categoria`, `SearchFilter.doc_id`), `SearchResult` (per `data-model.md`: `SearchResult.chunk_id`, `SearchResult.text`, `SearchResult.score`, `SearchResult.payload`), and `DocumentRecord` (per `data-model.md`: `DocumentRecord.doc_id`, `DocumentRecord.filename`, `DocumentRecord.file_type`, `DocumentRecord.status`, `DocumentRecord.chunk_count`, `DocumentRecord.updated_at`, `DocumentRecord.error_message`)
- [X] T007 [P] Configure `loguru` structured logging helper in `agent/src/dmai_agent/rag/__init__.py` and shared pytest fixtures (temp paths, deterministic fake `EmbeddingProvider`, in-memory Qdrant client, fake MongoDB collection) in `agent/tests/conftest.py`

**Checkpoint**: Foundation ready — user story implementation can now begin.

---

## Phase 3: User Story 1 - Segmentación Estructural del Manual en Unidades Lógicas Completas (Priority: P1) 🎯 MVP

**Goal**: Segment all `.md`, `.txt`, and `.csv` files in `docs/manual/` into complete, self-contained logical units without splitting Markdown tables, stat blocks, or CSV rows.

**Independent Test**: Run `test_chunkers_markdown.py` and `test_chunkers_csv.py` (including real `docs/manual/` files) and verify 0 split tables/stat blocks and 0 truncated/mixed CSV rows.

### Tests for User Story 1

- [X] T008 [P] [US1] Write unit tests for Markdown (`.md`) and plain-text (`.txt`) structural chunking (heading hierarchy context, paragraph fallback for `.txt` without headings, intact GFM tables and fenced stat blocks, oversized prose-only paragraph splitting, empty sections, and real `docs/manual/*.md` verification) in `agent/tests/unit/test_chunkers_markdown.py`
- [X] T009 [P] [US1] Write unit tests for CSV structural chunking (UTF-8 Spanish text, quoted commas, multiline fields, key-value formatting, empty row skipping, and real `docs/manual/*.csv` verification) in `agent/tests/unit/test_chunkers_csv.py`

### Implementation for User Story 1

- [X] T010 [US1] Implement `normalize_doc_id`, `chunk_markdown_file` (handling `.md` and `.txt` files using `markdown-it-py` with GFM `table` enabled, paragraph fallback when no headings exist, and paragraph-boundary splitting only for oversized prose-only sections), `chunk_csv_file` (using `csv.DictReader` UTF-8), and `chunk_manual_directory` (processing `.md`, `.txt`, and `.csv` files) in `agent/src/dmai_agent/rag/chunkers.py` (constructing `ChunkUnit` with deterministic UUIDv5 `ChunkUnit.chunk_id`, sequential `ChunkUnit.chunk_index`, and normalized `ChunkUnit.text` per `data-model.md`)

**Checkpoint**: User Story 1 is independently functional and testable against `docs/manual/`.

---

## Phase 4: User Story 2 - Etiquetado y Validación Uniforme de Metadatos (Priority: P1)

**Goal**: Assign and strictly validate the 5-field metadata contract (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`) on 100% of extracted units before vectorization.

**Independent Test**: Run `test_payload_validation.py` over generated units from `docs/manual/` and invalid payloads, verifying 100% compliance and `ValidationError` rejection for empty fields or invalid `tipo`.

### Tests for User Story 2

- [X] T011 [P] [US2] Write unit tests for deterministic `tipo`/`categoria`/`nivel_rango`/`fuente` assignment, `"general"` fallbacks, `docs/manual/` 100% coverage, and `ValidationError` on empty fields or invalid `tipo` in `agent/tests/unit/test_payload_validation.py`

### Implementation for User Story 2

- [X] T012 [US2] Implement deterministic metadata inference (`infer_tipo`, `infer_categoria` controlled vocabulary with `"general"` fallback, `infer_nivel_rango`, `format_fuente`) and strict pre-indexing validation in `agent/src/dmai_agent/rag/metadata.py` (enforcing `data-model.md`: `ChunkPayload.doc_id`, `ChunkPayload.tipo`, `ChunkPayload.categoria`, `ChunkPayload.nivel_rango`, `ChunkPayload.fuente`)
- [X] T013 [US2] Wire `metadata.py` inference and `ChunkPayload` validation across `.md`, `.txt`, and `.csv` chunking (`chunk_markdown_file` and `chunk_csv_file`) in `agent/src/dmai_agent/rag/chunkers.py` (populating `ChunkUnit.payload` per `data-model.md`)

**Checkpoint**: User Stories 1 AND 2 both work independently; every chunk produced from `docs/manual/` carries a validated `ChunkPayload`.

---

## Phase 5: User Story 3 - Búsqueda Híbrida (Semántica y Léxica) con Filtros de Metadatos (Priority: P2)

**Goal**: Initialize an idempotent Qdrant collection via `QDRANT_URI` with dense + sparse vectors (`BAAI/bge-m3`), payload indexes (`doc_id`, `tipo`, `categoria`), RRF hybrid search, optional metadata filters, and configurable `score_threshold`.

**Independent Test**: Run `test_qdrant_collection.py` and `test_hybrid_retriever.py` to verify idempotent collection/index setup, sub-second (`< 1 s`) RRF dense+sparse retrieval, metadata filtering, and empty list + `loguru` score tracing when no chunk passes `score_threshold`.

### Tests for User Story 3

- [X] T014 [P] [US3] Write integration tests for idempotent Qdrant collection initialization (`dense` + `sparse` vectors) and payload indexes (`doc_id`, `tipo`, `categoria`) preserving existing data in `agent/tests/integration/test_qdrant_collection.py`
- [X] T015 [P] [US3] Write integration tests for hybrid RRF search (conceptual and exact-term queries), sub-second (`< 1 s`) query latency after embedding readiness, optional `SearchFilter` (`SearchFilter.tipo`, `SearchFilter.categoria`, `SearchFilter.doc_id` per `data-model.md`), and `score_threshold` behavior (returning `[]` and logging evaluated scores) in `agent/tests/integration/test_hybrid_retriever.py`

### Implementation for User Story 3

- [X] T016 [P] [US3] Implement `HybridEmbedding`, `EmbeddingProvider` protocol, and local `BgeM3EmbeddingProvider` using PyTorch + `transformers` (`BAAI/bge-m3` dense L2-normalized + sparse lexical weights) in `agent/src/dmai_agent/rag/embeddings.py`
- [X] T017 [US3] Implement `build_qdrant_client` (`QDRANT_URI`, `QDRANT_API`, `check_compatibility=False`) and `QdrantCorpusStore` (`ensure_collection`, `delete_by_doc_id`, `upsert_chunks` storing `text` + `ChunkPayload` fields) in `agent/src/dmai_agent/rag/qdrant_store.py` (configuring `"dense"` 1024 cosine, `"sparse"` `Modifier.NONE`, and `KEYWORD` payload indexes for `doc_id`, `tipo`, `categoria` per `data-model.md` Section 3)
- [X] T018 [US3] Implement `HybridRetriever.search` using `qdrant_client.query_points` with `Prefetch` (`dense` + `sparse`), `FusionQuery(Fusion.RRF)`, `SearchFilter` (`SearchFilter.tipo`, `SearchFilter.categoria`, `SearchFilter.doc_id` per `data-model.md`), `score_threshold` filtering, and structured `loguru` score tracing in `agent/src/dmai_agent/rag/retriever.py` (returning `SearchResult` with `SearchResult.chunk_id`, `SearchResult.text`, `SearchResult.score`, and `SearchResult.payload` per `data-model.md`)

**Checkpoint**: User Story 3 is independently functional and testable with Qdrant (`:memory:` in tests or remote `QDRANT_URI`).

---

## Phase 6: User Story 4 - Sincronización Atómica por Documento entre Índice Vectorial y Registro de Documentos (Priority: P2)

**Goal**: Synchronize `reindex_document` and `delete_document` by `doc_id` across Qdrant (via `QDRANT_URI`) and MongoDB `documents` collection (via `MONGO_URI` and `MONGODB_DB`), recording `indexed` or `error` status without TinyDB.

**Independent Test**: Run `test_sync_service.py` covering initial index, reindex (verifying 0 duplicate/orphan points), delete (verifying removal from both Qdrant and MongoDB `documents`), and simulated batch-upsert failure recording `status="error"`.

### Tests for User Story 4

- [X] T019 [P] [US4] Update unit tests for MongoDB-backed `DocumentRegistry` (`uq_doc_id` index, upsert/get/list/delete) and `CorpusSyncService` (`reindex_document`, `delete_document`, no-op delete on absent `doc_id`, and simulated failure setting `status="error"`) in `agent/tests/unit/test_sync_service.py` and `agent/tests/unit/test_ingest_cli.py`

### Implementation for User Story 4

- [X] T020 [P] [US4] Refactor `DocumentRegistry` to use MongoDB `documents` collection via `motor` (`MONGO_URI` and `MONGODB_DB`, removing TinyDB) with `ensure_indexes`, `upsert_record`, `delete_record`, `get_record`, and `list_records` in `agent/src/dmai_agent/rag/document_registry.py` (persisting `DocumentRecord.doc_id`, `DocumentRecord.filename`, `DocumentRecord.file_type`, `DocumentRecord.status`, `DocumentRecord.chunk_count`, `DocumentRecord.updated_at`, `DocumentRecord.error_message` per `data-model.md`)
- [X] T021 [US4] Update `CorpusSyncService` (`reindex_document` deleting prior `doc_id` points, embedding, batch-upserting, and recording `indexed`/`error` in MongoDB `DocumentRegistry`; `delete_document` removing Qdrant points and MongoDB `documents` record) in `agent/src/dmai_agent/rag/sync_service.py`
- [X] T022 [US4] Update CLI entrypoint in `agent/src/dmai_agent/rag/ingest.py` to initialize MongoDB `DocumentRegistry` via `MONGO_URI` / `MONGODB_DB` and Qdrant via `QDRANT_URI` / `QDRANT_API`, supporting `--manual-dir` (or automatic `MANUAL_DIR` resolution) and `--query` / `--tipo` / `--categoria` / `--doc-id`

**Checkpoint**: All 4 user stories are independently functional and synchronized across Qdrant and MongoDB via URI.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Final exports, full test suite verification, and end-to-end `quickstart.md` validation.

- [X] T023 [P] Export public RAG symbols (`chunk_manual_directory`, `BgeM3EmbeddingProvider`, `QdrantCorpusStore`, `HybridRetriever`, `DocumentRegistry`, `CorpusSyncService`, schemas) in `agent/src/dmai_agent/rag/__init__.py`
- [X] T024 Run full `uv run pytest -v` suite in `agent/` after removing TinyDB and validate `quickstart.md` end-to-end (including sub-second `< 1 s` hybrid search latency after embedding load) against `QDRANT_URI` and `MONGO_URI`

---

## Phase 8: Subsection Coalescing & Corpus Re-ingestion (2026-12-17)

**Purpose**: Ensure consecutive small `###`/`####` subsections under the same `##` parent coalesce into a single `ChunkUnit` up to `CHUNK_MAX_CHARS` (FR-001).

- [X] T025 [P] [US1] Add unit tests verifying consecutive small `###` subsections under a `##` parent coalesce into one `ChunkUnit` when combined length `<= CHUNK_MAX_CHARS` (including `gu_a_oficial_para_usuarios_de_sombras_v1_0.md` Section 3) in `agent/tests/unit/test_chunkers_markdown.py`
- [X] T026 [US1] Implement consecutive child-subsection coalescing under parent `##` headings up to `max_chars` in `agent/src/dmai_agent/rag/chunkers.py`
- [ ] T027 [US1] Run `uv run pytest agent/tests/unit/test_chunkers_markdown.py` and re-ingest `docs/manual/` into Qdrant so updated cohesive chunks are indexed

---

## Phase 9: User Story 5 - Separación Estructural de MongoDB por Dominio (`dmai_agent` vs. `dmai_discord`) (Priority: P1)

**Goal**: Separate MongoDB persistence within cluster `dmai-db` into two isolated logical databases (`dmai_agent` via `MONGODB_AGENT_DB` for `api-agent`, and `dmai_discord` via `MONGODB_DISCORD_DB` for `discord-bot`), with anti-collision config validation, guild/DM discrimination in `dmai_discord`, and zero migration from the legacy `dmai_characters` / `dmai-characters` database.

**Independent Test**: Run `agent/tests/unit/test_mongodb_domain_config.py`, `discord/tests/unit/test_discord_domain_config.py`, `discord/tests/unit/test_history_store.py`, and `discord/tests/unit/test_thread_store.py`; confirm `0` cross-domain collection references and that setting `MONGODB_AGENT_DB == MONGODB_DISCORD_DB` raises `ValueError` on startup.

### Environment & Configuration Setup for User Story 5

- [X] T028 [P] [US5] Replace `MONGODB_DB=dmai_characters` with `MONGODB_AGENT_DB=dmai_agent` and `MONGODB_DISCORD_DB=dmai_discord` (sanitized, without legacy DB reference) in `.env.example`
- [X] T029 [P] [US5] Update `docker-compose.yml` to inject `MONGODB_AGENT_DB=${MONGODB_AGENT_DB:-dmai_agent}` into `api-agent` and `MONGODB_DISCORD_DB=${MONGODB_DISCORD_DB:-dmai_discord}` into `discord-bot` (removing `MONGODB_DB`) in `docker-compose.yml`

### Tests for User Story 5

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T030 [P] [US5] Create unit tests for `Settings.mongodb_agent_db` default (`"dmai_agent"`), whitespace stripping, empty-value rejection, and anti-collision `ValueError` when `MONGODB_AGENT_DB` matches `MONGODB_DISCORD_DB` in `agent/tests/unit/test_mongodb_domain_config.py`
- [X] T031 [P] [US5] Create unit tests for `DiscordBotSettings.MONGODB_DISCORD_DB` default (`"dmai_discord"`), whitespace stripping, empty-value rejection, and anti-collision `ValueError` when `MONGODB_DISCORD_DB` matches `MONGODB_AGENT_DB` in `discord/tests/unit/test_discord_domain_config.py`
- [X] T032 [P] [US5] Update unit tests for `SessionMessageRecord` and `SessionHistoryStore` verifying `scope` (`"guild"` / `"dm"`), `guild_id` coherence rules, isolated queries by `(scope, guild_id, session_key)`, and index `idx_discord_history_scope_guild_session_created` in `discord/tests/unit/test_history_store.py`
- [X] T033 [P] [US5] Update unit tests for `ThreadSessionStore` verifying composite index `idx_guild_owner_threads` (`(guild_id, owner_user_id)`) and required `guild_id` in `discord/tests/unit/test_thread_store.py`

### Implementation — Agent Domain (`dmai_agent`)

- [X] T034 [US5] Update `Settings` in `agent/src/dmai_agent/config.py` to define `mongodb_agent_db` (`MONGODB_AGENT_DB`, default `"dmai_agent"`, non-empty) and optional `mongodb_discord_db` (`MONGODB_DISCORD_DB`) with anti-collision `@model_validator` rejecting identical DB names per `contracts/rag-corpus-contracts.md`
- [X] T035 [P] [US5] Replace `"dmai_characters"` fallback default with `"dmai_agent"` (or required `db_name`) in `agent/src/dmai_agent/persistence/admin_store.py`, `agent/src/dmai_agent/persistence/csv_catalog_store.py`, `agent/src/dmai_agent/persistence/telemetry_store.py`, and `agent/src/dmai_agent/rag/document_registry.py`
- [X] T036 [US5] Wire `settings.mongodb_agent_db` into all `api-agent` store initializations (`MongoPersistenceService`, `AdminStore`, `DocumentRegistry`, `CsvCatalogStore`, `TelemetryStore`) in `agent/src/dmai_agent/api/app.py` and `agent/src/dmai_agent/rag/ingest.py` (depends on T034, T035)

### Implementation — Discord Domain (`dmai_discord`)

- [X] T037 [US5] Update `DiscordBotSettings` in `discord/src/dmai_discord/config.py` to define `MONGODB_DISCORD_DB` (default `"dmai_discord"`, non-empty) and optional `MONGODB_AGENT_DB` with anti-collision `@model_validator` rejecting identical DB names per `contracts/rag-corpus-contracts.md`
- [X] T038 [P] [US5] Update `BotConfigStore` error messages to reference `MONGODB_DISCORD_DB` and keep `uq_guild_id` unique index on `discord_bot_config` enforcing `BotConfigRecord.guild_id` (`data-model.md`) in `discord/src/dmai_discord/config_store.py`
- [X] T039 [P] [US5] Update `ThreadSessionStore` in `discord/src/dmai_discord/thread_store.py` to reference `MONGODB_DISCORD_DB` and add composite index `idx_guild_owner_threads` on `(guild_id, owner_user_id)` enforcing `ThreadSessionRecord.guild_id` and `ThreadSessionRecord.owner_user_id` (`data-model.md`)
- [X] T040 [US5] Update `SessionMessageRecord` and `SessionHistoryStore` in `discord/src/dmai_discord/history_store.py` to add `SessionMessageRecord.scope` and `SessionMessageRecord.guild_id` (`data-model.md`) with validation (`"guild"` requires `guild_id > 0` and `discord:thread:<id>`; `"dm"` requires `guild_id=None` and `discord:dm:<id>`), create index `idx_discord_history_scope_guild_session_created`, and require `scope`/`guild_id` filtering in `get_recent_messages` and `append_exchange`
- [X] T041 [US5] Wire `cfg.mongodb_discord_db` into `ThreadSessionStore`, `BotConfigStore`, and `SessionHistoryStore` in `discord/src/dmai_discord/main.py` (depends on T037, T038, T039, T040)
- [X] T042 [US5] Update all `history_store.get_recent_messages` and `history_store.append_exchange` call sites in `discord/src/dmai_discord/bot.py` to pass explicit `scope="guild"` with `guild_id=<guild.id>` for server threads and `scope="dm"` with `guild_id=None` for DMs, and replace `settings.mongodb_db` with `settings.mongodb_discord_db` (depends on T040, T041)

**Checkpoint**: User Story 5 is complete and independently testable; `api-agent` targets only `dmai_agent` and `discord-bot` targets only `dmai_discord` with strict guild/DM isolation and zero migration of legacy DB.

---

## Phase 10: Polish & Domain Separation Validation

**Purpose**: Final cross-service verification against `quickstart.md` and constitution quality gates.

- [X] T043 [P] Run pre-ingestion manual validation script `uv run --project agent python scripts/validate_manuals.py` and confirm exit code `0`
- [X] T044 [P] Run full test suites `uv run --project agent pytest -v` and `uv run --project discord pytest -v` and fix any regressions caused by `MONGODB_AGENT_DB` / `MONGODB_DISCORD_DB` or `scope` / `guild_id` changes
- [ ] T045 Verify clean initialization against `dmai_agent` and `dmai_discord` per `specs/001-corpus-rag-qdrant/quickstart.md` (0 `discord_*` collections in `dmai_agent`, 0 agent collections in `dmai_discord`, expected indexes present, negative anti-collision startup test fails with `ValueError`, legacy `dmai_characters` / `dmai-characters` untouched)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Complete (`T001`–`T004`).
- **Foundational (Phase 2)**: Complete (`T005`–`T007`).
- **User Story 1 (Phase 3, P1)**: Complete (`T008`–`T010`).
- **User Story 2 (Phase 4, P1)**: Complete (`T011`–`T013`).
- **User Story 3 (Phase 5, P2)**: Complete (`T014`–`T018`).
- **User Story 4 (Phase 6, P2)**: Complete (`T019`–`T022`).
- **Polish (Phase 7)**: Complete (`T023`–`T024`).
- **Subsection Coalescing (Phase 8)**: `T025`–`T026` complete; `T027` pending (can run alongside or after Phase 9).
- **User Story 5 (Phase 9, P1)**: Independent of `T027`; `.env.example`, `docker-compose.yml`, and tests (`T028`–`T033`) can start immediately in parallel.
  - Agent domain chain: `T034` + `T035` → `T036`.
  - Discord domain chain: `T037` + `T038` + `T039` + `T040` → `T041` → `T042`.
- **Polish & Validation (Phase 10)**: Depends on Phase 9 (`T028`–`T042`) completion.

### Parallel Opportunities (Phase 9)

```bash
# Config files & tests in parallel:
T028: .env.example
T029: docker-compose.yml
T030: agent/tests/unit/test_mongodb_domain_config.py
T031: discord/tests/unit/test_discord_domain_config.py
T032: discord/tests/unit/test_history_store.py
T033: discord/tests/unit/test_thread_store.py

# Independent store updates in parallel (after config/tests):
T035: agent persistence defaults (admin_store, csv_catalog_store, telemetry_store, document_registry)
T038: discord/src/dmai_discord/config_store.py
T039: discord/src/dmai_discord/thread_store.py
```

---

## Implementation Strategy

### Incremental Delivery for Remaining Work

1. Execute **Phase 9 (US5)** to isolate MongoDB into `dmai_agent` and `dmai_discord` with strict anti-collision validation and `scope`/`guild_id` discrimination.
2. Execute **Phase 8 (`T027`)** to verify coalesced chunks and re-ingest `docs/manual/` cleanly into Qdrant and `dmai_agent`.
3. Execute **Phase 10 (`T043`–`T045`)** to run `validate_manuals.py`, full `pytest` suites in both `agent/` and `discord/`, and verify `quickstart.md` isolation checks.

### MVP Scope

- Core RAG/corpus pipeline (US1–US4) is already implemented and tested.
- For the newly added **MongoDB Domain Separation (US5)**, the MVP is `T028`–`T042` verified by `T044`–`T045` (clean isolated initialization of `dmai_agent` and `dmai_discord` without touching the legacy database).

---

## Phase 11: Convergence

**Purpose**: Close newly detected gaps outside existing pending Phases 8–10 (`T027`–`T045`).

- [X] T046 Update the frontmatter `content_hash` in `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md` to match the computed SHA-256 (`sha256:b6712bbeb652d04563aaa77bbbc16ee98f7ae488e5277bb05ebc5e4175acfb94`) and verify `scripts/validate_manuals.py` exits with `0` per FR-010, SC-001 (contradicts)
- [X] T047 Amend `.specify/memory/constitution.md` to v4.1.0 replacing singular `MONGODB_DB` references with `MONGODB_AGENT_DB` (`dmai_agent`) and `MONGODB_DISCORD_DB` (`dmai_discord`) per plan: Constitution Check (contradicts)

