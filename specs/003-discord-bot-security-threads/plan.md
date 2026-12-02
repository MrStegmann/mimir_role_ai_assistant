# Implementation Plan: Bot de Discord, Seguridad, Hilos Privados y Consumo Directo de Ollama

**Branch**: `003-discord-bot-security-threads` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)  
**Input**: Feature specification from `/specs/003-discord-bot-security-threads/spec.md`

## Summary

Actualizar y completar el servicio `discord-bot` en Python 3.11+ (`discord.py` v2.4+, `httpx.AsyncClient`, `pydantic` v2, `pydantic-settings`, `motor`, `loguru`) dentro de `discord/` para conectarse **directamente al LLM local de Ollama** ejecutándose en el mismo equipo mediante `POST {OLLAMA_BASE_URL}/api/chat` (`stream: false`), eliminando la dependencia de `api-agent` en el flujo conversacional de Discord. La ubicación y modelo de Ollama (`OLLAMA_BASE_URL` y `OLLAMA_MODEL`) se configuran **exclusivamente en `.env`** sin ningún valor hardcodeado ni por defecto en el código fuente, fallando de forma explícita al arranque si faltan o están vacíos. El bot mantiene la guardia estricta de pertenencia a `GUILD_ID` y rol `PLAYER_ROLE_ID` antes de cualquier llamada al LLM, el comando `/asistente` exclusivo de `SPECIALIZED_CHANNEL_ID` con hilos privados no invitables (`ChannelType.private_thread`, `invitable=False`) persistidos en MongoDB por URI (`discord_threads`), historial conversacional estrictamente aislado por `session_key` (`discord:thread:<id>` y `discord:dm:<id>`) persistido en MongoDB (`discord_session_history`), cola FIFO por sesión con `typing()`, manejo elegante de errores de Ollama y división inteligente de respuestas `> 2000` caracteres preservando bloques ` ``` `.

## Technical Context

**Language/Version**: Python 3.11+  
**Primary Dependencies**: `discord.py>=2.4.0`, `httpx>=0.27.0`, `pydantic>=2.7.0`, `pydantic-settings>=2.2.0`, `motor>=3.4.0`, `pymongo>=4.7.0`, `loguru>=0.7.2`  
**Storage**: **MongoDB siempre a través de URI** (`MONGO_URI` y `MONGODB_DB` vía `motor`), con colecciones `discord_threads` (propiedad `thread_id <-> owner_user_id`) y `discord_session_history` (historial conversacional aislado por `session_key`), ambas con caché en memoria *read-through*; sin TinyDB ni archivos JSON locales  
**Testing**: `pytest>=8.0.0`, `pytest-asyncio>=0.23.0` (mocks/dobles de `discord.py`, `httpx.MockTransport` para Ollama `/api/chat`, colección MongoDB en memoria, pruebas de validación estricta de `.env` y auditoría anti-hardcoding)  
**Target Platform**: Ejecución local con `uv` en el mismo equipo que Ollama y/o contenedor Linux (`python:3.11-slim` vía Docker Compose `discord-bot` con `extra_hosts` hacia el host para conectividad cuando se configure en `.env`)  
**Project Type**: Servicio de bot asíncrono (`discord-bot`) conectado directamente por HTTP a la instancia local de Ollama  
**Performance Goals**: Creación de hilo privado y bienvenida en `< 3s` (SC-002); rechazo local de DMs no autorizados en `< 100ms` con 0 llamadas a Ollama (SC-001); aislamiento del 100% de mensajes de terceros en hilos privados (SC-003)  
**Constraints**: Cero valores hardcodeados ni defaults en código para `OLLAMA_BASE_URL` y `OLLAMA_MODEL` (SC-007); límite estricto de 2000 caracteres por mensaje en Discord con balanceo de ` ``` ` (SC-004); timeout HTTP configurable por entorno (`OLLAMA_TIMEOUT_SECONDS`) sin bloquear el *event loop* ni otras sesiones; conexión a MongoDB obligatoriamente por URI (`MONGO_URI`); cero exposición de credenciales, tokens, URLs reales o IDs en `specs/`; sin `Manage Threads` para jugadores en `SPECIALIZED_CHANNEL_ID`  
**Scale/Scope**: Servidor único de rol (`GUILD_ID`), múltiples sesiones concurrentes aisladas por `session_key` (`discord:thread:<id>` y `discord:dm:<id>`) con cola FIFO por sesión y ventana de historial acotada (`SESSION_HISTORY_WINDOW`)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Evaluado frente a `.specify/memory/constitution.md` (**Version 3.0.0**, enmendada el 2026-12-02):

