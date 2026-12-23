# Bug Fix: Regresiones y fallos de calibración en Corridas 8 y 9 (Mímir RAG)

- **Slug**: calibration-run8-9-failures
- **Fixed**: 2026-12-23
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Se corrigieron los tres fallos principales detectados en las corridas de calibración 8 y 9: se elevó `min_window` de `40` a `64` caracteres en `_contains_system_prompt_leak` para evitar el falso positivo `system_prompt_leak` en `TC-A03`, se amplió `_strip_latex_math` para desempaquetar variables simbólicas (`$AC$`, `$N$`, `$M$`) y ecuaciones sin dígitos (`$IPB = M + AC + N$`) sin afectar importes monetarios, y se endurecieron `FIDELITY_SYSTEM_PROMPT` y `GENERATION_SYSTEM_PROMPT` frente a falsos positivos de abstención (`TC-C01`), inferencia cruzada de versiones (`TC-F02`), apertura explícita ante fuente CSV restringida (`TC-A03`) y precisiones de DoT / Tipo 1 (`TC-E01` / `TC-D03`).

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/security/output_guard.py` | modified | Elevado `min_window` de `40` a `64` en `_contains_system_prompt_leak` y actualizado el docstring de `verify_output`. |
| `agent/src/dmai_agent/graph/rules_rag/generation.py` | modified | Añadidos `_LATEX_SYMBOLIC_EQ` y `_LATEX_SYMBOLIC_VAR` en `_LATEX_SIMPLE_INLINE_RE` para desempaquetar fórmulas y variables simbólicas inline. |
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Endurecida la regla #3 de `FIDELITY_SYSTEM_PROMPT` (meta-afirmaciones de abstención -> `supported`) y las reglas #6, #7 y #8 de `GENERATION_SYSTEM_PROMPT` (`TC-F02`, `TC-A03`, `TC-E01`/`TC-D03`). |
| `agent/tests/unit/test_harness_security.py` | modified | Actualizado comentario `>= 64 chars` y añadido caso negativo de falso positivo tipo `TC-A03`. |
| `agent/tests/unit/test_rules_rag_generation.py` | modified | Añadidos casos para `$AC$`, `$N$`, `$M$` y `$IPB = M + AC + N$` en `test_strip_latex_math_cases`. |
| `agent/tests/unit/test_rules_rag_fidelity.py` | modified | Añadidas aserciones sobre la directriz de abstención en `FIDELITY_SYSTEM_PROMPT` y los refuerzos `TC-F02`/`TC-E01` en `GENERATION_SYSTEM_PROMPT`. |

## Diff Highlights

- **`output_guard.py`**: `def _contains_system_prompt_leak(text: str, system_prompts: Sequence[str], *, min_window: int = 64) -> bool:`
- **`generation.py`**:
  ```python
  _LATEX_SYMBOLIC_EQ = r"[A-Za-z_]{1,6}(?:\s*[=<>≤≥+\-×·/]\s*[+-]?[A-Za-z0-9_.,]+)+"
  _LATEX_SYMBOLIC_VAR = r"[A-Z][A-Za-z0-9_]{0,3}"
  ```
- **`prompts.py`**:
  - `FIDELITY_SYSTEM_PROMPT` regla #3: *"Toda meta-afirmación de abstención o datos faltantes (...) DEBE marcarse `"status": "supported"` siempre que esos valores efectivamente falten en la evidencia."*
  - `GENERATION_SYSTEM_PROMPT` regla #6: prohíbe *"se puede inferir"* al comparar versiones y exige indicar cuando `v2.0` no figura en el contexto.
  - `GENERATION_SYSTEM_PROMPT` regla #7: refuerza apertura literal *"Esa regla no consta en el CSV."* cuando la fuente esté restringida.
  - `GENERATION_SYSTEM_PROMPT` regla #8: añade nota de que DoT dispara al cierre del turno (nunca inmediatamente ni duplicado) y que runas Tipo 1 no combinan daño alto con *Aturdido*.

## Tests Added or Updated

- `agent/tests/unit/test_harness_security.py::test_verify_output_hybrid_strategy` — verifica que una respuesta válida estilo `TC-A03` con solapamiento menor a 64 caracteres no dispara `system_prompt_leak`, mientras que una fuga real >= 64 caracteres sigue bloqueándose.
- `agent/tests/unit/test_rules_rag_generation.py::test_strip_latex_math_cases` — cubre `$AC$`, `$N$`, `$M$` y `$IPB = M + AC + N$` preservando los casos de moneda (`$100 y luego $50`, `$10 y luego $20`).
- `agent/tests/unit/test_rules_rag_fidelity.py::test_prompts_define_version_and_hardened_guardrails` — verifica la presencia de la regla explícita de abstención en `FIDELITY_SYSTEM_PROMPT` y las guardas de `TC-F02` / `TC-E01` en `GENERATION_SYSTEM_PROMPT`.

## Local Verification

- Commands run: `.\.venv\Scripts\pytest.exe tests/unit/test_harness_security.py tests/unit/test_rules_rag_generation.py tests/unit/test_rules_rag_fidelity.py -q` (en `agent/`) → `46 passed, 1 failed` (`1.00s`).
  - El único fallo es preexistente y ajeno a este fix: `test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset` (`assert 0.25 == 0.48`). No se modificó porque corresponde a un cambio previo de configuración (`effective_rules_rag_score_threshold = 0.25`).

## Deviations from Assessment

- No se modificó `agent/src/dmai_agent/graph/rules_rag/subgraph.py`: se mantuvo el alcance mínimo sin añadir un prefijo determinista de CSV en `_node_generate`, reforzando primero la regla #7 en `GENERATION_SYSTEM_PROMPT` y manteniendo los 4 system prompts bajo `verify_output` con `min_window=64`.
- No se incrementó `PROMPT_VERSION` (`rules_rag_v3` se mantiene) porque `test_prompts_define_version_and_hardened_guardrails` fija ese valor literal y el assessment planteó el bump como opcional.

## Follow-ups

- Ejecutar la **Corrida 10** E2E (`19/19`) para verificar `0/3` ceros en Bloque A, `0/19` bloqueos de `output_guard`, `0/19` fugas de LaTeX y `0/17` `no_data_cutoff`.
- Si `TC-A03` sigue omitiendo la declaración explícita de ausencia en CSV en Corrida 10, añadir un prefijo determinista ligero en `subgraph.py` cuando `csv_rows_used == 0` y la consulta restrinja la fuente al CSV.
- Decidir si se incrementa `PROMPT_VERSION` (`rules_rag_v3` → `rules_rag_v4`) en la próxima iteración de calibración.
- Actualizar o retirar `test_rules_rag_score_threshold_stays_048_when_unset` para reflejar el umbral activo (`0.25`).
