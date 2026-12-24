# Research: Sección de Telemetría en Backoffice y Pipeline de Registro de Interacciones LLM

**Feature**: `011-telemetry-backoffice-reports` | **Date**: 2026-12-24

## Decisions

### 1. Colección MongoDB dedicada y política de retención TTL
- **Decision**: Mantener la colección `interaction_telemetry` en la base de datos MongoDB (`MONGODB_DB`) conectada por URI (`MONGO_URI` vía `motor`), administrada por `TelemetryStore` en `agent/src/dmai_agent/persistence/telemetry_store.py`. Índice TTL sobre `created_at` con `expireAfterSeconds = retention_days * 86400` (por defecto `90` días vía `TELEMETRY_RETENTION_DAYS`), más índices compuestos (`(created_at desc)`, `(source, created_at desc)`, `(decision, created_at desc)`, `(timeout_risk, created_at desc)`, `(guardrail_triggered, created_at desc)`).
- **Rationale**: Reutiliza el único cliente `AsyncIOMotorClient` y `WriteSerializer` de `AgentRuntime`, cumple el Principio IV de la Constitución (persistencia unificada en MongoDB por URI, sin TinyDB ni JSON locales) y delega el borrado automático al TTL nativo de MongoDB.
- **Alternatives considered**:
  - Cron/tarea en background de Python para borrar registros antiguos: más frágil ante reinicios.
  - Guardar telemetría dentro de `messages` del Backoffice: mezclaría chats de prueba con tráfico real de Discord.

### 2. Pipeline de captura asíncrona, no bloqueante y desacoplada
- **Decision**: `TelemetryPipeline` en `agent/src/dmai_agent/observability/telemetry_pipeline.py` sanitiza `query`/`response` con `sanitize_log_text`, trunca según `TELEMETRY_MAX_QUERY_CHARS` (`8000`) / `TELEMETRY_MAX_RESPONSE_CHARS` (`16000`), seudonimiza `user_id` con `HMAC-SHA256` estable (`TELEMETRY_HASH_SALT` o clave derivada de `JWT_SECRET`), y encola la escritura en MongoDB en una tarea `asyncio` con timeout de `3.0s` (`TELEMETRY_WRITE_TIMEOUT_SECONDS`).
- **Rationale**: Garantiza SC-002 (0% de impacto en la tasa de entrega de respuestas ante fallos de MongoDB) y SC-005 (logs operativos de consola libres de texto crudo o secretos).
- **Alternatives considered**:
  - Escritura `await` síncrona en `/agent/query`: penaliza latencia y arriesga timeouts en Discord.
  - Broker externo (Redis/Kafka): fuera del stack aprobado en la Constitución.

### 3. Puntos de integración en la API (cobertura total de `discord` y `backoffice`)
- **Decision**: Invocar `runtime.telemetry_pipeline.enqueue(...)` en `POST /agent/query` (`app.py`) y `POST /admin/sessions/{session_id}/chat` (`admin_chat.py`), envolviendo `ainvoke` para capturar cancelaciones, timeouts y excepciones antes de propagar el error HTTP.
- **Rationale**: En la Constitución v4.0.0 todo tráfico pasa por `api-agent`, cubriendo el 100% de interacciones sin modificar `discord-bot`.
- **Alternatives considered**:
  - Instrumentar solo `AgentWorkflow._log_turn`: varios early-returns no pasan por ahí.

### 4. Agregación de métricas sobre filtros y sobre selección manual
- **Decision**:
  - Para consultas filtradas (`GET /admin/telemetry/summary`): agregación MongoDB (`$match` + `$facet`) con `$percentile` para `p95_latency_ms` y fallback en Python para compatibilidad con MongoDB < 7.0 o dobles de prueba.
  - Para exportaciones/reportes sobre selección manual o registro individual: calcular `TelemetrySummary` en Python mediante un helper puro `compute_summary_from_records(records)` que reutiliza `_compute_p95` y `ERROR_FALLBACK_DECISIONS`, garantizando exactitud del 100% sobre el subconjunto exacto seleccionado (SC-007).
- **Rationale**: Mantiene `< 2 s` para 10.000 registros en consultas globales (SC-004) y evita consultas extra a la base de datos cuando ya tenemos en memoria los registros seleccionados (≤ 500).

### 5. Exportación en tres alcances (`CSV`, `JSON`) y Reporte Profesional en Markdown (`.md`)
- **Decision**: Soportar tres alcances de exportación y un reporte ejecutivo profesional en **Markdown (`.md`)**:
  1. **Por filtros activos** (`GET /admin/telemetry/export?format=csv|json&...filtros`): límite `TELEMETRY_EXPORT_MAX_RECORDS` (default `5000`).
  2. **Individual** (`GET /admin/telemetry/{interaction_id}/export?format=csv|json|md`): descarga logs (`CSV`/`JSON`) o reporte profesional (`.md`) exclusivamente de esa interacción.
  3. **Por selección manual** (`POST /admin/telemetry/export` con `{ format: "csv" | "json" | "md", interaction_ids: [...] }`): devuelve únicamente los registros seleccionados (sin duplicados), aplicando `TELEMETRY_EXPORT_MAX_RECORDS` para `csv`/`json` y `TELEMETRY_REPORT_MAX_RECORDS` (default `500`) para `md`.
