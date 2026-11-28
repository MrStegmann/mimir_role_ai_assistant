# Bug Fix: Discord query times out on CPU LLM inference

- **Slug**: agent-query-timeout-cpu
- **Fixed**: 2026-11-27
- **Assessment**: ./assessment.md
- **Status**: partial

## Summary

Bounded agent-side latency (fewer tokens, fewer chunks, context char budget, generation time limit with a degraded fallback that cites sources) and raised the bot's HTTP timeout to 300 s so it exceeds the agent's budget.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/config.py` | modified | `rag_top_k` 5→3, `llm_max_new_tokens` 512→256; new `llm_generation_timeout_seconds` (90) and `rag_context_max_chars` (3000) |
| `agent/src/dmai_agent/llm/chat_model.py` | modified | `max_time` passed to the HF pipeline, so the worker thread stops generating (the lock is not held by an abandoned job) |
| `agent/src/dmai_agent/graph/workflow.py` | modified | context truncation; `asyncio.wait_for` around generate; new decision `llm_timeout_fallback` with top excerpts and sources |
| `agent/src/dmai_agent/graph/state.py` | modified | added `llm_timeout_fallback` to `DecisionType` |
| `agent/src/dmai_agent/api/app.py` | modified | wires the new settings (workflow wait = generation budget + 10 s) |
| `.env`, `.env.example` | modified | `RAG_TOP_K=3`, `LLM_MAX_NEW_TOKENS=256`, new vars, `AGENT_API_TIMEOUT_SECONDS=300.0` |
| `agent/tests/unit/test_langgraph_flow.py` | added tests | fallback and truncation |
| `discord/tests/unit/test_agent_client.py` | added test | client timeout > generation budget |

## Tests Added or Updated

- `test_slow_llm_returns_degraded_fallback_with_sources_within_budget` — a slow LLM yields `llm_timeout_fallback` with sources.
- `test_prompt_context_truncated_to_char_budget` — the prompt context is capped at `context_max_chars`.
- `test_env_example_client_timeout_exceeds_agent_generation_budget` — 300 > 90 in `.env.example`.

## Local Verification

- `uv run pytest tests/unit` (agent) → 70 passed
- `uv run pytest tests/unit` (discord) → 30 passed
- Not run: a live CPU inference timing test. Rebuild the containers and retry "Explicame el sistema de Karma".

## Deviations from Assessment

- Item 4 (cancel on client disconnect via `request.is_disconnected()`, honest "ocupado" message) was not implemented. `max_time` plus the fallback already bounds how long the lock is held.
- `docker-compose.yml` and `discord/src/dmai_discord/config.py` were not changed. The timeout default comes from `.env`, and the field is required.
- Shorter generation may truncate answers.

## Follow-ups

- Rebuild and restart `api-agent` and `discord-bot` so the new `.env` values apply.
- Implement the disconnect cancellation and the lock-contention message.
- Consider a GPU (`LLM_DEVICE=cuda`) or a deferred "pensando…" reply, and check the Discord interaction deadlines with a 300 s timeout.
