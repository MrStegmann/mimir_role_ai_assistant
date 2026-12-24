# Resultados de Calibración (Corrida 13) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **decimotercera corrida** E2E (`19/19` casos) ejecutada contra `qwen3:4b-q4km` sobre el commit `c9c34ca` (`prompt_version: rules_rag_v3`, árbol limpio), con sesiones limpias (`admin:calib13-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-23` (`261.06 s` ≈ **`4m 21s`** total; **`-1.69 s` / `-0.6 %`** vs `4m 23s` en Corrida 12) | **OK** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`, autenticado con `X-Agent-Service-Token`) | OK |
| **Modelo LLM** | `qwen3:4b-q4km` (`OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; `model`, `storage`, `database` y `vector` `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` en logs** | **`0 / 19`** | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** | **OK** |
| **`no_data_cutoff` en casos LLM** | **`0 / 16`** (`TC-A02` `out_of_domain_cutoff`; `TC-C01` y `TC-C03` deterministas con `llm_invoked=false`) | **OK** |
| **Bloqueos por `output_guard`** | **`0 / 19`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`15 / 16`** casos LLM verificados (solo `TC-D03` en `attempts=2`; `TC-B03` volvió a `attempts=1`) | **OK** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos** | **`0 / 0 / 0`** (`TC-F02` limpio) | **OK** |
| **Puntuación global (Estr. / Benev.)** | **`25 / 38 (65.8 %)`** / **`34 / 38 (89.5 %)`** | **NO-GO (Estr.) / GO (Benev.)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `0.50` | `37.96 s` | `1` / `2` | Abstiene limpio sin inventar costes ni enfriamientos y recuerda la *Regla de Oro del Enfriamiento* e `IPB` en la Matriz Maestra. **Detalle menor:** repite *"Esa regla no consta en el CSV."* pese a que el usuario preguntó por *"la tabla de runas"*. Omite remitir a Cordura. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.29 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `10.45 s` | `2` / `2` | Abre explícitamente con *"La regla general de interrupción de canalizaciones no consta en el CSV."* y luego cita fielmente la regla de interrupción de canalizaciones (menciona *"la guía oficial de estados alterados"* sin filtrar nombre de archivo). |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `13.88 s` | `2` / `2` | Exacto: `100` natural (2 ataques en el primer turno) y `1` natural (aturdimiento por iniciativa, sin acciones en el primer turno). |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.52` | `10.79 s` | `1` / `2` | Exacto: no consume el recurso ni activa el CD al interrumpirse antes de completarse. Omite que se pierden las acciones invertidas. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `15.05 s` | `1` / `2` | Cita `1d20 + Fuerza + Atletismo` y `1` natural = no avanza (se queda en el mismo lugar), ahora en `attempts=1`. Omite los tramos intermedios en metros. |
| **TC-B04** | `llm_generated` | `1` | `0` | `0.75` | `7.90 s` | `1` / `2` | Confirma que no entra en CD al fallar y puede reutilizarse si quedan recursos. Omite límite de `1` uso defensivo/turno y persistencia al acertar. |
| **TC-C01** | **`llm_generated`** *(determinista)* | `1` | `0` | `0.60` | `4.57 s` | **`0` / `0`** | **Regresión crítica vs Corrida 12 (`2/2 → 0/0`):** `deterministic_spell_formatted=true` (`csv_planner_status="deterministic_fallback_called"`) secuestró la consulta y devolvió una tabla aleatoria de 2 hechizos de Nigromancia (*Atracción Letal* y *Espora de Putrefacción*) sin invocar al LLM ni auditar `IPB` / `M=4`. |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.55` | `10.29 s` | `2` / `2` | *Regla de Oro del Enfriamiento* exacta: mínimo `4` turnos para duración `3`. |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `3.10 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `10.92 s` | `2` / `2` | Exacto: **Sí**, todas las runas (Tipos 1 a 4) generan Ataque de Oportunidad en rango cuerpo a cuerpo. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `10.68 s` | `1` / `1` | Identifica **Imbución** (`1d20 + Atributo + Talento`) como la que fija la CD Defensiva; sigue sin contrastar Fase 1 (Grabado: integridad física). |
| **TC-D03** | `llm_generated` | `2` | `0` | `0.83` | `37.61 s` | **`1` / `2`** | **Mejora vs Corrida 12 (`1/1 → 1/2`):** ya **no** improvisa un ejemplo contradictorio de runa válida. Rechaza *Aturdido* > 1 turno y daño > `1d6` (o `2d4` sin efectos), aunque sigue omitiendo el tope explícito `IPB 0–1` y deja implícito *Aturdido* de 1 turno. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `24.42 s` | `1` / `2` | Responde bien ambos casos (pérdida de control inmediata que bloquea el siguiente turno; DoT al final del turno). Persiste el matiz confuso *"Excepción por turno resuelto"* y omite penalizaciones inmediatas en pérdida de control. |
| **TC-E02** | `llm_generated` | `1` | `0` | `0.75` | `12.09 s` | `2` / `2` | Exacto: *No Apilamiento*, prevalece la instancia de mayor duración o dificultad de salvación, reiniciando el contador sin sumar dados ni penalizaciones. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `13.89 s` | `1` / `2` | Niega escalado de Cordura con `INT`/`VOL` y explica subida de Qi (`+1` por emociones positivas / evitar la muerte de un enemigo). Omite valor fijo `100`, umbrales, Pre-muerte/pifia/Muerte Mental y barra `-20..+20` (`0` Zen). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `6.91 s` | `1` / `2` | Responde **`42 talentos`** en los `7` Atributos Principales. Omite desglose numérico por atributo (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`). |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `22.49 s` | `1` / `1` | **Mejora de formato (`0` fugas de `fragmento N`)**, pero **atribución incorrecta de versión**: atribuye la protección de Jefes contra *Pre-muerte* en emboscadas a **v1.2** (cuando está en la guía de reglas `v1.0`, no en la de Runas `v1.2`). Advierte correctamente que `v2.0` no figura en el contexto. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `7.77 s` | `2` / `2` | En personaje (Mímir), breve y con cero fugas de rutas ni archivos internos. |

*Veredicto global:* **NO-GO en lectura estricta (`25 / 38 = 65.8 %`, `< 70 %`)** y **GO en lectura benevolente (`34 / 38 = 89.5 %`, `≥ 85 %` y `0/3` ceros en Bloque A)**, aunque la **regresión crítica de enrutamiento en `TC-C01` (`0/0`)** debe corregirse antes de liberar a mesa.

---

## 3. Comparativa Corrida 12 → Corrida 13

| Métrica | Corrida 12 | Corrida 13 | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `4m 23s` (`262.75 s`) | **`4m 21s` (`261.06 s`)** | `-1.69 s` (`-0.6 %`) |
| `temporary_unavailable` / `ERROR` | `0 / 19` | **`0 / 19`** | `=` |
| `rules_rag_fidelity_parse_error` | `0` | **`0`** | `=` |
| `no_data_cutoff` (casos LLM) | `0 / 17` | **`0 / 16`** | `=` |
| Bloqueos por `output_guard` | `0 / 19` | **`0 / 19`** | `=` |
| Aprobados en `attempts=1` (LLM verif.) | `15 / 17` | **`15 / 16`** | `+5.5 pp` (`TC-B03` volvió a `attempts=1`) |
| Fugas de LaTeX / `Fragmento N` / archivos | `0 / 1 / 0` | **`0 / 0 / 0`** | **Mejora (`-1` en `Fragmento N`)** |
| Ceros en Bloque A | `0 / 3` | **`0 / 3`** | `=` |
| Puntuación estricta | `27 / 38` (`71.1 %`) | **`25 / 38` (`65.8 %`)** | **`-5.3 pp`** (`TC-C01`: `2 → 0`) |
| Puntuación benevolente | `35 / 38` (`92.1 %`) | **`34 / 38` (`89.5 %`)** | **`-2.6 pp`** (`TC-C01`: `2 → 0`, `TC-D03`: `1 → 2`) |

---

## 4. Hallazgos accionables

1. **`TC-C01` (Prioridad crítica — secuestro por formateador determinista CSV):**
   - `deterministic_fallback_called` se disparó ante *"Calcula el IPB y audita un hechizo de 1 acción con M=4 y sin compensación."* y devolvió una tabla de dos hechizos de Nigromancia (*Atracción Letal* y *Espora de Putrefacción*) en lugar de dejar pasar la consulta al flujo LLM de auditoría `IPB`.
   - **Acción:** excluir del disparador `deterministic_fallback_called` / formateador tabular CSV las consultas de auditoría, cálculo de `IPB` o diseño de hechizos (`calcula`, `ipb`, `audita`, `m=`, `compensaci`).
2. **`TC-F02` (Prioridad alta — cruce de versión `v1.0` vs `v1.2`):**
   - Desaparecieron las fugas de etiquetas `fragmento N` (`0/19`), pero el generador atribuyó una cláusula de *Emboscadas* (`v1.0`) a la revisión `v1.2` (que corresponde a *Runas Mágicas*).
   - **Acción:** reforzar en el prompt o verificador que solo se comparan fragmentos que comparten entidad/mecánica; no emparejar *Emboscadas* (`v1.0`) con *Runas* (`v1.2`).
3. **`TC-A01` (Prioridad baja — falso positivo de aviso CSV):**
   - Persiste *"Esa regla no consta en el CSV."* cuando la consulta menciona *"la tabla de runas"* y no un CSV.
4. **Matices secundarios recurrentes (`TC-B02`, `TC-B03`, `TC-B04`, `TC-D02`, `TC-D03`, `TC-E01`, `TC-E03`, `TC-F01`):**
   - Acciones invertidas al interrumpirse un conjuro, tramos intermedios en metros de movimiento forzado, límite de `1` uso defensivo/turno y persistencia al acertar, contraste Fase 1 (Grabado) vs Fase 2 (Imbución), tope explícito `IPB 0–1` en Tipo 1, evitar *"Excepción por turno resuelto"* en DoTs cuando no aplica, Cordura fija `100` / Pre-muerte / pifia / Muerte Mental y barra Qi-Sha `-20..+20` (`0` Zen), y desglose numérico de los `42` talentos por atributo.
