# Feature Specification: Preparación del Corpus, Catálogos CSV e Infraestructura de Búsqueda Híbrida

**Feature Branch**: `001-corpus-rag-qdrant`

**Created**: 2026-11-26

**Updated**: 2026-12-24

**Status**: Implemented (reconciled with codebase)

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

### Edge Cases

- Archivos `.md` o `.txt` que en realidad contienen CSV crudo (sin `#`, ≥ 3 comas, ≥ 4 columnas): `_looks_like_csv_content` los detecta y segmenta en formato clave-valor por fila.
- Tablas GFM que exceden `CHUNK_MAX_CHARS`: se dividen por grupos de filas repitiendo cabecera y separador para conservar legibilidad tabular.
- Bloques de código cercados (` ``` `): nunca se parten entre dos fragmentos.
- Nombres de CSV que colisionan con colecciones reservadas (`character_sessions`, `characters`, `documents`, `users`, `admin_sessions`, `admin_chat_sessions`, `csv_catalog_metadata`): `CsvCatalogStore` antepone el prefijo `csv_`.
- Consultas sin fragmentos que superen `score_threshold`: devuelve lista vacía y registra las puntuaciones evaluadas.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema DEBE segmentar archivos `.md` y `.txt` respetando jerarquía de encabezados con `markdown-it-py`, agrupando subsecciones `###`/`####` bajo `##` dentro de `CHUNK_MAX_CHARS` (default `1800`) y dividiendo secciones extensas de prosa/listas sin separar subviñetas indentadas.
- **FR-002**: El sistema DEBE preservar atómicos los bloques `fence`/`code_block` y dividir tablas GFM sobredimensionadas por grupos de filas repitiendo cabecera y separador.
- **FR-003**: El sistema DEBE normalizar `doc_id` (`^[a-z0-9_]+$`), asignar identificadores deterministas `chunk_id` (UUIDv5 de `"{doc_id}:{chunk_index}"`) y enriquecer cada chunk con `[Fuente: ... | Tipo: ... | Categoría: ... | Nivel/Rango: ...]`.
- **FR-004**: Los archivos `.csv` de `docs/manual/` DEBEN procesarse en UTF-8-SIG e importarse en **MongoDB** vía `CsvCatalogStore` (`csv_catalog_metadata`, `spells`, `rasgos` o colección dinámica), purgándose/excluyéndose de Qdrant durante la ingesta y carga administrativa.
- **FR-005**: Todo el corpus se indexa de forma uniforme para el rol único de jugador, sin exclusiones por rol.
- **FR-006**: `ChunkPayload` (`extra="forbid"`) DEBE exigir `doc_id`, `tipo` (8 valores permitidos), `categoria` (22 valores controlados), `nivel_rango` y `fuente`, admitiendo `version` (`"v1.0"`) y `status` (`"oficial"|"borrador"|"deprecado"`).
- **FR-007**: Qdrant DEBE inicializarse de forma idempotente con `"dense"` (1024-d, `COSINE`), `"sparse"` (`Modifier.NONE`) e índices `KEYWORD` sobre `doc_id`, `tipo` y `categoria`.
- **FR-008**: La búsqueda híbrida DEBE ejecutar `Prefetch` denso y disperso (`max(top_k * 3, 15)`), fusión `RRF`, filtros opcionales (`tipo`, `categoria`, `doc_id`) y filtrado post-fusión por `score_threshold`.
- **FR-009**: `CorpusSyncService` y `DocumentRegistry` DEBEN sincronizar por `doc_id` entre Qdrant y MongoDB `documents` (`indexed` / `error`), serializando escrituras mediante `WriteSerializer`.
- **FR-010**: `scripts/validate_manuals.py` DEBE validar archivos `*.md` en UTF-8 LF sin BOM, frontmatter YAML obligatorio, `content_hash` SHA-256, jerarquía de encabezados (1 solo H1, sin saltos, sin HTML residual), límite de 800 tokens por sección y unicidad de `doc_id` activo y `content_hash`.

### Key Entities

- **ChunkUnit / ChunkPayload**: Fragmento con `chunk_id` UUIDv5, `chunk_index`, texto enriquecido y payload estructurado (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`, `version`, `status`).
- **DocumentRecord**: Registro en MongoDB `documents` (`doc_id`, `filename`, `file_type`, `status`, `chunk_count`, `updated_at`, `error_message`).
- **Catálogo CSV en MongoDB**: Metadatos en `csv_catalog_metadata` y filas estructuradas en `spells`, `rasgos` o `<doc_id>` (prefijo `csv_` ante colisión).

## Success Criteria *(mandatory)*

- **SC-001**: El 100% de los `.md` validados pasan `scripts/validate_manuals.py` con código de salida `0`.
- **SC-002**: El 100% de los chunks vectorizados cumplen `ChunkPayload` sin campos obligatorios vacíos.
- **SC-003**: La inicialización de colección Qdrant es 100% idempotente.
- **SC-004**: Los archivos `.csv` residen en MongoDB (`CsvCatalogStore`) con 0 vectores huérfanos en Qdrant.
- **SC-005**: Tras reindexación o borrado por `doc_id`, Qdrant y MongoDB `documents` quedan consistentes sin duplicados ni huérfanos.

## Assumptions

- Conexiones a Qdrant (`QDRANT_URI`, `QDRANT_API` opcional) y MongoDB (`MONGO_URI`, `MONGODB_DB`) exclusivamente por variables de entorno.
- Embeddings locales generados con `BAAI/bge-m3` sin APIs externas de inferencia.
- `check_compatibility=False` en `qdrant-client` para endpoints remotos/cloud.
