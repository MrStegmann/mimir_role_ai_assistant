# Implementation Plan: Backoffice Web de Administración y Chat

**Branch**: `004-backoffice-admin-chat` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/004-backoffice-admin-chat/spec.md`

## Summary

Implementar el Backoffice web administrativo (`backoffice-web`) y los endpoints administrativos protegidos `/admin/*` en `api-agent` eliminando por completo TinyDB y unificando la persistencia en **MongoDB conectado siempre por URI** (`MONGO_URI` y `MONGODB_DB`):
1. Autenticación estricta de administrador único mediante `PyJWT` + `pwdlib[bcrypt]` y cookie `HttpOnly` (`dmai_admin_session`), almacenando y verificando las credenciales (`username` y `password_hash` bcrypt) en la colección `users` de MongoDB.
2. Gestión CRUD de documentos del manual (`.md`, `.txt`, `.csv`, máx. 5 MB, rechazo `409` en duplicados) con editor web Markdown/texto, vista previa, detección de cambios sin guardar y sincronización atómica con **Qdrant conectado siempre por URI** (`QDRANT_URI`) y la colección `documents` de MongoDB (`CorpusSyncService`).
3. Interfaz de chat de pruebas con barra lateral izquierda de sesiones persistentes en MongoDB (`sessions` y `messages`), menú contextual `...` (Renombrar / Eliminar), ejecución sobre el mismo grafo LangGraph (`AgentWorkflow` con el modelo ultraligero fijo `Qwen/Qwen2.5-0.5B-Instruct`) y panel desplegable de fuentes y puntuaciones de relevancia.

## Technical Context

**Language/Version**: Python 3.11+ (`agent/`), TypeScript 5.x + React 18+ (`backoffice/`)
**Primary Dependencies**:
- Backend (`agent/`): FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, `motor`, `pymongo`, `PyJWT`, `pwdlib[bcrypt]`, `python-multipart`, LangGraph, `qdrant-client` (sin `tinydb`)
- Frontend (`backoffice/`): React 18+, Vite, Tailwind CSS, Lucide React, TanStack Query (`@tanstack/react-query`), `react-router-dom`, `react-markdown`, `@uiw/react-codemirror` (`@codemirror/lang-markdown`)
**Storage**:
- **MongoDB siempre a través de URI** (`MONGO_URI` y `MONGODB_DB` vía `motor`) para `users` (credenciales admin), `documents` (registro del corpus), `sessions` y `messages` (chat admin), además de `character_sessions` y `characters` (cero TinyDB).
- Sistema de archivos (`MANUAL_DIR`, `./docs/manual`) en lectura/escritura.
- **Qdrant siempre a través de URI** (`QDRANT_URI` y `QDRANT_API` opcional) para vectores híbridos densos + dispersos.
**Testing**: `pytest` + `pytest-asyncio` + `httpx` (backend); `vitest` / `npm run build` (frontend)
**Target Platform**: Linux containers (Docker Compose: `api-agent`, `backoffice-web`) y desarrollo local Windows/Linux
**Project Type**: Web application (`agent/` backend FastAPI + `backoffice/` frontend React/Vite)
**Performance Goals**: Validación de sesión y redirección de rutas no autenticadas < 1 s (SC-001); flujo completo de subida/edición/reindexación < 2 min (SC-002)
**Constraints**: Cookie `HttpOnly` same-origin (proxy Vite/Nginx para `/admin`), tamaño máximo de archivo 5 MB, cero invención en chat admin con `Qwen/Qwen2.5-0.5B-Instruct`, conexión obligatoria por URI para MongoDB y Qdrant, prohibición de TinyDB y cero exposición de datos sensibles en documentación, volumen `./docs/manual` montado en modo lectura/escritura en Docker
**Scale/Scope**: 1 administrador único por despliegue con credenciales en MongoDB `users`; decenas de archivos de manual; historial de sesiones administrativas en MongoDB `sessions`/`messages`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Cero Invención y RAG Obligatorio (Tool-First)**: PASS — `POST /admin/sessions/{session_id}/chat` invoca `AgentWorkflow.ainvoke(session_key=f"admin:{session_id}", query=query)`, atravesando obligatoriamente Qdrant por URI y los mismos guardrails de umbral y corte fijo.
- **II. Rol Único de Jugador y Aislamiento de Accesos**: PASS — El chat del Backoffice consulta bajo el mismo perfil uniforme de jugador que Discord; el bot de Discord permanece aislado.
- **III. Backoffice Ligero y Autenticación Persistida en MongoDB**: PASS — Frontend en React 18 + TypeScript + Vite + Tailwind + Lucide React + TanStack Query + `@uiw/react-codemirror` + `react-markdown`. Endpoints `/admin/*` protegidos con `PyJWT` + `pwdlib[bcrypt]`, credenciales persistidas en MongoDB `users` y rechazo `401 Unauthorized`.
- **IV. Inferencia Ultraligera Fija y Persistencia Unificada por URI**: PASS — Modelo fijo `Qwen/Qwen2.5-0.5B-Instruct`; TinyDB eliminado; colecciones `users`, `documents`, `sessions` y `messages` en MongoDB vía `MONGO_URI` (`motor`); Qdrant vía `QDRANT_URI`.
- **V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable**: PASS — Esquemas Pydantic v2 con `extra="forbid"`, configuración vía `pydantic-settings` y `.env` sin exponer secretos en `specs/`, trazabilidad `loguru` y pruebas en `pytest` + `pytest-asyncio` y `vitest`.

*Post-Design Re-check*: PASS — Todos los artefactos (`research.md`, `data-model.md`, `contracts/openapi.yaml`, `quickstart.md` y `tasks.md`) cumplen la Constitución v2.0.0 sin excepciones.

## Project Structure

### Documentation (this feature)

```text
specs/004-backoffice-admin-chat/
├── plan.md              # Este archivo
├── research.md          # Decisiones técnicas y alternativas evaluadas
├── data-model.md        # Entidades MongoDB (users, documents, sessions, messages), archivos y cookie JWT
├── quickstart.md        # Guía de validación end-to-end
├── contracts/
│   └── openapi.yaml     # Contrato OpenAPI 3.1 para /admin/*
└── tasks.md             # Lista de tareas ejecutables
```

### Source Code (repository root)

```text
agent/
├── pyproject.toml                       # pyjwt, pwdlib[bcrypt], python-multipart, motor, pymongo (sin tinydb)
├── src/dmai_agent/
│   ├── config.py                        # ADMIN_USERNAME, ADMIN_PASSWORD_HASH, JWT_SECRET, JWT_EXPIRE_MINUTES, COOKIE_SECURE, BACKOFFICE_CORS_ORIGINS, MONGO_URI, QDRANT_URI
│   ├── api/
│   │   ├── app.py                       # Registrar routers /admin/*, CORSMiddleware, inicializar AdminAuthService y AdminStore en MongoDB
│   │   ├── admin_auth.py                # PyJWT, pwdlib[bcrypt], sync/autenticación contra MongoDB users, dependencia get_current_admin
│   │   ├── admin_documents.py           # Endpoints CRUD /admin/documents/*, validación 5 MB, sanitización, conflicto 409
│   │   ├── admin_chat.py                # Endpoints /admin/sessions/* y chat sobre AgentWorkflow (Qwen/Qwen2.5-0.5B-Instruct)
│   │   └── schemas.py                   # Esquemas Pydantic v2 compartidos para auth, documentos, sesiones y debug
│   ├── persistence/
│   │   └── admin_store.py               # Repositorio MongoDB asíncrono (motor vía MONGO_URI: colecciones users, sessions, messages)
│   └── rag/
│       ├── schemas.py                   # DocumentRecord.file_type = Literal["md", "txt", "csv"]
│       ├── document_registry.py         # Registro MongoDB asíncrono (colección documents vía MONGO_URI)
│       ├── sync_service.py              # Reindexación y eliminación atómica en Qdrant y MongoDB documents
│       ├── sync_service.py              # Reindexación y eliminación atómica en Qdrant y MongoDB documents
│       ├── chunkers.py                  # Soporte para archivos .txt en chunking estructural
│       └── ingest.py                    # Incluir .txt en ingesta de directorio contra QDRANT_URI y MONGO_URI
└── tests/
    ├── unit/
    │   ├── test_admin_auth.py
    │   ├── test_admin_documents.py
    │   └── test_admin_chat.py
    └── integration/
        └── test_admin_api.py

backoffice/
├── package.json                         # React 18, Vite, Tailwind, Lucide, TanStack Query, CodeMirror, react-markdown
├── Dockerfile                           # Build multi-stage Node + Nginx con proxy /admin -> api-agent:8000
├── nginx.conf
├── vite.config.ts                       # Proxy dev /admin -> http://localhost:8000
├── index.html
└── src/
    ├── main.tsx
    ├── App.tsx                          # Router + QueryClientProvider + AuthProvider + ProtectedRoute
    ├── api/
    │   ├── client.ts                    # fetch tipado con credentials: "include" y redirección automática en 401
    │   ├── auth.ts
    │   ├── documents.ts
    │   └── chat.ts
    ├── components/
    │   ├── Layout.tsx                   # Navegación superior/lateral (Manuales, Chat de pruebas, Cerrar sesión)
    │   ├── ProtectedRoute.tsx
    │   ├── ConfirmModal.tsx             # Diálogo modal de confirmación para eliminar documentos y sesiones
    │   ├── DocumentEditorModal.tsx      # Editor CodeMirror + vista previa react-markdown + aviso cambios sin guardar
    │   └── ChatSidebar.tsx              # Barra lateral colapsable con Nueva sesión y menú contextual (...)
    ├── pages/
    │   ├── LoginPage.tsx
    │   ├── DocumentsPage.tsx
    │   └── ChatPage.tsx
    └── __tests__/
        └── backoffice.test.tsx          # Pruebas Vitest de ProtectedRoute, DocumentsPage y ChatSidebar

docker-compose.yml                       # Servicio backoffice-web + volumen ./docs/manual en modo lectura/escritura (sin volúmenes TinyDB)
.env.example                             # Variables sanitizadas ADMIN_*, JWT_*, COOKIE_SECURE, MONGO_URI, QDRANT_URI
```

**Structure Decision**: Se mantiene la aplicación web dividida en `agent/` (backend FastAPI conectado por URI a MongoDB y Qdrant) y `backoffice/` (frontend React/Vite servido por `backoffice-web`), unificando toda la persistencia administrativa en MongoDB y eliminando TinyDB.

## Complexity Tracking

No hay violaciones a la Constitución; no se requiere justificación adicional.
