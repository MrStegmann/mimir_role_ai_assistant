# Contracts: Bot de Discord, Seguridad, Hilos Privados y Consumo Directo de Ollama

**Feature**: `003-discord-bot-security-threads`  
**Date**: 2026-12-02  
**Spec**: [spec.md](spec.md)

## 1. Interfaz de Discord (Slash Commands y Eventos)

### 1.1 Slash Command `/asistente`

- **Nombre**: `/asistente`
- **Descripción**: `Inicia una sesión privada con el asistente de rol`
- **Ámbito**: Servidor configurado (`GUILD_ID`), restringido funcionalmente al canal `SPECIALIZED_CHANNEL_ID`.
- **Precondiciones**:
  - `interaction.guild_id == settings.guild_id`
  - `interaction.channel_id == settings.specialized_channel_id`
  - El invocador posee `settings.player_role_id` en el servidor.
- **Respuesta en éxito**:
  - Crea un hilo `ChannelType.private_thread` con `invitable=False` y `auto_archive_duration=1440`.
  - Añade únicamente a `interaction.user` al hilo.
  - Persiste `ThreadSessionRecord` en MongoDB (`discord_threads`) vía `MONGO_URI`.
  - Envía un mensaje de bienvenida dentro del hilo privado.
  - Responde de forma efímera (`ephemeral=True`) al invocador confirmando la creación y enlazando al hilo.
- **Respuesta en fallo de autorización o canal incorrecto**:
  - Responde de forma efímera (`ephemeral=True`) sin revelar IDs internos ni crear ningún hilo.

### 1.2 Evento `on_message` — Mensajes Directos (`discord.DMChannel`)

- **Filtro inicial**: Ignorar si `message.author.bot` o si el contenido está vacío/solo espacios.
- **Guardia de seguridad (previa a cualquier llamada a Ollama)**:
  - Verifica membresía en `GUILD_ID` y posesión de `PLAYER_ROLE_ID`.
  - Si falla: responde en el DM con el aviso genérico `"Acceso denegado. No tienes permisos para usar este asistente."` y **no** realiza ninguna petición HTTP a `{OLLAMA_BASE_URL}`.
- **Enrutamiento autorizado**:
  - `session_key = f"discord:dm:{message.author.id}"`
  - Verifica cooldown por usuario (`USER_COOLDOWN_SECONDS`).
  - Adquiere el lock FIFO de `session_key`, carga el historial aislado de la sesión, activa `async with message.channel.typing():`, invoca `OllamaClient.chat(...)`, persiste el turno en caso de éxito y entrega la respuesta fragmentada con `split_discord_message()`.

### 1.3 Evento `on_message` — Hilos Privados (`discord.Thread`)

- **Filtro inicial**:
  - Ignorar si `message.author.bot`.
  - Verificar `message.channel.parent_id == settings.specialized_channel_id`.
  - Consultar `ThreadSessionStore.get_by_thread_id(message.channel.id)` en caché / MongoDB (`MONGO_URI`). Si el hilo no está registrado en `discord_threads`, ignorar silenciosamente.
- **Validación de propiedad y rol activo (previa a cualquier llamada a Ollama)**:
  - Si `message.author.id != thread_session.owner_user_id`: ignorar silenciosamente (sin responder, sin alterar el historial y sin llamar a Ollama).
  - Re-verificar que `message.author` sigue perteneciendo a `GUILD_ID` y mantiene `PLAYER_ROLE_ID`. Si perdió el rol o salió del servidor: responder brevemente que no tiene permisos activos y **no** llamar a Ollama.
- **Enrutamiento autorizado**:
  - `session_key = thread_session.session_key` (`discord:thread:<thread_id>`)
  - Actualiza `last_activity_at`, verifica cooldown por usuario, adquiere el lock FIFO de `session_key`, carga el historial aislado de ese hilo, activa `typing()`, invoca `OllamaClient.chat(...)`, persiste el turno en caso de éxito y envía la respuesta fragmentada con `split_discord_message()`.

---

## 2. Contrato HTTP Consumido (Ollama Local)

El servicio `discord-bot` consume directamente la API HTTP de la instancia local de **Ollama** configurada exclusivamente mediante `OLLAMA_BASE_URL` y `OLLAMA_MODEL` en `.env`, utilizando un `httpx.AsyncClient` compartido y validación Pydantic v2 (`discord/src/dmai_discord/ollama_client.py`).

### Interfaz Pública de `OllamaClient`

```python
class OllamaClient:
    def __init__(
        self,
        *,
        base_url: str,               # Obligatorio (sin default); validado http(s):// con host
        model: str,                  # Obligatorio (sin default); no vacío tras strip()
        timeout_seconds: float = 120.0,
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
        http_client: httpx.AsyncClient | None = None,
    ) -> None: ...

    async def chat(
        self,
        *,
        session_key: str,
        user_message: str,
        history: Sequence[OllamaChatMessage] = (),
    ) -> OllamaChatResponse: ...

    async def aclose(self) -> None: ...
```

### `POST {OLLAMA_BASE_URL}/api/chat`

**Request JSON (`OllamaChatRequest`)**:
```json
{
  "model": "<valor-de-OLLAMA_MODEL-en-.env>",
  "stream": false,
  "messages": [
    {
      "role": "system",
      "content": "Eres DMAI, un asistente de rol amigable y claro para jugadores..."
    },
    {
      "role": "user",
      "content": "Quiero crear un elfo explorador."
    },
    {
      "role": "assistant",
      "content": "¡Perfecto! Empecemos eligiendo tus atributos y talentos iniciales..."
    },
    {
      "role": "user",
      "content": "¿Qué talentos encajan mejor con ese concepto?"
    }
  ]
}
```

**Reglas de petición**:
- `model` DEBE provenir exclusivamente de `settings.OLLAMA_MODEL` (nunca hardcodeado).
- `stream` DEBE ser `false`.
- `messages` incluye:
  1. Mensaje `system` con las instrucciones base del asistente de rol.
  2. Historial previo aislado del `session_key` actual (acotado por `SESSION_HISTORY_WINDOW`), solo roles `user` y `assistant`.
  3. Nuevo mensaje `user` del jugador (texto recortado a `1..4000` caracteres si excede el máximo permitido).
- Timeout HTTP gobernado por `OLLAMA_TIMEOUT_SECONDS`.

**Response JSON esperada (`OllamaChatResponse` - HTTP 200, `extra="ignore"`)**:
```json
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
