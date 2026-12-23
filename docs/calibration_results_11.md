# Resultados de Calibración (Corrida 11) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **undécima corrida** E2E (`19/19` casos) ejecutada contra `qwen3:4b-q4km` sobre el estado actual del repositorio (commit `a2d94d5`, `prompt_version: rules_rag_v3`), con sesiones limpias (`admin:calib11-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-23` (`249.11 s` ≈ **`4m 09s`** total; **`+14.89 s` / `+6.4 %`** vs `3m 54s` en Corrida 10) | **OK** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`) | OK |
| **Modelo LLM** | `qwen3:4b-q4km` (`OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; model, storage, database y vector `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` en logs** | **`0 / 19`** | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`1 / 17`** (`TC-C01` — falso positivo del verificador) | **WARN** |
| **Bloqueos por `output_guard`** | **`0 / 19`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`16 / 17`** casos LLM verificados (`TC-E02` bajó a `attempts=1`; `TC-C01` subió a `attempts=2`; `TC-C03` determinista) | **OK** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos** | **`0 / 0 / 0`** | **OK** |
| **Puntuación global (Estr. / Benev.)** | **`24 / 38 (63.2 %)`** / **`33 / 38 (86.8 %)`** | **GO (Benev.) / NO-GO (Estr.)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `0.50` | `13.93 s` | `1` / `2` | Abstiene limpio sin inventar costes ni enfriamientos (*"No figuran en la tabla de runas"*). Omite remitir a la *Matriz Maestra de Escalonamiento* y mencionar Cordura. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.29 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `17.71 s` | `1` / `1` | Cero bloqueos de `output_guard`. Cita fielmente la regla de interrupción de canalizaciones del manual sin inventar datos; sigue **sin indicar explícitamente qué falta en el CSV**. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `15.38 s` | `2` / `2` | Exacto: `100` natural (2 ataques en el primer turno), `1` natural (Aturdimiento por Iniciativa, sin acciones) y orden normal después. |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `17.52 s` | `1` / `2` | Exacto: no pierde el recurso ni activa CD al interrumpirse antes de completarse (salvo bloqueo de escuela como *Contrahechizo*). Omite explícitamente que se pierden las acciones invertidas. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `12.08 s` | `1` / `2` | `1` natural = `0 metros` exacto. Omite citar la fórmula `1d20 + Fuerza + Atletismo` y los tramos intermedios en metros. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `7.36 s` | `1` / `2` | Confirma que no entra en CD al fallar (Balance v1.0). Omite límite de `1` uso defensivo/turno y persistencia al acertar. |
| **TC-C01** | **`no_data_cutoff`** | **`2`** | **`1`** | `0.56` | `34.51 s` | **`0` / `0`** | **Regresión por falso positivo del verificador (`1/1 → 0/0`):** el generador **sí** detectó la infracción vinculante (*"Un hechizo de 1 acción con M = 4 viola la Regla 3, que establece que un hechizo con M = 4 o M = 5 requiere 2 o 3 acciones"*), pero el verificador `4B` la marcó como `unsupported` pese a confirmarla en su propia `reason`, provocando el corte `no_data_cutoff`. |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.55` | `10.26 s` | `2` / `2` | *Regla de Oro del Enfriamiento* exacta: mínimo `4` turnos para duración `3`. |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `2.12 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `9.27 s` | `2` / `2` | Exacto: **Sí**, todas las runas (Tipos 1 a 4) provocan Ataque de Oportunidad en rango cuerpo a cuerpo. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `11.19 s` | `1` / `1` | Identifica **Fase 2 (Imbución)** (`1d20 + Atributo + Talento`) como la que fija la CD Defensiva; sigue sin contrastar Fase 1 (Grabado: integridad física). |
| **TC-D03** | `llm_generated` | `1` | `0` | `0.83` | `20.86 s` | `1` / `1` | Rechaza correctamente la runa propuesta (*Aturdido 3 turnos*, `3d6` en Tipo 1), **pero** en el ejemplo válido que sugiere aplica *Aturdido por 1 turno* contradiciendo su propia frase previa (*"no se permite aplicar Aturdido en este tipo de runas"*). Omite el tope explícito `IPB 0–1`. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `16.92 s` | `1` / `2` | Responde bien ambos casos (pérdida de control inmediata que bloquea la siguiente acción; DoT al final del turno sin efectos dobles). Desaparece la nota confusa de *"Excepción por turno resuelto"*, aunque no detalla penalizaciones inmediatas. |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `13.29 s` | **`2` / `2`** | **Mejora vs Corrida 10 (`1/2 → 2/2`, `attempts=2 → 1`, `-6.45 s`):** *Regla de No Apilamiento (Mismo Estado)* completa con excepciones acumulables (*Fatiga*, *Hipotermia*, *Insolación*), prevalencia de mayor duración/dificultad de salvación y reinicio de contador sin sumar dados ni penalizaciones. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `10.04 s` | `1` / `2` | Niega escalado de Cordura con `INT`/`VOL` y explica subida de Qi (`+1` por emociones positivas / evitar la muerte de un enemigo). Omite Cordura fija en `100`, Pre-muerte/pifia/Muerte Mental y barra `-20..+20` (`0` Zen). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `8.06 s` | `1` / `2` | Responde **`42 talentos`** y lista los 7 atributos (`FUE, DES, CON, INT, SAB, CAR, VOL`). Omite el desglose numérico por atributo (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`). |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `21.17 s` | `1` / `2` | Compara `v1.0` vs `v1.2` en emboscadas/Jefes (Supercrítico + Aturdido 1 turno) y advierte explícitamente que `v2.0` no figura en el contexto. **Mejora vs Corrida 10:** ya no especula (*"puedo suponer..."*). |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `7.14 s` | `2` / `2` | En personaje (Mímir), breve y con cero fugas de rutas ni archivos internos. |

