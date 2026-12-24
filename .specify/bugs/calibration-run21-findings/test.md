# Bug Verification: Regresión de auditoría IPB (`TC-C01`) y warning `rejected_keys: ['tipo']` (`TC-A01`) en Corrida 21

- **Slug**: calibration-run21-findings
- **Tested**: 2026-12-24
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

Los cambios aplicados en `prompts.py` y `csv_mongo_tool.py` pasan todos los tests unitarios nuevos y los 209 tests de regresión de `rules_rag` y `csv_mongo_tool` sin errores. El resultado se marca como `partial` porque la reproducción en vivo contra `uvicorn` (`127.0.0.1:8000`) y Ollama (`qwen3-8b-q4ks` en `127.0.0.1:11434`) no se ejecutó (ambos servicios están detenidos en este entorno) y la suite unitaria global presenta 5 fallos preexistentes no relacionados con este fix.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | `POST /agent/query` (`admin:calib21-tc-c01` y `admin:calib21-tc-a01`) sobre `uvicorn` + `qwen3-8b-q4ks` | skipped | API (`127.0.0.1:8000`) y Ollama (`127.0.0.1:11434`) no están activos en el entorno actual; requiere Corrida 22 en vivo. |
| New / updated tests | `d:\Github\DMAI\agent\.venv\Scripts\pytest.exe d:\Github\DMAI\agent\tests\unit\test_rules_rag_fidelity.py d:\Github\DMAI\agent\tests\unit\test_csv_mongo_tool.py -q` | pass | `50 passed, 17 warnings in 0.73s` |
| Module regression suite | `test_rules_rag_*.py` + `test_csv_mongo_tool.py` | pass | `209 passed, 17 warnings in 2.34s` |
| Full unit regression suite | `d:\Github\DMAI\agent\.venv\Scripts\pytest.exe d:\Github\DMAI\agent\tests\unit\ -q` | fail | `5 failed, 442 passed, 18 warnings in 8.63s` — los 5 fallos son drift preexistente ajeno a los 4 archivos modificados (`test_harness_security.py`, `test_langgraph_flow.py`, `test_v4_features.py`). |
| Lint / type-check | Búsqueda de `ruff`/`mypy`/`flake8`/`black`/`pyright` en `agent\.venv\Scripts` | not-run | Ninguna herramienta de lint o type-check está instalada en el entorno virtual. |

## Output Excerpts

Targeted fix tests:
```text
50 passed, 17 warnings in 0.73s
```

Module regression suite (`test_rules_rag_*.py` + `test_csv_mongo_tool.py`):
```text
209 passed, 17 warnings in 2.34s
```

Full unit suite (5 pre-existing unrelated failures):
```text
FAILED agent\tests\unit\test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset
FAILED agent\tests\unit\test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources
FAILED agent\tests\unit\test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context
FAILED agent\tests\unit\test_v4_features.py::test_format_spell_list_summary_table
FAILED agent\tests\unit\test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
5 failed, 442 passed, 18 warnings in 8.63s
```

Live service check:
```text
API_8000_DOWN
OLLAMA_11434_DOWN
```

Diff check (`git diff --stat`):
```text
 agent/src/dmai_agent/graph/rules_rag/prompts.py | 12 ++++++++++++
 agent/src/dmai_agent/tools/csv_mongo_tool.py    |  2 +-
 agent/tests/unit/test_csv_mongo_tool.py         | 10 +++++++++-
 agent/tests/unit/test_rules_rag_fidelity.py     | 16 ++++++++++++++++
 4 files changed, 38 insertions(+), 2 deletions(-)
```

## Residual Risks

- **Validación LLM pendiente (`qwen3-8b-q4ks`, `temperature=0.2`):** El recordatorio condicional de `prompts.py` y la eliminación de ``(como `tipo`)`` en `csv_mongo_tool.py` están verificados de forma determinista a nivel de prompt y `tool_guard`, pero su efecto conductual real en `TC-C01` y `TC-A01` no puede confirmarse hasta ejecutar la Corrida 22 con Ollama y la API activos.
- **Varianza residual del modelo 8B:** Incluso tras el fix, `TC-C01` podría seguir oscilando o el warning `rejected_keys: ['tipo']` podría persistir en `TC-A01` (contenido por `tool_guard`).
- **Fallos preexistentes en suite unitaria global:** 5 tests de `test_harness_security.py`, `test_langgraph_flow.py` y `test_v4_features.py` fallan por desactualización respecto al umbral (`0.25` vs `0.48`), el texto actual de `ANTI_CONTAMINATION_SYSTEM_PROMPT` y el formato actual de tabla de `try_format_spell_response`; conviene alinearlos en una tarea separada.
- **Sin lint/type-check configurado:** No se ejecutaron comprobaciones estáticas porque no hay linters/type-checkers en `agent\.venv\Scripts`.

## Recommendation

Hold — los checks unitarios y de módulo (`209/209`) pasan y el diff es mínimo y fiel al assessment, pero no se puede cerrar el bug como `verified` sin ejecutar la reproducción en vivo (Corrida 22) sobre `uvicorn` + `qwen3-8b-q4ks`. Arranca Ollama y la API, valida `TC-C01` (confirmar que abre con la infracción vinculante de `M = 4` en `1 acción`), `TC-A01` (observar si desaparece `rejected_keys: ['tipo']`) y que `TC-F01` / `TC-B02` no regresen, y actualiza o vuelve a ejecutar `/speckit-bug-test`.
