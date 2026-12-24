# Quickstart Validation Guide: Telemetría en Backoffice e Informes LLM

**Feature**: `011-telemetry-backoffice-reports` | **Date**: 2026-12-24

## Prerequisites

- Entorno Python gestionado con `uv` en `agent/`.
- Node.js 20+ y dependencias instaladas en `backoffice/`.
- Variables de entorno configuradas en `.env` (sin secretos en el repositorio): `MONGO_URI`, `MONGODB_DB`, `QDRANT_URI`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `JWT_SECRET`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, `AGENT_SERVICE_TOKEN`.
- Opcionales de telemetría (con valores por defecto seguros):
  - `TELEMETRY_ENABLED=true`
  - `TELEMETRY_RETENTION_DAYS=90`
  - `TELEMETRY_MAX_QUERY_CHARS=8000`
  - `TELEMETRY_MAX_RESPONSE_CHARS=16000`
  - `TELEMETRY_WRITE_TIMEOUT_SECONDS=3.0`
  - `TELEMETRY_EXPORT_MAX_RECORDS=5000`
  - `TELEMETRY_HASH_SALT=<salt-aleatorio-opcional>`

## 1. Automated Tests (Unit & Integration)

### Backend (`agent/`)

```powershell
Set-Location D:\Github\DMAI\agent
uv run pytest tests/unit/test_telemetry_pipeline.py tests/integration/test_admin_telemetry_api.py -v
```

**Expected outcome**:
- Todos los tests pasan:
  - Captura no bloqueante tras `POST /agent/query` y `POST /admin/sessions/{session_id}/chat`.
  - Redacción de secretos en `query` y `response` antes de persistir en MongoDB.
  - Seudonimización de `user_id` mediante `HMAC-SHA256` estable (sin almacenar ID real).
  - Truncado seguro con banderas `query_truncated` / `response_truncated`.
  - Fallos inducidos de MongoDB no alteran ni bloquean la respuesta al usuario.
  - Endpoints `/admin/telemetry*` rechazan peticiones sin cookie JWT válida con `401 Unauthorized`.
  - Filtros combinados, validación de rango de fechas invertido (`422`), resumen agregado (`avg_latency_ms`, `p95_latency_ms`, tasas y distribuciones), paginación y detalle completo.
  - Exportación `CSV` (protección contra inyección de fórmulas) y `JSON` (con metadatos y `summary`), respeto de `TELEMETRY_EXPORT_MAX_RECORDS` y `404` cuando no hay coincidencias.

### Frontend (`backoffice/`)

```powershell
Set-Location D:\Github\DMAI\backoffice
npm test
npm run build
```

**Expected outcome**:
- Pruebas `vitest` en verde para navegación **Telemetría**, renderizado de KPIs, filtros combinados, validación de fechas, estado vacío, drawer de detalle con pregunta/respuesta completa y acciones de exportación CSV/JSON.
- `tsc -b && vite build` finaliza sin errores de tipos ni de empaquetado.

## 2. End-to-End Manual Validation

1. Iniciar `api-agent` y `backoffice-web` con la configuración local habitual (o `docker compose up -d`).
2. Autenticarse en el Backoffice (`/login`).
3. Ir a **Chat de pruebas** y enviar:
   - Una consulta de reglas válida.
   - Una consulta fuera de dominio (p. ej., clima o receta).
   - Una consulta que incluya un patrón ficticio de credencial (`mongodb://fakeuser:fakepass@example.invalid/db`).
4. Navegar a la nueva sección **Telemetría** (`/telemetry`):
   - Verificar que las tarjetas resumen reflejan las interacciones recientes (total, latencia media, p95, tasa de incidencias, distribución por decisión y origen).
   - Filtrar por origen `backoffice` y por rango de fechas; comprobar actualización de KPIs y tabla.
   - Probar un rango invertido (`desde > hasta`) y verificar mensaje de validación sin enviar petición inválida.
   - Abrir el detalle de la consulta con el patrón ficticio de credencial y confirmar que aparece redactado (`[REDACTED_URI]` / `[REDACTED_MONGO_URI]`) y que los metadatos técnicos (latencias, fuentes/scores, herramientas/flujos y guardrails) se muestran correctamente.
5. Descargar un informe **CSV** y un informe **JSON**:
   - Confirmar que los archivos contienen exactamente los registros filtrados y que el CSV escapa de forma segura cualquier celda que comience con `=`, `+`, `-` o `@`.
6. Intentar acceder a `GET /admin/telemetry` sin cookie de sesión:
   - Verificar respuesta `401 Unauthorized`.

## Reference Artifacts

- Data model & indexes: [data-model.md](data-model.md)
- OpenAPI contract: [contracts/telemetry-api.yaml](contracts/telemetry-api.yaml)
- Architecture decisions: [research.md](research.md)
