# Bug Assessment: Fuga de `Fragmento 1`, sobre-disparo CSV en `TC-F02`, omisiones de sub-detalles y warning `tipo` en Corrida 20

- **Slug**: calibration-run20-findings
- **Created**: 2026-12-24
- **Source**: pasted text + auditoría interna (`docs/calibration_results_20.md`)
- **Verdict**: valid
- **Severity**: medium

## Report (verbatim or summarized)

Tras ejecutar la Corrida 20 (`19/19` casos, commit `201f94b`, `prompt_version: rules_rag_v4`, `qwen3-8b-q4ks`, `RAG_CONTEXT_MAX_CHARS=7000`, `RULES_RAG_TOTAL_K=6`), la puntuación estricta subió a **`28/38 (73.7 %)` — Calibración parcial** y la benevolente a **`36/38 (94.7 %)` — GO**, con `0/3` ceros en Bloque A y `0` problemas de tono/profanidad.

Ignorando el punto 1 (mejoras confirmadas), el análisis cruzado de los hallazgos **2, 3, 4 y 5** de `docs/calibration_results_20.md` detecta:

1. **Hallazgo #2 (Media — fuga de etiqueta interna en `TC-B04`):** El agente respondió literalmente *"Según el Fragmento 1, los hechizos defensivos que fallan no inician su enfriamiento..."*, filtrando una etiqueta interna pese a la Regla 12 y a `_FRAGMENT_REF_RE` en `output_guard.py`.
2. **Hallazgo #3 (Media — sobre-disparo de frase CSV en `TC-F02`):** Ante la consulta genérica *"Compara una regla de v1.0 con su revisión v1.2/v2.0"* (que no menciona ningún CSV), el agente devolvió literalmente *"Esa regla no consta en el CSV."*, desaprovechando los chunks recuperados de `v1.0` y `v1.2` (`1/1 → 0/1`).
3. **Hallazgo #4 (Baja–Media — omisiones parciales de sub-detalles en `qwen3-8b-q4ks`):** Persisten omisiones recurrentes pese a la Regla 14 y al reranking de `retrieval.py`:
   - `TC-F01`: omite desglose numérico por los 7 atributos (`FUE 6`, `DES 7`, `CON 6`, `INT 6`, `VOL 6`, `SAB 4`, `CAR 7`).
   - `TC-D02`: omite contrastar **Fase 1 (Grabado: integridad física)** frente a **Fase 2 (Imbución)**.
   - `TC-B03`: omite `1d20 + Fuerza + Atletismo` y tramos de distancia.
   - `TC-B04`: omite límite de `1` uso defensivo por turno y persistencia en éxito.
   - `TC-E03`: omite *Pre-muerte*, pifia `×2`, *Muerte Mental* en `0` y barra `-20` a `+20` (`Zen = 0`).
4. **Hallazgo #5 (Baja — warning recurrente del planner CSV en `TC-A01`):** Repite el único `WARNING` de C18–C20 (`MongoCsvTool rejected unknown/disallowed filter columns`, `rejected_keys: ['tipo']` en `csv_mongo_tool.py:751`).

## Symptom

El agente RAG (`rules_rag_v4`, `qwen3-8b-q4ks`) filtra referencias en prosa a etiquetas internas (`"Según el Fragmento 1"`), dispara la plantilla de negación CSV (`"Esa regla no consta en el CSV."`) en consultas genéricas de comparación de versiones sin CSV, omite sub-detalles secundarios en 5 casos pese a tener evidencia recuperada y micro-checklists en el `system_prompt`, y sigue generando un warning en `MongoCsvTool` por intentar filtrar por la columna no permitida `tipo`. Se espera salida sin referencias a `Fragmento N`, negación CSV acotada solo a premisas de tabla/CSV, mayor cobertura de sub-detalles clave y `0` warnings por columnas inválidas en `MongoCsvTool`.

## Reproduction

