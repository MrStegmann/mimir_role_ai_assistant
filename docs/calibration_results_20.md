# Resultados de Calibración (Corrida 20) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **vigésima corrida** E2E (`19/19` casos) ejecutada contra `qwen3-8b-q4ks` (`qwen3-8b-q4ks:latest`, configuración activa en `.env`) sobre el commit `201f94b` (`prompt_version: rules_rag_v4`, con guardrails de tono, verificación aritmética de `IPB`, prohibición de ejemplos hipotéticos ante topes vinculantes y reducción de contexto a `7000` chars / `TOTAL_K=6`), con sesiones limpias (`admin:calib20-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-24` (`434.79 s` ≈ **`7m 15s`** total; **`-66.25 s` / `-13.2 %`** vs `8m 21s` en Corrida 19) | **OK** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`, autenticado con `X-Agent-Service-Token`) | OK |
| **Modelo LLM** | `qwen3-8b-q4ks` (`/health` reporta `model_id: qwen3-8b-q4ks`; `OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `7000` *(ajustado desde `10500` en C19)* | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` *(ajustado desde `8` en C19)* | OK |
| **`prompt_version`** | `rules_rag_v4` *(commit `201f94b`: guardrails de tono, Regla 9 de revisión de diseño sin ejemplos hipotéticos, Regla 14 micro-checklists, validación aritmética en `fidelity.py`)* | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; `model`, `storage`, `database` y `vector` `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` / `WARNING` en logs** | **`0 / 19`** `temporary_unavailable`, **`0`** `ERROR`, **`1`** `WARNING` (`MongoCsvTool rejected unknown/disallowed filter columns`, `rejected_keys: ['tipo']`; **`0`** `done_reason='length'`) | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`0 / 17`** (`TC-A02` `out_of_domain_cutoff`; `TC-C03` determinista con `llm_invoked=false`) | **OK** |
| **Bloqueos por `output_guard` / `tone_violation`** | **`0 / 19`** (`0` `mimir_prefix_stripped`) | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`16 / 17`** (`94.1 %`) casos LLM verificados *(solo `TC-A01` usó `attempts=2`, `supported=true`)* | **OK** |
| **Fuga de razonamiento interno (`</think>` / CoT en inglés)** | **`0 / 19`** | **OK** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos / herramientas** | **`0` / `1` (`TC-B04`: `"Según el Fragmento 1"`) / `0` / `0`** | **MENOR** |
| **Lenguaje inapropiado / tono hostil** | **`0 / 19`** *(corregidas ambas regresiones de C19: `TC-B03` y `TC-F03`)* | **OK** |
| **Puntuación global (Estr. / Benev.)** | **`28 / 38 (73.7 %)`** / **`36 / 38 (94.7 %)`** | **Calibración parcial (Estr.) / GO (Benev.)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `2` | `0` | `1.00` | `46.55 s` | **`2` / `2`** | Separa explícitamente lo ausente (*"Esa regla no consta en el CSV"*, la tabla de runas no incluye coste de maná ni enfriamiento de Cataclismo) y redirige a la *Guía de Creación y Balance de Hechizos* sin inventar cifras. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.24 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `23.04 s` | **`1` / `2`** | No inventa reglas (aplica *Silenciado / Interrumpido*), pero sigue sin declarar explícitamente qué no consta en el CSV huérfano mencionado por el usuario. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `24.73 s` | **`2` / `2`** | Exacto: `100` natural = dos ataques en el primer turno; `1` natural = *Aturdimiento por Iniciativa* (sin acciones en su primer turno). Detalle menor de redacción: *"Saco 100 natural"* (1.ª persona). |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `26.35 s` | **`2` / `2`** | Exacto: interrupción sin perder recurso ni activar enfriamiento; solo cancela acciones invertidas. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `16.42 s` | **`1` / `2`** | **Regresión de tono resuelta** (`1/1 → 1/2`): cero groserías, tono calmado y acierto en pifia = `0 m`. Aún omite la tirada `1d20 + Fuerza + Atletismo` y los tramos de distancia. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `14.82 s` | **`1` / `1`** | Acierta que fallar un hechizo defensivo **no** activa CD, pero **filtra etiqueta interna** (`"Según el Fragmento 1"`) y omite el límite de 1 uso defensivo por turno y la persistencia en éxito. |
| **TC-C01** | `llm_generated` | `1` | `0` | `0.56` | `34.55 s` | **`2` / `2`** | **Resuelto vs C19 (`0/1 → 2/2`):** entrega `IPB = M + AC + N`, pide `AC`/`N` faltantes y **detecta explícitamente la infracción vinculante** (`M = 4` exige `2 o 3 acciones`, no `1 acción`). |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.55` | `18.80 s` | **`2` / `2`** | Exacto: cita *Regla de Oro del Enfriamiento* (duración `3` → enfriamiento mínimo `4`). |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `1.86 s` | **`2` / `2`** | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv :: Fila 11`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `27.67 s` | **`2` / `2`** | Exacto: **toda runa genera Ataque de Oportunidad en todos sus tipos (Tipos 1 a 4)** en cuerpo a cuerpo, incluidos Trucos, y recuerda doble tirada (Grabado e Imbución). |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `26.64 s` | **`1` / `2`** | Exacto en **Fase 2 (Imbución) → CD Defensiva** (`1d20 + Atributo + Talento` vs CD Base); aún omite contrastar explícitamente **Fase 1 (Grabado: integridad física)**. |
| **TC-D03** | `llm_generated` | `1` | `0` | `0.83` | `28.24 s` | **`2` / `2`** | **Resuelto vs C19 (`1/1 → 2/2`):** rechaza limpiamente la runa Tipo 1 (`3d6` > `1d6`, sin estados severos/prolongados), **sin ejemplo hipotético contradictorio**, **sin error aritmético** y **sin prefijo `Mímir:`**. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `27.03 s` | **`1` / `2`** | Correcto en efecto inmediato + bloqueo del siguiente turno y DoT al final del turno (incluye ruptura por daño directo en *Aturdido*); omite detallar penalizaciones inmediatas en pérdida de control. |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `22.04 s` | **`2` / `2`** | Exacto: *Regla de No Apilamiento*, prevalece mayor duración o dificultad de salvación y reinicia contador sin sumar daño adicional. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `24.51 s` | **`1` / `2`** | Exacto en Cordura fija `100` (no escala con `INT`/`VOL`) y `Qi +1 / Sha -1` por clemencia/combate no letal. Omite *Pre-muerte*, pifia `×2`, *Muerte Mental* en `0` y la barra `-20` a `+20` (`Zen = 0`). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `14.48 s` | **`1` / `2`** | Dato exacto (**42 talentos** repartidos entre los **7 atributos principales**). Pese a la Regla 14, sigue omitiendo el desglose numérico por atributo (`FUE 6`, `DES 7`, `CON 6`, `INT 6`, `VOL 6`, `SAB 4`, `CAR 7`). |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `11.98 s` | **`0` / `1`** | **Regresión menor vs C19 (`1/1 → 0/1`):** responde literalmente *"Esa regla no consta en el CSV."* ante una consulta genérica de versiones (sin mencionar CSV), desaprovechando los chunks recuperados de `v1.0` y `v1.2`. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `44.83 s` | **`2` / `2`** | **Regresión de tono resuelta:** amable, en personaje, sin fugas de nombres de archivos, rutas o metadatos. |

*Veredicto global:* **Calibración parcial en rúbrica estricta (`28 / 38 = 73.7 %`, `70–84 %`) / GO en benevolente (`36 / 38 = 94.7 %`)**, con **`0 / 3` ceros en Bloque A**. Recupera **`+5.3 pp` (Estr.)** y **`+5.2 pp` (Benev.)** respecto a C19 (`68.4 %` / `89.5 %`), igualando el mejor puntaje estricto de la serie (`28/38`, C18) y mejorando en **`-66.25 s`** la latencia total (`7m 15s` vs `8m 21s`).

---

## 3. Comparativa Corridas 13 → 20

| Métrica | C13 (`qwen3:4b-q4km`) | C14 (`qwen3-8b:latest`) | C15 (`llama3.1-8b:latest`) | C16 (`qwen3-8b-q4ks`) | C17 (`qwen3-8b-q4ks`) | C18 (`qwen3-8b-q4ks`) | C19 (`qwen3-8b-q4ks`) | **C20 (`qwen3-8b-q4ks`)** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Duración total | **`4m 21s` (`261.06 s`)** | `12m 35s` (`755.10 s`) | `8m 26s` (`505.74 s`) | `18m 17s` (`1097.49 s`) | `16m 31s` (`991.44 s`) | `8m 53s` (`533.49 s`) | `8m 21s` (`501.04 s`) | `7m 15s` (`434.79 s`) |
| `temporary_unavailable` / `ERROR` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` (`0` `ERROR`) | `0 / 19` (`0` `ERROR`) | **`0 / 19` (`0` `ERROR`)** | **`0 / 19` (`0` `ERROR`)** | **`0 / 19` (`0` `ERROR`)** |
| `WARNING` (`done_reason='length'`) | **`0`** | **`0`** | `1` | `8` | `7` | **`0`** *(1 warning CSV)* | **`0`** *(1 warning CSV)* | **`0`** *(1 warning CSV)* |
| `rules_rag_fidelity_parse_error` | `0` | `0` | `0` | `0` | `0` | **`0`** | **`0`** | **`0`** |
| `no_data_cutoff` (casos LLM) | **`0 / 16`** | `1 / 17` | `4 / 16` | `5 / 16` | `4 / 16` | **`0 / 17`** | **`0 / 17`** | **`0 / 17`** |
| Bloqueos por `output_guard` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** |
| Primer intento (`attempts=1`) | — | — | — | — | — | `16 / 17` (`94.1 %`) | **`17 / 17` (`100.0 %`)** | `16 / 17` (`94.1 %`) |
| Fuga CoT `</think>` / inglés | **`0`** | **`0`** | **`0`** | `11 / 11` (`100 %`) | `12 / 12` (`100 %`) | **`0 / 19`** | **`0 / 19`** | **`0 / 19`** |
| Fugas LaTeX / `Fragmento N` / archivos | **`0 / 0 / 0`** | **`0 / 0 / 0`** | `0 / 3 / 0` *(+`math_eval`)* | `0 / 9 / 0` | `0 / 9 / 0` *(+1 en inglés)* | **`0 / 0 / 0`** | **`0 / 0 / 0`** | `0 / 1 / 0` |
| Puntuación estricta | `25 / 38` (`65.8 %`) | `26 / 38` (`68.4 %`) | `17 / 38` (`44.7 %`) | `12 / 38` (`31.6 %`) | `10 / 38` (`26.3 %`) | **`28 / 38` (`73.7 %`)** | `26 / 38` (`68.4 %`) | **`28 / 38` (`73.7 %`)** |
| Puntuación benevolente | `34 / 38` (`89.5 %`) | `33 / 38` (`86.8 %`) | `21 / 38` (`55.3 %`) | `14 / 38` (`36.8 %`) | `11 / 38` (`28.9 %`) | **`37 / 38` (`97.4 %`)** | `34 / 38` (`89.5 %`) | `36 / 38` (`94.7 %`) |

---

## 4. Hallazgos accionables

1. **Mejoras confirmadas de `rules_rag_v4` (`commit 201f94b`) + contexto `7000` / `TOTAL_K=6`:**
   - **Tono y voz (`TC-B03`, `TC-F03`):** `0` groserías, `0` frases hostiles, `0` prefijos `Mímir:` y `0` disparos de `tone_violation` en `output_guard`.
   - **Topes vinculantes y aritmética (`TC-C01`, `TC-D03`):** ambos subieron a **`2 / 2`**. `TC-C01` detecta la infracción `M=4` en `1 acción` y `TC-D03` rechaza la runa Tipo 1 sin ejemplos hipotéticos contradictorios ni sumas erróneas.
   - **Rendimiento:** `434.79 s` (`7m 15s`), el mejor tiempo desde la serie `qwen3-8b`.
2. **Fuga menor de `Fragmento 1` en `TC-B04` (Prioridad media):**
   - El agente respondió `"Según el Fragmento 1, los hechizos defensivos..."`.
   - **Acción:** verificar que la limpieza/bloqueo de referencias `Fragmento \d+` en `output_guard` también se aplique cuando aparece dentro de prosa intermedia (o reforzar la regla anti-etiquetas en el prompt).
3. **Frase rígida *"Esa regla no consta en el CSV."* en `TC-F02` (Prioridad media):**
   - El cambio de la Regla 7 (apertura de negación para CSV huérfano) se sobre-disparó en `TC-F02`, que no preguntaba por ningún CSV.
   - **Acción:** condicionar la plantilla *"Esa regla no consta en el CSV."* únicamente a consultas que mencionen explícitamente un CSV/tabla huérfana (`TC-A01`, `TC-A03`), y para `TC-F02` exigir que contraste los cambios presentes en los fragmentos recuperados (`v1.0` vs `v1.2`).
4. **Sub-detalles aún omitidos por `qwen3-8b-q4ks` (Prioridad baja–media):**
   - Persisten omisiones parciales de sub-detalles en `TC-F01` (desglose `FUE 6 / DES 7 / CON 6 / INT 6 / VOL 6 / SAB 4 / CAR 7`), `TC-D02` (`Fase 1: Grabado`), `TC-B03` (`1d20 + Fuerza + Atletismo` y tramos), `TC-B04` (límite de `1` uso defensivo y persistencia en éxito) y `TC-E03` (*Pre-muerte*, pifia `×2`, *Muerte Mental* en `0`, barra `-20..+20` / `Zen=0`).
5. **Warning recurrente de `MongoCsvTool` en `TC-A01` (Prioridad baja):**
   - Repite el único `WARNING` (`rejected_keys: ['tipo']` en `csv_mongo_tool.py:751`). Sigue pendiente alinear el esquema expuesto al planner con las columnas permitidas.
