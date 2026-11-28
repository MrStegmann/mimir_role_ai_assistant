# Bug Verification: `discord-bot` Fails to Reach `api-agent` in Docker Compose Due to `AGENT_API_URL=http://localhost:8000` Override

- **Slug**: discord-api-agent-connection
- **Tested**: 2026-11-27
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

The original `httpx.ConnectError: All connection attempts failed` symptom no longer reproduces after isolating `AGENT_API_URL=${DOCKER_AGENT_API_URL:-http://api-agent:8000}` in `docker-compose.yml` and recreating `dmai-discord-bot`. The bot container now boots with `AGENT_API_URL=http://api-agent:8000`, establishes HTTP connections directly to `dmai-api-agent` over the internal Compose bridge network, logs `self.base_url` on timeouts/errors, and all 37 unit and integration tests pass without regression.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | `docker compose up -d --build discord-bot` + inspect `printenv AGENT_API_URL`, startup logs, and `AgentClient.query()` / `httpx` connectivity from inside `dmai-discord-bot` to `http://api-agent:8000` | pass | `dmai-discord-bot` starts with `AGENT_API_URL=http://api-agent:8000` (despite `.env` having `AGENT_API_URL=http://localhost:8000`) and reaches `dmai-api-agent` (`172.19.0.3` -> `api-agent:8000`) with zero `ConnectError` failures |
| New / updated tests | `cd discord && uv run pytest tests/unit/test_agent_client.py -v` | pass | 9/9 passed (`test_agent_client_maps_timeout_exception`, `test_agent_client_maps_network_request_error`, `test_docker_compose_isolates_discord_bot_agent_api_url`, etc.) |
| Regression suite | `cd discord && uv run pytest -v` | pass | 37/37 passed in 0.87s across `tests/unit` and `tests/integration` |
| Lint / type-check | `cd discord && uv run ruff --version` / `uv run mypy --version` | not-run | Neither `ruff` nor `mypy` is configured or installed in `discord/pyproject.toml` |

## Output Excerpts

### 1. New & Updated Unit Tests + Full Regression Suite (`cd discord && uv run pytest -v`)

```text
tests/integration/test_bot_handlers.py::test_us1_dm_rejects_non_guild_user_without_calling_agent PASSED [  2%]
tests/integration/test_bot_handlers.py::test_us1_dm_rejects_guild_member_without_player_role_without_calling_agent PASSED [  5%]
tests/integration/test_bot_handlers.py::test_us1_dm_routes_authorized_player_with_persistent_dm_session_key PASSED [  8%]
tests/integration/test_bot_handlers.py::test_us2_asistente_creates_private_thread_and_persists_session PASSED [ 10%]
tests/integration/test_bot_handlers.py::test_us2_asistente_rejects_wrong_channel_or_missing_role PASSED [ 13%]
tests/integration/test_bot_handlers.py::test_us2_thread_on_message_isolation_and_role_revocation PASSED [ 16%]
tests/integration/test_bot_handlers.py::test_us3_typing_context_and_session_recovery_after_errors PASSED [ 18%]
tests/integration/test_bot_handlers.py::test_us4_bot_splits_long_agent_response_into_sequential_messages PASSED [ 21%]
tests/unit/test_agent_client.py::test_agent_client_200_ok_and_query_truncation PASSED [ 24%]
tests/unit/test_agent_client.py::test_agent_client_maps_timeout_exception PASSED [ 27%]
tests/unit/test_agent_client.py::test_agent_client_maps_429_rate_limit PASSED [ 29%]
tests/unit/test_agent_client.py::test_agent_client_maps_4xx_and_5xx_errors[400] PASSED [ 32%]
tests/unit/test_agent_client.py::test_agent_client_maps_4xx_and_5xx_errors[422] PASSED [ 35%]
tests/unit/test_agent_client.py::test_agent_client_maps_4xx_and_5xx_errors[500] PASSED [ 37%]
tests/unit/test_agent_client.py::test_agent_client_maps_4xx_and_5xx_errors[503] PASSED [ 40%]
tests/unit/test_agent_client.py::test_agent_client_maps_network_request_error PASSED [ 43%]
tests/unit/test_agent_client.py::test_docker_compose_isolates_discord_bot_agent_api_url PASSED [ 45%]
...
============================= 37 passed in 0.87s ==============================
```

