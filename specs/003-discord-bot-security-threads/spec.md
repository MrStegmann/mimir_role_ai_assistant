# Feature Specification: Bot de Discord, Seguridad y Gestión de Hilos Privados

**Feature Branch**: `003-discord-bot-security-threads`

**Created**: 2026-11-27

**Updated**: 2026-12-24

**Status**: Implemented (reconciled with codebase)

**Input**: User description: "Keep `docs/scrum/sprint-3/TODO` as a context for specify" | Update (2026-12-17, Constitución v4.0.0)

## Clarifications & Audit Reconciliation (2026-12-24)

- **Conexión exclusiva en producción a `api-agent`**: `discord/src/dmai_discord/main.py` instancia `AgentClient` (`AGENT_API_URL`, `AGENT_API_TIMEOUT_SECONDS`, `AGENT_SERVICE_TOKEN` en cabecera `X-Agent-Service-Token`) y **no** instancia ni pasa `ollama_client` a `DMAIDiscordBot`.
- **Residuos legados en código** (documentados sin modificar código): `bot.py` conserva una rama de respaldo `elif self.ollama_client is not None:` para tests/uso legado; `history_store.py` aún importa `OllamaChatMessage` y `SESSION_KEY_PATTERN` desde `ollama_client.py`; `config.py` mantiene `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT_SECONDS`, `OLLAMA_TEMPERATURE` y `OLLAMA_THINK` como opcionales/legados.
- **Comandos slash de producción (configuración inicial dinámica)**:
  - `/set-channel [channel]`: Establece el único canal del servidor donde Mimir responderá. El parámetro `channel` es opcional (`discord.TextChannel`, seleccionable con `#`); si se omite, se usa el canal desde donde se lanzó el comando. Requiere permiso de administrador y pertenencia a `GUILD_ID`.
  - `/set-rol <rol>`: Establece el rol (`discord.Role`, seleccionable con `@`) requerido para hablar con Mimir tanto en el canal del servidor como por MD. Requiere permiso de administrador y pertenencia a `GUILD_ID`.
  - Los comandos `/asistente`, `/ficha`, `/campana` y `/notas` permanecen registrados pero **deshabilitados**, respondiendo siempre de forma efímera y determinista: `"Este comando no está habilitado actualmente"`.
- **Hilos privados deshabilitados**: Actualmente no se habilita la creación ni el enrutamiento de hilos privados por usuario; el bot opera únicamente en el canal configurado (con `session_key = discord:thread:<channel_id>:<user_id>`) y por MD (`session_key = discord:dm:<user_id>`).
- **Guardia de configuración inicial**: Sin ambos valores (`channel_id` y `role_id`) persistidos en MongoDB (`discord_bot_config`), el bot **jamás** envía mensajes al LLM y responde siempre de forma determinista: `"Debes establecer las configuraciones iniciales antes de poder hablar con Mimir"`.
- **Variables `.env` opcionales/legadas**: `PLAYER_ROLE_ID` y `SPECIALIZED_CHANNEL_ID` pasan a ser opcionales/legadas en `DiscordBotSettings` y no se usan como configuración inicial activa; la configuración activa vive en MongoDB `discord_bot_config`.
- **Formateador Discord (`formatter.py`)**: Limpia matemáticas LaTeX (`$$...$$` / `$...$`), convierte tablas GFM a listas de viñetas en negrita y limita el anidamiento de listas a 3 niveles (`0, 2, 4` espacios). `bot.py` además elimina `"Fuentes del manual:"` y todo lo que le sigue antes de formatear.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Configuración Inicial y Guardia de Seguridad en Canal Único y DMs (Priority: P1)

Como administrador del servidor, quiero configurar dinámicamente el canal permitido y el rol requerido mediante `/set-channel` y `/set-rol`, garantizando que el bot jamás invoque al LLM sin configuración inicial completa y que verifique pertenencia a `GUILD_ID` y posesión del rol configurado antes de responder en el canal o por MD.

**Acceptance Scenarios**:

1. **Given** que `discord_bot_config` no tiene configurados tanto `channel_id` como `role_id`, **When** un usuario envía un MD o menciona/escribe al bot en el canal ya fijado, **Then** el bot responde de forma determinista `"Debes establecer las configuraciones iniciales antes de poder hablar con Mimir"` sin llamar a `api-agent`.
2. **Given** configuración completa, **When** un usuario externo al servidor o sin el rol configurado envía un MD o escribe en el canal permitido, **Then** `check_player_authorization` devuelve `not_in_guild` o `missing_role`, responde con aviso genérico de acceso denegado y no llama a `api-agent`.
3. **Given** un usuario autorizado, **When** envía un MD o escribe en el canal configurado, **Then** se asigna `session_key = "discord:dm:<user_id>"` (MD) o `session_key = "discord:thread:<channel_id>:<user_id>"` (canal) y se reenvía a `api-agent`.
4. **Given** un mensaje en otro canal del servidor o en cualquier hilo privado, **When** llega a `on_message`, **Then** el bot ignora el mensaje silenciosamente.

---

### User Story 2 - Comandos de Configuración Inicial y Deshabilitación de Comandos Extras (Priority: P1)

Como administrador en `GUILD_ID`, quiero configurar el bot con `/set-channel` y `/set-rol` y mantener deshabilitados todos los comandos extras sin crear hilos privados.

**Acceptance Scenarios**:

