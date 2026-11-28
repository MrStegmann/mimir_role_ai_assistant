# Data Model: Concurrencia, rate limiting y observabilidad

Todas las entidades son **en memoria o efímeras**; no se añaden colecciones de MongoDB ni payloads de Qdrant.

## InferenceGate (Turno de inferencia)

| Campo | Tipo | Notas |
|---|---|---|
| `max_concurrency` | int ≥ 1 | `INFERENCE_MAX_CONCURRENCY`, defecto 1 |
| `queue_timeout_seconds` | float > 0 | `INFERENCE_QUEUE_TIMEOUT_SECONDS`, defecto 60 |
| `_semaphore` | `asyncio.Semaphore` | orden FIFO |

- Operación: `async with gate.slot():` → adquiere turno o lanza `InferenceBusyError`.
- Invariantes: el turno se libera siempre (éxito, excepción o cancelación); nunca hay más de `max_concurrency` inferencias activas.
- Estados de una consulta: `waiting → running → done` | `waiting → timed_out (system_busy)`.

## WriteSerializer

| Campo | Tipo | Notas |
|---|---|---|
| `_lock` | `asyncio.Lock` | uno por servicio de persistencia compartido por proceso |

- Operación: `async with serializer.write():` envuelve cada alta/actualización/borrado.

## UserRateLimitEntry (Registro de espera por usuario)

| Campo | Tipo | Notas |
|---|---|---|
| `user_id` | int | ID de usuario de Discord (clave) |
| `last_accepted` | float | `time.monotonic()` de la última consulta aceptada |

- Configuración: `cooldown_seconds` (`USER_COOLDOWN_SECONDS`, defecto 5; ≤ 0 desactiva).
- Regla: `remaining = cooldown − (now − last_accepted)`; si `remaining > 0` → rechazo con `ceil(remaining)` s y **no** se actualiza `last_accepted`; en caso contrario se actualiza y se acepta.
- Ciclo de vida: se pierde al reiniciar el bot; poda perezosa de entradas caducadas.

## ComponentHealth (Estado de componente)

| Campo | Tipo | Valores |
|---|---|---|
| `status` | enum | `healthy`, `unhealthy` |
| `reason` | string | código genérico: `ok`, `not_loaded`, `unreachable`, `collection_missing`, `timeout`, `error` |

Componentes (claves fijas): `model`, `storage`, `database`, `vector`.

## HealthReport

| Campo | Tipo | Notas |
|---|---|---|
| `status` | enum | `ok` si los 4 son `healthy`; si no `unavailable` |
| `components` | map[str, ComponentHealth] | siempre las 4 claves |
| `model_id`, `quantization_active` | string | informativos (no sensibles; se conservan por compatibilidad) |

Mapeo HTTP: `ok` → 200; `unavailable` → 503.

## QueryLogRecord (Registro de consulta)

| Campo | Tipo | Notas |
|---|---|---|
| `event` | string | constante `agent_query` |
| `source` | enum | `discord` \| `admin` (derivado del prefijo de `session_key`) |
| `session_key` | string | `discord:dm:<id>`, `discord:thread:<id>`, `admin:<id>` |
| `latency_ms` | float | tiempo total del turno |
| `retrieval_scores` | list[float] | `evaluated_scores` de Qdrant |
| `guardrail_triggered` | bool | `decision ∈ {no_data_cutoff, out_of_domain_cutoff}` |
| `decision` | string | `DecisionType` (incluye `system_busy`) |
| `queue_wait_ms` | float \| null | espera en la gate (si aplicó) |

**Prohibido** en el registro: texto de pregunta o respuesta, credenciales, tokens, URIs.

## Cambios en tipos existentes

- `DecisionType` (`graph/state.py`): añade `"system_busy"`.
- `HealthResponse` (`api/schemas.py`): `status: Literal["ok","unavailable"]` (sustituye `"degraded"`), añade `components`; se conservan `model_loaded`, `model_id`, `quantization_active`, `qdrant_connected`, `mongodb_connected` como campos derivados para compatibilidad.
