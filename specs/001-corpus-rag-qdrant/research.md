# Phase 0 Research: Preparación del Corpus e Infraestructura de Búsqueda Híbrida

**Feature**: `001-corpus-rag-qdrant` | **Date**: 2026-11-27

## 1. Segmentación Estructural de Markdown y Texto (`markdown-it-py`)

- **Decision**: Usar `markdown-it-py` (con soporte de tablas GFM activado mediante `MarkdownIt("commonmark").enable("table")`) para parsear el árbol de tokens de cada archivo `.md` en `docs/manual/` y agruparlos por jerarquía de encabezados (`#`, `##`, `###`, ...), aplicando respaldo de segmentación por párrafos para archivos `.txt` o documentos sin encabezados.
- **Rationale**: A diferencia de un *splitter* por caracteres o tokens ciego, `markdown-it-py` identifica de forma determinista los límites exactos de encabezados (`heading_open`/`heading_close`), tablas (`table_open`/`table_close`), listas y bloques cercados (`fence`). Esto garantiza 0 cortes dentro de tablas o bloques de estadísticas (FR-002, SC-001) y permite construir la ruta de encabezados padre (p. ej., `Guía Oficial de Combate > 3. Distancias > Tabla de Alcances`) como prefijo contextual de cada unidad (FR-001).
- **Oversized Prose Handling**: Solo cuando una sección puramente narrativa (sin nodos `table` ni `fence`/bloque de estadísticas) supera `chunk_max_chars` (configurable en `Settings`, por defecto `1800` caracteres), se divide en límites de párrafo (`\n\n`) repitiendo la ruta de encabezados padre al inicio de cada sub-unidad. Si una sección contiene una tabla o bloque de estadísticas extenso, se mantiene íntegra en una sola unidad.
- **Alternatives considered**:
  - *Expresiones regulares puras*: Frágiles ante tablas sin borde exterior, listas anidadas o bloques de código/estadísticas con líneas en blanco.
  - *LangChain `MarkdownHeaderTextSplitter` + `RecursiveCharacterTextSplitter`*: El segundo paso puede partir tablas o bloques de estadísticas si exceden el tamaño límite, violando FR-002.

## 2. Segmentación Estructural de CSV (`csv.DictReader` UTF-8)

- **Decision**: Usar el módulo estándar `csv.DictReader` con `encoding="utf-8-sig"`, `newline=""`, ignorando filas completamente vacías y formateando cada fila válida como líneas `Columna: Valor` precedidas por una cabecera contextual (`Documento: <título/doc_id> | Entrada: <Nombre>`).
- **Rationale**: Los catálogos reales en `docs/manual/` (p. ej., `arcane_spells.csv`, `rasgos_positivos.csv`, `heroics-examples.csv`) contienen comillas dobles, comas internas y texto en español con tildes. `csv.DictReader` con `newline=""` maneja de forma nativa campos entrecomillados y saltos de línea internos sin mezclar ni truncar filas (FR-004). El formato clave-valor conserva los términos exactos del manual para la rama léxica/dispersa.
- **Alternatives considered**:
  - *`pandas.read_csv`*: Dependencia pesada innecesaria para archivos CSV de cientos de filas y con riesgo de coerción de tipos (p. ej. convertir `"-"` o `"1"` en NaN/int).

## 3. Contrato de Metadatos, `doc_id` y Vocabulario de `categoria`

- **Decision**: Modelar el payload con **Pydantic v2** (`ChunkPayload` y `ChunkUnit`) validado antes de la vectorización.
  - `doc_id`: Derivado del `Path.stem` normalizado a minúsculas ASCII (`[a-z0-9_]+`, p. ej. `arcane_spells` para `arcane_spells.csv`).
  - `tipo`: `Literal["regla", "hechizo", "clase", "profesion", "equipo", "heroica", "rasgo", "habilidad"]` inferido mediante un mapa determinista de documento/sección con validación estricta.
  - `categoria`: Vocabulario de dominio controlado (`combate`, `magia_arcana`, `luz_sagrada`, `naturaleza`, `sombras`, `nigromancia`, `elune`, `chi`, `elemental`, `razas_linajes`, `atributos_talentos`, `habilidades`, `rasgos`, `profesiones`, `equipo`, `progresion`, `estados_heridas`, `mascotas_invocaciones`, `aptitudes_heroicas`, `reglas_sistema`, `general`) asignado por mapeo de `doc_id`/encabezado con respaldo `"general"`.
  - `nivel_rango`: Extraído cuando el texto/fila indica rango o nivel (p. ej. `Truco`, `Rápido`, `Básico`, `Potente`, `Cataclismo`, `Nivel 1`, etc.), o `"general"` cuando no aplica.
  - `fuente`: Formato legible `"{archivo} :: {sección_o_fila}"` (p. ej., `arcane_spells.csv :: Fila 4 (Bola de fuego)` o `gu_a_oficial_de_combate_v1_0.md :: 1. Iniciativa y Orden de Turnos`).
