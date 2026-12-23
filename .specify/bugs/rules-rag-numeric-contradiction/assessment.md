# Bug Assessment: Error aritmético, autocontradicción y rechazo innecesario en ejemplos de daño masivo (`rules_rag`)

- **Slug**: rules-rag-numeric-contradiction
- **Created**: 2026-12-22
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

> La respuesta del agente tiene **un error matemático grave, una autocontradicción interna, un rechazo innecesario y pérdida de tono**, además de algunas omisiones de la regla.
>
> - **Error de comparación numérica (contradicción con la regla):** *"el daño neto es **7**. No te causa herida, porque el umbral es **5** (tu CON) y el daño neto no alcanza ese umbral."* Realidad: `7 > 5`; según `docs/manual/gu_a_oficial_de_heridas_y_sanaci_n_v1_0.md` (L67–L68), con `CON 5` y daño neto `7` **sí se produce una Herida Leve**.
> - **Autocontradicción directa dentro de la misma respuesta:** primero afirma que `7` no causa herida con umbral `5` y en la línea siguiente dice *"Si el daño neto fuera **6 o más**, sí generaría una herida."* (`7 ≥ 6`).
> - **Rechazo innecesario e incoherente:** el usuario pidió un ejemplo genérico (*"ponme un ejemplo de daño masivo"*); el agente dice *"Sin eso, no puedo mostrar un ejemplo concreto"* y acto seguido inventa uno (`CON 5`, daño `10`, mitigación `3`).
> - **Omisiones e imprecisiones frente al manual:** no precisa *Herida Leve*, *único impacto*, mínimo absoluto de `5`, `CON` base (mínimo `1`), umbral de Élites (`2 × CON`, mín. `10`) y Jefes (`2 × CON`, mín. `15`), ni fuentes de mitigación más allá de *"armadura"* (escudo, Fortaleza, reducción mágica).
> - **Estilo y cumplimiento del pipeline `rules_rag`:** tono brusco/genérico fuera de la voz de Mímir; falso negativo del auditor de fidelidad (`verify_fidelity`) ante comparaciones numéricas y autocontradicción interna; sesgo de la regla *"Cero invención"* hacia rechazar ejemplos ilustrativos. Cumple ausencia de LaTeX, emojis y tablas Markdown.

## Symptom

Ante una consulta genérica que pide un ejemplo ilustrativo de la regla de daño masivo (*"ponme un ejemplo de daño masivo"*), el subgrafo `rules_rag` devuelve una respuesta que: (1) invierte la comparación numérica `7 > 5` afirmando que no se produce herida cuando sí corresponde una **Herida Leve**, (2) se contradice inmediatamente diciendo que `6 o más` sí causaría herida, (3) rechaza innecesariamente dar el ejemplo por falta de datos de ficha antes de inventar uno de todos modos, (4) omite matices normativos clave de la regla y pierde la voz de Mímir. Se esperaba un ejemplo ilustrativo directo, aritméticamente correcto, coherente con `docs/manual/gu_a_oficial_de_heridas_y_sanaci_n_v1_0.md` y rechazado por `verify_fidelity` si contenía una contradicción numérica o interna.

## Reproduction

