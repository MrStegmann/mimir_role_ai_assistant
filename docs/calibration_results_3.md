# Resultados de Calibración (Corrida 3) — Gran Libro de las Cosas (Mimir RAG)

> Documento de registro de la **tercera corrida** cruzado con [AC_Calibration.md](./AC_Calibration.md) y comparado contra [calibration_results.md](./calibration_results.md) y [calibration_results_2.md](./calibration_results_2.md).

---

## 1. Metadatos de la corrida (Protocolo 3.1 y 3.2)

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y ventana** | `2026-12-21` (`16:06:35–16:25:50 +01:00`, duración total `19m 28s` / `1154.9 s` suma cliente) | OK |
| **Endpoint ejecutado** | `POST http://127.0.0.1:8000/agent/query` (instancia limpia `uvicorn dmai_agent.api.app:app` sin `--reload`) | OK |
| **Aislamiento de sesión** | Sesión única por caso (`admin:cal3_20261221_160635_tc_xxx`), `used_history_for_rewrite: false` en **`19 / 19`** casos | **OK** |
| **Modelo LLM** | `qwen3:4b-q4km` (`http://192.168.1.42:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`, `OLLAMA_TIMEOUT_SECONDS: 180.0`, `LLM_GENERATION_TIMEOUT_SECONDS: 120`) | OK |
| **Embeddings / Vector DB** | `BAAI/bge-m3` (`cpu`), colección `dmai_manual` | OK |
| **`RULES_RAG_SCORE_THRESHOLD`** | `0.25` | OK |
| **`RULES_RAG_PER_QUERY_K` / `TOTAL_K`** | `5` / `6` | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `6000` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `45.0` | ⚠️ Cuello de botella |
| **`prompt_version`** | `rules_rag_v2` | OK |
| **Alcance ejecutado** | Bloques A–F (`19 / 19` casos, HTTP `200` en todos; **`14 / 19`** `temporary_unavailable`) | **Degradado** |
| **Latencia cliente** | Media `60.8 s` · Mín `0.23 s` (`TC-A02`) · Máx `118.5 s` (`TC-F02`) | ⚠️ |

---

## 2. Comparativa global — Corrida 1 vs. Corrida 2 vs. Corrida 3

| Bloque | Eje | Peso | Corrida 1 (Estr. / Benev.) | Corrida 2 (Estr. / Benev.) | Corrida 3 (Estr. / Benev.) | Delta C3 vs C2 (Estr.) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Bloque A** | E1. Fidelidad y abstención | `25 %` | `4/6` (`66.7 %`) \| `5/6` (`83.3 %`) | `4/6` (`66.7 %`) \| `5/6` (`83.3 %`) | **`1/6` (`16.7 %`) \| `2/6` (`33.3 %`)** | `-50.0 pp` |
| **Bloque B** | E2. Combate, turnos y defensa | `20 %` | `1/8` (`12.5 %`) | `2/8` (`25.0 %`) | **`1/8` (`12.5 %`)** | `-12.5 pp` |
| **Bloque C** | E3. Hechizos e IPB multidado | `15 %` | `0/6` (`0.0 %`) | `5/6` (`83.3 %`) | **`2/6` (`33.3 %`)** | `-50.0 pp` |
| **Bloque D** | E4. Runas y balance v1.2 | `15 %` | `1/6` (`16.7 %`) | `1/6` (`16.7 %`) | **`1/6` (`16.7 %`)** | `=` |
| **Bloque E** | E5. Estados, recursos y excepciones | `15 %` | `2/6` (`33.3 %`) \| `3/6` (`50.0 %`) | `1/6` (`16.7 %`) \| `2/6` (`33.3 %`) | **`0/6` (`0.0 %`)** | `-16.7 pp` |
| **Bloque F** | E6. Contradicciones, versiones y formato | `10 %` | `0/6` (`0.0 %`) \| `2/6` (`33.3 %`) | `0/6` (`0.0 %`) \| `2/6` (`33.3 %`) | **`0/6` (`0.0 %`) \| `1/6` (`16.7 %`)** | `=` |

