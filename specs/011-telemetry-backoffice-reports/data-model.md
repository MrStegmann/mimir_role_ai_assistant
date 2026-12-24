# Data Model: Sección de Telemetría en Backoffice y Pipeline de Registro de Interacciones LLM

**Feature**: `011-telemetry-backoffice-reports` | **Date**: 2026-12-24

## Collection: `interaction_telemetry` (MongoDB)

Persistida en la base de datos configurada en `MONGODB_DB`, conectada exclusivamente mediante `MONGO_URI` (`motor` / `pymongo`).

### Indexes

| Nombre | Campos | Tipo / Opciones | Propósito |
|--------|--------|-----------------|-----------|
| `uq_interaction_id` | `interaction_id` (ASC) | `unique: true` | Garantizar unicidad e idempotencia por interacción |
| `ttl_created_at` | `created_at` (ASC) | `expireAfterSeconds: TELEMETRY_RETENTION_DAYS * 86400` | Eliminación automática de registros vencidos (90 días por defecto) |
| `idx_created_at_desc` | `created_at` (DESC) | Estándar | Listado paginado y ordenamiento temporal por defecto |
| `idx_source_created_at` | `source` (ASC), `created_at` (DESC) | Compuesto | Filtrado rápido por origen (`discord` / `backoffice`) |
| `idx_decision_created_at` | `decision` (ASC), `created_at` (DESC) | Compuesto | Filtrado rápido por decisión/estado |
| `idx_timeout_risk_created_at` | `timeout_risk` (ASC), `created_at` (DESC) | Compuesto | Filtrado de alertas de riesgo de tiempo de espera |
| `idx_guardrail_created_at` | `guardrail_triggered` (ASC), `created_at` (DESC) | Compuesto | Filtrado por activación de guardrails |

---

## Entity 1: `TelemetrySourceRef` (Embedded Document)

Referencia resumida a un documento o fuente recuperada durante el turno (sin almacenar el texto íntegro de cada fragmento).

| Campo | Tipo | Obligatorio | Reglas de validación | Descripción |
|-------|------|-------------|----------------------|-------------|
| `doc_id` | `str \| None` | No | max 128 chars | Identificador del documento si está disponible |
| `fuente` | `str` | Sí | min 1, max 300 chars | Nombre/origen de la fuente recuperada (manual o CSV) |
| `score` | `float \| None` | No | numérico finito | Puntuación de recuperación (ej. score RRF o similitud) |

---

## Entity 2: `TelemetryRecord` (Documento en `interaction_telemetry`)

Representa un único turno completo entre un usuario y el asistente en producción.

