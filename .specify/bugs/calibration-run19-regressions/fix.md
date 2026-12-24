# Bug Fix: Regresiones de tono, auditoría IPB, coherencia aritmética, versiones y warning CSV en Corrida 19

- **Slug**: calibration-run19-regressions
- **Fixed**: 2026-12-24
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Se aplicaron los cambios deterministas y de prompt acordados en el assessment para resolver los 6 hallazgos de la Corrida 19 (`calibration_results_19.md`), incorporando las dos aclaraciones confirmadas por el usuario: (1) regeneración automática (1 reintento) ante `tone_violation` con mensaje seguro de respaldo si persiste, y (2) prohibición estricta de proponer ejemplos hipotéticos o diseños alternativos cuando la solicitud viola un tope vinculante (`TC-D03`). No se modificó `.env` ni `assessment.md`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/security/output_guard.py` | modified | Añade `SAFE_TONE_BLOCK_MESSAGE`, detección determinista de lenguaje soez/hostil (`_TONE_VIOLATION_RE` → `blocked_reasons=["tone_violation"]`, `failure_type="content"`) y eliminación del prefijo literal `Mímir:` (`mimir_prefix_stripped`). |
| `agent/src/dmai_agent/graph/rules_rag/subgraph.py` | modified | Intercepta `tone_violation` en `_node_fidelity_verify` para forzar 1 regeneración automática; si persiste en el último intento, enruta a `verified` devolviendo `SAFE_TONE_BLOCK_MESSAGE`. |
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Incrementa `PROMPT_VERSION` a `"rules_rag_v4"`. Prohíbe groserías, tono hostil y prefijo `Mímir:` en *Voz y trato*. Amplía Regla 6 (versiones genéricas) y Regla 7 (apertura de negación para CSV huérfano). Separa la revisión de diseño `IPB` en Regla 9 (prohibiendo ejemplos hipotéticos ante topes vinculantes). Compacta Regla 8 y añade micro-checklists en Regla 14 (`TC-F01`, `TC-D02`, `TC-E03`). |
| `agent/src/dmai_agent/graph/rules_rag/retrieval.py` | modified | Añade `_RUNE_PHASE_QUERY_RE` (`TC-D02`: Fase 1 Grabado / Fase 2 Imbución / doble tirada) y `_SANITY_QI_QUERY_RE` (`TC-E03`: Cordura fija/Pre-muerte/Muerte Mental y barra Qi/Sha `-20..+20`, Zen). Refuerza expansión de `_TALENT_COUNT_QUERY_RE` con siglas de los 7 atributos. |
| `agent/src/dmai_agent/graph/rules_rag/fidelity.py` | modified | Añade `_check_arithmetic_consistency()` previo a `_to_verdict` para rechazar ecuaciones `M + AC + N = IPB` y sumas simples `a + b + c = d` con resultado incorrecto. |
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Cambia `failure_type` de `"security"` a `"validation"` cuando `validate_filter_columns()` rechaza columnas desconocidas (p. ej. `tipo`), manteniendo `"security"` para claves reservadas (`_`/`$`). |
| `agent/src/dmai_agent/observability/query_log.py` | modified | Añade `"validation"` al literal `FailureType` para mantener tipado coherente con `csv_mongo_tool.py`. |
| `agent/tests/unit/test_harness_security.py` | modified | Añade tests de bloqueo de lenguaje soez, strip de `Mímir:`, 1 reintento por `tone_violation` + fallback seguro, y diferenciación `security` vs `validation` en `MongoCsvTool`. |
| `agent/tests/unit/test_rules_rag_fidelity.py` | modified | Actualiza assertions de `PROMPT_VERSION == "rules_rag_v4"` y nuevas reglas del prompt; añade test aritmético de `IPB`. |
| `agent/tests/unit/test_rules_rag_retrieval.py` | modified | Añade tests de priorización para `TC-D02` (Fase 1/2 de runas) y `TC-E03` (Cordura y Qi/Sha). |

## Diff Highlights

- **`output_guard.py`**: `_TONE_VIOLATION_RE` con límites de palabra (`\b...\b`) bloquea obscenidades claras en español y frases hostiles como *"no me hagas perder el tiempo con tonterías"* sin afectar términos de lore (`maldición`, `infierno`, `muerte`). `_MIMIR_PREFIX_RE` limpia `Mímir:` al inicio.
- **`subgraph.py`**: `_node_fidelity_verify` detecta `tone_violation` y genera un `FidelityVerdict(supported=False, notes="tone_violation")` para reutilizar el flujo existente de 1 reintento (`_node_regenerate_once`), con fallback determinista a `SAFE_TONE_BLOCK_MESSAGE`.
- **`fidelity.py`**: `_IPB_EQUATION_RE` y `_SIMPLE_SUM3_RE` validan determinísticamente sumas como `M=2 (1d6, promedio 3.5) + AC=0 + N=0 = IPB 1` y añaden `UnsupportedClaim` con el cálculo exacto esperado (`2 + 0 + 0 = 2, no 1`).
- **`prompts.py`**: `PROMPT_VERSION = "rules_rag_v4"`; se usó el título `Revisión de diseño` (en lugar de `Auditoría de diseño`) en la Regla 9 para no colisionar con tests/mocks que distinguen el prompt de generación del de verificación por la subcadena `"auditor"`.

## Tests Added or Updated

- `agent/tests/unit/test_harness_security.py::test_verify_output_blocks_profanity_and_strips_mimir_prefix` — verifica `tone_violation`, `SAFE_TONE_BLOCK_MESSAGE`, limpieza de `Mímir:` y ausencia de falsos positivos en lore.
- `agent/tests/unit/test_harness_security.py::test_rules_rag_regenerates_once_on_tone_violation` — verifica 1 reintento automático y fallback seguro si el segundo borrador persiste con groserías.
- `agent/tests/unit/test_harness_security.py::test_csv_tool_distinguishes_validation_vs_security_failure_type` — verifica que `$where` emita `failure_type="security"` y `tipo` emita `failure_type="validation"`.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_prompts_define_version_and_hardened_guardrails` — verifica `rules_rag_v4`, prohibición de groserías/`Mímir:`, regla 9 de revisión de diseño sin ejemplos hipotéticos y micro-checklists.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_verify_fidelity_rejects_mismatched_ipb_arithmetic` — rechaza `M=2 (1d6, promedio 3.5) + AC=0 + N=0 = IPB 1` y aprueba `= IPB 2`.
- `agent/tests/unit/test_rules_rag_retrieval.py::test_tc_d02_boosts_rune_phase_1_and_2_chunks` — verifica priorización de chunks de Fase 1 (Grabado) y Fase 2 (Imbución).
- `agent/tests/unit/test_rules_rag_retrieval.py::test_tc_e03_boosts_cordura_and_qi_sha_chunks` — verifica priorización de chunks de Cordura (`100`, Pre-muerte, Muerte Mental) y Qi/Sha (`-20` a `+20`, `0` = Zen).

## Local Verification

- Commands run: `.\.venv\Scripts\pytest.exe tests/unit/test_harness_security.py tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_retrieval.py tests/unit/test_rules_rag_generation.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_csv_mongo_tool.py -q` → `136 passed, 1 failed` (`test_rules_rag_score_threshold_stays_048_when_unset`, fallo **preexistente** no relacionado: el valor por defecto actual es `0.25` en lugar de `0.48`).

## Deviations from Assessment

- Se añadió `"validation"` a `FailureType` en `agent/src/dmai_agent/observability/query_log.py` (1 línea) para que el nuevo `failure_type="validation"` de `csv_mongo_tool.py` coincida con la definición de tipos.
- En `GENERATION_SYSTEM_PROMPT` (Regla 9) se tituló **Revisión de diseño** en vez de **Auditoría de diseño** porque varios tests unitarios (`test_rules_rag_subgraph.py`) identifican el prompt de verificación por la subcadena `"auditor"` en `system_prompt.lower()`.

## Follow-ups

- Ejecutar la Corrida 20 de calibración (`/speckit-bug-test slug=calibration-run19-regressions`) contra el servidor real con `.env` ya ajustado (`RULES_RAG_TOTAL_K=6`, `RAG_CONTEXT_MAX_CHARS=7000`) y confirmar `PROMPT_VERSION=rules_rag_v4` en logs.
- Revisar en una tarea aparte el test preexistente `test_rules_rag_score_threshold_stays_048_when_unset` (actualmente espera `0.48` mientras el umbral calibrado es `0.25`).
