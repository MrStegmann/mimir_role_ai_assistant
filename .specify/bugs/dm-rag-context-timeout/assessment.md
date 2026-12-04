# Bug Assessment: Timeout al consultar `/agent/context` desde el bot de Discord en DMs

- **Slug**: dm-rag-context-timeout
- **Created**: 2026-12-03
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

> Cuando un usuario hace una petición por DM devuelve warning de timeout y en terminal:
>
> ```text
> 2026-12-03 10:00:08 | WARNING  | dmai_discord.ollama_client:fetch_guarded_context - Timeout (15.0s) consultando contexto RAG en http://localhost:8000/agent/context para discord:dm:236979373134184449: 
> 2026-12-03 10:00:08 | WARNING  | dmai_discord.bot:_dispatch_authorized_query - Error de cliente Ollama/RAG manejado (session_key=discord:dm:236979373134184449, reason=timeout, status_code=None)
> ```

## Symptom

Cuando un usuario autorizado envía una consulta por mensaje directo (DM) al bot de Discord con `RAG_CONTEXT_API_URL=http://localhost:8000` activo, la llamada `POST /agent/context` supera el límite fijo de `15.0s` en `OllamaClient.fetch_guarded_context`. El bot registra dos `WARNING`, aborta la consulta antes de invocar a Ollama y devuelve al usuario el mensaje genérico de timeout (`⏳ La consulta superó el tiempo máximo de espera del asistente...`), en lugar de recuperar el contexto RAG y responder normalmente.

## Reproduction

1. Arrancar `api-agent` en `http://localhost:8000` (con `EMBEDDING_MODEL_NAME=BAAI/bge-m3` y `EMBEDDING_DEVICE=cpu`, valores por defecto) y el bot de Discord con `RAG_CONTEXT_API_URL=http://localhost:8000`.
2. Enviar una consulta de reglas o ficha por DM al bot (especialmente la primera consulta tras arrancar `api-agent`, o una consulta en una sesión que ya tiene historial previo en MongoDB y dispara `_node_rewrite_query`).
3. Observar que a los 15.0 segundos exactos el bot registra `Timeout (15.0s) consultando contexto RAG en http://localhost:8000/agent/context` y responde con aviso de timeout.

- [NEEDS CLARIFICATION: Confirmar si el timeout ocurre solo en la primera petición tras levantar `api-agent` (carga en frío de `BAAI/bge-m3`), en peticiones con historial previo (rewriter con Ollama), o en todas las peticiones — revisar los logs de `api-agent` para esa marca temporal.]

## Suspected Code Paths

- `discord/src/dmai_discord/ollama_client.py:240-283` (`OllamaClient.fetch_guarded_context`) — Fija `timeout_seconds: float = 15.0` por defecto y lanza `OllamaTimeoutError` al producirse `httpx.TimeoutException`. Además, en las líneas 271-275 (`else` cuando `http_client is None`, ruta real de producción), envía `json={"session_key": session_key, "query": query}` ignorando el `payload` con `recent_history` construido en las líneas 252-263.
- `discord/src/dmai_discord/bot.py:393-399` (`DMAIDiscordBot._dispatch_authorized_query`) — Invoca `fetch_guarded_context(...)` sin pasar un timeout configurable (ni usar `self.settings.ollama_timeout_seconds`). Este mismo método atiende tanto DMs (`_handle_dm_message`) como hilos privados `/asistente` (`_handle_thread_message`).
- `discord/src/dmai_discord/config.py:59-76` (`DiscordBotSettings`) — Expone `OLLAMA_TIMEOUT_SECONDS` (default `120.0`) y `RAG_CONTEXT_API_URL`, pero no define ningún parámetro configurable para el timeout de `POST /agent/context` (p. ej. `RAG_CONTEXT_TIMEOUT_SECONDS`).
- `agent/src/dmai_agent/rag/embeddings.py:50-62` (`BgeM3EmbeddingProvider._ensure_loaded`) — Carga `BAAI/bge-m3` de forma diferida (*lazy*) en la primera llamada a `embed_query()` en lugar de durante el `lifespan` de FastAPI (`agent/src/dmai_agent/api/app.py:234-247`). En CPU (`EMBEDDING_DEVICE=cpu`), la carga inicial del modelo desde disco/caché puede superar fácilmente los 15 segundos.
- `agent/src/dmai_agent/graph/workflow.py:45,290-296,309-348,734` (`AgentWorkflow._node_rewrite_query` y `prepare_context`) — Cuando existe historial previo, `prepare_context` ejecuta el rewriter de consultas usando `self.inference_gate.slot()` (con cola de hasta `60.0s`) y una llamada LLM a Ollama con presupuesto propio `DEFAULT_REWRITE_TIMEOUT_SECONDS = 15.0`. Ese presupuesto por sí solo ya iguala o supera el timeout total de `15.0s` del cliente antes de llegar siquiera al embedding y a Qdrant.
- `agent/src/dmai_agent/graph/workflow.py:350-362` (`AgentWorkflow._node_retrieve_from_qdrant`) y `agent/src/dmai_agent/rag/retriever.py:60-100` (`HybridRetriever.search`) — Ejecutan `embed_query()` (PyTorch CPU) y `qdrant_client.query_points()` de forma síncrona directamente sobre el event loop `async` de FastAPI, bloqueando el servidor durante toda la carga/inferencia de embeddings y búsqueda vectorial.

## Root Cause Hypothesis

