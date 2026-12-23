# Bug Assessment: Corrida 14 (`qwen3.5:4b`) — Truncación en salidas estructuradas, HTTP 400 sin diagnóstico, fuga CSV en `TC-C01` y saneamiento incompleto

- **Slug**: calibration-run14-failures
- **Created**: 2026-12-23
- **Source**: pasted text (Diagnóstico de Corrida 14)
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

Diagnóstico de Corrida 14 (`qwen3.5:4b`) frente a Corrida 12 (`qwen3:4b-q4km`):
- Corrida 12: **71.1 % / 92.1 %**, `4m 23s`, `0` errores.
- Corrida 14: **52.6 % / 71.1 %**, `9m 25s`, `2` `temporary_unavailable`, `1` `HTTP 400`.

Se separan dos frentes:
1. **Bugs estructurales destapados en el código:**
   - Contaminación de salidas JSON estructuradas con `TRUNCATION_NOTICE` al alcanzar `done_reason == "length"` y ausencia de `exc.response.text` en logs de `httpx.HTTPStatusError` (`HTTP 400` en `TC-D03` durante `regenerate_once`).
   - Presupuestos `num_predict` hardcoded y esquema rígido en `fidelity_verify` (`checks` con hasta `8` afirmaciones incluyendo `supported`, agotando `1536` tokens y repitiendo el truncado en el *repair*: `TC-D02` ×2, `TC-A01`, `TC-E01`).
   - Guarda analítica fragmentada en `TC-C01`: `MongoCsvTool._has_csv_planner_signal()` no consulta `is_analytical_or_rules_query()`, y la regex analítica no cubre diseño/auditoría/cálculo (`calcula`, `audita`, `IPB`, `M=`, `AC=`, `N=`, `sin compensación`), permitiendo que `TC-C01` devuelva tabla CSV (`llm_invoked=false`).
   - Saneamiento incompleto de artefactos internos en `output_guard.py`: `_FRAGMENT_REF_RE` solo elimina `(Fragmento N)` y `[Fragmento N]`, no `Fragmento 5` suelto ni nombres de archivo internos como `shadow_spells.csv` (`TC-A01`).
2. **Regresión propia del modelo `qwen3.5:4b` (no parchear en código):**
   - Con `OLLAMA_THINK: false`, degrada seguimiento lógico en `TC-B01` (invierte jugador/rival: `2/2 → 0/1`) y mantiene afirmaciones falsas en `TC-E03` (correctamente bloqueadas por `fidelity_verify`, pero `regenerate_once` trunca antes de corregir).
   - Duplica la latencia total (`4m 23s → 9m 25s`). No debe promoverse todavía hasta corregir los contratos estructurales y repetir una comparativa A/B justa.

## Symptom

1. Cuando Ollama trunca una respuesta con `format=<json_schema>` (`done_reason == "length"`), `OllamaLLMClient.generate()` concatena texto Markdown (`TRUNCATION_NOTICE`) al final del JSON parcial, provocando falsos `rules_rag_fidelity_parse_error` en `fidelity_verify`. Además, los errores `HTTP 400` solo registran `status_code` y `model`, ocultando la causa real devuelta por Ollama.
2. `fidelity_verify` exige justificar hasta 8 afirmaciones (incluidas las `supported`) con presupuestos `num_predict` dispersos y hardcoded, causando truncaciones repetidas en el intento inicial y el *repair*.
3. Consultas analíticas/de cálculo/auditoría como `TC-C01` atraviesan la guarda CSV y se responden como tabla de hechizos sin invocar al LLM.
4. Artefactos internos (`Fragmento N` sin delimitadores y `shadow_spells.csv`) escapan del saneamiento de salida.

**Esperado**: errores de truncación tipados separados del JSON, logs acotados con el cuerpo de error HTTP, presupuesto configurable y salida de auditoría más compacta, una única guarda analítica previa al planner CSV y saneamiento unificado de etiquetas internas/nombres de archivo no mencionados por el usuario.

