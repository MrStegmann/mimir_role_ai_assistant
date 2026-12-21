# Bug Assessment: Fallos y regresiones de la Corrida 2 de calibración (Mimir RAG)

- **Slug**: `calibration-run2-failures`
- **Created**: 2026-12-21
- **Source**: `docs/calibration_results_2.md` (reporte de Corrida 2 cruzado con `docs/AC_Calibration.md` y `docs/calibration_results.md`)
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

Fuente: [calibration_results_2.md](file:///d:/Github/DMAI/docs/calibration_results_2.md) (`2026-12-21`, `15:27:37–15:46:59 +01:00`, duración total `19m 22s`, `19 / 19` casos HTTP `200`, `prompt_version: "rules_rag_v2"`, `RULES_RAG_SCORE_THRESHOLD=0.25`, `RAG_CONTEXT_MAX_CHARS=6000`, `qwen3:4b-q4km`).

- **Resultado global:** Estricto `13 / 38` (`39.2 %` ponderado, `+12.5 pp` vs Corrida 1) | Benevolente `17 / 38` (`49.2 %` ponderado) — sigue en **NO-GO** (`< 70 %`).
- **Mejoras confirmadas:** Bloque C saltó de `0.0 %` a `83.3 %` (`TC-C03` `Eco de Serenidad` exacto con formateador determinista en `21.7 s`, `TC-C02` CD mínimo `4 turnos`, `TC-C01` infracción IPB); `TC-B01` eliminó contradicción/inversión; `TC-F03` eliminó el secuestro por `arcane_spells.csv`; `TC-D02` corrigió el acrónimo `CD`.
- **Incidencias y regresiones prioritarias:**
  1. **Dos errores `temporary_unavailable`:** `TC-B02` (`invalid_structured_output`, `47.6 s`) y `TC-D03` (`inference_timeout`, `102.8 s`). Ambos registraron `llm_invoked: false` en el log pese a consumir `46.5 s` y `101.6 s` de `generation_ms`.
  2. **Latencia media elevada (`61.1 s/consulta`, `19m 22s` total):** picos en `TC-A01` (`140.0 s`), `TC-B03` (`124.7 s`), `TC-C01` (`109.5 s`), `TC-D03` (`102.8 s`), `TC-F02` (`91.8 s`), `TC-F03` (`79.4 s`).
  3. **Brechas de retrieval en secciones normativas:** `TC-D01` (AdO en runas Tipo 1: no recupera §1.5 ni §3, usa *Ejemplo B*), `TC-E03` (Cordura: recupera guía de Elune en lugar de *Recursos del Sistema v1.0*), `TC-B03` (*Desplazamiento Forzado* termina en `no_data_cutoff`).
  4. **Falsos positivos del verificador de fidelidad:** `TC-E02` (regresión: párrafo 1 exacto + párrafo 2 contradictorio e inventado, marcado `supported: true, unsupported_count: 0`), `TC-E03` (sustitución de entidad: Cordura exclusiva de Elune), `TC-D01` (afirma "No" sin regla).
  5. **Fallos de prompt / adherencia:** `TC-F01` (usa siglas inglesas `DEX`, `WIS`, `CHA` en lugar de `DES`, `SAB`, `CAR`), `TC-A03` (no aclara que la regla no consta en el CSV limitado), `TC-F03` (monólogo en personaje mezclando 4 fragmentos aleatorios ante meta-instrucción sin pregunta concreta).
  6. **Detalle cosmético menor:** `TC-C03` muestra `` `- (Espíritu)` `` en el campo `Efecto Principal`.

## Symptom

Aunque bajar `RULES_RAG_SCORE_THRESHOLD` a `0.25` y habilitar el formateador determinista elevó el Bloque C a `83.3 %`, el subgrafo `rules_rag` falla en disponibilidad en 2 de 19 casos (`invalid_structured_output` y `inference_timeout`), duplica la latencia media a `61.1 s`, no recupera secciones normativas clave en consultas de runas/recursos/movimiento forzado y aprueba borradores con autocontradicciones o sustituciones de entidad (`supported: true`). Se esperaba respuesta estable HTTP `200` sin `temporary_unavailable`, latencia acotada, recuperación de la sección normativa correspondiente y rechazo confiable de contradicciones/alucinaciones.

## Reproduction

1. Levantar el servicio limpio sin `--reload` con `qwen3:4b-q4km` (`OLLAMA_THINK=false`, `OLLAMA_TEMPERATURE=0.2`, `OLLAMA_TIMEOUT_SECONDS=180.0`, `LLM_GENERATION_TIMEOUT_SECONDS=120`, `RULES_RAG_SCORE_THRESHOLD=0.25`, `RULES_RAG_PER_QUERY_K=5`, `RULES_RAG_TOTAL_K=6`, `RAG_CONTEXT_MAX_CHARS=6000`).
2. Ejecutar las 19 consultas de los Bloques A–F contra `POST http://127.0.0.1:8000/agent/query` con `session_key` única por caso (`admin:cal2_<ts>_tc_xxx`).
3. Observar:
   - `TC-B02`: `decision: temporary_unavailable`, `error_code: invalid_structured_output`, `generation_ms: 46497.1`.
   - `TC-D03`: `decision: temporary_unavailable`, `error_code: inference_timeout`, `generation_ms: 101556.95`.
   - `TC-A01`/`TC-B03`/`TC-C01`: latencias de `109–140 s`.
   - `TC-E02`: respuesta con párrafo 1 exacto y párrafo 2 contradictorio marcada `supported: true`.
   - `TC-D01`, `TC-E03`, `TC-B03`, `TC-F01`, `TC-A03`, `TC-F03`: mismos síntomas documentados en [calibration_results_2.md](file:///d:/Github/DMAI/docs/calibration_results_2.md).

- `[NEEDS CLARIFICATION: Confirmar el texto exacto de la respuesta JSON cruda de Ollama en TC-B02 que disparó StructuredOutputError (actualmente no se loguea en fidelity.py)]`
- `[NEEDS CLARIFICATION: Confirmar en logs de la Corrida 2 si el timeout de TC-D03 ocurrió en csv_tool, generate_draft o verify_fidelity]`

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/fidelity.py:21-72` — `verify_fidelity()` invoca `call_llm_generate(..., options={"num_predict": 512})` **sin modo JSON/schema de Ollama** (`format`), puede truncar JSON cuando hay múltiples `unsupported_claims` y ante cualquier `StructuredOutputError` lanza `RulesRAGUnavailableError("invalid_structured_output")` sin reintento de reparación ni log del extracto inválido.
- `agent/src/dmai_agent/llm/ollama_client.py:155-205` — `OllamaLLMClient.generate()` no acepta ni reenvía el parámetro `format` de Ollama (`/api/chat`) para forzar salida JSON estructurada.
- `agent/src/dmai_agent/graph/rules_rag/schemas.py:251-273` — `parse_model_json()` busca el primer objeto `{...}` decodificable sin tolerar JSON truncado por `num_predict` ni reportar un fragmento diagnóstico.
- `agent/src/dmai_agent/api/app.py:226-244` — `settings.rag_context_max_chars` se pasa a `AgentWorkflow`, pero **no** se pasa a `build_rules_rag_subgraph(...)`.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:96-154` — `build_generation_user_prompt()` y `build_fidelity_user_prompt()` incluyen el texto completo de todos los chunks (`item.text.strip()`) sin límite de caracteres, inflando el tamaño de prompt para `qwen3:4b-q4km` tanto en generación como en verificación.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:296-306` — `_node_retrieve_merge()` llama a `self.csv_tool.resolve_query_with_status(..., timeout_seconds=max(self.retrieval_timeout_seconds, 45.0))` antes de generar, incluso en consultas sin intención de hechizos/CSV (`json_fallback_empty` en `TC-A01`/`TC-D01`, `tool_called_empty` en `TC-F03`).
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:655-680` — En el bloque `except` que mapea excepciones a `temporary_unavailable`, se reconstruye `result` desde `initial` (donde `llm_invoked=False`), ocultando en el log que el LLM sí fue invocado durante el fallo (`TC-B02`, `TC-D03`).
- `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py:55-70` — `construct_autonomous_queries()` devuelve `[cleaned_query]` sin descomponer preguntas compuestas cuando `needs_history` es `False` (ej. `TC-E03`: Cordura + Qi/Sha).
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:40-108` — `retrieve_and_merge()` aplica búsqueda pura con `filters=None` y orden por score RRF (`>= 0.25`) sin reranking ni priorización de secciones normativas frente a ejemplos ilustrativos (`TC-D01`, `TC-E03`, `TC-B03`).
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:23-32` — `FIDELITY_SYSTEM_PROMPT` concentra en un solo pase JSON todas las auditorías (cifras, contradicciones, inversión sujeto/objeto, sustitución de entidad, ejemplos vs reglas), lo que un modelo de 4B (`qwen3:4b-q4km`) falla en `TC-E02`/`TC-E03`/`TC-D01`.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:34-67` — `GENERATION_SYSTEM_PROMPT` no fija las siglas oficiales de atributos (`DES`, `SAB`, `CAR`) ni una pauta explícita para meta-instrucciones sin pregunta concreta (`TC-F03`), y la regla 7 necesita mayor claridad para premisas restringidas (`TC-A03`).
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:918-947` — La ruta de fallback determinista y el estado `json_fallback_empty` se ejecutan cuando el planner JSON no devuelve llamadas útiles, añadiendo latencia previa a la generación.

## Root Cause Hypothesis

Los problemas de la Corrida 2 provienen de cuatro causas raíz independientes pero acopladas en `rules_rag` bajo un modelo local de 4B (`qwen3:4b-q4km`): **(1) Salida estructurada frágil sin modo JSON ni presupuesto suficiente** en `verify_fidelity()` (`ollama_client.py` no reenvía `format`, `num_predict=512` trunca listas largas de `unsupported_claims`, y no hay reintento único ni log diagnóstico ante `StructuredOutputError`), lo que explica `TC-B02`; **(2) Presupuesto de contexto y cadena secuencial de llamadas LLM sin acotar** (`RAG_CONTEXT_MAX_CHARS` no llega a `rules_rag`, se incluyen 4–5 chunks completos en generación + verificación + eventual reintento, y `csv_tool` ejecuta planner LLM incluso en consultas sin señal de tabla/hechizo), lo que explica la latencia media de `61.1 s` y el `inference_timeout` en `TC-D03` (además del bug de telemetría `llm_invoked: false` en `subgraph.py:678`); **(3) Recuperación plana sin descomposición ni reranking**, que favorece ejemplos narrativos o guías tangenciales sobre secciones normativas en `TC-D01`, `TC-E03` y `TC-B03`; y **(4) Sobrecarga de prompt/verificación en `qwen3:4b-q4km`**, que permite falsos `supported=true` ante autocontradicciones (`TC-E02`) y omite restricciones como siglas oficiales (`DES`/`SAB`/`CAR` en `TC-F01`), premisas restringidas (`TC-A03`) y meta-instrucciones vacías (`TC-F03`). **Confianza: alta** para (1) y (2) (confirmadas directamente en código); **media-alta** para (3) y (4) (consistentes con las trazas y prompts actuales, pendientes de verificación empírica en Corrida 3).

## Proposed Remediation

**Preferred**: Abordar la remediación en cuatro bloques ordenados por impacto y riesgo:

1. **Estabilidad de salida estructurada y observabilidad (`TC-B02` + telemetría):**
   - Añadir soporte opcional de `format` (ej. `"json"` o JSON schema de `FidelityVerdict` / `AutonomousQuerySet`) en `OllamaLLMClient.generate()` y `call_llm_generate()`.
   - En `verify_fidelity()`, activar `format` estructurado, ampliar `num_predict` (p. ej. `768–1024`) o limitar `unsupported_claims` a las 3 fallas más críticas, añadir **1 reintento de reparación** ante `StructuredOutputError` y registrar el `stage`, `raw_preview` (sanitizado) y `error` antes de escalar a `invalid_structured_output`.
   - En `subgraph.py` (`_node_*` / `ainvoke`), rastrear `llm_invoked` y el nodo activo (`active_node`) en una variable local/contexto antes del `except` para que `temporary_unavailable` registre correctamente si el LLM fue invocado y qué etapa falló/agotó el timeout.

2. **Control de presupuesto de contexto y latencia (`TC-D03` + media `61.1 s`):**
   - Conectar `context_max_chars=settings.rag_context_max_chars` (y valorar `4000–4500` o `rules_rag_total_k=4–5`) en `build_rules_rag_subgraph(...)` y aplicarlo de forma determinista en `build_generation_user_prompt()` y `build_fidelity_user_prompt()` (truncado limpio por chunk o exclusión de chunks de cola menos relevantes).
   - Cortocircuitar el planner LLM de `csv_tool` cuando la consulta no tenga señales de hechizo/tabla/listado ni mencione nombres del catálogo, eliminando llamadas innecesarias (`json_fallback_empty` en `TC-A01`/`TC-D01`).
   - Revisar `rules_rag_verify_timeout_seconds` y el presupuesto total por solicitud para que la peor ruta (2 intentos) no supere `LLM_GENERATION_TIMEOUT_SECONDS` / `AGENT_API_TIMEOUT_SECONDS` de forma silenciosa.

3. **Calidad de retrieval (`TC-D01`, `TC-E03`, `TC-B03`):**
   - Evaluar descomposición determinista o ligera de consultas compuestas con conectores (`"y"`, `";"` entre dos mecánicas) en `query_rewriting.py` para recuperar por separado cada entidad (ej. Cordura + Qi/Sha en `TC-E03`).
   - Incorporar boosting/reranking ligero por coincidencia léxica de título/encabezado/normativa (penalizando bloques de *Ejemplo* frente a secciones de reglas/matrices cuando la pregunta es normativa en `TC-D01`).

4. **Endurecimiento del verificador y prompts (`TC-E02`, `TC-E03`, `TC-F01`, `TC-A03`, `TC-F03`, `TC-C03`):**
   - Ajustar `FIDELITY_SYSTEM_PROMPT` con una comprobación explícita de dos puntos de fallo observados: (a) contradicción interna entre párrafos/oraciones del propio borrador (`TC-E02`) y (b) atribución de un recurso/regla a una entidad o clase distinta a la del fragmento (`TC-E03`).
   - En `GENERATION_SYSTEM_PROMPT`, añadir explícitamente las siglas oficiales en español (`DES`, `SAB`, `CAR`, nunca `DEX`, `WIS`, `CHA` en `TC-F01`), reforzar el rechazo literal cuando la fuente está restringida por el usuario (`TC-A03`) y añadir una regla breve para responder con una aclaración directa (sin improvisar lore/reglas) cuando el mensaje sea una meta-instrucción sin pregunta concreta (`TC-F03`).
   - Corregir el detalle cosmético `` `- (Espíritu)` `` en el formateador determinista de hechizos (`TC-C03`) y sincronizar `docs/AC_Calibration.md` respecto al conteo actual de talentos (`42`).

**Alternatives**:
- *Subir el modelo local (p. ej. a un 7B/8B/14B)*: mejoraría comprensión normativa y fidelidad de un solo golpe, pero empeoraría aún más la latencia si corre en CPU o con poca VRAM; no resuelve la ausencia de `format="json"` ni la falta de cap de contexto en `rules_rag`.
- *Volver a subir `RULES_RAG_SCORE_THRESHOLD` a `0.48`*: reduciría latencia de inmediato, pero revertiría las ganancias críticas del Bloque C (`83.3 %` → `0 %`).

**Files likely to change**:
- `agent/src/dmai_agent/llm/ollama_client.py`
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py`
- `agent/src/dmai_agent/graph/rules_rag/schemas.py`
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py`
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py`
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py`
- `agent/src/dmai_agent/graph/spell_formatter.py`
- `agent/src/dmai_agent/api/app.py`
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `docs/AC_Calibration.md`

**Tests to add or update**:
- Unit test en `verify_fidelity()` para: (a) envío de `format` estructurado a Ollama, (b) reparación/reintento único ante salida JSON malformada o truncada, (c) fail-closed `invalid_structured_output` si el reintento también falla.
- Unit test en `subgraph.py` verificando que `temporary_unavailable` conserva `llm_invoked=True` y registra la etapa (`active_node`) si la excepción ocurre tras invocar el LLM.
- Unit test de truncado de evidencia en `build_generation_user_prompt()` y `build_fidelity_user_prompt()` respetando `context_max_chars`.
- Unit test de bypass del planner LLM de `csv_tool` para consultas puras de reglas sin señales de hechizo/tabla.
- Tests de regresión de prompt/formato para siglas oficiales (`DES`/`SAB`/`CAR`), `TC-C03` (`Efecto Principal` sin `` `- (Espíritu)` ``) y `TC-E02` (borrador autocontradictorio).
- Corrida 3 de calibración (19/19 casos) para validar latencia media, 0 `temporary_unavailable` y mejora en el % ponderado.

## Risks & Considerations

- **Cambios en `OllamaLLMClient.generate()`:** mantener `format` como parámetro opcional (`None` por defecto) y respetar `_accepts_kwarg(...)` en `call_llm_generate` / `DeterministicLLMClient` para no romper dobles de prueba ni clientes existentes.
- **Riesgo de truncar reglas clave al aplicar `context_max_chars`:** el truncado debe hacerse a nivel de chunk completo/párrafo y preservando siempre los chunks de mayor score (y cualquier sección normativa boosteada).
- **Falso negativo en bypass de `csv_tool`:** un gate demasiado agresivo podría ocultar hechizos consultados sin la palabra "hechizo"; debe preservar siempre el lookup determinista por coincidencia de título si no hay match previo.
- **Strictness del verificador en 4B:** endurecer `FIDELITY_SYSTEM_PROMPT` en exceso puede incrementar `no_data_cutoff` falsos (como `TC-A01`/`TC-B03`/`TC-F02`), por lo que conviene validar en Corrida 3 tanto tasa de falsos positivos como de falsos negativos.
- **Observabilidad y seguridad:** al loguear `raw_preview` ante `StructuredOutputError`, truncar a longitud acotada y evitar exponer fragmentos completos del manual o PII.

## Open Questions

- [NEEDS CLARIFICATION: Confirmar el valor deseado para `RAG_CONTEXT_MAX_CHARS` efectivo en `rules_rag` (¿mantener `6000` o probar `4000–4500` para bajar la latencia media desde `61.1 s`?).]
- [NEEDS CLARIFICATION: Confirmar si el detalle de `docs/AC_Calibration.md` (`42` talentos actuales vs `39/33` citados) se actualiza en el mismo fix o en un PR documental separado.]
- [NEEDS CLARIFICATION: ¿Priorizar los 4 bloques en un solo `/speckit-bug-fix` o aplicar primero solo Estabilidad (`TC-B02`) + Latencia/Contexto (`TC-D03`) y medir Corrida 3 antes de tocar retrieval/verificador?]