Existe un desajuste estructural de presupuestos de tiempo entre el cliente (`discord-bot`) y el servidor (`api-agent`), agravado por la carga diferida del modelo de embeddings: `OllamaClient.fetch_guarded_context` impone un timeout fijo y no configurable de `15.0s` para `POST /agent/context`, mientras que `AgentWorkflow.prepare_context` encadena operaciones que pueden superar ampliamente esos 15 segundos: (1) carga en frío síncrona de `BAAI/bge-m3` en CPU en la primera consulta (`BgeM3EmbeddingProvider._ensure_loaded`), (2) reescritura de consulta vía Ollama con `InferenceGate` (cola hasta `60s`) y timeout propio de `15.0s` (`DEFAULT_REWRITE_TIMEOUT_SECONDS`) cuando hay historial, y (3) inferencia de embeddings en CPU + consulta síncrona a Qdrant Cloud/local bloqueando el event loop. **Confidence: high**.

## Proposed Remediation

**Preferred**: Atacar ambas caras del problema (timeout del cliente + latencia/bloqueo del servidor):
1. **Hacer configurable y realista el timeout de contexto RAG en `discord-bot`**: añadir `RAG_CONTEXT_TIMEOUT_SECONDS` (p. ej. default `60.0`, configurable por `.env`) en `DiscordBotSettings`, pasarlo desde `bot.py` a `OllamaClient.fetch_guarded_context(..., timeout_seconds=...)`, y de paso corregir la línea `274` de `discord/src/dmai_discord/ollama_client.py` para enviar `json=payload` en lugar de descartar `recent_history`.
2. **Precalentar `BgeM3EmbeddingProvider` en el arranque (`lifespan`) de `api-agent` y sacar `retriever.search` del event loop**: invocar `await asyncio.to_thread(embedding_provider.warmup)` (o `_ensure_loaded`) durante el `lifespan` de `agent/src/dmai_agent/api/app.py` (con opción/protección para no romper tests con mocks) para que la primera petición de usuario no pague la carga de ~2.2 GB en CPU, y ejecutar `await asyncio.to_thread(self.retriever.search, ...)` en `_node_retrieve_from_qdrant` para no bloquear el event loop ni `/health`.
3. **Alinear el presupuesto del rewriter**: asegurar que `rewrite_timeout_seconds` (y el tiempo máximo de espera en `prepare_context`) sea claramente inferior al `RAG_CONTEXT_TIMEOUT_SECONDS` del bot (p. ej., `8-10s` para el rewriter con fallback rápido a la consulta original, frente a `45-60s` en el cliente).

**Alternatives**:
- *Solo aumentar el timeout en `fetch_guarded_context` (p. ej., a `60.0s` o reutilizar `OLLAMA_TIMEOUT_SECONDS`)*: cambio mínimo y rápido que evita fallos en la mayoría de consultas, pero mantiene una primera petición muy lenta (carga en frío de `bge-m3`) y el bloqueo del event loop de FastAPI durante embeddings/Qdrant.
- *Desactivar el rewriter en `POST /agent/context`*: reduciría latencia en consultas con historial, pero degradaría la recuperación RAG en preguntas de seguimiento con pronombres o referencias implícitas.

**Files likely to change**:
- `discord/src/dmai_discord/config.py`
- `discord/src/dmai_discord/bot.py`
- `discord/src/dmai_discord/ollama_client.py`
- `agent/src/dmai_agent/rag/embeddings.py`
- `agent/src/dmai_agent/api/app.py`
- `agent/src/dmai_agent/graph/workflow.py`
- `.env.example`
- `discord/tests/unit/test_ollama_client.py`
- `discord/tests/integration/test_bot_handlers.py`
- `agent/tests/integration/test_api_agent.py`

**Tests to add or update**:
- Unit test en `discord/tests/unit/test_ollama_client.py` verificando que `fetch_guarded_context` usa el `timeout_seconds` recibido y envía `payload` completo (incluyendo `recent_history`) tanto con `http_client` inyectado como en la ruta por defecto.
- Unit/integration test en `discord/tests/integration/test_bot_handlers.py` verificando que `_dispatch_authorized_query` propaga `settings.rag_context_timeout_seconds` a `fetch_guarded_context`.
- Test en `agent/tests/` verificando que `_node_retrieve_from_qdrant` ejecuta `retriever.search` sin bloquear el event loop (`asyncio.to_thread`) y que el warmup de `BgeM3EmbeddingProvider` se ejecuta en `lifespan` cuando el proveedor lo soporta.

## Risks & Considerations

- **Tiempo de arranque de `api-agent`**: precalentar `BAAI/bge-m3` en `lifespan` alargará el startup del servicio (y de Docker healthchecks si `start_period` es corto), aunque evita que el primer usuario real sufra el timeout. Conviene verificar `docker-compose.yml` (`healthcheck.start_period`) antes de activar warmup bloqueante o hacerlo compatible con `/health/live`.
- **Concurrencia de PyTorch en CPU**: mover `retriever.search` a `asyncio.to_thread` desbloquea el event loop, pero si llegan múltiples consultas simultáneas podría convenir serializar o acotar la concurrencia de embeddings en CPU para evitar picos de RAM/CPU.
- **Corrección colateral de `recent_history` en `ollama_client.py:274`**: al empezar a enviar `recent_history` en producción, `api-agent` activará `_node_rewrite_query` también cuando MongoDB de `api-agent` no tenga aún el historial sincronizado, por lo que alinear el timeout del cliente y del rewriter es imprescindible al mismo tiempo.

## Open Questions

- [NEEDS CLARIFICATION: ¿Qué registró la terminal de `api-agent` a las `10:00:08` (p. ej. `"Cargando modelo local de embeddings híbridos"`, `"Query rewriter falló o superó el timeout"`, o latencia de Qdrant/MongoDB)?]
- [NEEDS CLARIFICATION: ¿Ocurre el timeout únicamente en la primera consulta tras arrancar `api-agent` o también en consultas posteriores en caliente?]
