# Phase 0 Research: Bot de Discord, Seguridad, Hilos Privados y Consumo Directo de Ollama

**Feature**: `003-discord-bot-security-threads`  
**Date**: 2026-12-02  
**Spec**: [spec.md](spec.md)

## 1. Integración directa con Ollama local vía `POST {OLLAMA_BASE_URL}/api/chat`

- **Decision**: Reemplazar el cliente HTTP hacia `api-agent` (`AgentClient`) por un cliente asíncrono dedicado `OllamaClient` (`discord/src/dmai_discord/ollama_client.py`) construido sobre un único `httpx.AsyncClient` compartido, consumiendo directamente el endpoint nativo de conversación `POST {OLLAMA_BASE_URL}/api/chat` con `stream: false` y esquemas tipados en Pydantic v2.
- **Rationale**:
  - Cumple los Principios I, IV y V de la Constitución v3.0.0 y los requisitos FR-014..FR-017: el bot de Discord se conecta directamente a la instancia local de Ollama ejecutándose en el mismo equipo sin requerir `api-agent` como intermediario y sin introducir nuevas dependencias externas (se mantiene `httpx` + `pydantic` v2).
  - El endpoint `/api/chat` recibe de forma nativa una lista ordenada `messages` (`system`, `user`, `assistant`), ideal para enviar el historial conversacional aislado de cada sesión en cada turno (FR-008 y clarificación 2026-12-02).
  - Usar `stream: false` permite recibir la respuesta completa antes de ejecutar `split_discord_message()` (FR-012 y FR-013), evitando múltiples ediciones de mensajes sujetas a *rate limits* de Discord mientras `async with channel.typing():` mantiene la retroalimentación visual continua (FR-010).
- **Alternatives considered**:
  - *Endpoint `POST /api/generate` de Ollama*: Descartado porque opera sobre un único *prompt* plano y obliga a serializar manualmente el historial de conversación y los delimitadores de rol específicos de cada modelo.
  - *SDK oficial `ollama` en Python*: Descartado porque añade una dependencia adicional y oculta el control fino de transporte/mocks con `httpx.MockTransport` y esquemas Pydantic v2 requeridos por el Principio V.
  - *Seguir pasando por `api-agent` (`POST /agent/query`)*: Descartado explícitamente por la actualización del 2026-12-02 en `spec.md` y la enmienda v3.0.0 de la constitución.

## 2. Configuración estricta en `.env` sin valores hardcodeados ni defaults (`OLLAMA_BASE_URL` y `OLLAMA_MODEL`)

- **Decision**: Declarar `OLLAMA_BASE_URL: str = Field(...)` y `OLLAMA_MODEL: str = Field(...)` como campos estrictamente obligatorios en `DiscordBotSettings(BaseSettings)` (`discord/src/dmai_discord/config.py`), sin `default` ni `default_factory`, eliminando `AGENT_API_URL` (que tenía un default hardcodeado) y `AGENT_API_TIMEOUT_SECONDS`, así como eliminando el cliente legado `discord/src/dmai_discord/agent_client.py` y su suite `discord/tests/unit/test_agent_client.py`. Validar ambos campos mediante `@field_validator` para rechazar cadenas vacías, solo espacios o URLs sin esquema `http://`/`https://` y *host* (`netloc`) válido vía `urllib.parse.urlparse`. Exigir también `base_url` y `model` obligatorios (sin defaults) en el constructor de `OllamaClient`.
- **Rationale**:
  - Cumple de forma verificable FR-015, FR-016, SC-007 y los Principios IV y V de la Constitución v3.0.0: si `OLLAMA_BASE_URL` o `OLLAMA_MODEL` faltan o están vacías en `.env`, `get_settings()` falla de forma inmediata y explícita en el arranque (`ValidationError`).
  - `DiscordBotSettings` mantiene `env_file=(".env", "../.env")` para operar tanto desde `discord/` como desde la raíz del repositorio; en pruebas unitarias de fail-fast (`test_config.py`) se instancia con `_env_file=None` y entorno limpio (`monkeypatch`) para garantizar que un `.env` local en disco nunca enmascare la ausencia de variables.
  - En `.env.example` se declaran únicamente las claves vacías (`OLLAMA_BASE_URL=` y `OLLAMA_MODEL=`) sin valores de producción ni defaults incrustados; en `docker-compose.yml` el servicio `discord-bot` elimina `depends_on: api-agent` y `AGENT_API_URL`, consume `.env` mediante `env_file` sin interpolar defaults `${VAR:-...}` para Ollama y añade `extra_hosts: ["host.docker.internal:host-gateway"]` para facilitar la conectividad al Ollama del equipo anfitrión cuando el operador configure dicha dirección en `.env`.
  - Se complementa con pruebas unitarias de validación de `.env` y una prueba de auditoría estática sobre `discord/src/` y `docker-compose.yml` que verifica la ausencia de defaults o valores hardcodeados para `OLLAMA_BASE_URL` y `OLLAMA_MODEL`.
