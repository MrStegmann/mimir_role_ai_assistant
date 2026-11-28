# Bug Verification: Qdrant Compatibility Check and Transformers `torch_dtype` Deprecation Warnings

- **Slug**: qdrant-torch-dtype-warnings
- **Tested**: 2026-11-27T15:03:45+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

The fix holds and neither warning reproduces when exercising `build_qdrant_client` against a remote endpoint unable to return a server version or when passing `resolve_quantization_and_device` kwargs into `transformers` model initialization. All 65 unit tests pass with zero regressions.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix, in-process automated equivalent) | `uv run python -c "..."` calling `build_qdrant_client("http://127.0.0.1:59999", None)` and `GPT2LMHeadModel._from_config(cfg, dtype=kwargs["dtype"])` under `warnings.catch_warnings(record=True)` | pass | Zero `Failed to obtain server version` / `check_compatibility` warnings from `qdrant_client` and zero `torch_dtype` deprecation warnings from `transformers` (5.24.1). |
| Reproduction (full Docker Compose + remote Qdrant + full LLM download) | `docker compose up api-agent` | skipped | Network- and resource-dependent (requires external Qdrant endpoint and multi-GB Hugging Face model download). |
| New / updated tests | `cd agent; uv run pytest tests/unit/test_ingest_cli.py tests/unit/test_llm_loader.py -v` | pass | 8 passed in 4.04s |
| Regression suite | `cd agent; uv run pytest tests/unit/ -v` | pass | 65 passed in 5.93s |
| Lint / type-check | `cd agent; uv run ruff --version; uv run mypy --version` | not-run | `ruff` and `mypy` are not installed or configured in `agent/pyproject.toml` |

## Output Excerpts

```text
# Reproduction check output
Qdrant compatibility warnings: []
torch_dtype warnings: []
Resolved kwargs keys: ['dtype', 'low_cpu_mem_usage'] model.dtype: torch.float32
```

```text
# Unit test regression suite (uv run pytest tests/unit/ -v)
tests/unit/test_ingest_cli.py::test_build_qdrant_client_passes_url_and_api_key PASSED [ 33%]
tests/unit/test_llm_loader.py::test_resolve_quantization_4bit_and_8bit_when_cuda_available PASSED [ 41%]
tests/unit/test_llm_loader.py::test_resolve_quantization_cpu_fp32_fallback_when_cuda_unavailable PASSED [ 43%]
tests/unit/test_llm_loader.py::test_resolve_quantization_bf16_fp16_fp32_when_cuda_available PASSED [ 44%]
tests/unit/test_llm_loader.py::test_load_local_model_fallback_on_loader_exception_and_cleanup PASSED [ 46%]
...
======================= 65 passed, 18 warnings in 5.93s =======================
```

## Residual Risks

- Full `docker compose up api-agent` container startup against the target remote `QDRANT_URI` and full Hugging Face model checkpoint was not executed during automated local verification; verify `/health` reports `qdrant_connected: true` on next container startup.
- `agent/pyproject.toml` still declares `"transformers>=4.40.0"`; environments resolving to `transformers>=4.56.0` (such as `5.24.1` in `agent/.venv`) support `dtype=`, whereas legacy `<4.56` environments would require upgrading `transformers`.

## Recommendation

Close the bug — verified via automated in-process reproduction against `qdrant_client` and `transformers` as well as the full 65-test unit regression suite. Confirm clean container logs on the next `docker compose up api-agent` deployment.
