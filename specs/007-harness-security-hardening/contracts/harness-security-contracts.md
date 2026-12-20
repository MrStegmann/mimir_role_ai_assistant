# Interface Contracts: Endurecimiento de Seguridad y Guardrails del Arnés IA

**Feature**: `007-harness-security-hardening`
**Date**: 2026-12-21

## 1. Service-to-Service Authentication (`/agent/*`)

All endpoints under `/agent/*` require the shared service credential:

- **Request Header**: `X-Agent-Service-Token: <AGENT_SERVICE_TOKEN>`
- **Comparison**: Constant-time (`hmac.compare_digest`).
- **Affected Endpoints**:
  - `POST /agent/query`
  - `POST /agent/context`
  - `GET /agent/sessions/{session_key}/character`
  - `POST /agent/sessions/{session_key}/history/search`
  - `POST /agent/campaigns`
  - `GET /agent/campaigns`
  - `PATCH /agent/campaigns/{campaign_id}`
  - `POST /agent/notes`
  - `GET /agent/notes`
- **Error Responses**:
  - `401 Unauthorized` — missing or invalid `X-Agent-Service-Token`:
    ```json
    {"detail": "Credencial de servicio ausente o inválida."}
    ```
  - `403 Forbidden` — authenticated bot attempts to read/modify a campaign, note, or owner-scoped resource belonging to another `owner_user_id`:
    ```json
    {"detail": "No tienes permisos para acceder a este recurso."}
    ```
  - `422 Unprocessable Entity` — malformed `session_key` (fails `SESSION_KEY_PATTERN`).

**Bot Serialization Contract (`discord-bot` → `api-agent`)**:
- When `user_id` is `None`, the JSON payload MUST omit the key (`exclude_none=True`); the literal string `"None"` is never sent.

---

## 2. Admin Authentication & Rate Limiting (`/admin/auth/*`)

- **Startup Contract (`api-agent`)**:
  - Process MUST fail to start (`ValueError` during `Settings` / `create_app` validation) if:
    - `JWT_SECRET` is empty, `< 32` characters, or matches a known placeholder.
    - `ADMIN_PASSWORD_HASH` is empty or not a valid bcrypt hash (`$2a$`, `$2b$`, `$2y$`).
- **Login Rate Limit (`POST /admin/auth/login`)**:
  - Window: `15` minutes (`900` s) sliding window per client origin.
  - Threshold: `5` failed attempts.
  - Lockout Response: `429 Too Many Requests` with `Retry-After: <seconds>` header:
    ```json
    {"detail": "Demasiados intentos fallidos. Inténtalo de nuevo más tarde."}
    ```
  - Cookie flags: `HttpOnly=True`, `SameSite="lax"`, `Secure=settings.cookie_secure`.
- **CORS Contract**:
  - `allow_credentials=True`
  - `allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]`
  - `allow_headers=["Content-Type", "Authorization", "X-Agent-Service-Token", "X-Request-ID"]`

---

## 3. Admin Documents CRUD & Audit (`/admin/documents/*`)

- **Path Containment**:
  - Every `GET`, `PUT`, `DELETE`, and `POST /upload` resolves `(manual_dir.resolve() / filename).resolve()` and verifies `is_relative_to(manual_dir.resolve())`. Violations return `400 Bad Request` or `403 Forbidden` without touching disk.
- **Atomic Write/Update**:
  - `POST /upload` and `PUT /{doc_id}` write to a temporary file in `manual_dir`, parse/index/sync, and swap atomically via `os.replace`. On failure, the temporary file is deleted and the previous document remains intact.
- **Permanent Delete (`DELETE /admin/documents/{doc_id}`)**:
  - Permanently removes the physical file, MongoDB registry/CSV collection, and Qdrant vectors, returning `204 No Content`.
- **Error Response Hygiene**:
  - Error `detail` messages are generic Spanish strings and MUST NOT leak stack traces, internal filesystem paths, URIs, or raw exception messages.
- **Audit Log**:
  - Every `create`, `update`, and `delete` emits a structured `admin_document_audit` log record containing `admin_username`, `doc_id`, `filename`, `file_type`, `outcome`, and optional `reason`.

---

## 4. Internal Harness Guardrail Contracts

### 4.1 Prompt Isolation (`wrap_untrusted_data`)
```text
wrap_untrusted_data(label: str, content: str, *, nonce: str) -> str
```
- Neutralizes embedded fake markers (`[CONTEXTO DEL MANUAL]`, `[EVIDENCIA]`, `[EVIDENCIA DEL MANUAL]`, `[BORRADOR A AUDITAR]`, `[CONSULTA]`, `Fuentes del manual:`, and closing/opening `<untrusted_` tags).
- Wraps content in `<untrusted_{label}_{nonce}> ... </untrusted_{label}_{nonce}>`.

### 4.2 Deterministic Output Verification (`verify_output`)
```text
verify_output(text: str, *, system_prompts: Sequence[str] = ()) -> OutputVerificationResult
```
- **Block** (returns safe Spanish fallback message): credentials/tokens/connection strings, bcrypt hashes, literal system prompt fragment leaks (≥ 40 normalized chars).
- **Redact in place**: email addresses → `[correo redactado]`, phone numbers → `[teléfono redactado]`.
- **Strip**: internal source headers (`Fuentes del manual:`, `Fuentes:`, `Sources:`, case-insensitive).

### 4.3 Tool Call Execution (`MongoCsvTool.execute`)
```text
execute(tool_name: str, arguments: Any, *, tool_call_id: str | None = None, user_query_hint: str = "") -> tuple[str, list[SearchResult]]
```
- If `tool_call_id` is omitted or empty, generates a fresh UUID hex correlation ID.
- If `arguments` is not a valid `dict` (or failed JSON parsing upstream), returns `invalid_arguments` error JSON with `tool_call_id` and `rows: []` — never silently defaults to `{}`.
- Filter keys in `arguments["filters"]` are strictly intersected against the collection's actual `columns` allowlist; unknown keys or keys starting with `_` / `$` are rejected/dropped and logged with `failure_type="security"`, `layer="tool_guard"`.

### 4.4 Evidence Re-validation (`validate_and_merge_evidence`)
- Every merged evidence list (Qdrant + MongoDB CSV) passes through:
  1. Valid `SearchResult`, non-empty `chunk_id` and `text`, complete 5-field payload.
  2. Finite `score` with `threshold <= score <= 1.0` (strict `0.48` default for `rules_rag`).
  3. Deduplication by `chunk_id` keeping the highest score.
  4. Descending sort by `score`, capped at `total_k`.

---

## 5. Backoffice Chat Debug Metadata Extension (`ChatDebugMetadata`)

Backward-compatible optional fields added to `ChatDebugMetadata` in `agent/src/dmai_agent/api/schemas.py`:

```json
{
  "failure_type": "security | content | structural | null",
  "guardrail_layer": "input | tool_guard | output_verifier | runtime | null",
  "guardrail_reason": "string | null"
}
```
Existing telemetry fields (`latency_ms`, `queue_wait_ms`, `generation_ms`, `retrieval_scores`, `guardrail_triggered`, `timeout_risk`, etc.) are now also populated when `AgentWorkflow` delegates to `RulesRAGSubgraph`.
