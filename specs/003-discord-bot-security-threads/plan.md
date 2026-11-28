# Implementation Plan: Bot de Discord, Seguridad y Gestión de Hilos Privados

**Branch**: `003-discord-bot-security-threads` | **Date**: 2026-11-27 | **Spec**: [spec.md](file:///d:/Github/DMAI/specs/003-discord-bot-security-threads/spec.md)  
**Input**: Feature specification from `/specs/003-discord-bot-security-threads/spec.md`

## Summary

Implementar el servicio `discord-bot` en Python 3.11+ (`discord.py` v2.4+, `httpx.AsyncClient`, `pydantic-settings`, `motor`, `loguru`) dentro de `discord/` para exponer el asistente RAG de `api-agent` a jugadores autorizados en Discord. El bot aplica una guardia estricta de pertenencia a `GUILD_ID` y posesión de `PLAYER_ROLE_ID` en mensajes directos (DM) e hilos privados, habilita el comando `/asistente` exclusivamente en `SPECIALIZED_CHANNEL_ID` creando hilos privados no invitables (`ChannelType.private_thread`, `invitable=False`) persistidos en **MongoDB conectado siempre por URI** (`MONGO_URI` y `MONGODB_DB`, colección `discord_threads`), encola consultas secuencialmente por `session_key` (`discord:thread:<id>` y `discord:dm:<id>`) manteniendo el indicador `typing()`, y divide respuestas largas (`> 2000` caracteres) preservando párrafos, líneas y bloques de código Markdown (` ``` `).

## Technical Context

**Language/Version**: Python 3.11+  
**Primary Dependencies**: `discord.py>=2.4.0`, `httpx>=0.27.0`, `pydantic>=2.7.0`, `pydantic-settings>=2.2.0`, `motor>=3.4.0`, `pymongo>=4.7.0`, `loguru>=0.7.2`  
**Storage**: **MongoDB siempre a través de URI** (`MONGO_URI` y `MONGODB_DB`, colección `discord_threads` para propiedad `thread_id <-> owner_user_id`; `api-agent` persiste `character_sessions` y `characters` en la misma instancia MongoDB vía URI; sin TinyDB)  
**Testing**: `pytest>=8.0.0`, `pytest-asyncio>=0.23.0` (mocks/dobles de `discord.py`, `httpx.MockTransport` y MongoDB en memoria/mock sin credenciales reales)  
**Target Platform**: Linux container (`python:3.11-slim` vía Docker Compose `discord-bot`) y ejecución local con `uv`  
**Project Type**: Servicio de bot asíncrono (`discord-bot`) integrado por HTTP con el servicio `api-agent`  
**Performance Goals**: Creación de hilo privado y bienvenida en `< 3s` (SC-002); rechazo local de DMs no autorizados en `< 100ms` sin tráfico hacia `api-agent` (SC-001)  
**Constraints**: Límite estricto de 2000 caracteres por mensaje en Discord; timeout HTTP configurable (`AGENT_API_TIMEOUT_SECONDS=120.0`) hacia `api-agent` sin bloquear el event loop ni otras sesiones; conexión a MongoDB obligatoriamente por URI (`MONGO_URI`); cero exposición de tokens o IDs reales en especificaciones; sin `Manage Threads` para jugadores en `SPECIALIZED_CHANNEL_ID`  
**Scale/Scope**: Servidor único de rol (`GUILD_ID`), sesiones concurrentes múltiples aisladas por `session_key` con cola secuencial por sesión

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Cero Invención y RAG Obligatorio (Tool-First)**: CUMPLE — El bot no genera respuestas por su cuenta; toda consulta autorizada se delega íntegramente a `api-agent` (`POST /agent/query`), donde LangGraph aplica RAG Tool-First contra Qdrant por URI y corte fijo.
- **II. Rol Único de Jugador y Aislamiento de Accesos**: CUMPLE — Perfil uniforme de jugador validado mediante `GUILD_ID` + `PLAYER_ROLE_ID` (`discord.py` v2.4+); sin comandos de Máster; aislamiento en DMs y `ChannelType.private_thread` en `SPECIALIZED_CHANNEL_ID` con `invitable=False` y verificación de propietario en cada mensaje.
- **III. Backoffice Ligero y Autenticación Persistida en MongoDB**: NO APLICA directamente a esta feature (sin cambios al Backoffice ni rutas `/admin/*`).
- **IV. Inferencia Ultraligera Fija y Persistencia Unificada por URI**: CUMPLE — La persistencia de sesiones de hilos (`discord_threads`) reside en MongoDB conectado siempre mediante `MONGO_URI` (`motor`), sin contenedores locales obligatorios de base de datos ni uso de TinyDB.
- **V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable**: CUMPLE — Comunicación con `api-agent` vía `httpx.AsyncClient` con esquemas Pydantic v2; configuración tipada vía `pydantic-settings` desde `.env` (`SecretStr` para `DISCORD_TOKEN`); cero exposición de secretos en `specs/`; trazabilidad con `loguru`; pruebas automatizadas con `pytest` + `pytest-asyncio`.

*Post-Design Re-check*: Todos los artefactos (`research.md`, `data-model.md`, `contracts/discord-bot-contracts.md`, `quickstart.md` y `tasks.md`) cumplen la Constitución v2.0.0 sin excepciones.

## Project Structure

### Documentation (this feature)

```text
specs/003-discord-bot-security-threads/
├── plan.md              # Este archivo
├── research.md          # Decisiones de arquitectura e investigación (Phase 0)
├── data-model.md        # Entidades MongoDB por URI y modelos de configuración/dominio (Phase 1)
├── quickstart.md        # Guía de configuración en Discord, permisos y validación E2E (Phase 1)
├── contracts/
│   └── discord-bot-contracts.md  # Contratos de comandos, eventos, HTTP y splitter (Phase 1)
└── tasks.md             # Lista de tareas ejecutables (Phase 2)
```

### Source Code (repository root)

```text
discord/
├── Dockerfile
├── pyproject.toml
├── src/
│   └── dmai_discord/
│       ├── __init__.py
│       ├── main.py              # Punto de entrada y ciclo de vida del bot
│       ├── config.py            # DiscordBotSettings (pydantic-settings con MONGO_URI obligatorio)
│       ├── auth.py              # Guardia de membresía GUILD_ID y rol PLAYER_ROLE_ID
│       ├── thread_store.py      # Persistencia MongoDB por URI (discord_threads) + caché local
│       ├── agent_client.py      # Cliente httpx.AsyncClient hacia POST /agent/query
│       ├── session_queue.py     # Locks asyncio por session_key (cola secuencial)
│       ├── splitter.py          # split_discord_message() con balanceo de ```
│       └── bot.py               # Intents, slash command /asistente y manejador on_message
└── tests/
    ├── conftest.py
    ├── unit/
    │   ├── test_auth.py
    │   ├── test_splitter.py
    │   ├── test_session_queue.py
    │   ├── test_agent_client.py
    │   └── test_thread_store.py
    └── integration/
        └── test_bot_handlers.py

docs/
└── deployment/
    └── discord-setup.md         # Guía de permisos del canal (sin Manage Threads) e intents

docker-compose.yml               # Servicio discord-bot dependiente de api-agent y conectado a MONGO_URI
.env.example                     # Variables sanitizadas DISCORD_TOKEN, GUILD_ID, PLAYER_ROLE_ID, SPECIALIZED_CHANNEL_ID, MONGO_URI, AGENT_API_*
```

**Structure Decision**: Se mantiene el módulo aislado `discord/` (`src/dmai_discord/`) desacoplado de las dependencias de PyTorch/Transformers de `api-agent`, compartiendo únicamente el contrato HTTP y la base de datos MongoDB conectada por `MONGO_URI`.

## Complexity Tracking

No hay violaciones a la constitución que justifiquen excepciones.
