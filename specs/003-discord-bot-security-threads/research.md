# Phase 0 Research: Bot de Discord, Seguridad y Gestión de Hilos Privados

**Feature**: `003-discord-bot-security-threads`  
**Date**: 2026-11-27  
**Spec**: [spec.md](file:///d:/Github/DMAI/specs/003-discord-bot-security-threads/spec.md)

## 1. Almacenamiento persistente de asociación `thread_id` <-> `user_id` en MongoDB vía URI

- **Decision**: Almacenar los registros de propiedad de hilos privados (`discord_threads`) en **MongoDB conectado siempre a través de URI** (`MONGO_URI` —con alias `MONGODB_URI`— y `MONGODB_DB`) desde el servicio `discord-bot` usando `motor` (`AsyncIOMotorClient`), complementado con una caché en memoria de lectura rápida.
- **Rationale**:
  - La Constitución v2.0.0 elimina por completo TinyDB y establece MongoDB conectado por URI como único almacén de aplicación compartido entre servicios (`users`, `documents`, `sessions`, `messages`, `character_sessions`, `characters` y `discord_threads`), sin requerir contenedores locales de base de datos en `docker-compose.yml`.
  - Guardar `discord_threads` en MongoDB permite que el bot recupere el propietario de cualquier hilo tras un reinicio sin depender de llamadas HTTP adicionales a `api-agent` antes de validar la autorización en `on_message`.
- **Alternatives considered**:
  - *Archivos JSON locales compartidos*: Prohibido por la Constitución v2.0.0 y propenso a condiciones de carrera entre contenedores.
  - *Nuevos endpoints CRUD de hilos en `api-agent`*: Descartado para mantener `api-agent` desacoplado de detalles de transporte de Discord.

## 2. Identificadores de sesión (`session_key`) y contrato con `api-agent`

- **Decision**: Reutilizar sin cambios el contrato existente `POST /agent/query` de `api-agent` enviando:
  - Para hilos privados: `session_key = f"discord:thread:{thread.id}"`
  - Para mensajes directos (DM) autorizados: `session_key = f"discord:dm:{author.id}"`
- **Rationale**:
  - En `agent/src/dmai_agent/persistence/schemas.py`, `SESSION_KEY_PATTERN` valida `^(discord:thread:[A-Za-z0-9_-]+|discord:dm:[A-Za-z0-9_-]+|admin:[A-Za-z0-9_-]+)$` y `derive_channel_type()` clasifica automáticamente `discord_thread` y `discord_dm`.
  - Cumple FR-008 y la clarificación de sesión DM persistente por usuario sin requerir modificaciones en `api-agent`.
- **Alternatives considered**:
  - *Crear un nuevo endpoint `/discord/query` en `api-agent`*: Innecesario; duplicaría el contrato existente.

## 3. Guardia de autorización (`GUILD_ID` + `PLAYER_ROLE_ID`) e Intents de Discord

- **Decision**: Inicializar `discord.Client` / `commands.Bot` con `discord.Intents.default()` activando explícitamente `intents.members = True` (`GUILD_MEMBERS`) e `intents.message_content = True` (`MESSAGE_CONTENT`). Implementar un módulo `auth.py` que valide membresía y rol consultando primero caché (`guild.get_member`) y haciendo fallback a API (`guild.fetch_member`), manejando `discord.NotFound` y `discord.HTTPException`.
- **Rationale**:
  - Sin `GUILD_MEMBERS`, `guild.members` y `get_member()` no reflejan de forma fiable los roles en DMs; sin `MESSAGE_CONTENT`, `message.content` llega vacío en canales e hilos del servidor.
  - Re-evaluar membresía y rol tanto en DMs como en cada mensaje dentro de un hilo privado registrado garantiza el cumplimiento del caso límite de revocación de rol en caliente, sin filtrar detalles internos (`GUILD_ID`, `PLAYER_ROLE_ID`) en los mensajes de rechazo.
- **Alternatives considered**:
  - *Confiar solo en `get_member` en caché*: Descartado por riesgo de caché desactualizada tras cambios recientes de rol.

## 4. Concurrencia por sesión y cola secuencial de mensajes

- **Decision**: Implementar un `SessionQueueManager` basado en `asyncio.Lock` indexado por `session_key` (un lock por cada hilo o DM de usuario). En `on_message`, una vez validada la autorización, el manejador adquiere el lock de su `session_key`, activa `async with message.channel.typing():`, invoca a `api-agent` y envía la respuesta fragmentada.
- **Rationale**:
  - Encola las peticiones de una misma sesión en orden FIFO de llegada sin bloquear el bucle de eventos ni otras sesiones concurrentes.
  - Evita condiciones de carrera sobre el estado de la ficha de personaje y el historial en MongoDB cuando un jugador envía dos mensajes seguidos.
- **Alternatives considered**:
  - *`asyncio.Queue` + worker task por sesión*: Funcionalmente equivalente, pero añade gestión compleja de tareas en segundo plano.

## 5. Comunicación asíncrona HTTP, timeouts y manejo de errores

- **Decision**: Encapsular las llamadas a `api-agent` en un cliente `AgentClient` usando un único `httpx.AsyncClient` compartido durante el ciclo de vida del bot, con `timeout` configurable mediante `AGENT_API_TIMEOUT_SECONDS` (por defecto `120.0` s). Capturar `httpx.TimeoutException`, `httpx.RequestError` y `httpx.HTTPStatusError` (incluidos `429`, `4xx` y `5xx`) devolviendo mensajes amigables en español sin romper la sesión ni exponer URIs internas.
- **Rationale**:
  - Reutilizar `httpx.AsyncClient` aprovecha el pool de conexiones HTTP hacia `api-agent` y acomoda el calentamiento inicial en segundo plano del modelo ultraligero `Qwen/Qwen2.5-0.5B-Instruct` si la primera petición ocurre nada más arrancar.
- **Alternatives considered**:
  - *Crear un `AsyncClient` nuevo por mensaje*: Descartado por sobrecarga de sockets.

## 6. Divisor inteligente de mensajes (`split_discord_message`)

- **Decision**: Implementar `split_discord_message(text: str, max_len: int = 2000) -> list[str]` como función pura sin dependencias de red, con soporte de estado para bloques ` ``` ` (incluyendo etiqueta de lenguaje opcional).
- **Rationale**:
  - Prioriza cortes en `\n\n`, luego `\n`, luego espacios `' '`, y solo aplica corte duro cuando una línea continua excede el presupuesto disponible, cerrando y reabriendo bloques ` ``` ` sin superar `max_len`.
- **Alternatives considered**:
  - *Corte por índice fijo*: Rompe tablas Markdown, palabras y bloques ` ``` `.

## 7. Configuración tipada y confidencialidad de variables de entorno

- **Decision**: Definir `DiscordBotSettings(BaseSettings)` en `discord/src/dmai_discord/config.py` usando `pydantic-settings` con `SecretStr` para `DISCORD_TOKEN`, `MONGO_URI` obligatorio (con alias `MONGODB_URI`), `MONGODB_DB` obligatorio, y `SPECIALIZED_CHANNEL_ID` (con alias `ASSISTANT_CHANNEL_ID`).
- **Rationale**:
  - Cumple los Principios IV y V de la Constitución v2.0.0 (`MONGO_URI` siempre por URI y cero exposición de tokens o credenciales en logs y especificaciones).
- **Alternatives considered**:
  - *Leer `os.environ` manualmente o definir URIs por defecto en código*: Prohibido por la Constitución v2.0.0.