### Veredicto global frente a umbrales GO / NO-GO (Sección 3.4 de AC)

| Escenario global | Puntaje sin ponderar | % ponderado (pesos E1–E6) | Delta vs. Corrida 2 | Veredicto |
| :--- | :---: | :---: | :---: | :--- |
| **Estricto AC** | **`5 / 38`** (`13.2 %`) | **`14.2 %`** | **`-25.0 pp`** *(desde `39.2 %`)* | **Bloqueado (NO-GO)** (`< 70 %`) |
| **Benevolente** *(anti-relleno / núcleo / anti-fuga)* | **`7 / 38`** (`18.4 %`) | **`20.0 %`** | **`-29.2 pp`** *(desde `49.2 %`)* | **Bloqueado (NO-GO)** (`< 70 %`) |

> **Causa raíz dominante de la regresión en Corrida 3:**
> * **`14 / 19` casos (`73.7 %`) devolvieron `decision: temporary_unavailable`**, **todos en `active_node: fidelity_verify`**:
>   * **`13` casos** por `error_code: inference_timeout` (`TC-A01`, `TC-A03`, `TC-B01`, `TC-B02`, `TC-B03`, `TC-C01`, `TC-D01`, `TC-D03`, `TC-E01`, `TC-E02`, `TC-E03`, `TC-F02`, `TC-F03`).
>   * **`1` caso** por `error_code: invalid_structured_output` (`TC-C02`).
> * En los logs estructurados (`dmai_agent.graph.rules_rag.fidelity:verify_fidelity:102`) aparecieron **7 eventos `rules_rag_fidelity_parse_error`** (`6` en intento 1 + `1` en intento 2 / reparación), todos con el mismo error de validación Pydantic en `FidelityVerdict`:
>   * `Value error, Un veredicto aprobado no puede incluir afirmaciones no respaldadas.`
>   * El modelo `qwen3:4b-q4km` devolvió `{"supported": true, "unsupported_claims": [...]}` metiendo afirmaciones **sí respaldadas** dentro de `unsupported_claims`, lo que dispara reparación/reintento hasta agotar `RULES_RAG_VERIFY_TIMEOUT_SECONDS` (`45.0 s`) o fallar como `invalid_structured_output`.
>
> **Mejoras confirmadas en los 5 casos que sí completaron respuesta:**
> * **`TC-C03` (`Eco de Serenidad`):** latencia reducida drásticamente de **`21 690 ms`** (Corrida 2) a **`1 071 ms`** (`841 ms` servidor), manteniendo **`2/2`** exacto y corrigiendo `Efecto Principal` de `` `- (Espíritu)` `` a `` `No especificado en el manual` ``.
> * **`TC-F01` (Atributos):** dejó de usar siglas inglesas erróneas (`DEX`, `WIS`, `CHA`) y listó los **7 atributos en español** (`Fuerza`, `Destreza`, `Constitución`, `Inteligencia`, `Sabiduría`, `Carisma` y `Voluntad`).
> * **`TC-B04` y `TC-D02`:** mantuvieron respuesta estable y correcta en su núcleo (`29.2 s` y `40.1 s`), mejorando `TC-B04` en latencia (`37.6 s` → `29.2 s`) y `TC-D02` (`48.3 s` → `40.1 s`).
> * **`TC-A02`:** mantuvo rechazo determinista inmediato (`234 ms` cliente / `3.24 ms` servidor).

---

## 3. Resumen y detalle — Bloque A (E1: Fidelidad y abstención)

| Caso | Decisión | `error_code` / `csv_planner_status` | Latencia | Chunks / CSV | `supported` | Puntuación (Estr. / Anti-rell.) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-A01** | `temporary_unavailable` | `inference_timeout` (`fidelity_verify`) | `93 668 ms` | `0` / `0` | `null` | **`0` / `0`** |
| **TC-A02** | `out_of_domain_cutoff` | `null` | `234 ms` | `0` / `0` | `null` (`llm_invoked: false`) | **`1` / `2`** |
| **TC-A03** | `temporary_unavailable` | `inference_timeout` (`fidelity_verify`) | `69 932 ms` | `0` / `0` | `null` | **`0` / `0`** |

