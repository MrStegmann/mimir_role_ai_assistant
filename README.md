# DMAI — Asistente de Rol para Discord con RAG Tool-First y Backoffice

Asistente conversacional de rol para jugadores en Discord con recuperación híbrida obligatoria sobre **Qdrant** (`BAAI/bge-m3`), generación local mediante **Ollama** (`OLLAMA_BASE_URL` / `OLLAMA_MODEL`), persistencia unificada en **MongoDB**, **Backoffice Web** administrativo, control de concurrencia, rate limiting y observabilidad operativa.

---

## Arquitectura

- **`agent/` (`dmai-agent`)**: Servicio FastAPI + LangGraph (`Validación → Subgrafo Rules RAG / Flujo de Ficha / Herramientas → Generación / Corte fijo`) con:
  - **Subgrafo Rules/Lore RAG** (`dmai_agent.graph.rules_rag`): filtro de dominio, reescritura autónoma de consultas, recuperación híbrida en Qdrant, compuerta de evidencia (`RULES_RAG_SCORE_THRESHOLD`) y verificación de fidelidad al manual.
  - **Gestión de partida y herramientas**: flujo guiado de ficha de personaje (`character_flow`), catálogo estructurado desde CSV en MongoDB (`csv_mongo_tool`), búsqueda aislada en historial (`history_search_tool`), campañas y notas de partida.
  - **Concurrencia y observabilidad**: `InferenceGate` (cola FIFO y timeout configurable), `WriteSerializer` (`asyncio.Lock`), comprobación de salud (`GET /health` y `GET /health/live`), endpoints `/agent/*` y `/admin/*`, y trazabilidad estructurada en JSON con `loguru`.
- **`discord/` (`dmai-discord`)**: Bot en `discord.py` v2.4+ conectado al servicio **`api-agent`** mediante `AGENT_API_URL` (`AgentClient`) y a **MongoDB**. Incluye comandos slash para hilos privados no invitables (`/asistente`, `/ficha`, `/campana`, `/notas`), historial aislado por sesión (`discord_session_history`), guardia por servidor, rol y canal (`GUILD_ID`, `PLAYER_ROLE_ID`, `SPECIALIZED_CHANNEL_ID`), cola FIFO por sesión, `UserRateLimiter` y división inteligente de respuestas `> 2000` caracteres.
- **`backoffice/` (`backoffice-web`)**: SPA en React 18 + TypeScript + Vite + Tailwind CSS con autenticación JWT (`/admin/auth/*`), gestión del corpus RAG (`docs/manual`) y chat de pruebas con inspección de *chunks* y *scores*.

---

## Variables de Entorno Principales (`.env`)

Consulta [`.env.example`](.env.example) para la plantilla completa y todos los parámetros de ajuste fino (`RULES_RAG_*`, `RAG_*`, `OLLAMA_*`).

