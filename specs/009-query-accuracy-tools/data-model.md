# Data Model: Query Accuracy Tools (`009-query-accuracy-tools`)

**Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

All entities are ephemeral request/response Pydantic v2 schemas (`extra="forbid"`) inside `api-agent`. No new MongoDB collections, Qdrant payload indices, or migrations are required.

## 1. `RulesSearchRequest` & `RulesSearchResponse` (`search_rules_manual`)

### `RulesSearchRequest`
| Field | Type | Default | Validation |
| :--- | :--- | :--- | :--- |
| `query` | `str` | required | Non-empty after `.strip()`. |
| `tipo` | `TipoContenido \| None` | `None` | Must belong to `VALID_TIPOS` (`regla`, `hechizo`, `clase`, `profesion`, `equipo`, `heroica`, `rasgo`, `habilidad`). |
| `categoria` | `CategoriaDominio \| None` | `None` | Must belong to `VALID_CATEGORIAS` (22 controlled domain values). |
| `doc_id` | `str \| None` | `None` | Optional; if non-empty must match `DOC_ID_PATTERN` (`^[a-z0-9_]+$`). |
| `top_k` | `int` | `5` | Bounded `1 <= top_k <= 20`. |
| `filter_source` | `Literal["explicit", "inferred"]` | `"explicit"` | Controls fallback relaxation policy. |

### `RulesSearchResponse`
| Field | Type | Notes |
| :--- | :--- | :--- |
| `query` | `str` | Echoed trimmed query. |
| `applied_filters` | `dict[str, str]` | Filters actually used for the returned results (empty if broadened). |
| `filter_source` | `Literal["explicit", "inferred"]` | Origin of the initial filter. |
| `broadened_fallback` | `bool` | `True` only when an `inferred` filter returned 0 matches and the single unfiltered retry succeeded/ran. |
| `results` | `list[SearchResult]` | Existing `SearchResult` from `dmai_agent.rag.schemas`. |
| `total_returned` | `int` | `len(results)`. |
| `error` | `str \| None` | Controlled error code (`"invalid_filter"`, `"service_unavailable"`, etc.) or `None`. |
| `message` | `str \| None` | Player-safe Spanish message when `error` is set or fallback occurred. |

### State Transition (Fallback Policy)
```text
validate(request)
  ├─ invalid tipo/categoria/doc_id → return error="invalid_filter" (no Qdrant call)
  └─ valid → search(query, filters, limit=top_k)
        ├─ len(results) > 0 → return results, broadened_fallback=False
        ├─ len(results) == 0 and filter_source == "explicit" → return [], broadened_fallback=False
        └─ len(results) == 0 and filter_source == "inferred" and has_filters
              → retry ONCE with filters=None → return retry_results, broadened_fallback=True
```

---

## 2. `ManualSourceEntry` & `ManualCatalogResponse` (`list_manual_sources`)

### `ManualSourceEntry`
| Field | Type | Validation / Source |
| :--- | :--- | :--- |
| `doc_id` | `str` | From `DocumentRecord.doc_id`. |
| `file_type` | `Literal["md", "txt", "csv"]` | From `DocumentRecord.file_type`. |
| `status` | `Literal["indexed", "error"]` | From `DocumentRecord.status`. |
| `chunk_count` | `int` (`>= 0`) | Fragment count (narrative) or row count (tabular). |
| `version` | `str` | Explicit version matched via `VERSION_RE` (`"vX.Y"`) or `"no especificada"`. |

**Excluded fields (confidentiality):** `filename`, absolute/relative filesystem paths, `error_message`, internal stack traces.

### `ManualCatalogResponse`
| Field | Type | Notes |
| :--- | :--- | :--- |
| `narrative_documents` | `list[ManualSourceEntry]` | Entries where `file_type in ("md", "txt")`, sorted by `doc_id`. |
| `tabular_catalogs` | `list[ManualSourceEntry]` | Entries where `file_type == "csv"`, sorted by `doc_id`. |
| `total_sources` | `int` | `len(narrative_documents) + len(tabular_catalogs)`. |
| `error` | `str \| None` | `"service_unavailable"` if MongoDB fails, else `None`. |
| `message` | `str \| None` | Player-safe Spanish message when unavailable. |

---

## 3. `MathEvalRequest` & `MathEvalResult` (`math_eval`)

### `MathEvalRequest`
| Field | Type | Validation |
| :--- | :--- | :--- |
| `expression` | `str` | Non-empty after `.strip()`, `len(expression) <= 200`. |

### `MathEvalResult`
| Field | Type | Notes |
| :--- | :--- | :--- |
| `expression` | `str` | Original expression received. |
| `result` | `int \| float \| bool \| None` | Exact evaluated value (`bool` for comparisons, `int`/`float` for arithmetic/dice averages), `None` on error. |
| `steps` | `list[str]` | Concise plain-text calculation steps in Spanish, zero LaTeX delimiters. |
| `error` | `str \| None` | Controlled error string (e.g., `"expression_too_long"`, `"unsupported_syntax"`, `"disallowed_function"`, `"exponent_too_large"`, `"division_by_zero"`, `"invalid_dice_notation"`, `"empty_expression"`). |

### AST Security Bounds
- Allowed AST nodes: `Expression`, `BinOp`, `UnaryOp`, `Compare`, `Constant` (`int`/`float` only, no `bool`/`str`/`complex`), `Call` (direct `Name` only), `Name` (only when `func` of an allowed `Call`).
- Allowed binary ops: `+`, `-`, `*`, `/`, `//`, `%`, `**` (with `abs(right) <= 100`).
- Allowed unary ops: `+`, `-`.
- Allowed comparisons: `==`, `!=`, `<`, `<=`, `>`, `>=` (single or chained).
- Allowed functions: `floor`, `ceil`, `round`, `min`, `max`, `abs`.
- Dice notation: `(\d+)\s*[dD]\s*(\d+)` with `1 <= count <= 1000` and `1 <= sides <= 10000`, evaluated deterministically to `count * (sides + 1) / 2`.

---

## 4. `CatalogStatsRequest` & `CatalogStatsResult` (`count_catalog_stats`)

### `CatalogStatsRequest`
| Field | Type | Validation |
| :--- | :--- | :--- |
| `collection` | `str` | Resolved via `CsvCatalogStore.resolve_collection_metadata`. |
| `group_by_column` | `str \| None` | Optional; must match a column in `meta["columns"]` (accent/case-insensitive allowlist). |
| `filters` | `dict[str, str] \| None` | Optional; every key validated via `validate_filter_columns` (no `_`/`$` prefixes, no unknown columns). |
| `include_distinct` | `bool` | Default `False`; when `True` and `group_by_column` is valid, returns sorted deduplicated values. |

### `CatalogStatsResult`
| Field | Type | Notes |
| :--- | :--- | :--- |
| `collection` | `str` | Canonical MongoDB collection name. |
| `total_count` | `int` (`>= 0`) | Exact count of matching active records (`0` when no match). |
| `group_by_column` | `str \| None` | Canonical column name used for grouping. |
| `filters` | `dict[str, str]` | Validated filters actually applied. |
| `breakdown` | `dict[str, int]` | Exact `{group_value: count}` mapping (sorted descending by count, then ascending by key). Empty `{}` if ungrouped or 0 matches. |
| `distinct_values` | `list[str] \| None` | Exact deduplicated sorted values when `include_distinct=True`. |
| `error` | `str \| None` | `"collection_not_found"`, `"invalid_column"`, `"invalid_arguments"`, `"service_unavailable"`, or `None`. |
| `message` | `str \| None` | Player-safe Spanish message on error. |
