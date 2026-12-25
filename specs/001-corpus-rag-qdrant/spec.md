# Feature Specification: Preparación del Corpus, Catálogos CSV e Infraestructura de Búsqueda Híbrida

**Feature Branch**: `001-corpus-rag-qdrant`

**Created**: 2026-11-26

**Updated**: 2026-12-25

**Status**: Updated (pending `/speckit-plan` & implementation for MongoDB domain separation)

**Input**: User description: "Keep the files in `docs/scrum/sprint-1/TODO` as the context to create the specify."

## Clarifications

### Session 2026-11-26

- Q: How should a document's unique identifier (`doc_id`) be derived so that initial manual ingestion and later updates reference the exact same document? → A: Normalized filename stem (NFKD sin acentos, minúsculas, caracteres no `[a-z0-9]` colapsados a `_`, p. ej. `arcane_spells` desde `arcane_spells.csv`).
- Q: How should the `categoria` metadata field be constrained and assigned across manual documents? → A: Controlled domain vocabulary (`VALID_CATEGORIAS`, 22 categorías) mapped deterministically by document or section (`DOC_CATEGORIA_MAP`, 43 entradas), with `"general"` fallback.
- Q: How should the hybrid search retriever handle minimum relevance thresholds and result limits when querying the corpus? → A: Configurable result limit (`top_k`, default `5`) and optional post-fusion relevance threshold (`score_threshold`); return an empty list and log scores when no fragments qualify.
- Q: How should the Markdown chunker handle an unusually long prose section that contains no tables or stat blocks? → A: Split oversized prose/lists at line boundaries keeping indented sub-bullets attached and repeating parent heading context.

### Session 2026-12-17 (Cohesión de Subsecciones en Markdown)

- Q: How should the Markdown chunker handle consecutive small subsections (`###`, `####`) under the same parent section (`##`) so a single game mechanic is not fragmented across tiny chunks? → A: Coalesce consecutive child subsections under their parent `##` section (`_coalesce_h2_subsections`) whenever their combined length fits within `CHUNK_MAX_CHARS` (default `1800`).

### Audit Reconciliation 2026-12-24

- **CSV fuera de Qdrant**: En la implementación actual (`rag/ingest.py`, `api/admin_documents.py`), los archivos `.csv` **no** se indexan en Qdrant; se purgan de Qdrant (`delete_by_doc_id`) y se almacenan en **MongoDB** mediante `CsvCatalogStore` (`csv_catalog_metadata`, colecciones unificadas `spells` y `rasgos`, y colecciones dinámicas `<doc_id>`). Solo los archivos `.md` y `.txt` se vectorizan en Qdrant.
- **Tablas Markdown sobredimensionadas**: Cuando una tabla GFM supera `CHUNK_MAX_CHARS`, `_split_markdown_table` la divide por grupos de filas repitiendo cabecera y separador. Los bloques de código (`fence`/`code_block`) se mantienen atómicos.
- **Validador previo de manuales**: Se incorpora el script determinista `scripts/validate_manuals.py` para auditar archivos `*.md` antes de su ingesta.
- **Encabezado semántico y metadatos opcionales**: Cada chunk recibe de forma idempotente `[Fuente: {fuente} | Tipo: {tipo} | Categoría: {categoria} | Nivel/Rango: {nivel_rango}]`. `ChunkPayload` incluye además campos opcionales `version` (default `"v1.0"`) y `status` (`"oficial" | "borrador" | "deprecado"`, default `"oficial"`).

### Session 2026-12-25 (Separación Estructural de MongoDB por Dominio)

- **Problema detectado**: En el cluster `dmai-db` todo reside mezclado dentro de una única base de datos heredada (`dmai_characters` en configuración / `dmai-characters` en el cluster), combinando datos antiguos con nuevos y mezclando colecciones del agente con colecciones de Discord.
- **Decisión de arquitectura**: Separar la persistencia en **dos bases de datos lógicamente aisladas** dentro del mismo cluster `dmai-db`:
  - **Base de datos del Agente (`dmai_agent`, configurable por entorno)**: hechizos, habilidades/rasgos, runas, metadatos de datos indexados/documentos, catálogos CSV, personajes, sesiones/campañas/notas/resúmenes y administración/telemetría propia del servicio agente.
  - **Base de datos de Discord (`dmai_discord`, configurable por entorno)**: conversaciones/historial de Discord diferenciados por servidor (`guild_id`), configuraciones diferenciadas por servidor (`guild_id`) y registro de hilos privados.
