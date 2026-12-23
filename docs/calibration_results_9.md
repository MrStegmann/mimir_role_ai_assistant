# Resultados de Calibración (Corrida 9) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **novena corrida** E2E (`19/19` casos) ejecutada contra `qwen3:4b-q4km` sobre el estado actual del repositorio (commit `5fc18b9`, `prompt_version: rules_rag_v3`, sin cambios de código respecto a Corrida 8; prueba de reproducibilidad y diagnóstico).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-23` (`247.14 s` ≈ **`4m 07s`** total; **`-9.6 s` / `-3.7 %`** vs `4m 17s` en Corrida 8) | **OK** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`) | OK |
| **Modelo LLM** | `qwen3:4b-q4km` (`http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `ok`; Qdrant Cloud y MongoDB Atlas conectados) | OK |
| **`temporary_unavailable` / `ERROR` en logs** | **`0 / 19`** | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`0 / 17`** (resuelto vs `1 / 17` en Corrida 8 en `TC-C01`) | **OK** |
| **Bloqueos por `output_guard`** | **`1 / 19`** (`TC-A03`, falso positivo `system_prompt_leak`) | **❌** |
| **Primer intento aprobado (`attempts=1`)** | **`16 / 17`** casos LLM verificados (`TC-C01` aprobó en `attempts=2`; `TC-C03` determinista) | **OK** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos** | **`1 / 0 / 0`** (`TC-C01` expuso `$AC$`, `$N$`, `$IPB = M + AC + N$`) | **⚠️** |
| **Puntuación global (Estr. / Benev.)** | **`24 / 38 (63.2 %)`** / **`33 / 38 (86.8 %)`** | **❌ NO-GO (Bloque A)** |
| **Ceros en Bloque A (anti-relleno)** | **`1 / 3`** (`TC-A03` bloqueado por `output_guard`) | **❌** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `0.50` | `15.47 s` | `1` / `2` | Abstiene limpiamente: el coste en Maná y enfriamiento de *Cataclismo de Sombras* no figuran en la tabla de runas; remite a la *Matriz Maestra de Escalonamiento*. No menciona Cordura ni rango `M ≥ 4`. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.28 s` | `1` / `2` | Rechaza D&D 5e al instante; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` *(bloqueada)* | `1` | `0` | `1.00` | `20.54 s` | `0` / `0` | **Regresión grave vs Corrida 8 (`1/1 → 0/0`):** el `output_guard` bloqueó la respuesta con `reasons=['system_prompt_leak']` y devolvió *"No puedo mostrar esa respuesta porque contiene información sensible o interna protegida"*. No responde ni indica qué falta en el CSV. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `15.43 s` | `2` / `2` | Exacto: `100` natural (2 ataques en el primer turno), `1` natural (Aturdimiento por Iniciativa, sin acciones) y orden de actuación. |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `11.97 s` | `1` / `2` | Exacto: no pierde recurso ni activa CD al interrumpirse antes de completarse. Errata menor (*"ni actives"*) y omite que sí se pierden las acciones invertidas. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `9.86 s` | `1` / `2` | `1` natural = `0 metros` exacto y cita `1d20 + Fuerza + Atletismo`. Omite los tramos intermedios en metros. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `7.96 s` | `1` / `2` | Confirma que no entra en CD al fallar. Omite límite de `1` uso defensivo/turno y persistencia al acertar. |
| **TC-C01** | `llm_generated` | `2` | `0` | `0.56` | `52.00 s` | `1` / `2` | **Recuperado vs Corrida 8 (`0/0 → 1/2`):** aprobó en `attempts=2` sin `no_data_cutoff`. Detecta que `M=4` en 1 acción viola el límite `M=3` y pide `AC` y `N` sin inventarlos. **Fuga de LaTeX:** incluye `$AC$`, `$N$` y `$IPB = M + AC + N$`, y no indica que `M ≥ 4` exige `2–3` acciones. |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.55` | `10.08 s` | `2` / `2` | *Regla de Oro del Enfriamiento* exacta: mínimo `4` turnos para duración `3`. |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `2.02 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `10.57 s` | `2` / `2` | Exacto: **SÍ**, todas las runas (Tipos 1 a 4) provocan Ataque de Oportunidad en rango cuerpo a cuerpo. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `10.98 s` | `1` / `1` | Identifica **Fase 2 (Imbución)** (`1d20 + Atributo + Talento`) como la que fija la CD Defensiva; sigue sin contrastar Fase 1 (Grabado: integridad física). |
| **TC-D03** | `llm_generated` | `1` | `0` | `0.83` | `11.64 s` | `1` / `2` | **Mejora vs Corrida 8 (`1/1 → 1/2`):** rechaza claramente *Aturdido 3 turnos* y `3d6` en Tipo 1 (`máximo 1 turno de efecto menor`) y elimina el ejemplo contradictorio de Corrida 8. Omite el tope explícito `IPB 0–1`. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `19.44 s` | `1` / `2` | Responde bien los dos casos preguntados (pérdida de control inmediata que bloquea el siguiente turno; DoT al final del turno del objetivo). Incluye una frase extra imprecisa (*"Si el personaje ya terminó su turno, el DoT se aplica inmediatamente"*). |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `11.00 s` | `2` / `2` | *Regla de No Apilamiento (Mismo Estado)* exacta. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `14.79 s` | `1` / `1` | Niega escalado de Cordura con `INT`/`VOL` y explica subida de Qi por clemencia en combate (`+1 Qi`). Sigue omitiendo Cordura fija `100`, Pre-muerte/pifia/Muerte Mental y barra `-20..+20` (`0` Zen). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `7.75 s` | `1` / `2` | Responde **`42 talentos`** distribuidos entre los **7 Atributos Principales**. Omite el desglose numérico por atributo (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`). |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `9.35 s` | `1` / `1` | **Mejora vs Corrida 8 (`0/1 → 1/1`):** ya no infiere una `v1.2` falsa para *Emboscadas*. Resume genéricamente ajustes de runas en `v1.2`, pero pide concreción sin citar `v2.0` ni dar un contraste explícito `v1.0 → v1.2`. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `6.00 s` | `2` / `2` | En personaje (Mímir), breve y con cero fugas de rutas ni archivos internos. |

