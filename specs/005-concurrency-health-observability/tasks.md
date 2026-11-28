# Tasks: Control de concurrencia, rate limiting y observabilidad operativa

**Input**: Documentos de diseño en `/specs/005-concurrency-health-observability/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/health-api.yaml, quickstart.md
**Tests**: INCLUIDOS (FR-014 exige cobertura automatizada, incluida simulación de peticiones simultáneas).
**Organization**: Tareas agrupadas por historia de usuario (US1 P1, US2 P2, US3 P2, US4 P3).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: paralelizable (archivos distintos, sin dependencias incompletas)
- Rutas: `agent/src/dmai_agent/`, `agent/tests/`, `discord/src/dmai_discord/`, `discord/tests/` (raíz del repo)
- Citas de campos: `data-model.md` + `Entidad.campo`

---

## Phase 1: Setup

- [X] T001 [P] Crear paquetes vacíos `agent/src/dmai_agent/concurrency/__init__.py` y `agent/src/dmai_agent/observability/__init__.py`
- [X] T002 [P] Añadir a `.env.example` las variables `INFERENCE_MAX_CONCURRENCY`, `INFERENCE_QUEUE_TIMEOUT_SECONDS`, `HEALTH_COMPONENT_TIMEOUT_SECONDS`, `LOG_LEVEL`, `USER_COOLDOWN_SECONDS` (con defectos de quickstart.md) y documentar que `AGENT_API_TIMEOUT_SECONDS` debe cubrir cola + generación (research R-1)

---

## Phase 2: Foundational (bloqueante)

**Purpose**: configuración y tipos compartidos por todas las historias.

- [X] T003 Añadir a `Settings` en `agent/src/dmai_agent/config.py` los campos `INFERENCE_MAX_CONCURRENCY` (data-model.md `InferenceGate.max_concurrency`), `INFERENCE_QUEUE_TIMEOUT_SECONDS` (data-model.md `InferenceGate.queue_timeout_seconds`), `HEALTH_COMPONENT_TIMEOUT_SECONDS` (float > 0, defecto 2) y `LOG_LEVEL` (`DEBUG|INFO|WARNING|ERROR`, defecto `INFO`) con alias (research R-8)
- [X] T004 [P] Añadir `USER_COOLDOWN_SECONDS` a `DiscordBotSettings` en `discord/src/dmai_discord/config.py` (data-model.md `UserRateLimitEntry` configuración: ≤ 0 desactiva; inválido/ausente → 5.0)
- [X] T005 [P] Añadir `"system_busy"` a `DecisionType` en `agent/src/dmai_agent/graph/state.py`

**Checkpoint**: configuración lista.

---

## Phase 3: User Story 1 - Consultas simultáneas sin fallos ni pérdida de datos (P1) 🎯 MVP

**Goal**: inferencia en cola con límite configurable y timeout de cola; escrituras serializadas.
**Independent Test**: ≥20 consultas simultáneas con LLM falso: concurrencia máxima observada = límite, todas responden; 100 escrituras concurrentes sin pérdida.

### Tests US1

- [X] T006 [P] [US1] Test `InferenceGate` en `agent/tests/unit/test_inference_gate.py`: concurrencia máxima = límite con ≥20 tareas (`asyncio.gather`), orden FIFO, timeout de cola (0.05 s) → `InferenceBusyError`, liberación del turno ante excepción y cancelación
- [X] T007 [P] [US1] Test `WriteSerializer` en `agent/tests/unit/test_write_serializer.py`: 100 escrituras concurrentes sobre doble en memoria sin pérdida (SC-002)
- [X] T008 [P] [US1] Test de workflow en `agent/tests/unit/test_workflow_concurrency.py`: ráfaga de ≥20 consultas con LLM falso (SC-001) y `decision=system_busy`, `llm_invoked=False` cuando expira la cola

### Implementación US1

- [X] T009 [P] [US1] Implementar `InferenceGate` (`asyncio.Semaphore`, `slot()` con `wait_for`, liberación en `finally`) e `InferenceBusyError` en `agent/src/dmai_agent/concurrency/inference_gate.py`, respetando `InferenceGate.max_concurrency` y `InferenceGate.queue_timeout_seconds` de data-model.md
- [X] T010 [P] [US1] Implementar `WriteSerializer` (`asyncio.Lock`, `async with serializer.write()`) en `agent/src/dmai_agent/concurrency/write_serializer.py`
- [X] T011 [US1] Instanciar `InferenceGate` y `WriteSerializer` en el runtime de `agent/src/dmai_agent/api/app.py` (`runtime.inference_gate`) usando `Settings` (depende de T003, T009, T010)
- [X] T012 [US1] Envolver la generación en `AgentWorkflow._node_generate_response` de `agent/src/dmai_agent/graph/workflow.py` con `async with gate.slot()` antes del `asyncio.wait_for` de generación; capturar `InferenceBusyError` → decisión `system_busy`, mensaje fijo "El sistema está ocupado, inténtalo de nuevo en unos momentos.", `llm_invoked=False` (depende de T005, T009, T011)
- [X] T013 [P] [US1] Ejecutar escrituras bajo `serializer.write()` en `save_turn` y `archive_and_reset_character` de `agent/src/dmai_agent/persistence/mongo_store.py` (depende de T010)
- [X] T014 [P] [US1] Ejecutar alta/borrado/estado bajo `serializer.write()` en `agent/src/dmai_agent/rag/document_registry.py` y el upsert de usuario en `AdminStore` (depende de T010)
- [X] T015 [US1] Pasar el `WriteSerializer` compartido a los servicios de persistencia en el cableado de `agent/src/dmai_agent/api/app.py` (depende de T013, T014)

**Checkpoint**: US1 funcional y testeable por sí sola.

---

## Phase 4: User Story 2 - Límite de frecuencia por usuario en Discord (P2)

**Goal**: aviso con segundos restantes; el excedente no llega al backend.
**Independent Test**: dos consultas seguidas del mismo usuario → la segunda recibe aviso y no genera petición.

### Tests US2

- [X] T016 [P] [US2] Test `UserRateLimiter` en `discord/tests/unit/test_rate_limiter.py` con reloj inyectable: rechazo dentro del intervalo con `ceil(restante)`, aceptación tras el intervalo, usuarios independientes, `cooldown ≤ 0` desactiva, rechazo no actualiza `last_accepted`
- [X] T017 [P] [US2] Ampliar `discord/tests/integration/test_bot_handlers.py`: mismo control en DM e hilo privado, sin llamada al backend en rechazo, también para administradores

### Implementación US2

- [X] T018 [US2] Implementar `UserRateLimiter` y `RateLimitResult` (`check_and_register` síncrono, poda perezosa) en `discord/src/dmai_discord/rate_limiter.py` según data-model.md `UserRateLimitEntry.user_id` y `UserRateLimitEntry.last_accepted` (depende de T004)
- [X] T019 [US2] Invocar el limitador en `_dispatch_authorized_query` de `discord/src/dmai_discord/bot.py` tras la verificación de rol y antes del lock de sesión y la llamada al backend; responder "⏳ Espera {n} s antes de enviar otra consulta." en el mismo canal (depende de T018)

**Checkpoint**: US2 funcional de forma independiente.

---

## Phase 5: User Story 3 - Comprobación de estado del sistema (P2)

**Goal**: `/health` público por componente (503 si falla cualquiera) y `/health/live`.
**Independent Test**: todos sanos → 200; cada componente degradado por separado → 503 identificando el componente, < 5 s.

### Tests US3

- [X] T020 [P] [US3] Test `HealthChecker` en `agent/tests/unit/test_health_checker.py`: dobles que fallan/cuelgan por componente, motivos genéricos, timeout por componente, sin `str(exc)` ni URIs
- [X] T021 [P] [US3] Test del endpoint en `agent/tests/unit/test_health_endpoint.py`: 200/503, 4 claves siempre, `/health/live` 200 inmediato, modelo no cargado y colección ausente → no saludable, sin autenticación

### Implementación US3

- [X] T022 [US3] Implementar `HealthChecker` en `agent/src/dmai_agent/observability/health.py`: cuatro checks en paralelo (`asyncio.gather` + `wait_for`, Qdrant vía `to_thread`) según research R-5, produciendo `ComponentHealth.status` y `ComponentHealth.reason` y `HealthReport.status` de data-model.md (depende de T003)
- [X] T023 [P] [US3] Actualizar `HealthResponse` en `agent/src/dmai_agent/api/schemas.py`: `status: Literal["ok","unavailable"]`, `components`, conservando `model_loaded`, `model_id`, `quantization_active`, `qdrant_connected`, `mongodb_connected` (contracts/health-api.yaml)
- [X] T024 [US3] Reescribir `/health` (503 si `unavailable`) y añadir `/health/live` en `agent/src/dmai_agent/api/app.py` (depende de T022, T023)
- [X] T025 [P] [US3] Apuntar el healthcheck de `api-agent` a `/health/live` en `docker-compose.yml` (research R-6)

**Checkpoint**: US3 funcional de forma independiente.

---

## Phase 6: User Story 4 - Trazabilidad estructurada de consultas (P3)

**Goal**: un registro JSON por consulta, solo metadatos, nivel configurable.
**Independent Test**: consultas Discord y Backoffice generan registro con todos los campos; sin texto ni URIs.

### Tests US4

- [X] T026 [P] [US4] Test en `agent/tests/unit/test_query_log.py`: campos requeridos, `source` por prefijo, `guardrail_triggered` para `no_data_cutoff`/`out_of_domain_cutoff`, sink capturado sin texto de pregunta/respuesta, URIs ni credenciales; `LOG_LEVEL` ajusta el volumen

### Implementación US4

- [X] T027 [P] [US4] Implementar `configure_logging(level)` (loguru, `serialize=True`, filtro que redacta URIs con credenciales, `mongodb(+srv)://`, `Bearer`/`Authorization`) en `agent/src/dmai_agent/observability/logging_setup.py`
- [X] T028 [P] [US4] Implementar `build_query_record(...)` en `agent/src/dmai_agent/observability/query_log.py` con `QueryLogRecord.source` y demás campos de data-model.md (`event=agent_query`, `queue_wait_ms` opcional)
- [X] T029 [US4] Llamar a `configure_logging(settings.LOG_LEVEL)` en el arranque de `agent/src/dmai_agent/api/app.py` (depende de T003, T027)
- [X] T030 [US4] Emitir `logger.bind(event="agent_query", **record).info("agent_query")` al final de `AgentWorkflow.ainvoke` en `agent/src/dmai_agent/graph/workflow.py`, sustituyendo logs con f-string que interpolen datos y registrando `queue_wait_ms` de la gate (depende de T012, T028)

