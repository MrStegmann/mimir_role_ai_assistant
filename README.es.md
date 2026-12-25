# Mimir - Roleplay AI Assistant

[English](README.md) | [Español](README.es.md)

Asistente conversacional de rol para jugadores en Discord con recuperación híbrida obligatoria sobre **Qdrant** (`BAAI/bge-m3`), generación local mediante **Ollama** (`OLLAMA_BASE_URL` / `OLLAMA_MODEL`), persistencia separada por dominios en **MongoDB** (`dmai_agent`, `dmai_discord`, `dmai_telemetry`), **Backoffice Web** administrativo con informes de telemetría, control de concurrencia, rate limiting y observabilidad operativa.

```mermaid
flowchart LR
    U[Jugador en Discord] --> B[discord-bot<br/>discord.py]
    A[Administrador] --> W[backoffice-web<br/>React + Vite]
    B -->|AGENT_API_URL| API[api-agent<br/>FastAPI + LangGraph]
    B -->|/telemetry/events| API
    W -->|/admin/*| API
    API --> RAG[Subgrafo Rules/Lore RAG]
    API --> TOOLS[Ficha / CSV / Cálculo / Historial]
    RAG --> Q[(Qdrant)]
    RAG --> O[Ollama local]
    TOOLS --> MA[(MongoDB<br/>dmai_agent)]
    API --> MT[(MongoDB<br/>dmai_telemetry)]
    B --> MD[(MongoDB<br/>dmai_discord)]
```

## Confidencialidad y Manuales de la Base de Conocimiento

> [!IMPORTANT]
> Los manuales, guías y catálogos CSV de rol indexados en **Qdrant** (y MongoDB) **no se suben a este repositorio por confidencialidad**.

La carpeta `docs/manual/` está excluida intencionalmente mediante `.gitignore` para proteger las reglas propietarias, el *lore* y el material de referencia. Por este motivo, al clonar el repositorio dispondrás de toda la aplicación, pero sin el corpus privado.

Para cargar tu propia instancia:

1. Coloca tus archivos autorizados en formato Markdown (`.md`) y CSV (`.csv`) localmente dentro de `docs/manual/` (nunca los subas al control de versiones).
2. Ingesta el contenido en Qdrant y MongoDB mediante el módulo CLI de ingesta:
   ```powershell
   cd agent
   uv run python -m dmai_agent.rag.ingest --manual-dir ../docs/manual
   ```
3. Como alternativa, sube y gestiona los documentos desde el **Backoffice Web** una vez iniciados los servicios (`POST /admin/documents/upload`).

## Arquitectura

- **`agent/` (`dmai-agent`)**: Servicio FastAPI + LangGraph (`Validación → Desambiguación / Subgrafo Rules RAG / Flujo de Ficha / Herramientas → Output Guard → Generación / Corte fijo`) con:
  - **Subgrafo Rules/Lore RAG** (`dmai_agent.graph.rules_rag`): filtro de dominio que delega consultas ambiguas o no clasificadas a la compuerta de evidencia (reduciendo falsos positivos fuera de dominio), reescritura autónoma de consultas con validación posterior, recuperación híbrida en Qdrant, compuerta estricta de evidencia (`RULES_RAG_SCORE_THRESHOLD`, calibrado para Qdrant RRF en `0.25`) y verificación de fidelidad al manual.
  - **Seguridad y Guardrails (`dmai_agent.security`)**: aislamiento de datos no fiables mediante *nonces* por petición (`prompt_isolation`) para mitigar inyección indirecta, verificación determinista híbrida de salida (`output_guard`) que bloquea fugas de secretos, credenciales o *system prompts* y redacta PII incidental o encabezados internos de fuentes, autenticación entre servicios (`X-Agent-Service-Token`) con control de propietario en `/agent/*` y validación de arranque *fail-closed* ante secretos ausentes, cortos o de ejemplo.
  - **Herramientas deterministas, desambiguación y catálogos**: desambiguación de intención con confirmación humana (`disambiguation`), flujo guiado de ficha de personaje (`character_flow`), consulta y formateo determinista de hechizos y catálogos CSV en MongoDB (`csv_catalog_store`, `csv_mongo_tool`, `spell_formatter`, `catalog_info_tool`) con lista blanca de columnas y sin *fallbacks* arbitrarios, herramienta matemática segura (`math_tool`), búsqueda de reglas (`rules_search_tool`), búsqueda aislada en historial (`history_search_tool`), campañas y notas de partida.
  - **Concurrencia, observabilidad y telemetría**: `InferenceGate` (cola FIFO y timeout configurable), `WriteSerializer` (`asyncio.Lock`), comprobación de salud (`GET /health` y `GET /health/live`), trazabilidad estructurada en JSON con `loguru` y pipeline asíncrono no bloqueante de telemetría (`telemetry_pipeline`, `telemetry_store`, `telemetry_report`) que persiste registros de interacción y errores en `dmai_telemetry`.
