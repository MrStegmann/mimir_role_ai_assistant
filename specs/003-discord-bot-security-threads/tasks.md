# Tasks: Bot de Discord, Seguridad y Gestión de Hilos Privados

**Input**: Design documents from `/specs/003-discord-bot-security-threads/`
**Prerequisites**: `plan.md` (required), `spec.md` (required), `research.md`, `data-model.md`, `contracts/discord-bot-contracts.md`, `quickstart.md`

**Tests**: Included per `plan.md` (`pytest` + `pytest-asyncio`) and `constitution.md` Quality Gates for role validation, persistence, concurrency, message splitting, and bot handlers.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., `US1`, `US2`, `US3`, `US4`)
- Exact file paths are included in every task description.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Initialize the `discord/` Python service, containerization, and environment configuration.

- [X] T001 Create `discord/pyproject.toml` with Python 3.11+, runtime dependencies (`discord.py>=2.4.0`, `httpx>=0.27.0`, `pydantic>=2.7.0`, `pydantic-settings>=2.2.0`, `motor>=3.4.0`, `pymongo>=4.7.0`, `loguru>=0.7.2`), and dev dependencies (`pytest>=8.0.0`, `pytest-asyncio>=0.23.0`)
- [X] T002 [P] Create package skeleton `discord/src/dmai_discord/__init__.py` and shared pytest fixtures in `discord/tests/conftest.py`
- [X] T003 [P] Create `discord/Dockerfile` using `python:3.11-slim` and `uv` to run `dmai_discord.main`
- [X] T004 [P] Add sanitized placeholders for `DISCORD_TOKEN`, `GUILD_ID`, `PLAYER_ROLE_ID`, `SPECIALIZED_CHANNEL_ID`, `MONGO_URI`, `MONGODB_DB`, `AGENT_API_URL`, `AGENT_API_TIMEOUT_SECONDS`, and `DISCORD_MAX_MESSAGE_LEN` to `.env.example`
- [X] T005 Add `discord-bot` service definition depending on `api-agent` (`service_healthy`) and passing `MONGO_URI` via environment in `docker-compose.yml`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core configuration, `api-agent` HTTP client, and bot lifecycle scaffolding required before any user story.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T006 Implement `DiscordBotSettings` with `pydantic-settings` in `discord/src/dmai_discord/config.py`, enforcing canonical constraints from `data-model.md` for `DiscordBotSettings.DISCORD_TOKEN`, `DiscordBotSettings.GUILD_ID`, `DiscordBotSettings.PLAYER_ROLE_ID`, `DiscordBotSettings.SPECIALIZED_CHANNEL_ID` (with `ASSISTANT_CHANNEL_ID` alias), `DiscordBotSettings.AGENT_API_URL`, `DiscordBotSettings.AGENT_API_TIMEOUT_SECONDS`, `DiscordBotSettings.MONGO_URI` (with `MONGODB_URI` alias), `DiscordBotSettings.MONGODB_DB`, and `DiscordBotSettings.DISCORD_MAX_MESSAGE_LEN`
- [X] T007 [P] Implement `AgentQueryRequest`, `AgentQueryResponse`, and `AgentClient` (`httpx.AsyncClient` against `POST /agent/query` with `1..4000` char query guard and typed error mapping) in `discord/src/dmai_discord/agent_client.py`
- [X] T008 Implement Discord bot initialization (`Intents.default()` with `members=True` and `message_content=True`, `CommandTree` sync to `GUILD_ID`) in `discord/src/dmai_discord/bot.py` and async entrypoint/lifecycle wiring (`Motor`, `AgentClient`, `loguru`) in `discord/src/dmai_discord/main.py`

**Checkpoint**: Foundation ready — user story implementation can now begin.

---

## Phase 3: User Story 1 - Guardia de Seguridad para Mensajes Directos (Priority: P1) 🎯 MVP

**Goal**: Reject unauthorized Direct Messages locally without contacting `api-agent`, and route authorized player DMs using a persistent per-user `session_key` (`discord:dm:<user_id>`).

