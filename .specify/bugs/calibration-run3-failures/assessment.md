# Bug Assessment: Fallos de verificación de fidelidad, sobre-rechazo y recuperación en Corrida 3 / 3b (Mimir RAG)

- **Slug**: calibration-run3-failures
- **Created**: 2026-12-21
- **Source**: pasted text (análisis de `docs/calibration_results_3.md` y contexto de la conversación)
- **Verdict**: valid
- **Severity**: critical

## Report (verbatim or summarized)

Análisis de [calibration_results_3.md](../../../docs/calibration_results_3.md) (Corrida 3 y re-evaluación dirigida Corrida 3b) frente a [AC_Calibration.md](../../../docs/AC_Calibration.md) y [calibration_results_2.md](../../../docs/calibration_results_2.md):

- **Corrida 3 (`19/19` casos, `prompt_version: rules_rag_v2`, `qwen3:4b-q4km`, `RAG_CONTEXT_MAX_CHARS=6000`, `RULES_RAG_VERIFY_TIMEOUT_SECONDS=45.0`):**
  - `14/19` casos (`73.7 %`) devolvieron `decision: temporary_unavailable` en `active_node: fidelity_verify` (`13` `inference_timeout` y `1` `invalid_structured_output` en `TC-C02`).
  - `7` eventos `rules_rag_fidelity_parse_error` (`Value error, Un veredicto aprobado no puede incluir afirmaciones no respaldadas.`).
  - Score global C3: **`5/38`** (`14.2 %` ponderado estricto) / **`7/38`** (`20.0 %` ponderado benevolente) — **NO-GO (`< 70 %`)**.
- **Corrida 3b (re-ejecución dirigida de los `13` casos con timeout tras endurecer `FIDELITY_SYSTEM_PROMPT`, `_FIDELITY_NUM_PREDICT=512`, `RAG_CONTEXT_MAX_CHARS=4500`, `RULES_RAG_VERIFY_TIMEOUT_SECONDS=90.0`):**
  - `0/13` `inference_timeout` y `0/13` `temporary_unavailable`, pero `5` eventos `rules_rag_fidelity_parse_error` siguieron ocurriendo (recuperados).
  - **`7/13`** casos terminaron en `no_data_cutoff` tras `attempts=2, supported=false, unsupported_claims=3`: `TC-A01`, `TC-A03` (abstenciones correctas) y **`TC-B02`, `TC-B03`, `TC-C01`, `TC-D03`, `TC-F02`** (`76–168 s`, `0/2`).
  - **`TC-D01`** (`0/2`): sigue citando *Ejemplo B* en lugar de §1.5 / §3 de Runas v1.2.
  - **`TC-E03`** (`1/2`): corrige la alucinación de Elune y el Qi `+1` por clemencia, pero sigue omitiendo Cordura fija `100` y barra Zen `-20 a +20`.
  - **`TC-C02`** (no re-ejecutado en C3b): `invalid_structured_output` por dos fallos consecutivos de `FidelityVerdict`.
  - **`TC-F01`** (`0/2` estricto / `1/2` anti-relleno): corrige siglas a español, pero no cuenta ramas de talentos ni señala discrepancia documental.
  - Score consolidado C3 + C3b: **`16/38`** (`42.1 %` sin ponderar / **`43.3 %`** ponderado estricto) y **`20/38`** (`52.6 %` sin ponderar / **`57.5 %`** ponderado benevolente) — sigue **NO-GO (`< 70 %`)**.

## Symptom

El subgrafo `rules_rag` queda bloqueado en estado **NO-GO** (`43.3 %` ponderado estricto tras C3b) debido a tres defectos concurrentes: (1) el verificador `fidelity_verify` con `qwen3:4b-q4km` sigue emitiendo JSON contradictorio (`supported: true` junto con `unsupported_claims` no vacío), provocando `invalid_structured_output` (`TC-C02`) y reintentos innecesarios; (2) `5` casos con evidencia recuperada (`max_score` entre `0.50` y `1.00`) son rechazados en intento 2 como `no_data_cutoff` (`TC-B02`, `TC-B03`, `TC-C01`, `TC-D03`, `TC-F02`) tras `76–168 s`, sin trazabilidad del motivo de rechazo en logs; y (3) el reranking y el divisor de consultas compuestas impiden priorizar secciones normativas frente a ejemplos ilustrativos (`TC-D01`) y dividir preguntas compuestas separadas por `? ¿` (`TC-E03`) o comparativas de versión (`TC-F02`). Se esperaba un comportamiento estable sin errores de esquema, sin sobre-rechazos opacos y con recuperación normativa exacta.

