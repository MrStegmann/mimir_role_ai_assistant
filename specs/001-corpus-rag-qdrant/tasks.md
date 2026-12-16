---

description: "Task list for Preparación del Corpus e Infraestructura de Búsqueda Híbrida"
---

# Tasks: Preparación del Corpus e Infraestructura de Búsqueda Híbrida

**Input**: Design documents from `/specs/001-corpus-rag-qdrant/`
**Prerequisites**: `plan.md` (required), `spec.md` (required), `research.md`, `data-model.md`, `contracts/rag-corpus-contracts.md`, `quickstart.md`

**Tests**: Included per `plan.md` and `quickstart.md` (`pytest` + `pytest-asyncio` unit and integration suites).

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`US1`, `US2`, `US3`, `US4`)
- Include exact file paths in descriptions

## Path Conventions

- Repository root: `docker-compose.yml`, `.env.example`, `docs/manual/`
- Python package (`uv`): `agent/pyproject.toml`, `agent/src/dmai_agent/`, `agent/tests/`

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

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately.
- **Foundational (Phase 2)**: Depends on Setup completion (`T001`–`T004`) — BLOCKS all user stories.
- **User Story 1 (Phase 3, P1)**: Depends on Foundational (`T005`–`T007`).
- **User Story 2 (Phase 4, P1)**: Depends on Foundational (`T005`–`T007`) and integrates into US1 `chunkers.py` (`T013` depends on `T010`, `T012`).
- **User Story 3 (Phase 5, P2)**: Depends on Foundational (`T005`–`T007`); uses `ChunkUnit`/`ChunkPayload` contracts from US1/US2.
- **User Story 4 (Phase 6, P2)**: Depends on US1/US2 (`chunkers.py`, `metadata.py`) and US3 (`QdrantCorpusStore`, `EmbeddingProvider`).
- **Polish (Phase 7)**: Depends on all user stories being complete.
