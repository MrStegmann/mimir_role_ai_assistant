# Phase 0 Research: Preparación del Corpus, Catálogos CSV, Búsqueda Híbrida y Separación MongoDB por Dominio

**Feature**: `001-corpus-rag-qdrant` | **Date**: 2026-12-25

## 1. Segmentación Estructural de Markdown y Texto (`markdown-it-py`)

- **Decision**: Usar `markdown-it-py` (`MarkdownIt("commonmark").enable("table")`) para parsear el AST de cada `.md`, eliminar frontmatter YAML, agrupar por jerarquía de encabezados (`#`, `##`, `###`, ...), coalescer subsecciones consecutivas `###`/`####` bajo `##` (`_coalesce_h2_subsections`) cuando quepan en `CHUNK_MAX_CHARS` (`1800`), y aplicar respaldo por párrafos para `.txt` sin encabezados.
- **Oversized Tables & Fenced Blocks (Audit 2026-12-24)**:
  - Bloques `fence` / `code_block` se mantienen **atómicos** (nunca se parten entre chunks).
  - Cuando una tabla GFM supera `CHUNK_MAX_CHARS`, `_split_markdown_table` la divide por grupos de filas repitiendo cabecera y separador para conservar legibilidad tabular.
  - Secciones extensas de prosa/listas se dividen en límites de línea conservando subviñetas indentadas y repitiendo el encabezado padre.
- **Rationale**: Evita fragmentar mecánicas completas bajo un mismo `##` sin exceder el presupuesto de tokens/caracteres del retriever y del LLM.
- **Alternatives considered**:
  - *Expresiones regulares puras*: Frágiles ante tablas y bloques anidados.
  - *Splitters por caracteres ciegos*: Rompen filas de tablas o separan código/estadísticas.

## 2. Catálogos CSV en MongoDB (Fuera de Qdrant)

- **Decision**: Los archivos `.csv` en `docs/manual/` (UTF-8-SIG) **no** se indexan en Qdrant. Durante `ingest.py` y cargas administrativas (`admin_documents.py`), cualquier `doc_id` correspondiente a un `.csv` se purga de Qdrant (`delete_by_doc_id`) y se carga estructurado en la base de datos del Agente en MongoDB mediante `CsvCatalogStore` (`csv_catalog_metadata`, colecciones unificadas `spells` y `rasgos`, y colecciones dinámicas `<doc_id>` con prefijo `csv_` ante colisión con nombres reservados).
- **Rationale**: Los catálogos tabulares (hechizos, rasgos, runas) requieren consultas deterministas exactas, filtros estructurados y formato oficial sin ruido semántico ni riesgo de vectores huérfanos en Qdrant.
- **Alternatives considered**:
  - *Indexar filas CSV como chunks en Qdrant*: Superado tras la auditoría 2026-12-24; duplicaba fuentes de verdad y degradaba precisión exacta en hechizos/rasgos.

## 3. Validador Pre-Ingesta (`scripts/validate_manuals.py`)

- **Decision**: Incorporar un script determinista `scripts/validate_manuals.py` que valide `docs/manual/*.md` antes de la ingesta: codificación UTF-8 sin BOM, finales de línea LF, ausencia de caracteres de control, frontmatter YAML obligatorio (`doc_id`, `version`, `status`, `effective_from`, `lang`, `domain`, `source_type`, `content_hash`), integridad SHA-256, exactamente 1 H1, sin saltos de nivel ni HTML residual, secciones ≤ `800` tokens estimados y unicidad de `doc_id` activo y `content_hash`.
- **Rationale**: Detectar errores estructurales antes de vectorizar con `BAAI/bge-m3` ahorra tiempo de cómputo y previene chunks malformados en Qdrant.

## 4. Contrato de Metadatos y Encabezado Semántico

- **Decision**: `ChunkPayload` (`extra="forbid"`) en Pydantic v2 con campos obligatorios `doc_id` (`^[a-z0-9_]+$`), `tipo` (8 valores), `categoria` (22 valores controlados, fallback `"general"`), `nivel_rango` (fallback `"general"`), `fuente` (`"{filename} :: {section_or_row}"`), más campos opcionales `version` (default `"v1.0"`) y `status` (`"oficial" | "borrador" | "deprecado"`, default `"oficial"`). `enrich_chunk_text` antepone de forma idempotente `[Fuente: {fuente} | Tipo: {tipo} | Categoría: {categoria} | Nivel/Rango: {nivel_rango}]`.