- **Aislamiento estricto**: Ninguna colección de Discord debe crearse ni consultarse en la base de datos del agente, y ninguna colección del agente debe crearse ni consultarse en la base de datos de Discord.
- **Sin migración**: No se realizará ninguna migración de datos desde la base de datos heredada (`dmai_characters` / `dmai-characters`). Las nuevas bases de datos `dmai_agent` y `dmai_discord` se inicializan limpias y listas para uso por sus respectivos servicios; la DB heredada permanece fuera de alcance y sin modificaciones.
- Q: ¿Cómo deben aislarse los datos de cada servidor dentro de la base de datos de Discord (`dmai_discord`)? → A: Colecciones únicas en `dmai_discord` (`discord_bot_config`, `discord_threads`, `discord_session_history`) con campo obligatorio `guild_id` e índices compuestos (p. ej. `(guild_id, session_key)`).
- Q: ¿Qué nombres exactos deben usarse para las dos nuevas bases de datos en el cluster `dmai-db`? → A: `dmai_agent` (agente) y `dmai_discord` (Discord), con guion bajo.
- Q: ¿Dónde deben almacenarse los mensajes directos (DM) de Discord dentro de `dmai_discord` para no mezclarlos con las conversaciones de servidor? → A: En `discord_session_history` con campo discriminador `scope` (`"guild"` o `"dm"`) y `guild_id: null` para los DM.
- Q: ¿Qué debe hacerse con la base de datos heredada (`dmai_characters` / `dmai-characters`) y los datos antiguos una vez completada la migración? → A: No realizar ninguna migración; dejar la DB heredada intacta y fuera de alcance.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Segmentación Estructural del Manual y Validación Pre-Ingesta (Priority: P1)

Como administrador del sistema, quiero que los documentos narrativos del manual (`.md`, `.txt`) se dividan estructuralmente preservando jerarquía de encabezados y cohesión de subsecciones, que los catálogos `.csv` se procesen en unidades/registros estructurados íntegros y que exista un validador previo de manuales Markdown, para garantizar fragmentos autocontenidos y trazables.

**Acceptance Scenarios**:

1. **Given** un archivo Markdown (`.md`) con encabezados jerárquicos (`#`, `##`, `###`), **When** `chunk_markdown_file` procesa el documento, **Then** elimina frontmatter YAML, parsea el AST con `markdown-it-py` (`commonmark` + `table`), agrupa subsecciones consecutivas `###`/`####` bajo `##` si caben en `CHUNK_MAX_CHARS` (`1800`), mantiene atómicos los bloques `fence`/`code_block` y, si una tabla GFM excede `CHUNK_MAX_CHARS`, la divide por grupos de filas repitiendo cabecera y separador.
2. **Given** un archivo de texto plano (`.txt`), **When** `chunk_text_file` lo procesa, **Then** reutiliza segmentación CSV si detecta estructura tabular (`_looks_like_csv_content`), segmentación Markdown si hay encabezados `#`, o división por párrafos agrupados hasta `CHUNK_MAX_CHARS`.
3. **Given** un archivo CSV UTF-8-SIG (`.csv`) en `docs/manual/`, **When** se ejecuta la ingesta (`ingest.py`), **Then** el archivo se carga estructurado en MongoDB vía `CsvCatalogStore` (y se excluye/purga de Qdrant), aplicando `_manifest.csv_meta.yaml` si existe (omitiendo `archive` y estados no activos) y deduplicando `DUPLICATE_SPELL_DOC_IDS` (p. ej. `grimorio_de_hechizos_de_elune` cuando existe `hechizos_de_elune.csv`).
4. **Given** un lote de archivos `*.md` en `docs/manual/`, **When** se ejecuta `scripts/validate_manuals.py`, **Then** valida codificación UTF-8 sin BOM, finales de línea LF, sin caracteres de control, frontmatter YAML con campos obligatorios (`doc_id`, `version`, `status`, `effective_from`, `lang`, `domain`, `source_type`, `content_hash`), integridad `sha256` del cuerpo, exactamente 1 encabezado H1, sin saltos de nivel ni HTML residual, secciones ≤ `800` tokens estimados y unicidad de `doc_id` activo y `content_hash`.

