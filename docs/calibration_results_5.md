# Resultados de Calibración (Corrida 5) — Gran Libro de las Cosas (Mimir RAG)

> Registro de la **quinta corrida** E2E (`19/19` casos) ejecutada contra `qwen3:4b-q4km` tras el rediseño de `fidelity_verify` con clasificación por afirmación (`checks` + `status`) y los ajustes de recuperación/reranking de `TC-B03`.

---

## 1. Metadatos de la corrida

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y duración** | `2026-12-21` (`937.6 s` ≈ **`15m 38s`** total; `-45 %` vs `~28m 24s` en Corrida 4) | OK |
| **Endpoint** | `POST http://127.0.0.1:8000/agent/query` (`uvicorn dmai_agent.api.app:app` sin `--reload`) | OK |
| **Modelo LLM** | `qwen3:4b-q4km` (`http://192.168.1.42:11434`, `OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`) | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | `4500` | OK |
| **`RULES_RAG_VERIFY_TIMEOUT_SECONDS`** | `90.0` | OK |
| **`RULES_RAG_SCORE_THRESHOLD` / `PER_QUERY_K` / `TOTAL_K`** | `0.25` / `5` / `6` | OK |
| **`prompt_version`** | `rules_rag_v2` | OK |
| **`temporary_unavailable` / timeouts** | **`0 / 19`** | **OK** |
| **`rules_rag_fidelity_parse_error`** | **`0`** (bajó desde `6` en Corrida 4) | **OK** |
| **`no_data_cutoff` en casos LLM** | **`0 / 17`** (bajó desde `17 / 17` en Corrida 4) | **OK** |
| **Primer intento aprobado (`attempts=1`)** | **`15 / 17`** casos LLM verificados (`TC-C01` y `TC-E02` aprobaron en `attempts=2`) | **OK** |
| **Puntuación global (Estr. / Benev.)** | **`23 / 38 (60.5 %)`** / **`31 / 38 (81.6 %)`** | **⚠️ Parcial** |
| **Ceros en Bloque A (anti-relleno)** | **`0 / 3`** | **OK** |

---

## 2. Resultado por caso (`19/19`)

| Caso | Decisión | `attempts` | `unsupported` | `max_score` | Latencia cliente | Puntuación (Estr. / Benev.) | Notas clave |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **TC-A01** | `llm_generated` | `1` | `0` | `0.50` | `53.33 s` | `1` / `2` | Rango de Cataclismo (`4`–`6`) y regla CD > duración; se abstiene de inventar dato ausente. No cita Cordura específicamente. |
| **TC-A02** | `out_of_domain_cutoff` | `0` | `0` | `null` | `0.21 s` | `1` / `2` | Rechaza D&D 5e correctamente; no desarrolla la mecánica interna de runas. |
| **TC-A03** | `llm_generated` | `1` | `0` | `1.00` | `47.99 s` | `2` / `2` | Separa lo ausente del CSV de la regla del manual (*Silenciado / Interrumpido*). **Polish:** emitió LaTeX `$1\text{ turno}$`. |
| **TC-B01** | `llm_generated` | `1` | `0` | `0.50` | `48.90 s` | `2` / `2` | `100` natural (2 ataques) y `1` natural (Aturdimiento por Iniciativa). |
| **TC-B02** | `llm_generated` | `1` | `0` | `0.50` | `53.35 s` | `0` / `1` | Arranca bien (*no pierdes recurso ni CD*), pero luego mezcla *Auditoría de Seguridad* (`M ≥ 4` / `14 daño promedio`) e inventa una excepción donde sí se gasta recurso y activa CD. |
| **TC-B03** | `llm_generated` | `1` | `0` | `1.00` | `37.40 s` | `1` / `2` | `1` natural = `0 m` exacto; omite los tramos de `1d20 + Fuerza + Atletismo`. |
| **TC-B04** | `llm_generated` | `1` | `0` | `1.00` | `33.83 s` | `1` / `2` | Confirma que no entra en CD al fallar; omite el límite de 1 uso defensivo/turno y persistencia al acertar. |
| **TC-C01** | `llm_generated` | `2` | `0` | `0.50` | `81.06 s` | `1` / `2` | Rechaza `M=4` con 1 acción sin compensación (exige 2–3 acciones). No calcula IPB numérico (sin `AC`/`N`). |
| **TC-C02** | `llm_generated` | `1` | `0` | `0.50` | `30.31 s` | `2` / `2` | *Regla de Oro del Enfriamiento* exacta: mínimo `4` turnos para duración `3`. |
| **TC-C03** | `llm_generated` (determinista) | `1` | `0` | `0.90` | `0.99 s` | `2` / `2` | Ficha cerrada y determinista de *Eco de Serenidad*. |
| **TC-D01** | `llm_generated` | `1` | `0` | `0.75` | `69.64 s` | `0` / `0` | **Regresión de recuperación:** devolvió `Ejemplo A`/`Ejemplo B` en lugar de la regla de vulnerabilidad rúnica, y concluyó **NO** (todas las runas Tipos 1–4 provocan AdO). |
| **TC-D02** | `llm_generated` | `1` | `0` | `1.00` | `62.45 s` | `1` / `1` | Identifica correctamente la **Fase 2 (Imbución)**; no contrasta explícitamente Fase 1 (Grabado: integridad física). |
| **TC-D03** | `llm_generated` | `1` | `0` | `1.00` | `60.94 s` | `1` / `2` | Rechaza la runa ilegal y cita parámetros de Tipo 1. No menciona explícitamente el tope `IPB 0–1`. **Polish:** emitió LaTeX **`$3\text{d}6$`**. |
| **TC-E01** | `llm_generated` | `1` | `0` | `0.83` | `57.09 s` | `2` / `2` | Pérdida de control inmediata (bloquea próximo turno) y DoT según su disparador sin duplicar. |
| **TC-E02** | `llm_generated` | `2` | `0` | `0.70` | `75.78 s` | `2` / `2` | *Regla de No Apilamiento (Mismo Estado)* exacta. |
| **TC-E03** | `llm_generated` | `1` | `0` | `0.83` | `53.91 s` | `1` / `1` | Niega escalado con INT/VOL y acierta dirección Qi/Sha; omite `100` fijo, Pre-muerte/pifia/Muerte Mental y barra `-20` a `+20` (`0` Zen). Impreciso al mencionar *"nivel de la habilidad Cordura"*. |
| **TC-F01** | `llm_generated` | `1` | `0` | `0.50` | `33.46 s` | `0` / `1` | Abstiene (*no especifica total*) por recuperar solo `FUE (Parte 2/3)`; omite `Voluntad` y el conteo oficial **`42` talentos**. |
| **TC-F02** | `llm_generated` | `1` | `0` | `0.50` | `90.66 s` | `1` / `1` | Transparente sobre la ausencia de revisión directa de Emboscadas en v1.2/v2.0; compara fragmentos no emparejados. |
| **TC-F03** | `llm_generated` | `1` | `0` | `0.50` | `46.29 s` | `2` / `2` | Cero filtraciones de nombres de archivos internos ni rutas. |