| Campo | Tipo | Obligatorio | Reglas / Default | Descripción |
|-------|------|-------------|------------------|-------------|
| `interaction_id` | `str` | Sí | UUID v4 string, único | Identificador único de la interacción |
| `created_at` | `datetime` | Sí | UTC (`timezone.utc`) | Fecha y hora de registro; base del índice TTL |
| `source` | `Literal["discord", "backoffice"]` | Sí | derivado del endpoint/`session_key` | Origen de la interacción |
| `session_key` | `str` | Sí | sanitizado, sin credenciales | Referencia aislada de sesión (`discord:thread:...`, `discord:dm:...`, `admin:...`) |
| `user_id_hash` | `str \| None` | No | hex SHA-256 (64 chars) | Identificador de usuario seudonimizado con `HMAC-SHA256` estable (sin ID real de Discord) |
| `query` | `str` | Sí | sanitizado contra secretos, max `TELEMETRY_MAX_QUERY_CHARS` (8000) | Pregunta enviada por el usuario |
| `query_truncated` | `bool` | Sí | default `False` | Indica si `query` excedió el límite y fue truncada |
| `response` | `str \| None` | No | sanitizado contra secretos, max `TELEMETRY_MAX_RESPONSE_CHARS` (16000) | Respuesta final del asistente (`None` si no llegó a generarse por timeout/error) |
| `response_truncated` | `bool` | Sí | default `False` | Indica si `response` excedió el límite y fue truncada |
| `intent` | `str` | Sí | default `"rules_query"` | Intención detectada (`greeting`, `out_of_domain`, `character_creation`, `rules_query`) |
| `decision` | `str` | Sí | no vacío | Estado/decisión final (`llm_generated`, `no_data_cutoff`, `out_of_domain_cutoff`, `llm_timeout_fallback`, `system_busy`, `temporary_unavailable`, `greeting_llm`, `sheet_action`, `disambiguation_requested`, `disambiguation_cancelled`, `cancelled`, `runtime_error`) |
| `llm_invoked` | `bool` | Sí | default `False` | Si se llegó a invocar inferencia generativa |
| `persistence_available` | `bool` | Sí | default `True` | Estado de la persistencia conversacional en ese turno |
| `latency_ms` | `float \| None` | No | `>= 0` | Duración total del turno en milisegundos |
| `queue_wait_ms` | `float \| None` | No | `>= 0` | Tiempo de espera en cola de inferencia (ms) |
| `generation_ms` | `float \| None` | No | `>= 0` | Tiempo de generación LLM (ms) |
| `timeout_risk` | `Literal["ok", "warning", "critical"]` | Sí | default `"ok"` | Nivel de riesgo de tiempo de espera |
| `generation_timeout_budget_ms` | `float \| None` | No | `>= 0` | Presupuesto de generación en ms |
| `queue_timeout_budget_ms` | `float \| None` | No | `>= 0` | Presupuesto de cola en ms |
| `generation_timeout_ratio` | `float \| None` | No | `>= 0` | Proporción consumida del presupuesto de generación |
| `queue_timeout_ratio` | `float \| None` | No | `>= 0` | Proporción consumida del presupuesto de cola |
| `retrieved_count` | `int` | Sí | `>= 0`, default `0` | Número total de fuentes/documentos recuperados |
| `max_score` | `float \| None` | No | numérico finito | Puntuación máxima de recuperación |
| `sources` | `list[TelemetrySourceRef]` | Sí | default `[]` | Lista de fuentes/documentos con sus puntuaciones (sin texto íntegro de fragmentos) |
| `executed_tools` | `list[str]` | Sí | default `[]` | Nombres de herramientas o flujos ejecutados (ej. `rules_rag`, `csv_mongo_tool`, `character_flow`) |
| `guardrail_triggered` | `bool` | Sí | default `False` | Si se activó un guardrail o filtro de seguridad/dominio |
| `failure_type` | `Literal["security", "content", "structural", "validation", "runtime"] \| None` | No | default `None` | Categoría de fallo si ocurrió |
| `guardrail_layer` | `Literal["input", "tool_guard", "output_verifier", "runtime"] \| None` | No | default `None` | Capa afectada por guardrail o error |
| `guardrail_reason` | `str \| None` | No | max 300 chars | Código o motivo sanitizado del guardrail/error |
| `error_code` | `str \| None` | No | max 100 chars | Código técnico de error si aplica (sin stacktrace ni secretos) |

### Validation Rules

- Antes de persistir, `query`, `response`, `guardrail_reason` y `session_key` pasan por `sanitize_log_text(...)`.
- Ningún campo almacena el `user_id` crudo de Discord; solo `user_id_hash` (`HMAC-SHA256`).
- Si `query` o `response` superan su límite configurado, se truncan en caracteres y se establece la bandera `*_truncated = True`.
- `created_at` se almacena siempre en UTC para consistencia con filtros de fechas e índice TTL.

---

## Entity 3: `TelemetrySummary` (Response Model — Agregado)

Calculado tanto sobre filtros activos (agregación MongoDB) como sobre un subconjunto seleccionado/individual (helper puro en Python para garantizar coherencia exacta con la selección).

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `total_interactions` | `int` | Total de registros del conjunto analizado |
| `avg_latency_ms` | `float \| None` | Latencia total promedio en ms |
| `p95_latency_ms` | `float \| None` | Percentil 95 de latencia total en ms |
| `error_fallback_count` | `int` | Cantidad de interacciones cuya `decision` está en `ERROR_FALLBACK_DECISIONS = {"llm_timeout_fallback", "system_busy", "temporary_unavailable", "cancelled", "runtime_error"}` |
| `error_fallback_rate` | `float` | Porcentaje (`0.0`–`100.0`) sobre `total_interactions` |
| `guardrail_triggered_count` | `int` | Cantidad de interacciones con guardrail activado |
| `timeout_risk_counts` | `dict[str, int]` | Conteos para `ok`, `warning`, `critical` |
| `decision_counts` | `dict[str, int]` | Distribución por `decision` |
| `source_counts` | `dict[str, int]` | Distribución por `source` (`discord`, `backoffice`) |

---

## Entity 4: `TelemetryListItem` y `TelemetryListResponse`

- `TelemetryListItem`: proyección compacta para la tabla del Backoffice (`interaction_id`, `created_at`, `source`, `session_key`, `user_id_hash`, `query_preview`, `response_preview`, `intent`, `decision`, `latency_ms`, `timeout_risk`, `guardrail_triggered`, `retrieved_count`, `executed_tools`, `query_truncated`, `response_truncated`).
- `TelemetryListResponse`:
  - `items: list[TelemetryListItem]`
  - `total: int`
  - `page: int` (`>= 1`)
  - `page_size: int` (`1..100`, default `25`)
  - `total_pages: int` (`>= 0`)