**Independent Test**: Send DMs from three profiles (non-guild user, guild member without `PLAYER_ROLE_ID`, authorized guild member with `PLAYER_ROLE_ID`) and verify only the third triggers `POST /agent/query`.

### Tests for User Story 1

- [X] T009 [P] [US1] Write unit tests for `check_player_authorization` (cache hit, `fetch_member` fallback, `not_in_guild`, `missing_role`, `guild_unavailable`, `api_error`) in `discord/tests/unit/test_auth.py`
- [X] T010 [P] [US1] Write integration tests for DM `on_message` security guard (local rejection without `AgentClient` call vs. authorized `discord:dm:<user_id>` routing) in `discord/tests/integration/test_bot_handlers.py`

### Implementation for User Story 1

- [X] T011 [US1] Implement `AuthorizationResult` (`AuthorizationResult.authorized`, `AuthorizationResult.reason` per `data-model.md`) and `check_player_authorization` (`get_member` + `fetch_member` fallback) in `discord/src/dmai_discord/auth.py`
- [X] T012 [US1] Implement DM `on_message` handler in `discord/src/dmai_discord/bot.py` to ignore bots/empty messages, enforce `check_player_authorization`, reply with a generic access-denied message on failure without calling `api-agent`, and route authorized DMs with `session_key = f"discord:dm:{message.author.id}"`

**Checkpoint**: User Story 1 (MVP DM security guard) is functional and independently testable.

---

## Phase 4: User Story 2 - Creación y Aislamiento de Hilos Privados en Canal Especializado (Priority: P1)

**Goal**: Enable `/asistente` exclusively in `SPECIALIZED_CHANNEL_ID` for authorized players, creating non-invitable private threads persisted in MongoDB (`discord_threads`) and isolating `on_message` strictly to the thread owner with active role.

**Independent Test**: Invoke `/asistente` as an authorized player in `SPECIALIZED_CHANNEL_ID`, verify private thread creation (`invitable=False`), MongoDB `discord_threads` persistence, welcome + ephemeral confirmation, and verify messages from any other user (including moderators) or unregistered threads are ignored.

### Tests for User Story 2

- [X] T013 [P] [US2] Write unit tests for `ThreadSessionStore` (index creation, insert/get/touch, in-memory cache hit/miss, validation errors) in `discord/tests/unit/test_thread_store.py`
- [X] T014 [P] [US2] Write integration tests for `/asistente` slash command (authorized channel/role vs. wrong channel/missing role) and thread `on_message` isolation (non-owner ignored, unregistered thread ignored, revoked role blocked) in `discord/tests/integration/test_bot_handlers.py`

### Implementation for User Story 2

- [X] T015 [US2] Implement `ThreadSessionRecord` and `ThreadSessionStore` (MongoDB `discord_threads` collection via `motor` with `uq_thread_id` and `idx_owner_user_id` indexes and in-memory cache) in `discord/src/dmai_discord/thread_store.py`, enforcing `data-model.md` constraints for `ThreadSessionRecord.thread_id`, `ThreadSessionRecord.owner_user_id`, `ThreadSessionRecord.guild_id`, `ThreadSessionRecord.channel_id`, `ThreadSessionRecord.session_key`, `ThreadSessionRecord.created_at`, and `ThreadSessionRecord.last_activity_at`
- [X] T016 [US2] Implement `/asistente` slash command in `discord/src/dmai_discord/bot.py` validating `GUILD_ID`, `SPECIALIZED_CHANNEL_ID`, and `PLAYER_ROLE_ID`, creating `ChannelType.private_thread` (`invitable=False`, `auto_archive_duration=1440`), adding only the invoking user, persisting `ThreadSessionRecord`, sending the thread welcome message, and replying ephemerally
- [X] T017 [US2] Implement `discord.Thread` branch of `on_message` in `discord/src/dmai_discord/bot.py` checking `parent_id == SPECIALIZED_CHANNEL_ID`, looking up `ThreadSessionStore`, silently ignoring unregistered threads and non-owner messages, re-verifying owner role via `auth.py`, updating `last_activity_at`, and routing with `thread_session.session_key`

