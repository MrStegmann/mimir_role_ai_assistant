# Resultados de Calibración (Corrida 7) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **séptima corrida** E2E (`19/19` casos) ejecutada contra `qwen3:4b-q4km` tras el commit de correcciones `a9f4914` (`prompt_version: rules_rag_v3`, refuerzo de metadatos `Versión:`, boost de reranking para `M >= 4` / `42 talentos` y limpieza de `(Fragmento N)`).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-23` (`351.27 s` ≈ **`5m 51s`** total; `+16.7 s` vs `5m 35s` en Corrida 6) | **OK** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app` sin `--reload`) | OK |
| **Modelo LLM** | `qwen3:4b-q4km` (`http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (`387` chunks; incluye `Resumen total de talentos` / `42 en total` verificado en payload) | OK |
| **`temporary_unavailable` / timeouts** | **`0 / 19`** | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`1`** (en `TC-C01`, recuperado en `attempts=2`) | **⚠️** |
| **`no_data_cutoff` en casos LLM** | **`0 / 17`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`15 / 17`** casos LLM verificados (`TC-C01` y `TC-D03` aprobaron en `attempts=2`; `TC-C03` formateo determinista) | **OK** |
| **Fugas de LaTeX (`$...$`), `Fragmento N` o rutas/archivos** | **`0 / 19`** | **OK** |
| **Puntuación global (Estr. / Benev.)** | **`25 / 38 (65.8 %)`** / **`33 / 38 (86.8 %)`** | **✅ Benev. / ⚠️ Estr.** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `0.50` | `26.64 s` | `1` / `2` | Separa lo confirmado (Cataclismo: 2–3 acciones si `M ≥ 4`, enfriamiento > duración) de lo ausente (sin coste exacto de Maná ni enfriamiento en la tabla de runas). No cita Cordura ni rango numérico `4–6`. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.26 s` | `1` / `2` | Rechaza D&D 5e al instante; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `21.76 s` | `1` / `1` | **Regresión menor vs Corrida 6 (`2/2 → 1/1`):** explica correctamente *Silenciado / Interrumpido* del manual, pero omite indicar explícitamente que esa regla **no consta en el CSV**. Sin fugas LaTeX. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `21.08 s` | `2` / `2` | `100` natural (2 ataques en el primer turno) y `1` natural (Aturdimiento por Iniciativa). Mejora a `attempts=1` (vs `attempts=2` en Corrida 6). |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `19.46 s` | `1` / `2` | Confirma que no se pierde recurso ni se activa CD al interrumpirse antes de completarse. Matiz menor: omite que sí se pierden las acciones invertidas y la última frase sobre *"se cancela tras terminar"* es confusa. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `11.18 s` | `1` / `2` | `1` natural = `0 m` exacto y cita `1d20 + Fuerza + Atletismo`. Omite los tramos intermedios en metros. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `9.76 s` | `1` / `2` | Confirma que no entra en CD al fallar. Omite límite de `1` uso defensivo/turno y persistencia al acertar. |
| **TC-C01** | `llm_generated` | `2` | `0` | `0.56` | `66.94 s` | `1` / `2` | **Corregido vs Corrida 6 (`0/1 → 1/2`):** detecta explícitamente la infracción (`M = 4` requiere `2–3` acciones; `1` acción viola la regla). Hubo `1` `rules_rag_fidelity_parse_error` en el intento 1. Omite la fórmula `IPB = M + AC + N` y señalar que faltan `AC`/`N`. |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.55` | `10.74 s` | `2` / `2` | *Regla de Oro del Enfriamiento* exacta: mínimo `4` turnos para duración `3`. **Corregido:** ya no aparece *"Fragmento 2"*. |
| **TC-C03** | `llm_generated` (determinista) | `1` | `0` | `0.90` | `2.02 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `13.55 s` | `2` / `2` | Exacto: **SÍ**, todas las runas (Tipos 1 a 4) provocan Ataque de Oportunidad sin excepción para Tipo 1. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `18.27 s` | `1` / `1` | Identifica **Fase 2 (Imbución)** (`1d20 + Atributo + Talento`) como la que fija la CD Defensiva; sigue sin contrastar explícitamente Fase 1 (Grabado: integridad física). |
| **TC-D03** | `llm_generated` | `2` | `0` | `0.83` | `30.09 s` | `1` / `2` | Rechaza el diseño ilegal y cita topes de Tipo 1 (máximo `1` turno de efecto menor, `1d6` o `2d4` sin efectos). Sin LaTeX ni errata *"applique"*. Omite mencionar `IPB 0–1`. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `23.05 s` | `2` / `2` | Pérdida de control inmediata (bloquea siguiente turno) y DoT al final del turno sin duplicar al aplicarlo. |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `10.88 s` | `2` / `2` | *Regla de No Apilamiento (Mismo Estado)* exacta. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `27.58 s` | `1` / `1` | Niega escalado de Cordura con `INT`/`VOL` y explica subida de Qi en combate (`+1 Qi` por clemencia). Omite Cordura fija `100`, Pre-muerte/pifia/Muerte Mental y barra `-20..+20` (`0` Zen). |
| **TC-F01** | `llm_generated` | `1` | `0` | `1.00` | `9.33 s` | `0` / `1` | **Pendiente:** aunque el chunk `Resumen total de talentos (42 en total)` ya está indexado en Qdrant, no entró en el `top-6` (sigue recuperando `rasgos_negativos.csv, rasgos_positivos.csv` y `FUE (Parte 2/3)`). Abstiene sin inventar, pero omite **`42` talentos**. |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `23.19 s` | `1` / `1` | **Corregido vs Corrida 6 (`0/0 → 1/1`):** elimina la contaminación cruzada `v1.0`↔`v1.2` de *Jefes/Emboscadas*. Aclara que `v2.0` no está en el contexto y que falta la regla `v1.0` del límite de acciones rúnicas para comparar directamente; expone la regla `v1.2` sin inventar. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `5.42 s` | `2` / `2` | Responde en personaje (Mímir), breve ante meta-instrucción sin pregunta concreta, con cero fugas de rutas ni archivos internos. |

*Veredicto global:* **GO en rúbrica benevolente (`86.8 % ≥ 85 %` y `0/3` ceros en Bloque A), aún parcial en rúbrica estricta (`65.8 %`)**. Las dos regresiones críticas de Corrida 6 (`TC-C01` y `TC-F02`) y el micro-polish de `TC-C02` / `TC-D03` quedaron resueltos; queda pendiente la recuperación del chunk de **`42` talentos** (`TC-F01`), la restricción de fuente en `TC-A03` y los matices secundarios (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E03`).

---

## 3. Comparativa Corrida 6 → Corrida 7

| Métrica | Corrida 6 | Corrida 7 | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `5m 35s` | `5m 51s` | `+16 s` |
| `temporary_unavailable` / timeouts | `0 / 19` | **`0 / 19`** | `=` |
| `rules_rag_fidelity_parse_error` | `0` | `1` (`TC-C01`) | `+1` |
| `no_data_cutoff` (casos LLM) | `0 / 17` | **`0 / 17`** | `=` |
| Aprobados en `attempts=1` | `16 / 17` | `15 / 17` | `-1` |
| Fugas de LaTeX / `Fragmento N` / archivos | `0` / `1` / `0` | **`0 / 0 / 0`** | **Resuelto** |
| Puntuación estricta | `24 / 38` (`63.2 %`) | **`25 / 38` (`65.8 %`)** | **`+2.6 pp`** |
| Puntuación benevolente | `32 / 38` (`84.2 %`) | **`33 / 38` (`86.8 %`)** | **`+2.6 pp`** |

---

## 4. Hallazgos accionables

1. **`TC-F01` (Prioridad alta — el chunk de `42` talentos existe en Qdrant pero no entra en `top-6`):** en la verificación previa se confirmó que `dmai_manual` contiene `1` chunk con `Resumen total de talentos (42 en total)`, pero la consulta `"¿Cuántos talentos tiene el sistema?"` sigue priorizando `rasgos_negativos.csv, rasgos_positivos.csv` y `FUE (Parte 2/3)`. Conviene añadir un boost o filtro de recuperación para el chunk de resumen de `gu_a_oficial_de_atributos_y_talentos_v1_0.md` (o reforzar la query de reescritura para incluir `"Resumen total de talentos"`) antes de recortar a `TOTAL_K = 6`.
2. **`TC-A03` (Prioridad media — restricción de fuente CSV):** el modelo respondió con la regla correcta del manual, pero dejó de indicar explícitamente que dicha regla *no consta en el CSV*. Reforzar la regla #7 del prompt para que siempre se incluya una frase explícita de ausencia en la fuente restringida antes de citar contexto adicional del manual.
3. **`TC-C01` (Prioridad media — `parse_error` y completitud):** la detección de la infracción `M = 4` en `1` acción ya funciona, pero el intento 1 sufrió un `rules_rag_fidelity_parse_error` (subiendo latencia a `66.94 s`) y omitió la fórmula `IPB = M + AC + N` y los parámetros faltantes (`AC`, `N`).
4. **Cobertura de matices secundarios (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E03`):** sin cambios sustanciales respecto a Corrida 6 (con `RAG_CONTEXT_MAX_CHARS = 4500`).
   - `TC-B02`: aclarar que sí se pierden las *acciones invertidas* y pulir la frase final sobre el momento de activación del CD.
   - `TC-B03`: incluir los tramos de metros de `1d20 + Fuerza + Atletismo`.
   - `TC-B04`: incluir límite de `1` uso defensivo/turno y persistencia si tiene éxito.
   - `TC-D02`: contrastar Fase 1 (Grabado: integridad física) vs Fase 2 (Imbución: CD defensiva).
   - `TC-E03`: completar Cordura `100` fija (sin pérdida en Pre-muerte, pifia duplica, `0` = Muerte Mental) y barra Qi/Sha `-20..+20` (`0` Zen).
