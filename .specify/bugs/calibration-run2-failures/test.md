# Bug Verification: Fallos y regresiones de la Corrida 2 de calibración (Mimir RAG)

- **Slug**: calibration-run2-failures
- **Tested**: 2026-12-21T16:04:00+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

Las pruebas unitarias añadidas y actualizadas por el fix pasan en su totalidad y los archivos modificados compilan sin errores, pero no se pudo ejecutar la reproducción en vivo de la Corrida 3 (19/19 consultas contra `http://127.0.0.1:8000/agent/query` y Ollama `qwen3:4b-q4km`) porque ambos servicios están apagados/inalcanzables en este entorno. Por lo tanto, el resultado se marca como **partial** hasta completar la calibración en vivo.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | `Invoke-WebRequest http://127.0.0.1:8000/health` & `http://127.0.0.1:11434/api/tags` | skipped | API y Ollama no están corriendo localmente (`No es posible conectar con el servidor remoto`). No se ejecutó la Corrida 3 (19 casos, ~19m en Corrida 2). |
| New / updated tests | `Set-Location agent; .\.venv\Scripts\python.exe -m pytest tests/unit/test_ollama_client.py tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_query_rewriting.py tests/unit/test_rules_rag_retrieval.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_spell_formatter.py tests/unit/test_csv_mongo_tool.py -q` | pass | 111 passed, 2 failed (ambos fallos preexistentes y documentados en `fix.md`; todos los tests nuevos/actualizados del fix pasaron). |
| Regression suite | `Set-Location agent; .\.venv\Scripts\python.exe -m pytest tests/unit -q` | fail | 306 passed, 7 failed (todos preexistentes/ajenos al fix; ver Output Excerpts). |
| Lint / type-check | Check `ruff`/`mypy` in `.venv` + `python -m py_compile` sobre los 10 módulos modificados | pass | `ruff` y `mypy` no están instalados en `.venv`; `py_compile` salió con código `0`. |

## Output Excerpts

- Targeted unit suite:
  `2 failed, 111 passed, 17 warnings in 1.95s`
  - `FAILED tests/unit/test_rules_rag_subgraph.py::test_generation_and_fidelity_never_see_history` (`"dm-ai"` vs `"Mímir"`, preexistente)
  - `FAILED tests/unit/test_csv_mongo_tool.py::test_ingest_csv_directory_imports_real_manual_csvs` (`"strength_skills"` vs `"cat_logo_de_habilidades_de_fuerza"`, preexistente)
- Full unit regression suite (`tests/unit`):
  `7 failed, 306 passed, 18 warnings in 7.75s`
  - Adicionales a los 2 anteriores (todos preexistentes/ajenos al fix):
    - `test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset` (`0.25 != 0.48` por `.env`)
    - `test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources` (literal `"NUNCA rellenes vacíos"` en `workflow.py`)
    - `test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context` (literal `"CONTRADICCIONES"` en `workflow.py`)
    - `test_v4_features.py::test_format_spell_list_summary_table` (columna `Escuela` en cabecera)
    - `test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks` (`md is None`)
- Syntax check:
  `ruff=False mypy=False`
  `py_compile_exit=0`
- Live environment check:
  `api_health=unreachable (No es posible conectar con el servidor remoto)`
  `ollama=unreachable (No es posible conectar con el servidor remoto)`

## Residual Risks

- La reproducción real de Corrida 2 (`TC-B02` `invalid_structured_output`, `TC-D03` `inference_timeout`, latencia media `61.1 s`, `TC-D01`/`TC-E03`/`TC-B03` retrieval, `TC-E02` falso positivo de fidelidad, `TC-F01` siglas, `TC-A03` premisa restringida y `TC-F03` meta-instrucción) **no** ha sido ejercitada contra `qwen3:4b-q4km` en vivo.
- No hay linter ni verificador estático (`ruff`/`mypy`) configurado en `.venv`.
- Persisten 7 tests unitarios rotos/obsoletos en `agent/tests/unit/` (ajenos a este fix) que dificultan usar el suite completo como gate limpio de regresión.
- `docs/AC_Calibration.md` sigue pendiente de sincronización documental respecto al conteo de talentos (`42`).

## Recommendation

Hold — mantener el bug abierto en estado **partial** hasta levantar la API y Ollama (`qwen3:4b-q4km`) y ejecutar la **Corrida 3 de calibración (19/19 casos)** para confirmar en vivo `0` errores `temporary_unavailable`, mejora de latencia media, recuperación normativa y rechazo de contradicciones/sustituciones de entidad. En paralelo, conviene limpiar en un cambio separado los 7 tests unitarios preexistentes desfasados.
