# Bug Fix: Isolate `discord-bot` `AGENT_API_URL` in Docker Compose and Include `base_url` in `AgentClient` Logs

- **Slug**: discord-api-agent-connection
- **Fixed**: 2026-11-27
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Isolated `services.discord-bot.environment.AGENT_API_URL` in `docker-compose.yml` from host-local `.env` values by interpolating `${DOCKER_AGENT_API_URL:-http://api-agent:8000}` so the `dmai-discord-bot` container always targets `http://api-agent:8000` on the internal Docker Compose network even when `.env` defines `AGENT_API_URL=http://localhost:8000` for host-local development. Also added a default `http://localhost:8000` in `DiscordBotSettings.AGENT_API_URL`, clarified `.env.example`, and included `self.base_url` in `AgentClient` timeout, HTTP status, and network error logs.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `docker-compose.yml` | modified | Set `AGENT_API_URL=${DOCKER_AGENT_API_URL:-http://api-agent:8000}` under `services.discord-bot.environment` |
| `.env.example` | modified | Documented that `AGENT_API_URL=http://localhost:8000` applies to host runs (`uv run`) while Docker Compose routes `discord-bot` to `http://api-agent:8000` |
| `discord/src/dmai_discord/config.py` | modified | Set `default="http://localhost:8000"` on `DiscordBotSettings.AGENT_API_URL` |
| `discord/src/dmai_discord/agent_client.py` | modified | Included `({self.base_url})` in `TimeoutException`, `HTTPStatusError`, and `RequestError` log messages |
| `discord/tests/unit/test_agent_client.py` | modified | Verified `base_url` is logged on timeout/connect errors and added `test_docker_compose_isolates_discord_bot_agent_api_url` |

## Diff Highlights (optional)

```yaml
# docker-compose.yml
  discord-bot:
    ...
    environment:
      - AGENT_API_URL=${DOCKER_AGENT_API_URL:-http://api-agent:8000}
      - MONGO_URI=${MONGO_URI}
```

```python
# discord/src/dmai_discord/agent_client.py
        except httpx.RequestError as exc:
            logger.error(
                f"Error de red contactando api-agent ({self.base_url}) para {session_key}: {exc}"
            )
            raise AgentServiceError(reason="network_error") from exc
```

## Tests Added or Updated

- `discord/tests/unit/test_agent_client.py::test_agent_client_maps_timeout_exception` — Verifies that `TimeoutException` logs `self.base_url` alongside `session_key` while raising `AgentTimeoutError` with the Spanish user-facing message.
- `discord/tests/unit/test_agent_client.py::test_agent_client_maps_network_request_error` — Verifies that `httpx.ConnectError` logs `self.base_url` alongside `session_key` while raising `AgentServiceError(reason="network_error")`.
- `discord/tests/unit/test_agent_client.py::test_docker_compose_isolates_discord_bot_agent_api_url` — Pins down that `docker-compose.yml` uses `${DOCKER_AGENT_API_URL:-http://api-agent:8000}` for `discord-bot` and that `DiscordBotSettings` defaults `AGENT_API_URL` to `http://localhost:8000` for host-local execution.

## Local Verification

- Commands run:
  - `cd discord && uv run pytest -v` → `37 passed in 0.99s`
  - `docker compose config --format json` → `services.discord-bot.environment.AGENT_API_URL` resolved to `http://api-agent:8000` even with `AGENT_API_URL=http://localhost:8000` present in `.env`
- Manual checks: Verified that `docker-compose.yml`, `.env.example`, `config.py`, and `agent_client.py` align with the assessment contract.

## Deviations from Assessment

None.

## Follow-ups

- Recreate/rebuild the running `discord-bot` container (`docker compose up -d --build discord-bot`) when verifying against the live Docker Compose stack during `/speckit-bug-test`.
