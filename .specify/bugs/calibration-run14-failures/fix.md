# Bug Fix: Corrida 14 (`qwen3.5:4b`) — Truncación en salidas estructuradas, HTTP 400 sin diagnóstico, fuga CSV en `TC-C01` y saneamiento incompleto

- **Slug**: calibration-run14-failures
- **Fixed**: 2026-12-23
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Se aplicaron las cuatro correcciones estructurales propuestas en la evaluación: separación de truncaciones estructuradas (`OllamaTruncatedError`) respecto a `TRUNCATION_NOTICE` y logging acotado de cuerpos de error `HTTPStatusError`; centralización de presupuestos `num_predict` en `Settings` con un prompt/esquema de `fidelity_verify` más compacto; unificación de la guarda analítica en `is_analytical_or_rules_query()` reutilizando `has_math_signal()` antes del planner y fallback CSV; y saneamiento de `Fragmento N` suelto y nombres de archivo internos (`*.csv`/`*.md`) no mencionados en `query`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/llm/ollama_client.py` | modified | Añade `OllamaTruncatedError(OllamaResponseError)`, lanza el error tipado cuando `done_reason == "length"` y `format is not None` sin anexar `TRUNCATION_NOTICE`, y registra `response_excerpt` (máx. 400 chars), `prompt_chars`, `options` y `has_format` en `httpx.HTTPStatusError` (en `generate()` y `generate_with_tools()`). |
| `agent/src/dmai_agent/config.py` | modified | Añade `rules_rag_draft_num_predict` (default `1536`), `rules_rag_fidelity_num_predict` (default `2048`) y `csv_planner_num_predict` (default `256`) con alias de variables de entorno. |
| `agent/src/dmai_agent/graph/rules_rag/fidelity.py` | modified | Sube `_FIDELITY_NUM_PREDICT` a `2048`, parametriza `num_predict`, mapea `OllamaTruncatedError` a `RulesRAGUnavailableError("output_truncated", ...)` y añade descripciones compactas manteniendo `extra="forbid"`. |
| `agent/src/dmai_agent/graph/rules_rag/generation.py` | modified | Introduce `_DRAFT_NUM_PREDICT = 1536` y parámetro opcional `num_predict` en `generate_draft()` y `regenerate_once()`. |
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Compacta `FIDELITY_SYSTEM_PROMPT` para priorizar hallazgos `contradicted`/`invented` y cálculos aritméticos/comparaciones numéricas con `claim`/`reason` breves (1 frase). |
| `agent/src/dmai_agent/graph/rules_rag/subgraph.py` | modified | Acepta `draft_num_predict` y `fidelity_num_predict`, los propaga a generación, `math_eval`, verificación y regeneración, y pasa `query` a `verify_output()`. |
| `agent/src/dmai_agent/api/app.py` | modified | Propaga `settings.csv_planner_num_predict`, `settings.rules_rag_draft_num_predict` y `settings.rules_rag_fidelity_num_predict`. |
| `agent/src/dmai_agent/graph/spell_formatter.py` | modified | Amplía `_ANALYTICAL_QUERY_RE` (`calcul\w*`, `audit\w*`, `ipb`, `sin compensacion`, `M=/AC=/N=`) y reutiliza `has_math_signal()` cuando la consulta no es un listado explícito. |
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Parametriza `planner_num_predict` (default `256`), consulta `is_analytical_or_rules_query()` en `_has_csv_planner_signal()` y corta el fallback determinista cuando `analytical_query and not explicit_listing`. |
| `agent/src/dmai_agent/security/output_guard.py` | modified | Amplía `_FRAGMENT_REF_RE` a `Fragmento N` suelto, añade `query: str | None = None` a `verify_output()` y redacta nombres de archivo `*.csv`/`*.md` no citados en `query` (respetando URLs y menciones explícitas). |
| `agent/tests/unit/test_ollama_client.py` | added test | Cubre `OllamaTruncatedError` con `format` sin `TRUNCATION_NOTICE` y logging acotado de `HTTP 400`. |
| `agent/tests/unit/test_rules_rag_fidelity.py` | added/updated test | Actualiza `num_predict` esperado a `2048`; añade pruebas para `output_truncated` y saneamiento/preservación de `Fragmento 5` y `shadow_spells.csv`. |
| `agent/tests/unit/test_rules_rag_subgraph.py` | updated test | Actualiza `num_predict` esperado de `generate_draft` a `1536`. |
| `agent/tests/unit/test_spell_formatter.py` | added test | Verifica que `TC-C01` evita planner y formatter CSV mientras `"Lista los 5 hechizos con coste >= 20"` permanece en el flujo CSV. |

## Diff Highlights (optional)

- `ollama_client.py`:
  ```python
  if done_reason == "length":
      if format is not None:
          raise OllamaTruncatedError(
              "La respuesta estructurada de Ollama alcanzó el límite de longitud (done_reason='length')."
          )
      return _clean_truncated_response(cleaned_content)
  ```
- `fidelity.py`:
  ```python
  except OllamaTruncatedError as exc:
      raise RulesRAGUnavailableError("output_truncated", str(exc)) from exc
  ```
- `spell_formatter.py`:
  ```python
  if not is_spell_list_query(query):
      from dmai_agent.tools.math_tool import has_math_signal

      if has_math_signal(query):
          return True
  ```

## Tests Added or Updated

- `agent/tests/unit/test_ollama_client.py::test_ollama_client_raises_truncated_error_for_structured_format_without_notice` — verifica que truncación con `format` lanza `OllamaTruncatedError` sin `TRUNCATION_NOTICE`.
- `agent/tests/unit/test_ollama_client.py::test_ollama_client_logs_bounded_http_error_excerpt_and_options` — verifica `response_excerpt` acotado, `prompt_chars` y `options` en `HTTP 400`.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_verify_fidelity_maps_ollama_truncated_error_to_output_truncated` — verifica distinción entre truncación (`output_truncated`) y `invalid_structured_output`.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_output_guard_strips_bare_fragment_and_unmentioned_filenames` — verifica redacción de `Fragmento 5` y `shadow_spells.csv` cuando faltan en `query`, y preservación cuando el usuario los cita.
- `agent/tests/unit/test_spell_formatter.py::test_analytical_calculation_and_audit_query_bypasses_csv_planner_and_formatter` — verifica que `TC-C01` no activa el planner ni el formatter CSV, mientras listados con aritmética sí se mantienen como CSV.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_verify_fidelity_passes_json_schema_format_and_repairs_once` — actualizado al nuevo default `num_predict=2048`.
- `agent/tests/unit/test_rules_rag_subgraph.py::test_subgraph_forces_deterministic_temperature_for_every_llm_step` — actualizado al nuevo default `num_predict=1536`.

