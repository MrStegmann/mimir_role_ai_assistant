# Phase 0 Research: Query Accuracy Tools (`009-query-accuracy-tools`)

**Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)

All clarifications from the 2026-12-24 audit and the 2026-12-25 CSV normalization session are resolved. Below are the design decisions grounded in the current `dmai_agent` codebase and `docs/manual/_manifest.csv_meta.yaml`.

## Decision 1: Existing Tools Reconciliation (Features 1–4)

- **Decision**: Retain the implemented `RulesSearchTool`, `CatalogInfoTool`, `MathTool`, and `MongoCsvTool.count_catalog_stats` contracts as-is, reconciling only the actual limits and behavior verified in code:
  - `RulesSearchRequest`: `top_k` `1..20` (default `5`), `timeout_seconds=15.0`, `filter_source` in `("explicit", "inferred")`, single unfiltered retry only when `filter_source == "inferred"`.
  - `CatalogInfoTool`: strict `ManualSourceEntry(doc_id, file_type, status, chunk_count, version)` (`extra="forbid"`, `VERSION_RE` or `"no especificada"`), grouped into `narrative_documents` (`md|txt`) and `tabular_catalogs` (`csv`).
  - `MathTool`: AST-only safe evaluator with `MAX_EXPRESSION_LENGTH=200`, `MAX_EXPONENT_ABS=100`, `MAX_DICE_COUNT=1000`, `MAX_DICE_SIDES=10000`, plain-text Spanish steps without LaTeX, integrated into `rules_rag` `generate_draft` via native tool calling (`temperature=0.1`, `max_tool_rounds=3`) when `has_math_signal(query)` is `True`.
- **Rationale**: All four tools already exist in `agent/src/dmai_agent/tools/` with unit tests. Only US5 (canonical CSV normalization & false-positive prevention) requires code changes.
- **Alternatives considered**: Rewriting Features 1–4 from scratch was rejected as unnecessary churn.

## Decision 2: Canonical Schema Registry & Strict Rejection of Legacy Headers

- **Decision**: Define a declarative `CanonicalCatalogSchema` mapping inside `csv_catalog_store.py` for the 5 MongoDB catalog collections derived from the 6 CSV files in `_manifest.csv_meta.yaml` (`spells`, `skills`, `runes`, `rasgos` [unifying `rasgos_positivos.csv` + `rasgos_negativos.csv`], and `heroics_examples` [`draft`]).
  - Column matching accepts **only** canonical headers declared in the catalog (case- and accent-insensitive).
  - Obsolete legacy names (`Tipo de hechizo`, `Maná`, `Ranuras de hechizo`, etc.) are rejected strictly with `error="invalid_column"` in both `query_csv_collection` and `count_catalog_stats` (do **not** silently drop invalid filter keys or auto-map legacy aliases).
  - Update `CSV_TOOL_PLANNER_SYSTEM_PROMPT`, `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT`, `query_csv_collection` schema descriptions, `pick_power_sort_columns`, and `_SORT_COLUMN_ALIASES` to reference exclusively canonical columns (`tipo_hechizo`, `coste_recurso`, `ranuras_hechizo`).
- **Rationale**: Matches the 2026-12-25 clarification explicitly requiring strict `invalid_column` rejection for obsolete headers and SC-005 requiring 0 active references to legacy headers in tool schemas/prompts.
- **Alternatives considered**: Auto-mapping legacy headers was explicitly rejected in clarification.

## Decision 3: Exact Match Modes & Multivalue Token Matching

- **Decision**: Classify every column in `CanonicalCatalogSchema` into one of three match modes used identically in both MongoDB regex filters (`_build_mongo_filter`) and Python fallback filtering (`_filter_rows_in_python`):
  1. **`exact`** (categorical, boolean, numeric, and identifier columns such as `id`, `escuela`, `dominio`, `utilidad`, `es_sanacion`, `tipo_hechizo`, `ranuras_hechizo`, `recurso_tipo`, `coste_recurso`, `acciones`, `ataque_oportunidad`, `canalizable`, `turnos`, `enfriamiento`, `atributo`, `talento`, `tipo`, `ranuras`, `duracion_turnos`, `recurso`, `polaridad`, `niveles_max`, `tipo_escala`, `personaje`, `acciones_coste`, `accion_tipo`, `enfriamiento_valor`, `enfriamiento_unidad`): full-string case- and accent-insensitive match (`^{body}$`). Prevents `"1"` from matching `"10"`, `"11"`, or `"12"`, and prevents short labels from matching substrings.
  2. **`multivalue_token`** (`etiquetas` delimited by `|`, `incompatible_ids` and `iconos_trp3` delimited by `;`): match against whole token boundaries (`(^|\|)token(\||$)` or `(^|;)token(;|$)`) or the pre-parsed array fields already ingested in MongoDB (`etiquetas_list`, `incompatible_ids_list`, `iconos_trp3_list`) with case-/accent-insensitive equality.
  3. **`free_text`** (`nombre`, `efecto`, `descripcion`, `descripcion_base`, `activacion`, `preparacion`, `salvacion`, `incompatibilidades`, `image_url`, `trazado_tipo_1..4`, `escalado_tipo_1..4`): substring accent-/case-insensitive match.
