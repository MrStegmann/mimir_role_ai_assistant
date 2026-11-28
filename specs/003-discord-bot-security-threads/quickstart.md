# Quickstart & Validation Guide: Bot de Discord, Seguridad y Gestión de Hilos Privados

**Feature**: `003-discord-bot-security-threads`  
**Date**: 2026-11-27

## 1. Prerrequisitos

1. **Servicios base disponibles**: Instancias de **Qdrant** y **MongoDB** accesibles por URI (`QDRANT_URI` y `MONGO_URI`) y servicio `api-agent` en ejecución.
2. **Aplicación de Discord configurada en Discord Developer Portal**:
   - Bot creado y token generado (`DISCORD_TOKEN`).
   - **Privileged Gateway Intents** habilitados:
     - `SERVER MEMBERS INTENT` (`GUILD_MEMBERS`)
     - `MESSAGE CONTENT INTENT` (`MESSAGE_CONTENT`)
   - Bot invitado al servidor (`GUILD_ID`) con permisos:
     - `Send Messages`
     - `Send Messages in Threads`
     - `Create Private Threads`
     - `Read Message History`
     - `Use Application Commands` (`applications.commands` scope)
3. **Permisos del canal especializado (`SPECIALIZED_CHANNEL_ID`) en Discord**:
   - Denegar explícitamente el permiso **`Manage Threads`** (`Gestionar hilos`) para `@everyone` y para el rol `PLAYER_ROLE_ID` en el canal especializado. Esto impide que los jugadores vean o entren en hilos privados de otros jugadores.
   - Permitir `Use Application Commands` y `Send Messages in Threads` para `PLAYER_ROLE_ID`.

## 2. Configuración de Entorno (Sin Datos Sensibles Expuestos)

Completar en el archivo local `.env` (ignorado por control de versiones, basado en `.env.example`) los siguientes parámetros con valores propios del entorno sin incluirlos nunca en documentación ni reportes:

- `DISCORD_TOKEN` (token secreto del bot)
- `GUILD_ID`, `PLAYER_ROLE_ID`, `SPECIALIZED_CHANNEL_ID` (enteros positivos de Discord)
- `MONGO_URI` y `MONGODB_DB` (conexión por URI a MongoDB para `discord_threads`)
- `AGENT_API_URL` (p. ej. `http://api-agent:8000` en Docker Compose o `http://localhost:8000` en local)
- `AGENT_API_TIMEOUT_SECONDS` (p. ej. `120.0`) y `DISCORD_MAX_MESSAGE_LEN` (`2000`)

## 3. Ejecución de Pruebas Automatizadas (Sin conexión a Discord ni MongoDB real)

Desde `discord/`:

```powershell
uv sync --group dev
uv run pytest
```

**Resultado esperado**: Todas las pruebas unitarias y asíncronas (`auth`, `splitter`, `thread_store`, `agent_client`, `session_queue` y handlers simulados) pasan sin necesidad de credenciales reales de Discord ni de MongoDB.

## 4. Validación End-to-End en Discord

### Escenario A: Guardia de Seguridad en DM (US1 / SC-001)
1. Un usuario **sin** `PLAYER_ROLE_ID` (o fuera de `GUILD_ID`) envía un DM al bot.
   - **Esperado**: El bot responde con acceso denegado genérico y los logs de `api-agent` **no** muestran ninguna petición `POST /agent/query`.
2. Un usuario **con** `PLAYER_ROLE_ID` envía un DM al bot.
   - **Esperado**: Aparece *"escribiendo..."* y recibe la respuesta de `api-agent` bajo `session_key = discord:dm:<user_id>`.

### Escenario B: Comando `/asistente` e Hilos Privados (US2 / SC-002, SC-003)
1. En `SPECIALIZED_CHANNEL_ID`, un jugador con `PLAYER_ROLE_ID` ejecuta `/asistente`.
   - **Esperado**: En `< 3s`, se crea un hilo privado no invitable, el jugador recibe confirmación efímera y mensaje de bienvenida en el hilo, y se registra el documento en la colección `discord_threads` de MongoDB vía `MONGO_URI`.
2. Un usuario sin `PLAYER_ROLE_ID` o en otro canal ejecuta `/asistente`.
   - **Esperado**: Recibe rechazo efímero y no se crea ningún hilo.
3. Otro usuario (p. ej. moderador) escribe dentro del hilo privado del jugador.
   - **Esperado**: El bot ignora el mensaje sin responder ni llamar a `api-agent`.

### Escenario C: Typing, Errores y Respuestas Largas (US3, US4 / SC-004, SC-005)
1. El jugador envía una consulta que dispara una respuesta de `> 2000` caracteres con bloques ` ``` `.
   - **Esperado**: Discord muestra *"escribiendo..."* durante la inferencia y entrega múltiples mensajes consecutivos de `<= 2000` caracteres con bloques de código correctamente cerrados y reabiertos.
2. Con `api-agent` detenido o simulando timeout, el jugador envía una consulta.
   - **Esperado**: El bot envía un aviso amigable de error temporal; al reactivar `api-agent`, la siguiente consulta en el mismo hilo funciona sin reiniciar el bot.
