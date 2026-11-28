# Implementation Plan: Control de concurrencia, rate limiting y observabilidad operativa

**Branch**: `005-concurrency-health-observability` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/005-concurrency-health-observability/spec.md`

## Summary

Se añaden tres capas operativas sobre los servicios existentes (002 agente RAG, 003 bot Discord, 004 Backoffice):

1. **Concurrencia (HU-5.1 / T-5.1.1)**: una `InferenceGate` (semáforo FIFO con límite configurable, por defecto 1, y tiempo máximo de espera en cola) que envuelve la llamada al LLM en `AgentWorkflow`, compartida por Discord y Backoffice. Las escrituras a MongoDB se serializan con un `WriteSerializer` (`asyncio.Lock`) en los servicios de persistencia.
2. **Rate limiting (T-5.1.2)**: `UserRateLimiter` en memoria en el bot (`dmai_discord`), aplicado por `user_id` en DM e hilos privados antes de llamar al backend.
3. **Salud y trazabilidad (T-5.1.3)**: `GET /health` público con estado por componente (modelo, almacenamiento, base de datos, vectorial), 503 si falla cualquiera, timeout por componente; log estructurado `loguru` por consulta (solo metadatos) con `LOG_LEVEL` configurable y saneado de URIs/credenciales.

## Technical Context

**Language/Version**: Python 3.11+ (agente y bot), `uv` como gestor

**Primary Dependencies**: FastAPI, Pydantic v2 / `pydantic-settings`, LangGraph, `motor`, `qdrant-client`, `loguru`, `discord.py` 2.4+, `httpx` (sin dependencias nuevas)

**Storage**: MongoDB por URI (`users`, `documents`, `sessions`, `messages`, `character_sessions`, `characters`, `discord_threads`) y Qdrant por URI; el estado del rate limit es solo en memoria

**Testing**: `pytest` + `pytest-asyncio` (agent y discord), con simulación de peticiones simultáneas con `asyncio.gather` y dobles de prueba

**Target Platform**: Docker Compose (`api-agent`, `discord-bot`, `backoffice-web`) en un único equipo con hardware local

**Project Type**: Servicio web (backend FastAPI) + bot Discord + Backoffice (sin cambios de frontend)

**Performance Goals**: aviso de espera < 1 s (SC-004); `/health` < 5 s con un componente caído (SC-005); 20 consultas simultáneas sin error (SC-001)

**Constraints**: LLM `Qwen/Qwen2.5-0.5B-Instruct` fijo; CPU/GPU local; los logs no pueden contener texto de pregunta/respuesta, credenciales, tokens ni URIs

**Scale/Scope**: decenas de usuarios concurrentes, un único proceso `api-agent` (el límite de inferencia es por proceso)

Sin `NEEDS CLARIFICATION` pendientes: ver [research.md](research.md).

## Constitution Check

*GATE: Debe pasar antes de Phase 0. Re-evaluado tras Phase 1.*

| Principio / restricción | Evaluación |
|---|---|
| I. RAG obligatorio / cero invención | PASS: la gate solo envuelve la generación; el flujo Validación → Qdrant → Umbral → Generación/Corte no cambia. El aviso de "sistema ocupado" es respuesta fija, sin LLM |
| II. Rol único de jugador / aislamiento | PASS: el rate limit va después de la verificación de rol e identifica por `user_id`; sin excepciones por rol |
| III. Backoffice y admin autenticado | PASS: `/admin/*` sin cambios; `/health` público es una excepción documentada (spec FR-009) y solo expone estado genérico |
| IV. Inferencia fija y persistencia por URI | PASS: se mantiene `asyncio.Lock` + `to_thread` en `LocalLLMClient`; la gate añade el límite configurable por encima. Sin TinyDB; MongoDB/Qdrant por URI |
| V. Contratos tipados, confidencialidad, calidad | PASS: esquemas Pydantic v2, `pydantic-settings`, `loguru` con scores, `pytest`/`pytest-asyncio`. Specs sin datos sensibles |
| Despliegue reproducible | PASS con ajuste: el healthcheck de Compose pasa a `/health/live` (ver research R-6) |

**Post-Phase 1**: sin violaciones. Complexity Tracking vacío.

## Project Structure

### Documentation (this feature)

```text
specs/005-concurrency-health-observability/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── health-api.yaml
├── checklists/requirements.md
└── tasks.md             # /speckit-tasks (no creado aquí)
```

### Source Code (repository root)

```text
agent/
├── src/dmai_agent/
│   ├── config.py                    # + INFERENCE_MAX_CONCURRENCY, INFERENCE_QUEUE_TIMEOUT_SECONDS, LOG_LEVEL, HEALTH_COMPONENT_TIMEOUT_SECONDS
│   ├── concurrency/
│   │   ├── __init__.py
│   │   ├── inference_gate.py        # NEW InferenceGate + InferenceBusyError
│   │   └── write_serializer.py      # NEW WriteSerializer
│   ├── observability/
│   │   ├── __init__.py
│   │   ├── logging_setup.py         # NEW configure_logging(level) + sanitizing filter
│   │   ├── health.py                # NEW HealthChecker (4 componentes, timeout por componente)
│   │   └── query_log.py             # NEW build_query_record(...) (solo metadatos)
│   ├── graph/workflow.py            # gate antes de wait_for; decisión "system_busy"; query_log
│   ├── graph/state.py               # + DecisionType "system_busy"
│   ├── api/app.py                   # /health reescrito (503), /health/live, configure_logging, runtime.inference_gate
│   ├── api/schemas.py               # HealthResponse con components; status ok|unavailable
│   ├── persistence/mongo_store.py   # escrituras bajo WriteSerializer
│   └── rag/document_registry.py     # idem
├── tests/unit/
│   ├── test_inference_gate.py
│   ├── test_write_serializer.py
│   ├── test_health_checker.py
│   ├── test_query_log.py
│   └── test_health_endpoint.py
discord/
├── src/dmai_discord/
│   ├── config.py                    # + USER_COOLDOWN_SECONDS
│   ├── rate_limiter.py              # NEW UserRateLimiter
│   └── bot.py                       # comprobación en _dispatch_authorized_query
└── tests/unit/test_rate_limiter.py + tests/integration/test_bot_handlers.py (ampliado)
.env.example, docker-compose.yml     # nuevas variables y healthcheck /health/live
```

**Structure Decision**: se mantiene la estructura existente `agent/` + `discord/`; los nuevos módulos se agrupan en `concurrency/` y `observability/` dentro del paquete `dmai_agent`, y el rate limiter vive en el paquete del bot. No hay cambios en `backoffice/`.

## Complexity Tracking

Sin violaciones de constitución que justificar.
