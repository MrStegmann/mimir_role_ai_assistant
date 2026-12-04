<!--
Sync Impact Report:
- Version change: 2.0.0 -> 3.0.0 (MAJOR: redefinición incompatible de Principios I, II y IV para permitir consumo directo de Ollama desde el bot de Discord con configuración estricta exclusivamente en .env)
- Modified principles:
  - I. Cero Invención y RAG Obligatorio (Tool-First) -> I. RAG Obligatorio en Agente y Consumo Directo Controlado en Discord
  - II. Rol Único de Jugador y Aislamiento de Accesos (actualizado: validación previa a llamadas al LLM local de Ollama e historial conversacional aislado por sesión)
  - IV. Inferencia Ultraligera Fija y Persistencia Unificada por URI -> IV. Inferencia Local con Ollama (Cero Hardcoding en Código) y Persistencia Unificada por URI
  - V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable (actualizado: contratos tipados hacia Ollama y validación estricta de variables únicamente en .env)
- Modified sections:
  - Technology Stack & Architectural Constraints (bot de Discord conectado directamente a Ollama vía OLLAMA_BASE_URL y OLLAMA_MODEL en .env; mantenimiento del stack PyTorch/HF + BAAI/bge-m3 para el servicio RAG api-agent)
  - Development Workflow & Quality Gates (incorporación obligatoria de OLLAMA_BASE_URL y OLLAMA_MODEL exclusivamente en .env sin valores hardcodeados ni defaults en código)
- Added sections: None
- Removed sections: None
- Follow-up TODOs: Actualizar plan técnico, contratos y tareas de `specs/003-discord-bot-security-threads` mediante `/speckit-plan` y `/speckit-tasks` para reflejar la v3.0.0.
-->

# DMAI — Asistente de Rol para Discord Constitution

## Core Principles

### I. RAG Obligatorio en Agente y Consumo Directo Controlado en Discord