- **Alternatives considered**:
  - *Asignar un fallback por defecto en `config.py` o en `docker-compose.yml`*: Prohibido expresamente por FR-016 y el Principio IV de la Constitución v3.0.0.
  - *Leer `os.getenv()` directamente en `ollama_client.py`*: Descartado porque difiere el fallo hasta la primera consulta de un usuario en lugar de fallar rápido al arrancar el servicio.

## 3. Persistencia del historial conversacional aislado por sesión en MongoDB vía URI

- **Decision**: Introducir `SessionHistoryStore` (`discord/src/dmai_discord/history_store.py`) respaldado por **MongoDB conectado siempre por URI** (`MONGO_URI` y `MONGODB_DB` usando `motor`) en una colección dedicada `discord_session_history`, compartiendo un único `AsyncIOMotorClient` con `ThreadSessionStore` creado en `build_bot()` (`discord/src/dmai_discord/main.py`) y cerrado limpiamente en `run_bot()`, complementado con una caché en memoria *read-through* por `session_key` (`discord:thread:<thread_id>` y `discord:dm:<user_id>`) y una ventana deslizante configurable mediante `SESSION_HISTORY_WINDOW` (máximo de mensajes recientes enviados a Ollama).
- **Rationale**:
  - Cumple FR-008 y la clarificación 2026-12-02: cada hilo privado y cada DM de usuario mantiene su propio historial completamente aislado y lo envía a Ollama en cada petición, preservando continuidad incluso tras reinicios del bot.
  - Compartir un único `AsyncIOMotorClient` entre `ThreadSessionStore` y `SessionHistoryStore` evita duplicar *pools* de conexiones MongoDB y garantiza cierre determinista al apagar el proceso.
  - Usar una colección dedicada `discord_session_history` en `MONGODB_DB` cumple el Principio IV (persistencia unificada por `MONGO_URI`, prohibición de TinyDB/JSON locales) y evita colisiones de esquema o índices con las colecciones `sessions`/`messages` del Backoffice (`admin_store.py`) o `character_sessions` (`extra="forbid"`) de `api-agent`.
  - Para garantizar orden cronológico determinista incluso cuando el turno `user` y `assistant` se insertan en el mismo microsegundo, `append_exchange()` asigna marcas temporales monotónicas (`assistant.created_at >= user.created_at` más orden de inserción / `_id`) y las consultas de ventana recuperan los últimos `SESSION_HISTORY_WINDOW` documentos ordenados descendentemente (`sort([("created_at", -1), ("_id", -1)]).limit(window)`) para luego invertirlos a orden cronológico antes de invocar Ollama.
  - Solo se persiste el par de mensajes `(user, assistant)` una vez recibida una respuesta válida y no vacía de Ollama; ante errores o timeouts (FR-011), el historial permanece intacto y no se contamina con turnos huérfanos.
  - Si MongoDB falla transitoriamente durante una lectura/escritura de historial, la caché en memoria mantiene la sesión operativa y registra una advertencia estructurada con `loguru`.
- **Alternatives considered**:
  - *Historial únicamente en memoria RAM*: Descartado porque se pierde todo el contexto conversacional de hilos privados y DMs al reiniciar el bot.
  - *Reutilizar la colección `messages` del Backoffice*: Descartado porque sus índices únicos (`uq_admin_message_id`) y esquema (`debug_metadata`, `session_id`) pertenecen al chat administrativo del Backoffice y mezclarían conversaciones de jugadores con sesiones de administración.
  - *Guardar historiales en archivos JSON locales*: Prohibido por el Principio IV de la Constitución v3.0.0.

