---

description: "Task list for Agente Conversacional con Guardrails Anti-Alucinación, RAG para Ollama y Creación Guiada de Personajes"
---

# Tasks: Agente Conversacional con Guardrails Anti-Alucinación, RAG para Ollama y Creación Guiada de Personajes

**Input**: Design documents from `/specs/002-rag-agent-guardrails/`
**Prerequisites**: `plan.md` (required), `spec.md` (required), `research.md`, `data-model.md`, `contracts/agent-api-contracts.md`, `quickstart.md`

**Tests**: Included per `plan.md` and Constitution v3.0.0 Quality Gates (`pytest` + `pytest-asyncio` + `httpx`).

**Organization**: Tasks are grouped by phase and user story (`US1`–`US4`) to enable independent implementation and testing of each increment.

## Format: `[ID] [P?] [Story?] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Every task includes exact file paths and, where applicable, canonical citations to `data-model.md` (`Entity.field`).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Align environment templates, container orchestration, and Python dependencies for Ollama-based local inference and dual-mode RAG exposure.

- [X] T001 Update sanitized environment template with empty `OLLAMA_BASE_URL=`, `OLLAMA_MODEL=`, `OLLAMA_TIMEOUT_SECONDS=120.0`, and `OLLAMA_TEMPERATURE=0.0` in `.env.example`
- [X] T002 [P] Update `api-agent` and `discord-bot` service environment pass-through (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT_SECONDS`, `OLLAMA_TEMPERATURE`, `QDRANT_URI`, `MONGO_URI`) in `docker-compose.yml`
- [X] T003 [P] Verify `httpx`, `langgraph`, `motor`, `pymongo`, `qdrant-client`, `pydantic-settings`, and `loguru` dependencies in `agent/pyproject.toml`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core configuration validation, Ollama async HTTP client, graph state contract, and strictly isolated MongoDB persistence required before any user story.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T004 Enforce strict environment-only loading (no defaults or hardcoded fallbacks) for `data-model.md` (`OllamaSettings.OLLAMA_BASE_URL`, `OllamaSettings.OLLAMA_MODEL`, `OllamaSettings.OLLAMA_TIMEOUT_SECONDS`, `OllamaSettings.OLLAMA_TEMPERATURE`) in `agent/src/dmai_agent/config.py`
- [X] T005 [P] Enforce strict environment-only loading (no defaults or hardcoded fallbacks) for `data-model.md` (`OllamaSettings.OLLAMA_BASE_URL`, `OllamaSettings.OLLAMA_MODEL`, `OllamaSettings.OLLAMA_TIMEOUT_SECONDS`, `OllamaSettings.OLLAMA_TEMPERATURE`) and `AGENT_API_URL` in `discord/src/dmai_discord/config.py`
- [X] T006 Implement async `OllamaLLMClient` (`generate`, `check_health`, `aclose`) targeting `POST /api/chat` via `httpx.AsyncClient` with `stream=False` and `options.temperature` in `agent/src/dmai_agent/llm/ollama_client.py` and export it in `agent/src/dmai_agent/llm/__init__.py`
- [X] T007 [P] Update `AgentGraphState` and `IntentType` per `data-model.md` (`AgentGraphState.session_key`, `AgentGraphState.intent`, `AgentGraphState.decision`, `AgentGraphState.mixed_greeting`, `AgentGraphState.allow_llm`, `AgentGraphState.system_prompt`, `AgentGraphState.user_prompt`, `AgentGraphState.evaluated_scores`, `AgentGraphState.persistence_available`) in `agent/src/dmai_agent/graph/state.py`
- [X] T008 [P] Update Pydantic persistence schemas per `data-model.md` (`ConversationSession.session_key`, `ConversationSession.channel_type`, `ConversationSession.recent_messages`, `ConversationTurn.role`, `CharacterSheet.status`) in `agent/src/dmai_agent/persistence/schemas.py`
- [X] T009 Enforce strict `session_key` isolation, partial unique index on active `CharacterSheet`, read-only non-sensitive `documents` metadata lookup, explicit exclusion of `users` and foreign sessions, and *stateless* degradation on `PyMongoError` in `agent/src/dmai_agent/persistence/mongo_store.py` (depends on T008)

**Checkpoint**: Foundation ready — user story implementation can now begin in parallel.

---

## Phase 3: User Story 1 - RAG y Guardrails Accesibles para Ollama con Respuestas Basadas Exclusivamente en Qdrant y MongoDB (Priority: P1) 🎯 MVP

**Goal**: Ensure all informational/rules queries execute mandatory Qdrant hybrid retrieval and authorized MongoDB lookup before Ollama generation, skip Ollama when no relevant context exists (`no_data_cutoff`), forbid gap-filling, cite `payload.fuente`, and expose dual-mode endpoints (`POST /agent/query` and `POST /agent/context`) for both `api-agent` and `discord-bot`.

**Independent Test**: Send rules and session/character queries to `POST /agent/query` and `POST /agent/context` with mocked Qdrant/MongoDB/Ollama: verify Qdrant+MongoDB are queried first, `no_data_cutoff` returns `"No tengo datos sobre esa consulta en el manual"` without calling Ollama, partial context instructs Ollama not to fill gaps, and responses include `payload.fuente` citations.

### Tests for User Story 1

- [X] T010 [P] [US1] Add unit tests for mandatory Qdrant/MongoDB retrieval, `no_data_cutoff` without Ollama invocation, zero-gap-filling prompt injection, `payload.fuente` citation enforcement, and `prepare_context()` dual-mode output in `agent/tests/unit/test_langgraph_flow.py`
- [X] T011 [P] [US1] Add integration tests for `POST /agent/query` and `POST /agent/context` dual-mode contracts (valid rules query, no-data cutoff, partial-gap response, and persistence degradation notice) in `agent/tests/integration/test_api_agent.py`

### Implementation for User Story 1

- [X] T012 [P] [US1] Update `ANTI_CONTAMINATION_SYSTEM_PROMPT` and user prompt builder (`[CONTEXTO DEL MANUAL]`, `[ESTADO ACTUAL DE LA FICHA DE PERSONAJE]`, `[HISTORIAL RECIENTE DE LA SESIÓN]`, non-sensitive `documents` metadata) to prohibit external knowledge and require explicit admission of missing details in `agent/src/dmai_agent/graph/prompts.py`
- [X] T013 [P] [US1] Add `GuardedContextRequest`, `GuardedContextResponse` (`data-model.md` `GuardedContext.decision`), and updated `AgentQueryResponse` schemas per `contracts/agent-api-contracts.md` in `agent/src/dmai_agent/api/schemas.py`
- [X] T014 [US1] Update LangGraph `StateGraph` (`validate_and_route → retrieve_from_qdrant → evaluate_threshold → generate_response | fixed_no_data_response`), implement `prepare_context()` returning `GuardedContext`, and preserve `ensure_sources_appended` in `agent/src/dmai_agent/graph/workflow.py` (depends on T006, T007, T009, T012)
- [X] T015 [US1] Expose `POST /agent/query` and `POST /agent/context` under uniform player profile in `agent/src/dmai_agent/api/app.py` (depends on T013, T014)
- [X] T016 [US1] Update direct Ollama client and Discord message handler to call `POST /agent/context` before Ollama `/api/chat`, returning `cutoff_message` when `allow_llm=false` and passing validated prompts/sources when `allow_llm=true` in `discord/src/dmai_discord/ollama_client.py` and `discord/src/dmai_discord/bot.py` (depends on T005, T015)

**Checkpoint**: User Story 1 (MVP) is complete and independently testable end-to-end across `api-agent` and `discord-bot`.

---

## Phase 4: User Story 2 - Saludos Naturales por el LLM y Bloqueo Estricto Fuera de Dominio (Priority: P1)

**Goal**: Allow Ollama to respond naturally and warmly to pure greetings without Qdrant retrieval, while deterministically blocking out-of-domain queries, external RPG systems, prompt injections, and mixed greeting+out-of-domain requests without answering external topics.

**Independent Test**: Send pure greetings ("Hola", "Buenos días, ¿cómo estás?"), mixed greeting+out-of-domain ("Hola, ¿me das una receta de paella?"), external RPG queries ("conjuro de D&D 5e"), and prompt injections: verify pure greetings invoke Ollama with `greeting_llm`, while out-of-domain/mixed/injection inputs are cut off deterministically (`out_of_domain_cutoff`) without calling Ollama on the external topic.

### Tests for User Story 2

- [X] T017 [P] [US2] Add unit tests for `DomainPreFilter.classify_with_flags` covering pure greetings, mixed greeting+out-of-domain, mixed greeting+rules, external RPG systems, and prompt injection patterns in `agent/tests/unit/test_prefilter.py`
- [X] T018 [P] [US2] Add unit tests for natural Ollama greeting execution (`decision="greeting_llm"`, no Qdrant call) and mixed greeting+out-of-domain deterministic cutoff in `agent/tests/unit/test_langgraph_flow.py`

### Implementation for User Story 2

- [X] T019 [P] [US2] Implement `DomainPreFilter.classify_with_flags(query) -> tuple[IntentType, bool]` (< 5 ms) for pure greetings, `mixed_greeting`, external RPG systems, off-topic queries, and prompt injection in `agent/src/dmai_agent/graph/prefilter.py`
- [X] T020 [P] [US2] Add `GREETING_SYSTEM_PROMPT` and mixed-greeting + `OUT_OF_DOMAIN_MESSAGE` response builder per `contracts/agent-api-contracts.md` in `agent/src/dmai_agent/graph/prompts.py`
- [X] T021 [US2] Wire `greeting` (`allow_llm=True`, `decision="greeting_llm"`, skip Qdrant) and `out_of_domain` / `mixed_greeting` cutoff (`decision="out_of_domain_cutoff"`, `allow_llm=False`) in `agent/src/dmai_agent/graph/workflow.py` (depends on T014, T019, T020)

**Checkpoint**: User Stories 1 and 2 work together — natural greetings, strict domain guardrails, and grounded RAG.

---

## Phase 5: User Story 3 - Asistencia Guiada para Creación de Personajes y Persistencia en MongoDB (Priority: P2)

**Goal**: Support flexible, non-linear character creation and spell/heroic-ability guidance backed by Qdrant options and 1:1 MongoDB persistence per `session_key`, surviving service restarts and confirming sheet archival/replacement on reset.

**Independent Test**: Run a multi-turn character creation conversation updating fields out of order, verify `next_suggested_step`, test reset confirmation/archival, and verify state retrieval via `GET /agent/sessions/{session_key}/character` and subsequent turns after service/store re-instantiation.

### Tests for User Story 3

- [X] T022 [P] [US3] Add unit tests for non-linear field updates, `compute_next_suggested_step`, and character reset confirmation/archival transitions in `agent/tests/unit/test_character_flow.py`
- [X] T023 [P] [US3] Add unit tests for `session_key` isolation, exclusion of `users` and foreign sessions, bounded `recent_messages` window, and *stateless* fallback on `PyMongoError` in `agent/tests/unit/test_mongo_store.py`

### Implementation for User Story 3

- [X] T024 [US3] Verify and refine non-linear `CharacterSheet` field extraction, `compute_next_suggested_step`, and `pending_reset_confirmation` archival flow in `agent/src/dmai_agent/graph/character_flow.py` (depends on T008, T009)
- [X] T025 [US3] Integrate `character_creation` node (`sheet_action` vs Ollama-guided Qdrant option listing) in `agent/src/dmai_agent/graph/workflow.py` and verify `GET /agent/sessions/{session_key}/character` in `agent/src/dmai_agent/api/app.py` (depends on T014, T024)

**Checkpoint**: Multi-turn non-linear character creation and 1:1 MongoDB persistence are verified.

---

## Phase 6: User Story 4 - Disponibilidad Continua e Integración Configurada con Ollama (Priority: P2)

**Goal**: Ensure `api-agent` boots with strict `.env` Ollama validation (no `Qwen` fallback), keeps `/health` and deterministic cutoffs non-blocking (`< 500 ms`) during concurrent Ollama inference, and emits structured `loguru` traceability (`FR-014`).

**Independent Test**: Verify `Settings()` raises `ValidationError` when `OLLAMA_BASE_URL` or `OLLAMA_MODEL` is missing/empty; simulate a slow Ollama `/api/chat` call and verify `GET /health` and `out_of_domain_cutoff` respond in `< 500 ms` concurrently; verify structured logs contain intent, scores, sources, decision, and citations.

### Tests for User Story 4

- [X] T026 [P] [US4] Create unit tests verifying `Settings()` fails immediately when `OLLAMA_BASE_URL` or `OLLAMA_MODEL` is missing, empty, or malformed (no hardcoded defaults) in `agent/tests/unit/test_ollama_config.py`
- [X] T027 [P] [US4] Create unit tests for `OllamaLLMClient` (`POST /api/chat` payload, low `temperature`, `check_health`, timeout/error handling) in `agent/tests/unit/test_ollama_client.py`
- [X] T028 [P] [US4] Update non-blocking `/health` tests (`model_id` from `OLLAMA_MODEL`, `quantization_active="ollama"`, `< 500 ms` under concurrent Ollama inference) in `agent/tests/unit/test_health_endpoint.py` and `agent/tests/integration/test_api_agent.py`

### Implementation for User Story 4

- [X] T029 [US4] Replace embedded Hugging Face LLM lifespan initialization with `OllamaLLMClient` lifecycle (`startup` + `aclose`), keep `InferenceGate` strictly around Ollama calls, and wire non-blocking Ollama health check in `agent/src/dmai_agent/api/app.py` and `agent/src/dmai_agent/observability/health.py` (depends on T004, T006, T015)
- [X] T030 [P] [US4] Update structured `loguru` query logging (`intent`, `evaluated_scores`, `sources`, `decision`, `llm_invoked`, `persistence_available`) per FR-014 in `agent/src/dmai_agent/observability/query_log.py` and call it from `agent/src/dmai_agent/graph/workflow.py`

**Checkpoint**: Service startup, non-blocking health checks, Ollama integration, and FR-014 observability are complete.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Clean up legacy embedded LLM references, run full test suites, and validate quickstart scenarios.

- [X] T031 [P] Deprecate or remove unused `Qwen/Qwen2.5-0.5B-Instruct` hardcoded references from `agent/src/dmai_agent/llm/loader.py` and `agent/src/dmai_agent/llm/chat_model.py` (and update `agent/tests/unit/test_llm_loader.py` if needed)
- [X] T032 Run full `agent` test suite (`uv run pytest`) and `discord` test suite (`uv run pytest`) and fix any regressions
- [X] T033 Validate end-to-end scenarios in `specs/002-rag-agent-guardrails/quickstart.md`

---

## Phase 8: CSV Contamination Prevention, Context Budget Balance & Observability (2026-12-17)

**Purpose**: Eliminate arbitrary top-N CSV fallback contamination, balance `RAG_CONTEXT_MAX_CHARS` between CSV and Qdrant, reinforce prompt abstention, and log `dropped_docs_count` (FR-014..FR-018, SC-007).

- [X] T034 [P] [US1] Add unit tests verifying `MongoCsvTool.execute` returns empty evidence (no top-N fallback) when `search_text` is non-empty with 0 matches and scores partial token matches `< 1.0` in `agent/tests/unit/test_csv_mongo_tool.py`
- [X] T035 [P] [US1] Add unit tests verifying `RAG_CONTEXT_MAX_CHARS` reserves `>= 50%` budget for Qdrant chunks when CSV and Qdrant results coexist and logs `dropped_docs_count` in `agent/tests/unit/test_langgraph_flow.py`
- [X] T036 [US1] Restrict fallback #2 in `MongoCsvTool.execute` (only when `search_text` is empty or `_RANKING_HINT_RE` matches), score token matches `< 1.0`, and update `CSV_TOOL_PLANNER_SYSTEM_PROMPT` to skip `*_spells` for general class mechanics in `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- [X] T037 [US1] Balance `RAG_CONTEXT_MAX_CHARS` between CSV and Qdrant results (reserving `>= 50%` for Qdrant) and compute `dropped_docs_count` in `agent/src/dmai_agent/graph/workflow.py`
- [X] T038 [P] [US1] Strengthen `ANTI_CONTAMINATION_SYSTEM_PROMPT` to forbid inferring general class mechanics from unrelated CSV table columns/rows in `agent/src/dmai_agent/graph/prompts.py`
- [X] T039 [US4] Emit `dropped_docs_count` in structured `agent_query` log records (`_log_turn`) in `agent/src/dmai_agent/graph/workflow.py`
- [ ] T040 [US1] Run `uv run pytest` in `agent/` and validate the `"¿Cómo funciona el abrazo de las sombras?"` scenario in `specs/002-rag-agent-guardrails/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately.
- **Foundational (Phase 2)**: Depends on Setup completion — **BLOCKS** all user stories.
- **User Story 1 (Phase 3 - P1, MVP)** & **User Story 2 (Phase 4 - P1)**: Both depend on Foundational (Phase 2). US2 extends `prefilter.py`, `prompts.py`, and `workflow.py` after or alongside US1.
- **User Story 3 (Phase 5 - P2)**: Depends on Foundational (Phase 2) and integrates with `workflow.py` / `app.py` from US1.
- **User Story 4 (Phase 6 - P2)**: Depends on Foundational (Phase 2) and `app.py` wiring from US1.
- **Polish (Phase 7)**: Depends on all desired user stories being complete.

### Parallel Opportunities

- **Phase 1**: `T002` and `T003` can run in parallel with `T001`.
- **Phase 2**: `T005`, `T007`, `T008` can run in parallel once `T004` starts; `T006` can run in parallel with `T007`/`T008`.
- **Phase 3 (US1)**: `T010`, `T011`, `T012`, `T013` can all run in parallel.
- **Phase 4 (US2)**: `T017`, `T018`, `T019`, `T020` can all run in parallel.
- **Phase 5 (US3)**: `T022` and `T023` can run in parallel.
- **Phase 6 (US4)**: `T026`, `T027`, `T028`, `T030` can all run in parallel.

---

## Parallel Example: User Story 1

```powershell
# Launch US1 tests and independent implementation files in parallel:
# T010: agent/tests/unit/test_langgraph_flow.py
# T011: agent/tests/integration/test_api_agent.py
# T012: agent/src/dmai_agent/graph/prompts.py
# T013: agent/src/dmai_agent/api/schemas.py
```

---

## Implementation Strategy

### MVP First (User Story 1 + User Story 2)

1. Complete Phase 1: Setup (`T001`–`T003`).
2. Complete Phase 2: Foundational (`T004`–`T009`).
3. Complete Phase 3: User Story 1 (`T010`–`T016`) → **STOP and VALIDATE** RAG + Guardrails + dual-mode `POST /agent/query` & `POST /agent/context` with Ollama.
4. Complete Phase 4: User Story 2 (`T017`–`T021`) → **STOP and VALIDATE** natural greetings & strict out-of-domain/mixed-greeting cutoffs.

### Incremental Delivery

5. Complete Phase 5: User Story 3 (`T022`–`T025`) → Validate non-linear character creation & 1:1 MongoDB persistence across restarts.
6. Complete Phase 6: User Story 4 (`T026`–`T030`) → Validate strict `.env` startup failure, non-blocking `/health`, and FR-014 structured logging.
7. Complete Phase 7: Polish (`T031`–`T033`) → Run full `pytest` suites and `quickstart.md` validation.

---

## Phase 8: Reconciliación v4.0.0 — Tono Natural, Hechizos Deterministas, Contexto ~8k, Workflow por Nodos, Campañas y Notas

- [X] T034 Actualizar `agent/src/dmai_agent/graph/prompts.py` y `agent/src/dmai_agent/config.py` para calibrar temperatura conversacional (`> 0.0`) y tono natural colaborativo en español (validando dudas del jugador e introduciendo tablas/escalas en lenguaje natural), manteniendo determinismo (`0.0`) en clasificación y hechizos (FR-019)
- [X] T035 [P] Implementar formateador Markdown determinista para **1 hechizo** vs. **lista/tabla resumida** (indicando campos ausentes sin inventar) en `agent/src/dmai_agent/graph/rules_rag/` y `agent/src/dmai_agent/tools/csv_mongo_tool.py` (FR-020)
- [X] T036 Implementar gestor de presupuesto de contexto ~8k, detección de continuidad vs. nuevo tema y resúmenes persistidos (`session_summaries`) en `agent/src/dmai_agent/persistence/mongo_store.py` y `agent/src/dmai_agent/graph/workflow.py` (FR-021)
- [X] T037 [P] Implementar `HistorySearchTool` en `agent/src/dmai_agent/tools/` y endpoint `POST /agent/sessions/{session_key}/history/search` en `agent/src/dmai_agent/api/app.py` estrictamente aislado por `session_key` / `owner_user_id` (FR-022)
- [X] T038 Evolucionar `agent/src/dmai_agent/graph/character_flow.py` a workflow por nodos ordenados y validados contra catálogos (manteniendo actualizaciones directas explícitas) (FR-023)
- [X] T039 [P] Implementar esquemas y CRUD en MongoDB (`campaigns`, `saved_notes`) con aislamiento por `owner_user_id` y `session_key` en `agent/src/dmai_agent/persistence/schemas.py`, `mongo_store.py` y `api/app.py` (FR-024)
- [X] T040 Añadir pruebas unitarias e integración en `agent/tests/` cubriendo formato determinista de 1 hechizo vs. lista, tono natural con diferenciación de 3 estados, búsqueda aislada de historial, presupuesto ~8k, workflow por nodos y CRUD de campañas/notas

---

## Phase 9: Control Dinámico de Inferencia desde Python (`rol-qwen3:latest`, `num_ctx = 8192`)

**Purpose**: Controlar dinámicamente `temperature`, `think` y `options` opcionales por tipo de tarea sobre el modelo único `rol-qwen3:latest` sin añadir modelos ni forzar reasignaciones de *KV cache*, y reconciliar `DeterministicLLMClient` (FR-002, FR-025).

- [X] T041 Extender `OllamaLLMClient.generate()` y `generate_with_tools()` en `agent/src/dmai_agent/llm/ollama_client.py` para aceptar `options` opcionales (`num_predict`, `repeat_penalty`, `top_k`, `top_p`, y `num_ctx <= 8192` validado), manteniendo `num_ctx` estable salvo requerimiento explícito del código
- [X] T042 Reconciliar `DeterministicLLMClient.generate()` y `generate_with_tools()` en `agent/src/dmai_agent/llm/ollama_client.py` para aceptar y reenviar `temperature`, `think` y `options` explícitos sin sobrescribir con `0.0` cuando el llamador seleccione otro perfil
- [X] T043 [P] Definir y aplicar perfiles de inferencia por tarea (`structured_routing`: `temperature=0.0`, `think=False`, `num_predict` acotado; `conversational_rag`: temperatura baja controlada y `options` calibradas) en `agent/src/dmai_agent/graph/workflow.py` y `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- [X] T044 Añadir pruebas unitarias en `agent/tests/unit/test_ollama_client.py` verificando `options` opcionales, validación de `num_ctx <= 8192`, `think` por llamada y preservación de `temperature`/`think`/`options` explícitos en `DeterministicLLMClient`

---

## Phase 10: Convergence

- [X] T045 Update or fix the 11 failing tests in `agent` (`tests/integration/test_api_agent.py` service auth headers, `tests/integration/test_admin_api.py` `ADMIN_PASSWORD_HASH`, `tests/unit/test_csv_mongo_tool.py` expected CSV count `20`, `tests/unit/test_harness_security.py` default threshold `0.25`, `tests/unit/test_langgraph_flow.py` updated `ANTI_CONTAMINATION_SYSTEM_PROMPT` assertions, and `tests/unit/test_v4_features.py` `Escuela` column & mixed CSV/Qdrant spell formatting) and confirm `uv run pytest` passes per Constitution V (partial)
- [X] T046 Implement session auto-summarization persistence (or HTTP endpoint) for `session_summaries` and inject `[RESUMEN DE SESIÓN]` in `build_user_context_prompt` in `agent/src/dmai_agent/graph/prompts.py` and `agent/src/dmai_agent/graph/workflow.py` per Constitution IV (partial)
- [X] T047 Wire on-demand `HistorySearchTool` results into the prompt/context builder (instead of discarding `history` via `_ = history` in `agent/src/dmai_agent/graph/prompts.py`) while keeping non-history queries stateless per Constitution IV (partial)
- [X] T048 Align diverging default values for `rules_rag_score_threshold`, `context_max_chars`, and `rules_rag` timeouts across `agent/src/dmai_agent/config.py`, `agent/src/dmai_agent/graph/rules_rag/subgraph.py`, `.env.example`, and `docker-compose.yml` per spec Audit Reconciliation (partial)
- [X] T049 Enforce numeric caps on character attributes and talents inside `agent/src/dmai_agent/graph/character_flow.py` per FR-007 (partial)
- [ ] T050 Run live end-to-end validation of the `"¿Cómo funciona el abrazo de las sombras?"` scenario against running Ollama, Qdrant, and MongoDB services and record the outcome per quickstart.md (partial)
