# Feature Specification: Backoffice Web de Administración y Chat

**Feature Branch**: `004-backoffice-admin-chat`

**Created**: 2026-11-27

**Updated**: 2026-12-24

**Status**: Implemented (reconciled with codebase)

**Input**: User description: "keep `docs/scrum/sprint-4/TODO` as a context for specify"

## Clarifications & Audit Reconciliation (2026-12-24)

- **Motor LLM real**: Se elimina la referencia obsoleta a `Qwen/Qwen2.5-0.5B-Instruct` en Assumptions. El chat administrativo utiliza el mismo motor unificado en `api-agent` (Ollama configurado vía `OLLAMA_BASE_URL` y `OLLAMA_MODEL`).
- **Stack frontend real**: React 18, TypeScript, Vite, Tailwind CSS, Lucide React, React Router v6, **TanStack Query v5**, **`@uiw/react-codemirror`** (`@codemirror/lang-markdown`), `react-markdown`, `vitest`.
- **Proxy Nginx (`backoffice/nginx.conf`)**: Escucha en puerto `80` (mapeado a `3000:80` en Docker Compose), `client_max_body_size 6m`, sirve la SPA y proxya `/admin/` → `http://api-agent:8000/admin/` con `proxy_read_timeout 180s`.
- **Respaldo de autenticación**: `admin_auth.py` verifica primero el administrador en MongoDB `users`; si no existe registro, recurre a `ADMIN_USERNAME`/`ADMIN_PASSWORD_HASH` de entorno (sincronizado al arrancar).
- **Gestión CSV**: Al subir o editar un `.csv`, `admin_documents.py` lo almacena **solo en MongoDB** (`CsvCatalogStore`) y limpia cualquier vector previo en Qdrant. `GET /admin/documents` también lista archivos físicos en disco no registrados con `status="error", error_message="Pendiente de indexación"`.
- **Observabilidad en chat**: `ChatPage.tsx` incluye `MessageDebugPanel` desplegable con métricas de latencia, espera en cola, generación, puntuaciones de recuperación, `failure_type`, `guardrail_layer`, `guardrail_reason` y riesgo de timeout (`ok` / `warning` ≥ 70% / `critical` ≥ 85%).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Autenticación Estricta de Administrador Único (Priority: P1)

Como administrador, quiero que el Backoffice y todos los endpoints `/admin/*` estén protegidos por una única cuenta de administrador con JWT HS256 en cookie `HttpOnly` y protección contra fuerza bruta.

**Acceptance Scenarios**:

1. **Given** un usuario no autenticado, **When** accede a `/documents`, `/chat` o cualquier ruta `/admin/*` protegida, **Then** el backend devuelve `401` y `ProtectedRoute` redirige a `/login`.
2. **Given** credenciales válidas enviadas a `POST /admin/auth/login`, **When** se validan contra MongoDB `users` (bcrypt vía `pwdlib`), **Then** se emite cookie `dmai_admin_session` (`httponly=True`, `samesite="lax"`, `secure=COOKIE_SECURE`, `path="/"`, `max_age=JWT_EXPIRE_MINUTES * 60`).
3. **Given** `5` intentos fallidos desde la misma IP en `15` minutos (`900s`), **When** llega un sexto intento, **Then** `LoginRateLimiter` responde `429` con cabecera `Retry-After`.
4. **Given** un clic en `Cerrar sesión`, **When** se llama a `POST /admin/auth/logout`, **Then** elimina la cookie y redirige a `/login`.

---

### User Story 2 - Gestión de Documentos del Manual y Sincronización (Priority: P2)

Como administrador, quiero listar, subir, editar (con CodeMirror y vista previa Markdown) y eliminar documentos `.md`, `.txt` y `.csv` desde `/documents`.

**Acceptance Scenarios**:

1. **Given** `GET /admin/documents`, **When** carga `DocumentsPage`, **Then** muestra documentos registrados en MongoDB `documents` y archivos no registrados en disco (`status="error", error_message="Pendiente de indexación"`).
2. **Given** la subida de un archivo (drag-and-drop o selector) a `POST /admin/documents/upload`, **When** se valida formato (`.md`, `.txt`, `.csv`), no vacío, tamaño `<= 5 MB` (`413` si excede), nombre seguro sin `..`/separadores/ocultos y no duplicado (`409` si existe), **Then** almacena en disco de forma atómica (`mkstemp` + `fsync` + `os.replace`), indexa `.md`/`.txt` en Qdrant (o `.csv` solo en MongoDB `CsvCatalogStore`) y registra auditoría `admin_document_audit`.
3. **Given** edición en `DocumentEditorModal` (`@uiw/react-codemirror` + pestaña `Vista previa` con `react-markdown`, aviso de cambios sin guardar vía `beforeunload` y `ConfirmModal`), **When** se pulsa `Guardar y reindexar` (`PUT /admin/documents/{doc_id}`), **Then** actualiza el archivo y reindexa sin duplicados.
4. **Given** confirmación de borrado (`ConfirmModal`), **When** se ejecuta `DELETE /admin/documents/{doc_id}`, **Then** elimina de Qdrant + MongoDB `documents` (+ `CsvCatalogStore` si CSV) + disco (`204`), emitiendo registro de auditoría.

---

### User Story 3 - Chat de Pruebas y Barra Lateral de Sesiones (Priority: P3)

