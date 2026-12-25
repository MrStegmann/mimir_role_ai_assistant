# Research: Sección de Telemetría en Backoffice y Pipeline de Registro de Interacciones LLM

**Feature**: `011-telemetry-backoffice-reports` | **Date**: 2026-12-25

## Decisions

### 1. Base de datos lógica separada `dmai_telemetry` (reutilizando `AsyncIOMotorClient`)
- **Decision**: Configurar `MONGODB_TELEMETRY_DB` (default `dmai_telemetry`) en `agent/src/dmai_agent/config.py`, siguiendo la convención canónica `dmai_xxxx` junto a `dmai_agent` y `dmai_discord`. Extender `_validate_mongodb_domain_separation` para garantizar que las tres variables apunten a bases de datos distintas cuando estén presentes. `TelemetryStore` reutiliza el mismo `AsyncIOMotorClient` y `WriteSerializer` de `AgentRuntime`, pero selecciona `client[settings.mongodb_telemetry_db]`.
- **Rationale**: Aísla el dominio de observabilidad/auditoría de los datos de negocio (`dmai_agent`, `dmai_discord`) sin añadir pools de conexión ni infraestructura nueva. Cumple FR-016 y SC-008.
- **Alternatives considered**:
  - Mantener `interaction_telemetry` en `dmai_agent`: descartado explícitamente en las clarificaciones de la sesión 2026-12-25.
  - Usar un segundo `MONGO_TELEMETRY_URI` obligatorio: innecesario porque `dmai_telemetry` vive en el mismo cluster `dmai-db` (se mantiene el mismo `MONGO_URI`).

### 2. Separación física en dos colecciones (`telemetry_logs` y `telemetry_errors`)
- **Decision**: Dentro de `dmai_telemetry` crear dos colecciones estrictamente separadas con idénticos índices TTL (`expireAfterSeconds = TELEMETRY_RETENTION_DAYS * 86400`, default `90` días) e índices compuestos:
  - `telemetry_logs`: interacciones normales, controles de dominio/calidad (`fuera_de_dominio`, `no_encontrado`, guardrails) y logs operativos de `api-agent`.
  - `telemetry_errors`: **exclusivamente** fallos técnicos, excepciones y timeouts (`llm_timeout_fallback`, `system_busy`, `temporary_unavailable`, `cancelled`, `runtime_error` y errores reportados por `api-agent`, `discord-bot` o `backoffice`).
- **Rationale**: Evita duplicar registros y garantiza que un error técnico nunca se mezcle con un log operativo ni viceversa (FR-017, SC-008). Las consultas unificadas (`record_type="all"`) se realizan exclusivamente en lectura.
- **Alternatives considered**:
  - Una sola colección con un campo `level`/`type`: descartado explícitamente por la sesión 2026-12-25.
  - Duplicar las interacciones con timeout en ambas colecciones: descartado (Opción A en `spec.md`).

### 3. Catálogo cerrado de `origin` y coherencia estricta con la colección de destino
- **Decision**: Definir dos enums `Literal` estrictos en Pydantic v2 (`schemas.py`):
  - `TelemetryRecordType = Literal["log", "error"]`
  - `TelemetryOrigin = Literal["log_interaction", "log_agent_api", "error_agent_api", "error_discord_bot", "error_backoffice"]`
  - Mapa canónico `ORIGIN_TO_RECORD_TYPE`:
    - `log_interaction` → `"log"` (`telemetry_logs`)
    - `log_agent_api` → `"log"` (`telemetry_logs`)
    - `error_agent_api` → `"error"` (`telemetry_errors`)
    - `error_discord_bot` → `"error"` (`telemetry_errors`)
    - `error_backoffice` → `"error"` (`telemetry_errors`)
  - Regla de enrutamiento para turnos de interacción: si `decision` está en `ERROR_FALLBACK_DECISIONS` (`llm_timeout_fallback`, `system_busy`, `temporary_unavailable`, `cancelled`, `runtime_error`), el registro se clasifica como `record_type="error"` y `origin="error_agent_api"` y se inserta exclusivamente en `telemetry_errors`. En cualquier otro caso (incluyendo `no_data_cutoff`, `out_of_domain_cutoff` y guardrails), se clasifica como `record_type="log"` y `origin="log_interaction"` y se inserta exclusivamente en `telemetry_logs`.
- **Rationale**: Cumple FR-017 y FR-018, garantiza filtros limpios en el Backoffice y elimina errores de clasificación en tiempo de escritura.
- **Alternatives considered**:
  - Etiquetas libres `<tipo>_<componente>`: descartado en `spec.md` (Opción A).

### 4. Escritura centralizada en `api-agent` para `discord-bot` y `backoffice`
- **Decision**:
  - Exponer `POST /telemetry/events` en `api-agent` (router `telemetry_ingest.py`), autenticado con `AGENT_SERVICE_TOKEN` (mismo mecanismo que `POST /agent/query`), para que `discord-bot` remita `error_discord_bot` (y cualquier futuro evento autorizado).
  - Exponer `POST /admin/telemetry/events` en `admin_telemetry.py`, autenticado con cookie `dmai_admin_session` (`Depends(get_current_admin)`), para que el Backoffice remita `error_backoffice`.
  - Ambos endpoints validan el catálogo cerrado, sanitizan texto con `sanitize_log_text`, seudonimizan `user_id` con `HMAC-SHA256`, truncan campos y encolan la escritura de forma no bloqueante (`202 Accepted`).
  - Los clientes (`discord/src/dmai_discord/agent_client.py` y `backoffice/src/api/telemetry.ts`) usan envíos fire-and-forget con timeout corto y descarte silencioso de fallos para no degradar la experiencia de usuario.