---

### User Story 2 - Etiquetado y Validación Uniforme de Metadatos (Priority: P1)

Como administrador del sistema, quiero que cada unidad lógica incluya un contrato de metadatos validado (`ChunkPayload`, `extra="forbid"`) y un encabezado semántico enriquecido antes de su indexación, para asegurar consistencia y habilitar filtros precisos.

**Acceptance Scenarios**:

1. **Given** una unidad generada desde `.md` o `.txt`, **When** se validan sus metadatos, **Then** contiene valores obligatorios no vacíos para `doc_id` (`^[a-z0-9_]+$`), `tipo` (`regla`, `hechizo`, `clase`, `profesion`, `equipo`, `heroica`, `rasgo`, `habilidad`), `categoria` (22 categorías controladas con respaldo `"general"`), `nivel_rango` (respaldo `"general"`) y `fuente` (`"{filename} :: {section_or_row}"`), más `version` (`"v1.0"`) y `status` (`"oficial"`).
2. **Given** una unidad validada, **When** se prepara el texto para embedding, **Then** `enrich_chunk_text` antepone de forma idempotente `[Fuente: {fuente} | Tipo: {tipo} | Categoría: {categoria}[ ({natural})] | Nivel/Rango: {nivel_rango}]`.
3. **Given** una unidad con metadatos vacíos o un `tipo` inválido, **When** se valida con Pydantic, **Then** se rechaza explícitamente evitando la indexación inconsistente.

---

### User Story 3 - Búsqueda Híbrida (Densa + Dispersa) en Qdrant con Fusión RRF (Priority: P2)

Como sistema asistente, quiero consultar la colección vectorial combinando vectores densos y dispersos locales de `BAAI/bge-m3` mediante fusión RRF, con filtros opcionales por metadatos, para responder consultas conceptuales y coincidencias léxicas exactas.

**Acceptance Scenarios**:

1. **Given** una colección Qdrant inicializada de forma idempotente (`qdrant_store.py`), **When** se consulta su esquema, **Then** define vector denso `"dense"` (`size=1024`, `Distance.COSINE`), vector disperso `"sparse"` (`Modifier.NONE`) e índices `KEYWORD` sobre `doc_id`, `tipo` y `categoria`.
2. **Given** texto a vectorizar, **When** `BgeM3EmbeddingProvider` procesa el lote, **Then** genera embeddings densos 1024-d por CLS pooling normalizados L2 y pesos dispersos léxicos como norma L2 máxima por `token_id` no especial (`max_length=1024`, `batch_size=16`).
3. **Given** una consulta híbrida en `retriever.py`, **When** se ejecuta con `top_k` (default `5`), filtros opcionales (`tipo`, `categoria`, `doc_id`) y `score_threshold` opcional, **Then** lanza dos `Prefetch` (`dense` y `sparse`) con `prefetch_limit = max(top_k * 3, 15)`, fusiona mediante `Fusion.RRF` y filtra post-fusión por `score >= score_threshold`.

---

### User Story 4 - Sincronización Atómica por Documento y Catálogos CSV en MongoDB (Priority: P2)

Como administrador del sistema, quiero sincronizar por `doc_id` las operaciones de reindexación y borrado entre Qdrant y MongoDB (`documents`), y gestionar los catálogos CSV en MongoDB (`csv_catalog_metadata`, `spells`, `rasgos` y colecciones dinámicas), evitando duplicados y vectores huérfanos.

**Acceptance Scenarios**:

1. **Given** un documento `.md`/`.txt` a reindexar, **When** `CorpusSyncService.reindex_document` se ejecuta, **Then** valida que todos los chunks coincidan con `doc_id`, asegura colección e índices, genera embeddings, ejecuta `delete_by_doc_id` antes del `upsert_chunks` en lotes (`QDRANT_UPSERT_BATCH_SIZE=64`) y actualiza `DocumentRecord(status="indexed")` en la colección `documents` (escritura serializada vía `WriteSerializer`).
2. **Given** un fallo durante la reindexación, **When** se captura la excepción, **Then** el registro en `documents` queda actualizado con `status="error"` y `error_message`, relanzando el error.
3. **Given** la eliminación de un `doc_id`, **When** `CorpusSyncService.delete_document` se ejecuta, **Then** elimina los puntos de Qdrant y el registro en `documents` de forma idempotente (y si es CSV, `admin_documents.py` elimina también su colección/registros en `CsvCatalogStore`).

