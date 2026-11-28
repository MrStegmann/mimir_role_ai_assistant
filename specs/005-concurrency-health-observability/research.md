# Research: Concurrencia, rate limiting y observabilidad

## R-1 Límite de inferencias simultáneas y cola

- **Decision**: `InferenceGate` basada en `asyncio.Semaphore(N)` (`N = INFERENCE_MAX_CONCURRENCY`, defecto 1). `acquire()` usa `asyncio.wait_for(sem.acquire(), INFERENCE_QUEUE_TIMEOUT_SECONDS)`; al expirar lanza `InferenceBusyError`. Se libera siempre en `finally`. Se invoca en `AgentWorkflow._node_generate_response` **antes** del `asyncio.wait_for` de generación.
- **Rationale**: `asyncio.Semaphore` despierta a los esperadores en orden FIFO (FR-001). Colocarla fuera del `wait_for` de generación evita que el tiempo en cola consuma el presupuesto `LLM_GENERATION_TIMEOUT_SECONDS` (el worst case sería 60 s de cola + 90 s de generación; el timeout del bot, `AGENT_API_TIMEOUT_SECONDS`, debe cubrirlo: se documenta en `.env.example`). Es la capa única compartida por Discord y Backoffice porque ambos pasan por `AgentWorkflow`.
- **Alternatives**: (a) solo `asyncio.Lock` actual de `LocalLLMClient` (no configurable, sin timeout de cola); (b) cola externa (Redis/Celery), descartada por desproporcionada para un solo equipo; (c) gate dentro de `LocalLLMClient`, descartada porque el timeout de generación del workflow incluiría la espera.
- **Nota**: `LocalLLMClient` conserva su `asyncio.Lock` (constitución IV) como defensa en profundidad. Si `INFERENCE_MAX_CONCURRENCY > 1`, el lock interno seguiría serializando; se documenta que valores >1 solo tienen efecto si se retira/relaja ese lock (fuera de alcance; el defecto 1 es el caso soportado).
- **Cancelación**: si el `wait_for` de generación expira, el hilo de `to_thread` no se puede abortar; el pipeline lleva `max_time`, que lo acota. El turno de la gate se libera al salir del `async with`.

## R-2 Respuesta ante cola saturada

- **Decision**: el workflow captura `InferenceBusyError` y devuelve decisión `system_busy` con mensaje fijo ("El sistema está ocupado, inténtalo de nuevo en unos momentos."), `llm_invoked=False`, HTTP 200. `DecisionType` se amplía con `system_busy`.
- **Rationale**: el bot y el Backoffice ya muestran `response`; no hace falta un nuevo código de error ni cambios en el frontend. No se ejecuta la inferencia (FR-001a).
- **Alternatives**: HTTP 503 con `Retry-After` (obligaría a manejar un error nuevo en `AgentClient` y Backoffice).

## R-3 Serialización de escrituras

- **Decision**: `WriteSerializer` (envoltorio de `asyncio.Lock`) con `async with serializer.write():` usado en `save_turn`, `archive_and_reset_character`, el registro de documentos (`DocumentRegistry`: alta/borrado/estado), `AdminStore` (upsert de usuario) y `ThreadSessionStore.register_thread` si comparte proceso. Se complementa con operadores atómicos de MongoDB (`$set`, `$push`, upsert con índices únicos ya existentes).
- **Rationale**: FR-003/SC-002. Un único proceso `api-agent` hace las escrituras, por lo que un lock en proceso basta; los índices únicos protegen frente a duplicados entre procesos.
- **Alternatives**: transacciones multi-documento (requiere replica set, no garantizado con MongoDB por URI); lock distribuido (excesivo).

## R-4 Rate limiting por usuario en Discord

- **Decision**: `UserRateLimiter(cooldown_seconds, clock=time.monotonic)` con `dict[user_id, last_accepted]`. `check_and_register(user_id) -> RateLimitResult(allowed, retry_after_seconds)` es síncrono (sin `await` entre comprobar y registrar → atómico en el event loop). Se invoca en `_dispatch_authorized_query` (cubre DM e hilos) tras la verificación de rol y antes del lock de sesión y de la llamada al backend. El aviso usa `ceil(retry_after)` segundos. `USER_COOLDOWN_SECONDS` ≤ 0 desactiva el límite explícitamente; inválido/ausente → 5.0. Poda perezosa de entradas caducadas.
- **Rationale**: FR-004/005/006; sin exenciones por rol. Estado en memoria aceptado (spec). Aviso enviado localmente (< 1 s, SC-004).
- **Alternatives**: `discord.ext.commands.cooldown` (solo para comandos, no `on_message`); límite en backend (contradice FR-006: el excedente no debe llegar al backend).

## R-5 Endpoint de estado