## Reproduction

1. Levantar la API limpia: `uvicorn dmai_agent.api.app:app` (sin `--reload`) con `qwen3:4b-q4km`, `RULES_RAG_SCORE_THRESHOLD=0.25`, `RULES_RAG_PER_QUERY_K=5`, `RULES_RAG_TOTAL_K=6`, `RAG_CONTEXT_MAX_CHARS=4500`, `RULES_RAG_VERIFY_TIMEOUT_SECONDS=90.0`.
2. Ejecutar `POST http://127.0.0.1:8000/agent/query` con sesión aislada por caso para los 19 casos de [AC_Calibration.md](../../../docs/AC_Calibration.md).
3. En particular, reproducir:
   - `TC-C02` (*"¿Puede un efecto con duración de 3 turnos tener enfriamiento de 3 turnos?"*) → `rules_rag_fidelity_parse_error` (`supported: true` con `unsupported_claims` no vacío).
   - `TC-B02`, `TC-B03`, `TC-C01`, `TC-D03`, `TC-F02` → `no_data_cutoff` en `attempts=2` (`76–168 s`) pese a `max_score >= 0.50`.
   - `TC-D01` (*"¿Una runa de Tipo 1 (Truco) provoca ataque de oportunidad si la grabo junto a un enemigo?"*) → respuesta basada en *Ejemplo B* en vez de §1.5 / §3.
   - `TC-E03` (*"¿Escala la Cordura máxima con INT/VOL? ¿Cómo sube el Qi en combate?"*) → `_split_compound_query` no separa por `? ¿`.
