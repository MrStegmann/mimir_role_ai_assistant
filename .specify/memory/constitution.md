<!--
Sync Impact Report:
- Version change: 1.1.0 -> 2.0.0
- Modified principles:
  - III. Backoffice Ligero y Administración Única Segura -> III. Backoffice Ligero y Autenticación Persistida en MongoDB
  - IV. Inferencia Local Determinista y Persistencia Ultraligera -> IV. Inferencia Ultraligera Fija y Persistencia Unificada por URI
  - V. Contratos Tipados, Observabilidad y Calidad Verificable -> V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable
- Modified sections:
  - Technology Stack & Architectural Constraints (eliminación de TinyDB, MongoDB y Qdrant siempre por URI, modelo fijo Qwen/Qwen2.5-0.5B-Instruct)
  - Development Workflow & Quality Gates (política de cero datos sensibles en specs y artefactos de bugs; despliegue sin contenedores locales de BD)
- Added sections: None
- Removed sections: None
- Follow-up TODOs: None
-->

# DMAI — Asistente de Rol para Discord Constitution

## Core Principles

### I. Cero Invención y RAG Obligatorio (Tool-First)

Todas las consultas de usuario DEBEN ejecutarse mediante un grafo determinista en **LangGraph** con el flujo obligatorio *Validación → Consulta Qdrant (vía URI) → Comprobación de umbral → Generación o Corte fijo*. Ninguna respuesta al jugador o al administrador puede generarse sin consultar previamente Qdrant.

