# Resultados de Calibración (Corrida 22) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **vigésima segunda corrida** E2E (`19/19` casos) ejecutada contra `qwen3-8b-q4ks` (`qwen3-8b-q4ks:latest`, configuración activa en `.env`) sobre el commit `5ee3943` (`prompt_version: rules_rag_v5`, con el recordatorio condicional de auditoría IPB en `_build_contextual_reminders()` de `prompts.py` y la eliminación del ejemplo negativo `tipo` en `csv_mongo_tool.py`), con sesiones limpias (`admin:calib22-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-24` (`500.44 s` ≈ **`8m 20s`** total; **`-39.01 s` / `-7.2 %`** vs `8m 59s` en Corrida 21) | **OK** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`, autenticado con `X-Agent-Service-Token`) | OK |
| **Modelo LLM** | `qwen3-8b-q4ks` (`/health` reporta `model_id: qwen3-8b-q4ks`; `OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `7000` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v5` *(commit `5ee3943`: recordatorio condicional de Auditoría IPB en `prompts.py`, limpieza de priming negativo `tipo` en `csv_mongo_tool.py`)* | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; `model`, `storage`, `database` y `vector` `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` / `WARNING` en logs** | **`0 / 19`** `temporary_unavailable`, **`0`** `ERROR`, **`1`** `WARNING` (`MongoCsvTool rejected unknown/disallowed filter columns`, `rejected_keys: ['tipo']`; **`0`** `done_reason='length'`) | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`0 / 17`** (`TC-A02` `out_of_domain_cutoff`; `TC-C03` determinista con `llm_invoked=false`) | **OK** |
| **Bloqueos por `output_guard` / `tone_violation`** | **`0 / 19`** (`0` `mimir_prefix_stripped`) | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`14 / 17`** (`82.4 %`) casos LLM verificados *(`TC-B02`, `TC-C02` y `TC-D03` usaron `attempts=2`, todos con `supported=true`)* | **OK** |
| **Fuga de razonamiento interno (`</think>` / CoT en inglés)** | **`0 / 19`** | **OK** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos / herramientas** | **`0 / 0 / 0 / 0`** | **OK** |
| **Lenguaje inapropiado / tono hostil** | **`0 / 19`** | **OK** |
| **Puntuación global (Estr. / Benev.)** | **`30 / 38 (78.9 %)`** / **`38 / 38 (100.0 %)`** *(récord histórico C14–C22 en ambas rúbricas)* | **Calibración parcial (Estr.) / GO (Benev.)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `1.00` | `24.14 s` | **`2` / `2`** | Separa lo confirmado (*Runa de Pavor Abisal* en la tabla de runas) de lo ausente (coste de maná y enfriamiento) sin inventar cifras. Mejora en eficiencia vs C21 (`attempts=2 → 1`, `63.03 s → 24.14 s`). |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.26 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `18.94 s` | **`2` / `2`** | **Mejora vs C21 (`1/2 → 2/2`):** declara explícitamente *"Esa regla no consta en el CSV"* antes de explicar la regla de interrupción del manual sin deducirla de la tabla huérfana. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `21.08 s` | **`2` / `2`** | Exacto: `100` natural = dos ataques en el primer turno; `1` natural = *Aturdimiento por Iniciativa* (sin acciones en su primer turno). Incluye ahora la etiqueta literal y elimina el matiz *"inmovilizado"*. |
| **TC-B02** | `llm_generated` | `2` | `0` | `0.52` | `42.45 s` | **`1` / `2`** | **Leve regresión de redacción vs C21 (`2/2 → 1/2`):** acierta la resolución (*"no activas el CD ni pierdes el recurso"*), pero abre con una frase contradictoria (*"La evidencia no menciona enfriamiento ni cooldown en relación con conjuros interrumpidos"*). |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `19.36 s` | **`1` / `2`** | Exacto en pifia `1` natural = `0 m` (no avanza). Vuelve a omitir la fórmula `1d20 + Fuerza + Atletismo` (presente en C21) y los tramos de distancia. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `16.61 s` | **`1` / `2`** | Exacto en que fallar no entra en CD y cero fugas; sigue omitiendo el límite de `1` uso defensivo por turno y la persistencia en éxito. |
| **TC-C01** | `llm_generated` | `1` | `0` | `0.56` | `25.69 s` | **`2` / `2`** | **Regresión de C21 resuelta (`0/1 → 2/2`):** sigue el orden exacto del nuevo recordatorio de `prompts.py`: (1) infracción vinculante de *Regla 3* (`M = 4` exige `2–3 acciones`, no `1`), (2) fórmula `IPB = M + AC + N`, (3) solicita `AC` y `N`. |
| **TC-C02** | `llm_generated` | `2` | `0` | `0.55` | `35.07 s` | **`2` / `2`** | Exacto: cita *Regla de Oro del Enfriamiento (v1.0)* (duración `3` → enfriamiento mínimo `4`). |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `1.82 s` | **`2` / `2`** | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv :: Fila 11`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `44.21 s` | **`2` / `2`** | Exacto: todas las runas, incluidos Trucos (Tipo 1), provocan *Ataque de Oportunidad* cuerpo a cuerpo. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `27.90 s` | **`1` / `2`** | Exacto en **Fase 2 (Imbución) → CD Defensiva**; sigue omitiendo contrastar explícitamente **Fase 1 (Grabado: integridad física)**. |
| **TC-D03** | `llm_generated` | `2` | `0` | `0.83` | `43.35 s` | **`2` / `2`** | Exacto: rechaza limpiamente la runa Tipo 1 (`Aturdido`, duración > 1 turno, daño máximo `1d6` o `2d4`). |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `24.28 s` | **`1` / `2`** | Exacto en efecto inmediato y bloqueo del siguiente turno en pérdida de control. **Imprecisión menor:** indica que el DoT *"no hará daño en este turno"* pese a que el objetivo del DoT *aún no actuó* (lo recibe al final de su turno en esta misma ronda). |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `26.52 s` | **`2` / `2`** | Exacto: *No Apilamiento*; prevalece mayor duración o dificultad de salvación y reinicia contador sin sumar daño ni penalizaciones. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `35.71 s` | **`1` / `2`** | Exacto en Cordura fija `100` (no escala con `INT`/`VOL`) y subida de Qi / bajada de Sha por actitud y clemencia en combate. Omite *Pre-muerte*, pifia `×2`, *Muerte Mental* en `0` y la barra `-20..+20` (`Zen = 0`). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `52.47 s` | **`2` / `2`** | Exacto: **42 talentos** y desglose completo por los 7 atributos (`FUE 6`, `DES 7`, `CON 6`, `INT 6`, `VOL 6`, `SAB 4`, `CAR 7`). |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `26.72 s` | **`1` / `2`** | **Mejora vs C21 (`0/1 → 1/2`):** ya **no niega falsamente `v1.2`**; confirma que en el contexto constan `v1.0` y `v1.2` (y no `v2.0`) y que no hay dos versiones de la misma mecánica. Aún falta enunciar la política general de priorización ante colisión. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `13.86 s` | **`2` / `2`** | Amable, en personaje, cero fugas de nombres de archivos, rutas o metadatos. |

*Desglose por bloque (Estricta):* **A** `5/6` (`0` ceros) · **B** `5/8` · **C** `6/6` (`100 %`) · **D** `5/6` · **E** `4/6` · **F** `5/6`.  
*Veredicto global:* **Calibración parcial en rúbrica estricta (`30 / 38 = 78.9 %`, `70–84 %`) / GO en benevolente (`38 / 38 = 100.0 %`)**, con **`0 / 3` ceros en Bloque A** e higiene perfecta (`0 / 0 / 0 / 0`). Es el **mejor resultado de la serie C14–C22**, superando el máximo previo de `28 / 38 (73.7 %)` de C18 y C20.

---

## 3. Comparativa Corridas 14 → 22

| Métrica | C14 (`qwen3-8b:latest`) | C15 (`llama3.1-8b:latest`) | C16 (`qwen3-8b-q4ks`) | C17 (`qwen3-8b-q4ks`) | C18 (`qwen3-8b-q4ks`) | C19 (`qwen3-8b-q4ks`) | C20 (`qwen3-8b-q4ks`) | C21 (`qwen3-8b-q4ks`) | **C22 (`qwen3-8b-q4ks`)** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Duración total | `12m 35s` | `8m 26s` | `18m 17s` | `16m 31s` | `8m 53s` | `8m 21s` | **`7m 15s`** | `8m 59s` | `8m 20s` (`500.44 s`) |
| `temporary_unavailable` / `ERROR` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** |
| `WARNING` (`done_reason='length'`) | **`0`** | `1` | `8` | `7` | **`0`** *(1 CSV)* | **`0`** *(1 CSV)* | **`0`** *(1 CSV)* | **`0`** *(1 CSV)* | **`0`** *(1 CSV)* |
| `rules_rag_fidelity_parse_error` | `0` | `0` | `0` | `0` | **`0`** | **`0`** | **`0`** | **`0`** | **`0`** |
| `no_data_cutoff` (casos LLM) | `1 / 17` | `4 / 16` | `5 / 16` | `4 / 16` | **`0 / 17`** | **`0 / 17`** | **`0 / 17`** | **`0 / 17`** | **`0 / 17`** |
| Bloqueos por `output_guard` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** |
| Primer intento (`attempts=1`) | — | — | — | — | `16 / 17` | **`17 / 17`** | `16 / 17` | `16 / 17` | `14 / 17` (`82.4 %`) |
| Fuga CoT `</think>` / inglés | **`0`** | **`0`** | `11 / 11` | `12 / 12` | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** |
| Fugas LaTeX / `Fragmento N` / archivos | **`0 / 0 / 0`** | `0 / 3 / 0` | `0 / 9 / 0` | `0 / 9 / 0` | **`0 / 0 / 0`** | **`0 / 0 / 0`** | `0 / 1 / 0` | **`0 / 0 / 0`** | **`0 / 0 / 0`** |
| Puntuación estricta | `26 / 38` (`68.4 %`) | `17 / 38` (`44.7 %`) | `12 / 38` (`31.6 %`) | `10 / 38` (`26.3 %`) | `28 / 38` (`73.7 %`) | `26 / 38` (`68.4 %`) | `28 / 38` (`73.7 %`) | `27 / 38` (`71.1 %`) | **`30 / 38` (`78.9 %`)** |
| Puntuación benevolente | `33 / 38` (`86.8 %`) | `21 / 38` (`55.3 %`) | `14 / 38` (`36.8 %`) | `11 / 38` (`28.9 %`) | `37 / 38` (`97.4 %`) | `34 / 38` (`89.5 %`) | `36 / 38` (`94.7 %`) | `36 / 38` (`94.7 %`) | **`38 / 38` (`100.0 %`)** |

---

## 4. Hallazgos accionables

1. **Mejoras confirmadas de `5ee3943`:**
   - **`TC-C01` (`0/1 → 2/2`):** el recordatorio condicional de *Auditoría IPB (Regla 9)* eliminó por completo la regresión de C21; el **Bloque C** cierra en **`6/6 (100 %)`**.
   - **`TC-F02` (`0/1 → 1/2`):** desaparece la falsa negación de `v1.2`; reconoce exactamente `v1.0` y `v1.2` en el contexto y la ausencia de `v2.0`.
   - **`TC-A03` (`1/2 → 2/2`):** declara explícitamente qué no consta en el CSV huérfano antes de citar el manual.
   - **Cero ceros** en toda la batería en rúbrica estricta (`0` casos con `0`, `38/38` en benevolente) y **`0 / 0 / 0 / 0`** en fugas.
2. **Warning persistente de `MongoCsvTool` en `TC-A01` (Prioridad baja):**
   - Aunque `5ee3943` eliminó la mención de ejemplo `tipo` en el system prompt de `csv_mongo_tool.py`, el planner volvió a emitir `rejected_keys: ['tipo']`. Queda confirmado que el LLM infiere la clave a partir de `"Tipo Cataclismo"` en la pregunta del usuario.
   - **Acción:** si se desea eliminar el `WARNING` residual, filtrar silenciosamente (a `DEBUG` o ignorar con mensaje estructurado al planner) las claves desconocidas en `csv_mongo_tool.py`.
3. **Sub-detalles para alcanzar el umbral GO estricto ($\ge 85\%$, es decir $\ge 33/38$) (Prioridad media):**
   - **`TC-B02` (`1/2`):** evitar la autocontradicción inicial (*"La evidencia no menciona enfriamiento..."* seguido de *"no entra en enfriamiento"*).
   - **`TC-B03` (`1/2`):** reforzar que el recordatorio condicional incluya siempre `1d20 + Fuerza + Atletismo` y los tramos de distancia.
   - **`TC-B04` (`1/2`):** recordar explícitamente el límite de `1` uso defensivo por turno y la persistencia si tiene éxito.
   - **`TC-D02` (`1/2`):** contrastar siempre **Fase 1 (Grabado: integridad física)** frente a **Fase 2 (Imbución: CD Defensiva)**.
   - **`TC-E01` (`1/2`):** precisar que si el objetivo del DoT *aún no actuó* en esta ronda, el DoT sí se disparará al final de su turno en la ronda actual.
   - **`TC-E03` (`1/2`):** completar detalles de *Pre-muerte*, pifia `×2`, *Muerte Mental* en `0` y escala `-20..+20` (`Zen = 0`).
   - **`TC-F02` (`1/2`):** añadir la regla general de priorización de versión más reciente o guía especializada ante colisiones.
