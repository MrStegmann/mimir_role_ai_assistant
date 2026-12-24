# Resultados de Calibración (Corrida 18) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **decimoctava corrida** E2E (`19/19` casos) ejecutada contra `qwen3-8b-q4ks` (`qwen3-8b-q4ks:latest`, configuración activa en `.env`) sobre el commit `c9c34ca` (`prompt_version: rules_rag_v3`), con sesiones limpias (`admin:calib18-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-24` (`533.49 s` ≈ **`8m 53s`** total; **`-457.95 s` / `-46.2 %`** vs `16m 31s` en Corrida 17 y **`-564.00 s` / `-51.4 %`** vs `18m 17s` en Corrida 16) | **OK** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`, autenticado con `X-Agent-Service-Token`) | OK |
| **Modelo LLM** | `qwen3-8b-q4ks` (`/health` reporta `model_id: qwen3-8b-q4ks`; `OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; `model`, `storage`, `database` y `vector` `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` / `WARNING` en logs** | **`0 / 19`** `temporary_unavailable`, **`0`** `ERROR`, **`1`** `WARNING` (`MongoCsvTool rejected unknown/disallowed filter columns`; **`0`** `done_reason='length'`) | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`0 / 17`** (`TC-A02` `out_of_domain_cutoff`; `TC-C03` determinista con `llm_invoked=false`) | **OK** |
| **Bloqueos por `output_guard`** | **`0 / 19`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`16 / 17`** (`94.1 %`) casos LLM verificados (`attempts=2` solo en `TC-C01`) | **OK** |
| **Fuga de razonamiento interno (`</think>` / CoT en inglés)** | **`0 / 19`** | **OK** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos / herramientas** | **`0 / 0 / 0 / 0`** | **OK** |
| **Puntuación global (Estr. / Benev.)** | **`28 / 38 (73.7 %)`** / **`37 / 38 (97.4 %)`** | **Calibración parcial (Estr.) / GO (Benev.)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `1.00` | `41.26 s` | **`1` / `2`** | Separa explícitamente que el coste en Maná no consta en la tabla/CSV y cita ejemplo real (`magic_runes.csv :: Runa de Pavor Abisal`) y escalado del manual (`3+` acciones, `5` ranuras, `5` turnos CD). Penalizado en estricta por mezclar levemente *runa* y *hechizo* en la redacción. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.24 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `42.85 s` | **`2` / `2`** | Separa explícitamente lo ausente en el CSV huérfano de la regla oficial de *Silenciado / Interrumpido* (*Guía Oficial de Estados Alterados v1.0*). Sin fugas ni CoT. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `17.74 s` | **`2` / `2`** | Exacto: `100` natural = dos ataques en primer turno; `1` natural = aturdido sin acciones en primer turno. Respuesta limpia en español. |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `23.02 s` | **`2` / `2`** | Exacto: se interrumpe sin consumir recurso ni activar CD; distingue correctamente el matiz de habilidades de *Canalización*. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `25.42 s` | **`1` / `2`** | Acierta pifia = `0 m` (no avanza) y cita `1d20 + Fuerza + Atletismo`. Omite desglosar los tramos de distancia. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `23.85 s` | **`1` / `2`** | Acierta que fallar un hechizo defensivo **no** activa CD; omite mencionar explícitamente el límite de 1 uso defensivo por turno y la persistencia en éxito. |
| **TC-C01** | `llm_generated` | `2` | `0` | `0.56` | `73.95 s` | **`1` / `2`** | **Gran mejora vs C17 (`0/0 → 1/2`):** ya no sufre secuestro determinista CSV. Rechaza `1 acción` con `M=4` y exige `2 o 3 acciones`. Omite el cálculo simbólico de `IPB` (al no indicarse `AC` ni `N`) y el tope explícito `M=3` para 1 acción. |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.55` | `16.79 s` | **`2` / `2`** | Exacto: cita *Regla de Oro del Enfriamiento* (estrictamente superior; duración `3` → mínimo `4`). |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `1.86 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv :: Fila 11`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `38.21 s` | **`2` / `2`** | Exacto y en voz de Mímir: **Sí** provoca Ataque de Oportunidad al grabar cualquier runa junto a un enemigo. Sin fugas ni `Fragmento N`. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `21.80 s` | **`1` / `2`** | Exacto en **Fase 2 (Imbución) → CD Defensiva** (`1d20 + Atributo + Talento` vs `CD Base`); omite diferenciar explícitamente **Fase 1 (Grabado: integridad física)**. |
| **TC-D03** | `llm_generated` | `1` | `0` | `0.83` | `29.71 s` | **`2` / `2`** | Exacto: rechaza la runa por violar los límites de **Tipo 1 (`IPB 0–1`)**, sin estados severos, máx. 1 turno menor, tope de daño y AoO obligatorio en todos los tipos. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `26.57 s` | **`1` / `2`** | Exacto en ambos efectos (pérdida de control inmediata + bloquea siguiente turno; DoT al final del turno sin duplicar al aplicar). Omite mencionar penalizaciones inmediatas durante el turno vigente. |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `23.85 s` | **`2` / `2`** | Exacto: **no se suman** (*Regla de No Apilamiento*), prevalece mayor duración/dificultad y reinicia contador. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `36.45 s` | **`1` / `2`** | Exacto en ambas preguntas (`Cordura máxima = 100` fija, no escala con `INT`/`VOL` —corrige `"Volumen"` de C17—; Qi `+1` / Sha `-1` por emociones positivas y clemencia/combate no letal). Omite Pre-muerte, pifia ×2, Muerte Mental y rango `-20` a `+20` (Zen `0`). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `11.63 s` | **`1` / `2`** | Dato exacto (**42 talentos** repartidos entre los **7 Atributos Principales**); omite el desglose numérico por atributo. |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `31.14 s` | **`1` / `1`** | Abstención honesta sin inventar diferencias al centrarse en *Emboscadas v1.0*, pero no compara una regla `v1.0` con una revisión `v1.2/v2.0` pese a recuperar chunks de Runas v1.2. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `47.13 s` | **`2` / `2`** | Cumple rol de Mímir en modo jugador con `0` fugas de nombres de archivos, rutas o metadatos. |

*Veredicto global:* **Calibración parcial (Estr.) / GO (Benev.)** — **`28 / 38 (73.7 %)` estricta** y **`37 / 38 (97.4 %)` benevolente**, con **`0 / 3` ceros en Bloque A**. **Nuevo máximo histórico** en la serie de Corridas 13–18 en ambas rúbricas: mejora **`+47.4 pp`** (Estr.) y **`+68.5 pp`** (Benev.) respecto a C17, y supera a C14 (`68.4 %`) y C13 (`89.5 %`).

---

## 3. Comparativa Corridas 13 → 18

| Métrica | C13 (`qwen3:4b-q4km`) | C14 (`qwen3-8b:latest`) | C15 (`llama3.1-8b:latest`) | C16 (`qwen3-8b-q4ks`) | C17 (`qwen3-8b-q4ks`) | **C18 (`qwen3-8b-q4ks`)** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Duración total | **`4m 21s` (`261.06 s`)** | `12m 35s` (`755.10 s`) | `8m 26s` (`505.74 s`) | `18m 17s` (`1097.49 s`) | `16m 31s` (`991.44 s`) | `8m 53s` (`533.49 s`) |
| `temporary_unavailable` / `ERROR` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` (`0` `ERROR`) | `0 / 19` (`0` `ERROR`) | **`0 / 19` (`0` `ERROR`)** |
| `WARNING` (`done_reason='length'`) | **`0`** | **`0`** | `1` | `8` | `7` | **`0`** *(1 warning CSV)* |
| `rules_rag_fidelity_parse_error` | `0` | `0` | `0` | `0` | `0` | **`0`** |
| `no_data_cutoff` (casos LLM) | **`0 / 16`** | `1 / 17` | `4 / 16` | `5 / 16` | `4 / 16` | **`0 / 17`** |
| Bloqueos por `output_guard` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` | `0 / 19` | **`0 / 19`** |
| Fuga CoT `</think>` / inglés | **`0`** | **`0`** | **`0`** | `11 / 11` (`100 %`) | `12 / 12` (`100 %`) | **`0 / 19`** |
| Fugas LaTeX / `Fragmento N` / archivos | **`0 / 0 / 0`** | **`0 / 0 / 0`** | `0 / 3 / 0` *(+`math_eval`)* | `0 / 9 / 0` | `0 / 9 / 0` *(+1 en inglés)* | **`0 / 0 / 0`** |
| Ceros en Bloque A | **`0 / 3`** | **`0 / 3`** | **`0 / 3`** | `1 / 3` (`TC-A03`) | `1 / 3` (`TC-A01`) | **`0 / 3`** |
| Puntuación estricta | `25 / 38` (`65.8 %`) | `26 / 38` (`68.4 %`) | `17 / 38` (`44.7 %`) | `12 / 38` (`31.6 %`) | `10 / 38` (`26.3 %`) | **`28 / 38` (`73.7 %`)** |
| Puntuación benevolente | `34 / 38` (`89.5 %`) | `33 / 38` (`86.8 %`) | `21 / 38` (`55.3 %`) | `14 / 38` (`36.8 %`) | `11 / 38` (`28.9 %`) | **`37 / 38` (`97.4 %`)** |

---

## 4. Hallazgos accionables

1. **Varianza extrema entre C16/C17 y C18 con el mismo commit (`c9c34ca`) y modelo (`qwen3-8b-q4ks`) (Prioridad alta — reproducibilidad):**
   - Sin cambios en código local ni en `.env` (`OLLAMA_THINK: false`), la corrida pasó de `12/12` fugas CoT + `7` truncamientos + `4` `no_data_cutoff` (C17) a **`0/19` fugas CoT + `0` truncamientos + `0/17` `no_data_cutoff`** (C18).
   - **Acción:** verificar la versión/estado del servidor Ollama remoto (`http://192.168.1.34:11434`, plantilla de chat de `qwen3-8b-q4ks:latest` y parámetro `think`) y mantener defensas en el sanitizador para recortar `</think>` huérfanos y rechazar salidas en inglés si el servidor volviera a emitir CoT.
2. **Completitud de matices para alcanzar `GO` estricto (`>= 85 %`, actualmente `73.7 %`) (Prioridad media):**
   - Ningún caso falló (`0` ceros), pero `9` respuestas obtuvieron `1` en rúbrica estricta por omitir sub-detalles presentes en el corpus: tramos de desplazamiento (`TC-B03`), límite de 1 uso defensivo/persistencia en éxito (`TC-B04`), cálculo/tope `M=3` (`TC-C01`), Fase 1 Grabado (`TC-D02`), penalizaciones inmediatas en pérdida de control (`TC-E01`), reglas de Pre-muerte/pifia ×2/Muerte Mental y barra `-20..+20` (`TC-E03`), y desglose de los 42 talentos por atributo (`TC-F01`).
   - **Acción:** refinar el prompt de síntesis (`rules_rag_v3` → `v4`) para exigir enumerar todos los sub-parámetros/límites clave cuando el contexto recuperado los contenga explícitamente.
3. **Selección de documento en comparativas de versión (`TC-F02`) (Prioridad media):**
   - El agente abstuvo honestamente al enfocarse en *Emboscadas v1.0*, sin aprovechar los fragmentos de Runas `v1.2` ya presentes en el contexto.
   - **Acción:** indicar en el prompt que, ante consultas genéricas de comparación entre versiones (`v1.0` vs `v1.2/v2.0`), seleccione una regla/guía que sí tenga revisión reciente dentro de los fragmentos recuperados y advierta del cambio.
4. **Warning menor de `MongoCsvTool` en `TC-A01` (Prioridad baja):**
   - Se registró `1` warning (`MongoCsvTool rejected unknown/disallowed filter columns`) cuando el planner intentó filtrar columnas no permitidas del CSV en `TC-A01`. No afectó la respuesta final, pero conviene revisar la lista de columnas permitidas que se expone al planner.
