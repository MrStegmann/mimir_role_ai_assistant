<!--
Sync Impact Report:
- Version change: 3.0.0 -> 4.0.0 (MAJOR: unificación obligatoria del flujo Discord -> api-agent -> Ollama/Qdrant/MongoDB, eliminación del bypass directo Discord -> Ollama, formalización de tono natural + formato determinista de hechizos, gestión de contexto ~8k con memoria/búsqueda en MongoDB, workflow por nodos y comandos con hilos privados para fichas/campañas/notas)
- Modified principles:
  - I. RAG Obligatorio en Agente y Consumo Directo Controlado en Discord -> I. Flujo Unificado en api-agent, RAG Obligatorio y Fidelidad sin Invención
  - II. Rol Único de Jugador y Aislamiento de Accesos (actualizado: validación previa a api-agent y restricción de creación/guardado/gestión de fichas, campañas y notas a comandos en SPECIALIZED_CHANNEL_ID con hilos privados exclusivos para el creador)
  - IV. Inferencia Local con Ollama (Cero Hardcoding en Código) y Persistencia Unificada por URI (actualizado: Ollama centralizado en api-agent con gestión de contexto ~8k, temperatura controlada por tarea y nuevas colecciones MongoDB para campañas, notas y resúmenes de sesión)
  - V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable (actualizado: contratos Pydantic v2 entre discord-bot <-> api-agent <-> Ollama/Backoffice)
- Modified sections:
  - Technology Stack & Architectural Constraints
  - Development Workflow & Quality Gates
- Added sections: None
- Removed sections: Conexión directa sin intermediarios desde discord-bot hacia Ollama
- Follow-up TODOs: Actualizar specs/003-discord-bot-security-threads, specs/002-rag-agent-guardrails, specs/006-rules-rag-subgraph y specs/004-backoffice-admin-chat para reflejar v4.0.0.
-->

# DMAI — Asistente de Rol para Discord Constitution

## Core Principles

### I. Flujo Unificado en `api-agent`, RAG Obligatorio y Fidelidad sin Invención

Todas las consultas de jugadores provenientes de Discord (`discord-bot`) y del Backoffice administrativo DEBEN enrutarse obligatoriamente a través del servicio **`api-agent`** y su orquestación en **LangGraph** (enrutador superior, subgrafo `rules_rag`, herramientas de catálogo CSV en MongoDB, flujo por nodos de creación de personajes, gestión de campañas/notas y herramienta de búsqueda en historial). Queda **prohibido** que `discord-bot` consuma directamente a Ollama saltándose `api-agent`, Qdrant y MongoDB.

