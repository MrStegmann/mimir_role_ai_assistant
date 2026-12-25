---

description: "Task list for feature 011-telemetry-backoffice-reports"
---

# Tasks: Sección de Telemetría en Backoffice y Pipeline de Registro de Interacciones LLM

**Input**: Design documents from `/specs/011-telemetry-backoffice-reports/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [data-model.md](data-model.md), [contracts/telemetry-api.yaml](contracts/telemetry-api.yaml), [research.md](research.md), [quickstart.md](quickstart.md)

**Tests**: Se incluyen tareas de pruebas unitarias e integración porque la Constitución (Principio V), `plan.md` y `quickstart.md` exigen verificación automatizada con `pytest` y `vitest`.

**Organization**: Las tareas están agrupadas por historia de usuario (US1–US5) para reflejar el delta acordado en las clarificaciones de la sesión **2026-12-25**: base de datos lógica separada `dmai_telemetry`, colecciones físicamente separadas `telemetry_logs` y `telemetry_errors`, catálogo cerrado de `origin`, ingesta centralizada en `api-agent`, reporte de errores desde `discord-bot` y filtros/KPIs/detalle actualizados en el Backoffice.

> **Base ya implementada**: La captura asíncrona, sanitización, seudonimización `HMAC-SHA256`, página única `/telemetry/:interactionId`, selección persistente entre páginas, exportaciones `CSV`/`JSON` en tres alcances, reporte profesional `.md` y corrección de formato UTC (`timeZone: "UTC"`) ya existen en el repositorio. Estas tareas cubren la evolución hacia la arquitectura `dmai_telemetry` y la verificación completa.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede ejecutarse en paralelo (archivos distintos, sin dependencias sobre tareas incompletas)
- **[Story]**: Historia de usuario a la que pertenece la tarea (`[US1]`–`[US5]`)
- Cada tarea incluye rutas exactas de archivo

## Path Conventions

- **Backend Agent (`api-agent`)**: `agent/src/dmai_agent/`, `agent/tests/`
- **Discord Bot (`discord-bot`)**: `discord/src/dmai_discord/`, `discord/tests/`
- **Frontend Backoffice (`backoffice-web`)**: `backoffice/src/`, `backoffice/src/__tests__/`

---

## Phase 1: Setup (Shared Configuration & Contracts)

**Purpose**: Configuración de la base de datos lógica separada `dmai_telemetry` y actualización de esquemas Pydantic v2 con el catálogo cerrado de `record_type` y `origin`.

- [X] T001 Añadir `mongodb_telemetry_db` (`MONGODB_TELEMETRY_DB`, default `dmai_telemetry`) y extender `_validate_mongodb_domain_separation` en `agent/src/dmai_agent/config.py` para validar que sea no vacía y distinta de `MONGODB_AGENT_DB` y `MONGODB_DISCORD_DB` conforme a `data-model.md` (`MONGODB_TELEMETRY_DB`)
- [X] T002 [P] Añadir `MONGODB_TELEMETRY_DB=dmai_telemetry` en `.env.example` (sin credenciales reales) y verificar documentación de variables opcionales de telemetría (`TELEMETRY_ENABLED`, `TELEMETRY_RETENTION_DAYS`, `TELEMETRY_MAX_QUERY_CHARS`, `TELEMETRY_MAX_RESPONSE_CHARS`, `TELEMETRY_WRITE_TIMEOUT_SECONDS`, `TELEMETRY_EXPORT_MAX_RECORDS`, `TELEMETRY_REPORT_MAX_RECORDS`, `TELEMETRY_HASH_SALT`) conforme a `data-model.md`
- [X] T003 [P] Actualizar `agent/src/dmai_agent/api/schemas.py` añadiendo `TelemetryRecordType`, `TelemetryOrigin`, `ORIGIN_TO_RECORD_TYPE`, `TelemetryEventIngestRequest` (citando `data-model.md`: `TelemetryEventIngestRequest.origin`, `TelemetryEventIngestRequest.source`, `TelemetryEventIngestRequest.session_key`, `TelemetryEventIngestRequest.user_id`, `TelemetryEventIngestRequest.message`, `TelemetryEventIngestRequest.detail`, `TelemetryEventIngestRequest.error_code`, `TelemetryEventIngestRequest.guardrail_layer`, `TelemetryEventIngestRequest.failure_type`, `TelemetryEventIngestRequest.latency_ms`) y `TelemetryEventIngestResponse` conforme a `contracts/telemetry-api.yaml`
- [X] T004 Actualizar `TelemetryRecord`, `TelemetryListItem` y `TelemetrySummary` en `agent/src/dmai_agent/api/schemas.py` añadiendo los campos `record_type` y `origin`, haciendo opcional `source`, e incorporando `log_count`, `error_count` y `origin_counts` (citando `data-model.md`: `TelemetryRecord.record_type`, `TelemetryRecord.origin`, `TelemetryRecord.source`, `TelemetryRecord.intent`, `TelemetryRecord.decision`, `TelemetryRecord.llm_invoked`, `TelemetryRecord.persistence_available`, `TelemetryRecord.latency_ms`, `TelemetryRecord.queue_wait_ms`, `TelemetryRecord.generation_ms`, `TelemetryRecord.timeout_risk`, `TelemetryRecord.generation_timeout_budget_ms`, `TelemetryRecord.queue_timeout_budget_ms`, `TelemetryRecord.generation_timeout_ratio`, `TelemetryRecord.queue_timeout_ratio`, `TelemetryRecord.retrieved_count`, `TelemetryRecord.max_score`, `TelemetryRecord.sources`, `TelemetryRecord.executed_tools`, `TelemetryRecord.guardrail_triggered`, `TelemetryRecord.failure_type`, `TelemetryRecord.guardrail_layer`, `TelemetryRecord.guardrail_reason`, `TelemetryRecord.error_code`, `TelemetryListItem.record_type`, `TelemetryListItem.origin`, `TelemetryListItem.source`, `TelemetrySummary.total_interactions`, `TelemetrySummary.log_count`, `TelemetrySummary.error_count`, `TelemetrySummary.avg_latency_ms`, `TelemetrySummary.p95_latency_ms`, `TelemetrySummary.error_fallback_count`, `TelemetrySummary.error_fallback_rate`, `TelemetrySummary.guardrail_triggered_count`, `TelemetrySummary.timeout_risk_counts`, `TelemetrySummary.decision_counts`, `TelemetrySummary.origin_counts`, `TelemetrySummary.source_counts`, `TelemetrySourceRef.doc_id`, `TelemetrySourceRef.fuente`, `TelemetrySourceRef.score`, `TelemetryExportReport.scope`, `TelemetrySelectionExportRequest.format`, `TelemetrySelectionExportRequest.interaction_ids`)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Refactorizar `TelemetryStore` a `dmai_telemetry` con dos colecciones físicamente separadas (`telemetry_logs` y `telemetry_errors`), actualizar `TelemetryPipeline` con clasificación y `enqueue_event(...)`, y enriquecer `telemetry_report.py`.

**⚠️ CRITICAL**: Ninguna historia de usuario con cambios de backend puede completarse hasta finalizar esta fase.

- [X] T005 Refactorizar `agent/src/dmai_agent/persistence/telemetry_store.py` para operar exclusivamente sobre `client[settings.mongodb_telemetry_db]` (`dmai_telemetry`) con dos colecciones separadas (`telemetry_logs` y `telemetry_errors`), enrutando escrituras estrictamente según `TelemetryRecord.record_type` y validando coherencia con `ORIGIN_TO_RECORD_TYPE[record.origin]` (citando `data-model.md`: `TelemetryRecord.interaction_id`, `TelemetryRecord.created_at`, `TelemetryRecord.record_type`, `TelemetryRecord.origin`)
- [X] T006 Aplicar todos los índices de `data-model.md` (`uq_interaction_id`, `ttl_created_at` con `TELEMETRY_RETENTION_DAYS * 86400`, `idx_created_at_desc`, `idx_origin_created_at`, `idx_source_created_at`, `idx_decision_created_at`, `idx_timeout_risk_created_at`, `idx_guardrail_created_at`) sobre **ambas** colecciones (`telemetry_logs` y `telemetry_errors`) en `ensure_indexes()` dentro de `agent/src/dmai_agent/persistence/telemetry_store.py` (depende de T005)
- [X] T007 Actualizar los métodos de lectura de `agent/src/dmai_agent/persistence/telemetry_store.py` (`list_records`, `get_summary`, `compute_summary_from_records`, `get_by_id`, `get_records_by_ids`) para soportar filtros `record_type` (`all`/`log`/`error`) y `origin`, consulta paralela con `asyncio.gather` cuando `record_type="all"` y `origin` es `None`, merge ordenado por `(created_at DESC, interaction_id ASC)`, búsqueda deduplicada en ambas colecciones, cálculo de `TelemetrySummary.log_count`, `TelemetrySummary.error_count` y `TelemetrySummary.origin_counts` (citando `data-model.md`), y tolerancia a colecciones asimétricas (depende de T005)
- [X] T008 Actualizar `agent/src/dmai_agent/observability/telemetry_pipeline.py` para clasificar automáticamente cada turno de interacción (`decision in ERROR_FALLBACK_DECISIONS` → `record_type="error"`, `origin="error_agent_api"`; en caso contrario, incluyendo `no_data_cutoff`, `out_of_domain_cutoff` y guardrails → `record_type="log"`, `origin="log_interaction"`), validar catálogo cerrado `ORIGIN_TO_RECORD_TYPE` y añadir `enqueue_event(event: TelemetryEventIngestRequest)` con sanitización, truncado y seudonimización `HMAC-SHA256` (citando `data-model.md`: `TelemetryRecord.user_id_hash`, `TelemetryRecord.query`, `TelemetryRecord.query_truncated`, `TelemetryRecord.response`, `TelemetryRecord.response_truncated`, `TelemetryRecord.session_key`, `TelemetryRecord.guardrail_reason`, `TelemetryRecord.error_code`) (depende de T003, T004, T005)
- [X] T009 [P] Actualizar `agent/src/dmai_agent/observability/telemetry_report.py` (`render_telemetry_markdown_report`) para incluir `record_type`, `origin`, desglose `Logs` vs `Errores`, distribución por `origin` y representación segura (`No aplica`) cuando un registro de error de componente carece de metadatos RAG/LLM (depende de T004)

**Checkpoint**: Fundamentos de almacenamiento `dmai_telemetry`, enrutamiento estricto, pipeline de clasificación y renderizador `.md` listos.

---

## Phase 3: User Story 1 - Registro Automático de Logs, Errores y Telemetría en `dmai_telemetry` (Priority: P1) 🎯 MVP

**Goal**: Garantizar que `api-agent` actúa como único escritor en `dmai_telemetry`, clasificando turnos e incidentes en `telemetry_logs` o `telemetry_errors` sin duplicación, exponiendo endpoints de ingesta centralizada para `discord-bot` y `backoffice`, y enviando errores desde `discord-bot`.

**Independent Test**: Enviar consultas desde `POST /agent/query` y `POST /admin/sessions/{session_id}/chat`, reportar un evento válido a `POST /telemetry/events` (`origin="error_discord_bot"`) y a `POST /admin/telemetry/events` (`origin="error_backoffice"`), intentar un `origin` inválido (`422`), y confirmar en almacenamiento que los logs van solo a `telemetry_logs` y los errores solo a `telemetry_errors` sin afectar la entrega de respuestas al usuario.

### Backend Central Ingestion (`api-agent`)

- [X] T010 [US1] Crear el router `agent/src/dmai_agent/api/telemetry_ingest.py` con `POST /telemetry/events` protegido por `AGENT_SERVICE_TOKEN` conforme a `contracts/telemetry-api.yaml` (`ingestTelemetryEvent`), validando `TelemetryEventIngestRequest` contra catálogo cerrado (`422` ante origen inválido), respondiendo `202 Accepted` con `TelemetryEventIngestResponse` y encolando de forma no bloqueante vía `telemetry_pipeline.enqueue_event(...)` (depende de T003, T008)
- [X] T011 [US1] Añadir `POST /admin/telemetry/events` protegido por `Depends(get_current_admin)` en `agent/src/dmai_agent/api/admin_telemetry.py` conforme a `contracts/telemetry-api.yaml` (`ingestBackofficeTelemetryEvent`), validando `TelemetryEventIngestRequest` contra catálogo cerrado (permitiendo `error_backoffice` por defecto si se solicita), respondiendo `202 Accepted` con `TelemetryEventIngestResponse` y encolando vía `telemetry_pipeline.enqueue_event(...)` (depende de T003, T008)
- [X] T012 [US1] Actualizar `agent/src/dmai_agent/api/app.py` para inicializar `TelemetryStore` conectado a `settings.mongodb_telemetry_db` (`dmai_telemetry`) reutilizando el `AsyncIOMotorClient` y `WriteSerializer` existentes, y registrar `telemetry_ingest_router` (depende de T001, T005, T010)

### Discord Bot Error Reporting (`discord-bot`)

- [X] T013 [P] [US1] Añadir el helper fire-and-forget `report_error(...)` en `discord/src/dmai_discord/agent_client.py` que envíe eventos con `origin="error_discord_bot"` a `POST /telemetry/events` usando `AGENT_SERVICE_TOKEN`, timeout corto y tolerancia total a fallos sin propagar excepciones (depende de T010)
- [X] T014 [US1] Actualizar `discord/src/dmai_discord/bot.py` para invocar `agent_client.report_error(...)` con `origin="error_discord_bot"` en fallos técnicos y excepciones operativas sanitizadas (depende de T013)

### Unit & Integration Tests for User Story 1

- [X] T015 [P] [US1] Actualizar `agent/tests/unit/test_telemetry_pipeline.py` cubriendo: anti-colisión de `MONGODB_TELEMETRY_DB`, enrutamiento estricto `telemetry_logs` vs `telemetry_errors` sin duplicación (`no_data_cutoff`/`out_of_domain_cutoff`/guardrail → `telemetry_logs`; `llm_timeout_fallback`/`system_busy`/`temporary_unavailable`/`cancelled`/`runtime_error` → `telemetry_errors`), validación del catálogo cerrado `ORIGIN_TO_RECORD_TYPE`, `enqueue_event(...)`, `compute_summary_from_records` con `log_count`/`error_count`/`origin_counts` y `render_telemetry_markdown_report` con errores sin campos RAG/LLM (depende de T001, T006, T007, T008, T009)
- [X] T016 [P] [US1] Crear `agent/tests/integration/test_telemetry_ingest_api.py` cubriendo `POST /telemetry/events` (auth `AGENT_SERVICE_TOKEN`, `401` sin/con token inválido, `202` para `error_discord_bot` persistido en `telemetry_errors`, `422` ante `origin` fuera de catálogo) (depende de T010, T012)
- [X] T017 [P] [US1] Crear `discord/tests/unit/test_agent_client_telemetry.py` verificando el envío no bloqueante de `report_error(...)` con `origin="error_discord_bot"` y el descarte silencioso ante errores de red o timeouts (depende de T013)

**Checkpoint**: User Story 1 completa — `dmai_telemetry` recibe logs y errores separados exclusivamente a través de `api-agent`.

---

## Phase 4: User Story 2 - Consulta y Filtrado de Telemetría en el Backoffice (Priority: P1)

**Goal**: Permitir al administrador autenticado consultar de forma unificada o separada `telemetry_logs` y `telemetry_errors`, visualizando KPIs `Logs` vs `Errores`, distribución por `origin` y filtros combinables por **Tipo** (`all`/`log`/`error`) y **Origen** (catálogo cerrado) sincronizados en URL.

**Independent Test**: Cargar datos en `telemetry_logs` y `telemetry_errors` (incluyendo escenario asimétrico con una colección vacía), acceder a `/telemetry` y comprobar KPIs, tabla unificada y filtros combinados `Tipo = Errores` + `Origen = error_discord_bot` y `Tipo = Logs` + `Origen = log_interaction`.

### Backend Query Updates

- [X] T018 [US2] Actualizar `GET /admin/telemetry/summary` y `GET /admin/telemetry` en `agent/src/dmai_agent/api/admin_telemetry.py` para aceptar los query params `record_type` (`all`/`log`/`error`, default `all`) y `origin` (catálogo cerrado), validando coherencia `(record_type, origin)` con respuesta `422` cuando sean incompatibles conforme a `contracts/telemetry-api.yaml` (depende de T004, T007)

### Frontend API & UI Updates

- [X] T019 [P] [US2] Actualizar `backoffice/src/api/telemetry.ts` añadiendo los tipos `TelemetryRecordType`, `TelemetryOrigin`, los campos `record_type`/`origin` en `TelemetryRecord`/`TelemetryListItem` (`source` opcional), `log_count`/`error_count`/`origin_counts` en `TelemetrySummary`, filtros `record_type`/`origin` en llamadas de listado/resumen/exportación y el helper fire-and-forget `reportBackofficeError(...)` hacia `POST /admin/telemetry/events` (depende de T011, T018)
- [X] T020 [P] [US2] Actualizar `backoffice/src/components/TelemetrySummaryCards.tsx` para mostrar el desglose de **Logs** vs **Errores** y la distribución por etiqueta `origin` (catálogo cerrado) junto a los KPIs existentes (depende de T019)
- [X] T021 [P] [US2] Actualizar `backoffice/src/components/TelemetryFiltersBar.tsx` añadiendo selectores de **Tipo** (`Todos`, `Logs`, `Errores`) y **Origen** (`log_interaction`, `log_agent_api`, `error_agent_api`, `error_discord_bot`, `error_backoffice`) filtrados coherentemente según el tipo activo (depende de T019)
- [X] T022 [US2] Actualizar `backoffice/src/pages/TelemetryPage.tsx` para sincronizar `record_type` y `origin` en URL search params (`useSearchParams`), mostrar badges diferenciados de `record_type` y `origin` en cada fila, reiniciar `selectedIds` al cambiar `record_type`/`origin` o cualquier filtro, y manejar `source` nulo como `No aplica` (depende de T019, T020, T021)

**Checkpoint**: User Stories 1 y 2 operativas de extremo a extremo con lectura unificada y filtros coherentes por tipo y origen.

---

## Phase 5: User Story 3 - Inspección Detallada en Página Única de una Interacción del LLM (Priority: P2)

**Goal**: Mostrar en la página única `/telemetry/:interactionId` (sin panel lateral ni blur) la categoría (`log`/`error`), el origen exacto y valores `No aplica` claros para errores de componente sin metadatos RAG/LLM, conservando descargas individuales (`JSON`, `CSV`, `.md`) y **Volver atrás** con filtros `record_type`/`origin`.

**Independent Test**: Abrir un registro de `telemetry_logs` y un registro `error_discord_bot` de `telemetry_errors` en `/telemetry/:interactionId`, confirmar que ambos renderizan sin errores ni drawer lateral, verificando `No aplica` en campos RAG/LLM ausentes, descargas individuales y retorno al listado conservando los filtros `record_type` y `origin`.

### Implementation for User Story 3

- [X] T023 [US3] Actualizar `backoffice/src/pages/TelemetryDetailPage.tsx` para mostrar badges de `record_type` (`log`/`error`) y `origin`, renderizar `No aplica` cuando `source`, tiempos RAG/LLM o fuentes estén vacíos/nulos en errores de componente, y mantener la copia rápida, descargas individuales (`JSON`, `CSV`, `.md`), estado `404` y botón **Volver atrás** con URL previa (depende de T019)

**Checkpoint**: Página única de detalle compatible con logs de interacción y errores de cualquier componente del ecosistema.

---

## Phase 6: User Story 4 - Exportación Individual, Selección de Registros y Reportes Profesionales de Telemetría (Priority: P2)

**Goal**: Incorporar `record_type` y `origin` en las exportaciones `CSV`/`JSON` y en los reportes profesionales `.md` en sus tres alcances (`filtered`, `individual`, `selection`), soportando selección mixta de logs y errores entre páginas.

**Independent Test**: Seleccionar al menos un log y un error de páginas distintas, exportar `CSV`/`JSON` y generar reporte profesional `.md`, comprobando columnas `record_type`/`origin`, cálculo exacto de `log_count`/`error_count`/`origin_counts` sobre el subconjunto y validación `422` ante filtros incoherentes.

### Backend Export Updates

- [X] T024 [US4] Actualizar `GET /admin/telemetry/export` (añadiendo filtros `record_type` y `origin` con validación de coherencia) y las columnas `CSV` de `filtered`, `individual` y `selection` en `agent/src/dmai_agent/api/admin_telemetry.py` para incluir `record_type` y `origin` y tolerar `source=None` conforme a `contracts/telemetry-api.yaml` (depende de T004, T007, T009, T018)

### Integration & Frontend Tests for User Stories 2, 3 & 4

- [X] T025 [P] [US4] Ampliar `agent/tests/integration/test_admin_telemetry_api.py` cubriendo: filtros `record_type` y `origin` (y `422` por incoherencia), lectura unificada y asimetría (una colección vacía y la otra con datos), `POST /admin/telemetry/events` (`401` sin sesión admin, `202` para `error_backoffice`, `422` para origen inválido), columnas `record_type`/`origin` en CSV (`filtered`, `individual`, `selection`), selección mixta log+error con `log_count`/`error_count`/`origin_counts` exactos y detalle de error sin campos RAG/LLM (depende de T011, T018, T024)
- [X] T026 [P] [US3] Ampliar `backoffice/src/__tests__/telemetry.test.tsx` cubriendo: KPIs `Logs` vs `Errores`, filtros **Tipo** y **Origen** (y sincronización en URL), badges en tabla, asimetría (solo logs o solo errores), página única `/telemetry/:interactionId` para registro `error_discord_bot` con campos `No aplica`, y selección persistente mixta entre páginas (depende de T020, T021, T022, T023)

**Checkpoint**: User Stories 1–4 implementadas y cubiertas por pruebas automatizadas.

---

## Phase 7: User Story 5 - Privacidad, Retención y Sanitización de Secretos (Priority: P3)

**Goal**: Verificar que los secretos se redactan también en la nueva ingesta centralizada (`POST /telemetry/events` y `POST /admin/telemetry/events`), que el TTL de 90 días (configurable) se crea en ambas colecciones (`telemetry_logs` y `telemetry_errors`) y que CSV/Markdown escapan correctamente contenido peligroso de errores de componente.

**Independent Test**: Comprobar mediante `pytest` que los índices `ttl_created_at` existen en ambas colecciones con `TELEMETRY_RETENTION_DAYS * 86400`, que secretos ficticios en `message`/`detail` se redactan antes de persistir, que los logs de consola no exponen texto crudo y que CSV/MD neutralizan fórmulas y backticks/pipes.

### Verification Tasks for User Story 5

- [X] T027 [US5] Verificar en `agent/tests/unit/test_telemetry_pipeline.py` que `ensure_indexes()` crea `ttl_created_at` (`TELEMETRY_RETENTION_DAYS * 86400`) en **ambas** colecciones (`telemetry_logs` y `telemetry_errors`), que `enqueue_event(...)` redacta secretos en `message`/`detail`/`session_key` y seudonimiza `user_id` con `HMAC-SHA256`, y que los logs operativos de consola no filtran contenido crudo (depende de T006, T008)
- [X] T028 [P] [US5] Verificar en `agent/tests/integration/test_admin_telemetry_api.py` y `agent/tests/integration/test_telemetry_ingest_api.py` que la protección contra inyección de fórmulas (`=`, `+`, `-`, `@`) en CSV y el escape Markdown en `.md` aplican también a registros de error ingeridos por `POST /telemetry/events` y `POST /admin/telemetry/events` (depende de T016, T025)

**Checkpoint**: Todos los controles de privacidad, retención y sanitización verificados en ambas colecciones.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Verificación integral de pruebas en los tres servicios, compilación TypeScript/Vite y validación contra `quickstart.md`.

- [X] T029 Ejecutar `uv run pytest tests/unit/test_telemetry_pipeline.py tests/integration/test_admin_telemetry_api.py tests/integration/test_telemetry_ingest_api.py -v` desde `agent/` y corregir cualquier fallo detectado
- [X] T030 [P] Ejecutar `uv run pytest tests/unit/test_agent_client_telemetry.py -v` desde `discord/` y confirmar que pasa sin errores
- [X] T031 [P] Ejecutar `npm test` y `npm run build` desde `backoffice/` verificando que `vitest`, `tsc -b` y `vite build` finalizan sin errores
- [X] T032 Validar los pasos de `specs/011-telemetry-backoffice-reports/quickstart.md` (separación física `dmai_telemetry`/`telemetry_logs`/`telemetry_errors`, ausencia de escrituras en `dmai_agent`/`dmai_discord`, filtros combinados y reportes `.md`)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Sin dependencias — iniciar de inmediato (T001, T002 y T003 en paralelo; luego T004).
- **Phase 2 (Foundational)**: Depende de Phase 1 (T001, T003, T004) — bloquea la implementación del backend en US1–US4.
- **Phase 3 (US1 - P1)**: Depende de Phase 2 (T005–T008). `discord-bot` (T013–T014) y sus tests (T017) dependen del contrato de T010.
- **Phase 4 (US2 - P1)**: Backend (T018) depende de T004 y T007. Frontend (T019–T022) depende de T011 y T018.
- **Phase 5 (US3 - P2)**: Depende de T019 (tipos actualizados en `backoffice/src/api/telemetry.ts`).
- **Phase 6 (US4 - P2)**: Backend (T024) depende de T004, T007, T009 y T018. Tests (T025, T026) dependen de sus respectivas implementaciones.
- **Phase 7 (US5 - P3)**: Depende de T006, T008, T016 y T025.
- **Phase 8 (Polish)**: Depende de todas las fases anteriores.

### Parallel Opportunities

- **Phase 1**: T001, T002 y T003 en paralelo.
- **Phase 2**: T009 (`telemetry_report.py`) en paralelo con T005→T006→T007 (`telemetry_store.py`).
- **Phase 3**: T015, T016 y T017 en paralelo tras implementar los endpoints y `agent_client.py`.
- **Phase 4**: T020 (`TelemetrySummaryCards.tsx`) y T021 (`TelemetryFiltersBar.tsx`) en paralelo tras T019.
- **Phase 6**: T025 (`pytest`) y T026 (`vitest`) en paralelo.
- **Phase 8**: T029 (`agent/`), T030 (`discord/`) y T031 (`backoffice/`) en paralelo.

---

## Parallel Example: Foundational & Multi-Service Verification

```bash
# Phase 1 en paralelo:
Task: "T001 - MONGODB_TELEMETRY_DB + anti-colisión en agent/src/dmai_agent/config.py"
Task: "T002 - Documentar MONGODB_TELEMETRY_DB en .env.example"
Task: "T003 - TelemetryRecordType, TelemetryOrigin, TelemetryEventIngestRequest en agent/src/dmai_agent/api/schemas.py"

