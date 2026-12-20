# Research: Endurecimiento de Seguridad y Guardrails del Arnés IA

**Feature**: `007-harness-security-hardening`
**Date**: 2026-12-21

## Overview

All design decisions for this feature are derived from the approved specification (`spec.md`), the project constitution (v4.0.0), and direct inspection of the existing `agent/`, `discord/`, and `backoffice/` codebases. No external research blockers or unresolved `NEEDS CLARIFICATION` items remain.

---

## Decision 1: Autenticación de Servicio entre `discord-bot` y `api-agent`

- **Decision**: Introduce a single shared service token configured via `AGENT_SERVICE_TOKEN` in `.env` (in both `agent` and `discord`), transmitted in the `X-Agent-Service-Token` HTTP header (or `Authorization: Bearer <token>` accepted as alternative if needed, standardized on `X-Agent-Service-Token` via FastAPI dependency) and compared with `hmac.compare_digest`. Fail-closed startup validation rejects empty/short (`< 32` chars) tokens when enabled or missing in non-test environments.
- **Rationale**: Matches the resolved clarification in `spec.md` ("Single shared service token for the Discord bot; the agent trusts the `owner_user_id` sent only by the authenticated bot"). Keeps the service boundary simple without introducing mTLS or an external IdP, while blocking unauthenticated callers (`401`) and enforcing `owner_user_id` ownership checks (`403`) on campaigns, notes, character sheets, and history search endpoints.
- **Alternatives considered**:
  - Per-user signed JWTs minted by `discord-bot` (rejected: unnecessary key-distribution complexity for a single trusted internal consumer).
  - Relying solely on Docker network isolation (rejected: violates defense-in-depth and fails SC-001 when ports are exposed locally).

## Decision 2: Arranque *Fail-Closed* y Rate Limiting del Administrador