Ninguna respuesta sobre reglas, lore, hechizos o datos de partida puede generarse sin consultar previamente **Qdrant** (vía URI) y/o las colecciones autorizadas en **MongoDB**. El procesamiento estructural de documentos (`markdown-it-py`, texto por párrafos y lector CSV UTF-8) DEBE preservar unidades lógicas completas sin fragmentar tablas ni reglas, etiquetando cada punto con los cinco metadatos obligatorios de *payload* (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`).

El asistente DEBE responder en **español natural, cercano y colaborativo** (validando al jugador cuando olvida una mecánica e introduciendo escalas o tablas de forma comprensible), manteniendo anclaje estricto a la evidencia recuperada y sin inventar reglas ni rellenar vacíos. Cuando una consulta resuelva **un único hechizo**, la salida DEBE respetar el formato Markdown determinista oficial definido en las especificaciones; cuando devuelva varios hechizos, DEBE presentar una lista o tabla resumida determinista indicando explícitamente cualquier campo ausente en la fuente. Asimismo, el sistema DEBE diferenciar claramente entre **información no encontrada en el manual**, **petición fuera de dominio** e **indisponibilidad temporal de servicios**.

### II. Rol Único de Jugador y Aislamiento de Accesos

Todos los usuarios de Discord autorizados son tratados bajo un único perfil uniforme de **jugador**, sin comandos, rutas ni privilegios de Máster.

El bot de Discord (`discord.py` v2.4+) DEBE verificar la pertenencia al `GUILD_ID` y la posesión del `PLAYER_ROLE_ID` antes de enviar cualquier petición a `api-agent`. Las conversaciones en Discord se aíslan en mensajes directos (sesión persistente por usuario) o en hilos privados no invitables (`ChannelType.private_thread`, `invitable=False`) en el `SPECIALIZED_CHANNEL_ID` configurado, cuya propiedad y sesiones se persisten en MongoDB (`discord_threads`). Dentro de un hilo privado registrado, el bot DEBE ignorar cualquier mensaje cuyo autor no coincida con el propietario registrado o haya perdido el rol autorizado.

Las funciones de **creación, guardado y gestión de fichas de personaje, campañas e información/notas** DEBEN estar disponibles en Discord **únicamente mediante comandos slash** ejecutados en `SPECIALIZED_CHANNEL_ID`, creando o vinculando hilos privados exclusivos para el usuario creador y rechazando cualquier acceso o modificación por parte de terceros.

### III. Backoffice Ligero y Autenticación Persistida en MongoDB

La gestión del corpus RAG y las pruebas del agente se realizan a través de un Backoffice web ligero en **React 18+**, **TypeScript** y **Vite**, con **Tailwind CSS**, iconos **Lucide React**, sincronización mediante **TanStack Query** (o `fetch` tipado) y editor ligero de texto/Markdown (`@uiw/react-codemirror` con vista previa `react-markdown`).

Tanto el Backoffice como los endpoints `/admin/*` de FastAPI DEBEN restringirse a una única cuenta de administrador autenticada mediante `PyJWT` (cookie `HttpOnly`) y `pwdlib[bcrypt]`. Las credenciales de autenticación del administrador (`username` y `password_hash` bcrypt, nunca en texto plano) DEBEN persistirse y verificarse en la colección `users` de **MongoDB** conectada por URI. Toda petición no autenticada a rutas administrativas DEBE rechazarse con `401 Unauthorized`.

### IV. Inferencia Local con Ollama (Cero Hardcoding), Gestión de Contexto (~8k) y Persistencia Unificada por URI

Toda inferencia generativa del asistente reside en **`api-agent`** consumiendo la instancia local de **Ollama** configurada exclusivamente mediante `OLLAMA_BASE_URL` y `OLLAMA_MODEL` en `.env`. Queda **estrictamente prohibido** hardcodear URLs de Ollama, nombres de modelo o valores por defecto incrustados para `OLLAMA_BASE_URL` y `OLLAMA_MODEL` en el código base; si cualquiera de estas variables falta o está vacía en `.env`, el servicio DEBE fallar de forma inmediata y explícita al arrancar. La temperatura y parámetros de muestreo DEBEN calibrarse por tipo de tarea: deterministas en clasificación, extracción estructurada y formato de hechizos, y con variabilidad baja controlada en redacción conversacional para lograr naturalidad sin alucinación.

Para operar con fiabilidad dentro de ventanas de contexto de **~8k tokens** en modelos locales ligeros, `api-agent` DEBE aplicar presupuesto de contexto por bloques, detección de continuidad vs. cambio de tema entre turnos, persistencia de resúmenes/estado en MongoDB y una herramienta de **búsqueda bajo demanda sobre el historial conversacional/hilo** estrictamente aislada por `session_key`, usuario e hilo. La evaluación de modelos ligeros con mayor ventana de contexto solo podrá aprobarse bajo criterios medibles de memoria y latencia.

Los embeddings híbridos locales (densos y dispersos) se generan con **`BAAI/bge-m3`**. Queda **prohibido el uso de TinyDB** o de cualquier almacenamiento basado en archivos JSON locales. **Qdrant** DEBE conectarse siempre a través de URI (`QDRANT_URI` y credencial opcional `QDRANT_API`). - **MongoDB** DEBE conectarse siempre a través de URI (`MONGO_URI`) con **separación estructural de bases de datos lógicas por dominio**: `MONGODB_AGENT_DB` (por defecto `dmai_agent`, exclusiva de `api-agent`) y `MONGODB_DISCORD_DB` (por defecto `dmai_discord`, exclusiva de `discord-bot`) mediante `motor`, como único motor de persistencia de aplicación (`users`, `documents`, `sessions`, `messages`, `character_sessions`, `characters`, `campaigns`, `saved_notes`, `session_summaries`, `interaction_telemetry`, `csv_catalog_metadata`, `spells`, `rasgos` en `dmai_agent`; y `discord_bot_config`, `discord_threads`, `discord_session_history` con discriminador `scope`/`guild_id` en `dmai_discord`).

### V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable

La comunicación HTTP entre `discord-bot` y `api-agent` (`AGENT_API_URL`, `AGENT_API_TIMEOUT_SECONDS`), entre `api-agent` y **Ollama** (`httpx.AsyncClient`), y entre el Backoffice y **FastAPI + Uvicorn**, DEBE regirse por esquemas tipados en **Pydantic v2** y configuración validada mediante **`pydantic-settings`** cargada exclusivamente desde `.env`.

Queda estrictamente **prohibido exponer datos sensibles** (URIs reales con credenciales o hosts privados, API keys, tokens de Discord o Hugging Face, secretos JWT, contraseñas, hashes reales o identificadores reales de servidor/roles/canales) en `specs/`, en la constitución o en los artefactos de bugs (`assessment.md`, `fix.md` y `test.md` en `.specify/bugs/`). Los servicios DEBEN emitir trazabilidad estructurada (`loguru`) y mantener pruebas automatizadas con **`pytest`**, **`pytest-asyncio`** y **`vitest`** cubriendo la integración `discord-bot` ↔ `api-agent`, la guardia de roles e hilos privados, el formato determinista de hechizos, la búsqueda aislada de historial, el workflow por nodos de personajes, la persistencia de campañas/notas en MongoDB por URI, el cliente Qdrant por URI y el CRUD del Backoffice.

## Technology Stack & Architectural Constraints

El proyecto DEBE adherirse al siguiente stack tecnológico aprobado:

- **Capa de Interfaz en Discord (`discord-bot`):** Python 3.11+, `discord.py` v2.4+ (`app_commands`, `ChannelType.private_thread`), `httpx` (`AsyncClient`) conectado exclusivamente a **`api-agent`** mediante `AGENT_API_URL` y `AGENT_API_TIMEOUT_SECONDS` (desde `.env`), `pydantic` v2, `pydantic-settings`, `motor` / `pymongo` conectado siempre mediante `MONGO_URI`.
- **Backend RAG, Orquestación y Agente (`api-agent`):** FastAPI + Uvicorn; `PyJWT` + `pwdlib[bcrypt]`; Pydantic v2; LangGraph (enrutador superior, subgrafo `rules_rag`, workflow por nodos `character_flow`, herramientas MongoDB para catálogos CSV, campañas, notas y búsqueda de historial); `httpx.AsyncClient` hacia **Ollama** (`OLLAMA_BASE_URL`, `OLLAMA_MODEL` exclusivamente en `.env`); **MongoDB siempre por URI** (`MONGO_URI` y `MONGODB_AGENT_DB` = `dmai_agent` para `api-agent`, `MONGODB_DISCORD_DB` = `dmai_discord` para `discord-bot`, con `motor` / `pymongo`).
- **Embeddings Locales y Base de Datos Vectorial:** **`BAAI/bge-m3`** (vectores densos y dispersos/léxicos); **Qdrant siempre por URI** (`QDRANT_URI` y clave opcional `QDRANT_API`) mediante `qdrant-client` (`check_compatibility=False` para endpoints remotos/cloud, y `:memory:` únicamente en pruebas aisladas); búsqueda híbrida nativa con fusión RRF, `RAG_SCORE_THRESHOLD` estricto y filtros de *payload* (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`); parseadores estructurales en Python (`markdown-it-py`, texto y CSV UTF-8).
- **Backoffice Web (Frontend Ligero):** React 18+ con TypeScript y Vite; Tailwind CSS + Lucide React; TanStack Query o `fetch` tipado con `credentials: "include"`; `@uiw/react-codemirror` con vista previa `react-markdown`.
- **Despliegue, Configuración y Calidad:** `uv` como gestor de paquetes Python; `pydantic-settings` con `.env`; Docker y Docker Compose (`discord-bot`, `api-agent`, `backoffice-web`) conectándose a Ollama (`OLLAMA_BASE_URL`), MongoDB (`MONGO_URI`) y Qdrant (`QDRANT_URI`) por entorno, con volúmenes persistentes para `./docs/manual` y `./hf_cache`; `loguru`; `pytest` + `pytest-asyncio` y `vitest`.

## Development Workflow & Quality Gates

- **Gestión de Entorno y Cero Hardcoding:** Todas las dependencias Python DEBEN gestionarse con `uv`. Las credenciales y parámetros de entorno (`DISCORD_TOKEN`, `GUILD_ID`, `PLAYER_ROLE_ID`, `SPECIALIZED_CHANNEL_ID`, `AGENT_API_URL`, `AGENT_API_TIMEOUT_SECONDS`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, `JWT_SECRET`, `MONGO_URI`, `MONGODB_AGENT_DB`, `MONGODB_DISCORD_DB`, `QDRANT_URI`, `QDRANT_API`, `HF_TOKEN` opcional y parámetros de RAG/sesión/timeout) DEBEN cargarse exclusivamente vía `pydantic-settings` desde `.env`, sin valores hardcodeados ni defaults incrustados para `OLLAMA_BASE_URL`, `OLLAMA_MODEL` ni `AGENT_API_URL`.
- **Confidencialidad en Especificaciones y Reportes de Bugs:** Ninguna especificación (`specs/**`), documento de gobernanza ni registro de incidente o bug (`assessment.md`, `fix.md`, `test.md`) puede incluir credenciales reales, tokens, claves API, URIs privadas ni identificadores reales de entorno; siempre DEBEN emplearse nombres de variables o valores ficticios claramente sanitizados.
- **Despliegue Reproducible:** Los servicios `discord-bot`, `api-agent` y `backoffice-web` DEBEN poder ejecutarse localmente con `uv` o mediante Docker Compose conectándose exclusivamente por variables de `.env` a Ollama (`OLLAMA_BASE_URL`), MongoDB (`MONGO_URI`) y Qdrant (`QDRANT_URI`), sin TinyDB.
- **Puertas de Calidad:** Ningún cambio en el flujo `discord-bot` ↔ `api-agent`, comandos e hilos privados exclusivos, formato determinista de hechizos, gestión de contexto ~8k y búsqueda de historial, workflow por nodos de personajes, persistencia de campañas/notas, grafo RAG o Backoffice se considera completo sin pasar las pruebas automatizadas correspondientes en `pytest` + `pytest-asyncio` (y `vitest` en el frontend).

## Governance

Esta constitución prevalece sobre cualquier otra práctica, documento informal o preferencia ad-hoc del proyecto. Toda especificación (`/speckit-specify`), plan técnico (`/speckit-plan`), análisis (`/speckit-analyze`), convergencia (`/speckit-converge`) y revisión de código DEBE verificar el cumplimiento de los Principios Fundamentales y del Stack Tecnológico aquí definidos.

Las enmiendas a esta constitución requieren documentar el motivo del cambio, actualizar `.specify/memory/constitution.md` y aplicar versionado semántico:
- **MAJOR:** Eliminación o redefinición incompatible de principios o restricciones arquitectónicas.
- **MINOR:** Incorporación de nuevos principios, secciones o ampliaciones materiales de alcance.
- **PATCH:** Aclaraciones de redacción, correcciones tipográficas o refinamientos sin impacto semántico.

**Version**: 4.1.0 | **Ratified**: 2026-11-26 | **Last Amended**: 2026-12-25
