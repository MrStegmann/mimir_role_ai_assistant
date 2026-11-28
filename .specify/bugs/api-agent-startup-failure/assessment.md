# Bug Assessment: Docker Compose `api-agent` Startup & Healthcheck Timeout Blocking `discord-bot`

- **Slug**: api-agent-startup-failure
- **Created**: 2026-11-27
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: critical

## Report (verbatim or summarized)

```text
 ✘ Container dmai-api-agent   Error dependency api-agent failed to start                                        106.5s
 ✘ Container dmai-discord-bot not started: condition "service_healthy" of service "api-agent" not met
```

Additional evidence gathered from the local Docker runtime (`docker logs dmai-api-agent` and `docker inspect dmai-api-agent`):

```text
INFO:     Started server process [1]
INFO:     Waiting for application startup.
2026-11-27 10:22:56.623 +00:00 | INFO     | dmai_agent.api.app:lifespan:117 - Iniciando lifespan de api-agent (carga única de recursos)...
2026-11-27 10:22:56.675 +00:00 | INFO     | dmai_agent.llm.loader:load_local_model:150 - Iniciando carga única del modelo local
Warning: You are sending unauthenticated requests to the HF Hub. Please set a HF_TOKEN to enable higher rate limits and faster downloads.
[transformers] `torch_dtype` is deprecated! Use `dtype` instead!
Fetching 4 files:   0%|          | 0/4 [00:00<?, ?it/s]
Fetching 4 files:  25%|██▌       | 1/4 [04:40<14:02, 280.76s/it]
```

And from `docker inspect dmai-api-agent` healthcheck log:

```text
urllib.error.URLError: <urlopen error [Errno 111] Connection refused>
```

## Symptom

When starting the stack with `docker compose up`, `dmai-api-agent` transitions to `unhealthy` after ~75–90 seconds (~106.5s total compose elapsed time including `qdrant` and `mongodb` healthchecks) because Uvicorn has not yet bound to port `8000` while synchronously downloading and loading the local LLM (`Qwen/Qwen2.5-7B-Instruct`) inside FastAPI's `lifespan`. As a result, `dmai-discord-bot`—which depends on `api-agent` with `condition: service_healthy`—refuses to start and `docker compose up` aborts.

## Reproduction

1. Ensure `.env` exists with default `LLM_MODEL_ID=Qwen/Qwen2.5-7B-Instruct` (or copy `.env.example` to `.env`).
2. Run `docker compose up` (or `docker compose up -d --wait`).
3. Wait ~106 seconds while `dmai-qdrant` and `dmai-mongodb` become healthy and `dmai-api-agent` starts its FastAPI `lifespan` hook.
4. Observe that `dmai-api-agent` is still downloading the 4 multi-gigabyte shards of `Qwen/Qwen2.5-7B-Instruct` from Hugging Face Hub while Docker executes 5 healthcheck retries every 15 seconds against `http://localhost:8000/health`, receiving `ConnectionRefusedError: [Errno 111] Connection refused` until the container is marked `unhealthy` and `dmai-discord-bot` fails to start.

## Suspected Code Paths

- `docker-compose.yml:33-59` — The `api-agent` service definition lacks a `start_period` in its `healthcheck` (`interval: 15s`, `timeout: 5s`, `retries: 5`, yielding only a ~75s window) and does not mount a persistent volume for the Hugging Face cache (`/root/.cache/huggingface`), forcing a full ~15 GB model download inside the container on every rebuild/recreate.
- `docker-compose.yml:71-75` — The `discord-bot` service depends on `api-agent` with `condition: service_healthy`, causing Compose startup to fail as soon as `api-agent` exhausts its 5 healthcheck retries.
- `agent/src/dmai_agent/api/app.py:115-121` — `lifespan(app)` calls `factory(cfg)` (`build_default_runtime(cfg)`) synchronously before yielding control to Uvicorn. Uvicorn does not begin accepting TCP connections on port `8000` until `lifespan` reaches `yield`, so `/health` fails with `Connection refused` during the entire model download and weight-loading phase.
- `agent/src/dmai_agent/api/app.py:77` & `agent/src/dmai_agent/llm/loader.py:133-184` — `load_local_model(settings)` downloads and loads `settings.llm_model_id` (`Qwen/Qwen2.5-7B-Instruct` by default) synchronously in the main thread during startup.
- `agent/src/dmai_agent/api/app.py:134-157` — `/health` returns HTTP 200 with `status="degraded"` and `model_loaded=False` when the model is not yet loaded, meaning the endpoint is already designed to report degraded readiness if the HTTP server starts listening before model initialization finishes.

## Root Cause Hypothesis

