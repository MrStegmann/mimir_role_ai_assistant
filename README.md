# Mimir - Roleplay AI Assistant

[English](README.md) | [Español](README.es.md)

Conversational roleplay AI assistant for Discord players featuring mandatory hybrid retrieval on **Qdrant** (`BAAI/bge-m3`), local generation via **Ollama** (`OLLAMA_BASE_URL` / `OLLAMA_MODEL`), domain-separated persistence in **MongoDB** (`dmai_agent`, `dmai_discord`, `dmai_telemetry`), an administrative **Backoffice Web** with telemetry reports, concurrency control, rate limiting, and operational observability.

```mermaid
flowchart LR
    U[Discord Player] --> B[discord-bot<br/>discord.py]
    A[Administrator] --> W[backoffice-web<br/>React + Vite]
    B -->|AGENT_API_URL| API[api-agent<br/>FastAPI + LangGraph]
    B -->|/telemetry/events| API
    W -->|/admin/*| API
    API --> RAG[Rules/Lore RAG Subgraph]
    API --> TOOLS[Character / CSV / Math / History]
    RAG --> Q[(Qdrant)]
    RAG --> O[Local Ollama]
    TOOLS --> MA[(MongoDB<br/>dmai_agent)]
    API --> MT[(MongoDB<br/>dmai_telemetry)]
    B --> MD[(MongoDB<br/>dmai_discord)]
```

## Confidentiality & Knowledge Base Manuals

> [!IMPORTANT]
> The roleplay manuals, guides, and CSV catalogs indexed into **Qdrant** (and MongoDB) are **not included in this repository due to confidentiality**.

The `docs/manual/` directory is intentionally excluded via `.gitignore` to protect proprietary game rules, lore, and reference materials. Because of this, cloning the repository gives you the full application stack without the private corpus.

To populate your own instance:

1. Place your authorized Markdown (`.md`) and CSV (`.csv`) files locally inside `docs/manual/` (never commit them to version control).
2. Ingest them into Qdrant and MongoDB using the CLI ingestion module:
   ```powershell
   cd agent
   uv run python -m dmai_agent.rag.ingest --manual-dir ../docs/manual
   ```
3. Alternatively, upload and manage documents from the **Backoffice Web** once the services are running (`POST /admin/documents/upload`).

## Architecture

- **`agent/` (`dmai-agent`)**: FastAPI + LangGraph service (`Validation -> Disambiguation / Rules RAG Subgraph / Character Flow / Tools -> Output Guard -> Generation / Hard Cutoff`) featuring:
  - **Rules/Lore RAG Subgraph** (`dmai_agent.graph.rules_rag`): domain filter that delegates ambiguous or unclassified queries to the evidence gate (reducing out-of-domain false positives), autonomous query rewriting with post-rewrite validation, hybrid retrieval on Qdrant, strict evidence gate (`RULES_RAG_SCORE_THRESHOLD`, calibrated for Qdrant RRF at `0.25`), and manual faithfulness verification.
  - **Security & Guardrails (`dmai_agent.security`)**: per-request nonce-based untrusted data isolation (`prompt_isolation`) to mitigate indirect prompt injection, hybrid deterministic output verification (`output_guard`) that blocks secret/credential/system-prompt leaks and redacts incidental PII or internal source headers, service-to-service authentication (`X-Agent-Service-Token`) with owner enforcement on `/agent/*`, and fail-closed startup validation for weak or placeholder secrets.
  - **Deterministic Tools, Disambiguation & Catalogs**: intent disambiguation with human-in-the-loop confirmation (`disambiguation`), guided character sheet flow (`character_flow`), deterministic lookup and formatting of spells and CSV catalogs in MongoDB (`csv_catalog_store`, `csv_mongo_tool`, `spell_formatter`, `catalog_info_tool`) with column allowlists and no arbitrary fallbacks, safe math tool (`math_tool`), rules search tool (`rules_search_tool`), isolated session history search (`history_search_tool`), campaigns, and session notes.
  - **Concurrency, Observability & Telemetry**: `InferenceGate` (FIFO queue and configurable timeout), `WriteSerializer` (`asyncio.Lock`), health checks (`GET /health` and `GET /health/live`), structured JSON logging with `loguru`, and a non-blocking telemetry pipeline (`telemetry_pipeline`, `telemetry_store`, `telemetry_report`) persisting interaction logs and errors in `dmai_telemetry`.