1. **Given** un administrador en `GUILD_ID`, **When** ejecuta `/set-channel [channel]`, **Then** persiste `channel_id` en MongoDB `discord_bot_config` (usando el canal actual si se omite `channel`) y confirma efímeramente.
2. **Given** un administrador en `GUILD_ID`, **When** ejecuta `/set-rol <rol>`, **Then** persiste `role_id` en MongoDB `discord_bot_config` y confirma efímeramente.
3. **Given** cualquier usuario, **When** ejecuta `/asistente`, `/ficha`, `/campana` o `/notas`, **Then** el bot responde efímeramente `"Este comando no está habilitado actualmente"` sin crear hilos ni llamar al LLM.
4. **Given** un usuario sin permiso `Administrator`, **When** ejecuta `/set-channel` o `/set-rol`, **Then** el bot rechaza efímeramente sin modificar la configuración.

---

### User Story 3 - Integración Unificada con `api-agent` (Priority: P1)

Como operador, quiero que el bot envíe todas las consultas autorizadas a `api-agent` usando variables obligatorias en `.env` (`AGENT_API_URL`, `AGENT_API_TIMEOUT_SECONDS`, `AGENT_SERVICE_TOKEN`).

**Acceptance Scenarios**:

1. **Given** `AGENT_API_URL` configurada en `.env` (o `DOCKER_AGENT_API_URL` en Docker Compose), **When** un jugador envía un mensaje válido, **Then** `AgentClient.query()` invoca `POST {AGENT_API_URL}/agent/query` con cabecera `X-Agent-Service-Token`, `session_key`, `query` y `user_id` (omitido si es nulo, nunca `"None"`).
2. **Given** que `AGENT_API_URL`, `DISCORD_TOKEN`, `GUILD_ID`, `MONGO_URI`, `MONGODB_DB` o `DISCORD_MAX_MESSAGE_LEN` faltan en `.env`, **When** arranca el bot, **Then** falla explícitamente en validación de `pydantic-settings`. (`PLAYER_ROLE_ID` y `SPECIALIZED_CHANNEL_ID` son opcionales/legados y no se requieren en `.env`.)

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

- **FR-001**: El bot DEBE exigir configuración inicial completa en MongoDB `discord_bot_config` (`channel_id` y `role_id`); sin ella, jamás llamará al LLM y responderá `"Debes establecer las configuraciones iniciales antes de poder hablar con Mimir"`.
- **FR-002**: El bot DEBE validar `GUILD_ID` y el `role_id` configurado (`auth.py`) antes de invocar `api-agent` tanto en el canal único configurado como en DMs.
- **FR-003**: El bot DEBE exponer `/set-channel [channel]` (opcional, defecto canal actual, seleccionable con `#`) y `/set-rol <rol>` (seleccionable con `@`), restringidos a administradores de `GUILD_ID`, y DEBE responder `"Este comando no está habilitado actualmente"` a `/asistente`, `/ficha`, `/campana` y `/notas`, manteniendo deshabilitada la creación de hilos privados.
- **FR-004**: El bot DEBE enrutar las consultas de producción exclusivamente a `POST {AGENT_API_URL}/agent/query` con `X-Agent-Service-Token` (`AGENT_SERVICE_TOKEN`).
- **FR-005**: `discord-bot` DEBE persistir la configuración inicial en `discord_bot_config` (índice único `guild_id`), conservar el esquema legado `discord_threads` e historial en `discord_session_history` (caché acotada a `SESSION_HISTORY_WINDOW`, default `10`, respaldo en caché ante `PyMongoError`).
- **FR-006**: El bot DEBE aplicar `UserRateLimiter` (`USER_COOLDOWN_SECONDS=5.0`, in-memory) y `SessionQueueManager` (FIFO por `session_key`), manteniendo el indicador "escribiendo...".
- **FR-007**: Antes de enviar a Discord, DEBE eliminar `"Fuentes del manual:"`, aplicar `format_for_discord()` y dividir con `split_discord_message()` (`max_len <= 2000`) balanceando bloques de código y cabeceras de tabla.
- **FR-008**: `main.py` DEBE aplicar `sanitizing_filter` en Loguru para redactar URIs con credenciales, tokens, JWT, bcrypt, claves `sk-`, correos, teléfonos y claves `extra` sensibles (`query`, `prompt`, `token`, `discord_token`, `agent_service_token`, etc.).

### Key Entities

- **discord_bot_config**: `guild_id`, `channel_id`, `role_id`, `updated_at`, `updated_by_user_id`.
- **discord_threads** (legado / inactivo en producción): `thread_id`, `owner_user_id`, `guild_id`, `channel_id`, `session_key`, `thread_purpose` (`assistant|character|campaign|notes`), `linked_entity_id`, `created_at`, `last_activity_at`.
- **discord_session_history**: `session_key`, `role` (`user|assistant`), `content`, `created_at`.

## Success Criteria *(mandatory)*

- **SC-001**: 100% de DMs no autorizados y mensajes de terceros en hilos privados bloqueados/ignorados sin tráfico hacia `api-agent`.
- **SC-002**: 100% de consultas de producción enrutadas a `POST /agent/query` sin llamadas directas a Ollama.
- **SC-003**: 100% de respuestas largas entregadas en fragmentos `<= 2000` caracteres con bloques de código correctamente cerrados/reabiertos.
- **SC-004**: 100% de errores/timeouts manejados sin dejar el hilo inutilizable.

## Assumptions

- Alineada con Constitución v4.0.0. Los parámetros legados `OLLAMA_*` en `discord/src/dmai_discord/config.py` y el fallback `ollama_client.py` no se activan en producción.
- El permiso `Manage Threads` debe estar deshabilitado para `PLAYER_ROLE_ID` en `SPECIALIZED_CHANNEL_ID` (documentado en `docs/deployment/discord-setup.md`).