**Confidence: High.** FastAPI/Uvicorn waits for the `@asynccontextmanager` `lifespan` startup block (`agent/src/dmai_agent/api/app.py:116-122`) to reach `yield` before opening the HTTP socket on `0.0.0.0:8000`. Inside `lifespan`, `build_default_runtime()` synchronously invokes `load_local_model()`, which downloads and loads `Qwen/Qwen2.5-7B-Instruct` (~15 GB across 4 safetensors shards, plus `BAAI/bge-m3` embeddings on first use). Because `docker-compose.yml` neither mounts a persistent Hugging Face cache volume nor sets a sufficient `start_period` on `api-agent.healthcheck` (allowing only 5 retries × 15s = 75s), the healthcheck probe (`urllib.request.urlopen('http://localhost:8000/health')`) fails 5 consecutive times with `ConnectionRefusedError` while shard 1 of 4 is still downloading (`280.76s/it`). Docker marks `dmai-api-agent` as `unhealthy`, which immediately aborts `dmai-discord-bot` (`condition "service_healthy" of service "api-agent" not met`).

## Proposed Remediation

**Preferred**: Combine asynchronous/background model loading in `api-agent` with Docker Compose persistence and healthcheck hardening:
1. **Persist the Hugging Face cache & support `HF_TOKEN` in `docker-compose.yml`**: Mount a named volume or host directory (e.g., `./hf_cache:/root/.cache/huggingface` or `hf_cache:/root/.cache/huggingface`) into `api-agent` so downloaded weights (`Qwen/Qwen2.5-7B-Instruct` and `BAAI/bge-m3`) survive container restarts, and add `start_period` (e.g., `start_period: 300s` or `600s`) to `api-agent.healthcheck`.
2. **Non-blocking / background model initialization in `lifespan` (or configurable eager vs. background load)**: Allow `lifespan` in `agent/src/dmai_agent/api/app.py` to initialize lightweight clients (Qdrant, MongoDB, runtime state with `model_loaded=False`) and yield immediately so Uvicorn binds port `8000` within seconds, while loading the heavy LLM in a background thread (`asyncio.to_thread(load_local_model, cfg)`)—or gate `/health` HTTP status code / `start_period` depending on whether `discord-bot` should start immediately while `api-agent` warms up or wait until the model is ready.

**Alternatives** (optional):
- **Compose-only fix (`start_period` + HF cache volume)**: Keep synchronous loading in `lifespan` so `api-agent` only accepts traffic once the LLM is 100% loaded in memory, add a persistent Hugging Face cache volume (`/root/.cache/huggingface`), and increase `healthcheck.start_period` (e.g., `600s`–`900s`) and `retries` in `docker-compose.yml`.
  - *Trade-off*: Simple and guarantees `api-agent` never receives `/agent/query` requests before the LLM is ready, but the first cold `docker compose up` will still block in the terminal for 10–20 minutes while downloading ~15 GB on unauthenticated Hugging Face connections.
- **Smaller default model or quantized GGUF/AWQ default for CPU/Docker**: In `agent/Dockerfile` (`python:3.11-slim` without CUDA runtime by default), `Qwen/Qwen2.5-7B-Instruct` falls back to CPU `fp32` (~28–30 GB RAM). Offering a smaller default/fallback model or enabling GPU passthrough in `docker-compose.yml` reduces both download size and memory footprint.

**Files likely to change**:
- `docker-compose.yml`
- `.env.example`
- `agent/src/dmai_agent/api/app.py`
- `agent/tests/integration/test_api_agent.py`

**Tests to add or update**:
- Update/add integration tests in `agent/tests/integration/test_api_agent.py` verifying that `/health` responds immediately during startup (and accurately reflects `model_loaded` state before and after model initialization).
- Add a configuration/compose validation test or check ensuring `docker-compose.yml` mounts a persistent Hugging Face cache and configures `start_period` on `api-agent.healthcheck`.

## Risks & Considerations

- **Memory exhaustion (OOM) on CPU**: Inside `dmai-api-agent`, `agent/Dockerfile` uses `python:3.11-slim` and `docker-compose.yml` does not pass GPU devices (`deploy.resources.reservations.devices`). Consequently, `resolve_quantization_and_device()` falls back to `CPU fp32`. Loading a 7B parameter model in `fp32` on CPU requires ~28 GB of RAM and can trigger Linux OOM kills (`ExitCode 137`) inside Docker Desktop / WSL2 if the VM memory limit is lower.
- **Readiness vs. Liveness semantics**: If Uvicorn binds port `8000` before `load_local_model` completes and `/health` returns HTTP 200 (`status: "degraded"`), `discord-bot` will start immediately. Any `/agent/query` request arriving while the LLM is still loading must either wait on an async lock/event or return a clean `503 Service Unavailable` message rather than crashing.
- **Unauthenticated Hugging Face rate limits**: Passing an optional `HF_TOKEN` environment variable through `.env` / `docker-compose.yml` significantly improves download speed and avoids throttling.

## Open Questions

- [NEEDS CLARIFICATION: Should `dmai-api-agent` run on GPU (requiring NVIDIA Container Toolkit configuration in `docker-compose.yml` and a CUDA-capable environment) or on CPU (where a smaller default model such as `Qwen/Qwen2.5-1.5B-Instruct` or `Qwen/Qwen2.5-0.5B-Instruct` may be preferable for local Docker deployments)?]
- [NEEDS CLARIFICATION: Should `dmai-discord-bot` start as soon as the FastAPI HTTP server is up (while the LLM finishes loading in the background), or should `api-agent` remain in Docker `starting` state (via a longer `healthcheck.start_period`) until the LLM weights are fully loaded?]
