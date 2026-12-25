# Data Model: Sección de Telemetría en Backoffice y Pipeline de Registro de Interacciones LLM

**Feature**: `011-telemetry-backoffice-reports` | **Date**: 2026-12-25

## Database: `dmai_telemetry` (MongoDB)

Base de datos lógica **separada** dentro del cluster `dmai-db`, configurada mediante `MONGODB_TELEMETRY_DB` (por defecto `dmai_telemetry`), conectada exclusivamente a través de `MONGO_URI` (`motor` / `pymongo`) y escrita únicamente por `api-agent`.

Validación anti-colisión en arranque (`Settings`): `MONGODB_TELEMETRY_DB` debe ser distinta de `MONGODB_AGENT_DB` (`dmai_agent`) y de `MONGODB_DISCORD_DB` (`dmai_discord`).

### Collections (separación física estricta)

| Colección | Propósito | Orígenes permitidos (`origin`) |
|-----------|-----------|--------------------------------|
| `telemetry_logs` | Interacciones normales, controles de dominio/calidad (`no_data_cutoff`, `out_of_domain_cutoff`, guardrails) y logs operativos de `api-agent` | `log_interaction`, `log_agent_api` |
| `telemetry_errors` | Exclusivamente fallos técnicos, excepciones y timeouts (`llm_timeout_fallback`, `system_busy`, `temporary_unavailable`, `cancelled`, `runtime_error` y errores reportados por componentes) | `error_agent_api`, `error_discord_bot`, `error_backoffice` |

> **Regla inviolable**: Queda prohibido mezclar o duplicar un mismo evento entre `telemetry_logs` y `telemetry_errors`.

### Indexes (aplicados en **ambas** colecciones: `telemetry_logs` y `telemetry_errors`)

| Nombre | Campos | Tipo / Opciones | Propósito |
|--------|--------|-----------------|-----------|
| `uq_interaction_id` | `interaction_id` (ASC) | `unique: true` | Unicidad e idempotencia por registro |
| `ttl_created_at` | `created_at` (ASC) | `expireAfterSeconds: TELEMETRY_RETENTION_DAYS * 86400` | Eliminación automática de registros vencidos (90 días por defecto) |
| `idx_created_at_desc` | `created_at` (DESC) | Estándar | Listado paginado y ordenamiento temporal |
| `idx_origin_created_at` | `origin` (ASC), `created_at` (DESC) | Compuesto | Filtrado rápido por etiqueta de origen (`log_interaction`, `error_discord_bot`, etc.) |
| `idx_source_created_at` | `source` (ASC), `created_at` (DESC) | Compuesto | Filtrado por canal (`discord` / `backoffice`) |
| `idx_decision_created_at` | `decision` (ASC), `created_at` (DESC) | Compuesto | Filtrado por decisión/estado |
| `idx_timeout_risk_created_at` | `timeout_risk` (ASC), `created_at` (DESC) | Compuesto | Filtrado de alertas de riesgo de tiempo de espera |
| `idx_guardrail_created_at` | `guardrail_triggered` (ASC), `created_at` (DESC) | Compuesto | Filtrado por activación de guardrails |

---

## Enums / Catálogo Cerrado

### `TelemetryRecordType`
- `"log"` → colección `telemetry_logs`
- `"error"` → colección `telemetry_errors`

### `TelemetryOrigin` (catálogo cerrado inicial)

| `origin` | `record_type` | Colección | Descripción |
|----------|---------------|-----------|-------------|
| `log_interaction` | `log` | `telemetry_logs` | Turno de interacción usuario ↔ asistente (incluye `no_data_cutoff`, `out_of_domain_cutoff` y guardrails) |
| `log_agent_api` | `log` | `telemetry_logs` | Evento operativo/log de `api-agent` |
| `error_agent_api` | `error` | `telemetry_errors` | Fallo técnico, excepción o timeout originado en `api-agent` |
| `error_discord_bot` | `error` | `telemetry_errors` | Error técnico o excepción reportada por `discord-bot` |
| `error_backoffice` | `error` | `telemetry_errors` | Error técnico o excepción reportada por el Backoffice |

---

## Entity 1: `TelemetrySourceRef` (Embedded Document)

Referencia resumida a un documento o fuente recuperada durante el turno (sin almacenar el texto íntegro de cada fragmento).

| Campo | Tipo | Obligatorio | Reglas de validación | Descripción |
|-------|------|-------------|----------------------|-------------|
| `doc_id` | `str \| None` | No | max 128 chars | Identificador del documento si está disponible |
| `fuente` | `str` | Sí | min 1, max 300 chars | Nombre/origen de la fuente recuperada (manual o CSV) |
| `score` | `float \| None` | No | numérico finito | Puntuación de recuperación (ej. score RRF o similitud) |

---

## Entity 2: `TelemetryRecord` (Documento en `telemetry_logs` o `telemetry_errors`)

