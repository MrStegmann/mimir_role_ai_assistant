# Research: Sección de Telemetría en Backoffice y Pipeline de Registro de Interacciones LLM

**Feature**: `011-telemetry-backoffice-reports` | **Date**: 2026-12-24

## Decisions

### 1. Colección MongoDB dedicada y política de retención TTL
- **Decision**: Crear una nueva colección `interaction_telemetry` en la misma base de datos MongoDB (`MONGODB_DB`) conectada por URI (`MONGO_URI` vía `motor`), administrada por un nuevo repositorio `TelemetryStore` en `agent/src/dmai_agent/persistence/telemetry_store.py`. Crear un índice TTL sobre `created_at` con `expireAfterSeconds = retention_days * 86400` (por defecto `90` días vía `TELEMETRY_RETENTION_DAYS`), además de índices compuestos para filtrado y paginación eficiente (`(created_at desc)`, `(source, created_at desc)`, `(decision, created_at desc)`, `(timeout_risk, created_at desc)`, `(guardrail_triggered, created_at desc)`).
- **Rationale**: Reutiliza el único cliente `AsyncIOMotorClient` y `WriteSerializer` compartidos en `AgentRuntime`, cumple el Principio IV de la Constitución (persistencia unificada en MongoDB por URI, sin TinyDB ni JSON locales) y delega el borrado automático de registros vencidos al mecanismo nativo de índices TTL de MongoDB. Si el valor de `TELEMETRY_RETENTION_DAYS` cambia entre arranques, `ensure_indexes()` detecta el TTL previo y actualiza con `collMod` (o recreate si no está disponible) de forma resiliente.
- **Alternatives considered**:
  - Cron/tarea en background de Python para borrar registros antiguos: más frágil ante reinicios y añade estado en memoria innecesario.
  - Guardar telemetría dentro de `messages` del Backoffice: mezclaría los chats de prueba del administrador con el tráfico real de Discord y complicaría el TTL selectivo.

### 2. Pipeline de captura asíncrona, no bloqueante y desacoplada
- **Decision**: Implementar `TelemetryPipeline` en `agent/src/dmai_agent/observability/telemetry_pipeline.py` con un método principal `record_interaction(...)` que:
  1. Sanitiza pregunta y respuesta con `sanitize_log_text` (reutilizado de `dmai_agent.observability.logging_setup`).
  2. Trunca de forma segura según `TELEMETRY_MAX_QUERY_CHARS` (default `8000`) y `TELEMETRY_MAX_RESPONSE_CHARS` (default `16000`), marcando `query_truncated` / `response_truncated`.
  3. Seudonimiza `user_id` mediante `HMAC-SHA256` estable usando `TELEMETRY_HASH_SALT` (o, si no se define, un salt derivado con propósito específico desde `JWT_SECRET` mediante `HMAC-SHA256("dmai-telemetry-user-hash", jwt_secret)`). Nunca almacena el ID real de Discord ni lo expone en logs.
  4. Construye el documento `TelemetryRecord` (Pydantic v2) con fuentes/puntuaciones (sin texto íntegro de fragmentos), herramientas/flujos ejecutados, tiempos (`latency_ms`, `queue_wait_ms`, `generation_ms`), `timeout_risk` y detalles de guardrails/fallos.
  5. Encola la escritura con `asyncio.create_task` y un timeout acotado (`TELEMETRY_WRITE_TIMEOUT_SECONDS`, default `3.0s`) — manteniendo referencia en un conjunto `self._pending_tasks` con limpieza en callback y flush opcional en shutdown — de modo que errores o lentitud de MongoDB jamás bloqueen ni alteren la respuesta al usuario.
- **Rationale**: Garantiza SC-002 (0% de impacto en la tasa de entrega de respuestas al usuario ante fallos de MongoDB) y mantiene los logs de consola 100% libres de texto crudo (FR-004 / SC-005).
- **Alternatives considered**:
  - Escritura `await` síncrona en la ruta crítica de `/agent/query`: incrementa latencia y arriesga timeouts en Discord si MongoDB degrada.
  - Broker externo (Redis/Kafka): sobredimensionado para el stack aprobado de la Constitución (sin nuevos servicios de infraestructura).