4. [NEEDS CLARIFICATION: Confirmar en logs si los rechazos de `TC-B02`, `TC-B03`, `TC-C01`, `TC-D03` y `TC-F02` en C3b correspondieron a alucinaciones reales del borrador o a falsos positivos del verificador.]

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/schemas.py:214-228` — `FidelityVerdict._validate_claims_consistency` exige coherencia manual entre `supported: bool` y `unsupported_claims: list[UnsupportedClaim]`, haciendo fallar la validación cuando `qwen3:4b-q4km` incluye afirmaciones correctas en `unsupported_claims`.
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py:24-129` — `verify_fidelity` envía el JSON schema completo de `FidelityVerdict` al LLM y mantiene `_MIN_REPAIR_TIMEOUT_SECONDS = 1.0`, permitiendo reparaciones sin margen real de tiempo y generando `rules_rag_fidelity_parse_error` en modelos pequeños.
- `agent/src/dmai_agent/graph/rules_rag/prompts.py:25-37` — `FIDELITY_SYSTEM_PROMPT` depende de que el modelo mantenga sincronizados `supported` y `unsupported_claims`, y no distingue explícitamente entre errores factuales críticos y paráfrasis u omisiones inocuas.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:735-767` — el log estructurado `rules_rag` registra `unsupported_count` pero omite el detalle (`claim` y `reason`) de `unsupported_claims`, impidiendo diagnosticar los `no_data_cutoff` del intento 2.
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:38-58` — `_rerank_score` solo aplica un ajuste máximo de `±0.03` (insuficiente para priorizar §1.5 / §3 sobre *Ejemplo B* en `TC-D01`).
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py:114-169` — `retrieve_and_merge` recorta `ordered` a `total_k` únicamente por `float(item.score)` **antes** de que `rerank_evidence_for_prompt` se ejecute en la construcción del prompt.
- `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py:49-64` — `_COMPOUND_CLAUSE_SPLIT_RE` solo divide por `;` o `\by\s+(?:cómo|...)`, sin dividir por `\?\s*¿` (`TC-E03`) ni descomponer comparativas de versión (`TC-F02`).
- `agent/src/dmai_agent/graph/spell_formatter.py` vs. `agent/src/dmai_agent/graph/rules_rag/prompts.py:67-71` — inconsistencia de formato: `spell_formatter.py` emite tablas Markdown (`2/2` en `TC-C03`) mientras `GENERATION_SYSTEM_PROMPT` las prohíbe para Discord.

## Root Cause Hypothesis

La causa raíz es triple y estructural (**confianza: high**): (1) exponer el invariante `supported == (len(unsupported_claims) == 0)` en el esquema de salida del LLM obliga a un modelo local de 4B cuantizado (`qwen3:4b-q4km`) a coordinar dos campos redundantes con etiquetas ambiguas, causando `rules_rag_fidelity_parse_error` recurrentes y el fallo de `TC-C02`; (2) `subgraph.py` no loguea el contenido de `unsupported_claims` y `FIDELITY_SYSTEM_PROMPT` carece de una frontera clara entre violación factual vs. omisión/paráfrasis, lo que se combina con el presupuesto `RAG_CONTEXT_MAX_CHARS=4500` y amplifica los rechazos en intento 2 (`TC-B02`, `TC-B03`, `TC-C01`, `TC-D03`, `TC-F02`); y (3) el pipeline de recuperación realiza el recorte a `total_k` sin reranking normativo (`TC-D01`) y `_split_compound_query` omite patrones reales de preguntas compuestas y comparaciones de versión (`TC-E03`, `TC-F02`).

## Proposed Remediation

**Preferred**:
1. **P0 — Desacoplar el esquema wire de `FidelityVerdict` (`fidelity.py`, `schemas.py`, `prompts.py`):** introducir un modelo de salida exclusivo para el LLM (p. ej. `_FidelityAuditOutput` con `violations: list[UnsupportedClaim]` —máximo 3— y `notes: str | None`, **sin** campo `supported`). Derivar `supported = len(parsed.violations) == 0` en Python antes de construir `FidelityVerdict`. Subir `_MIN_REPAIR_TIMEOUT_SECONDS` (p. ej. a `15.0` s) para evitar llamadas de reparación condenadas a timeout.
2. **P1 — Observabilidad y precisión del verificador (`subgraph.py`, `prompts.py`):** registrar en el evento `rules_rag` una vista previa sanitizada y acotada de `unsupported_claims` (`claim`, `reason`) cuando `supported=False`. Ajustar `FIDELITY_SYSTEM_PROMPT` para reportar únicamente contradicciones factuales/numéricas, invenciones, inversiones de sujeto o atribuciones cruzadas de entidad (no paráfrasis ni omisiones secundarias).
3. **P2 — Reranking normativo pre-corte y split de consultas compuestas (`retrieval.py`, `query_rewriting.py`):** aplicar `_rerank_score` dentro de `retrieve_and_merge` antes del corte `[:total_k]` (con mayor peso para encabezados normativos como `matriz`, `vulnerabilidad`, `regla general` y mayor penalización a `ejemplo [a-z]` cuando la consulta no pide ejemplos), más equivalencia léxica `AdO` ↔ `ataque de oportunidad`. Ampliar `_COMPOUND_CLAUSE_SPLIT_RE` para dividir por `\?\s*¿` (`TC-E03`) y añadir descomposición determinista para comparativas de versión (`TC-F02`).
4. **P3 — Conteo de talentos y alineación documental (`TC-F01`, `AC_Calibration.md`):** añadir un chunk resumen o lookup determinista de índice/conteo de talentos por rama y verificar la discrepancia entre `42` talentos actuales y los `39/33` citados en `AC_Calibration.md`. Unificar si Discord acepta tablas Markdown (`spell_formatter.py`) o listas clave-valor.

**Alternatives**:
- **Normalizar `supported=True` con `unsupported_claims` no vacío en el parser actual:** más rápido de parchear, pero es frágil ante falsos positivos reales del verificador y no elimina la ambigüedad semántica del nombre `unsupported_claims` para `qwen3:4b-q4km`.
- **Reemplazar el verificador LLM por reglas heurísticas:** reduciría drásticamente la latencia, pero comprometería la protección anti-alucinación en los ejes E1/E5.

**Files likely to change**:
- `agent/src/dmai_agent/graph/rules_rag/schemas.py`
- `agent/src/dmai_agent/graph/rules_rag/fidelity.py`
- `agent/src/dmai_agent/graph/rules_rag/prompts.py`
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py`
- `agent/src/dmai_agent/graph/rules_rag/retrieval.py`
- `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py`
- `agent/tests/unit/test_rules_rag_fidelity.py`
- `agent/tests/unit/test_rules_rag_retrieval.py` (o equivalente)
- `agent/tests/unit/test_rules_rag_query_rewriting.py` (o equivalente)
- `docs/AC_Calibration.md` (solo si se decide sincronizar el conteo de talentos)

