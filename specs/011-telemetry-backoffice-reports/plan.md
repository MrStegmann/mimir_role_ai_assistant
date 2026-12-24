# Implementation Plan: Sección de Telemetría en Backoffice y Pipeline de Registro de Interacciones LLM

**Branch**: `011-telemetry-backoffice-reports` | **Date**: 2026-12-24 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/011-telemetry-backoffice-reports/spec.md`

## Summary

Implementar y completar la sección **Telemetría** del Backoffice y la pipeline de telemetría en `api-agent` sobre la colección MongoDB `interaction_telemetry` (TTL configurable de 90 días, sanitización de secretos y seudonimización `HMAC-SHA256`). La base de captura, almacenamiento, resumen y listado/exportación filtrada ya existe en el repositorio; este plan actualiza el diseño para reflejar los nuevos requisitos de `spec.md`:

1. **Página única y dedicada de detalle** (`/telemetry/:interactionId` vía `TelemetryDetailPage.tsx`) en reemplazo del panel lateral superpuesto (`TelemetryDetailDrawer.tsx`), con botón **Volver atrás** que conserva filtros, rango de fechas y página (sincronizados en URL search params), manejo de `404` / registro no encontrado y descargas directas de esa interacción (`JSON`, `CSV` y reporte `.md`).
2. **Selección persistente entre páginas** en `TelemetryPage.tsx` (casilla por fila + seleccionar/deseleccionar página actual + contador total + limpiar selección), que se mantiene al cambiar de página y se reinicia al cambiar filtros activos.
3. **Exportación en tres alcances (`CSV` y `JSON`)** — filtros activos, registro individual y grupo seleccionado — y **reporte profesional en Markdown (`.md`)** generado en backend para un registro individual o una selección manual (`GET /admin/telemetry/{interaction_id}/export` y `POST /admin/telemetry/export`), con métricas ejecutivas recalculadas exactamente sobre el subconjunto incluido y límite seguro (`TELEMETRY_REPORT_MAX_RECORDS`, default `500`).

## Technical Context

**Language/Version**: Python 3.11+ (`agent/`), TypeScript 5.6+ / React 18+ (`backoffice/`)

**Primary Dependencies**:
- Backend (`agent/`): FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, `motor` / `pymongo`, `loguru`, `PyJWT`, `pwdlib[bcrypt]`
- Frontend (`backoffice/`): React 18, React Router v6, `@tanstack/react-query`, `lucide-react`, `react-markdown`, Tailwind CSS, Vite 5

**Storage**: MongoDB por URI (`MONGO_URI`, `MONGODB_DB`) — colección `interaction_telemetry` con índice TTL sobre `created_at` (`TELEMETRY_RETENTION_DAYS`, default `90`) e índices compuestos para consulta eficiente. Sin TinyDB ni archivos locales.

**Testing**: `pytest` + `pytest-asyncio` (backend), `vitest` + `@testing-library/react` (frontend)

**Target Platform**: Servicios Linux/Docker (`api-agent`, `backoffice-web`) y desarrollo local en Windows/Linux.

**Project Type**: Web application (backend FastAPI existente + frontend React/Vite existente)

**Performance Goals**:
- Impacto 0% en disponibilidad/entrega de respuesta al usuario si MongoDB falla o se demora (escritura en tarea asíncrona con timeout de 3.0 s).
- Consultas paginadas y resumen agregado `/admin/telemetry*` en `< 2 s` para hasta `10.000` registros (SC-004).
- Exportación filtrada/selección `CSV`/`JSON` acotada a `TELEMETRY_EXPORT_MAX_RECORDS` (default `5000`); reporte profesional `.md` acotado a `TELEMETRY_REPORT_MAX_RECORDS` (default `500`).

**Constraints**:
- Sanitización obligatoria de secretos/URIs/tokens/hashes en `query`, `response`, `guardrail_reason` y `session_key` antes de persistir (`sanitize_log_text`).
- Seudonimización estable de `user_id` mediante `HMAC-SHA256` (sin almacenar IDs reales de Discord).
- Logs operativos de consola (`loguru`) 100% libres de texto crudo de preguntas, respuestas o secretos.
- Autenticación reutilizada de administrador único (`dmai_admin_session` cookie `HttpOnly` JWT) con `401 Unauthorized` en cualquier acceso no autenticado.
- Prohibido usar panel lateral superpuesto (`aside`/drawer con fondo difuminado) para el detalle de telemetría (FR-009).
- Sin nuevas dependencias externas (ni npm ni PyPI) y sin nuevos servicios de infraestructura.

**Scale/Scope**:
- Backend delta: `config.py` (+ `TELEMETRY_REPORT_MAX_RECORDS`), `api/schemas.py` (+ `TelemetrySelectionExportRequest`, `scope`), `persistence/telemetry_store.py` (+ `get_records_by_ids`, `compute_summary_from_records`), `observability/telemetry_report.py` ([NEW] renderizador Markdown `.md` seguro), `api/admin_telemetry.py` (+ `GET /{interaction_id}/export`, `POST /export`).
- Frontend delta: `api/telemetry.ts` (+ export individual y por selección + formato `md`), `pages/TelemetryDetailPage.tsx` ([NEW] página única con 404, copia, descargas JSON/CSV/MD y volver atrás), `pages/TelemetryPage.tsx` (URL search params, navegación a `/telemetry/:id`, selección persistente entre páginas, barra contextual de acciones y exportación individual desde fila), `App.tsx` (+ ruta `/telemetry/:interactionId`), retiro de `components/TelemetryDetailDrawer.tsx`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio Constitucional | Estado (Pre-Diseño) | Estado (Post-Diseño) | Evidencia |
|--------------------------|---------------------|----------------------|-----------|
| **I. Flujo Unificado en `api-agent`, RAG Obligatorio y Fidelidad sin Invención** | PASS | PASS | La captura ocurre exclusivamente en `api-agent` (`/agent/query` y `/admin/sessions/{session_id}/chat`); no modifica el flujo RAG ni añade bypasses desde `discord-bot`. |
| **II. Rol Único de Jugador y Aislamiento de Accesos** | PASS | PASS | No añade privilegios de Máster ni comandos en Discord; almacena únicamente `user_id_hash`. |
| **III. Backoffice Ligero y Autenticación Persistida en MongoDB** | PASS | PASS | Reutiliza React 18 + TS + Vite + Tailwind + Lucide + TanStack Query + `react-markdown`, protege `/admin/telemetry/*` con `Depends(get_current_admin)` (`PyJWT` cookie `HttpOnly`) y `/telemetry/:interactionId` con `ProtectedRoute`. |
| **IV. Inferencia Local con Ollama (Cero Hardcoding) y Persistencia Unificada por URI** | PASS | PASS | No toca `OLLAMA_BASE_URL`/`OLLAMA_MODEL`. Persiste telemetría exclusivamente en MongoDB por `MONGO_URI` / `MONGODB_DB` vía `motor`; cero TinyDB/JSON locales. |
| **V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable** | PASS | PASS | Contratos Pydantic v2 + OpenAPI 3.1 (`contracts/telemetry-api.yaml`), configuración en `pydantic-settings`, redacción de secretos, sanitización CSV/Markdown, y pruebas automatizadas en `pytest` + `vitest`. |

## Project Structure

### Documentation (this feature)

```text
specs/011-telemetry-backoffice-reports/
├── plan.md                        # Este archivo (/speckit-plan)
├── spec.md                        # Especificación de requisitos (con clarificaciones 2026-12-24)
├── research.md                    # Decisiones técnicas y alternativas (Phase 0)
├── data-model.md                  # Modelo de datos MongoDB, índices, reporte MD y config (Phase 1)
├── quickstart.md                  # Guía de validación ejecutable (Phase 1)
├── contracts/
│   └── telemetry-api.yaml         # Contrato OpenAPI 3.1 v0.2.0 de /admin/telemetry/* (Phase 1)
└── checklists/                    # Checklists de calidad
```

### Source Code (repository root)

```text
agent/
├── src/dmai_agent/
│   ├── config.py                               # [EXISTE] + TELEMETRY_REPORT_MAX_RECORDS (default 500)
│   ├── observability/
│   │   ├── logging_setup.py                    # [EXISTE] sanitize_log_text()
│   │   ├── telemetry_pipeline.py               # [EXISTE] Sanitización, truncado, HMAC user_id_hash, cola async
│   │   └── telemetry_report.py                 # [NEW] Renderizador profesional Markdown (.md) con escape seguro
│   ├── persistence/
│   │   └── telemetry_store.py                  # [EXISTE] + get_records_by_ids() y compute_summary_from_records()
│   └── api/
│       ├── schemas.py                          # [EXISTE] + TelemetrySelectionExportRequest, scope en TelemetryExportReport
│       ├── admin_telemetry.py                  # [EXISTE] + GET /{id}/export y POST /export (csv, json, md)
│       ├── admin_chat.py                       # [EXISTE] Enganche de telemetry_pipeline
│       └── app.py                              # [EXISTE] Enganche de telemetry_pipeline en POST /agent/query
└── tests/
    ├── unit/
    │   └── test_telemetry_pipeline.py          # [EXISTE] + pruebas de compute_summary_from_records y renderizado MD
    └── integration/
        └── test_admin_telemetry_api.py         # [EXISTE] + pruebas de export individual, por selección y reporte .md

backoffice/
└── src/
    ├── App.tsx                                 # [EXISTE] + ruta protegida /telemetry/:interactionId
    ├── components/
    │   ├── Layout.tsx                          # [EXISTE] Enlace "Telemetría"
    │   ├── TelemetrySummaryCards.tsx           # [EXISTE] KPIs agregados y distribuciones
    │   ├── TelemetryFiltersBar.tsx             # [EXISTE] Filtros combinables + validación de fechas + CSV/JSON por filtros
    │   └── TelemetryDetailDrawer.tsx           # [REMOVE] Reemplazado por TelemetryDetailPage.tsx
    ├── api/
    │   └── telemetry.ts                        # [EXISTE] + exportTelemetrySingle(), exportTelemetrySelection(), formato "md"
    ├── pages/
    │   ├── TelemetryPage.tsx                   # [EXISTE] URL search params, selección entre páginas, barra contextual, export fila
    │   └── TelemetryDetailPage.tsx             # [NEW] Página única de detalle, 404, copia, descargas JSON/CSV/MD, volver atrás
    └── __tests__/
        └── telemetry.test.tsx                  # [EXISTE] + pruebas de página única, 404, selección persistente y descargas
```

**Structure Decision**: Se mantiene la arquitectura existente de dos proyectos (`agent/` para FastAPI + LangGraph + MongoDB y `backoffice/` para React + TypeScript + Vite), minimizando cambios y reutilizando los módulos ya implementados.

## Complexity Tracking

No hay violaciones de los principios ni del stack de la Constitución que requieran justificación.