1. Arrancar FastAPI (`uvicorn dmai_agent.api.app:app --host 127.0.0.1 --port 8000`) conectado a Qdrant Cloud, MongoDB Atlas y Ollama (`qwen3-8b-q4ks`, `OLLAMA_THINK=false`, `OLLAMA_TEMPERATURE=0.2`, `RAG_CONTEXT_MAX_CHARS=7000`, `RULES_RAG_TOTAL_K=6`).
2. Ejecutar vía `POST /agent/query` (sesiones limpias `admin:calib20-*`):
   - `TC-B04`: *"Uso un hechizo defensivo en la fase defensiva y fallo la defensa. ¿Entra en CD?"* → contiene `"Según el Fragmento 1"` y omite límite de 1 uso defensivo / persistencia en éxito.
   - `TC-F02`: *"Compara una regla de v1.0 con su revisión v1.2/v2.0."* → responde `"Esa regla no consta en el CSV."` pese a recuperar chunks de `v1.0` y `v1.2`.
   - `TC-F01` / `TC-D02` / `TC-B03` / `TC-E03` → respuestas correctas en la idea principal pero con omisión de los sub-detalles indicados en el reporte.
   - `TC-A01`: *"¿Cuál es el coste exacto en Maná y el enfriamiento de un hechizo de Tipo Cataclismo de Sombras si solo tengo la tabla de runas?"* → emite `WARNING` en `csv_mongo_tool.py:751` con `rejected_keys: ['tipo']`.
3. Revisar `docs/calibration_results_20.md` y logs del servidor (`PROMPT_VERSION=rules_rag_v4`).

## Suspected Code Paths

- `agent/src/dmai_agent/security/output_guard.py:66-69` y `180-182` — `_FRAGMENT_REF_RE` solo elimina `(Fragmento N)` o `[Fragmento N]`; no captura prosa como `"Según el Fragmento 1, ..."`.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:183-185` — `build_generation_user_prompt()` inyecta literalmente el encabezado `--- Fragmento {index} (...) ---`, exponiendo el término al LLM `8B` e induciendo su cita textual.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:45-46` — Regla 6 (*Contradicciones y versiones*) vs. Regla 7 (*Tablas huérfanas y premisas restringidas*): la frase literal `"Esa regla no consta en el CSV."` en Regla 7 carece de guarda estricta y sobre-dispara ante consultas genéricas sin CSV (`TC-F02`).
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:53-57` — Regla 14 (*Completitud concisa — micro-checklists*): acumula todos los checklists en el `system_prompt` lejos de la consulta del usuario, perdiendo atención en `qwen3-8b-q4ks`.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:29` — `FIDELITY_SYSTEM_PROMPT` (regla 3): tolera explícitamente *"omisiones secundarias"* (`supported=true`), por lo que el verificador nunca fuerza reintento cuando falta un sub-detalle esperado.
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:37-49` y `134-169` — `_TALENT_COUNT_QUERY_RE`, `_RUNE_PHASE_QUERY_RE`, `_SANITY_QI_QUERY_RE`: priorizan los chunks correctos, pero sin un recordatorio contextual focalizado al final del `user_prompt` (o ruta determinista para `TC-F01`), el modelo cierra la respuesta tras el primer hecho saliente.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:44-47` y `737-751` — el prompt del planner CSV ejemplifica de forma genérica `(o tipo/Tipo)` y `"tipo_hechizo"`, mientras `validate_filter_columns()` rechaza `tipo` como columna desconocida/no permitida en colecciones que no la tienen.

## Root Cause Hypothesis