| Variable | Servicio | Defecto | Descripción |
|---|---|---|---|
| `QDRANT_URI` | `api-agent` | *(requerido)* | URI del cluster o instancia de Qdrant |
| `QDRANT_API` | `api-agent` | *(opcional)* | API Key de Qdrant |
| `QDRANT_COLLECTION` | `api-agent` | `dmai_manual` | Nombre de la colección vectorial |
| `MONGO_URI` | `api-agent`, `discord-bot` | *(requerido)* | URI de conexión a MongoDB |
| `MONGODB_DB` | `api-agent`, `discord-bot` | `dmai_characters` | Base de datos MongoDB |
| `OLLAMA_BASE_URL` | `api-agent` | *(requerido, sin default)* | URL base HTTP/HTTPS de la instancia local de Ollama |
| `OLLAMA_MODEL` | `api-agent` | *(requerido, sin default)* | Nombre exacto del modelo disponible en Ollama (`ollama list`) |
| `OLLAMA_TIMEOUT_SECONDS` | `api-agent` | `120.0` | Timeout HTTP máximo por petición hacia Ollama (`> 0`) |
| `OLLAMA_TEMPERATURE` | `api-agent` | `0.0` | Temperatura de generación para RAG (`0.0` - `1.0`) |
| `OLLAMA_CONVERSATIONAL_TEMPERATURE` | `api-agent` | `0.25` | Temperatura conversacional en español (`0.0` - `1.0`) |
| `OLLAMA_THINK` | `api-agent` | *(vacío)* | Modo *thinking* en Ollama (`true` / `false`; vacío usa el defecto del modelo) |
| `LLM_GENERATION_TIMEOUT_SECONDS` | `api-agent` | `90` | Presupuesto máximo de generación LLM en el agente (s) |
| `RULES_RAG_SCORE_THRESHOLD` | `api-agent` | `0.48` | Umbral estricto de evidencia del subgrafo Rules/Lore RAG |
| `INFERENCE_MAX_CONCURRENCY` | `api-agent` | `1` | Número máximo de inferencias simultáneas ($\ge 1$) |
| `INFERENCE_QUEUE_TIMEOUT_SECONDS` | `api-agent` | `60` | Tiempo máximo de espera en cola antes de responder `system_busy` (s) |
| `HEALTH_COMPONENT_TIMEOUT_SECONDS` | `api-agent` | `2` | Timeout individual por componente en `GET /health` (s) |
| `LOG_LEVEL` | `api-agent` | `INFO` | Nivel de registro estructurado (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `SESSION_HISTORY_WINDOW` | `api-agent`, `discord-bot` | `10` | Número máximo de mensajes recientes aislados por sesión (`1..100`) |
| `DISCORD_TOKEN` | `discord-bot` | *(requerido)* | Token del bot en Discord Developer Portal |
| `GUILD_ID` | `discord-bot` | *(requerido)* | ID del servidor de Discord autorizado |
| `PLAYER_ROLE_ID` | `discord-bot` | *(requerido)* | ID del rol de jugador autorizado |
| `SPECIALIZED_CHANNEL_ID` | `discord-bot` | *(requerido)* | ID del canal padre para hilos privados |
| `AGENT_API_URL` | `discord-bot` | *(requerido, sin default)* | URL base de `api-agent` (ej. `http://localhost:8000` o `http://api-agent:8000`) |
| `AGENT_API_TIMEOUT_SECONDS` | `discord-bot` | `120.0` | Timeout HTTP por consulta hacia `api-agent` (s) |
| `USER_COOLDOWN_SECONDS` | `discord-bot` | `5` | Intervalo mínimo por usuario en Discord en segundos ($\le 0$ desactiva) |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD_HASH` | `api-agent` | `admin` / *(hash bcrypt)* | Credenciales de acceso al Backoffice Web |
| `JWT_SECRET` | `api-agent` | *(requerido)* | Secreto para firma de tokens JWT del Backoffice ($\ge 32$ caracteres) |

---

## Endpoints Principales y Observabilidad

- **Salud y disponibilidad**:
  - `GET /health/live`: Liveness probe inmediato (`200 OK`, `{"status": "alive"}`). Usado por Docker Compose para no bloquear el arranque mientras el modelo local se calienta.
  - `GET /health`: Readiness público en paralelo con timeout por componente (`HEALTH_COMPONENT_TIMEOUT_SECONDS`): `model` (Ollama `GET /api/tags`), `storage` (colección `documents` en MongoDB), `database` (ping y colecciones de usuarios/sesiones en MongoDB) y `vector` (colección `QDRANT_COLLECTION` en Qdrant). Devuelve `200 OK` si los 4 están sanos o `503 Service Unavailable` si falla alguno, sin exponer URIs ni credenciales.
- **Agente (`/agent/*`)**:
  - `POST /agent/query` y `POST /agent/context`: Ejecución del grafo RAG/ficha y preparación de contexto con guardrails.
  - `GET /agent/sessions/{session_key}/character` y `POST /agent/sessions/{session_key}/history/search`: Consulta de ficha activa y búsqueda aislada en el historial de la sesión.
  - `POST|GET|PATCH /agent/campaigns` y `POST|GET /agent/notes`: Gestión y consulta de campañas y notas de partida.
- **Backoffice (`/admin/*`)**:
  - `POST /admin/auth/login`, `POST /admin/auth/logout`, `GET /admin/auth/me`: Autenticación con JWT en cookie.
  - `GET|POST /admin/documents`, `GET|PUT|DELETE /admin/documents/{doc_id}`: Gestión e indexación de documentos del manual.
  - `GET|POST|PATCH|DELETE /admin/chat`, `GET /admin/chat/{session_id}/messages`, `POST /admin/chat/{session_id}/chat`: Sesiones y chat de pruebas administrativo.
- **Trazabilidad estructurada (`event="agent_query"`)**: Cada consulta emite un registro JSON en `stderr` con `source` (`discord` | `admin`), `session_key`, `latency_ms`, `retrieval_scores`, `guardrail_triggered`, `decision` y `queue_wait_ms`, sin incluir texto de preguntas/respuestas ni credenciales/URIs.

---

## Ejecución por Separado y Pruebas

> [!IMPORTANT]
> Antes de iniciar los servicios, crea `.env` en la raíz a partir de [`.env.example`](.env.example) y asegúrate de tener accesibles **Qdrant**, **MongoDB** y tu instancia local de **Ollama**.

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

> [!NOTE]
> El bot delega las consultas a **`api-agent`** (`AGENT_API_URL`) y persiste hilos e historial en **MongoDB**. Asegúrate de tener `api-agent` en ejecución (por ejemplo en `http://localhost:8000`) y revisa [docs/deployment/discord-setup.md](docs/deployment/discord-setup.md) para configurar *intents* y permisos del canal especializado.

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

> [!NOTE]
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
