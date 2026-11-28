# Bug Verification: Docker Compose `api-agent` Startup & Healthcheck Timeout Blocking `discord-bot`

- **Slug**: api-agent-startup-failure
- **Tested**: 2026-11-27
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

All automated integration tests (`5/5` in `test_api_agent.py`), the full 65-test regression suite (`65/65`), and Docker Compose schema validation (`docker compose config --quiet`) pass, confirming that `api-agent` lifespan yields immediately while warming up the local LLM in the background and that `docker-compose.yml` configures both `./hf_cache:/root/.cache/huggingface` persistence and a `300s` healthcheck `start_period`. In accordance with verification guardrails, the result is marked **partial** because the live `docker compose up --build` container reproduction (which requires rebuilding the image and downloading ~15 GB of `Qwen/Qwen2.5-7B-Instruct` weights from Hugging Face Hub) was skipped as an expensive, network-dependent operation.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix, live Docker stack) | `docker compose up --build -d` | skipped | Skipped without explicit user consent because rebuilding and running `dmai-api-agent` triggers a multi-gigabyte (~15 GB) network download of `Qwen/Qwen2.5-7B-Instruct` from Hugging Face Hub. |
| Reproduction (automated equivalent) & New / updated tests | `uv run pytest tests/integration/test_api_agent.py -v` | pass | `5 passed in 3.99s` — verifies non-blocking `lifespan` entry, immediate `/health` HTTP 200 (`status="degraded"`, `model_loaded=False`) during slow background warmup, single-load locking under concurrent `/agent/query`, transition to `status="ok"` (`model_loaded=True`), and `docker-compose.yml` `hf_cache` + `start_period: 300s`. |
| Regression suite | `uv run pytest -v` | pass | `65 passed in 7.57s` across all unit and integration suites (`agent/tests/`). |
| Docker Compose config check | `docker compose config --quiet` | pass | Exited with code `0`; validates volume mounts, environment variables (`HF_HOME`, `HF_TOKEN`), and `healthcheck.start_period`. |
| Lint / type-check | `uv run ruff check src tests` | not-run | `ruff` / `mypy` are not configured in `agent/pyproject.toml` (`dev` dependency group only includes `pytest`, `pytest-asyncio`, and `httpx`). |

## Output Excerpts

```text
tests/integration/test_api_agent.py::test_lifespan_single_load_and_non_blocking_health_during_slow_inference PASSED [ 20%]
tests/integration/test_api_agent.py::test_e2e_agent_endpoints_cutoffs_character_persistence_and_degraded_health PASSED [ 40%]
tests/integration/test_api_agent.py::test_quickstart_powershell_blocks_do_not_use_posix_curl_alias PASSED [ 60%]
tests/integration/test_api_agent.py::test_lifespan_non_blocking_background_model_warmup_and_health_transition PASSED [ 80%]
tests/integration/test_api_agent.py::test_docker_compose_api_agent_has_hf_cache_volume_and_healthcheck_start_period PASSED [100%]
======================= 5 passed, 17 warnings in 3.99s ========================
```

```text
======================= 65 passed, 18 warnings in 7.57s =======================
COMPOSE_CONFIG_EXIT=0
```

## Residual Risks

- **Live container rebuild & initial model download**: The existing `dmai-api-agent` container on disk (`Exited (137)`) was created prior to the code and `docker-compose.yml` changes. The user must run `docker compose up --build -d` so the updated `app.py` and `./hf_cache:/root/.cache/huggingface` mount take effect.
- **CPU RAM requirements for 7B fp32**: Because `agent/Dockerfile` uses `python:3.11-slim` without GPU device reservation in `docker-compose.yml`, loading `Qwen/Qwen2.5-7B-Instruct` on CPU falls back to `fp32` (~28 GB RAM), which can trigger an OOM kill (`ExitCode 137`) on hosts or WSL2 VMs with limited memory unless GPU passthrough or a smaller model (`LLM_MODEL_ID=Qwen/Qwen2.5-1.5B-Instruct`) is configured.

## Recommendation

Hold for a quick live container smoke check (`docker compose up --build -d`) in the target Docker environment — all code-level, lifespan concurrency, healthcheck transition, and Docker Compose configuration checks are verified and passing with zero regressions across 65 tests, and the result is recorded as `partial` solely because the live container rebuild and ~15 GB Hugging Face model download were not executed automatically.
