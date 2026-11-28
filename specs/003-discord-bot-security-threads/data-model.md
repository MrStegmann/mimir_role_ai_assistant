# Data Model: Bot de Discord, Seguridad y Gestión de Hilos Privados

**Feature**: `003-discord-bot-security-threads`  
**Date**: 2026-11-27  
**Spec**: [spec.md](file:///d:/Github/DMAI/specs/003-discord-bot-security-threads/spec.md)

## 1. Entidades Persistentes (MongoDB vía `MONGO_URI`)

### 1.1 `ThreadSessionRecord` (Colección `discord_threads` en `MONGODB_DB`)

Registra de forma persistente la propiedad de cada hilo privado creado mediante `/asistente` en la instancia de MongoDB conectada siempre por `MONGO_URI`, garantizando el aislamiento entre jugadores incluso tras reinicios del bot.

| Campo | Tipo | Obligatorio | Descripción / Validación |
|---|---|---|---|
| `thread_id` | `int` | Sí | ID único del hilo privado en Discord (`discord.Thread.id`). Índice único `uq_thread_id`. |
| `owner_user_id` | `int` | Sí | ID del jugador propietario en Discord (`discord.User.id`). |
| `guild_id` | `int` | Sí | ID del servidor (`GUILD_ID`) donde se creó el hilo. |
| `channel_id` | `int` | Sí | ID del canal especializado padre (`SPECIALIZED_CHANNEL_ID`). |
| `session_key` | `str` | Sí | Clave normalizada `discord:thread:<thread_id>` que enlaza con `character_sessions` y `characters` en `api-agent`. |
| `created_at` | `datetime` | Sí | Marca temporal UTC de creación del hilo. |
| `last_activity_at` | `datetime` | Sí | Marca temporal UTC de la última consulta procesada en el hilo. |

**Índices requeridos**:
- `uq_thread_id`: índice único ascendente sobre `thread_id`.
- `idx_owner_user_id`: índice ascendente sobre `owner_user_id` para consultas operativas.

**Reglas de validación**:
- `thread_id`, `owner_user_id`, `guild_id`, `channel_id` deben ser enteros positivos (`> 0`).
- `session_key` debe coincidir exactamente con `f"discord:thread:{thread_id}"`.

### 1.2 Entidades gestionadas por `api-agent` en la misma instancia MongoDB (`MONGODB_DB`)

El servicio `api-agent` gestiona en la misma base de datos MongoDB conectada por URI las colecciones `character_sessions` y `characters` (además de `users`, `documents`, `sessions` y `messages` para el Backoffice). El bot de Discord únicamente lee/escribe en `discord_threads`; toda actualización conversacional o de ficha de jugador ocurre a través de `POST /agent/query`.

## 2. Entidades en Memoria / Dominio del Bot

### 2.1 `DiscordBotSettings` (`pydantic-settings`)

Configuración tipada cargada desde `.env` (todos los campos requeridos por entorno, sin secretos ni URIs codificadas en código):

| Variable | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `DISCORD_TOKEN` | `SecretStr` | Sí | Token del bot en Discord Developer Portal (no vacío, protegido con `SecretStr`). |
| `GUILD_ID` | `int` | Sí | ID del servidor de Discord autorizado (`> 0`). |
| `PLAYER_ROLE_ID` | `int` | Sí | ID del rol de jugador autorizado (`> 0`). |
| `SPECIALIZED_CHANNEL_ID` | `int` | Sí | ID del canal padre para `/asistente` (`> 0`, acepta alias `ASSISTANT_CHANNEL_ID`). |
| `AGENT_API_URL` | `str` | Sí | URL base HTTP/HTTPS del servicio `api-agent`. |
| `AGENT_API_TIMEOUT_SECONDS` | `float` | Sí | Timeout HTTP por consulta hacia `api-agent` (`> 0`). |
| `MONGO_URI` | `str` | Sí | URI de conexión asíncrona a MongoDB (acepta alias `MONGODB_URI`). |
| `MONGODB_DB` | `str` | Sí | Nombre de la base de datos MongoDB (`min_length=1`). |
| `DISCORD_MAX_MESSAGE_LEN` | `int` | Sí | Límite máximo de caracteres por mensaje en Discord (`1 <= n <= 2000`). |

### 2.2 `AuthorizationResult`

Resultado estructurado de la guardia de seguridad (`auth.py`):

| Campo | Tipo | Descripción |
|---|---|---|
| `authorized` | `bool` | `True` si el usuario pertenece a `GUILD_ID` y posee `PLAYER_ROLE_ID`. |
| `reason` | `Literal["ok", "not_in_guild", "missing_role", "guild_unavailable", "api_error"]` | Motivo interno para trazabilidad en logs (nunca expuesto al usuario en DMs). |

### 2.3 `MessageChunk` (Salida de `split_discord_message`)

Representado como `list[str]` donde cada elemento cumple:
- `1 <= len(chunk) <= max_len` (por defecto `2000`).
- Todos los bloques ` ``` ` abiertos dentro del fragmento quedan cerrados antes del final y reabiertos al inicio del fragmento siguiente.

## 3. Transiciones de Estado de Sesión de Hilo

```text
[Jugador ejecuta /asistente en SPECIALIZED_CHANNEL_ID]
   │
   ├─(Sin PLAYER_ROLE_ID o canal incorrecto)──▶ [Rechazo efímero; sin hilo]
   │
   └─(Autorizado)──▶ [Crea PRIVATE_THREAD (invitable=False)]
                        │
                        ▼
               [Registra ThreadSessionRecord en MongoDB vía MONGO_URI]
                        │
                        ▼
               [Hilo Activo (session_key = discord:thread:<id>)]
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
  [Otro usuario]  [Owner sin rol]  [Owner con rol]
        │               │               │
   Ignora mensaje  Rechazo local   Encola en Lock(session_key)
   (sin API call)  (sin API call)  ─▶ typing() ─▶ POST /agent/query
                                   ─▶ split_discord_message() ─▶ Envía
```
