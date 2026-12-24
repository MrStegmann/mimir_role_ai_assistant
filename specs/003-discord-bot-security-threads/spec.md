# Feature Specification: Bot de Discord, Seguridad y Gestión de Hilos Privados

**Feature Branch**: `003-discord-bot-security-threads`

**Created**: 2026-11-27

**Updated**: 2026-12-24

**Status**: Implemented (reconciled with codebase)

**Input**: User description: "Keep `docs/scrum/sprint-3/TODO` as a context for specify" | Update (2026-12-17, Constitución v4.0.0)

## Clarifications & Audit Reconciliation (2026-12-24)

- **Conexión exclusiva en producción a `api-agent`**: `discord/src/dmai_discord/main.py` instancia `AgentClient` (`AGENT_API_URL`, `AGENT_API_TIMEOUT_SECONDS`, `AGENT_SERVICE_TOKEN` en cabecera `X-Agent-Service-Token`) y **no** instancia ni pasa `ollama_client` a `DMAIDiscordBot`.
- **Residuos legados en código** (documentados sin modificar código): `bot.py` conserva una rama de respaldo `elif self.ollama_client is not None:` para tests/uso legado; `history_store.py` aún importa `OllamaChatMessage` y `SESSION_KEY_PATTERN` desde `ollama_client.py`; `config.py` mantiene `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT_SECONDS`, `OLLAMA_TEMPERATURE` y `OLLAMA_THINK` como opcionales/legados.
- **Comandos slash implementados**: `/asistente`, `/ficha`, `/campana` y `/notas` (registrados y sincronizados en `GUILD_ID`). Todos crean hilos privados exclusivos en `SPECIALIZED_CHANNEL_ID` (`invitable=False`, `auto_archive_duration=1440`) y enrutan los mensajes a `POST /agent/query`. Aunque `AgentClient` define `create_campaign`, `list_campaigns`, `create_note` y `list_notes`, `bot.py` actualmente solo invoca `agent_client.query()`.
- **Formateador Discord (`formatter.py`)**: Limpia matemáticas LaTeX (`$$...$$` / `$...$`), convierte tablas GFM a listas de viñetas en negrita y limita el anidamiento de listas a 3 niveles (`0, 2, 4` espacios). `bot.py` además elimina `"Fuentes del manual:"` y todo lo que le sigue antes de formatear.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Guardia de Seguridad en DMs y Hilos (Priority: P1)

Como administrador del servidor, quiero que el bot verifique pertenencia a `GUILD_ID` y posesión de `PLAYER_ROLE_ID` antes de reenviar cualquier mensaje a `api-agent`.

**Acceptance Scenarios**:

1. **Given** un usuario externo al servidor o sin `PLAYER_ROLE_ID`, **When** envía un DM al bot, **Then** `check_player_authorization` (caché `guild.get_member` + respaldo `fetch_member`) devuelve `not_in_guild` o `missing_role`, responde con aviso genérico de acceso denegado y no llama a `api-agent`.
2. **Given** un usuario autorizado, **When** envía un DM, **Then** se asigna `session_key = "discord:dm:<user_id>"` y se reenvía a `api-agent`.
3. **Given** un mensaje en un hilo registrado dentro de `SPECIALIZED_CHANNEL_ID`, **When** el autor no coincide con `owner_user_id` o perdió `PLAYER_ROLE_ID`, **Then** el bot ignora el mensaje silenciosamente.

---

### User Story 2 - Comandos Slash e Hilos Privados Exclusivos (Priority: P1)

Como jugador autorizado en `SPECIALIZED_CHANNEL_ID`, quiero abrir hilos privados no invitables para consultar reglas o gestionar fichas, campañas y notas.

**Acceptance Scenarios**:

1. **Given** un jugador con `PLAYER_ROLE_ID` dentro de `SPECIALIZED_CHANNEL_ID`, **When** ejecuta `/asistente`, `/ficha`, `/campana` o `/notas`, **Then** `_create_exclusive_private_thread` crea un `ChannelType.private_thread` (`invitable=False`, `auto_archive_duration=1440`), añade solo al creador, registra la propiedad en MongoDB `discord_threads` (`thread_purpose`: `"assistant" | "character" | "campaign" | "notes"`), envía el mensaje de bienvenida y responde efímeramente con la mención al hilo.
2. **Given** una invocación fuera de `SPECIALIZED_CHANNEL_ID` o sin rol autorizado, **When** se ejecuta cualquiera de los 4 comandos, **Then** el bot rechaza con respuesta efímera sin crear hilos.

---

### User Story 3 - Integración Unificada con `api-agent` (Priority: P1)

Como operador, quiero que el bot envíe todas las consultas autorizadas a `api-agent` usando variables obligatorias en `.env` (`AGENT_API_URL`, `AGENT_API_TIMEOUT_SECONDS`, `AGENT_SERVICE_TOKEN`).

**Acceptance Scenarios**:

1. **Given** `AGENT_API_URL` configurada en `.env` (o `DOCKER_AGENT_API_URL` en Docker Compose), **When** un jugador envía un mensaje válido, **Then** `AgentClient.query()` invoca `POST {AGENT_API_URL}/agent/query` con cabecera `X-Agent-Service-Token`, `session_key`, `query` y `user_id` (omitido si es nulo, nunca `"None"`).
2. **Given** que `AGENT_API_URL`, `DISCORD_TOKEN`, `GUILD_ID`, `PLAYER_ROLE_ID`, `SPECIALIZED_CHANNEL_ID`, `MONGO_URI`, `MONGODB_DB` o `DISCORD_MAX_MESSAGE_LEN` faltan en `.env`, **When** arranca el bot, **Then** falla explícitamente en validación de `pydantic-settings`.