Esquema común tipado para ambos tipos de registro; en errores de componente (`error_discord_bot`, `error_backoffice`, `error_agent_api` sin turno LLM), los campos opcionales de RAG/LLM se persisten como `None`/vacíos y se muestran como "No aplica".

| Campo | Tipo | Obligatorio | Reglas / Default | Descripción |
|-------|------|-------------|------------------|-------------|
| `interaction_id` | `str` | Sí | UUID v4 string, único | Identificador único del registro |
| `created_at` | `datetime` | Sí | UTC (`timezone.utc`) | Fecha y hora de registro; base del índice TTL |
| `record_type` | `TelemetryRecordType` | Sí | `"log"` o `"error"` | Categoría física de almacenamiento |
| `origin` | `TelemetryOrigin` | Sí | Catálogo cerrado, coherente con `record_type` | Etiqueta explícita de origen |
| `source` | `Literal["discord", "backoffice"] \| None` | No | default `None` para eventos sin canal | Canal de la interacción cuando aplica |
| `session_key` | `str` | Sí | sanitizado, sin credenciales (`"system"` si no aplica) | Referencia aislada de sesión |
| `user_id_hash` | `str \| None` | No | hex SHA-256 (64 chars) | Identificador de usuario seudonimizado con `HMAC-SHA256` estable |
| `query` | `str` | Sí | sanitizado contra secretos, max `TELEMETRY_MAX_QUERY_CHARS` (8000); mensaje/resumen corto en eventos de sistema | Pregunta enviada por el usuario o resumen del evento |
| `query_truncated` | `bool` | Sí | default `False` | Indica si `query` excedió el límite y fue truncada |
| `response` | `str \| None` | No | sanitizado contra secretos, max `TELEMETRY_MAX_RESPONSE_CHARS` (16000) | Respuesta final del asistente o detalle sanitizado del error |
| `response_truncated` | `bool` | Sí | default `False` | Indica si `response` excedió el límite y fue truncada |
| `intent` | `str` | Sí | default `"rules_query"` (`"system_event"` en errores de componente) | Intención detectada |
| `decision` | `str` | Sí | no vacío | Estado/decisión final (`llm_generated`, `no_data_cutoff`, `out_of_domain_cutoff`, `llm_timeout_fallback`, `system_busy`, `temporary_unavailable`, `cancelled`, `runtime_error`, `component_error`, `component_log`, etc.) |
| `llm_invoked` | `bool` | Sí | default `False` | Si se llegó a invocar inferencia generativa |
| `persistence_available` | `bool` | Sí | default `True` | Estado de la persistencia conversacional |
| `latency_ms` | `float \| None` | No | `>= 0` | Duración total en ms |
| `queue_wait_ms` | `float \| None` | No | `>= 0` | Espera en cola de inferencia (ms) |
| `generation_ms` | `float \| None` | No | `>= 0` | Tiempo de generación LLM (ms) |
| `timeout_risk` | `Literal["ok", "warning", "critical"]` | Sí | default `"ok"` | Nivel de riesgo de tiempo de espera |
| `generation_timeout_budget_ms` | `float \| None` | No | `>= 0` | Presupuesto de generación en ms |
| `queue_timeout_budget_ms` | `float \| None` | No | `>= 0` | Presupuesto de cola en ms |
| `generation_timeout_ratio` | `float \| None` | No | `>= 0` | Proporción consumida del presupuesto de generación |
| `queue_timeout_ratio` | `float \| None` | No | `>= 0` | Proporción consumida del presupuesto de cola |
| `retrieved_count` | `int` | Sí | `>= 0`, default `0` | Número total de fuentes/documentos recuperados |
| `max_score` | `float \| None` | No | numérico finito | Puntuación máxima de recuperación |
| `sources` | `list[TelemetrySourceRef]` | Sí | default `[]` | Fuentes/documentos con sus puntuaciones (sin texto íntegro) |
| `executed_tools` | `list[str]` | Sí | default `[]` | Herramientas o flujos ejecutados |
| `guardrail_triggered` | `bool` | Sí | default `False` | Si se activó un guardrail o filtro |
| `failure_type` | `Literal["security", "content", "structural", "validation", "runtime"] \| None` | No | default `None` | Categoría de fallo |
| `guardrail_layer` | `Literal["input", "tool_guard", "output_verifier", "runtime"] \| None` | No | default `None` | Capa afectada |
| `guardrail_reason` | `str \| None` | No | max 300 chars, sanitizado | Motivo sanitizado del guardrail o fallo |
| `error_code` | `str \| None` | No | max 100 chars | Código técnico de error |

---

## Entity 3: `TelemetryEventIngestRequest` (Ingesta centralizada `POST /telemetry/events` y `POST /admin/telemetry/events`)

