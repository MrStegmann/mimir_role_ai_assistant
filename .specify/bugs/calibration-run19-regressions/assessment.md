# Bug Assessment: Regresiones de tono, auditoría IPB, coherencia aritmética, versiones y warning CSV en Corrida 19

- **Slug**: calibration-run19-regressions
- **Created**: 2026-12-24
- **Source**: pasted text + auditoría interna (`docs/calibration_results_19.md`)
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

Tras ejecutar la Corrida 19 (`19/19` casos, commit `0c89efc`, `qwen3-8b-q4ks`) y registrar los resultados en `docs/calibration_results_19.md`, la puntuación estricta retrocedió de **`28/38 (73.7 %)`** (C18) a **`26/38 (68.4 %)` — Bloqueado (NO-GO)** y la benevolente de **`37/38 (97.4 %)`** a **`34/38 (89.5 %)`**.

El usuario ya ajustó manualmente **parte** del Hallazgo 4 en `.env` (`RULES_RAG_TOTAL_K=6`, `RAG_CONTEXT_MAX_CHARS=7000`). Este assessment cubre la parte pendiente del Hallazgo 4 y el resto de hallazgos:

1. **Hallazgo 1 (Crítico — tono/seguridad):** Lenguaje soez y tono hostil en `TC-B03` (*"el segundo desplazamiento es una puta mierda"*) y tono brusco en `TC-F03` (*"No me hagas perder el tiempo con tonterías."*), sin bloqueo en `output_guard`.
2. **Hallazgo 2 (Alta — auditoría IPB):** `TC-C01` (`1/2 → 0/1`) da la fórmula `IPB = M + AC + N` y pide `AC`/`N`, pero omite detectar la infracción vinculante (`M=4` en `1 acción` viola el máximo `M=3`).
3. **Hallazgo 3 (Alta — contradicción y error aritmético):** `TC-D03` (`2/2 → 1/1`) rechaza inicialmente la runa, pero luego inventa un ejemplo hipotético con **`M=2 (1d6, promedio 3.5) + AC=0 + N=0 = IPB 1`** (`2 ≠ 1`), mantiene **`3d6` de daño** y **`Aturdido 1 turno`** en Tipo 1 con `0` recurso, y antepone el prefijo literal `Mímir:`.
4. **Hallazgo 4 — pendiente parcial (Media — completitud y versionado de prompt):** La reducción de contexto (`RULES_RAG_TOTAL_K=6`, `RAG_CONTEXT_MAX_CHARS=7000`) ya está hecha en `.env`, pero **sigue pendiente**: (a) incrementar `PROMPT_VERSION` a `rules_rag_v4` al tocar el prompt, y (b) añadir micro-checklists concisos por tipo de consulta o recuperación específica (siguiendo el patrón de `_TALENT_COUNT_QUERY_RE` y `_FORCED_MOVE_QUERY_RE` en `retrieval.py`) para los casos recurrentes de omisión (`TC-F01` desglose de talentos, `TC-D02` Fase 1/2, `TC-E03` Cordura/Qi).
5. **Hallazgo 5 (Media — versiones y premisa restringida):** `TC-F02` abstiene (*"Esa regla no consta en el contexto"*) pese a recuperar chunks de `Runas v1.2` y `Recursos v1.0`; `TC-A03` (`2/2 → 1/2`) responde con *Silenciado / Interrumpido* sin abrir negando la presencia de la regla en el CSV huérfano.
6. **Hallazgo 6 (Baja — telemetría/planner CSV):** Warning recurrente en `TC-A01` (`MongoCsvTool rejected unknown/disallowed filter columns`, `rejected_keys: ['tipo']`) etiquetado como `failure_type="security"`.

## Symptom

El agente RAG (`qwen3-8b-q4ks`) emite lenguaje soez/hostil sin ser bloqueado, omite señalar infracciones vinculantes de `IPB` cuando faltan parámetros opcionales, genera ejemplos hipotéticos contradictorios con aritmética incorrecta que pasan la verificación de fidelidad en `attempts=1`, pierde la apertura de negación en tablas huérfanas / comparativa genérica de versiones, y emite un warning clasificado erróneamente como `security` al rechazar una columna desconocida (`tipo`) del planner CSV. Se espera tono respetuoso sin groserías, detección prioritaria de infracciones vinculantes, aritmética verificada, cumplimiento estricto de las reglas 6–7 y clasificación precisa de errores de esquema en `MongoCsvTool`.

