# Interface Contracts: Query Accuracy Tools (`009-query-accuracy-tools`)

**Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)

All tools are internal Python/LLM tool interfaces inside `api-agent` (`dmai_agent.tools.*`) using OpenAI/Ollama-compatible function schemas and Pydantic v2 models. No new public HTTP endpoints are added.

---

## Tool 1: `search_rules_manual`

**Module**: `agent/src/dmai_agent/tools/rules_search_tool.py`

- **Parameters**: `query` (required `str`), `tipo?` (`VALID_TIPOS`), `categoria?` (`VALID_CATEGORIAS`), `doc_id?` (`^[a-z0-9_]+$`), `top_k?` (`int`, `1..20`, default `5`).
- **Behavior**:
  - Invalid filter → `error="invalid_filter"`, no Qdrant call.
  - `filter_source="inferred"` & 0 results → single unfiltered retry, `broadened_fallback=true`, `_BROADENED_FALLBACK_MESSAGE`.
  - `filter_source="explicit"` & 0 results → no retry, `broadened_fallback=false`.
  - Qdrant failure/timeout (`15.0s`) → `error="service_unavailable"`.

---

## Tool 2: `list_manual_sources`

**Module**: `agent/src/dmai_agent/tools/catalog_info_tool.py`

- **Parameters**: `{}` (none).
- **Behavior**:
  - Deterministic (`llm_invoked=False`, `< 1 s`).
  - Projects `ManualSourceEntry(doc_id, file_type, status, chunk_count, version)` (`extra="forbid"`, `VERSION_RE` or `"no especificada"`), grouped into `narrative_documents` (`md|txt`) and `tabular_catalogs` (`csv`).
  - Never exposes `filename`, filesystem paths, or internal errors.
  - Missing/failing `DocumentRegistry` → `error="service_unavailable"`.

---

## Tool 3: `math_eval`

**Module**: `agent/src/dmai_agent/tools/math_tool.py`

- **Parameters**: `expression` (required `str`, `<= 200` chars).
- **Bounds**: `MAX_EXPRESSION_LENGTH=200`, `MAX_EXPONENT_ABS=100`, `MAX_DICE_COUNT=1000`, `MAX_DICE_SIDES=10000`.
- **Response**: `{"expression": "...", "result": ..., "steps": [...], "error": null}` (plain Spanish steps, zero LaTeX).
- **Error codes**: `empty_expression`, `expression_too_long`, `exponent_too_large`, `invalid_dice_notation`, `division_by_zero`, `disallowed_function`, `unsupported_syntax`.

---

## Tool 4: `query_csv_collection` & `count_catalog_stats`

**Module**: `agent/src/dmai_agent/tools/csv_mongo_tool.py`

### `query_csv_collection` Schema Updates (US5)
```json
{
  "type": "function",
  "function": {
    "name": "query_csv_collection",
    "description": "Consulta filas exactas de una colección CSV canónica en MongoDB (spells, skills, runes, rasgos, heroics_examples).",
    "parameters": {
      "type": "object",
      "properties": {
        "collection": {
          "type": "string",
          "description": "Colección activa ('spells', 'skills', 'runes', 'rasgos'), 'heroics_examples' (estado draft) o '*' para buscar en colecciones activas."
        },
        "search_text": {
          "type": "string",
          "description": "Texto o nombre concreto a buscar en campos de texto libre."
        },
        "filters": {
          "type": "object",
          "additionalProperties": { "type": "string" },
          "description": "Filtros por nombres de columna canónicos exactos (insensible a mayúsculas y tildes). Ej.: {'escuela': 'luz_sagrada', 'tipo_hechizo': 'potente'} o {'dominio': 'elemental'}."
        },
        "sort_by": {
          "type": "string",
          "description": "Columna(s) canónicas para ordenar (separadas por coma), ej. 'tipo_hechizo,coste_recurso' o 'ranuras_hechizo'."
        },
        "sort_order": { "type": "string", "enum": ["desc", "asc"] },
        "limit": { "type": "integer", "description": "Máximo de filas (1..50, por defecto 15)." },
        "include_draft": { "type": "boolean", "description": "Si es true, permite consultar registros en estado draft (ej. heroics_examples). Por defecto false." }
      },
      "required": []
    }
  }
}
```

### `count_catalog_stats` Schema Updates (US5)
```json
{
  "type": "function",
  "function": {
    "name": "count_catalog_stats",
    "description": "Calcula conteos exactos totales, desgloses agrupados y valores distintos sobre una colección CSV canónica en MongoDB.",
    "parameters": {
      "type": "object",
      "properties": {
        "collection": {
          "type": "string",
          "description": "Nombre de colección CSV en MongoDB (ej. 'spells', 'skills', 'runes', 'rasgos')."
        },
        "group_by_column": {
          "type": "string",
          "description": "Columna canónica permitida para agrupar o listar valores distintos."
        },
        "filters": {
          "type": "object",
          "additionalProperties": { "type": "string" },
          "description": "Filtros exactos por columnas canónicas permitidas (o token completo en columnas multivalor)."
        },
        "include_distinct": { "type": "boolean" },
        "include_draft": { "type": "boolean", "description": "Si es true, incluye registros en estado draft. Por defecto false." }
      },
      "required": ["collection"]
    }
  }
}
```

### Canonical Error & Status Contracts (US5)
| Condition | Error / Status | Expected Behavior |
| :--- | :--- | :--- |
| Obsolete column name (`Tipo de hechizo`, `Maná`, `Ranuras de hechizo`, etc.) or `_`/`$`-prefixed key | `error="invalid_column"` | Rejected strictly with `rejected_columns: [...]`; never auto-mapped or silently dropped. |
| Direct query to superseded catalog (`magic_runes`, `catalogo_runas_magicas`) | `error="collection_not_found"` | Excluded from listings, wildcard searches, and stats; returns active `available_collections`. |
| Unregistered `escuela` on `spells` or `runes` | `error="unregistered_magic_type"` | Returns registered values from that specific collection (`spells.escuela` or `runes.escuela`). |
| `escuela: "elemental"` on `runes` | `error="unregistered_magic_type"` | Returns Spanish hint that `elemental` belongs to the `dominio` field on `runes`. |
| `collection="heroics_examples"` with `include_draft=false` (default) | `catalog_status="draft"`, `error=null` | Returns `rows: []` / `total_count: 0` with explicit Spanish notice that the catalog is in `draft` status unless `include_draft=true`. |
| Zero matching rows for literal search/filter | `error=null` | Returns `rows: []` / `total_count: 0` (no arbitrary top-N fallback). |
| MongoDB failure | `error="service_unavailable"` | Player-safe Spanish message, zero internal traces. |