**Checkpoint**: User Stories 1 and 2 are both functional and independently testable.

---

## Phase 5: User Story 3 - Comunicación Asíncrona, Indicador de Espera y Manejo de Errores (Priority: P2)

**Goal**: Queue concurrent messages per `session_key` sequentially in arrival order, display Discord's `typing()` indicator during `api-agent` inference, and handle timeouts/HTTP/network errors gracefully without breaking the session.

**Independent Test**: Send overlapping queries in the same session and across distinct sessions to verify per-session FIFO ordering without cross-session blocking, verify `typing()` is active during `AgentClient.query()`, and simulate `TimeoutException` / `429` / `5xx` followed by a successful retry in the same thread.

### Tests for User Story 3

- [X] T018 [P] [US3] Write unit tests for `SessionQueueManager` (per-`session_key` FIFO serialization and independent parallel execution across different `session_key`s) in `discord/tests/unit/test_session_queue.py`
- [X] T019 [P] [US3] Write unit tests for `AgentClient` using `httpx.MockTransport` covering 200 OK, `TimeoutException`, HTTP `429`, HTTP `4xx`/`5xx`, and `RequestError` in `discord/tests/unit/test_agent_client.py`
- [X] T020 [P] [US3] Write integration tests for `typing()` context usage and post-error session recovery in `discord/tests/integration/test_bot_handlers.py`

### Implementation for User Story 3

- [X] T021 [US3] Implement `SessionQueueManager` (`asyncio.Lock` per `session_key`) in `discord/src/dmai_discord/session_queue.py`
- [X] T022 [US3] Integrate `SessionQueueManager`, `async with message.channel.typing():`, and friendly error handling (`TimeoutException`, `429`, `4xx`/`5xx`, `RequestError`) into DM and thread dispatch in `discord/src/dmai_discord/bot.py`

**Checkpoint**: User Stories 1, 2, and 3 are functional and independently testable.

---

## Phase 6: User Story 4 - Formateo y División Inteligente de Respuestas Largas (Priority: P2)

**Goal**: Split `api-agent` responses exceeding `DISCORD_MAX_MESSAGE_LEN` (`2000` chars) at paragraph/line/word boundaries while closing and reopening Markdown ` ``` ` code fences across chunks.

**Independent Test**: Pass responses of 4000+ characters containing paragraphs, lists, long unbroken lines, and multi-chunk ` ```python ` / ` ``` ` blocks through `split_discord_message()`, verifying every chunk is `1..2000` chars and all fences are balanced.

### Tests for User Story 4

- [X] T023 [P] [US4] Write unit tests for `split_discord_message` (`<=2000` passthrough, paragraph/line/space priority, hard split for unbroken tokens, balanced ` ``` ` fences with language tags) in `discord/tests/unit/test_splitter.py`

### Implementation for User Story 4

- [X] T024 [US4] Implement `split_discord_message` in `discord/src/dmai_discord/splitter.py` satisfying `MessageChunk` invariants in `data-model.md` and `contracts/discord-bot-contracts.md`
- [X] T025 [US4] Integrate `split_discord_message` into `discord/src/dmai_discord/bot.py` to send multi-chunk responses sequentially in DMs and private threads

**Checkpoint**: All four user stories are implemented and independently testable.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Operational documentation, final verification, and quickstart validation.

