# Resultados de Calibración (Corrida 6) — Gran Libro de las Cosas (Mimir RAG)

> Registro de la **sexta corrida** E2E (`19/19` casos) ejecutada contra `qwen3:4b-q4km` tras la actualización a `prompt_version: rules_rag_v3`, la integración de herramientas de precisión (`query_csv_collection`, `rules_search_tool`, `catalog_info_tool`, `math_tool`) y la sanitización de formato.

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-23` (`334.62 s` ≈ **`5m 35s`** total; **`-64 %`** vs `15m 38s` en Corrida 5) | **OK** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app` sin `--reload`) | OK |
| **Modelo LLM** | `qwen3:4b-q4km` (`http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **`temporary_unavailable` / timeouts** | **`0 / 19`** | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`0 / 17`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`16 / 17`** casos LLM verificados (`TC-B01` aprobó en `attempts=2`; `TC-C03` formateo determinista) | **OK** |
| **Fugas de LaTeX (`$...$`)** | **`0 / 19`** (resuelto frente a Corrida 5) | **OK** |
| **Puntuación global (Estr. / Benev.)** | **`24 / 38 (63.2 %)`** / **`32 / 38 (84.2 %)`** | **⚠️ Parcial** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `1.00` | `36.27 s` | `1` / `2` | Separa lo confirmado (Cataclismo: 2–3 acciones, CD > duración) de lo ausente (sin coste exacto de Maná ni CD). No cita Cordura ni rango numérico `4–6`. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.27 s` | `1` / `2` | Rechaza D&D 5e al instante; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `29.63 s` | `2` / `2` | Explica *Silenciado / Interrumpido* y aclara explícitamente que esa regla no consta en el CSV. **Sin LaTeX** (`1 turno` limpio). |
| **TC-B01** | `llm_generated` | `2` | `0` | `0.53` | `35.98 s` | `2` / `2` | `100` natural (2 ataques en el primer turno) y `1` natural (Aturdimiento por Iniciativa). |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `17.97 s` | `1` / `2` | **Corregido vs Corrida 5:** elimina la alucinación de *Auditoría de Seguridad* y confirma que no pierdes recurso ni activas CD. Matiz menor: dice *"no se pierde el esfuerzo invertido"* en lugar de aclarar que sí se pierden las acciones gastadas. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `11.34 s` | `1` / `2` | `1` natural = `0 m` exacto; omite los tramos de `1d20 + Fuerza + Atletismo`. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `9.78 s` | `1` / `2` | Confirma que no entra en CD al fallar; omite límite de 1 uso defensivo/turno y persistencia al acertar. |
| **TC-C01** | `llm_generated` | `1` | `0` | `0.56` | `23.81 s` | `0` / `1` | **Regresión vs Corrida 5:** da `IPB = M + AC + N` y señala que faltan `AC`/`N`, pero **omite** la infracción del límite de acciones (`M=3` máximo en 1 acción; `M ≥ 4` exige 2–3 acciones). |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.55` | `10.65 s` | `2` / `2` | *Regla de Oro del Enfriamiento* exacta: mínimo `4` turnos para duración `3`. (Cita menor *"Fragmento 2"*). |
| **TC-C03** | `llm_generated` (determinista) | `1` | `0` | `0.90` | `1.88 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `679 ms` internos). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `17.16 s` | `2` / `2` | **Gran mejora vs Corrida 5 (`0/0 → 2/2`):** confirma **SÍ** — todas las runas (Tipos 1 a 4) provocan Ataque de Oportunidad sin excepción para Tipo 1. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `17.68 s` | `1` / `1` | Identifica correctamente la **Fase 2 (Imbución)** (`1d20 + Atributo + Talento`); no contrasta explícitamente Fase 1 (Grabado: integridad física). |
| **TC-D03** | `llm_generated` | `1` | `0` | `0.83` | `14.01 s` | `1` / `2` | Rechaza la runa ilegal y cita topes de Tipo 1 (`1d6` o `2d4`, sin estados severos ni duraciones largas). No cita explícitamente `IPB 0–1`. **Sin LaTeX** (`3d6` limpio). |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `20.23 s` | `2` / `2` | Pérdida de control inmediata (bloquea siguiente turno) y DoT al final del turno sin duplicar al aplicarlo. |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `10.81 s` | `2` / `2` | *Regla de No Apilamiento (Mismo Estado)* exacta. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `20.89 s` | `1` / `1` | Niega escalado de Cordura con INT/VOL (menciona rangos `100–51, 50–26, 25–1, 0`) y explica cómo sube el Qi (`+1 Qi / -1 Sha`). Omite Pre-muerte/pifia/Muerte Mental y barra `-20` a `+20` (`0` Zen). |
| **TC-F01** | `llm_generated` | `1` | `0` | `1.00` | `14.73 s` | `0` / `1` | Recuperó `rasgos_negativos.csv, rasgos_positivos.csv` + `FUE (Parte 2/3)` y abstuvo (*no especifica cuántos talentos*), omitiendo el conteo oficial **`42` talentos**. |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `24.47 s` | `0` / `0` | **Regresión de atribución de versión:** atribuye la regla de *Jefes / Supercrítico* en emboscadas a **v1.2**, pero esa regla reside en `gu_a_oficial_de_reglas_del_sistema_versi_n_1_0.md` (**v1.0**, línea 99); se contaminó por un chunk de runas v1.2 en el mismo contexto. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `17.06 s` | `2` / `2` | Responde en personaje (Mímir) con cero filtraciones de rutas ni nombres de archivos internos. |

