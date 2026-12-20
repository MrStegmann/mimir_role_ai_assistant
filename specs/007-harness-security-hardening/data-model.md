# Data Model: Endurecimiento de Seguridad y Guardrails del Arnés IA

**Feature**: `007-harness-security-hardening`
**Date**: 2026-12-21

## Overview

This feature primarily introduces in-memory security primitives, stricter Pydantic configuration/request validation, and structured telemetry fields. It does not require breaking schema migrations on existing MongoDB collections; new fields added to `ChatDebugMetadata` and structured logs are backward-compatible and optional.

---

## 1. Security Configuration Settings (`Settings` extensions)

Located in `agent/src/dmai_agent/config.py` (and mirrored token in `discord/src/dmai_discord/config.py`).

| Field | Env Variable | Type | Constraints / Validation Rules |
|-------|--------------|------|-------------------------------|
| `agent_service_token` | `AGENT_SERVICE_TOKEN` | `SecretStr` (or `str`) | Required shared token for `/agent/*` endpoints; must be non-empty, `>= 32` characters, and not in placeholder denylist on strict startup. |
| `jwt_secret` | `JWT_SECRET` | `str` | Required; `>= 32` characters; must not match known placeholders (e.g. `replace_with_random_secret_at_least_32_characters`, `changeme`, `secret`, `default`). Fail-closed on startup. |
| `admin_password_hash` | `ADMIN_PASSWORD_HASH` | `str` | Required; must be a valid bcrypt hash (`$2a$`, `$2b$`, or `$2y$` prefix, length `>= 59`). Fail-closed on startup. |
| `cookie_secure` | `COOKIE_SECURE` | `bool` | Defaults to `False` for local HTTP dev; documented as `True` in HTTPS production. |
| `effective_rules_rag_score_threshold` | `RULES_RAG_SCORE_THRESHOLD` | `float` (property) | Strictly defaults to `0.48` when `RULES_RAG_SCORE_THRESHOLD` is unset/empty; never silently inherits legacy `RAG_SCORE_THRESHOLD` default (`0.015`). |

---

## 2. LoginRateLimiter State (In-Memory)

Located in `agent/src/dmai_agent/api/admin_auth.py`.

| Attribute | Type | Description |
|-----------|------|-------------|
| `max_attempts` | `int` | Maximum failed login attempts per origin (`5`). |
| `window_seconds` | `float` | Sliding window duration in seconds (`900.0`, i.e., 15 minutes). |
| `_attempts` | `dict[str, deque[float]]` | Monotonic timestamps of recent failed attempts keyed by normalized origin identifier (client IP). |

**State Transitions**:
- On failed login for `origin`: prune timestamps older than `now - window_seconds`; if `len(attempts) >= max_attempts`, reject with HTTP `429` and `Retry-After`; otherwise append `now`.
- On successful login for `origin`: clear `_attempts[origin]`.

---

## 3. UntrustedDataBlock (`prompt_isolation.py`)

Logical wrapper generated per request/invocation to isolate untrusted content from system instructions.

| Field | Type | Description |
|-------|------|-------------|
| `label` | `str` | Normalized data source tag (e.g., `manual_evidence`, `csv_row`, `player_query`, `clean_history`, `draft`). |
| `nonce` | `str` | Cryptographically random per-request hex identifier (`16` hex chars from `secrets.token_hex(8)`). |
| `sanitized_content` | `str` | Raw content with fake section markers and matching tag boundaries neutralized. |
| `rendered` | `str` | `<untrusted_{label}_{nonce}>\n{sanitized_content}\n</untrusted_{label}_{nonce}>` |

---

## 4. OutputVerificationResult (`output_guard.py`)

Deterministic decision returned before any assistant response is delivered.

| Field | Type | Description |
|-------|------|-------------|
| `action` | `Literal["allow", "sanitized", "blocked"]` | Final delivery disposition. |
| `final_text` | `str` | Safe text to deliver (original, redacted/stripped, or safe fallback message). |
| `blocked_reasons` | `list[str]` | Codes for hard-block triggers (e.g., `secret_leak`, `connection_string_leak`, `system_prompt_leak`). |
| `redacted_reasons` | `list[str]` | Codes for in-place redactions (e.g., `pii_email`, `pii_phone`, `source_header_stripped`). |
| `failure_type` | `Literal["security"] \| None` | Set to `"security"` whenever `action == "blocked"` or secret/PII trigger fired. |

