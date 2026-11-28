# Bug Fix: PowerShell `curl` alias fails on `quickstart.md` HTTP validation snippets

- **Slug**: quickstart-powershell-curl
- **Fixed**: 2026-11-27T01:37:35+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Replaced the hybrid POSIX `curl` HTTP validation commands inside the ````powershell` code blocks of `specs/002-rag-agent-guardrails/quickstart.md` with idiomatic PowerShell `Invoke-RestMethod` commands using explicit UTF-8 byte body encoding (`[System.Text.Encoding]::UTF8.GetBytes(...)`), and added an automated regression test verifying that ````powershell` blocks in `specs/*/quickstart.md` never invoke bare POSIX `curl`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `specs/002-rag-agent-guardrails/quickstart.md` | modified | Replaced `curl` commands in Section 4 (steps 2, 3, 4) with `Invoke-RestMethod` and explicit UTF-8 JSON payload encoding; added `Invoke-RestMethod` snippet for step 5 character sheet query |
| `agent/tests/integration/test_api_agent.py` | added test | Added `test_quickstart_powershell_blocks_do_not_use_posix_curl_alias` to prevent bare `curl` regressions inside ````powershell` blocks across `specs/*/quickstart.md` |

## Diff Highlights (optional)

```powershell
# specs/002-rag-agent-guardrails/quickstart.md (Section 4, Steps 2-3)
Invoke-RestMethod -Uri "http://localhost:8000/health"

$body = @{
  session_key = "admin:smoke1"
  query       = "¿Cómo funciona la iniciativa en combate?"
} | ConvertTo-Json -Compress
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/agent/query" `
  -ContentType "application/json; charset=utf-8" `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
```

## Tests Added or Updated

- `agent/tests/integration/test_api_agent.py::test_quickstart_powershell_blocks_do_not_use_posix_curl_alias` — scans all ````powershell` fenced code blocks in `specs/*/quickstart.md` and asserts that none invoke bare `curl` (which aliases to `Invoke-WebRequest` in Windows PowerShell 5.1).

## Local Verification

- Commands run: `uv run pytest -v` (from `agent/`) → `63 passed in 7.52s` (including `test_quickstart_powershell_blocks_do_not_use_posix_curl_alias` and E2E FastAPI endpoint tests).
- Manual checks: Verified that all ````powershell` blocks in `specs/002-rag-agent-guardrails/quickstart.md` use `Invoke-RestMethod` with valid parameter binding (`-Method Post`, `-Uri`, `-ContentType "application/json; charset=utf-8"`, `-Body ([System.Text.Encoding]::UTF8.GetBytes($body))`) compatible with both Windows PowerShell 5.1 and PowerShell 7+.

## Deviations from Assessment

None.

## Follow-ups

- Execute `/speckit-bug-test slug=quickstart-powershell-curl` to record the verification report.