- **Decision**: `HealthChecker` con cuatro comprobaciones ejecutadas en paralelo (`asyncio.gather`), cada una con `asyncio.wait_for(…, HEALTH_COMPONENT_TIMEOUT_SECONDS=2.0)` y funciones síncronas (Qdrant) vía `asyncio.to_thread`:
  - `model`: `llm_client.is_loaded` (modelo + tokenizador, vía `LoadedModelHandle.is_loaded`).
  - `storage`: lectura de la colección `documents` de MongoDB (`find_one` con límite) — almacenamiento persistente vigente (sin TinyDB, ver Assumptions de la spec).
  - `database`: `persistence.ping()` + lectura de `users`/`sessions` (`estimated_document_count`).
  - `vector`: `qdrant_client.get_collections()` y existencia de `QDRANT_COLLECTION`.
  Estado global `ok` solo si los cuatro son sanos; si no, HTTP **503** con `status="unavailable"`. Cada componente expone `{status: "healthy"|"unhealthy", reason: <código genérico>}` (p. ej. `not_loaded`, `unreachable`, `collection_missing`, `timeout`); las excepciones se mapean a códigos, nunca se vuelca `str(exc)`.
- **Rationale**: FR-007/008/009, SC-005 (máx. ≈2 s por componente en paralelo). Los checks no pasan por la gate de inferencia, por lo que no se bloquean con una inferencia en curso.
- **Alternatives**: checks en serie (tiempo sumado); exponer excepciones (riesgo de filtrar URIs).

## R-6 Compatibilidad del healthcheck de Docker

- **Decision**: añadir `GET /health/live` (siempre 200 mientras el proceso responde) y apuntar `healthcheck` de `api-agent` en `docker-compose.yml` a ese endpoint.
- **Rationale**: hoy `/health` devuelve 200 aunque el modelo esté calentándose; con el nuevo 503, `urllib.request.urlopen` lanzaría error durante el warmup, marcando el contenedor como `unhealthy` y bloqueando `discord-bot` (`depends_on: service_healthy`). `/health` queda como diagnóstico de readiness para operación/scripts.
- **Alternatives**: `start_period` largo (frágil con cargas de modelo variables).

## R-7 Registro estructurado de consultas

- **Decision**: `configure_logging(level)` (loguru) invocada en el arranque: `LOG_LEVEL` (defecto `INFO`) desde `Settings`, sumidero stderr con `serialize=True` (JSON) y filtro que redacta patrones de URI con credenciales (`scheme://user:pass@`), `mongodb(+srv)://`, tokens `Bearer`/`Authorization`. `build_query_record(session_key, latency_ms, scores, no_data_cutoff, decision)` produce el dict con `source` (`discord` si `session_key` empieza por `discord:`, `admin` si por `admin:`), `session_key`, `latency_ms`, `retrieval_scores` (= `evaluated_scores`), `guardrail_triggered` (`decision in {no_data_cutoff, out_of_domain_cutoff}`), `decision`. `AgentWorkflow.ainvoke` lo emite con `logger.bind(event="agent_query", **record).info("agent_query")`. El mensaje actual interpola datos en f-string; se sustituye por mensaje fijo + `extra`.
- **Rationale**: FR-010/011/012, SC-006. Nunca se incluye `query` ni `response`. El nivel configurable ajusta el volumen (DEBUG añade trazas del gate).
- **Alternatives**: `structlog` / `python-json-logger` (dependencia nueva; constitución exige `loguru`).

## R-8 Configuración

- **Decision**: nuevas variables en `Settings` (`agent`): `INFERENCE_MAX_CONCURRENCY` (int ≥1, 1), `INFERENCE_QUEUE_TIMEOUT_SECONDS` (float >0, 60), `HEALTH_COMPONENT_TIMEOUT_SECONDS` (float >0, 2), `LOG_LEVEL` (`DEBUG|INFO|WARNING|ERROR`, `INFO`). En `DiscordBotSettings`: `USER_COOLDOWN_SECONDS` (float, 5). Todas con alias y documentadas en `.env.example`.
- **Rationale**: FR-013; patrón ya usado en `config.py`.

## R-9 Estrategia de pruebas

- **Decision**: pruebas unitarias con `asyncio.gather` simulando ≥20 consultas simultáneas con LLM falso que mide concurrencia máxima observada; timeout de cola con valores pequeños (0.05 s); liberación del turno ante excepción/cancelación; 100 escrituras concurrentes sobre doble en memoria del colección Mongo (o `mongomock-motor` si ya existe en `conftest`); reloj inyectable para rate limiter; `HealthChecker` con dobles que fallan/cuelgan por componente; test de no filtración (sin URIs ni texto de pregunta en logs, con sink capturado).
- **Rationale**: FR-014; evita depender de hardware o servicios reales.
