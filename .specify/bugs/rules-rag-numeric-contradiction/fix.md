# Bug Fix: Error aritmético, autocontradicción y rechazo innecesario en ejemplos de daño masivo (`rules_rag`)

- **Slug**: rules-rag-numeric-contradiction
- **Fixed**: 2026-12-22
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Se endurecieron los prompts de generación y auditoría de fidelidad en `rules_rag` (subiendo `PROMPT_VERSION` a `rules_rag_v3`) para permitir ejemplos ilustrativos etiquetados sin rechazos innecesarios, exigir comparaciones numéricas explícitas paso a paso y priorizar el recálculo aritmético/de desigualdades en `verify_fidelity`. Además, se amplió el límite de `checks` en `_FidelityAuditOutput` de `5` a `8` (con `_FIDELITY_NUM_PREDICT = 1024`) para evitar que comparaciones numéricas dentro de respuestas con ejemplo queden sin auditar.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Sube `PROMPT_VERSION` a `rules_rag_v3`; añade guía de ejemplos ilustrativos y comparación explícita en `GENERATION_SYSTEM_PROMPT`; exige recálculo aritmético/de desigualdades y aclara regla 3 en `FIDELITY_SYSTEM_PROMPT`. |
| `agent/src/dmai_agent/graph/rules_rag/fidelity.py` | modified | Amplía `_FidelityAuditOutput.checks` `max_length` de `5` a `8`, `_FIDELITY_NUM_PREDICT` de `768` a `1024` y actualiza el mensaje de reparación de esquema. |
| `agent/tests/unit/test_rules_rag_fidelity.py` | modified / added test | Actualiza aserciones de `PROMPT_VERSION == "rules_rag_v3"`, `num_predict == 1024`, `maxItems == 8` y añade test de regresión para ejemplo de daño masivo con error `7 > 5` y autocontradicción. |
| `agent/tests/unit/test_rules_rag_generation.py` | added test | Verifica que `generate_draft` inyecta las directrices de ejemplo ilustrativo, no rechazo y comparación numérica explícita. |

## Diff Highlights (optional)

- `prompts.py`:
  - `PROMPT_VERSION = "rules_rag_v3"`
  - En `FIDELITY_SYSTEM_PROMPT`, regla 1 evalúa hasta `8` afirmaciones priorizando cálculos aritméticos, comparaciones numéricas y conclusiones de umbral; regla 2 pide recalcular la operación y la desigualdad exacta en `reason` antes de elegir `status`; regla 3 aclara que la tolerancia a ejemplos ilustrativos **no** exime errores matemáticos, comparaciones invertidas ni autocontradicciones.
  - En `GENERATION_SYSTEM_PROMPT`, regla 8 indica que ante un ejemplo ilustrativo pedido sin datos de ficha no se rechace ni se pidan datos personales, se etiqueten valores hipotéticos en voz de Mímir, se muestre la operación y comparación en texto plano (`10 - 3 = 7; como 7 > 5, sí supera el umbral de 5`) y se mencionen las condiciones esenciales presentes en la evidencia.
- `fidelity.py`:
  - `_FIDELITY_NUM_PREDICT = 1024`
  - `checks: list[_ClaimAuditItem] = Field(default_factory=list, max_length=8)`

## Tests Added or Updated

- `agent/tests/unit/test_rules_rag_fidelity.py::test_prompts_define_version_and_hardened_guardrails` — Verifica `rules_rag_v3` y las nuevas frases clave de ejemplos ilustrativos y auditoría aritmética/desigualdades.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_verify_fidelity_passes_json_schema_format_and_repairs_once` — Verifica `maxItems == 8` en el esquema JSON y `options == {"num_predict": 1024}`.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_verify_fidelity_rejects_numeric_contradiction_in_massive_damage_example` — Confirma que un borrador de daño masivo con comparación invertida (`7` no supera `5`) y autocontradicción (`6 o más`) marcado como `contradicted` produce `supported=False` preservando la claim y `evidence_refs`.
- `agent/tests/unit/test_rules_rag_generation.py::test_generate_draft_system_prompt_allows_illustrative_numeric_examples` — Confirma que `generate_draft` envía al LLM las nuevas instrucciones de ejemplo ilustrativo y comparación explícita.

## Local Verification

- Commands run: `uv run --directory agent pytest tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_generation.py -q` → `26 passed, 17 warnings in 0.40s`.
- Manual checks: Ninguna ejecución end-to-end contra Ollama/LLM local en este paso (ver Follow-ups).

## Deviations from Assessment

- No se añadió un posprocesador determinista en Python para desigualdades en texto libre ni se habilitó `think=True` en `verify_fidelity` / `generate_draft`, ya que el assessment los planteó como salvaguardas opcionales dependientes de evaluación real con latencia local.
- Se subió `PROMPT_VERSION` a `rules_rag_v3` para trazabilidad en logs.

## Follow-ups

- Ejecutar prueba de regresión end-to-end contra el modelo local de Ollama con `"ponme un ejemplo de daño masivo"` (por ejemplo en `/speckit-bug-test`) para confirmar ausencia de rechazo, `10 - 3 = 7 > 5` ⇒ Herida Leve, ausencia de autocontradicción y latencia dentro de `verify_timeout_seconds=20.0`.
- Si el modelo local sigue incurriendo en falsos negativos numéricos pese al prompt endurecido, evaluar en una iteración posterior un validador determinista de desigualdades simples o razonamiento acotado (`think`) en `verify_fidelity`.
