# DMAI — Asistente de Rol para Discord con RAG Tool-First y Backoffice

Asistente conversacional de rol para jugadores en Discord con recuperación híbrida obligatoria sobre **Qdrant** (`BAAI/bge-m3`), generación local mediante **Ollama** (`OLLAMA_BASE_URL` / `OLLAMA_MODEL`), persistencia unificada en **MongoDB**, **Backoffice Web** administrativo, control de concurrencia, rate limiting y observabilidad operativa.

---

## Arquitectura

- **`agent/` (`dmai-agent`)**: Servicio FastAPI + LangGraph (` Validación → Qdrant → Umbral → Generación / Corte fijo `), con `InferenceGate` (cola FIFO y timeout configurable), `WriteSerializer` (`asyncio.Lock`), comprobación de salud por componente (`GET /health` y `GET /health/live`), endpoints `/agent/*` y `/admin/*`, y trazabilidad estructurada en JSON con `loguru`.
- **`discord/` (`dmai-discord`)**: Bot en `discord.py` v2.4+ conectado **directamente al LLM local de Ollama** (`POST {OLLAMA_BASE_URL}/api/chat`) mediante variables obligatorias exclusivamente en `.env` (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`), sin depender de `api-agent`. Incluye comando `/asistente` para hilos privados no invitables (`discord_threads`), historial conversacional aislado por sesión en MongoDB (`discord_session_history`), guardia de seguridad por servidor y rol (`GUILD_ID`, `PLAYER_ROLE_ID`), cola FIFO por sesión, `UserRateLimiter` y división inteligente de respuestas `> 2000` caracteres.
- **`backoffice/` (`backoffice-web`)**: SPA en React 18 + TypeScript + Vite + Tailwind CSS para gestión del corpus RAG (`docs/manual`) y chat de pruebas con inspección de *chunks* y *scores*.

---

## Variables de Entorno Principales (`.env`)

Consulta [`.env.example`](.env.example) para la plantilla completa:

| Variable | Servicio | Defecto | Descripción |
|---|---|---|---|
| `QDRANT_URI` | `api-agent` | *(requerido)* | URI del cluster o instancia de Qdrant |
| `QDRANT_API` | `api-agent` | *(opcional)* | API Key de Qdrant |
| `QDRANT_COLLECTION` | `api-agent` | `dmai_manual` | Nombre de la colección vectorial |
| `MONGO_URI` | `api-agent`, `discord-bot` | *(requerido)* | URI de conexión a MongoDB |
| `MONGODB_DB` | `api-agent`, `discord-bot` | `dmai_characters` | Base de datos MongoDB |
| `OLLAMA_BASE_URL` | `api-agent`, `discord-bot` | *(requerido, sin default)* | URL base HTTP/HTTPS de la instancia local de Ollama (exclusivamente en `.env`) |
| `OLLAMA_MODEL` | `api-agent`, `discord-bot` | *(requerido, sin default)* | Nombre exacto del modelo disponible en Ollama (exclusivamente en `.env`) |
| `OLLAMA_TIMEOUT_SECONDS` | `api-agent`, `discord-bot` | `120.0` | Timeout HTTP máximo por petición hacia Ollama (`> 0`) |
| `OLLAMA_TEMPERATURE` | `api-agent`, `discord-bot` | `0.0` | Temperatura de generación para Ollama (`0.0` - `1.0`) |
| `INFERENCE_MAX_CONCURRENCY` | `api-agent` | `1` | Número máximo de inferencias simultáneas ($\ge 1$) |
| `INFERENCE_QUEUE_TIMEOUT_SECONDS` | `api-agent` | `60` | Tiempo máximo de espera en cola antes de responder `system_busy` (s) |
| `HEALTH_COMPONENT_TIMEOUT_SECONDS` | `api-agent` | `2` | Timeout individual por componente en `GET /health` (s) |
| `LOG_LEVEL` | `api-agent` | `INFO` | Nivel de registro estructurado (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `SESSION_HISTORY_WINDOW` | `api-agent`, `discord-bot` | `10` | Número máximo de mensajes recientes aislados por sesión (`1..100`) |
| `USER_COOLDOWN_SECONDS` | `discord-bot` | `5` | Intervalo mínimo por usuario en Discord en segundos ($\le 0$ desactiva) |

---

## Endpoints de Estado y Observabilidad

- **`GET /health/live`**: Liveness probe inmediato (`200 OK`, `{"status": "alive"}`). Utilizado por el `healthcheck` de Docker Compose para no bloquear el arranque mientras el modelo local se calienta en segundo plano.
- **`GET /health`**: Readiness público por componente sin autenticación. Evalúa en paralelo con timeout por componente (`HEALTH_COMPONENT_TIMEOUT_SECONDS`):
  - `model`: conectividad con la instancia local de Ollama (`GET /api/tags`, `ok` / `unreachable`).
  - `storage`: acceso a la colección persistente `documents` en MongoDB.
  - `database`: ping y acceso a las colecciones de usuarios y sesiones en MongoDB.
  - `vector`: conectividad con Qdrant y existencia de la colección `QDRANT_COLLECTION` (`ok` / `collection_missing` / `unreachable`).
  - Devuelve **`200 OK`** (`status: "ok"`) únicamente si los 4 componentes están `healthy`, o **`503 Service Unavailable`** (`status: "unavailable"`) si falla cualquiera, sin exponer URIs ni credenciales.
- **Trazabilidad estructurada (`event="agent_query"`)**: Cada consulta emite un registro JSON en `stderr` con `source` (`discord` | `admin`), `session_key`, `latency_ms`, `retrieval_scores`, `guardrail_triggered`, `decision` y `queue_wait_ms`, sin incluir jamás el texto de la pregunta/respuesta ni credenciales/URIs.

---

## Ejecución por Separado y Pruebas

Asegúrate de tener configurado el archivo `.env` en la raíz del proyecto (a partir de [`.env.example`](.env.example)) y las instancias de **Qdrant** y **MongoDB** accesibles antes de iniciar los servicios.

### 1. Backend API y Agente RAG (`agent/`)

```powershell
cd agent

# Instalar / sincronizar dependencias
uv sync

# (Opcional) Ingestar el corpus de docs/manual en Qdrant y MongoDB
uv run python -m dmai_agent.rag.ingest --manual-dir ../docs/manual

# (Opcional) Probar búsqueda híbrida desde CLI
uv run python -m dmai_agent.rag.ingest --query "¿Cómo funciona la creación de personaje?"

# Iniciar el servidor FastAPI (puerto 8000)
uv run uvicorn dmai_agent.api.app:app --host 0.0.0.0 --port 8000 --reload

# Ejecutar pruebas del backend
uv run pytest -q
```

### 2. Bot de Discord (`discord/`)

> Se conecta **directamente a tu instancia local de Ollama** y a **MongoDB** (no requiere que `api-agent` esté corriendo). Asegúrate de definir `OLLAMA_BASE_URL` y `OLLAMA_MODEL` exclusivamente en `.env` (sin valores por defecto en el código). Consulta también [docs/deployment/discord-setup.md](docs/deployment/discord-setup.md) para los *intents* y permisos del canal especializado.

```powershell
cd discord

# Instalar / sincronizar dependencias (incluye pytest para pruebas)
uv sync --group dev

# Iniciar el bot de Discord
uv run python -m dmai_discord.main

# Ejecutar pruebas del bot
uv run pytest -q
```

### 3. Backoffice Web (`backoffice/`)

> En modo desarrollo, Vite redirige automáticamente las peticiones `/admin` hacia `http://localhost:8000`.

```powershell
cd backoffice

# Instalar dependencias
npm install

# Iniciar servidor de desarrollo (http://localhost:5173)
npm run dev

# Compilar para producción y previsualizar
npm run build
npm run preview

# Ejecutar pruebas del frontend
npm test
```

---

## Ejecución con Docker Compose

Para levantar todo el stack o cada servicio individualmente en contenedores:

```powershell
# Levantar todos los servicios
docker compose up -d --build

# O levantar cada pieza por separado
docker compose up -d --build api-agent
docker compose up -d --build discord-bot
docker compose up -d --build backoffice-web
```