En el servicio de agente RAG (`api-agent`) y el Backoffice administrativo, todas las consultas sobre el corpus del manual DEBEN ejecutarse mediante un grafo determinista en **LangGraph** con el flujo obligatorio *Validación → Consulta Qdrant (vía URI) → Comprobación de umbral → Generación o Corte fijo*. Ninguna respuesta del flujo RAG puede generarse sin consultar previamente Qdrant; si Qdrant no devuelve puntos por encima del `RAG_SCORE_THRESHOLD` configurado, `api-agent` DEBE interrumpir la generación y devolver una respuesta fija de ausencia de datos. El procesamiento estructural de documentos (`markdown-it-py`, texto por párrafos y lector CSV UTF-8) DEBE preservar unidades lógicas completas sin fragmentar tablas ni reglas, etiquetando cada punto con los cinco metadatos obligatorios de *payload* (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`).

En la capa de interfaz de Discord (`discord-bot`), el bot DEBE conectarse directamente al LLM local alojado en **Ollama** en el mismo equipo para responder a jugadores autorizados sin requerir `api-agent` como intermediario, manteniendo el historial conversacional estrictamente aislado por sesión (hilo privado o mensaje directo por usuario) y enviando dicho contexto en cada petición al modelo.

### II. Rol Único de Jugador y Aislamiento de Accesos

Todos los usuarios de Discord autorizados son tratados bajo un único perfil uniforme de **jugador**, sin comandos, rutas ni privilegios de Máster.

El bot de Discord (`discord.py` v2.4+) DEBE verificar la pertenencia al `GUILD_ID` y la posesión del `PLAYER_ROLE_ID` antes de realizar cualquier llamada al LLM local de Ollama (`OLLAMA_BASE_URL`). Las conversaciones se aíslan en mensajes directos (sesión persistente por usuario) o en hilos privados no invitables (`ChannelType.private_thread`, `invitable=False`) creados únicamente mediante `/asistente` en el `SPECIALIZED_CHANNEL_ID` configurado, cuya propiedad y sesiones se persisten en MongoDB (`discord_threads`). Dentro de un hilo privado registrado, el bot DEBE ignorar cualquier mensaje cuyo autor no coincida con el propietario registrado o haya perdido el rol autorizado.

### III. Backoffice Ligero y Autenticación Persistida en MongoDB

La gestión del corpus RAG y las pruebas del agente se realizan a través de un Backoffice web ligero en **React 18+**, **TypeScript** y **Vite**, con **Tailwind CSS**, iconos **Lucide React**, sincronización mediante **TanStack Query** (o `fetch` tipado) y editor ligero de texto/Markdown (`@uiw/react-codemirror` con vista previa `react-markdown`).

Tanto el Backoffice como los endpoints `/admin/*` de FastAPI DEBEN restringirse a una única cuenta de administrador autenticada mediante `PyJWT` (cookie `HttpOnly`) y `pwdlib[bcrypt]`. Las credenciales de autenticación del administrador (`username` y `password_hash` bcrypt, nunca en texto plano) DEBEN persistirse y verificarse en la colección `users` de **MongoDB** conectada por URI. Toda petición no autenticada a rutas administrativas DEBE rechazarse con `401 Unauthorized`.

### IV. Inferencia Local con Ollama (Cero Hardcoding en Código) y Persistencia Unificada por URI

El bot de Discord DEBE consumir el modelo de lenguaje local ejecutado en **Ollama** en este mismo equipo, configurando su ubicación y modelo exclusivamente mediante las variables de entorno `OLLAMA_BASE_URL` y `OLLAMA_MODEL` definidas en `.env`. Queda **estrictamente prohibido** hardcodear URLs de Ollama, nombres de modelo o valores por defecto incrustados para `OLLAMA_BASE_URL` y `OLLAMA_MODEL` en el código base; si cualquiera de estas variables falta o está vacía en `.env`, el servicio DEBE fallar de forma inmediata y explícita al arrancar.

En el servicio `api-agent`, la inferencia local embebida (cuando se utilice para el flujo RAG del Backoffice) mantiene soporte sobre **PyTorch**, **Hugging Face `transformers`**, **`accelerate`** (`bitsandbytes` opcional en CUDA) y **`langchain-huggingface`**, con generación determinista (`do_sample=False`) serializada mediante `asyncio.Lock` + `asyncio.to_thread`, y embeddings híbridos locales con **`BAAI/bge-m3`**.

Queda **prohibido el uso de TinyDB** o de cualquier almacenamiento basado en archivos JSON locales. **Qdrant** DEBE conectarse siempre a través de URI (`QDRANT_URI` y credencial opcional `QDRANT_API`). **MongoDB** DEBE conectarse siempre a través de URI (`MONGO_URI` y `MONGODB_DB` mediante `motor`) como único motor de persistencia de aplicación para `users` (credenciales admin), `documents` (registro de documentos del manual), `sessions` y `messages` (chat del Backoffice y/o historial de sesiones), `character_sessions` y `characters` (creación y fichas de personajes), y `discord_threads` (propiedad de hilos privados).

### V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable

La comunicación HTTP del bot hacia la instancia local de Ollama (`httpx.AsyncClient`), así como la comunicación entre el Backoffice y el backend **FastAPI + Uvicorn**, DEBE regirse por esquemas tipados en **Pydantic v2** y configuración validada mediante **`pydantic-settings`** cargada exclusivamente desde `.env` (sin valores por defecto hardcodeados para parámetros de conexión o modelos externos como `OLLAMA_BASE_URL` y `OLLAMA_MODEL`).

Queda estrictamente **prohibido exponer datos sensibles** (URIs reales con credenciales o hosts privados, API keys, tokens de Discord o Hugging Face, secretos JWT, contraseñas, hashes reales o identificadores reales de servidor/roles/canales) en `specs/`, en la constitución o en los artefactos de bugs (`assessment.md`, `fix.md` y `test.md` en `.specify/bugs/`). Los servicios DEBEN emitir trazabilidad estructurada (`loguru`) y mantener pruebas automatizadas con **`pytest`** y **`pytest-asyncio`** cubriendo la integración con Ollama, el aislamiento de historial por sesión, la validación estricta de `.env` sin valores hardcodeados, la guardia de roles en Discord, la persistencia en MongoDB por URI, el cliente Qdrant por URI y el CRUD del Backoffice.

## Technology Stack & Architectural Constraints

El proyecto DEBE adherirse al siguiente stack tecnológico aprobado:

- **Capa de Interfaz en Discord (Bot):** Python 3.11+, `discord.py` v2.4+ (`app_commands`, `ChannelType.private_thread`), `httpx` (`AsyncClient`) conectado directamente al servicio local de **Ollama** mediante `OLLAMA_BASE_URL` y `OLLAMA_MODEL` (exclusivamente desde `.env`), `pydantic` v2, `pydantic-settings`, `motor` / `pymongo` conectado siempre mediante `MONGO_URI`.
- **LLM Local para Discord (Ollama):** Instancia local de **Ollama** alojada en el mismo equipo, consumida por HTTP asíncrono desde `discord-bot` con historial conversacional aislado por sesión y timeouts configurables por entorno.
- **Backoffice Web (Frontend Ligero):** React 18+ con TypeScript y Vite; Tailwind CSS + Lucide React (`MoreVertical`, editor, alertas, estados de carga); TanStack Query o `fetch` tipado con `credentials: "include"`; `@uiw/react-codemirror` con vista previa `react-markdown`.
- **Backend RAG, Seguridad y Orquestación (`api-agent`):** FastAPI + Uvicorn; `PyJWT` + `pwdlib[bcrypt]`; Pydantic v2; LangGraph; **MongoDB siempre por URI** (`MONGO_URI` y `MONGODB_DB` con driver asíncrono `motor` / `pymongo`) centralizando las colecciones de aplicación (sin TinyDB).
- **Modelos Locales de Embeddings e Inferencia RAG (`api-agent`):** PyTorch, `transformers`, `accelerate`, `bitsandbytes` (opcional en CUDA), `langchain-huggingface` (`HuggingFacePipeline` / `ChatHuggingFace`) y embeddings híbridos **`BAAI/bge-m3`** (vectores densos y dispersos/léxicos).
- **Base de Datos Vectorial y RAG:** **Qdrant siempre por URI** (`QDRANT_URI` y clave opcional `QDRANT_API`) mediante `qdrant-client` (`check_compatibility=False` para endpoints remotos/cloud, y `:memory:` únicamente en pruebas aisladas); búsqueda híbrida nativa (densos + dispersos con fusión RRF), `RAG_SCORE_THRESHOLD` estricto y filtros de *payload* (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`); parseadores estructurales en Python (`markdown-it-py`, texto y CSV UTF-8).
- **Despliegue, Configuración y Calidad:** `uv` como gestor de paquetes Python; `pydantic-settings` con `.env`; Docker y Docker Compose con servicios de aplicación aislados (`discord-bot`, `api-agent`, `backoffice-web`) conectándose a Ollama local (`OLLAMA_BASE_URL`), MongoDB (`MONGO_URI`) y Qdrant (`QDRANT_URI`) por entorno, con volúmenes persistentes para `./docs/manual` y `./hf_cache`; `loguru`; `pytest` + `pytest-asyncio` y `vitest`.

## Development Workflow & Quality Gates

- **Gestión de Entorno y Cero Hardcoding:** Todas las dependencias Python DEBEN gestionarse con `uv`. Las credenciales y parámetros de entorno (`DISCORD_TOKEN`, `GUILD_ID`, `PLAYER_ROLE_ID`, `SPECIALIZED_CHANNEL_ID`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, `JWT_SECRET`, `MONGO_URI`, `MONGODB_DB`, `QDRANT_URI`, `QDRANT_API`, `HF_TOKEN` opcional y parámetros de timeout/sesión) DEBEN cargarse exclusivamente vía `pydantic-settings` desde `.env`. En particular, `OLLAMA_BASE_URL` y `OLLAMA_MODEL` DEBEN existir únicamente en `.env` (con claves vacías o marcadores sanitizados en `.env.example`) y NUNCA como valores hardcodeados ni defaults en el código fuente.
- **Confidencialidad en Especificaciones y Reportes de Bugs:** Ninguna especificación (`specs/**`), documento de gobernanza ni registro de incidente o bug (`assessment.md`, `fix.md`, `test.md`) puede incluir credenciales reales, tokens, claves API, URIs privadas ni identificadores reales de entorno; siempre DEBEN emplearse nombres de variables o valores ficticios claramente sanitizados.
- **Despliegue Reproducible:** Los servicios `discord-bot`, `api-agent` y `backoffice-web` DEBEN poder ejecutarse localmente con `uv` o mediante Docker Compose conectándose exclusivamente por variables de `.env` a Ollama local (`OLLAMA_BASE_URL`), MongoDB (`MONGO_URI`) y Qdrant (`QDRANT_URI`), sin requerir contenedores locales de base de datos ni archivos TinyDB.
- **Puertas de Calidad:** Ningún cambio en el cliente de Ollama del bot, la gestión de historial por sesión, la validación estricta de `.env`, los validadores de rol, el grafo RAG, la autenticación y CRUD del Backoffice o la capa de persistencia en MongoDB/Qdrant se considera completo sin pasar las pruebas unitarias y asíncronas correspondientes en `pytest` + `pytest-asyncio` (y `vitest` en el frontend).

## Governance

Esta constitución prevalece sobre cualquier otra práctica, documento informal o preferencia ad-hoc del proyecto. Toda especificación (`/speckit-specify`), plan técnico (`/speckit-plan`), análisis (`/speckit-analyze`), convergencia (`/speckit-converge`) y revisión de código DEBE verificar el cumplimiento de los Principios Fundamentales y del Stack Tecnológico aquí definidos.

Las enmiendas a esta constitución requieren documentar el motivo del cambio, actualizar `.specify/memory/constitution.md` y aplicar versionado semántico:
- **MAJOR:** Eliminación o redefinición incompatible de principios o restricciones arquitectónicas.
- **MINOR:** Incorporación de nuevos principios, secciones o ampliaciones materiales de alcance.
- **PATCH:** Aclaraciones de redacción, correcciones tipográficas o refinamientos sin impacto semántico.

**Version**: 3.0.0 | **Ratified**: 2026-11-26 | **Last Amended**: 2026-12-02
