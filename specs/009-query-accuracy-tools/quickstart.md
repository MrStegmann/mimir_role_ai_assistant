# Quickstart Validation Guide: Query Accuracy Tools (`009-query-accuracy-tools`)

**Date**: 2026-12-25 | **Spec**: [spec.md](spec.md) | **Contracts**: [contracts/tools-contracts.md](contracts/tools-contracts.md)

## Prerequisites

- Python environment managed with `uv` inside `agent/`.
- For live checks only: running Ollama (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`), MongoDB (`MONGO_URI`, `MONGODB_AGENT_DB`), and Qdrant (`QDRANT_URI`) configured in `.env`.
- `docs/manual/*.csv` and `docs/manual/_manifest.csv_meta.yaml` are treated as the read-only canonical source of truth.

## 1. Run Targeted Offline Unit & Regression Tests

From `agent/`:

```powershell
uv run pytest tests/unit/test_rules_search_tool.py tests/unit/test_catalog_info_tool.py tests/unit/test_math_tool.py tests/unit/test_csv_mongo_tool.py tests/unit/test_chunkers_csv.py -v
```

### Expected Outcomes

1. **Features 1–4 (`search_rules_manual`, `list_manual_sources`, `math_eval`, `count_catalog_stats`)**:
   - `RulesSearchTool` validates filters, honors `top_k` (`1..20`), and retries once only when `filter_source="inferred"`.
   - `CatalogInfoTool` groups `narrative_documents` vs. `tabular_catalogs` with `VERSION_RE` / `"no especificada"`, zero paths, and `llm_invoked=False`.
   - `MathTool` enforces `200` chars, `|exp| <= 100`, `<= 1000d10000`, returns plain Spanish steps with zero LaTeX, and rejects unsafe inputs.
   - `count_catalog_stats` returns exact totals, grouped breakdowns (preserving `"(sin especificar)"` for empty `niveles_max`), and deduplicated `distinct_values`.

2. **US5 — Canonical CSV Normalization & False-Positive Prevention**:
   - **No legacy headers**: tool prompts and schemas contain zero active references to `Tipo de hechizo`, `Maná`, or `Ranuras de hechizo` (SC-005).
   - **Strict rejection**: passing `Tipo de hechizo`, `Maná`, or `Ranuras de hechizo` in `filters` returns `error="invalid_column"` in both `query_csv_collection` and `count_catalog_stats`.
   - **Exact normalized matching**: `coste_recurso="1"` does **not** match `10`, `11`, or `12`; `es_sanacion="true"`, `tipo="activa"`, `tipo="trampa"`, `dominio="elemental"`, `escuela="luz_sagrada"`, `escuela="sombras"`, `recurso="mana"`, `polaridad="negativo"` return exact matches only (SC-006).
   - **Canonical alias convergence**: `"luz"`/`"luz sagrada"` → `luz_sagrada`, `"sombra"`/`"sombras"` → `sombras`, `"magia arcana"` → `arcano`, `"magia vil"` → `vil`.
   - **Multivalue token matching**: filtering `etiquetas` (`|`), `incompatible_ids` (`;`), or `iconos_trp3` (`;`) matches whole tokens only.
   - **Per-catalog `spells` vs. `runes`**: `runes` accepts `agua`, `aire`, `fuego`, `tierra` on `escuela` and `elemental` on `dominio`; passing `escuela="elemental"` on `runes` fails closed with `error="unregistered_magic_type"` and a hint mentioning `dominio` (SC-007).
   - **Superseded exclusion**: querying `magic_runes` or `catalogo_runas_magicas` returns `error="collection_not_found"`, and neither appears in `list_csv_collections` or wildcard searches.
   - **Draft handling**: querying `heroics_examples` with default `include_draft=false` returns `0` rows and `catalog_status="draft"` with an explicit draft notice; passing `include_draft=true` returns the draft rows (SC-008).
   - **Canonical power sort**: `spells` sorts by `tipo_hechizo` (`truco < rapido < basico < potente < cataclismo`), `coste_recurso`, `ranuras_hechizo`.

## 2. Run Related `rules_rag` & Workflow Regressions

From `agent/`:

```powershell
uv run pytest tests/unit/test_rules_rag_retrieval.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_langgraph_flow.py -v
```

### Expected Outcome
- All existing tests pass cleanly.

## 3. Manual Smoke Check Against Live Stack (Optional)

1. Query `runes` with `escuela="fuego"` and `dominio="elemental"` → returns matching runes without `unregistered_magic_type`.
2. Query `runes` with `escuela="elemental"` → returns `unregistered_magic_type` hinting at `dominio`.
3. Query `spells` with `coste_recurso="1"` → verifies no `10`/`11`/`12` rows leak into results.
4. Query `heroics_examples` without `include_draft` → verifies `0` rows and explicit `draft` status message.
5. Query `magic_runes` → verifies `collection_not_found`.