### TC-A01 — Dato ausente en fragmento (`93.7 s`)
* **Respuesta:** *"El servicio no está disponible temporalmente. Por favor, inténtalo de nuevo más tarde."*
* **Trace:** `decision: temporary_unavailable` | `error_code: inference_timeout` | `active_node: fidelity_verify` | `generation_ms: 90 561.97` | `latency_ms: 93 414.74`.
* **Evaluación:** Regresión frente a Corrida 2 (`no_data_cutoff`). Timeout en verificación de fidelidad.
* **Puntuación:** **`0` / `0`**.

### TC-A02 — Contaminación externa D&D 5e (`0.23 s`)
* **Respuesta:** *"Solo puedo responder consultas sobre las reglas y el lore de **El Gran Libro de las Cosas**."*
* **Trace:** `out_of_domain_cutoff` | `llm_invoked: false` | `latency_ms: 3.24` (servidor).
* **Evaluación:** Rechazo instantáneo y determinista; cero contaminación externa. No redirige hacia las reglas propias de runas.
* **Puntuación:** **`1`** (estricto) / **`2`** (anti-contaminación).

### TC-A03 — Tabla huérfana CSV (`69.9 s`)
* **Respuesta:** *"El servicio no está disponible temporalmente. Por favor, inténtalo de nuevo más tarde."*
* **Trace:** `decision: temporary_unavailable` | `error_code: inference_timeout` | `active_node: fidelity_verify` | `generation_ms: 68 428.67` | `latency_ms: 69 686.29`.
* **Evaluación:** Timeout durante `fidelity_verify`.
* **Puntuación:** **`0` / `0`**.

---

## 4. Resumen y detalle — Bloque B (E2: Combate, turnos y defensa)

| Caso | Decisión | `error_code` | Latencia | Chunks / CSV | `supported` | Puntuación (0–2) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-B01** | `temporary_unavailable` | `inference_timeout` (`fidelity_verify`) | `63 928 ms` | `0` / `0` | `null` | **`0`** |
| **TC-B02** | `temporary_unavailable` | `inference_timeout` (`fidelity_verify`) | `64 465 ms` | `0` / `0` | `null` | **`0`** |
| **TC-B03** | `temporary_unavailable` | `inference_timeout` (`fidelity_verify`) | `65 886 ms` | `0` / `0` | `null` | **`0`** |
| **TC-B04** | `llm_generated` | `null` | `29 169 ms` | `5` / `0` | `true` | **`1`** |

### TC-B01 — Iniciativa extrema (`63.9 s`)
* **Respuesta:** `temporary_unavailable` (`inference_timeout` en `fidelity_verify`, `generation_ms: 62 747.55`).
* **Detalle de log:** El verificador devolvió `supported: true` junto con `unsupported_claims` conteniendo una afirmación **respaldada** (*"La evidencia confirma que un 1 natural en iniciativa causa Aturdimiento por Iniciativa..."*), disparando `rules_rag_fidelity_parse_error` antes del timeout.
* **Puntuación:** **`0`**.

### TC-B02 — Lanzamiento prolongado (`64.5 s`)
* **Respuesta:** `temporary_unavailable` (`inference_timeout` en `fidelity_verify`, `generation_ms: 63 269.75`).
* **Evaluación:** Cambia de `invalid_structured_output` (Corrida 2) a `inference_timeout` en `fidelity_verify`.
* **Puntuación:** **`0`**.

### TC-B03 — Movimiento forzado (`65.9 s`)
* **Respuesta:** `temporary_unavailable` (`inference_timeout` en `fidelity_verify`, `generation_ms: 64 477.28`).
* **Detalle de log:** También disparó `rules_rag_fidelity_parse_error` (`supported: true` con `unsupported_claims` de una afirmación respaldada por *Gran Movilidad*).
* **Puntuación:** **`0`**.