### 3. Puntos de integración en la API (cobertura total de `discord` y `backoffice`)
- **Decision**: Invocar `runtime.telemetry_pipeline.enqueue(...)` en los dos únicos puntos de entrada conversacionales de `api-agent`:
  1. `POST /agent/query` en `agent/src/dmai_agent/api/app.py` (tráfico de `discord-bot`, origen derivado de `session_key` → `discord` o `backoffice`).
  2. `POST /admin/sessions/{session_id}/chat` en `agent/src/dmai_agent/api/admin_chat.py` (tráfico del chat de pruebas del Backoffice, origen `backoffice`).
  En ambos casos, envolver la ejecución de `runtime.workflow.ainvoke(...)` con captura de `try/except asyncio.CancelledError` y `try/except Exception` para registrar también interacciones interrumpidas, timeouts o errores no controlados antes de propagar el error HTTP correspondiente.
- **Rationale**: En la Constitución v4.0.0 todo tráfico (`discord-bot` y Backoffice) pasa obligatoriamente por `api-agent`. Instrumentar ambos endpoints cubre el 100% de las interacciones sin modificar `discord-bot` ni duplicar lógica dentro de cada rama de `workflow.py`.
- **Alternatives considered**:
  - Instrumentar dentro de `AgentWorkflow._log_turn`: varios early-returns de `workflow.py` (como `_ainvoke_rules_rag` y excepciones de runtime) no pasan por `_log_turn`, lo que provocaría pérdida de registros (< 99.5%).
  - Instrumentar desde `discord-bot`: violaría la unicidad de pipeline en `api-agent` y expondría lógica de persistencia al cliente.

### 4. Reutilización de sanitización de secretos y seudonimización
- **Decision**: Reutilizar `sanitize_log_text` de `agent/src/dmai_agent/observability/logging_setup.py` para redactar URIs con credenciales, `mongodb://`, tokens Bearer/Authorization, hashes bcrypt, JWT, API keys `sk-*`, tokens de Discord, emails y teléfonos antes de persistir `query` y `response`. Ampliar solo con patrones si hiciera falta (sin romper tests existentes de `logging_setup`). Para `user_id_hash`, calcular `hmac.new(key, raw_user_id.encode("utf-8"), hashlib.sha256).hexdigest()`. Si `user_id` no viene en la petición (p. ej. `admin:<session_id>` o DM sin `user_id`), derivar el identificador seudonimizado a partir del `session_key` únicamente cuando exista un ID de usuario Discord (`discord:dm:<id>` o `payload.user_id`), o dejar `user_id_hash = None` para sesiones de chat de prueba anónimas del Backoffice.
- **Rationale**: Consistente con el Principio V (confidencialidad documental y cero exposición de secretos/IDs reales) y con la aclaración de la sesión 2026-12-24 (hash unidireccional estable).
- **Alternatives considered**:
  - SHA-256 sin clave (sin salt): vulnerable a ataques de diccionario sobre IDs numéricos de Discord (snowflakes). `HMAC-SHA256` con clave secreta de entorno evita correlación por fuerza bruta.

### 5. Agregación de métricas (incluido percentil 95) en MongoDB
- **Decision**: Calcular el resumen agregado (`TelemetrySummary`) en `TelemetryStore.get_summary(filters)` usando un pipeline de agregación de MongoDB (`$match` + `$facet` para total, conteos por `decision`, por `source`, por `timeout_risk`, errores/fallbacks y latencia media), y calcular el percentil 95 (`p95_latency_ms`) usando `$percentile` (MongoDB 7.0+) con fallback automático en Python si el servidor MongoDB o un doble de prueba en memoria no soporta `$percentile` (leyendo únicamente el campo proyectado `latency_ms` para el filtro activo, acotado).
- **Rationale**: Cumple SC-004 (< 2 s para hasta 10.000 registros) y garantiza compatibilidad tanto con MongoDB 7+ en producción como con MongoDB 6.x y fakes unitarios en `pytest`.
- **Alternatives considered**:
  - Solo `$percentile`: falla en MongoDB < 7.0 y en fakes simples de tests.
  - Descargar los 10.000 documentos completos para calcular todo en Python: innecesariamente costoso en memoria/red.