# Phase 8 verificación en los 3 servicios en paralelo:
Task: "T029 - pytest en agent/"
Task: "T030 - pytest en discord/"
Task: "T031 - vitest + build en backoffice/"
```

---

## Implementation Strategy

### MVP First (Phase 1 + Phase 2 + User Story 1)

1. Completar **Phase 1** (`config.py`, `.env.example`, `schemas.py`).
2. Completar **Phase 2** (`telemetry_store.py` con `dmai_telemetry` + `telemetry_logs`/`telemetry_errors`, `telemetry_pipeline.py`, `telemetry_report.py`).
3. Completar **Phase 3 (US1)** (`POST /telemetry/events`, `POST /admin/telemetry/events`, `app.py`, `discord-bot` `report_error`, pruebas).
4. **STOP and VALIDATE**: Confirmar separación física estricta en `dmai_telemetry`, catálogo cerrado `origin` e ingesta centralizada.

### Incremental Delivery

1. Phase 1 + Phase 2 + US1 → Escritura centralizada en `dmai_telemetry` (`telemetry_logs` y `telemetry_errors`) operativa.
2. US2 (Phase 4) → Consulta unificada, KPIs `Logs` vs `Errores` y filtros `Tipo`/`Origen` en Backoffice.
3. US3 (Phase 5) → Página única de detalle compatible con logs y errores sin RAG/LLM.
4. US4 (Phase 6) → Exportaciones `CSV`/`JSON` y reportes `.md` actualizados con `record_type`/`origin`.
5. US5 (Phase 7) + Polish (Phase 8) → Auditoría TTL/sanitización/escape y ejecución completa de pruebas en `agent/`, `discord/` y `backoffice/`.

## Notes

- Todo el código nuevo o modificado debe respetar la Constitución v4.1.0 (sin nuevas dependencias externas, sin valores hardcodeados para Ollama/Mongo/Qdrant, sin TinyDB ni almacenamiento en archivos locales, sin exponer credenciales ni IDs reales de Discord).
- Se recomienda alinear posteriormente `.specify/memory/constitution.md` (Principio IV) para reflejar la base de datos lógica separada `MONGODB_TELEMETRY_DB=dmai_telemetry` con colecciones `telemetry_logs` y `telemetry_errors` (actualmente sigue citando `interaction_telemetry` dentro de `dmai_agent`).
- El formato de `tasks.md` sigue estrictamente `- [ ] TXXX [P?] [US?] Descripción con ruta de archivo`.

## Phase 9: Convergence

- [X] T033 Align `.specify/memory/constitution.md` (Principio IV) to replace `interaction_telemetry` inside `dmai_agent` with `MONGODB_TELEMETRY_DB` (`dmai_telemetry`) and separated collections `telemetry_logs` and `telemetry_errors` per Constitution IV (contradicts)
- [X] T034 Wire `reportBackofficeError(...)` from `backoffice/src/api/telemetry.ts` into a global error handler/error boundary or failed Backoffice request paths so client errors emit `origin="error_backoffice"` to `POST /admin/telemetry/events` per FR-001, FR-016, US1/AC2 (partial)
- [X] T035 Add `timeZone: "UTC"` to `formatDate()` in `backoffice/src/pages/TelemetryPage.tsx` so table timestamps match UTC formatting in `TelemetryDetailPage.tsx` per FR-002, FR-009, US2/AC1, US3/AC1 (partial)
- [X] T036 [P] Add `MONGODB_TELEMETRY_DB=${MONGODB_TELEMETRY_DB:-dmai_telemetry}` and `TELEMETRY_REPORT_MAX_RECORDS=${TELEMETRY_REPORT_MAX_RECORDS:-500}` under `services.api-agent.environment` in `docker-compose.yml` per FR-016, plan: Deployment / Env (partial)
- [X] T037 [P] Restore edge-case test coverage in `agent/tests/integration/test_admin_telemetry_api.py` (`401` on `/admin/telemetry*`, inverted dates `422`, `503` storage unavailable, single/selection `.md` truncation) and `backoffice/src/__tests__/telemetry.test.tsx` (`404` on `/telemetry/:interactionId`, `503` retry state, and `Volver atrás` filter preservation) per FR-010, FR-014, US3/AC5, Constitution V (partial)
