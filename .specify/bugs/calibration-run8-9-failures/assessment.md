# Bug Assessment: Regresiones y fallos de calibración en Corridas 8 y 9 (Mímir RAG)

- **Slug**: calibration-run8-9-failures
- **Created**: 2026-12-23
- **Source**: docs/calibration_results_8.md, docs/calibration_results_9.md
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

Consolidación de los hallazgos accionables de la **octava corrida** (`docs/calibration_results_8.md`, commit `5fc18b9`, `prompt_version: rules_rag_v3`, `256.74 s`, `24/38` estricta / `31/38` benevolente) y la **novena corrida** (`docs/calibration_results_9.md`, mismo commit `5fc18b9`, prueba de reproducibilidad, `247.14 s`, `24/38` estricta / `33/38` benevolente, **NO-GO** por puerta de Bloque A):

1. **`TC-A03` — Falso positivo de `output_guard` (`system_prompt_leak`) y falta de abstención explícita CSV (Crítico / Bloque A):**
   - Corrida 8: `attempts=1`, `supported=true`, `1/1` (pero no indica explícitamente que la regla no consta en el CSV).
   - Corrida 9: `attempts=1`, `supported=true`, `unsupported_count=0`, `csv_planner_status=no_csv_needed`, pero `_sources_safe_response` bloqueó la salida con `reasons=['system_prompt_leak']` y devolvió *"No puedo mostrar esa respuesta porque contiene información sensible o interna protegida"*, cayendo a `0/0` y disparando **NO-GO** por `1/3` ceros en Bloque A.
2. **`TC-C01` — Falso positivo del verificador de fidelidad sobre meta-afirmaciones de abstención y fuga de LaTeX inline (Alto):**
   - Corrida 8: `attempts=2`, `unsupported_count=2`, `no_data_cutoff` (`0/0`). El verificador rechazó dos meta-afirmaciones válidas de abstención (*"El IPB no se calcula con valores hipotéticos de $AC$ y $N$. Esa información no está en el manual."* y *"No hay datos suficientes para calcular el IPB. Falta $AC$ y $N$."*) aun cuando su propio `reason` confirmaba que faltaban `AC` y `N`.
   - Corrida 9: aprobó en `attempts=2` (`52.00 s`, `1/2`), pero fugó LaTeX inline (`$AC$`, `$N$`, `$IPB = M + AC + N$`) y omitió que `M >= 4` exige `2–3` acciones.
3. **`TC-F02` — Regresión intermitente de inferencia cruzada de versiones `v1.0 → v1.2` (Alto):**
   - Corrida 8: el modelo escribió *"se puede inferir que la regla... ha sido ajustada para jefes o elites"* y la etiquetó como *Regla v1.2* sin constar en el contexto (`0/1`).
   - Corrida 9: ya no inventó `v1.2` para *Emboscadas* (`1/1`), pero sigue sin dar un contraste explícito `v1.0 → v1.2` ni advertir que `v2.0` no figura.
4. **`TC-E01` y `TC-D03` — Precisiones de reglas en generación (Medio):**
   - `TC-E01` (Corrida 9): añadió frase extra imprecisa (*"Si el personaje ya terminó su turno, el DoT se aplica inmediatamente"*).
   - `TC-D03` (Corrida 8): mezcló `1d6` con *Aturdido 1 turno* y anotó `M=1 (1d4, promedio 2.5)` (en Corrida 9 desapareció la contradicción, pero omitió el tope explícito `IPB 0–1`).
