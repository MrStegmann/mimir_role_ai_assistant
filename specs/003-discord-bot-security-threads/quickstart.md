# Quickstart & Validation Guide: Bot de Discord, Seguridad, Hilos Privados y Consumo Directo de Ollama

**Feature**: `003-discord-bot-security-threads`  
**Date**: 2026-12-02  
**References**: [spec.md](spec.md) | [data-model.md](data-model.md) | [contracts/discord-bot-contracts.md](contracts/discord-bot-contracts.md)

## 1. Prerrequisitos

1. **Ollama local en ejecución en este mismo equipo**:
   - Servicio de Ollama arrancado y accesible en la dirección que definirás en `OLLAMA_BASE_URL` dentro de `.env`.
   - Modelo elegido en `OLLAMA_MODEL` descargado y disponible localmente en Ollama (verificable con `ollama list`).
2. **MongoDB accesible por URI**:
   - Instancia de MongoDB alcanzable mediante `MONGO_URI` y base de datos `MONGODB_DB` para persistir `discord_threads` y `discord_session_history` (ver [data-model.md](data-model.md)).
   - *Nota*: `discord-bot` ya **no** requiere que `api-agent` ni Qdrant estén en ejecución para responder en Discord.
3. **Aplicación de Discord configurada en Discord Developer Portal**:
   - Bot creado con token (`DISCORD_TOKEN`) y **Privileged Gateway Intents** habilitados:
     - `SERVER MEMBERS INTENT` (`GUILD_MEMBERS`)
     - `MESSAGE CONTENT INTENT` (`MESSAGE_CONTENT`)
   - Bot invitado al servidor (`GUILD_ID`) con permisos: `Send Messages`, `Send Messages in Threads`, `Create Private Threads`, `Read Message History` y `Use Application Commands` (`applications.commands`).
4. **Permisos del canal especializado (`SPECIALIZED_CHANNEL_ID`)**:
   - Denegar explícitamente **`Manage Threads`** (`Gestionar hilos`) para `@everyone` y para `PLAYER_ROLE_ID` en el canal especializado (FR-009).
   - Permitir `Use Application Commands` y `Send Messages in Threads` para `PLAYER_ROLE_ID`.

## 2. Configuración de Entorno (`.env`, Cero Hardcoding)

Definir exclusivamente en el archivo local `.env` (ignorado por Git, tomando como referencia las claves de `.env.example` sin exponer valores reales en documentación ni código):

- **Obligatorias de Ollama (sin valores por defecto en el codebase)**:
  - `OLLAMA_BASE_URL` — URL base HTTP/HTTPS de tu instancia local de Ollama.
  - `OLLAMA_MODEL` — nombre exacto del modelo disponible en Ollama.
- **Opcionales de ajuste de Ollama y sesión**:
  - `OLLAMA_TIMEOUT_SECONDS` — tiempo máximo de espera HTTP por consulta (`> 0`).
  - `SESSION_HISTORY_WINDOW` — cantidad de mensajes recientes enviados por sesión (`1..100`).
- **Obligatorias de Discord y MongoDB**:
  - `DISCORD_TOKEN`, `GUILD_ID`, `PLAYER_ROLE_ID`, `SPECIALIZED_CHANNEL_ID`, `DISCORD_MAX_MESSAGE_LEN`, `MONGO_URI`, `MONGODB_DB` (y `USER_COOLDOWN_SECONDS` opcional).

## 3. Validación Automatizada (Sin Credenciales ni Servicios Externos Reales)

Desde `discord/`:

```powershell
uv sync --group dev
uv run pytest
```

**Resultado esperado**:
- Pasan todas las pruebas unitarias e integración (`test_config`, `test_auth`, `test_splitter`, `test_session_queue`, `test_rate_limiter`, `test_ollama_client`, `test_history_store`, `test_thread_store`, `test_bot_handlers`).
- `test_config` verifica que la ausencia o valor vacío de `OLLAMA_BASE_URL` u `OLLAMA_MODEL` provoca `ValidationError` inmediato y que no existen valores hardcodeados ni defaults en `discord/src/` (SC-007).

## 4. Arranque Local del Bot contra Ollama

Desde `discord/` (con `.env` configurado en la raíz del repositorio y Ollama activo en el equipo):

```powershell
uv run python -m dmai_discord.main
```

**Verificación de arranque fail-fast (SC-007)**:
1. Ocultar temporalmente `OLLAMA_BASE_URL` o `OLLAMA_MODEL` en el entorno y ejecutar el comando anterior.
   - **Esperado**: El proceso termina inmediatamente con error explícito de validación de Pydantic antes de conectarse a Discord.
2. Restaurar ambas variables en `.env` y ejecutar de nuevo.
   - **Esperado**: Los logs muestran la sincronización de `/asistente` en `GUILD_ID` y la conexión exitosa a Discord Gateway.

## 5. Validación End-to-End en Discord

### Escenario A: Guardia de Seguridad en DM (US1 / SC-001)
1. Un usuario sin `PLAYER_ROLE_ID` (o fuera de `GUILD_ID`) envía un DM al bot.
   - **Esperado**: Recibe aviso genérico de acceso denegado; los logs de Ollama no registran ninguna petición `/api/chat`.
2. Un jugador con `PLAYER_ROLE_ID` envía un DM al bot.
   - **Esperado**: Discord muestra *"escribiendo..."* y devuelve la respuesta generada por el modelo configurado en `OLLAMA_MODEL` bajo `session_key = discord:dm:<user_id>` (US3 / SC-006).

### Escenario B: `/asistente`, Hilos Privados e Historial Aislado (US2, US3 / SC-002, SC-003, SC-006)
1. En `SPECIALIZED_CHANNEL_ID`, un jugador con `PLAYER_ROLE_ID` ejecuta `/asistente`.
   - **Esperado**: En `< 3s` se crea un hilo privado no invitable, se registra en `discord_threads` vía `MONGO_URI`, aparece el mensaje de bienvenida y el jugador recibe confirmación efímera.
2. El jugador envía dos mensajes consecutivos en el hilo (el segundo haciendo referencia al primero) y luego abre un segundo hilo con `/asistente` haciendo una pregunta sobre el primero.
   - **Esperado**: El primer hilo mantiene continuidad conversacional mediante `discord_session_history`; el segundo hilo responde sin mezclar el historial del primero.
3. Otro usuario escribe dentro del hilo privado registrado.
   - **Esperado**: El bot ignora el mensaje silenciosamente sin llamar a Ollama ni alterar `discord_session_history`.

### Escenario C: Errores de Ollama y División de Respuestas Largas (US4, US5 / SC-004, SC-005)
1. Detener temporalmente el servicio local de Ollama (o provocar un timeout corto en `OLLAMA_TIMEOUT_SECONDS`) y enviar un mensaje en un hilo autorizado.
   - **Esperado**: El bot responde con un aviso amigable sin exponer detalles internos; al reactivar Ollama, la siguiente consulta en el mismo hilo funciona normalmente sin reiniciar el bot.
2. Solicitar una respuesta extensa (`> 2000` caracteres) con listas y bloques ` ``` `.
   - **Esperado**: Discord muestra *"escribiendo..."* durante la generación y entrega mensajes secuenciales de `<= 2000` caracteres con bloques de código correctamente cerrados y reabiertos (ver contratos en [contracts/discord-bot-contracts.md](contracts/discord-bot-contracts.md)).