- **`discord/` (`dmai-discord`)**: Multi-server `discord.py` v2.4+ bot connected to **`api-agent`** via `AGENT_API_URL` (`AgentClient` with `X-Agent-Service-Token`) and to **MongoDB** (`dmai_discord`). Operates in any guild where it is invited: administrators configure the allowed channel and required role dynamically via `/set-channel` and `/set-rol` (stored per guild in MongoDB). Includes legacy disabled stubs (`/asistente`, `/ficha`, `/campana`, `/notas`), session-isolated history (`history_store`), per-session FIFO queue, `UserRateLimiter`, smart splitting of responses over `2000` characters, and telemetry ingestion via `POST /telemetry/events`.
- **`backoffice/` (`backoffice-web`)**: React 18 + TypeScript + Vite + Tailwind CSS SPA with JWT authentication (`/login`), RAG corpus CRUD and Markdown editor (`/documents`), a test chat with *chunk* and *score* inspection (`/chat`), and a telemetry dashboard (`/telemetry`, `/telemetry/:interactionId`) with KPI summary cards, filtering, detail inspection, and CSV/JSON/Markdown report exports.

## Main Environment Variables (`.env`)

See [`.env.example`](.env.example) for the complete template and all fine-tuning parameters (`RULES_RAG_*`, `RAG_*`, `OLLAMA_*`, `TELEMETRY_*`).

> [!NOTE]
> `GUILD_ID`, `PLAYER_ROLE_ID`, and `SPECIALIZED_CHANNEL_ID` are **no longer configured in `.env`**. The bot works across multiple Discord servers, and administrators set the channel and role per server using `/set-channel` and `/set-rol`.

