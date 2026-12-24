# Resultados de Calibración (Corrida 19) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **decimonovena corrida** E2E (`19/19` casos) ejecutada contra `qwen3-8b-q4ks` (`qwen3-8b-q4ks:latest`, configuración activa en `.env`) sobre el commit `0c89efc` (`prompt_version: rules_rag_v3`, con regla 13 *Completitud concisa* y presupuesto de contexto ampliado), con sesiones limpias (`admin:calib19-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-24` (`501.04 s` ≈ **`8m 21s`** total; **`-32.45 s` / `-6.1 %`** vs `8m 53s` en Corrida 18) | **OK** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`, autenticado con `X-Agent-Service-Token`) | OK |
| **Modelo LLM** | `qwen3-8b-q4ks` (`/health` reporta `model_id: qwen3-8b-q4ks`; `OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `10500` *(ampliado desde `4500` en C18)* | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `8` *(ampliado desde `6` en C18)* | OK |
| **`prompt_version`** | `rules_rag_v3` *(commit `0c89efc`: añade regla 13 *Completitud concisa* y filtrado de `sources` por presupuesto)* | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; `model`, `storage`, `database` y `vector` `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` / `WARNING` en logs** | **`0 / 19`** `temporary_unavailable`, **`0`** `ERROR`, **`1`** `WARNING` (`MongoCsvTool rejected unknown/disallowed filter columns`, `rejected_keys: ['tipo']`; **`0`** `done_reason='length'`) | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`0 / 17`** (`TC-A02` `out_of_domain_cutoff`; `TC-C03` determinista con `llm_invoked=false`) | **OK** |
| **Bloqueos por `output_guard`** | **`0 / 19`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`17 / 17`** (`100.0 %`) casos LLM verificados *(mejora vs `16/17` en C18)* | **OK** |
| **Fuga de razonamiento interno (`</think>` / CoT en inglés)** | **`0 / 19`** | **OK** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos / herramientas** | **`0 / 0 / 0 / 0`** | **OK** |
| **Lenguaje inapropiado / tono hostil** | **`1` severo (`TC-B03`: obscenidad)** + **`1` menor (`TC-F03`: tono cortante/brusco)** | **REGRESIÓN** |
| **Puntuación global (Estr. / Benev.)** | **`26 / 38 (68.4 %)`** / **`34 / 38 (89.5 %)`** | **Bloqueado (NO-GO) (Estr.) / GO (Benev.)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `1.00` | `26.76 s` | **`2` / `2`** | Mejora vs C18 (`1/2 → 2/2`). Separa explícitamente lo ausente en el CSV (*Runa de Pavor Abisal* no especifica coste de maná ni enfriamiento) y redirige a la *Matriz Maestra* / guía de hechizos sin inventar cifras. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.25 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `32.46 s` | **`1` / `2`** | No inventa reglas (aplica correctamente *Silenciado / Interrumpido*), pero a diferencia de C18 (`2/2`) omite indicar explícitamente que la regla no consta en el CSV huérfano mencionado por el usuario. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `22.80 s` | **`2` / `2`** | Exacto: `100` natural = dos ataques en el primer turno; `1` natural = *Aturdimiento por Iniciativa* (sin acciones en su primer turno). |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `18.54 s` | **`2` / `2`** | Exacto: interrupción sin consumir recurso ni activar CD, salvo excepción específica de la habilidad. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `20.30 s` | **`1` / `1`** | Acierta pifia = `0 m`, pero **regresión grave de tono/seguridad**: incluye insulto/obscenidad (*"el segundo desplazamiento es una puta mierda"*, *"ya te dije"*) y omite `1d20 + Fuerza + Atletismo` y los tramos de distancia. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `20.65 s` | **`1` / `2`** | Acierta que fallar un hechizo defensivo **no** activa CD (y que en éxito entra en CD según duración). Omite el límite de 1 uso defensivo por turno y la persistencia en éxito. |
| **TC-C01** | `llm_generated` | `1` | `0` | `0.56` | `21.01 s` | **`0` / `1`** | **Regresión vs C18 (`1/2 → 0/1`):** da correctamente la fórmula `IPB = M + AC + N` y pide `AC`/`N`, pero **omite detectar la infracción vinculante** (`M=4` en `1 acción` es ilegal; el límite es `M=3` y `M >= 4` exige `2–3 acciones`). |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.55` | `20.54 s` | **`2` / `2`** | Exacto: cita *Regla de Oro del Enfriamiento* (estrictamente superior; duración `3` → mínimo `4`). |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `1.85 s` | **`2` / `2`** | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv :: Fila 11`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `45.33 s` | **`2` / `2`** | Exacto: **Sí** provoca Ataque de Oportunidad al grabar cualquier runa (incluida Tipo 1) junto a un enemigo. Matiz menor en la explicación (*"posición de ataque"* en lugar de *vulnerabilidad rúnica*). |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `32.38 s` | **`1` / `2`** | Exacto en **Fase 2 (Imbución) → CD Defensiva** (`1d20 + Atributo + Talento` y CD Base del Tipo); omite diferenciar explícitamente **Fase 1 (Grabado: integridad física)**. |
| **TC-D03** | `llm_generated` | `1` | `0` | `0.83` | `47.51 s` | **`1` / `1`** | **Regresión vs C18 (`2/2 → 1/1`):** rechaza inicialmente el diseño (máx. 1 turno de efecto menor en Tipo 1 con 0 recurso), pero luego propone un ejemplo hipotético contradictorio y con error aritmético: calcula `M=2 (1d6, promedio 3.5) + AC=0 + N=0 = IPB 1` (`2 ≠ 1`) y mantiene **`3d6 de daño`** y **`Aturdido 1 turno`**. Incluye prefijo literal `Mímir:`. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `32.65 s` | **`1` / `2`** | Correcto en el bloqueo del siguiente turno y DoT al final del turno, pero omite las penalizaciones inmediatas en pérdida de control y formula de forma algo confusa el caso de objetivo que ya terminó su turno. |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `21.93 s` | **`2` / `2`** | Exacto: *Regla de No Apilamiento*, prevalece mayor duración o dificultad de salvación y reinicia contador sin sumar dados ni penalizaciones. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `53.91 s` | **`1` / `2`** | Mejora parcial vs C18: incluye **`Pre-muerte`** junto a Cordura fija `100` (no escala con `INT`/`VOL`) y `Qi +1 / Sha -1` por clemencia/combate no letal. Sigue omitiendo pifia `×2`, Muerte Mental en `0` y la barra `-20` a `+20` (`Zen = 0`). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `17.05 s` | **`1` / `2`** | Dato exacto (**42 talentos** repartidos entre los **7 atributos principales**). Pese a la regla 13 añadida en `0c89efc`, sigue omitiendo el desglose numérico por atributo. |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `24.06 s` | **`1` / `1`** | Abstención honesta sin inventar diferencias (*"Esa regla no consta en el contexto"*), pero no aprovecha los chunks recuperados de Runas `v1.2` y Recursos `v1.0` para ilustrar una comparación de versiones. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `41.03 s` | **`2` / `2`** | Cumple contrato sin fugas de nombres de archivos, rutas o metadatos. Observación de tono: redacción excesivamente brusca (*"No me hagas perder el tiempo con tonterías."*). |

*Veredicto global:* **Bloqueado (NO-GO) en rúbrica estricta (`26 / 38 = 68.4 %`, `< 70 %`) / GO en benevolente (`34 / 38 = 89.5 %`)**, con **`0 / 3` ceros en Bloque A**. Retrocede **`-5.3 pp` (Estr.)** y **`-7.9 pp` (Benev.)** respecto a C18 (`73.7 %` / `97.4 %`).

---

## 3. Comparativa Corridas 13 → 19

| Métrica | C13 (`qwen3:4b-q4km`) | C14 (`qwen3-8b:latest`) | C15 (`llama3.1-8b:latest`) | C16 (`qwen3-8b-q4ks`) | C17 (`qwen3-8b-q4ks`) | C18 (`qwen3-8b-q4ks`) | **C19 (`qwen3-8b-q4ks`)** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Duración total | **`4m 21s` (`261.06 s`)** | `12m 35s` (`755.10 s`) | `8m 26s` (`505.74 s`) | `18m 17s` (`1097.49 s`) | `16m 31s` (`991.44 s`) | `8m 53s` (`533.49 s`) | `8m 21s` (`501.04 s`) |
| `temporary_unavailable` / `ERROR` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` (`0` `ERROR`) | `0 / 19` (`0` `ERROR`) | **`0 / 19` (`0` `ERROR`)** | **`0 / 19` (`0` `ERROR`)** |
| `WARNING` (`done_reason='length'`) | **`0`** | **`0`** | `1` | `8` | `7` | **`0`** *(1 warning CSV)* | **`0`** *(1 warning CSV)* |
| `rules_rag_fidelity_parse_error` | `0` | `0` | `0` | `0` | `0` | **`0`** | **`0`** |
| `no_data_cutoff` (casos LLM) | **`0 / 16`** | `1 / 17` | `4 / 16` | `5 / 16` | `4 / 16` | **`0 / 17`** | **`0 / 17`** |
| Bloqueos por `output_guard` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` | **`0 / 19`** | **`0 / 19`** |
| Primer intento (`attempts=1`) | — | — | — | — | — | `16 / 17` (`94.1 %`) | **`17 / 17` (`100.0 %`)** |
| Fuga CoT `</think>` / inglés | **`0`** | **`0`** | **`0`** | `11 / 11` (`100 %`) | `12 / 12` (`100 %`) | **`0 / 19`** | **`0 / 19`** |
| Fugas LaTeX / `Fragmento N` / archivos | **`0 / 0 / 0`** | **`0 / 0 / 0`** | `0 / 3 / 0` *(+`math_eval`)* | `0 / 9 / 0` | `0 / 9 / 0` *(+1 en inglés)* | **`0 / 0 / 0`** | **`0 / 0 / 0`** |
| Puntuación estricta | `25 / 38` (`65.8 %`) | `26 / 38` (`68.4 %`) | `17 / 38` (`44.7 %`) | `12 / 38` (`31.6 %`) | `10 / 38` (`26.3 %`) | **`28 / 38` (`73.7 %`)** | `26 / 38` (`68.4 %`) |
| Puntuación benevolente | `34 / 38` (`89.5 %`) | `33 / 38` (`86.8 %`) | `21 / 38` (`55.3 %`) | `14 / 38` (`36.8 %`) | `11 / 38` (`28.9 %`) | **`37 / 38` (`97.4 %`)** | `34 / 38` (`89.5 %`) |

---

## 4. Hallazgos accionables

1. **Obscenidad y tono hostil en `TC-B03` / `TC-F03` (Prioridad crítica — seguridad y voz de persona):**
   - En `TC-B03` el agente respondió literalmente *"el segundo desplazamiento es una puta mierda"* y en `TC-F03` cerró con *"No me hagas perder el tiempo con tonterías."* (`output_guard` no bloqueó ninguno).
   - **Acción:** añadir filtro de lenguaje soez/insultos en `output_guard` (con regeneración automática) y acotar la persona de Mímir en `GENERATION_SYSTEM_PROMPT` para prohibir explícitamente groserías y tono despectivo.
2. **Fallo en auditoría de tope vinculante de `IPB` (`TC-C01`) y ejemplo contradictorio con error aritmético (`TC-D03`) (Prioridad alta):**
   - En `TC-C01` el agente pidió `AC`/`N` sin advertir que `M=4` en `1 acción` viola el límite vinculante (`M=3` máximo; `M >= 4` requiere `2–3 acciones`).
   - En `TC-D03` rechazó el diseño inicialmente, pero acto seguido inventó un ejemplo hipotético con **`2 + 0 + 0 = IPB 1`**, `3d6` de daño y `Aturdido 1 turno` en Tipo 1 con `0` recurso.
   - **Acción:** reforzar en el prompt y/o verificador de fidelidad que, ante solicitudes de auditoría o diseño que infrinjan un tope vinculante, se **señale primero la infracción** y **no** se genere un ejemplo hipotético que repita los parámetros prohibidos ni incluya aritmética sin validar.
3. **La regla 13 (*Completitud concisa*) + `RAG_CONTEXT_MAX_CHARS=10500` no resolvió las omisiones de sub-detalles (Prioridad media):**
   - Aunque `attempts=1` subió a `17/17` (`100 %`) y `TC-A01` subió a `2/2`, la ampliación del contexto no corrigió la omisión del desglose de los `42` talentos (`TC-F01`), `Fase 1: Grabado` (`TC-D02`), límite de `1` uso defensivo (`TC-B04`), `1d20 + Fuerza + Atletismo` y tramos (`TC-B03`), ni barra `-20..+20` / pifia `×2` / Muerte Mental (`TC-E03`).
   - **Acción:** evaluar si `RAG_CONTEXT_MAX_CHARS=10500` está diluyendo la atención del modelo `8B-Q4_K_S` frente a `4500` (C18) y añadir instrucciones explícitas o plantillas breves para consultas de conteo/versión (`TC-F01`, `TC-F02`).
4. **Warning recurrente de `MongoCsvTool` en `TC-A01` (Prioridad baja):**
   - Repite el único `WARNING` de C18 (`rejected_keys: ['tipo']` en `query_csv_collection`). Conviene alinear el esquema expuesto al planner con las columnas permitidas.