## Local Verification

- Commands run: `.\.venv\Scripts\pytest.exe tests/unit/test_ollama_client.py tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_generation.py tests/unit/test_rules_rag_config.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_spell_formatter.py tests/unit/test_csv_mongo_tool.py tests/unit/test_harness_security.py -q` → `1 failed, 140 passed, 17 warnings in 2.41s`.
- Fallo preexistente no relacionado con este fix: `tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset` (espera `0.48`, pero `Settings.effective_rules_rag_score_threshold` devuelve `0.25` según la calibración Qdrant RRF ya presente en `config.py`).
- Manual checks: no se ejecutó calibración E2E (Corrida 15) contra Ollama en este paso.

## Deviations from Assessment

- Se añadió `query: str | None = None` en las llamadas a `verify_output()` dentro de `subgraph.py`, pero no se modificó `workflow.py` (el assessment lo marcaba como opcional).
- En `output_guard.py`, los nombres de archivo internos (`*.csv`/`*.md`) no mencionados en `query` se sustituyen por `[archivo omitido]`, alineando el comportamiento con las redacciones PII existentes (`[correo redactado]`, `[teléfono redactado]`).

## Follow-ups

- Ejecutar la calibración E2E (Corrida 15) con `qwen3.5:4b` para capturar el cuerpo real del `HTTP 400` en `TC-D03` (si persiste) y decidir si se promueve `qwen3.5:4b` o se revierte a `qwen3:4b-q4km`.
- Corregir por separado el test obsoleto `tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset` para alinearlo con el umbral RRF vigente (`0.25`).
