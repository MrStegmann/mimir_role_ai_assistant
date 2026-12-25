# Phase 1 Data Model: Preparación del Corpus, Catálogos CSV, Búsqueda Híbrida y Separación MongoDB por Dominio

**Feature**: `001-corpus-rag-qdrant` | **Date**: 2026-12-25

## 1. Entities & Schemas — RAG / Qdrant (`.md`, `.txt`)

### 1.1 `TipoContenido` (Enum / Literal)

Valores permitidos para `tipo` (FR-006):
`regla`, `hechizo`, `clase`, `profesion`, `equipo`, `heroica`, `rasgo`, `habilidad`.

### 1.2 `CategoriaDominio` (Vocabulario Controlado — 22 categorías)

Asignadas de forma determinista por `DOC_CATEGORIA_MAP` (43 entradas), con respaldo `"general"`:
`combate`, `magia_arcana`, `luz_sagrada`, `naturaleza`, `sombras`, `nigromancia`, `elune`, `chi`, `elemental`, `razas_linajes`, `atributos_talentos`, `habilidades`, `rasgos`, `profesiones`, `equipo`, `progresion`, `estados_heridas`, `mascotas_invocaciones`, `aptitudes_heroicas`, `reglas_sistema`, `general` (y categorías adicionales vigentes en `VALID_CATEGORIAS` de `metadata.py`).

### 1.3 `ChunkPayload` (Pydantic v2, `extra="forbid"`)

| Field | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `doc_id` | `str` | Required, `^[a-z0-9_]+$` | Identificador normalizado del archivo origen sin extensión. |
| `tipo` | `TipoContenido` | Required, enum de 8 valores | Clasificación estructural de la unidad lógica. |
| `categoria` | `CategoriaDominio` | Required, fallback `"general"` | Dominio temático controlado. |
| `nivel_rango` | `str` | Required, non-empty, fallback `"general"` | Nivel, rango o categoría de poder. |
| `fuente` | `str` | Required, non-empty | `"{filename} :: {section_or_row}"`. |
| `version` | `str` | Default `"v1.0"` | Versión documental del manual. |
| `status` | `Literal["oficial", "borrador", "deprecado"]` | Default `"oficial"` | Estado editorial del documento. |

### 1.4 `ChunkUnit`

| Field | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `chunk_id` | `str` | UUIDv5 de `"{doc_id}:{chunk_index}"` | ID determinista del punto en Qdrant. |
| `chunk_index` | `int` | `>= 0` | Posición secuencial dentro del documento. |
| `text` | `str` | Non-empty UTF-8 | Texto con encabezado semántico idempotente `[Fuente: ... \| Tipo: ... \| Categoría: ... \| Nivel/Rango: ...]`. |
| `payload` | `ChunkPayload` | Validated | Metadatos almacenados en Qdrant junto con `text`. |

### 1.5 Qdrant Collection Schema (`dmai_manual`)

- **Conexión**: `QDRANT_URI` (+ `QDRANT_API` opcional), `check_compatibility=False`.
- **Contenido**: únicamente fragmentos de archivos `.md` y `.txt` (los `.csv` se purgan/excluyen).
- **Vectores nombrados**: `"dense"` (`size=1024`, `Distance.COSINE`), `"sparse"` (`Modifier.NONE`).
- **Índices `KEYWORD`**: `doc_id`, `tipo`, `categoria`.

---

## 2. Separación Estructural de MongoDB por Dominio (`dmai-db`)

El cluster MongoDB (`MONGO_URI`) se divide en **dos bases de datos lógicas independientes** sin colecciones compartidas ni migración desde la DB heredada.

| Base de Datos | Variable `.env` | Servicio Propietario | Estado | Colecciones Permitidas |
| :--- | :--- | :--- | :--- | :--- |
| `dmai_agent` | `MONGODB_AGENT_DB` | `api-agent` (incluye Backoffice y RAG) | Activa (inicialización limpia) | `documents`, `csv_catalog_metadata`, `spells`, `rasgos`, `<doc_id>` CSV dinámicos (prefijo `csv_` ante colisión), `characters`, `character_sessions`, `campaigns`, `saved_notes`, `session_summaries`, `users`, `sessions`, `messages`, `admin_sessions`, `admin_chat_sessions`, `interaction_telemetry` |
| `dmai_discord` | `MONGODB_DISCORD_DB` | `discord-bot` | Activa (inicialización limpia) | `discord_bot_config`, `discord_threads`, `discord_session_history` |
| `dmai_characters` / `dmai-characters` | *(ninguna — deprecada)* | *(ninguno)* | Fuera de alcance / Intacta / Sin migración | No se lee, escribe, migra ni elimina |

---

## 3. Entities — Dominio del Agente (`dmai_agent`)

### 3.1 `DocumentRecord` (colección `documents`)

