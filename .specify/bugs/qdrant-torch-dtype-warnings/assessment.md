# Bug Assessment: Qdrant Compatibility Check and Transformers `torch_dtype` Deprecation Warnings

- **Slug**: qdrant-torch-dtype-warnings
- **Created**: 2026-11-27T14:25:00+01:00
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: low

## Report (verbatim or summarized)

```text
/usr/local/lib/python3.11/site-packages/qdrant_client/qdrant_remote.py:295: UserWarning: Failed to obtain server version. Unable to check client-server compatibility. Set check_compatibility=False to skip version check.

  show_warning(

[transformers] `torch_dtype` is deprecated! Use `dtype` instead!
```

## Symptom

During `api-agent` startup (Python 3.11 in Docker), two warnings are emitted to stderr/logs:
1. `qdrant_client` emits a `UserWarning` because it fails to obtain the remote Qdrant server version to check client-server compatibility.
2. `transformers` logs a deprecation warning because `torch_dtype` is passed instead of `dtype` when loading the local causal LM.

Expected behavior: `api-agent` starts cleanly without compatibility-check or deprecated-kwarg warnings.

## Reproduction

1. Configure `.env` with `QDRANT_URI` / `QDRANT_API` (pointing to a remote/cloud Qdrant instance where the version check fails or is blocked/slow) and a local Hugging Face `LLM_MODEL_ID`.
2. Start the `api-agent` container via `docker compose up api-agent` (defined in `docker-compose.yml`).
3. Observe `qdrant_remote.py:295` `UserWarning` during `build_qdrant_client(...)` in lifespan startup and `[transformers] 'torch_dtype' is deprecated! Use 'dtype' instead!` during `load_local_model(...)`.

[NEEDS CLARIFICATION: Confirm the exact `qdrant-client` and `transformers` versions installed in the `dmai-api-agent` Docker image and whether `QDRANT_URI` points to Qdrant Cloud or another remote endpoint.]

## Suspected Code Paths

- `agent/src/dmai_agent/rag/qdrant_store.py:17-24` (`build_qdrant_client`) — instantiates `QdrantClient(url=qdrant_uri, api_key=qdrant_api)` without `check_compatibility=False`, triggering the remote version check on startup.
- `agent/src/dmai_agent/api/app.py:203-206` (`create_runtime`) — calls `build_qdrant_client` during FastAPI lifespan initialization.
- `agent/src/dmai_agent/llm/loader.py:68,108,118,127` (`resolve_quantization_and_device`) — populates `"torch_dtype"` in the kwargs dictionary returned for `AutoModelForCausalLM.from_pretrained`.
- `agent/src/dmai_agent/llm/loader.py:171` (`load_local_model`) — populates `"torch_dtype": torch.float32` in `fallback_kwargs` when retrying on CPU fp32.
- `agent/tests/unit/test_ingest_cli.py:92-110` (`test_build_qdrant_client_passes_url_and_api_key`) — asserts exact kwargs passed to `QdrantClient`.
- `agent/tests/unit/test_llm_loader.py:39-44` (`test_resolve_quantization_cpu_fp32_fallback_when_cuda_unavailable`) — asserts `kwargs["torch_dtype"] == torch.float32`.

## Root Cause Hypothesis

1. **Qdrant warning**: `build_qdrant_client` constructs `QdrantClient(url=qdrant_uri, api_key=qdrant_api)` using default `check_compatibility=True`. `qdrant_client.qdrant_remote.QdrantRemote` queries the server version endpoint at initialization; when the remote server does not return a version (e.g., Qdrant Cloud proxy/auth/network latency or version endpoint restriction), `qdrant_remote.py:295` emits the `UserWarning`. Confidence: high.
2. **Transformers warning**: `agent/pyproject.toml` specifies `"transformers>=4.40.0"`, so the Docker build installs a newer `transformers` release where `AutoModelForCausalLM.from_pretrained(..., torch_dtype=...)` is deprecated in favor of `dtype=...`. `loader.py` passes `torch_dtype` in all non-BitsAndBytes paths (`fp32`, `bf16`, `fp16`, and CPU fallback). Confidence: high.

## Proposed Remediation

**Preferred**:
1. In `agent/src/dmai_agent/rag/qdrant_store.py` (`build_qdrant_client`), pass `check_compatibility=False` to `QdrantClient(url=qdrant_uri, api_key=qdrant_api, check_compatibility=False)` (or expose a `qdrant_check_compatibility: bool = False` setting in `Settings` if opting back in is desired).
2. In `agent/src/dmai_agent/llm/loader.py`, replace all five `"torch_dtype"` keys with `"dtype"` in `resolve_quantization_and_device` and `load_local_model`, and update the minimum `transformers` constraint in `agent/pyproject.toml` if needed to match the version that introduced `dtype=`.
3. Update unit tests in `agent/tests/unit/test_ingest_cli.py` and `agent/tests/unit/test_llm_loader.py` to expect `check_compatibility=False` and `"dtype"`, respectively.

**Alternatives**:
- *Keep `check_compatibility=True` and investigate `QDRANT_URI`*: If the warning is caused by a misconfigured `QDRANT_URI` or network/TLS issue preventing any connection to Qdrant, disabling the check only hides the symptom until `/health` or retrieval fails. Verify `/health` reports `qdrant_connected: true` before/after disabling.
- *Support both `dtype` and `torch_dtype` dynamically*: Inspect `transformers.__version__` or `from_pretrained` signature if older `transformers` (<4.56) environments must still be supported; otherwise, pinning `transformers` to a version supporting `dtype` is simpler and cleaner.

**Files likely to change**:
- `agent/src/dmai_agent/rag/qdrant_store.py`
- `agent/src/dmai_agent/llm/loader.py`
- `agent/pyproject.toml` (optional, if tightening `transformers` lower bound)
- `agent/tests/unit/test_ingest_cli.py`
- `agent/tests/unit/test_llm_loader.py`

**Tests to add or update**:
- Update `test_build_qdrant_client_passes_url_and_api_key` in `agent/tests/unit/test_ingest_cli.py` to assert `check_compatibility=False`.
- Update `test_resolve_quantization_cpu_fp32_fallback_when_cuda_unavailable` in `agent/tests/unit/test_llm_loader.py` to assert `kwargs["dtype"] == torch.float32`, and add assertions covering `bf16`/`fp16` and the CPU fallback path in `load_local_model`.

## Risks & Considerations

- **Compatibility masking**: Setting `check_compatibility=False` suppresses version mismatch warnings between `qdrant-client` and the Qdrant server; if the server is significantly older/newer than the client, API incompatibilities would surface at query/upsert time instead of startup.
- **Transformers minimum version**: Replacing `torch_dtype` with `dtype` requires a `transformers` version that accepts `dtype` in `AutoModelForCausalLM.from_pretrained` (older versions in `>=4.40.0` may reject `dtype` as an unexpected keyword argument if not updated).
- **No data or API breakage**: Neither change alters external HTTP schemas, Qdrant collection schemas, or model quantization behavior.

## Open Questions

- [NEEDS CLARIFICATION: Confirm the installed `transformers` and `qdrant-client` versions in `dmai-api-agent` and whether `/health` currently reports `qdrant_connected: true`.]
