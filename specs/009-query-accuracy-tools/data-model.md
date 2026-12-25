# Data Model: Query Accuracy Tools (`009-query-accuracy-tools`)

**Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)

All request/response models are strict Pydantic v2 schemas (`extra="forbid"`) inside `api-agent`. No new MongoDB collections or Qdrant payload indices are added.

## 1. `RulesSearchRequest` & `RulesSearchResponse` (`search_rules_manual`)

- **`RulesSearchRequest`**:
  - `query: str` (non-empty after `.strip()`)
  - `tipo: TipoContenido | None = None` (`VALID_TIPOS`)
  - `categoria: CategoriaDominio | None = None` (`VALID_CATEGORIAS`)
  - `doc_id: str | None = None` (`^[a-z0-9_]+$`)
  - `top_k: int = 5` (`1 <= top_k <= 20`)
  - `filter_source: Literal["explicit", "inferred"] = "explicit"`
- **`RulesSearchResponse`**: `query`, `applied_filters`, `filter_source`, `broadened_fallback`, `results: list[SearchResult]`, `total_returned`, `error`, `message`.
- **Fallback rule**: Retry **once** with `filters=None` only when `len(results) == 0` and `filter_source == "inferred"` (`broadened_fallback=True`, `_BROADENED_FALLBACK_MESSAGE`). Never relax `filter_source == "explicit"`.

---

## 2. `ManualSourceEntry` & `ManualCatalogResponse` (`list_manual_sources`)

- **`ManualSourceEntry`** (`extra="forbid"`): `doc_id: str`, `file_type: Literal["md", "txt", "csv"]`, `status: Literal["indexed", "error"]`, `chunk_count: int >= 0`, `version: str` (`vX.Y` via `VERSION_RE` or `"no especificada"`).
- **Excluded fields**: `filename`, filesystem paths, `error_message`, stack traces.
- **`ManualCatalogResponse`**: `narrative_documents` (`md|txt`), `tabular_catalogs` (`csv`), `total_sources`, `error`, `message`.

---

## 3. `MathEvalRequest` & `MathEvalResult` (`math_eval`)

- **`MathEvalRequest`**: `expression: str` (`1..200` chars).
- **`MathEvalResult`**: `expression`, `result: int | float | bool | None`, `steps: list[str]` (plain Spanish, zero LaTeX), `error: str | None`.
- **AST bounds**: `MAX_EXPRESSION_LENGTH=200`, `MAX_EXPONENT_ABS=100`, `MAX_DICE_COUNT=1000`, `MAX_DICE_SIDES=10000`.
- **Allowed ops/funcs**: `+`, `-`, `*`, `/`, `//`, `%`, `**`, unary `+`/`-`, `==`, `!=`, `<`, `<=`, `>`, `>=`, `floor`, `ceil`, `round`, `min`, `max`, `abs`, `NdS` (`N * (S + 1) / 2`).
- **Error codes**: `empty_expression`, `expression_too_long`, `exponent_too_large`, `invalid_dice_notation`, `division_by_zero`, `disallowed_function`, `unsupported_syntax`.

---

## 4. `CatalogStatsRequest` & `CatalogStatsResult` (`count_catalog_stats`)

### `CatalogStatsRequest` (`extra="forbid"`)
| Field | Type | Default | Validation |
| :--- | :--- | :--- | :--- |
| `collection` | `str` | required | Non-empty; must resolve to a non-superseded catalog. |
| `group_by_column` | `str \| None` | `None` | Canonical column name in target catalog (case-/accent-insensitive). |
| `filters` | `dict[str, str] \| None` | `None` | Keys must be canonical columns; legacy names rejected with `invalid_column`. |
| `include_distinct` | `bool` | `False` | When `True` and `group_by_column` is valid, returns sorted deduplicated values. |
| `include_draft` | `bool` | `False` | Opt-in flag to include `draft` catalog records (`heroics_examples`). |