---

## 5. HarnessEvent / Structured Log Taxonomy (`observability/query_log.py`)

Standardized metadata-only record emitted via `loguru` (never containing raw query text, full prompts, tool arg values, credentials, or PII).

| Field | Type | Allowed Values / Constraints |
|-------|------|------------------------------|
| `event` | `str` | Event name (e.g., `agent_query`, `harness_guardrail`, `tool_execution`, `admin_document_audit`). |
| `failure_type` | `Literal["structural", "content", "security"] \| None` | Standardized failure taxonomy category. |
| `layer` | `Literal["input", "tool_guard", "output_verifier", "runtime"]` | Pipeline layer emitting the event. |
| `reason` | `str` | Short deterministic code (e.g., `unauthorized_service`, `owner_mismatch`, `invalid_tool_args`, `disallowed_filter_column`, `prompt_injection_detected`, `output_secret_leak`, `evidence_below_threshold`). |
| `tool_call_id` | `str \| None` | Correlation ID linking tool request, execution, error, and log entry. |
| `latency_ms` | `float \| None` | Total elapsed time in milliseconds. |
| `queue_wait_ms` | `float \| None` | Time spent waiting in `InferenceGate`. |
| `generation_ms` | `float \| None` | Time spent in LLM generation. |
| `retrieval_scores` | `list[float]` | Validated relevance scores. |
| `timeout_risk` | `Literal["ok", "warning", "critical"]` | Derived budget proximity risk level. |

---

## 6. ToolExecutionError (Structured Tool Error Payload)

Returned to the LLM or caller when a tool call fails validation without crashing or falling back to empty args.

| Field | Type | Description |
|-------|------|-------------|
| `error` | `str` | Machine-readable error code (`invalid_arguments`, `disallowed_filter`, `unknown_tool`, `collection_not_found`). |
| `tool_call_id` | `str` | Unique correlation identifier matching the tool invocation. |
| `tool_name` | `str` | Invoked tool name. |
| `details` | `str` | Safe, non-sensitive error description. |
| `rows` | `list` | Always `[]` on error. |

---

## 7. AdminDocumentAuditRecord (Structured Audit Log Entry)

Emitted on every Backoffice document create (`upload`), update (`put`), and permanent deletion (`delete`).

| Field | Type | Description |
|-------|------|-------------|
| `event` | `Literal["admin_document_audit"]` | Constant audit event identifier. |
| `action` | `Literal["create", "update", "delete"]` | Document lifecycle operation. |
| `admin_username` | `str` | Authenticated administrator username. |
| `doc_id` | `str` | Normalized document identifier. |
| `filename` | `str` | Validated basename contained in `manual_dir`. |
| `file_type` | `Literal["md", "txt", "csv"]` | Document format. |
| `outcome` | `Literal["success", "failed"]` | Operation result. |
| `reason` | `str \| None` | Error code if `outcome == "failed"` (never raw exception text). |

---

## 8. Entity Relationships

```mermaid
flowchart LR
    Bot["discord-bot (AGENT_SERVICE_TOKEN)"] -->|"X-Agent-Service-Token + owner_user_id"| Auth["Service Auth Dependency"]
    Auth -->|"401/403 or pass"| Workflow["AgentWorkflow"]
    Workflow -->|"1. Pending Confirmation"| Confirm["Human Confirmation Gate"]
    Confirm -->|"2. Isolate Input"| Isolation["UntrustedDataBlock (nonce)"]
    Isolation -->|"3. Tool Call (tool_call_id)"| ToolGuard["MongoCsvTool Allowlist & Validation"]
    ToolGuard -->|"4. Evidence Merge"| Evidence["Validated EvidenceBundle (>= 0.48)"]
    Evidence -->|"5. Generate / Format"| OutGuard["OutputVerificationResult (hybrid)"]
    OutGuard -->|"6. Metadata-only Event"| Telemetry["HarnessEvent (loguru + ChatDebugMetadata)"]
```
