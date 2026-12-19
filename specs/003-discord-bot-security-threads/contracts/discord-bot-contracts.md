# Contracts: Bot de Discord, Seguridad, Hilos Privados e Integración con `api-agent`

**Feature**: `003-discord-bot-security-threads`  
**Date**: 2026-12-17  
**Spec**: [spec.md](spec.md)

## 1. Interfaz de Discord (Slash Commands y Eventos)

### 1.1 Slash Commands Exclusivos en `SPECIALIZED_CHANNEL_ID`

Todos los comandos slash están restringidos a `GUILD_ID`, `SPECIALIZED_CHANNEL_ID` y usuarios con `PLAYER_ROLE_ID`. Crean o vinculan hilos `ChannelType.private_thread` (`invitable=False`, `auto_archive_duration=1440`) exclusivos para el usuario creador:

- **`/asistente`**: Inicia una sesión privada general de consultas de reglas/hechizos con `api-agent`.
- **`/ficha` (`crear` | `ver` | `editar`)**: Crea o vincula un hilo privado exclusivo para creación guiada por nodos y gestión de la ficha de personaje del jugador en MongoDB vía `api-agent`.
- **`/campana` (`crear` | `ver` | `actualizar`)**: Crea o vincula un hilo privado exclusivo para crear o gestionar campañas del jugador vía `api-agent`.
- **`/guardar` / `/notas` (`agregar` | `listar` | `buscar`)**: Crea o vincula un hilo privado exclusivo para guardar y consultar notas/información de partida vía `api-agent`.

- **Respuesta en fallo de autorización, canal incorrecto o acceso de tercero a entidad ajena**:
  - Responde de forma efímera (`ephemeral=True`) sin revelar IDs internos ni crear hilos.

### 1.2 Evento `on_message` — Mensajes Directos (`discord.DMChannel`)

- **Filtro inicial**: Ignorar si `message.author.bot` o si el contenido está vacío/solo espacios.
- **Guardia de seguridad (previa a cualquier llamada a `api-agent`)**:
  - Verifica membresía en `GUILD_ID` y posesión de `PLAYER_ROLE_ID`.
  - Si falla: responde en el DM con `"Acceso denegado. No tienes permisos para usar este asistente."` y **no** realiza ninguna petición HTTP a `{AGENT_API_URL}`.
- **Enrutamiento autorizado**:
  - `session_key = f"discord:dm:{message.author.id}"`
  - Verifica cooldown por usuario (`USER_COOLDOWN_SECONDS`).
  - Adquiere el lock FIFO de `session_key`, activa `async with message.channel.typing():`, invoca `AgentClient.query(...)` (`POST {AGENT_API_URL}/agent/query`), registra el intercambio en `discord_session_history` y entrega la respuesta fragmentada con `split_discord_message()`.

### 1.3 Evento `on_message` — Hilos Privados (`discord.Thread`)

- **Filtro inicial**:
  - Ignorar si `message.author.bot`.
  - Verificar `message.channel.parent_id == settings.specialized_channel_id`.
  - Consultar `ThreadSessionStore.get_by_thread_id(message.channel.id)` en caché / MongoDB (`MONGO_URI`). Si el hilo no está registrado en `discord_threads`, ignorar silenciosamente.
- **Validación de propiedad y rol activo (previa a cualquier llamada a `api-agent`)**:
  - Si `message.author.id != thread_session.owner_user_id`: ignorar silenciosamente (sin responder, sin alterar el historial y sin llamar a `api-agent`).
  - Re-verificar que `message.author` sigue perteneciendo a `GUILD_ID` y mantiene `PLAYER_ROLE_ID`. Si perdió el rol o salió del servidor: responder brevemente que no tiene permisos activos y **no** llamar a `api-agent`.
- **Enrutamiento autorizado**:
  - `session_key = thread_session.session_key` (`discord:thread:<thread_id>`)
  - Actualiza `last_activity_at`, verifica cooldown por usuario, adquiere el lock FIFO de `session_key`, activa `typing()`, invoca `AgentClient.query(...)`, registra en `discord_session_history` y envía la respuesta fragmentada con `split_discord_message()`.

---

## 2. Contrato HTTP Consumido (`api-agent`)

El servicio `discord-bot` consume exclusivamente la API HTTP de **`api-agent`** configurada mediante `AGENT_API_URL` y `AGENT_API_TIMEOUT_SECONDS` en `.env`, utilizando un `httpx.AsyncClient` compartido y validación Pydantic v2 (`discord/src/dmai_discord/agent_client.py`). Queda **prohibida** la conexión directa desde `discord-bot` hacia Ollama (`/api/chat`).

### Interfaz Pública de `AgentClient`

```python
class AgentClient:
    def __init__(
        self,
        *,
        base_url: str,               # Obligatorio (AGENT_API_URL en .env, sin default)
        timeout_seconds: float = 120.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None: ...

    async def query(
        self,
        *,
        session_key: str,
        query: str,
        user_id: str | None = None,
    ) -> AgentQueryResponse: ...

    async def aclose(self) -> None: ...
```

### `POST {AGENT_API_URL}/agent/query`

**Request JSON (`AgentQueryRequest`)**:
```json
{
  "session_key": "discord:thread:1234567890",
  "query": "¿Cómo funciona el hechizo Toque de Muerte?"
}
```

