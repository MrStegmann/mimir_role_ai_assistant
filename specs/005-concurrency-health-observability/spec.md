# Feature Specification: Control de Concurrencia, Rate Limiting, Health Checks y Observabilidad Operativa

**Feature Branch**: `005-concurrency-health-observability`

**Created**: 2026-11-27

**Updated**: 2026-12-24

**Status**: Implemented (reconciled with codebase)

**Input**: User description: "Keep `docs/scrum/sprint-5/TODO` as a context for specify" (HU-5.1, T-5.1.1, T-5.1.2, T-5.1.3)

## Clarifications & Audit Reconciliation (2026-12-24)

- **Comprobación del modelo actualizada a Ollama**: Se sustituye la redacción obsoleta de *"modelo y tokenizador cargados en memoria"*. `HealthChecker` invoca `llm_client.check_health(timeout_seconds=...)` (`GET {OLLAMA_BASE_URL}/api/tags`).
- **Endpoint de liveness añadido**: Además de `GET /health` (readiness profundo), existe `GET /health/live` (`LivenessResponse {status: "alive"}`), utilizado por el healthcheck de `docker-compose.yml`.
- **Telemetría de arnés y proximidad a timeout**: `query_log.py` incluye `evaluate_timeout_proximity()` (`warning` ≥ `70%`, `critical` ≥ `85%` o decisión en `{"llm_timeout_fallback", "system_busy"}`) y `build_harness_event()` (`failure_type`, `layer`, `reason`, `tool_call_id`, `queue_wait_ms`, `generation_ms`, `timeout_risk`).
- **Discrepancia real de default detectada** (sin modificar código): `evaluate_timeout_proximity()` en `query_log.py` usa `generation_timeout_seconds=90.0` como default, mientras que `config.py` define `ollama_timeout_seconds=120.0` y `llm_generation_timeout_seconds=120.0`.
- **Alcance de `WriteSerializer`**: Se utiliza explícitamente en `DocumentRegistry` (`documents`).
- **Alineación constitucional**: Referencia actualizada a Constitución v4.0.0 (sin referencias a v2.0.0).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Concurrencia Controlada y Serialización de Escrituras (Priority: P1)

Como operador, quiero que las inferencias hacia Ollama se ejecuten bajo un límite configurable en cola FIFO y que las escrituras en el registro documental estén serializadas, evitando saturación del hardware local o condiciones de carrera.

**Acceptance Scenarios**:

1. **Given** `InferenceGate(max_concurrency=INFERENCE_MAX_CONCURRENCY, queue_timeout_seconds=INFERENCE_QUEUE_TIMEOUT_SECONDS)` (defaults `1` y `60.0s`), **When** llegan consultas simultáneas, **Then** se encolan mediante `asyncio.Semaphore` en orden de llegada y miden `queue_wait_ms` y `generation_ms` vía `ContextVar` (`timed_inference_slot`).
2. **Given** una consulta que supera `queue_timeout_seconds` esperando turno, **When** vence `asyncio.wait_for`, **Then** lanza `InferenceBusyError` sin ejecutar la inferencia y devuelve aviso de sistema ocupado (`decision="system_busy"`).
3. **Given** un fallo o cancelación dentro de una inferencia, **When** sale del contexto del semáforo, **Then** libera el turno garantizando que las siguientes peticiones continúen.
4. **Given** escrituras concurrentes sobre `DocumentRegistry`, **When** se invocan a través de `WriteSerializer.write()`, **Then** un `asyncio.Lock` de proceso garantiza consistencia.

---

### User Story 2 - Rate Limiting por Usuario en Discord (Priority: P2)

Como jugador y administrador, quiero que `UserRateLimiter` aplique un intervalo mínimo configurable por usuario en DMs e hilos privados sin excepciones por rol.

**Acceptance Scenarios**:

1. **Given** `USER_COOLDOWN_SECONDS` (default `5.0`, desactivado si `<= 0`), **When** un usuario envía una segunda consulta antes de expirar el cooldown, **Then** recibe aviso con `retry_after_seconds` (redondeado hacia arriba, mín. `1s`) y la consulta no llega a `api-agent`.
2. **Given** dos usuarios distintos, **When** uno está en espera, **Then** el otro no se ve afectado.

---

### User Story 3 - Endpoints de Liveness y Readiness (`/health/live` y `/health`) (Priority: P2)

Como operador u orquestador de contenedores, quiero comprobar tanto que el proceso responde (`/health/live`) como el estado real de los 4 componentes críticos (`/health`) sin autenticación ni fugas de credenciales/URIs.

**Acceptance Scenarios**:

1. **Given** el servicio arrancado, **When** se consulta `GET /health/live`, **Then** responde `200 {"status": "alive"}` de forma inmediata.
2. **Given** `GET /health` ejecutado en paralelo (`asyncio.gather`) con timeout por componente (`HEALTH_COMPONENT_TIMEOUT_SECONDS=2.0`), **When** verifica:
   - `model`: `llm_client.check_health()` hacia Ollama (`GET /api/tags`).
   - `storage`: `find_one({})` sobre colección `documents`.
   - `database`: `persistence.ping()` y chequeo sobre `users`, `sessions`, `character_sessions`.
   - `vector`: `qdrant_client.get_collections` comprobando existencia de `QDRANT_COLLECTION` (`collection_missing` si no existe).
   **Then** devuelve `200` (`status="ok"`) si los 4 están sanos, o `503` (`status="unavailable"`) indicando por componente solo estado y código de razón (`ok | not_loaded | unreachable | collection_missing | timeout | error`).

---

### User Story 4 - Trazabilidad Estructurada Sanitizada y Telemetría de Timeout (Priority: P3)

Como administrador, quiero registros JSON estructurados sin texto de consultas/respuestas ni secretos, con clasificación uniforme de fallos y riesgo de timeout.

**Acceptance Scenarios**:

1. **Given** `configure_logging(level=LOG_LEVEL, serialize=True)` (`logging_setup.py`), **When** se emite cualquier registro Loguru, **Then** pasa por doble sanitización (`sanitizing_filter` + `_wrap_sanitizing_sink`), con `backtrace=False` y `diagnose=False`, redactando URIs con credenciales, tokens, JWT, bcrypt, `sk-`, correos, teléfonos y claves `extra` sensibles (`query`, `prompt`, `token`, `arguments`, etc.).
2. **Given** la finalización de una consulta, **When** se emite `event="agent_query"` (`build_query_record`), **Then** incluye origen (`discord` o `admin`), `session_key`, latencias, puntuaciones de recuperación, `guardrail_triggered` y `timeout_risk` (`ok | warning | critical`).
3. **Given** un bloqueo de seguridad, contenido o estructura, **When** se emite `harness_guardrail` (`build_harness_event`), **Then** registra `failure_type` (`structural | content | security`), `layer` (`input | tool_guard | output_verifier | runtime`), `reason` y `tool_call_id`.

## Requirements *(mandatory)*

- **FR-001**: `InferenceGate` DEBE limitar la concurrencia con `INFERENCE_MAX_CONCURRENCY` (default `1`) y cancelar esperas que superen `INFERENCE_QUEUE_TIMEOUT_SECONDS` (default `60.0s`) lanzando `InferenceBusyError`.
- **FR-002**: El turno de inferencia DEBE liberarse siempre incluso ante excepciones o cancelaciones.
- **FR-003**: `WriteSerializer` DEBE serializar operaciones de escritura en `DocumentRegistry`.
- **FR-004**: `UserRateLimiter` DEBE limitar por usuario en DMs e hilos de Discord usando `USER_COOLDOWN_SECONDS` (default `5.0`).
- **FR-005**: `GET /health/live` DEBE devolver `200 {"status": "alive"}` sin consultar dependencias externas.
- **FR-006**: `GET /health` (público, sin credenciales ni URIs) DEBE evaluar `model`, `storage`, `database` y `vector` en paralelo con timeout `HEALTH_COMPONENT_TIMEOUT_SECONDS` (default `2.0`), devolviendo `200` solo si los 4 están sanos y `503` en otro caso.
- **FR-007**: `logging_setup.py` DEBE emitir JSON estructurado con nivel configurable (`LOG_LEVEL`: `DEBUG|INFO|WARNING|ERROR`, default `INFO`) y doble sanitización de secretos/PII/consultas.
- **FR-008**: `query_log.py` DEBE calcular `timeout_risk` (`warning` ≥ `0.70`, `critical` ≥ `0.85` o timeout/busy) y generar eventos de solo metadatos (`agent_query`, `harness_guardrail`).

## Success Criteria *(mandatory)*

- **SC-001**: Bajo ráfagas concurrentes, el 100% de las inferencias respetan `INFERENCE_MAX_CONCURRENCY` y liberan el turno tras fallos.
- **SC-002**: 100% de consultas dentro del cooldown de Discord rechazadas localmente sin tráfico a `api-agent`.
- **SC-003**: `GET /health` identifica el componente afectado en < 5 s sin exponer secretos ni URIs.
- **SC-004**: 0% de logs contienen texto crudo de consultas/respuestas, prompts, credenciales o PII.

## Assumptions

- Alineada con Constitución v4.0.0. Sin TinyDB; persistencia unificada en MongoDB por URI.
- `UserRateLimiter` e `InferenceGate` residen en memoria por instancia de proceso.
