# Bug Verification: Discord query times out on CPU LLM inference

- **Slug**: agent-query-timeout-cpu
- **Tested**: 2026-11-27
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

The unit tests pass and the config values are consistent (client timeout 300 s > agent generation budget 90 s). The original reproduction ("Explicame el sistema de Karma" on CPU in the containers) was not exercised, so the symptom is not confirmed gone. Item 4 of the assessment (cancel on client disconnect) was not implemented.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | Live "Karma" query against rebuilt containers | not-run | Needs a container rebuild and live CPU inference, which is expensive. Not run without consent. |
| New / updated tests | `uv run pytest tests/unit` (agent, discord) | pass | Includes the fallback, truncation and timeout-ordering tests. |
| Regression suite | same as above | pass | Agent 70 passed, discord 30 passed. |
| Config consistency | grep `.env.example` | pass | `LLM_GENERATION_TIMEOUT_SECONDS=90`, `AGENT_API_TIMEOUT_SECONDS=300.0`, `RAG_TOP_K=3`, `LLM_MAX_NEW_TOKENS=256`, `RAG_CONTEXT_MAX_CHARS=3000` |
| Lint / type-check | `uv run ruff check src tests` | not-run | `ruff` is not installed in either project environment. |

## Output Excerpts

```
agent:   70 passed, 18 warnings in 5.34s
discord: 30 passed in 0.61s
```

## Residual Risks

- Real CPU latency with 256 tokens and 3 chunks is unmeasured. The `max_time` and `wait_for` bounds are only tested with a fake slow LLM.
- The `.env` file was not inspected in this run, only `.env.example`. Containers must be rebuilt for the values to apply.
- Disconnect cancellation and the lock-contention message are not implemented, so retries can still queue behind an in-flight job (bounded to about 90 s).
- A 300 s client timeout may conflict with the Discord interaction deadlines. This was not checked.

## Recommendation

Hold. Rebuild `api-agent` and `discord-bot`, then retry "Explicame el sistema de Karma". Expect either an answer or an `llm_timeout_fallback` reply in under about 100 s. If it does, close the bug. If the symptom persists, rerun `/speckit-bug-assess` with the new logs.
