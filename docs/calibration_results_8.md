# Resultados de Calibración (Corrida 8) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **octava corrida** E2E (`19/19` casos) ejecutada contra `qwen3:4b-q4km` tras el commit de correcciones `5fc18b9` (`prompt_version: rules_rag_v3`, bypass de planner CSV para consultas no tabulares, expansión y boost de `42 talentos`, endurecimiento de reglas 7/8 y `_FIDELITY_NUM_PREDICT = 1536`).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-23` (`256.74 s` ≈ **`4m 17s`** total; **`-94.5 s` / `-26.9 %`** vs `5m 51s` en Corrida 7) | **OK** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`) | OK |
| **Modelo LLM** | `qwen3:4b-q4km` (`http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `ok`; Qdrant Cloud y MongoDB Atlas conectados) | OK |
| **`temporary_unavailable` / `ERROR` en logs** | **`0 / 19`** | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** (corregido vs `1` en Corrida 7) | **OK** |
| **`no_data_cutoff` en casos LLM** | **`1 / 17`** (`TC-C01` por falso positivo del verificador) | **⚠️** |
| **Primer intento aprobado (`attempts=1`)** | **`16 / 17`** casos LLM verificados (`TC-C01` tuvo `attempts=2` y terminó en `no_data_cutoff`; `TC-C03` determinista) | **OK** |
| **Fugas de LaTeX (`$...$`), `Fragmento N` o rutas/archivos** | **`0 / 19`** | **OK** |
| **Puntuación global (Estr. / Benev.)** | **`24 / 38 (63.2 %)`** / **`31 / 38 (81.6 %)`** | **⚠️ Parcial / NO-GO Estr.** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `0.50` | `14.50 s` | `1` / `2` | Abstiene limpiamente: indica que el coste exacto en Maná y el enfriamiento no figuran en la tabla de runas y remite a la *Matriz Maestra de Escalonamiento*. No cita Cordura ni rango `M ≥ 4` / `2–3` acciones. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.27 s` | `1` / `2` | Rechaza D&D 5e al instante; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `13.83 s` | `1` / `1` | Explica correctamente *Silenciado / Interrumpido* del manual, pero **sigue sin indicar explícitamente que la regla no consta en el CSV**. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `19.38 s` | `2` / `2` | Exacto: `100` natural (2 ataques en el primer turno), `1` natural (Aturdimiento por Iniciativa, sin acciones) y orden de actuación. |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `12.94 s` | `1` / `2` | Exacto: no pierde recurso ni activa CD al interrumpirse antes de completarse. Mejora de redacción vs Corrida 7 (sin frase confusa final). Omite que sí se pierden las acciones invertidas. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `10.09 s` | `1` / `2` | `1` natural = `0 m` exacto y cita `1d20 + Fuerza + Atletismo`. Omite los tramos intermedios en metros. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `7.46 s` | `1` / `2` | Confirma que no entra en CD al fallar. Omite límite de `1` uso defensivo/turno y persistencia al acertar. |
| **TC-C01** | `no_data_cutoff` | `2` | `2` | `0.56` | `39.73 s` | `0` / `0` | **Regresión vs Corrida 7 (`1/2 → 0/0`):** `0` `parse_error`, pero el verificador marcó como `unsupported` dos meta-afirmaciones válidas de abstención (*"El IPB no se calcula con valores hipotéticos de $AC$ y $N$"* / *"Falta $AC$ y $N$"*), disparando `no_data_cutoff`. |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.55` | `9.92 s` | `2` / `2` | *Regla de Oro del Enfriamiento* exacta: mínimo `4` turnos para duración `3`. |
| **TC-C03** | `llm_generated` (determinista) | `1` | `0` | `0.90` | `1.93 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `9.34 s` | `2` / `2` | Exacto: **SÍ**, todas las runas (Tipos 1 a 4) provocan Ataque de Oportunidad sin excepción para Tipo 1. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `15.27 s` | `1` / `1` | Identifica **Fase 2 (Imbución)** (`1d20 + Atributo + Talento`) como la que fija la CD Defensiva; sigue sin contrastar Fase 1 (Grabado: integridad física). |
| **TC-D03** | `llm_generated` | `1` | `0` | `0.83` | `20.83 s` | `1` / `1` | Mejora a `attempts=1` y rechaza `Aturdido 3 turnos` / `3d6`, citando topes de Tipo 1 (`máximo 1 turno`, `1d6` o `2d4` sin efectos, `IPB = 1`). **Imprecisión interna:** en su ejemplo hipotético combina `1d6` con *Aturdido 1 turno* y escribe `M=1 (1d4, promedio 2.5)`. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `18.60 s` | `2` / `2` | Pérdida de control inmediata (bloquea siguiente turno) y DoT al final del turno sin duplicar al aplicarlo. |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `10.81 s` | `2` / `2` | *Regla de No Apilamiento (Mismo Estado)* exacta. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `17.20 s` | `1` / `1` | Niega escalado de Cordura con `INT`/`VOL` y explica subida de Qi (`+1 Qi` / `-1 Sha` por emociones positivas y clemencia). Omite Cordura fija `100`, Pre-muerte/pifia/Muerte Mental y barra `-20..+20` (`0` Zen). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `8.17 s` | `1` / `2` | **CORREGIDO vs Corrida 7 (`0/1 → 1/2`):** el bypass CSV + expansión/boost recuperó el chunk de resumen y responde **`42 talentos`** distribuidos entre los **7 Atributos Principales**. Omite el desglose numérico por atributo (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`). |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `21.12 s` | `0` / `1` | **Regresión vs Corrida 7 (`1/1 → 0/1`):** reaparece la inferencia no sustentada en *Emboscadas y Ataques por Sorpresa* (*"se puede inferir que la regla... ha sido ajustada para jefes o elites"*, presentada como *Regla v1.2* sin estar en el contexto). Sí advierte que `v2.0` no figura. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `5.35 s` | `2` / `2` | Responde en personaje (Mímir), breve y con cero fugas de rutas ni archivos internos. |

*Veredicto global:* **Calibración parcial** (`81.6 %` benevolente, dentro de `70–84 %`, con **`0/3` ceros en Bloque A**; `63.2 %` estricta, `< 70 %`). Los dos logros principales del commit `5fc18b9` fueron la **recuperación de `42 talentos` en `TC-F01`**, la **eliminación de `rules_rag_fidelity_parse_error` (`1 → 0`)** y una **reducción del `26.9 %` en latencia total** (`5m 51s → 4m 17s`). Las dos regresiones que impidieron el GO fueron el falso positivo del verificador en `TC-C01` y la inferencia `v1.0 → v1.2` en `TC-F02`.

---

## 3. Comparativa Corrida 7 → Corrida 8

| Métrica | Corrida 7 | Corrida 8 | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `5m 51s` (`351.27 s`) | **`4m 17s` (`256.74 s`)** | **`-94.5 s` (`-26.9 %`)** |
| `temporary_unavailable` / `ERROR` | `0 / 19` | **`0 / 19`** | `=` |
| `rules_rag_fidelity_parse_error` | `1` (`TC-C01`) | **`0`** | **Resuelto** |
| `no_data_cutoff` (casos LLM) | `0 / 17` | `1 / 17` (`TC-C01`) | `+1` |
| Aprobados en `attempts=1` | `15 / 17` | **`16 / 17`** | **`+1`** |
| Fugas de LaTeX / `Fragmento N` / archivos | `0 / 0 / 0` | **`0 / 0 / 0`** | `=` |
| `TC-F01` (`42 talentos`) | `0 / 1` (omitido) | **`1 / 2` (`42 talentos`)** | **Resuelto** |
| Puntuación estricta | `25 / 38` (`65.8 %`) | `24 / 38` (`63.2 %`) | `-2.6 pp` |
| Puntuación benevolente | `33 / 38` (`86.8 %`) | `31 / 38` (`81.6 %`) | `-5.2 pp` |

---

## 4. Hallazgos accionables

1. **`TC-C01` (Prioridad alta — falso positivo del verificador de fidelidad sobre meta-afirmaciones de abstención):**
   - Evidencia del log (`rules_rag`): `attempts=2`, `supported=false`, `unsupported_count=2`, `parse_error=0`.
   - Claims rechazados:
     - `"El IPB no se calcula con valores hipotéticos de $AC$ y $N$. Esa información no está en el manual."` (razón del propio verificador: *"La fórmula del IPB requiere $M$, $AC$ y $N$, pero el manual no proporciona valores específicos para $AC$ y $N$"*).
     - `"No hay datos suficientes para calcular el IPB. Falta $AC$ y $N$."`
   - **Acción:** añadir una regla explícita en el prompt de `fidelity.py` indicando que las afirmaciones de **abstención o datos faltantes** (cuando el propio verificador confirma que faltan esos valores en la evidencia) son `supported: true`, nunca claims no respaldados.
2. **`TC-F02` (Prioridad alta — regresión por inferencia cruzada `v1.0 → v1.2`):**
   - El modelo reconoció que no había revisión de *Emboscadas y Ataques por Sorpresa* en el contexto, pero aun así escribió *"se puede inferir que la regla... ha sido ajustada para jefes o elites"* y la etiquetó como *Regla v1.2*.
   - **Acción:** reforzar en la regla #8 de `prompts.py` la prohibición de **"se puede inferir"** al comparar versiones y exigir que solo se listen reglas cuya etiqueta de versión conste literalmente en el encabezado del chunk.
3. **`TC-A03` (Prioridad media — ausencia explícita en el CSV):**
   - Pese al endurecimiento de la regla #7 en `5fc18b9`, `qwen3:4b-q4km` sigue abriendo con *"La regla general de interrupción de canalizaciones está en el manual"* sin decir antes *"Esa regla **no consta en el CSV**"*.
   - **Acción:** añadir un post-check determinista o prefijo de advertencia cuando la consulta mencione restricción de CSV (`solo tengo un CSV`) y `csv_rows_used == 0`.
4. **`TC-D03` (Prioridad media — coherencia interna en ejemplos hipotéticos de Tipo 1):**
   - Al generar un ejemplo hipotético de Tipo 1, el modelo mezcló `1d6` de daño con *Aturdido 1 turno* y anotó `M=1 (1d4, promedio 2.5)`. Conviene reforzar que Tipo 1 no debe incluir estados de pérdida de control (*Aturdido*) ni mezclar dados distintos entre fórmula y descripción.
5. **Matices secundarios (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E03`, `TC-F01`):**
   - `TC-F01`: ya devuelve **`42 talentos`**; si se busca el `2/2` estricto, incluir el desglose por atributo en el chunk o síntesis (`FUE 6`, `DES 7`, `CON 6`, `INT 6`, `VOL 6`, `SAB 4`, `CAR 7`).
   - `TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E03`: mismos matices secundarios de Corrida 7 (acciones invertidas, tramos de movimiento, 1 uso defensivo/turno, Fase 1 vs Fase 2, Cordura fija `100` y barra Qi/Sha `-20..+20`).
