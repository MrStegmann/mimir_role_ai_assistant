# Data Model: Backoffice Web de Administración y Chat (`004-backoffice-admin-chat`)

**Date**: 2026-11-27 | **Storage**: MongoDB siempre por URI (`MONGO_URI` / `MONGODB_DB` vía `motor`) + Sistema de archivos (`MANUAL_DIR`) + Qdrant siempre por URI (`QDRANT_URI`)

## 1. Entidades en MongoDB (`MONGODB_DB`)

Todas las entidades administrativas se persisten en la base de datos MongoDB conectada mediante `MONGO_URI` (`motor` asíncrono), eliminando por completo TinyDB y cualquier archivo JSON local.

### 1.1 Colección `users` — `AdminUser`
Cuenta única de administrador cuyas credenciales de autenticación se almacenan y verifican en MongoDB (sincronizada al iniciar `api-agent` desde `ADMIN_USERNAME` y `ADMIN_PASSWORD_HASH` cuando se configuran en `.env`).

| Campo | Tipo | Restricciones | Descripción |
|-------|------|---------------|-------------|
| `username` | `str` | Requerido, no vacío, índice único `uq_admin_username` | Nombre de usuario del administrador único |
| `password_hash` | `str` | Requerido, hash bcrypt (`pwdlib[bcrypt]`) | Hash seguro; nunca se almacena ni expone en texto plano |
| `updated_at` | `datetime` | UTC ISO-8601 | Última sincronización o actualización de credenciales |

### 1.2 Colección `documents` — `DocumentRecord`
Registro de metadatos y estado de sincronización de cada archivo del manual en `agent/src/dmai_agent/rag/schemas.py`.

| Campo | Tipo | Restricciones | Descripción |
|-------|------|---------------|-------------|
| `doc_id` | `str` | `^[a-z0-9_]+$`, índice único `uq_doc_id` | Identificador normalizado derivado del nombre sanitizado sin extensión |
| `filename` | `str` | No vacío, único | Nombre del archivo sanitizado en `MANUAL_DIR` (p. ej. `reglas_combate.md`) |
| `file_type` | `Literal["md", "txt", "csv"]` | Valores permitidos | Extensión del archivo |
| `status` | `Literal["indexed", "error"]` | Valores permitidos | Estado actual de sincronización con Qdrant vía `QDRANT_URI` |
| `chunk_count` | `int` | `>= 0` | Cantidad de fragmentos indexados en Qdrant |
| `updated_at` | `datetime` | UTC ISO-8601 | Fecha de última modificación / sincronización |
| `error_message` | `str \| None` | Opcional | Detalle del error si `status == "error"` |

**Transiciones de estado**:
- `Subida válida / Edición guardada` → ejecuta `CorpusSyncService.reindex_document()`:
  - Éxito → `status = "indexed"`, `chunk_count = N`, `error_message = None` en MongoDB `documents`.
  - Fallo en Qdrant/embedding → `status = "error"`, `error_message = <detalle>` en MongoDB `documents` (archivo físico permanece intacto y metadatos anteriores no se corrompen).
- `Eliminación confirmada` → `CorpusSyncService.delete_document(doc_id)` + borrado físico en `MANUAL_DIR` → documento eliminado de MongoDB `documents` y 0 puntos en Qdrant.

### 1.3 Colección `sessions` — `AdminSession`
Sesión de chat de pruebas en el Backoffice.

| Campo | Tipo | Restricciones | Descripción |
|-------|------|---------------|-------------|
| `session_id` | `str` | UUIDv4 / slug `^[A-Za-z0-9_-]+$`, índice único `uq_admin_session_id` | Identificador único; se mapea a `admin:{session_id}` en `AgentWorkflow` |
| `title` | `str` | 1..120 chars tras `.strip()`, por defecto `"Nueva sesión"` | Título editable desde el menú contextual `...` |
| `created_at` | `datetime` | UTC ISO-8601 | Fecha de creación |
| `updated_at` | `datetime` | UTC ISO-8601, índice descendente | Última actividad o renombrado (ordena la barra lateral descendente) |

### 1.4 Colección `messages` — `AdminChatMessage`
Historial ordenado de mensajes de cada sesión administrativa en MongoDB, incluyendo metadatos de depuración RAG.

| Campo | Tipo | Restricciones | Descripción |
|-------|------|---------------|-------------|
| `message_id` | `str` | UUIDv4, índice único `uq_admin_message_id` | Identificador del mensaje |
| `session_id` | `str` | Índice `idx_admin_msg_session` (FK lógica a `AdminSession.session_id`) | Sesión propietaria |
| `role` | `Literal["user", "assistant"]` | Valores permitidos | Emisor del mensaje |
| `content` | `str` | No vacío | Texto de consulta o respuesta formateada en Markdown |
| `created_at` | `datetime` | UTC ISO-8601 | Marca temporal |
| `debug` | `ChatDebugMetadata \| None` | Solo en `role == "assistant"` | Metadatos opcionales desplegables en la UI |

#### Objeto embebido `ChatDebugMetadata`

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `intent` | `IntentType` | Intención clasificada (`greeting_help`, `out_of_domain`, `character_creation`, `rules_query`) |
| `decision` | `DecisionType` | Decisión del grafo (`help_template`, `out_of_domain_cutoff`, `no_data_cutoff`, `llm_generated`, `sheet_action`) |
| `llm_invoked` | `bool` | Si el modelo ultraligero `Qwen/Qwen2.5-0.5B-Instruct` fue invocado o hubo corte determinista |
| `max_score` | `float \| None` | Puntuación máxima de Qdrant |
| `sources` | `list[str]` | Lista de fuentes citadas |
| `retrieved_chunks` | `list[RetrievedChunkDebug]` | Fragmentos recuperados con `chunk_id`, `fuente`, `score` y `text` |

## 2. Entidad Efímera de Autenticación (JWT Cookie)

- **Nombre de cookie**: `dmai_admin_session` (`HttpOnly=True`, `SameSite="lax"`, `Secure=COOKIE_SECURE`, `Path="/"`, `Max-Age=JWT_EXPIRE_MINUTES * 60`).
- **Claims JWT (`HS256`, firmado con `JWT_SECRET` cargado desde entorno sin exponerlo en especificaciones)**:
  - `sub`: `username` del administrador único
  - `role`: `"admin"`
  - `iat`: timestamp de emisión
  - `exp`: timestamp de expiración (`iat + JWT_EXPIRE_MINUTES`)

## 3. Reglas de Validación de Archivos (`MANUAL_DIR`)

- Extensiones permitidas: `.md`, `.txt`, `.csv` (case-insensitive).
- Tamaño máximo: `5 * 1024 * 1024` bytes (5 MB).
- Codificación: UTF-8 válido.
- Sanitización de nombre: `Path(raw_name).name`, rechazo de `..`, `/` o `\`, caracteres de control o nombres vacíos.
- Prevención de duplicados en subida: rechazo con `409 Conflict` si `MANUAL_DIR / sanitized_name` existe o `doc_id` ya está registrado en la colección `documents` de MongoDB.
