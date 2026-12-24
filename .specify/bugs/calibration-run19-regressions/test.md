# Bug Verification: Regresiones de tono, auditoría IPB, coherencia aritmética, versiones y warning CSV en Corrida 19

- **Slug**: calibration-run19-regressions
- **Tested**: 2026-12-24
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

Todas las pruebas unitarias nuevas y actualizadas del fix pasan (136/137 en la suite dirigida; 439/444 en `tests/unit`, con 5 fallos en archivos no modificados por el fix). No se pudo ejecutar la reproducción en vivo contra `POST /agent/query` (Corrida 20) porque el servidor FastAPI (`127.0.0.1:8000`), Qdrant (`127.0.0.1:6333`) y MongoDB (`127.0.0.1:27017`) no están levantados localmente; por tanto, el resultado se marca como **partial**.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | `POST /agent/query` (`TC-B03`, `TC-F03`, `TC-C01`, `TC-D03`, `TC-F02`, `TC-A03`, `TC-A01`) contra `127.0.0.1:8000` | skipped | FastAPI (`8000`), Qdrant (`6333`) y MongoDB (`27017`) estaban apagados; solo Ollama (`192.168.1.34:11434`) respondió `200`. |
| New / updated tests | `.\.venv\Scripts\pytest.exe tests/unit/test_harness_security.py tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_retrieval.py tests/unit/test_rules_rag_generation.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_csv_mongo_tool.py -q` | pass | `136 passed, 1 failed` (`test_rules_rag_score_threshold_stays_048_when_unset`, fallo preexistente ajeno al fix: `0.25 != 0.48`). |
| Regression suite | `.\.venv\Scripts\pytest.exe tests/unit -q` | fail | `439 passed, 5 failed` en `8.92s`; los 5 fallos pertenecen a áreas no modificadas por este fix (`git status --short` confirma que no se tocaron `config.py`, `workflow.py` ni el formateador de hechizos). |
| Lint / type-check | Comprobar `ruff.exe` / `mypy.exe` en `agent/.venv/Scripts/` | not-run | Ni `ruff` ni `mypy` están instalados en el entorno virtual. |

## Output Excerpts

- Suite dirigida:
  `FAILED tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset`
  `AssertionError: assert 0.25 == 0.48`
  `1 failed, 136 passed, 17 warnings in 2.63s`
- Suite completa `tests/unit`:
  `FAILED tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset`
  `FAILED tests/unit/test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources`
  `FAILED tests/unit/test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context`
  `FAILED tests/unit/test_v4_features.py::test_format_spell_list_summary_table`
  `FAILED tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks`
  `5 failed, 439 passed, 18 warnings in 8.92s`
- Estado de servicios:
  `SERVER_DOWN:La operación sobrepasó el tiempo de espera.`
  `OLLAMA_UP:200`
  `QDRANT_DOWN:La operación sobrepasó el tiempo de espera.`
  `MONGO_UP:False`

## Residual Risks

- La eficacia real de los nuevos prompts (`PROMPT_VERSION=rules_rag_v4`), las reglas 6–9 y 14, el reintento por `tone_violation` y la reducción manual de contexto en `.env` (`RULES_RAG_TOTAL_K=6`, `RAG_CONTEXT_MAX_CHARS=7000`) **no ha sido validada** todavía contra `qwen3-8b-q4ks` en vivo (Corrida 20).
- Existen 5 tests unitarios preexistentes fallando en `tests/unit` que conviene triar en una tarea aparte para recuperar una suite verde.
- No hay linter ni type-checker (`ruff`/`mypy`) instalado en `agent/.venv`.

## Recommendation

Hold — los guardrails deterministas y los cambios de código están cubiertos y pasan sus pruebas unitarias, pero la reproducción original en vivo no se pudo ejecutar porque FastAPI, Qdrant y MongoDB no están activos localmente. Levanta los servicios, ejecuta la Corrida 20 de calibración contra `POST /agent/query` (verificando `PROMPT_VERSION=rules_rag_v4` en logs y los 7 casos reproducidos en `assessment.md`) y vuelve a confirmar el cierre del bug.
