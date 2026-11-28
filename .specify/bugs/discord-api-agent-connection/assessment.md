# Bug Assessment: `discord-bot` Fails to Reach `api-agent` in Docker Compose Due to `AGENT_API_URL=http://localhost:8000` Override

- **Slug**: discord-api-agent-connection
- **Created**: 2026-11-27
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

```text
Al mandar un mensaje (turno) por discord directamente al bot, devuelve el siguiente mensaje: El servicio del asistente no está disponible temporalmente o produjo un error. Puedes enviar tu siguiente consulta en cuanto esté operativo.

Y en docker compose se aprecia esta traza:
2026-11-27 16:55:18 | ERROR    | dmai_discord.agent_client:query - Error de red contactando api-agent para discord:dm:236979373134184449: All connection attempts failed
```

Additional non-sensitive diagnostic evidence gathered from the active Docker Compose stack:

- `dmai-discord-bot` startup log:
  ```text
  2026-11-27 16:44:05 | INFO     | __main__:run_bot - Iniciando DMAI Discord Bot (..., AGENT_API_URL=http://localhost:8000)...
  ```
- Effective environment inside `dmai-discord-bot` vs. `.env`:
  ```text
  .env:38:AGENT_API_URL=http://localhost:8000
  AGENT_API_URL=http://localhost:8000
  ```
- Internal Docker network reachability test executed from inside `dmai-discord-bot` against `http://api-agent:8000/health`:
  ```text
  200 {"status":"ok","model_loaded":true,"model_id":"Qwen/Qwen2.5-0.5B-Instruct","quantization_active":"fp32","qdrant_connected":true,"mongodb_connected":true}
  ```

## Symptom

When an authorized player sends a turn to the Discord bot via Direct Message (or inside a `/asistente` private thread) while running under Docker Compose, the bot replies with `"⚠️ El servicio del asistente no está disponible temporalmente o produjo un error. Puedes enviar tu siguiente consulta en cuanto esté operativo."` and logs `ERROR | dmai_discord.agent_client:query - Error de red contactando api-agent para discord:dm:<id>: All connection attempts failed`, even though `dmai-api-agent` is up and `healthy`.

Expected behavior: `dmai-discord-bot` should forward authorized player turns (`POST /agent/query`) to the `api-agent` container over the internal Docker Compose network (`http://api-agent:8000`) and return the assistant's response.

## Reproduction

1. Copy `.env.example` to `.env` (which sets `AGENT_API_URL=http://localhost:8000` on line 39) and configure valid Discord, Qdrant, and MongoDB settings.
2. Start the stack with `docker compose up -d`.
3. Wait until `dmai-api-agent` reports `healthy` and `dmai-discord-bot` logs `Bot DMAI conectado en Discord`.
4. From a Discord account belonging to `GUILD_ID` with `PLAYER_ROLE_ID`, send a Direct Message to the bot.
5. Observe that the bot replies with the temporary unavailability notice and `docker compose logs discord-bot` emits `Error de red contactando api-agent para discord:dm:<user_id>: All connection attempts failed`.

## Suspected Code Paths

- `.env.example:39` — Sets `AGENT_API_URL=http://localhost:8000` as the template value (contrary to `docs/deployment/discord-setup.md:68`, which documents `AGENT_API_URL=http://api-agent:8000` for Docker Compose).
- `docker-compose.yml:70-74` — `discord-bot` loads `env_file: - .env` and declares `AGENT_API_URL=${AGENT_API_URL:-http://api-agent:8000}`. Because Docker Compose automatically reads `.env` for `${VAR:-default}` variable interpolation and finds `AGENT_API_URL=http://localhost:8000` non-empty, the fallback `http://api-agent:8000` is never used.
- `discord/src/dmai_discord/config.py:47-51,84-90` — `DiscordBotSettings.AGENT_API_URL` reads `AGENT_API_URL` from the container environment (`http://localhost:8000`) without awareness of running inside a container vs. on the host.
- `discord/src/dmai_discord/main.py:34-37,52-56` — `build_bot()` instantiates `AgentClient(base_url=cfg.agent_api_url, ...)` with `http://localhost:8000`.
- `discord/src/dmai_discord/agent_client.py:57-70,140-143,159-165,183-185` — `httpx.AsyncClient(base_url="http://localhost:8000")` attempts TCP connections to `127.0.0.1:8000` and `[::1]:8000` inside `dmai-discord-bot`'s own network namespace, fails with `httpx.ConnectError("All connection attempts failed")`, logs `"Error de red contactando api-agent para {session_key}: {exc}"` (omitting `self.base_url`), and raises `AgentServiceError(reason="network_error")`.
- `discord/src/dmai_discord/bot.py:214-235,265-287` — `_handle_dm_message()` (and `_handle_thread_message()` for `/asistente` threads) calls `_dispatch_authorized_query()`, catches `AgentClientError`, and sends `exc.user_message` back to Discord.

## Root Cause Hypothesis

