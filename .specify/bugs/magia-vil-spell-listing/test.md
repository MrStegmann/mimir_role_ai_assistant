# Bug Verification: Spell Listing Failure for Magia Vil & Systemic Spell Catalog Audit

- **Slug**: magia-vil-spell-listing
- **Tested**: 2026-12-21T12:44:28+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

The original symptom no longer reproduces in code or against the real `docs/manual/` spell CSVs: `hechizos_vil.csv` now classifies as `tipo="hechizo"`, `categoria="magia_vil"` (`Escuela="Magia Vil"`), `"Listame el top 5 de hechizos de magia vil más poderosos"` returns 5 `Magia Vil` spells formatted with the `Escuela` column, and unregistered magic schools fail closed with `unregistered_magic_type` (`"Ese tipo de magia no está registrada."`). The verdict is `partial` because live MongoDB/Qdrant re-ingestion and Discord runtime verification have not yet been executed, and 2 pre-existing unrelated failures appeared in the 6-file regression run (plus no lint/type-check binary is installed in `agent\.venv\Scripts\`).

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix: classification) | Python check of `infer_tipo` / `infer_categoria` on `hechizos_vil.csv`, `gu_a_oficial_para_usuarios_de_magia_vil_v1_0`, and synthetic `hechizos_de_sangre` | pass | `hechizos_vil` → `hechizo` / `magia_vil` (`Magia Vil`); guide → `clase` / `magia_vil`; synthetic `hechizos_de_sangre` → `general` (no `chi` collision). |
| Reproduction (post-fix: real CSV ingest + query) | In-memory `CsvCatalogStore(FakeAsyncMongoClient)` ingesting all 9 unique spell CSVs from `docs/manual/`, querying `"Listame el top 5 de hechizos de magia vil más poderosos"`, `"Listame los hechizos de magia de sangre"`, and Magia Vil on a Vil-absent store | pass | `distinct Escuela` includes `Magia Vil`; top 5 returns 5 `Magia Vil` Cataclismo spells with `Escuela` table column; both unknown-school queries return `status="unregistered_magic_type"` and 0 rows. |
| New / updated tests | `agent\.venv\Scripts\python.exe -m pytest agent/tests/unit/test_payload_validation.py agent/tests/unit/test_csv_mongo_tool.py agent/tests/unit/test_spell_formatter.py -v` (included in suite run below) | pass | All 5 new tests in `fix.md` passed (`test_magia_vil_and_no_chi_substring_collision`, `test_magia_vil_import_distinct_values_and_catalog_summary`, `test_resolve_query_magia_vil_top_list_and_unregistered_magic_type`, `test_rules_rag_subgraph_returns_deterministic_unregistered_magic_type_message`, `test_spell_list_hint_limit_and_escuela_column`). |
| Regression suite | `agent\.venv\Scripts\python.exe -m pytest agent/tests/unit/test_payload_validation.py agent/tests/unit/test_csv_mongo_tool.py agent/tests/unit/test_spell_formatter.py agent/tests/unit/test_rules_rag_subgraph.py agent/tests/unit/test_chunkers_csv.py agent/tests/unit/test_harness_security.py -v` | fail (2 pre-existing unrelated) | **70 passed, 2 failed, 17 warnings in 2.88s**. `test_ingest_csv_directory_imports_real_manual_csvs` fails asserting `"strength_skills" in names` (corpus has `cat_logo_de_habilidades_de_fuerza.csv`, and its stderr confirms `hechizos_vil.csv` loaded 50 rows into `spells`); `test_generation_and_fidelity_never_see_history` fails asserting `"dm-ai"` in `generation_calls` system prompt. |
| Lint / type-check | Checked `agent\.venv\Scripts\` for `ruff`, `mypy`, `pyright`, `flake8` | not-run | None of these tools are installed in `agent\.venv\Scripts\`. |
| Live MongoDB/Qdrant re-ingestion & Discord E2E | Not executed | skipped | Destructive/external environment check requiring re-ingestion against live MongoDB/Qdrant and live Discord verification. |

## Output Excerpts

Classification reproduction:
```text
hechizos_vil rows: 50
hechizos_vil infer_tipo: hechizo
hechizos_vil infer_categoria: magia_vil
label: Magia Vil
guia tipo: clase
guia categoria: magia_vil
synthetic sangre categoria: general
```

Real CSV end-to-end in-memory reproduction:
```text
distinct Escuela: ['Chi', 'Elemental', 'Elune', 'Luz Sagrada', 'Magia Arcana', 'Magia Vil', 'Naturaleza', 'Nigromancia', 'Sombras']
vil query status: None rows: 5
  hechizos_vil | magia_vil | Invocar Infernal | Nombre: Invocar Infernal | ...
  hechizos_vil | magia_vil | Cataclismo Vil | Nombre: Cataclismo Vil | ...
  hechizos_vil | magia_vil | Fuego Alma Apocalíptico | Nombre: Fuego Alma Apocalíptico | ...
  hechizos_vil | magia_vil | Brecha del Vacío Abisal | Nombre: Brecha del Vacío Abisal | ...
  hechizos_vil | magia_vil | Metamorfosis Demoníaca | Nombre: Metamorfosis Demoníaca | ...
formatted has Escuela header: True
sangre query status: unregistered_magic_type rows: 0
vil-absent query status: unregistered_magic_type rows: 0
```

Pytest summary:
```text
FAILED agent\tests\unit\test_csv_mongo_tool.py::test_ingest_csv_directory_imports_real_manual_csvs
FAILED agent\tests\unit\test_rules_rag_subgraph.py::test_generation_and_fidelity_never_see_history
================== 2 failed, 70 passed, 17 warnings in 2.88s ==================
```

## Residual Risks

- Existing live MongoDB `spells` documents for `hechizos_vil.csv` still carry `Escuela: "Chi"`, and existing Qdrant chunks for `gu_a_oficial_para_usuarios_de_magia_vil_v1_0.md` still carry `categoria: "general"` until ingestion is re-run against the live stores.
- Live Discord/Ollama tool-calling behavior (with real LLM prompt compliance on `build_catalog_summary_text()`) was not exercised; only scripted LLM / fallback paths were verified.
- No static lint/type-check (`ruff`/`mypy`/`pyright`) was run because none is installed in `agent\.venv\Scripts\`.
- Two pre-existing unrelated unit tests fail in the regression suite (`test_ingest_csv_directory_imports_real_manual_csvs` and `test_generation_and_fidelity_never_see_history`).

## Recommendation

Hold closing the bug until `docs/manual/` is re-ingested into the live MongoDB and Qdrant instances (fixing persisted `hechizos_vil.csv` and `gu_a_oficial_para_usuarios_de_magia_vil_v1_0.md` metadata) and the query `"Listame el top 5 de hechizos de magia vil más poderosos"` plus an unregistered school query are spot-checked end-to-end in Discord. The code fix itself is verified locally and ready; update the two unrelated pre-existing unit tests separately.
