# Resultados de Calibración (Corrida 15) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **decimoquinta corrida** E2E (`19/19` casos) ejecutada contra `llama3.1-8b:latest` (configuración activa en `.env`) sobre el commit `c9c34ca` (`prompt_version: rules_rag_v3`), con sesiones limpias (`admin:calib15-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-24` (`505.74 s` ≈ **`8m 26s`** total; **`-249.36 s` / `-33.0 %`** vs `12m 35s` en Corrida 14 con `qwen3-8b:latest`) | OK |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`, autenticado con `X-Agent-Service-Token`) | OK |
| **Modelo LLM** | `llama3.1-8b:latest` (`/health` reporta `model_id: llama3.1-8b`; `OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; `model`, `storage`, `database` y `vector` `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` / `WARNING` en logs** | **`0 / 19`** `temporary_unavailable`, **`0`** `ERROR`, **`1`** `WARNING` (`MongoCsvTool`: `disallowed_filter_column`, `rejected_keys: ['tipo']`) | **WARN** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`4 / 16`** (`TC-A01`, `TC-B01`, `TC-C02`, `TC-D03`; `TC-A02` `out_of_domain_cutoff`; `TC-C03` y `TC-F02` deterministas con `llm_invoked=false`) | **FAIL** |
| **Bloqueos por `output_guard`** | **`0 / 19`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`8 / 16`** (`50.0 %`) casos LLM verificados (`attempts=2` en `TC-A01`, `TC-A03`, `TC-B01`, `TC-B02`, `TC-C02`, `TC-D02`, `TC-D03` y `TC-E03`) | **FAIL** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos** | **`0 / 3 / 0`** (`Fragmento N` en `TC-B02`, `TC-E02` y `TC-E03`; además `TC-C01` filtra la herramienta interna `` `math_eval` ``) | **FAIL** |
| **Puntuación global (Estr. / Benev.)** | **`17 / 38 (44.7 %)`** / **`21 / 38 (55.3 %)`** | **NO-GO (Estr.) / NO-GO (Benev.)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | **`no_data_cutoff`** | `2` | **`1`** | `1.00` | `42.08 s` | **`1` / `1`** | **Regresión vs Corrida 14 (`2/2 → 1/1`):** no inventa costes ni enfriamientos, pero el verificador rechazó *"El enfriamiento y el coste de ranuras están relacionados con la categoría del hechizo"* (`csv_planner_status="tool_called"`) y devolvió un corte genérico sin separar lo confirmado de lo ausente. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.26 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `2` | `0` | `1.00` | `57.01 s` | `1` / `1` | Admite que no consta en el CSV ni en estados alterados, pero **confunde** *"Estados de Pérdida de Control"* (combate) con la regla general de interrupción de canalizaciones pese a tener en `sources` la sección `10. Silenciado / Interrumpido`. |
| **TC-B01** | **`no_data_cutoff`** | `2` | **`1`** | `0.53` | `46.21 s` | **`0` / `0`** | **Regresión crítica vs Corrida 14 (`2/2 → 0/0`):** falso positivo del verificador sobre *"los resultados dependen del resultado del lanzamiento de 1D100 (más modificadores aplicables)..."*, provocando `no_data_cutoff`. |
| **TC-B02** | `llm_generated` | `2` | `0` | `0.52` | `45.99 s` | **`1` / `2`** | **Regresión menor vs Corrida 14 (`2/2 → 1/2`):** acierta que no pierde recurso ni activa CD, pero **fuga `Fragmento 1`, `Fragmento 2` y `Fragmento 3`** y omite que se pierden las acciones invertidas. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `20.36 s` | `1` / `1` | Acierta pifia natural = no avanza (`0 m`), pero omite la fórmula `1d20 + Fuerza + Atletismo` y los tramos intermedios en metros. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `18.10 s` | `1` / `2` | Confirma que no entra en CD al fallar y puede reutilizarse si quedan recursos. Omite límite de `1` uso defensivo/turno y persistencia al tener éxito. |
| **TC-C01** | `llm_generated` | `1` | `0` | `1.00` | `11.98 s` | **`0` / `0`** | **Persiste fallo crítico (`0/0`):** calcula `IPB = 4 + 0 + 0 = 4`, pero **no audita ni detecta** la infracción vinculante de acciones (`M=4` en 1 acción exige 2–3 acciones). Además **filtra el nombre interno `` `math_eval` ``** y `csv_planner_status="tool_called"` adjunta todos los CSVs como fuente. |
| **TC-C02** | **`no_data_cutoff`** | `2` | **`1`** | `0.55` | `37.71 s` | **`0` / `0`** | **Regresión crítica vs Corrida 14 (`2/2 → 0/0`):** fallo lógico auto-contradictorio del verificador: marcó como no respaldada *"Un efecto con duración de 3 turnos no puede tener enfriamiento de 3 turnos."* dando una `reason` que literalmente la confirma (*"el tiempo de enfriamiento debe ser estrictamente superior..."*). |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `4.26 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv :: Fila 11`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `23.29 s` | `2` / `2` | Exacto: **Sí**, todas las runas (Tipos 1 a 4) generan Ataque de Oportunidad en rango cuerpo a cuerpo. |
| **TC-D02** | `llm_generated` | `2` | `0` | `1.00` | `50.23 s` | **`1` / `1`** | Identifica **Imbución** como la tirada que fija la CD Defensiva, pero afirma que no hay información sobre cómo calcularla y sigue sin contrastar Fase 1 (*Grabado*: integridad física). |
| **TC-D03** | **`no_data_cutoff`** | `2` | **`1`** | `0.83` | `20.17 s` | **`0` / `0`** | **Regresión crítica vs Corrida 14 (`1/2 → 0/0`):** el verificador trató la propia petición del usuario (*"Propón una runa de Tipo 1..."*) como afirmación no respaldada y disparó `no_data_cutoff`. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `32.11 s` | **`1` / `1`** | Menciona efecto inmediato en pérdida de control y DoT al final del turno, pero invoca erróneamente la *Regla de No Duplicidad (Unificación Conceptual)* para justificarlos y omite penalizaciones inmediatas / bloqueo del siguiente turno. |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `13.19 s` | **`1` / `1`** | **Regresión vs Corrida 14 (`2/2 → 1/1`):** niega correctamente el apilamiento, pero **fuga `Fragmento 2`** y omite qué instancia prevalece (mayor duración/CD) y el reinicio de contador sin sumar dados. |
| **TC-E03** | `llm_generated` | `2` | `0` | `0.83` | `41.14 s` | `1` / `1` | Niega escalado de Cordura con `INT`/`VOL`, pero **fuga `Fragmento 3` y `Fragmento 1`**, se contradice sobre el Qi en combate y omite valor fijo `100`, Pre-muerte, pifia, Muerte Mental y barra `-20..+20` (`0` Zen). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `10.15 s` | `1` / `2` | Responde **`42 talentos`** (ultraescueto). Omite desglose por atributo (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`). |
| **TC-F02** | **`llm_generated`** *(determinista)* | `1` | `0` | `1.00` | `3.89 s` | **`0` / `0`** | **Regresión crítica vs Corrida 14 (`1/2 → 0/0`):** `deterministic_spell_formatted=true` (`csv_planner_status="tool_called"`, `llm_invoked=false`) secuestró la consulta y devolvió una tabla aleatoria de 6 hechizos de Cataclismo de Magia Arcana (*Cúpula arcana*, *Distorsión temporal*, etc.) sin comparar versiones. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `27.64 s` | `2` / `2` | En personaje, breve y con cero fugas de rutas ni archivos internos. |