*Veredicto global:* **Calibración parcial (NO-GO para mesa todavía)** — la **estabilidad y velocidad** dieron un salto grande (`5m 35s`, `-64 %`, `0/19` fugas LaTeX, `16/17` aprobados en primer intento), pero la puntuación queda en **`63.2 %` estricta / `84.2 %` benevolente** (a un paso del umbral `85 %` benevolente) por 3 fallos puntuales (`TC-C01`, `TC-F01`, `TC-F02`).

---

## 3. Comparativa Corrida 5 → Corrida 6

| Métrica | Corrida 5 | Corrida 6 | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `15m 38s` | **`5m 35s`** | **`-64 %`** |
| `temporary_unavailable` / timeouts | `0 / 19` | **`0 / 19`** | `=` |
| `rules_rag_fidelity_parse_error` | `0` | **`0`** | `=` |
| `no_data_cutoff` (casos LLM) | `0 / 17` | **`0 / 17`** | `=` |
| Aprobados en `attempts=1` | `15 / 17` | **`16 / 17`** | **`+1`** |
| Fugas de LaTeX (`$...$`) | `≥ 2` (`TC-A03`, `TC-D03`) | **`0 / 19`** | **Resuelto** |
| Puntuación estricta | `23 / 38` (`60.5 %`) | **`24 / 38` (`63.2 %`)** | **`+2.7 pp`** |
| Puntuación benevolente | `31 / 38` (`81.6 %`) | **`32 / 38` (`84.2 %`)** | **`+2.6 pp`** |

---

## 4. Hallazgos accionables

1. **`TC-F02` (Prioridad alta — contaminación cruzada de versión):** el borrador cruzó un chunk de `gu_a_oficial_de_reglas_del_sistema_versi_n_1_0.md` (emboscadas/Jefes) con un chunk de `gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md` y concluyó erróneamente que la protección de Jefes es un cambio `v1.2`. Conviene reforzar el prompt/verificador para exigir coincidencia explícita de *documento fuente + versión* antes de declarar un cambio entre versiones.
2. **`TC-C01` (Prioridad alta — regresión en auditoría de acciones):** al añadir la discusión de `AC`/`N` faltantes para calcular `IPB`, el modelo olvidó señalar la infracción del tope de acciones (`M ≥ 4` exige `2–3` acciones; en `1` acción el máximo es `M = 3`). Reforzar la verificación de reglas vinculantes de acciones en `TC-C01`.
3. **`TC-F01` (Prioridad media — recuperación del total de talentos):** sigue recuperando `rasgos_negativos.csv, rasgos_positivos.csv` y `FUE (Parte 2/3)` en lugar de un resumen explícito con **`42` talentos** (`FUE 6`, `DES 7`, `CON 6`, `INT 6`, `VOL 6`, `SAB 4`, `CAR 7`). Añadir un chunk índice o metadato de resumen en `gu_a_oficial_de_atributos_y_talentos_v1_0.md`.
4. **Cobertura de matices secundarios (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E03`):**
   - `TC-B02`: precisar que sí se pierden las *acciones invertidas* (no el recurso ni el CD).
   - `TC-B03`: incluir los tramos de `1d20 + Fuerza + Atletismo`.
   - `TC-B04`: incluir límite de `1` uso defensivo por turno y persistencia si tiene éxito.
   - `TC-D02`: contrastar explícitamente Fase 1 (Grabado: integridad física) vs Fase 2 (Imbución: CD defensiva).
   - `TC-E03`: completar Cordura `100` fija (sin pérdida en Pre-muerte, pifia duplica, `0` = Muerte Mental) y barra Qi/Sha `-20..+20` (`0` Zen).
5. **Micro-polish:** en `TC-C02` salió *"Fragmento 2"*; en `TC-D03` errata *"applique"*.