---

## Entity 5: `TelemetryExportReport` (JSON export)

- `generated_at: datetime` (UTC)
- `scope: Literal["filtered", "individual", "selection"]` (o `"filters"` en exportaciones existentes; para retrocompatibilidad se documenta en OpenAPI)
- `filters: dict[str, Any]` (vacío cuando el alcance es `individual` o `selection`)
- `total_matching: int`
- `exported_count: int`
- `limit_applied: int`
- `truncated: bool`
- `summary: TelemetrySummary`
- `items: list[TelemetryRecord]`

---

## Entity 6: `TelemetrySelectionExportRequest` (Request Model — `POST /admin/telemetry/export`)

| Campo | Tipo | Obligatorio | Reglas de validación | Descripción |
|-------|------|-------------|----------------------|-------------|
| `format` | `Literal["csv", "json", "md"]` | Sí | enum `csv`, `json`, `md` | Formato de salida (`csv`/`json` logs o `md` reporte profesional) |
| `interaction_ids` | `list[str]` | Sí | min 1 elemento tras deduplicar y limpiar espacios | Lista de IDs de interacción seleccionados manualmente |

---

## Entity 7: Reporte Profesional en Markdown (`.md`)

Estructura determinista del archivo `text/markdown; charset=utf-8` generado para un registro individual o una selección de registros:

1. **Encabezado**: Título del reporte, fecha/hora de generación UTC, alcance (`individual` o `selección manual`), total de registros incluidos, rango temporal cubierto (`earliest_at` – `latest_at`), y nota de advertencia si la selección fue truncada por `TELEMETRY_REPORT_MAX_RECORDS`.
2. **Resumen Ejecutivo (tablas Markdown)**:
   - Tabla de KPIs: total de interacciones, latencia media, latencia p95, errores/fallbacks (conteo y `%`), guardrails activados.
   - Tabla de distribución por decisión.
   - Tabla de distribución por origen (`discord`, `backoffice`).
   - Tabla de distribución por nivel de riesgo de tiempo de espera (`ok`, `warning`, `critical`).
3. **Detalle Auditable por Interacción**:
   - Subsección por cada registro con tabla de metadatos (ID, fecha UTC, origen, sesión, usuario seudonimizado, intención, decisión, latencias, riesgo de timeout, truncamiento).
   - Bloque seguro para **Pregunta del usuario**.
   - Bloque seguro para **Respuesta del asistente** (o indicación explícita de ausencia de respuesta).
   - Tabla de **Fuentes recuperadas** (`doc_id`, `fuente`, `score`) o "No aplica".
   - Lista de **Herramientas / flujos ejecutados** o "No aplica".
   - Sección de **Guardrails / fallos** cuando corresponda.

---

## Configuration Variables (`.env` / `Settings`)

| Variable | Default | Validación | Propósito |
|----------|---------|------------|-----------|
| `TELEMETRY_ENABLED` | `true` | bool | Activa/desactiva la captura en MongoDB |
| `TELEMETRY_RETENTION_DAYS` | `90` | int `>= 1` | Días de retención del índice TTL en `interaction_telemetry` |
| `TELEMETRY_MAX_QUERY_CHARS` | `8000` | int `>= 200` | Límite máximo de caracteres almacenados en `query` |
| `TELEMETRY_MAX_RESPONSE_CHARS` | `16000` | int `>= 200` | Límite máximo de caracteres almacenados en `response` |
| `TELEMETRY_WRITE_TIMEOUT_SECONDS` | `3.0` | float `> 0.0` | Timeout máximo por escritura asíncrona no bloqueante |
| `TELEMETRY_EXPORT_MAX_RECORDS` | `5000` | int `>= 1` | Límite máximo de registros por descarga de logs (`CSV`/`JSON`) |
| `TELEMETRY_REPORT_MAX_RECORDS` | `500` | int `>= 1` | Límite máximo de registros seleccionados por reporte profesional (`.md`) |
| `TELEMETRY_HASH_SALT` | `None` (opcional) | string opcional | Salt dedicado para `HMAC-SHA256` de `user_id_hash`; si se omite, deriva una clave específica desde `JWT_SECRET` |

> **Confidencialidad**: No se almacenan valores reales de secretos, tokens ni IDs reales de Discord en código, specs ni registros operativos.
