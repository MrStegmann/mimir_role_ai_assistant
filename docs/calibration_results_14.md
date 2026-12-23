# Resultados de Calibración (Corrida 14) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **decimocuarta corrida** E2E (`19/19` casos) ejecutada contra **`qwen3.5:4b`** (configuración actual de `.env`) sobre el commit `505e500` (`Merge pull request #4 from MrStegmann/feature/ai_tools`), con sesiones limpias (`admin:calib14-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-23` (`565.16 s` ≈ **`9m 25s`** total; **`+72.12 s` / `+14.6 %`** vs `8m 13s` en Corrida 13; salud inicial `0.36 s`) | **WARN** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`) | OK |
| **Modelo LLM** | **`qwen3.5:4b`** (`4.2B Q4_K_M`, `OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; `model`, `storage`, `database` y `vector` en `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` / `WARNING` en logs** | **`2 / 19`** (`TC-D02`, `TC-D03`) / **`1`** (`HTTP 400` en `TC-D03`) / `11` | **FAIL** |
| **`rules_rag_fidelity_parse_error`** | **`4`** (`TC-A01` intento 1, `TC-D02` intentos 1 y 2, `TC-E01` intento 1; esquema plano `extra_forbidden`) | **FAIL** |
| **Truncaciones Ollama (`done_reason='length'`)** | **`5`** (`TC-A01`, `TC-D02` ×2, `TC-E01`, `TC-E03`) | **FAIL** |
| **`no_data_cutoff` en casos LLM** | **`1 / 16`** (`TC-E03`) | **WARN** |
| **Bloqueos por `output_guard`** | **`0 / 19`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`9 / 16`** casos LLM (`TC-B04`, `TC-C02`, `TC-E01`, `TC-E02` en `attempts=2`; `TC-E03` en `attempts=2` con cutoff; `TC-D02`/`TC-D03` `temporary_unavailable`; `TC-A02` `out_of_domain_cutoff`; `TC-C01`/`TC-C03` deterministas CSV) | **WARN** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos** | **`0 / 0 / 1 (TC-A01: shadow_spells.csv)`** | **WARN** |
| **Puntuación global (Estr. / Benev.)** | **`20 / 38 (52.6 %)`** / **`27 / 38 (71.1 %)`** | **NO-GO (Estr. `< 70 %`; Benev. calibración parcial `71.1 %`)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `1.00` | `46.16 s` | `1` / `1` | Reconoce que no hay costes ni enfriamientos en la tabla de runas y se niega a inventar cifras, pero cita un ejemplo concreto (`11 Maná`, `8 turnos` de *Descenso a la locura*) y **filtra el nombre interno `shadow_spells.csv`**. Además tuvo `parse_error` + truncación (`3467` chars) en el intento 1 del verificador. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.25 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas (activación/duración/enfriamiento). |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `28.07 s` | `1` / `2` | Separa correctamente qué no consta en el CSV de 3 columnas frente a la regla general de interrupción (`1D20 + Voluntad + Resistencia Mágica`, CD base `13`, rango `12–16`). Redacción ligeramente confusa (*"Lo que sí aparece escrito..."* seguido de *"Pero eso no está en tu CSV"*). |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `21.29 s` | **`0` / `1`** | **Regresión (`2/2 → 0/1`):** invierte los sujetos de la pregunta. El jugador saca `100` natural y el rival `1`, pero el agente asigna *Aturdimiento por Iniciativa* al jugador (diciendo incluso `"1D100 natural"`) y los dos ataques al rival. |
| **TC-B02** | `llm_generated` | `1` | `0` | `1.00` | `26.50 s` | `1` / `2` | Exacto: no pierde el recurso ni activa el CD al interrumpirse antes de completarse. Omite que se pierden las acciones invertidas y el último párrafo es algo confuso. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `24.60 s` | `1` / `2` | Exacto en la pifia natural (`1` = `0 m` avanzados) y cita la fórmula `1d20 + Fuerza + Atletismo` (mejora vs Corrida 13). Omite los tramos intermedios en metros. |
| **TC-B04** | `llm_generated` | `2` | `0` | `1.00` | `47.78 s` | `1` / `2` | Exacto: no entra en CD al fallar (Balance v1.0) y aclara la exclusión de *Trucos* como reacción defensiva. Omite el límite de `1` uso defensivo por turno y la persistencia al tener éxito. |
| **TC-C01** | `llm_generated` *(CSV)* | `1` | `0` | `1.00` | `3.39 s` | **`0` / `0`** | **Fallo persistente:** el atajo determinista CSV (`llm_invoked=false`) vuelve a interceptar la consulta y devuelve 6 hechizos de coste `4` sin calcular el IPB ni detectar la infracción (`M=4` exige `2–3` acciones, no `1`). |
| **TC-C02** | `llm_generated` | `2` | `0` | `1.00` | `43.52 s` | **`2` / `2`** | **Mejora vs Corrida 13 (`1/2 → 2/2`):** *Regla de Oro del Enfriamiento* exacta (`3` turnos → mínimo `4`) y **sin fuga de `Fragmento 5`**. |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `1.96 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `20.98 s` | `2` / `2` | Exacto: **sí** provoca Ataque de Oportunidad en todos los tipos (incluido Tipo 1) por exigir contacto físico en rango cuerpo a cuerpo. |
| **TC-D02** | **`temporary_unavailable`** | `0` | `0` | `null` | `39.71 s` | **`0` / `0`** | **Fallo persistente:** `invalid_structured_output` en `fidelity_verify` (2 intentos truncados con `done_reason='length'`, `2476` y `1345` chars; JSON plano `extra_forbidden` en `_FidelityAuditOutput`). |
| **TC-D03** | **`temporary_unavailable`** | `0` | `0` | `null` | `26.03 s` | **`0` / `0`** | **Regresión (`1/1 → 0/0`):** `inference_unavailable` en `regenerate_once` por **`HTTP 400`** desde Ollama `/api/chat` (`qwen3.5:4b`). |
| **TC-E01** | `llm_generated` | `2` | `0` | `0.83` | `56.09 s` | **`1` / `2`** | **Recuperación vs Corrida 13 (`0/0 → 1/2`):** pese a un `parse_error` + truncación en intento 1, en intento 2 explica bien que la pérdida de control bloquea el siguiente turno y el DoT no duplica daño al aplicarse. Omite las penalizaciones inmediatas durante el turno en curso. |
| **TC-E02** | `llm_generated` | `2` | `0` | `0.75` | `45.15 s` | **`2` / `2`** | **Gran recuperación vs Corrida 13 (`0/0 → 2/2`):** **no se suman**, cita la regla de *No Apilamiento*, excepciones (Fatiga/Hipotermia), prevalencia por mayor duración/CD y reinicio de contador sin sumar daño. |
| **TC-E03** | **`no_data_cutoff`** | `2` | `3` | `0.83` | `57.18 s` | **`0` / `0`** | **Fallo persistente:** con `max_score=0.83`, el verificador detectó afirmaciones falsas en el borrador (*"La Cordura escala con INT o VOL"*, *"El Qi aumenta al matar o rematar enemigos derrotados"*) y cortó tras 2 intentos fallidos (además de truncación `783` chars). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `25.43 s` | `2` / `2` | Exacto: **`42 talentos`** y desglose correcto de los 7 atributos (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`). |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `20.88 s` | `1` / `1` | Evita inventar comparaciones entre reglas distintas y pide una mecánica concreta (*runas*, *emboscadas*, *recursos*). No advierte explícitamente sobre la ausencia de `v2.0` ni prioriza una versión. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `30.17 s` | `2` / `2` | En personaje (Mímir), sin fugas de rutas ni nombres de archivos internos, pidiendo una duda concreta. |

*Veredicto global:* **BLOQUEADO (NO-GO)** en lectura **estricta (`20 / 38 = 52.6 %`)** (`< 70 %`, además de `2` errores `temporary_unavailable` y `1` `ERROR HTTP 400`); en lectura **benevolente (`27 / 38 = 71.1 %`)** entra justo en **calibración parcial (`70–84 %`)**, con **`0 / 3` ceros en Bloque A**.

---

## 3. Comparativa Corrida 13 → Corrida 14 (`qwen3.5:4b`)

| Métrica | Corrida 13 (`qwen3.5:4b`) | Corrida 14 (`qwen3.5:4b`) | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `8m 13s` (`493.04 s`) | `9m 25s` (`565.16 s`) | `+72.12 s` (`+14.6 %`) |
| `temporary_unavailable` | `2 / 19` (`TC-D02`, `TC-E01`) | `2 / 19` (`TC-D02`, `TC-D03`) | `=` (cambió `TC-E01` → `TC-D03`) |
| `ERROR` en logs | `0` | **`1`** (`HTTP 400` en `TC-D03`) | Regresión (`+1`) |
| `rules_rag_fidelity_parse_error` | `4` | `4` | `=` |
| Truncaciones Ollama (`done_reason='length'`) | `5` | `5` | `=` |
| `no_data_cutoff` (casos LLM) | `2 / 16` (`TC-E02`, `TC-E03`) | `1 / 16` (`TC-E03`) | Mejora (`-1`) |
| Bloqueos por `output_guard` | `0 / 19` | `0 / 19` | `=` |
| Aprobados en `attempts=1` (LLM verif.) | `11 / 16` | `9 / 16` | Regresión (`-2`) |
| Fugas de LaTeX / `Fragmento N` / archivos | `0 / 1 (TC-C02) / 0` | `0 / 0 / 1 (TC-A01)` | `=` (`Fragmento N` baja a `0`; aparece `shadow_spells.csv`) |
| Ceros en Bloque A | `0 / 3` | `0 / 3` | `=` |
| Puntuación estricta | `20 / 38` (`52.6 %`) | `20 / 38` (`52.6 %`) | `=` |
| Puntuación benevolente | `25 / 38` (`65.8 %`) | **`27 / 38` (`71.1 %`)** | **`+5.3 pp`** |

---

## 4. Hallazgos accionables

1. **Inestabilidad crítica de `qwen3.5:4b` en `fidelity_verify` y `regenerate_once` (`TC-D02`, `TC-D03`, `TC-A01`, `TC-E01`):**
   - Por segunda corrida consecutiva, `qwen3.5:4b` produce **`4` `rules_rag_fidelity_parse_error`** (JSON plano sin la estructura raíz de `_FidelityAuditOutput`, `extra_forbidden`) y **`5` truncaciones `done_reason='length'`**.
   - Se añade un nuevo fallo **`ERROR HTTP 400`** en Ollama `/api/chat` durante `regenerate_once` (`TC-D03`), dejando la respuesta en `temporary_unavailable`.
   - **Acción:** aumentar `num_predict` para `fidelity_verify`/generación, revisar el payload enviado a Ollama en `regenerate_once` (causa del `HTTP 400`), y comparar en la siguiente corrida contra `qwen3:4b-q4km` (o revertir temporalmente).
2. **Falso positivo persistente del enrutador CSV determinista (`TC-C01`):**
   - `"Calcula el IPB y audita un hechizo de 1 acción con M=4 y sin compensación."` sigue cayendo en `MongoCsvTool` (`llm_invoked=false`), devolviendo una lista de 6 hechizos de coste `4` en lugar de llegar al subgrafo de reglas.
   - **Acción:** excluir del atajo CSV cualquier consulta con `IPB`, `audita`, `calcula` o parámetros de fórmula (`M=`, `AC=`, `N=`).
3. **Inversión de sujetos en razonamiento de combate (`TC-B01`):**
   - En `TC-B01` el modelo conoce la regla correcta (`100` = doble ataque, `1` = *Aturdimiento por Iniciativa*), pero invierte qué le ocurre al jugador y qué al rival (`"Tú sacaste 1D100 natural"`). Es una señal típica de menor precisión en `qwen3.5:4b` con `OLLAMA_THINK: false`.
4. **Fuga de nombre de archivo interno (`TC-A01`):**
   - Aunque desapareció la fuga `Fragmento 5`, el modelo citó literalmente **`shadow_spells.csv`** en el texto al jugador. Conviene reforzar el saneamiento en post-proceso (`output_guard`) para nombres de archivo `*.csv` / `*.md`.
5. **Rechazo correcto pero sin corrección en `TC-E03`:**
   - El verificador de fidelidad cumplió su función evitando que saliera un borrador alucinado (*"La Cordura escala con INT o VOL"*, *"El Qi aumenta al matar o rematar enemigos derrotados"*), pero el reintento se truncó (`783` chars) y terminó en `no_data_cutoff`.