- **`discord/` (`dmai-discord`)**: Bot multiservidor en `discord.py` v2.4+ conectado a **`api-agent`** mediante `AGENT_API_URL` (`AgentClient` con `X-Agent-Service-Token`) y a **MongoDB** (`dmai_discord`). Opera en cualquier servidor donde sea invitado: los administradores configuran dinámicamente el canal permitido y el rol requerido mediante `/set-channel` y `/set-rol` (persistidos por servidor en MongoDB). Conserva *stubs* deshabilitados de comandos legados (`/asistente`, `/ficha`, `/campana`, `/notas`), historial aislado por sesión (`history_store`), cola FIFO por sesión, `UserRateLimiter`, división inteligente de respuestas `> 2000` caracteres y envío de eventos de telemetría a `POST /telemetry/events`.
- **`backoffice/` (`backoffice-web`)**: SPA en React 18 + TypeScript + Vite + Tailwind CSS con autenticación JWT (`/login`), CRUD y editor Markdown del corpus RAG (`/documents`), chat de pruebas con inspección de *chunks* y *scores* (`/chat`) y panel de telemetría (`/telemetry`, `/telemetry/:interactionId`) con tarjetas KPI, filtros, detalle por interacción y exportación en CSV, JSON y Markdown.

## Variables de Entorno Principales (`.env`)

Consulta [`.env.example`](.env.example) para la plantilla completa y todos los parámetros de ajuste fino (`RULES_RAG_*`, `RAG_*`, `OLLAMA_*`, `TELEMETRY_*`).

> [!NOTE]
> `GUILD_ID`, `PLAYER_ROLE_ID` y `SPECIALIZED_CHANNEL_ID` **ya no se configuran en `.env`**. El bot funciona en múltiples servidores de Discord y los administradores definen el canal y el rol por servidor con `/set-channel` y `/set-rol`.

