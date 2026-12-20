# Implementation Plan: Endurecimiento de Seguridad y Guardrails del Arnés IA

**Branch**: `007-harness-security-hardening` | **Date**: 2026-12-21 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/007-harness-security-hardening/spec.md`

## Summary

Remediación exhaustiva derivada de la auditoría de fiabilidad y seguridad del arnés y guardrails de DMAI (Mimir) en `api-agent` y `discord-bot`: autenticación de servicio compartida (`AGENT_SERVICE_TOKEN` + `X-Agent-Service-Token`) y verificación de pertenencia (`owner_user_id`), arranque *fail-closed* ante secretos ausentes/débiles o hashes bcrypt inválidos, limitación de intentos de login admin (5 por origen / 15 min) con CORS restringido, revalidación estricta de invariantes de evidencia en `rules_rag` y `MongoCsvTool` con umbral seguro por defecto (`0.48`), aislamiento de datos no fiables mediante delimitadores con *nonce* por petición, verificación determinista híbrida de salida (bloqueo total para secretos/system-prompt y redacción *in situ* para PII/fuentes), correlación `tool_call_id` con fallo cerrado ante argumentos corruptos y lista blanca de columnas en filtros CSV, respeto de confirmaciones humanas (`"cancelar"`), taxonomía estructurada de eventos (`failure_type`, `layer`, `reason`) sin fugas en logs (`DEBUG`/`INFO`) ni errores, gestión atómica y auditada de documentos administrativos con validación de contención de ruta, y suite de pruebas offline y deterministas.

## Technical Context

**Language/Version**: Python 3.11+ (`agent/` y `discord/`); TypeScript/React 18+ (`backoffice/`, solo compatibilidad de contrato si aplica)

**Primary Dependencies**: FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, LangGraph, `httpx`, `PyJWT`, `pwdlib[bcrypt]`, `motor`/`pymongo`, `qdrant-client`, `loguru`, `discord.py` v2.4+, `uv`

**Storage**: MongoDB (URI-only vía `MONGO_URI`), Qdrant (URI-only vía `QDRANT_URI`), sistema de archivos local para `manual_dir` (sin TinyDB)

**Testing**: `pytest` + `pytest-asyncio` (offline, determinista, con dobles en memoria; sin red ni Ollama/Qdrant/MongoDB reales)

**Target Platform**: Linux containers (Docker Compose) y desarrollo local Windows/PowerShell

**Project Type**: Multi-service web backend (`api-agent`) + Discord bot (`discord-bot`) + lightweight admin web app (`backoffice`)

**Performance Goals**: Overhead determinista de guardrails de entrada/salida < 5 ms por turno; cero llamadas extra a LLM para verificación de salida o aislamiento de prompts

**Constraints**: Cero hardcoding de secretos/URLs; arranque *fail-closed* ante configuración insegura; cero fugas de consultas/prompts/secretos en logs en cualquier nivel; 100% determinismo y ejecución offline en la suite de seguridad

**Scale/Scope**: Instancia única de `api-agent` y `discord-bot` (rate limiter en memoria por proceso); remediación acotada a `agent/`, `discord/` y pruebas unitarias/seguridad asociadas

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Flujo unificado en `api-agent`, RAG obligatorio y fidelidad sin invención | PASS | Refuerza invariantes de evidencia en `rules_rag` y `MongoCsvTool`, umbral `0.48` por defecto y verificación determinista de salida. |
| II. Rol único de jugador y aislamiento de accesos | PASS | Añade `AGENT_SERVICE_TOKEN` entre `discord-bot` y `api-agent` y valida pertenencia estricta de `owner_user_id`. |
| III. Backoffice ligero y autenticación persistida en MongoDB | PASS | Mantiene `PyJWT` (`HttpOnly`) + `pwdlib[bcrypt]` en MongoDB `users`; añade validación *fail-closed* de secretos, rate limiting 5/15m, CORS acotado y auditoría de documentos. |
| IV. Inferencia local Ollama (cero hardcoding), contexto ~8k y persistencia por URI | PASS | Mantiene `OLLAMA_BASE_URL`/`OLLAMA_MODEL` sin defaults y MongoDB/Qdrant únicamente por URI; sin TinyDB. |
| V. Contratos tipados, confidencialidad documental y calidad verificable | PASS | Contratos Pydantic v2, sanitización estricta de logs, cero datos sensibles en `specs/`, pruebas offline con `pytest`/`pytest-asyncio`. |

**Post-Design Re-check**: PASS. Zero violations or unjustified complexity introduced.

## Project Structure

### Documentation (this feature)

```text
specs/007-harness-security-hardening/
├── plan.md                                     # This file
├── research.md                                 # Phase 0 architectural & security decisions
├── data-model.md                               # Phase 1 entities, configs, and event schemas
├── quickstart.md                               # Phase 1 validation guide
├── contracts/
│   └── harness-security-contracts.md           # Phase 1 HTTP & internal guardrail contracts
└── tasks.md                                    # Phase 2 output (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
agent/
├── src/dmai_agent/
│   ├── config.py                               # Fail-closed secret/hash validators, AGENT_SERVICE_TOKEN, strict 0.48 rules threshold
│   ├── security/                               # [NEW] Deterministic security guardrail modules
│   │   ├── __init__.py
│   │   ├── prompt_isolation.py                 # Per-request nonce boundary wrapping & marker neutralization
│   │   └── output_guard.py                     # Hybrid output verifier (block secrets/prompt leaks, redact PII/sources)
│   ├── api/
│   │   ├── app.py                              # Service-token auth dependency on /agent/*, restricted CORS
│   │   ├── admin_auth.py                       # In-memory LoginRateLimiter (5 attempts / 15m -> 429)
│   │   ├── admin_chat.py                       # Propagate guardrail/latency/timeout telemetry to ChatDebugMetadata
│   │   ├── admin_documents.py                  # Path containment, atomic writes w/ rollback, generic errors, audit logs
│   │   └── schemas.py                          # Optional failure_type/guardrail_layer/guardrail_reason on ChatDebugMetadata
│   ├── graph/
│   │   ├── workflow.py                         # Unified controls, pending human confirmation before rules_rag, output_guard
│   │   ├── prompts.py                          # Nonce-based untrusted data wrapping
│   │   ├── spell_formatter.py                  # Pipe/newline escaping & structural validation
│   │   └── rules_rag/
│   │       ├── retrieval.py                    # Unified validate_and_merge_evidence gate
│   │       ├── prompts.py                      # Nonce-based untrusted data wrapping
│   │       └── subgraph.py                     # Re-validate rewritten query, merged CSV evidence, output_guard, metrics
│   ├── llm/
│   │   └── ollama_client.py                    # tool_call_id correlation & fail-closed on malformed tool args
│   ├── tools/
│   │   └── csv_mongo_tool.py                   # Filter column allowlist, no arbitrary row fallback, tool_call_id tracing
│   ├── persistence/
│   │   ├── csv_catalog_store.py                # Strict column allowlist validation against collection schema
│   │   └── mongo_store.py                      # session_key pattern validation before write/reset
│   └── observability/
│       ├── logging_setup.py                    # Expanded redaction (queries, prompts, hashes, tokens, PII) at all levels
│       └── query_log.py                        # Structured build_harness_event taxonomy helper
└── tests/
    └── unit/
        └── test_harness_security.py            # [NEW] Offline deterministic security & guardrail test suite

discord/
├── src/dmai_discord/
│   ├── config.py                               # AGENT_SERVICE_TOKEN setting
│   ├── agent_client.py                         # Send X-Agent-Service-Token header, omit None user_id
│   └── main.py                                 # Configure sanitizing loguru filter
└── tests/
    └── unit/
        └── test_agent_client_security.py       # [NEW] Offline tests for service token, None omission, log redaction
```

**Structure Decision**: Extends the existing monorepo layout (`agent/`, `discord/`) by introducing a focused `dmai_agent.security` package containing the two pure, deterministic guardrail modules (`prompt_isolation.py` and `output_guard.py`). All other changes harden existing modules in place without introducing new services or external dependencies.

## Complexity Tracking

No Constitution violations require justification.
