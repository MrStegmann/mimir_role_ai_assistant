# Phase 1 Data Model: Preparación del Corpus e Infraestructura de Búsqueda Híbrida

**Feature**: `001-corpus-rag-qdrant` | **Date**: 2026-11-27

## 1. Entities & Schemas (Pydantic v2)

### 1.1 `TipoContenido` (Enum / Literal)

Valores permitidos para el campo `tipo` (FR-006):

- `regla`
- `hechizo`
- `clase`
- `profesion`
- `equipo`
- `heroica`
- `rasgo`
- `habilidad`

### 1.2 `CategoriaDominio` (Vocabulario Controlado)

Valores permitidos para `categoria` (FR-006, Clarificación 2026-11-26):

- `combate`
- `magia_arcana`
- `luz_sagrada`
- `naturaleza`
- `sombras`
- `nigromancia`
- `elune`
- `chi`
- `elemental`
- `razas_linajes`
- `atributos_talentos`
- `habilidades`
- `rasgos`
- `profesiones`
- `equipo`
- `progresion`
- `estados_heridas`
- `mascotas_invocaciones`
- `aptitudes_heroicas`
- `reglas_sistema`
- `general` *(respaldo por defecto)*

### 1.3 `ChunkPayload` (Contrato de Metadatos)

| Field | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `doc_id` | `str` | Non-empty, lowercase ASCII `[a-z0-9_]+` | Identificador normalizado del archivo origen sin extensión (p. ej. `arcane_spells`). |
| `tipo` | `TipoContenido` | Enum estricto de 8 valores | Clasificación estructural de la unidad lógica. |
| `categoria` | `CategoriaDominio` | Vocabulario controlado, fallback `"general"` | Dominio temático asignado por documento o sección. |
| `nivel_rango` | `str` | Non-empty trimmed string, fallback `"general"` | Nivel, rango o categoría de poder (p. ej. `Truco`, `Básico`, `general`). |
| `fuente` | `str` | Non-empty trimmed string | Referencia de trazabilidad: `"{filename} :: {section_or_row}"`. |

**Validation Rules**:
- Ninguno de los 5 campos puede ser `None`, cadena vacía o solo espacios en blanco.
- `tipo` fuera del conjunto permitido dispara `ValidationError`.

### 1.4 `ChunkUnit` (Unidad de Conocimiento)

| Field | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `chunk_id` | `str` | Deterministic UUIDv5 from `"{doc_id}:{chunk_index}"` | Identificador único del punto en Qdrant. |
| `chunk_index` | `int` | `>= 0` | Índice secuencial dentro del documento. |
| `text` | `str` | Non-empty normalized UTF-8 string | Contenido textual completo y autoexplicativo (con encabezados padre o formato clave-valor). |
| `payload` | `ChunkPayload` | Validated metadata contract | Metadatos obligatorios almacenados en Qdrant junto con `text`. |

*Nota*: En el payload de Qdrant se almacena `text` junto con los 5 campos de `ChunkPayload` (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`) para que `SearchResult` devuelva texto y metadatos en una sola consulta sin lecturas adicionales.

### 1.5 `SearchFilter` & `SearchResult`

**`SearchFilter`**:
- `tipo: TipoContenido | None = None`
- `categoria: CategoriaDominio | None = None`
- `doc_id: str | None = None`

**`SearchResult`**:
- `chunk_id: str`
- `text: str`
- `score: float`
- `payload: ChunkPayload`

### 1.6 `DocumentRecord` (Registro de Documento en MongoDB — colección `documents`)

Almacenado en la colección `documents` de MongoDB accedida mediante `MONGO_URI` y `MONGODB_DB` (`motor`), con índice único ascendente `uq_doc_id` sobre `doc_id`.

| Field | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `doc_id` | `str` | Unique index `uq_doc_id`, `[a-z0-9_]+` | Identificador único del documento. |
| `filename` | `str` | Non-empty | Nombre original sanitizado del archivo (p. ej. `arcane_spells.csv`). |
| `file_type` | `Literal["md", "txt", "csv"]` | `"md"`, `"txt"` or `"csv"` | Formato del archivo fuente. |
| `status` | `Literal["indexed", "error"]` | `"indexed"` or `"error"` | Estado actual de sincronización. |
| `chunk_count` | `int` | `>= 0` | Cantidad de unidades indexadas en la última ejecución exitosa (`0` si falló). |
| `updated_at` | `datetime` | ISO-8601 UTC | Marca temporal de la última actualización. |
| `error_message` | `str \| None` | Optional | Detalle del error si `status == "error"`. |

## 2. State Transitions (`DocumentRecord.status`)

```text
[Absent] --(reindex_document succeeds)--> [indexed]
[Absent] --(reindex_document fails)-----> [error]
[indexed] --(reindex_document succeeds)-> [indexed] (old Qdrant points deleted, new points inserted)
[indexed] --(reindex_document fails)----> [error]
[error]   --(reindex_document succeeds)-> [indexed]
[indexed | error] --(delete_document)---> [Absent] (Qdrant points + MongoDB documents record removed)
```

## 3. Qdrant Collection Schema (Conexión siempre por URI)

- **Endpoint Connection**: Configurado exclusivamente vía `Settings.qdrant_uri` (`QDRANT_URI`) y `Settings.qdrant_api` opcional (`QDRANT_API`), con `check_compatibility=False`.
- **Collection Name**: Configurable vía `Settings.qdrant_collection` (por defecto `dmai_manual`).
- **Named Vectors**:
  - `"dense"`: `VectorParams(size=1024, distance=Distance.COSINE)`
  - `"sparse"`: `SparseVectorParams(modifier=Modifier.NONE)`
- **Payload Indexes** (`PayloadSchemaType.KEYWORD`):
  - `doc_id`
  - `tipo`
  - `categoria`
