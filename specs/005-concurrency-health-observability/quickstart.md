# Quickstart: validación de concurrencia, rate limiting y observabilidad

Detalles de contratos en [contracts/health-api.yaml](contracts/health-api.yaml) y entidades en [data-model.md](data-model.md).

## Prerrequisitos

- `.env` con `MONGO_URI`, `QDRANT_URI` y credenciales del bot (valores propios; no se documentan aquí).
- Nuevas variables opcionales (defectos entre paréntesis):

```text
INFERENCE_MAX_CONCURRENCY=1
INFERENCE_QUEUE_TIMEOUT_SECONDS=60
HEALTH_COMPONENT_TIMEOUT_SECONDS=2
LOG_LEVEL=INFO
USER_COOLDOWN_SECONDS=5
```

- Dependencias: `cd agent; uv sync` y `cd discord; uv sync`.

## 1. Pruebas automatizadas

```powershell
cd agent;   uv run pytest tests/unit/test_inference_gate.py tests/unit/test_write_serializer.py tests/unit/test_health_checker.py tests/unit/test_health_endpoint.py tests/unit/test_query_log.py -q
cd ../discord; uv run pytest tests/unit/test_rate_limiter.py tests/integration/test_bot_handlers.py -q
```

**Esperado**: todo en verde; incluye ráfaga de ≥20 consultas con concurrencia máxima observada = límite, 100 escrituras concurrentes sin pérdida y timeout de cola.

## 2. Estado del sistema (US3)

```powershell
cd agent; uv run uvicorn dmai_agent.api.app:app --port 8000
# otra terminal
Invoke-WebRequest http://localhost:8000/health/live | Select-Object StatusCode
try { Invoke-RestMethod http://localhost:8000/health } catch { $_.Exception.Response.StatusCode.value__ }
```

**Esperado**: `/health/live` 200 de inmediato. `/health` devuelve 503 mientras el modelo se carga (`model: not_loaded`) y 200 con los 4 componentes `healthy` al terminar. Con Qdrant inaccesible o colección ausente: 503 con `vector: unhealthy`; respuesta < 5 s; sin URIs en el cuerpo.

## 3. Concurrencia (US1)

Lanzar 20 consultas simultáneas:

```powershell
1..20 | ForEach-Object -Parallel {
  Invoke-RestMethod -Method Post -Uri http://localhost:8000/agent/query -ContentType 'application/json' `
    -Body '{"session_key":"admin:quickstart-'$_'","query":"¿Cómo funciona la iniciativa?"}'
} -ThrottleLimit 20 | Select-Object decision
```

**Esperado**: todas responden (`llm_generated`, `llm_timeout_fallback` o `no_data_cutoff`) sin error de memoria. Con `INFERENCE_QUEUE_TIMEOUT_SECONDS=1` y límite 1, las que esperan más devuelven `decision=system_busy`.

## 4. Rate limiting (US2)

En Discord (DM o hilo privado), con `USER_COOLDOWN_SECONDS=5`: enviar dos mensajes seguidos.

**Esperado**: el segundo recibe un aviso con los segundos restantes en < 1 s y no aparece ningún `agent_query` en los logs del backend para él; pasado el intervalo, se procesa normalmente. Otro usuario no se ve afectado. Con `USER_COOLDOWN_SECONDS=0` el límite se desactiva.

## 5. Trazabilidad (US4)

Tras una consulta de Discord y otra del Backoffice, revisar logs de `api-agent`:

```powershell
docker compose logs api-agent | Select-String '"agent_query"'
```

**Esperado**: una línea JSON por consulta con `source` (`discord`/`admin`), `session_key`, `latency_ms`, `retrieval_scores`, `guardrail_triggered`, sin texto de pregunta/respuesta ni URIs. Cambiar `LOG_LEVEL=WARNING` y reiniciar reduce el detalle emitido.

## 6. Docker Compose

`docker compose up -d` → `api-agent` pasa a `healthy` usando `/health/live` aunque el modelo siga cargándose; `discord-bot` arranca tras ello.
