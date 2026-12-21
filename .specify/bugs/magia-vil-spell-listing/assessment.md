# Bug Assessment: Spell Listing Failure for Magia Vil & Systemic Spell Catalog Audit

- **Slug**: magia-vil-spell-listing
- **Created**: 2026-12-21
- **Source**: pasted text (bug report + trace)
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

> No se listan los hechizos de magia vil.

Trace excerpts:
- `2026-12-21 12:18:07.825` — `rules_rag` (`subgraph.py:676`): `queries_used=["Listame el top 5 de hechizos de magia vil más poderosos"]`, `decision="llm_generated"`, `retrieval_scores=[0.833333, 0.833333]`, `merged_count=6`, `evidence_count=6`, `deterministic_spell_formatted=true`, `llm_invoked=false`, `generation_ms=15046.74`, `latency_ms=15612.38`.
- `2026-12-21 12:19:03.811` — `retriever.py:133`: `evaluated_scores=[0.566667, 0.5, 0.4, 0.375, 0.333333]`, `returned_count=2`.
- `2026-12-21 12:19:17.676` — `csv_mongo_tool.py:530`: `MongoCsvTool executed`, `tool_name="query_csv_collection"`, `rows_returned=5`.

Additional scope requested by user:
- Treat spell inspection/listing as a systemic pipeline failure; audit best practices, defects, and improvements.
- If a requested magic category/school (e.g., `VIL`, `CHI`, `Naturaleza`, or any close variation / unknown school) is not registered, return the deterministic response: `"Ese tipo de magia no está registrada."`
- The LLM must be able to accurately choose which spells to search without brittle hardcoded school lists.

## Symptom

When a user asks to list the top 5 most powerful Magia Vil spells (`"Listame el top 5 de hechizos de magia vil más poderosos"`), Magia Vil spells from `docs/manual/hechizos_vil.csv` are not properly listed. Instead, `hechizos_vil.csv` is misclassified under `categoria="chi"` / `Escuela="Chi"` at ingestion time, and any unknown or unmapped magic school falls through to an unfiltered query that silently returns top spells from other schools formatted as a valid Markdown table.

## Reproduction

1. Run ingestion on `docs/manual/` including `hechizos_vil.csv` (50 rows, `Tipo="Vil"`) and `gu_a_oficial_para_usuarios_de_magia_vil_v1_0.md`.
2. Observe `infer_tipo("hechizos_vil", row=sample_row)` and `infer_categoria("hechizos_vil", row=sample_row)` return:
   - `tipo=hechizo`
   - `categoria=chi` (verified via Python)
   - `gu_a_oficial_para_usuarios_de_magia_vil_v1_0`: `tipo=clase`, `categoria=general` (verified via Python).
3. In MongoDB `spells`, `hechizos_vil.csv` rows receive `Escuela: "Chi"` instead of `"Magia Vil"` (via `_CATEGORIA_ESCUELA_LABELS.get("chi", "chi")`).
4. Query `"Listame el top 5 de hechizos de magia vil más poderosos"`.
   - LLM tool planner receives only column names (`spells (N filas) | Columnas: ...`) with no list of valid `Escuela` values and a prompt omitting Magia Vil.
   - Any filter for `{"Escuela": "Magia Vil"}` or `{"Escuela": "Vil"}` returns 0 rows.
   - `_deterministic_spell_fallback()` fails to find `"vil"` in its hardcoded `school_map`, leaves `school_filter=None`, and returns top spells across all schools.
   - `subgraph.py` caps the merged result at `total_k=6`, and `spell_formatter.py` formats those rows deterministically as if they answered the Magia Vil query.
5. Note on the trace: `[NEEDS CLARIFICATION: Exact arguments passed to query_csv_collection at 12:18/12:19 and the exact response text returned to Discord are not logged in the trace.]`

## Suspected Code Paths