| Campo | Tipo | Obligatorio | Reglas de validación | Descripción |
|-------|------|-------------|----------------------|-------------|
| `origin` | `TelemetryOrigin` | Sí | Catálogo cerrado (en `/admin/telemetry/events`, se acepta `error_backoffice` por defecto) | Origen explícito del evento |
| `source` | `Literal["discord", "backoffice"] \| None` | No | Opcional | Canal asociado cuando aplique |
| `session_key` | `str \| None` | No | max 200 chars, sanitizado | Referencia de sesión aislada |
| `user_id` | `str \| None` | No | Se seudonimiza a `user_id_hash` y nunca se persiste crudo | Identificador de usuario (opcional) |
| `message` | `str` | Sí | min 1, max 8000 chars, sanitizado | Descripción o pregunta asociada al evento |
| `detail` | `str \| None` | No | max 16000 chars, sanitizado | Contexto adicional sanitizado (sin secretos) |
| `error_code` | `str \| None` | No | max 100 chars | Código técnico de error |
| `guardrail_layer` | `Literal["input", "tool_guard", "output_verifier", "runtime"] \| None` | No | default `"runtime"` en errores | Capa afectada |
| `failure_type` | `Literal["security", "content", "structural", "validation", "runtime"] \| None` | No | default `"runtime"` en errores | Tipo de fallo |
| `latency_ms` | `float \| None` | No | `>= 0` | Duración asociada si aplica |

---

## Entity 4: `TelemetrySummary` (Response Model — Agregado)

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `total_interactions` | `int` | Total de registros del conjunto analizado (logs + errores según filtros) |
| `log_count` | `int` | Total de registros de la colección `telemetry_logs` incluidos |
| `error_count` | `int` | Total de registros de la colección `telemetry_errors` incluidos |
| `avg_latency_ms` | `float \| None` | Latencia total promedio en ms |
| `p95_latency_ms` | `float \| None` | Percentil 95 de latencia total en ms |
| `error_fallback_count` | `int` | Cantidad de registros en `telemetry_errors` o con decisión en `ERROR_FALLBACK_DECISIONS` |
| `error_fallback_rate` | `float` | Porcentaje (`0.0`–`100.0`) sobre `total_interactions` |
| `guardrail_triggered_count` | `int` | Cantidad de registros con guardrail activado |
| `timeout_risk_counts` | `dict[str, int]` | Conteos para `ok`, `warning`, `critical` |
| `decision_counts` | `dict[str, int]` | Distribución por `decision` |
| `origin_counts` | `dict[str, int]` | Distribución por `origin` (catálogo cerrado) |
| `source_counts` | `dict[str, int]` | Distribución por `source` / canal (`discord`, `backoffice`) |

---

## Entity 5: `TelemetryListItem`, `TelemetryListResponse`, `TelemetryExportReport`, `TelemetrySelectionExportRequest`

- `TelemetryListItem`: añade `record_type` y `origin` (y `source` pasa a ser `TelemetrySource | None`).
- `TelemetryListResponse`: `items`, `total`, `page`, `page_size`, `total_pages`.
- `TelemetryExportReport`: `generated_at`, `scope` (`filtered` | `individual` | `selection`), `filters`, `total_matching`, `exported_count`, `limit_applied`, `truncated`, `summary`, `items`.
- `TelemetrySelectionExportRequest`: `{ format: "csv" | "json" | "md", interaction_ids: list[str] }`.

---

## Configuration Variables (`.env` / `Settings`)

| Variable | Default | Validación | Propósito |
|----------|---------|------------|-----------|
| `MONGODB_TELEMETRY_DB` | `dmai_telemetry` | no vacío; distinto de `MONGODB_AGENT_DB` y `MONGODB_DISCORD_DB` | Base de datos lógica separada para telemetría |
| `TELEMETRY_ENABLED` | `true` | bool | Activa/desactiva la captura en MongoDB |
| `TELEMETRY_RETENTION_DAYS` | `90` | int `>= 1` | Días de retención del índice TTL en `telemetry_logs` y `telemetry_errors` |
| `TELEMETRY_MAX_QUERY_CHARS` | `8000` | int `>= 200` | Límite máximo de caracteres almacenados en `query` |
| `TELEMETRY_MAX_RESPONSE_CHARS` | `16000` | int `>= 200` | Límite máximo de caracteres almacenados en `response` |
| `TELEMETRY_WRITE_TIMEOUT_SECONDS` | `3.0` | float `> 0.0` | Timeout máximo por escritura asíncrona no bloqueante |
| `TELEMETRY_EXPORT_MAX_RECORDS` | `5000` | int `>= 1` | Límite máximo de registros por descarga de logs (`CSV`/`JSON`) |
| `TELEMETRY_REPORT_MAX_RECORDS` | `500` | int `>= 1` | Límite máximo de registros seleccionados por reporte profesional (`.md`) |
| `TELEMETRY_HASH_SALT` | `None` (opcional) | string opcional | Salt dedicado para `HMAC-SHA256` de `user_id_hash` |