| Variable | Servicio | Defecto | Descripción |
|---|---|---|---|
| `QDRANT_URI` | `api-agent` | *(requerido)* | URI del cluster o instancia de Qdrant |
| `QDRANT_API` | `api-agent` | *(opcional)* | API Key de Qdrant |
| `QDRANT_COLLECTION` | `api-agent` | `dmai_manual` | Nombre de la colección vectorial |
| `MONGO_URI` | `api-agent`, `discord-bot` | *(requerido)* | URI de conexión a MongoDB |
| `MONGODB_AGENT_DB` | `api-agent` | `dmai_agent` | Base lógica del agente (documentos, catálogos CSV, fichas, campañas, notas, admin) |
| `MONGODB_DISCORD_DB` | `discord-bot` | `dmai_discord` | Base lógica de configuración por servidor, hilos e historial de Discord |
| `MONGODB_TELEMETRY_DB` | `api-agent` | `dmai_telemetry` | Base lógica de registros de telemetría y eventos de error |
| `OLLAMA_BASE_URL` | `api-agent` | *(requerido, sin default)* | URL base HTTP/HTTPS de la instancia local de Ollama |
| `OLLAMA_MODEL` | `api-agent` | *(requerido, sin default)* | Nombre exacto del modelo disponible en Ollama (`ollama list`) |
| `OLLAMA_TIMEOUT_SECONDS` | `api-agent` | `120.0` | Timeout HTTP máximo por petición hacia Ollama (`> 0`) |
| `OLLAMA_TEMPERATURE` | `api-agent` | `0.0` | Temperatura de generación para RAG (`0.0` - `1.0`) |
| `OLLAMA_CONVERSATIONAL_TEMPERATURE` | `api-agent` | `0.25` | Temperatura conversacional en español (`0.0` - `1.0`) |
| `OLLAMA_THINK` | `api-agent` | *(vacío)* | Modo *thinking* en Ollama (`true` / `false`; vacío usa el defecto del modelo) |
| `LLM_GENERATION_TIMEOUT_SECONDS` | `api-agent` | `120` | Presupuesto máximo de generación LLM en el agente (s) |
| `RAG_TOP_K` / `RAG_SCORE_THRESHOLD` | `api-agent` | `5` / `0.015` | Top-K y umbral de puntuación base de recuperación |
| `CHUNK_MAX_CHARS` / `RAG_CONTEXT_MAX_CHARS` | `api-agent` | `1800` / `3000` | Tamaño máximo de chunk estructural y presupuesto de contexto RAG |
| `RULES_RAG_SCORE_THRESHOLD` | `api-agent` | `0.25` | Umbral estricto de evidencia del subgrafo Rules/Lore RAG (Qdrant RRF) |
| `RULES_RAG_REWRITE_TIMEOUT_SECONDS` | `api-agent` | `20.0` | Timeout de la reescritura autónoma de consultas (s) |
| `RULES_RAG_VERIFY_TIMEOUT_SECONDS` | `api-agent` | `45.0` | Timeout de la verificación de fidelidad al manual (s) |
| `RULES_RAG_RETRIEVAL_TIMEOUT_SECONDS` | `api-agent` | `15.0` | Timeout de recuperación híbrida en Qdrant (s) |
| `RULES_RAG_PER_QUERY_K` / `RULES_RAG_TOTAL_K` | `api-agent` | `5` / `6` | Chunks recuperados por consulta y total fusionado |
| `RULES_RAG_HISTORY_TURNS` | `api-agent` | `4` | Turnos recientes enviados al subgrafo Rules/Lore RAG |
| `RULES_RAG_MAX_GENERATION_ATTEMPTS` | `api-agent` | `2` | Reintentos máximos de generación dentro del subgrafo |
| `RULES_RAG_MAX_ANSWER_CHARS` | `api-agent` | `1800` | Longitud objetivo máxima de la respuesta final |
| `CONTEXT_WINDOW_MAX_TOKENS` / `CONTEXT_SUMMARY_TRIGGER_TURNS` | `api-agent` | `8192` / `8` | Ventana de contexto y umbral de turnos para resumen |
| `INFERENCE_MAX_CONCURRENCY` | `api-agent` | `1` | Número máximo de inferencias simultáneas (≥ 1) |
| `INFERENCE_QUEUE_TIMEOUT_SECONDS` | `api-agent` | `60` | Tiempo máximo de espera en cola antes de responder `system_busy` (s) |
| `HEALTH_COMPONENT_TIMEOUT_SECONDS` | `api-agent` | `2` | Timeout individual por componente en `GET /health` (s) |
| `LOG_LEVEL` | `api-agent` | `INFO` | Nivel de registro estructurado (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `SESSION_HISTORY_WINDOW` | `api-agent`, `discord-bot` | `10` | Número máximo de mensajes recientes aislados por sesión (`1..100`) |
| `DISCORD_TOKEN` | `discord-bot` | *(requerido)* | Token del bot en Discord Developer Portal |
| `AGENT_API_URL` | `discord-bot` | *(requerido, sin default)* | URL base de `api-agent` ejecutado en el host (ej. `http://localhost:8000`) |
| `DOCKER_AGENT_API_URL` | `discord-bot` | `http://api-agent:8000` | Override opcional para `discord-bot` en Docker Compose |
| `AGENT_API_TIMEOUT_SECONDS` | `discord-bot` | `120.0` | Timeout HTTP por consulta hacia `api-agent` (s) |
| `AGENT_SERVICE_TOKEN` | `api-agent`, `discord-bot` | *(requerido)* | Token compartido enviado en `X-Agent-Service-Token` para `/agent/*` y `/telemetry/events` (≥ 32 caracteres) |
| `DISCORD_MAX_MESSAGE_LEN` / `USER_COOLDOWN_SECONDS` | `discord-bot` | `2000` / `5` | Longitud máxima en Discord e intervalo mínimo por usuario en segundos (≤ 0 desactiva) |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD_HASH` | `api-agent` | `admin` / *(hash bcrypt)* | Credenciales de acceso al Backoffice Web (validación *fail-closed* al iniciar) |
| `JWT_SECRET` / `JWT_EXPIRE_MINUTES` | `api-agent` | *(requerido)* / `480` | Secreto para tokens JWT del Backoffice (≥ 32 caracteres) y expiración |
| `COOKIE_SECURE` / `BACKOFFICE_CORS_ORIGINS` | `api-agent` | `false` / `["http://localhost:5173","http://localhost:3000"]` | Flag de cookie segura y orígenes CORS permitidos |
| `TELEMETRY_ENABLED` / `TELEMETRY_RETENTION_DAYS` | `api-agent` | `true` / `90` | Activa la persistencia de telemetría y su retención TTL |
| `TELEMETRY_MAX_QUERY_CHARS` / `TELEMETRY_MAX_RESPONSE_CHARS` | `api-agent` | `8000` / `16000` | Límites de truncado para payloads guardados en telemetría |
| `TELEMETRY_WRITE_TIMEOUT_SECONDS` | `api-agent` | `3.0` | Timeout por escritura en segundo plano de telemetría (s) |
| `TELEMETRY_EXPORT_MAX_RECORDS` / `TELEMETRY_REPORT_MAX_RECORDS` | `api-agent` | `5000` / `500` | Máximo de registros por exportación y por informe Markdown |
| `TELEMETRY_HASH_SALT` | `api-agent` | *(opcional)* | Salt opcional para HMAC-SHA256 de `user_id_hash` (por defecto deriva de `JWT_SECRET`) |

## Endpoints Principales y Observabilidad

- **Salud y disponibilidad**:
  - `GET /health/live`: Liveness probe inmediato (`200 OK`, `{"status": "alive"}`). Usado por Docker Compose para no bloquear el arranque mientras el modelo local se calienta.
  - `GET /health`: Readiness público en paralelo con timeout por componente (`HEALTH_COMPONENT_TIMEOUT_SECONDS`): `model` (Ollama `GET /api/tags`), `storage` (colección `documents` en MongoDB), `database` (ping y colecciones de usuarios/sesiones en MongoDB) y `vector` (colección `QDRANT_COLLECTION` en Qdrant). Devuelve `200 OK` si los 4 están sanos o `503 Service Unavailable` si falla alguno, sin exponer URIs ni credenciales.
- **Agente (`/agent/*`, requiere `X-Agent-Service-Token`)**:
  - `POST /agent/query` y `POST /agent/context`: Ejecución del grafo RAG/ficha y preparación de contexto con guardrails.
  - `GET /agent/sessions/{session_key}/character` y `POST /agent/sessions/{session_key}/history/search`: Consulta de ficha activa y búsqueda aislada en el historial de la sesión.
  - `POST|GET /agent/campaigns`, `PATCH /agent/campaigns/{campaign_id}` y `POST|GET /agent/notes`: Gestión y consulta de campañas y notas de partida aisladas por propietario.
- **Ingesta de telemetría (`/telemetry/*`, requiere `X-Agent-Service-Token` o token Bearer)**:
  - `POST /telemetry/events`: Valida eventos internos (ej. desde `discord-bot`) contra un catálogo cerrado de orígenes y encola su persistencia no bloqueante en `dmai_telemetry` (`202 Accepted`).
- **Backoffice (`/admin/*`)**:
  - `POST /admin/auth/login`, `POST /admin/auth/logout`, `GET /admin/auth/me`: Autenticación con JWT en cookie y bloqueo por intentos fallidos (5 intentos por origen en 15 minutos → `429 Too Many Requests`).
  - `GET /admin/documents`, `POST /admin/documents/upload`, `GET|PUT|DELETE /admin/documents/{doc_id}`: Gestión atómica e indexación de documentos del manual, validación estricta de rutas y borrado permanente con auditoría.
  - `GET|POST /admin/chat`, `PATCH|DELETE /admin/chat/{session_id}`, `GET /admin/chat/{session_id}/messages`, `POST /admin/chat/{session_id}/chat`: Sesiones y chat de pruebas administrativo.
  - `GET /admin/telemetry`, `GET /admin/telemetry/summary`, `GET /admin/telemetry/{interaction_id}`, `GET|POST /admin/telemetry/export`, `GET /admin/telemetry/{interaction_id}/export`, `POST /admin/telemetry/events`: Resúmenes KPI, búsqueda filtrada, detalle de interacción y exportación en CSV/JSON/Markdown (con neutralización de inyección de fórmulas en CSV).
- **Trazabilidad estructurada (`event="agent_query"`)**: Cada consulta emite un registro JSON en `stderr` con `source` (`discord` | `admin`), `session_key`, `latency_ms`, `retrieval_scores`, `guardrail_triggered`, `decision`, `queue_wait_ms` y taxonomía de fallo (`failure_type`: `structural` | `content` | `security`, capa y motivo), sin incluir texto de preguntas/respuestas ni credenciales/URIs.

## Ejecución por Separado y Pruebas

> [!IMPORTANT]
> Antes de iniciar los servicios, crea `.env` en la raíz a partir de [`.env.example`](.env.example) y asegúrate de tener accesibles **Qdrant**, **MongoDB** y tu instancia local de **Ollama**.

### 1. Backend API y Agente RAG (`agent/`)

```powershell
cd agent

# Instalar / sincronizar dependencias
uv sync

# (Opcional) Ingestar tu corpus local de docs/manual en Qdrant y MongoDB
uv run python -m dmai_agent.rag.ingest --manual-dir ../docs/manual

# (Opcional) Probar búsqueda híbrida desde CLI
uv run python -m dmai_agent.rag.ingest --query "¿Cómo funciona la creación de personaje?"

# Iniciar el servidor FastAPI (puerto 8000)
uv run uvicorn dmai_agent.api.app:app --host 0.0.0.0 --port 8000 --reload

# Ejecutar pruebas del backend (incluye suites offline de seguridad y telemetría)
uv run pytest -q
```

### 2. Bot de Discord (`discord/`)

> [!NOTE]
> El bot delega las consultas a **`api-agent`** (`AGENT_API_URL`) y guarda la configuración por servidor, hilos e historial en **MongoDB** (`dmai_discord`). Asegúrate de tener `api-agent` en ejecución (por ejemplo en `http://localhost:8000`). Una vez invitado el bot a un servidor, ejecuta `/set-channel` y `/set-rol` como administrador.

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

## Ejecución con Docker Compose

> [!NOTE]
> En [`docker-compose.yml`](docker-compose.yml), `api-agent` se publica únicamente en `127.0.0.1:8000`, `backoffice-web` en el puerto `3000` y todos los servicios se conectan a las instancias externas de **Qdrant**, **MongoDB** y **Ollama** configuradas en `.env`.

```powershell
# Levantar todos los servicios
docker compose up -d --build

# O levantar cada pieza por separado
docker compose up -d --build api-agent
docker compose up -d --build discord-bot
docker compose up -d --build backoffice-web
```

## Documentación Adicional

- [Configuración detallada del agente](docs/CONFIGURACION_AGENTE.md)
- [Análisis de fallos RAG](docs/REPORTE_ANALISIS_FALLOS_RAG.md)
- [Evaluación de herramientas LLM](docs/EVALUACION_HERRAMIENTAS_LLM.md)
