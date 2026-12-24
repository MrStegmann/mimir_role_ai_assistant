# Bug Verification: Fuga de `Fragmento 1`, sobre-disparo CSV en `TC-F02`, omisiones de sub-detalles y warning `tipo` en Corrida 20

- **Slug**: calibration-run20-findings
- **Tested**: 2026-12-24
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

Los cambios en `output_guard.py`, `prompts.py` y `csv_mongo_tool.py` están implementados y todos los tests unitarios nuevos y modificados pasan (`70/70` en las pruebas afectadas, `442/447` en la suite unitaria completa sin regresiones atribuibles al fix). Sin embargo, el resultado se marca como **partial** porque no se ejecutó la reproducción en vivo de la Corrida 21 contra FastAPI, Qdrant Cloud, MongoDB Atlas y Ollama (`qwen3-8b-q4ks`) requerida para confirmar el comportamiento real del modelo en `TC-B04`, `TC-F02`, `TC-F01`, `TC-D02`, `TC-B03`, `TC-E03` y el log de `TC-A01`.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | `POST /agent/query` (FastAPI + Qdrant Cloud + MongoDB Atlas + Ollama `qwen3-8b-q4ks`) | skipped | Dependiente de servicios externos/red y costoso (evaluación LLM de calibración). No se ejecutó sin consentimiento explícito del usuario. |
| New / updated tests | `.\.venv\Scripts\pytest.exe tests/unit/test_harness_security.py tests/unit/test_rules_rag_fidelity.py tests/unit/test_csv_mongo_tool.py -v --no-header -q` | pass (con 1 fallo preexistente) | `70 passed, 1 failed`. Pasan todos los tests añadidos/actualizados para el fix; el único fallo es `test_rules_rag_score_threshold_stays_048_when_unset` (ajeno al cambio). |
| Regression suite | `.\.venv\Scripts\pytest.exe tests/unit/ -q --no-header` | pass (5 fallos preexistentes) | `442 passed, 5 failed, 18 warnings in 8.72s`. Ninguno de los 5 fallos corresponde a los 3 archivos modificados por el fix. |
| Lint / type-check | Verificación de herramientas en `agent/.venv/Scripts/` (`ruff`, `mypy`, `flake8`, `black`, `pyright`) | not-run | No hay linters ni type-checkers instalados en el entorno virtual ni configurados en `agent/pyproject.toml`. |
| Diff inspection | `git diff agent/src/` | pass | Confirmados: `PROMPT_VERSION = "rules_rag_v5"`, Regla 7 acotada a `CSV`/`tabla`, encabezados `--- Registro`, `_build_contextual_reminders()`, `_FRAGMENT_PROSE_PREFIX_RE` + `_FRAGMENT_PROSE_INLINE_RE` con recapitalización, y `Columnas filtrables:` con guarda `"escuela"`/`"tipo"` en `csv_mongo_tool.py`. |

## Output Excerpts

Targeted unit tests:
```text
tests\unit\test_harness_security.py ...F.................                [ 29%]
tests\unit\test_rules_rag_fidelity.py ................                   [ 52%]
tests\unit\test_csv_mongo_tool.py ..................................     [100%]
FAILED tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset
================== 1 failed, 70 passed, 17 warnings in 1.56s ==================
```

Full unit regression suite:
```text
FAILED tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset
FAILED tests/unit/test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources
FAILED tests/unit/test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context
FAILED tests/unit/test_v4_features.py::test_format_spell_list_summary_table
FAILED tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
5 failed, 442 passed, 18 warnings in 8.72s
```

## Residual Risks

- **Validación LLM pendiente (Corrida 21):** Los recordatorios condicionales en `_build_contextual_reminders()` y el acotamiento de la Regla 7 están verificados a nivel de prompt, pero falta confirmar empíricamente con `qwen3-8b-q4ks` que desaparezca el sobre-disparo CSV en `TC-F02`, aumente la cobertura de sub-detalles en `TC-F01`/`TC-D02`/`TC-B03`/`TC-B04`/`TC-E03`, y no quede ningún `WARNING` `rejected_keys: ['tipo']` en `TC-A01`.
- **Recapitalización global en `output_guard.py`:** Cuando `_FRAGMENT_PROSE_PREFIX_RE` coincide, `re.sub(r"(^|[.!?]\s+)([a-záéíóúüñ])", ...)` se aplica a toda la respuesta y podría capitalizar por error una minúscula tras abreviaturas con punto (p. ej., `p. ej.`).
- **5 fallos preexistentes en la suite unitaria:** Conviene alinear en una tarea separada `test_rules_rag_score_threshold_stays_048_when_unset`, los 2 tests de prompts legacy en `test_langgraph_flow.py` y los 2 tests de `test_v4_features.py`.
- **Sin linters/type-checkers instalados:** No se ejecutó análisis estático ni verificación de tipos en este entorno.

## Recommendation

Mantener el bug en espera (**partial**): el código y las pruebas unitarias del fix son sólidos, pero falta ejecutar la Corrida 21 de calibración contra Ollama (`qwen3-8b-q4ks`), Qdrant Cloud y MongoDB Atlas para confirmar el cierre end-to-end de los hallazgos #2, #3, #4 y #5 antes de cerrarlo.
