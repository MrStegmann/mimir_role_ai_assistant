# Bug Verification: Timeout al consultar `/agent/context` desde el bot de Discord en DMs

- **Slug**: dm-rag-context-timeout
- **Tested**: 2026-12-21T14:40:00+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

Los tests unitarios añadidos para `OllamaClient.fetch_guarded_context` pasan (`19 passed`) y la inspección del código confirma que las correcciones descritas en el assessment están presentes (`timeout_seconds=60.0`, envío de `json=payload`, `warmup()` en el `lifespan` de `api-agent`, `DEFAULT_REWRITE_TIMEOUT_SECONDS = 8.0` y `asyncio.to_thread` en `_node_retrieve_from_qdrant`). Sin embargo, el resultado se marca como **`partial`** porque la reproducción end-to-end por DM con `api-agent` y `BAAI/bge-m3` en CPU no se ejecutó en este entorno, y el test de integración de `warmup`/no-bloqueo en `agent/tests/integration/test_api_agent.py` falla con `401 Unauthorized` antes de llegar a `retriever.search()`.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | Arrancar `api-agent` (`BAAI/bge-m3` CPU) + bot de Discord y enviar DM | skipped | Requiere entorno vivo con modelo de embeddings, MongoDB, Qdrant y Discord. |
| New / updated tests | `uv run --project discord pytest discord/tests/unit/test_ollama_client.py -v` | pass | `19 passed in 0.17s` (incluye los 2 tests nuevos de `fetch_guarded_context`). |
| Regression suite (`discord`) | `uv run --project discord pytest discord/tests -q` | fail | `99 passed, 1 failed` — fallo preexistente/ajeno en `test_config.py::test_static_anti_hardcoding_audit_across_discord_src_and_compose`. |
| Integration test (`agent` warmup) | `uv run --project agent pytest agent/tests/integration/test_api_agent.py -k "warms_up" -v` | fail | `warmup_calls == 1` pasó, pero `POST /agent/context` devolvió `401 Unauthorized` (falta header `X-Agent-Service-Token`). Como la petición fue rechazada antes de `retriever.search()`, el check de `live_elapsed_ms < 200.0` no ejercitó el bloqueo real del event loop. |
| Regression suite (`agent/tests/unit`) | `uv run --project agent pytest agent/tests/unit -q` | fail | `294 passed, 6 failed` — fallos preexistentes/ajenos en `test_csv_mongo_tool.py`, `test_langgraph_flow.py`, `test_rules_rag_subgraph.py` y `test_v4_features.py`. |
| Code inspection | Revisión directa de `ollama_client.py`, `app.py` y `workflow.py` | pass | Confirmados `timeout_seconds: float = 60.0`, `json=payload` en ambas ramas, `await asyncio.to_thread(warmup_fn)` en `lifespan`, `DEFAULT_REWRITE_TIMEOUT_SECONDS = 8.0` y `await asyncio.to_thread(self.retriever.search, ...)` en `_node_retrieve_from_qdrant`. |
| Lint / type-check | `uv run --project discord ruff check discord/src/dmai_discord/ollama_client.py discord/tests/unit/test_ollama_client.py` | not-run | `ruff` no está instalado en el entorno virtual de `discord` (`program not found`). |

## Output Excerpts

- `uv run --project discord pytest discord/tests/unit/test_ollama_client.py -v`:
  ```text
  discord\tests\unit\test_ollama_client.py::test_fetch_guarded_context_sends_full_payload_and_respects_timeout_default_branch PASSED [ 94%]
  discord\tests\unit\test_ollama_client.py::test_fetch_guarded_context_sends_full_payload_with_injected_client PASSED [100%]
  ============================= 19 passed in 0.17s ==============================
  ```
- `uv run --project discord pytest discord/tests -q`:
  ```text
  FAILED discord\tests\unit\test_config.py::test_static_anti_hardcoding_audit_across_discord_src_and_compose
  1 failed, 99 passed in 0.73s
  ```
- `uv run --project agent pytest agent/tests/integration/test_api_agent.py -k "warms_up" -v`:
  ```text
  >               assert ctx_resp.status_code == 200
  E               assert 401 == 200
  E                +  where 401 = <Response [401 Unauthorized]>.status_code
  agent\tests\integration\test_api_agent.py:531: AssertionError
  ```
- `uv run --project agent pytest agent/tests/unit -q`:
  ```text
  6 failed, 294 passed, 18 warnings in 7.59s
  ```
- `uv run --project discord ruff check ...`:
  ```text
  error: Failed to spawn: ruff
    cause: program not found
  ```

## Residual Risks

- **Reproducción en vivo no ejercitada**: no se probó el flujo completo Discord DM → `api-agent` con carga real de `BAAI/bge-m3` en CPU, historial en MongoDB y consulta a Qdrant.
- **Test de no-bloqueo inconcluso**: en `test_lifespan_warms_up_embedding_provider_and_retrieval_does_not_block_event_loop`, el `401 Unauthorized` impide llegar a `retriever.search()`, por lo que ese test no verifica actualmente la ausencia de bloqueo del event loop bajo carga real.
- **Fallos preexistentes en suites de regresión**: existen 1 fallo en `discord/tests` y 6 en `agent/tests/unit` ajenos a los cambios de `fix.md` que conviene triagear aparte.
- **Sin análisis estático**: `ruff` no está disponible en `discord/.venv`.

## Recommendation

Mantener en **Hold** hasta validar dos puntos: (1) actualizar `agent/tests/integration/test_api_agent.py` para enviar `X-Agent-Service-Token` de modo que el test de `warmup` y no-bloqueo ejercite realmente `retriever.search()`, y (2) ejecutar una prueba de humo manual enviando un DM real tras arrancar `api-agent` en CPU (incluyendo una consulta con historial previo). Una vez confirmados ambos puntos, cerrar el bug.
