# Bug Verification: PowerShell `curl` alias fails on `quickstart.md` HTTP validation snippets

- **Slug**: quickstart-powershell-curl
- **Tested**: 2026-11-27T01:38:50+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

The bug no longer reproduces: all ````powershell` HTTP validation snippets in `specs/002-rag-agent-guardrails/quickstart.md` now use idiomatic PowerShell `Invoke-RestMethod` commands with explicit UTF-8 payload byte encoding instead of the broken POSIX `curl` alias (`Invoke-WebRequest`), and the full automated test suite passes without regressions.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | Inspect & execute `quickstart.md` Section 4 PowerShell snippets (`ConvertTo-Json -Compress`, `[System.Text.Encoding]::UTF8.GetBytes($body)`, and `Invoke-RestMethod` parameter binding check in Windows PowerShell) | pass | `ParamsValid: True`, UTF-8 payload preserves `¿Cómo funciona la iniciativa en combate?` without `Invoke-WebRequest` `ParameterBindingException` |
| New / updated tests | `uv run pytest tests/integration/test_api_agent.py -k test_quickstart_powershell_blocks_do_not_use_posix_curl_alias -v` | pass | Confirms no ````powershell` block in `specs/*/quickstart.md` invokes bare `curl` |
| Regression suite | `uv run pytest -v` (from `agent/`) | pass | `63 passed in 7.17s` across unit and integration suites |
| Lint / type-check | `uv run ruff check src tests` | not-run | No linter (`ruff` / `mypy`) configured in `agent/pyproject.toml` dev dependencies |

## Output Excerpts

```text
tests/integration/test_api_agent.py::test_lifespan_single_load_and_non_blocking_health_during_slow_inference PASSED [  1%]
tests/integration/test_api_agent.py::test_e2e_agent_endpoints_cutoffs_character_persistence_and_degraded_health PASSED [  3%]
tests/integration/test_api_agent.py::test_quickstart_powershell_blocks_do_not_use_posix_curl_alias PASSED [  4%]
...
======================= 63 passed, 18 warnings in 7.17s =======================
UTF8Decoded: {"query":"¿Cómo funciona la iniciativa en combate?","session_key":"admin:smoke1"}
ParamsValid: True
```

## Residual Risks

- `specs/001-corpus-rag-qdrant/quickstart.md` contains a ````bash` block using `curl http://localhost:6333/healthz`; if a Windows user copies that Bash command directly into Windows PowerShell 5.1, it invokes `Invoke-WebRequest` (which succeeds for a simple `GET` without `-H`/`-d` flags, returning an `HtmlWebResponseObject`).

## Recommendation

Close the bug — verified end-to-end. All ````powershell` snippets in `specs/002-rag-agent-guardrails/quickstart.md` use valid `Invoke-RestMethod` syntax with UTF-8 byte encoding and are guarded against regression by `test_quickstart_powershell_blocks_do_not_use_posix_curl_alias`.