**Confidence: High.** Docker Compose automatically loads variables from the root `.env` file when interpolating `${AGENT_API_URL:-http://api-agent:8000}` in `docker-compose.yml:73`. Because `.env` (created from `.env.example:39`) defines `AGENT_API_URL=http://localhost:8000`, the `:-http://api-agent:8000` fallback is bypassed and `AGENT_API_URL=http://localhost:8000` is injected into `dmai-discord-bot`. Inside the `dmai-discord-bot` container, `localhost:8000` resolves to the bot container's own loopback interface (`127.0.0.1` / `::1`) where nothing is listening—whereas `api-agent` is listening in a separate container reachable at `http://api-agent:8000` on the Compose bridge network. Every call from `AgentClient.query()` therefore raises `httpx.ConnectError: All connection attempts failed`, which `AgentClient` maps to `AgentServiceError` and `DMAIDiscordBot` returns to the player. Additionally, `AgentClient.query()` hardcodes the label `"api-agent"` in its log string instead of logging `self.base_url`, obscuring that it was actually dialing `http://localhost:8000`.

## Proposed Remediation

**Preferred**:
1. **Isolate the Docker Compose service URL from host-local `.env` values in `docker-compose.yml`**: Under `services.discord-bot.environment`, set `AGENT_API_URL=${DOCKER_AGENT_API_URL:-http://api-agent:8000}` (or `AGENT_API_URL=http://api-agent:8000` directly). Since `discord-bot` in `docker-compose.yml` explicitly `depends_on: api-agent` on the same Compose network, `http://localhost:8000` is never valid inside that container, while `DOCKER_AGENT_API_URL` still permits custom overrides if `api-agent` is ever hosted externally.
2. **Clarify `.env.example` (and provide a sensible local default in `DiscordBotSettings`)**: Document clearly in `.env.example` that `AGENT_API_URL=http://localhost:8000` is used when running `dmai_discord` directly on the host (`uv run`), while Docker Compose automatically routes `discord-bot` to `http://api-agent:8000` (optionally setting `default="http://localhost:8000"` on `DiscordBotSettings.AGENT_API_URL` in `discord/src/dmai_discord/config.py`).
3. **Include `self.base_url` in `AgentClient` error and timeout logs**: Update `discord/src/dmai_discord/agent_client.py` (`TimeoutException`, `HTTPStatusError`, and `RequestError` handlers) to log `self.base_url` (e.g., `f"Error de red contactando api-agent ({self.base_url}) para {session_key}: {exc}"`) so misconfigured endpoints are immediately obvious from a single log line.

**Alternatives** (optional):
- **Change `.env` / `.env.example` to `AGENT_API_URL=http://api-agent:8000` without touching `docker-compose.yml`**:
  - *Trade-off*: Fixes Docker Compose immediately once `.env` is updated, but breaks local host execution (`cd discord && uv run python -m dmai_discord.main`) unless the developer manually overrides `AGENT_API_URL` in their shell, and leaves existing `.env` files fragile whenever developers switch between `uv run` and `docker compose`.

**Files likely to change**:
- `docker-compose.yml`
- `.env.example`
- `discord/src/dmai_discord/agent_client.py`
- `discord/src/dmai_discord/config.py` (optional default for `AGENT_API_URL`)
- `discord/tests/unit/test_agent_client.py`

**Tests to add or update**:
- Update/add unit test in `discord/tests/unit/test_agent_client.py` verifying that `AgentClient.query` includes `base_url` in logged diagnostics on `httpx.ConnectError` / `TimeoutException` while preserving the Spanish user-facing `AgentServiceError` message.
- Add a configuration/compose check (or unit test on `docker-compose.yml` / `DiscordBotSettings`) ensuring `discord-bot` in Docker Compose resolves `AGENT_API_URL` to `http://api-agent:8000` even when `.env` contains `AGENT_API_URL=http://localhost:8000`.

## Risks & Considerations

- **Affects both DMs and `/asistente` private threads**: Both `_handle_dm_message` and `_handle_thread_message` share `_dispatch_authorized_query` -> `AgentClient.query`, so fixing `AGENT_API_URL` in `docker-compose.yml` simultaneously restores both DM turns and private thread turns.
- **Container recreation required**: Changing `docker-compose.yml` (or `.env`) requires `docker compose up -d discord-bot` (no image rebuild required if only `docker-compose.yml` changes; `--build discord-bot` if `agent_client.py` is also updated) so the recreated container picks up the new `AGENT_API_URL`.
- **Unrelated Compose interpolation warning observed**: During `docker compose ps`, Compose emitted `The "replace_with_bcrypt_hash" variable is not set` because `ADMIN_PASSWORD_HASH=$2b$12$replace_with_bcrypt_hash` in `.env` contains unescaped `$` signs interpreted by Compose interpolation. While unrelated to this Discord connectivity bug, care should be taken when editing `docker-compose.yml` or `.env.example`.

## Open Questions

- None — root cause and internal network reachability (`http://api-agent:8000/health` returning HTTP `200 OK` from inside `dmai-discord-bot`) were directly verified in the running Docker Compose environment.