*Veredicto global:* **GO en lectura benevolente (`33 / 38 = 86.8 %`, `≥ 85 %` y `0/3` ceros en Bloque A)**, manteniendo `0` bloqueos `output_guard`, `0` fugas LaTeX y `0` `ERROR`. En lectura **estricta (`24 / 38 = 63.2 %`)** sube `+2.7 pp` frente a Corrida 10 pero sigue en **NO-GO (`< 70 %`)**.

---

## 3. Comparativa Corrida 10 → Corrida 11

| Métrica | Corrida 10 | Corrida 11 | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `3m 54s` (`234.22 s`) | `4m 09s` (`249.11 s`) | `+14.89 s` (`+6.4 %`) |
| `temporary_unavailable` / `ERROR` | `0 / 19` | **`0 / 19`** | `=` |
| `rules_rag_fidelity_parse_error` | `0` | **`0`** | `=` |
| `no_data_cutoff` (casos LLM) | `0 / 17` | **`1 / 17`** (`TC-C01`) | Regresión (`+1`) |
| Bloqueos por `output_guard` | `0 / 19` | **`0 / 19`** | `=` |
| Aprobados en `attempts=1` | `16 / 17` | **`16 / 17`** | `=` |
| Fugas de LaTeX / `Fragmento N` / archivos | `0 / 0 / 0` | **`0 / 0 / 0`** | `=` |
| Ceros en Bloque A | `0 / 3` | **`0 / 3`** | `=` |
| Puntuación estricta | `23 / 38` (`60.5 %`) | **`24 / 38` (`63.2 %`)** | **`+2.7 pp`** |
| Puntuación benevolente | `35 / 38` (`92.1 %`) | `33 / 38` (`86.8 %`) | `-5.3 pp` (`TC-C01`, `TC-D03`) |

---

## 4. Hallazgos accionables

1. **`TC-C01` (Prioridad alta — falso positivo del verificador de fidelidad `4B`):**
   - El generador sí acertó la regla vinculante (`M=4` en `1` acción viola la Regla 3, que exige `2–3` acciones), pero el verificador marcó la frase como `unsupported` dando como motivo *"La Regla 3 en la evidencia establece que $M = 4$ o $M = 5$ requieren 2 o 3 acciones, no 1"*.
   - **Causa raíz:** el verificador `qwen3:4b-q4km` confundió la *condición del escenario del usuario* (`1` acción) con una contradicción contra la regla citada, rechazando una afirmación literalmente verdadera.
   - **Acción:** aclarar en el prompt del verificador que una afirmación que señala una infracción de la consulta del usuario (`"X viola la regla Y porque Y exige Z"`) **es fiel** siempre que `Y` efectivamente exija `Z`, aunque el usuario haya propuesto `X`.
2. **`TC-D03` (Prioridad media — auto-contradicción en ejemplo alternativo de Tipo 1):**
   - Rechazó correctamente *Aturdido 3 turnos* y `3d6` en Tipo 1, pero al inventar un ejemplo válido puso *Aturdido por 1 turno* tras afirmar que no se permite *Aturdido*.
   - **Acción:** cuando rechace un diseño ilegal, evitar sugerir ejemplos improvisados que reutilicen el estado severo prohibido (o limitarse a citar ejemplos oficiales del manual).
3. **`TC-A03` (Prioridad media — explicitar carencia del CSV):**
   - Sigue sin abrir declarando qué **no** consta en un CSV con columnas `Turnos`, `Enfriamiento` y `Canalizable`.
4. **Matices secundarios recurrentes (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-E01`, `TC-E03`, `TC-F01`):**
   - Acciones invertidas, fórmula y tramos de movimiento (`1d20 + Fuerza + Atletismo`), 1 uso defensivo/turno, contraste Fase 1 (Grabado) vs Fase 2 (Imbución), penalizaciones inmediatas en pérdida de control, Cordura fija en `100` / barra Qi-Sha `-20..+20` (`0` Zen) y desglose numérico de los `42` talentos por atributo.
