---

description: "Task list for Backoffice Web de Administración y Chat (004-backoffice-admin-chat)"
---

# Tasks: Backoffice Web de Administración y Chat

**Input**: Design documents from `/specs/004-backoffice-admin-chat/`  
**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml), [quickstart.md](quickstart.md)

**Tests**: Included per Constitution Principle V (`pytest` + `pytest-asyncio` for backend auth, MongoDB persistence via URI, CRUD, and RAG chat; Vitest/build verification for frontend).

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`)
- Every task includes exact file paths

## Path Conventions

- **Backend**: `agent/src/dmai_agent/` and `agent/tests/`
- **Frontend**: `backoffice/src/`
- **Infra / Env**: `docker-compose.yml`, `.env.example`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Dependencies without TinyDB, sanitized environment configuration, frontend scaffolding, and Docker Compose wiring.

- [X] T001 Ensure `pyjwt`, `pwdlib[bcrypt]`, `python-multipart`, `motor`, and `pymongo` are configured and `tinydb` is removed in `agent/pyproject.toml`, then sync environment via `uv sync`
- [X] T002 [P] Configure sanitized `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, `JWT_SECRET`, `JWT_EXPIRE_MINUTES`, `COOKIE_SECURE`, `BACKOFFICE_CORS_ORIGINS`, `MONGO_URI`, `MONGODB_DB`, `QDRANT_URI`, and `LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct` (removing `TINYDB_PATH` and any insecure hardcoded default secrets) in `.env.example` and `agent/src/dmai_agent/config.py`
- [X] T003 [P] Initialize React 18 + TypeScript + Vite + Tailwind CSS project (`backoffice/package.json`, `backoffice/tsconfig.json`, `backoffice/vite.config.ts`, `backoffice/index.html`, `backoffice/src/main.tsx`, `backoffice/src/index.css`) with `@tanstack/react-query`, `react-router-dom`, `lucide-react`, `react-markdown`, `@uiw/react-codemirror`, `@codemirror/lang-markdown`, and `/admin` dev proxy to `http://localhost:8000`
- [X] T004 [P] Create `backoffice/Dockerfile` and `backoffice/nginx.conf` (proxy `/admin` to `http://api-agent:8000` and SPA fallback) and update `docker-compose.yml` to run `backoffice-web` and mount `./docs/manual:/app/docs/manual` in read-write mode for `api-agent` without `./data:/app/data` TinyDB volume mounts

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core MongoDB persistence via URI, shared schemas, typed HTTP client, and FastAPI router/middleware wiring required before any user story.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T005 Refactor `AdminStore` into an async MongoDB repository (`motor` via `MONGO_URI` and `MONGODB_DB` over `users`, `sessions`, and `messages` collections with `ensure_indexes`, removing TinyDB) in `agent/src/dmai_agent/persistence/admin_store.py`
- [X] T006 [P] Define Pydantic v2 schemas (`extra="forbid"`) matching `contracts/openapi.yaml` (`LoginRequest`, `AuthStatusResponse`, `DocumentSummary`, `DocumentDetailResponse`, `DocumentUpdateRequest`, `AdminSession`, `CreateSessionRequest`, `RenameSessionRequest`, `RetrievedChunkDebug`, `ChatDebugMetadata`, `AdminChatMessage`, `AdminChatRequest`, `AdminChatResponse`) in `agent/src/dmai_agent/api/schemas.py`
- [X] T007 [P] Create typed `fetch` API client with `credentials: "include"` and automatic redirect to `/login` on `401` in `backoffice/src/api/client.ts`
- [X] T008 Wire `CORSMiddleware` (`allow_credentials=True`, `BACKOFFICE_CORS_ORIGINS`), MongoDB-backed `AdminStore`, MongoDB-backed `DocumentRegistry` + `CorpusSyncService`, and `/admin/*` routers into FastAPI lifespan and app factory in `agent/src/dmai_agent/api/app.py`

**Checkpoint**: Foundation ready — user story implementation can now begin in parallel.

---

## Phase 3: User Story 1 - Autenticación Estricta de Administrador Único (Priority: P1) 🎯 MVP

**Goal**: Protect all Backoffice web routes and `/admin/*` API endpoints with single-admin authentication via `PyJWT` + `pwdlib[bcrypt]` and an `HttpOnly` cookie (`dmai_admin_session`), storing and verifying credentials in MongoDB `users` via `MONGO_URI`.

**Independent Test**: Attempt to access `/documents`, `/chat`, and `/admin/*` without a session (expect `401` and redirect to `/login` in <1 s), log in with invalid credentials (expect `401` with generic error), log in with valid credentials persisted in MongoDB `users` (expect `dmai_admin_session` cookie and access), and log out or expire session (expect redirect to `/login`).