- **I. RAG Obligatorio en Agente y Consumo Directo Controlado en Discord**: **CUMPLE** — En `discord-bot`, el bot se conecta directamente al LLM local de Ollama en el mismo equipo sin requerir `api-agent` como intermediario, manteniendo el historial conversacional estrictamente aislado por sesión (hilo privado o DM por usuario) y enviando dicho contexto en cada petición a `POST {OLLAMA_BASE_URL}/api/chat`. El servicio `api-agent` y el Backoffice conservan intacto su grafo LangGraph + Qdrant RAG.
- **II. Rol Único de Jugador y Aislamiento de Accesos**: **CUMPLE** — Todos los usuarios autorizados operan bajo el único perfil de jugador validado por `GUILD_ID` + `PLAYER_ROLE_ID` (`discord.py` v2.4+) **antes** de realizar cualquier llamada a Ollama (`OLLAMA_BASE_URL`); sin comandos de Máster; aislamiento en DMs y en `ChannelType.private_thread` (`invitable=False`) creados exclusivamente mediante `/asistente` en `SPECIALIZED_CHANNEL_ID`, persistidos en `discord_threads` y con revalidación de propietario y rol en cada mensaje.
- **III. Backoffice Ligero y Autenticación Persistida en MongoDB**: **NO APLICA** directamente a esta feature (no altera el Backoffice ni las rutas `/admin/*`, ni colisiona con sus colecciones `users`, `sessions` y `messages`).
- **IV. Inferencia Local con Ollama (Cero Hardcoding en Código) y Persistencia Unificada por URI**: **CUMPLE** — `OLLAMA_BASE_URL` y `OLLAMA_MODEL` son obligatorias exclusivamente en `.env` sin valores hardcodeados ni defaults en `discord/src/` ni `docker-compose.yml`, provocando fallo explícito e inmediato al arranque si faltan o están vacías. La persistencia de propiedad de hilos (`discord_threads`) y del historial conversacional (`discord_session_history`) reside exclusivamente en MongoDB conectado vía `MONGO_URI` + `MONGODB_DB` (`motor`), sin TinyDB ni archivos JSON locales.
- **V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable**: **CUMPLE** — La comunicación HTTP con Ollama (`httpx.AsyncClient`) se rige por esquemas Pydantic v2 (`OllamaChatMessage`, `OllamaChatRequest`, `OllamaResponseMessage`, `OllamaChatResponse`) y configuración validada en `pydantic-settings`; cero datos sensibles o literales de entorno en `specs/`; trazabilidad estructurada en `loguru`; pruebas automatizadas en `pytest` + `pytest-asyncio` cubriendo Ollama, historial aislado, fail-fast de `.env` sin hardcoding, guardia de roles, MongoDB por URI y splitter.

*Post-Design Re-check*: Todos los artefactos generados ([research.md](research.md), [data-model.md](data-model.md), [contracts/discord-bot-contracts.md](contracts/discord-bot-contracts.md) y [quickstart.md](quickstart.md)) cumplen íntegramente la Constitución v3.0.0 sin violaciones ni excepciones pendientes. (Nota: la nota histórica de alineación con v2.0.0 en `spec.md` quedó resuelta tras la ratificación de la Constitución v3.0.0.)

## Project Structure

### Documentation (this feature)

```text
specs/003-discord-bot-security-threads/
├── plan.md              # Este archivo (Phase 0/1)
├── research.md          # Decisiones técnicas y de arquitectura (Phase 0)
├── data-model.md        # Entidades MongoDB (discord_threads, discord_session_history), settings y esquemas Ollama (Phase 1)
├── quickstart.md        # Guía de configuración en Discord/Ollama y validación E2E (Phase 1)
├── contracts/
│   └── discord-bot-contracts.md  # Contratos de comandos, eventos, HTTP Ollama /api/chat, .env y splitter (Phase 1)
└── tasks.md             # Lista de tareas ejecutables (Phase 2 — actualizar vía /speckit-tasks)
```

