# Internal Service Contracts: `001-corpus-rag-qdrant`

**Feature**: `001-corpus-rag-qdrant` | **Date**: 2026-12-25

## 1. Environment & Settings Contracts (`pydantic-settings`)

### 1.1 Agent Settings (`agent/src/dmai_agent/config.py`)

```python
class Settings(BaseSettings):
    qdrant_uri: str                      # QDRANT_URI (alias QDRANT_URL)
    qdrant_api: str | None = None        # QDRANT_API opcional
    qdrant_collection: str = "dmai_manual"
    mongo_uri: str                       # MONGO_URI (alias MONGODB_URI)
    mongodb_agent_db: str = "dmai_agent" # MONGODB_AGENT_DB (obligatorio no vacío)
    mongodb_discord_db: str | None = None  # Opcional, leído solo para validar anti-colisión
    # ... resto de campos RAG / Ollama / auth / telemetría
```

**Validation Rules**:
- `mongodb_agent_db` se normaliza (`.strip()`) y no puede estar vacío.
- Si `mongodb_discord_db` está definido en el entorno y `mongodb_agent_db.lower() == mongodb_discord_db.strip().lower()`, lanzar `ValueError` ("MONGODB_AGENT_DB y MONGODB_DISCORD_DB deben apuntar a bases de datos distintas.").
- Todos los stores de `api-agent` (`MongoPersistenceService`, `AdminStore`, `DocumentRegistry`, `CsvCatalogStore`, `TelemetryStore`) reciben `db_name=settings.mongodb_agent_db`.

### 1.2 Discord Bot Settings (`discord/src/dmai_discord/config.py`)

```python
class DiscordBotSettings(BaseSettings):
    MONGO_URI: str                         # MONGO_URI (alias MONGODB_URI)
    MONGODB_DISCORD_DB: str = "dmai_discord"  # MONGODB_DISCORD_DB (obligatorio no vacío)
    MONGODB_AGENT_DB: str | None = None    # Opcional, leído solo para validar anti-colisión
    # ... resto de campos Discord / Agent API
```

**Validation Rules**:
- `MONGODB_DISCORD_DB` se normaliza (`.strip()`) y no puede estar vacío.
- Si `MONGODB_AGENT_DB` está definido en el entorno y `MONGODB_DISCORD_DB.lower() == MONGODB_AGENT_DB.strip().lower()`, lanzar `ValueError` ("MONGODB_DISCORD_DB y MONGODB_AGENT_DB deben apuntar a bases de datos distintas.").
- Todos los stores de `discord-bot` (`BotConfigStore`, `ThreadSessionStore`, `SessionHistoryStore`) reciben `db_name=cfg.mongodb_discord_db`.

## 2. Structural Chunking & Pre-Ingestion Validation

Ubicación: `agent/src/dmai_agent/rag/chunkers.py` y `scripts/validate_manuals.py`

- `chunk_markdown_file(file_path, max_chars=1800) -> list[ChunkUnit]`:
  - Elimina frontmatter YAML, parsea con `markdown-it-py` (`commonmark` + `table`), aplica `_coalesce_h2_subsections`, preserva bloques `fence`/`code_block` atómicos y divide tablas GFM sobredimensionadas con `_split_markdown_table` repitiendo cabecera y separador.
- `chunk_text_file(file_path, max_chars=1800) -> list[ChunkUnit]`:
  - Detecta CSV crudo (`_looks_like_csv_content`), Markdown (`#`) o texto por párrafos.
- `scripts/validate_manuals.py`:
  - Valida UTF-8 LF sin BOM, frontmatter YAML obligatorio, SHA-256 `content_hash`, 1 H1, jerarquía de encabezados, sin HTML residual, secciones ≤ 800 tokens y unicidad de `doc_id` activo y `content_hash`. Exit code `0` si todo es válido.

## 3. Qdrant & Hybrid Retrieval Contract

Ubicación: `agent/src/dmai_agent/rag/qdrant_store.py` y `agent/src/dmai_agent/rag/retriever.py`

- `QdrantCorpusStore`:
  - `ensure_collection()`: idempotente (`"dense"` 1024-d `COSINE`, `"sparse"` `Modifier.NONE`, índices `KEYWORD`: `doc_id`, `tipo`, `categoria`).
  - `delete_by_doc_id(doc_id)`: elimina puntos de `doc_id` (también usado para purgar CSV heredados).
  - `upsert_chunks(chunks, embeddings, batch_size=64)`: solo `.md` y `.txt`.
- `HybridRetriever.search(query, filters=None, limit=None, score_threshold=None) -> list[SearchResult]`:
  - Dos `Prefetch` (`dense` y `sparse`, `prefetch_limit = max(top_k * 3, 15)`), `Fusion.RRF` y filtro post-fusión `score >= score_threshold`.

## 4. Agent Persistence Contracts (`dmai_agent`)

- `DocumentRegistry` (colección `documents`): CRUD por `doc_id` con índice único `uq_doc_id`, serializado vía `WriteSerializer`.
- `CorpusSyncService`:
  - `reindex_document(...)`: valida chunks, genera embeddings, `delete_by_doc_id`, `upsert_chunks`, actualiza `documents` (`indexed` / `error`).
  - `delete_document(doc_id)`: elimina puntos en Qdrant y registro en `documents`.
- `CsvCatalogStore` (`csv_catalog_metadata`, `spells`, `rasgos`, `<doc_id>`):
  - Importa `.csv` UTF-8-SIG en `dmai_agent`, aplica prefijo `csv_` ante colisión con colecciones reservadas.

## 5. Discord Multi-Guild Persistence Contracts (`dmai_discord`)

Ubicación: `discord/src/dmai_discord/{config_store,thread_store,history_store}.py`

### 5.1 `BotConfigStore` (`discord_bot_config`)
- `ensure_indexes()` -> índice único `uq_guild_id` sobre `(guild_id, ASC)`.
- Todas las lecturas/escrituras requieren `guild_id > 0`.

### 5.2 `ThreadSessionStore` (`discord_threads`)
- `ensure_indexes()` -> índice único `uq_thread_id` sobre `(thread_id, ASC)` e índice compuesto `idx_guild_owner_threads` sobre `(guild_id, ASC), (owner_user_id, ASC)`.
- `register_thread(...)` exige `guild_id > 0`.

### 5.3 `SessionHistoryStore` (`discord_session_history`)
- `ensure_indexes()` -> índice compuesto `idx_discord_history_scope_guild_session_created` sobre `(scope, ASC), (guild_id, ASC), (session_key, ASC), (created_at, ASC)`.
- `get_recent_messages(session_key, scope, guild_id=None, limit=None) -> list[OllamaChatMessage]`:
  - Filtra estrictamente por `{"scope": scope, "guild_id": guild_id, "session_key": session_key}`.
  - Valida coherencia `scope`/`guild_id`: `"guild"` requiere `guild_id > 0`; `"dm"` requiere `guild_id is None`.
- `append_exchange(session_key, user_content, assistant_content, scope, guild_id=None)`:
  - Persiste ambos turnos (`user` y `assistant`) con `scope` y `guild_id` explícitos y validados por `SessionMessageRecord`.