---

### User Story 5 - Separación Estructural de MongoDB por Dominio (Agente vs. Discord) (Priority: P1)

Como administrador del sistema, quiero que MongoDB separe en bases de datos independientes los datos del dominio del **Agente** y los datos del dominio de **Discord** (actualmente mezclados con datos antiguos en una única base de datos), para eliminar la confusión estructural, aislar responsabilidades, diferenciar los datos de Discord por servidor y mejorar la escalabilidad y consistencia del sistema.

**Acceptance Scenarios**:

1. **Given** un cluster MongoDB (`dmai-db`) con la base de datos heredada (`dmai_characters` / `dmai-characters`) conteniendo datos antiguos y nuevos mezclados, **When** se despliega la nueva estructura por dominio, **Then** el sistema opera con dos bases de datos separadas e independientes: una para el **Agente** (`dmai_agent` por defecto configurable) y otra para **Discord** (`dmai_discord` por defecto configurable), sin colecciones compartidas ni mezcladas entre ambas.
2. **Given** el servicio del Agente, **When** almacena o consulta información del corpus, catálogos o dominio de rol (hechizos, habilidades/rasgos, runas, documentos indexados, metadatos CSV, personajes, sesiones de creación, campañas, notas, resúmenes, usuarios/sesiones de backoffice y telemetría), **Then** todas las operaciones se ejecutan exclusivamente contra la base de datos del Agente.
3. **Given** el servicio de Discord operando en uno o varios servidores, **When** almacena o consulta conversaciones/historial, configuraciones o hilos privados, **Then** todas las operaciones se ejecutan exclusivamente contra la base de datos de Discord y cada registro queda discriminado por identificador de servidor (`guild_id`) para evitar mezclar información entre servidores (y los mensajes directos quedan explícitamente diferenciados de los servidores).
4. **Given** la base de datos heredada (`dmai_characters` / `dmai-characters`) existente en el cluster, **When** se despliega la nueva separación en `dmai_agent` y `dmai_discord`, **Then** no se ejecuta ninguna migración ni se modifica o elimina la DB heredada; los servicios se inicializan limpiamente contra sus nuevas bases de datos de dominio.

---

### Edge Cases