### 1. Classification & Controlled Vocabulary (Data Poisoning at Ingest)
- `agent/src/dmai_agent/rag/schemas.py:34-78` — `CategoriaDominio` and `VALID_CATEGORIAS` hardcode only 8 magic schools (`magia_arcana`, `luz_sagrada`, `naturaleza`, `sombras`, `nigromancia`, `elune`, `chi`, `elemental`); `magia_vil` is missing.
- `agent/src/dmai_agent/rag/metadata.py:17-102` — `DOC_TIPO_MAP` and `DOC_CATEGORIA_MAP` omit `hechizos_vil` and `gu_a_oficial_para_usuarios_de_magia_vil_v1_0`.
- `agent/src/dmai_agent/rag/metadata.py:146-180` — `infer_categoria()` uses **raw substring matching** (`any(kw in probe for kw in keywords)`). The keyword `"chi"` matches inside `"he**chi**zos"` (and could also match `"ar**chi**vo"`, `"**chi**spa"`, etc.), so **any** new spell file named `hechizos_*.csv` not explicitly listed in `DOC_CATEGORIA_MAP` is silently misclassified as `"chi"`.
- `agent/src/dmai_agent/rag/metadata.py:151-152` — Concatenating row values of only the first row into `probe` can also trigger false-positive categories (e.g., `"estado"` → `estados_heridas`, `"invocacion"` → `mascotas_invocaciones`).

### 2. MongoDB Catalog Import & Query Layer
- `agent/src/dmai_agent/persistence/csv_catalog_store.py:27-36` — `_CATEGORIA_ESCUELA_LABELS` hardcodes only 8 schools; missing `magia_vil`.
- `agent/src/dmai_agent/persistence/csv_catalog_store.py:272-279` — `import_csv_text()` populates `row["Escuela"]` solely from `_CATEGORIA_ESCUELA_LABELS.get(categoria, categoria)` when the CSV lacks an `Escuela` column, persisting the wrong school (`"Chi"`) for all 50 rows of `hechizos_vil.csv`.
- `agent/src/dmai_agent/persistence/csv_catalog_store.py:121-130` — `build_accent_insensitive_regex()` generates unanchored substring regexes (risk of short-term collisions like `"chi"` or `"vil"`).
- `agent/src/dmai_agent/persistence/csv_catalog_store.py:424-456` — `resolve_collection_metadata()` falls back to loose bidirectional substring matching (`normalized_hint in cname or cname in normalized_hint`).
- `agent/src/dmai_agent/persistence/csv_catalog_store.py:521-528` — `query_collection()` returns `[]` without signaling whether the filtered `Escuela` value exists in the catalog at all.

### 3. LLM Tool Planning & Deterministic Fallback
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:37-40, 51` — `CSV_TOOL_PLANNER_SYSTEM_PROMPT` and `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT` hardcode only 8 schools and omit Magia Vil.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:65-78` — `_SEARCH_STOPWORDS` omits `vil`, `viles`, `magia`.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:488-499` — `build_catalog_summary_text()` gives the LLM only collection names, row counts, and column names; it does **not** expose the distinct `Escuela` / `Tipo` values actually stored in MongoDB `spells`.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:525-530` — `MongoCsvTool executed` log omits sanitized tool `arguments` (collection, filters, sort_by, limit) and whether the deterministic fallback ran.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:618-646` — `_deterministic_spell_fallback()` uses a 4th hardcoded `school_map` (missing Magia Vil). Worse, when a user names an unknown or unmapped magic type, `school_filter` stays `None` and the fallback **silently returns top spells from all other schools** (`score=0.55`).

### 4. Formatting, Routing & Messages
- `agent/src/dmai_agent/graph/rules_rag/messages.py:1-23` — Missing fixed message constant for unregistered magic types (`"Ese tipo de magia no está registrada."`).
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:92, 285-305` — `total_k=6` truncates list queries asking for more than 6 rows (e.g., `"top 10"`). Also no short-circuit path for deterministic `"unregistered_magic_type"` cutoff.
- `agent/src/dmai_agent/graph/spell_formatter.py:13-16` — `_SPELL_LIST_HINT_RE` misses `listame` (only matches exact `\blista\b`) and `top \d+` (relies on other words like `poderosos` to trigger list mode).
- `agent/src/dmai_agent/graph/spell_formatter.py:159-177` — `format_spell_list()` omits the `Escuela` column in the rendered Markdown table, making misclassified/wrong-school results harder for users and testers to spot.

