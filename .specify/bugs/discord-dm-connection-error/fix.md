# Bug Fix: Decouple `discord-bot` Docker Compose `AGENT_API_URL` and Improve Connection Error Observability

- **Slug**: discord-dm-connection-error
- **Fixed**: 2026-12-21
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Decoupled `discord-bot`'s `AGENT_API_URL` in `docker-compose.yml` from host `.env` interpolation by using `${DOCKER_AGENT_API_URL:-http://api-agent:8000}`, documented host vs. Docker usage in `.env.example`, and added sanitized endpoint/error-type diagnostic logging for `api-agent` connection and timeout errors in `AgentClient` and `bot.py`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `docker-compose.yml` | modified | Changed `discord-bot.environment.AGENT_API_URL` from `${AGENT_API_URL:-http://api-agent:8000}` to `${DOCKER_AGENT_API_URL:-http://api-agent:8000}`. |
| `.env.example` | modified | Clarified that `AGENT_API_URL` is for host-local execution and documented optional `DOCKER_AGENT_API_URL` override for Docker Compose. |
| `discord/src/dmai_discord/agent_client.py` | modified | Added `_sanitized_endpoint()` (`scheme://host[:port]/path`, stripping userinfo) and logged/included `endpoint`, exception type, and detail on `httpx.TimeoutException` and `httpx.RequestError`. |
| `discord/src/dmai_discord/bot.py` | modified | Included `detail={exc}` in the `AgentClientError` warning log inside `_dispatch_authorized_query`. |
| `discord/tests/unit/test_agent_client.py` | modified | Added unit test for sanitized `AgentConnectionError` logging/message and regression test for `docker-compose.yml` `DOCKER_AGENT_API_URL` interpolation. |

## Diff Highlights (optional)

```yaml
# docker-compose.yml (services.discord-bot.environment)
- AGENT_API_URL=${DOCKER_AGENT_API_URL:-http://api-agent:8000}
```

```python
# discord/src/dmai_discord/agent_client.py
def _sanitized_endpoint(self, path: str) -> str:
    parsed = urlparse(self.base_url)
    host = parsed.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port = f":{parsed.port}" if parsed.port is not None else ""
    return f"{parsed.scheme}://{host}{port}{path}"
```

```python
# discord/src/dmai_discord/bot.py
logger.warning(
    f"Error de cliente api-agent manejado "
    f"(session_key={session_key}, reason={exc.reason}, status_code={exc.status_code}, detail={exc})"
)
```

## Tests Added or Updated

- `discord/tests/unit/test_agent_client.py::test_agent_client_connection_error_logs_sanitized_endpoint` — Verifies that `AgentClient.query()` raises `AgentConnectionError` containing the sanitized endpoint and exception type, logs the sanitized endpoint/detail, and does not leak URL credentials, `service_token`, or user query text.
- `discord/tests/unit/test_agent_client.py::test_docker_compose_decouples_discord_bot_agent_api_url` — Verifies that `docker-compose.yml` uses `AGENT_API_URL=${DOCKER_AGENT_API_URL:-http://api-agent:8000}` rather than raw `${AGENT_API_URL:-http://api-agent:8000}`.

## Local Verification

- Commands run:
  - `python -m pytest tests/unit/test_agent_client.py tests/integration/test_bot_handlers.py` (in `discord/`) → `20 passed in 0.50s`
  - `docker compose config 2>&1 | Select-String "AGENT_API_URL"` → confirmed `discord-bot` resolves to `AGENT_API_URL: http://api-agent:8000` (while `api-agent` still inherits `http://localhost:8000` from `.env` via `env_file`, unused by `api-agent`).
- Manual checks: none (container rebuild/recreation deferred to `/speckit-bug-test` or operator action).

## Deviations from Assessment

None.

## Follow-ups

- Rebuild and recreate the `discord-bot` container (`docker compose up -d --build discord-bot`) before live end-to-end DM verification so it picks up both the updated `AGENT_API_URL` and the improved logging.
- Consider closing/linking `.specify/bugs/discord-api-agent-connection/assessment.md` once `/speckit-bug-test` verifies this fix.