- **Índice**: `uq_doc_id` (`(doc_id, ASC)`, unique).
- **Campos**: `doc_id`, `filename`, `file_type` (`"md" | "txt" | "csv"`), `status` (`"indexed" | "error"`), `chunk_count`, `updated_at` (UTC), `error_message` (`str | None`).
- **Transiciones**:
  - `Absent` -> `indexed` (reindex exitoso) / `error` (fallo)
  - `indexed | error` -> `indexed` (reindex exitoso; borra puntos previos en Qdrant antes de upsert)
  - `indexed | error` -> `Absent` (`delete_document`)

### 3.2 `CsvCatalogStore` (`csv_catalog_metadata`, `spells`, `rasgos`, `<doc_id>`)

- **Origen**: Archivos `.csv` (UTF-8-SIG) en `docs/manual/`, aplicando `_manifest.csv_meta.yaml` y deduplicación `DUPLICATE_SPELL_DOC_IDS`.
- **Protección de nombres reservados**: si `doc_id` colisiona con `character_sessions`, `characters`, `documents`, `users`, `admin_sessions`, `admin_chat_sessions` o `csv_catalog_metadata`, se antepone el prefijo `csv_`.
- **Aislamiento**: 0 puntos CSV en Qdrant.

### 3.3 Otras Colecciones Existentes en `dmai_agent`

`characters`, `character_sessions`, `campaigns`, `saved_notes`, `session_summaries`, `sessions`, `messages`, `users`, `admin_sessions`, `admin_chat_sessions`, `interaction_telemetry`. *(Ninguna colección `discord_*` debe existir en `dmai_agent`.)*

---

## 4. Entities — Dominio de Discord (`dmai_discord`)

Todas las colecciones de `dmai_discord` son únicas (no dinámicas por servidor) y garantizan aislamiento estricto por servidor (`guild_id`) y contexto (`scope`).

### 4.1 `BotConfigRecord` (colección `discord_bot_config`)

| Field | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `guild_id` | `int` | Required, `> 0` | ID del servidor de Discord. |
| `channel_id` | `int \| None` | Optional, `> 0` | Canal autorizado en el servidor (`/set-channel`). |
| `role_id` | `int \| None` | Optional, `> 0` | Rol autorizado en el servidor (`/set-rol`). |
| `updated_at` | `datetime` | UTC | Última actualización. |
| `updated_by_user_id` | `int \| None` | Optional, `> 0` | Administrador que realizó el cambio. |

- **Índices**: `uq_guild_id` (`(guild_id, ASC)`, unique).

### 4.2 `ThreadSessionRecord` (colección `discord_threads`)

| Field | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `thread_id` | `int` | Required, `> 0` | ID único del hilo privado. |
| `owner_user_id` | `int` | Required, `> 0` | ID del propietario del hilo. |
| `guild_id` | `int` | Required, `> 0` | ID del servidor de Discord (discriminador obligatorio). |
| `channel_id` | `int` | Required, `> 0` | ID del canal especializado padre. |
| `session_key` | `str` | `discord:thread:<thread_id>` | Clave aislada de sesión. |
| `thread_purpose` | `Literal["assistant", "character", "campaign", "notes"]` | Default `"assistant"` | Propósito del hilo. |
| `linked_entity_id` | `str \| None` | Optional | ID opcional vinculado en `dmai_agent`. |
| `created_at` | `datetime` | UTC | Creación del hilo. |
| `last_activity_at` | `datetime` | UTC | Última actividad registrada. |

- **Índices**:
  - `uq_thread_id` (`(thread_id, ASC)`, unique).
  - `idx_guild_owner_threads` (`(guild_id, ASC), (owner_user_id, ASC)`). *(Reemplaza/complementa el índice simple por `owner_user_id` para consultas aisladas por servidor.)*

### 4.3 `SessionMessageRecord` (colección `discord_session_history`)

| Field | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `scope` | `Literal["guild", "dm"]` | Required | Discriminador explícito entre conversación de servidor y mensaje directo (DM). |
| `guild_id` | `int \| None` | `> 0` si `scope == "guild"`; `None` si `scope == "dm"` | Identificador de servidor; nunca se mezcla un DM con un servidor. |
| `session_key` | `str` | `discord:thread:<id>` (`scope="guild"`) o `discord:dm:<id>` (`scope="dm"`) | Clave de sesión aislada. |
| `role` | `Literal["user", "assistant"]` | Required | Emisor del turno. |
| `content` | `str` | Required, non-empty | Contenido del mensaje. |
| `created_at` | `datetime` | UTC | Marca temporal del turno. |

- **Validation Rules**:
  - Si `scope == "guild"`: `guild_id` DEBE ser un entero positivo (`> 0`) y `session_key` debe coincidir con `discord:thread:<id>`.
  - Si `scope == "dm"`: `guild_id` DEBE ser `None` (`null` en MongoDB) y `session_key` debe coincidir con `discord:dm:<id>`.
- **Índices**:
  - `idx_discord_history_scope_guild_session_created` (`(scope, ASC), (guild_id, ASC), (session_key, ASC), (created_at, ASC)`).
