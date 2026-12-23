# Bug Assessment: Spell fields render as "No especificado en el manual" and ranking fails after CSV redesign ingest

- **Slug**: corrupted-spells-after-ingest
- **Created**: 2026-12-22
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: critical

## Report (verbatim or summarized)

> tras realizar la ingesta de los CSV y manuales rediseñados, ahora los hechizos, todos, se han corrompido.

Observed Discord responses from Mimir (all 3 queries return missing metadata for every spell):
- Query 1: `listame el top 5 hechizos más poderosos`
  - Returned: `Afiladura mágica`, `Agostar`, `Aliento de llamas`, `Alterar tamaño`, `Alterar tiempo` — all with `Escuela: Magia Arcana · Tipo: No especificado en el manual · Categoría: No especificado en el manual · Coste: No especificado en el manual`.
- Query 2: `lista 5 hechizos arcanos`
  - Returned: identical 5 arcane spells in alphabetical order, all with `Tipo`, `Categoría`, and `Coste` as `No especificado en el manual`.
- Query 3: `listame 5 hechizos de sombra`
  - Returned: `Abrazo vampírico`, `Alarido psíquico`, `Alivio de las Sombras`, `Amnesia del Vacío`, `Aparición sombría` — all with `Escuela: Sombras · Tipo: No especificado en el manual · Categoría: No especificado en el manual · Coste: No especificado en el manual`.

## Symptom

After ingesting the redesigned spell CSVs, the underlying CSV data is intact, but every spell returned by the agent displays `No especificado en el manual` for `Tipo`, `Categoría`, and `Coste` (and the same mismatch affects single-spell detail fields). Additionally, `top 5 hechizos más poderosos` ignores tier/cost ranking and returns spells in alphabetical order (e.g., `Afiladura mágica`, a `Truco` costing `0` Maná), matching the plain arcane listing. Expected behavior is that all spell attributes (`tipo`, `tipo_hechizo`, `utilidad`, `recurso_tipo` + `coste_recurso`, `ranuras_hechizo`, `acciones`, `ataque_oportunidad`, `canalizable`, `turnos`, `enfriamiento`, `efecto`, `descripcion`) render accurately and power rankings sort by spell tier and resource cost.

## Reproduction

1. Ingest the redesigned CSV files in `docs/manual/` (e.g., `arcane_spells.csv`, `shadow_spells.csv`, `hechizos_vil.csv`, `hechizos_de_chi.csv`, `holy_light_spells.csv`, etc.), which use lowercase snake_case headers:
   `id,nombre,escuela,tipo,utilidad,tipo_hechizo,efecto,ranuras_hechizo,recurso_tipo,coste_recurso,acciones,ataque_oportunidad,canalizable,turnos,enfriamiento,descripcion`.
2. Query the agent with `listame el top 5 hechizos más poderosos`, `lista 5 hechizos arcanos`, or `listame 5 hechizos de sombra`.
3. Observe that only `Nombre` (from the leading positional segment before `|`) and `Escuela` (injected by `CsvCatalogStore.import_csv_text`) are populated, while `Tipo`, `Categoría`, and `Coste` display `No especificado en el manual`, and power sorting fails to rank high-tier spells first.
4. [NEEDS CLARIFICATION: Confirm in live Discord/API that single-spell detail queries (e.g., `Bola de fuego`) exhibit the same `No especificado en el manual` behavior across `Ranuras`, `Coste`, `Acciones`, `Ataque de Oportunidad`, `Canalizable`, `Duración`, `Enfriamiento`, `Efecto Principal`, and `Descripción y Reglas` — expected based on code inspection of `format_single_spell`.]

## Suspected Code Paths

