# Research: Backoffice Web de Administración y Chat (`004-backoffice-admin-chat`)

**Date**: 2026-11-27 | **Branch**: `004-backoffice-admin-chat`

## 1. Autenticación de Administrador Único con Cookie `HttpOnly` y Credenciales en MongoDB vía URI

- **Decision**: Implementar autenticación con JWT (`PyJWT`) almacenado en una cookie `HttpOnly` (`dmai_admin_session`) con `SameSite=Lax`, expiración configurable (`JWT_EXPIRE_MINUTES`), y contraseña verificada mediante `pwdlib[bcrypt]` contra la colección `users` de **MongoDB conectada siempre por URI** (`MONGO_URI` y `MONGODB_DB`). Al iniciar `api-agent`, si `ADMIN_USERNAME` y `ADMIN_PASSWORD_HASH` están configurados en `.env`, se sincroniza mediante `upsert` la cuenta única en MongoDB `users` (con índice único `uq_admin_username`), nunca almacenando contraseñas en texto plano ni utilizando TinyDB.
- **Rationale**: Cumple con los Principios III y IV de la Constitución v2.0.0 (`PyJWT` + `pwdlib[bcrypt]`, eliminación de TinyDB y persistencia de credenciales en MongoDB por URI), con FR-001/FR-002 (cero contraseñas en texto plano, cookie `HttpOnly` automática en navegador) y evita almacenar tokens en `localStorage`/`sessionStorage` vulnerables a XSS.
- **Alternatives considered**:
  - *Tabla `users` en TinyDB local*: Descartado y eliminado por la Constitución v2.0.0; requería archivos JSON locales en disco y bloqueos por proceso.
  - *Bearer token en `localStorage`*: Descartado por menor seguridad frente a XSS.

## 2. Proxy Reverso Same-Origin para Cookies `HttpOnly` (Vite Dev & Nginx Prod)

- **Decision**: En desarrollo local (`vite.config.ts`), configurar `server.proxy` para `/admin` → `http://localhost:8000`. En producción Docker (`backoffice-web`), servir el bundle estático con Nginx y hacer proxy de `/admin` → `http://api-agent:8000`. Adicionalmente, habilitar `CORSMiddleware` en FastAPI con `allow_credentials=True` y orígenes configurables (`BACKOFFICE_CORS_ORIGINS`).
- **Rationale**: Al servir frontend y API bajo el mismo origen aparente, el navegador adjunta automáticamente la cookie `HttpOnly` en todas las peticiones (`credentials: "include"`) sin bloqueos por `SameSite` ni prefijos cross-origin, y permite usar `COOKIE_SECURE=false` en desarrollo HTTP local y `COOKIE_SECURE=true` detrás de TLS en producción.
- **Alternatives considered**:
  - *Peticiones directas cross-origin al puerto 8000*: Requiere configuración estricta de CORS y `SameSite=None; Secure`, lo cual falla en HTTP local.

## 3. Gestión de Archivos del Manual (`.md`, `.txt`, `.csv`) con Qdrant y MongoDB por URI

- **Decision**:
  - Soportar `DocumentRecord.file_type` con `Literal["md", "txt", "csv"]` en `agent/src/dmai_agent/rag/schemas.py` y en el pipeline de chunking (`chunk_markdown_file` con respaldo por párrafos para `.txt` y documentos sin encabezados `#`).
  - Montar `./docs/manual:/app/docs/manual` en modo lectura/escritura en `docker-compose.yml` para que `api-agent` pueda crear, editar y eliminar archivos físicos en `MANUAL_DIR`.
  - Sanitizar nombres de archivo usando `Path(filename).name`, rechazando rutas relativas (`..`), caracteres nulos o nombres vacíos, derivando `doc_id = normalize_doc_id(sanitized_name)`. Si ya existe el archivo físico o el `doc_id` en la colección `documents` de MongoDB (`MONGO_URI`), devolver `409 Conflict`.
- **Rationale**: Reutiliza `CorpusSyncService.reindex_document` y `CorpusSyncService.delete_document` sincronizando Qdrant (`QDRANT_URI`) y MongoDB (`MONGO_URI`), garantizando limpieza previa de puntos en Qdrant por `doc_id` (cero duplicados) y registro atómico de errores en MongoDB `documents`.
- **Alternatives considered**:
  - *Sobrescribir en subida*: Descartado en la clarificación; se exige rechazar duplicados con `409 Conflict` y editar mediante el editor web (`PUT /admin/documents/{doc_id}`).

## 4. Persistencia de Sesiones de Chat Admin y Metadatos de Depuración en MongoDB vía URI

- **Decision**: Implementar `AdminStore` sobre **MongoDB conectado siempre por URI** (`motor` async vía `MONGO_URI` y `MONGODB_DB`) gestionando las colecciones `users`, `sessions` y `messages` con índices únicos (`uq_admin_username`, `uq_admin_session_id`, `uq_admin_message_id`) e índice de consulta por `session_id`, ejecutando las consultas a través de `runtime.workflow.ainvoke(session_key=f"admin:{session_id}", query=query)` sobre el modelo ultraligero fijo `Qwen/Qwen2.5-0.5B-Instruct`.
- **Rationale**: Elimina definitivamente TinyDB y `asyncio.Lock` sobre archivos JSON locales, reutiliza la conexión asíncrona `motor` a MongoDB ya presente en `api-agent` y conserva en la colección `messages` los fragmentos recuperados (`retrieved_chunks`), puntuaciones (`max_score`), `sources` y `decision` para el inspector desplegable de depuración (FR-011, FR-012).
- **Alternatives considered**:
  - *Mantener TinyDB separado para `sessions` y `messages`*: Prohibido por la Constitución v2.0.0; duplicaba motores de persistencia y volúmenes de disco innecesarios.

## 5. Stack Frontend del Backoffice (`backoffice-web`)

- **Decision**: React 18 + TypeScript + Vite + Tailwind CSS + `lucide-react` + `@tanstack/react-query` + `react-router-dom` + `react-markdown` + `@uiw/react-codemirror` (`@codemirror/lang-markdown`).
- **Rationale**: Alineado 100% con el Principio III y la sección Technology Stack de la Constitución v2.0.0. `@uiw/react-codemirror` ofrece resaltado Markdown/texto plano ligero, detección directa de cambios (`isDirty`) para advertencias antes de salir del editor, y se combina con `react-markdown` para la vista previa dividida o por pestañas.
- **Alternatives considered**:
  - *`<textarea>` simple*: Menor ergonomía para edición de manuales extensos con tablas Markdown.