- [X] T026 [P] Create `docs/deployment/discord-setup.md` documenting Discord Developer Portal intents (`GUILD_MEMBERS`, `MESSAGE_CONTENT`), bot permissions, and `SPECIALIZED_CHANNEL_ID` permission overrides (denying `Manage Threads` for `@everyone` and `PLAYER_ROLE_ID`)
- [X] T027 Run full test suite (`uv sync --group dev && uv run pytest`) from `discord/` and verify all unit and integration tests pass
- [X] T028 Validate `specs/003-discord-bot-security-threads/quickstart.md` setup and `docker compose config` with the new `discord-bot` service

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately.
- **Foundational (Phase 2)**: Depends on Setup (T001–T002) — **BLOCKS** all user stories.
- **User Story 1 (Phase 3 - P1)**: Depends on Foundational (Phase 2). Delivers MVP DM security guard.
- **User Story 2 (Phase 4 - P1)**: Depends on Foundational (Phase 2) and reuses `auth.py` from US1 (T011) for role re-verification in threads.
- **User Story 3 (Phase 5 - P2)**: Depends on Foundational (Phase 2); integrates with DM and thread dispatch in `bot.py` (US1/US2).
- **User Story 4 (Phase 6 - P2)**: `splitter.py` (T024) has no dependencies on other stories and can be built in parallel anytime after Phase 1; integration into `bot.py` (T025) follows US1/US2 dispatch.
- **Polish (Phase 7)**: Depends on all user stories being complete.

### Within Each User Story

- Tests are written first (or in parallel within the story) and verified to fail before implementation.
- Models/stores/utilities before bot handler integration.
- Story complete and passing `pytest` before moving to the next priority.

### Parallel Opportunities

- **Phase 1**: `T002`, `T003`, `T004` can run in parallel after/alongside `T001`.
- **Phase 2**: `T007` (`agent_client.py`) can run in parallel with `T006` (`config.py`).
- **Phase 3 (US1)**: `T009` and `T010` tests can run in parallel.
- **Phase 4 (US2)**: `T013` and `T014` tests can run in parallel; `T015` (`thread_store.py`) can be implemented independently of `bot.py`.
- **Phase 5 (US3)**: `T018`, `T019`, `T020` tests can run in parallel; `T021` (`session_queue.py`) can be built in parallel with `T018`/`T019`.
- **Phase 6 (US4)**: `T023` and `T024` (`splitter.py`) are pure functions and can be developed completely in parallel with US2/US3.

---

## Parallel Example: User Story 3

```bash
# Run all US3 unit/integration test authoring in parallel:
Task: "T018 [P] [US3] Write unit tests for SessionQueueManager in discord/tests/unit/test_session_queue.py"
Task: "T019 [P] [US3] Write unit tests for AgentClient in discord/tests/unit/test_agent_client.py"
Task: "T020 [P] [US3] Write integration tests for typing() and error recovery in discord/tests/integration/test_bot_handlers.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (`T001`–`T005`)
2. Complete Phase 2: Foundational (`T006`–`T008`)
3. Complete Phase 3: User Story 1 (`T009`–`T012`)
4. **STOP and VALIDATE**: Run `uv run pytest tests/unit/test_auth.py tests/integration/test_bot_handlers.py` and verify DM security guard works with zero `api-agent` calls for unauthorized users.

### Incremental Delivery

1. Setup + Foundational → Core bot skeleton & config ready
2. Add User Story 1 → DM security guard (MVP)
3. Add User Story 2 → `/asistente` private threads + MongoDB isolation
4. Add User Story 3 → Per-session `asyncio.Lock` queue, `typing()`, and resilient error handling
5. Add User Story 4 → Smart `<=2000` char message splitter with ` ``` ` fence balancing
6. Complete Polish → `docs/deployment/discord-setup.md` and full test suite verification

---

## Phase 8: Convergence

