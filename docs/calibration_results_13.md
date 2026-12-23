# Resultados de Calibración (Corrida 13) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **decimotercera corrida** E2E (`19/19` casos) ejecutada contra **`qwen3.5:4b`** (nuevo modelo en `.env`, recién descargado el `2026-12-23 15:29`) sobre el commit `505e500` (`Merge pull request #4 from MrStegmann/feature/ai_tools`), con sesiones limpias (`admin:calib13-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-23` (`493.04 s` ≈ **`8m 13s`** total; **`+230.29 s` / `+87.6 %`** vs `4m 23s` en Corrida 12; arranque `8.51 s`) | **WARN** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`) | OK |
| **Modelo LLM** | **`qwen3.5:4b`** (`4.2B Q4_K_M`, `OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) *(Corrida 12 usó `qwen3:4b-q4km`)* | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; `model`, `storage`, `database` y `vector` en `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` / `WARNING` en logs** | **`2 / 19`** (`TC-D02`, `TC-E01`) / `0` / `11` | **FAIL** |
| **`rules_rag_fidelity_parse_error`** | **`4`** (`2` intentos en `TC-D02` + `2` intentos en `TC-E01`, esquema plano `extra_forbidden`) | **FAIL** |
| **Truncaciones Ollama (`done_reason='length'`)** | **`5`** (`TC-D02` ×2, `TC-D03` ×1, `TC-E01` ×2) | **FAIL** |
| **`no_data_cutoff` en casos LLM** | **`2 / 16`** (`TC-E02`, `TC-E03`) | **FAIL** |
| **Bloqueos por `output_guard`** | **`0 / 19`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`11 / 16`** casos LLM (`TC-D03`, `TC-E02`, `TC-E03` en `attempts=2`; `TC-D02`/`TC-E01` abortaron en `fidelity_verify`; `TC-A02` `out_of_domain_cutoff`; `TC-C01`/`TC-C03` deterministas CSV) | **WARN** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos** | **`0 / 1 (TC-C02) / 0`** | **WARN** |
| **Puntuación global (Estr. / Benev.)** | **`20 / 38 (52.6 %)`** / **`25 / 38 (65.8 %)`** | **NO-GO (`< 70 %` en ambas lecturas)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `1.00` | `21.42 s` | `1` / `1` | Reconoce que la regla no consta en la tabla de runas, pero luego extrapola *"10 o 11 Maná y 8 turnos"* a partir de `shadow_spells.csv` (*Descenso a la locura*, *Erupción del Vacío*). Además vuelve a decir *"en el CSV que posees"* cuando el usuario pidió *"la tabla de runas"*. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.24 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas (activación/duración/enfriamiento). |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `29.45 s` | **`2` / `2`** | Separa con precisión qué no consta en el CSV de 3 columnas (interrupción y salvaciones) frente a lo que sí figura (`canalizable: True`). No inventa la regla y remite al manual completo / *Guía Oficial de Estados Alterados*. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `14.99 s` | `2` / `2` | Exacto: `100` natural en `1D100` (*Crítico Natural en Iniciativa*, dos ataques en el primer turno) y `1` natural (*Aturdimiento por Iniciativa*, sin acciones en el primer turno). |
| **TC-B02** | `llm_generated` | `1` | `0` | `1.00` | `26.74 s` | `1` / `2` | Exacto: no consume el recurso ni activa el CD al interrumpirse antes de completarse. Redacción algo imprecisa y omite que se pierden las acciones ya invertidas. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `14.63 s` | `1` / `2` | Exacto en la pifia natural (`1` = `0 m` avanzados). Omite la fórmula `1d20 + Fuerza + Atletismo` y los tramos intermedios en metros. |
| **TC-B04** | `llm_generated` | `1` | `0` | `1.00` | `24.47 s` | `1` / `2` | Exacto: no entra en CD al fallar (Balance v1.0) y sí si tiene éxito. Omite el límite de `1` uso defensivo por turno. |
| **TC-C01** | `llm_generated` *(CSV)* | `1` | `0` | `1.00` | `3.46 s` | **`0` / `0`** | **Regresión grave (`2/2 → 0/0`):** el enrutador determinista CSV (`llm_invoked=false`) capturó la consulta y devolvió una tabla de 6 hechizos con coste `4` en lugar de calcular el IPB o detectar la infracción vinculante (`M=4` exige `2–3` acciones, no `1`). |
| **TC-C02** | `llm_generated` | `1` | `0` | `1.00` | `18.51 s` | `1` / `2` | *Regla de Oro del Enfriamiento* exacta (duración `3` → mínimo `4` turnos), pero **filtra la etiqueta interna `Fragmento 5`**. |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `1.90 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `21.54 s` | `2` / `2` | Exacto: **Sí**, genera Ataque de Oportunidad en todos los tipos (incluido Tipo 1) en rango cuerpo a cuerpo, y recuerda correctamente los topes de Tipo 1 (`1d6`/`2d4`, sin estados severos). |
| **TC-D02** | **`temporary_unavailable`** | `0` | `0` | `null` | `40.29 s` | **`0` / `0`** | **Regresión grave (`1/1 → 0/0`):** `invalid_structured_output` en `fidelity_verify` (`rules_rag_fidelity_parse_error` en intentos 1 y 2; respuestas truncadas con `done_reason='length'`, devolviendo `{claim, status, reason, evidence_refs}` plano sin la estructura raíz esperada por `_FidelityAuditOutput`). |
| **TC-D03** | `llm_generated` | `2` | `0` | `0.83` | `37.49 s` | `1` / `1` | Rechaza bien `3d6` y *Aturdido 3 turnos* en Tipo 1, pero fija el IPB válido en `1` (omite `0–1`) y la respuesta **se trunca** por límite de longitud (`done_reason='length'`, `924` chars), quedando cortada a mitad de frase (*"...dentro del rango permitido"*). |
| **TC-E01** | **`temporary_unavailable`** | `0` | `0` | `null` | `48.30 s` | **`0` / `0`** | **Regresión grave (`1/2 → 0/0`):** mismo fallo de parseo estructurado (`extra_forbidden` en `fidelity_verify`, 2 intentos truncados con `done_reason='length'`). |
| **TC-E02** | **`no_data_cutoff`** | `2` | `1` | `0.75` | `52.65 s` | **`0` / `0`** | **Regresión grave (`2/2 → 0/0`):** pese a recuperar evidencia relevante (`max_score=0.75`), `fidelity_verify` rechazó el borrador con `unsupported=1` en ambos intentos y cortó la respuesta. |
| **TC-E03** | **`no_data_cutoff`** | `2` | `3` | `0.83` | `58.11 s` | **`0` / `0`** | **Regresión grave (`1/2 → 0/0`):** pese a recuperar evidencia de alta relevancia (`max_score=0.83`), `fidelity_verify` rechazó el borrador con `unsupported=3` en ambos intentos y cortó la respuesta. |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `29.38 s` | **`2` / `2`** | **Gran mejora vs Corrida 12 (`1/2 → 2/2`):** responde **`42 talentos`** **y** desglosa correctamente los 7 atributos (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`) con el listado completo de nombres. |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `23.17 s` | `1` / `1` | **Mejora de formato vs Corrida 12:** desaparecen las menciones a `fragmento 1/3` y advierte que `v2.0` no figura en el contexto. Sigue comparando dos reglas distintas (emboscadas `v1.0` vs runas `v1.2`). |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `26.31 s` | `2` / `2` | En personaje (Mímir), sin fugas de rutas ni nombres de archivos internos, pidiendo una duda concreta. |

*Veredicto global:* **BLOQUEADO (NO-GO)** tanto en lectura **estricta (`20 / 38 = 52.6 %`)** como en **benevolente (`25 / 38 = 65.8 %`)**, ambas por debajo del umbral `70 %` — aunque el **Bloque A** mantiene **`0 / 3` ceros**.

---

## 3. Comparativa Corrida 12 (`qwen3:4b-q4km`) → Corrida 13 (`qwen3.5:4b`)

| Métrica | Corrida 12 (`qwen3:4b-q4km`) | Corrida 13 (`qwen3.5:4b`) | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `4m 23s` (`262.75 s`) | `8m 13s` (`493.04 s`) | **`+230.29 s` (`+87.6 %`)** |
| `temporary_unavailable` | **`0 / 19`** | **`2 / 19`** (`TC-D02`, `TC-E01`) | Regresión (`+2`) |
| `rules_rag_fidelity_parse_error` | **`0`** | **`4`** | Regresión (`+4`) |
| Truncaciones Ollama (`done_reason='length'`) | `0` | **`5`** | Regresión (`+5`) |
| `no_data_cutoff` (casos LLM) | **`0 / 17`** | **`2 / 16`** (`TC-E02`, `TC-E03`) | Regresión (`+2`) |
| Bloqueos por `output_guard` | **`0 / 19`** | **`0 / 19`** | `=` |
| Aprobados en `attempts=1` (LLM verif.) | `15 / 17` | `11 / 16` | Regresión (`-4`) |
| Fugas de LaTeX / `Fragmento N` / archivos | `0 / 1 (TC-F02) / 0` | `0 / 1 (TC-C02) / 0` | `=` (cambió de caso) |
| Ceros en Bloque A | **`0 / 3`** | **`0 / 3`** | `=` |
| Puntuación estricta | **`27 / 38` (`71.1 %`)** | **`20 / 38` (`52.6 %`)** | **`-18.5 pp`** |
| Puntuación benevolente | **`35 / 38` (`92.1 %`)** | **`25 / 38` (`65.8 %`)** | **`-26.3 pp`** |

---

## 4. Hallazgos accionables

1. **Regresión crítica — incompatibilidad de `qwen3.5:4b` con `fidelity_verify` y límite de tokens (`TC-D02`, `TC-E01`, `TC-D03`):**
   - `qwen3.5:4b` generó JSON plano (`{claim, status, reason, evidence_refs}`) sin la clave raíz que exige `_FidelityAuditOutput` (`extra_forbidden`), provocando `4` errores de parseo y `2` respuestas `temporary_unavailable`.
   - Además, el `done_reason='length'` se disparó `5` veces (`TC-D02` ×2, `TC-E01` ×2 y la respuesta final de `TC-D03`), lo que sugiere que el límite de `num_predict` actual es insuficiente para la verbosidad de `qwen3.5:4b` o que el esquema de salida estructurada requiere `format`/ejemplo JSON más estricto.
   - **Acción:** aumentar el presupuesto de tokens de salida en `fidelity_verify` (y generación), verificar que `OLLAMA_FORMAT` / JSON Schema se esté enviando en `qwen3.5:4b` o considerar revertir temporalmente a `qwen3:4b-q4km` hasta validar la compatibilidad.
2. **Regresión crítica — falsos `no_data_cutoff` del verificador (`TC-E02`, `TC-E03`):**
   - Con evidencia de alta relevancia (`max_score=0.75` y `0.83`), `qwen3.5:4b` marcó afirmaciones como `unsupported` en ambos intentos (`attempts=2`), bloqueando dos respuestas que `qwen3:4b-q4km` sí resolvió.
   - **Acción:** auditar los borradores y `unsupported_claims` de `TC-E02`/`TC-E03` antes de promover `qwen3.5:4b`.
3. **Regresión crítica — falso positivo de enrutado CSV determinista (`TC-C01`):**
   - La consulta *"Calcula el IPB y audita un hechizo de 1 acción con M=4 y sin compensación."* fue interceptada por `MongoCsvTool` (`llm_invoked=false`), devolviendo 6 hechizos de coste `4` en lugar de llegar al subgrafo de reglas.
   - **Acción:** excluir consultas de auditoría/cálculo de `IPB` y parámetros de fórmula (`M=`, `AC=`, `N=`) del atajo determinista de búsqueda por coste CSV.
4. **Fuga de etiqueta interna (`TC-C02`) y extrapolación en `TC-A01`:**
   - Aunque desapareció la fuga `fragmento 1/3` de `TC-F02`, reapareció **`Fragmento 5`** en `TC-C02`. Conviene aplicar saneamiento determinista en post-proceso (`output_guard`) para cualquier patrón `(?i)fragmento\s*\d+`.
   - En `TC-A01`, evitar extrapolar cifras concretas (`10–11 Maná`, `8 turnos`) de otros CSVs cuando el usuario pregunta qué consta en *"la tabla de runas"*, y no decir *"en el CSV"* si el usuario no lo mencionó.
5. **Aspecto positivo destacable de `qwen3.5:4b` (`TC-F01`):**
   - Cuando supera el verificador sin truncarse, ofrece mayor nivel de detalle factual: en `TC-F01` pasó de `1/2` a **`2/2`**, entregando los **`42 talentos`** y el desglose completo por los 7 atributos (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`) con sus nombres exactos.
