# Implementation Plan: Query Accuracy Tools (`query_accuracy_tools`)

**Branch**: `009-query-accuracy-tools` | **Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/009-query-accuracy-tools/spec.md`

## Summary

Deliver and reconcile four deterministic query accuracy tools inside `api-agent` (`dmai_agent`) together with canonical CSV schema alignment and false-positive prevention grounded in the 2026-12-25 `docs/manual/_manifest.csv_meta.yaml` corpus:

1. **`search_rules_manual`** (P1, implemented): Filtered hybrid search over `HybridRetriever` validating `tipo`/`categoria`/`doc_id` and `top_k` (`1..20`, timeout `15.0s`), with single unfiltered fallback retry for `filter_source="inferred"` only.
2. **`list_manual_sources`** (P1, implemented): Deterministic public catalog from MongoDB `DocumentRegistry` grouped by `narrative_documents` (`md|txt`) vs. `tabular_catalogs` (`csv`), projecting only `ManualSourceEntry(doc_id, file_type, status, chunk_count, version)` (`extra="forbid"`, zero paths, `llm_invoked=False`).
3. **`math_eval`** (P1, implemented): Safe AST arithmetic/comparison evaluator (`MAX_EXPRESSION_LENGTH=200`, `MAX_EXPONENT_ABS=100`, `MAX_DICE_COUNT=1000`, `MAX_DICE_SIDES=10000`) with closed function allowlist and plain-text Spanish steps (zero LaTeX), wired into `rules_rag` `generate_draft` via native tool calling.
4. **`count_catalog_stats`** (P2, implemented — needs US5 delta): Exact total counts, allowlisted `group_by_column` aggregations, and distinct values over MongoDB CSV collections via `CsvCatalogStore` and `MongoCsvTool`.
5. **Canonical CSV Normalization & False-Positive Prevention** (P1, **pending implementation** — US5, FR-005..FR-012):
   - Align `CsvCatalogStore`, `MongoCsvTool`, and `spell_formatter` exclusively to the 6 canonical CSV schemas (`spells`, `skills`, `runes`, `rasgos`, `heroics_examples`).
   - Reject legacy column names (`Tipo de hechizo`, `Maná`, `Ranuras de hechizo`) strictly with `invalid_column` (case-/accent-insensitive canonical headers only).
   - Converge magic school aliases to canonical `snake_case` corpus values (`luz_sagrada`, `sombras`, etc.).
   - Enforce exact normalized matching on categorical, boolean, and numeric columns (eliminating `"1"` matching `"10..12"`).
   - Enforce token-level matching on delimited multivalue columns (`etiquetas` with `|`, `incompatible_ids` and `iconos_trp3` with `;`).
   - Validate magic schools/domains per target collection (`spells.escuela` [9], `runes.escuela` [12], `runes.dominio` [9]); reject `escuela: "elemental"` on `runes` with `unregistered_magic_type` and a hint pointing to `dominio`.
   - Exclude superseded `magic_runes` / `catalogo_runas_magicas` everywhere (`collection_not_found` on direct query).
   - Exclude `draft` catalog `heroics-examples.csv` (`heroics_examples`) by default with explicit `draft` status notice (`0` rows unless `include_draft=true`).

## Technical Context

**Language/Version**: Python 3.11+ (managed with `uv`)

**Primary Dependencies**: FastAPI, LangGraph, Pydantic v2, `pydantic-settings`, `motor` / `pymongo`, `qdrant-client`, `httpx`, `loguru`, `PyYAML`, stdlib `ast` & `math`

**Storage**:
- MongoDB (`MONGO_URI`, `MONGODB_AGENT_DB` = `dmai_agent`): existing collections `documents`, `csv_catalog_metadata`, `spells`, `rasgos`, `skills`, `runes`, `heroics_examples` (no new collections or schema migrations; assumes MongoDB collections match current `docs/manual/*.csv` and `_manifest.csv_meta.yaml`).
- Qdrant (`QDRANT_URI`, `QDRANT_API` optional): existing collection with `doc_id`, `tipo`, `categoria` payload indices (no reindexing required).

**Testing**: `pytest` + `pytest-asyncio` (unit tests with `Fake*` in-memory doubles + regression tests for all canonical CSV filters, aliases, draft handling, and superseded catalog exclusion)

**Target Platform**: Linux/Windows server (`api-agent` service, Docker Compose compatible)

**Project Type**: Backend API service (`agent/src/dmai_agent/`)

**Performance Goals**:
- `list_manual_sources`: `< 1 s` (`llm_invoked=False`)
- `count_catalog_stats`: `< 1.5 s` (deterministic tool execution)
- Zero regressions on existing unit suites for Features 1–4

**Constraints**:
- Do **not** alter CSV data files in `docs/manual/` or `_manifest.csv_meta.yaml`
- Zero arbitrary code execution in `math_eval` (`len <= 200`, `abs(exp) <= 100`, `dice <= 1000d10000`)
- Zero LaTeX delimiters in player-facing math responses
- Zero local paths, filenames, or credentials exposed by tools
- Strict fail-closed validation on legacy column names (`invalid_column`), unregistered magic types (`unregistered_magic_type`), and superseded collections (`collection_not_found`)
- Exact compatibility with both real Motor collections (MongoDB regex/aggregation) and `Fake*` test doubles (Python filter/aggregation fallback)

**Scale/Scope**: 6 canonical CSV files (`spells`: 462, `skills`: 136, `runes`: 131, `rasgos_positivos`: 29, `rasgos_negativos`: 41, `heroics-examples`: 17 [draft]), 4 tools inside `api-agent`, uniform player role.

## Constitution Check

*GATE: Evaluated before Phase 0 research and re-evaluated post-Phase 1 design.*

| Principle | Status | Verification |
| :--- | :---: | :--- |
| **I. Flujo Unificado en `api-agent`, RAG Obligatorio y Fidelidad sin Invención** | PASS | All tools and CSV normalization live strictly inside `api-agent` (`dmai_agent/tools/` & `persistence/`). Exact matching, strict alias convergence, and draft/superseded separation eliminate fabricated/mismatched results. |
| **II. Rol Único de Jugador y Aislamiento de Accesos** | PASS | No admin/Master paths added. `list_manual_sources` omits internal paths and error messages. |
| **III. Backoffice Ligero y Autenticación Persistida en MongoDB** | PASS | No Backoffice or auth changes required. |
| **IV. Inferencia Local con Ollama (Cero Hardcoding), Gestión de Contexto (~8k) y Persistencia Unificada por URI** | PASS | Zero hardcoded URLs/models. Uses `MONGO_URI` / `MONGODB_AGENT_DB` (`dmai_agent`) and `QDRANT_URI` via existing clients. No TinyDB. |
| **V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable** | PASS | Strict Pydantic v2 models (`extra="forbid"`). No credentials or private URIs in specs/plans. Comprehensive `pytest` + `pytest-asyncio` regression plan covering SC-001..SC-008. |

**Post-Design Re-Check**: All 5 principles remain **PASS** with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/009-query-accuracy-tools/
├── spec.md                    # Updated feature specification (2026-12-25)
├── plan.md                    # This file (reconciled for US5)
├── research.md                # Phase 0 architectural & normalization decisions
├── data-model.md              # Phase 1 Pydantic entities & CanonicalCatalogSchema
├── quickstart.md              # Phase 1 validation guide
└── contracts/
    └── tools-contracts.md     # Phase 1 tool schemas, canonical rules & error contracts
```

### Source Code (repository root)

```text
agent/src/dmai_agent/
├── tools/
│   ├── rules_search_tool.py   # EXISTS — Feature 1: search_rules_manual
│   ├── catalog_info_tool.py   # EXISTS — Feature 2: list_manual_sources
│   ├── math_tool.py           # EXISTS — Feature 3: math_eval
│   └── csv_mongo_tool.py      # UPDATE — Canonical prompts/schemas, strict invalid_column,
│                              #          per-catalog spells/runes validation, elemental->dominio hint,
│                              #          include_draft & draft notice, superseded exclusion
├── persistence/
│   └── csv_catalog_store.py   # UPDATE — CanonicalCatalogSchema registry, exact match modes
│                              #          (exact / multivalue_token / free_text), snake_case aliases,
│                              #          canonical sort columns, exclude superseded collections,
│                              #          draft-aware list/resolve/query/aggregate
└── graph/
    └── spell_formatter.py     # UPDATE — Converge _ESCUELA_DISPLAY_LABELS to canonical
                               #          luz_sagrada / sombras & prefer canonical headers

agent/tests/unit/
├── test_rules_search_tool.py  # EXISTS — Verify passing
├── test_catalog_info_tool.py  # EXISTS — Verify passing
├── test_math_tool.py          # EXISTS — Verify passing
├── test_csv_mongo_tool.py     # UPDATE — Add US5 regressions (exact numeric/bool/cat, tokens,
│                              #          legacy column rejection, runes elemental->dominio hint,
│                              #          magic_runes exclusion, heroics draft notice)
└── test_chunkers_csv.py       # UPDATE — Verify canonical catalog/header assumptions if affected
```

**Structure Decision**: Reuse the existing `agent/src/dmai_agent/` module layout with zero new services, zero new MongoDB collections, and zero modifications to `docs/manual/*.csv`.

## Complexity Tracking

No Constitution violations require justification.