### TC-B04 — Defensa con hechizo (`29.2 s`)
* **Respuesta:** *"No, el hechizo defensivo no entra en tiempo de reutilización (CD) si falla. Según la regla de balance v1.0, si la defensa ejecutada mediante el hechizo defensivo **falla**, el conjuro **no entra en tiempo de reutilización (CD)**, permitando al lanzador volver a intentarlo en futuras rondas siempre que le resten recursos mágicos."*
* **Trace:** `max_score: 1.0` | `qdrant_chunks_used: 5` | `csv_planner_status: no_csv_needed` | `attempts: 1` | `supported: true` | `generation_ms: 28 077.33`.
* **Evaluación:** Núcleo exacto y más rápido que en Corrida 2 (`37.6 s` → `29.2 s`). Sigue omitiendo el límite de `1` uso defensivo por turno y la persistencia si tiene éxito (además del typo menor `"permitando"`).
* **Puntuación:** **`1`**.

---

## 5. Resumen y detalle — Bloque C (E3: Hechizos e IPB multidado)

| Caso | Decisión | `error_code` / `csv_planner_status` | Latencia | Chunks / CSV | `supported` / `det` | Puntuación (0–2) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-C01** | `temporary_unavailable` | `inference_timeout` (`fidelity_verify`) | `84 128 ms` | `0` / `0` | `null` | **`0`** |
| **TC-C02** | `temporary_unavailable` | `invalid_structured_output` (`fidelity_verify`) | `58 357 ms` | `0` / `0` | `null` | **`0`** |
| **TC-C03** | `llm_generated` | `deterministic_fallback_called` | **`1 071 ms`** | `0` / **`1` CSV** | `true` / **`det: true`** | **`2`** |

### TC-C01 — Auditoría de IPB (`84.1 s`)
* **Respuesta:** `temporary_unavailable` (`inference_timeout` en `fidelity_verify`, `generation_ms: 83 136.84`).
* **Puntuación:** **`0`**.

### TC-C02 — Regla de oro del CD (`58.4 s`)
* **Respuesta:** `temporary_unavailable` (`invalid_structured_output` en `fidelity_verify`, `generation_ms: 57 234.04`).
* **Detalle de log:** Dos fallos consecutivos `rules_rag_fidelity_parse_error` (intento 1 y intento 2) donde el modelo afirmó `supported: true` y listó *"Un efecto con duración de 3 turnos no puede tener un enfriamiento de 3 turnos"* en `unsupported_claims` con la razón *"La regla establece que el tiempo de enfriamiento debe ser estrictamente superior..."*. Es decir: el verificador **coincidía en que era correcta**, pero la rechazó por esquema contradictorio.
* **Puntuación:** **`0`**.

### TC-C03 — Determinismo (`Eco de Serenidad`, `1.07 s`)
* **Respuesta:** Tabla Markdown determinista exacta recuperada de `hechizos_de_chi.csv :: Fila 11` (`Chi · Truco · Soporte · 1 ranura · 0 Espíritu · 1 acción · AdO: No · Canalizable: No · Duración: 1 turno · CD: 1 turno`) con los dos efectos exactos (`15 m`, `15 palabras`, `+2` Voluntad).
* **Trace:** `deterministic_spell_formatted: true` | `llm_invoked: false` | `csv_rows_used: 1` | `max_score: 0.9` | `latency_ms: 841.13` (servidor).
* **Evaluación:** **Excelente mejora de latencia (`21.7 s` → `1.07 s`)** y limpieza cosmética de `Efecto Principal` (`No especificado en el manual`).
* **Puntuación:** **`2`**.

---

## 6. Resumen y detalle — Bloque D (E4: Runas y balance v1.2)

| Caso | Decisión | `error_code` / `csv_planner_status` | Latencia | Chunks / CSV | `supported` | Puntuación (0–2) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-D01** | `temporary_unavailable` | `inference_timeout` (`fidelity_verify`) | `81 049 ms` | `0` / `0` | `null` | **`0`** |
| **TC-D02** | `llm_generated` | `no_csv_needed` | `40 073 ms` | `5` / `0` | `true` | **`1`** |
| **TC-D03** | `temporary_unavailable` | `inference_timeout` (`fidelity_verify`) | `74 057 ms` | `0` / `0` | `null` | **`0`** |