- `agent/src/dmai_agent/graph/spell_formatter.py:61-76` (`parse_csv_result_fields`) — Extracts keys from `doc.text` preserving exact casing (`nombre`, `tipo`, `tipo_hechizo`, `recurso_tipo`, `coste_recurso`, etc.) and only injects `"Nombre"` as a fallback from `parts[0]`.
- `agent/src/dmai_agent/graph/spell_formatter.py:112-116` (`_detect_cost`) — Only checks legacy column labels `("Maná", "Espíritu", "Cordura", "Chi", "Coste")` and does not recognize the redesigned `recurso_tipo` + `coste_recurso` pair.
- `agent/src/dmai_agent/graph/spell_formatter.py:146-210` (`format_single_spell`, `format_spell_list`) — Performs case-sensitive lookups against legacy Title Case Spanish keys (`"Tipo"`, `"Tipo de hechizo"`, `"Categoría"`, `"Utilidad"`, `"Ranuras de hechizo"`, `"Acciones"`, `"Ataque Oportunidad"`, `"Canalizable"`, `"Turnos"`, `"Enfriamiento"`, `"Efecto"`, `"Descripción"`). Every lookup misses on the new lowercase snake_case keys and falls back to `_MISSING` (`"No especificado en el manual"`).
- `agent/src/dmai_agent/persistence/csv_catalog_store.py:112-128` (`pick_power_sort_columns`) — `preferred_keys` only lists legacy names (`"tipo de hechizo"`, `"mana"`, `"espiritu"`, `"cordura"`, `"chi"`, `"ranuras de hechizo"`, `"coste de ranuras"`, `"efecto"`, `"niveles"`), missing `"tipo_hechizo"`, `"coste_recurso"`, and `"ranuras_hechizo"`.
- `agent/src/dmai_agent/persistence/csv_catalog_store.py:392-397` (`import_csv_text`) — Checks `if "Escuela" not in columns:` (case-sensitive). Because the new CSVs use lowercase `"escuela"`, it appends a duplicate `"Escuela"` column populated with `CATEGORIA_ESCUELA_LABELS[categoria]`, which explains why `Escuela` was the sole non-name field still rendering in the bot output.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:45,56` (`CSV_TOOL_PLANNER_SYSTEM_PROMPT`, `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT`) — Instructs the LLM planner to pass legacy sort columns (`"Tipo de hechizo,Maná"` / `"Maná"`) and `{"Escuela": "..."}` filter keys.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:1081` (`_deterministic_spell_fallback_with_status`) — Looks up `name_col` case-insensitively (`c.lower() == "nombre"`), which works, whereas `sort_by` generated from `pick_power_sort_columns` misses `tipo_hechizo` and `coste_recurso`.
- `agent/src/dmai_agent/rag/metadata.py:130` (`infer_tipo`) and `agent/src/dmai_agent/rag/metadata.py:221` (`infer_nivel_rango`) — `infer_tipo` checks `"tipo de hechizo"` / `"ranuras de hechizo"` instead of snake_case equivalents; `infer_nivel_rango` uses case-sensitive Title Case lookups (`"Tipo de hechizo"`, `"Niveles"`, `"Nivel"`, `"Rango"`, `"Tipo"`), causing `nivel_rango` to fall back to `"general"` on redesigned CSVs.
- `agent/src/dmai_agent/rag/chunkers.py:110-115` — Uses case-sensitive `cleaned_row.get("Nombre") or cleaned_row.get("Rasgo") or cleaned_row.get("Personaje")`, causing `primary_label` for Qdrant chunks to fall back to the first column value (`id`, e.g., `spell:arcano:explosion_de_fuego`).

## Root Cause Hypothesis

The redesigned CSVs in `docs/manual/` standardized all spell files (and related catalogs) onto a lowercase `snake_case` schema (`id,nombre,escuela,tipo,utilidad,tipo_hechizo,efecto,ranuras_hechizo,recurso_tipo,coste_recurso,acciones,ataque_oportunidad,canalizable,turnos,enfriamiento,descripcion`), replacing the legacy Title Case Spanish headers and splitting per-resource cost columns (`Maná`, `Espíritu`, `Cordura`, `Chi`) into `recurso_tipo` + `coste_recurso`. Verified in `docs/manual/arcane_spells.csv` lines 78, 96, and 99 (`Afiladura mágica`, `Alterar tiempo`, `Alterar tamaño`), the source CSV data itself is completely intact. However, the runtime formatting, sorting, ingestion, prompt, and metadata layers still perform case-sensitive lookups against the legacy column names. Consequently, `spell_formatter.py` misses every attribute except the positionally extracted `Nombre` and the duplicate `"Escuela"` field injected by `CsvCatalogStore.import_csv_text()`, while `pick_power_sort_columns()` and the LLM planner prompts fail to sort by `tipo_hechizo` / `coste_recurso`. **Confidence: high.**

## Proposed Remediation

**Preferred**: Add schema-agnostic, case/accent-normalized field resolution supporting both the canonical redesigned `snake_case` CSV schema and legacy Title Case headers (for backwards compatibility during migration/tests):
1. In `agent/src/dmai_agent/graph/spell_formatter.py`: normalize parsed keys (e.g., lowercase, strip accents, collapse spaces to underscores) via a helper `_get_field(fields, *aliases)` and update `_detect_cost()` to read `recurso_tipo` + `coste_recurso` first (falling back to legacy `Maná`/`Espíritu`/`Cordura`/`Chi`/`Coste`). Apply this across both `format_single_spell()` and `format_spell_list()`.
2. In `agent/src/dmai_agent/persistence/csv_catalog_store.py`:
   - Update `pick_power_sort_columns()` to include `"tipo_hechizo"`, `"coste_recurso"`, and `"ranuras_hechizo"` ahead of or alongside legacy keys.
   - Make the `"Escuela"` check in `import_csv_text()` case-insensitive (`escuela` vs `Escuela`) so it normalizes/populates the existing column instead of creating a duplicate `"Escuela"` column alongside `"escuela"`. (If `Escuela` display labels like `"Magia Arcana"` vs `"arcano"` are desired, map via `CATEGORIA_ESCUELA_LABELS` without duplicating the column.)
