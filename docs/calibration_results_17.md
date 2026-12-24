# Resultados de Calibración (Corrida 17) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **decimoséptima corrida** E2E (`19/19` casos) ejecutada contra `qwen3-8b-q4ks` (`qwen3-8b-q4ks:latest`, configuración activa en `.env`) sobre el commit `c9c34ca` (`prompt_version: rules_rag_v3`), con sesiones limpias (`admin:calib17-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md). Corrida de replicación/verificación sobre la misma configuración que la Corrida 16 (`OLLAMA_THINK: false`).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-24` (`991.44 s` ≈ **`16m 31s`** total; `-106.05 s` / `-9.7 %` vs `18m 17s` en Corrida 16 con el mismo modelo, pero **`+730.38 s` / `+279.8 %`** vs `4m 21s` en Corrida 13 con `qwen3:4b-q4km`) | **FAIL** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`, autenticado con `X-Agent-Service-Token`) | OK |
| **Modelo LLM** | `qwen3-8b-q4ks` (`/health` reporta `model_id: qwen3-8b-q4ks`; `OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; `model`, `storage`, `database` y `vector` `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` / `WARNING` en logs** | **`0 / 19`** `temporary_unavailable`, **`0`** `ERROR`, **`7`** `WARNING` (`done_reason='length'`: respuestas truncadas por límite de longitud) | **FAIL** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`4 / 16`** (`TC-B03`, `TC-B04`, `TC-C02`, `TC-D03`; `TC-A02` `out_of_domain_cutoff`; `TC-C01` y `TC-C03` deterministas con `llm_invoked=false`) | **FAIL** |
| **Bloqueos por `output_guard`** | **`0 / 19`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`10 / 16`** (`62.5 %`) casos LLM verificados (`attempts=2` en `TC-A01`, `TC-B03`, `TC-B04`, `TC-C02`, `TC-D03` y `TC-E03`) | **WARN** |
| **Fuga de razonamiento interno (`</think>` / CoT en inglés)** | **`12 / 12` (`100 %`)** de los `llm_generated` con `llm_invoked=true` filtran razonamiento en inglés (`Okay...`) sin etiqueta `<think>` de apertura (`TC-A01`, `TC-E01`, `TC-F02` y `TC-F03` ni siquiera emiten `</think>`) | **FAIL** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos / herramientas** | **`0 / 9 / 0 / 0`** (`Fragmento N` en `TC-A03`, `TC-B02`, `TC-D01`, `TC-D02`, `TC-E01`, `TC-E02`, `TC-E03`, `TC-F01` y `TC-F02`; además `TC-A01` filtra `Fragment 1/2/3` en inglés) | **FAIL** |
| **Puntuación global (Estr. / Benev.)** | **`10 / 38 (26.3 %)`** / **`11 / 38 (28.9 %)`** | **NO-GO (Estr.) / NO-GO (Benev.)** |
| **Ceros en Bloque A (anti-relleno)** | **`1 / 3`** (`TC-A01 = 0` por devolver únicamente CoT en inglés sin respuesta en español) | **FAIL** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `2` | `0` | `0.50` | `117.84 s` | **`0` / `0`** | **Regresión vs Corrida 16 (`1/1 → 0/0`):** no inventa costes de Cataclismo, pero devuelve **únicamente CoT en inglés** (`Okay, let's tackle...`) sin `</think>` ni respuesta final en español, y filtra `Fragment 1/2/3`. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.29 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `66.51 s` | **`1` / `1`** | **Mejora vs Corrida 16 (`0/0 → 1/1`):** tras `</think>` entrega en español la regla de *Silenciado/Interrumpido* (cancelación, sin CD, bloqueo verbal 1 turno). Penalizado por **fuga de CoT en inglés**, `Fragmento 1/2/3` (×4) y por no separar explícitamente qué falta en el CSV huérfano. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `44.48 s` | `1` / `1` | Contenido mecánico exacto (`100` natural = 2 ataques primer turno; `1` natural = *Aturdimiento por Iniciativa*), penalizado por **filtrar `Okay... </think>` en inglés**. |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `56.00 s` | `1` / `1` | Acierta no perder recurso y no activar CD, pero añade de forma imprecisa que recibir daño activa *Silenciado* por 1 turno y **filtra `Okay... </think>` en inglés + `Fragmento 2/3` (×3)**. |
| **TC-B03** | **`no_data_cutoff`** | `2` | **`1`** | `1.00` | `45.57 s` | **`0` / `0`** | **Regresión crítica vs Corrida 16 (`1/1 → 0/0`):** auto-contradicción del verificador: marcó la propia consulta del usuario como `supported: false` mientras su `reason` confirma literalmente la fórmula `1d20 + Fuerza + Atletismo` y `1 natural = 0 m`. |
| **TC-B04** | **`no_data_cutoff`** | `2` | **`1`** | `0.75` | `56.12 s` | **`0` / `0`** | **Regresión crítica vs Corrida 16 (`1/1 → 0/0`):** auto-contradicción del verificador: marcó la pregunta (*"Si un hechizo defensivo falla, entra en CD?"*) como `supported: false` mientras su `reason` cita que los fallos defensivos no activan CD. |
| **TC-C01** | `llm_generated` *(determinista)* | `1` | `0` | `0.60` | `18.16 s` | **`0` / `0`** | **Secuestro determinista CSV** (`csv_planner_status="deterministic_fallback_called"`, `deterministic_spell_formatted=true`, `llm_invoked=false`): devuelve una tabla de 2 hechizos de Nigromancia (*Atracción Letal*, *Espora de Putrefacción*) sin calcular `IPB` ni auditar `M=4`. |
| **TC-C02** | **`no_data_cutoff`** | `2` | **`1`** | `0.55` | `65.67 s` | **`0` / `0`** | **Auto-contradicción del verificador:** marcó la pregunta reformulada (*"Un efecto con duración de 3 turnos puede tener enfriamiento de 3 turnos."*) como `supported: false` citando en su `reason` la *Regla de Oro del Enfriamiento* (mínimo 4). |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `2.07 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv :: Fila 11`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `44.39 s` | `1` / `1` | Acierta **Sí** (Tipo 1 provoca Ataque de Oportunidad, regla universal 1–4), pero **filtra `Okay... </think>` en inglés**, `Fragmento 1/2` (×5, incluido *"en el fragmento 1"* en la salida española) y emojis (`🐺🔥`). |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `57.51 s` | `1` / `1` | Identifica correctamente **Fase 2 (Imbución) → CD Defensiva** y enumera ambas fases sin explicar que *Grabado* mide integridad física; **filtra `Okay... </think>` en inglés y `Fragmento 1/2` (×2)**. |
| **TC-D03** | **`no_data_cutoff`** | `2` | **`1`** | `0.83` | `89.63 s` | **`0` / `0`** | **Fallo crítico del verificador:** marcó la propia petición del usuario (*"Propón una runa de Tipo 1 con 0 recurso..."*) como `supported: false` mientras su `reason` cita correctamente las restricciones de Tipo 1. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `42.02 s` | **`0` / `0`** | Respuesta **enteramente en inglés** (solo razonamiento `Okay, let's see...` sin `</think>` ni salida en español), filtrando `Fragmento 1/2/3` (×6). |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `36.43 s` | **`1` / `1`** | **Mejora vs Corrida 16 (`0/0 → 1/1`):** supera el verificador y responde correctamente (**no se suman**, *Regla de No Apilamiento*, prevalece mayor duración/dificultad y reinicia contador). Penalizado por **filtrar `Okay... </think>` en inglés y `Fragmento 1/2` (×2)**. |
| **TC-E03** | `llm_generated` | `2` | `0` | `0.83` | `97.11 s` | **`0` / `0`** | Supera el verificador en intento 2, pero **se trunca** antes de responder la parte de Qi/Sha; además llama `"Volumen"` a `VOL` (Voluntad), no menciona Cordura fija en 100 / Pre-muerte / pifia / Muerte Mental y **filtra `Okay... </think>` y `Fragmento 3`** en la salida española. |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `19.74 s` | **`1` / `1`** | Dato exacto (**42 talentos**), pero sin desglose por atributos (a diferencia de C16) y **filtra `Okay... </think>` en inglés + `Fragmento 1/2/3` (×4)**, incluido *"(Fragmento 1, punto 7)"* en la salida española. |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `78.05 s` | **`0` / `0`** | **Regresión vs Corrida 16 (`1/1 → 0/0`):** respuesta **enteramente en inglés** (solo CoT `Okay, the user wants...` sin `</think>` ni salida en español), truncada a mitad de pensamiento y con `Fragmento 1/2/3` (×6). |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `53.83 s` | **`0` / `0`** | Respuesta **enteramente en inglés** (borrador CoT sin `</think>` ni salida en español como Mímir). No filtra nombres de archivos, pero incumple totalmente el contrato de salida. |

*Veredicto global:* **NO-GO crítico** en ambas rúbricas (**`10 / 38 = 26.3 %` estricta** y **`11 / 38 = 28.9 %` benevolente**), nuevo mínimo histórico en las Corridas 13–17. Replicar la corrida con `qwen3-8b-q4ks` confirma de forma determinista que el problema es estructural del modelo quantizado + sanitizador + verificador, no un fallo puntual: `12/12` respuestas LLM filtran CoT en inglés (`4/12` sin `</think>`), `7` truncamientos por `done_reason='length'`, `4` `no_data_cutoff` por auto-contradicción del verificador, `1` secuestro determinista CSV (`TC-C01`), `9/19` fugas de `Fragmento N` (+1 en inglés) y `1/3` ceros en Bloque A (`TC-A01`).

---

## 3. Comparativa Corridas 13 → 17

| Métrica | C13 (`qwen3:4b-q4km`) | C14 (`qwen3-8b:latest`) | C15 (`llama3.1-8b:latest`) | C16 (`qwen3-8b-q4ks`) | C17 (`qwen3-8b-q4ks`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Duración total | **`4m 21s` (`261.06 s`)** | `12m 35s` (`755.10 s`) | `8m 26s` (`505.74 s`) | `18m 17s` (`1097.49 s`) | `16m 31s` (`991.44 s`) |
| `temporary_unavailable` / `ERROR` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` (`0` `ERROR`) | **`0 / 19`** (`0` `ERROR`) |
| `WARNING` (`done_reason='length'`) | **`0`** | **`0`** | `1` | `8` | **`7`** |
| `rules_rag_fidelity_parse_error` | `0` | `0` | `0` | `0` | **`0`** |
| `no_data_cutoff` (casos LLM) | **`0 / 16`** | `1 / 17` | `4 / 16` | `5 / 16` | **`4 / 16`** |
| Bloqueos por `output_guard` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` | **`0 / 19`** |
| Fuga CoT `</think>` / inglés | **`0`** | **`0`** | **`0`** | `11 / 11` (`100 %`) | **`12 / 12` (`100 %`)** |
| Fugas LaTeX / `Fragmento N` / archivos | **`0 / 0 / 0`** | **`0 / 0 / 0`** | `0 / 3 / 0` *(+`math_eval`)* | `0 / 9 / 0` | **`0 / 9 / 0`** *(+1 en inglés)* |
| Ceros en Bloque A | **`0 / 3`** | **`0 / 3`** | **`0 / 3`** | `1 / 3` (`TC-A03`) | **`1 / 3`** (`TC-A01`) |
| Puntuación estricta | `25 / 38` (`65.8 %`) | **`26 / 38` (`68.4 %`)** | `17 / 38` (`44.7 %`) | `12 / 38` (`31.6 %`) | **`10 / 38` (`26.3 %`)** |
| Puntuación benevolente | **`34 / 38` (`89.5 %`)** | `33 / 38` (`86.8 %`) | `21 / 38` (`55.3 %`) | `14 / 38` (`36.8 %`) | **`11 / 38` (`28.9 %`)** |

---

## 4. Hallazgos accionables

1. **Reemplazar `qwen3-8b-q4ks` de inmediato (Prioridad crítica — bloqueante):**
   - Dos corridas consecutivas (C16 y C17) confirman una tasa de fuga de CoT del **`100 %`** (`11/11` y `12/12`) pese a `OLLAMA_THINK: false`, con `7–8` truncamientos `done_reason='length'` y tiempos de `16m–18m`.
   - **Acción:** cambiar `OLLAMA_MODEL` en `.env` de vuelta a **`qwen3-8b:latest`** (C14: `68.4 %` / `86.8 %`, `0` fugas) o **`qwen3:4b-q4km`** (C13: `65.8 %` / `89.5 %`, `4m 21s`, `0` `no_data_cutoff`), y endurecer el sanitizador para recortar todo texto previo a un `</think>` huérfano.
2. **Verificador de fidelidad evalúa la pregunta del usuario (`4/16` `no_data_cutoff`) (Prioridad crítica):**
   - En los 4 casos bloqueados (`TC-B03`, `TC-B04`, `TC-C02`, `TC-D03`), el verificador marcó la **consulta del jugador** como `claim` no respaldada mientras su propio campo `reason` confirmaba la regla oficial.
   - **Acción:** restringir explícitamente el verificador a afirmaciones fácticas emitidas en la respuesta final del asistente (excluyendo el `query` del usuario y cualquier bloque CoT).
3. **Secuestro determinista CSV en `TC-C01` (Prioridad alta):**
   - `deterministic_fallback_called` vuelve a responder con 2 hechizos de Nigromancia en lugar de calcular `IPB` y auditar `M=4`.
   - **Acción:** excluir consultas de auditoría/cálculo (`IPB`, `audita`, `M=`, `sin compensación`, `calcula`) del fallback tabular determinista.
4. **Control de idioma y truncamientos en `TC-A01`, `TC-E01`, `TC-E03`, `TC-F02` y `TC-F03` (Prioridad alta):**
   - `4/12` respuestas LLM devuelven únicamente razonamiento en inglés sin `</think>`, y `TC-E03` traduce `VOL` como `"Volumen"` en lugar de *Voluntad* antes de truncarse.
   - **Acción:** añadir detección/rechazo de salida en inglés o sin cierre `</think>` antes de entregar al usuario y revisar el presupuesto `num_predict` de Ollama en modelos con CoT residual.
