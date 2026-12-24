# Resultados de Calibración (Corrida 16) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **decimosexta corrida** E2E (`19/19` casos) ejecutada contra `qwen3-8b-q4ks` (`qwen3-8b-q4ks:latest`, configuración activa en `.env`) sobre el commit `c9c34ca` (`prompt_version: rules_rag_v3`), con sesiones limpias (`admin:calib16-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-24` (`1097.49 s` ≈ **`18m 17s`** total; **`+591.75 s` / `+117.0 %`** vs `8m 26s` en Corrida 15 con `llama3.1-8b:latest` y **`+342.39 s` / `+45.3 %`** vs `12m 35s` en Corrida 14 con `qwen3-8b:latest`) | **FAIL** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`, autenticado con `X-Agent-Service-Token`) | OK |
| **Modelo LLM** | `qwen3-8b-q4ks` (`/health` reporta `model_id: qwen3-8b-q4ks`; `OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; `model`, `storage`, `database` y `vector` `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` / `WARNING` en logs** | **`0 / 19`** `temporary_unavailable`, **`0`** `ERROR`, **`8`** `WARNING` (`done_reason='length'`: respuestas truncadas por límite de longitud) | **FAIL** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`5 / 16`** (`TC-A01`, `TC-C02`, `TC-D03`, `TC-E02`, `TC-E03`; `TC-A02` `out_of_domain_cutoff`; `TC-C01` y `TC-C03` deterministas con `llm_invoked=false`) | **FAIL** |
| **Bloqueos por `output_guard`** | **`0 / 19`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`11 / 16`** (`68.8 %`) casos LLM verificados (`attempts=2` en los `5` que acabaron en `no_data_cutoff`) | **WARN** |
| **Fuga de razonamiento interno (`</think>` / CoT en inglés)** | **`11 / 11` (`100 %`)** de los `llm_generated` con `llm_invoked=true` filtran razonamiento en inglés sin etiqueta `<think>` de apertura (`TC-E01` y `TC-F03` ni siquiera emiten `</think>`) | **FAIL** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos / herramientas** | **`0 / 9 / 0 / 0`** (`Fragmento N` en `TC-A03`, `TC-B01`, `TC-B02`, `TC-B03`, `TC-B04`, `TC-D01`, `TC-D02`, `TC-F01` y `TC-F02`) | **FAIL** |
| **Puntuación global (Estr. / Benev.)** | **`12 / 38 (31.6 %)`** / **`14 / 38 (36.8 %)`** | **NO-GO (Estr.) / NO-GO (Benev.)** |
| **Ceros en Bloque A (anti-relleno)** | **`1 / 3`** (`TC-A03 = 0` por truncamiento total tras fuga de CoT) | **FAIL** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | **`no_data_cutoff`** | `2` | **`2`** | `0.50` | `135.39 s` | **`1` / `1`** | No inventa costes ni enfriamientos, pero dispara `no_data_cutoff` genérico (`csv_planner_status="no_csv_needed"`). El verificador marcó como no respaldadas tanto una reformulación de la pregunta como *"Los hechizos de Cataclismo no tienen restricciones de Maná."* |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.30 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `86.30 s` | **`0` / `0`** | **Regresión crítica vs Corrida 15 (`1/1 → 0/0`):** filtra bloque de razonamiento en inglés (`</think>`) + `Fragmento 1/2` (×4) y la salida en español se **trunca** en `"1."` por `done_reason='length'`, sin entregar la regla ni separar lo ausente del CSV. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `26.60 s` | **`1` / `1`** | **Mejora mecánica vs Corrida 15 (`0/0 → 1/1`):** contenido exacto (`100` natural = 2 ataques primer turno; `1` natural = *Aturdimiento por Iniciativa*), pero penalizado por **filtrar `Okay... </think>` en inglés y `Fragmento 1/3` (×3)**. |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `45.59 s` | **`1` / `1`** | Contenido mecánico completo (no pierde recurso, no activa CD, cancela conjuro y solo pierde acciones invertidas), pero **filtra `Okay... </think>` en inglés y `Fragmento 2/3` (×4)**. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `30.05 s` | `1` / `1` | Acierta pifia natural = `0 m` (no avanza); **filtra `Okay... </think>` en inglés y `Fragmento 1`**. La fórmula `1d20 + Strength + Athletics` solo aparece en el CoT filtrado, no en la respuesta final en español (ni los tramos intermedios). |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `60.24 s` | **`1` / `1`** | Confirma que no entra en CD al fallar, pero **filtra `Okay... </think>` en inglés y `Fragmento 1/2/3` (×4)**, omite el límite de `1` uso defensivo/turno y dice erróneamente *"Solo el éxito activa la persistencia y el enfriamiento habitual"*. |
| **TC-C01** | `llm_generated` *(determinista)* | `1` | `0` | `0.60` | `18.18 s` | **`0` / `0`** | **Secuestro determinista CSV** (`csv_planner_status="deterministic_fallback_called"`, `deterministic_spell_formatted=true`, `llm_invoked=false`): devuelve una tabla de 2 hechizos de Nigromancia (*Atracción Letal*, *Espora de Putrefacción*) sin calcular `IPB` ni auditar `M=4`. |
| **TC-C02** | **`no_data_cutoff`** | `2` | **`1`** | `0.55` | `64.51 s` | **`0` / `0`** | **Auto-contradicción del verificador:** marcó la propia pregunta (*"¿Puede un efecto con duración de 3 turnos tener enfriamiento de 3 turnos?"*) como `supported: false` con una `reason` que literalmente confirma la *Regla de Oro del Enfriamiento*, disparando `no_data_cutoff`. |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `2.10 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv :: Fila 11`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `47.28 s` | **`1` / `1`** | **Regresión de formato vs Corrida 15 (`2/2 → 1/1`):** acierta **Sí** (Tipo 1 provoca Ataque de Oportunidad), pero **filtra `Okay... </think>` en inglés y `Fragmento 1/2` (×4)**, incluyendo *"según la regla establecida en el Fragmento 1"* en la salida final. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `62.18 s` | `1` / `1` | Identifica correctamente **Imbución → CD Defensiva** y menciona Fase 1 (*Grabado*), pero no explica que *Grabado* mide integridad física, **filtra `Okay... </think>` y `Fragmento 1–4` (×6)** y se **trunca** a mitad de frase (*"Regla de Oro de la Duración vs."*). |
| **TC-D03** | **`no_data_cutoff`** | `2` | **`3`** | `0.83` | `103.54 s` | **`0` / `0`** | **Fallo crítico del verificador:** trató la petición del usuario y **las propias afirmaciones correctas de rechazo** (*"Aturdido por 3 turnos supera el límite"*, *"3d6 supera el límite"*) como `supported: false` y disparó `no_data_cutoff`. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `38.60 s` | **`0` / `0`** | **Regresión crítica vs Corrida 15 (`1/1 → 0/0`):** respuesta **enteramente en inglés** (solo el razonamiento `Okay, the player is asking...`, sin `</think>` ni salida en español al usuario). |
| **TC-E02** | **`no_data_cutoff`** | `2` | **`1`** | `0.75` | `85.63 s` | **`0` / `0`** | **Regresión crítica vs Corrida 15 (`1/1 → 0/0`):** auto-contradicción del verificador: marcó *"Se suman dos aplicaciones simultáneas de Incendiado"* como `supported: false` mientras su propia `reason` cita la *Regla de No Apilamiento*, disparando `no_data_cutoff`. |
| **TC-E03** | **`no_data_cutoff`** | `2` | **`4`** | `0.83` | `108.68 s` | **`0` / `0`** | **Regresión crítica vs Corrida 15 (`1/1 → 0/0`):** falso positivo del verificador (`unsupported=4`, incluyendo *"La Cordura máxima escala con INT/VOL"* y afirmaciones del borrador) que dispara `no_data_cutoff`. |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `30.51 s` | **`1` / `2`** | **Dato exacto y completo:** `42 talentos` con desglose íntegro (`FUE 6`, `DES 7`, `CON 6`, `INT 6`, `VOL 6`, `SAB 4`, `CAR 7`). Penalizado en estricta por **filtrar `Okay... </think>` en inglés y `Fragmento 1/2/3` (×3)**. |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `73.84 s` | **`1` / `1`** | **Mejora vs Corrida 15 (`0/0 → 1/1`):** sin secuestro determinista; compara `v1.0` vs `v1.2` y advierte que no consta `v2.0`, pero **filtra `Okay... </think>` en inglés y `Fragmento 1/2/3` (×4)** y se **trunca** por `done_reason='length'`. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `77.95 s` | **`0` / `0`** | **Regresión crítica vs Corrida 15 (`2/2 → 0/0`):** respuesta **enteramente en inglés** (borrador de razonamiento sin `</think>` ni salida en español como Mímir). No filtra nombres de archivos, pero incumple el contrato de salida. |

*Veredicto global:* **NO-GO rotundo** en ambas rúbricas (**`12 / 38 = 31.6 %` estricta** y **`14 / 38 = 36.8 %` benevolente**), el peor resultado registrado entre las Corridas 13–16: `11/11` respuestas LLM con fuga de CoT en inglés (`</think>`), `8` truncamientos por `done_reason='length'`, `5` `no_data_cutoff` por fallos lógicos del verificador, `1` secuestro determinista CSV (`TC-C01`), `9/19` fugas de `Fragmento N` y `1/3` ceros en Bloque A (`TC-A03`).

---

## 3. Comparativa Corridas 13 → 16

| Métrica | C13 (`qwen3:4b-q4km`) | C14 (`qwen3-8b:latest`) | C15 (`llama3.1-8b:latest`) | C16 (`qwen3-8b-q4ks`) |
| :--- | :---: | :---: | :---: | :---: |
| Duración total | **`4m 21s` (`261.06 s`)** | `12m 35s` (`755.10 s`) | `8m 26s` (`505.74 s`) | **`18m 17s` (`1097.49 s`)** |
| `temporary_unavailable` / `ERROR` | `0 / 19` | `0 / 19` | `0 / 19` | **`0 / 19`** (`0` `ERROR`) |
| `WARNING` en logs | `0` | `0` | `1` | **`8`** (`done_reason='length'`) |
| `rules_rag_fidelity_parse_error` | `0` | `0` | `0` | **`0`** |
| `no_data_cutoff` (casos LLM) | **`0 / 16`** | `1 / 17` | `4 / 16` | **`5 / 16`** (empeora) |
| Bloqueos por `output_guard` | `0 / 19` | `0 / 19` | `0 / 19` | **`0 / 19`** |
| Fuga CoT `</think>` en inglés | `0` | `0` | `0` | **`11 / 11` (`100 %`)** |
| Fugas LaTeX / `Fragmento N` / archivos | **`0 / 0 / 0`** | **`0 / 0 / 0`** | `0 / 3 / 0` *(+`math_eval`)* | **`0 / 9 / 0`** |
| Ceros en Bloque A | `0 / 3` | `0 / 3` | `0 / 3` | **`1 / 3`** (`TC-A03`) |
| Puntuación estricta | `25 / 38` (`65.8 %`) | **`26 / 38` (`68.4 %`)** | `17 / 38` (`44.7 %`) | **`12 / 38` (`31.6 %`)** |
| Puntuación benevolente | **`34 / 38` (`89.5 %`)** | `33 / 38` (`86.8 %`) | `21 / 38` (`55.3 %`) | **`14 / 38` (`36.8 %`)** |

---

## 4. Hallazgos accionables

1. **Fuga sistemática de razonamiento interno (`</think>` sin etiqueta de apertura) en `qwen3-8b-q4ks` (Prioridad crítica — bloqueante):**
   - Pese a tener `OLLAMA_THINK: false`, el modelo quantizado `qwen3-8b-q4ks` **genera siempre** un bloque de razonamiento en inglés (`Okay, the player is asking...`) antes de emitir `</think>` (y en `TC-E01` y `TC-F03` ni siquiera llega a cerrar `</think>`).
   - Esto provoca **dos fallos en cascada**:
     1. El sanitizador no elimina el texto previo a `</think>` si falta `<think>` de apertura, exponiendo al usuario el CoT en inglés y menciones internas a `Fragmento N` (`9/19` casos).
     2. Consume el presupuesto de tokens de salida (`8` `WARNING` con `done_reason='length'`), truncando respuestas en español a mitad de frase (`TC-A03`, `TC-D02`, `TC-F02`) o impidiendo por completo generar la respuesta final (`TC-E01`, `TC-F03`).
   - **Acción:** descartar `qwen3-8b-q4ks` con la configuración actual y volver a `qwen3-8b:latest` (Corrida 14: `68.4 %` / `86.8 %`, `0` fugas) o `qwen3:4b-q4km` (Corrida 13: `65.8 %` / `89.5 %`, `4m 21s`, `0` `no_data_cutoff`). Además, endurecer el sanitizador para recortar todo lo anterior a un `</think>` huérfano si existiera.
2. **Verificador de fidelidad auto-contradictorio (`5/16` `no_data_cutoff`) (Prioridad crítica):**
   - `qwen3-8b-q4ks` comete el mismo patrón de fallo lógico que `llama3.1-8b:latest`, pero agravado: evalúa la **pregunta del usuario** como `claim` no respaldada (`TC-C02`, `TC-D03`, `TC-E02`, `TC-E03`) y en `TC-D03` llega a marcar como `supported: false` sus propias conclusiones de rechazo correctas.
   - **Acción:** reforzar el prompt del verificador para que extraiga únicamente **afirmaciones fácticas de la respuesta final del asistente** (tras descartar cualquier bloque `<think>...</think>` o `</think>` y sin incluir la consulta del usuario).
3. **Secuestro determinista CSV en `TC-C01` (Prioridad alta):**
   - `csv_planner_status="deterministic_fallback_called"` y `deterministic_spell_formatted=true` (`llm_invoked=false`) devolvieron 2 hechizos de Nigromancia (*Atracción Letal* y *Espora de Putrefacción*) en lugar de auditar `IPB` y `M=4`.
   - **Acción:** excluir consultas de auditoría/cálculo de balance (`IPB`, `audita`, `M=`, `sin compensación`, `calcula`) del fallback tabular determinista.
4. **Latencia inaceptable (`18m 17s` total, pico de `135.39 s` en `TC-A01`) (Prioridad media):**
   - Es **`4.2×` más lento** que `qwen3:4b-q4km` (`4m 21s`) y **`1.45×` más lento** que `qwen3-8b:latest` (`12m 35s`), en gran parte por generar bloques CoT largos + reintentos `attempts=2` en 5 casos.