| Variable | Service | Default | Description |
|---|---|---|---|
| `QDRANT_URI` | `api-agent` | *(required)* | URI of the Qdrant cluster or instance |
| `QDRANT_API` | `api-agent` | *(optional)* | Qdrant API Key |
| `QDRANT_COLLECTION` | `api-agent` | `dmai_manual` | Vector collection name |
| `MONGO_URI` | `api-agent`, `discord-bot` | *(required)* | MongoDB connection URI |
| `MONGODB_AGENT_DB` | `api-agent` | `dmai_agent` | Logical DB for agent data (documents, CSV catalogs, characters, campaigns, notes, admin) |
| `MONGODB_DISCORD_DB` | `discord-bot` | `dmai_discord` | Logical DB for Discord guild config, threads, and history |
| `MONGODB_TELEMETRY_DB` | `api-agent` | `dmai_telemetry` | Logical DB for telemetry records and error events |
| `OLLAMA_BASE_URL` | `api-agent` | *(required, no default)* | Base HTTP/HTTPS URL of the local Ollama instance |
| `OLLAMA_MODEL` | `api-agent` | *(required, no default)* | Exact model name available in Ollama (`ollama list`) |
| `OLLAMA_TIMEOUT_SECONDS` | `api-agent` | `120.0` | Maximum HTTP timeout per Ollama request (`> 0`) |
| `OLLAMA_TEMPERATURE` | `api-agent` | `0.0` | Generation temperature for RAG (`0.0` - `1.0`) |
| `OLLAMA_CONVERSATIONAL_TEMPERATURE` | `api-agent` | `0.25` | Conversational temperature in Spanish (`0.0` - `1.0`) |
| `OLLAMA_THINK` | `api-agent` | *(empty)* | *Thinking* mode in Ollama (`true` / `false`; empty uses model default) |
| `LLM_GENERATION_TIMEOUT_SECONDS` | `api-agent` | `120` | Maximum LLM generation budget in the agent (s) |
| `RAG_TOP_K` / `RAG_SCORE_THRESHOLD` | `api-agent` | `5` / `0.015` | Base retrieval top-K and score threshold |
| `CHUNK_MAX_CHARS` / `RAG_CONTEXT_MAX_CHARS` | `api-agent` | `1800` / `3000` | Structural chunk size and RAG context character budget |
| `RULES_RAG_SCORE_THRESHOLD` | `api-agent` | `0.25` | Strict evidence threshold for the Rules/Lore RAG subgraph (Qdrant RRF) |
| `RULES_RAG_REWRITE_TIMEOUT_SECONDS` | `api-agent` | `20.0` | Autonomous query rewrite timeout (s) |
| `RULES_RAG_VERIFY_TIMEOUT_SECONDS` | `api-agent` | `45.0` | Manual faithfulness verification timeout (s) |
| `RULES_RAG_RETRIEVAL_TIMEOUT_SECONDS` | `api-agent` | `15.0` | Hybrid retrieval timeout on Qdrant (s) |
| `RULES_RAG_PER_QUERY_K` / `RULES_RAG_TOTAL_K` | `api-agent` | `5` / `6` | Chunks retrieved per query and total merged |
| `RULES_RAG_HISTORY_TURNS` | `api-agent` | `4` | Recent turns passed into the Rules/Lore RAG subgraph |
| `RULES_RAG_MAX_GENERATION_ATTEMPTS` | `api-agent` | `2` | Maximum generation retries inside the subgraph |
| `RULES_RAG_MAX_ANSWER_CHARS` | `api-agent` | `1800` | Target maximum length of the final answer |
| `CONTEXT_WINDOW_MAX_TOKENS` / `CONTEXT_SUMMARY_TRIGGER_TURNS` | `api-agent` | `8192` / `8` | Context window budget and turn threshold for summarization |
| `INFERENCE_MAX_CONCURRENCY` | `api-agent` | `1` | Maximum concurrent inferences (>= 1) |
| `INFERENCE_QUEUE_TIMEOUT_SECONDS` | `api-agent` | `60` | Maximum queue wait before returning `system_busy` (s) |
| `HEALTH_COMPONENT_TIMEOUT_SECONDS` | `api-agent` | `2` | Per-component timeout in `GET /health` (s) |
| `LOG_LEVEL` | `api-agent` | `INFO` | Structured log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `SESSION_HISTORY_WINDOW` | `api-agent`, `discord-bot` | `10` | Maximum recent messages isolated per session (`1..100`) |
| `DISCORD_TOKEN` | `discord-bot` | *(required)* | Bot token from the Discord Developer Portal |
| `AGENT_API_URL` | `discord-bot` | *(required, no default)* | Base URL of `api-agent` when running on the host (e.g. `http://localhost:8000`) |
| `DOCKER_AGENT_API_URL` | `discord-bot` | `http://api-agent:8000` | Optional override for `discord-bot` inside Docker Compose |
| `AGENT_API_TIMEOUT_SECONDS` | `discord-bot` | `120.0` | HTTP timeout per request to `api-agent` (s) |
| `AGENT_SERVICE_TOKEN` | `api-agent`, `discord-bot` | *(required)* | Shared service token sent in `X-Agent-Service-Token` for `/agent/*` and `/telemetry/events` (>= 32 chars) |
| `DISCORD_MAX_MESSAGE_LEN` / `USER_COOLDOWN_SECONDS` | `discord-bot` | `2000` / `5` | Max Discord message length and per-user cooldown in seconds (<= 0 disables) |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD_HASH` | `api-agent` | `admin` / *(bcrypt hash)* | Backoffice Web admin credentials (fail-closed validation at startup) |
| `JWT_SECRET` / `JWT_EXPIRE_MINUTES` | `api-agent` | *(required)* / `480` | Secret for Backoffice JWT tokens (>= 32 chars) and expiration |
| `COOKIE_SECURE` / `BACKOFFICE_CORS_ORIGINS` | `api-agent` | `false` / `["http://localhost:5173","http://localhost:3000"]` | Cookie security flag and allowed CORS origins |
| `TELEMETRY_ENABLED` / `TELEMETRY_RETENTION_DAYS` | `api-agent` | `true` / `90` | Enables telemetry persistence and TTL retention window |
| `TELEMETRY_MAX_QUERY_CHARS` / `TELEMETRY_MAX_RESPONSE_CHARS` | `api-agent` | `8000` / `16000` | Truncation limits for stored telemetry payloads |
| `TELEMETRY_WRITE_TIMEOUT_SECONDS` | `api-agent` | `3.0` | Timeout per background telemetry write (s) |
| `TELEMETRY_EXPORT_MAX_RECORDS` / `TELEMETRY_REPORT_MAX_RECORDS` | `api-agent` | `5000` / `500` | Max records per export and per Markdown report |
| `TELEMETRY_HASH_SALT` | `api-agent` | *(optional)* | Optional salt for HMAC-SHA256 `user_id_hash` (defaults to deriving from `JWT_SECRET`) |

## Main Endpoints & Observability

- **Health & Readiness**:
  - `GET /health/live`: Immediate liveness probe (`200 OK`, `{"status": "alive"}`). Used by Docker Compose so startup is not blocked while the local model warms up.
  - `GET /health`: Public readiness check run in parallel with per-component timeout (`HEALTH_COMPONENT_TIMEOUT_SECONDS`): `model` (Ollama `GET /api/tags`), `storage` (MongoDB `documents` collection), `database` (MongoDB ping and user/session collections), and `vector` (Qdrant `QDRANT_COLLECTION`). Returns `200 OK` if all 4 are healthy or `503 Service Unavailable` if any fail, without exposing URIs or credentials.
- **Agent (`/agent/*`, requires `X-Agent-Service-Token`)**:
  - `POST /agent/query` and `POST /agent/context`: Executes the RAG/character-sheet graph and prepares context with guardrails.
  - `GET /agent/sessions/{session_key}/character` and `POST /agent/sessions/{session_key}/history/search`: Queries the active character sheet and searches isolated session history.
  - `POST|GET /agent/campaigns`, `PATCH /agent/campaigns/{campaign_id}`, and `POST|GET /agent/notes`: Manages and queries owner-scoped campaigns and session notes.
- **Telemetry Ingestion (`/telemetry/*`, requires `X-Agent-Service-Token` or Bearer token)**:
  - `POST /telemetry/events`: Validates internal events (e.g. from `discord-bot`) against a closed origin catalog and enqueues non-blocking persistence in `dmai_telemetry` (`202 Accepted`).
- **Backoffice (`/admin/*`)**:
  - `POST /admin/auth/login`, `POST /admin/auth/logout`, `GET /admin/auth/me`: Cookie-based JWT authentication with login rate limiting (5 failed attempts per origin within 15 minutes -> `429 Too Many Requests`).
  - `GET /admin/documents`, `POST /admin/documents/upload`, `GET|PUT|DELETE /admin/documents/{doc_id}`: Atomic manual document management, strict path validation, indexing, and permanent deletion with audit logging.
  - `GET|POST /admin/chat`, `PATCH|DELETE /admin/chat/{session_id}`, `GET /admin/chat/{session_id}/messages`, `POST /admin/chat/{session_id}/chat`: Admin test chat sessions.
  - `GET /admin/telemetry`, `GET /admin/telemetry/summary`, `GET /admin/telemetry/{interaction_id}`, `GET|POST /admin/telemetry/export`, `GET /admin/telemetry/{interaction_id}/export`, `POST /admin/telemetry/events`: KPI summaries, filtered search, detail inspection, and CSV/JSON/Markdown exports (with CSV formula-injection neutralization).
- **Structured Tracing (`event="agent_query"`)**: Every query emits a JSON log entry to `stderr` with `source` (`discord` | `admin`), `session_key`, `latency_ms`, `retrieval_scores`, `guardrail_triggered`, `decision`, `queue_wait_ms`, and failure taxonomy (`failure_type`: `structural` | `content` | `security`, layer, and reason), without logging prompt/response text, credentials, or URIs.

## Running Services Individually & Testing

> [!IMPORTANT]
> Before starting the services, create `.env` at the project root from [`.env.example`](.env.example) and ensure **Qdrant**, **MongoDB**, and your local **Ollama** instance are reachable.

### 1. Backend API & RAG Agent (`agent/`)

```powershell
cd agent

# Install / sync dependencies
uv sync

# (Optional) Ingest your local corpus from docs/manual into Qdrant and MongoDB
uv run python -m dmai_agent.rag.ingest --manual-dir ../docs/manual

# (Optional) Test hybrid search from the CLI
uv run python -m dmai_agent.rag.ingest --query "How does character creation work?"

# Start the FastAPI server (port 8000)
uv run uvicorn dmai_agent.api.app:app --host 0.0.0.0 --port 8000 --reload

# Run backend tests (includes offline harness security and telemetry suites)
uv run pytest -q
```

### 2. Discord Bot (`discord/`)

> [!NOTE]
> The bot delegates queries to **`api-agent`** (`AGENT_API_URL`) and stores per-guild config, threads, and history in **MongoDB** (`dmai_discord`). Make sure `api-agent` is running (for example at `http://localhost:8000`). Once the bot joins a server, run `/set-channel` and `/set-rol` as an administrator.

```powershell
cd discord

# Install / sync dependencies (includes pytest for testing)
uv sync --group dev

# Start the Discord bot
uv run python -m dmai_discord.main

# Run bot tests
uv run pytest -q
```

### 3. Backoffice Web (`backoffice/`)

> [!NOTE]
> In development mode, Vite automatically proxies `/admin` requests to `http://localhost:8000`.

```powershell
cd backoffice

# Install dependencies
npm install

# Start the development server (http://localhost:5173)
npm run dev

# Build for production and preview
npm run build
npm run preview

# Run frontend tests
npm test
```

## Running with Docker Compose

> [!NOTE]
> In [`docker-compose.yml`](docker-compose.yml), `api-agent` is bound to `127.0.0.1:8000`, `backoffice-web` is exposed on port `3000`, and all services connect to the external **Qdrant**, **MongoDB**, and **Ollama** instances configured in `.env`.

```powershell
# Start all services
docker compose up -d --build

# Or start each service individually
docker compose up -d --build api-agent
docker compose up -d --build discord-bot
docker compose up -d --build backoffice-web
```

## Additional Documentation

- [Detailed Agent Configuration](docs/CONFIGURACION_AGENTE.md) *(Spanish)*
- [RAG Failure Analysis Report](docs/REPORTE_ANALISIS_FALLOS_RAG.md) *(Spanish)*
- [LLM Tools Evaluation](docs/EVALUACION_HERRAMIENTAS_LLM.md) *(Spanish)*