## 4. Almacenamiento persistente de propiedad de hilos (`discord_threads`) en MongoDB vía URI

- **Decision**: Mantener `ThreadSessionStore` (`discord/src/dmai_discord/thread_store.py`) sobre la colección `discord_threads` en MongoDB conectado por `MONGO_URI` y `MONGODB_DB`, con caché en memoria *read-through* e índices `uq_thread_id` (único) e `idx_owner_user_id`.
- **Rationale**:
  - Permite validar propiedad de hilos privados en `on_message` tras reinicios del bot sin dependencias externas adicionales y garantiza aislamiento total entre jugadores (US2, FR-005, FR-007).
- **Alternatives considered**:
  - *Derivar el propietario por el nombre del hilo*: Inseguro y frágil si un usuario cambia su apodo o si existen nombres duplicados.

## 5. Guardia de autorización (`GUILD_ID` + `PLAYER_ROLE_ID`) e Intents de Discord

- **Decision**: Mantener `create_discord_intents()` con `discord.Intents.default()` activando `intents.members = True` (`GUILD_MEMBERS`) e `intents.message_content = True` (`MESSAGE_CONTENT`), y `check_player_authorization()` (`discord/src/dmai_discord/auth.py`) con consulta en caché (`guild.get_member`) y fallback a API (`guild.fetch_member`), ejecutada **antes** de cualquier llamada a Ollama tanto en DMs como en cada mensaje de hilo privado y en `/asistente`.
- **Rationale**:
  - Garantiza SC-001 (100% de DMs no autorizados rechazados localmente sin tráfico hacia Ollama), SC-003 (100% de mensajes de terceros ignorados en hilos privados) y el caso límite de revocación de rol en caliente.
  - Los mensajes de rechazo son breves y genéricos sin exponer `GUILD_ID`, `PLAYER_ROLE_ID` ni detalles de Ollama.
- **Alternatives considered**:
  - *Validar rol únicamente al crear el hilo*: Descartado porque incumple el caso límite de pérdida de rol durante una sesión abierta.

## 6. Concurrencia por sesión, timeouts, manejo de errores de Ollama y divisor Markdown

- **Decision**:
  - Mantener `SessionQueueManager` (`asyncio.Lock` por `session_key`), `UserRateLimiter` (`USER_COOLDOWN_SECONDS`) y `split_discord_message(text, max_len)` (`discord/src/dmai_discord/splitter.py`) sin degradar sus garantías existentes.
  - Configurar `OLLAMA_TIMEOUT_SECONDS` por entorno (`> 0`) para `httpx.Timeout` en `OllamaClient` y mapear explícitamente:
    - `httpx.TimeoutException` → `OllamaTimeoutError`
    - `httpx.HTTPStatusError` (`404`, modelo ausente en Ollama) → `OllamaModelNotFoundError`
    - `httpx.HTTPStatusError` (`429`) → `OllamaRateLimitError`
    - `httpx.RequestError` (servicio local de Ollama detenido o inalcanzable) → `OllamaConnectionError`
    - Otros errores HTTP `4xx`/`5xx` o JSON malformado → `OllamaServiceError`
    - Respuesta vacía o solo espacios en `message.content` → `OllamaEmptyResponseError`
  - Ningún mensaje de error enviado a Discord expone la URL configurada en `OLLAMA_BASE_URL`, puertos locales ni trazas técnicas.
- **Rationale**:
  - Cumple FR-010, FR-011, FR-012, FR-013, SC-004 y SC-005: sesiones concurrentes no se bloquean entre sí, los mensajes de la misma sesión se procesan en FIFO con indicador *"escribiendo..."*, los fallos de Ollama se informan amigablemente dejando la sesión operativa y las respuestas largas (`> 2000` caracteres) conservan intactos párrafos y bloques ` ``` `.
- **Alternatives considered**:
  - *Reintentos silenciosos indefinidos ante caída de Ollama*: Descartado porque retiene el lock de sesión y degrada la experiencia del jugador frente a un aviso claro e inmediato que permite reintentar cuando Ollama vuelva a estar operativo.