- **Formato del reporte Markdown (`.md`)**:
  - Encabezado con título, fecha de generación UTC y alcance (cantidad de registros y rango temporal cubierto).
  - Resumen ejecutivo en tablas Markdown calculado exclusivamente sobre el conjunto incluido: total, latencia media y p95, tasa de errores/fallbacks, guardrails activados, distribución por decisión, origen y nivel de riesgo de tiempo de espera.
  - Fichas detalladas de cada interacción: pregunta completa, respuesta completa, métricas de latencia, fuentes recuperadas con sus puntuaciones, herramientas/flujos ejecutados y detalles de guardrails/fallos.
  - Protección de formato: el contenido de usuario/LLM se envuelve en bloques de código Markdown con delimitadores dinámicos (más largos que cualquier secuencia de backticks interna) y las celdas de tabla escapan `|` y saltos de línea para evitar romper el documento.
  - Si se trunca por límite máximo, se incluye nota explícita en el encabezado y cabeceras HTTP `X-Telemetry-Export-Count`, `X-Telemetry-Total-Matching`, `X-Telemetry-Limit`, `X-Telemetry-Truncated`.
- **Rationale**: Cumple FR-010, FR-011, FR-014, SC-005 y SC-007 con generación determinista en backend sin nuevas dependencias externas.
- **Alternatives considered**:
  - Generar `.md` solo en el navegador: obligaría a descargar previamente todos los registros completos en la tabla paginada o a hacer múltiples peticiones por ID.
  - Exportar selección vía query string (`GET ?ids=...`): falla con selecciones grandes por límite de longitud de URL; `POST /admin/telemetry/export` con cuerpo JSON es limpio y robusto.

### 6. Navegación a página única de detalle y preservación de contexto en el Backoffice
- **Decision**:
  - Sustituir `TelemetryDetailDrawer.tsx` (panel lateral superpuesto con blur) por una **página única y dedicada** `TelemetryDetailPage.tsx` en la ruta protegida `/telemetry/:interactionId`.
  - Sincronizar los filtros activos y el número de página en los **URL search params** de `/telemetry` (`useSearchParams` de React Router v6). Al abrir una fila, pasar la URL de retorno (`location.search`) en el estado de navegación (con fallback a `/telemetry` si el usuario entró directamente por URL).
  - El botón explícito **Volver atrás** navega a `/telemetry` con los mismos filtros y página; el botón Atrás del navegador funciona de forma natural porque `/telemetry` lee sus filtros y página desde la URL.
  - Si el `interaction_id` no existe, es inválido o fue eliminado por TTL (`404`), mostrar un estado claro de **Registro no encontrado** con acción para volver a `/telemetry`.
- **Rationale**: Cumple exactamente FR-009, FR-015 y US3 (sin superposición lateral ni desenfoque de fondo, lectura cómoda en página completa, conservación de filtros/página al volver y descarga directa de `JSON`, `CSV` y `.md`).
- **Alternatives considered**:
  - Mantener el drawer lateral: prohibido explícitamente por FR-009.
  - Guardar filtros solo en `useState` local: se pierden al desmontar `TelemetryPage` al navegar a `/telemetry/:interactionId`.

### 7. Selección persistente entre páginas en la tabla de Telemetría
- **Decision**: Gestionar la selección en `TelemetryPage.tsx` como un `Set<string>` de `interaction_id`s:
  - Casilla por fila para alternar selección individual (con `e.stopPropagation()` para no abrir el detalle).
  - Casilla de encabezado que selecciona o deselecciona todos los registros visibles de la **página actual** (conservando los seleccionados de otras páginas).
  - Al cambiar de página, la selección **se mantiene**.
  - Al cambiar cualquier filtro activo o pulsar **Limpiar selección**, la selección **se reinicia**.
  - Barra contextual visible cuando `selectedIds.size > 0` con contador exacto, **Limpiar selección**, **Exportar logs seleccionados (CSV / JSON)** y **Generar reporte profesional (.md)**.
- **Rationale**: Cumple FR-013 y la clarificación de la sesión 2026-12-24.
- **Alternatives considered**:
  - Reiniciar selección al cambiar de página: descartado explícitamente en las clarificaciones de `spec.md`.

## Unresolved Clarifications

Ninguna. Todas las preguntas de diseño y alcance fueron resueltas en `spec.md` (Session 2026-12-24).
