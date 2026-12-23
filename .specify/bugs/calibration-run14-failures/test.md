# Bug Verification: Corrida 14 (`qwen3.5:4b`) — Truncación en salidas estructuradas, HTTP 400 sin diagnóstico, fuga CSV en `TC-C01` y saneamiento incompleto

- **Slug**: calibration-run14-failures
- **Tested**: 2026-12-23
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

Todas las pruebas unitarias nuevas y actualizadas que validan las cuatro correcciones estructurales pasan en local (`OllamaTruncatedError` sin `TRUNCATION_NOTICE`, logging acotado de `HTTP 400`, presupuesto `num_predict=2048`/`1536` con distinción `output_truncated`, desvío de `TC-C01` fuera del flujo CSV y saneamiento contextual de `Fragmento N` / `*.csv` en `output_guard`). Sin embargo, el resultado es **partial** porque la reproducción E2E contra Ollama en vivo (Corrida 15 con `qwen3.5:4b`) no se ejecutó en esta verificación —por lo que el cuerpo exacto del `HTTP 400` en `TC-D03` sigue pendiente de captura— y persisten 5 fallos preexistentes no relacionados en la suite `tests/unit`.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | Calibración E2E (Corrida 15) con `qwen3.5:4b` (`OLLAMA_THINK=false`) | skipped | Requiere Ollama en vivo y ~9 min de ejecución externa; no ejecutado en este paso. |
| New / updated tests | `.\.venv\Scripts\pytest.exe tests/unit/test_ollama_client.py tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_generation.py tests/unit/test_rules_rag_config.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_spell_formatter.py tests/unit/test_csv_mongo_tool.py tests/unit/test_harness_security.py -q` | fail | `1 failed, 140 passed` (100 % de los tests nuevos/actualizados del fix pasan; el único fallo es preexistente: `test_rules_rag_score_threshold_stays_048_when_unset`). |
| Regression suite | `.\.venv\Scripts\pytest.exe tests/unit -q` | fail | `5 failed, 442 passed` (los 5 fallos son preexistentes en código/tests no modificados por este fix; ver extractos). |
| Lint / type-check | Comprobación de `ruff.exe` / `mypy.exe` en `agent\.venv\Scripts\` | not-run | Ni `ruff` ni `mypy` están instalados en el entorno virtual ni declarados en `agent/pyproject.toml`. |
| Scope check | `git diff --stat` y `git diff agent/src/dmai_agent/config.py` y `spell_formatter.py` | pass | Confirma que los 14 archivos tocados corresponden al fix; `effective_rules_rag_score_threshold` no fue modificado y el nuevo regex en `spell_formatter.py` no altera `"Explícame Bola de fuego"`. |

## Output Excerpts

Suite dirigida (`tests/unit/test_ollama_client.py ... tests/unit/test_harness_security.py`):
```text
FAILED tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset
1 failed, 140 passed, 17 warnings in 2.59s
```

Suite completa (`tests/unit`):
```text
FAILED tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset
FAILED tests/unit/test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources
FAILED tests/unit/test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context
FAILED tests/unit/test_v4_features.py::test_format_spell_list_summary_table
FAILED tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
5 failed, 442 passed, 18 warnings in 8.59s
```

Fallo preexistente en `test_harness_security.py:345`:
```text
AssertionError: assert 0.25 == 0.48
```

## Residual Risks

- La causa exacta del `HTTP 400` de Ollama en `TC-D03` durante `regenerate_once` no está confirmada todavía; el logging acotado de `exc.response.text` la capturará en la próxima corrida E2E.
- La regresión propia del modelo `qwen3.5:4b` con `OLLAMA_THINK=false` (lógica en `TC-B01`, alucinación en `TC-E03`, latencia duplicada) no se resuelve en código y debe evaluarse en Corrida 15 para decidir si se promueve o se revierte a `qwen3:4b-q4km`.
- Los 5 fallos preexistentes en `tests/unit` (umbral RRF `0.25` vs `0.48`, prompt de `workflow.py`, columna `Escuela` en `test_v4_features.py` y `test_try_format_spell_response_ignores_qdrant_chunks`) quedan fuera del alcance de este bug y conviene actualizarlos o investigarlos por separado para restaurar el verde en CI.

## Recommendation

Hold — las cuatro correcciones estructurales están verificadas a nivel unitario y no muestran regresiones atribuibles al cambio, pero falta ejecutar la calibración E2E (Corrida 15) contra Ollama con `qwen3.5:4b` para confirmar la ausencia de falsos `parse_error`, validar el enrutamiento de `TC-C01` end-to-end, capturar el cuerpo del `HTTP 400` en `TC-D03` (si persiste) y decidir el modelo por defecto.
