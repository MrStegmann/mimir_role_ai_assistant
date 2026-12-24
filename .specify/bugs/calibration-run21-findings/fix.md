# Bug Fix: Regresión de auditoría IPB (`TC-C01`) y warning `rejected_keys: ['tipo']` (`TC-A01`) en Corrida 21

- **Slug**: calibration-run21-findings
- **Fixed**: 2026-12-24T12:42:00+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Se aplicaron los dos ajustes mínimos recomendados en la evaluación: (1) un recordatorio condicional de recencia para auditorías de `IPB` / diseño de hechizos en `_build_contextual_reminders()` (reutilizando `_QUERY_CREATION_RE` y excluyendo `_QUERY_COMBAT_INTERRUPT_RE`) sin tocar `GENERATION_SYSTEM_PROMPT`, y (2) la eliminación del ejemplo literal ``(como `tipo`)`` en la Regla 3 de `CSV_TOOL_PLANNER_SYSTEM_PROMPT` para reducir el *negative priming*, conservando intacto el `WARNING` del `tool_guard`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Importa `_QUERY_COMBAT_INTERRUPT_RE` y `_QUERY_CREATION_RE` de `retrieval.py` y añade recordatorio condicional de la Regla 9 (`Auditoría IPB`) en `_build_contextual_reminders()`. |
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Elimina el ejemplo literal ``(como `tipo`)`` de la Regla 3 de `CSV_TOOL_PLANNER_SYSTEM_PROMPT`; conserva `WARNING` en `tool_guard` (línea 751). |
| `agent/tests/unit/test_rules_rag_fidelity.py` | modified | Añade aserciones en `test_generation_user_prompt_omits_fragment_label_and_adds_conditional_reminders` para `TC-C01` (positivo) y `TC-B02` / `TC-F01` / `TC-B01` (negativos). |
| `agent/tests/unit/test_csv_mongo_tool.py` | modified | Actualiza `test_catalog_summary_and_planner_prompt_only_expose_declared_filter_columns` para comprobar la ausencia de ``(como `tipo`)`` y verifica que `validate_filter_columns()` sigue rechazando `'tipo'`. |

## Diff Highlights

- `prompts.py` (`_build_contextual_reminders`):
  ```python
  if _QUERY_CREATION_RE.search(q) and not _QUERY_COMBAT_INTERRUPT_RE.search(q):
      reminders.append(
          "- Auditoría IPB (Regla 9): responde estrictamente en este orden: "
          "(1) señala primero si hay infracción vinculante de acciones según `M` "
          "(`M = 4` o `5` exige `2–3 acciones`, no `1`), "
          "(2) expón la fórmula `IPB = M + AC + N`, "
          "(3) pide al final los parámetros que falten (`AC`, `N`). "
          "Si hay infracción vinculante, no propongas ejemplos ni diseños alternativos."
      )
  ```
- `csv_mongo_tool.py` (`CSV_TOOL_PLANNER_SYSTEM_PROMPT`, Regla 3):
  - `NO uses claves de filtro (como \`tipo\`) en colecciones cuya lista de columnas no las declare` → `NO uses claves de filtro en colecciones cuya lista de columnas no las declare`.

## Tests Added or Updated

- `agent/tests/unit/test_rules_rag_fidelity.py::test_generation_user_prompt_omits_fragment_label_and_adds_conditional_reminders` — verifica que el recordatorio `Auditoría IPB (Regla 9)` se añade en consultas tipo `TC-C01` y no se activa en interrupción en combate (`TC-B02`), conteo de talentos (`TC-F01`) ni consultas generales (`TC-B01`).
- `agent/tests/unit/test_csv_mongo_tool.py::test_catalog_summary_and_planner_prompt_only_expose_declared_filter_columns` — verifica que `CSV_TOOL_PLANNER_SYSTEM_PROMPT` ya no contiene ``(como `tipo`)`` y que `store.validate_filter_columns()` sigue rechazando `'tipo'` cuando la colección no declara esa columna.

## Local Verification

- Commands run: `d:\Github\DMAI\agent\.venv\Scripts\pytest.exe d:\Github\DMAI\agent\tests\unit\test_rules_rag_fidelity.py d:\Github\DMAI\agent\tests\unit\test_csv_mongo_tool.py -q` → `50 passed, 17 warnings in 1.07s`.
- Manual checks: ninguno requerido para esta etapa; la validación con el LLM real (`qwen3-8b-q4ks`) corresponde a `/speckit-bug-test`.

## Deviations from Assessment

Ninguna. (Nota menor: se actualizó la aserción preexistente en `test_catalog_summary_and_planner_prompt_only_expose_declared_filter_columns` que comprobaba literalmente la presencia de ``no uses claves de filtro (como `tipo`)``, como consecuencia directa del cambio aprobado en el assessment.)

## Follow-ups

- Ejecutar `/speckit-bug-test slug=calibration-run21-findings` / Corrida 22 en vivo sobre `qwen3-8b-q4ks` para confirmar que `TC-C01` recupera `2/2`, `TC-F01` se mantiene en `2/2`, `0/0/0/0` en higiene y observar si el `WARNING` `rejected_keys: ['tipo']` desaparece o persiste como varianza residual del modelo 8B.
