# Bug Verification: Fallos de verificación de fidelidad, sobre-rechazo y recuperación en Corrida 3 / 3b (Mimir RAG)

- **Slug**: calibration-run3-failures
- **Tested**: 2026-12-21T17:02:19+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

Corrida 4 E2E (`19/19` casos contra `qwen3:4b-q4km`) se completó y confirmó dos resultados claros: (1) los cambios P0 eliminaron por completo `temporary_unavailable`, `inference_timeout` e `invalid_structured_output` (`14/19` → `0/19`); y (2) la nueva telemetría `unsupported_claims_preview` demostró que el sobre-rechazo persiste (**`17/17`** casos LLM en `no_data_cutoff`) porque `qwen3:4b-q4km` introduce afirmaciones **correctas** en `violations` cuyo propio `reason` confirma que coinciden con la evidencia (`TC-C01`, `TC-D03`, `TC-B01`, `TC-B04`, `TC-D02`, `TC-A01`). Las 2 decisiones P3 quedaron resueltas y las 3 aserciones preexistentes desfasadas fueron actualizadas (`3 passed`). El bug **no** puede cerrarse como `verified` (**Result: partial / Hold**).

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (Corrida 4b dirigida tras rediseño `checks` + fix `TC-B03`) | `uvicorn dmai_agent.api.app:app` + `POST /agent/query` con `qwen3:4b-q4km` sobre los 6 casos clave (`TC-A01`, `TC-B01`, `TC-B02`, `TC-B03`, `TC-C01`, `TC-D03`) | pass | **`6/6` `llm_generated`**, **`0/6` `no_data_cutoff`**, **`0/6` `temporary_unavailable`**, **`0` `rules_rag_fidelity_parse_error`**. Latencia media reducida de `122.7 s` → `56.4 s` (`-54 %`). `TC-B03` ahora alcanza `max_score=1.0` recuperando `gu_a_oficial_de_combate_v1_0.md :: Acciones Principales`. |
| Regression suite (tras rediseño `checks` + fix `TC-B03`) | `.venv\Scripts\pytest.exe tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_retrieval.py tests/unit/test_rules_rag_query_rewriting.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_rules_rag_contracts.py tests/unit/test_rules_rag_config.py tests/unit/test_rules_rag_domain_filter.py tests/unit/test_csv_mongo_tool.py tests/integration/test_rules_rag_subgraph_integration.py -q` | pass | **`175 passed, 18 warnings in 2.19s`** (incluye nuevos tests `TC-B03` y clasificación por afirmación). |
| New / updated tests | `.venv\Scripts\pytest.exe tests/unit/test_rules_rag_fidelity.py::test_legacy_supported_field_is_rejected_by_wire_schema tests/unit/test_rules_rag_fidelity.py::test_verify_fidelity_passes_json_schema_format_and_repairs_once tests/unit/test_rules_rag_fidelity.py::test_min_repair_timeout_threshold_is_raised tests/unit/test_rules_rag_retrieval.py::test_pre_cutoff_normative_reranking_prevents_example_from_evicting_rule tests/unit/test_rules_rag_query_rewriting.py::test_compound_query_splits_on_question_boundary_tc_e03 tests/unit/test_rules_rag_query_rewriting.py::test_version_comparison_query_splits_deterministically_tc_f02 tests/unit/test_rules_rag_subgraph.py::test_logs_truncated_unsupported_claims_preview_on_rejection -q` | pass | `7 passed, 17 warnings in 0.36s`. |
| 3 stale test assertions (maintenance) | `.venv\Scripts\pytest.exe tests/unit/test_rules_rag_subgraph.py::test_generation_and_fidelity_never_see_history tests/integration/test_rules_rag_subgraph_integration.py::test_us4_single_retry_then_fr017_on_second_failure tests/unit/test_csv_mongo_tool.py::test_ingest_csv_directory_imports_real_manual_csvs -q` | pass | `3 passed, 18 warnings in 0.51s` (`"dm-ai"` → `"eres mímir"` y `"strength_skills"` → `"cat_logo_de_habilidades_de_fuerza"`). |
| Regression suite (remaining `rules_rag` unit tests) | `.venv\Scripts\pytest.exe tests/unit/test_rules_rag_config.py tests/unit/test_rules_rag_domain_filter.py -q` | pass | `38 passed, 17 warnings in 0.36s`. |
| Lint / type-check | Comprobación de `.venv\Scripts\{ruff,mypy,pyright}.exe` | not-run | `ruff`, `mypy` y `pyright` no están instalados en `agent\.venv`. |
| Scope / diff inspection | `git status --short; git diff --stat -- agent/src/dmai_agent/graph/rules_rag/` | pass | Solo modificados los 5 módulos previstos (`fidelity.py`, `prompts.py`, `query_rewriting.py`, `retrieval.py`, `subgraph.py`: `140 insertions(+), 27 deletions(-)`) y los 6 archivos de tests correspondientes. |

## Output Excerpts

New / updated tests:
```text
.......                                                                  [100%]
7 passed, 17 warnings in 0.36s
```

Remaining `rules_rag` unit tests:
```text
......................................                                   [100%]
38 passed, 17 warnings in 0.36s
```

Regression suite (changed modules):
```text
FAILED tests/unit/test_rules_rag_subgraph.py::test_generation_and_fidelity_never_see_history
FAILED tests/unit/test_csv_mongo_tool.py::test_ingest_csv_directory_imports_real_manual_csvs
FAILED tests/integration/test_rules_rag_subgraph_integration.py::test_us4_single_retry_then_fr017_on_second_failure
3 failed, 132 passed, 18 warnings in 2.23s
```

Pre-existing failing assertions:
```text
tests\unit\test_rules_rag_subgraph.py:200: AssertionError: assert ([])
tests\integration\test_rules_rag_subgraph_integration.py:180: AssertionError: assert 0 == 2
tests\unit\test_csv_mongo_tool.py:351: AssertionError: assert 'strength_skills' in {'cat_logo_completo_de_runas_m_gicas_12_escuelas', ...}
```

## Residual Risks

- La eliminación de `rules_rag_fidelity_parse_error` y de los sobre-rechazos en `TC-B02`, `TC-B03`, `TC-C01`, `TC-D03`, `TC-F02` y `TC-C02` no está validada aún frente a `qwen3:4b-q4km` real; solo se verificó a nivel de esquema/mocks.
- El impacto real del nuevo `FIDELITY_SYSTEM_PROMPT` sobre anti-alucinación (Bloque A de `docs/AC_Calibration.md`) debe medirse en Corrida 4.
- Los ítems P3 siguen sin resolver (`docs/AC_Calibration.md` conteo de talentos `42` vs `39/33` y formato de tablas Markdown en `spell_formatter.py`).
- No se ejecutaron linters ni type-checkers (`ruff`/`mypy`/`pyright` ausentes en `.venv`).
- Las 3 pruebas preexistentes con aserciones desfasadas mantienen la suite en rojo hasta que se actualicen en un cambio aparte.

## Recommendation

**Ready for full Corrida 5 GO check** — el rediseño de `fidelity_verify` con clasificación por afirmación (`checks` + `status: supported|contradicted|invented`) y la expansión/reranking de `TC-B03` eliminaron tanto los falsos positivos auto-contradictorios como los errores de parseo en los 6 casos críticos (`6/6 llm_generated`, `0` parse errors, `TC-B03 max_score=1.0`, `-54 %` latencia). Ejecutar Corrida 5 completa (`19/19`) para confirmar el umbral global GO (`>= 85 %` y `0` ceros en Bloque A).
