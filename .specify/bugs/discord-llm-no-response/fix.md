# Bug Fix: Discord bot silent drops, empty guardrail cutoff, and missing console diagnostics

- **Slug**: discord-llm-no-response
- **Fixed**: 2026-12-02T17:58:30+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Added deterministic fallback handling when `/agent/context` returns `allow_llm=False` with an empty or `None` `cutoff_message`, added structured `loguru` diagnostics (IDs, channel types, content lengths, and reason codes without logging message text or secrets) across `on_message`, `_handle_dm_message`, `_handle_thread_message`, `_dispatch_authorized_query`, and `OllamaClient.fetch_guarded_context()`, and bridged Python's stdlib `discord.*` loggers into `loguru` at startup.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `discord/src/dmai_discord/bot.py` | modified | Added `EMPTY_CUTOFF_FALLBACK_MESSAGE` for `allow_llm=False` with empty `cutoff_message`, plus structured `loguru` logs on all drop/auth/dispatch/error/delivery branches without leaking user content. |
| `discord/src/dmai_discord/ollama_client.py` | modified | Added structured `loguru` warning/error logs in `fetch_guarded_context()` for timeout, connection, HTTP status, and JSON/schema errors; added optional `http_client` parameter for clean unit testing. |
| `discord/src/dmai_discord/main.py` | modified | Added `_InterceptHandler` to route stdlib `discord` loggers into `loguru`, added `_sanitize_url_for_log`, and logged sanitized `OLLAMA_BASE_URL` and `RAG_CONTEXT_API_URL` at startup. |
| `discord/tests/integration/test_bot_handlers.py` | added tests | Added parametrized empty-cutoff fallback tests and structured `on_message` drop-diagnostic / privacy tests. |
| `discord/tests/unit/test_ollama_client.py` | added tests | Added `fetch_guarded_context` error-logging tests and `configure_logging` stdlib-to-loguru bridge tests. |

## Diff Highlights

```python
# discord/src/dmai_discord/bot.py (_dispatch_authorized_query)
if not guarded.allow_llm:
    cutoff_text = (guarded.cutoff_message or "").strip()
    if not cutoff_text:
        logger.warning(
            f"Contexto RAG devolvió allow_llm=False sin cutoff_message "
            f"(session_key={session_key}, intent={guarded.intent}, "
            f"decision={guarded.decision}, reason=empty_cutoff_message). "
            f"Enviando fallback determinista."
        )
        cutoff_text = EMPTY_CUTOFF_FALLBACK_MESSAGE
```

```python
# discord/src/dmai_discord/main.py (configure_logging)
intercept_handler = _InterceptHandler()
for logger_name in ("discord", "discord.client", "discord.gateway", "discord.http"):
    stdlib_logger = logging.getLogger(logger_name)
    stdlib_logger.handlers = [intercept_handler]
    stdlib_logger.setLevel(logging.INFO)
    stdlib_logger.propagate = False
```

## Tests Added or Updated

- `discord/tests/integration/test_bot_handlers.py::test_guarded_context_empty_cutoff_message_sends_deterministic_fallback` — pins down that `allow_llm=False` with `None`, `""`, or whitespace `cutoff_message` logs `empty_cutoff_message`, sends `EMPTY_CUTOFF_FALLBACK_MESSAGE` to Discord, persists the exchange, and skips `ollama_client.chat`.
- `discord/tests/integration/test_bot_handlers.py::test_on_message_logs_structured_diagnostics_for_ignored_paths` — pins down structured reason codes (`unsupported_channel_type`, `empty_content` with Message Content Intent hint, `parent_id_mismatch`, `unregistered_thread`, `non_owner`) and ensures user message text is never logged.
- `discord/tests/unit/test_ollama_client.py::test_fetch_guarded_context_logs_errors_on_timeout_connection_and_http_failure` — pins down error logging for timeout, connection, HTTP 500, and invalid JSON failures in `fetch_guarded_context`.
- `discord/tests/unit/test_ollama_client.py::test_configure_logging_routes_discord_stdlib_records_to_loguru` — pins down that `discord` and `discord.client` stdlib log records reach `loguru` and URLs are sanitized before startup logging.

## Local Verification

- Commands run: `uv run --directory discord pytest -v` → **83 passed in 1.38s** (all existing + 6 newly added test cases pass).
- Manual checks: User confirmed the live reproduction occurred in a DM to the bot with Message Content Intent enabled, typing indicator active, and `api-agent` running, matching the `_dispatch_authorized_query` empty-cutoff and unbridged `discord.client` exception paths addressed by this fix.

## Deviations from Assessment

- Added an optional `http_client: httpx.AsyncClient | None = None` keyword parameter to `OllamaClient.fetch_guarded_context()` (backwards-compatible) to allow deterministic `httpx.MockTransport` unit testing without monkeypatching globals.
- Kept guild text channels silent in Discord (logged only at `INFO`) per the assessment's **Risks & Considerations** (avoiding channel spam).

## Follow-ups

- Restart the Discord bot and send a DM to observe the new console diagnostic logs (dispatch start, guarded context decision, Ollama/RAG errors, or Discord delivery) and verify whether `/agent/context` is returning `allow_llm=False` with an empty `cutoff_message` or if a `discord.client` error is now surfaced in the console.
- Run `/speckit-bug-test slug=discord-llm-no-response` to verify the fix end-to-end.
