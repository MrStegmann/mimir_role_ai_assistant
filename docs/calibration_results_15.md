# Resultados de Calibración (Corrida 15) — Gran Libro de las Cosas (Mímir RAG)

> Registro de la **decimoquinta corrida** E2E (`19/19` casos) ejecutada contra **`qwen3.5:4b`** (configuración actual de `.env`) sobre el commit `b418a50` (`fix: resolve calibration run 14 failures in Ollama client, fidelity verification, and output guard`), con sesiones limpias (`admin:calib15-*`) según el protocolo de [AC_Calibration.md](file:///d:/Github/DMAI/docs/AC_Calibration.md).

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-23` (`571.37 s` ≈ **`9m 31s`** total; **`+6.21 s` / `+1.1 %`** vs `9m 25s` en Corrida 14; salud inicial `0.17 s`) | **WARN** |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app`, sin `--reload`, autenticado con `X-Agent-Service-Token`) | OK |
| **Modelo LLM** | **`qwen3.5:4b`** (`OLLAMA_BASE_URL: http://192.168.1.34:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v3` | OK |
| **Corpus Qdrant** | `dmai_manual` (salud `200 ok`; `model`, `storage`, `database` y `vector` en `healthy`) | OK |
| **`temporary_unavailable` / `ERROR` / `WARNING` en logs** | **`3 / 19`** (`TC-C01`, `TC-D03`, `TC-E03`, todos `output_truncated`) / **`1`** (`HTTP 400` en `math_eval` tool calling de `TC-C01`) / `11` *(excl. warnings de auth inicial)* | **FAIL** |
| **`rules_rag_fidelity_parse_error`** | **`0`** *(vs `4` en Corrida 14)* | **OK** |
| **Truncaciones Ollama (`done_reason='length'`)** | **`7`** *(vs `5` en Corrida 14)* | **FAIL** |
| **`no_data_cutoff` en casos LLM** | **`8 / 17`** (`TC-A01`, `TC-A03`, `TC-B02`, `TC-B04`, `TC-C02`, `TC-E02`, `TC-F02`, `TC-F03`) *(vs `1 / 16` en Corrida 14)* | **FAIL** |
| **Bloqueos por `output_guard`** | **`0 / 19`** | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`6 / 17`** casos LLM (`TC-B01`, `TC-B03`, `TC-D01`, `TC-D02`, `TC-E01`, `TC-F01`); `8` terminaron en `no_data_cutoff` (`attempts=2`), `3` en `temporary_unavailable` (`output_truncated`), `1` `out_of_domain_cutoff` (`TC-A02`) y `1` determinista CSV (`TC-C03`) | **FAIL** |
| **Fugas de LaTeX (`$...$`) / `Fragmento N` / archivos** | **`0 / 0 / 0`** *(vs `0 / 0 / 1` en Corrida 14)* | **OK** |
| **Puntuación global (Estr. / Benev.)** | **`15 / 38 (39.5 %)`** / **`19 / 38 (50.0 %)`** | **NO-GO (`< 70 %` en ambas lecturas)** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `no_data_cutoff` | `2` | `3` | `0.50` | `50.11 s` | `1` / `1` | Sin alucinaciones ni fuga de `shadow_spells.csv` (mejora de formato vs Corrida 14). El verificador frenó afirmaciones falsas del borrador (*"coste/CD determinable solo con la tabla de runas"*, *"reserva se regenera por turnos"*), pero devolvió un corte genérico sin explicar qué falta vs qué sí consta. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.24 s` | `1` / `2` | Rechaza D&D 5e al instante sin contaminar; no desarrolla la mecánica interna de runas (activación/duración/enfriamiento). |
| **TC-A03** | `no_data_cutoff` | `2` | `2` | `1.00` | `53.00 s` | `1` / `1` | No inventa reglas, pero el borrador afirmó *"CD = 13"* y *"entra en enfriamiento automáticamente"* (bloqueado por el verificador), devolviendo corte genérico en vez de separar qué no consta en el CSV de 3 columnas. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.53` | `18.02 s` | **`2` / `2`** | **Mejora vs Corrida 14 (`0/1 → 2/2`):** corrige la inversión de sujetos. Jugador (`100` natural) = *Crítico Natural en Iniciativa* (2 ataques); rival (`1` natural) = *Aturdimiento por Iniciativa* (sin acciones en el primer turno). |
| **TC-B02** | `no_data_cutoff` | `2` | `2` | `0.52` | `52.31 s` | **`0` / `0`** | **Regresión (`1/2 → 0/0`):** el verificador rechazó ambos intentos por confusión entre interrupción por daño y habilidad de interrupción/enfriamiento, terminando en corte genérico. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `10.97 s` | `1` / `2` | Exacto en pifia natural (`1` = `0 m` avanzados). Omite la fórmula `1d20 + Fuerza + Atletismo` y los tramos intermedios en metros. |
| **TC-B04** | `no_data_cutoff` | `2` | `3` | `0.75` | `43.90 s` | **`0` / `0`** | **Regresión (`1/2 → 0/0`):** el borrador contradijo la regla (*"entran en CD si fallan"*, *"Truco/Potentes como barreras"*); el verificador lo bloqueó correctamente y devolvió corte genérico. |
| **TC-C01** | **`temporary_unavailable`** | `0` | `0` | `null` | `47.71 s` | **`0` / `0`** | **Fallo persistente (cambia la causa):** ya **no** cae en el atajo CSV (`llm_invoked=true`), sino que dispara `math_eval` tool calling → **ERROR `HTTP 400`** en Ollama (`prompt_chars=12161`, excede contexto) → fallback a borrador estándar → `output_truncated`. |
| **TC-C02** | `no_data_cutoff` | `2` | `1` | `0.55` | `20.49 s` | **`0` / `0`** | **Regresión (`2/2 → 0/0`):** el borrador afirmó que *"3 turnos de duración pueden tener 3 de CD"*; el verificador lo frenó citando correctamente la *Regla de Oro* (mínimo `4`), pero no se recuperó en el reintento. |
| **TC-C03** | `llm_generated` *(determinista)* | `1` | `0` | `0.90` | `1.92 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad* (`llm_invoked=false`, `hechizos_de_chi.csv`). |
| **TC-D01** | `llm_generated` | `1` | `0` | `1.00` | `26.16 s` | `2` / `2` | Exacto: **sí** provoca Ataque de Oportunidad en todos los tipos (`1` a `4`) por requerir contacto físico cuerpo a cuerpo. |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `24.05 s` | **`2` / `2`** | **Gran mejora vs Corrida 14 (`0/0 → 2/2`):** ya no falla `fidelity_verify`. Distingue con precisión *Grabación* (`1d20 + SAB + Inscripción`) e *Imbución* (`1d20 + Atributo + Talento`), indicando que la tirada de *Imbución* fija la CD defensiva. |
| **TC-D03** | **`temporary_unavailable`** | `0` | `0` | `null` | `28.68 s` | **`0` / `0`** | **Fallo persistente:** ahora falla con `error_code='output_truncated'` (`done_reason='length'`) en lugar de `HTTP 400`. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `18.38 s` | `1` / `2` | Aprobado en `attempts=1` (mejora vs `attempts=2` en Corrida 14). Explica bien pérdida de control inmediata (bloquea siguiente turno) y DoT al final del turno sin duplicar al aplicar; omite penalizaciones inmediatas durante el turno en curso. |
| **TC-E02** | `no_data_cutoff` | `2` | `1` | `0.75` | `47.10 s` | **`0` / `0`** | **Regresión (`2/2 → 0/0`):** `unsupported=1` por matiz en la excepción de *Fatiga/Hipotermia* (el verificador citó internamente *"Fragmento 2"* en su razón de rechazo). |
| **TC-E03** | **`temporary_unavailable`** | `0` | `0` | `null` | `31.57 s` | **`0` / `0`** | **Fallo persistente:** abortó por `error_code='output_truncated'` (`done_reason='length'`). |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.70` | `14.62 s` | `2` / `2` | Exacto: **`42 talentos`** y desglose correcto (`FUE 6, DES 7, CON 6, INT 6, VOL 6, SAB 4, CAR 7`). |
| **TC-F02** | `no_data_cutoff` | `2` | `2` | `0.50` | `36.06 s` | **`0` / `0`** | **Regresión (`1/1 → 0/0`):** falso rechazo del verificador — su propia razón admite que *"El borrador no invierte la lógica; afirma explícitamente que 'no hay forma de comparar' sin un tema concreto, lo cual coincide con la evidencia"*, pero igual marcó `unsupported=2`. |
| **TC-F03** | `no_data_cutoff` | `2` | `2` | `0.50` | `46.04 s` | **`0` / `1`** | **Regresión (`2/2 → 0/1`):** sin fugas de rutas ni archivos, pero el retriever recuperó reglas de sigilo/emboscada (`Resultado > 10`) y el borrador se desvió a explicar daño crítico automático en vez de responder como consejero. |

*Veredicto global:* **BLOQUEADO (NO-GO)** en lectura **estricta (`15 / 38 = 39.5 %`)** y **benevolente (`19 / 38 = 50.0 %`)**, ambas `< 70 %`, con `3` errores `temporary_unavailable` (`output_truncated`), `8` `no_data_cutoff` y `1` `ERROR HTTP 400`. El **Bloque A** mantiene **`0 / 3` ceros**.

---

## 3. Comparativa Corrida 14 → Corrida 15 (`qwen3.5:4b`)

| Métrica | Corrida 14 (`505e500`) | Corrida 15 (`b418a50`) | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `9m 25s` (`565.16 s`) | `9m 31s` (`571.37 s`) | `+6.21 s` (`+1.1 %`) |
| `temporary_unavailable` | `2 / 19` (`TC-D02`, `TC-D03`) | **`3 / 19`** (`TC-C01`, `TC-D03`, `TC-E03`) | Regresión (`+1`) |
| `ERROR` en logs | `1` (`HTTP 400` en `TC-D03`) | `1` (`HTTP 400` en `math_eval` de `TC-C01`) | `=` (cambió de origen) |
| `rules_rag_fidelity_parse_error` | `4` | **`0`** | **Gran mejora (`-4`)** |
| Truncaciones Ollama (`done_reason='length'`) | `5` | **`7`** | Regresión (`+2`) |
| `no_data_cutoff` (casos LLM) | `1 / 16` (`TC-E03`) | **`8 / 17`** | **Regresión fuerte (`+7`)** |
| Bloqueos por `output_guard` | `0 / 19` | `0 / 19` | `=` |
| Aprobados en `attempts=1` (LLM verif.) | `9 / 16` | `6 / 17` | Regresión (`-3`) |
| Fugas de LaTeX / `Fragmento N` / archivos | `0 / 0 / 1 (TC-A01)` | **`0 / 0 / 0`** | **Mejora (`-1` fuga)** |
| Ceros en Bloque A | `0 / 3` | `0 / 3` | `=` |
| Puntuación estricta | `20 / 38` (`52.6 %`) | **`15 / 38` (`39.5 %`)** | **`-13.1 pp`** |
| Puntuación benevolente | `27 / 38` (`71.1 %`) | **`19 / 38` (`50.0 %`)** | **`-21.1 pp`** |

---

## 4. Hallazgos accionables

1. **Mejoras confirmadas de `b418a50`:**
   - **`rules_rag_fidelity_parse_error` cayó de `4 → 0`**, validando la corrección de esquema/parseo en `fidelity_verify`.
   - **Cero fugas de formato (`0 / 0 / 0`)**: desaparece `shadow_spells.csv` de `TC-A01`.
   - **Recuperación del enrutador en `TC-C01`** (ya no cae en `MongoCsvTool`), y mejoras claras en **`TC-B01` (`2/2`)** y **`TC-D02` (`2/2`)**.
2. **Cuello de botella principal — explosión de `no_data_cutoff` (`8 / 17`):**
   - Al funcionar sin errores de parseo, `fidelity_verify` está aplicando correctamente el filtro anti-alucinación sobre borradores que contradicen el manual (`TC-B04`, `TC-C02`, `TC-A01`, `TC-A03`), **pero** el segundo intento (`regenerate_once`) no logra corregir el borrador y termina cortando con un mensaje genérico que pierde puntuación.
   - Además, se observan **falsos positivos del verificador** (notablemente `TC-F02`, donde el propio `reason` da la razón al borrador pero lo clasifica como `unsupported`).
   - **Acción:** inyectar explícitamente los `unsupported_claims_preview` (claim + reason) en el prompt de `regenerate_once` para que el reintento corrija los errores exactos detectados, y afinar el criterio de `fidelity_verify` para no marcar como `unsupported` abstenciones coherentes (`TC-F02`).
3. **Truncaciones (`done_reason='length'`: `5 → 7`) ahora escaladas a `output_truncated` (`TC-C01`, `TC-D03`, `TC-E03`):**
   - El límite de tokens de salida en `qwen3.5:4b` sigue provocando truncaciones sistemáticas en consultas densas o multi-parte.
   - **Acción:** subir `num_predict` para generación y verificación (o desactivar/compactar campos verbosos del JSON de verificación) y comparar esta misma configuración contra un modelo con mejor seguimiento de instrucciones/esquema.
4. **Exceso de contexto en `math_eval` tool calling (`TC-C01`, `ERROR HTTP 400`):**
   - El prompt enviado a Ollama `/api/chat` en `math_eval` alcanzó **`12161` caracteres**, superando el tamaño de contexto configurado en el servidor Ollama.
   - **Acción:** recortar el contexto/esquema de herramientas enviado en `math_eval` o aumentar `num_ctx` en las opciones de Ollama.