### 5. Manual CSV Corpus Audit (All 10 Spell CSVs)
| File | Rows | `doc_id` | `infer_tipo` | `infer_categoria` | `Tipo` values | Resource | Notes |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| `arcane_spells.csv` | 100 | `arcane_spells` | `hechizo` | `magia_arcana` | `Abjuración`, `Adivinación`, `Conjuración`, `Encantamiento`, `Ilusión`, `Transmutación` | `Maná` | Missing `Utilidad` column |
| `elemental_spells.csv` | 50 | `elemental_spells` | `hechizo` | `elemental` | `Elemental` | `Espíritu` | OK |
| `grimorio_de_hechizos_de_elune.csv` | 40 | `grimorio_de_hechizos_de_elune` | `hechizo` | `elune` | `Fe (Elune)` | `Espíritu` | Covered by `DUPLICATE_SPELL_DOC_IDS` |
| `hechizos_de_chi.csv` | 40 | `hechizos_de_chi` | `hechizo` | `chi` | `Chi` | `Espíritu` | OK |
| `hechizos_de_elune.csv` | 40 | `hechizos_de_elune` | `hechizo` | `elune` | `Fe (Elune)` | `Espíritu` | OK |
| `hechizos_de_nigromancia.csv` | 34 | `hechizos_de_nigromancia` | `hechizo` | `nigromancia` | `Nigromancia` | `Maná` | OK |
| `hechizos_vil.csv` | 50 | `hechizos_vil` | `hechizo` | **`chi` (BUG)** | `Vil` | `Maná` | Misclassified due to `"chi"` in `"hechizos"` |
| `holy_light_spells.csv` | 50 | `holy_light_spells` | `hechizo` | `luz_sagrada` | `Fe (Luz)` | `Espíritu` | OK |
| `nature_spells.csv` | 50 | `nature_spells` | `hechizo` | `naturaleza` | `Naturaleza` | `Maná` | OK |
| `shadow_spells.csv` | 48 | `shadow_spells` | `hechizo` | `sombras` | `Sombras` | `Maná` | OK |

## Root Cause Hypothesis

**Confidence: high.** The failure is caused by a systemic combination of (1) **substring-based classification** in `metadata.py:infer_categoria()` where `"chi"` matches inside `"hechizos"`, silently poisoning every row of `hechizos_vil.csv` as `Escuela="Chi"` in MongoDB; (2) **four duplicated, hardcoded school registries** across `schemas.py`, `metadata.py`, `csv_catalog_store.py`, and `csv_mongo_tool.py` that drift whenever a new spell school is added; (3) **lack of live catalog schema/values in the LLM tool prompt** (`build_catalog_summary_text()` never lists the registered `Escuela`/`Tipo` values in MongoDB `spells`); and (4) **permissive fallback behavior** in `_deterministic_spell_fallback()` that executes an unfiltered `spells` query when a school is unrecognized instead of returning a deterministic `"Ese tipo de magia no está registrada."` response.

## Proposed Remediation

**Preferred (Single Source of Truth + Dynamic Discovery + Fail-Closed Magic Type Validation)**:

1. **Fix classification & eliminate substring collisions (`schemas.py`, `metadata.py`)**:
   - Add `"magia_vil"` to `CategoriaDominio` and `VALID_CATEGORIAS`.
   - Register `"hechizos_vil"` and `"gu_a_oficial_para_usuarios_de_magia_vil_v1_0"` in `DOC_TIPO_MAP` and `DOC_CATEGORIA_MAP`.
   - Replace raw substring checks (`kw in probe`) in `infer_categoria()` with **word/token-boundary regexes** (`\b...\b`) and prioritize `doc_id` / heading matching over noisy single-row text. (This prevents `"chi"` from ever matching `"hechizos"`, `"archivo"`, or `"chispa"`.)
   - Add a `magia_vil` keyword rule (`("vil", "magia_vil", "magia vil", "fuego vil", "fel", "brujo")`).