**Tests to add or update**:
- Actualizar `test_rules_rag_fidelity.py` para verificar que el esquema LLM solo expone `violations` (y deriva `supported` determinísticamente), incluyendo `violations=[] → supported=True`, `violations=[...] → supported=False`, y el nuevo umbral de `_MIN_REPAIR_TIMEOUT_SECONDS`.
- Test unitario en `subgraph` que confirme la presencia de la vista previa truncada de `unsupported_claims` en el log estructurado cuando `supported=False`.
- Test unitario en `retrieval` que demuestre que una sección normativa (§1.5 / Matriz Maestra) supera a un `Ejemplo B` al aplicar reranking **antes** del corte a `total_k`.
- Test unitario en `query_rewriting` para `_split_compound_query` con `TC-E03` (`? ¿`) y comparativa de versiones (`TC-F02`).

## Risks & Considerations

- **Falsos negativos / falsos positivos del verificador:** relajar demasiado `FIDELITY_SYSTEM_PROMPT` podría dejar pasar alucinaciones reales (como `TC-D01` si la evidencia es mala); cualquier cambio en el prompt debe medirse sobre Bloque A (anti-relleno) en Corrida 4.
- **Compatibilidad de tests y contratos internos:** `FidelityVerdict` debe conservar su interfaz interna (`supported`, `unsupported_claims`, `notes`) para no romper consumidores en `subgraph.py` ni tests existentes; solo el esquema enviado al LLM cambia.
- **Rendimiento:** ampliar el pool previo al corte `[:total_k]` en `retrieve_and_merge` apenas añade latencia (cálculo en CPU local), mientras que simplificar el JSON de `verify_fidelity` debería reducir tokens y latencia total.
- **Observabilidad y privacidad:** al loguear `unsupported_claims`, sanitizar y truncar igual que `_sanitize_raw_preview` en `fidelity.py` para no inflar logs ni filtrar fragmentos completos del manual.

## Open Questions

- **Resuelto (P1 — Inspección de `unsupported_claims_preview` en Corrida 4):** Ver [calibration_results_4.md](../../../docs/calibration_results_4.md). En Corrida 4 se eliminaron `temporary_unavailable` / timeouts (`14/19` → `0/19`), pero **`17/17`** casos verificados por LLM terminaron en `no_data_cutoff`. En **`TC-C01`** y **`TC-D03`** (y también `TC-B01`, `TC-B04`, `TC-D02`, `TC-A01`), `qwen3:4b-q4km` metió en `violations` afirmaciones **correctas** cuyo propio `reason` confirma que coinciden con la evidencia. **`TC-B02`** sufrió confusión con *Silenciado / Interrumpido*, **`TC-B03`** sufrió fallo de recuperación (*desplazamiento duplicado*) y **`TC-F02`** fue un rechazo legítimo sobre chunks no emparejados.
- **Resuelto (P3 — Conteo de talentos):** Tanto `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md` (línea 4 y conteo de ramas: `FUE 6 + DES 7 + CON 6 + INT 6 + VOL 6 + SAB 4 + CAR 7 = 42`) como `docs/manual/gu_a_oficial_de_mascotas_compa_eros_e_invocaciones_versi_n_1_0.md` (línea 22) coinciden en **42 talentos** y no existe mención alguna a `39` o `33` en `docs/manual/`. Se actualizó `docs/AC_Calibration.md` (`TC-F01`) para exigir **42 talentos**.
- **Resuelto (P3 — Tablas Markdown en `spell_formatter.py`):** Se **mantienen** las tablas Markdown en `spell_formatter.py` para fichas y listados deterministas de hechizos (contrato cubierto por `test_spell_formatter.py` y `test_harness_security.py`, y `2/2` en `TC-C03` en C2/C3). Se mantiene la prohibición de tablas Markdown en `GENERATION_SYSTEM_PROMPT` para respuestas libres del LLM en Discord.