### 2. Live Docker Compose Recreation & Inter-Container Verification

```text
$ (docker compose config --format json | ConvertFrom-Json).services.'discord-bot'.environment.AGENT_API_URL
http://api-agent:8000

$ docker compose up -d --build discord-bot
Container dmai-discord-bot Recreate
Container dmai-discord-bot Recreated
Container dmai-discord-bot Starting
Container dmai-discord-bot Started

$ docker exec dmai-discord-bot printenv AGENT_API_URL
http://api-agent:8000

$ docker compose logs --tail=5 discord-bot
dmai-discord-bot  | 2026-11-27 17:17:02 | INFO     | __main__:run_bot - Iniciando DMAI Discord Bot (GUILD_ID=924389729342984192, SPECIALIZED_CHANNEL_ID=1575810126898790490, AGENT_API_URL=http://api-agent:8000)...
dmai-discord-bot  | 2026-11-27 17:17:03 | INFO     | dmai_discord.bot:setup_hook - Comandos slash sincronizados con el servidor GUILD_ID=924389729342984192
```

Executing `AgentClient.query('discord:dm:236979373134184449', 'Hola, ¿qué es la iniciativa?')` and `/health` from inside `dmai-discord-bot` confirmed that requests reach `dmai-api-agent` over the bridge network and trigger the RAG + LLM pipeline (plus verified the new `({self.base_url})` diagnostic formatting in `AgentClient` logs):

```text
dmai-api-agent  | 2026-11-27 17:17:14.567 +00:00 | INFO     | dmai_agent.rag.embeddings:_ensure_loaded:53 - Cargando modelo local de embeddings híbridos
dmai-api-agent  | 2026-11-27 17:18:19.903 +00:00 | INFO     | dmai_agent.rag.retriever:search:131 - Consulta híbrida RRF completada | score_threshold=0.015 | evaluated_scores=[0.5, 0.5, 0.333333, 0.333333, 0.25] | returned=5
dmai-api-agent  | 2026-11-27 17:18:20.328 +00:00 | DEBUG    | dmai_agent.llm.chat_model:generate:85 - Ejecutando inferencia local determinista bajo asyncio.Lock
dmai-api-agent  | INFO:     172.19.0.3:43178 - "GET /health HTTP/1.1" 200 OK
```

## Residual Risks

- **Cold-start + CPU LLM inference latency**: When `dmai-api-agent` handles its very first query after container start on CPU (`fp32`), lazy-loading the hybrid embedding model (~65s) plus local LLM generation can exceed `AGENT_API_TIMEOUT_SECONDS=120`. Once embeddings are warm in memory, subsequent queries skip the 65s load penalty, or `AGENT_API_TIMEOUT_SECONDS` can be raised if CPU inference regularly takes >60s.
- **Unrelated `.env` bcrypt `$` interpolation warning**: As noted in the assessment, Docker Compose prints `The "replace_with_bcrypt_hash" variable is not set` if `ADMIN_PASSWORD_HASH` in `.env` contains unescaped `$2b$12$...`. This does not affect `discord-bot` -> `api-agent` connectivity.

## Recommendation

Close the bug — verified end-to-end. The `dmai-discord-bot` container has been rebuilt and recreated with `AGENT_API_URL=http://api-agent:8000`, inter-container requests reach `dmai-api-agent` without connection errors, `AgentClient` logs now include `({self.base_url})`, and all 37 unit and integration tests pass.
