# Bug Assessment: `discord-bot` Fails to Reach `api-agent` on DM Turn (`connection_error` Due to `AGENT_API_URL=http://localhost:8000` in Docker Compose)

- **Slug**: discord-dm-connection-error
- **Created**: 2026-12-21
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

```text
2026-12-21 09:43:03 | WARNING  | dmai_discord.bot:_dispatch_authorized_query - Error de cliente api-agent manejado (session_key=discord:dm:236979373134184449, reason=connection_error, status_code=None)
```

Additional non-sensitive diagnostic evidence gathered from the active Docker Compose stack and workspace:

- Running containers (`docker ps`):
  ```text
  dmai-discord-bot   Up 5 minutes
  dmai-api-agent     Up 5 minutes (healthy)   127.0.0.1:8000->8000/tcp
  ```
- Effective `AGENT_API_URL` configured on the host vs. inside `dmai-discord-bot`:
  ```text
  .env:66: AGENT_API_URL=http://localhost:8000
  .env.example:62: AGENT_API_URL=
  docker exec dmai-discord-bot printenv AGENT_API_URL -> http://localhost:8000
  ```
- `dmai-discord-bot` startup & dispatch logs (`docker logs --tail 10 dmai-discord-bot`):
  ```text
  2026-12-21 09:41:18 | INFO     | __main__:run_bot - Iniciando DMAI Discord Bot (GUILD_ID=924389729342984192, SPECIALIZED_CHANNEL_ID=1575810126898790490, AGENT_API_URL=http://localhost:8000, SESSION_HISTORY_WINDOW=10)...
  2026-12-21 09:43:03 | INFO     | dmai_discord.bot:_dispatch_authorized_query - Despachando consulta autorizada a api-agent (session_key=discord:dm:236979373134184449, user_id=236979373134184449, content_len=4)
  2026-12-21 09:43:03 | WARNING  | dmai_discord.bot:_dispatch_authorized_query - Error de cliente api-agent manejado (session_key=discord:dm:236979373134184449, reason=connection_error, status_code=None)
  ```
- Internal Docker network reachability test executed from inside `dmai-discord-bot` against `http://api-agent:8000/health/live`:
  ```text
  {"status":"alive"}
  ```

> **Note**: This is a recurrence of the root cause previously assessed in `.specify/bugs/discord-api-agent-connection/assessment.md`. After the `AgentClient` refactor, the connection error log also lost the underlying exception text and target `base_url`.

## Symptom

When an authorized user sends a DM (or a message inside a `/asistente` private thread) to the Discord bot running in Docker Compose, `_dispatch_authorized_query` fails immediately with `reason=connection_error, status_code=None` and sends the user `AgentConnectionError.user_message` (`"⚠️ No pude conectar con el servicio del asistente en este momento. Inténtalo de nuevo más tarde."`), even though `dmai-api-agent` is healthy and reachable on the internal Compose network at `http://api-agent:8000`.

Expected behavior: `dmai-discord-bot` should send `POST /agent/query` to `http://api-agent:8000` over the Docker Compose bridge network and return the assistant's response.

## Reproduction

1. Set `AGENT_API_URL=http://localhost:8000` in the root `.env` (for example, to run `discord-bot` locally on the host against the published `127.0.0.1:8000:8000` port of `api-agent`).
2. Start the stack with `docker compose up -d` and wait until `dmai-api-agent` is `healthy` and `dmai-discord-bot` logs `Bot DMAI conectado en Discord`.
3. Send a Direct Message from an authorized Discord user (member of `GUILD_ID` with `PLAYER_ROLE_ID`).
4. Observe in `docker logs dmai-discord-bot` that the bot starts with `AGENT_API_URL=http://localhost:8000` and immediately logs `Error de cliente api-agent manejado (session_key=discord:dm:<user_id>, reason=connection_error, status_code=None)`.

## Suspected Code Paths

- `docker-compose.yml:95` — Declares `AGENT_API_URL=${AGENT_API_URL:-http://api-agent:8000}` under `services.discord-bot.environment`. Docker Compose reads the root `.env` file during variable interpolation; because `.env:66` sets `AGENT_API_URL=http://localhost:8000` (non-empty), the `:-http://api-agent:8000` fallback is bypassed and `http://localhost:8000` is injected into the container.
- `.env:66` — Contains `AGENT_API_URL=http://localhost:8000`, which is valid only for host-local execution (since `api-agent` publishes `127.0.0.1:8000:8000`), not inside `dmai-discord-bot`'s container network namespace.
- `.env.example:62` — Leaves `AGENT_API_URL=` empty without clarifying host-local vs. Docker Compose behavior.
- `discord/src/dmai_discord/main.py:139-143` — Instantiates `AgentClient(base_url=cfg.agent_api_url, ...)` with `http://localhost:8000`.
- `discord/src/dmai_discord/agent_client.py:157-169` — `AgentClient.query()` posts to `f"{self.base_url}/agent/query"`, catches `httpx.RequestError`, and raises `AgentConnectionError(str(exc))` (`reason="connection_error"`, `status_code=None`) without logging `self.base_url` or the underlying exception.
- `discord/src/dmai_discord/bot.py:465-470` — Catches `AgentClientError` and logs `f"Error de cliente api-agent manejado (session_key={session_key}, reason={exc.reason}, status_code={exc.status_code})"`, omitting `exc` (which contains the underlying `httpx.RequestError` detail) and the target URL.