- **Rationale**: Centraliza permisos de MongoDB, sanitización y validación en `api-agent` como único escritor de `dmai_telemetry` (FR-016, Opción A en `spec.md`).
- **Alternatives considered**:
  - Permitir que `discord-bot` escriba directamente en `dmai_telemetry`: descartado por duplicar lógica de sanitización y ampliar superficie de permisos DB.

### 5. Lectura unificada en `TelemetryStore` con paginación y agregación precisas
- **Decision**:
  - Cuando `record_type="log"`, consultar únicamente `telemetry_logs`.
  - Cuando `record_type="error"`, consultar únicamente `telemetry_errors`.
  - Cuando `record_type="all"` y `origin` está presente, deducir la colección exacta vía `ORIGIN_TO_RECORD_TYPE[origin]` y consultar solo esa colección.
  - Cuando `record_type="all"` y `origin` es `None`, consultar ambas colecciones en paralelo (`asyncio.gather`):
    - **Listado paginado**: `total = total_logs + total_errors`; recuperar `top (skip + page_size)` de cada colección ordenados por `created_at DESC`, fusionar en memoria, ordenar por `(created_at DESC, interaction_id ASC)` y rebanar `[skip : skip + page_size]`. (Para volúmenes típicos de Backoffice ≤ 10.000 registros y páginas pequeñas, es exacto, simple y muy rápido con índice `idx_created_at_desc`.)
    - **Resumen agregado**: calcular conteos/latencias/distribuciones sobre `telemetry_logs` y `telemetry_errors` y combinar `log_count`, `error_count`, `origin_counts`, `decision_counts`, `source_counts`, `timeout_risk_counts`, `avg_latency_ms` y `p95_latency_ms`.
    - **Detalle por ID / Exportación individual**: buscar primero en `telemetry_logs` y si no existe en `telemetry_errors`.
    - **Exportación por selección (`POST /admin/telemetry/export`)**: buscar IDs deduplicados en ambas colecciones y combinar sin duplicados antes de calcular `compute_summary_from_records(...)`.
- **Rationale**: Evita `$unionWith` (dependiente de versión de MongoDB y más difícil de simular en pruebas) manteniendo compatibilidad total, manejo natural de colecciones asimétricas (una vacía y otra con datos) y `< 2 s` para 10.000 registros (SC-004).
- **Alternatives considered**:
  - Pipeline `$unionWith` en MongoDB: menos portable para dobles de prueba en memoria y requiere MongoDB 4.4+ con restricciones en índices.

### 6. Pipeline no bloqueante, exportación en tres alcances y reporte `.md`
- **Decision**: Se mantienen las decisiones de diseño ya implementadas y validadas:
  - `TelemetryPipeline` con cola `asyncio` y timeout `TELEMETRY_WRITE_TIMEOUT_SECONDS` (`3.0s`), `sanitize_log_text`, truncado (`8000` / `16000`), y `HMAC-SHA256` para `user_id_hash`.
  - Exportaciones `CSV` (protección contra inyección de fórmulas) y `JSON` en tres alcances: filtros activos (`GET /admin/telemetry/export`, límite `5000`), individual (`GET /admin/telemetry/{id}/export`) y selección manual (`POST /admin/telemetry/export`).
  - Reporte profesional Markdown (`.md`) con tablas y resumen ejecutivo recalculado exclusivamente sobre el conjunto seleccionado (`TELEMETRY_REPORT_MAX_RECORDS`, default `500`), ahora enriquecido con `record_type`, `origin`, desglose `logs` vs `errores` y soporte limpio para errores sin campos RAG/LLM.
- **Rationale**: Cumple FR-003, FR-004, FR-005, FR-010, FR-011, FR-014, SC-002, SC-005 y SC-007.

### 7. Página única de detalle (`/telemetry/:interactionId`) y selección persistente entre páginas
- **Decision**: Se mantiene `TelemetryDetailPage.tsx` (sin drawer ni blur) con URL search params para conservar filtros/página al volver atrás, `404` limpio y descargas individuales `JSON`/`CSV`/`.md`. Se mantiene `Set<string>` en `TelemetryPage.tsx` para selección persistente entre páginas y reinicio al cambiar filtros. Se añaden filtros de **Tipo** (`all` / `log` / `error`) y **Origen** (catálogo cerrado filtrado coherentemente por `Tipo`), además de indicadores `Logs` vs `Errores`.
- **Rationale**: Cumple FR-007, FR-008, FR-009, FR-013 y FR-015.

## Unresolved Clarifications

Ninguna. Todas las decisiones de diseño de las sesiones 2026-12-24 y 2026-12-25 están resueltas.
