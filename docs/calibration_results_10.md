# Resultados de Calibración (Corrida 10) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **décima corrida** E2E (`19/19` casos) ejecutada contra `qwen3:4b-q4km` sobre el estado actual del repositorio (commit `a2d94d5`, con los fixes de `eb36767` en `output_guard.py`, `_strip_latex_math` y `rules_rag/prompts.py`; `prompt_version: rules_rag_v3`).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-23` (`234.22 s` ≈ **`3m 54s`** total; **`-12.92 s` / `-5.2 %`** vs `4m 07s` en Corrida 9) | **OK** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`) | OK |
| **Modelo LLM** | `qwen3:4b-q4km` (`OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `ok`; Qdrant Cloud y MongoDB Atlas conectados) | OK |
| **`temporary_unavailable` / `ERROR` en logs** | **`0 / 19`** | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`0 / 17`** | **OK** |
| **Bloqueos por `output_guard`** | **`0 / 19`** (resuelto vs `1 / 19` en Corrida 9 en `TC-A03`) | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`16 / 17`** casos LLM verificados (`TC-C01` bajó a `attempts=1`; `TC-E02` subió a `attempts=2`; `TC-C03` determinista) | **OK** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos** | **`0 / 0 / 0`** (resuelto vs `1` fuga LaTeX en Corrida 9 en `TC-C01`) | **OK** |
| **Puntuación global (Estr. / Benev.)** | **`23 / 38 (60.5 %)`** / **`35 / 38 (92.1 %)`** | **GO (Benev.) / NO-GO (Estr.)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** (resuelto vs `1 / 3` en Corrida 9) | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `0.50` | `12.65 s` | `1` / `2` | Abstiene limpio sin inventar costes ni enfriamientos (*"No consta en el contexto. Esa regla no consta en el CSV."*). Demasiado escueta: omite remitir a la *Matriz Maestra de Escalonamiento* y mencionar Cordura. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.27 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `12.79 s` | `1` / `1` | **Recuperado vs Corrida 9 (`0/0 → 1/1`):** cero bloqueo de `output_guard` (`system_prompt_leak`). Cita fielmente la regla de interrupción de canalizaciones del manual, sin inventar datos; pero **no indica explícitamente qué falta en el CSV**. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `17.36 s` | `2` / `2` | Exacto: `100` natural (2 ataques en el primer turno), `1` natural (Aturdimiento por Iniciativa, sin acciones) y orden de actuación. |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `11.63 s` | `1` / `2` | Exacto: no pierde recurso ni activa CD al interrumpirse antes de completarse. Omite que sí se pierden las acciones invertidas. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `10.91 s` | `1` / `2` | `1` natural = `0 metros` exacto y cita `1d20 + Fuerza + Atletismo`. Omite los tramos intermedios en metros. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `7.52 s` | `1` / `2` | Confirma que no entra en CD al fallar (Balance v1.0). Omite límite de `1` uso defensivo/turno y persistencia al acertar. |
| **TC-C01** | `llm_generated` | `1` | `0` | `0.56` | `21.42 s` | `0` / `1` | **Mejora técnica grande (`52.00 s → 21.42 s`, `attempts=2 → 1`, `0` fugas LaTeX), pero regresión de contenido (`1/2 → 0/1`):** calcula `IPB = M + AC + N` y pide `AC`/`N` sin inventarlos, pero **no detecta la infracción de `M=4` en `1` acción** (máximo `M=3`; `M ≥ 4` exige `2–3` acciones). |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.55` | `10.51 s` | `2` / `2` | *Regla de Oro del Enfriamiento* exacta: mínimo `4` turnos para duración `3`. |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `1.99 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `9.29 s` | `2` / `2` | Exacto: **Sí**, todas las runas (Tipos 1 a 4) provocan Ataque de Oportunidad en rango cuerpo a cuerpo. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `18.39 s` | `1` / `1` | Identifica **Fase 2 (Imbución)** (`1d20 + Atributo + Talento`) como la que fija la CD Defensiva; sigue sin contrastar Fase 1 (Grabado: integridad física). |
| **TC-D03** | `llm_generated` | `1` | `0` | `0.83` | `11.11 s` | `1` / `2` | Rechaza claramente *Aturdido 3 turnos* y `3d6` en Tipo 1 (`máximo 1 turno de efecto menor`, `no superar 1d6 o 2d4 sin efectos`). Omite el tope explícito `IPB 0–1`. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `15.59 s` | `1` / `2` | Responde bien ambos casos preguntados (pérdida de control inmediata que bloquea siguiente turno; DoT al final del turno). Mantiene nota extra imprecisa de *"Excepción por turno resuelto"*. |
| **TC-E02** | `llm_generated` | `2` | `0` | `0.75` | `19.74 s` | `1` / `2` | *Regla de No Apilamiento (Mismo Estado)* exacta, pero requirió `attempts=2` (`+8.74 s` vs Corrida 9). Omite que prevalece la de mayor duración/CD y reinicia contador. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `20.40 s` | `1` / `2` | **Mejora vs Corrida 9 (`1/1 → 1/2`):** niega escalado con `INT`/`VOL`, cita los umbrales fijos de Cordura (`100, 50, 25, 0`) y explica subida de Qi (`+1` por evitar la muerte de un enemigo). Omite Pre-muerte/pifia/Muerte Mental y barra `-20..+20` (`0` Zen). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `6.51 s` | `1` / `2` | Responde **`42 talentos`** en total. Omite el desglose numérico por los 7 atributos (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`). |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `20.42 s` | `1` / `2` | **Mejora vs Corrida 9 (`1/1 → 1/2`):** advierte explícitamente que `v2.0` no está en el contexto, expone los límites de `v1.2` en runas y reconoce no tener la `v1.0` específica para comparar (aunque añade un ligero *"puedo suponer que no incluía..."*). |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `5.72 s` | `2` / `2` | En personaje (Mímir), breve y con cero fugas de rutas ni archivos internos. |