### `CatalogStatsResult` (`extra="forbid"`)
| Field | Type | Notes |
| :--- | :--- | :--- |
| `collection` | `str` | Canonical MongoDB collection name. |
| `total_count` | `int` (`>= 0`) | Exact count of matching rows (`0` for `draft` when `include_draft=False`). |
| `group_by_column` | `str \| None` | Canonical column name used for grouping. |
| `filters` | `dict[str, str]` | Validated canonical filters applied. |
| `breakdown` | `dict[str, int]` | Sorted descending by count, ascending by key; empty/missing values grouped as `"(sin especificar)"`. |
| `distinct_values` | `list[str] \| None` | Sorted deduplicated non-empty values when `include_distinct=True`. |
| `catalog_status` | `Literal["active", "draft"] \| None` | Populated when reporting catalog publication state (notably `"draft"`). |
| `error` | `str \| None` | `collection_not_found`, `invalid_column`, `unregistered_magic_type`, `invalid_arguments`, `service_unavailable`, or `None`. |
| `message` | `str \| None` | Player-safe Spanish explanation (including draft notice or `elemental` → `dominio` hint). |

---

## 5. `CanonicalCatalogSchema` (CSV Normalization Registry)

Grounded in `docs/manual/_manifest.csv_meta.yaml` (2026-12-25):

| Collection | Source CSV(s) | Status | Rows | Match Mode: `exact` Columns | Match Mode: `multivalue_token` Columns | Match Mode: `free_text` Columns |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| `spells` | `spells.csv` | `active` | 462 | `id`, `escuela`, `utilidad`, `es_sanacion`, `tipo_hechizo`, `ranuras_hechizo`, `recurso_tipo`, `coste_recurso`, `acciones`, `ataque_oportunidad`, `canalizable`, `turnos`, `enfriamiento` | `etiquetas` (`\|`) | `nombre`, `efecto`, `descripcion` |
| `skills` | `skills.csv` | `active` | 136 | `id`, `atributo`, `talento`, `tipo`, `utilidad`, `es_sanacion`, `ranuras`, `acciones`, `ataque_oportunidad`, `duracion_turnos`, `enfriamiento` | `etiquetas` (`\|`) | `nombre`, `descripcion`, `efecto` |
| `runes` | `runes.csv` *(supersedes `magic_runes` / `catalogo_runas_magicas`)* | `active` | 131 | `id`, `escuela`, `dominio`, `tipo`, `utilidad`, `es_sanacion`, `recurso` | `etiquetas` (`\|`) | `nombre`, `activacion`, `descripcion_base`, `preparacion`, `salvacion`, `image_url`, `trazado_tipo_1..4`, `escalado_tipo_1..4` |
| `rasgos` | `rasgos_positivos.csv` (29) + `rasgos_negativos.csv` (41) | `active` | 70 | `id`, `polaridad`, `niveles_max`, `tipo_escala` | `incompatible_ids` (`;`) | `nombre`, `incompatibilidades`, `descripcion` |
| `heroics_examples` | `heroics-examples.csv` | `draft` | 17 | `id`, `personaje`, `tipo`, `acciones_coste`, `accion_tipo`, `enfriamiento_valor`, `enfriamiento_unidad` | `iconos_trp3` (`;`) | `nombre`, `descripcion` |

### Controlled Enumerations & Magic Domain Alignment
- **`spells.escuela` (9)** = **`runes.dominio` (9)**: `arcano`, `chi`, `elemental`, `elune`, `luz_sagrada`, `naturaleza`, `nigromancia`, `sombras`, `vil`.
- **`runes.escuela` (12)**: `agua`, `aire`, `arcano`, `chi`, `elune`, `fuego`, `luz_sagrada`, `naturaleza`, `nigromancia`, `sombras`, `tierra`, `vil` (`agua`, `aire`, `fuego`, `tierra` map under `dominio="elemental"`).
- **Power sort priority for `spells`**: `tipo_hechizo` (`truco < rapido < basico < potente < cataclismo`), `coste_recurso` (numeric), `ranuras_hechizo` (numeric).
- **Superseded IDs (always excluded)**: `magic_runes`, `catalogo_runas_magicas`.
- **Canonical alias targets**: `"luz"`/`"luz sagrada"` → `luz_sagrada`; `"sombra"`/`"sombras"` → `sombras`; `"magia arcana"`/`"arcana"` → `arcano`; `"magia vil"`/`"fel"` → `vil`.