**Response JSON esperada (`AgentQueryResponse` - HTTP 200, `extra="ignore"`)**:
```json
{
  "session_key": "discord:thread:1234567890",
  "response": "### Toque de Muerte\n...",
  "intent": "rules_query",
  "decision": "llm_generated",
  "sources": ["hechizos_de_nigromancia.csv :: Toque de Muerte"],
  "llm_invoked": true,
  "persistence_available": true,
  "next_suggested_step": null
}
```
{
  "model": "<valor-de-OLLAMA_MODEL-en-.env>",
  "message": {
    "role": "assistant",
    "content": "Para un elfo explorador suelen destacar..."
  },
  "done": true,
  "done_reason": "stop"
}
```
> Los campos adicionales de telemetría devueltos por Ollama (`created_at`, `total_duration`, `load_duration`, `prompt_eval_count`, `eval_count`, etc.) se ignoran de forma segura (`ConfigDict(extra="ignore")`). Si `message.content` está vacío o solo contiene espacios en blanco, `OllamaClient.chat()` eleva explícitamente `OllamaEmptyResponseError`.

**Mapeo tipado de errores en `OllamaClient`** (sin exponer URLs, puertos ni stack traces en Discord):

| Condición de fallo | Excepción interna | Comportamiento hacia el jugador / sesión |
|---|---|---|
| `httpx.TimeoutException` | `OllamaTimeoutError` | Aviso amigable indicando que el LLM superó el tiempo de espera; no persiste turno; sesión operativa. |
| `httpx.HTTPStatusError` (`404`) | `OllamaModelNotFoundError` | Log interno con nombre del modelo no encontrado; aviso amigable indicando que el modelo configurado no está disponible; no persiste turno; sesión operativa. |
| `httpx.HTTPStatusError` (`429`) | `OllamaRateLimitError` | Aviso de saturación temporal pidiendo reintentar en unos instantes; no persiste turno; sesión operativa. |
| `httpx.RequestError` (red / conexión rechazada / servicio apagado) | `OllamaConnectionError` | Log interno del fallo de conexión; aviso amigable indicando que el servicio local del asistente no está disponible temporalmente; no persiste turno; sesión operativa. |
| `httpx.HTTPStatusError` (otros `4xx`/`5xx`) o respuesta JSON inválida | `OllamaServiceError` | Log interno con código/motivo; aviso genérico de error temporal; no persiste turno; sesión operativa. |
| `message.content` vacío o solo espacios | `OllamaEmptyResponseError` | Evita enviar texto vacío a Discord; aviso amigable invitando a reintentar; no persiste turno; sesión operativa. |

---

## 3. Contrato de Configuración Exclusiva en `.env` (`DiscordBotSettings`)

- **Carga de entorno**: `SettingsConfigDict(env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore", populate_by_name=True)`.
- **Variables obligatorias de Ollama**:
  - `OLLAMA_BASE_URL` (alias `ollama_base_url`): obligatoria (`Field(...)`), sin default en código; debe iniciar por `http://` o `https://` y contener un host (`netloc`) válido vía `urlparse`; se normaliza eliminando `/` final.
  - `OLLAMA_MODEL` (alias `ollama_model`): obligatoria (`Field(...)`), sin default en código; cadena no vacía tras `strip()`.
- **Variables opcionales de sesión/Ollama**:
  - `OLLAMA_TIMEOUT_SECONDS` (alias `ollama_timeout_seconds`, default `120.0`, `> 0.0`).
  - `SESSION_HISTORY_WINDOW` (alias `session_history_window`, default `10`, `1..100`).
- **Variables retiradas del bot**:
  - `AGENT_API_URL` y `AGENT_API_TIMEOUT_SECONDS` se eliminan de `DiscordBotSettings` y de la configuración del servicio `discord-bot` en `docker-compose.yml`.
- **Fail-Fast en arranque**:
  - Si `OLLAMA_BASE_URL` o `OLLAMA_MODEL` falta, es `None` o es cadena vacía/espacios en `.env`, `DiscordBotSettings()` DEBE lanzar `pydantic.ValidationError` antes de abrir conexión con Discord Gateway.
- **Cero hardcoding**:
  - Ningún archivo bajo `discord/src/` ni `docker-compose.yml` puede incluir valores por defecto ni literales de URL/modelo para `OLLAMA_BASE_URL` u `OLLAMA_MODEL`.
  - `.env.example` incluye únicamente las claves vacías `OLLAMA_BASE_URL=` y `OLLAMA_MODEL=` acompañadas de comentario explicativo.

---

## 4. Contrato de Utilidad Pura (`split_discord_message`)

```python
def split_discord_message(text: str, max_len: int = 2000) -> list[str]:
    """Divide text into sequential chunks <= max_len, preserving paragraphs, lines, and ``` fences."""
```

- **Invariantes**:
  1. Para cualquier `text` no vacío y `max_len >= 20` (por defecto `2000`), devuelve una lista no vacía de fragmentos donde `all(1 <= len(c) <= max_len for c in chunks)`.
  2. Si `len(text) <= max_len`, devuelve `[text]`.
  3. Prioriza cortes en saltos de párrafo (`\n\n`), saltos de línea (`\n`) y espacios (`' '`) antes de aplicar corte duro.
  4. Ningún bloque ` ``` ` queda abierto al final de un fragmento: si un corte ocurre dentro de un bloque abierto, se cierra con `\n``` ` y se reabre con la misma cabecera (p. ej. ` ```markdown\n` o ` ```\n`) al comienzo del fragmento siguiente.
