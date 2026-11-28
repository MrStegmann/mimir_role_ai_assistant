# Bug Fix: Docker Compose `api-agent` Startup & Healthcheck Timeout Blocking `discord-bot`

- **Slug**: api-agent-startup-failure
- **Fixed**: 2026-11-27
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Decoupled heavy local LLM weight downloading/loading from blocking FastAPI `lifespan` startup via `DeferredLocalLLMClient` and background warmup (`runtime.start_background_warmup()`), allowing Uvicorn to bind port `8000` and serve `/health` immediately while the model warms up in a background thread. Added a persistent Hugging Face cache volume (`./hf_cache:/root/.cache/huggingface`), optional `HF_TOKEN` pass-through, and a `300s` healthcheck `start_period` to `api-agent` in `docker-compose.yml`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/api/app.py` | modified | Added `DeferredLocalLLMClient` and `AgentRuntime.start_background_warmup()` / `aclose()` so `lifespan` yields immediately and warms up the local model asynchronously under a single-load `asyncio.Lock`. |
| `docker-compose.yml` | modified | Added `HF_HOME=/root/.cache/huggingface`, `HF_TOKEN=${HF_TOKEN:-}`, persistent volume `./hf_cache:/root/.cache/huggingface`, and `start_period: 300s` on `api-agent.healthcheck`. |
| `.env.example` | modified | Documented optional `HF_TOKEN=` for authenticated Hugging Face Hub downloads. |
| `agent/tests/integration/test_api_agent.py` | added tests | Added integration tests for non-blocking background model warmup + `/health` transition (`degraded` → `ok`) and `docker-compose.yml` regression validation. |

## Diff Highlights (optional)

```python
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.info("Iniciando lifespan de api-agent (carga única de recursos)...")
        runtime = factory(cfg)
        app.state.runtime = runtime
        await runtime.persistence.ensure_indexes()
        runtime.start_background_warmup()
        try:
            yield
        finally:
            logger.info("Cerrando lifespan de api-agent y liberando recursos...")
            await runtime.aclose()
```

```yaml
    environment:
      - QDRANT_URI=${QDRANT_URI}
      - QDRANT_API=${QDRANT_API}
      - MONGO_URI=${MONGO_URI}
      - HF_HOME=/root/.cache/huggingface
      - HF_TOKEN=${HF_TOKEN:-}
    volumes:
      - ./docs/manual:/app/docs/manual
      - ./hf_cache:/root/.cache/huggingface
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
      interval: 15s
      timeout: 5s
      retries: 5
      start_period: 300s
```

## Tests Added or Updated

- `agent/tests/integration/test_api_agent.py::test_lifespan_non_blocking_background_model_warmup_and_health_transition` — Verifies that `lifespan` enters without blocking on synchronous model loading, `/health` responds immediately with `status="degraded"` and `model_loaded=False` during warmup, concurrent `/agent/query` requests wait cleanly on the single-load lock without loading the model twice, and `/health` transitions to `status="ok"` and `model_loaded=True` once loaded.
- `agent/tests/integration/test_api_agent.py::test_docker_compose_api_agent_has_hf_cache_volume_and_healthcheck_start_period` — Pins down `/root/.cache/huggingface` volume persistence, `HF_HOME`, and `start_period` in `docker-compose.yml`.

## Local Verification

- Commands run:
  - `uv run pytest tests/integration/test_api_agent.py tests/unit/test_llm_loader.py -v` → `8 passed in 5.05s`
  - `docker compose config --quiet` → exited with code `0` (valid Compose configuration)
- Manual checks: Verified that `DeferredLocalLLMClient` preserves single-load guarantees and releases underlying model resources on `aclose()`.

## Deviations from Assessment

None.

## Follow-ups

- When rebuilding and starting the stack with `docker compose up --build -d`, optionally set `HF_TOKEN` in `.env` to speed up the initial model cache download into `./hf_cache`, using the ultralight `LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct` configured for CPU/Docker environments.
