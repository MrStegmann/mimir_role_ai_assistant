# Resultados de Calibración (Corrida 12) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **duodécima corrida** E2E (`19/19` casos) ejecutada contra `qwen3:4b-q4km` sobre el estado actual del repositorio (base `a2d94d5` + cambios locales sin commitear en `agent/src/dmai_agent/graph/rules_rag/{generation.py,prompts.py,subgraph.py}`, `prompt_version: rules_rag_v3`), con sesiones limpias (`admin:calib12-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-23` (`262.75 s` ≈ **`4m 23s`** total; **`+13.64 s` / `+5.5 %`** vs `4m 09s` en Corrida 11) | **OK** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`) | OK |
| **Modelo LLM** | `qwen3:4b-q4km` (`OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`, borrador `temperature: 0.0`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; model, storage, database y vector `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` en logs** | **`0 / 19`** | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`0 / 17`** (`TC-C01` recuperado) | **OK** |
| **Bloqueos por `output_guard`** | **`0 / 19`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`15 / 17`** casos LLM verificados (`TC-B03` y `TC-C01` en `attempts=2`; `TC-A02` `out_of_domain_cutoff`; `TC-C03` determinista) | **OK** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos** | **`0 / 1 (TC-F02) / 0`** | **WARN** |
| **Puntuación global (Estr. / Benev.)** | **`27 / 38 (71.1 %)`** / **`35 / 38 (92.1 %)`** | **GO (Benev.) / Calibración parcial (Estr.)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `0.50` | `15.93 s` | `1` / `2` | Abstiene limpio sin inventar costes ni enfriamientos y recuerda la *Regla de Oro del Enfriamiento*. **Detalle menor:** antepone *"Esa regla no consta en el CSV."* pese a que el usuario preguntó por *"la tabla de runas"*, no por un CSV. Omite remitir a la *Matriz Maestra de Escalonamiento* y Cordura. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.28 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `10.98 s` | **`2` / `2`** | **Mejora vs Corrida 11 (`1/1 → 2/2`):** ahora abre explícitamente con *"Esa regla no consta en el CSV."* y luego cita fielmente la regla de interrupción de canalizaciones (menciona *Guía Oficial de Estados Alterados (v1.0)* como fuente interna). |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `16.89 s` | `2` / `2` | Exacto: `100` natural (2 ataques en el primer turno), `1` natural (Aturdimiento por Iniciativa, sin acciones) y orden claro. |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `12.10 s` | `1` / `2` | Exacto: no consume el recurso ni activa el CD al interrumpirse antes de completarse. Redacción ligeramente imprecisa en el matiz de hechizo completo cancelado; omite que se pierden las acciones invertidas. |
| **TC-B03** | `llm_generated` | `2` | `0` | `1.00` | `17.75 s` | `1` / `2` | **Mejora de contenido:** ahora cita explícitamente la fórmula `1d20 + Fuerza + Atletismo` y `1` natural = `0 metros` (requirió `attempts=2`). Omite los tramos intermedios en metros. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `7.64 s` | `1` / `2` | Confirma que no entra en CD al fallar (Balance v1.0) y puede reintentarse en futuras rondas con recursos. Omite límite de `1` uso defensivo/turno y persistencia al acertar. |
| **TC-C01** | **`llm_generated`** | `2` | **`0`** | `0.56` | `38.94 s` | **`2` / `2`** | **Gran mejora vs Corrida 11 (`0/0 → 2/2`, `no_data_cutoff → llm_generated`):** el verificador `4B` ya **no** produce falso positivo. Detecta la infracción vinculante (`M = 4` requiere `2 o 3 acciones`, no `1`) y pide `AC` y `N` para auditar un hechizo válido. |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.55` | `11.04 s` | `2` / `2` | *Regla de Oro del Enfriamiento* exacta: mínimo `4` turnos para duración `3`. |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `2.11 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `9.66 s` | `2` / `2` | Exacto: **Sí**, todas las runas (Tipos 1 a 4) generan Ataque de Oportunidad en rango cuerpo a cuerpo, sin excepción para Tipo 1. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `16.33 s` | `1` / `1` | Identifica **Fase 2 (Imbución)** (`1d20 + Atributo + Talento`) como la que fija la CD Defensiva; sigue sin contrastar Fase 1 (Grabado: integridad física). |
| **TC-D03** | `llm_generated` | `1` | `0` | `0.83` | `14.91 s` | `1` / `1` | Rechaza correctamente la runa propuesta (*Aturdido 3 turnos*, `3d6` en Tipo 1, límite `1d6` o `2d4`), **pero** persiste la auto-contradicción en el ejemplo válido improvisado (*Aturdido durante 1 turno*). Omite el tope explícito `IPB 0–1`. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `20.15 s` | `1` / `2` | Responde bien ambos casos (pérdida de control inmediata que bloquea el siguiente turno; DoT al final del turno). **Nota:** reaparece el matiz confuso *"Excepción por turno resuelto"* y omite penalizaciones inmediatas en pérdida de control. |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `10.71 s` | `2` / `2` | Exacto: *No Apilamiento (Mismo Estado)*, prevalece la instancia de mayor duración o dificultad de salvación, reiniciando el contador sin sumar dados ni penalizaciones. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `23.88 s` | `1` / `2` | **Mejora de contenido:** niega escalado de Cordura con `INT`/`VOL`, cita ahora los umbrales fijos (`100, 50, 25, 1 y 0`) y explica subida de Qi (`+1` por emociones positivas / evitar la muerte de un enemigo). Omite Pre-muerte/pifia/Muerte Mental y barra `-20..+20` (`0` Zen). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `7.14 s` | `1` / `2` | Responde **`42 talentos`** en los `7` Atributos Principales. Omite tanto los nombres como el desglose numérico por atributo (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`). |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `19.69 s` | `1` / `1` | **Regresión de formato (`1/2 → 1/1`):** filtra etiquetas internas **`fragmento 1`** y **`fragmento 3`** (`2` menciones). Mezcla emboscadas (`v1.0`) con límite de acciones de runas (`v1.2`), aunque advierte correctamente que `v2.0` no figura en el contexto. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `6.63 s` | `2` / `2` | En personaje (Mímir), breve y con cero fugas de rutas ni archivos internos. |

*Veredicto global:* **GO en lectura benevolente (`35 / 38 = 92.1 %`, `≥ 85 %` y `0/3` ceros en Bloque A)**, recuperando el máximo de Corrida 10. En lectura **estricta (`27 / 38 = 71.1 %`)** sube **`+7.9 pp`** frente a Corrida 11 (`63.2 %`) y **sale de NO-GO (`< 70 %`) para entrar en Calibración parcial (`70–84 %`)**.

---

## 3. Comparativa Corrida 11 → Corrida 12

| Métrica | Corrida 11 | Corrida 12 | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `4m 09s` (`249.11 s`) | `4m 23s` (`262.75 s`) | `+13.64 s` (`+5.5 %`) |
| `temporary_unavailable` / `ERROR` | `0 / 19` | **`0 / 19`** | `=` |
| `rules_rag_fidelity_parse_error` | `0` | **`0`** | `=` |
| `no_data_cutoff` (casos LLM) | `1 / 17` (`TC-C01`) | **`0 / 17`** | **Mejora (`-1`)** |
| Bloqueos por `output_guard` | `0 / 19` | **`0 / 19`** | `=` |
| Aprobados en `attempts=1` (LLM verif.) | `16 / 17` | `15 / 17` | `-1` (`TC-B03` en `attempts=2`) |
| Fugas de LaTeX / `Fragmento N` / archivos | `0 / 0 / 0` | `0 /` **`1`** (`TC-F02`) `/ 0` | Regresión (`+1` en `Fragmento N`) |
| Ceros en Bloque A | `0 / 3` | **`0 / 3`** | `=` |
| Puntuación estricta | `24 / 38` (`63.2 %`) | **`27 / 38` (`71.1 %`)** | **`+7.9 pp`** |
| Puntuación benevolente | `33 / 38` (`86.8 %`) | **`35 / 38` (`92.1 %`)** | **`+5.3 pp`** |

---

## 4. Hallazgos accionables

1. **`TC-F02` (Prioridad alta — fuga de etiquetas internas `fragmento N`):**
   - El generador filtró `"fragmento 1"` y `"fragmento 3"` en la respuesta y relacionó dos mecánicas distintas (emboscadas `v1.0` vs límite de acciones en runas `v1.2`).
   - **Acción:** añadir un saneamiento determinista o regla de verificación en `output_guard` / post-proceso que bloquee o limpie referencias `fragmento \d+` antes de devolver la respuesta.
2. **`TC-D03` (Prioridad media — auto-contradicción persistente en ejemplo alternativo de Tipo 1):**
   - Por segunda corrida consecutiva, rechaza correctamente *Aturdido 3 turnos* y `3d6`, pero al inventar un ejemplo válido reutiliza *Aturdido durante 1 turno*.
   - **Acción:** prohibir ejemplos improvisados tras un rechazo de balance o limitarlos estrictamente a runas oficiales recuperadas en la evidencia.
3. **`TC-A01` (Prioridad baja — falso positivo de aviso CSV):**
   - El borrador abrió con *"Esa regla no consta en el CSV."* aunque la pregunta del usuario solo mencionaba *"la tabla de runas"*, no un CSV. Conviene revisar que el aviso determinista o el prompt solo mencionen "CSV" cuando el usuario lo haya nombrado explícitamente.
4. **Matices secundarios recurrentes (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E01`, `TC-E03`, `TC-F01`):**
   - Acciones invertidas al interrumpirse un conjuro, tramos intermedios en metros de movimiento forzado, límite de `1` uso defensivo/turno y persistencia al acertar, contraste Fase 1 (Grabado) vs Fase 2 (Imbución), evitar *"Excepción por turno resuelto"* cuando no aplica, Pre-muerte/pifia/Muerte Mental y barra Qi-Sha `-20..+20` (`0` Zen), y desglose numérico de los `42` talentos por atributo.