1. Asegurar que `docs/manual/gu_a_oficial_de_heridas_y_sanaci_n_v1_0.md` esté indexado en el retriever de `rules_rag`.
2. Enviar al agente la consulta: *"ponme un ejemplo de daño masivo"*.
3. El flujo pasa por `RulesRAGSubgraph._node_generate_draft()` → `_node_fidelity_verify()` → `_route_after_fidelity()`.
4. `[NEEDS CLARIFICATION: Confirmar el modelo exacto de Ollama/LLM activo en el entorno donde se produjo la traza, el log estructurado `rules_rag` (campos `attempts`, `supported`, `evidence_count`, `sources`) y los fragmentos exactos recuperados para esa ejecución.]`
5. Observar que el borrador generado con `think=False` puede contener comparaciones numéricas invertidas, autocontradicción interna y rechazo/petición de datos de ficha, y pasar `verify_fidelity` como `supported=True`.

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/prompts.py:25-38` — `FIDELITY_SYSTEM_PROMPT` menciona `"contradice internamente"` (L29), pero no instruye explícitamente a auditar aritmética ni desigualdades (`daño_neto = daño - mitigación`, `daño_neto > umbral`, mínimo absoluto), y su regla 3 (L32) indica no marcar `"ejemplos bien acotados"`, lo que puede relajar la revisión de ejemplos numéricos.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:40-72` — `GENERATION_SYSTEM_PROMPT` exige *"Cero invención ni extrapolación"* (L51) y tono Mímir (L42–L46), pero no aclara que, cuando el usuario pide un ejemplo ilustrativo sin aportar ficha, el agente debe inventar valores *de ejemplo* claramente etiquetados (sin negarse ni pedir datos personales) y mostrar explícitamente la comparación numérica paso a paso (`7 > 5`).
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py:44,48-62,76-170` — `verify_fidelity()` invoca al LLM con `temperature=0.0` y `think=False` (L114), y `_FidelityAuditOutput.checks` tiene un tope de `max_length=5` (L44). Al no haber razonamiento previo ni validación aritmética determinista en `_to_verdict()`, comparaciones erróneas (`7` no alcanza `5`) y autocontradicciones en un ejemplo largo pueden quedar sin auditar o ser mal clasificadas como `"supported"`.
- `agent/src/dmai_agent/graph/rules_rag/generation.py:120-145,148-176` — `generate_draft()` (L140) y `regenerate_once()` (L169) ejecutan con `think=False`, reduciendo la fiabilidad en cálculo aritmético y verificación de desigualdades en un solo paso.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:410-477,530-539` — Confirma que toda respuesta no formateada determinísticamente como hechizo sí atraviesa `_node_fidelity_verify`; por lo tanto, el problema no es una omisión del nodo de auditoría sino un falso negativo del propio verificador (salvo que exista otro entrypoint fuera de `RulesRAGSubgraph`).
- `docs/manual/gu_a_oficial_de_heridas_y_sanaci_n_v1_0.md:49-70` — Fuente normativa de referencia: fórmula de daño neto (L53), `CON` base mínimo `1` (L56), *Herida Leve* por impacto único superior a `CON` con mínimo absoluto `5` (L67), y umbrales `2 × CON` con mínimo `10` (Élites) / `15` (Jefes) (L68).
- `agent/tests/unit/test_rules_rag_fidelity.py:114-131` — Test `test_prompts_define_version_and_hardened_guardrails` fija `PROMPT_VERSION == "rules_rag_v2"` y comprueba frases clave de ambos prompts; deberá actualizarse si cambia la versión o los invariantes del prompt.

## Root Cause Hypothesis

Alta confianza (`high`) en los tres factores concurrentes:
1. **Prompt de generación ambiguo ante ejemplos hipotéticos y aritmética:** `GENERATION_SYSTEM_PROMPT` penaliza la invención sin distinguir entre inventar reglas/datos de ficha y construir un ejemplo numérico ilustrativo pedido por el usuario, lo que empuja a rechazos incoherentes (*"Sin eso, no puedo..."*) y a pérdida del tono de Mímir. Además, no obliga a escribir explícitamente la comparación (`daño_neto > umbral`) al resolver un ejemplo.
2. **Falso negativo del auditor de fidelidad en comparaciones numéricas:** `verify_fidelity()` corre con `think=False`, `temperature=0.0` y un máximo de `5` claims en `_FidelityAuditOutput.checks`, sin instrucción explícita de recalcular restas/desigualdades ni validación determinista en Python. Cuando el borrador contiene reglas normativas + ejemplo numérico + conclusiones, las desigualdades invertidas (`7` frente a umbral `5` y *"6 o más"*) pueden pasar desapercibidas.
3. **Ausencia de verificación determinista o de scratchpad para matemática simple:** Sin `think=True` ni una comprobación en código sobre operaciones y comparaciones explícitas, los modelos locales pequeños son propensos a errores de comparación numérica y autocontradicción en respuestas con `rules_rag`.

## Proposed Remediation

**Preferred**: Endurecer ambos prompts y añadir una salvaguarda determinista ligera para comparaciones numéricas/ejemplos sin romper los contratos de `rules_rag`:

1. **Ajustar `GENERATION_SYSTEM_PROMPT` (`prompts.py`)**:
   - Añadir una subregla explícita para **ejemplos ilustrativos pedidos por el jugador**: si el usuario pide un ejemplo de una regla (sin exigir datos de su ficha), no rechazar ni pedir datos; proponer directamente valores hipotéticos sencillos y etiquetarlos como ejemplo, respetando la voz de Mímir.
   - Instruir que, al dar ejemplos numéricos de umbrales o fórmulas, se indique la operación en texto plano y la comparación explícita (ej. `10 - 3 = 7; como 7 > 5, sí se supera el umbral de 5`).
   - Recordar cubrir las condiciones esenciales de la regla presente en el contexto (p. ej., tipo de herida, impacto único, mínimo absoluto y excepciones de categoría si constan en la evidencia).
   - Evaluar si corresponde incrementar `PROMPT_VERSION` (p. ej., a `rules_rag_v3`) para trazabilidad en logs.