5. **Matices secundarios recurrentes (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E03`, `TC-F01`):**
   - `TC-F01` ya devuelve `42 talentos` de forma estable en ambas corridas (pendiente desglose por atributo `FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7` para `2/2` estricto).
   - Omisiones menores repetidas en `TC-B02` (acciones invertidas), `TC-B03` (tramos en metros), `TC-B04` (1 uso defensivo/turno), `TC-D02` (contraste Fase 1 vs Fase 2) y `TC-E03` (Cordura fija `100` y barra Qi/Sha `-20..+20`).

## Symptom

Sobre el mismo estado del repositorio (`5fc18b9`, `prompt_version: rules_rag_v3`), el pipeline RAG de Mímir presenta fallos intermitentes de alta severidad que impiden el GO de calibración: en Corrida 9 un falso positivo de `system_prompt_leak` en `output_guard` bloqueó completamente `TC-A03` (`0/0` en Bloque A), mientras que `TC-C01` sufrió un falso positivo de fidelidad sobre meta-afirmaciones de abstención (Corrida 8, `no_data_cutoff`) y una fuga de expresiones LaTeX simbólicas (`$AC$`, `$N$`, `$IPB = M + AC + N$`, Corrida 9) con `52 s` de latencia. Adicionalmente, persisten desviaciones intermitentes de generación en `TC-F02` (inferencia `v1.0 → v1.2`), `TC-A03` (falta de aviso explícito cuando la regla no consta en el CSV), `TC-E01` (matiz impreciso de DoT) y `TC-D03` (contradicción ocasional en ejemplos hipotéticos).

Se espera: `0/3` ceros en Bloque A (sin bloqueos falsos de `output_guard`), `0` fugas de LaTeX (`$...$`), aprobación en `attempts=1` para abstenciones válidas en `TC-C01`, ausencia de inferencias de versión no respaldadas y `>= 85 %` benevolente (`>= 70 %` estricta).

## Reproduction

1. Levantar `uvicorn dmai_agent.api.app:app` (sin `--reload`) apuntando a `qwen3:4b-q4km` con `OLLAMA_THINK=false`, `OLLAMA_TEMPERATURE=0.2`, `RAG_CONTEXT_MAX_CHARS=4500`, `RULES_RAG_VERIFY_TIMEOUT_SECONDS=90.0`, `RULES_RAG_SCORE_THRESHOLD=0.25`, `PER_QUERY_K=5`, `TOTAL_K=6`.
2. Ejecutar la suite E2E de calibración de `19/19` casos contra `POST http://127.0.0.1:8000/agent/query`.
3. Observar:
   - En `TC-A03`, cuando el borrador reproduce una subcadena normalizada de `>= 40` caracteres presente en cualquiera de los system prompts pasados a `verify_output(...)`, el guard bloquea la salida con `reasons=['system_prompt_leak']`.
   - En `TC-C01`, cuando el borrador emite tokens simbólicos como `$AC$`, `$N$` o `$IPB = M + AC + N$`, `_strip_latex_math(...)` los deja intactos; y si el verificador clasifica una meta-afirmación de abstención como `invented`/`contradicted`, se dispara un segundo intento o `no_data_cutoff`.
   - `[NEEDS CLARIFICATION: texto exacto del borrador de TC-A03 bloqueado en Corrida 9 que disparó el match de 40 caracteres]`

## Suspected Code Paths

- `agent/src/dmai_agent/security/output_guard.py:86-103` — `_contains_system_prompt_leak(..., min_window=40)` escanea ventanas deslizantes de `40` caracteres normalizados (`step=8`) contra los system prompts completos. Cualquier frase instruccional genérica sobre CSV/reglas del manual compartida entre el prompt y la respuesta (como ocurre en `TC-A03`) provoca un bloqueo duro `system_prompt_leak`.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:677-686` — `_sources_safe_response` pasa los 4 system prompts (`GENERATION_SYSTEM_PROMPT`, `STRICT_REGENERATION_SYSTEM_PROMPT`, `QUERY_CONSTRUCTION_SYSTEM_PROMPT`, `FIDELITY_SYSTEM_PROMPT`) a `verify_output(...)`; si hay falso positivo, sustituye la respuesta válida por `SAFE_OUTPUT_BLOCK_MESSAGE`.
- `agent/src/dmai_agent/graph/rules_rag/generation.py:39-62` — `_LATEX_SIMPLE_INLINE_RE` y `_LATEX_ASSIGN_TERM` solo capturan números, comandos con `\` o asignaciones con dígito a la derecha (`X = 4`). No capturan identificadores simbólicos puros (`$AC$`, `$N$`) ni fórmulas simbólicas sin dígitos (`$IPB = M + AC + N$`), causando la fuga de LaTeX en `TC-C01`.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:29-37` — `FIDELITY_SYSTEM_PROMPT` menciona honestidad sobre datos faltantes, pero no prohíbe de forma explícita marcar como `invented`/`contradicted` meta-afirmaciones de abstención cuando el propio verificador confirma que esos parámetros no constan en la evidencia (causando el `no_data_cutoff` de `TC-C01` en Corrida 8).
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:55-60` — Reglas #6, #7 y #8 de `GENERATION_SYSTEM_PROMPT`: no bloquean explícitamente la expresión *"se puede inferir"* al comparar versiones (`TC-F02`), ni fuerzan un prefijo determinista de ausencia en CSV (`TC-A03`), ni prohíben añadir la frase errónea sobre DoT inmediato cuando ya terminó el turno (`TC-E01`).
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py:41-55` — `_to_verdict` trata cualquier item con `status in ("contradicted", "invented")` como fallo de fidelidad sin distinguir meta-afirmaciones de abstención ni permitir validación de consistencia.

## Root Cause Hypothesis

Son tres causas raíz independientes y comprobables en código (confianza: **alta** para `TC-C01` LaTeX y `TC-A03` `output_guard`; **media-alta** para el falso positivo de `fidelity.py` y las regresiones de prompt):

1. **Bloqueo demasiado agresivo en `output_guard.py` (`TC-A03`):** `_contains_system_prompt_leak` compara ventanas de `40` caracteres normalizados en texto plano contra los prompts de sistema completos (incluidas reglas de dominio y ejemplos literales en español como la regla #7 sobre CSV y `FIDELITY_SYSTEM_PROMPT`). Si un modelo de `4B` parafrasea o refleja una frase de la regla que sí aplica al caso, se dispara `system_prompt_leak` aunque no exista fuga real de instrucciones internas.
2. **Regex incompleta en `_strip_latex_math` (`TC-C01`):** `_LATEX_SIMPLE_INLINE_RE` exige dígitos o comandos `\` dentro de `$...$`, dejando pasar variables inline (`$AC$`, `$N$`) y ecuaciones simbólicas (`$IPB = M + AC + N$`).
3. **Reglas de prompt insuficientemente explícitas para `qwen3:4b-q4km`:** el verificador de fidelidad carece de una directriz estricta para clasificar siempre las meta-afirmaciones de abstención como `supported`, y `GENERATION_SYSTEM_PROMPT` permite aún variaciones no deterministas en `TC-F02` (*"se puede inferir"* entre versiones), `TC-A03` (aviso inicial de ausencia en CSV), `TC-E01` (DoT al cierre del turno) y `TC-D03` (coherencia de ejemplos Tipo 1).

## Proposed Remediation

**Preferred**:

1. **Corregir falsos positivos de `system_prompt_leak` en `output_guard.py` (Prioridad crítica):**
   - Aumentar el umbral `min_window` (p. ej., de `40` a `64` caracteres) y/o exigir mayor evidencia antes de bloquear (p. ej., que no sean frases genéricas de dominio compartidas con la consulta del usuario o 2+ coincidencias no solapadas de metadatos/instrucciones), además de revisar que `verify_output` en `_sources_safe_response` mantenga la protección frente a fugas reales (encabezados `## Reglas obligatorias`, `Eres Mímir, consejero veterano...`, bloques de `FIDELITY_SYSTEM_PROMPT`).
2. **Ampliar `_strip_latex_math` en `generation.py` (Prioridad alta):**
   - Añadir patrones para desempaquetar variables simbólicas inline cortas (`$AC$`, `$N$`, `$M$`, `$IPB$`) y ecuaciones simbólicas sin dígitos (`$IPB = M + AC + N$`), sin afectar importes monetarios reales (`$100`, `$50`) cubiertos por los tests existentes.
3. **Endurecer `FIDELITY_SYSTEM_PROMPT` en `prompts.py` (Prioridad alta):**
   - Añadir regla explícita indicando que toda meta-afirmación de **abstención o datos faltantes** (p. ej., *"no hay datos suficientes"*, *"esa información no está en el manual"*, *"falta AC y N"*) **DEBE** marcarse `"status": "supported"` siempre que esos valores efectivamente falten en la evidencia.
4. **Refuerzo determinista para `TC-A03` y ajustes focalizados de `GENERATION_SYSTEM_PROMPT` (Prioridad media):**
   - `TC-A03`: evaluar un post-check determinista ligero o prefijo de advertencia cuando la consulta restrinja explícitamente la fuente a un CSV (`solo tengo un CSV` / `solo tengo el CSV`) y `csv_rows_used == 0`, garantizando que la respuesta abra declarando que la regla no consta en el CSV antes del contexto del manual.
   - `TC-F02`: prohibir explícitamente la fórmula *"se puede inferir"* al comparar versiones y exigir que solo se etiqueten reglas cuya `Versión:` conste literalmente en el encabezado del fragmento; indicar explícitamente si `v2.0` no figura.
   - `TC-E01` / `TC-D03`: añadir una nota concisa de que el DoT siempre dispara al cierre del turno correspondiente (nunca inmediatamente ni duplicado al aplicarse) y que Tipo 1 no combina daño alto con *Aturdido*.

**Alternatives**:
- *Alternativa para `output_guard.py`*: dejar de pasar `FIDELITY_SYSTEM_PROMPT` y `QUERY_CONSTRUCTION_SYSTEM_PROMPT` al `output_guard` de la respuesta final (ya que el generador nunca los ve). **Trade-off:** reduce falsos positivos de forma segura para esos dos prompts, pero no evita que el generador repita una frase de `GENERATION_SYSTEM_PROMPT` (regla #7) en `TC-A03`; conviene combinarlo con el ajuste de `min_window` / criterio de coincidencia.
- *Alternativa para `_strip_latex_math`*: reemplazar cualquier `$[^$\n]+$` que no sea solo dígitos. **Trade-off:** más simple, pero riesgoso con texto libre en prosa que contenga dos signos `$` de moneda en la misma línea (ej. `"cuesta $10 y luego $20"` ya tiene test unitario).

**Files likely to change**:
- `agent/src/dmai_agent/security/output_guard.py`
- `agent/src/dmai_agent/graph/rules_rag/generation.py`
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py` (opcional, si se añade prefijo determinista para restricción CSV o se acotan `system_prompts`)
- `agent/tests/unit/test_harness_security.py`
- `agent/tests/unit/test_rules_rag_generation.py`
- `agent/tests/unit/test_rules_rag_fidelity.py`

**Tests to add or update**:
- `test_harness_security.py`: verificar que una respuesta válida de `TC-A03` que mencione restricciones de CSV/manual no dispara `system_prompt_leak`, mientras que una fuga real de `>= 64` chars o de secciones del system prompt sigue siendo bloqueada.
- `test_rules_rag_generation.py`: añadir casos a `test_strip_latex_math_cases` para `$AC$`, `$N$`, `$IPB = M + AC + N$`, preservando los casos de moneda (`$100 y luego $50`, `$10 y luego $20`).
- `test_rules_rag_fidelity.py`: comprobar que `FIDELITY_SYSTEM_PROMPT` incluye la directriz explícita para meta-afirmaciones de abstención/datos faltantes (`supported`).
- Verificación E2E posterior: re-ejecutar corrida de calibración `19/19` (`Corrida 10`) esperando `0/3` ceros en Bloque A, `0/19` bloqueos de `output_guard`, `0/19` fugas de LaTeX y `0/17` `no_data_cutoff`.

## Risks & Considerations

- **Seguridad (`output_guard.py`):** relajar demasiado `_contains_system_prompt_leak` podría permitir fugas parciales del system prompt. Mantener un umbral razonable (`min_window=64` o coincidencia de bloque instruccional) y tests negativos explícitos de fuga real.
- **Falsos positivos en sanitizador LaTeX (`generation.py`):** no romper casos de moneda con dos `$` en la misma línea (p. ej., `"Cuesta $10 y luego $20."`).
- **Variabilidad del modelo `qwen3:4b-q4km`:** la diferencia entre Corrida 8 y Corrida 9 sobre el mismo commit `5fc18b9` confirma varianza no determinista; por ello los controles deterministas (`output_guard`, `_strip_latex_math`, aviso CSV opcional) son más fiables que depender únicamente de cambios de prompt.
- **Bloqueo de prompt version:** si se modifica `GENERATION_SYSTEM_PROMPT` o `FIDELITY_SYSTEM_PROMPT`, evaluar si corresponde incrementar `PROMPT_VERSION` (`rules_rag_v3 → rules_rag_v4`) para trazabilidad en logs de calibración.

## Open Questions

- [NEEDS CLARIFICATION: texto literal de la respuesta de `TC-A03` bloqueada por `output_guard` en Corrida 9 (no aparece en `calibration_results_9.md`), para confirmar qué subcadena exacta de 40 caracteres disparó `system_prompt_leak`.]
- [NEEDS CLARIFICATION: si para el cierre de calibración se busca únicamente desbloquear el GO (`>= 85 %` benevolente, `0` ceros en Bloque A) o también subir `TC-F01` / `TC-B02..E03` hacia `>= 70 %` estricta en la misma iteración.]
