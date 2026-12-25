# Implementation Plan: Sección de Telemetría en Backoffice y Pipeline de Registro de Interacciones LLM

**Branch**: `011-telemetry-backoffice-reports` | **Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/011-telemetry-backoffice-reports/spec.md` (incluyendo clarificaciones de la sesión 2026-12-25)

## Summary

Completar y evolucionar la sección **Telemetría** del Backoffice y la pipeline de telemetría centralizada en `api-agent` para cumplir la separación estricta de dominio, colecciones y origen acordada el 2026-12-25.

La infraestructura base de captura asíncrona, sanitización, seudonimización `HMAC-SHA256`, página única de detalle (`/telemetry/:interactionId`), selección persistente entre páginas, exportaciones `CSV`/`JSON` y reporte profesional `.md` **ya existe** en el repositorio. Este plan define el diseño completo y destaca el **delta pendiente** respecto a la implementación actual (que aún usa una sola colección `interaction_telemetry` dentro de `dmai_agent`):

1. **Base de datos lógica separada `dmai_telemetry`**: nueva variable `MONGODB_TELEMETRY_DB` (default `dmai_telemetry`) en `agent/src/dmai_agent/config.py`, con validación anti-colisión frente a `MONGODB_AGENT_DB` (`dmai_agent`) y `MONGODB_DISCORD_DB` (`dmai_discord`). `TelemetryStore` reutiliza el mismo `AsyncIOMotorClient` y `WriteSerializer`, apuntando exclusivamente a `dmai_telemetry`.
2. **Dos colecciones físicamente separadas sin duplicación ni mezcla**:
   - `telemetry_logs`: interacciones normales, controles (`fuera_de_dominio`, `no_encontrado`, guardrails) y logs operativos de `api-agent`.
   - `telemetry_errors`: únicamente fallos técnicos, excepciones y timeouts (`llm_timeout_fallback`, `system_busy`, `temporary_unavailable`, `cancelled`, `runtime_error` y errores reportados por `api-agent`, `discord-bot` o `backoffice`).
   - Índices TTL (`TELEMETRY_RETENTION_DAYS`, default `90`) e índices de consulta aplicados en **ambas** colecciones.
3. **Catálogo cerrado de `origin` y escritura centralizada en `api-agent`**:
   - Logs: `log_interaction`, `log_agent_api`.
   - Errores: `error_agent_api`, `error_discord_bot`, `error_backoffice`.
   - Validación estricta de coherencia `(record_type, origin)`; orígenes inválidos o incoherentes se rechazan (`422` en endpoints de ingesta o descarte con log operativo sanitizado en ruta interna).
   - Endpoints de ingesta centralizada en `api-agent`: `POST /telemetry/events` (protegido por `AGENT_SERVICE_TOKEN` para `discord-bot`) y `POST /admin/telemetry/events` (protegido por sesión admin JWT para `backoffice`).
4. **Lectura unificada y filtrable en Backoffice (`api-agent` + `backoffice/`)**:
   - Filtros nuevos por `record_type` (`all` / `log` / `error`) y `origin` (catálogo cerrado), además de `source` (canal: `discord` / `backoffice`), fechas, decisión, riesgo de timeout, guardrail y búsqueda de texto.
   - Resumen agregado ampliado con `log_count`, `error_count` y `origin_counts`.
   - Listado, página única de detalle (`/telemetry/:interactionId`), exportaciones `CSV`/`JSON` y reporte profesional `.md` actualizados para incluir `record_type` y `origin`, y tolerar registros de error de componente sin metadatos RAG/LLM.

## Technical Context

**Language/Version**: Python 3.11+ (`agent/`, `discord/`), TypeScript 5.6+ / React 18+ (`backoffice/`)

**Primary Dependencies**:
- Backend (`agent/`): FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, `motor` / `pymongo`, `loguru`, `PyJWT`, `pwdlib[bcrypt]`
- Discord Bot (`discord/`): `discord.py` v2.4+, `httpx` (`AsyncClient`) — cliente de ingesta de errores hacia `api-agent`
- Frontend (`backoffice/`): React 18, React Router v6, `@tanstack/react-query`, `lucide-react`, `react-markdown`, Tailwind CSS, Vite 5

**Storage**: MongoDB por URI (`MONGO_URI`, `MONGODB_TELEMETRY_DB=dmai_telemetry`) — colecciones separadas `telemetry_logs` y `telemetry_errors`, ambas con índice TTL sobre `created_at` (`TELEMETRY_RETENTION_DAYS`, default `90`) e índices compuestos para consulta eficiente. Sin TinyDB ni archivos locales.

**Testing**: `pytest` + `pytest-asyncio` (`agent/`, `discord/`), `vitest` + `@testing-library/react` (`backoffice/`)

**Target Platform**: Servicios Linux/Docker (`api-agent`, `discord-bot`, `backoffice-web`) y desarrollo local en Windows/Linux.

**Project Type**: Web application + bot client (backend FastAPI + cliente Discord + frontend React/Vite existentes)

**Performance Goals**:
- Impacto 0% en disponibilidad/entrega de respuesta al usuario si `dmai_telemetry` falla o se demora (escritura en tarea asíncrona con timeout de `3.0 s`).
- Consultas paginadas unificadas y resumen agregado `/admin/telemetry*` en `< 2 s` para hasta `10.000` registros combinados entre `telemetry_logs` y `telemetry_errors` (SC-004).
- Exportación filtrada/selección `CSV`/`JSON` acotada a `TELEMETRY_EXPORT_MAX_RECORDS` (default `5000`); reporte profesional `.md` acotado a `TELEMETRY_REPORT_MAX_RECORDS` (default `500`).

**Constraints**:
- Separación física estricta: nunca escribir logs en `telemetry_errors` ni errores técnicos en `telemetry_logs`, y nunca escribir telemetría en `dmai_agent` ni `dmai_discord` (FR-016, FR-017, SC-008).
- Escritura centralizada exclusivamente en `api-agent` (`discord-bot` y `backoffice` no escriben directo en MongoDB `dmai_telemetry`).
- Catálogo cerrado inicial de `origin` validado estrictamente en entrada y persistencia (FR-018).
- Sanitización obligatoria de secretos/URIs/tokens/hashes en `query`, `response`, `message`, `guardrail_reason`, `error_detail` y `session_key` antes de persistir (`sanitize_log_text`).
- Seudonimización estable de `user_id` mediante `HMAC-SHA256` (sin almacenar IDs reales de Discord).
- Logs operativos de consola (`loguru`) 100% libres de texto crudo de preguntas, respuestas o secretos.
- Autenticación reutilizada: administrador único (`dmai_admin_session` cookie `HttpOnly` JWT) con `401 Unauthorized` en `/admin/telemetry*`; `AGENT_SERVICE_TOKEN` en `POST /telemetry/events`.
- Página única de detalle (`/telemetry/:interactionId`) sin panel lateral superpuesto (`aside`/drawer con blur) (FR-009).
- Sin nuevas dependencias externas (ni npm ni PyPI) y sin nuevos servicios de infraestructura.

**Scale/Scope**:
- Backend delta (`agent/`):
  - `config.py` (+ `MONGODB_TELEMETRY_DB=dmai_telemetry`, anti-colisión con `MONGODB_AGENT_DB` y `MONGODB_DISCORD_DB`)
  - `api/schemas.py` (+ `TelemetryRecordType`, `TelemetryOrigin`, `TelemetryEventIngestRequest`, `TelemetryEventIngestResponse`, `record_type`/`origin` en `TelemetryRecord`/`TelemetryListItem`, `log_count`/`error_count`/`origin_counts` en `TelemetrySummary`, `source` opcional)
  - `persistence/telemetry_store.py` (refactor a colecciones `telemetry_logs` y `telemetry_errors` en `dmai_telemetry`, enrutamiento estricto por `record_type`, validación `(record_type, origin)`, lectura unificada y merge ordenado en `list_records`/`get_summary`/`get_by_id`/`get_records_by_ids`/`export`)
  - `observability/telemetry_pipeline.py` (clasificación automática `log` vs `error`, asignación de `origin`, validación de catálogo cerrado y método `enqueue_event(...)` para logs/errores de componente)
  - `observability/telemetry_report.py` (incluir `record_type`, `origin`, desglose logs vs errores y tolerancia a campos RAG/LLM nulos)
  - `api/admin_telemetry.py` (filtros `record_type` y `origin`, nuevas columnas CSV `record_type`/`origin`, endpoint `POST /admin/telemetry/events`)
  - `api/telemetry_ingest.py` ([NEW] router `POST /telemetry/events` protegido por `AGENT_SERVICE_TOKEN`)
  - `api/app.py` (conectar `TelemetryStore` a `settings.mongodb_telemetry_db` y registrar `telemetry_ingest_router`)
- Discord Bot delta (`discord/`):
  - `src/dmai_discord/agent_client.py` (+ helper fire-and-forget `report_error(...)` hacia `POST /telemetry/events`)
  - `src/dmai_discord/bot.py` (reportar errores técnicos/excepciones operativas con `origin="error_discord_bot"`)
- Backoffice delta (`backoffice/`):
  - `src/api/telemetry.ts` (+ tipos `TelemetryRecordType`, `TelemetryOrigin`, filtros `record_type`/`origin`, `reportBackofficeError(...)`)
  - `src/components/TelemetrySummaryCards.tsx` (+ desglose `Logs` vs `Errores` y distribución por `origin`)
  - `src/components/TelemetryFiltersBar.tsx` (+ selectores de **Tipo** y **Origen** coherentes con el catálogo cerrado)
  - `src/pages/TelemetryPage.tsx` (+ badges `record_type`/`origin`, sincronización en URL search params, selección persistente)
  - `src/pages/TelemetryDetailPage.tsx` (+ visualización de `record_type`/`origin`, campos `No aplica` para errores sin RAG/LLM)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio Constitucional | Estado (Pre-Diseño) | Estado (Post-Diseño) | Evidencia |
|--------------------------|---------------------|----------------------|-----------|
| **I. Flujo Unificado en `api-agent`, RAG Obligatorio y Fidelidad sin Invención** | PASS | PASS | Toda consulta y toda escritura de telemetría pasan exclusivamente por `api-agent`. No modifica el flujo RAG ni crea bypasses hacia Ollama/Qdrant. |
| **II. Rol Único de Jugador y Aislamiento de Accesos** | PASS | PASS | No añade roles ni comandos en Discord; solo reporta errores sanitizados de `discord-bot` a `api-agent` y almacena `user_id_hash`. |
| **III. Backoffice Ligero y Autenticación Persistida en MongoDB** | PASS | PASS | Reutiliza React 18 + TS + Vite + Tailwind + Lucide + TanStack Query + `react-markdown`, protege `/admin/telemetry/*` con `Depends(get_current_admin)` (`PyJWT` cookie `HttpOnly`) y `/telemetry/:interactionId` con `ProtectedRoute`. |
| **IV. Inferencia Local con Ollama (Cero Hardcoding) y Persistencia Unificada por URI** | PASS (con nota de alineación) | PASS (con nota de alineación) | No toca `OLLAMA_BASE_URL`/`OLLAMA_MODEL`. Persiste exclusivamente en MongoDB por `MONGO_URI` vía `motor`, cero TinyDB/JSON locales. **Nota de gobernanza**: `spec.md` (2026-12-25) introduce la base lógica separada `MONGODB_TELEMETRY_DB=dmai_telemetry` (con `telemetry_logs` y `telemetry_errors`) siguiendo la convención `dmai_xxxx`; se recomienda actualizar la enumeración del Principio IV en `.specify/memory/constitution.md` (que aún cita `interaction_telemetry` en `dmai_agent`). |
| **V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable** | PASS | PASS | Contratos Pydantic v2 + OpenAPI 3.1 (`contracts/telemetry-api.yaml`), validación estricta del catálogo cerrado de `origin`, sanitización de secretos, CSV/MD seguros y pruebas en `pytest` + `vitest`. |

## Project Structure

### Documentation (this feature)

```text
specs/011-telemetry-backoffice-reports/
├── plan.md                        # Este archivo (/speckit-plan)
├── spec.md                        # Especificación de requisitos (con clarificaciones 2026-12-24 y 2026-12-25)
├── research.md                    # Decisiones técnicas y alternativas (Phase 0)
├── data-model.md                  # Modelo de datos dmai_telemetry (telemetry_logs + telemetry_errors) (Phase 1)
├── quickstart.md                  # Guía de validación ejecutable (Phase 1)
├── contracts/
│   └── telemetry-api.yaml         # Contrato OpenAPI 3.1 v0.3.0 de /admin/telemetry/* y /telemetry/events (Phase 1)
└── checklists/                    # Checklists de calidad
```

### Source Code (repository root)

```text
agent/
├── src/dmai_agent/
│   ├── config.py                               # [UPDATE] + MONGODB_TELEMETRY_DB (default "dmai_telemetry") + anti-colisión
│   ├── observability/
│   │   ├── logging_setup.py                    # [EXISTE] sanitize_log_text()
│   │   ├── telemetry_pipeline.py               # [UPDATE] Clasificación log/error, catálogo origin, enqueue_event()
│   │   └── telemetry_report.py                 # [UPDATE] Sección/columnas record_type, origin y desglose logs vs errores
│   ├── persistence/
│   │   └── telemetry_store.py                  # [UPDATE] BD dmai_telemetry, colecciones telemetry_logs y telemetry_errors, merge en lectura
│   └── api/
│       ├── schemas.py                          # [UPDATE] TelemetryRecordType, TelemetryOrigin, TelemetryEventIngestRequest
│       ├── telemetry_ingest.py                 # [NEW] POST /telemetry/events (AGENT_SERVICE_TOKEN)
│       ├── admin_telemetry.py                  # [UPDATE] Filtros record_type/origin, POST /admin/telemetry/events, CSV con record_type/origin
│       ├── admin_chat.py                       # [EXISTE] Enganche de telemetry_pipeline
│       └── app.py                              # [UPDATE] Conectar TelemetryStore a mongodb_telemetry_db + registrar telemetry_ingest_router
└── tests/
    ├── unit/
    │   └── test_telemetry_pipeline.py          # [UPDATE] Validación catálogo origin, enrutamiento estricto log/error, anti-colisión DB
    └── integration/
        ├── test_admin_telemetry_api.py         # [UPDATE] Filtros record_type/origin, lectura unificada, asimetría, POST /admin/telemetry/events
        └── test_telemetry_ingest_api.py        # [NEW] Auth AGENT_SERVICE_TOKEN, catálogo cerrado, escritura en telemetry_errors

discord/
├── src/dmai_discord/
│   ├── agent_client.py                         # [UPDATE] + report_error() fire-and-forget hacia POST /telemetry/events
│   └── bot.py                                  # [UPDATE] Invocar report_error() con origin="error_discord_bot"
└── tests/
    └── unit/
        └── test_agent_client_telemetry.py      # [NEW] Envío no bloqueante y tolerancia a fallos de report_error()

backoffice/
└── src/
    ├── App.tsx                                 # [EXISTE] Ruta protegida /telemetry/:interactionId
    ├── api/
    │   └── telemetry.ts                        # [UPDATE] record_type, origin, reportBackofficeError()
    ├── components/
    │   ├── Layout.tsx                          # [EXISTE] Enlace "Telemetría"
    │   ├── TelemetrySummaryCards.tsx           # [UPDATE] KPIs logs vs errores y distribución por origin
    │   └── TelemetryFiltersBar.tsx             # [UPDATE] Filtros Tipo (Todos/Logs/Errores) y Origen (catálogo cerrado)
    ├── pages/
    │   ├── TelemetryPage.tsx                   # [UPDATE] Badges record_type/origin, selección persistente, filtros URL
    │   └── TelemetryDetailPage.tsx             # [UPDATE] Metadatos record_type/origin, "No aplica" para errores sin RAG/LLM
    └── __tests__/
        └── telemetry.test.tsx                  # [UPDATE] Pruebas filtros Tipo/Origen, asimetría y página detalle de errores
```

**Structure Decision**: Se mantiene la arquitectura existente de tres servicios (`agent/`, `discord/`, `backoffice/`), centralizando el acceso a MongoDB `dmai_telemetry` únicamente en `agent/`.

## Complexity Tracking

No hay violaciones no justificadas. La separación de base de datos `dmai_telemetry` y colecciones `telemetry_logs` / `telemetry_errors` responde directamente a requisitos explícitos de `spec.md` (FR-016, FR-017, FR-018) y solo requiere alinear el texto del Principio IV de `.specify/memory/constitution.md` en una enmienda posterior.