---

### User Story 4 - Cola FIFO, Rate Limiting, Typing y Tolerancia a Fallos (Priority: P2)

Como jugador, quiero ver el indicador "escribiendo..." mientras espero la respuesta, que mis mensajes seguidos no se pisen entre sí y recibir avisos claros ante rate limiting o errores temporales.

**Acceptance Scenarios**:

1. **Given** un intervalo `USER_COOLDOWN_SECONDS` (default `5.0`, desactivado si `<= 0`), **When** un mismo usuario envía mensajes seguidos en DM o hilo, **Then** `UserRateLimiter` rechaza en memoria con `retry_after_seconds` redondeado hacia arriba (mín. 1 s) sin llamar a `api-agent`.
2. **Given** mensajes concurrentes en la misma sesión, **When** se procesan, **Then** `SessionQueueManager.session_lock(session_key)` los serializa en FIFO con `asyncio.Lock` sin bloquear otras sesiones.
3. **Given** error de red, timeout, respuesta vacía o indisponibilidad de `api-agent`, **When** falla el envío, **Then** el bot responde un mensaje amigable y deja el hilo operativo.

---

### User Story 5 - Formateo Discord y División Inteligente de Mensajes (Priority: P2)

Como jugador, quiero leer respuestas largas y tablas de forma limpia dentro del límite de 2000 caracteres de Discord.

**Acceptance Scenarios**:

1. **Given** una respuesta de `api-agent`, **When** `bot.py` la prepara, **Then** elimina `"Fuentes del manual:"` y contenido posterior, aplica `format_for_discord()` (elimina LaTeX, convierte tablas GFM a listas con negrita y limita anidamiento de listas a 3 niveles) y guarda el intercambio en MongoDB `discord_session_history`.
2. **Given** un texto que supera `DISCORD_MAX_MESSAGE_LEN` (máx. `2000`), **When** `split_discord_message()` lo divide, **Then** prioriza `\n\n` → `\n` (sin cortar entre cabecera/separador/primera fila de tabla) → espacio → corte duro; cierra y reabre bloques ` ``` ` preservando la etiqueta de lenguaje, y repite cabecera+separador si divide una tabla GFM.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El bot DEBE validar `GUILD_ID` y `PLAYER_ROLE_ID` (`auth.py`) antes de invocar `api-agent` en DMs y en cada mensaje dentro de hilos registrados.
- **FR-002**: El bot DEBE exponer `/asistente`, `/ficha`, `/campana` y `/notas` restringidos a `SPECIALIZED_CHANNEL_ID` y `PLAYER_ROLE_ID`, creando hilos privados `invitable=False` persistidos en MongoDB `discord_threads`.
- **FR-003**: El bot DEBE enrutar las consultas de producción exclusivamente a `POST {AGENT_API_URL}/agent/query` con `X-Agent-Service-Token` (`AGENT_SERVICE_TOKEN`).
- **FR-004**: `discord-bot` DEBE persistir hilos en `discord_threads` (caché + índice único `thread_id`) e historial en `discord_session_history` (caché acotada a `SESSION_HISTORY_WINDOW`, default `10`, respaldo en caché ante `PyMongoError`).
- **FR-005**: El bot DEBE aplicar `UserRateLimiter` (`USER_COOLDOWN_SECONDS=5.0`, in-memory) y `SessionQueueManager` (FIFO por `session_key`), manteniendo el indicador "escribiendo...".
- **FR-006**: Antes de enviar a Discord, DEBE eliminar `"Fuentes del manual:"`, aplicar `format_for_discord()` y dividir con `split_discord_message()` (`max_len <= 2000`) balanceando bloques de código y cabeceras de tabla.
- **FR-007**: `main.py` DEBE aplicar `sanitizing_filter` en Loguru para redactar URIs con credenciales, tokens, JWT, bcrypt, claves `sk-`, correos, teléfonos y claves `extra` sensibles (`query`, `prompt`, `token`, `discord_token`, `agent_service_token`, etc.).

### Key Entities

- **discord_threads**: `thread_id`, `owner_user_id`, `guild_id`, `channel_id`, `session_key`, `thread_purpose` (`assistant|character|campaign|notes`), `linked_entity_id`, `created_at`, `last_activity_at`.
- **discord_session_history**: `session_key`, `role` (`user|assistant`), `content`, `created_at`.

## Success Criteria *(mandatory)*

- **SC-001**: 100% de DMs no autorizados y mensajes de terceros en hilos privados bloqueados/ignorados sin tráfico hacia `api-agent`.
- **SC-002**: 100% de consultas de producción enrutadas a `POST /agent/query` sin llamadas directas a Ollama.
- **SC-003**: 100% de respuestas largas entregadas en fragmentos `<= 2000` caracteres con bloques de código correctamente cerrados/reabiertos.
- **SC-004**: 100% de errores/timeouts manejados sin dejar el hilo inutilizable.

## Assumptions

- Alineada con Constitución v4.0.0. Los parámetros legados `OLLAMA_*` en `discord/src/dmai_discord/config.py` y el fallback `ollama_client.py` no se activan en producción.
- El permiso `Manage Threads` debe estar deshabilitado para `PLAYER_ROLE_ID` en `SPECIALIZED_CHANNEL_ID` (documentado en `docs/deployment/discord-setup.md`).
