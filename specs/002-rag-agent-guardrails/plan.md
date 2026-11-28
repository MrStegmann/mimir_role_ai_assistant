# Implementation Plan: Agente Conversacional con Guardrails Anti-Alucinación y Creación Guiada de Personajes

**Branch**: `002-rag-agent-guardrails` | **Date**: 2026-11-27 | **Spec**: [spec.md](file:///d:/Github/DMAI/specs/002-rag-agent-guardrails/spec.md)
**Input**: Feature specification from `/specs/002-rag-agent-guardrails/spec.md`

## Summary

Implementar el servicio conversacional del agente sobre **FastAPI** (`api-agent`) utilizando siempre el modelo local ultraligero **`Qwen/Qwen2.5-0.5B-Instruct`** con calentamiento único no bloqueante en segundo plano durante el `lifespan` (`DeferredLocalLLMClient`, `transformers` con `dtype` nativo, `accelerate`, `bitsandbytes` opcional en CUDA y `langchain-huggingface`), generación determinista serializada mediante `asyncio.Lock` + `asyncio.to_thread`, grafo **LangGraph** *Tool-First* con pre-filtro determinista de dominio/saludos/creación de personaje, consulta obligatoria a **Qdrant conectado siempre por URI** (`QDRANT_URI` + `QDRANT_API` opcional), corte determinista `"No tengo datos sobre esa consulta en el manual"` por debajo de `RAG_SCORE_THRESHOLD`, citas garantizadas desde metadatos `fuente`, y persistencia asíncrona en **MongoDB conectado siempre por URI** (`MONGO_URI` y `MONGODB_DB` vía `motor`, sin TinyDB) para sesiones y fichas de personaje 1:1 con degradación *stateless* ante indisponibilidad temporal.

## Technical Context

**Language/Version**: Python 3.11+ (gestión de entorno y paquetes con `uv`)
**Primary Dependencies**: `fastapi`, `uvicorn[standard]`, `langgraph`, `langchain-huggingface`, `langchain-core`, `transformers`, `accelerate`, `bitsandbytes`, `torch`, `motor`, `pymongo`, `qdrant-client`, `pydantic` (v2), `pydantic-settings`, `loguru`
**Storage**:
- **Qdrant siempre a través de URI** (`QDRANT_URI` y `QDRANT_API` opcional) para recuperación híbrida del manual.
- **MongoDB siempre a través de URI** (`MONGO_URI` y `MONGODB_DB` con `motor` async) para las colecciones propias de esta funcionalidad (`character_sessions` y `characters` con ficha 1:1 activa por `session_key`), reutilizando en `AgentRuntime` la colección preexistente `documents` (`001-corpus-rag-qdrant`, cero TinyDB).
**Testing**: `pytest` + `pytest-asyncio` + `httpx` (`AsyncClient` / `ASGITransport` para pruebas de FastAPI, calentamiento en segundo plano y concurrencia)
**Target Platform**: Linux container (Docker Compose `api-agent` con volumen `./hf_cache`) / Windows desarrollo local
**Project Type**: Backend service module (`agent/`) desplegable en Docker Compose consumiendo Qdrant y MongoDB por URI
**Performance Goals**:
- `/health` responde en `< 500 ms` tanto durante el calentamiento inicial en segundo plano como durante inferencias LLM en curso (SC-005).
- Cortes deterministas (fuera de dominio, saludos/ayuda, umbral Qdrant no alcanzado) responden en `< 1 s` sin invocar el LLM (SC-002).
**Constraints**:
- Modelo generativo local único y obligatorio: **`Qwen/Qwen2.5-0.5B-Instruct`** (`LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct`), cargado una sola vez mediante calentamiento diferido y liberado al detenerse.
- Generación determinista (`do_sample=False`) serializada con `asyncio.Lock` + `asyncio.to_thread`.
- Cero invocación del LLM sin fragmentos válidos (`score >= rag_score_threshold`) recuperados de Qdrant.
- Conexión a MongoDB y Qdrant exclusivamente por URI; cero uso de TinyDB; cero exposición de datos sensibles en especificaciones o reportes de bugs.
- Perfil único de jugador (sin rutas, comandos ni privilegios de Máster) y degradación con gracia si MongoDB no está disponible temporalmente.
**Scale/Scope**: Soporte multi-turno para sesiones de Discord (`discord:thread:<id>`, `discord:dm:<id>`) y Backoffice (`admin:<session_id>`), con ventana acotada de historial reciente (`SESSION_HISTORY_WINDOW`) y 1 ficha activa por sesión.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Cero Invención y RAG Obligatorio (Tool-First)**: **PASS** — El grafo `StateGraph` de LangGraph fuerza determinísticamente `validate_and_route → retrieve_from_qdrant → evaluate_threshold → generate_response | fixed_no_data_response`. Ninguna respuesta generativa se produce sin fragmentos por encima de `rag_score_threshold`; si no hay fragmentos válidos, se corta antes del LLM y se devuelve `"No tengo datos sobre esa consulta en el manual"`.
- **II. Rol Único de Jugador y Aislamiento de Accesos**: **PASS** — Todos los endpoints y estados del agente operan bajo un único perfil uniforme de jugador (FR-012), sin comandos ni bifurcaciones de Máster.
- **III. Backoffice Ligero y Autenticación Persistida en MongoDB**: **PASS** — Compatible con el Backoffice y con persistencia unificada en MongoDB (`admin:<session_id>`).
- **IV. Inferencia Ultraligera Fija y Persistencia Unificada por URI**: **PASS** — Modelo ultraligero obligatorio `Qwen/Qwen2.5-0.5B-Instruct` con calentamiento único no bloqueante (`DeferredLocalLLMClient`) sobre PyTorch + `transformers` (`dtype` nativo) + `langchain-huggingface`; Qdrant vía `QDRANT_URI`; MongoDB vía `MONGO_URI` (`motor`) sin TinyDB.
- **V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable**: **PASS** — Esquemas Pydantic v2, configuración tipada con `pydantic-settings` sin credenciales expuestas en documentación, trazabilidad estructurada en `loguru` y suite completa en `pytest` + `pytest-asyncio`.
- **Post-Design Re-check**: **PASS** — `research.md`, `data-model.md` y `contracts/agent-api-contracts.md` cumplen íntegramente los 5 principios y el stack aprobado en la Constitución v2.0.0.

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
docker-compose.yml       # Servicio api-agent con ./hf_cache, start_period: 300s, QDRANT_URI y MONGO_URI
.env.example             # Variables sanitizadas con LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct, QDRANT_URI y MONGO_URI

agent/
├── Dockerfile
├── pyproject.toml       # fastapi, uvicorn, langgraph, langchain-huggingface, accelerate, bitsandbytes, motor, pymongo (sin tinydb)
├── src/
│   └── dmai_agent/
│       ├── __init__.py
│       ├── config.py                  # Settings con LLM_MODEL_ID="Qwen/Qwen2.5-0.5B-Instruct", QDRANT_URI, MONGO_URI, MONGODB_DB
│       ├── rag/                       # (Preexistente de 001-corpus-rag-qdrant: Qdrant URI y DocumentRegistry en MongoDB)
│       ├── llm/
│       │   ├── __init__.py
│       │   ├── loader.py              # Carga única de Qwen/Qwen2.5-0.5B-Instruct con dtype nativo y fallback CPU/fp32
│       │   └── chat_model.py          # Wrapper determinista langchain-huggingface + asyncio.Lock + to_thread
│       ├── persistence/
│       │   ├── __init__.py
│       │   ├── schemas.py             # CharacterSheet, CharacterSession, ConversationTurn, compute_next_suggested_step
│       │   └── mongo_store.py         # MongoPersistenceService (motor async vía MONGO_URI) + degradación con gracia
│       ├── graph/
│       │   ├── __init__.py
│       │   ├── state.py               # AgentGraphState (TypedDict)
│       │   ├── prefilter.py           # DomainPreFilter determinista (saludos, fuera de dominio, inyección, personaje)
│       │   ├── prompts.py             # System prompt estricto anti-contaminación y formateo de citas desde metadata
│       │   ├── character_flow.py      # Lógica no lineal de actualización de ficha y confirmación de reinicio
│       │   └── workflow.py            # StateGraph LangGraph Tool-First + trazabilidad loguru
│       └── api/
│           ├── __init__.py
│           ├── schemas.py             # AgentQueryRequest, AgentQueryResponse, HealthResponse, CharacterSheetResponse
│           └── app.py                 # FastAPI app con DeferredLocalLLMClient en lifespan y rutas /health, /agent/*
└── tests/
    ├── conftest.py
    ├── unit/
    │   ├── test_llm_loader.py         # Selección de cuantización con dtype, fallback CPU y liberación en cierre
    │   ├── test_prefilter.py          # Saludos, fuera de dominio, sistemas externos, prompt injection, personaje
    │   ├── test_langgraph_flow.py     # Tool-First obligatorio, umbral Qdrant, corte exacto, citas de fuentes
    │   ├── test_character_flow.py     # Flujo no lineal, sugerencia de paso, confirmación de reinicio
    │   └── test_mongo_store.py        # Persistencia 1:1, ventana de historial y degradación stateless
    └── integration/
        └── test_api_agent.py          # Warmup diferido en lifespan, /health no bloqueante, E2E /agent/query y compose check
```

**Structure Decision**: Se estructura el paquete `agent/src/dmai_agent/` con los subpaquetes `llm/`, `persistence/`, `graph/` y `api/` junto a `rag/`, desplegado como el servicio `api-agent` en `docker-compose.yml` consumiendo Qdrant y MongoDB siempre a través de URI y almacenando en caché los pesos de `Qwen/Qwen2.5-0.5B-Instruct` y `BAAI/bge-m3` en `./hf_cache`.

## Complexity Tracking

No hay violaciones a la Constitución que requieran justificación.
