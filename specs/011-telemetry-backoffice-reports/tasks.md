---

description: "Task list for feature 011-telemetry-backoffice-reports"
---

# Tasks: Sección de Telemetría en Backoffice y Pipeline de Registro de Interacciones LLM

**Input**: Design documents from `/specs/011-telemetry-backoffice-reports/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [data-model.md](data-model.md), [contracts/telemetry-api.yaml](contracts/telemetry-api.yaml), [research.md](research.md), [quickstart.md](quickstart.md)

**Tests**: Se incluyen tareas de pruebas unitarias e integración porque la Constitución (Principio V), `plan.md` y `quickstart.md` exigen verificación automatizada con `pytest` y `vitest`.

**Organization**: Las tareas están agrupadas por historia de usuario (US1–US5) para permitir implementación y validación incremental. La base de captura en MongoDB, resumen, listado y exportación filtrada ya existe en el repositorio; las tareas distinguen claramente los deltas nuevos (`[NEW]`, modificaciones y retirada de `TelemetryDetailDrawer.tsx`) de la verificación de la base existente.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede ejecutarse en paralelo (archivos distintos, sin dependencias sobre tareas incompletas)
- **[Story]**: Historia de usuario a la que pertenece la tarea (`[US1]`–`[US5]`)
- Cada tarea incluye rutas exactas de archivo

## Phase 1: Setup (Shared Configuration & Contracts)

**Purpose**: Actualizar configuración de entorno y esquemas compartidos para soportar reportes profesionales en Markdown (`.md`) y exportaciones por alcance (`filtered`, `individual`, `selection`).

- [X] T001 Añadir `telemetry_report_max_records` (`TELEMETRY_REPORT_MAX_RECORDS`, default `500`, `ge=1`) en `agent/src/dmai_agent/config.py` conforme a la sección de configuración de `data-model.md` (`TELEMETRY_REPORT_MAX_RECORDS`)
- [X] T002 [P] Añadir `TelemetryExportScope`, `TelemetryExportFormat` (`csv`, `json`, `md`), el modelo `TelemetrySelectionExportRequest` (citando `data-model.md`: `TelemetrySelectionExportRequest.format`, `TelemetrySelectionExportRequest.interaction_ids`) y el campo `scope` en `TelemetryExportReport` (citando `data-model.md`: `TelemetryExportReport.scope`, `TelemetryExportReport.filters`) en `agent/src/dmai_agent/api/schemas.py`
- [X] T003 [P] Actualizar `agent/src/dmai_agent/api/schemas.py` y verificar que los campos restringidos existentes de `TelemetrySourceRef` (`data-model.md`: `TelemetrySourceRef.doc_id`, `TelemetrySourceRef.fuente`, `TelemetrySourceRef.score`) y `TelemetryRecord` (`data-model.md`: `TelemetryRecord.interaction_id`, `TelemetryRecord.created_at`, `TelemetryRecord.source`, `TelemetryRecord.session_key`, `TelemetryRecord.user_id_hash`, `TelemetryRecord.query`, `TelemetryRecord.query_truncated`, `TelemetryRecord.response`, `TelemetryRecord.response_truncated`, `TelemetryRecord.intent`, `TelemetryRecord.decision`, `TelemetryRecord.latency_ms`, `TelemetryRecord.queue_wait_ms`, `TelemetryRecord.generation_ms`, `TelemetryRecord.timeout_risk`, `TelemetryRecord.retrieved_count`, `TelemetryRecord.max_score`, `TelemetryRecord.sources`, `TelemetryRecord.executed_tools`, `TelemetryRecord.guardrail_triggered`, `TelemetryRecord.failure_type`, `TelemetryRecord.guardrail_layer`, `TelemetryRecord.guardrail_reason`, `TelemetryRecord.error_code`) coinciden con `contracts/telemetry-api.yaml`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Helpers de repositorio y renderizador de reportes profesionales requeridos por las historias US3 y US4.

**⚠️ CRITICAL**: Completar esta fase antes de implementar los nuevos endpoints de exportación y las pantallas dependientes.

- [X] T004 Añadir `compute_summary_from_records(records: list[TelemetryRecord]) -> TelemetrySummary` (reutilizando `_compute_p95` y `ERROR_FALLBACK_DECISIONS`) en `agent/src/dmai_agent/persistence/telemetry_store.py`, garantizando cálculo exacto para `data-model.md` (`TelemetrySummary.total_interactions`, `TelemetrySummary.avg_latency_ms`, `TelemetrySummary.p95_latency_ms`, `TelemetrySummary.error_fallback_count`, `TelemetrySummary.error_fallback_rate`, `TelemetrySummary.guardrail_triggered_count`, `TelemetrySummary.timeout_risk_counts`, `TelemetrySummary.decision_counts`, `TelemetrySummary.source_counts`)
- [X] T005 Añadir `get_records_by_ids(interaction_ids: list[str], limit: int) -> tuple[list[TelemetryRecord], int]` (deduplicando IDs, preservando orden por `created_at` descendente y devolviendo `(records, total_matching)`) en `agent/src/dmai_agent/persistence/telemetry_store.py` (depende de T004)
- [X] T006 [P] Crear el renderizador determinista de reportes profesionales Markdown en `agent/src/dmai_agent/observability/telemetry_report.py` (`render_telemetry_markdown_report`) siguiendo la estructura de `data-model.md` (Entity 7): encabezado con alcance y rango temporal, advertencia de truncado cuando aplique, tablas ejecutivas de KPIs/decisiones/orígenes/riesgos de timeout, fichas auditables por interacción con bloques de código dinámicos seguros frente a backticks internos y escape de `|` y saltos de línea en celdas de tabla

**Checkpoint**: Fundamentos de backend listos — las historias de usuario pueden avanzar.

---

## Phase 3: User Story 1 - Registro Automático de Preguntas, Respuestas y Telemetría en MongoDB (Priority: P1) 🎯 MVP

**Goal**: Garantizar que cada interacción de `discord` y `backoffice` (exitosa, controlada o con fallo/timeout) queda registrada en la colección MongoDB `interaction_telemetry` de forma asíncrona y no bloqueante.

**Independent Test**: Enviar consultas desde `POST /agent/query` y `POST /admin/sessions/{session_id}/chat` (incluyendo respuestas normales, fuera de dominio y fallos inducidos de MongoDB) y confirmar que se persiste un documento correlacionable por turno sin bloquear ni alterar la respuesta al usuario.

### Verification & Hardening for User Story 1

- [X] T007 [US1] Verificar que `agent/src/dmai_agent/observability/telemetry_pipeline.py` aplica sanitización, truncado y seudonimización `HMAC-SHA256` antes de encolar en `TelemetryStore` con timeout `TELEMETRY_WRITE_TIMEOUT_SECONDS` (`data-model.md`: `TelemetryRecord.user_id_hash`, `TelemetryRecord.query`, `TelemetryRecord.query_truncated`, `TelemetryRecord.response`, `TelemetryRecord.response_truncated`, `TelemetryRecord.guardrail_reason`, `TelemetryRecord.session_key`)
- [X] T008 [P] [US1] Verificar los enganches de `telemetry_pipeline.enqueue(...)` en `agent/src/dmai_agent/api/app.py` (`POST /agent/query`) y `agent/src/dmai_agent/api/admin_chat.py` (`POST /admin/sessions/{session_id}/chat`) incluyendo captura de cancelaciones, timeouts y excepciones controladas
- [X] T009 [P] [US1] Ampliar `agent/tests/unit/test_telemetry_pipeline.py` si falta cobertura de `compute_summary_from_records` (subconjunto exacto, lista vacía, cálculo de p95 y tasa de errores/fallbacks) y de `render_telemetry_markdown_report` (escape de backticks anidados, pipes en tablas, ausencia de respuesta y advertencia de truncado)

**Checkpoint**: User Story 1 verificada y con cobertura unitaria de los nuevos helpers.

---

## Phase 4: User Story 2 - Consulta y Filtrado de Telemetría en el Backoffice (Priority: P1)

**Goal**: Mantener la sección **Telemetría** en el Backoffice con KPIs agregados y tabla paginada filtrable, sincronizando los filtros activos y la página actual con los URL search params para conservar el contexto al navegar a páginas de detalle y volver atrás.

**Independent Test**: Iniciar sesión en el Backoffice, navegar a `/telemetry`, aplicar filtros combinados por fechas, origen, decisión, riesgo y texto, cambiar de página y comprobar que la URL refleja exactamente el estado activo y que los KPIs/tabla se actualizan correctamente.

### Implementation for User Story 2

- [X] T010 [US2] Actualizar `backoffice/src/pages/TelemetryPage.tsx` para leer y escribir filtros activos (`from_date`, `to_date`, `source`, `decision`, `timeout_risk`, `guardrail_triggered`, `q`) y página (`page`) mediante `useSearchParams` de React Router v6, manteniendo la validación de rango de fechas, los estados vacíos y el manejo de errores `401`/`503`
- [X] T011 [P] [US2] Verificar que `backoffice/src/components/TelemetrySummaryCards.tsx` y `backoffice/src/components/TelemetryFiltersBar.tsx` muestran correctamente las etiquetas en español y permiten limpiar filtros activos sin afectar la navegación

**Checkpoint**: User Stories 1 y 2 operativas de forma independiente con estado de filtros persistido en URL.

---

## Phase 5: User Story 3 - Inspección Detallada en Página Única de una Interacción del LLM (Priority: P2)

**Goal**: Reemplazar el panel lateral superpuesto (`TelemetryDetailDrawer.tsx`) por una página única y dedicada `/telemetry/:interactionId` con lectura completa de pregunta/respuesta, metadatos operativos, estado `404` / registro no encontrado, copia rápida, descargas individuales (`JSON`, `CSV`, `.md`) y botón **Volver atrás** que conserva filtros y página previos.

**Independent Test**: Pulsar cualquier fila en `/telemetry`, confirmar que se navega a `/telemetry/:interactionId` sin superposición lateral ni desenfoque de fondo, probar copia rápida y descargas individuales (`JSON`, `CSV`, `.md`), pulsar **Volver atrás** comprobando que filtros y página se conservan, y visitar `/telemetry/id-inexistente` verificando el estado de registro no encontrado.

### Backend Endpoint for User Story 3

- [X] T012 [US3] Implementar `GET /admin/telemetry/{interaction_id}/export?format=csv|json|md` en `agent/src/dmai_agent/api/admin_telemetry.py` conforme a `contracts/telemetry-api.yaml` (`exportTelemetrySingle`), devolviendo `404` si no existe, `scope="individual"` en JSON, CSV seguro con `_csv_safe`, Markdown generado con `render_telemetry_markdown_report`, y cabeceras `X-Telemetry-Export-Count=1`, `X-Telemetry-Total-Matching=1`, `X-Telemetry-Limit`, `X-Telemetry-Truncated=false`

### Frontend Implementation for User Story 3

- [X] T013 [P] [US3] Añadir el tipo `"md"` en `TelemetryExportFormat` y la función `exportTelemetrySingle(interactionId, format)` en `backoffice/src/api/telemetry.ts` (descarga con `credentials: "include"` y parseo de cabeceras `X-Telemetry-*`)
- [X] T014 [US3] Crear la página única `backoffice/src/pages/TelemetryDetailPage.tsx` (sin `aside` ni backdrop difuminado) mostrando pregunta y respuesta completas con opción de copia rápida, metadatos temporales/sesión/`user_id_hash`, latencias y presupuesto de timeout, tabla de fuentes recuperadas con puntuaciones, herramientas/flujos ejecutados, detalle de guardrails/fallos, acciones directas de descarga (`JSON`, `CSV`, reporte profesional `.md`), botón **Volver atrás** que restaura la URL `/telemetry?...` recibida en `location.state`, y vista clara de registro no encontrado ante `404` (depende de T013)
- [X] T015 [US3] Registrar la ruta protegida `<Route path="/telemetry/:interactionId" element={<TelemetryDetailPage />} />` en `backoffice/src/App.tsx` (depende de T014)
- [X] T016 [US3] Actualizar `backoffice/src/pages/TelemetryPage.tsx` para navegar a `/telemetry/${interactionId}` (pasando `location.search` en `state`) al hacer clic en una fila y eliminar el uso de `TelemetryDetailDrawer` (depende de T014, T015)
- [X] T017 [US3] Eliminar el componente reemplazado `backoffice/src/components/TelemetryDetailDrawer.tsx` (depende de T016)

**Checkpoint**: La inspección de detalle funciona exclusivamente como página única dedicada con descargas individuales y retorno con contexto conservado.

---

## Phase 6: User Story 4 - Exportación Individual, Selección de Registros y Reportes Profesionales de Telemetría (Priority: P2)

**Goal**: Permitir seleccionar registros en la tabla de Telemetría (selección persistente entre páginas, reinicio al cambiar filtros o limpiar manualmente), exportar logs individuales o seleccionados (`CSV`/`JSON`), y generar reportes profesionales en **Markdown (`.md`)** con métricas ejecutivas recalculadas exactamente sobre la selección.

**Independent Test**: Marcar registros en la página 1, cambiar a la página 2 y marcar otros, verificar que el contador total acumula ambos, descargar `CSV`/`JSON` y reporte `.md` verificando que incluyen exactamente los registros seleccionados y KPIs fieles a ese subconjunto; luego cambiar un filtro y confirmar que la selección se reinicia.

### Backend Endpoint for User Story 4

- [X] T018 [US4] Implementar `POST /admin/telemetry/export` en `agent/src/dmai_agent/api/admin_telemetry.py` conforme a `contracts/telemetry-api.yaml` (`exportTelemetrySelection`), aceptando `TelemetrySelectionExportRequest`, aplicando `TELEMETRY_EXPORT_MAX_RECORDS` para `csv`/`json` y `TELEMETRY_REPORT_MAX_RECORDS` para `md`, devolviendo `404` si ningún ID existe, `scope="selection"` con `summary=compute_summary_from_records(records)` en JSON/MD, y cabeceras `X-Telemetry-Export-Count`, `X-Telemetry-Total-Matching`, `X-Telemetry-Limit`, `X-Telemetry-Truncated` (depende de T001, T002, T004, T005, T006)
- [X] T019 [US4] Actualizar `GET /admin/telemetry/export` en `agent/src/dmai_agent/api/admin_telemetry.py` para incluir `scope="filtered"` en el reporte JSON (`TelemetryExportReport.scope` en `data-model.md`) preservando el comportamiento existente de CSV seguro y límites

### Frontend Implementation for User Story 4

- [X] T020 [P] [US4] Añadir `exportTelemetrySelection(format, interactionIds)` en `backoffice/src/api/telemetry.ts` consumiendo `POST /admin/telemetry/export` con `credentials: "include"` y parseo de cabeceras `X-Telemetry-*`
- [X] T021 [US4] Actualizar `backoffice/src/pages/TelemetryPage.tsx` para añadir: estado `selectedIds` (`Set<string>`) que persiste al cambiar de página y se reinicia al cambiar filtros activos o pulsar **Limpiar selección**, casilla por fila (`stopPropagation`), casilla de encabezado para seleccionar/deseleccionar la página actual, barra contextual cuando `selectedIds.size > 0` con contador exacto, **Limpiar selección**, **Exportar logs seleccionados** (`CSV`/`JSON`) y **Generar reporte profesional** (`.md`), y acciones rápidas de descarga individual desde cada fila (`JSON`/`CSV`) (depende de T013, T016, T020)

### Integration & Frontend Tests for User Stories 2, 3 & 4

- [X] T022 [P] [US4] Ampliar `agent/tests/integration/test_admin_telemetry_api.py` con pruebas para: `GET /admin/telemetry/{interaction_id}/export` (`csv`, `json`, `md`, `404`, `401`), `POST /admin/telemetry/export` (`csv`, `json`, `md`, deduplicación de IDs, validación de selección vacía `422`, `404` cuando ningún ID existe, KPIs exactos sobre subconjunto, truncado por `TELEMETRY_REPORT_MAX_RECORDS`) y `scope="filtered"` en `GET /admin/telemetry/export`
- [X] T023 [P] [US3] Ampliar `backoffice/src/__tests__/telemetry.test.tsx` cubriendo: navegación a página única `/telemetry/:interactionId` (sin drawer lateral ni blur), botón **Volver atrás** conservando filtros/página, estado `404` / registro no encontrado, descargas individuales (`JSON`, `CSV`, `.md`), selección persistente entre páginas, casilla seleccionar/deseleccionar página actual, reinicio al cambiar filtros, barra contextual y acciones de exportación por selección

**Checkpoint**: User Stories 1–4 implementadas y cubiertas por pruebas automatizadas.

---

## Phase 7: User Story 5 - Privacidad, Retención y Sanitización de Secretos (Priority: P3)

**Goal**: Verificar que no hay fugas de secretos en MongoDB ni de texto crudo en logs operativos de consola, que la retención TTL (90 días configurable) está activa y que CSV y Markdown escapan correctamente entradas peligrosas.

**Independent Test**: Comprobar en pruebas automatizadas la redacción de credenciales en `query`/`response`, el uso exclusivo de `user_id_hash` (sin ID real de Discord), la creación del índice TTL `ttl_created_at`, la protección contra inyección de fórmulas en CSV y el escape de Markdown en reportes `.md`.

### Verification Tasks for User Story 5

- [X] T024 [US5] Verificar en `agent/tests/unit/test_telemetry_pipeline.py` y `agent/src/dmai_agent/persistence/telemetry_store.py` que el índice TTL `ttl_created_at` usa `TELEMETRY_RETENTION_DAYS * 86400`, que los secretos ficticios se redactan antes de persistir y que los logs operativos de consola no exponen texto crudo de preguntas ni respuestas
- [X] T025 [P] [US5] Verificar en `agent/tests/integration/test_admin_telemetry_api.py` la protección contra inyección de fórmulas (`=`, `+`, `-`, `@`) en exportaciones `CSV` (filtrada, individual y por selección) y el escape seguro de backticks/pipes en reportes Markdown (`.md`)

**Checkpoint**: Todos los controles de privacidad, retención y sanitización verificados.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Verificación integral de pruebas backend/frontend, compilación TypeScript/Vite y validación contra `quickstart.md`.

- [X] T026 Ejecutar la suite de pruebas backend `uv run pytest tests/unit/test_telemetry_pipeline.py tests/integration/test_admin_telemetry_api.py -v` desde `agent/` y corregir cualquier fallo detectado
- [X] T027 [P] Ejecutar `npm test` y `npm run build` desde `backoffice/` verificando que `vitest`, `tsc -b` y `vite build` finalizan sin errores ni advertencias críticas de tipos
- [X] T028 Validar que el comportamiento implementado coincide con los escenarios descritos en `specs/011-telemetry-backoffice-reports/quickstart.md` y que no quedan referencias residuales a `TelemetryDetailDrawer` en `backoffice/`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Sin dependencias — puede iniciarse de inmediato.
- **Phase 2 (Foundational)**: Depende de Phase 1 (T001, T002).
- **Phase 3 (US1 - P1)**: Solo verificación/pruebas de la pipeline existente; T009 depende de T004 y T006.
- **Phase 4 (US2 - P1)**: Independiente de backend nuevo; puede iniciarse en paralelo con Phase 2.
- **Phase 5 (US3 - P2)**: Backend (T012) depende de Phase 2 (T004, T006); Frontend (T013–T017) depende de Phase 4 (T010) y puede desarrollarse en paralelo con T012.
- **Phase 6 (US4 - P2)**: Backend (T018–T019) depende de Phase 2 (T004–T006); Frontend (T020–T021) depende de T013 y T016; Tests (T022–T023) dependen de sus implementaciones respectivas.
- **Phase 7 (US5 - P3)**: Verificación final de privacidad/retención/escape; puede ejecutarse en paralelo con T022–T023.
- **Phase 8 (Polish)**: Depende de todas las fases anteriores.

### User Story Dependencies

- **US1 (P1)**: Independiente (base ya existente).
- **US2 (P1)**: Independiente (solo frontend sobre endpoints ya existentes).
- **US3 (P2)**: Reutiliza URL search params de US2 para el botón **Volver atrás** y el renderizador `.md` de Phase 2.
- **US4 (P2)**: Reutiliza `exportTelemetrySingle` / `TelemetryExportFormat` de US3 y los helpers de Phase 2.
- **US5 (P3)**: Transversal sobre US1, US3 y US4.

### Parallel Opportunities

- Phase 1: T001 y T002 en paralelo.
- Phase 2: T004→T005 en paralelo con T006 (`telemetry_report.py`).
- Phase 3: T007, T008 y T009 en paralelo (una vez completada Phase 2).
- Phase 4: T010 y T011 en paralelo con Phase 2.
- Phase 5: T012 (backend) en paralelo con T013 (frontend API); luego T014→T015→T016→T017.
- Phase 6: T018–T019 (backend) en paralelo con T020 (frontend API); T022 y T023 en paralelo.
- Phase 8: T026 (`pytest`) y T027 (`vitest` + build) en paralelo.

---

## Parallel Example: Backend Delta + Frontend API

```bash
# En paralelo tras Phase 1:
Task: "T004/T005 - compute_summary_from_records y get_records_by_ids en agent/src/dmai_agent/persistence/telemetry_store.py"
Task: "T006 - render_telemetry_markdown_report en agent/src/dmai_agent/observability/telemetry_report.py"
Task: "T010 - URL search params en backoffice/src/pages/TelemetryPage.tsx"
```

```bash
# En paralelo en US3/US4:
Task: "T012 - GET /admin/telemetry/{interaction_id}/export en agent/src/dmai_agent/api/admin_telemetry.py"
Task: "T013 - exportTelemetrySingle en backoffice/src/api/telemetry.ts"
Task: "T022 - Pruebas integración en agent/tests/integration/test_admin_telemetry_api.py"
Task: "T023 - Pruebas frontend en backoffice/src/__tests__/telemetry.test.tsx"
```

---

## Implementation Strategy

### MVP First (US1 + US2)

1. Confirmar **Phase 1** y **Phase 3 (US1)** para validar la pipeline de captura en MongoDB.
2. Completar **Phase 4 (US2)** para sincronizar filtros y página en URL en `/telemetry`.
3. **STOP and VALIDATE**: Confirmar que la consulta, filtrado y captura funcionan de extremo a extremo.

### Incremental Delivery

1. Phase 1 + Phase 2 → Configuración, esquemas, helpers de selección y renderizador `.md`.
2. US3 (Phase 5) → Página única dedicada `/telemetry/:interactionId` con descargas individuales y retirada del drawer lateral.
3. US4 (Phase 6) → Selección persistente entre páginas, exportación por selección y reportes profesionales `.md`.
4. US5 (Phase 7) + Polish (Phase 8) → Auditoría de privacidad/escape, `pytest`, `vitest`, `npm run build` y validación de `quickstart.md`.

## Notes

- Todos los cambios deben respetar la Constitución v4.0.0: sin nuevas dependencias externas, sin valores hardcodeados para Ollama/Mongo/Qdrant, sin TinyDB ni almacenamiento en archivos locales, y sin exponer credenciales reales ni IDs reales de Discord en código, logs o tests.
- El formato de `tasks.md` sigue estrictamente `- [ ] TXXX [P?] [US?] Descripción con ruta de archivo`.

## Phase 9: Convergence

- [X] T029 Fix UTC timestamp formatting (`timeZone: "UTC"`) in `formatDate` within `backoffice/src/pages/TelemetryDetailPage.tsx` so the value matches the `Fecha (UTC)` label per FR-009 (partial)