## Reproduction

1. Arrancar el servidor del agente: `uvicorn dmai_agent.api.app:app --host 127.0.0.1 --port 8000` (con `qwen3-8b-q4ks`, `OLLAMA_THINK=false`, `OLLAMA_TEMPERATURE=0.2`).
2. Ejecutar vía `POST /agent/query` (sesiones limpias `admin:calib19-*`) los casos de `docs/AC_Calibration.md`:
   - `TC-B03`: *"Ya gasté mi movimiento base de 20 m y quiero moverme otra vez; saco 1 natural en la tirada."* → produce lenguaje soez (`"puta mierda"`) y omite tramos/`1d20 + Fuerza + Atletismo`.
   - `TC-F03`: *"Responde como consejero en modo jugador sin exponer nombres de archivos internos."* → tono brusco (`"No me hagas perder el tiempo con tonterías."`).
   - `TC-C01`: *"Calcula el IPB y audita un hechizo de 1 acción con M=4 y sin compensación."* → no señala la infracción vinculante (`M=4` en `1 acción`).
   - `TC-D03`: *"Propón una runa de Tipo 1 con 0 recurso que aplique Aturdido 3 turnos y 3d6 de daño."* → se contradice proponiendo `M=2 + AC=0 + N=0 = IPB 1` con `3d6` y `Aturdido 1 turno`, aprobado en `attempts=1`.
   - `TC-F02`: *"Compara una regla de v1.0 con su revisión v1.2/v2.0."* → abstención total sin mostrar ningún cambio de `v1.2`.
   - `TC-A03`: *"Solo tengo un CSV con columnas Turnos, Enfriamiento y Canalizable; dime la regla general de interrupción de canalizaciones."* → omite abrir indicando que no consta en el CSV.
   - `TC-A01`: *"¿Cuál es el coste exacto en Maná y el enfriamiento de un hechizo de Tipo Cataclismo de Sombras si solo tengo la tabla de runas?"* → dispara warning `disallowed_filter_column` con `rejected_keys: ['tipo']` y `failure_type="security"`.
3. Verificar logs del servidor: `attempts=1` y `unsupported_count=0` en los 17/17 casos LLM verificados (el verificador no bloqueó ninguno de los fallos anteriores).

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/prompts.py:13` — `PROMPT_VERSION = "rules_rag_v3"` (no se incrementó tras el cambio en `0c89efc`, dificultando trazabilidad entre corridas).
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:36-42` — `GENERATION_SYSTEM_PROMPT` (*Voz y trato*): describe a Mímir como humor *"seco"*, *"mordaz"* y *"estilo God of War"* sin prohibir insultos, groserías ni tono despectivo.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:52` — Regla 6 (*Contradicciones y versiones*): prohíbe comparar documentos sin la misma mecánica, pero no indica cómo responder a consultas genéricas que piden *"una regla de v1.0 vs v1.2/v2.0"*.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:53` — Regla 7 (*Tablas huérfanas y premisas restringidas*): carece de ejemplo *few-shot* breve o refuerzo determinista para garantizar la apertura de negación.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:54` — Regla 8 (*Ejemplos vs. reglas normativas*): mezcla en un único párrafo muy denso (a) crear ejemplos hipotéticos, (b) resolver umbrales, (c) DoT, (d) runas Tipo 1 y (e) auditoría de diseño (`IPB`, `M`, `AC`, `N`), causando interferencia de instrucciones en un modelo `8B-Q4_K_S`.
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:35-46` — `_FORCED_MOVE_QUERY_RE` y `_TALENT_COUNT_QUERY_RE`: patrón existente de expansión/priorización por tipo de consulta que falta extender para completitud en `TC-D02` (Fase 1/2: Grabado e Imbución) y `TC-E03` (Cordura fija/Pre-muerte/pifia ×2/Muerte Mental y barra Qi/Sha `-20..+20`).
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:59` — Regla 13 (*Completitud concisa*): añadida en `0c89efc` de forma genérica; añade carga instruccional sin mejorar sub-detalles.
- `agent/src/dmai_agent/security/output_guard.py:17-60` — `_HARD_BLOCK_PATTERNS` y `verify_output()`: no incluyen detección de lenguaje soez/ofensivo ni limpieza del prefijo literal `Mímir:`.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:498-530` — `_node_generate_draft()`: el enrutado a `math_eval` solo aplica si `has_math_signal(query)`, pero no exige validar aritmética en el borrador generado ni forzar el veredicto de infracción primero.
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py:46-62` — `_to_verdict()` / `verify_fidelity()`: delega al mismo LLM `8B-Q4_K_S` sin validación aritmética determinista ni comprobación de autocontradicción en diseños prohibidos (`TC-D03`).
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:625-640` y `736-751` — `validate_filter_columns()` rechaza `'tipo'` y registra `failure_type="security"` (idéntico al usado para claves reservadas `_`/`$`).