- **Rationale**: Cumple exactamente con FR-006 y SC-002 rechazando cualquier unidad con campos vacíos o `tipo` inválido mediante `pydantic.ValidationError` antes de llamar al modelo de embeddings o a Qdrant.
- **Alternatives considered**:
  - *Clasificación por LLM en tiempo de ingesta*: Lenta, no determinista y propensa a inconsistencias de vocabulario.

## 4. Embeddings Locales Densos y Dispersos (`BAAI/bge-m3`)

- **Decision**: Implementar un proveedor de embeddings local sobre **PyTorch + Hugging Face `transformers`** (`BAAI/bge-m3` sobre `AutoModel` + `AutoTokenizer` en PyTorch) que calcule en una sola pasada tanto el vector denso (1024 dimensiones, normalizado L2) como el vector disperso léxico (pesos por token ID sobre el vocabulario del modelo). Encapsular el proveedor detrás de una interfaz/protocolo `EmbeddingProvider` para permitir inyección de un *double* determinista ligero en pruebas unitarias sin descargar pesos de 2+ GB.
- **Rationale**: La Constitución v2.0.0 (Principio IV y Stack Tecnológico) exige inferencia local sobre PyTorch y Hugging Face `transformers` con `BAAI/bge-m3` para vectores densos y dispersos, manteniendo compatibilidad con dispositivo CPU o CUDA configurable vía `pydantic-settings`.
- **Alternatives considered**:
  - *BM25/SPLADE externo en servicio separado*: Añade infraestructura adicional y se aparta de `BAAI/bge-m3` definido en la Constitución.
  - *Solo vectores densos*: Pierde precisión en búsquedas por nombres propios exactos de hechizos o rasgos (FR-008).

## 5. Conexión Qdrant siempre por URI, Búsqueda Híbrida RRF y Umbral de Relevancia

- **Decision**: Instanciar `QdrantClient` siempre mediante `build_qdrant_client(qdrant_uri, qdrant_api)` conectando a través de la URI configurada en `QDRANT_URI` (con clave `QDRANT_API` opcional y `check_compatibility=False` para evitar advertencias de comprobación de versión en endpoints remotos/cloud; `:memory:` queda restringido exclusivamente a pruebas automatizadas aisladas):
  - Colección configurada con vector denso nombrado `"dense"` (`size=1024`, `Distance.COSINE`) y vector disperso nombrado `"sparse"` (`SparseVectorParams(modifier=Modifier.NONE)` ya que `BAAI/bge-m3` produce pesos léxicos directos).
  - Inicialización idempotente (`collection_exists` -> crear solo si no existe) y creación idempotente de índices de payload (`create_payload_index`) sobre `doc_id`, `tipo` y `categoria` con `PayloadSchemaType.KEYWORD` (FR-007, SC-003).
  - Búsqueda híbrida mediante `client.query_points` con dos `Prefetch` (`using="dense"` y `using="sparse"`, ambos compartiendo el `query_filter` opcional por `doc_id`/`tipo`/`categoria`) y `query=FusionQuery(fusion=Fusion.RRF)` (FR-008, FR-009).
  - Filtrado posterior estricto de `score_threshold` (`RAG_SCORE_THRESHOLD` en `Settings`): los resultados cuyo `score < score_threshold` se descartan; si ninguno califica, se devuelve `[]` y se registran las puntuaciones evaluadas con `loguru` (FR-008, Principio V).
