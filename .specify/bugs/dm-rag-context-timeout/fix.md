# Bug Fix: Timeout al consultar `/agent/context` desde el bot de Discord en DMs

- **Slug**: dm-rag-context-timeout
- **Fixed**: 2026-12-21T14:39:00+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Se verificó que todas las correcciones principales propuestas en el assessment (`RAG_CONTEXT_TIMEOUT_SECONDS=60.0`, envío de `json=payload` en `fetch_guarded_context`, migración de `bot.py` a `agent_client.query`, `BgeM3EmbeddingProvider.warmup()` en el `lifespan` de `api-agent`, `DEFAULT_REWRITE_TIMEOUT_SECONDS=8.0` y `asyncio.to_thread` en `_node_retrieve_from_qdrant`) **ya estaban presentes en el código base**. Para cerrar el bug con cobertura de regresión, se añadieron tests unitarios en `discord/tests/unit/test_ollama_client.py` que fijan el comportamiento de `fetch_guarded_context` tanto en la ruta por defecto (`http_client is None`) como con cliente inyectado.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `discord/tests/unit/test_ollama_client.py` | added tests | Añadidos tests para `fetch_guarded_context` verificando `timeout_seconds` y el envío completo de `payload` (incluido `recent_history` sin pie `"Fuentes del manual:"`) en ambas ramas (`http_client is None` y cliente inyectado). |

## Diff Highlights (optional)

- `discord/tests/unit/test_ollama_client.py`: añadidos `test_fetch_guarded_context_sends_full_payload_and_respects_timeout_default_branch` y `test_fetch_guarded_context_sends_full_payload_with_injected_client`.

## Tests Added or Updated

- `discord/tests/unit/test_ollama_client.py::test_fetch_guarded_context_sends_full_payload_and_respects_timeout_default_branch` — Verifica que la rama `http_client is None` envía `recent_history` (limpiando el pie `"Fuentes del manual:"`) y respeta `timeout_seconds` en `httpx.AsyncClient`.
- `discord/tests/unit/test_ollama_client.py::test_fetch_guarded_context_sends_full_payload_with_injected_client` — Verifica que la rama con `http_client` inyectado envía el `payload` completo incluyendo `recent_history`.

## Local Verification

- Commands run: `uv run --project discord pytest discord/tests/unit/test_ollama_client.py -v` → **19 passed in 0.22s**.
- Commands run: `uv run --project agent pytest agent/tests/integration/test_api_agent.py -k "warms_up" -v` → **1 failed (preexistente)**: `assert warmup_calls == 1`, `assert live_resp.status_code == 200` y `live_elapsed_ms < 200.0` pasaron, pero `POST /agent/context` devolvió `401 Unauthorized` porque el test no envía el header `X-Agent-Service-Token` requerido por `verify_agent_service_token`.
- Manual checks: inspección directa confirmando las correcciones ya existentes en:
  - `discord/src/dmai_discord/config.py` (`RAG_CONTEXT_TIMEOUT_SECONDS`, default `60.0`)
  - `discord/src/dmai_discord/ollama_client.py` (`timeout_seconds: float = 60.0`, `json=payload` en ambas ramas)
  - `discord/src/dmai_discord/bot.py` (`_dispatch_authorized_query` delega en `self.agent_client.query(...)` con `AGENT_API_TIMEOUT_SECONDS=120.0`)
  - `agent/src/dmai_agent/rag/embeddings.py` (`BgeM3EmbeddingProvider.warmup()`)
  - `agent/src/dmai_agent/api/app.py` (`lifespan` invoca `await asyncio.to_thread(warmup_fn)` con manejo defensivo de errores)
  - `agent/src/dmai_agent/graph/workflow.py` (`DEFAULT_REWRITE_TIMEOUT_SECONDS = 8.0` y `await asyncio.to_thread(...)` en `_node_retrieve_from_qdrant`)

## Deviations from Assessment

- **Correcciones de código ya aplicadas previamente**: el assessment fue redactado el `2026-12-03` y, en el estado actual del repositorio, los cambios propuestos en `config.py`, `ollama_client.py`, `bot.py`, `embeddings.py`, `app.py` y `workflow.py` ya están implementados. No se realizaron modificaciones redundantes en esos archivos.
- **`bot.py` y `test_bot_handlers.py`**: `_dispatch_authorized_query` ya no invoca `fetch_guarded_context` (fue migrado a `self.agent_client.query(...)` con `AGENT_API_TIMEOUT_SECONDS`), por lo que no se añadió un test que propague `settings.rag_context_timeout_seconds` desde `bot.py`.
- **`.env.example`**: ya documenta `AGENT_API_TIMEOUT_SECONDS=120.0` (el timeout activo en producción); no se añadió `RAG_CONTEXT_TIMEOUT_SECONDS` (legado).

## Follow-ups

- Actualizar `agent/tests/integration/test_api_agent.py` para enviar el header `X-Agent-Service-Token` en los tests de `/agent/*` (fallo preexistente ajeno a este bug).