- [X] T029 CRITICAL: Replace `AGENT_API_URL` and `AGENT_API_TIMEOUT_SECONDS` in `discord/src/dmai_discord/config.py` with required `OLLAMA_BASE_URL` (validated `http://`/`https://` with host via `urlparse`, no default) and `OLLAMA_MODEL` (non-empty, no default), plus optional `OLLAMA_TIMEOUT_SECONDS` (default `120.0`, `> 0.0`) and `SESSION_HISTORY_WINDOW` (default `10`, `1..100`) per Constitution IV, Constitution V, FR-015, FR-016, SC-007 (contradicts)
- [X] T030 CRITICAL: Implement `OllamaClient` (`POST {OLLAMA_BASE_URL}/api/chat`, `stream: false`, Pydantic v2 models `OllamaChatMessage`/`OllamaChatRequest`/`OllamaResponseMessage`/`OllamaChatResponse`, `1..4000` char guard, typed errors including `OllamaTimeoutError`, `OllamaModelNotFoundError`, `OllamaRateLimitError`, `OllamaConnectionError`, `OllamaServiceError`, `OllamaEmptyResponseError`) in `discord/src/dmai_discord/ollama_client.py` and remove legacy `discord/src/dmai_discord/agent_client.py` per Constitution I, Constitution V, FR-011, FR-014, FR-017, US3/AC1, SC-006 (contradicts)
- [X] T031 CRITICAL: Implement `SessionMessageRecord` and `SessionHistoryStore` on MongoDB collection `discord_session_history` (compound index `idx_discord_history_session_created`, read-through bounded in-memory cache, chronological sliding window query, monotonic `(user, assistant)` exchange persistence, and graceful `PyMongoError` degradation) in `discord/src/dmai_discord/history_store.py` per Constitution I, Constitution IV, FR-008, US2/AC4, plan: storage decision (missing)
- [X] T032 CRITICAL: Wire a shared `AsyncIOMotorClient` into `ThreadSessionStore` and `SessionHistoryStore` plus `OllamaClient` in `discord/src/dmai_discord/main.py` (with clean shutdown) and update `DMAIDiscordBot` in `discord/src/dmai_discord/bot.py` to ensure history indexes, load isolated per-session history, invoke `ollama_client.chat(...)` under `typing()`, handle `OllamaClientError` without modifying history, and persist valid non-empty exchanges per Constitution I, Constitution II, Constitution IV, FR-008, FR-011, FR-014, FR-017, US3/AC1, US4/AC2 (contradicts)
- [X] T033 CRITICAL: Decouple `discord-bot` from `api-agent` in `docker-compose.yml` by removing `depends_on: api-agent` and `AGENT_API_URL`, retaining `env_file: [.env]` and `MONGO_URI` with zero Ollama defaults, and adding `extra_hosts: ["host.docker.internal:host-gateway"]` per Constitution IV, FR-016, SC-007, plan: container orchestration (contradicts)
- [X] T034 Update `.env.example` to replace `discord-bot` `AGENT_API_URL`/`AGENT_API_TIMEOUT_SECONDS` entries with empty `OLLAMA_BASE_URL=` and `OLLAMA_MODEL=` keys (with explanatory comments), `OLLAMA_TIMEOUT_SECONDS=120.0`, and `SESSION_HISTORY_WINDOW=10` per Constitution IV, FR-015, FR-016, SC-007 (partial)
- [X] T035 Create `discord/tests/unit/test_config.py` validating fail-fast `ValidationError` (using `_env_file=None`) when `OLLAMA_BASE_URL` or `OLLAMA_MODEL` is missing, empty, or invalid, plus static anti-hardcoding checks across `discord/src/` and `docker-compose.yml` per Constitution V, FR-015, FR-016, US3/AC2, US3/AC3, SC-007 (missing)
- [X] T036 Create `discord/tests/unit/test_ollama_client.py` with `httpx.MockTransport` covering 200 OK (ignoring extra Ollama telemetry), `stream=False`, `[system, *history, user]` payload ordering, 4000-char truncation, `TimeoutException`, HTTP `404` model not found, `429`, `4xx`/`5xx`, `RequestError`, invalid JSON, and empty content (`OllamaEmptyResponseError`), and remove legacy `discord/tests/unit/test_agent_client.py` per Constitution V, FR-011, FR-014, FR-017, SC-005, SC-006 (contradicts)
- [X] T037 Update `discord/tests/conftest.py` (`test_env_vars` with `OLLAMA_*` keys and `FakeInMemoryCollection` supporting `insert_many` and `find`/`sort`/`limit`/`to_list`) and create `discord/tests/unit/test_history_store.py` covering `idx_discord_history_session_created`, cross-session isolation, sliding window ordering, monotonic timestamps, and `PyMongoError` resilience per Constitution V, FR-008, US2/AC4 (missing)
- [X] T038 Update `discord/tests/unit/test_rate_limiter.py` and `discord/tests/integration/test_bot_handlers.py` to use `OllamaClient`, `SessionHistoryStore`, and `OLLAMA_*` settings, verifying isolated conversation history across separate threads of the same player, unchanged history on Ollama errors, and post-error session recovery per Constitution V, US1..US5, SC-001..SC-006 (contradicts)
- [X] T039 Create `docs/deployment/discord-setup.md` documenting Discord Developer Portal privileged intents (`GUILD_MEMBERS`, `MESSAGE_CONTENT`), required bot permissions, `SPECIALIZED_CHANNEL_ID` permission overrides denying `Manage Threads` for `@everyone` and `PLAYER_ROLE_ID`, and local Ollama `.env` setup per FR-009, T026, plan: deployment docs (missing)
- [X] T040 Update `README.md` (`discord-bot` architecture, environment variables table, and local/Docker execution instructions) to reflect direct local Ollama consumption via `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT_SECONDS`, and `SESSION_HISTORY_WINDOW` instead of `api-agent` per plan: README alignment (partial)
- [X] T041 Run `uv sync --group dev && uv run pytest` from `discord/` and validate `docker compose config` against `specs/003-discord-bot-security-threads/quickstart.md` per Constitution V, quickstart.md, T027, T028 (partial)

