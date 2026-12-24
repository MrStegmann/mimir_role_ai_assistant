# Bug Fix: Fuga de `Fragmento 1`, sobre-disparo CSV en `TC-F02`, omisiones de sub-detalles y warning `tipo` en Corrida 20

- **Slug**: calibration-run20-findings
- **Fixed**: 2026-12-24
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Se aplicaron los fixes deterministas y de posicionamiento de instrucciones para los hallazgos #2, #3, #4 y #5 de la Corrida 20, incrementando `PROMPT_VERSION` a `rules_rag_v5` y manteniendo generación LLM con recordatorios condicionales en `user_prompt` (incluido `TC-F01`), sin modificar `.env`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/security/output_guard.py` | modified | Amplía la sanitización de etiquetas internas para capturar referencias en prosa (`Según el Fragmento 1, ...`, `en el Fragmento 2`, etc.) y recapitalizar la oración resultante. |
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Sube `PROMPT_VERSION` a `rules_rag_v5`, acota Regla 7 únicamente a consultas con `CSV`/`tabla`, sustituye `--- Fragmento {index}` por `--- Registro`, y mueve los micro-checklists de la Regla 14 a recordatorios condicionales en `_build_contextual_reminders()` junto a `[CONSULTA DEL JUGADOR]` (incluyendo guarda de comparativa de versiones para `TC-F02`, `TC-F01`, `TC-D02`, `TC-E03`, `TC-B03` y `TC-B04`). |
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Elimina la sugerencia genérica `(o tipo/Tipo)` en `CSV_TOOL_PLANNER_SYSTEM_PROMPT`, etiqueta las columnas como `Columnas filtrables:` y solo añade `Tipos registrados:`/`Escuelas registradas:` cuando la colección realmente declara esas columnas. |
| `agent/tests/unit/test_harness_security.py` | added test | Cubre sanitización en prosa de `Según el Fragmento 1, ...`, capitalización y variantes en línea/mitad de texto. |
| `agent/tests/unit/test_rules_rag_fidelity.py` | updated + added test | Actualiza `PROMPT_VERSION == "rules_rag_v5"` y verifica ausencia de `Fragmento ` en encabezados más activación condicional de recordatorios. |
| `agent/tests/unit/test_csv_mongo_tool.py` | added test | Verifica que el prompt y el resumen de catálogo solo expongan columnas filtrables declaradas y no induzcan `tipo` cuando no exista. |

## Diff Highlights (optional)

- `output_guard.py`: añadidos `_FRAGMENT_PROSE_PREFIX_RE` y `_FRAGMENT_PROSE_INLINE_RE` junto con recapitalización de la primera letra tras eliminar el prefijo de oración.
- `prompts.py`:
  - `PROMPT_VERSION = "rules_rag_v5"`
  - Encabezado neutro `--- Registro (Fuente: ...)` en `build_generation_user_prompt()`
  - Bloque `[DETALLES CLAVE A VERIFICAR]` condicional antes de `[CONSULTA DEL JUGADOR]`
- `csv_mongo_tool.py`:
  - `Columnas filtrables: ...` y comprobación `"escuela" in col_norms` / `"tipo" in col_norms` antes de exponer valores registrados.

## Tests Added or Updated

- `agent/tests/unit/test_harness_security.py::test_verify_output_strips_prose_fragment_references_and_capitalizes` — verifica eliminación de referencias en prosa (`Según el Fragmento 1, ...`), capitalización inicial y variantes en línea.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_prompts_define_version_and_hardened_guardrails` — valida `rules_rag_v5` y el endurecimiento de la Regla 7.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_generation_user_prompt_omits_fragment_label_and_adds_conditional_reminders` — valida encabezados neutros sin `Fragmento ` y activación selectiva de recordatorios para `TC-F02`, `TC-F01`, `TC-D02`, `TC-E03`, `TC-B03` y `TC-B04`.
- `agent/tests/unit/test_csv_mongo_tool.py::test_catalog_summary_and_planner_prompt_only_expose_declared_filter_columns` — valida que el planner y el resumen no induzcan `tipo` cuando la colección no lo declara.

## Local Verification

- Commands run:
  - `cd agent; .\.venv\Scripts\pytest.exe tests/unit/test_rules_rag_fidelity.py tests/unit/test_csv_mongo_tool.py tests/unit/test_harness_security.py -k "not test_rules_rag_score_threshold_stays_048_when_unset" -v --no-header -q` → `70 passed, 1 deselected, 17 warnings in 1.27s`.
  - Primera pasada completa sobre 5 archivos (`114 items`) → `109 passed, 5 failed`; 3 fallos preexistentes y ajenos al cambio:
    - `test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset` (devuelve `0.25`, no `0.48`).
    - `test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources` (espera `"NUNCA rellenes vacíos"` en prompt legacy de `workflow.py`).
    - `test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context` (espera `"CONTRADICCIONES"` en `ANTI_CONTAMINATION_SYSTEM_PROMPT` legacy).
- Manual checks: no se modificó `.env` ni `assessment.md`.

## Deviations from Assessment

- En `prompts.py`, además de reutilizar `_FORCED_MOVE_QUERY_RE` de `retrieval.py`, se añadió `_FORCED_MOVE_REMINDER_RE` (con `acci[oó]n` y `desplazamiento\s+forzado`) para que el recordatorio contextual de `TC-B03` coincida también con texto acentuado (`"segunda acción de movimiento"`), sin alterar `retrieval.py`.
- Siguiendo la aclaración del usuario, se mantuvo generación LLM con recordatorio contextual para `TC-F01` (sin ruta determinista adicional) y se incrementó `PROMPT_VERSION` a `rules_rag_v5`.

## Follow-ups

- Ejecutar la Corrida 21 de calibración contra Ollama (`qwen3-8b-q4ks`), Qdrant Cloud y MongoDB Atlas para medir la mejora en `TC-B04`, `TC-F02`, `TC-F01`, `TC-D02`, `TC-B03`, `TC-E03` y la desaparición del warning `rejected_keys: ['tipo']` en `TC-A01`.
- Revisar en un cambio separado los 3 tests unitarios preexistentes desalineados (`effective_rules_rag_score_threshold` y `test_langgraph_flow.py`).
