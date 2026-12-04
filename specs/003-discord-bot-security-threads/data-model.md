# Data Model: Bot de Discord, Seguridad, Hilos Privados y Consumo Directo de Ollama

**Feature**: `003-discord-bot-security-threads`  
**Date**: 2026-12-02  
**Spec**: [spec.md](spec.md)

## 1. Entidades Persistentes (MongoDB vía `MONGO_URI`)

Toda persistencia del servicio `discord-bot` reside en la instancia de **MongoDB** conectada exclusivamente mediante `MONGO_URI` y `MONGODB_DB` (`motor`), sin archivos JSON locales ni TinyDB.

### 1.1 `ThreadSessionRecord` (Colección `discord_threads` en `MONGODB_DB`)

Registra de forma persistente la propiedad de cada hilo privado creado mediante `/asistente`, garantizando el aislamiento entre jugadores incluso tras reinicios del bot.

| Campo | Tipo | Obligatorio | Descripción / Validación |
|---|---|---|---|
| `thread_id` | `int` | Sí | ID único del hilo privado en Discord (`discord.Thread.id`, `> 0`). Índice único `uq_thread_id`. |
| `owner_user_id` | `int` | Sí | ID del jugador propietario en Discord (`discord.User.id`, `> 0`). |
| `guild_id` | `int` | Sí | ID del servidor (`GUILD_ID`, `> 0`) donde se creó el hilo. |
| `channel_id` | `int` | Sí | ID del canal especializado padre (`SPECIALIZED_CHANNEL_ID`, `> 0`). |
| `session_key` | `str` | Sí | Clave normalizada `discord:thread:<thread_id>` que vincula el hilo con su historial aislado. |
| `created_at` | `datetime` | Sí | Marca temporal UTC de creación del hilo. |
| `last_activity_at` | `datetime` | Sí | Marca temporal UTC de la última consulta procesada en el hilo. |

**Índices requeridos**:
- `uq_thread_id`: índice único ascendente sobre `thread_id`.
- `idx_owner_user_id`: índice ascendente sobre `owner_user_id`.

**Reglas de validación**:
- `thread_id`, `owner_user_id`, `guild_id` y `channel_id` deben ser enteros positivos (`> 0`).
- `session_key` debe coincidir exactamente con `f"discord:thread:{thread_id}"`.

---

### 1.2 `SessionMessageRecord` (Colección `discord_session_history` en `MONGODB_DB`)

Persiste los turnos conversacionales aislados por `session_key` (tanto hilos privados `discord:thread:<thread_id>` como sesiones DM persistentes `discord:dm:<user_id>`) para reconstruir el contexto enviado en cada llamada a Ollama (`POST {OLLAMA_BASE_URL}/api/chat`), manteniéndolo separado de las colecciones del Backoffice (`sessions`, `messages`) y de `api-agent` (`character_sessions`).

| Campo | Tipo | Obligatorio | Descripción / Validación |
|---|---|---|---|
| `session_key` | `str` | Sí | Clave de sesión validada por `^(discord:thread:[A-Za-z0-9_-]+|discord:dm:[A-Za-z0-9_-]+)$`. |
| `role` | `Literal["user", "assistant"]` | Sí | Rol del turno dentro de la conversación con Ollama. |
| `content` | `str` | Sí | Contenido no vacío del mensaje (`strip()`, `min_length=1`). |
| `created_at` | `datetime` | Sí | Marca temporal UTC de registro del turno. |

**Índices requeridos**:
- `idx_discord_history_session_created`: índice compuesto ascendente sobre `("session_key", 1), ("created_at", 1)` para recuperar rápidamente la ventana más reciente de una sesión aislada.