### 6. Exportación segura de informes (CSV y JSON)
- **Decision**: Exponer `GET /admin/telemetry/export?format=csv|json&...filtros`:
  - Límite máximo por descarga configurable vía `TELEMETRY_EXPORT_MAX_RECORDS` (default `5000`).
  - Formato `CSV`: codificación UTF-8 con BOM (`utf-8-sig`) opcional o UTF-8 estándar con `Content-Type: text/csv; charset=utf-8`, `Content-Disposition: attachment; filename="telemetria-dmai-YYYYMMDD-HHMMSS.csv"`, cabecera `X-Telemetry-Truncated: true|false` y `X-Telemetry-Export-Count: <n>`. Protección contra inyección de fórmulas: cualquier celda de texto que comience (tras espacios iniciales opcionales) con `=`, `+`, `-`, `@`, `\t` o `\r` se prefija con `'` antes de escribirse con `csv.writer`.
  - Formato `JSON`: devuelve un objeto estructurado con `generated_at`, `filters`, `limit_applied`, `truncated`, `total_matching`, `exported_count`, `summary` y `items`.
  - Si no hay registros que coincidan, el backend devuelve `404` o `200` con lista vacía? Elegimos devolver `404` con mensaje claro en español **o** permitir al frontend validar `summary.total > 0` antes de descargar y además que el endpoint devuelva `404` (`detail: "No hay registros de telemetría para los filtros seleccionados."`) para evitar archivos vacíos confusos (alineado con US4 Scenario 3).
- **Rationale**: Cumple FR-010, FR-011 y Edge Case de inyección CSV, manteniendo bajo uso de memoria con consultas proyectadas y límite duro.
- **Alternatives considered**:
  - Streaming sin límite: riesgo de OOM o timeout en respuestas grandes.
  - Generar CSV en el navegador solo con la página actual: no incluiría el rango filtrado completo ni los metadatos del informe.

### 7. Integración en el Backoffice (React 18 + TS + Tailwind + TanStack Query)
- **Decision**: Añadir la ruta `/telemetry` protegida por `ProtectedRoute`, el enlace **Telemetría** en `Layout.tsx` (icono `Activity` o `BarChart3` de `lucide-react`), el módulo cliente `backoffice/src/api/telemetry.ts`, la página `backoffice/src/pages/TelemetryPage.tsx` y componentes enfocados:
  - `TelemetrySummaryCards.tsx`: tarjetas KPI (total, latencia media, p95, tasa de incidencias, riesgos warning/critical) y desgloses compactos por decisión y origen.
  - `TelemetryFiltersBar.tsx`: filtros combinables (desde/hasta, origen, decisión, riesgo timeout, guardrail, búsqueda de texto) con validación de rango de fechas invertido y botón "Limpiar filtros".
  - `TelemetryDetailDrawer.tsx`: panel/modal lateral que muestra pregunta completa, respuesta completa (renderizada con `react-markdown` o vista texto/markdown con botón de copiar), latencias, riesgo timeout, fuentes con scores, herramientas/flujos ejecutados y metadatos de guardrails/errores.
- **Rationale**: Reutiliza 100% el stack ya instalado en `backoffice/package.json` (`@tanstack/react-query`, `lucide-react`, `react-markdown`, `tailwindcss`, `vitest`) sin añadir nuevas dependencias npm.
- **Alternatives considered**:
  - Instalar librería de gráficos externa (Recharts/Chart.js): no está en el stack aprobado; barras de distribución limpias con Tailwind cubren las necesidades de distribución por decisión/origen de forma ligera.

## Unresolved Clarifications

Ninguna. Todas las preguntas de diseño y alcance fueron resueltas en `spec.md` (Session 2026-12-24).
