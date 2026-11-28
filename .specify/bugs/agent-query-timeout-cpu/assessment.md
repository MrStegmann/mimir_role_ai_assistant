# Bug Assessment: Discord query times out because local CPU LLM inference exceeds the 120s client timeout

- **Slug**: agent-query-timeout-cpu
- **Created**: 2026-11-27
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

```text
Durante una consulta, con api-agent en Running y Healthy, discord-bod running, devuelve este mensaje:
"La consulta superó el tiempo máximo de espera del asistente. Por favor, inténtalo de nuevo en unos momentos."
después del mensaje "Explicame el sistema de Karma".
```

## Symptom

A rules question ("Explicame el sistema de Karma") gets the timeout message from `AgentTimeoutError` even though both containers are healthy. The expected behavior is a RAG-backed answer.

## Reproduction

1. `docker compose up` with the defaults: `LLM_DEVICE=auto` with no CUDA in the container, so CPU fp32, `Qwen/Qwen2.5-0.5B-Instruct`, `LLM_MAX_NEW_TOKENS=512`, `RAG_TOP_K=5`, `AGENT_API_TIMEOUT_SECONDS=120`.
2. Send a rules question that hits the RAG path and calls the LLM (`intent=rules_query`). The report's example is "Explicame el sistema de Karma".
3. The bot replies with the timeout message after 120 s.

Evidence from container logs (session `discord:dm:236979373134184449`):

- `17:22:41.655` hybrid retrieval finished (5 chunks, `max_score=0.7`).
- `17:22:41.657` LLM inference started under `asyncio.Lock`.
- `17:24:41` discord-bot: `Timeout (120.0s) consultando api-agent`.
- `17:24:43.802` agent finished: `decision=llm_generated | latency_ms=122655.61`.

The agent completed successfully about 2.6 s after the client gave up. The cause is latency, not a failure.

[NEEDS CLARIFICATION: whether the user's "Karma" query is the same as the 122 s turn in the logs. The timing matches exactly, so it is very likely.]

## Suspected Code Paths

- `discord/src/dmai_discord/agent_client.py:134-170` — `httpx.Timeout(timeout_seconds)` (default 120 s) raises `AgentTimeoutError`, whose message is the one the user saw (line 37).
- `discord/src/dmai_discord/config.py:52-56` and `.env.example` — `AGENT_API_TIMEOUT_SECONDS=120.0`. This is too tight for CPU inference.
- `agent/src/dmai_agent/llm/chat_model.py:generate/_invoke_sync` — fp32 CPU generation of up to 512 new tokens with a 5-chunk context, serialized by a global `asyncio.Lock`.
- `agent/src/dmai_agent/llm/loader.py:resolve_quantization_and_device` — falls back to CPU fp32 when there is no CUDA.
- `docker-compose.yml` (`api-agent`) — no GPU reservation and no CPU tuning.

## Root Cause Hypothesis

Local inference on CPU takes roughly 120 s or more for a prompt with 5 retrieved chunks and `max_new_tokens=512`. This exceeds the bot's fixed 120 s HTTP timeout. It is a latency and budget mismatch between the two services. Two things make it worse:

- The agent keeps generating after the client disconnects, so compute is wasted and the lock stays held. Any retry then queues behind the abandoned job, so the "try again" advice is likely to fail again.
- Nothing is cancelled or tuned on the agent side.

Confidence: high.

## Proposed Remediation

**Preferred** (combine them):

1. Bound generation time on the agent side. Lower the CPU defaults (`LLM_MAX_NEW_TOKENS` around 256, `RAG_TOP_K` around 3) and truncate retrieved context to a character budget. This is the main lever on latency.
2. Raise `AGENT_API_TIMEOUT_SECONDS` to 300 s in `.env` and `.env.example`, and document that it must exceed worst-case CPU inference.
3. Add a server-side generation limit with a clean fallback. Use `max_time` in `generate`, or `asyncio.wait_for` around the lock plus inference, so the agent returns a deterministic degraded answer (for example, the top retrieved chunks) before the client times out. Keep the agent's limit below the client's.
4. Cancel or skip queued work when the client disconnects (check `request.is_disconnected()`), and make the "ocupado" message honest when the lock is contended.

**Alternatives**:

- Use a GPU (`LLM_DEVICE=cuda` with 4-bit quantization and a compose `deploy.resources` GPU reservation). This is fastest but depends on hardware.
- Make the bot send a deferred "pensando…" message and poll or stream. This is better UX but a larger change.

**Files likely to change**:

- `agent/src/dmai_agent/llm/chat_model.py`
- `agent/src/dmai_agent/graph/workflow.py` (context budget, fallback)
- `agent/src/dmai_agent/config.py`
- `.env.example`, `docker-compose.yml`
- `discord/src/dmai_discord/config.py` (default timeout)
- `discord/tests/unit/test_agent_client.py`, `agent/tests/unit/test_langgraph_flow.py`

**Tests to add or update**:

- Agent: with a slow fake LLM, the workflow returns the fallback within the configured generation budget.
- Agent: a prompt over the context budget is truncated.
- Discord: the default timeout is greater than the agent's generation budget, and `AgentTimeoutError` still maps to the user message.

## Risks & Considerations

- Shorter generation may truncate answers. Qwen 0.5B is already low quality, so the fallback should cite the sources.
- A longer client timeout hits the Discord interaction deadlines (3 s defer and 15 min follow-up). Verify that the bot defers or edits its reply.
- The `asyncio.Lock` serializes all users, so concurrent queries multiply the wait.
- Observability: log the prompt token count and the generation time separately.

## Open Questions

- [NEEDS CLARIFICATION: Is a GPU available on the host? If so, the preferred fix shifts to CUDA/4-bit.]
- [NEEDS CLARIFICATION: What maximum acceptable response latency is wanted?]