## 5. Embeddings Locales (`BAAI/bge-m3`) y Qdrant Híbrido (RRF)

- **Decision**: `BgeM3EmbeddingProvider` local sobre PyTorch + `transformers` (`max_length=1024`, `batch_size=16`) generando vectores `"dense"` (1024-d, CLS pooling normalizado L2, `Distance.COSINE`) y `"sparse"` (pesos léxicos con `Modifier.NONE`). `QdrantCorpusStore` conectado siempre por URI (`QDRANT_URI`, `QDRANT_API` opcional, `check_compatibility=False`) con índices `KEYWORD` en `doc_id`, `tipo` y `categoria`. `HybridRetriever` usa dos `Prefetch` (`prefetch_limit = max(top_k * 3, 15)`), `Fusion.RRF` y filtrado post-fusión por `score_threshold`.

## 6. Separación Estructural de MongoDB por Dominio (`dmai_agent` vs. `dmai_discord`)

- **Decision**: Dividir la persistencia de MongoDB dentro del mismo cluster `dmai-db` (`MONGO_URI`) en **dos bases de datos lógicas independientes**:
  - `dmai_agent` (variable `MONGODB_AGENT_DB`, default `"dmai_agent"`): exclusiva para `api-agent` y Backoffice.
  - `dmai_discord` (variable `MONGODB_DISCORD_DB`, default `"dmai_discord"`): exclusiva para `discord-bot`.
- **Anti-Colisión de Configuración**:
  - `AgentSettings` (`agent/src/dmai_agent/config.py`) lee `MONGODB_AGENT_DB` (default `"dmai_agent"`). Si también está presente `MONGODB_DISCORD_DB` en el entorno y ambos valores coinciden (case-insensitive tras `.strip()`), falla en validación al arrancar (`ValueError`).
  - `DiscordBotSettings` (`discord/src/dmai_discord/config.py`) lee `MONGODB_DISCORD_DB` (default `"dmai_discord"`). Si también está presente `MONGODB_AGENT_DB` en el entorno y ambos valores coinciden, falla en validación al arrancar (`ValueError`).
  - Se rechaza el uso de nombres vacíos o la coincidencia accidental con el mismo nombre de DB entre ambos dominios.
- **Estrategia de Transición (Sin Migración)**:
  - No se ejecuta ningún script de migración ni copia desde la base de datos heredada (`dmai_characters` / `dmai-characters`).
  - `dmai_agent` y `dmai_discord` se inicializan limpias e idempotentes mediante `ensure_indexes()` al arrancar cada servicio y mediante `ingest.py` para el corpus CSV/documentos.
  - La base de datos heredada permanece intacta y fuera del alcance de los servicios activos.
- **Aislamiento Multi-Servidor y DM en `dmai_discord`**:
  - `discord_bot_config`: colección única con `guild_id` obligatorio (`> 0`) e índice único `uq_guild_id` (`(guild_id, ASC)`).
  - `discord_threads`: colección única con `guild_id` obligatorio (`> 0`), índice único `uq_thread_id` e índice compuesto `idx_guild_owner_threads` (`(guild_id, owner_user_id)`).
  - `discord_session_history`: colección única con campo discriminador `scope: Literal["guild", "dm"]`, campo `guild_id: int | None` (obligatorio `> 0` cuando `scope == "guild"`, estrictamente `None` cuando `scope == "dm"`), e índice compuesto `idx_discord_history_scope_guild_session_created` (`(scope, guild_id, session_key, created_at)`).
- **Rationale**:
  - Reutilizar el mismo cluster `dmai-db` con dos bases de datos lógicas evita sobrecoste de infraestructura mientras garantiza aislamiento completo de colecciones, índices, permisos futuros y ciclo de vida.
  - Usar colecciones únicas con `guild_id` y `scope` (en lugar de colecciones dinámicas por servidor `guild_<id>`) evita el crecimiento no acotado de namespaces/índices en MongoDB y simplifica el mantenimiento y las consultas indexadas.
- **Alternatives considered**:
  - *Una colección/DB por cada servidor de Discord*: Descartado por límite práctico de colecciones/índices y complejidad operativa en clusters MongoDB.
  - *Migración automática desde `dmai_characters`*: Descartado explícitamente por decisión de proyecto (datos antiguos mezclados con nuevos; se inicia limpio en `dmai_agent` y `dmai_discord`).
  - *Mantener una sola DB compartida con prefijos de colección*: Descartado porque no resuelve el aislamiento estructural ni previene cruces accidentales entre servicios.