## Reproduction

1. Ejecutar la calibración E2E con `qwen3.5:4b` (`OLLAMA_THINK=false`) — Corrida 14.
2. Observar `rules_rag_fidelity_parse_error` en `TC-D02` (×2), `TC-A01` y `TC-E01` tras truncaciones en `fidelity_verify`.
3. Observar `ERROR HTTP 400` sin cuerpo diagnóstico en `TC-D03` durante `regenerate_once`.
4. Ejecutar `TC-C01` (*"Calcula el IPB y audita un hechizo..."*) y comprobar el retorno determinista de tabla CSV (`llm_invoked=false`).
5. Inspeccionar la salida de `TC-A01` y verificar fugas como `shadow_spells.csv` o `Fragmento 5` en texto libre.

[NEEDS CLARIFICATION: Confirmar el texto exacto de la respuesta HTTP 400 de Ollama en `TC-D03` una vez añadido el logging de `exc.response.text`.]

## Suspected Code Paths

- `agent/src/dmai_agent/llm/ollama_client.py:210-248` — `OllamaLLMClient.generate()` descarta `exc.response.text` en `httpx.HTTPStatusError` (líneas 210-219) y siempre llama a `_clean_truncated_response(cleaned_content)` cuando `done_reason == "length"` incluso si `format is not None` (líneas 241-248).
- `agent/src/dmai_agent/llm/ollama_client.py:304-309` — `OllamaLLMClient.generate_with_tools()` también descarta `exc.response.text` al capturar `httpx.HTTPStatusError`.
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py:25-48` — `_FIDELITY_NUM_PREDICT = 1536` hardcoded; `_FidelityAuditOutput.checks` permite hasta 8 ítems `_ClaimAuditItem` con `reason` obligatorio incluso para afirmaciones `supported` (mantiene `extra="forbid"` correctamente).
- `agent/src/dmai_agent/graph/rules_rag/generation.py:145-179` — `generate_draft()` y `regenerate_once()` usan `options={"num_predict": 1024, "repeat_penalty": 1.08}` hardcoded.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:24-40` — `FIDELITY_SYSTEM_PROMPT` pide evaluar hasta 8 afirmaciones factuales clave dentro de `checks` y asignar `status` y `reason` a cada una.
- `agent/src/dmai_agent/graph/spell_formatter.py:28-55` y `282-286` — `_ANALYTICAL_QUERY_RE` e `is_analytical_or_rules_query()` no incluyen señales de cálculo/auditoría/diseño (`calcul\w*`, `audit\w*`, `IPB`, `M=`, `AC=`, `N=`, `sin compensacion`) ni reutilizan `has_math_signal()`.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:1056-1082` — `MongoCsvTool._has_csv_planner_signal()` no consulta `is_analytical_or_rules_query()` antes de habilitar el planner LLM CSV (y usa `options={"num_predict": 256}` hardcoded en línea 1197).
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:1318-1340` — `_deterministic_spell_fallback_with_status()` solo aplica `analytical_query` en la rama de `_RANKING_HINT_RE`, no como guarda general antes del fallback determinista.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:374-445` — Llama a `csv_tool.resolve_query_with_status()` sin cortar antes para consultas analíticas/de diseño que no piden listado ni búsqueda por nombre.
- `agent/src/dmai_agent/tools/math_tool.py:52-64` — Define `_MATH_SIGNAL_RE` y `has_math_signal(query)`, reutilizable desde la guarda analítica.
- `agent/src/dmai_agent/security/output_guard.py:61-65` y `108-184` — `_FRAGMENT_REF_RE` solo coincide con `(Fragmento N)` o `[Fragmento N]`; `verify_output()` no recibe `query` ni sanea nombres de archivo internos (`*.csv`, `*.md`).
- Callers de `verify_output()` que deberán revisarse al añadir `query` opcional: `agent/src/dmai_agent/graph/workflow.py` (líneas 1644, 1902, 2104, 2214) y `agent/src/dmai_agent/graph/rules_rag/subgraph.py` (líneas 713, 871).

## Root Cause Hypothesis

Confianza: **high**. Los cuatro fallos estructurales están directamente confirmados en el código fuente:
1. `OllamaLLMClient.generate()` no distingue respuestas de texto libre frente a salidas estructuradas (`format is not None`) al manejar `done_reason == "length"`, y omite el cuerpo de respuesta en excepciones `HTTPStatusError`.
2. La verbosidad de `qwen3.5:4b` expuso presupuestos `num_predict` hardcoded (`1536` en verificación, `1024` en generación/regeneración, `256` en planner CSV) combinados con un esquema `checks` que obliga a justificar hasta 8 afirmaciones aunque sean `supported`.
3. La lógica de enrutamiento analítico vs. CSV está duplicada y desalineada entre `spell_formatter.py`, `csv_mongo_tool.py` y `subgraph.py`, sin compartir `is_analytical_or_rules_query()` ni `has_math_signal()`.
4. `output_guard.py` solo contempla referencias `Fragmento N` entre paréntesis/corchetes y no aplica redacción contextual de nombres de archivo internos (`.csv`/`.md`).

En paralelo, la degradación en `TC-B01`, la persistencia de alucinaciones en `TC-E03` y la duplicación de latencia apuntan a una regresión del modelo `qwen3.5:4b` con `OLLAMA_THINK=false`, independiente de estos bugs de infraestructura.

## Proposed Remediation

**Preferred**:
1. **Fase 1 — Contrato del cliente Ollama (`ollama_client.py`)**:
   - Introducir un error tipado (p. ej. `OllamaTruncatedError(OllamaResponseError)`) cuando `format is not None` y `done_reason == "length"`, evitando anexar `TRUNCATION_NOTICE` al JSON crudo para que `fidelity_verify` falle como truncación y no como `parse_error`.
   - En `generate()` y `generate_with_tools()`, registrar un extracto acotado de `exc.response.text` (300–500 caracteres) junto con el tamaño aproximado del prompt y las `options` enviadas al capturar `httpx.HTTPStatusError`.
2. **Fase 2 — Presupuesto configurable y contrato compacto de `fidelity_verify`**:
   - Centralizar `num_predict` por etapa en configuración/variables de entorno con defaults con margen (p. ej. `1536` para borrador/regeneración y `2048` para verificación; manteniendo un perfil explícito para el planner CSV).
   - Mantener `extra="forbid"` y la validación estricta en Python en `fidelity.py`, pero compactar el contrato en `FIDELITY_SYSTEM_PROMPT` y en la descripción del esquema (priorizar hallazgos `contradicted`/`invented` y controles numéricos clave con `reason` breve) para reducir truncaciones innecesarias.
3. **Fase 3 — Fuente única de verdad para enrutamiento analítico vs. CSV**:
   - Ampliar `is_analytical_or_rules_query()` en `spell_formatter.py` para cubrir cálculo/auditoría/fórmulas (`calcul\w*`, `audit\w*`, `\bIPB\b`, `M=`, `AC=`, `N=`, `sin compensacion`), reutilizando `has_math_signal()` de `math_tool.py`.
   - Invocar esa misma guarda al inicio de `MongoCsvTool._has_csv_planner_signal()` (y respetarla en `_deterministic_spell_fallback_with_status()` y `try_format_spell_response()`) para que consultas analíticas sin petición explícita de listado o hechizo por nombre lleguen al subgrafo de reglas + `math_eval`.
4. **Fase 4 — Política unificada de saneamiento de artefactos internos (`output_guard.py`)**:
   - Ampliar `_FRAGMENT_REF_RE` para capturar `Fragmento \d+` también sin paréntesis/corchetes.
   - Añadir parámetro opcional `query: str | None = None` a `verify_output()` y sanear nombres de archivo internos (`\b[a-z0-9_.-]+\.(?:csv|md)\b`) cuando no aparezcan literalmente en `query`.
5. **Fase 5 — Validación y decisión de modelo**:
   - Añadir pruebas unitarias de las Fases 1–4 y re-ejecutar calibración E2E (Corrida 15) primero con `qwen3.5:4b`. Si persisten `TC-B01`, `TC-E03` o latencia > 6 min, revertir a `qwen3:4b-q4km` conservando las mejoras estructurales.

**Alternatives**:
- Relajar `extra="forbid"` en `_FidelityAuditOutput` o aceptar objetos planos sin `checks`: **descartado** porque ocultaría respuestas malformadas del verifier y debilitaría la garantía fail-closed (FR-020).
- Solo aumentar `num_predict` sin compactar el esquema ni corregir `TRUNCATION_NOTICE`: reduce frecuencia de truncaciones pero mantiene latencia alta y errores engañosos cuando el límite se alcance.

**Files likely to change**:
- `agent/src/dmai_agent/llm/ollama_client.py`
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py`
- `agent/src/dmai_agent/graph/rules_rag/generation.py`
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `agent/src/dmai_agent/graph/spell_formatter.py`
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py`
- `agent/src/dmai_agent/security/output_guard.py`
- `agent/src/dmai_agent/graph/workflow.py` (opcional, solo si se pasa `query` en sus llamadas a `verify_output()`)
- Archivos de configuración/settings donde residan los defaults de Ollama/RAG (a confirmar en `/speckit-bug-fix`)

**Tests to add or update**:
- `ollama_client`: truncación con `format` no agrega `TRUNCATION_NOTICE` y lanza error tipado; `HTTP 400` registra extracto acotado de `exc.response.text`, tamaño del prompt y `options`.
- `csv_mongo_tool` / `spell_formatter`: `TC-C01` (*"Calcula el IPB y audita un hechizo..."*) no activa el planner CSV ni el fallback determinista de tabla.
- `output_guard`: limpia `Fragmento 5` suelto y `shadow_spells.csv` cuando no figuran en `query`, y los preserva si el usuario los citó explícitamente en `query`.
- `fidelity`: verifica que el contrato compacto conserva `extra="forbid"` y distingue truncación de `parse_error`.

## Risks & Considerations

- **Falsos negativos en el planner CSV**: ampliar `is_analytical_or_rules_query()` con `has_math_signal()` podría desviar consultas que combinan aritmética con un listado explícito de hechizos (p. ej. *"lista los 5 hechizos con coste >= 20"*); la guarda debe respetar peticiones explícitas de listado o búsqueda por nombre.
- **Redacción excesiva en `output_guard`**: el regex `\b[a-z0-9_.-]+\.(?:csv|md)\b` debe aplicarse de forma segura evitando alterar URLs o menciones literales hechas por el usuario en `query`.
- **Latencia**: subir `num_predict` sin acotar la verbosidad de `checks` podría alargar aún más las llamadas cuando un modelo entre en bucles de repetición o sea lento.
- **Observabilidad/seguridad**: truncar el cuerpo de `exc.response.text` a 300–500 caracteres antes de loguearlo evita inflar logs; nunca registrar secretos ni el texto íntegro del prompt del usuario.
- **Decisión de modelo**: las mejoras estructurales benefician tanto a `qwen3.5:4b` como a `qwen3:4b-q4km`; la promoción de `qwen3.5:4b` debe quedar condicionada a los resultados de Corrida 15.

## Open Questions

- [NEEDS CLARIFICATION: ¿Cuál fue el mensaje exacto del `HTTP 400` en `TC-D03` durante `regenerate_once`?]
- [NEEDS CLARIFICATION: ¿Se prefieren variables de entorno nuevas para los `num_predict` por etapa o solo constantes centralizadas en el módulo de configuración existente?]
- [NEEDS CLARIFICATION: Tras aplicar las Fases 1–4 y ejecutar Corrida 15, ¿se mantiene `qwen3.5:4b`, se revierte a `qwen3:4b-q4km`, o se evalúa activar `OLLAMA_THINK` únicamente en `fidelity_verify`?]