2. **Endurecer `FIDELITY_SYSTEM_PROMPT` (`prompts.py`) y `verify_fidelity` (`fidelity.py`)**:
   - Instruir explícitamente en `FIDELITY_SYSTEM_PROMPT` a priorizar dentro de `checks` cualquier **cálculo aritmético, comparación numérica o conclusión de umbral** presente en el borrador, recalculándola paso a paso dentro de `reason` antes de elegir `status`, y marcar `"contradicted"` si el ejemplo falla la desigualdad o se desmiente entre oraciones.
   - Aclarar en la regla 3 que la tolerancia a *"ejemplos bien acotados"* **no** exime errores matemáticos, comparaciones invertidas ni autocontradicciones.
   - Considerar subir el tope de `checks` (p. ej., de `5` a `8`) en `_FidelityAuditOutput` (ajustando `_FIDELITY_NUM_PREDICT` si hiciera falta) o mantener `5` priorizando explícitamente claims numéricos/comparativos.

3. **Evaluar salvaguarda adicional (opcional / según latencia)**:
   - Probar en evaluación real si habilitar razonamiento acotado (`think`) en `verify_fidelity` o un posprocesador determinista para patrones de comparación simples (p. ej. `X > Y` / `X no supera Y` cuando ambos enteros están explícitos en la misma frase) reduce los falsos negativos sin degradar el timeout de `20.0s`.

**Alternatives**:
- **Solo activar `think=True` en `generate_draft` y `verify_fidelity`**: mejora la aritmética en modelos con soporte de reasoning, pero incrementa latencia en CPU/GPU local y aumenta riesgo de `inference_timeout` (`RulesRAGUnavailableError`). Trade-off desfavorable frente a endurecer prompts + validación ligera primero.
- **Usar plantillas deterministas solo para daño masivo (similar a `spell_formatter.py`)**: elimina errores en esta regla concreta, pero no generaliza a otros ejemplos numéricos del manual (curación, tiradas, mitigación, costes de maná, etc.) y añade deuda de mantenimiento.

**Files likely to change**:
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py` (si se ajusta `max_length` de `checks`, `_FIDELITY_NUM_PREDICT` o se añade chequeo determinista)
- `agent/tests/unit/test_rules_rag_fidelity.py`
- `agent/tests/unit/test_rules_rag_generation.py`

**Tests to add or update**:
- Actualizar `test_prompts_define_version_and_hardened_guardrails` en `agent/tests/unit/test_rules_rag_fidelity.py` para verificar las nuevas directrices de ejemplos ilustrativos, verificación aritmética/desigualdades y la versión de prompt que se adopte.
- Añadir test unitario en `test_rules_rag_fidelity.py` cubriendo un borrador de daño masivo con error numérico (`7` no supera umbral `5`) y autocontradicción (`6 o más` sí causaría herida) marcado como `status="contradicted"`, comprobando que `verify_fidelity` devuelve `supported=False` con la claim preservada.
- Añadir test de integración o regresión en evaluación (prompt real contra el modelo local) con `"ponme un ejemplo de daño masivo"` verificando: sin rechazo innecesario, `10 - 3 = 7 > 5` ⇒ **Herida Leve**, sin autocontradicción y con mención de las condiciones clave presentes en la evidencia.

## Risks & Considerations

- **Falsos positivos de `verify_fidelity`**: si el auditor se vuelve demasiado estricto con ejemplos ilustrativos bien hechos, podría disparar `regenerate_once` o `INSUFFICIENT_EVIDENCE_MESSAGE` (`no_data_cutoff`). Conviene distinguir con precisión entre inventar *reglas* e inventar *valores de ejemplo*.
- **Latencia y presupuesto de tokens**: aumentar `checks` o `_FIDELITY_NUM_PREDICT` puede alargar la llamada de verificación y acercarla al timeout (`verify_timeout_seconds=20.0` por defecto en `RulesRAGSubgraph`).
- **Compatibilidad de tests/observabilidad**: cambiar `PROMPT_VERSION` afecta a `test_prompts_define_version_and_hardened_guardrails` y a la agrupación de métricas por `prompt_version` en logs (`subgraph.py:678`).
- **Cobertura parcial del contexto**: las omisiones señaladas en el reporte (Élites/Jefes, mitigación completa, mínimo `5`) solo pueden exigirse si el chunk correspondiente entró dentro de `context_max_chars` y `total_k`.

## Open Questions

- [NEEDS CLARIFICATION: ¿Qué modelo exacto de Ollama se estaba usando cuando ocurrió la respuesta defectuosa?]
- [NEEDS CLARIFICATION: ¿Se dispone del log `rules_rag` de esa ejecución (valores de `attempts`, `supported`, `sources`, `evidence_count` y `unsupported_claims_preview`) para confirmar si `verify_fidelity` aprobó el borrador en el intento 1 o tras `regenerate_once`?]
- [NEEDS CLARIFICATION: ¿Se prefiere mantener `PROMPT_VERSION = "rules_rag_v2"` o subirlo a `"rules_rag_v3"` al aplicar el fix?]
