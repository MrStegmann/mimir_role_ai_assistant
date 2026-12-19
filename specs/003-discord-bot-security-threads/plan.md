# Implementation Plan: Bot de Discord, Seguridad, Hilos Privados e Integración con `api-agent`

**Branch**: `003-discord-bot-security-threads` | **Date**: 2026-12-17 | **Spec**: [spec.md](spec.md)  
**Input**: Feature specification from `/specs/003-discord-bot-security-threads/spec.md`

## Summary

Actualizar el servicio `discord-bot` en Python 3.11+ (`discord.py` v2.4+, `httpx.AsyncClient`, `pydantic` v2, `pydantic-settings`, `motor`, `loguru`) dentro de `discord/` para enrutar todas las consultas de jugadores (reglas, hechizos, creación de personajes y gestión de fichas/campañas/notas) hacia **`api-agent`** (`POST {AGENT_API_URL}/agent/query` y endpoints de gestión), eliminando la conexión directa a Ollama desde `discord-bot`. La configuración de `AGENT_API_URL` (y el resto de parámetros sensibles) reside **exclusivamente en `.env`** sin valores hardcodeados ni defaults en código, fallando al arranque si falta. El bot conserva la guardia estricta de `GUILD_ID` + `PLAYER_ROLE_ID`, cola FIFO por `session_key`, rate limiting por usuario (`USER_COOLDOWN_SECONDS`), indicador `typing()` y división inteligente de mensajes `> 2000` caracteres. Además, restringe la creación, guardado y gestión de fichas, campañas y notas a comandos slash ejecutados en `SPECIALIZED_CHANNEL_ID` que crean o vinculan hilos privados no invitables (`ChannelType.private_thread`, `invitable=False`) exclusivos para el usuario creador.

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

Evaluado frente a `.specify/memory/constitution.md` (**Version 4.0.0**, enmendada el 2026-12-17):

- **I. Flujo Unificado en `api-agent`, RAG Obligatorio y Fidelidad sin Invención**: **CUMPLE** — `discord-bot` enruta el 100% de las consultas a `api-agent` (`POST {AGENT_API_URL}/agent/query`), eliminando el consumo directo de Ollama desde Discord.
- **II. Rol Único de Jugador y Aislamiento de Accesos**: **CUMPLE** — Validación de `GUILD_ID` + `PLAYER_ROLE_ID` previa a cualquier llamada a `api-agent`; comandos de creación/guardado/gestión de fichas, campañas y notas restringidos a `SPECIALIZED_CHANNEL_ID` con hilos privados (`ChannelType.private_thread`, `invitable=False`) exclusivos para el creador y persistidos en `discord_threads`.
- **III. Backoffice Ligero y Autenticación Persistida en MongoDB**: **NO APLICA** directamente a `discord-bot`.
- **IV. Inferencia Local con Ollama (Cero Hardcoding), Gestión de Contexto (~8k) y Persistencia Unificada por URI**: **CUMPLE** — `AGENT_API_URL` obligatorio en `.env` sin defaults en código; Ollama centralizado en `api-agent`; persistencia en MongoDB por `MONGO_URI`.
- **V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable**: **CUMPLE** — Esquemas Pydantic v2 en `agent_client.py` hacia `api-agent`, cero secretos en `specs/` y pruebas en `pytest` + `pytest-asyncio`.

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
│       ├── config.py            # DiscordBotSettings (AGENT_API_URL obligatorio sin defaults; MONGO_URI obligatorio; sin conexión directa a Ollama)
│       ├── auth.py              # Guardia de membresía GUILD_ID y rol PLAYER_ROLE_ID
│       ├── thread_store.py      # Persistencia MongoDB por URI (discord_threads: propietario, propósito y entidad vinculada) + caché local
│       ├── history_store.py     # Persistencia/búsqueda aislada en MongoDB (discord_session_history) por session_key
│       ├── agent_client.py      # Cliente httpx.AsyncClient hacia api-agent (POST /agent/query y gestión de fichas/campañas/notas; reemplaza ollama_client.py)
│       ├── session_queue.py     # Locks asyncio FIFO por session_key
│       ├── rate_limiter.py      # Cooldown por usuario (USER_COOLDOWN_SECONDS)
│       ├── splitter.py          # split_discord_message() con balanceo de ```
│       └── bot.py               # Intents, comandos slash (/asistente, /ficha, /campana, /notas), hilos privados exclusivos y on_message -> api-agent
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