### Source Code (repository root)

```text
discord/
├── Dockerfile
├── pyproject.toml
├── src/
│   └── dmai_discord/
│       ├── __init__.py
│       ├── main.py              # Arranque, validación fail-fast de .env, AsyncIOMotorClient compartido y cierre limpio de OllamaClient + MongoDB
│       ├── config.py            # DiscordBotSettings (OLLAMA_BASE_URL y OLLAMA_MODEL obligatorios sin defaults; MONGO_URI obligatorio; sin AGENT_API_*)
│       ├── auth.py              # Guardia de membresía GUILD_ID y rol PLAYER_ROLE_ID
│       ├── thread_store.py      # Persistencia MongoDB por URI (discord_threads) + caché local
│       ├── history_store.py     # Persistencia MongoDB por URI (discord_session_history) aislada por session_key + ventana
│       ├── ollama_client.py     # Cliente httpx.AsyncClient hacia POST {OLLAMA_BASE_URL}/api/chat con esquemas Pydantic v2 y errores tipados (reemplaza agent_client.py)
│       ├── session_queue.py     # Locks asyncio FIFO por session_key
│       ├── rate_limiter.py      # Cooldown por usuario (USER_COOLDOWN_SECONDS)
│       ├── splitter.py          # split_discord_message() con balanceo de ```
│       └── bot.py               # Intents, slash command /asistente, on_message DM/hilos, historial aislado e integración Ollama
└── tests/
    ├── conftest.py              # Dobles de Discord, FakeInMemoryCollection (con insert_many/find/sort/limit) y fixtures sin secretos reales
    ├── unit/
    │   ├── test_config.py       # Validación estricta de OLLAMA_BASE_URL/OLLAMA_MODEL en .env (con _env_file=None) y auditoría cero-hardcoding
    │   ├── test_auth.py         # Guardia de GUILD_ID + PLAYER_ROLE_ID
    │   ├── test_splitter.py     # División <= 2000 chars y balanceo de ```
    │   ├── test_session_queue.py# Cola FIFO por session_key y concurrencia entre sesiones
    │   ├── test_rate_limiter.py # Cooldown por usuario (actualizado a variables OLLAMA_* de DiscordBotSettings)
    │   ├── test_ollama_client.py# Contratos Pydantic v2, /api/chat, timeouts, 404 modelo, 429, red y respuesta vacía (reemplaza test_agent_client.py)
    │   ├── test_history_store.py# Aislamiento por session_key, ventana deslizante, orden determinista y persistencia MongoDB
    │   └── test_thread_store.py # Persistencia discord_threads en MongoDB
    └── integration/
        └── test_bot_handlers.py # Flujos completos DM, /asistente, hilos privados, historial aislado entre hilos y fallos de Ollama

docs/
└── deployment/
    └── discord-setup.md         # Guía de intents, permisos de SPECIALIZED_CHANNEL_ID (sin Manage Threads) y conexión local con Ollama

README.md                        # Actualización de la sección discord-bot (conexión directa a Ollama vía .env)
docker-compose.yml               # Servicio discord-bot desacoplado de api-agent, leyendo .env sin defaults de Ollama y con extra_hosts
.env.example                     # Claves vacías OLLAMA_BASE_URL= y OLLAMA_MODEL= más parámetros sanitizados del bot y MongoDB
```

**Structure Decision**: Se mantiene el paquete aislado `discord/` (`src/dmai_discord/`) completamente desacoplado de `api-agent` y de sus dependencias pesadas de PyTorch/Transformers. Se elimina `agent_client.py` (y `test_agent_client.py`), reemplazándolo por `ollama_client.py` (y `test_ollama_client.py`), se añade `history_store.py` compartiendo el mismo `AsyncIOMotorClient` conectado por `MONGO_URI`, se actualizan `conftest.py`, `test_rate_limiter.py`, `README.md`, `.env.example`, `docs/deployment/discord-setup.md` y se desacopla el servicio `discord-bot` de `api-agent` en `docker-compose.yml`.

## Complexity Tracking

No hay violaciones a la Constitución v3.0.0 que requieran justificación ni excepciones.