**Reglas de negocio y aislamiento**:
- Cada consulta lee únicamente los últimos `SESSION_HISTORY_WINDOW` mensajes (p. ej., `10` mensajes = 5 intercambios `user`/`assistant`) correspondientes al `session_key` activo, ordenados cronológicamente (consulta MongoDB con `sort([("created_at", -1), ("_id", -1)]).limit(window)` e inversión a orden ascendente), garantizando cero fuga de contexto entre hilos distintos del mismo jugador o entre usuarios distintos (FR-008).
- Al persistir un intercambio `(user, assistant)`, el registro `user` precede estrictamente al registro `assistant` (`assistant.created_at > user.created_at` o desempate determinista por orden de inserción/`_id`) y se guarda **únicamente** cuando Ollama devuelve una respuesta válida y no vacía; si ocurre un timeout, error de conexión, modelo ausente o respuesta vacía, el historial no se modifica (FR-011, SC-005).
- `SessionHistoryStore` comparte el `AsyncIOMotorClient` abierto con `MONGO_URI` junto a `ThreadSessionStore`, mantiene una caché en memoria *read-through* acotada a la ventana por `session_key` y degrada con elegancia (registrando advertencia con `loguru`) si MongoDB estuviera temporalmente inaccesible.

---

## 2. Entidades de Configuración y Dominio en Memoria

### 2.1 `DiscordBotSettings` (`pydantic-settings`, `discord/src/dmai_discord/config.py`)

Configuración tipada cargada exclusivamente desde `.env` / entorno del proceso. **Prohibido** definir valores hardcodeados o defaults en código para `OLLAMA_BASE_URL` y `OLLAMA_MODEL` (FR-015, FR-016, SC-007, Constitución v3.0.0 Principio IV).

| Variable | Tipo | Obligatorio | Default en código | Validación / Descripción |
|---|---|---|---|---|
| `DISCORD_TOKEN` | `SecretStr` | Sí | Ninguno | Token secreto del bot en Discord Developer Portal (no vacío). |
| `GUILD_ID` | `int` | Sí | Ninguno | ID del servidor autorizado (`> 0`). |
| `PLAYER_ROLE_ID` | `int` | Sí | Ninguno | ID del rol de jugador autorizado (`> 0`). |
| `SPECIALIZED_CHANNEL_ID` | `int` | Sí | Ninguno | ID del canal especializado para `/asistente` (`> 0`; acepta alias `ASSISTANT_CHANNEL_ID`). |
| `OLLAMA_BASE_URL` | `str` | **Sí** | **Prohibido (Ninguno)** | URL base HTTP/HTTPS de la instancia local de Ollama; rechaza vacío, espacios o esquema distinto de `http://`/`https://` sin host. |
| `OLLAMA_MODEL` | `str` | **Sí** | **Prohibido (Ninguno)** | Nombre exacto del modelo en Ollama; rechaza valor faltante o cadena vacía/espacios. |
| `OLLAMA_TIMEOUT_SECONDS` | `float` | No | `120.0` | Timeout HTTP por petición a Ollama (`> 0.0`), configurable en `.env` según rendimiento local. |
| `SESSION_HISTORY_WINDOW` | `int` | No | `10` | Número máximo de mensajes recientes por sesión enviados a Ollama (`>= 1`, `<= 100`). |
| `MONGO_URI` | `str` | Sí | Ninguno | URI de conexión asíncrona a MongoDB (acepta alias `MONGODB_URI`). |
| `MONGODB_DB` | `str` | Sí | Ninguno | Nombre de la base de datos MongoDB (`min_length=1`). |
| `DISCORD_MAX_MESSAGE_LEN` | `int` | Sí | Ninguno | Límite máximo de caracteres por mensaje en Discord (`1 <= n <= 2000`). |
| `USER_COOLDOWN_SECONDS` | `float` | No | `5.0` | Intervalo mínimo en segundos entre consultas por usuario (`<= 0` desactiva el cooldown). |

### 2.2 Esquemas Tipados de Ollama (`discord/src/dmai_discord/ollama_client.py`)

- **`OllamaChatMessage`** (`ConfigDict(extra="forbid")`):
  - `role: Literal["system", "user", "assistant"]`
  - `content: str` (validado no vacío tras `strip()` para mensajes enviados en la petición)
- **`OllamaChatRequest`** (`ConfigDict(extra="forbid")`):
  - `model: str` (obligatorio, no vacío, proveniente exclusivamente de `settings.OLLAMA_MODEL`)
  - `messages: list[OllamaChatMessage]` (mínimo 1 mensaje: `[system_prompt, *session_history, current_user_message]`)
  - `stream: Literal[False] = False`