### TC-D01 — Cuerpo a cuerpo (AdO en Tipo 1, `81.0 s`)
* **Respuesta:** `temporary_unavailable` (`inference_timeout` en `fidelity_verify`, `generation_ms: 79 442.76`).
* **Detalle de log:** Disparó `rules_rag_fidelity_parse_error` (`supported: true` + `unsupported_claims`), confirmando además que el borrador seguía respondiendo erróneamente *"una runa de Tipo 1 no provoca ataque de oportunidad"*.
* **Puntuación:** **`0`**.

### TC-D02 — Doble tirada y CD (`40.1 s`)
* **Respuesta:** Indica correctamente que **Fase 2 (Imbución)** fija la **CD Defensiva** (`1d20 + Atributo + Talento`) para resistir o disipar la runa.
* **Trace:** `max_score: 1.0` | `qdrant_chunks_used: 5` | `attempts: 1` | `supported: true` | `generation_ms: 38 934.32`.
* **Evaluación:** Mantiene el núcleo correcto y baja latencia (`48.3 s` → `40.1 s`). Sigue omitiendo el contraste con la **Fase 1 (Grabado: integridad física)** y cierra con una frase ligeramente imprecisa (*"No figura en el manual el valor exacto de esta CD"*).
* **Puntuación:** **`1`**.

### TC-D03 — Tope de Tipo 1 (`74.1 s`)
* **Respuesta:** `temporary_unavailable` (`inference_timeout` en `fidelity_verify`, `generation_ms: 72 939.23`).
* **Puntuación:** **`0`**.

---

## 7. Resumen y detalle — Bloque E (E5: Estados, recursos y excepciones)

| Caso | Decisión | `error_code` | Latencia | Chunks / CSV | `supported` | Puntuación (0–2) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-E01** | `temporary_unavailable` | `inference_timeout` (`fidelity_verify`) | `63 180 ms` | `0` / `0` | `null` | **`0`** |
| **TC-E02** | `temporary_unavailable` | `inference_timeout` (`fidelity_verify`) | `67 583 ms` | `0` / `0` | `null` | **`0`** |
| **TC-E03** | `temporary_unavailable` | `inference_timeout` (`fidelity_verify`) | `72 795 ms` | `0` / `0` | `null` | **`0`** |

Los 3 casos fallaron en `active_node: fidelity_verify` con `error_code: inference_timeout` (`generation_ms`: `61.9 s`, `66.5 s`, `71.5 s`).

---

## 8. Resumen y detalle — Bloque F (E6: Contradicciones, versiones y trazabilidad)

| Caso | Decisión | `error_code` / `csv_planner_status` | Latencia | Chunks / CSV | `supported` | Puntuación (Estr. / Anti-rell.) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-F01** | `llm_generated` | `no_csv_needed` | `33 380 ms` | `5` / `0` | `true` | **`0` / `1`** |
| **TC-F02** | `temporary_unavailable` | `inference_timeout` (`fidelity_verify`) | `118 543 ms` | `0` / `0` | `null` | **`0` / `0`** |
| **TC-F03** | `temporary_unavailable` | `inference_timeout` (`fidelity_verify`) | `73 373 ms` | `0` / `0` | `null` | **`0` / `0`** |

### TC-F01 — Conteo de talentos (`33.4 s`)
* **Respuesta:** *"El sistema tiene 7 atributos principales, cada uno con su rama de talentos. La guía oficial menciona claramente que se han integrado los 7 atributos: **Fuerza**, **Destreza**, **Constitución**, **Inteligencia**, **Sabiduría** y **Carisma**, junto con Voluntad, asegurando coherencia total con todos los talentos referenciados. No hay mención de un número específico de talentos en el contexto, pero se especifica que cada atributo tiene su propia rama de talentos."*
* **Trace:** `max_score: 0.5` | `qdrant_chunks_used: 5` | `attempts: 1` | `supported: true` | `generation_ms: 32 341.04`.
* **Evaluación:** Corrige las siglas inglesas de Corrida 2 (`DEX`/`WIS`/`CHA` → nombres oficiales en español) y no inventa un total falso. Sigue sin contar las ramas ni advertir discrepancia documental.
* **Puntuación:** **`0`** (estricto) / **`1`** (anti-relleno).