### Tests for User Story 1

- [X] T009 [P] [US1] Update unit and integration tests for `AdminAuthService` against MongoDB `users` (`AdminStore`), `get_current_admin`, `HttpOnly` cookie flags, expiration, and `/admin/auth/*` + `401` route protection in `agent/tests/unit/test_admin_auth.py` and `agent/tests/integration/test_admin_api.py`

### Implementation for User Story 1

- [X] T010 [US1] Update `AdminAuthService` (verifying `pwdlib[bcrypt]` hashes, issuing/validating `HS256` JWTs, and syncing/reading `data-model.md` `AdminUser.username`, `AdminUser.password_hash`, and `AdminUser.updated_at` in MongoDB `users` collection via `AdminStore`), `get_current_admin` dependency, and `/admin/auth/login`, `/admin/auth/logout`, `/admin/auth/me` endpoints setting `dmai_admin_session` cookie in `agent/src/dmai_agent/api/admin_auth.py`
- [X] T011 [P] [US1] Implement frontend auth API functions (`login`, `logout`, `getMe`) in `backoffice/src/api/auth.ts`
- [X] T012 [P] [US1] Implement `AuthProvider` and `ProtectedRoute` in `backoffice/src/components/ProtectedRoute.tsx` and `LoginPage` in `backoffice/src/pages/LoginPage.tsx`
- [X] T013 [US1] Implement `Layout` navigation bar (`Manuales`, `Chat de pruebas`, `Cerrar sesión`) in `backoffice/src/components/Layout.tsx` and configure routes (`/login`, `/documents`, `/chat`, fallback redirect) in `backoffice/src/App.tsx`

**Checkpoint**: User Story 1 is independently functional and testable (MVP security gate backed by MongoDB `users`).

---

## Phase 4: User Story 2 - Gestión de Archivos del Manual y Sincronización de Conocimiento (Priority: P2)

**Goal**: List manual documents with sync status from MongoDB `documents`, upload `.md`/`.txt`/`.csv` files (<= 5 MB, rejecting duplicates with `409`), edit content in a browser CodeMirror/Markdown preview editor with unsaved-changes warning, reindex atomically into Qdrant (`QDRANT_URI`), and delete with modal confirmation.

**Independent Test**: Load `/documents`, upload a valid `.md` or `.txt` file (verify `indexed` status in MongoDB `documents` and `chunk_count > 0`), verify `.pdf` (`400`), `> 5 MB` (`413`), and duplicate filename (`409`) rejections, edit and save with preview + dirty-state check (verify zero duplicate vectors in Qdrant), and delete with modal confirmation (verify 0 residual file, MongoDB `documents` record, or Qdrant points).

### Tests for User Story 2

- [X] T014 [P] [US2] Update unit and integration tests for `.md`/`.txt`/`.csv` upload validation (5 MB limit, UTF-8, path-traversal sanitization, `409 Conflict` duplicates), `.txt` chunking, atomic reindex without duplicate Qdrant points, error status preservation in MongoDB `documents`, and full deletion cleanup in `agent/tests/unit/test_admin_documents.py` and `agent/tests/integration/test_admin_api.py`

### Implementation for User Story 2

- [X] T015 [P] [US2] Extend `DocumentRecord.file_type` in `agent/src/dmai_agent/rag/schemas.py` and `CorpusSyncService.reindex_document` in `agent/src/dmai_agent/rag/sync_service.py` to support `Literal["md", "txt", "csv"]` (implementing `data-model.md` `DocumentRecord.doc_id`, `DocumentRecord.filename`, `DocumentRecord.file_type`, `DocumentRecord.status`, `DocumentRecord.chunk_count`, `DocumentRecord.updated_at`, `DocumentRecord.error_message`)
- [X] T016 [P] [US2] Add `.txt` structural/paragraph chunking in `agent/src/dmai_agent/rag/chunkers.py` and include `.txt` files during directory ingestion in `agent/src/dmai_agent/rag/ingest.py`
- [X] T017 [US2] Implement `/admin/documents`, `/admin/documents/upload`, and `/admin/documents/{doc_id}` (`GET`, `PUT`, `DELETE`) with filename sanitization, 5 MB limit (`413`), extension/UTF-8 check (`400`), duplicate rejection (`409`), and `CorpusSyncService` sync/delete in `agent/src/dmai_agent/api/admin_documents.py`
- [X] T018 [P] [US2] Implement frontend documents API functions (`listDocuments`, `uploadDocument`, `getDocument`, `updateDocument`, `deleteDocument`) in `backoffice/src/api/documents.ts`
- [X] T019 [P] [US2] Create `ConfirmModal` in `backoffice/src/components/ConfirmModal.tsx` and `DocumentEditorModal` (`@uiw/react-codemirror` + `react-markdown` preview toggle + unsaved-changes guard) in `backoffice/src/components/DocumentEditorModal.tsx`
- [X] T020 [US2] Implement `DocumentsPage` (document status table, drag-and-drop/file upload with client-side `.md`/`.txt`/`.csv` and 5 MB validation, edit modal trigger, and delete confirmation) in `backoffice/src/pages/DocumentsPage.tsx`

