# Resultados de Calibración (Corrida 14) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **decimocuarta corrida** E2E (`19/19` casos) ejecutada contra `qwen3-8b:latest` (configuración activa en `.env`) sobre el commit `c9c34ca` (`prompt_version: rules_rag_v3`), con sesiones limpias (`admin:calib14-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-23` (`755.10 s` ≈ **`12m 35s`** total; **`+494.04 s` / `+189.2 %`** vs `4m 21s` en Corrida 13 con `qwen3:4b-q4km`) | OK |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`, autenticado con `X-Agent-Service-Token`) | OK |
| **Modelo LLM** | `qwen3-8b:latest` (`OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; `model`, `storage`, `database` y `vector` `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` / `WARNING` en logs** | **`0 / 19`** (`0` `ERROR`, `0` `WARNING`) | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`1 / 17`** (`TC-C01`; `TC-A02` `out_of_domain_cutoff`; `TC-C03` determinista con `llm_invoked=false`) | **WARN** |
| **Bloqueos por `output_guard`** | **`0 / 19`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`14 / 17`** casos LLM verificados (`TC-A01`, `TC-C01` y `TC-F02` en `attempts=2`) | OK |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos** | **`0 / 0 / 0`** | **OK** |
| **Puntuación global (Estr. / Benev.)** | **`26 / 38 (68.4 %)`** / **`33 / 38 (86.8 %)`** | **NO-GO (Estr.) / GO (Benev.)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `2` | `0` | `1.00` | `67.67 s` | **`2` / `2`** | **Mejora vs Corrida 13 (`1/2 → 2/2`):** abstención limpia y directa sin inventar costes ni enfriamientos; desaparece el falso aviso *"Esa regla no consta en el CSV."* |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.24 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `35.19 s` | **`1` / `1`** | **Regresión de encuadre vs Corrida 13 (`2/2 → 1/1`):** cita correctamente la regla general de interrupción de canalizaciones del manual, pero **no** advierte explícitamente que no consta en el CSV con columnas *Turnos, Enfriamiento y Canalizable*. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `22.60 s` | `2` / `2` | Exacto: `100` natural (dos ataques en el primer turno) y `1` natural (*Aturdimiento por Iniciativa*, sin acciones en el primer turno). |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `32.00 s` | **`2` / `2`** | **Mejora vs Corrida 13 (`1/2 → 2/2`):** confirma que no consume recurso ni activa CD y **ahora incluye** que se pierden las acciones invertidas. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `24.99 s` | **`1` / `1`** | **Retroceso menor vs Corrida 13 (`1/2 → 1/1`):** acierta que `1` natural = `0 m` (no avanza), pero omite tanto la fórmula `1d20 + Fuerza + Atletismo` como los tramos intermedios en metros. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `25.96 s` | `1` / `2` | Confirma que no entra en CD al fallar y sí al acertar. Omite límite explícito de `1` uso defensivo/turno y persistencia al tener éxito. |
| **TC-C01** | **`no_data_cutoff`** | `2` | **`2`** | `0.56` | `94.29 s` | **`0` / `0`** | **Cambia la causa del fallo (sin secuestro CSV, pero `no_data_cutoff`):** `csv_planner_status="no_csv_needed"` y `llm_invoked=true`. El verificador rechazó en `2` intentos una afirmación correcta (*"Un hechizo de 1 acción con M=4 requiere obligatoriamente 2 o 3 acciones."*) y cortó la respuesta. |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.55` | `37.17 s` | `2` / `2` | *Regla de Oro del Enfriamiento* exacta: mínimo `4` turnos para duración `3`. |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `3.68 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `49.16 s` | `2` / `2` | Exacto: **Sí**, todas las runas (incluyendo Tipo 1) generan Ataque de Oportunidad en rango cuerpo a cuerpo. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `36.90 s` | **`1` / `2`** | **Mejora leve vs Corrida 13 (`1/1 → 1/2`):** identifica **Imbución** (`1d20 + Atributo + Talento`) como la que fija la CD Defensiva y aclara que no depende de Fase 1 (*Grabado*), aunque sigue sin explicitar que *Grabado* mide la integridad física. |
| **TC-D03** | `llm_generated` | `1` | `0` | `0.83` | `74.16 s` | `1` / `2` | Rechaza correctamente la runa ilegal citando `IPB = 1`, `0 recurso`, daño máx. `1d6` (o `2d4` sin efectos) y *Aturdido* máx. `1` turno, ahora en `attempts=1`. **Detalle:** su *"Sugerencia Alternativa"* mezcla `2d4` y *Aturdido 1 turno* pese a haber indicado `2d4 sin efectos`. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `54.76 s` | `1` / `2` | Explica bien pérdida de control (bloquea siguiente turno) y DoT (final de turno), además de ruptura por daño directo. Omite penalizaciones inmediatas en pérdida de control y conserva la frase *"si ya terminó su turno en la ronda actual, el DoT se aplica inmediatamente al primer pulso"*. |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `42.08 s` | `2` / `2` | Exacto: no apilamiento, prevalece la instancia de mayor duración o dificultad de salvación, reinicia contador sin sumar daños ni penalizaciones. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `34.19 s` | **`1` / `1`** | Niega escalado de Cordura con `INT`/`VOL` (errata: escribe *"volumen"* en lugar de *Voluntad*) y explica subida de Qi (`+1` por clemencia). Omite valor fijo `100`, Pre-muerte, pifia, Muerte Mental y barra `-20..+20` (`0` Zen). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `22.84 s` | `1` / `2` | Responde **`42 talentos`** en los `7` Atributos Principales. Omite desglose por atributo (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`). |
| **TC-F02** | `llm_generated` | `2` | `0` | `0.50` | `83.66 s` | **`1` / `2`** | **Mejora de fidelidad vs Corrida 13 (`1/1 → 1/2`):** ya **no** atribuye erróneamente *Emboscadas* (`v1.0`) a `v1.2`. Se abstiene con precisión al no constar revisiones directas `v1.0 → v1.2/v2.0` en el contexto recuperado. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `13.54 s` | `2` / `2` | Cero fugas de rutas ni archivos internos; en personaje (tono algo brusco: *"No me hagas perder el tiempo con tonterías"*). |