---

## Phase 9: Reconciliación v4.0.0 — Flujo Unificado con `api-agent` y Comandos Exclusivos con Hilos Privados

**Purpose**: Revertir el bypass directo a Ollama (v3.0.0), restaurar el cliente tipado hacia `api-agent` (`AGENT_API_URL` en `.env`) y restringir creación/guardado/gestión de fichas, campañas y notas a slash commands en `SPECIALIZED_CHANNEL_ID` con hilos privados exclusivos para el creador.

- [ ] T042 Restaurar `AGENT_API_URL` (obligatorio sin default en código) y `AGENT_API_TIMEOUT_SECONDS` en `discord/src/dmai_discord/config.py` (`DiscordBotSettings`), eliminando la dependencia directa de `OLLAMA_BASE_URL`/`OLLAMA_MODEL` en `discord-bot` (Constitución v4.0.0 Principio IV/V, FR-015)
- [ ] T043 [P] Implementar `AgentClient` (`POST {AGENT_API_URL}/agent/query` y clientes de gestión para fichas/campañas/notas) en `discord/src/dmai_discord/agent_client.py` y retirar `discord/src/dmai_discord/ollama_client.py` del flujo de `DMAIDiscordBot` (FR-014, FR-017)
- [ ] T044 Actualizar `ThreadSessionRecord` y `ThreadSessionStore` en `discord/src/dmai_discord/thread_store.py` con `thread_purpose` (`assistant|character|campaign|notes`) y `linked_entity_id`, garantizando aislamiento exclusivo del `owner_user_id` (FR-005, FR-007, FR-016)
- [ ] T045 Implementar en `discord/src/dmai_discord/bot.py` los slash commands `/ficha`, `/campana` y `/guardar`/`/notas` restringidos a `GUILD_ID`, `PLAYER_ROLE_ID` y `SPECIALIZED_CHANNEL_ID`, creando o vinculando hilos privados (`invitable=False`) exclusivos para el creador y enrutando `on_message` a `AgentClient.query(...)` (US3, US6, FR-004, FR-016)
- [ ] T046 [P] Restaurar `depends_on: api-agent` (`service_healthy`) y `AGENT_API_URL` para `discord-bot` en `docker-compose.yml` y `.env.example` (sin defaults hardcodeados)
- [ ] T047 Actualizar pruebas unitarias e integración en `discord/tests/unit/test_config.py`, `discord/tests/unit/test_agent_client.py` y `discord/tests/integration/test_bot_handlers.py` cubriendo `AGENT_API_URL`, comandos exclusivos en `SPECIALIZED_CHANNEL_ID`, rechazo a terceros y flujo completo hacia `api-agent`