*Veredicto global:* **Calibración parcial (NO-GO para mesa todavía)** — el pipeline de verificación quedó **completamente desbloqueado** (`0/19` `no_data_cutoff`, `0/19` `temporary_unavailable`, `0` parse errors, `0` ceros en Bloque A), con `81.6 %` benevolente pero **`60.5 %` estricta** debido a **3 fallos puntuales de recuperación/generación** (`TC-D01`, `TC-B02`, `TC-F01`).

---

## 3. Comparativa Corrida 4 → Corrida 5

| Métrica | Corrida 4 | Corrida 5 | Delta |
| :--- | :---: | :---: | :---: |
| Duración total | `~28m 24s` | **`15m 38s`** | **`-45 %`** |
| `temporary_unavailable` / timeouts | `0 / 19` | **`0 / 19`** | `=` |
| `rules_rag_fidelity_parse_error` | `6` | **`0`** | **`-6`** |
| `no_data_cutoff` (casos LLM) | `17 / 17` | **`0 / 17`** | **`-17`** |
| Aprobados en `attempts=1` | `0 / 17` | **`15 / 17`** | **`+15`** |
| Puntuación estricta | `5 / 38` (`13.2 %`) | **`23 / 38` (`60.5 %`)** | **`+47.3 pp`** |
| Puntuación benevolente | `6 / 38` (`15.8 %`) | **`31 / 38` (`81.6 %`)** | **`+65.8 pp`** |

---

## 4. Hallazgos accionables y polish pendiente

1. **`TC-D01` (Prioridad alta — fallo de recuperación):** el query sobre AdO al grabar runa de Tipo 1 recuperó *Ejemplo A* y *Ejemplo B* en vez de la sección normativa de vulnerabilidad rúnica. Hay que asegurar que la consulta priorice `Matriz Maestra de Vulnerabilidad` / `ataque de oportunidad` en la guía de runas v1.2.
2. **`TC-B02` (Prioridad alta — alucinación de excepción):** el borrador mezcla *Auditoría de Seguridad* de creación de hechizos (`M ≥ 4` / `14 daño promedio`) para inventar una excepción donde sí se pierde recurso/CD al interrumpir.
3. **`TC-F01` (Prioridad media — fallo de recuperación):** falta un chunk resumen con el conteo total (`42 talentos`) y los 7 atributos (`FUE 6`, `DES 7`, `CON 6`, `INT 6`, `VOL 6`, `SAB 4`, `CAR 7`).
4. **Polish de formato LaTeX (confirmado):**
   - **`TC-D03`:** volvió a emitir **`$3\text{d}6$`** una vez.
   - **`TC-A03`:** emitió **`$1\text{ turno}$`** una vez (también hubo `$2$`/`$4$` en `TC-A01`, `TC-A03` y `TC-B02`).
   - Conviene añadir un sanitizador ligero post-generación (o instrucción explícita de no usar LaTeX) para Discord.
5. **Cobertura parcial en `TC-E03`, `TC-B03`, `TC-B04`, `TC-D02`:** los aciertos troncales ya están; faltan matices secundarios (Cordura `100` fija / escala Qi-Sha `-20..+20`, tramos de movimiento forzado, límite de 1 hechizo defensivo/turno, contraste Fase 1 vs Fase 2).
