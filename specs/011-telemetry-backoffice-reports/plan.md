# Implementation Plan: Sección de Telemetría en Backoffice y Pipeline de Registro de Interacciones LLM

**Branch**: `011-telemetry-backoffice-reports` | **Date**: 2026-12-24 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/011-telemetry-backoffice-reports/spec.md`

## Summary

Implementar una pipeline de telemetría asíncrona, no bloqueante y sanitizada dentro de `api-agent` que registre cada interacción conversacional (`POST /agent/query` y `POST /admin/sessions/{session_id}/chat`) en una nueva colección MongoDB dedicada (`interaction_telemetry`) con pregunta, respuesta final, métricas de latencia/timeout, fuentes recuperadas con sus puntuaciones (sin texto íntegro de fragmentos), herramientas/flujos ejecutados, identificador de usuario seudonimizado (`HMAC-SHA256`) y retención automática TTL de 90 días (configurable). Además, exponer endpoints protegidos `/admin/telemetry/*` y añadir la nueva sección **Telemetría** (`/telemetry`) en el Backoffice web para visualizar KPIs agregados, filtrar/paginar interacciones, inspeccionar el detalle completo y exportar informes detallados en `CSV` (con protección contra inyección de fórmulas) y `JSON`.

## Technical Context

**Language/Version**: Python 3.11+ (`agent/`), TypeScript 5.6+ / React 18+ (`backoffice/`)

**Primary Dependencies**:
- Backend (`agent/`): FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, `motor` / `pymongo`, `loguru`, `PyJWT`, `pwdlib[bcrypt]`
- Frontend (`backoffice/`): React 18, React Router v6, `@tanstack/react-query`, `lucide-react`, `react-markdown`, Tailwind CSS, Vite 5

**Storage**: MongoDB por URI (`MONGO_URI`, `MONGODB_DB`) — nueva colección `interaction_telemetry` con índice TTL sobre `created_at` (`TELEMETRY_RETENTION_DAYS`, default `90`) e índices compuestos para consulta eficiente. Sin TinyDB ni archivos locales.

**Testing**: `pytest` + `pytest-asyncio` (backend), `vitest` + `@testing-library/react` (frontend)

**Target Platform**: Servicios Linux/Docker (`api-agent`, `backoffice-web`) y desarrollo local en Windows/Linux.

**Project Type**: Web application (backend FastAPI existente + frontend React/Vite existente)

**Performance Goals**:
- Impacto 0% en disponibilidad/entrega de respuesta al usuario si MongoDB falla o se demora (escritura en tarea asíncrona con timeout de 3.0 s).
- Consultas paginadas y resumen agregado `/admin/telemetry*` en `< 2 s` para hasta `10.000` registros (SC-004).
- Exportación acotada a `TELEMETRY_EXPORT_MAX_RECORDS` (default `5000`) por descarga.

**Constraints**:
- Sanitización obligatoria de secretos/URIs/tokens/hashes en `query`, `response`, `guardrail_reason` y `session_key` antes de persistir (reutilizando `sanitize_log_text`).
- Seudonimización estable de `user_id` mediante `HMAC-SHA256` (sin almacenar IDs reales de Discord).
- Logs operativos de consola (`loguru`) 100% libres de texto crudo de preguntas, respuestas o secretos.
- Autenticación reutilizada de administrador único (`dmai_admin_session` cookie `HttpOnly` JWT) con `401 Unauthorized` en cualquier acceso no autenticado.
- Sin nuevas dependencias externas (ni npm ni PyPI) y sin nuevos servicios de infraestructura.

**Scale/Scope**: 1 colección nueva en MongoDB, 1 pipeline de captura + 1 store + 1 router FastAPI + extensión mínima de `config.py`/`app.py`/`admin_chat.py`, y 1 nueva sección en el Backoffice (1 página, 3 componentes, 1 módulo API y enlace de navegación).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio Constitucional | Estado (Pre-Diseño) | Estado (Post-Diseño) | Evidencia |
|--------------------------|---------------------|----------------------|-----------|
| **I. Flujo Unificado en `api-agent`, RAG Obligatorio y Fidelidad sin Invención** | PASS | PASS | La captura ocurre exclusivamente en `api-agent` (`/agent/query` y `/admin/sessions/{session_id}/chat`); no modifica el flujo RAG ni añade bypasses desde `discord-bot`. |
| **II. Rol Único de Jugador y Aislamiento de Accesos** | PASS | PASS | No añade privilegios de Máster ni comandos en Discord; además protege la identidad del jugador guardando solo `user_id_hash`. |
| **III. Backoffice Ligero y Autenticación Persistida en MongoDB** | PASS | PASS | Reutiliza React 18 + TS + Vite + Tailwind + Lucide + TanStack Query + `react-markdown`, y protege `/admin/telemetry/*` con `Depends(get_current_admin)` (`PyJWT` cookie `HttpOnly`). |
| **IV. Inferencia Local con Ollama (Cero Hardcoding) y Persistencia Unificada por URI** | PASS | PASS | No toca `OLLAMA_BASE_URL`/`OLLAMA_MODEL`. Persiste telemetría exclusivamente en MongoDB por `MONGO_URI` / `MONGODB_DB` vía `motor`; cero TinyDB/JSON locales. |
| **V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable** | PASS | PASS | Contratos Pydantic v2 + OpenAPI (`contracts/telemetry-api.yaml`), configuración en `pydantic-settings`, redacción de secretos, cero IDs reales en specs/logs, y pruebas automatizadas en `pytest` + `vitest`. |

## Project Structure

### Documentation (this feature)

```text
specs/011-telemetry-backoffice-reports/
├── plan.md                        # Este archivo (/speckit-plan)
├── spec.md                        # Especificación de requisitos (con clarificaciones)
├── research.md                    # Decisiones técnicas y alternativas (Phase 0)
├── data-model.md                  # Modelo de datos MongoDB, índices y config (Phase 1)
├── quickstart.md                  # Guía de validación ejecutable (Phase 1)
├── contracts/
│   └── telemetry-api.yaml         # Contrato OpenAPI 3.1 de /admin/telemetry/* (Phase 1)
└── checklists/                    # Checklists de calidad
```

### Source Code (repository root)

```text
agent/
├── src/dmai_agent/
│   ├── config.py                               # + variables TELEMETRY_* (pydantic-settings)
│   ├── observability/
│   │   ├── logging_setup.py                    # Reutilizar sanitize_log_text()
│   │   └── telemetry_pipeline.py               # [NEW] Sanitización, truncado, HMAC user_id_hash, cola async no bloqueante
│   ├── persistence/
│   │   ├── telemetry_store.py                  # [NEW] Colección interaction_telemetry, índices TTL, listado, detalle, agregación y export
│   │   └── schemas.py                          # Reutilizar convenciones existentes
│   └── api/
│       ├── schemas.py                          # + esquemas Pydantic v2 de telemetría
│       ├── admin_telemetry.py                  # [NEW] Router GET /admin/telemetry, /summary, /export, /{interaction_id}
│       ├── admin_chat.py                       # Enganchar telemetry_pipeline tras POST /admin/sessions/{session_id}/chat
│       └── app.py                              # Inicializar TelemetryStore/TelemetryPipeline en runtime/lifespan + enganchar POST /agent/query
└── tests/
    ├── unit/
    │   └── test_telemetry_pipeline.py          # [NEW] Pruebas unitarias de sanitización, hash, truncado, TTL y resiliencia
    └── integration/
        └── test_admin_telemetry_api.py         # [NEW] Pruebas de integración de /agent/query, /admin/sessions/*/chat y /admin/telemetry/*

backoffice/
└── src/
    ├── App.tsx                                 # + ruta protegida /telemetry
    ├── components/
    │   ├── Layout.tsx                          # + enlace de navegación "Telemetría"
    │   ├── TelemetrySummaryCards.tsx           # [NEW] KPIs agregados y distribuciones
    │   ├── TelemetryFiltersBar.tsx             # [NEW] Filtros combinables + validación de fechas + botones CSV/JSON
    │   └── TelemetryDetailDrawer.tsx           # [NEW] Detalle completo con copia rápida, fuentes/scores y guardrails
    ├── api/
    │   └── telemetry.ts                        # [NEW] Cliente tipado para /admin/telemetry/* y descarga CSV/JSON
    ├── pages/
    │   └── TelemetryPage.tsx                   # [NEW] Página principal de Telemetría
    └── __tests__/
        └── telemetry.test.tsx                  # [NEW] Pruebas vitest de la sección Telemetría
```

**Structure Decision**: Se mantiene la arquitectura existente de dos proyectos (`agent/` para FastAPI + LangGraph + MongoDB y `backoffice/` para React + TypeScript + Vite), añadiendo los nuevos módulos en los paquetes ya establecidos (`observability/`, `persistence/`, `api/` en backend; `api/`, `components/`, `pages/`, `__tests__/` en frontend).

## Complexity Tracking

No hay violaciones de los principios ni del stack de la Constitución que requieran justificación.