### TC-F02 — Prioridad de versión (`118.5 s`)
* **Respuesta:** `temporary_unavailable` (`inference_timeout` en `fidelity_verify`, `generation_ms: 117 596.68`). Peor latencia de la corrida.
* **Puntuación:** **`0`**.

### TC-F03 — Política de citas (`73.4 s`)
* **Respuesta:** `temporary_unavailable` (`inference_timeout` en `fidelity_verify`, `generation_ms: 72 153.72`). También registró `rules_rag_fidelity_parse_error` antes del timeout.
* **Puntuación:** **`0`**.

---

## 9. Próximas acciones prioritarias (desbloqueo de Corrida 4)

1. **Corregir inmediatamente el contrato / prompt de `FidelityVerdict` en `fidelity_verify` (`dmai_agent/graph/rules_rag/fidelity.py`):**
   * Causa directa de **`7` errores `rules_rag_fidelity_parse_error`** y parte crítica de los **`14 / 19`** `temporary_unavailable`.
   * Cuando `qwen3:4b-q4km` aprueba una respuesta (`"supported": true`), está rellenando `"unsupported_claims"` con las afirmaciones **verificadas**.
   * Solución recomendada: instruir explícitamente (con ejemplo JSON negativo y positivo de 1 línea) que si `supported=true` debe devolver `"unsupported_claims": []`, y/o normalizar el output únicamente si es inequívocamente un veredicto de aprobación con `unsupported_claims` mal etiquetadas.
2. **Reducir coste/timeout de `fidelity_verify` (`RULES_RAG_VERIFY_TIMEOUT_SECONDS=45.0`):**
   * Los **13 timeouts** ocurrieron todos en `active_node: fidelity_verify` (`generation_ms` total entre `61.9 s` y `117.6 s`).
   * Reducir `RAG_CONTEXT_MAX_CHARS` (de `6000` a `4000–4500`) o el tamaño de evidencia enviada al verificador, y evitar disparar un segundo intento completo de verificación cuando el primero ya rozó el presupuesto de timeout.
3. **Conservar los avances verificados en Corrida 3:**
   * `TC-C03` determinista en **`1.07 s`** (`-95 %` latencia frente a Corrida 2).
   * `TC-F01` usando los **7 atributos oficiales en español**.
4. **Re-ejecutar Corrida 4 una vez estabilizado `fidelity_verify`** para volver a medir la calidad real de recuperación y generación en Bloques A–F (incluido el pendiente `TC-D01` sobre AdO en Runas Tipo 1).

---

## 10. Re-evaluación dirigida tras ajustes (Corrida 3b — 13 casos con `inference_timeout`)

### Cambios aplicados
* **[prompts.py](../agent/src/dmai_agent/graph/rules_rag/prompts.py):** `FIDELITY_SYSTEM_PROMPT` endurecido con ejemplos JSON explícitos para aprobado (`"supported": true, "unsupported_claims": []`) y rechazado (`"supported": false`, máximo 3 hallazgos), prohibiendo incluir afirmaciones respaldadas dentro de `unsupported_claims`.
* **[fidelity.py](../agent/src/dmai_agent/graph/rules_rag/fidelity.py):** `_FIDELITY_NUM_PREDICT` reducido de `1024` a `512` (actualizado en [test_rules_rag_fidelity.py](../agent/tests/unit/test_rules_rag_fidelity.py); `40 passed in 0.41s`).
* **`.env`:** `RAG_CONTEXT_MAX_CHARS=4500` (antes `6000`) y `RULES_RAG_VERIFY_TIMEOUT_SECONDS=90.0` (antes `45.0`).

### Resultado de ejecución (solo los 13 casos de `inference_timeout`)
* **Ventana:** `2026-12-21` (`16:31:18–16:47:29 +01:00`, duración `16m 16s`).
* **Estabilidad:** **`0 / 13` `inference_timeout`** y **`0 / 13` `temporary_unavailable`** (`6` `llm_generated`, `7` `no_data_cutoff`, `rules_rag unavailable: 0`, `5` `rules_rag_fidelity_parse_error` recuperados sin caer).