- Archivos `.md` o `.txt` que en realidad contienen CSV crudo (sin `#`, ≥ 3 comas, ≥ 4 columnas): `_looks_like_csv_content` los detecta y segmenta en formato clave-valor por fila.
- Tablas GFM que exceden `CHUNK_MAX_CHARS`: se dividen por grupos de filas repitiendo cabecera y separador para conservar legibilidad tabular.
- Bloques de código cercados (` ``` `): nunca se parten entre dos fragmentos.
- Nombres de CSV que colisionan con colecciones reservadas (`character_sessions`, `characters`, `documents`, `users`, `admin_sessions`, `admin_chat_sessions`, `csv_catalog_metadata`): `CsvCatalogStore` antepone el prefijo `csv_`.
- Coexistencia con la DB heredada (`dmai_characters` / `dmai-characters`): esta permanece intacta y sin leer/escribir por los nuevos servicios; no se realiza ninguna migración automática ni manual dentro del alcance de esta feature.
- Arranque de servicios sin variables de base de datos válidas o apuntando ambos servicios accidentalmente a la misma base de datos heredada: el sistema debe fallar de forma explícita o advertir inequívocamente para impedir que se vuelvan a mezclar dominios.
- Consultas sin fragmentos que superen `score_threshold`: devuelve lista vacía y registra las puntuaciones evaluadas.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema DEBE segmentar archivos `.md` y `.txt` respetando jerarquía de encabezados con `markdown-it-py`, agrupando subsecciones `###`/`####` bajo `##` dentro de `CHUNK_MAX_CHARS` (default `1800`) y dividiendo secciones extensas de prosa/listas sin separar subviñetas indentadas.
- **FR-002**: El sistema DEBE preservar atómicos los bloques `fence`/`code_block` y dividir tablas GFM sobredimensionadas por grupos de filas repitiendo cabecera y separador.
- **FR-003**: El sistema DEBE normalizar `doc_id` (`^[a-z0-9_]+$`), asignar identificadores deterministas `chunk_id` (UUIDv5 de `"{doc_id}:{chunk_index}"`) y enriquecer cada chunk con `[Fuente: ... | Tipo: ... | Categoría: ... | Nivel/Rango: ...]`.
- **FR-004**: Los archivos `.csv` de `docs/manual/` DEBEN procesarse en UTF-8-SIG e importarse en la **base de datos del Agente** en MongoDB vía `CsvCatalogStore` (`csv_catalog_metadata`, `spells`, `rasgos` o colección dinámica, p. ej. runas y demás catálogos), purgándose/excluyéndose de Qdrant durante la ingesta y carga administrativa.
- **FR-005**: Todo el corpus se indexa de forma uniforme para el rol único de jugador, sin exclusiones por rol.
- **FR-006**: `ChunkPayload` (`extra="forbid"`) DEBE exigir `doc_id`, `tipo` (8 valores permitidos), `categoria` (22 valores controlados), `nivel_rango` y `fuente`, admitiendo `version` (`"v1.0"`) y `status` (`"oficial"|"borrador"|"deprecado"`).
- **FR-007**: Qdrant DEBE inicializarse de forma idempotente con `"dense"` (1024-d, `COSINE`), `"sparse"` (`Modifier.NONE`) e índices `KEYWORD` sobre `doc_id`, `tipo` y `categoria`.
- **FR-008**: La búsqueda híbrida DEBE ejecutar `Prefetch` denso y disperso (`max(top_k * 3, 15)`), fusión `RRF`, filtros opcionales (`tipo`, `categoria`, `doc_id`) y filtrado post-fusión por `score_threshold`.
- **FR-009**: `CorpusSyncService` y `DocumentRegistry` DEBEN sincronizar por `doc_id` entre Qdrant y la colección `documents` de la **base de datos del Agente** en MongoDB (`indexed` / `error`), serializando escrituras mediante `WriteSerializer`.
- **FR-010**: `scripts/validate_manuals.py` DEBE validar archivos `*.md` en UTF-8 LF sin BOM, frontmatter YAML obligatorio, `content_hash` SHA-256, jerarquía de encabezados (1 solo H1, sin saltos, sin HTML residual), límite de 800 tokens por sección y unicidad de `doc_id` activo y `content_hash`.
- **FR-011**: El cluster MongoDB (`dmai-db`) DEBE organizarse en **dos bases de datos separadas por dominio**: `dmai_agent` (dominio del Agente, configurable vía `MONGODB_AGENT_DB`) y `dmai_discord` (dominio de Discord, configurable vía `MONGODB_DISCORD_DB`). El servicio del Agente y el servicio de Discord NO DEBEN compartir la misma base de datos lógica.
- **FR-012**: La **base de datos del Agente** DEBE contener exclusivamente colecciones del dominio de conocimiento, juego, operación del agente y backoffice: catálogos estructurados (`spells`, `rasgos`, runas y demás colecciones dinámicas CSV), `csv_catalog_metadata`, registro de datos indexados (`documents`), `characters`, `character_sessions`, `campaigns`, `saved_notes`, `session_summaries`, `users`, `sessions`, `messages` e `interaction_telemetry`. Ninguna colección exclusiva de Discord puede residir en esta base de datos.
- **FR-013**: La **base de datos de Discord** DEBE contener exclusivamente colecciones del dominio de interacción con Discord: `discord_bot_config`, `discord_threads` y `discord_session_history` (y futuras colecciones específicas de Discord). Ninguna colección del Agente puede residir en esta base de datos.
- **FR-014**: Dentro de la **base de datos de Discord** (`dmai_discord`), las configuraciones (`discord_bot_config`) y los hilos privados (`discord_threads`) DEBEN usar colecciones únicas con campo `guild_id` obligatorio e índices compuestos, y `discord_session_history` DEBE incluir el campo discriminador `scope` (`"guild"` o `"dm"`) junto con `guild_id` (obligatorio para `"guild"`, `null` para `"dm"`) e índice compuesto `(scope, guild_id, session_key)`.
- **FR-015**: No DEBE ejecutarse ninguna migración de datos desde la base de datos heredada (`dmai_characters` / `dmai-characters`). Las bases de datos `dmai_agent` y `dmai_discord` DEBEN inicializarse de forma limpia e idempotente (creación de índices y colecciones al arrancar o ingestar), dejando intacta la DB heredada fuera del alcance de los servicios activos.
- **FR-016**: La configuración de cada servicio DEBE declarar explícitamente su base de datos de dominio mediante variables de entorno independientes (`MONGODB_AGENT_DB` y `MONGODB_DISCORD_DB`, o equivalente validado por `pydantic-settings`), rechazando configuraciones ambiguas que apunten ambos dominios a la misma base de datos.

### Key Entities

- **ChunkUnit / ChunkPayload**: Fragmento con `chunk_id` UUIDv5, `chunk_index`, texto enriquecido y payload estructurado (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`, `version`, `status`).
- **DocumentRecord**: Registro en MongoDB `documents` (`doc_id`, `filename`, `file_type`, `status`, `chunk_count`, `updated_at`, `error_message`).
- **Catálogo CSV en MongoDB (DB Agente)**: Metadatos en `csv_catalog_metadata` y filas estructuradas en `spells`, `rasgos` o `<doc_id>` (p. ej. runas, habilidades; prefijo `csv_` ante colisión).
- **Dominio de Juego y Operación (DB Agente)**: `characters`, `character_sessions`, `campaigns`, `saved_notes`, `session_summaries`, `documents`, `users`, `sessions`, `messages` e `interaction_telemetry`.
- **Dominio de Interacción Multi-Servidor (`dmai_discord`)**: `discord_bot_config` (configuración por `guild_id`), `discord_threads` (hilos privados por `guild_id` y propietario) y `discord_session_history` (conversaciones diferenciadas por `scope: "guild" | "dm"`, `guild_id` obligatorio para servidor y `null` para DM, e índice `(scope, guild_id, session_key)`).
- **Base de Datos Heredada (Fuera de alcance / Sin migración)**: Única base de datos actual (`dmai_characters` / `dmai-characters`) que mezcla datos antiguos y nuevos de ambos dominios; no se migra, no se modifica ni se elimina en esta feature.

## Success Criteria *(mandatory)*

- **SC-001**: El 100% de los `.md` validados pasan `scripts/validate_manuals.py` con código de salida `0`.
- **SC-002**: El 100% de los chunks vectorizados cumplen `ChunkPayload` sin campos obligatorios vacíos.
- **SC-003**: La inicialización de colección Qdrant es 100% idempotente.
- **SC-004**: Los archivos `.csv` residen en MongoDB (`CsvCatalogStore`) con 0 vectores huérfanos en Qdrant.
- **SC-005**: Tras reindexación o borrado por `doc_id`, Qdrant y MongoDB `documents` (en la DB del Agente) quedan consistentes sin duplicados ni huérfanos.
- **SC-006**: El 100% de las colecciones activas del Agente residen exclusivamente en la DB del Agente y el 100% de las colecciones activas de Discord residen exclusivamente en la DB de Discord (`0` colecciones cruzadas).
- **SC-007**: El 100% de las configuraciones, hilos y conversaciones de servidor en la DB de Discord incluyen y filtran por `guild_id`, garantizando `0` fugas o mezclas de datos entre servidores distintos.
- **SC-008**: Los servicios arrancan y crean sus índices de forma idempotente sobre `dmai_agent` y `dmai_discord` sin leer, escribir, migrar ni eliminar la base de datos heredada (`dmai_characters` / `dmai-characters`).

## Assumptions

- Conexiones a Qdrant (`QDRANT_URI`, `QDRANT_API` opcional) y MongoDB (`MONGO_URI`, más variables de base de datos separadas por dominio como `MONGODB_AGENT_DB` y `MONGODB_DISCORD_DB`) exclusivamente por variables de entorno.
- Nombres confirmados para las nuevas bases de datos dentro del cluster `dmai-db`: `dmai_agent` (dominio Agente, `MONGODB_AGENT_DB`) y `dmai_discord` (dominio Discord, `MONGODB_DISCORD_DB`).
- La base de datos actual `dmai_characters` / `dmai-characters` queda fuera de alcance: no se realiza ninguna migración ni se modifica ni elimina automáticamente.
- Ninguna credencial, URI privada ni identificador real de servidor se incluye en esta especificación.
- Embeddings locales generados con `BAAI/bge-m3` sin APIs externas de inferencia.
- `check_compatibility=False` en `qdrant-client` para endpoints remotos/cloud.
