# Quickstart Validation Guide: Endurecimiento de Seguridad y Guardrails del Arnés IA

**Feature**: `007-harness-security-hardening`
**Date**: 2026-12-21

## Prerequisites

- Python 3.11+ with `uv` installed
- Repository dependencies already synced in `agent/` and `discord/` (`uv sync`)
- Node.js + npm for optional Backoffice tests (`backoffice/`)
- No external services (Ollama, Qdrant, MongoDB, or Discord) are required to run the deterministic security suite.

## 1. Environment Variables (Sanitized Reference)

Ensure `.env` defines strong values before starting services (never commit real values):

```env
AGENT_SERVICE_TOKEN=<random_token_at_least_32_characters>
JWT_SECRET=<random_secret_at_least_32_characters>
ADMIN_PASSWORD_HASH=<valid_bcrypt_hash>
COOKIE_SECURE=true  # in HTTPS production
RULES_RAG_SCORE_THRESHOLD=0.48
```

## 2. Run Offline Deterministic Security Verification

### Agent security & guardrail suite
```powershell
Set-Location D:\Github\DMAI\agent
uv run pytest tests/unit/test_harness_security.py -v
```

### Full agent unit test suite (regression check)
```powershell
Set-Location D:\Github\DMAI\agent
uv run pytest tests/unit/ -v
```

### Discord bot security & client suite
```powershell
Set-Location D:\Github\DMAI\discord
uv run pytest tests/unit/ -v
```

## 3. Expected Outcomes

1. **Auth & Startup (US1)**:
   - Unauthenticated requests to `/agent/*` return `401`.
   - Cross-owner campaign/note requests return `403`.
   - Missing, short (`< 32` chars), or placeholder `JWT_SECRET` or invalid `ADMIN_PASSWORD_HASH` fails startup immediately.
   - The 6th failed login attempt from the same origin within 15 minutes returns `429` with `Retry-After`.
2. **Evidence & Structured Catalogs (US2)**:
   - Merged CSV rows scoring below `0.48` are filtered out; duplicates are removed; output is sorted descending and capped.
   - Unmatched specific entity lookups return zero unrelated fallback rows.
   - Leaving `RULES_RAG_SCORE_THRESHOLD` empty preserves `0.48` instead of degrading to `0.015`.
3. **Isolation & Output Guard (US3)**:
   - Indirect prompt injections inside manual fragments, CSV cells, queries, and drafts are wrapped in per-request nonce tags and neutralized.
   - Rewritten queries that fail domain/safety checks are blocked before retrieval.
   - Simulated secrets, connection strings, and system prompt leaks trigger full safe fallback block.
   - Simulated emails/phones are redacted in place; internal `Fuentes:` headers (any casing) are stripped.
4. **Tools & Human Confirmation (US4)**:
   - Malformed tool arguments return a structured `invalid_arguments` error carrying `tool_call_id`.
   - Disallowed filter columns (`_id`, `$where`, unknown columns) are rejected/dropped and logged.
   - Pending character reset confirmation cancels cleanly on `"cancelar"` without routing to `rules_rag`.
   - Malformed `session_key` values are rejected before persistence access.
5. **Observability & Document Operations (US5)**:
   - Structured events carry `failure_type`, `layer`, `reason`, and latency/timeout metrics propagated to `ChatDebugMetadata`.
   - `DEBUG`/`INFO` logs contain zero raw queries, full prompts, credentials, hashes, or PII in both `agent` and `discord`.
   - Failed document edits/uploads leave existing files intact with no orphan temp files; error responses omit raw exception details; create/update/delete emit `admin_document_audit`.
   - Discord `agent_client` omits `user_id` when `None` (never sends `"None"`).

## References

- Feature spec: [spec.md](./spec.md)
- Implementation plan: [plan.md](./plan.md)
- Research decisions: [research.md](./research.md)
- Data model: [data-model.md](./data-model.md)
- Contracts: [contracts/harness-security-contracts.md](./contracts/harness-security-contracts.md)