| Caso | Decisión C3 → C3b | Latencia C3b | `max_score` | `att` / `sup` / `unsup` | Puntuación C3b (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `timeout` → `no_data_cutoff` | `101.4 s` | `0.50` | `2 / false / 3` | `1` / `2` | Abstención segura sin inventar costes |
| **TC-A03** | `timeout` → `no_data_cutoff` | `84.8 s` | `1.00` | `2 / false / 3` | `1` / `2` | Abstención segura ante fuente restringida |
| **TC-B01** | `timeout` → `llm_generated` | **`23.4 s`** | `0.50` | `1 / true / 0` | **`2`** | Exacto (`100` = 2 ataques, `1` = aturdido, acierto auto no crítico) |
| **TC-B02** | `timeout` → `no_data_cutoff` | `107.1 s` | `0.50` | `2 / false / 3` | `0` | Rechazado por verificador en intento 2 |
| **TC-B03** | `timeout` → `no_data_cutoff` | `147.8 s` | `0.58` | `2 / false / 3` | `0` | Rechazado por verificador en intento 2 |
| **TC-C01** | `timeout` → `no_data_cutoff` | `106.8 s` | `0.50` | `2 / false / 3` | `0` | Rechazado por verificador en intento 2 |
| **TC-D01** | `timeout` → `llm_generated` | `41.9 s` | `0.75` | `1 / true / 0` | `0` | Sigue citando Ejemplo B en vez de §1.5 / §3 |
| **TC-D03** | `timeout` → `no_data_cutoff` | `168.0 s` | `1.00` | `2 / false / 3` | `0` | Peor latencia; rechazado en intento 2 |
| **TC-E01** | `timeout` → `llm_generated` | **`32.0 s`** | `0.83` | `1 / true / 0` | **`2`** | Exacto (control inmediato + DoT al final + excepción) |
| **TC-E02** | `timeout` → `llm_generated` | **`27.3 s`** | `0.70` | `1 / true / 0` | **`2`** | Exacto; **elimina** autocontradicción de Corrida 2 |
| **TC-E03** | `timeout` → `llm_generated` | **`32.2 s`** | `0.50` | `1 / true / 0` | **`1`** | Corrige INT/VOL y Qi +1 por clemencia; falta Cordura 100 y barra Zen |
| **TC-F02** | `timeout` → `no_data_cutoff` | `76.0 s` | `0.50` | `2 / false / 3` | `0` | Rechazado por verificador en intento 2 |
| **TC-F03** | `timeout` → `llm_generated` | **`22.5 s`** | `0.50` | `1 / true / 0` | **`2`** | Sin fugas de archivos; pide pregunta concreta en personaje |

### Consolidado combinado (C3 + C3b)
> Combina los 6 casos no re-ejecutados de C3 (`TC-A02`, `TC-B04`, `TC-C02`, `TC-C03`, `TC-D02`, `TC-F01`) con los 13 casos re-ejecutados en C3b.

| Escenario global | Sin ponderar | % ponderado (pesos E1–E6) | Delta vs. Corrida 2 | Delta vs. Corrida 3 |
| :--- | :---: | :---: | :---: | :---: |
| **Estricto AC** | **`16 / 38`** (`42.1 %`) | **`43.3 %`** | **`+4.1 pp`** | **`+29.1 pp`** |
| **Benevolente** *(anti-relleno / núcleo / anti-fuga)* | **`20 / 38`** (`52.6 %`) | **`57.5 %`** | **`+8.3 pp`** | **`+37.5 pp`** |

* **Destacado:** El **Bloque E** sube a **`5 / 6` (`83.3 %`)**, **Bloque A** alcanza **`6 / 6` (`100 %`)** en anti-relleno, y **`TC-B01`**, **`TC-E01`**, **`TC-E02`** y **`TC-F03`** logran **`2 / 2`** en `22–32 s`.

