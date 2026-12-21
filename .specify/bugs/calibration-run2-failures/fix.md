# Bug Fix: Fallos y regresiones de la Corrida 2 de calibración (Mimir RAG)

- **Slug**: calibration-run2-failures
- **Fixed**: 2026-12-21
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Se aplicaron los cuatro bloques de remediación propuestos en `assessment.md` para estabilizar la salida estructurada de `verify_fidelity()` (con `format` JSON schema, `num_predict=1024`, reintento único de reparación y telemetría precisa de `llm_invoked`/`active_node`), hacer efectivo el presupuesto `RAG_CONTEXT_MAX_CHARS` en `rules_rag`, evitar llamadas innecesarias al planner LLM de `csv_tool` en consultas puras de reglas, añadir descomposición determinista de consultas compuestas y reranking normativo en contexto, endurecer los prompts de generación/verificación y corregir el marcador cosmético `` `- (Espíritu)` `` en `spell_formatter.py`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/llm/ollama_client.py` | modified | Soporte opcional de `format` (string o JSON schema) en `OllamaLLMClient.generate()`, `DeterministicLLMClient.generate()` y `call_llm_generate()`. |
| `agent/src/dmai_agent/graph/rules_rag/fidelity.py` | modified | Activado `format=FidelityVerdict.model_json_schema()`, `num_predict=1024`, `context_max_chars`, 1 reintento de reparación ante `StructuredOutputError` (respetando timeout restante) y log sanitizado de `raw_preview`. |
| `agent/src/dmai_agent/graph/rules_rag/generation.py` | modified | Propagado `context_max_chars` opcional en `generate_draft()` y `regenerate_once()`. |
| `agent/src/dmai_agent/graph/rules_rag/subgraph.py` | modified | Conectado `context_max_chars` (default `6000`) y añadido tracking por invocación (`ContextVar`) de `active_node` y `llm_invoked` para que `temporary_unavailable` conserve ambos campos en el resultado/log. |
| `agent/src/dmai_agent/api/app.py` | modified | Pasado `context_max_chars=settings.rag_context_max_chars` a `build_rules_rag_subgraph(...)`. |
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Añadido `_has_csv_planner_signal()` para omitir el planner LLM en consultas puras de reglas sin señales de hechizo/lista/tabla/catálogo, preservando el fallback determinista. |
| `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py` | modified | Añadido `_split_compound_query()` determinista (sin llamada extra al LLM) para consultas compuestas con `needs_history=False`. |
| `agent/src/dmai_agent/graph/rules_rag/retrieval.py` | modified | Añadido `rerank_evidence_for_prompt()` con ajuste léxico/normativo suave (±0.03) que prioriza secciones normativas sobre bloques `Ejemplo`, preservando el orden estricto por `score` en `EvidenceBundle`. |
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Aplicado presupuesto `context_max_chars` y `rerank_evidence_for_prompt()` en los prompts de evidencia; endurecido `FIDELITY_SYSTEM_PROMPT` (contradicción interna entre párrafos y sustitución de entidad/clase) y `GENERATION_SYSTEM_PROMPT` (siglas `FUE/DES/CON/INT/SAB/CAR`, premisas restringidas y meta-instrucciones sin pregunta concreta). |
| `agent/src/dmai_agent/graph/spell_formatter.py` | modified | Limpiados placeholders vacíos como `- (Espíritu)` en `_escape_md_block()` para renderizar `No especificado en el manual`. |
| `agent/tests/unit/test_rules_rag_fidelity.py` | added tests | Verificación de envío de `format`, reparación en 2.º intento, truncado por `context_max_chars` y reglas de siglas/meta-instrucciones. |
| `agent/tests/unit/test_rules_rag_subgraph.py` | added test | Preservación de `llm_invoked=True` y `active_node="fidelity_verify"` ante `invalid_structured_output`. |
| `agent/tests/unit/test_rules_rag_query_rewriting.py` | added test | División determinista de consulta compuesta (`Cordura` + `Qi o Sha`). |
| `agent/tests/unit/test_rules_rag_retrieval.py` | added test | `EvidenceBundle` mantiene orden por `score` y `rerank_evidence_for_prompt()` prioriza sección normativa sobre `Ejemplo B`. |
| `agent/tests/unit/test_spell_formatter.py` | added test | Limpieza de `- (Espíritu)` en `format_single_spell()`. |
| `agent/tests/unit/test_csv_mongo_tool.py` | added/updated test | Bypass del planner LLM para consultas puras de reglas y actualización de consulta de prueba en `json_fallback_empty`. |

## Diff Highlights

- `ollama_client.py`: `payload["format"] = format` solo cuando `format is not None`, manteniendo compatibilidad hacia atrás via `_accepts_kwarg(..., "format")`.
- `fidelity.py`: primer pase con `format=FidelityVerdict.model_json_schema()` y `num_predict=1024`; si falla `extract_structured_output`, registra `raw_preview` truncado (300 chars) y ejecuta un único reintento de reparación si queda `>= 1.0 s` de timeout.
- `subgraph.py`: `_INVOCATION_TRACKER` (`ContextVar`) registra `active_node` y `llm_invoked` de forma segura para ejecuciones concurrentes.
- `prompts.py` + `retrieval.py`: `_apply_evidence_budget()` ordena con `rerank_evidence_for_prompt()` y trunca limpiamente al límite `context_max_chars` sin romper el invariante de `score` descendente de `EvidenceBundle`.

## Tests Added or Updated

- `agent/tests/unit/test_rules_rag_fidelity.py::test_verify_fidelity_passes_json_schema_format_and_repairs_once` — confirma envío de JSON schema, `num_predict=1024` y reparación en un único reintento.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_evidence_prompts_respect_context_max_chars` — confirma truncado determinista de chunks de cola en generación y verificación.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_prompts_define_version_and_hardened_guardrails` — verifica siglas `DES`/`SAB`/`CAR` y regla de meta-instrucciones.
- `agent/tests/unit/test_rules_rag_subgraph.py::test_temporary_unavailable_preserves_llm_invoked_and_logs_active_node` — confirma telemetría correcta de `llm_invoked=True` y `active_node`.
- `agent/tests/unit/test_rules_rag_query_rewriting.py::test_compound_query_splits_deterministically_without_llm` — confirma división de preguntas compuestas sin llamada al LLM.
- `agent/tests/unit/test_rules_rag_retrieval.py::test_reranking_prefers_normative_section_over_example_block` — confirma preservación de invariante de `EvidenceBundle` y priorización normativa en prompt.
- `agent/tests/unit/test_spell_formatter.py::test_format_single_spell_cleans_dash_placeholder_effect` — confirma eliminación de `` `- (Espíritu)` ``.
- `agent/tests/unit/test_csv_mongo_tool.py::test_resolve_query_bypasses_llm_planner_for_pure_rules_query` — confirma bypass del planner LLM en consultas puras de reglas.
- `agent/tests/unit/test_csv_mongo_tool.py::test_unanchored_spells_json_fallback_blocked_on_meta_instruction_and_status_accurate` — usa consulta con señal explícita de hechizos para la aserción de `json_fallback_empty` (manteniendo el bypass de `TC-F03`).

## Local Verification

- Commands run:
  - `cd agent; .venv\Scripts\python.exe -m pytest tests/unit/test_ollama_client.py tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_query_rewriting.py tests/unit/test_rules_rag_retrieval.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_spell_formatter.py tests/unit/test_csv_mongo_tool.py -q` → **111 passed, 2 failed** (ambos fallos preexistentes y ajenos al fix: ver abajo).
- Fallos preexistentes observados (no modificados):
  1. `tests/unit/test_rules_rag_subgraph.py::test_generation_and_fidelity_never_see_history` — busca el literal `"dm-ai"` en `GENERATION_SYSTEM_PROMPT`, que actualmente usa la persona `"Mímir"`.
  2. `tests/unit/test_csv_mongo_tool.py::test_ingest_csv_directory_imports_real_manual_csvs` — espera colección `"strength_skills"`, pero el archivo real en `docs/manual` está nombrado `cat_logo_de_habilidades_de_fuerza.csv`.
- Manual checks: no se ejecutó aún la Corrida 3 de calibración contra Ollama en vivo.

## Deviations from Assessment

- **Reranking fuera de `EvidenceBundle`:** `EvidenceBundle` valida estrictamente que `items` esté ordenado por `score` descendente; por ello se mantuvo `retrieve_and_merge()` ordenado por `score` y se aplicó el ajuste normativo/léxico en `rerank_evidence_for_prompt()` al construir el prompt en `prompts.py`, sin falsear puntuaciones.
- **`docs/AC_Calibration.md`:** no se modificó en este fix para mantener el cambio acotado al runtime y tests; queda como follow-up documental.
- **Presupuesto `RAG_CONTEXT_MAX_CHARS`:** se mantuvo conectado a `settings.rag_context_max_chars` (default actual `6000`) para poder ajustarlo por entorno (`4000–4500`) en la Corrida 3 sin cambiar código.

## Follow-ups

- Ejecutar **Corrida 3 de calibración (19/19 casos)** con `/speckit-bug-test slug=calibration-run2-failures` para medir `0` `temporary_unavailable`, latencia media, recuperación en `TC-D01`/`TC-E03`/`TC-B03` y falsos positivos de `verify_fidelity()`.
- Valorar ajustar `RAG_CONTEXT_MAX_CHARS=4500` en `.env` si la latencia media sigue elevada en Corrida 3.
- Actualizar en un cambio separado los dos tests preexistentes (`"dm-ai"` vs `"Mímir"` y `"strength_skills"` vs `cat_logo_de_habilidades_de_fuerza.csv`) y sincronizar el conteo de talentos (`42`) en `docs/AC_Calibration.md`.