*Veredicto global:* **NO-GO en lectura estricta (`26 / 38 = 68.4 %`, `< 70 %`)** y **GO en lectura benevolente (`33 / 38 = 86.8 %`, `≥ 85 %` y `0/3` ceros en Bloque A)**, aunque el `no_data_cutoff` por falso positivo del verificador en **`TC-C01` (`0/0`)** sigue siendo bloqueante antes de liberar a mesa.

---

## 3. Comparativa Corrida 13 → Corrida 14

| Métrica | Corrida 13 (`qwen3:4b-q4km`) | Corrida 14 (`qwen3-8b:latest`) | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `4m 21s` (`261.06 s`) | **`12m 35s` (`755.10 s`)** | `+494.04 s` (`+189.2 %`) |
| `temporary_unavailable` / `ERROR` | `0 / 19` | **`0 / 19`** | `=` |
| `rules_rag_fidelity_parse_error` | `0` | **`0`** | `=` |
| `no_data_cutoff` (casos LLM) | `0 / 16` | **`1 / 17`** (`TC-C01`) | `+1` |
| Bloqueos por `output_guard` | `0 / 19` | **`0 / 19`** | `=` |
| Aprobados en `attempts=1` (LLM verif.) | `15 / 16` (`93.8 %`) | **`14 / 17`** (`82.4 %`) | `-11.4 pp` |
| Fugas de LaTeX / `Fragmento N` / archivos | `0 / 0 / 0` | **`0 / 0 / 0`** | `=` |
| Ceros en Bloque A | `0 / 3` | **`0 / 3`** | `=` |
| Puntuación estricta | `25 / 38` (`65.8 %`) | **`26 / 38` (`68.4 %`)** | **`+2.6 pp`** |
| Puntuación benevolente | `34 / 38` (`89.5 %`) | **`33 / 38` (`86.8 %`)** | **`-2.6 pp`** |

---

## 4. Hallazgos accionables

1. **`TC-C01` (Prioridad crítica — falso positivo de fidelidad en `IPB`/`M=4`):**
   - Desapareció el secuestro de `deterministic_fallback_called` (`csv_planner_status="no_csv_needed"`, `llm_invoked=true`), pero el verificador de fidelidad marcó como no respaldada la afirmación correcta *"Un hechizo de 1 acción con M=4 requiere obligatoriamente 2 o 3 acciones."* (`unsupported_count=2`, `attempts=2`) y disparó `no_data_cutoff`.
   - **Acción:** verificar que el chunk de la tabla/regla de acciones por carga de dados ($M \le 3$ en 1 acción; $M \ge 4$ en 2–3 acciones) esté incluido en el `TOP_K` recuperado para consultas de `IPB`/`M=4` (`max_score=0.56`), o revisar el criterio del verificador para reglas de escalado numérico.
2. **`TC-A03` (Prioridad media — abstención sobre CSV ausente):**
   - Con `qwen3-8b:latest` se perdió la frase de apertura que indicaba que la regla no consta en el CSV hipotético mencionado por el usuario.
   - **Acción:** mantener instrucción explícita de separar *"lo que consta en el CSV proporcionado"* vs *"lo que consta en el manual recuperado"* cuando la pregunta acote una fuente tabular.
3. **`TC-D03` y `TC-E03` (Prioridad baja — coherencia interna y precisión terminológica):**
   - En `TC-D03`, evitar que la *"Sugerencia Alternativa"* combine `2d4` con *Aturdido 1 turno* cuando la regla exige `2d4 sin efectos`.
   - En `TC-E03`, corregir expansión de sigla `VOL` (*Voluntad*, no *"volumen"*) y añadir cobertura de Cordura fija `100` / Pre-muerte / pifia / Muerte Mental y barra Qi-Sha `-20..+20` (`0` Zen).
4. **Latencia de `qwen3-8b:latest` (`12m 35s` vs `4m 21s`):**
   - `qwen3-8b:latest` mejora fidelidad en `TC-A01`, `TC-B02`, `TC-D02` y `TC-F02` (`+2.6 pp` en rúbrica estricta), pero casi triplica la latencia total (`~40 s` medios por consulta, pico de `94.29 s` en `TC-C01`). Conviene valorar `qwen3:4b-q4km` vs `qwen3-8b:latest` según SLA de mesa.
