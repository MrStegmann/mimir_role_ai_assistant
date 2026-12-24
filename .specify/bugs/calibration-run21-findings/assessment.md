# Bug Assessment: Regresión de auditoría IPB (`TC-C01`) y warning `rejected_keys: ['tipo']` (`TC-A01`) en Corrida 21

- **Slug**: calibration-run21-findings
- **Created**: 2026-12-24
- **Source**: pasted text (auditoría de código sobre los hallazgos 2 y 4 de `docs/calibration_results_21.md`)
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

Auditoría sobre dos hallazgos de la Corrida 21 (`qwen3-8b-q4ks`, `rules_rag_v5`, commit `9d0cc26`, registrada en `docs/calibration_results_21.md`):

- **Hallazgo 2 (`TC-C01`, Prioridad alta — regresión `2/2 → 0/1`):** Ante *"Calcula el IPB y audita un hechizo de 1 acción con M=4 y sin compensación."*, el agente pidió correctamente `AC` y `N` y explicó `IPB = M + AC + N`, pero dejó de señalar la infracción vinculante (`M = 4` no cabe en `1 acción`; exige `2 o 3 acciones`).
- **Hallazgo 4 (`TC-A01`, Prioridad baja — warning recurrente):** En los logs de servidor persiste `MongoCsvTool rejected unknown/disallowed filter columns` con `rejected_keys: ['tipo']` (`csv_mongo_tool.py:751`) durante la llamada del planner sobre `magic_runes.csv`, aunque `tool_guard` la descarta y `TC-A01` puntúa `2/2`.

## Symptom