- **Rationale**: Fixes the root cause of US5 false positives while keeping MongoDB (`$regex` / array match) and `Fake*` in-memory test doubles 100% consistent.
- **Alternatives considered**: Keeping word-boundary regex only on `escuela` fails on numeric prefixes, booleans, and delimited tokens (`|`, `;`).

## Decision 4: Canonical `snake_case` Magic School Convergence & Per-Catalog Validation (`spells` vs. `runes`)

- **Decision**:
  - Update `CATEGORIA_ESCUELA_LABELS` in `csv_catalog_store.py` and `_MAGIC_SCHOOL_ALIASES` / `_MAGIC_SCHOOL_SLUG_ALIASES` in `csv_mongo_tool.py` (and `_ESCUELA_DISPLAY_LABELS` in `spell_formatter.py`) so canonical target values match the corpus `snake_case` labels: `luz_sagrada` (instead of `luz`), `sombras` (instead of `sombra`), `arcano`, `chi`, `elemental`, `elune`, `naturaleza`, `nigromancia`, `vil`, and for `runes` also `agua`, `aire`, `fuego`, `tierra`.
  - Generalize school/domain validation in `MongoCsvTool` to be collection-aware:
    - **`spells`**: validate `escuela` against distinct values of `spells.escuela` (9 values).
    - **`runes`**: validate `escuela` against distinct values of `runes.escuela` (12 values including `agua`, `aire`, `fuego`, `tierra`) and `dominio` against distinct values of `runes.dominio` (9 values aligned 1:1 with `spells.escuela`).
    - When `collection == "runes"` and caller passes `escuela: "elemental"`, fail closed with `error="unregistered_magic_type"` and a Spanish hint clarifying that `elemental` belongs to the `dominio` field (not `escuela`).
- **Rationale**: Prevents rejecting valid elemental runes (`agua`, `aire`, `fuego`, `tierra`) while strictly enforcing the schema clarification for `runes.escuela` vs. `runes.dominio`.
- **Alternatives considered**: Silently rewriting `escuela: "elemental"` to `dominio: "elemental"` was explicitly rejected in the 2026-12-25 clarification.

## Decision 5: Superseded Catalog Exclusion (`magic_runes` / `catalogo_runas_magicas`)

- **Decision**: Define `SUPERSEDED_CATALOG_IDS = frozenset({"magic_runes", "catalogo_runas_magicas"})` (extending existing `SUPERSEDED_RUNE_DOC_IDS`). Exclude any matching records from `list_collections()`, `resolve_collection_metadata()`, `build_catalog_summary_text()`, `query_csv_collection`, and `count_catalog_stats`. Direct queries targeting `magic_runes` or `catalogo_runas_magicas` return `error="collection_not_found"` with active `available_collections`.
- **Rationale**: Ensures leftover MongoDB metadata or legacy caller names never surface superseded rune data; only `runes` is active.
- **Alternatives considered**: Aliasing `magic_runes` → `runes` was explicitly rejected in the 2026-12-25 clarification.

## Decision 6: Draft Catalog Transparency (`heroics-examples.csv` / `heroics_examples`)

- **Decision**:
  - Keep `include_draft: bool = False` as the default across `query_collection`, `aggregate_collection`, `query_csv_collection`, and `count_catalog_stats`.
  - Add optional `include_draft: bool = False` parameter to `query_csv_collection` and `count_catalog_stats` tool schemas.
  - When a catalog's metadata has `status == "draft"` (e.g., `heroics_examples` / `heroics-examples.csv`) and `include_draft` is `False`, return `0` rows / `total_count=0` with `catalog_status="draft"` and an explicit Spanish notice (`"El catálogo 'heroics_examples' está en estado 'draft' (borrador). No se devuelven registros activos a menos que se solicite explícitamente include_draft=true."`).
  - Keep `draft` catalogs visibly annotated (or excluded from active counts) in `build_catalog_summary_text()` so the planner knows they exist in draft status rather than hallucinating them as missing.
- **Rationale**: Directly fulfills the 2026-12-25 clarification and SC-008 without contaminating active statistics.
- **Alternatives considered**: Returning draft rows labeled as draft by default was explicitly rejected in clarification.
