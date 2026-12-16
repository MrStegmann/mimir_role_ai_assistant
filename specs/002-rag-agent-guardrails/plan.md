# Implementation Plan: Agente Conversacional con Guardrails Anti-Alucinación, RAG para Ollama y Creación Guiada de Personajes

**Branch**: `002-rag-agent-guardrails` | **Date**: 2026-12-17 | **Spec**: [spec.md](file:///d:/Github/DMAI/specs/002-rag-agent-guardrails/spec.md)
**Input**: Feature specification from `/specs/002-rag-agent-guardrails/spec.md`

## Summary

Actualizar el servicio conversacional del agente (`api-agent` sobre **FastAPI**) y su integración con consumidores directos (como `discord-bot`) para que el flujo **RAG sobre Qdrant**, el contexto autorizado en **MongoDB** y todos los **guardrails anti-alucinación** operen de forma nativa con el LLM local **Ollama** configurado exclusivamente por variables de entorno (`OLLAMA_BASE_URL` y `OLLAMA_MODEL`, sin valores por defecto ni hardcoding en código).

El sistema implementa un **doble modo de exposición** (FR-001):
1. **Chat RAG completo en `api-agent` (`POST /agent/query`)**: Grafo determinista en **LangGraph** que:
   - Permite que **Ollama responda siempre con naturalidad a los saludos puros** (`greeting`), sin exigir recuperación en Qdrant ni plantillas rígidas.
   - Rechaza de forma determinista y sin invocar al LLM las consultas **fuera de dominio** (sistemas externos como D&D/Pathfinder/WoW, temas ajenos a Qdrant/MongoDB o *prompt injection*), manejando mensajes mixtos (saludo + fuera de dominio) sin responder al tema externo.
   - Ejecuta recuperación híbrida obligatoria en **Qdrant** (`QDRANT_URI`, `BAAI/bge-m3`, `RAG_SCORE_THRESHOLD`) y lectura autorizada en **MongoDB** (`MONGO_URI`, `MONGODB_DB`: solo historial y ficha 1:1 del propio `session_key` más metadatos no sensibles de `documents`, excluyendo `users` y otras sesiones).
   - Omite la llamada a Ollama cuando no hay fragmentos por encima del umbral ni datos aplicables en MongoDB, devolviendo `"No tengo datos sobre esa consulta en el manual"`.
   - Invoca a **Ollama** (`httpx.AsyncClient` hacia `POST /api/chat` con temperatura baja configurable) únicamente con el contexto validado, prohibiendo usar conocimiento previo o rellenar vacíos (declarando explícitamente que no tiene la información faltante) y garantizando citas de `payload.fuente`.
2. **Contexto y Guardrails para consumidores directos de Ollama (`POST /agent/context`)**: Endpoint tipado que ejecuta el mismo pre-filtro de dominio/saludos, recuperación en Qdrant y lectura autorizada en MongoDB, devolviendo la decisión de corte o los prompts validados (`system_prompt`, `user_prompt`, `sources`) para que `discord-bot` pueda invocar directamente a Ollama bajo las mismas garantías.

## Technical Context

**Language/Version**: Python 3.11+ (gestión de entorno y paquetes con `uv`)
**Primary Dependencies**: `fastapi`, `uvicorn[standard]`, `httpx`, `langgraph`, `langchain-core`, `motor`, `pymongo`, `qdrant-client`, `pydantic` (v2), `pydantic-settings`, `loguru`, `BAAI/bge-m3` (`transformers`, `torch` para embeddings híbridos en `api-agent`)
**Storage**:
- **Qdrant siempre a través de URI** (`QDRANT_URI` y `QDRANT_API` opcional) para recuperación híbrida del manual (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`).
- **MongoDB siempre a través de URI** (`MONGO_URI` y `MONGODB_DB` con `motor` async) para las colecciones propias de esta funcionalidad (`character_sessions` y `characters` con ficha 1:1 activa por `session_key`), además de lectura autorizada de metadatos no sensibles en `documents` (`001-corpus-rag-qdrant`), excluyendo estrictamente `users` y sesiones ajenas (cero TinyDB).
**Testing**: `pytest` + `pytest-asyncio` + `httpx` (`AsyncClient` / `ASGITransport` / mocks de Ollama `/api/chat`, Qdrant y MongoDB para pruebas unitarias e integración de concurrencia)
**Target Platform**: Linux container (Docker Compose `api-agent` y `discord-bot` conectándose a Ollama local vía `OLLAMA_BASE_URL`) / Windows desarrollo local
**Project Type**: Backend service module (`agent/`) + interfaz consumidora (`discord/`)
**Performance Goals**:
- `/health` y `/health/live` responden en `< 500 ms` incluso durante inferencias concurrentes hacia Ollama (FR-003, SC-006).
- Cortes deterministas (`out_of_domain_cutoff`, `no_data_cutoff`) responden en `< 1 s` sin invocar a Ollama (SC-006).
**Constraints**:
- `OLLAMA_BASE_URL` y `OLLAMA_MODEL` deben leerse exclusivamente desde `.env` vía `pydantic-settings`; está prohibido hardcodear URLs, nombres de modelo o valores por defecto en el código (FR-002, Constitución v3.0.0 Principio IV). Si falta cualquiera, el servicio debe fallar explícitamente al arrancar.
- Generación con baja aleatoriedad configurable (`OLLAMA_TEMPERATURE`, ej. `0.0`–`0.1`) y `InferenceGate` asíncrono no bloqueante para `/health` y cortes previos.
- Prohibido invocar Ollama en consultas informativas sin fragmentos válidos (`score >= RAG_SCORE_THRESHOLD`) ni datos en MongoDB (FR-007).
- Prohibido rellenar vacíos con conocimiento previo del LLM; ante datos ausentes debe indicar explícitamente que no tiene esa información (FR-008) y abstenerse de inferir reglas generales a partir de columnas o filas de tablas CSV no relacionadas (FR-018).
- Prevención de contaminación CSV y balance de presupuesto (`RAG_CONTEXT_MAX_CHARS`): `MongoCsvTool` no devuelve filas arbitrarias de respaldo cuando `search_text` no coincide (FR-015), el planificador omite tablas `*_spells` en preguntas de mecánicas generales (FR-016), el truncado de contexto reserva al menos el 50% del presupuesto para Qdrant cuando coexisten ambas fuentes (FR-017) y las trazas registran `dropped_docs_count` (FR-014).
- Citas obligatorias de `fuente` en respuestas basadas en Qdrant (FR-009).
- Perfil único de jugador (sin rutas, comandos ni privilegios de Máster) y degradación *stateless* si MongoDB no está disponible temporalmente.
**Scale/Scope**: Soporte multi-turno para sesiones de Discord (`discord:thread:<id>`, `discord:dm:<id>`) y Backoffice (`admin:<session_id>`), con ventana acotada de historial reciente (`SESSION_HISTORY_WINDOW`) y 1 ficha activa por sesión.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. RAG Obligatorio en Agente y Consumo Directo Controlado en Discord**: **PASS** — `api-agent` mantiene el grafo determinista en LangGraph (`validate_and_route → retrieve_from_qdrant → evaluate_threshold → generate_response | fixed_no_data_response`) para consultas informativas/personaje y habilita saludos naturales sin requerir Qdrant. Además, expone `POST /agent/context` para que `discord-bot` aplique los mismos guardrails y contexto validado antes de llamar directamente a Ollama.
- **II. Rol Único de Jugador y Aislamiento de Accesos**: **PASS** — Todos los endpoints y estados del agente operan bajo un único perfil uniforme de jugador (FR-013), aislando estrictamente los datos de MongoDB al `session_key` del solicitante (excluyendo `users` y otras sesiones, FR-006).
- **III. Backoffice Ligero y Autenticación Persistida en MongoDB**: **PASS** — Compatible con el Backoffice (`admin:<session_id>`) y con la colección `users` aislada exclusivamente para autenticación administrativa.
- **IV. Inferencia Local con Ollama (Cero Hardcoding en Código) y Persistencia Unificada por URI**: **PASS** — `OLLAMA_BASE_URL` y `OLLAMA_MODEL` se validan estrictamente desde `.env` mediante `pydantic-settings` sin defaults ni valores hardcodeados, fallando al arrancar si faltan. Qdrant vía `QDRANT_URI` y MongoDB vía `MONGO_URI` (`motor`) sin TinyDB.
- **V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable**: **PASS** — Esquemas Pydantic v2 para Ollama (`/api/chat`), `POST /agent/query` y `POST /agent/context`, cero credenciales o IDs reales en `specs/`, trazabilidad estructurada en `loguru` (FR-014) y suite verificable en `pytest` + `pytest-asyncio`.
- **Post-Design Re-check**: **PASS** — `research.md`, `data-model.md`, `contracts/agent-api-contracts.md` y `quickstart.md` cumplen íntegramente los 5 principios de la Constitución v3.0.0.

## Project Structure

### Documentation (this feature)

```text
specs/002-rag-agent-guardrails/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/
│   └── agent-api-contracts.md
└── tasks.md             # Phase 2 output (/speckit-tasks command)
```

### Source Code (repository root)

```text
docker-compose.yml       # Servicios api-agent y discord-bot con OLLAMA_BASE_URL, OLLAMA_MODEL, QDRANT_URI y MONGO_URI
.env.example             # Variables sanitizadas con OLLAMA_BASE_URL= y OLLAMA_MODEL= vacíos (sin defaults en código)

agent/
├── pyproject.toml       # fastapi, uvicorn, httpx, langgraph, motor, pymongo, qdrant-client, pydantic-settings, loguru
├── src/
│   └── dmai_agent/
│       ├── config.py                  # Settings con OLLAMA_BASE_URL, OLLAMA_MODEL obligatorios (sin defaults), OLLAMA_TEMPERATURE, QDRANT_URI, MONGO_URI
│       ├── rag/                       # (Preexistente de 001-corpus-rag-qdrant: Qdrant URI, BAAI/bge-m3 y DocumentRegistry en MongoDB)
│       ├── llm/
│       │   ├── __init__.py
│       │   └── ollama_client.py       # OllamaLLMClient async (httpx.AsyncClient -> POST /api/chat) implementando LLMClient
│       ├── persistence/
│       │   ├── __init__.py
│       │   ├── schemas.py             # CharacterSheet, CharacterSession, ConversationTurn, compute_next_suggested_step
│       │   └── mongo_store.py         # MongoPersistenceService (motor async vía MONGO_URI, ámbito estricto por session_key)
│       ├── tools/
│       │   ├── __init__.py
│       │   └── csv_mongo_tool.py      # MongoCsvTool (sin fallback top-N en search_text sin coincidencia; score diferenciado)
│       ├── graph/
│       │   ├── __init__.py
│       │   ├── state.py               # IntentType (greeting, out_of_domain, character_creation, rules_query) y AgentGraphState
│       │   ├── prefilter.py           # DomainPreFilter determinista (saludos naturales vs mixtos, fuera de dominio, inyección, personaje)
│       │   ├── prompts.py             # Prompts estrictos para Ollama (saludo natural, cero relleno de vacíos, abstención ante tablas CSV)
│       │   ├── character_flow.py      # Lógica no lineal de actualización de ficha y confirmación de reinicio
│       │   └── workflow.py            # StateGraph LangGraph + balance de presupuesto CSV/Qdrant y logging dropped_docs_count
│       └── api/
│           ├── __init__.py
│           ├── schemas.py             # AgentQueryRequest/Response, GuardedContextRequest/Response, HealthResponse
│           └── app.py                 # FastAPI app con OllamaLLMClient en lifespan y rutas /health, /agent/query, /agent/context
└── tests/
    ├── conftest.py
    ├── unit/
    │   ├── test_ollama_config.py      # Validación estricta de OLLAMA_BASE_URL y OLLAMA_MODEL sin defaults
    │   ├── test_ollama_client.py      # Contrato httpx hacia /api/chat, temperatura baja y errores tipados
    │   ├── test_prefilter.py          # Saludos puros, saludo + fuera de dominio, sistemas externos, prompt injection, personaje
    │   ├── test_langgraph_flow.py     # Saludos naturales con Ollama, umbral Qdrant, corte sin Ollama, cero relleno, citas
    │   ├── test_character_flow.py     # Flujo no lineal, sugerencia de paso, confirmación de reinicio
    │   └── test_mongo_store.py        # Aislamiento estricto por session_key, exclusión de users/otras sesiones, degradación stateless
    └── integration/
        └── test_api_agent.py          # /health no bloqueante durante inferencia Ollama, E2E /agent/query y /agent/context

discord/
└── src/
    └── dmai_discord/
        ├── config.py                  # OLLAMA_BASE_URL y OLLAMA_MODEL obligatorios sin defaults + AGENT_API_URL opcional/configurada
        ├── ollama_client.py           # Cliente directo hacia Ollama /api/chat usando contexto/guardrails validados
        └── bot.py                     # Consumo de contexto/guardrails validados antes de invocar a Ollama
```

**Structure Decision**: Se actualiza `agent/src/dmai_agent/` sustituyendo la inferencia acoplada a `Qwen/Qwen2.5-0.5B-Instruct` por `OllamaLLMClient` configurable únicamente por `.env`, añadiendo la preparación y exposición dual-mode de contexto y guardrails (`POST /agent/context`) para que tanto `api-agent` como consumidores directos de Ollama (`discord-bot`) compartan exactamente las mismas reglas de dominio, umbral Qdrant, aislamiento MongoDB y cero relleno de vacíos.

## Complexity Tracking

No hay violaciones a la Constitución v3.0.0 que requieran justificación.