Si Qdrant no devuelve puntos por encima del `RAG_SCORE_THRESHOLD` configurado, el sistema DEBE interrumpir la llamada al modelo de lenguaje y devolver una respuesta fija de ausencia de datos. El procesamiento estructural de documentos (`markdown-it-py`, texto por párrafos y lector CSV UTF-8) DEBE preservar unidades lógicas completas sin fragmentar tablas ni reglas, etiquetando cada punto con los cinco metadatos obligatorios de *payload* (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`).

### II. Rol Único de Jugador y Aislamiento de Accesos

Todos los usuarios de Discord autorizados son tratados bajo un único perfil uniforme de **jugador**, sin comandos, rutas ni privilegios de Máster, y el corpus indexado solo contiene información apta para jugadores.

El bot de Discord (`discord.py` v2.4+) DEBE verificar la pertenencia al `GUILD_ID` y la posesión del `PLAYER_ROLE_ID` antes de comunicarse con el backend FastAPI. Las conversaciones se aíslan en mensajes directos o hilos privados no invitables (`ChannelType.private_thread`) creados en el `SPECIALIZED_CHANNEL_ID` configurado y cuya propiedad se persiste en MongoDB (`discord_threads`).

### III. Backoffice Ligero y Autenticación Persistida en MongoDB

La gestión del corpus RAG y las pruebas del agente se realizan a través de un Backoffice web ligero en **React 18+**, **TypeScript** y **Vite**, con **Tailwind CSS**, iconos **Lucide React**, sincronización mediante **TanStack Query** (o `fetch` tipado) y editor ligero de texto/Markdown (`@uiw/react-codemirror` con vista previa `react-markdown`).

Tanto el Backoffice como los endpoints `/admin/*` de FastAPI DEBEN restringirse a una única cuenta de administrador autenticada mediante `PyJWT` (cookie `HttpOnly`) y `pwdlib[bcrypt]`. Las credenciales de autenticación del administrador (`username` y `password_hash` bcrypt, nunca en texto plano) DEBEN persistirse y verificarse en la colección `users` de **MongoDB** conectada por URI. Toda petición no autenticada a rutas administrativas DEBE rechazarse con `401 Unauthorized`.

### IV. Inferencia Ultraligera Fija y Persistencia Unificada por URI

El modelo generativo local DEBE ser siempre el modelo ultraligero **`Qwen/Qwen2.5-0.5B-Instruct`** (`LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct`), ejecutado localmente sobre **PyTorch**, **Hugging Face `transformers`** (`dtype` nativo y calentamiento diferido en segundo plano durante el `lifespan` para no bloquear `/health`) y **`accelerate`** (con soporte opcional de **`bitsandbytes`** en CUDA y respaldo directo en CPU/GPU), integrado con LangGraph mediante **`langchain-huggingface`**. La generación DEBE configurarse de forma determinista (`do_sample=False`) y serializarse con `asyncio.Lock` + `asyncio.to_thread`. Los embeddings híbridos locales DEBEN ejecutarse con **`BAAI/bge-m3`**.

Queda **prohibido el uso de TinyDB** o de cualquier almacenamiento basado en archivos JSON locales. **Qdrant** DEBE conectarse siempre a través de URI (`QDRANT_URI` y credencial opcional `QDRANT_API`). **MongoDB** DEBE conectarse siempre a través de URI (`MONGO_URI` y `MONGODB_DB` mediante `motor`) como único motor de persistencia de aplicación para `users` (credenciales admin), `documents` (registro de documentos del manual), `sessions` y `messages` (chat del Backoffice), `character_sessions` y `characters` (creación y fichas de personajes), y `discord_threads` (propiedad de hilos privados).

### V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable

La comunicación entre el bot (`httpx.AsyncClient`), el Backoffice y el backend **FastAPI + Uvicorn** DEBE regirse por esquemas compartidos en **Pydantic v2** y configuración tipada mediante **`pydantic-settings`** desde `.env`.

Queda estrictamente **prohibido exponer datos sensibles** (URIs reales con credenciales o hosts privados, API keys, tokens de Discord o Hugging Face, secretos JWT, contraseñas, hashes reales o identificadores reales de servidor/roles/canales) en `specs/`, en la constitución o en los artefactos de bugs (`assessment.md`, `fix.md` y `test.md` en `.specify/bugs/`). El backend DEBE emitir trazabilidad estructurada (`loguru`) incluyendo los *scores* de recuperación de Qdrant, y mantener pruebas automatizadas con **`pytest`** y **`pytest-asyncio`** cubriendo cero invención, persistencia en MongoDB por URI, cliente Qdrant por URI, CRUD del Backoffice y validación de roles.

## Technology Stack & Architectural Constraints

El proyecto DEBE adherirse al siguiente stack tecnológico aprobado:

- **Backoffice Web (Frontend Ligero):** React 18+ con TypeScript y Vite; Tailwind CSS + Lucide React (`MoreVertical`, editor, alertas, estados de carga); TanStack Query o `fetch` tipado con `credentials: "include"`; `@uiw/react-codemirror` con vista previa `react-markdown`.
- **Capa de Interfaz en Discord (Bot):** Python 3.11+, `discord.py` v2.4+ (`app_commands`, `ChannelType.private_thread`), `httpx` (`AsyncClient`), `motor` / `pymongo` conectado siempre mediante `MONGO_URI`.
- **Backend, Seguridad y Orquestación:** FastAPI + Uvicorn; `PyJWT` + `pwdlib[bcrypt]`; Pydantic v2; LangGraph; **MongoDB siempre por URI** (`MONGO_URI` y `MONGODB_DB` con driver asíncrono `motor` / `pymongo`) centralizando las colecciones `users`, `documents`, `sessions`, `messages`, `character_sessions`, `characters` y `discord_threads` (sin TinyDB).
- **Modelos Locales (Hugging Face + PyTorch):** PyTorch, `transformers`, `accelerate`, `bitsandbytes` (opcional en CUDA), `langchain-huggingface` (`HuggingFacePipeline` / `ChatHuggingFace`). LLM único obligatorio: **`Qwen/Qwen2.5-0.5B-Instruct`**. Embeddings locales: **`BAAI/bge-m3`** (vectores densos y dispersos/léxicos).
- **Base de Datos Vectorial y RAG:** **Qdrant siempre por URI** (`QDRANT_URI` y clave opcional `QDRANT_API`) mediante `qdrant-client` (`check_compatibility=False` para endpoints remotos/cloud, y `:memory:` únicamente en pruebas aisladas); búsqueda híbrida nativa (densos + dispersos con fusión RRF), `RAG_SCORE_THRESHOLD` estricto y filtros de *payload* (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`); parseadores estructurales en Python (`markdown-it-py`, texto y CSV UTF-8).
- **Despliegue, Configuración y Calidad:** `uv` como gestor de paquetes Python; `pydantic-settings` con `.env`; Docker y Docker Compose con servicios de aplicación aislados (`api-agent`, `discord-bot`, `backoffice-web`) consumiendo MongoDB y Qdrant externos por URI, y volúmenes persistentes para `./docs/manual` y `./hf_cache`; `loguru`; `pytest` + `pytest-asyncio` y `vitest`.

## Development Workflow & Quality Gates

- **Gestión de Entorno y Dependencias:** Todas las dependencias Python DEBEN gestionarse con `uv`. Las credenciales y parámetros de entorno (`DISCORD_TOKEN`, `GUILD_ID`, `PLAYER_ROLE_ID`, `SPECIALIZED_CHANNEL_ID`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, `JWT_SECRET`, `MONGO_URI`, `MONGODB_DB`, `QDRANT_URI`, `QDRANT_API`, `HF_TOKEN` opcional y `LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct`) DEBEN cargarse exclusivamente vía `pydantic-settings` y `.env`.
- **Confidencialidad en Especificaciones y Reportes de Bugs:** Ninguna especificación (`specs/**`), documento de gobernanza ni registro de incidente o bug (`assessment.md`, `fix.md`, `test.md`) puede incluir credenciales reales, tokens, claves API, URIs privadas ni identificadores reales de entorno; siempre DEBEN emplearse nombres de variables o valores ficticios claramente sanitizados.
- **Despliegue Reproducible:** Los servicios `api-agent`, `discord-bot` y `backoffice-web` DEBEN poder ejecutarse mediante Docker Compose conectándose exclusivamente por URI a MongoDB (`MONGO_URI`) y Qdrant (`QDRANT_URI`), montando `./docs/manual` y `./hf_cache` sin requerir contenedores locales de base de datos ni archivos TinyDB.
- **Puertas de Calidad:** Ningún cambio en el grafo RAG, validadores de rol, autenticación y CRUD del Backoffice o capa de persistencia en MongoDB/Qdrant se considera completo sin pasar las pruebas unitarias y asíncronas correspondientes en `pytest` + `pytest-asyncio` (y `vitest` en el frontend).

## Governance

Esta constitución prevalece sobre cualquier otra práctica, documento informal o preferencia ad-hoc del proyecto. Toda especificación (`/speckit-specify`), plan técnico (`/speckit-plan`), análisis (`/speckit-analyze`), convergencia (`/speckit-converge`) y revisión de código DEBE verificar el cumplimiento de los Principios Fundamentales y del Stack Tecnológico aquí definidos.

Las enmiendas a esta constitución requieren documentar el motivo del cambio, actualizar `.specify/memory/constitution.md` y aplicar versionado semántico:
- **MAJOR:** Eliminación o redefinición incompatible de principios o restricciones arquitectónicas.
- **MINOR:** Incorporación de nuevos principios, secciones o ampliaciones materiales de alcance.
- **PATCH:** Aclaraciones de redacción, correcciones tipográficas o refinamientos sin impacto semántico.

**Version**: 2.0.0 | **Ratified**: 2026-11-26 | **Last Amended**: 2026-11-27
