# Bug Fix: `dmai_agent.rag.ingest` fails with no arguments when following quickstart

- **Slug**: rag-ingest-missing-args
- **Fixed**: 2026-11-27T00:59:30+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Updated `specs/002-rag-agent-guardrails/quickstart.md` to explicitly pass `--manual-dir ../docs/manual` (matching Sprint 1's quickstart) and added a fallback in `dmai_agent.rag.ingest` so bare invocations automatically resolve `settings.manual_dir` (checking both CWD and `../` when executed from `agent/`), printing CLI help and a descriptive error only if the default directory does not exist.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `specs/002-rag-agent-guardrails/quickstart.md` | modified | Added `--manual-dir ../docs/manual` to the `dmai_agent.rag.ingest` command in section 2 |
| `agent/src/dmai_agent/rag/ingest.py` | modified | Added `_resolve_default_manual_dir()` and fallback to `settings.manual_dir` in `_async_main()` when neither `--manual-dir` nor `--query` is passed |
| `agent/tests/unit/test_ingest_cli.py` | added test | Added 3 unit tests covering CWD/parent resolution, bare invocation fallback, and missing directory error handling |

## Diff Highlights (optional)

```python
def _resolve_default_manual_dir(configured_dir: Path) -> Path:
    """Resolve configured manual_dir relative to CWD or parent directory when running from agent/."""
    if configured_dir.exists() and configured_dir.is_dir():
        return configured_dir
    if not configured_dir.is_absolute():
        parent_candidate = Path("..") / configured_dir
        if parent_candidate.exists() and parent_candidate.is_dir():
            return parent_candidate
    return configured_dir
```

## Tests Added or Updated

- `agent/tests/unit/test_ingest_cli.py::test_resolve_default_manual_dir_prefers_existing_cwd_or_parent` — pins resolution of `docs/manual` from repo root and `../docs/manual` when run from `agent/`.
- `agent/tests/unit/test_ingest_cli.py::test_async_main_bare_invocation_falls_back_to_settings_manual_dir` — verifies bare invocation of `_async_main()` ingests the resolved `settings.manual_dir` and returns exit code `0`.
- `agent/tests/unit/test_ingest_cli.py::test_async_main_bare_invocation_returns_error_when_default_dir_missing` — verifies bare invocation returns exit code `1` and prints usage help when the configured default manual directory does not exist.

## Local Verification

- Commands run: `cd agent; uv run pytest tests/unit/test_ingest_cli.py -v` → `3 passed in 0.10s`
- Manual checks: Verified `specs/002-rag-agent-guardrails/quickstart.md` now matches `specs/001-corpus-rag-qdrant/quickstart.md`.

## Deviations from Assessment

None.

## Follow-ups

- Run `/speckit-bug-test slug=rag-ingest-missing-args` to formally record verification.