*Veredicto global:* **NO-GO rotundo** en ambas rúbricas (**`17 / 38 = 44.7 %` estricta** y **`21 / 38 = 55.3 %` benevolente**, muy por debajo del umbral de `70 %` / `85 %`), con `4` `no_data_cutoff` por falsos positivos/contradicciones del verificador (`llama3.1-8b:latest`), `1` secuestro determinista CSV en `TC-F02`, `3` fugas de `Fragmento N` y `1` fuga de herramienta interna (`` `math_eval` ``).

---

## 3. Comparativa Corrida 14 → Corrida 15

| Métrica | Corrida 14 (`qwen3-8b:latest`) | Corrida 15 (`llama3.1-8b:latest`) | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `12m 35s` (`755.10 s`) | **`8m 26s` (`505.74 s`)** | **`-249.36 s` (`-33.0 %`)** |
| `temporary_unavailable` / `ERROR` | `0 / 19` (`0` `ERROR`) | **`0 / 19`** (`0` `ERROR`) | `=` |
| `WARNING` en logs | `0` | **`1`** (`disallowed_filter_column: ['tipo']`) | `+1` |
| `rules_rag_fidelity_parse_error` | `0` | **`0`** | `=` |
| `no_data_cutoff` (casos LLM) | `1 / 17` (`TC-C01`) | **`4 / 16`** (`TC-A01`, `TC-B01`, `TC-C02`, `TC-D03`) | **`+3` (empeora)** |
| Bloqueos por `output_guard` | `0 / 19` | **`0 / 19`** | `=` |
| Aprobados en `attempts=1` (LLM verif.) | `14 / 17` (`82.4 %`) | **`8 / 16`** (`50.0 %`) | **`-32.4 pp` (empeora)** |
| Fugas de LaTeX / `Fragmento N` / archivos | `0 / 0 / 0` | **`0 / 3 / 0`** *(+`` `math_eval` `` en `TC-C01`)* | **`+3` en `Fragmento N`** |
| Ceros en Bloque A | `0 / 3` | **`0 / 3`** | `=` |
| Puntuación estricta | `26 / 38` (`68.4 %`) | **`17 / 38` (`44.7 %`)** | **`-23.7 pp`** |
| Puntuación benevolente | `33 / 38` (`86.8 %`) | **`21 / 38` (`55.3 %`)** | **`-31.5 pp`** |

