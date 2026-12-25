# Implementation Plan: Preparación del Corpus, Catálogos CSV, Infraestructura de Búsqueda Híbrida y Separación MongoDB por Dominio

**Branch**: `001-corpus-rag-qdrant` | **Date**: 2026-12-25 | **Spec**: [spec.md](file:///d:/Github/DMAI/specs/001-corpus-rag-qdrant/spec.md)
**Input**: Feature specification from `/specs/001-corpus-rag-qdrant/spec.md`

## Summary

Consolidar el pipeline de preparación estructural del corpus (`docs/manual/*.md`, `*.txt` y `*.csv`), validación previa (`scripts/validate_manuals.py`), contrato estricto de metadatos (`ChunkPayload` con `version` y `status`), búsqueda híbrida en **Qdrant por URI** (`BAAI/bge-m3` denso + disperso + fusión RRF) y almacenamiento de catálogos `.csv` en MongoDB vía `CsvCatalogStore` (fuera de Qdrant).

Además, implementar la **separación estructural de MongoDB por dominio** dentro del cluster `dmai-db`:
- **Base de datos del Agente (`dmai_agent`, env `MONGODB_AGENT_DB`)**: exclusiva para `api-agent` (`documents`, `csv_catalog_metadata`, `spells`, `rasgos`, colecciones dinámicas CSV, `characters`, `character_sessions`, `campaigns`, `saved_notes`, `session_summaries`, `users`, `sessions`, `messages`, `interaction_telemetry`).
- **Base de datos de Discord (`dmai_discord`, env `MONGODB_DISCORD_DB`)**: exclusiva para `discord-bot` (`discord_bot_config`, `discord_threads`, `discord_session_history` con discriminador `scope: "guild" | "dm"` y `guild_id`).
- **Sin migración**: la base de datos heredada (`dmai_characters` / `dmai-characters`) permanece intacta y fuera de alcance; las nuevas bases se inicializan limpias e idempotentes.

## Technical Context

**Language/Version**: Python 3.11+ (gestión de entorno y paquetes con `uv`)
**Primary Dependencies**: `markdown-it-py`, `pydantic` (v2), `pydantic-settings`, `qdrant-client`, `motor`, `pymongo`, `torch`, `transformers`, `loguru`
**Storage**:
- **Qdrant** por URI (`QDRANT_URI` + `QDRANT_API` opcional): solo chunks de `.md` y `.txt` (vectores `"dense"` 1024-d y `"sparse"` léxicos).
- **MongoDB** por URI (`MONGO_URI`), separado en dos bases de datos lógicas:
  - `MONGODB_AGENT_DB` (default `dmai_agent`) para el dominio de `api-agent`.
  - `MONGODB_DISCORD_DB` (default `dmai_discord`) para el dominio de `discord-bot`.
  - Base heredada (`dmai_characters` / `dmai-characters`): fuera de alcance, sin lectura, escritura ni migración.
**Testing**: `pytest` + `pytest-asyncio` (en `agent/` y `discord/`)
**Target Platform**: Contenedores Linux (Docker Compose: `api-agent`, `discord-bot`, `backoffice-web`) / Windows desarrollo local
**Project Type**: Multi-service backend (`agent/` y `discord/`) + script de validación (`scripts/`)
**Performance Goals**: Ingesta completa de `docs/manual/` sin desbordamiento de memoria; consultas híbridas sub-segundo tras carga de `BAAI/bge-m3`; lookups O(1)/indexados por `guild_id` y `(scope, guild_id, session_key)` en `dmai_discord`
**Constraints**:
- Embeddings 100% locales (`BAAI/bge-m3`) sin APIs externas.
- Aislamiento estricto: `0` colecciones de Discord en `dmai_agent` y `0` colecciones del Agente en `dmai_discord`.
- Validación explícita de configuración que impida que ambos servicios apunten a la misma base de datos lógica.
- Cero migración automática o manual desde `dmai_characters` / `dmai-characters`.
- Cero exposición de credenciales, tokens o URIs privadas en código o documentación.
**Scale/Scope**: Corpus `docs/manual/` (`.md`, `.txt`, `.csv`), extensible vía reindexación/borrado por `doc_id`; soporte multi-servidor Discord con aislamiento por `guild_id` y `scope` (`"guild"` / `"dm"`).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Flujo Unificado en `api-agent`, RAG Obligatorio y Fidelidad sin Invención**: PASS — El corpus `.md`/`.txt` se segmenta estructuralmente con `markdown-it-py` (preservando bloques cercados y dividiendo tablas GFM sobredimensionadas por filas), los catálogos `.csv` se sirven desde MongoDB (`CsvCatalogStore` en `dmai_agent`) y Qdrant aplica `RAG_SCORE_THRESHOLD` estricto.
- **II. Rol Único de Jugador y Aislamiento de Accesos**: PASS — El corpus se indexa de forma uniforme para el rol de jugador (FR-005). En `dmai_discord`, las configuraciones (`discord_bot_config`), hilos privados (`discord_threads`) y mensajes (`discord_session_history`) quedan estrictamente discriminados por `guild_id` (y `scope: "dm"` con `guild_id: null` para DMs), evitando fugas entre servidores.
- **III. Backoffice Ligero y Autenticación Persistida en MongoDB**: PASS — Las colecciones `users`, `documents` y telemetría de Backoffice residen exclusivamente en `dmai_agent` (`MONGODB_AGENT_DB`), consumidas vía `api-agent`.
- **IV. Inferencia Local con Ollama, Gestión de Contexto (~8k) y Persistencia Unificada por URI**: PASS (con nota de alineación) — MongoDB y Qdrant se conectan exclusivamente por URI (`MONGO_URI`, `QDRANT_URI`), sin TinyDB. La Constitución v4.0.0 nombra `MONGODB_DB` de forma singular; esta feature introduce `MONGODB_AGENT_DB` (`dmai_agent`) y `MONGODB_DISCORD_DB` (`dmai_discord`) manteniendo compatibilidad por alias donde corresponda o validación estricta anti-colisión. *Seguimiento sugerido*: actualizar `.specify/memory/constitution.md` a v4.1.0 para reflejar `MONGODB_AGENT_DB` y `MONGODB_DISCORD_DB` tras la implementación.
- **V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable**: PASS — Esquemas Pydantic v2 (`ChunkPayload`, `DocumentRecord`, `BotConfigRecord`, `ThreadSessionRecord`, `SessionMessageRecord`), `pydantic-settings` desde `.env`, trazabilidad con `loguru` y pruebas con `pytest` + `pytest-asyncio` en `agent/` y `discord/`.
- **Post-Design Re-check**: PASS — Los artefactos `research.md`, `data-model.md`, `contracts/rag-corpus-contracts.md` y `quickstart.md` cumplen los principios v4.0.0 y los requisitos FR-001..FR-016 / SC-001..SC-008.

## Project Structure

### Documentation (this feature)

```text
specs/001-corpus-rag-qdrant/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/
│   └── rag-corpus-contracts.md
└── tasks.md             # Phase 2 output (/speckit-tasks command)
```

### Source Code (repository root)

```text
.env.example                           # Define MONGODB_AGENT_DB=dmai_agent y MONGODB_DISCORD_DB=dmai_discord
docker-compose.yml                     # Inyecta MONGODB_AGENT_DB a api-agent y MONGODB_DISCORD_DB a discord-bot
scripts/
└── validate_manuals.py                # Validador determinista pre-ingesta para docs/manual/*.md

agent/
├── src/dmai_agent/
│   ├── config.py                      # Reemplaza/alias mongodb_db -> mongodb_agent_db (+ validación anti-colisión)
│   ├── api/
│   │   └── app.py                     # Usa settings.mongodb_agent_db en todos los stores del agente
│   ├── persistence/
│   │   ├── mongo_store.py             # characters, character_sessions, campaigns, saved_notes, session_summaries, sessions, messages
│   │   ├── admin_store.py             # users, admin_sessions, admin_chat_sessions
│   │   ├── csv_catalog_store.py       # csv_catalog_metadata, spells, rasgos, <doc_id> (prefijo csv_)
│   │   └── telemetry_store.py         # interaction_telemetry
│   └── rag/
│       ├── schemas.py                 # ChunkPayload (incluye version, status), ChunkUnit, DocumentRecord
│       ├── metadata.py                # VALID_CATEGORIAS (22), DOC_CATEGORIA_MAP, enrich_chunk_text
│       ├── chunkers.py                # markdown-it-py, _coalesce_h2_subsections, _split_markdown_table, bloques cercados atómicos
│       ├── embeddings.py              # BgeM3EmbeddingProvider (denso 1024-d + disperso)
│       ├── qdrant_store.py            # QdrantCorpusStore (URI + índices KEYWORD)
│       ├── retriever.py               # HybridRetriever (Prefetch + RRF + score_threshold)
│       ├── document_registry.py       # Colección documents en dmai_agent
│       ├── sync_service.py            # CorpusSyncService (reindex_document / delete_document)
│       └── ingest.py                  # Ingesta .md/.txt -> Qdrant y .csv -> MongoDB CsvCatalogStore (purga CSV de Qdrant)
└── tests/
    ├── unit/
    │   └── test_mongodb_domain_config.py   # Nuevo: validación MONGODB_AGENT_DB y anti-colisión con MONGODB_DISCORD_DB
    └── integration/
        └── ...

discord/
├── src/dmai_discord/
│   ├── config.py                      # Reemplaza/alias MONGODB_DB -> MONGODB_DISCORD_DB (+ validación anti-colisión)
│   ├── main.py                        # Pasa cfg.mongodb_discord_db a stores de Discord
│   ├── bot.py                         # Propaga guild_id y scope ("guild" | "dm") a history_store
│   ├── config_store.py                # discord_bot_config (guild_id obligatorio + índice uq_guild_id)
│   ├── thread_store.py                # discord_threads (guild_id obligatorio + índice compuesto)
│   └── history_store.py               # discord_session_history (scope, guild_id + índice (scope, guild_id, session_key))
└── tests/
    └── unit/
        ├── test_discord_domain_config.py   # Nuevo: validación MONGODB_DISCORD_DB y anti-colisión
        └── test_history_store.py           # Actualizar: scope ("guild"/"dm"), guild_id e índice compuesto
```

**Structure Decision**: Se mantiene la arquitectura multi-servicio existente (`agent/` + `discord/` + `scripts/`). Los cambios pendientes de esta actualización se concentran en: (1) variables de entorno y validación de configuración por dominio (`MONGODB_AGENT_DB` / `MONGODB_DISCORD_DB`), (2) actualización de `docker-compose.yml` y `.env.example`, (3) cableado de `mongodb_agent_db` en `api-agent` y `mongodb_discord_db` en `discord-bot`, y (4) adición de `scope` + `guild_id` e índices compuestos en `discord_session_history` y `discord_threads`.

## Complexity Tracking

No hay violaciones bloqueantes a la Constitución. La única nota de alineación (sustituir el nombre único `MONGODB_DB` de la Constitución v4.0.0 por `MONGODB_AGENT_DB` y `MONGODB_DISCORD_DB` para aislar dominios) se justifica directamente por FR-011..FR-016 de la especificación y conserva intacta la regla de persistencia unificada por URI sin TinyDB.