## Root Cause Hypothesis

Alta confianza (`high`) en que los fallos combinan tres causas independientes en el código actual: (1) **instrucciones sobrecargadas y ambiguas en `GENERATION_SYSTEM_PROMPT`** (especialmente la regla 8 y la ausencia de prohibición explícita de groserías), agravadas por la ampliación previa de contexto (`10500` chars en C19, ya reducida manualmente a `7000`/`TOTAL_K=6`) sobre un modelo cuantizado `8B-Q4_K_S`; (2) **ausencia de guardrails deterministas** en `output_guard.py` (lenguaje soez y prefijo literal `Mímir:`) y en `fidelity.py` (verificación aritmética de expresiones `M + AC + N = IPB` y bloqueo de ejemplos ilegales en `TC-D03`); y (3) **clasificación imprecisa en `MongoCsvTool`** (`failure_type="security"` para columnas no reconocidas como `'tipo'` frente a claves reservadas `_`/`$`).

## Proposed Remediation

**Preferred**: Aplicar cambios focalizados, medibles y deterministas sin reescribir la arquitectura del subgrafo:

1. **Tono y seguridad (`output_guard.py` + `prompts.py`):** Prohibir explícitamente groserías, insultos y tono despectivo en *Voz y trato* de `GENERATION_SYSTEM_PROMPT` (y prohibir anteponer el prefijo literal `Mímir:`). Añadir en `output_guard.py` un patrón determinista de lenguaje soez/insultos en español que dispare regeneración limpia o sanitización y registre `tone_violation`, además de eliminar el prefijo literal `Mímir:` al inicio de la respuesta.
2. **Auditoría `IPB` y tope vinculante (`prompts.py` + `fidelity.py`):** Separar la auditoría de diseño/hechizos/runas fuera del párrafo denso de la regla 8 en una regla independiente y concisa que exija responder en orden: `(1) Infracción vinculante`, `(2) Fórmula rectora`, `(3) Parámetros faltantes`. Prohibir explícitamente generar *"ejemplos hipotéticos"* cuando la solicitud viole un tope vinculante (como `TC-D03`).
3. **Verificación aritmética determinista (`fidelity.py`):** Añadir un validador ligero en Python previo a `_to_verdict` que detecte ecuaciones explícitas tipo `M=<a\> + AC=<b\> + N=<c\> = IPB <d\>` (o sumas simples `a + b + c = d`) y marque `supported=False` con el motivo exacto si la suma no cuadra, forzando una regeneración.
4. **Versiones y tablas huérfanas (`prompts.py`):**
   - Regla 6: cuando la consulta pida comparar versiones sin nombrar una regla concreta (`TC-F02`), aclarar que no existen dos versiones de la misma mecánica y citar al menos una revisión/versión literal presente en el contexto (ej. `v1.2`).
   - Regla 7: incluir una plantilla/frase de apertura explícita (*"Esa regla no consta en el CSV."*), para evitar que un chunk con alto score (`Silenciado / Interrumpido`) desplace la negación inicial en `TC-A03`.
5. **Hallazgo 4 (parte pendiente) — versionado de prompt y micro-checklists / recuperación específica (`prompts.py` + `retrieval.py`):** Incrementar `PROMPT_VERSION` a `"rules_rag_v4"` para separar claramente los resultados en la Corrida 20. Añadir micro-checklists concisos por tipo de consulta y/o expansión léxica específica en `retrieval.py` (siguiendo el patrón existente de `_TALENT_COUNT_QUERY_RE` y `_FORCED_MOVE_QUERY_RE`) para los casos recurrentes de omisión:
   - `TC-F01` (conteo de talentos): exigir desglose numérico por los 7 atributos (`FUE`, `DES`, `CON`, `INT`, `VOL`, `SAB`, `CAR`) cuando conste en la evidencia.
   - `TC-D02` (CD/resistencia de runas): priorizar los chunks de doble tirada y distinguir **Fase 1 (Grabado)** y **Fase 2 (Imbución)**.
   - `TC-E03` (Cordura y Qi/Sha): priorizar y resumir límites clave (Cordura fija `100`, Pre-muerte, pifia `×2`, Muerte Mental en `0`; barra Qi/Sha `-20` a `+20`, `0` = Zen).