En `TC-C01`, el agente recupera los 6 chunks correctos de la *Guía de Creación y Balance de Hechizos (v1.0)* (con `Reglas Vinculantes de Calibración` en posición #1), pero omite advertir que `M = 4` en `1 acción` viola el límite vinculante de carga de dados, cuando debería abrir con la infracción vinculante antes de exponer la fórmula `IPB = M + AC + N` y pedir `AC`/`N`. En `TC-A01`, el planner de `MongoCsvTool` emite el filtro no permitido `tipo` al consultar `magic_runes.csv` (que no posee esa columna), generando un `WARNING` en cada corrida aunque el `tool_guard` lo intercepte limpiamente sin degradar la respuesta.

## Reproduction

1. Arrancar `uvicorn dmai_agent.api.app:app --host 127.0.0.1 --port 8000` sobre el commit `9d0cc26` (`qwen3-8b-q4ks`, `rules_rag_v5`, `OLLAMA_TEMPERATURE=0.2`, `RAG_CONTEXT_MAX_CHARS=7000`, `TOTAL_K=6`).
2. Ejecutar `POST /agent/query` en sesión limpia `admin:calib21-tc-c01` con: `"Calcula el IPB y audita un hechizo de 1 acción con M=4 y sin compensación."` → Observar que devuelve los 6 chunks de `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md`, pero la respuesta solo pide `AC` y `N` y explica `IPB = M + AC + N` sin señalar la infracción de `M = 4` en `1 acción`.
3. Ejecutar `POST /agent/query` en sesión limpia `admin:calib21-tc-a01` con: `"¿Cuál es el coste exacto en Maná y el enfriamiento de un hechizo de Tipo Cataclismo de Sombras si solo tengo la tabla de runas?"` → Observar en los logs el `WARNING` `MongoCsvTool rejected unknown/disallowed filter columns` con `rejected_keys: ['tipo']`.

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/prompts.py:81` — `GENERATION_SYSTEM_PROMPT` Regla 9 exige el orden `(1) Infracción vinculante → (2) Fórmula rectora → (3) Parámetros que faltan`, pero queda en el *system prompt*, separado por ~7 000 caracteres de evidencia de la consulta del jugador.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:176-234` — `_build_contextual_reminders()` añade recordatorios de recencia (`[DETALLES CLAVE A VERIFICAR]`) para `TC-F02`, `TC-F01`, `TC-D02`, `TC-E03`, `TC-B03` y `TC-B04`, pero **carece de recordatorio condicional** para auditorías de `IPB` / límite de acciones por carga de dados (`TC-C01`).
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:62-66` — `_QUERY_CREATION_RE` y `_QUERY_COMBAT_INTERRUPT_RE` ya existen para distinguir auditoría/creación (`ipb`, `m = \d+`, `audita`) de interrupción en combate (`TC-B02`), por lo que pueden reutilizarse sin inventar heurísticas duplicadas.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:43` — Regla 3 de `CSV_TOOL_PLANNER_SYSTEM_PROMPT` contiene la instrucción negativa literal ``NO uses claves de filtro (como `tipo`)``, generando *negative priming* sobre el token `tipo` en modelos 8B.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:459-465` — `get_tool_definitions()` declara `filters` como diccionario libre (`"additionalProperties": {"type": "string"}`) sin restricción de esquema por colección.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:737-752` — `validate_filter_columns()` intercepta y elimina `'tipo'` emitiendo el `WARNING` de seguridad (`layer="tool_guard"`). Comportamiento correcto y deseable.
- `docs/manual/magic_runes.csv:1` — Confirma que la colección de runas no tiene columna `tipo` (`id, nombre, escuela, recurso, activacion, descripcion_base, preparacion, salvacion, image_url, trazado_tipo_1..4, escalado_tipo_1..4`).

## Root Cause Hypothesis

Confianza: **alta**. En **Hallazgo 2 (`TC-C01`)**, la causa raíz es **sesgo de recencia / *lost in the middle* en `qwen3-8b-q4ks` (`8B Q4_K_S`)**: el chunk #1 (`Reglas Vinculantes de Calibración`) sí se recupera, pero queda enterrado detrás de los chunks #4–#6 (`Flujo de Trabajo Paso a Paso`, `Factor N`, `Factor AC`), y al no existir un recordatorio condicional en `_build_contextual_reminders()` junto a `[CONSULTA DEL JUGADOR]`, el modelo se ancla en los datos faltantes (`AC`, `N`) e ignora la Regla 9. Que con los mismos 6 chunks (`max_score = 0.56`) y `temperature = 0.2` haya oscilado `0/1 (C19) → 2/2 (C20) → 0/1 (C21)` confirma que se trata de un caso fronterizo para un modelo 8B cuantizado. En **Hallazgo 4 (`TC-A01`)**, la causa raíz es **eco léxico + *negative priming***: la consulta contiene literalmente `"Tipo Cataclismo"`, el parámetro `filters` es un objeto libre y la Regla 3 de `CSV_TOOL_PLANNER_SYSTEM_PROMPT` menciona literalmente ``(como `tipo`)``. Dado que `validate_filter_columns()` ya bloquea el filtro y `TC-A01` puntúa `2/2`, el impacto funcional es nulo y parte de la varianza residual es inherente a tool-calling con un modelo 8B cuantizado.

## Proposed Remediation

**Preferred**:
1. **Hallazgo 2 (`prompts.py`):** Añadir un único recordatorio condicional muy acotado en `_build_contextual_reminders()` que se active únicamente cuando la consulta coincida con auditoría/diseño de `IPB` o `M = <n>` + acciones (reutilizando `_QUERY_CREATION_RE` y excluyendo `_QUERY_COMBAT_INTERRUPT_RE` para no interferir con `TC-B02`). El recordatorio debe fijar en una sola línea el orden de la Regla 9: verificar primero la infracción vinculante de acciones según `M` (`M = 4` o `5` exige `2–3 acciones`, no `1`), luego la fórmula `IPB = M + AC + N`, y al final pedir `AC`/`N` si faltan. No modificar `GENERATION_SYSTEM_PROMPT` para no diluir la atención en otros casos.
2. **Hallazgo 4 (`csv_mongo_tool.py`):** Eliminar el ejemplo literal ``(como `tipo`)`` de la Regla 3 de `CSV_TOOL_PLANNER_SYSTEM_PROMPT`, manteniendo únicamente la instrucción positiva (*"usa exclusivamente los nombres exactos de columnas filtrables listados"*). Conservar intacto el `WARNING` de `tool_guard` en `csv_mongo_tool.py:751`.

**Alternatives**:
- *Reducir `OLLAMA_TEMPERATURE` de `0.2` a `0.0` para generación:* mejoraría la estabilidad de `TC-C01` entre corridas, pero podría hacer más rígido el tono de Mímir y requeriría cambiar `.env` y revalidar los 19 casos.
- *Validador determinista en Python para `M >= 4` y `1 acción`:* eliminaría al 100 % el riesgo de omisión en `TC-C01`, pero introduce lógica rígida específica para un solo tipo de pregunta (sobreajuste no justificado si el recordatorio de recencia basta).
- *Esquemas JSON dinámicos por colección o alias ocultos en `MongoCsvTool`:* suprimiría el `WARNING` en `TC-A01`, pero añade complejidad y riesgo de romper consultas válidas sobre `spells` (donde sí existe `tipo_hechizo`). Se recomienda **no** hacerlo y aceptar el `WARNING` residual si persiste tras quitar ``(como `tipo`)``.

**Files likely to change**:
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/tests/unit/test_rules_rag_fidelity.py`
- `agent/tests/unit/test_csv_mongo_tool.py`

**Tests to add or update**:
- En `test_rules_rag_fidelity.py`: verificar que `_build_contextual_reminders()` / `build_generation_user_prompt()` incluye el recordatorio de orden de la Regla 9 para consultas tipo `TC-C01` (`IPB` / `M=4` + `1 acción`) y **no** lo activa para `TC-B02` (interrupción en combate) ni para consultas no relacionadas (`TC-F01`, `TC-B01`).
- En `test_csv_mongo_tool.py`: verificar que `CSV_TOOL_PLANNER_SYSTEM_PROMPT` no contiene el token literal ``(como `tipo`)`` y que `validate_filter_columns()` sigue rechazando `'tipo'` en `magic_runes.csv` con `WARNING`.

## Risks & Considerations

- **Limitación de modelo (`qwen3-8b-q4ks`, `Q4_K_S`, `temperature=0.2`):** El recordatorio condicional en `TC-C01` reduce el riesgo de regresión sin afectar a otros casos, pero **no garantiza determinismo al 100 %** entre corridas. De forma análoga, si el warning `rejected_keys: ['tipo']` persiste en `TC-A01` tras eliminar el *negative priming*, se considera comportamiento esperado del modelo 8B y no un defecto funcional (el `tool_guard` ya lo contiene).
- **Riesgo de regresión cruzada en `TC-B02`:** Mitigado excluyendo explícitamente `_QUERY_COMBAT_INTERRUPT_RE` en el disparador del nuevo recordatorio de `prompts.py`.
- **Observabilidad y seguridad:** Mantener el `WARNING` en `csv_mongo_tool.py:751` preserva la trazabilidad de filtros inválidos intentados por el LLM.
- **No incrementar `system_prompt`:** Mantener el cambio fuera de `GENERATION_SYSTEM_PROMPT` evita diluir reglas existentes ni aumentar la latencia por tokens de sistema.

## Open Questions

- Ninguna bloqueante para aplicar los dos ajustes mínimos; tras aplicar `/speckit-bug-fix`, confirmar en Corrida 22 si se mantiene `TC-F01 = 2/2`, `0/0/0/0` en higiene y si `TC-C01` recupera `2/2` de forma estable.