- **Decision**:
  - Add Pydantic validators in `agent/src/dmai_agent/config.py` rejecting `JWT_SECRET` values that are empty, shorter than 32 characters, or match known placeholder strings (e.g., `"replace_with_random_secret_at_least_32_characters"`, `"changeme"`, `"secret"`).
  - Reject empty or malformed `ADMIN_PASSWORD_HASH` (must start with a valid bcrypt prefix `$2a$`, `$2b$`, or `$2y$` and have length ≥ 59 chars).
  - Implement an in-memory sliding-window `LoginRateLimiter` in `agent/src/dmai_agent/api/admin_auth.py` keyed by client origin IP (`request.client.host` or validated proxy header) with `max_attempts = 5` and `window_seconds = 900` (15 minutes). Return HTTP `429 Too Many Requests` with `Retry-After` header once exceeded.
  - Restrict CORS `allow_methods` (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS`) and `allow_headers` (`Content-Type`, `Authorization`, `X-Agent-Service-Token`, `X-Request-ID`) instead of `"*"`.
- **Rationale**: Eliminates default/weak secret footguns at process startup before traffic is accepted, and aligns with the resolved 5-attempts / 15-minute lockout specification.
- **Alternatives considered**:
  - External Redis-backed rate limiter (rejected: violates minimal stack footprint; in-memory sliding window is sufficient for single-instance deployment per spec Assumptions).
  - Logging a warning instead of failing startup (rejected: does not satisfy fail-closed SC-002).

## Decision 3: Invariantes de Evidencia y `effective_rules_rag_score_threshold`

- **Decision**:
  - Enforce a single post-merge validation helper `validate_and_merge_evidence(items, *, threshold, total_k)` in `agent/src/dmai_agent/graph/rules_rag/retrieval.py` called both after Qdrant retrieval and after merging `MongoCsvTool` structured rows. It filters out scores `< threshold`, invalid/NaN scores, or missing required payload fields, deduplicates by `chunk_id` keeping the highest score, sorts descending, and caps at `total_k`.
  - In `agent/src/dmai_agent/tools/csv_mongo_tool.py`, remove any fallback that returns top unrelated rows when a query asks for a specific entity name that does not literally match. Only allow broad listing/ranking queries when the user explicitly requests a list/ranking and no unmatched entity name is present.
  - In `agent/src/dmai_agent/config.py`, ensure `effective_rules_rag_score_threshold` defaults strictly to `0.48` whenever `RULES_RAG_SCORE_THRESHOLD` is unset/empty, without silently inheriting the legacy `RAG_SCORE_THRESHOLD` default (`0.015`). Keep `rag_score_threshold` isolated to non-rules legacy paths.
- **Rationale**: Guarantees `MongoCsvTool` rows cannot bypass the exact same evidence quality gates applied to Qdrant chunks, preventing hallucinated or irrelevant catalog responses (FR-004, FR-005, FR-006).
- **Alternatives considered**:
  - Trusting `MongoCsvTool` scores implicitly as `1.0` (rejected: causes fallback/token matches with score `0.35` or `0.45` to bypass the `0.48` strict threshold).

## Decision 4: Aislamiento de Datos No Fiables (Delimiter Nonces)

- **Decision**: Create a dedicated security module `agent/src/dmai_agent/security/prompt_isolation.py` providing `wrap_untrusted_data(label, content, *, nonce)` and `generate_request_nonce()` (using `secrets.token_hex(8)`). Every prompt builder (`rules_rag/prompts.py`, `graph/prompts.py`, `tools/csv_mongo_tool.py`) wraps user queries, retrieved manual fragments, CSV rows/columns, clean history, and generated drafts inside unique per-request boundary tags (e.g., `<untrusted_{label}_{nonce}>...</untrusted_{label}_{nonce}>`) after neutralizing embedded control/fake section markers (`[CONTEXTO DEL MANUAL]`, `[EVIDENCIA]`, `[BORRADOR A AUDITAR]`, `<untrusted_`, etc.).
- **Rationale**: Per-request cryptographic nonces prevent untrusted corpus text, CSV cells, or player inputs from escaping their data block or spoofing instructions inside the generator, query rewriter, tool planner, or fidelity auditor (FR-007).
- **Alternatives considered**:
  - Static XML tags or bracket headers like `[EVIDENCIA]` (rejected: trivially spoofable via indirect prompt injection inside a document or query).

## Decision 5: Verificador Determinista de Salida (Estrategia Híbrida)

- **Decision**: Create `agent/src/dmai_agent/security/output_guard.py` with `verify_output(text, *, system_prompts=(), mode="hybrid") -> OutputVerificationResult`.
  - **Hard block** (replace full response with a safe Spanish fallback message and log `failure_type="security"`, `layer="output_verifier"`):
    - Secrets/credentials/API keys/connection strings (`mongodb://`, `mongodb+srv://`, `Bearer ...`, `sk-...`, Discord-like tokens, `JWT_SECRET`, `password_hash` bcrypt patterns `$2a$/$2b$/$2y$`).
    - Literal leakage of internal system prompt fragments (normalized sliding-window substring match against registered system prompts ≥ 40 chars).
  - **In-place redaction / stripping**:
    - Incidental PII: email addresses → `[correo redactado]`, phone numbers → `[teléfono redactado]`.
    - Internal source headers (`Fuentes del manual:`, `Fuentes:`, `Sources:`, case-insensitive) stripped before delivery.
  - Apply `verify_output` uniformly at the exit of `AgentWorkflow.ainvoke`, `AgentWorkflow.prepare_context`, `RulesRAGSubgraph`, and after `spell_formatter` deterministic outputs. Also escape Markdown table pipes (`|`) and newlines inside `spell_formatter.py` cells.
- **Rationale**: Implements the resolved hybrid strategy from `spec.md` Clarifications while keeping latency < 1 ms and zero LLM dependency (FR-009, FR-010).
- **Alternatives considered**:
  - Full block on any PII match (rejected: overly disruptive for incidental emails/phones per user clarification).
  - LLM-based output guard (rejected: non-deterministic, adds latency, and itself vulnerable to indirect injection).

## Decision 6: Trazabilidad de Herramientas, Lista Blanca de Filtros y Confirmaciones Humanas

- **Decision**:
  - Assign a correlation ID (`tool_call_id`, generated via `uuid.uuid4().hex` if omitted by the inference provider) to every tool call in `OllamaLLMClient.generate_with_tools` and `MongoCsvTool.execute`.
  - When tool arguments fail JSON parsing or are not a `dict`, return a structured error payload linked to `tool_call_id` (`{"error": "invalid_arguments", "tool_call_id": ...}`) instead of silently replacing with `{}`.
  - In `csv_catalog_store.py` / `csv_mongo_tool.py`, strictly allowlist filter keys against the collection's actual `columns` metadata, rejecting/dropping unknown keys, keys starting with `_` or `$`, and MongoDB operators.
  - In `AgentWorkflow`, evaluate pending human-in-the-loop confirmation state (e.g., pending character sheet reset/archive) *before* routing to `rules_rag` or any other branch, so a plain `"cancelar"` cancels cleanly without losing state.
  - Validate `session_key` against `SESSION_KEY_PATTERN` in `MongoPersistenceService` write/reset entry points before accessing MongoDB.
- **Rationale**: Closes silent tool failure paths, prevents NoSQL operator/field injection, and protects destructive character actions from intent-routing regressions (FR-011–FR-014).
- **Alternatives considered**:
  - Coercing malformed arguments to `{}` (rejected: triggers unintended unfiltered queries).

## Decision 7: Taxonomía Estructurada de Registros, Sanitización Dual y Gestión Atómica de Documentos

- **Decision**:
  - Standardize a structured event helper `build_harness_event(*, failure_type, layer, reason, **meta)` in `agent/src/dmai_agent/observability/query_log.py` where `failure_type ∈ {"structural", "content", "security"}` and `layer ∈ {"input", "tool_guard", "output_verifier", "runtime"}`.
  - Propagate `latency_ms`, `queue_wait_ms`, `generation_ms`, `retrieval_scores`, `timeout_risk`, and guardrail fields from `RulesRAGSubgraph` into `AgentWorkflow` state and `ChatDebugMetadata` in `admin_chat.py`.
  - Expand `sanitizing_filter` in `agent/src/dmai_agent/observability/logging_setup.py` to strip raw user queries, full prompts, sensitive argument values, bcrypt hashes, tokens, passwords, emails, and phones even at `DEBUG` level. Mirror the sanitizing loguru filter in `discord/src/dmai_discord/logging_setup.py` (or `main.py`).
  - Fix `discord/src/dmai_discord/agent_client.py` so `user_id=None` is omitted (`exclude_none=True`) and never coerced to `"None"`.
  - Harden `admin_documents.py`:
    - Containment check `resolved = (manual_dir.resolve() / filename).resolve(); resolved.is_relative_to(manual_dir.resolve())` before every read, write, and delete (blocking symlink traversal).
    - Atomic writes via temporary file in `manual_dir` + `os.replace`, preserving the previous file on chunking/indexing/MongoDB failure and cleaning up orphaned temp files.
    - Generic HTTP error messages (no raw exception strings leaked to client).
    - Permanent delete (disk + MongoDB registry/CSV + Qdrant) with structured audit log entry (`admin_document_audit`).
- **Rationale**: Ensures observability never leaks user or secret data, gives Backoffice operators full diagnostic visibility, and makes document mutations safe and auditable (FR-015–FR-019).
- **Alternatives considered**:
  - Soft-delete archive for documents (rejected per spec Clarification: permanent deletion with path validation and audit log entry).

## Decision 8: Suite de Pruebas Offline y Deterministas del Arnés

- **Decision**: Add dedicated unit/security test modules in `agent/tests/unit/` and `discord/tests/unit/` using fake deterministic LLM clients, in-memory Qdrant/fake stores, and `httpx.AsyncClient` / FastAPI `TestClient` with zero network calls:
  - `agent/tests/unit/test_harness_security.py` (auth, ownership, fail-closed config, rate limiter, prompt isolation, output guard, tool correlation/malformed args, filter allowlist, document atomicity/traversal, log sanitization)
  - `discord/tests/unit/test_agent_client_security.py` (service token header, `None` omission, Discord log sanitization)
  - Update existing tests where auth header or strict `0.48` threshold changes test setup.
- **Rationale**: Satisfies FR-020 and SC-008 with zero external dependencies and repeatable CI execution.
