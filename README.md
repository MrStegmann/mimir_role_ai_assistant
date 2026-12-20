# Mimir - Roleplay AI Assistant

[English](README.md) | [Español](README.es.md)

Conversational roleplay AI assistant for Discord players featuring mandatory hybrid retrieval on **Qdrant** (`BAAI/bge-m3`), local generation via **Ollama** (`OLLAMA_BASE_URL` / `OLLAMA_MODEL`), unified persistence in **MongoDB**, an administrative **Backoffice Web**, concurrency control, rate limiting, and operational observability.

```mermaid
flowchart LR
    U[Discord Player] --> B[discord-bot<br/>discord.py]
    A[Administrator] --> W[backoffice-web<br/>React + Vite]
    B -->|AGENT_API_URL| API[api-agent<br/>FastAPI + LangGraph]
    W -->|/admin/*| API
    API --> RAG[Rules/Lore RAG Subgraph]
    API --> TOOLS[Character Sheet / CSV / History]
    RAG --> Q[(Qdrant)]
    RAG --> O[Local Ollama]
    TOOLS --> M[(MongoDB)]
    B --> M
    API --> M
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

- **`agent/` (`dmai-agent`)**: FastAPI + LangGraph service (`Validation -> Rules RAG Subgraph / Character Flow / Tools -> Output Guard -> Generation / Hard Cutoff`) featuring:
  - **Rules/Lore RAG Subgraph** (`dmai_agent.graph.rules_rag`): domain filter that delegates ambiguous or unclassified queries to the evidence gate (reducing out-of-domain false positives), autonomous query rewriting with post-rewrite validation, hybrid retrieval on Qdrant, strict evidence gate (`RULES_RAG_SCORE_THRESHOLD`, never downgraded by legacy `RAG_SCORE_THRESHOLD`), and manual faithfulness verification.
  - **Security & Guardrails (`dmai_agent.security`)**: per-request nonce-based untrusted data isolation (`prompt_isolation`) to mitigate indirect prompt injection, hybrid deterministic output verification (`output_guard`) that blocks secret/credential/system-prompt leaks and redacts incidental PII or internal source headers, service-to-service authentication (`X-Agent-Service-Token`) with owner enforcement on `/agent/*`, and fail-closed startup validation for weak or placeholder secrets.
  - **Deterministic Catalog & Session Management**: guided character sheet flow (`character_flow`) preserving pending human confirmations (such as reset cancellation), deterministic lookup and formatting of spells and CSV catalogs in MongoDB (`csv_catalog_store`, `csv_mongo_tool`, `spell_formatter`) with column allowlists and no arbitrary fallbacks, isolated session history search (`history_search_tool`), campaigns, and session notes.
  - **Concurrency & Observability**: `InferenceGate` (FIFO queue and configurable timeout), `WriteSerializer` (`asyncio.Lock`), health checks (`GET /health` and `GET /health/live`), `/agent/*` and `/admin/*` endpoints (with per-origin login rate limiting and atomic document operations), and structured JSON logging with `loguru`.
- **`discord/` (`dmai-discord`)**: `discord.py` v2.4+ bot connected to **`api-agent`** via `AGENT_API_URL` (`AgentClient` with `X-Agent-Service-Token`) and to **MongoDB**. Includes slash commands for non-invitable private threads (`/asistente`, `/ficha`, `/campana`, `/notas`), session-isolated history (`discord_session_history`), guild/role/channel guard (`GUILD_ID`, `PLAYER_ROLE_ID`, `SPECIALIZED_CHANNEL_ID`), per-session FIFO queue, `UserRateLimiter`, and smart splitting of responses over `2000` characters.
- **`backoffice/` (`backoffice-web`)**: React 18 + TypeScript + Vite + Tailwind CSS SPA with JWT authentication (`/admin/auth/*`), RAG corpus management (`docs/manual`), and a test chat with *chunk* and *score* inspection.

## Main Environment Variables (`.env`)

See [`.env.example`](.env.example) for the complete template and all fine-tuning parameters (`RULES_RAG_*`, `RAG_*`, `OLLAMA_*`).

| Variable | Service | Default | Description |
|---|---|---|---|
| `QDRANT_URI` | `api-agent` | *(required)* | URI of the Qdrant cluster or instance |
| `QDRANT_API` | `api-agent` | *(optional)* | Qdrant API Key |
| `QDRANT_COLLECTION` | `api-agent` | `dmai_manual` | Vector collection name |
| `MONGO_URI` | `api-agent`, `discord-bot` | *(required)* | MongoDB connection URI |
| `MONGODB_DB` | `api-agent`, `discord-bot` | `dmai_characters` | MongoDB database name |
| `OLLAMA_BASE_URL` | `api-agent` | *(required, no default)* | Base HTTP/HTTPS URL of the local Ollama instance |
| `OLLAMA_MODEL` | `api-agent` | *(required, no default)* | Exact model name available in Ollama (`ollama list`) |
| `OLLAMA_TIMEOUT_SECONDS` | `api-agent` | `120.0` | Maximum HTTP timeout per Ollama request (`> 0`) |
| `OLLAMA_TEMPERATURE` | `api-agent` | `0.0` | Generation temperature for RAG (`0.0` - `1.0`) |
| `OLLAMA_CONVERSATIONAL_TEMPERATURE` | `api-agent` | `0.25` | Conversational temperature in Spanish (`0.0` - `1.0`) |
| `OLLAMA_THINK` | `api-agent` | *(empty)* | *Thinking* mode in Ollama (`true` / `false`; empty uses model default) |
| `LLM_GENERATION_TIMEOUT_SECONDS` | `api-agent` | `120` | Maximum LLM generation budget in the agent (s) |
| `RULES_RAG_SCORE_THRESHOLD` | `api-agent` | `0.48` | Strict evidence threshold for the Rules/Lore RAG subgraph |
| `RULES_RAG_REWRITE_TIMEOUT_SECONDS` | `api-agent` | `20.0` | Autonomous query rewrite timeout (s) |
| `RULES_RAG_VERIFY_TIMEOUT_SECONDS` | `api-agent` | `45.0` | Manual faithfulness verification timeout (s) |
| `RULES_RAG_RETRIEVAL_TIMEOUT_SECONDS` | `api-agent` | `15.0` | Hybrid retrieval timeout on Qdrant (s) |
| `RULES_RAG_PER_QUERY_K` / `RULES_RAG_TOTAL_K` | `api-agent` | `5` / `6` | Chunks retrieved per query and total merged |
| `RULES_RAG_MAX_GENERATION_ATTEMPTS` | `api-agent` | `2` | Maximum generation retries inside the subgraph |
| `RULES_RAG_MAX_ANSWER_CHARS` | `api-agent` | `1800` | Target maximum length of the final answer |
| `INFERENCE_MAX_CONCURRENCY` | `api-agent` | `1` | Maximum concurrent inferences (>= 1) |
| `INFERENCE_QUEUE_TIMEOUT_SECONDS` | `api-agent` | `60` | Maximum queue wait before returning `system_busy` (s) |
| `HEALTH_COMPONENT_TIMEOUT_SECONDS` | `api-agent` | `2` | Per-component timeout in `GET /health` (s) |
| `LOG_LEVEL` | `api-agent` | `INFO` | Structured log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `SESSION_HISTORY_WINDOW` | `api-agent`, `discord-bot` | `10` | Maximum recent messages isolated per session (`1..100`) |
| `DISCORD_TOKEN` | `discord-bot` | *(required)* | Bot token from the Discord Developer Portal |
| `GUILD_ID` | `discord-bot` | *(required)* | Authorized Discord server (guild) ID |
| `PLAYER_ROLE_ID` | `discord-bot` | *(required)* | Authorized player role ID |
| `SPECIALIZED_CHANNEL_ID` | `discord-bot` | *(required)* | Parent channel ID for private threads |
| `AGENT_API_URL` | `discord-bot` | *(required, no default)* | Base URL of `api-agent` (e.g., `http://localhost:8000` or `http://api-agent:8000`) |
| `AGENT_API_TIMEOUT_SECONDS` | `discord-bot` | `120.0` | HTTP timeout per request to `api-agent` (s) |
| `AGENT_SERVICE_TOKEN` | `api-agent`, `discord-bot` | *(required)* | Shared service token sent in `X-Agent-Service-Token` for `/agent/*` (>= 32 chars) |
| `USER_COOLDOWN_SECONDS` | `discord-bot` | `5` | Minimum interval per Discord user in seconds (<= 0 disables) |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD_HASH` | `api-agent` | `admin` / *(bcrypt hash)* | Backoffice Web admin credentials (fail-closed validation at startup) |
| `JWT_SECRET` | `api-agent` | *(required)* | Secret used to sign Backoffice JWT tokens (>= 32 chars) |

## Main Endpoints & Observability

- **Health & Readiness**:
  - `GET /health/live`: Immediate liveness probe (`200 OK`, `{"status": "alive"}`). Used by Docker Compose so startup is not blocked while the local model warms up.
  - `GET /health`: Public readiness check run in parallel with per-component timeout (`HEALTH_COMPONENT_TIMEOUT_SECONDS`): `model` (Ollama `GET /api/tags`), `storage` (MongoDB `documents` collection), `database` (MongoDB ping and user/session collections), and `vector` (Qdrant `QDRANT_COLLECTION`). Returns `200 OK` if all 4 are healthy or `503 Service Unavailable` if any fail, without exposing URIs or credentials.
- **Agent (`/agent/*`, requires `X-Agent-Service-Token`)**:
  - `POST /agent/query` and `POST /agent/context`: Executes the RAG/character-sheet graph and prepares context with guardrails.
  - `GET /agent/sessions/{session_key}/character` and `POST /agent/sessions/{session_key}/history/search`: Queries the active character sheet and searches isolated session history.
  - `POST|GET|PATCH /agent/campaigns` and `POST|GET /agent/notes`: Manages and queries owner-scoped campaigns and session notes.
- **Backoffice (`/admin/*`)**:
  - `POST /admin/auth/login`, `POST /admin/auth/logout`, `GET /admin/auth/me`: Cookie-based JWT authentication with login rate limiting (5 failed attempts per origin within 15 minutes -> `429 Too Many Requests`).
  - `GET /admin/documents`, `POST /admin/documents/upload`, `GET|PUT|DELETE /admin/documents/{doc_id}`: Atomic manual document management, strict path validation, indexing, and permanent deletion with audit logging.
  - `GET|POST /admin/chat`, `PATCH|DELETE /admin/chat/{session_id}`, `GET /admin/chat/{session_id}/messages`, `POST /admin/chat/{session_id}/chat`: Admin test chat sessions.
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

# Run backend tests (includes offline harness security suite)
uv run pytest -q
```

### 2. Discord Bot (`discord/`)

> [!NOTE]
> The bot delegates queries to **`api-agent`** (`AGENT_API_URL`) and persists threads and history in **MongoDB**. Make sure `api-agent` is running (for example at `http://localhost:8000`) and configure the bot *intents* and permissions for the specialized channel in the Discord Developer Portal.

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
> In [`docker-compose.yml`](docker-compose.yml), the `qdrant` and `mongodb` services are commented out so the stack connects to external instances configured in `.env`. Additionally, `api-agent` is bound to `127.0.0.1:8000` only and `backoffice-web` is exposed on port `3000`.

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
