# Quickstart Validation Guide: Telemetría en Backoffice e Informes LLM

**Feature**: `011-telemetry-backoffice-reports` | **Date**: 2026-12-25

## Prerequisites

- Entorno Python gestionado con `uv` en `agent/` y `discord/`.
- Node.js 20+ y dependencias instaladas en `backoffice/`.
- Variables de entorno configuradas en `.env` (sin secretos en el repositorio): `MONGO_URI`, `MONGODB_AGENT_DB`, `MONGODB_DISCORD_DB`, `MONGODB_TELEMETRY_DB=dmai_telemetry`, `QDRANT_URI`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `JWT_SECRET`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, `AGENT_SERVICE_TOKEN`.
- Opcionales de telemetría (valores por defecto seguros):
  - `TELEMETRY_ENABLED=true`
  - `TELEMETRY_RETENTION_DAYS=90`
  - `TELEMETRY_MAX_QUERY_CHARS=8000`
  - `TELEMETRY_MAX_RESPONSE_CHARS=16000`
  - `TELEMETRY_WRITE_TIMEOUT_SECONDS=3.0`
  - `TELEMETRY_EXPORT_MAX_RECORDS=5000`
  - `TELEMETRY_REPORT_MAX_RECORDS=500`
  - `TELEMETRY_HASH_SALT=<salt-aleatorio-opcional>`

## 1. Automated Tests (Unit & Integration)

### Backend (`agent/`)

```powershell
Set-Location D:\Github\DMAI\agent
uv run pytest tests/unit/test_telemetry_pipeline.py tests/integration/test_admin_telemetry_api.py tests/integration/test_telemetry_ingest_api.py -v
```

**Expected outcome**:
- Validación anti-colisión de `MONGODB_TELEMETRY_DB` frente a `MONGODB_AGENT_DB` y `MONGODB_DISCORD_DB`.
- Enrutamiento físico estricto en `dmai_telemetry`: interacciones normales y controles (`no_data_cutoff`, `out_of_domain_cutoff`, guardrails) se persisten exclusivamente en `telemetry_logs`; fallos técnicos, excepciones y timeouts se persisten exclusivamente en `telemetry_errors`.
- Validación estricta del catálogo cerrado de `origin` (`log_interaction`, `log_agent_api`, `error_agent_api`, `error_discord_bot`, `error_backoffice`); rechazo `422` ante orígenes desconocidos o incoherentes.
- Ingesta centralizada: `POST /telemetry/events` exige `AGENT_SERVICE_TOKEN`; `POST /admin/telemetry/events` exige sesión admin JWT.
- Lectura unificada en `GET /admin/telemetry`, `GET /admin/telemetry/summary` y `GET/POST /admin/telemetry/export` con filtros `record_type` (`all`/`log`/`error`) y `origin`, incluyendo asimetría (una colección vacía y la otra con datos).
- Redacción de secretos, seudonimización `HMAC-SHA256`, truncado seguro, tolerancia a fallos de MongoDB y protección contra inyección CSV/Markdown.

### Discord Bot (`discord/`)

```powershell
Set-Location D:\Github\DMAI\discord
uv run pytest tests/unit/test_agent_client_telemetry.py -v
```

**Expected outcome**:
- `report_error(...)` envía eventos con `origin="error_discord_bot"` a `POST /telemetry/events` y nunca propaga excepciones si `api-agent` no está disponible.

### Frontend (`backoffice/`)

```powershell
Set-Location D:\Github\DMAI\backoffice
npm test
npm run build
```

**Expected outcome**:
- Pruebas `vitest` en verde para KPIs `Logs` vs `Errores`, filtros **Tipo** y **Origen**, badges en tabla, selección persistente entre páginas, página única de detalle (`/telemetry/:interactionId`) tanto para `log` como para `error`, estado `404` y descargas `JSON`/`CSV`/`.md`.
- `tsc -b && vite build` finaliza sin errores.

## 2. End-to-End Manual Validation

1. Iniciar `api-agent`, `discord-bot` y `backoffice-web` con la configuración local.
2. En MongoDB (`dmai-db`), verificar que existe la base de datos separada **`dmai_telemetry`** con las colecciones **`telemetry_logs`** y **`telemetry_errors`** (y que `dmai_agent` y `dmai_discord` no reciben registros de telemetría).
3. Autenticarse en el Backoffice (`/login`) y generar desde **Chat de pruebas**:
   - Una consulta válida (queda en `telemetry_logs` con `origin="log_interaction"`).
   - Una consulta fuera de dominio (queda en `telemetry_logs` con `origin="log_interaction"`).
   - Un fallo/timeout simulado o error reportado (queda únicamente en `telemetry_errors` con `origin="error_agent_api"`).
4. Emitir un evento de prueba a `POST /telemetry/events` con `origin="error_discord_bot"` usando `AGENT_SERVICE_TOKEN` y confirmar que se persiste en `telemetry_errors`. Intentar un `origin` fuera de catálogo y confirmar `422 Unprocessable Entity`.
5. En **Telemetría** (`/telemetry`):
   - Verificar resumen con desglose `Logs` vs `Errores` y distribución por `origin`.
   - Probar filtros combinados `Tipo = Errores` + `Origen = error_discord_bot` y `Tipo = Logs` + `Origen = log_interaction`.
   - Abrir un registro en `/telemetry/:interactionId` (página única, sin drawer ni blur), descargar `JSON`, `CSV` y `.md`, y volver atrás conservando filtros y página.
   - Seleccionar varios registros de distintas páginas (mezclando logs y errores), exportar `CSV`/`JSON` y generar reporte profesional `.md`, comprobando que ambos contienen exactamente la selección y el resumen ejecutivo coincide con ese subconjunto.

## Reference Artifacts

- Plan técnico: [plan.md](plan.md)
- Data model & indexes: [data-model.md](data-model.md)
- OpenAPI contract: [contracts/telemetry-api.yaml](contracts/telemetry-api.yaml)
- Architecture decisions: [research.md](research.md)
