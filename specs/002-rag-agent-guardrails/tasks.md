# Tasks: Agente Conversacional con Guardrails Anti-Alucinación y Creación Guiada de Personajes

**Input**: Design documents from `/specs/002-rag-agent-guardrails/`
**Prerequisites**: `plan.md` (required), `spec.md` (required for user stories), `research.md`, `data-model.md`, `contracts/agent-api-contracts.md`, `quickstart.md`

**Tests**: Included per `plan.md`, `spec.md` (SC-001 a SC-005), and Constitution Principle V (`pytest` + `pytest-asyncio` + `httpx`).

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3, US4)
- Include exact file paths in descriptions and explicit `data-model.md` (`Entity.field`) citations for constrained fields.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project dependencies, sanitized environment variables with fixed ultralight model, container service, and package structure

- [X] T001 Update Python dependencies (`fastapi`, `uvicorn[standard]`, `langgraph`, `langchain-huggingface`, `langchain-core`, `accelerate`, `bitsandbytes`, `motor`, `pymongo`, and dev `httpx`) in `agent/pyproject.toml`
- [X] T002 [P] Set `LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct`, `LLM_QUANTIZATION`, `LLM_DEVICE`, `LLM_MAX_NEW_TOKENS`, `HF_TOKEN`, `QDRANT_URI`, `QDRANT_API`, `MONGO_URI`, `MONGODB_DB`, and `SESSION_HISTORY_WINDOW` in `.env.example` without sensitive values
- [X] T003 [P] Configure `api-agent` service definition in `docker-compose.yml` with `./hf_cache:/root/.cache/huggingface`, `start_period: 300s`, `QDRANT_URI`, `QDRANT_API`, and `MONGO_URI` (without mandatory local `qdrant` or `mongodb` containers)
- [X] T004 [P] Create subpackage `__init__.py` files for `agent/src/dmai_agent/llm/__init__.py`, `agent/src/dmai_agent/persistence/__init__.py`, `agent/src/dmai_agent/graph/__init__.py`, and `agent/src/dmai_agent/api/__init__.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core configuration, graph state, HTTP contracts, and shared test fixtures required before ANY user story

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T005 Enforce fixed ultralight model `Settings.llm_model_id` (`Literal["Qwen/Qwen2.5-0.5B-Instruct"]`) and URI settings `Settings.qdrant_uri`, `Settings.qdrant_api`, `Settings.llm_quantization`, `Settings.llm_device`, `Settings.llm_max_new_tokens`, `Settings.rag_score_threshold`, `Settings.mongo_uri`, `Settings.mongodb_db`, and `Settings.session_history_window` in `agent/src/dmai_agent/config.py` per `data-model.md`
- [X] T006 [P] Define `AgentGraphState` `TypedDict` in `agent/src/dmai_agent/graph/state.py` citing `AgentGraphState.session_key`, `AgentGraphState.query`, `AgentGraphState.intent`, `AgentGraphState.history`, `AgentGraphState.character_sheet`, `AgentGraphState.retrieved_docs`, `AgentGraphState.valid_docs`, `AgentGraphState.max_score`, `AgentGraphState.sources`, `AgentGraphState.decision`, `AgentGraphState.response`, `AgentGraphState.llm_invoked`, and `AgentGraphState.persistence_available` in `data-model.md`
- [X] T007 [P] Define Pydantic v2 HTTP schemas in `agent/src/dmai_agent/api/schemas.py` citing `AgentQueryRequest.session_key`, `AgentQueryRequest.query`, `AgentQueryResponse.session_key`, `AgentQueryResponse.response`, `AgentQueryResponse.intent`, `AgentQueryResponse.decision`, `AgentQueryResponse.sources`, `AgentQueryResponse.max_score`, `AgentQueryResponse.llm_invoked`, `AgentQueryResponse.persistence_available`, `AgentQueryResponse.character_sheet`, `AgentQueryResponse.next_suggested_step`, `HealthResponse.status`, `HealthResponse.model_loaded`, `HealthResponse.model_id`, `HealthResponse.quantization_active`, `HealthResponse.qdrant_connected`, `HealthResponse.mongodb_connected`, `CharacterSheetResponse.session_key`, `CharacterSheetResponse.character_sheet`, `CharacterSheetResponse.next_suggested_step`, and `CharacterSheetResponse.persistence_available` in `data-model.md` (and `contracts/agent-api-contracts.md`)
- [X] T008 [P] Define `LLMClient` protocol in `agent/src/dmai_agent/llm/chat_model.py` (`async def generate(system_prompt: str, user_prompt: str) -> str` and `def close() -> None` per `contracts/agent-api-contracts.md`)
- [X] T009 [P] Create shared test fixtures and deterministic doubles (`Qwen/Qwen2.5-0.5B-Instruct` mock `LLMClient`, mock `HybridRetriever`, sample `SearchResult` chunks) in `agent/tests/conftest.py`

**Checkpoint**: Foundation ready — user story implementation can now begin

---

## Phase 3: User Story 1 - Consulta Obligatoria al Manual y Respuestas Citadas (Priority: P1) 🎯 MVP

**Goal**: Garantizar que toda consulta válida de reglas pase obligatoriamente por `HybridRetriever.search` en Qdrant vía `QDRANT_URI` antes de invocar generación y devuelva una respuesta estrictamente fundamentada con citas `fuente` extraídas de los metadatos.

**Independent Test**: Enviar consultas válidas sobre reglas del manual y verificar en la traza y respuesta que Qdrant se consulta antes del LLM, la respuesta omite mecánicas externas y contiene el bloque `Fuentes del manual:` con los valores `payload.fuente` recuperados.

### Tests for User Story 1

- [X] T010 [P] [US1] Write unit tests for mandatory Qdrant retrieval before LLM generation, strict prompt context, ambiguous-query anti-contamination evaluation (`US1-AS3`), and deterministic `Fuentes del manual:` citation formatting in `agent/tests/unit/test_langgraph_flow.py`

### Implementation for User Story 1

- [X] T011 [P] [US1] Implement anti-contamination system prompt, user context builder (`[CONTEXTO DEL MANUAL]`), and deterministic `format_sources_block` helper in `agent/src/dmai_agent/graph/prompts.py`
- [X] T012 [US1] Implement `retrieve_from_qdrant`, `evaluate_threshold`, and `generate_response` nodes plus base `StateGraph` compilation and structured `loguru` tracing (`session_key`, `intent`, `decision`, `evaluated_scores`, `max_score`, `score_threshold`, `sources`, `llm_invoked`, `persistence_available`, `latency_ms`) in `agent/src/dmai_agent/graph/workflow.py` (depends on T006, T008, T011)
- [X] T013 [US1] Create FastAPI app with `POST /agent/query` and `GET /health` endpoints enforcing single player profile (no Master routes/params) in `agent/src/dmai_agent/api/app.py` (depends on T007, T012)

**Checkpoint**: User Story 1 is functional and independently testable (MVP core RAG Tool-First + citations)

---

## Phase 4: User Story 2 - Corte Determinista ante Falta de Datos y Consultas Fuera de Dominio (Priority: P1)

**Goal**: Cortar determinísticamente sin invocar el LLM ante consultas fuera de dominio, sistemas externos (D&D, Pathfinder, WoW), intentos de prompt injection, saludos/ayuda y resultados por debajo de `rag_score_threshold`.

**Independent Test**: Enviar consultas sin cobertura en el manual, consultas bajo umbral, preguntas fuera de dominio (recetas, D&D 5e) y saludos; verificar `llm_invoked=False`, mensaje exacto `"No tengo datos sobre esa consulta en el manual"` en cortes sin datos, y latencia `< 1 s`.

### Tests for User Story 2

- [X] T014 [P] [US2] Write unit tests for `DomainPreFilter` covering greetings/help, out-of-domain topics, external RPG systems, prompt injection attempts, and character-creation intent in `agent/tests/unit/test_prefilter.py`
- [X] T015 [P] [US2] Extend `agent/tests/unit/test_langgraph_flow.py` with tests for `no_data_cutoff` exact message, partial threshold filtering (`valid_docs` vs `retrieved_docs`), `out_of_domain_cutoff`, and `help_template` with `llm_invoked=False`

### Implementation for User Story 2

- [X] T016 [P] [US2] Implement deterministic `DomainPreFilter.classify()` (regex/keyword normalization, `< 5 ms`, no LLM) and fixed response templates (`NO_DATA_MESSAGE`, `OUT_OF_DOMAIN_MESSAGE`, `HELP_TEMPLATE`) in `agent/src/dmai_agent/graph/prefilter.py`
- [X] T017 [US2] Wire `validate_and_route`, `fixed_help_response`, `fixed_out_of_domain_response`, and `fixed_no_data_response` conditional edges into `StateGraph` in `agent/src/dmai_agent/graph/workflow.py` (depends on T012, T016)

**Checkpoint**: User Stories 1 AND 2 both work independently with zero-hallucination deterministic cutoffs

---

## Phase 5: User Story 3 - Asistencia Guiada para Creación de Personajes y Persistencia de Sesiones (Priority: P2)

**Goal**: Permitir creación guiada no lineal de personajes (modificando cualquier campo en cualquier orden con sugerencia del siguiente paso), persistiendo historial acotado y ficha 1:1 activa en MongoDB vía `MONGO_URI` por `session_key`, con confirmación de reinicio y degradación *stateless* si MongoDB no está disponible.

**Independent Test**: Simular múltiples turnos de creación de personaje bajo un `session_key`, reiniciar el estado en memoria verificando recuperación desde MongoDB, probar confirmación de reinicio de ficha 1:1 y verificar degradación con aviso cuando MongoDB falla.

### Tests for User Story 3

- [X] T018 [P] [US3] Write unit tests for `MongoPersistenceService` (1:1 active sheet constraint, `recent_messages` window truncation, `archive_and_reset_character`, and `PyMongoError` graceful degradation) in `agent/tests/unit/test_mongo_store.py`
- [X] T019 [P] [US3] Write unit tests for non-linear sheet updates, `compute_next_suggested_step`, and reset confirmation flow in `agent/tests/unit/test_character_flow.py`

### Implementation for User Story 3

- [X] T020 [P] [US3] Implement MongoDB Pydantic schemas and `compute_next_suggested_step` in `agent/src/dmai_agent/persistence/schemas.py` citing `ConversationTurn.role`, `ConversationTurn.content`, `ConversationTurn.timestamp`, `ConversationTurn.sources`, `CharacterSession.session_key`, `CharacterSession.channel_type`, `CharacterSession.recent_messages`, `CharacterSession.active_character_id`, `CharacterSession.pending_reset_confirmation`, `CharacterSession.created_at`, `CharacterSession.updated_at`, `CharacterSheet.character_id`, `CharacterSheet.session_key`, `CharacterSheet.status`, `CharacterSheet.name`, `CharacterSheet.raza_linaje`, `CharacterSheet.atributos`, `CharacterSheet.talentos`, `CharacterSheet.rasgos_positivos`, `CharacterSheet.rasgos_negativos`, `CharacterSheet.profesion`, `CharacterSheet.hechizos`, `CharacterSheet.aptitudes_heroicas`, `CharacterSheet.updated_at`, and `CharacterSheet.created_at` in `data-model.md`
- [X] T021 [US3] Implement `MongoPersistenceService` (`motor` async via `MONGO_URI` and `MONGODB_DB`, `serverSelectionTimeoutMS=2000`, unique index on `character_sessions.session_key`, partial unique index on `characters.(session_key, status)` for `status="active"`, `load_session_context`, `save_turn`, `archive_and_reset_character`, and `PyMongoError` graceful fallback) in `agent/src/dmai_agent/persistence/mongo_store.py` (depends on T005, T020)
- [X] T022 [P] [US3] Implement deterministic regex-based non-linear character sheet update extraction (`apply_non_linear_updates` / `resolve_character_turn`), sheet summary rendering, and reset confirmation handling in `agent/src/dmai_agent/graph/character_flow.py` (depends on T020)
- [X] T023 [US3] Integrate session loading, deterministic `is_pure_sheet_action` routing (`decision="sheet_action"`, `llm_invoked=False` even when `valid_docs == []`), character context injection into prompts, turn saving, and persistence unavailability notice suffix in `agent/src/dmai_agent/graph/workflow.py` (depends on T017, T021, T022)
- [X] T024 [US3] Add `GET /agent/sessions/{session_key}/character` endpoint (`200 OK`, `404 Not Found` when MongoDB is available without active sheet, `503 Service Unavailable` when `persistence_available=False`, `422` on invalid `session_key`) and MongoDB client lifecycle management in `agent/src/dmai_agent/api/app.py` (depends on T013, T021, T023)

**Checkpoint**: User Story 3 works independently with persistent multi-turn character creation and graceful stateless degradation

---

## Phase 6: User Story 4 - Disponibilidad Continua y Ejecución Local Determinista del Modelo Ultraligero (Priority: P2)

**Goal**: Cargar siempre el modelo ultraligero `Qwen/Qwen2.5-0.5B-Instruct` una única vez en segundo plano durante el `lifespan` (`DeferredLocalLLMClient`) usando `dtype=` nativo (`BitsAndBytesConfig` en CUDA o fallback CPU `fp32`), ejecutar generación determinista (`do_sample=False`) serializada con `asyncio.Lock` + `asyncio.to_thread`, y mantener `/health` no bloqueante (`< 500 ms`).

**Independent Test**: Verificar en pruebas unitarias e integración que `Qwen/Qwen2.5-0.5B-Instruct` se calienta una única vez sin bloquear el arranque ni `/health`, usa `dtype=` sin advertencias deprecadas y se libera al cerrar.

### Tests for User Story 4

- [X] T025 [P] [US4] Write unit tests for quantization selection (`4bit`, `8bit`, `fp16`, `bf16`, `fp32`, `auto`) using `dtype=`, CPU/fp32 fallback when CUDA is unavailable, and resource cleanup on close in `agent/tests/unit/test_llm_loader.py`
- [X] T026 [P] [US4] Write FastAPI integration tests for non-blocking background warmup (`DeferredLocalLLMClient`), concurrent `GET /health` response (`< 500 ms`) during slow inference, deterministic cutoffs latency (`< 1 s` per `SC-002`), `503` handling on MongoDB outage in `GET /agent/sessions/{session_key}/character`, compose `hf_cache`/`start_period`, and E2E `POST /agent/query` in `agent/tests/integration/test_api_agent.py` (depends on T024, T029)

### Implementation for User Story 4

- [X] T027 [P] [US4] Implement `LoadedModelHandle` and `load_local_model()` (`AutoTokenizer`, `AutoModelForCausalLM` with `dtype=`, `BitsAndBytesConfig` for `4bit`/`8bit`, CPU `torch.float32` fallback, and `gc.collect()`/`torch.cuda.empty_cache()` cleanup) in `agent/src/dmai_agent/llm/loader.py` (depends on T005)
- [X] T028 [US4] Implement `LocalLLMClient` (`langchain_huggingface.HuggingFacePipeline` + `ChatHuggingFace`, `do_sample=False`, `temperature=None`, `top_p=None`, `max_new_tokens`, `asyncio.Lock` + `asyncio.to_thread`) in `agent/src/dmai_agent/llm/chat_model.py` (depends on T008, T027)
- [X] T029 [US4] Wire `DeferredLocalLLMClient` (`Qwen/Qwen2.5-0.5B-Instruct`), URI-based `Qdrant` and `MongoPersistenceService` (removing TinyDB references in `AgentRuntime`), and live `HealthResponse` reporting in `agent/src/dmai_agent/api/app.py` (depends on T024, T027, T028)

**Checkpoint**: All user stories (US1–US4) are independently functional and verified

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Container build readiness, end-to-end validation, and full test suite verification

- [X] T030 [P] Create container build file `agent/Dockerfile` for the `api-agent` service referenced in `docker-compose.yml`
- [X] T031 Run full automated test suite (`uv run pytest`) from `agent/` and verify all unit and integration tests pass with `Qwen/Qwen2.5-0.5B-Instruct` and zero TinyDB dependencies
- [X] T032 Validate end-to-end commands and edge cases documented in `specs/002-rag-agent-guardrails/quickstart.md`