**Checkpoint**: todas las historias completas.

---

## Phase 7: Polish

- [X] T031 [P] Ejecutar la suite completa `cd agent; uv run pytest -q` y `cd discord; uv run pytest -q`, corrigiendo regresiones (p. ej. tests existentes que esperan `status="degraded"`)
- [X] T032 Validar `specs/005-concurrency-health-observability/quickstart.md` (secciones 1-6) manualmente
- [X] T033 [P] Actualizar documentación operativa (`README.md`/`docs/`) con las nuevas variables y endpoints `/health` y `/health/live`

---

## Dependencies & Execution Order

- Setup → Foundational (T003-T005) → historias → Polish.
- US1 (P1) no depende de otras. US2 depende solo de T004. US3 depende de T003. US4 depende de T003 y, para T030, de US1 (T012).
- US2, US3 y US4 (salvo T030) pueden ir en paralelo tras Foundational.
- Dentro de cada historia: tests → módulos → cableado.

## Parallel Examples

```text
US1: T006, T007, T008 (tests) | T009, T010 (módulos) | T013, T014 (persistencia)
US3: T020, T021 | T023, T025
Entre historias: US2 (discord/) en paralelo con US1 y US3 (agent/)
```

## Implementation Strategy

1. MVP: Setup + Foundational + US1 → validar con ráfaga de 20 consultas.
2. Incremental: US2 → US3 → US4, validando cada una con su sección de quickstart.md.
3. Polish al final.