2. **Centralize the spell school registry & expose live values from MongoDB (`csv_catalog_store.py`)**:
   - Add `"magia_vil": "Magia Vil"` to `_CATEGORIA_ESCUELA_LABELS` (and prefer deriving a canonical label map shared across modules, or importing it in one place).
   - Add a cached/async helper on `CsvCatalogStore`, e.g. `list_distinct_values(collection_name, field="Escuela")` (plus `Tipo` / `Tipo de hechizo`), so the tool layer always reads the **actual registered schools** from MongoDB rather than a hardcoded prompt list.
   - Make `import_csv_text()` prefer an explicit `Escuela` column if present, otherwise use the fixed `infer_categoria()` mapping. Consider warning when a spell CSV falls back to `"general"` or an unexpected category.
   - Require re-ingestion of `hechizos_vil.csv` (and `gu_a_oficial_para_usuarios_de_magia_vil_v1_0.md`) so existing MongoDB/Qdrant data is corrected.

3. **Make the LLM dynamically aware of registered schools & enforce fail-closed unknown magic type handling (`csv_mongo_tool.py`, `messages.py`, `subgraph.py`)**:
   - Add `UNREGISTERED_MAGIC_TYPE_MESSAGE = "Ese tipo de magia no está registrada."` in `messages.py`.
   - In `build_catalog_summary_text()`, append the live registered `Escuela` (and `Tipo`) values for `spells` from MongoDB, and update `CSV_TOOL_PLANNER_SYSTEM_PROMPT` / `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT` to instruct the LLM to filter using those exact values (and never omit the `Escuela` filter when the user asks for a specific school).
   - Add a deterministic school-resolution check (matching user query magic-type phrases and LLM `filters["Escuela"]` values against the live distinct `Escuela` / `Tipo` values + normalized aliases such as `"vil"` ↔ `"Magia Vil"`, `"arcano"` ↔ `"Magia Arcana"`, `"luz"` ↔ `"Luz Sagrada"`, `"sombra"`/`"sombras"` ↔ `"Sombras"`, `"chi"` ↔ `"Chi"`, `"elune"` ↔ `"Elune"`, `"elemental"` ↔ `"Elemental"`, `"naturaleza"` ↔ `"Naturaleza"`, `"nigromancia"` ↔ `"Nigromancia"`).
   - **Never** fall back to an unfiltered `spells` query when the user requested a specific magic category/school that is not registered (or whose filter yields no registered school match). Instead, return a typed signal (e.g., `unregistered_magic_type`) so `RulesRAGSubgraph` returns `UNREGISTERED_MAGIC_TYPE_MESSAGE` deterministically (`"Ese tipo de magia no está registrada."`) with `llm_invoked=False`.
   - Ensure the tool uses word boundaries (or exact normalized equality) when filtering `Escuela`, so short school names like `"Chi"` or `"Vil"` never accidentally match unrelated text.

4. **Formatting, Limits & Observability (`spell_formatter.py`, `subgraph.py`, `csv_mongo_tool.py`)**:
   - Expand `_SPELL_LIST_HINT_RE` to include `listame|listado|listarme|top\s+\d+`.
   - Include `Escuela` in `format_spell_list()` output table (e.g., `| Hechizo | Escuela | Tipo | Categoría | Coste | Utilidad |`) when available, so users immediately see the school.
   - Honor explicit numeric limits like `"top 5"` / `"top 10"` cleanly (without exceeding a safe upper cap).
   - Log sanitized `arguments` (`collection`, `filters`, `sort_by`, `limit`) and `fallback_used` in `MongoCsvTool executed`.

