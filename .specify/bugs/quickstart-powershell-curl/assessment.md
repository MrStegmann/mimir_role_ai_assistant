# Bug Assessment: PowerShell `curl` alias fails on `quickstart.md` HTTP validation snippets

- **Slug**: quickstart-powershell-curl
- **Created**: 2026-11-27T01:34:00+01:00
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: low

## Report (verbatim or summarized)

> ```text
> PS D:\Github\DMAI> curl -X POST http://localhost:8000/agent/query `
> >>      -H "Content-Type: application/json" `
> >>      -d '{"session_key":"admin:smoke1","query":"¿Cómo funciona la iniciativa en combate?"}'
> Invoke-WebRequest : No se puede enlazar el parámetro 'Headers'. No se puede convertir el valor "Content-Type: application/json" de tipo "System.String" al 
> tipo "System.Collections.IDictionary".
> En línea: 2 Carácter: 9
> +      -H "Content-Type: application/json" `
> +         ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
>     + CategoryInfo          : InvalidArgument: (:) [Invoke-WebRequest], ParameterBindingException
>     + FullyQualifiedErrorId : CannotConvertArgumentNoMessage,Microsoft.PowerShell.Commands.InvokeWebRequestCommand
> ```

**URL Trust Policy record**:
- **Verbatim URL**: `http://localhost:8000/agent/query`
- **Parsed host**: `localhost`
- **Policy branch**: `auto-refused: loopback host (localhost)` (not fetched; URL appears as target of the pasted CLI command).

## Symptom

Executing the `powershell`-fenced validation command from `specs/002-rag-agent-guardrails/quickstart.md` (lines 51–55) in Windows PowerShell 5.1 fails immediately with `ParameterBindingException` on `Invoke-WebRequest` (`CannotConvertArgumentNoMessage` binding `"Content-Type: application/json"` of type `System.String` to `Headers` of type `System.Collections.IDictionary`) instead of sending a `POST /agent/query` HTTP JSON request to the FastAPI service.

## Reproduction

1. Open Windows PowerShell 5.1 (`powershell.exe`) in `d:\Github\DMAI`.
2. Copy and run the snippet from `specs/002-rag-agent-guardrails/quickstart.md:51-55`:
   ```powershell
   curl -X POST http://localhost:8000/agent/query `
     -H "Content-Type: application/json" `
     -d '{"session_key":"admin:smoke1","query":"¿Cómo funciona la iniciativa en combate?"}'
   ```
3. Observe that PowerShell resolves `curl` to its built-in `Invoke-WebRequest` alias and aborts with `Invoke-WebRequest : No se puede enlazar el parámetro 'Headers'`.

## Suspected Code Paths

- `specs/002-rag-agent-guardrails/quickstart.md:51-55` — fenced as ````powershell` with PowerShell backtick continuations (`` ` ``), but uses POSIX `curl` flags (`-X POST`, `-H`, `-d`) that fail against Windows PowerShell's `curl -> Invoke-WebRequest` alias.
- `specs/002-rag-agent-guardrails/quickstart.md:58-62` — identical ````powershell` `curl -X POST ... -H ... -d ...` pattern for the out-of-domain smoke test, subject to the exact same `ParameterBindingException`.
- `specs/002-rag-agent-guardrails/quickstart.md:47-49` — fenced as ````powershell` using `curl http://localhost:8000/health`; in Windows PowerShell 5.1 this invokes `Invoke-WebRequest` (returning a formatted `HtmlWebResponseObject` wrapper or prompting for `-UseBasicParsing` rather than raw JSON output).
- `specs/001-corpus-rag-qdrant/quickstart.md:19-21` — uses `curl http://localhost:6333/healthz` inside a ````bash` block (consistent with Bash, though Windows PowerShell users copying `curl` encounter the same alias behavior).

## Root Cause Hypothesis

In Windows PowerShell 5.1 (`Desktop` edition, the default `powershell.exe` on Windows), `curl` is a built-in command alias for `Microsoft.PowerShell.Commands.InvokeWebRequestCommand` (`Invoke-WebRequest`). `specs/002-rag-agent-guardrails/quickstart.md` mixed PowerShell syntax (````powershell` code fence and `` ` `` line continuations) with POSIX `curl` CLI flags (`-X`, `-H`, `-d`). When executed in Windows PowerShell, `-H` binds by prefix to `Invoke-WebRequest -Headers` (which expects an `IDictionary`/hashtable rather than `"Content-Type: application/json"`), throwing `ParameterBindingException` before any HTTP request is sent. Confidence: high.

## Proposed Remediation

**Preferred**: Replace the hybrid POSIX-`curl` commands inside the ````powershell` blocks of `specs/002-rag-agent-guardrails/quickstart.md` (lines 47–63, and optionally add a snippet for step 5 `GET /agent/sessions/.../character`) with idiomatic PowerShell `Invoke-RestMethod` commands that work identically in both Windows PowerShell 5.1 and PowerShell 7 (`pwsh`), encoding UTF-8 payloads explicitly so Spanish characters (`¿Cómo...`) are never corrupted by Windows-1252 default encoding in PowerShell 5.1:

```powershell
# Health check
Invoke-RestMethod -Uri "http://localhost:8000/health"

# Consulta válida con cita obligatoria
$body = @{
  session_key = "admin:smoke1"
  query       = "¿Cómo funciona la iniciativa en combate?"
} | ConvertTo-Json -Compress
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/agent/query" `
  -ContentType "application/json; charset=utf-8" `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
```

**Alternatives**:
- Use `curl.exe` explicitly in PowerShell (`curl.exe` bypasses the `Invoke-WebRequest` alias). Trade-off: in Windows PowerShell 5.1 (prior to PS 7.3 `PSNativeCommandArgumentPassing`), single-quoted JSON `-d '{"session_key":"admin:smoke1",...}'` still has its inner double quotes stripped when passed to native Win32 `curl.exe`, causing FastAPI (`AgentQueryRequest` in `agent/src/dmai_agent/api/schemas.py`) to return `422 Unprocessable Entity` (`json_invalid`), and non-ASCII characters (`¿Cómo`) can suffer OEM/ANSI codepage corruption unless piped via `--data-binary '@-'`.
- Provide dual snippets (`powershell` using `Invoke-RestMethod` + `bash` using POSIX `curl` with `\` line continuations) if cross-shell copy-paste (WSL/Linux/macOS + Windows PowerShell) is desired. Trade-off: slightly longer `quickstart.md`, but supports both shells cleanly.

**Files likely to change**:
- `specs/002-rag-agent-guardrails/quickstart.md`
- `specs/001-corpus-rag-qdrant/quickstart.md` (optional, if adding a PowerShell note or `Invoke-RestMethod` equivalent alongside the existing `bash` snippet)

**Tests to add or update**:
- Manual smoke verification of all commands in `specs/002-rag-agent-guardrails/quickstart.md` section 4 under Windows PowerShell 5.1 against a running `uvicorn` instance (`GET /health`, `POST /agent/query` in-domain with Spanish `¿`/`ó` characters, `POST /agent/query` out-of-domain, and `GET /agent/sessions/{session_key}/character`).
- Optional documentation lint check ensuring ````powershell` blocks in `specs/**/quickstart.md` do not invoke bare `curl -X` / `curl -H` / `curl -d`.

## Risks & Considerations

- **Documentation-only scope**: No runtime Python code in `agent/src/dmai_agent/` is defective (`POST /agent/query` in `agent/src/dmai_agent/api/app.py:159-186` expects standard UTF-8 JSON matching `AgentQueryRequest`), so fixing `quickstart.md` carries zero regression risk to API or test behavior.
- **UTF-8 encoding in Windows PowerShell 5.1**: `Invoke-RestMethod -Body $jsonString -ContentType "application/json"` without `charset=utf-8` or UTF-8 byte encoding encodes strings as ISO-8859-1 / Windows-1252 in PowerShell 5.1, which can corrupt `¿Cómo` or trigger UTF-8 decode errors in ASGI/FastAPI; encoding `$body` via `[System.Text.Encoding]::UTF8.GetBytes($body)` (or `-ContentType "application/json; charset=utf-8"`) avoids this pitfall.
- **Naive `curl -> curl.exe` replacement trap**: Simply changing `curl` to `curl.exe` while keeping `-d '{"session_key":...}'` will still fail on Windows PowerShell 5.1 due to Win32 native argument quote stripping.

## Open Questions

- Should `specs/002-rag-agent-guardrails/quickstart.md` show only PowerShell (`Invoke-RestMethod`) snippets, or include both PowerShell (`Invoke-RestMethod`) and Bash (`curl`) variants?