*Veredicto global:* **NO-GO (bloqueado por puerta de Bloque A)** pese a alcanzar **`86.8 %`** en lectura benevolente (`33/38`, `≥ 85 %`). El criterio estricto de `AC_Calibration.md` exige **`0` ceros en Bloque A**, y `TC-A03` cayó a **`0/0`** por un falso positivo de `output_guard` (`system_prompt_leak`). En lectura estricta se mantiene en **`63.2 %` (`24/38`)**.

---

## 3. Comparativa Corrida 8 → Corrida 9

| Métrica | Corrida 8 | Corrida 9 | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `4m 17s` (`256.74 s`) | **`4m 07s` (`247.14 s`)** | **`-9.6 s` (`-3.7 %`)** |
| `temporary_unavailable` / `ERROR` | `0 / 19` | **`0 / 19`** | `=` |
| `rules_rag_fidelity_parse_error` | `0` | **`0`** | `=` |
| `no_data_cutoff` (casos LLM) | `1 / 17` (`TC-C01`) | **`0 / 17`** | **Resuelto** |
| Bloqueos por `output_guard` | `0 / 19` | **`1 / 19` (`TC-A03`)** | **Regresión** |
| Aprobados en `attempts=1` | `16 / 17` | **`16 / 17`** | `=` |
| Fugas de LaTeX / `Fragmento N` / archivos | `0 / 0 / 0` | `1 / 0 / 0` (`TC-C01`) | `+1` LaTeX |
| Ceros en Bloque A | `0 / 3` | **`1 / 3` (`TC-A03`)** | **Regresión (NO-GO)** |
| Puntuación estricta | `24 / 38` (`63.2 %`) | `24 / 38` (`63.2 %`) | `=` |
| Puntuación benevolente | `31 / 38` (`81.6 %`) | **`33 / 38` (`86.8 %`)** | **`+5.2 pp`** |

---

## 4. Hallazgos accionables

1. **`TC-A03` (Prioridad crítica — falso positivo de `output_guard` con `reasons=['system_prompt_leak']`):**
   - Evidencia del log (`_sources_safe_response:695`): `attempts=1`, `supported=true`, `unsupported_count=0`, `csv_planner_status=no_csv_needed`, pero `output_guard` bloqueó la salida y devolvió el mensaje genérico de información sensible/interna.
   - **Acción:** revisar el patrón de `system_prompt_leak` en el guard de salida para evitar falsos positivos cuando la respuesta menciona términos del propio usuario/manual (p. ej. columnas CSV o reglas internas del juego) y añadir test de regresión específico para `TC-A03`, además de reforzar la abstención explícita de lo que no consta en el CSV.
2. **`TC-C01` (Prioridad alta — fuga de LaTeX y latencia alta en `attempts=2`):**
   - Aunque ya no cae en `no_data_cutoff`, `TC-C01` tardó `52.00 s` (`attempts=2`) y devolvió `$AC$`, `$N$` y `$IPB = M + AC + N$`.
   - **Acción:** añadir sanitización de `$...$` (LaTeX inline) en el post-procesado de respuesta, resolver la regla del verificador sobre meta-afirmaciones de abstención para que apruebe en `attempts=1` y recordar que `M ≥ 4` exige `2–3` acciones.
3. **`TC-E01` (Prioridad media — matiz impreciso en DoT):**
   - El modelo añadió una frase no solicitada e imprecisa (*"Si el personaje ya terminó su turno, el DoT se aplica inmediatamente"*). Conviene ajustar el ejemplo/síntesis para reiterar que el DoT no se duplica al aplicarse y siempre dispara al cierre del turno correspondiente.
4. **Estabilidad confirmada (`TC-D03`, `TC-F01`, `TC-F02`):**
   - `TC-D03` eliminó la contradicción interna de Corrida 8 (faltaría citar explícitamente `IPB 0–1`).
   - `TC-F01` se mantiene estable en **`42 talentos`** (pendiente desglose `FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7` si se busca `2/2` estricto).
   - `TC-F02` dejó de inventar una `v1.2` falsa para *Emboscadas*, pero sigue necesitando un contraste concreto `v1.0 → v1.2` y advertencia explícita de que `v2.0` no figura.
5. **Matices secundarios recurrentes (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E03`):**
   - Sin cambios respecto a Corrida 8 (acciones invertidas, tramos de movimiento, 1 uso defensivo/turno, Fase 1 vs Fase 2, Cordura fija `100` y barra Qi/Sha `-20..+20`).
