# Quickstart Validation Guide: `001-corpus-rag-qdrant`

**Feature**: Preparación del Corpus, Catálogos CSV, Búsqueda Híbrida y Separación MongoDB por Dominio

## Prerequisites

- Python 3.11+ y `uv` instalados.
- Archivo `.env` configurado (a partir de `.env.example`, sin exponer credenciales reales):
  - **Qdrant**: `QDRANT_URI`, `QDRANT_API` (opcional), `QDRANT_COLLECTION`
  - **MongoDB (cluster `dmai-db`)**:
    - `MONGO_URI`
    - `MONGODB_AGENT_DB=dmai_agent`
    - `MONGODB_DISCORD_DB=dmai_discord`
  - **Corpus y embeddings**: `MANUAL_DIR`, `EMBEDDING_MODEL_NAME`, `EMBEDDING_DEVICE`
- La base de datos heredada (`dmai_characters` / `dmai-characters`) **no** debe referenciarse en `.env` ni modificarse.

## 1. Validar Manuales Markdown Pre-Ingesta

```powershell
uv run --project agent python scripts/validate_manuals.py
```

**Resultado esperado**: código de salida `0` y `0` errores de formato, frontmatter YAML, `content_hash`, jerarquía H1 o límite de tokens.

## 2. Ejecutar Pruebas Automatizadas (Agente y Discord)

```powershell
uv run --project agent pytest -v
uv run --project discord pytest -v
```

**Validaciones clave cubiertas**:
- Segmentación estructural de `.md`/`.txt` (cohesión `##`/`###`, bloques cercados atómicos, split de tablas GFM por filas).
- Validación de `ChunkPayload` (incluyendo `version`, `status`, 22 categorías).
- Exclusión/purga de `.csv` de Qdrant y almacenamiento en `CsvCatalogStore` (`dmai_agent`).
- Búsqueda híbrida RRF y filtrado post-fusión por `score_threshold`.
- Validación de configuración anti-colisión: `MONGODB_AGENT_DB != MONGODB_DISCORD_DB`.
- Aislamiento de `discord_session_history` por `scope` (`"guild"` con `guild_id > 0`, `"dm"` con `guild_id: null`) e índices compuestos en `dmai_discord`.

## 3. Ingesta Inicial Limpia en `dmai_agent` y Qdrant

```powershell
cd agent
uv run python -m dmai_agent.rag.ingest --manual-dir ../docs/manual
```

**Verificación**:
- En **Qdrant** (`QDRANT_COLLECTION`): únicamente puntos provenientes de `.md` y `.txt`, con índices `KEYWORD` en `doc_id`, `tipo` y `categoria`, y `0` puntos de archivos `.csv`.
- En **MongoDB `dmai_agent`**:
  - `documents`: todos los documentos procesados con `status: "indexed"`.
  - `csv_catalog_metadata`, `spells`, `rasgos` y colecciones dinámicas CSV pobladas.
  - `0` colecciones `discord_*`.

## 4. Verificar Separación de Dominios y Aislamiento Multi-Servidor

1. Arrancar `api-agent` y `discord-bot` (o `docker compose up -d --build`).
2. Inspeccionar las colecciones del cluster `dmai-db`:
   - En `dmai_agent`: solo colecciones del Agente y Backoffice (`0` colecciones de Discord).
   - En `dmai_discord`: únicamente `discord_bot_config`, `discord_threads` y `discord_session_history` (`0` colecciones del Agente).
   - En `dmai_characters` / `dmai-characters`: sin cambios (sin migración, sin escrituras nuevas).
3. En `dmai_discord`, verificar índices:
   - `discord_bot_config`: `uq_guild_id`
   - `discord_threads`: `uq_thread_id`, `idx_guild_owner_threads`
   - `discord_session_history`: `idx_discord_history_scope_guild_session_created`
4. Probar una consulta de servidor y un DM:
   - Registro de servidor: `scope: "guild"`, `guild_id: <id_positivo>`, `session_key: "discord:thread:<id>"`.
   - Registro de DM: `scope: "dm"`, `guild_id: null`, `session_key: "discord:dm:<id>"`.
5. Prueba negativa de configuración: arrancar con `MONGODB_AGENT_DB` y `MONGODB_DISCORD_DB` iguales debe fallar explícitamente en el arranque con `ValueError`.

## 5. Prueba de Consulta Híbrida

```powershell
cd agent
uv run python -m dmai_agent.rag.ingest --query "iniciativa combate" --tipo regla
```

**Resultado esperado**: fragmentos relevantes con `score >= score_threshold` y metadatos completos (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`).