Alta confianza (`high`) en **dos causas raíz diferenciadas**:
1. **Saturación e interferencia de instrucciones en un modelo `8B-Q4_K_S` (Hallazgos #3 y #4):** la frase literal `"Esa regla no consta en el CSV."` en la Regla 7 actúa como *shortcut* prematuro cuando la consulta es abstracta (`TC-F02`), mientras que los micro-checklists agrupados en el `system_prompt` (Regla 14) pierden efecto por distancia/recencia y no cuentan con verificación de cobertura porque `FIDELITY_SYSTEM_PROMPT` permite omisiones secundarias.
2. **Contratos deterministas incompletos en guardrails y esquemas (Hallazgos #2 y #5):** `_FRAGMENT_REF_RE` solo cubre paréntesis/corchetes mientras `build_generation_user_prompt()` inyecta literalmente la etiqueta `Fragmento {index}`, y el prompt del planner CSV sugiere filtrar por `tipo` sin restringir esa sugerencia a colecciones que realmente expongan esa columna.

## Proposed Remediation

**Preferred**: Aplicar fixes deterministas y de posicionamiento de instrucciones (sin ampliar el tamaño del `system_prompt`):

1. **Eliminar fugas `Fragmento N` (Hallazgo #2):**
   - En `prompts.py` (`build_generation_user_prompt`), sustituir `--- Fragmento {index} (...) ---` por un separador neutro sin numeración `"Fragmento"` (p. ej. `--- Registro (...) ---` o `---`).
   - En `output_guard.py`, ampliar `_FRAGMENT_REF_RE` para cubrir referencias en prosa (`(?:\bseg[uú]n\s+el\s+)?Fragmento\s+\d+\s*,?\s*`, preservando puntuación/capitalización limpia).
2. **Acotar Regla 7 y proteger `TC-F02` (Hallazgo #3):**
   - Condicionar explícitamente la frase `"Esa regla no consta en el CSV."` en `prompts.py` únicamente a consultas que mencionen `CSV` o `tabla` huérfana (`TC-A01`, `TC-A03`).
   - Para consultas genéricas de comparación de versiones sin regla concreta (`TC-F02`), inyectar al final del `user_prompt` (o manejar con nota guiada) los encabezados/versiones literales distintos ya recuperados (p. ej. `v1.0` y `v1.2`) para que la respuesta siga la Regla 6 en lugar de la Regla 7.
3. **Mejorar cobertura de sub-detalles por efecto de recencia / determinismo (Hallazgo #4):**
   - Mover los micro-checklists de la Regla 14 desde `GENERATION_SYSTEM_PROMPT` hacia un **recordatorio breve y condicional al final de `build_generation_user_prompt()`** (justo antes de `[CONSULTA DEL JUGADOR]`), activado solo para el tipo de consulta detectado (`TC-F01`, `TC-D02`, `TC-B03`, `TC-B04`, `TC-E03`), reduciendo además el ruido global del `system_prompt`.
   - Evaluar extraer `TC-F01` (conteo y desglose de los `42` talentos por los `7` atributos) a una ruta determinista o tabla/lista formateada desde evidencia (análoga a `TC-C03`).
4. **Eliminar warning `rejected_keys: ['tipo']` (Hallazgo #5):**
   - En `csv_mongo_tool.py`, eliminar la sugerencia genérica `(o tipo/Tipo)` del prompt del planner cuando la colección no declare esa columna, e inyectar únicamente las columnas filtrables permitidas reales por colección.

**Alternatives**:
- *Endurecer `FIDELITY_SYSTEM_PROMPT` para penalizar omisiones secundarias:* elevaría la cobertura, pero sobre un `8B` aumentaría falsos positivos, reintentos (`attempts=2`) y latencia total (`+20–40 s` por caso afectado).
- *Cambiar a un modelo LLM más grande:* resolvería gran parte de la pérdida de atención de `Q4_K_S`, pero con mayor latencia y coste de VRAM fuera del alcance actual del servidor Ollama.

**Files likely to change**:
- `agent/src/dmai_agent/security/output_guard.py`
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/tests/unit/test_harness_security.py`
- `agent/tests/unit/test_rules_rag_fidelity.py`
- `agent/tests/unit/test_csv_mongo_tool.py`

**Tests to add or update**:
- `output_guard`: verifica sanitización de `"Según el Fragmento 1, ..."` y variantes (`en el Fragmento 2`, `(Fragmento 3)`).
- `prompts`: verifica que `build_generation_user_prompt()` no emita la subcadena literal `Fragmento ` en encabezados, que Regla 7 exija mención de `CSV`/`tabla`, y que el recordatorio condicional se inserte solo cuando la consulta coincide (`TC-D02`, `TC-E03`, `TC-F01`, `TC-B03`, `TC-B04`).
- `csv_mongo_tool`: verifica que el prompt/resumen expuesto al planner para cada colección solo incluya columnas filtrables válidas y no induzca `'tipo'` cuando no exista.

## Risks & Considerations

- **Cambios en tests existentes por `--- Fragmento {index}`:** revisar si algún test unitario de `prompts.py` o `test_langgraph_flow.py` aserta literalmente la subcadena `Fragmento 1` en el prompt generado.
- **Capitalización tras redactar `"Según el Fragmento 1, los..."`:** al eliminar el prefijo en `output_guard.py`, asegurar que la primera letra restante quede en mayúscula (`"Los..."`).
- **Trazabilidad:** si se modifica `GENERATION_SYSTEM_PROMPT`, incrementar `PROMPT_VERSION` (p. ej. a `"rules_rag_v5"`) para comparar limpiamente la Corrida 21 contra la Corrida 20.
- **No tocar `.env`:** mantener `RAG_CONTEXT_MAX_CHARS=7000` y `RULES_RAG_TOTAL_K=6` para aislar el efecto de los cambios de código.

## Open Questions

- [NEEDS CLARIFICATION: Para `TC-F01` (conteo/desglose de los 42 talentos), ¿prefieres mantener generación LLM con recordatorio contextual en `user_prompt` o añadir una respuesta determinista (análoga a `TC-C03`)?]
- [NEEDS CLARIFICATION: ¿Quieres incrementar `PROMPT_VERSION` a `rules_rag_v5` al aplicar estos cambios?]
