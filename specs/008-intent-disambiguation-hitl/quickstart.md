# Quickstart Validation Guide: Desambiguación Interactiva de Consultas

**Feature**: `008-intent-disambiguation-hitl`  
**Date**: 2026-12-22

## Prerequisites

- Entorno Python 3.11+ gestionado con `uv` en `agent/`.
- Para pruebas automatizadas unitarias e integración: no se requieren instancias reales de Ollama, Qdrant ni MongoDB (se usan dobles en memoria).
- Para validación manual E2E en vivo: servicios `api-agent`, MongoDB (`MONGO_URI`), Qdrant (`QDRANT_URI`) y Ollama (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`) levantados con el corpus indexado (incluyendo al menos un concepto presente tanto en manual de reglas como en catálogo CSV de hechizos, p. ej., *Karma* / *Toque de Karma*).

## 1. Automated Test Validation

Ejecutar desde la raíz de `agent/`:

```powershell
Set-Location d:\Github\DMAI\agent
uv run pytest tests/unit/test_disambiguation.py tests/integration/test_disambiguation_flow.py -v
```

Y ejecutar la suite de regresión del flujo de grafo y persistencia:

```powershell
uv run pytest tests/unit/test_langgraph_flow.py tests/unit/test_mongo_store.py tests/unit/test_rules_rag_subgraph.py -v
```

Resultado esperado: todas las pruebas pasan (`0 failed`).

## 2. End-to-End Validation Scenarios

### Scenario A — Interrupción ante ambigüedad y resolución a reglas (US1 + US2)
1. Turno 1 (`POST /agent/query` o chat del Backoffice / Discord): enviar `"explícame el karma"`.
   - Esperado: `decision == "disambiguation_requested"`, `sources == []`, `llm_invoked == false`, pregunta clara en español nombrando la opción de reglas/mecánica y el hechizo candidato (sin estadísticas ni reglas adelantadas).
2. Turno 2 en la **misma** `session_key`: enviar `"Sobre la mecánica"`.
   - Esperado: se consulta únicamente Qdrant (sin CSV), se limpia `pending_disambiguation` y se devuelve la explicación de la mecánica de Karma.
3. Turno 3 en la misma `session_key`: enviar otra consulta no ambigua (p. ej., `"¿cómo funciona la iniciativa?"`).
   - Esperado: se evalúa desde cero sin arrastrar estado anterior.

### Scenario B — Resolución a hechizo/habilidad (US2)
1. Turno 1 en nueva `session_key`: enviar `"explícame el karma"`.
   - Esperado: `decision == "disambiguation_requested"`.
2. Turno 2: enviar `"El hechizo"`.
   - Esperado: se consulta únicamente MongoDB CSV para el hechizo elegido, se limpia `pending_disambiguation` y se devuelve la ficha en formato determinista oficial.

### Scenario C — Consultas inequívocas sin interrupción (US3)
- Enviar `"muéstrame el hechizo Toque de Karma"` → respuesta directa desde CSV sin pregunta de aclaración.
- Enviar `"¿cuáles son las reglas de iniciativa?"` → respuesta directa desde Qdrant sin pregunta de aclaración.
- Enviar una consulta inexistente en ambas fuentes → `decision == "no_data_cutoff"` sin pregunta de aclaración.

### Scenario D — Aislamiento entre sesiones y casos límite (US4 + Edge Cases)
- Sesión A con `pending_disambiguation` activo; Sesión B envía `"explícame el karma"` o `"el hechizo"` → Sesión B no hereda ni afecta el estado de Sesión A.
- Respuesta `"ambas"` → se devuelven ambas fuentes bajo secciones claramente separadas.
- Respuesta `"cancelar"` → `decision == "disambiguation_cancelled"` y estado limpio.
- Respuesta vaga `"no sé, tú dime"` una vez → reintento (`decision == "disambiguation_requested"`, `retry_count == 1`); segunda vez vaga → descarte (`decision == "disambiguation_cancelled"`).
- Nueva pregunta distinta en mitad de una aclaración (p. ej., `"¿cómo se calcula el daño por caída?"`) → se descarta la aclaración anterior y se responde la nueva consulta.

## References

- Modelos y transiciones: [data-model.md](data-model.md)
- Contratos HTTP e internos: [contracts/disambiguation-contract.md](contracts/disambiguation-contract.md)
- Decisiones de diseño: [research.md](research.md)