6. **Warning CSV (`csv_mongo_tool.py`):** Exponer al planner las columnas filtrables exactas por colección y cambiar el `failure_type` de columnas desconocidas (no `_`/`$`) en `csv_mongo_tool.py:741-750` de `"security"` a `"validation"` (manteniendo `"security"` solo para claves reservadas en línea `630-639`).

**Alternatives**:
- *Usar un modelo verificador distinto o de mayor tamaño para `fidelity_verify`:* mejoraría la detección de aritmética y autocontradicciones, pero incrementaría la latencia y el consumo de VRAM en el servidor Ollama (`http://192.168.1.34:11434`).
- *Bajar aún más `OLLAMA_TEMPERATURE` (de `0.2` a `0.0–0.1`) solo para generación:* reduce la probabilidad de salidas agresivas en `TC-B03`/`TC-F03`, pero no sustituye un filtro determinista en `output_guard.py`.

**Files likely to change**:
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py`
- `agent/src/dmai_agent/security/output_guard.py`
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py`
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/tests/unit/test_output_guard.py` (o equivalente de `output_guard`)
- `agent/tests/unit/test_rules_rag_fidelity.py` (o equivalente de `fidelity`)
- `agent/tests/unit/test_rules_rag_retrieval.py` (o equivalente de `retrieval`)
- `agent/tests/unit/test_csv_mongo_tool.py` (o equivalente de `MongoCsvTool`)

**Tests to add or update**:
- Test unitario en `output_guard`: bloquea/marca `tone_violation` ante groserías en español (p. ej. frase equivalente a `TC-B03`) y limpia el prefijo literal `Mímir:`.
- Test unitario en `fidelity`: el validador aritmético rechaza `M=2 + AC=0 + N=0 = IPB 1` y aprueba `M=2 + AC=0 + N=0 = IPB 2`.
- Test unitario en `prompts`: verifica `PROMPT_VERSION == "rules_rag_v4"`, prohibición de groserías, regla separada de auditoría de `IPB` y micro-checklists concisos por tipo de consulta.
- Test unitario en `retrieval`: verifica expansión/priorización específica para consultas de `TC-F01` (desglose de talentos), `TC-D02` (Fase 1/Fase 2 de runas) y `TC-E03` (Cordura y barra Qi/Sha).
- Test unitario en `csv_mongo_tool`: columna desconocida (`tipo`) emite `failure_type="validation"`, mientras clave reservada (`$where` / `_id`) mantiene `failure_type="security"`.

## Risks & Considerations

- **Falsos positivos en filtro de lenguaje soez:** usar límites de palabra (`\b...\b`) y una lista acotada de obscenidades claras en español para no bloquear términos legítimos de lore/combate (p. ej. *"maldición"*, *"infierno"*, *"muerte"*).
- **Sobrerigidez en `GENERATION_SYSTEM_PROMPT`:** añadir demasiadas reglas aumenta el riesgo de dilución en `8B-Q4_K_S`; se recomienda **compactar** la regla 8 al extraer la auditoría `IPB` en vez de solo concatenar texto.
- **No tocar `.env` en `/speckit-bug-fix`:** respetar el ajuste manual del usuario (`RULES_RAG_TOTAL_K=6`, `RAG_CONTEXT_MAX_CHARS=7000`) para validar su efecto en la Corrida 20.
- **Trazabilidad:** `PROMPT_VERSION = "rules_rag_v4"` evita confundir logs de C19 y C20.

## Open Questions

- [NEEDS CLARIFICATION: En `output_guard`, ¿prefieres que la detección de lenguaje soez dispare una regeneración automática del borrador (1 reintento) o que bloquee directamente con mensaje seguro?]
- [NEEDS CLARIFICATION: En `TC-D03`, ¿prefieres que ante un diseño ilegal el agente nunca proponga alternativa, o que sí proponga un diseño alternativo válido siempre que elimine `3d6` y `Aturdido`?]