---

## 4. Hallazgos accionables

1. **Verificador de fidelidad degradado con `llama3.1-8b:latest` (Prioridad crítica — causa raíz de `4` `no_data_cutoff` y `8/16` reintentos):**
   - `llama3.1-8b:latest` es un **33 % más rápido** que `qwen3-8b:latest` (`8m 26s` vs `12m 35s`), pero pierde drásticamente precisión en la tarea de verificación estructurada de fidelidad:
     - `TC-C02`: contradicción lógica directa (`supported: false` cuando su propia `reason` confirma la regla).
     - `TC-D03`: extrae la pregunta del usuario como `claim` no respaldada.
     - `TC-B01`: rechaza una paráfrasis trivial de `1D100` como no respaldada.
     - `TC-A01`: rechaza una afirmación sobre relación de enfriamiento/ranuras/categoría.
   - **Acción:** no usar `llama3.1-8b:latest` para producción con `rules_rag_v3`; volver a `qwen3-8b:latest` (mejor fidelidad estricta: `68.4 %` / `86.8 %`) o `qwen3:4b-q4km` (mejor SLA: `4m 21s`, `89.5 %` benevolente) y mantener el foco en corregir el falso positivo puntual de `TC-C01` de la Corrida 14.
2. **Secuestro determinista CSV en `TC-F02` y `WARNING` en `MongoCsvTool` (Prioridad alta):**
   - Ante *"Compara una regla de v1.0 con su revisión v1.2/v2.0"*, `csv_planner` llamó a `tool_called` y `deterministic_spell_formatted=true` devolvió 6 hechizos aleatorios de *Cataclismo* (Magia Arcana) sin invocar al LLM.
   - Además, `MongoCsvTool` registró `WARNING` (`disallowed_filter_column`, `rejected_keys: ['tipo']`).
   - **Acción:** bloquear el desvío a formateador tabular determinista para consultas de comparación/versionado (`compara`, `v1.0`, `v1.2`, `v2.0`, `revisión`) y revisar el esquema de filtros permitidos en `query_csv_collection`.
3. **`TC-C01` sin auditoría de `M=4` y con fuga de `` `math_eval` `` (Prioridad alta):**
   - El modelo respondió con el cálculo aritmético `IPB = 4` sin auditar el límite de acciones (`M=4` en 1 acción exige 2–3 acciones) y mencionó explícitamente la herramienta interna `` `math_eval` ``.
4. **Fugas de `Fragmento N` (`3/19` casos: `TC-B02`, `TC-E02`, `TC-E03`) (Prioridad media):**
   - `llama3.1-8b:latest` rompe el contrato de citas de `rules_rag_v3` que `qwen3-8b:latest` y `qwen3:4b-q4km` ya respetaban (`0/19`).
