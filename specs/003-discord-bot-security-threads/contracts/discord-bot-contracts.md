# Contracts: Bot de Discord, Seguridad y Gestión de Hilos Privados

**Feature**: `003-discord-bot-security-threads`  
**Date**: 2026-11-27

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
  - Envía mensaje de bienvenida dentro del hilo privado.
  - Responde de forma efímera (`ephemeral=True`) al invocador confirmando la creación y enlazando al hilo.
- **Respuesta en fallo de autorización / canal**:
  - Responde de forma efímera (`ephemeral=True`) sin revelar IDs internos ni crear ningún hilo.

### 1.2 Evento `on_message` — Mensajes Directos (`discord.DMChannel`)

- **Filtro inicial**: Ignorar si `message.author.bot` o contenido vacío/solo espacios (o adjuntos sin texto).
- **Guardia de seguridad**:
  - Verifica membresía en `GUILD_ID` y posesión de `PLAYER_ROLE_ID`.
  - Si falla: responde en el DM con mensaje genérico `"Acceso denegado. No tienes permisos para usar este asistente."` y **no** realiza llamadas HTTP a `api-agent`.
- **Enrutamiento autorizado**:
  - `session_key = f"discord:dm:{message.author.id}"`
  - Adquiere el lock de sesión, activa `message.channel.typing()`, llama a `POST /agent/query` y envía la respuesta dividida con `split_discord_message()`.

### 1.3 Evento `on_message` — Hilos Privados (`discord.Thread`)

- **Filtro inicial**:
  - Ignorar si `message.author.bot`.
  - Verificar `message.channel.parent_id == settings.specialized_channel_id`.
  - Consultar `ThreadSessionStore.get_by_thread_id(message.channel.id)` en caché / MongoDB (`MONGO_URI`). Si el hilo no está registrado en `discord_threads`, ignorar silenciosamente.
- **Validación de propiedad y rol**:
  - Si `message.author.id != thread_session.owner_user_id`: ignorar silenciosamente (sin responder ni llamar a `api-agent`).
  - Re-verificar que `message.author` sigue siendo miembro de `GUILD_ID` con `PLAYER_ROLE_ID`. Si perdió el rol o salió del servidor: responder brevemente que no tiene permisos y **no** llamar a `api-agent`.
- **Enrutamiento autorizado**:
  - `session_key = thread_session.session_key` (`discord:thread:<thread_id>`)
  - Adquiere el lock de sesión, activa `message.channel.typing()`, llama a `POST /agent/query` y envía la respuesta dividida con `split_discord_message()`.

## 2. Contrato HTTP Consumido (`api-agent`)

El bot consume el endpoint existente en [app.py](file:///d:/Github/DMAI/agent/src/dmai_agent/api/app.py) y [schemas.py](file:///d:/Github/DMAI/agent/src/dmai_agent/api/schemas.py):

### `POST {AGENT_API_URL}/agent/query`

**Request JSON (`AgentQueryRequest`)**:
```json
{
  "session_key": "discord:thread:thread-demo-01",
  "query": "¿Qué talentos iniciales puede elegir un elfo?"
}
```
- `session_key`: `discord:thread:<id>` o `discord:dm:<id>`.
- `query`: texto no vacío de `1` a `4000` caracteres (si el mensaje en Discord supera `4000` caracteres, el bot debe validar/truncar o avisar antes de enviar para evitar `422`).

**Response JSON (`AgentQueryResponse` - HTTP 200)**:
```json
{
  "session_key": "discord:thread:thread-demo-01",
  "response": "...",
  "intent": "rules_query",
  "decision": "llm_generated",
  "sources": ["gu_a_oficial_de_atributos_y_talentos_v1_0.md :: Talentos"],
  "max_score": 0.035,
  "llm_invoked": true,
  "persistence_available": true,
  "character_sheet": null,
  "next_suggested_step": null
}
```

**Manejo de errores HTTP / Red en `AgentClient`**:
- `httpx.TimeoutException`: informar al jugador que la consulta superó el tiempo máximo de espera y que puede intentarlo de nuevo.
- `httpx.HTTPStatusError` con `status_code == 429`: informar que el servicio está temporalmente saturado y que reintente en unos instantes.
- `httpx.HTTPStatusError` (`4xx`/`5xx`) o `httpx.RequestError`: informar con un mensaje claro de error temporal del servicio sin alterar ni bloquear el estado de la sesión ni exponer direcciones internas.

## 3. Contrato de Utilidad Pura (`split_discord_message`)

```python
def split_discord_message(text: str, max_len: int = 2000) -> list[str]:
    """Divide text into sequential chunks <= max_len, preserving paragraphs, lines, and ``` fences."""
```

- **Invariantes**:
  1. Para cualquier `text` no vacío y `max_len >= 20` (por defecto `2000`), devuelve una lista no vacía de fragmentos donde `all(1 <= len(c) <= max_len for c in chunks)`.
  2. Si `len(text) <= max_len`, devuelve `[text]`.
  3. Ningún bloque ` ``` ` queda abierto al final de un fragmento: si un corte ocurre dentro de un bloque abierto, se cierra con `\n``` ` y se reabre con la misma cabecera (p. ej. ` ```markdown\n` o ` ```\n`) al comienzo del fragmento siguiente.