- **`OllamaResponseMessage`** (`ConfigDict(extra="ignore")`):
  - `role: str = "assistant"`
  - `content: str = ""` (se valida explícitamente en `OllamaClient.chat()`: si `not content.strip()`, se eleva `OllamaEmptyResponseError` en lugar de un `ValidationError` genérico)
- **`OllamaChatResponse`** (`ConfigDict(extra="ignore")` — tolera telemetría adicional de Ollama como `created_at`, `total_duration`, `eval_count`):
  - `model: str | None = None`
  - `message: OllamaResponseMessage`
  - `done: bool = True`
  - `done_reason: str | None = None`

### 2.3 `AuthorizationResult` (`discord/src/dmai_discord/auth.py`)

| Campo | Tipo | Descripción |
|---|---|---|
| `authorized` | `bool` | `True` únicamente si el usuario pertenece a `GUILD_ID` y posee `PLAYER_ROLE_ID`. |
| `reason` | `Literal["ok", "not_in_guild", "missing_role", "guild_unavailable", "api_error"]` | Motivo interno para trazabilidad en `loguru` (nunca expuesto al jugador). |

### 2.4 `MessageChunk` (Salida de `split_discord_message`)

Representado como `list[str]` donde cada fragmento cumple:
- `1 <= len(chunk) <= max_len` (por defecto `2000`).
- Todos los bloques ` ``` ` abiertos dentro del fragmento quedan cerrados antes del final y reabiertos con su cabecera de lenguaje al inicio del fragmento siguiente.

---

## 3. Transiciones de Estado de Sesión (Hilo Privado y DM)

```text
[Arranque del servicio discord-bot]
   │
   ├─(Falta OLLAMA_BASE_URL, OLLAMA_MODEL u otra var obligatoria)──▶ [Fallo explícito en arranque (ValidationError)]
   │
   └─(Configuración .env válida)──▶ [Asegura índices en discord_threads y discord_session_history vía MONGO_URI]
                                       │
                                       ▼
                     [Bot conectado a Discord Gateway]
                        │                          │
        [DM entrante]───┘                          └───[/asistente en SPECIALIZED_CHANNEL_ID]
             │                                                     │
             ├─(Sin GUILD/ROLE)─▶ [Aviso genérico;                 ├─(Sin rol/canal)─▶ [Rechazo efímero]
             │                     0 llamadas a Ollama]            │
             │                                                     └─(Autorizado)─▶ [Crea PRIVATE_THREAD (invitable=False)]
             └─(Autorizado)─▶ [session_key = discord:dm:<uid>]                        │
                                       │                                              ▼
                                       │                            [Registra ThreadSessionRecord en discord_threads]
                                       │                                              │
                                       │                                              ▼
                                       │                            [Mensaje en hilo registrado]
                                       │                              ├──(Otro usuario)──▶ [Ignora silenciosamente; 0 llamadas]
                                       │                              ├──(Owner sin rol)─▶ [Rechazo local; 0 llamadas]
                                       │                              └──(Owner con rol)─▶ [session_key = discord:thread:<tid>]
                                       │                                                               │
                                       └──────────────────────────────┬────────────────────────────────┘
                                                                      ▼
                                               [Rate limit por usuario + Lock FIFO por session_key]
                                                                      │
                                                                      ▼
                                               [Carga ventana aislada desde SessionHistoryStore]
                                                                      │
                                                                      ▼
                                               [async with channel.typing(): POST {OLLAMA_BASE_URL}/api/chat]
                                                  │                                            │
                                   (Error / Timeout / 404 / Vacío)                   (Respuesta válida no vacía)
                                                  │                                            │
                                                  ▼                                            ▼
                                  [Envía aviso amigable;                        [Persiste turno (user, assistant)
                                   NO altera historial;                          en discord_session_history]
                                   sesión sigue operativa]                                     │
                                                                                               ▼
                                                                                [split_discord_message(<= 2000)
                                                                                 ─▶ Envía fragmentos a Discord]
```