## Root Cause Hypothesis

**Confidence: High.** Docker Compose interpolates `${AGENT_API_URL:-http://api-agent:8000}` in `docker-compose.yml:95` using `.env:66` (`AGENT_API_URL=http://localhost:8000`). Because the variable is non-empty, the fallback `http://api-agent:8000` is never used. Inside `dmai-discord-bot`, `localhost:8000` points to the bot container's own loopback interface where no server listens, so `httpx.AsyncClient.post("http://localhost:8000/agent/query")` immediately fails with a connection error (`httpx.RequestError`). Meanwhile, `dmai-api-agent` is healthy and reachable from `dmai-discord-bot` at `http://api-agent:8000/health/live` (`{"status":"alive"}`). Compounding triage difficulty, neither `AgentClient.query()` nor `_dispatch_authorized_query()` logs `self.base_url` or the underlying exception message on `AgentConnectionError`.

## Proposed Remediation

**Preferred**:
1. **Decouple the Docker Compose internal URL from host `.env` in `docker-compose.yml`**: Change line 95 of `docker-compose.yml` from:
   `AGENT_API_URL=${AGENT_API_URL:-http://api-agent:8000}`
   to:
   `AGENT_API_URL=${DOCKER_AGENT_API_URL:-http://api-agent:8000}`
   (since `discord-bot` explicitly `depends_on: api-agent` on the internal Compose network, `localhost:8000` is never valid inside that container, while `DOCKER_AGENT_API_URL` preserves an explicit container override when needed).
2. **Document host vs. Docker configuration in `.env.example`**: Add a brief comment near `.env.example:62` noting that `AGENT_API_URL` is used when running `discord-bot` directly on the host (e.g., `http://localhost:8000`), whereas Docker Compose routes `discord-bot` to `http://api-agent:8000` (overridable via `DOCKER_AGENT_API_URL`).
3. **Improve error observability in `AgentClient` / `bot.py`**: Log sanitized target URL (`scheme://host[:port]`) and the underlying exception type/message in `discord/src/dmai_discord/agent_client.py` (or include safe error details in `bot.py:465-470`), ensuring no secrets or query payloads are logged.

**Alternatives**:
- **Change `.env` to `AGENT_API_URL=http://api-agent:8000`**: Fixes Docker Compose immediately once recreated, but breaks running `dmai_discord` directly on the host and remains fragile whenever `.env` is reused across host and container workflows.

**Files likely to change**:
- `docker-compose.yml`
- `.env.example`
- `discord/src/dmai_discord/agent_client.py`
- `discord/src/dmai_discord/bot.py` (optional, if adding exception detail/type to the warning log)
- `discord/tests/unit/test_agent_client.py`
- `discord/tests/integration/test_bot_handlers.py` (if warning log format is updated)

**Tests to add or update**:
- Add/update a unit test in `discord/tests/unit/test_agent_client.py` verifying that `AgentClient.query()` raises `AgentConnectionError` on `httpx.ConnectError` / `httpx.RequestError` and includes sanitized diagnostic context (e.g., `base_url` / error type) in logs or exception message without leaking secrets.
- Add a config/compose regression test verifying `docker-compose.yml` uses `DOCKER_AGENT_API_URL` (defaulting to `http://api-agent:8000`) rather than raw `AGENT_API_URL` for `discord-bot`.

## Risks & Considerations

- **Blast radius**: Affects both DM turns (`discord:dm:<id>`) and `/asistente` private thread turns (`discord:thread:<id>`), since both call `_dispatch_authorized_query` -> `AgentClient.query`.
- **Container recreation required**: After updating `docker-compose.yml`, run `docker compose up -d discord-bot` (with `--build discord-bot` if Python source files are also changed) so the container receives the updated `AGENT_API_URL`.
- **Log sanitization**: Any additional exception text logged from `httpx.RequestError` or `AgentClientError` must pass through existing log sanitization (`sanitizing_filter` in `discord/src/dmai_discord/main.py`) and must not log `X-Agent-Service-Token`, tokens, or raw user queries.
- **Note on prior assessment**: `.specify/bugs/discord-api-agent-connection/assessment.md` already identified this same Compose interpolation issue earlier; consider closing/linking it once `/speckit-bug-fix` applies and verifies the fix.

## Open Questions

- None — root cause (`AGENT_API_URL=http://localhost:8000` inside `dmai-discord-bot` vs. healthy `http://api-agent:8000/health/live`) was verified directly in the active Docker Compose environment.
