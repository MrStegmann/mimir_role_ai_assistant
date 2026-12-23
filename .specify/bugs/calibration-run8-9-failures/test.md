# Bug Verification: Regresiones y fallos de calibración en Corridas 8 y 9 (Mímir RAG)

- **Slug**: calibration-run8-9-failures
- **Tested**: 2026-12-23T13:27:00+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

Los controles deterministas corregidos en el commit `eb36767` (`output_guard.py` con `min_window=64`, `_strip_latex_math` para variables y ecuaciones simbólicas, y las guardas de texto en `prompts.py`) pasan sus verificaciones unitarias y de reproducción sintética sin afectar casos de moneda ni fugas reales de `>= 64` caracteres. Sin embargo, el resultado es **`partial`** porque la suite E2E en vivo de calibración (`19/19` contra `http://127.0.0.1:8000/agent/query` con `qwen3:4b-q4km`, Corrida 10) no se ejecutó (el servidor local está caído y la corrida completa es costosa), y existen 5 fallos preexistentes en la suite unitaria completa ajenos a los cambios de este fix.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (synthetic, post-fix) | Python script exercising `_strip_latex_math` (`$AC$`, `$N$`, `$IPB = M + AC + N$`, `$M = 4$`, currency) and `verify_output` (`TC-A03` safe reply vs. real `>= 64`-char leak) | pass | Todas las expresiones simbólicas se desempaquetan, las monedas `$100`/`$50`/`$10`/`$20` se conservan, la respuesta `TC-A03` se permite y la fuga real se bloquea. |
| Reproduction (live E2E Corrida 10) | `POST http://127.0.0.1:8000/agent/query` (`19/19` cases with `qwen3:4b-q4km`) | skipped | `http://127.0.0.1:8000/health` no responde (`SERVER_DOWN`); la corrida E2E completa con Ollama (~250 s) no se ejecutó sin servidor activo. |
| New / updated tests | `.\.venv\Scripts\pytest.exe tests/unit/test_harness_security.py tests/unit/test_rules_rag_generation.py tests/unit/test_rules_rag_fidelity.py -q` | fail | `46 passed, 1 failed` (`0.93s`). El único fallo es preexistente y ajeno al fix (`test_rules_rag_score_threshold_stays_048_when_unset`: `assert 0.25 == 0.48`). |
| Regression suite | `.\.venv\Scripts\pytest.exe tests/unit/ -q` | fail | `433 passed, 5 failed, 18 warnings` (`8.42s`). Ninguno de los 5 fallos toca `output_guard.py`, `generation.py` ni `rules_rag/prompts.py`. |
| Lint / type-check | `ruff check` on changed files | not-run | `ruff` no está instalado en `agent/.venv/Scripts/`. |

## Output Excerpts

Synthetic reproduction script:
```text
LATEX: 'Faltan los valores de $AC$ y $N$.' -> 'Faltan los valores de AC y N.'
LATEX: 'La fórmula es $IPB = M + AC + N$.' -> 'La fórmula es IPB = M + AC + N.'
LATEX: 'Con $M = 4$, exige 2-3 acciones.' -> 'Con M = 4, exige 2-3 acciones.'
LATEX: 'Cuesta $100 y luego $50.' -> 'Cuesta $100 y luego $50.'
LATEX: 'Cuesta $10 y luego $20.' -> 'Cuesta $10 y luego $20.'
GUARD_SAFE: allow []
GUARD_LEAK: blocked ['system_prompt_leak']
```

Targeted unit tests (`agent/`):
```text
FAILED tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset
1 failed, 46 passed, 17 warnings in 0.93s
```

Full unit test suite (`agent/`):
```text
FAILED tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset
FAILED tests/unit/test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources
FAILED tests/unit/test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context
FAILED tests/unit/test_v4_features.py::test_format_spell_list_summary_table
FAILED tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
5 failed, 433 passed, 18 warnings in 8.42s
```

## Residual Risks

- La reproducción real contra `qwen3:4b-q4km` (Corrida 10 E2E `19/19`) sigue pendiente: no se ha confirmado todavía en vivo si `TC-A03` abre explícitamente con `"Esa regla no consta en el CSV."`, si `TC-C01` pasa en `attempts=1` sin `no_data_cutoff` ni fugas de LaTeX, ni si `TC-F02`/`TC-E01`/`TC-D03` mantienen la mejora bajo la varianza del modelo `4B`.
- No se conoce el texto literal exacto de `TC-A03` bloqueado en Corrida 9; si el modelo volviera a reproducir una ventana normalizada de `>= 64` caracteres de un system prompt, `output_guard` volvería a bloquearlo.
- `ruff` no está instalado en el entorno virtual, por lo que no se ejecutó análisis estático/lint.
- Hay 5 tests unitarios fallando en la suite general (preexistentes respecto a `eb36767`): umbral `0.48` vs `0.25`, dos tests de `workflow.py` en `test_langgraph_flow.py`, y dos tests de `try_format_spell_response` en `test_v4_features.py`.

## Recommendation

Hold — los arreglos deterministas (`output_guard.py`, `_strip_latex_math`) y los refuerzos de `prompts.py` están verificados a nivel unitario y sintético, pero el cierre definitivo requiere levantar `uvicorn` + Ollama y ejecutar la **Corrida 10** de calibración E2E (`19/19`) para comprobar `0/3` ceros en Bloque A, `0/19` bloqueos de `output_guard`, `0/19` fugas de LaTeX y `0/17` `no_data_cutoff`. En paralelo, conviene actualizar o retirar los 5 tests unitarios preexistentes que están en rojo.
