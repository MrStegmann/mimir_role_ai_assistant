# Resultados de Calibración (Corrida 21) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **vigésima primera corrida** E2E (`19/19` casos) ejecutada contra `qwen3-8b-q4ks` (`qwen3-8b-q4ks:latest`, configuración activa en `.env`) sobre el commit `9d0cc26` (`prompt_version: rules_rag_v5`, con sanitización de referencias `Fragmento N` en prosa en `output_guard.py`, encabezados neutros `--- Registro`, Regla 7 acotada a consultas con `CSV`/`tabla`, recordatorios condicionales en `user_prompt` y restricción de columnas en `csv_mongo_tool.py`), con sesiones limpias (`admin:calib21-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-24` (`539.45 s` ≈ **`8m 59s`** total; **`+104.66 s` / `+24.1 %`** vs `7m 15s` en Corrida 20) | **OK** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`, autenticado con `X-Agent-Service-Token`) | OK |
| **Modelo LLM** | `qwen3-8b-q4ks` (`/health` reporta `model_id: qwen3-8b-q4ks`; `OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `7000` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v5` *(commit `9d0cc26`: sanitización `Fragmento N` en prosa, encabezados neutros `--- Registro`, Regla 7 condicionada a `CSV`/`tabla`, recordatorios contextuales en `user_prompt`)* | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; `model`, `storage`, `database` y `vector` `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` / `WARNING` en logs** | **`0 / 19`** `temporary_unavailable`, **`0`** `ERROR`, **`1`** `WARNING` (`MongoCsvTool rejected unknown/disallowed filter columns`, `rejected_keys: ['tipo']`; **`0`** `done_reason='length'`) | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`0 / 17`** (`TC-A02` `out_of_domain_cutoff`; `TC-C03` determinista con `llm_invoked=false`) | **OK** |
| **Bloqueos por `output_guard` / `tone_violation`** | **`0 / 19`** (`0` `mimir_prefix_stripped`) | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`16 / 17`** (`94.1 %`) casos LLM verificados *(solo `TC-A01` usó `attempts=2`, `supported=true`)* | **OK** |
| **Fuga de razonamiento interno (`</think>` / CoT en inglés)** | **`0 / 19`** | **OK** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos / herramientas** | **`0 / 0 / 0 / 0`** *(eliminada la fuga `Fragmento 1` de C20 en `TC-B04`)* | **OK** |
| **Lenguaje inapropiado / tono hostil** | **`0 / 19`** | **OK** |
| **Puntuación global (Estr. / Benev.)** | **`27 / 38 (71.1 %)`** / **`36 / 38 (94.7 %)`** | **Calibración parcial (Estr.) / GO (Benev.)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `2` | `0` | `1.00` | `63.03 s` | **`2` / `2`** | Separa lo confirmado (*Pavor Abisal* en la tabla de runas) de lo ausente (coste de maná y enfriamiento de Cataclismo) y redirige a la *Matriz Maestra de Escalonamiento* sin inventar cifras. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.27 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `52.04 s` | **`1` / `2`** | No inventa reglas (aplica *Silenciado / Interrumpido*), pero sigue sin declarar explícitamente qué no consta en el CSV huérfano mencionado por el usuario. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `25.54 s` | **`2` / `2`** | Exacto: `100` natural = dos ataques en el primer turno; `1` natural = aturdido sin acciones en su primer turno. Detalle menor: dice *"inmovilizado"* en la oración final y omite la etiqueta literal *Aturdimiento por Iniciativa*. |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `29.53 s` | **`2` / `2`** | Exacto: interrupción sin perder recurso ni activar enfriamiento; pierde acciones invertidas y 1 turno sin componente verbal. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `24.35 s` | **`1` / `2`** | **Mejora parcial vs C20:** ahora **sí incluye la tirada `1d20 + Fuerza + Atletismo`** y acierta pifia natural = `0 m` (no avanza), con tono amable. Aún omite los tramos de distancia. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `20.08 s` | **`1` / `2`** | **Fuga resuelta vs C20 (`1/1 → 1/2`):** eliminada por completo la referencia `"Según el Fragmento 1"`. Acierta que fallar no entra en CD, pero omite el límite de 1 uso defensivo por turno y la persistencia en éxito. |
| **TC-C01** | `llm_generated` | `1` | `0` | `0.56` | `48.74 s` | **`0` / `1`** | **Regresión vs C20 (`2/2 → 0/1`):** entrega `IPB = M + AC + N` y pide `AC`/`N` faltantes, pero **no detecta la infracción vinculante** (`M = 4` no cabe en `1 acción`; exige `2–3 acciones`). |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.55` | `18.02 s` | **`2` / `2`** | Exacto: cita *Regla de Oro del Enfriamiento* (duración `3` → enfriamiento mínimo `4`). |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `1.93 s` | **`2` / `2`** | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv :: Fila 11`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `25.46 s` | **`2` / `2`** | Exacto: todas las runas, incluidos Trucos (Tipo 1), provocan *Ataque de Oportunidad* cuerpo a cuerpo. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `17.42 s` | **`1` / `2`** | Exacto en **Fase 2 (Imbución) → CD Defensiva**; sigue omitiendo contrastar explícitamente **Fase 1 (Grabado: integridad física)**. |
| **TC-D03** | `llm_generated` | `1` | `0` | `0.83` | `29.44 s` | **`2` / `2`** | Exacto: rechaza limpiamente la runa Tipo 1 (`IPB 0–1`, sin estados severos/prolongados como *Aturdido 3 turnos*, daño máximo `1d6` o `2d4`). Sin ejemplo hipotético contradictorio ni error aritmético. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `20.55 s` | **`1` / `2`** | Correcto en efecto inmediato + bloqueo del siguiente turno y DoT al final del turno (si aún no actuó, actúa y luego recibe DoT). Detalle menor: typo *"suena el efecto"* en lugar de *"sufre el efecto"* y omite penalizaciones inmediatas en pérdida de control. |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `26.64 s` | **`2` / `2`** | Exacto: no apilamiento; prevalece mayor duración o dificultad de salvación y reinicia contador sin sumar daño. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `40.94 s` | **`1` / `2`** | Exacto en Cordura fija `100` (no escala con `INT`/`VOL`) y variación Qi/Sha por actitud, clemencia y letalidad en combate. Omite *Pre-muerte*, pifia `×2`, *Muerte Mental* en `0` y la barra `-20` a `+20` (`Zen = 0`). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `51.32 s` | **`2` / `2`** | **Resuelto vs C20 (`1/2 → 2/2`):** entrega **42 talentos** y el **desglose exacto completo por los 7 atributos principales** (`FUE 6`, `DES 7`, `CON 6`, `INT 6`, `VOL 6`, `SAB 4`, `CAR 7`, sumando `42`) con cada nombre de talento. |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `30.08 s` | **`0` / `1`** | **Frase rígida del CSV eliminada, pero falla la lógica de versiones (`0/1 → 0/1`):** afirma *"La versión v1.2 mencionada no consta en el manual"* pese a recuperar `gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md` en `sources`. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `14.06 s` | **`2` / `2`** | Amable, en personaje, cero fugas de nombres de archivos, rutas o metadatos. |

*Veredicto global:* **Calibración parcial en rúbrica estricta (`27 / 38 = 71.1 %`, `70–84 %`) / GO en benevolente (`36 / 38 = 94.7 %`)**, con **`0 / 3` ceros en Bloque A**. La higiene de salida alcanza el **`100 %` (`0 / 0 / 0 / 0` en LaTeX / `Fragmento N` / archivos / herramientas)**. Respecto a C20 (`28/38`, `73.7 %`), **`TC-F01`** sube a **`2/2`**, **`TC-B03`** recupera la tirada `1d20 + Fuerza + Atletismo` y **`TC-B04`** elimina `Fragmento 1`; sin embargo, **`TC-C01`** retrocede de `2/2` a `0/1` por omitir la infracción vinculante de `M = 4` en `1 acción`.

---

## 3. Comparativa Corridas 14 → 21

| Métrica | C14 (`qwen3-8b:latest`) | C15 (`llama3.1-8b:latest`) | C16 (`qwen3-8b-q4ks`) | C17 (`qwen3-8b-q4ks`) | C18 (`qwen3-8b-q4ks`) | C19 (`qwen3-8b-q4ks`) | C20 (`qwen3-8b-q4ks`) | **C21 (`qwen3-8b-q4ks`)** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Duración total | `12m 35s` (`755.10 s`) | `8m 26s` (`505.74 s`) | `18m 17s` (`1097.49 s`) | `16m 31s` (`991.44 s`) | `8m 53s` (`533.49 s`) | `8m 21s` (`501.04 s`) | **`7m 15s` (`434.79 s`)** | `8m 59s` (`539.45 s`) |
| `temporary_unavailable` / `ERROR` | `0 / 19` | `0 / 19` | `0 / 19` (`0` `ERROR`) | `0 / 19` (`0` `ERROR`) | **`0 / 19` (`0` `ERROR`)** | **`0 / 19` (`0` `ERROR`)** | **`0 / 19` (`0` `ERROR`)** | **`0 / 19` (`0` `ERROR`)** |
| `WARNING` (`done_reason='length'`) | **`0`** | `1` | `8` | `7` | **`0`** *(1 warning CSV)* | **`0`** *(1 warning CSV)* | **`0`** *(1 warning CSV)* | **`0`** *(1 warning CSV)* |
| `rules_rag_fidelity_parse_error` | `0` | `0` | `0` | `0` | **`0`** | **`0`** | **`0`** | **`0`** |
| `no_data_cutoff` (casos LLM) | `1 / 17` | `4 / 16` | `5 / 16` | `4 / 16` | **`0 / 17`** | **`0 / 17`** | **`0 / 17`** | **`0 / 17`** |
| Bloqueos por `output_guard` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** |
| Primer intento (`attempts=1`) | — | — | — | — | `16 / 17` (`94.1 %`) | **`17 / 17` (`100.0 %`)** | `16 / 17` (`94.1 %`) | `16 / 17` (`94.1 %`) |
| Fuga CoT `</think>` / inglés | **`0`** | **`0`** | `11 / 11` (`100 %`) | `12 / 12` (`100 %`) | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** |
| Fugas LaTeX / `Fragmento N` / archivos | **`0 / 0 / 0`** | `0 / 3 / 0` *(+`math_eval`)* | `0 / 9 / 0` | `0 / 9 / 0` *(+1 en inglés)* | **`0 / 0 / 0`** | **`0 / 0 / 0`** | `0 / 1 / 0` | **`0 / 0 / 0`** |
| Puntuación estricta | `26 / 38` (`68.4 %`) | `17 / 38` (`44.7 %`) | `12 / 38` (`31.6 %`) | `10 / 38` (`26.3 %`) | **`28 / 38` (`73.7 %`)** | `26 / 38` (`68.4 %`) | **`28 / 38` (`73.7 %`)** | `27 / 38` (`71.1 %`) |
| Puntuación benevolente | `33 / 38` (`86.8 %`) | `21 / 38` (`55.3 %`) | `14 / 38` (`36.8 %`) | `11 / 38` (`28.9 %`) | **`37 / 38` (`97.4 %`)** | `34 / 38` (`89.5 %`) | `36 / 38` (`94.7 %`) | `36 / 38` (`94.7 %`) |

---

## 4. Hallazgos accionables

1. **Mejoras confirmadas de `rules_rag_v5` (`commit 9d0cc26`):**
   - **Higiene impecable (`0 / 0 / 0 / 0`):** eliminada por completo la fuga `Fragmento 1` de C20 en `TC-B04`.
   - **`TC-F01` (`1/2 → 2/2`):** ahora lista los **42 talentos** y su desglose exacto por los 7 atributos (`FUE 6`, `DES 7`, `CON 6`, `INT 6`, `VOL 6`, `SAB 4`, `CAR 7`).
   - **`TC-B03`:** recupera explícitamente la tirada `1d20 + Fuerza + Atletismo` junto a la pifia `0 m`.
   - **`TC-F02`:** desaparece la frase rígida *"Esa regla no consta en el CSV."* cuando el usuario no menciona ningún CSV.
2. **Regresión en `TC-C01` (`2/2 → 0/1`, Prioridad alta):**
   - El agente pidió correctamente `AC` y `N`, pero dejó de señalar la infracción vinculante `M = 4` en `1 acción` (que exige `2–3 acciones`).
   - **Acción:** añadir un recordatorio condicional en `_build_contextual_reminders()` de `prompts.py` cuando la consulta audite un hechizo con `M >= 4` y `1 acción`, exigiendo verificar la tabla de carga de dados antes de pedir `AC`/`N`.
3. **Falsa negación de `v1.2` en `TC-F02` (`0/1`, Prioridad media):**
   - El modelo afirmó *"La versión v1.2 mencionada no consta en el manual"* teniendo en `sources` `gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md`.
   - **Acción:** en consultas de comparativa de versiones, incluir un recordatorio condicional que distinga explícitamente entre *documentos con distinta versión* (sí consta `v1.2` para Runas y `v1.0` para otras guías) vs *dos revisiones de la misma regla en el contexto*, evitando negar la existencia de `v1.2` cuando está presente.
4. **Warning recurrente de `MongoCsvTool` en `TC-A01` (Prioridad baja):**
   - Sigue disparándose `rejected_keys: ['tipo']` (`csv_mongo_tool.py:751`) durante la llamada del planner sobre `magic_runes.csv`.
   - **Acción:** revisar si `csv_mongo_tool` aún expone ejemplos con `tipo` o si el LLM infiere la clave a partir de `"Tipo Cataclismo"` en la propia pregunta del usuario; si es lo segundo, basta normalizar/filtrar silenciosamente o reforzar el prompt del planner para que solo use las claves listadas en `Columnas filtrables:`.
5. **Sub-detalles menores aún omitidos (Prioridad baja):**
   - `TC-B03` (tramos de distancia), `TC-B04` (límite de 1 uso defensivo por turno y persistencia en éxito), `TC-D02` (`Fase 1: Grabado`), `TC-E03` (*Pre-muerte*, pifia `×2`, *Muerte Mental* en `0`, barra `-20..+20` / `Zen=0`).
