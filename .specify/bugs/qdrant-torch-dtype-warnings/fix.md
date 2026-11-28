# Bug Fix: Qdrant Compatibility Check and Transformers `torch_dtype` Deprecation Warnings

- **Slug**: qdrant-torch-dtype-warnings
- **Fixed**: 2026-11-27T15:01:30+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Disabled Qdrant client-server startup version checking in `build_qdrant_client` and replaced all deprecated `torch_dtype` kwargs with `dtype` in the local LLM loader so `api-agent` starts without `qdrant_client` compatibility or `transformers` deprecation warnings.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/rag/qdrant_store.py` | modified | Added `check_compatibility=False` to `QdrantClient(url=..., api_key=..., ...)` in `build_qdrant_client` |
| `agent/src/dmai_agent/llm/loader.py` | modified | Replaced all 5 `"torch_dtype"` keys with `"dtype"` in `resolve_quantization_and_device` and `load_local_model` |
| `agent/tests/unit/test_ingest_cli.py` | modified | Updated `test_build_qdrant_client_passes_url_and_api_key` to assert `"check_compatibility": False` |
| `agent/tests/unit/test_llm_loader.py` | modified | Updated CPU fp32 test to assert `"dtype"` (and not `"torch_dtype"`), added `bf16`/`fp16`/`fp32` CUDA kwarg assertions, and asserted `"dtype"` in CPU fallback |

## Diff Highlights (optional)

```python
# agent/src/dmai_agent/rag/qdrant_store.py
    return QdrantClient(
        url=qdrant_uri,
        api_key=qdrant_api,
        check_compatibility=False,
    )
```

```python
# agent/src/dmai_agent/llm/loader.py
        return (
            "fp32",
            "cpu",
            {
                "dtype": torch.float32,
                "low_cpu_mem_usage": True,
            },
        )
```

## Tests Added or Updated

- `agent/tests/unit/test_ingest_cli.py::test_build_qdrant_client_passes_url_and_api_key` — pins down that `build_qdrant_client` passes `check_compatibility=False` for remote/cloud Qdrant URIs.
- `agent/tests/unit/test_llm_loader.py::test_resolve_quantization_cpu_fp32_fallback_when_cuda_unavailable` — pins down `"dtype": torch.float32` and absence of `"torch_dtype"`.
- `agent/tests/unit/test_llm_loader.py::test_resolve_quantization_bf16_fp16_fp32_when_cuda_available` — pins down `"dtype"` for `bf16`, `fp16`, and `fp32` CUDA modes.
- `agent/tests/unit/test_llm_loader.py::test_load_local_model_fallback_on_loader_exception_and_cleanup` — pins down `"dtype": torch.float32` and absence of `"torch_dtype"` on the CPU fallback retry path.

## Local Verification

- Commands run: `cd agent; uv run pytest tests/unit/test_ingest_cli.py tests/unit/test_llm_loader.py -v` → 8 passed in 4.04s (using `transformers` 5.24.1 in `agent/.venv`).
- Manual checks: Searched `agent/src` and `agent/tests` for any remaining `"torch_dtype"` occurrences; none remain.

## Deviations from Assessment

None. (`agent/pyproject.toml` was listed as optional in the assessment and was left unchanged since `transformers>=4.40.0` resolves to `5.24.1` in `agent/.venv`.)

## Follow-ups

- Optionally tighten `transformers>=4.56.0` in `agent/pyproject.toml` if older `transformers` releases should be explicitly disallowed.
- Rebuild/restart `api-agent` via Docker Compose and verify `/health` reports `qdrant_connected: true` with no startup warnings.