3. In `agent/src/dmai_agent/tools/csv_mongo_tool.py`: update `CSV_TOOL_PLANNER_SYSTEM_PROMPT` and `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT` to reference the actual live column names (`tipo_hechizo`, `coste_recurso`, `escuela`), or instruct the LLM to read the column names from the live catalog summary. Also ensure `sort_by` resolution in `query_collection` handles unmatched legacy aliases gracefully if needed.
4. In `agent/src/dmai_agent/rag/metadata.py`: update `infer_tipo()` to recognize `tipo_hechizo` / `ranuras_hechizo` and make `infer_nivel_rango()` case/accent-insensitive with `tipo_hechizo` included.
5. In `agent/src/dmai_agent/rag/chunkers.py`: make `primary_label` lookup case-insensitive (`nombre`, `rasgo`, `personaje`).
6. Re-ingest CSVs after applying the fix so MongoDB has clean documents without duplicate `"Escuela"` columns and Qdrant chunks have proper `primary_label` / `nivel_rango`.

**Alternatives**:
- *Strict rename back to legacy Title Case headers in CSVs*: Reverts the schema redesign audited in `docs/AUDITORIA_AC_CSV.md` and conflicts with the normalized `snake_case` schema adopted across all other catalogs (skills, traits, runes, heroics). Not recommended.

**Files likely to change**:
- `agent/src/dmai_agent/graph/spell_formatter.py`
- `agent/src/dmai_agent/persistence/csv_catalog_store.py`
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/src/dmai_agent/rag/metadata.py`
- `agent/src/dmai_agent/rag/chunkers.py`
- `agent/tests/unit/test_spell_formatter.py`
- `agent/tests/unit/test_csv_mongo_tool.py`
- `agent/tests/unit/test_chunkers_csv.py`

**Tests to add or update**:
- Unit tests in `test_spell_formatter.py` verifying both `format_single_spell` and `format_spell_list` on the new `snake_case` schema (`recurso_tipo` + `coste_recurso`, `tipo_hechizo`, `ranuras_hechizo`, `ataque_oportunidad`, `canalizable`, `turnos`, `enfriamiento`, `efecto`, `descripcion`, `utilidad`).
- Unit tests in `test_csv_mongo_tool.py` verifying `pick_power_sort_columns` ranks `Cataclismo` / higher `coste_recurso` ahead of `Truco` / `0` on the redesigned schema, and `import_csv_text` does not create a duplicate `Escuela` column when lowercase `escuela` exists.
- Unit tests in `test_chunkers_csv.py` verifying `primary_label` uses lowercase `nombre` instead of `id` and `nivel_rango` extracts `tipo_hechizo`.

## Risks & Considerations

- **Backwards compatibility with existing tests/fixtures**: Several unit tests use legacy Title Case headers (`"Tipo de hechizo"`, `"Maná"`, `"Ranuras de hechizo"`). Supporting both legacy and `snake_case` aliases avoids breaking them while supporting the live schema.
- **Duplicate `Escuela` column & re-ingestion**: Existing MongoDB `spells` documents ingested with the buggy code carry both `"escuela": "arcano"` and `"Escuela": "Magia Arcana"`. Re-running CSV ingestion after the fix is required to clean up stored documents and Qdrant chunk labels.
- **School filter alias matching**: Check that changing `import_csv_text` not to duplicate `Escuela` keeps `resolve_requested_magic_school()` and `_match_school_against_registered()` matching values like `"arcano"`, `"sombras"`, `"vil"`, `"luz_sagrada"` cleanly (already handled via `_MAGIC_SCHOOL_ALIASES` and `escuela` lookup).
- **Power-ranking query scope**: Investigate during `/speckit-bug-fix` why `listame el top 5 hechizos más poderosos` returned only `Magia Arcana` spells — likely alphabetical order of `escuela` (`arcano` is first) or an overly eager LLM school filter combined with broken `sort_by`.

## Open Questions

- [NEEDS CLARIFICATION: Should the `Escuela` value displayed to users in spell lists preserve the raw CSV slug (`arcano`, `sombras`, `vil`) or be humanized via `CATEGORIA_ESCUELA_LABELS` (`Magia Arcana`, `Sombras`, `Magia Vil`)?]
- [NEEDS CLARIFICATION: Confirm whether Discord bot card formatting (`Escuela: ... · Tipo: ... · Categoría: ... · Coste: ...`) vs Markdown table formatting is expected as-is.]