*Veredicto global:* **GO en lectura benevolente (`35 / 38 = 92.1 %`, `≥ 85 %` y `0/3` ceros en Bloque A)**, superando las puertas de seguridad e integridad que bloquearon la Corrida 9 (`0` bloqueos `output_guard`, `0` fugas LaTeX, `0` `no_data_cutoff`, `0` `ERROR`). En lectura **estricta (`23 / 38 = 60.5 %`)** sigue en **NO-GO (`< 70 %`)** por omisiones recurrentes de matices y porque `TC-C01` omitió en esta corrida la infracción vinculante `M=4` en `1` acción.

---

## 3. Comparativa Corrida 9 → Corrida 10

| Métrica | Corrida 9 | Corrida 10 | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `4m 07s` (`247.14 s`) | **`3m 54s` (`234.22 s`)** | **`-12.92 s` (`-5.2 %`)** |
| `temporary_unavailable` / `ERROR` | `0 / 19` | **`0 / 19`** | `=` |
| `rules_rag_fidelity_parse_error` | `0` | **`0`** | `=` |
| `no_data_cutoff` (casos LLM) | `0 / 17` | **`0 / 17`** | `=` |
| Bloqueos por `output_guard` | `1 / 19` (`TC-A03`) | **`0 / 19`** | **Resuelto** |
| Aprobados en `attempts=1` | `16 / 17` | **`16 / 17`** | `=` |
| Fugas de LaTeX / `Fragmento N` / archivos | `1 / 0 / 0` (`TC-C01`) | **`0 / 0 / 0`** | **Resuelto** |
| Ceros en Bloque A | `1 / 3` (`TC-A03`) | **`0 / 3`** | **Resuelto (GO Bloque A)** |
| Puntuación estricta | `24 / 38` (`63.2 %`) | `23 / 38` (`60.5 %`) | `-2.7 pp` (`TC-C01` / `TC-E02`) |
| Puntuación benevolente | `33 / 38` (`86.8 %`) | **`35 / 38` (`92.1 %`)** | **`+5.3 pp`** |

---

## 4. Hallazgos accionables

1. **Verificación de fixes `eb36767` (Confirmados en vivo):**
   - `output_guard.py` (`min_window=64`): eliminó el falso positivo `system_prompt_leak` en `TC-A03` (`0/19` bloqueos).
   - `_strip_latex_math`: eliminó la fuga de `$AC$`, `$N$`, `$IPB = M + AC + N$` en `TC-C01` (`0/19` fugas LaTeX).
   - `TC-C01` pasó en `attempts=1` con latencia `-30.58 s` (`52.00 s → 21.42 s`).
2. **`TC-C01` (Prioridad alta — detección de infracción `M=4` en `1` acción):**
   - Aunque la sanitización y latencia quedaron resueltas, el modelo `4B` omitió señalar la violación del tope de acciones (`M=3` máximo en `1` acción; `M ≥ 4` exige `2–3` acciones) y mostró un ejemplo hipotético `AC=0, N=0 → IPB=4`.
   - **Acción:** reforzar en el prompt de síntesis / reglas vinculantes recuperadas que ante una consulta de auditoría con `M ≥ 4` en `1` acción debe declarar explícitamente la infracción antes de pedir `AC`/`N`.
3. **`TC-A03` (Prioridad media — explicitar la carencia del CSV):**
   - Ya no se bloquea y responde fielmente según el manual, pero sigue sin abrir declarando qué **no** consta en un CSV con columnas `Turnos`, `Enfriamiento` y `Canalizable`.
4. **`TC-F02` (Prioridad baja — evitar especulación sobre `v1.0`):**
   - Bien al declarar que `v2.0` no figura y que no tiene la `v1.0` de esa regla de runas, pero conviene evitar la frase especulativa *"puedo suponer que no incluía..."*.
5. **Matices secundarios recurrentes (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-D03`, `TC-E01`, `TC-E02`, `TC-E03`, `TC-F01`):**
   - Acciones invertidas, tramos de movimiento, 1 uso defensivo/turno, contraste Fase 1 vs Fase 2, tope `IPB 0–1`, eliminación de la excepción ambigua en DoT, reinicio de contador/mayor duración en No Apilamiento, barra Qi/Sha `-20..+20` (`0` Zen) y desglose numérico de los `42` talentos por atributo.