Como administrador, quiero probar el agente desde `/chat` gestionando sesiones persistentes en MongoDB e inspeccionando metadatos de depuración y riesgo de timeout por respuesta.

**Acceptance Scenarios**:

1. **Given** `ChatSidebar` colapsable (`w-72` / `w-14`), **When** el administrador pulsa `Nueva sesión`, **Then** llama a `POST /admin/sessions` (`201`) y selecciona la nueva sesión.
2. **Given** el menú contextual (`MoreVertical`) de una sesión, **When** selecciona `Renombrar` (`PATCH /admin/sessions/{id}`, valida título no vacío) o `Eliminar` (`DELETE /admin/sessions/{id}` con `ConfirmModal`, `204`), **Then** persiste el cambio en MongoDB `sessions`/`messages`.
3. **Given** una consulta enviada a `POST /admin/sessions/{id}/chat`, **When** `api-agent` procesa el turno con `session_key = "admin:{session_id}"`, **Then** devuelve la respuesta junto con `ChatDebugMetadata` desplegable en `MessageDebugPanel` (`intent`, `decision`, `guardrail_triggered`, `llm_invoked`, `max_score`, `latency_ms`, `queue_wait_ms`, `generation_ms`, `retrieval_scores`, `sources`, `retrieved_chunks`, y alertas de riesgo de timeout).

## Endpoints HTTP (`api-agent`)

| Método | Ruta | Auth | Códigos |
|---|---|---|---|
| `POST` | `/admin/auth/login` | Pública | `200`, `401`, `429` |
| `POST` | `/admin/auth/logout` | Pública | `200` |
| `GET` | `/admin/auth/me` | Cookie | `200`, `401` |
| `GET` | `/admin/documents` | Cookie | `200`, `401` |
| `POST` | `/admin/documents/upload` | Cookie | `201`, `400`, `401`, `409`, `413`, `502` |
| `GET` | `/admin/documents/{doc_id}` | Cookie | `200`, `401`, `404` |
| `PUT` | `/admin/documents/{doc_id}` | Cookie | `200`, `401`, `404`, `413`, `502` |
| `DELETE` | `/admin/documents/{doc_id}` | Cookie | `204`, `401`, `404`, `502` |
| `GET` | `/admin/sessions` | Cookie | `200`, `401` |
| `POST` | `/admin/sessions` | Cookie | `201`, `401` |
| `PATCH` | `/admin/sessions/{session_id}` | Cookie | `200`, `401`, `404` |
| `DELETE` | `/admin/sessions/{session_id}` | Cookie | `204`, `401`, `404` |
| `GET` | `/admin/sessions/{session_id}/messages` | Cookie | `200`, `401`, `404` |
| `POST` | `/admin/sessions/{session_id}/chat` | Cookie | `200`, `401`, `404` |

## Requirements *(mandatory)*

- **FR-001**: Acceso único de administrador persistido en MongoDB `users` (`username`, `password_hash` bcrypt) con JWT HS256 en cookie `HttpOnly` (`dmai_admin_session`).
- **FR-002**: Rate limiting de login en memoria (`5` intentos fallidos por IP en `15` min → `429` + `Retry-After`).
- **FR-003**: `apiFetch()` (`credentials: "include"`) con redirección global a `/login` ante `401`.
- **FR-004**: Validación de archivos `.md`, `.txt`, `.csv`, no vacíos y `<= 5 MB` en cliente y servidor; sanitización de nombre y contención de ruta dentro de `MANUAL_DIR`.
- **FR-005**: Escritura atómica en disco (`mkstemp` + `fsync` + `os.replace`), borrado permanente completo (Qdrant + MongoDB + disco) y log de auditoría `admin_document_audit`.
- **FR-006**: Editor `@uiw/react-codemirror` con vista previa `react-markdown`, detección de cambios sin guardar y confirmación modal de descarte y borrado.
- **FR-007**: Chat de pruebas enrutado a `AgentWorkflow` (`admin:{session_id}`) con `MessageDebugPanel` que muestre fuentes, puntajes, latencias y alertas de timeout.

## Key Entities

- **users**: Cuenta única de administrador (`username`, `password_hash`).
- **documents**: Metadatos y estado de sincronización (`doc_id`, `filename`, `file_type`, `status`, `chunk_count`, `updated_at`, `error_message`).
- **sessions / messages**: Sesiones administrativas de prueba y mensajes con `ChatDebugMetadata`.

## Success Criteria *(mandatory)*

- **SC-001**: 100% de accesos no autenticados a rutas/endpoints `/admin/*` bloqueados con `401` y redirigidos a `/login`.
- **SC-002**: 100% de subidas con formato inválido, > 5 MB o nombre duplicado rechazadas en servidor.
- **SC-003**: 100% de eliminaciones confirmadas remueven archivo en disco, registro en MongoDB y vectores en Qdrant.
- **SC-004**: Pruebas smoke en `backoffice/src/__tests__/backoffice.test.tsx` (`vitest`) pasan correctamente (redirect 401, rechazo `.pdf`, menú/renombrar sesión y telemetría de timeout).

## Assumptions

- Despliegue de un único administrador; CORS controlado por `BACKOFFICE_CORS_ORIGINS`.
- Cookies `Secure` habilitables vía `COOKIE_SECURE=true` en producción HTTPS.
- Nginx establece `client_max_body_size 6m` para tolerar el overhead multipart sobre el límite de 5 MB.
