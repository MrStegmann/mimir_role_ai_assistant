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
  - `TELEMETRY_REPORT_MAX_RECORDS=500`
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
  - Exportación `CSV` (protección contra inyección de fórmulas) y `JSON` por filtros (`GET /admin/telemetry/export`), respeto de `TELEMETRY_EXPORT_MAX_RECORDS` y `404` cuando no hay coincidencias.
  - Exportación individual (`GET /admin/telemetry/{interaction_id}/export?format=csv|json|md`) y `404` para IDs inexistentes.
  - Exportación y reporte profesional por selección manual (`POST /admin/telemetry/export` con `format: csv|json|md` e `interaction_ids`), verificando que los KPIs del reporte `.md` coinciden exactamente con el subconjunto seleccionado y que se respeta `TELEMETRY_REPORT_MAX_RECORDS`.

### Frontend (`backoffice/`)

```powershell
Set-Location D:\Github\DMAI\backoffice
npm test
npm run build
```

**Expected outcome**:
- Pruebas `vitest` en verde para:
  - Navegación **Telemetría**, renderizado de KPIs, filtros combinados, validación de fechas y estado vacío.
  - Selección individual y de página actual persistente al cambiar de página, reinicio al cambiar filtros, barra contextual con contador y limpieza de selección.
  - Navegación a página única de detalle (`/telemetry/:interactionId`, sin drawer ni blur), estado `404` / registro no encontrado, copia rápida, descargas individuales (`JSON`, `CSV`, `.md`) y botón **Volver atrás** conservando filtros y página.
- `tsc -b && vite build` finaliza sin errores de tipos ni de empaquetado.

## 2. End-to-End Manual Validation

1. Iniciar `api-agent` y `backoffice-web` con la configuración local habitual (o `docker compose up -d`).
2. Autenticarse en el Backoffice (`/login`).
3. Ir a **Chat de pruebas** y enviar:
   - Una consulta de reglas válida.
   - Una consulta fuera de dominio (p. ej., clima o receta).
   - Una consulta que incluya un patrón ficticio de credencial (`mongodb://fakeuser:fakepass@example.invalid/db`).
4. Navegar a **Telemetría** (`/telemetry`):
   - Verificar KPIs resumen, filtrar por origen `backoffice` y por rango de fechas, y comprobar rango invertido (`desde > hasta`).
   - Cambiar de página manteniendo una selección marcada en la página 1 y verificar que el contador total se conserva.
   - Pulsar **Exportar logs seleccionados** (`CSV`/`JSON`) y **Generar reporte profesional** (`.md`); verificar que ambos contienen exactamente los registros seleccionados y que el resumen ejecutivo del `.md` refleja solo ese subconjunto.
   - Cambiar un filtro activo y confirmar que la selección se reinicia.
5. Abrir una interacción en la tabla:
   - Confirmar que se navega a la página única `/telemetry/:interactionId` (sin panel lateral ni desenfoque de fondo).
   - Verificar redacción del patrón ficticio de credencial, metadatos completos y opciones de copia.
   - Descargar logs individuales (`JSON`, `CSV`) y reporte profesional (`.md`) desde esa página.
   - Pulsar **Volver atrás** y confirmar que se conservan los filtros y la página previos.
6. Navegar manualmente a `/telemetry/id-inexistente-999`:
   - Confirmar estado claro de registro no encontrado con enlace para volver al listado.
7. Intentar acceder a `GET /admin/telemetry` sin cookie de sesión:
   - Verificar respuesta `401 Unauthorized`.

## Reference Artifacts

- Data model & indexes: [data-model.md](data-model.md)
- OpenAPI contract: [contracts/telemetry-api.yaml](contracts/telemetry-api.yaml)
- Architecture decisions: [research.md](research.md)
