# Bug Verification: `discord-bot` `AGENT_API_URL` Decoupling & Connection Error Observability

- **Slug**: discord-dm-connection-error
- **Tested**: 2026-12-21T11:13:05+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: failed

## Summary

The original runtime symptom is resolved in the active Docker Compose stack (`dmai-discord-bot` runs with `AGENT_API_URL=http://api-agent:8000`, reaches `http://api-agent:8000/health/live`, and successfully answered live DM turns with no `connection_error`), and the new/updated unit tests pass. However, the full `discord/` regression suite fails with 1 test directly broken by the fix: `tests/unit/test_config.py::test_static_anti_hardcoding_audit_across_discord_src_and_compose` still asserts `AGENT_API_URL=${AGENT_API_URL}` in `docker-compose.yml`.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix — Compose config) | `docker compose config --format json` (inspect `AGENT_API_URL`) | pass | `discord-bot` resolves to `http://api-agent:8000`; `api-agent` still inherits `http://localhost:8000` from `.env` (unused by `api-agent`). |
| Reproduction (post-fix — live container & DM logs) | `docker ps`, `docker exec dmai-discord-bot printenv AGENT_API_URL`, `urlopen http://api-agent:8000/health/live`, `docker logs --tail 25 dmai-discord-bot` | pass | Container env is `http://api-agent:8000`; health endpoint returned `{"status":"alive"}`; live DM turns logged `Respuesta enviada en Discord` with no `connection_error`. |
| New / updated tests | `.\.venv\Scripts\python.exe -m pytest -v` (filtered: `test_agent_client.py`, `test_bot_handlers.py`) | pass | All 20 tests passed, including `test_agent_client_connection_error_logs_sanitized_endpoint` and `test_docker_compose_decouples_discord_bot_agent_api_url`. |
| Regression suite | `Set-Location "d:\Github\DMAI\discord"; .\.venv\Scripts\python.exe -m pytest -v` | fail | `1 failed, 83 passed in 0.74s` — `test_static_anti_hardcoding_audit_across_discord_src_and_compose` fails on line 102 asserting the old `AGENT_API_URL=${AGENT_API_URL}` string. |
| Lint / type-check | Check `discord/pyproject.toml` and `discord/.venv/Scripts` for `ruff`/`mypy`/`flake8` | not-run | No linter or type-checker is configured in `discord/pyproject.toml` or installed in `discord/.venv`. |

## Output Excerpts

Compose interpolation check:
```text
discord-bot AGENT_API_URL: http://api-agent:8000
api-agent AGENT_API_URL: http://localhost:8000
```

Live container & reachability check:
```text
dmai-api-agent	Up 4 minutes (healthy)
dmai-discord-bot	Up 23 minutes
---
http://api-agent:8000
---
{"status":"alive"}
```

Recent `dmai-discord-bot` logs:
```text
2026-12-21 09:49:58 | INFO     | __main__:run_bot - Iniciando DMAI Discord Bot (..., AGENT_API_URL=http://api-agent:8000, SESSION_HISTORY_WINDOW=10)...
2026-12-21 09:51:12 | INFO     | dmai_discord.bot:_dispatch_authorized_query - Despachando consulta autorizada a api-agent (session_key=discord:dm:236979373134184449, user_id=236979373134184449, content_len=4)
2026-12-21 09:51:23 | INFO     | dmai_discord.bot:_dispatch_authorized_query - Respuesta enviada en Discord (session_key=discord:dm:236979373134184449, response_len=175, chunks=1)
2026-12-21 10:09:20 | INFO     | dmai_discord.bot:_dispatch_authorized_query - Despachando consulta autorizada a api-agent (session_key=discord:dm:236979373134184449, user_id=236979373134184449, content_len=21)
2026-12-21 10:10:52 | INFO     | dmai_discord.bot:_dispatch_authorized_query - Respuesta enviada en Discord (session_key=discord:dm:236979373134184449, response_len=305, chunks=1)
```

Failing regression test (`discord/tests/unit/test_config.py:102`):
```text
tests/unit/test_config.py::test_static_anti_hardcoding_audit_across_discord_src_and_compose FAILED [ 46%]

>       assert "AGENT_API_URL=${AGENT_API_URL}" in compose_text
E       assert 'AGENT_API_URL=${AGENT_API_URL}' in 'services:\n  api-agent:\n ...'

tests\unit\test_config.py:102: AssertionError
======================== 1 failed, 83 passed in 0.74s =========================
```

## Residual Risks

- `discord/tests/unit/test_config.py::test_static_anti_hardcoding_audit_across_discord_src_and_compose` is now out of sync with `docker-compose.yml` and `test_docker_compose_decouples_discord_bot_agent_api_url` because `/speckit-bug-fix` only ran `test_agent_client.py` and `test_bot_handlers.py`.
- No linter/type-checker is configured in `discord/pyproject.toml`, so static style/type checks were not run.
- Private `/asistente` thread turns were not manually exercised in this verification (though they share `_dispatch_authorized_query` -> `AgentClient.query` with DMs).
- Note from `docker logs`: a turn dispatched at `10:12:21` had not logged a reply yet at snapshot time (while `dmai-api-agent` was `Up 4 minutes`), likely unrelated to `AGENT_API_URL` connectivity.

## Recommendation

Hold closing the bug until the stale test assertion is reconciled: update `discord/tests/unit/test_config.py::test_static_anti_hardcoding_audit_across_discord_src_and_compose` (either by checking `AGENT_API_URL=${DOCKER_AGENT_API_URL:-http://api-agent:8000}` or deciding with the repo's anti-hardcoding policy whether `DOCKER_AGENT_API_URL` should keep the `:-http://api-agent:8000` fallback), then re-run `.\.venv\Scripts\python.exe -m pytest` and `/speckit-bug-test slug=discord-dm-connection-error`. Because the failure is directly tied to the fix's change in `docker-compose.yml`, formally re-run `/speckit-bug-assess` or `/speckit-bug-fix` with the evidence captured here before closing.
