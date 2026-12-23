# Interface Contracts: Query Accuracy Tools (`009-query-accuracy-tools`)

**Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

All four tools are internal Python/LLM tool interfaces inside `api-agent` (`dmai_agent.tools.*`) using OpenAI/Ollama-compatible function schemas and Pydantic v2 models. No new public HTTP endpoints are added; existing `POST /chat` and `/admin/chat` inherit the improved accuracy automatically.

---

## Tool 1: `search_rules_manual`

**Module**: `agent/src/dmai_agent/tools/rules_search_tool.py`

### Function Tool Schema (Ollama / OpenAI)
```json
{
  "type": "function",
  "function": {
    "name": "search_rules_manual",
    "description": "Busca reglas del manual en Qdrant aplicando filtros opcionales de tipo de contenido, categoría temática o doc_id para evitar colisiones entre ejemplos y reglas normativas.",
    "parameters": {
      "type": "object",
      "properties": {
        "query": { "type": "string", "description": "Consulta de búsqueda sobre reglas del manual." },
        "tipo": { "type": "string", "description": "Tipo permitido: regla, hechizo, clase, profesion, equipo, heroica, rasgo, habilidad." },
        "categoria": { "type": "string", "description": "Categoría permitida del vocabulario controlado (ej. combate, magia_arcana, reglas_sistema)." },
        "doc_id": { "type": "string", "description": "Identificador normalizado de documento [a-z0-9_]+." },
        "top_k": { "type": "integer", "description": "Máximo de resultados (1..20, por defecto 5)." }
      },
      "required": ["query"]
    }
  }
}
```

### Error & Fallback Behavior
- Unknown `tipo`, unknown `categoria`, or invalid `doc_id` → returns `{"error": "invalid_filter", "message": "...", "results": []}` without invoking Qdrant.
- `filter_source="inferred"` and 0 matches → executes **one** unfiltered retry, returns `broadened_fallback: true` with Spanish fallback note.
- `filter_source="explicit"` and 0 matches → returns `results: []`, `broadened_fallback: false`.
- Qdrant exception/timeout → returns `{"error": "service_unavailable", "message": "...", "results": []}`.

---

## Tool 2: `list_manual_sources`

**Module**: `agent/src/dmai_agent/tools/catalog_info_tool.py`

### Function Tool Schema (Ollama / OpenAI)
```json
{
  "type": "function",
  "function": {
    "name": "list_manual_sources",
    "description": "Devuelve el catálogo público determinista de documentos narrativos del manual y catálogos tabulares registrados, agrupados por tipo, sin exponer rutas internas.",
    "parameters": {
      "type": "object",
      "properties": {},
      "required": []
    }
  }
}
```

### Player-Facing Response Format
- Generated deterministically (`llm_invoked=False`, `< 1 s`).
- Grouped clearly under **Documentos narrativos del manual** (`md`/`txt`) and **Catálogos tabulares** (`csv`).
- Each line includes only: `doc_id`, `file_type`, `status`, `chunk_count` (fragmentos/registros), and `version` (`vX.Y` or `"no especificada"`).
- Never contains `filename`, filesystem paths, or internal error messages.

---

## Tool 3: `math_eval`

**Module**: `agent/src/dmai_agent/tools/math_tool.py`

### Function Tool Schema (Ollama / OpenAI)
```json
{
  "type": "function",
  "function": {
    "name": "math_eval",
    "description": "Evalúa de forma exacta y segura expresiones aritméticas, comparaciones numéricas, funciones permitidas (floor, ceil, round, min, max, abs) y valor esperado de notaciones de dados (ej. 3d6 -> 10.5).",
    "parameters": {
      "type": "object",
      "properties": {
        "expression": { "type": "string", "description": "Expresión numérica o con notación de dados (máx. 200 caracteres)." }
      },
      "required": ["expression"]
    }
  }
}
```

### Response JSON
```json
{
  "expression": "3d6 + 2",
  "result": 12.5,
  "steps": ["3d6 (promedio) = 3 * (6 + 1) / 2 = 10.5", "10.5 + 2 = 12.5"],
  "error": null
}
```
- Player-facing responses **always** include concise `steps` alongside `result` in plain text with **no LaTeX delimiters**.
- Disallowed syntax, functions, attributes, `len > 200`, `abs(exponent) > 100`, or division by zero return `result: null` and a controlled `error` code.

---

## Tool 4: `count_catalog_stats`

**Module**: `agent/src/dmai_agent/tools/csv_mongo_tool.py` (registered alongside `list_csv_collections` and `query_csv_collection`)

### Function Tool Schema (Ollama / OpenAI)
```json
{
  "type": "function",
  "function": {
    "name": "count_catalog_stats",
    "description": "Calcula conteos exactos totales, desgloses agrupados por una columna permitida y valores distintos sobre la colección completa en MongoDB.",
    "parameters": {
      "type": "object",
      "properties": {
        "collection": { "type": "string", "description": "Nombre de colección CSV en MongoDB (ej. 'spells', 'rasgos')." },
        "group_by_column": { "type": "string", "description": "Columna opcional permitida para agrupar o listar valores distintos." },
        "filters": {
          "type": "object",
          "additionalProperties": { "type": "string" },
          "description": "Filtros opcionales por columnas permitidas."
        },
        "include_distinct": { "type": "boolean", "description": "Si es true, incluye la lista ordenada y sin duplicados de valores de group_by_column." }
      },
      "required": ["collection"]
    }
  }
}
```

### Error Behavior
- Missing collection → `{"error": "collection_not_found", "available_collections": [...]}`.
- Unknown or `_`/`$`-prefixed `group_by_column` or filter key → `{"error": "invalid_column", "rejected_columns": [...], "message": "..."}` (never silently drops an invalid `group_by_column` or ignores invalid filter criteria in stats mode).
- Zero matching records → `{"collection": "...", "total_count": 0, "breakdown": {}, "error": null}`.