- **Rationale**: Consumir Qdrant siempre por URI desacopla el despliegue de contenedores locales obligatorios y permite operar de forma idéntica contra Qdrant Cloud o instancias gestionadas por URI, mientras que `query_points` con `Prefetch` + `FusionQuery(Fusion.RRF)` resuelve la fusión híbrida nativamente en el servidor.
- **Alternatives considered**:
  - *Contenedor local Qdrant acoplado como única vía*: Descartado por decisión arquitectónica (Constitución v2.0.0: Qdrant siempre por URI).
  - *Dos llamadas `search` separadas + RRF en Python*: Mayor latencia de red y duplicación de lógica ya resuelta nativamente por Qdrant.

## 6. Sincronización Atómica por `doc_id` entre Qdrant y MongoDB (Eliminación de TinyDB)

- **Decision**: Implementar `CorpusSyncService` coordinando `QdrantCorpusStore`, `DocumentRegistry` (sobre **MongoDB** vía `MONGO_URI` y `MONGODB_DB` con `motor`) y `EmbeddingProvider`:
  - `DocumentRegistry` persiste los metadatos de estado en la colección `documents` de MongoDB con índice único ascendente `uq_doc_id` sobre `doc_id`, eliminando por completo TinyDB y cualquier archivo JSON local.
  - `reindex_document(doc_id, filename, file_type, chunks)`:
    1. Valida todas las unidades con Pydantic antes de tocar Qdrant.
    2. Asegura colección/índices en Qdrant y en la colección `documents` de MongoDB, y genera embeddings (densos + dispersos).
    3. Elimina todos los puntos existentes en Qdrant con `Filter(must=[FieldCondition(key="doc_id", match=MatchValue(value=doc_id))])` (idempotente aunque no existan puntos previos).
    4. Inserta los nuevos puntos en lotes (`batch_size` configurable, por defecto `64`) usando IDs deterministas `uuid5(NAMESPACE_URL, f"{doc_id}:{chunk_index}")`.
    5. Hace `upsert` atómico en la colección `documents` de MongoDB (`status="indexed"`, `chunk_count`, `updated_at`, `error_message=None`).
    6. Ante cualquier excepción durante el proceso, captura el error, registra en `loguru`, hace `upsert` en MongoDB `documents` con `status="error"` y `error_message`, y propaga el error controlado (FR-010, SC-005).
  - `delete_document(doc_id)`:
    1. Elimina todos los puntos en Qdrant filtrando por `doc_id`.
    2. Elimina el documento correspondiente en la colección `documents` de MongoDB (`delete_one({"doc_id": doc_id})`).
  - El CLI `dmai_agent.rag.ingest` resuelve automáticamente `Settings.manual_dir` (en el directorio actual o `../docs/manual` cuando se invoca desde `agent/`) si no se especifican flags explícitos.
- **Rationale**: Unificar el registro de documentos en MongoDB conectado por URI elimina TinyDB (`data/db.json`) y los bloqueos en memoria por proceso (`asyncio.Lock`), garantizando operaciones atómicas multi-servicio mediante `update_one(..., upsert=True)` e índices únicos en MongoDB.
- **Alternatives considered**:
  - *TinyDB en archivo JSON local*: Descartado y eliminado por la Constitución v2.0.0; no escala entre contenedores y fragmentaba la persistencia de aplicación.
  - *Upsert en Qdrant sin borrado previo*: Dejaría puntos huérfanos si un documento actualizado reduce su número de chunks.

### 5. Cohesión de Subsecciones Markdown en `chunkers.py` (2026-12-17)

- **Decision**: Agrupar subsecciones consecutivas pequeñas (`###`, `####`) que comparten la misma sección padre (`##`) en un único `ChunkUnit` siempre que su longitud combinada no supere `CHUNK_MAX_CHARS` (por defecto `1800` caracteres).
- **Rationale**: Mecánicas completas como `## 3. Mecánica de Clase: Abrazar las Sombras` contienen subencabezados breves para procedimiento, tabla y clarificaciones (~1.600 caracteres en total). Mantenerlos en un único chunk evita que `RAG_TOP_K` recupere solo una subsección parcial (p. ej. únicamente las clarificaciones) y entrega al LLM la regla íntegra en un solo resultado.
- **Alternatives considered**:
  - *Aumentar `RAG_TOP_K` únicamente*: Mitiga parcialmente pero desperdicia presupuesto de tokens y sigue exponiendo a que otros chunks compitan en RRF dejando fuera la tabla o el procedimiento.