**Alternatives**:
- *Static hardcoded registry only (just add `magia_vil` to all 4 files)*: Quick patch, but guarantees the same silent failure on the next spell CSV added to `docs/manual/` and does not satisfy the deterministic `"Ese tipo de magia no está registrada."` requirement for unknown/removed categories.
- *LLM-only classification of unknown magic types*: Unreliable on small local models and violates the deterministic cutoff requirement.

**Files likely to change**:
- `agent/src/dmai_agent/rag/schemas.py`
- `agent/src/dmai_agent/rag/metadata.py`
- `agent/src/dmai_agent/persistence/csv_catalog_store.py`
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/src/dmai_agent/graph/rules_rag/messages.py`
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py`
- `agent/src/dmai_agent/graph/spell_formatter.py`

**Tests to add or update**:
- Metadata classification test covering **every** spell CSV in `docs/manual/*.csv` asserting `infer_tipo == "hechizo"` and expected `infer_categoria` (specifically verifying `hechizos_vil.csv` → `magia_vil`, NOT `chi`, and a synthetic `hechizos_de_sangre.csv` does NOT collide with `chi`).
- `CsvCatalogStore` tests for `list_distinct_values("spells", "Escuela")`, `hechizos_vil.csv` import labeling `Escuela="Magia Vil"`, and exact/boundary matching on `Escuela`.
- `MongoCsvTool` tests for:
  - `build_catalog_summary_text()` exposing registered `Escuela` values.
  - Listing `"top 5 de hechizos de magia vil más poderosos"` returning only `Magia Vil` spells sorted by power tier + `Maná`.
  - Requesting an unregistered magic type (e.g., `"hechizos de magia de sangre"`, `"hechizos de cronomancia"`, or `"hechizos de vil"` when `Magia Vil` is absent from MongoDB) returning the unregistered signal instead of unfiltered spells.
- `RulesRAGSubgraph` end-to-end test verifying the deterministic response `"Ese tipo de magia no está registrada."` with `llm_invoked=False` when the magic category is not registered.
- `spell_formatter` tests for `listame` / `top 5` detection and `Escuela` column rendering.

## Risks & Considerations

- **Data migration / re-ingestion**: Existing MongoDB `spells` documents for `hechizos_vil.csv` currently have `Escuela: "Chi"`, and Qdrant chunks for `gu_a_oficial_para_usuarios_de_magia_vil_v1_0.md` have `categoria: "general"`. Re-running ingestion is required after the code fix.
- **False positives on `"unregistered_magic_type"` detection**: Phrases like `"hechizos de ataque"`, `"hechizos de área"`, `"hechizos de daño"`, `"hechizos de curación"`, `"hechizos de nivel 1"`, or `"hechizos de combate"` must NOT be mistaken for an unregistered magic school. The detection must distinguish **functional descriptors/utilidad/tier** from **magic school names**.
- **Case & accent/alias normalization**: Queries may write `"magia vil"`, `"vil"`, `"fuego vil"`, `"luz"`, `"luz sagrada"`, `"fe (elune)"`, `"sombra"`, `"sombras"`, `"arcano"`, `"arcanos"`, etc. Alias normalization must remain exact against registered schools without silently accepting nonexistent schools.
- **Performance**: `list_distinct_values()` on MongoDB `spells` (~472 rows) is fast via `distinct("Escuela")`, and should degrade gracefully if called on lightweight in-memory test fakes that don't implement `distinct()`.

## Open Questions

- [NEEDS CLARIFICATION: Should `arcane_spells.csv` remain without a `Utilidad` column, or should it be backfilled separately as a corpus hygiene task?]
- [NEEDS CLARIFICATION: For queries asking for `"top 10"` spells, should `subgraph.py` raise the effective `total_k` cap for deterministic CSV spell lists (e.g., up to 15) while keeping Qdrant context capped at 6?]
- [NEEDS CLARIFICATION: Exact `query_csv_collection` arguments from the original trace at `12:18:07` and `12:19:17` were not logged — fixed by adding sanitized argument logging during remediation.]