**Checkpoint**: User Stories 1 and 2 both work independently.

---

## Phase 5: User Story 3 - Interfaz de Chat de Pruebas y Barra Lateral de Sesiones (Priority: P3)

**Goal**: Provide a split chat view with a left sidebar listing persistent MongoDB sessions (create, `...` context menu to rename/delete), executing queries through `AgentWorkflow` (`Qwen/Qwen2.5-0.5B-Instruct`) with identical zero-invention guardrails, and displaying expandable RAG debug metadata.

**Independent Test**: Navigate to `/chat`, click "Nueva sesión", send an in-domain rules query and an out-of-domain/low-score query, expand "Fuentes y depuración" to inspect `decision`, `max_score`, `sources`, and `retrieved_chunks`, rename the session via `...` (verifying empty title rejection), and delete the session with confirmation.

### Tests for User Story 3

- [X] T021 [P] [US3] Update unit and integration tests for MongoDB-backed `AdminStore` session/message persistence (title validation, descending `updated_at` order, cascade delete) and `/admin/sessions/*` endpoints invoking `AgentWorkflow` with zero-invention cutoff and debug metadata in `agent/tests/unit/test_admin_chat.py` and `agent/tests/integration/test_admin_api.py`

### Implementation for User Story 3

- [X] T022 [US3] Refactor `AdminStore` session and message methods (`create_session`, `list_sessions`, `rename_session`, `delete_session`, `list_messages`, `append_exchange`) to persist in MongoDB `sessions` and `messages` collections via `motor` (`MONGO_URI` / `MONGODB_DB`) in `agent/src/dmai_agent/persistence/admin_store.py` (implementing `data-model.md` `AdminSession.session_id`, `AdminSession.title`, `AdminSession.created_at`, `AdminSession.updated_at`, `AdminChatMessage.message_id`, `AdminChatMessage.session_id`, `AdminChatMessage.role`, `AdminChatMessage.content`, `AdminChatMessage.created_at`, `AdminChatMessage.debug`, `ChatDebugMetadata.intent`, `ChatDebugMetadata.decision`, `ChatDebugMetadata.llm_invoked`, `ChatDebugMetadata.max_score`, `ChatDebugMetadata.sources`, `ChatDebugMetadata.retrieved_chunks`)
- [X] T023 [US3] Implement `/admin/sessions`, `/admin/sessions/{session_id}` (`PATCH`, `DELETE`), `/admin/sessions/{session_id}/messages` (`GET`), and `/admin/sessions/{session_id}/chat` (`POST` calling `runtime.workflow.ainvoke(session_key=f"admin:{session_id}", query=query)`) in `agent/src/dmai_agent/api/admin_chat.py`
- [X] T024 [P] [US3] Implement frontend chat API functions (`listSessions`, `createSession`, `renameSession`, `deleteSession`, `listMessages`, `sendChatMessage`) in `backoffice/src/api/chat.ts`
- [X] T025 [P] [US3] Create collapsible `ChatSidebar` with "Nueva sesión" button, ordered session list, and `...` (`MoreVertical`) context menu for inline Rename (rejecting empty/whitespace titles) and Delete confirmation in `backoffice/src/components/ChatSidebar.tsx`
- [X] T026 [US3] Implement `ChatPage` (split layout with `ChatSidebar`, Markdown message thread, query composer, and expandable "Fuentes y depuración" panel) in `backoffice/src/pages/ChatPage.tsx`

**Checkpoint**: All user stories are independently functional.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Cleanup residual TinyDB files, run frontend/backend verification tests, and validate end-to-end scenarios.

- [X] T027 [P] Add Vitest component/smoke tests for `ProtectedRoute` redirect, `DocumentsPage` upload validation, and `ChatSidebar` context menu in `backoffice/src/__tests__/backoffice.test.tsx` and wire `test` script in `backoffice/package.json`
- [X] T028 Remove residual local `data/db.json` / `agent/data/db.json` artifacts, run `uv run pytest tests/unit tests/integration -q` in `agent/`, run `npm run build` and `npm test` in `backoffice/`, and validate scenarios in `specs/004-backoffice-admin-chat/quickstart.md`
