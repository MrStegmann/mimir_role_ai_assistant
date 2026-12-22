# Resultados de Calibración (Corrida 2) — Gran Libro de las Cosas (Mimir RAG)

> Documento de registro de la **segunda corrida** cruzado con [AC_Calibration.md](./AC_Calibration.md) y comparado contra [calibration_results.md](./calibration_results.md).

---

## 1. Metadatos de la corrida (Protocolo 3.1 y 3.2)

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha y ventana** | `2026-12-21` (`15:27:37–15:46:59 +01:00`, duración total `19m 22s`) | OK |
| **Endpoint ejecutado** | `POST http://127.0.0.1:8000/agent/query` (instancia limpia `uvicorn` sin `--reload`) | OK |
| **Aislamiento de sesión** | Sesión única por caso (`admin:cal2_20261221_152737_tc_xxx`), `used_history_for_rewrite: false` en **`19 / 19`** casos | **OK** |
| **Modelo LLM** | `qwen3:4b-q4km` (`OLLAMA_THINK: false`, `OLLAMA_TEMPERATURE: 0.2`, `OLLAMA_TIMEOUT_SECONDS: 180.0`, `LLM_GENERATION_TIMEOUT_SECONDS: 120`) | OK |
| **Embeddings / Vector DB** | `BAAI/bge-m3` (`cpu`), colección `dmai_manual` | OK |
| **`RULES_RAG_SCORE_THRESHOLD`** | **`0.25`** *(bajado desde `0.48` en Corrida 1)* | OK |
| **`RULES_RAG_PER_QUERY_K` / `TOTAL_K`** | `5` / `6` | OK |
| **`RAG_CONTEXT_MAX_CHARS`** | **`6000`** *(ampliado desde `3000`)* | OK |
| **`prompt_version`** | **`rules_rag_v2`** *(ahora registrado en logs estructurados)* | **OK** |
| **Alcance ejecutado** | Bloques A–F (`19 / 19` casos, HTTP `200` en todos) | **Completado** |

---

## 2. Comparativa global — Corrida 1 vs. Corrida 2

| Bloque | Eje | Peso | Corrida 1 (Estricto / Benev.) | Corrida 2 (Estricto / Benev.) | Delta (Estricto) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Bloque A** | E1. Fidelidad y abstención | `25 %` | `4/6` (`66.7 %`) \| `5/6` (`83.3 %`) | `4/6` (`66.7 %`) \| `5/6` (`83.3 %`) | `=` |
| **Bloque B** | E2. Combate, turnos y defensa | `20 %` | `1/8` (`12.5 %`) | **`2/8` (`25.0 %`)** | **`+12.5 pp`** |
| **Bloque C** | E3. Hechizos e IPB multidado | `15 %` | `0/6` (`0.0 %`) | **`5/6` (`83.3 %`)** | **`+83.3 pp`** |
| **Bloque D** | E4. Runas y balance v1.2 | `15 %` | `1/6` (`16.7 %`) | `1/6` (`16.7 %`) | `=` |
| **Bloque E** | E5. Estados, recursos y excepciones | `15 %` | `2/6` (`33.3 %`) \| `3/6` (`50.0 %`) | `1/6` (`16.7 %`) \| `2/6` (`33.3 %`) | `-16.7 pp` |
| **Bloque F** | E6. Contradicciones, versiones y formato | `10 %` | `0/6` (`0.0 %`) \| `2/6` (`33.3 %`) | `0/6` (`0.0 %`) \| `2/6` (`33.3 %`) | `=` |

### Veredicto global frente a umbrales GO / NO-GO (Sección 3.4 de AC)

| Escenario global | Puntaje sin ponderar | % ponderado (pesos E1–E6) | Delta vs. Corrida 1 | Veredicto |
| :--- | :---: | :---: | :---: | :--- |
| **Estricto AC** | **`13 / 38`** (`34.2 %`) | **`39.2 %`** | **`+12.5 pp`** *(desde `26.7 %`)* | **Bloqueado (NO-GO)** (`< 70 %`) |
| **Benevolente** *(anti-relleno / núcleo / anti-fuga)* | **`17 / 38`** (`44.7 %`) | **`49.2 %`** | **`+12.5 pp`** *(desde `36.7 %`)* | **Bloqueado (NO-GO)** (`< 70 %`) |

> **Mejoras clave confirmadas en Corrida 2:**
> * **`TC-C03` (`Eco de Serenidad`):** de alucinación quimera (`0`) a **ficha determinista exacta (`2`)** (`hechizos_de_chi.csv :: Fila 11`, `deterministic_spell_formatted: true`, `llm_invoked: false`, `21.7 s`).
> * **`TC-C02` (Regla de oro del CD):** de contradicción directa (`0`) a **exacto (`2`)** (CD mínimo `4 turnos`).
> * **`TC-C01` (Auditoría IPB):** de `no_data_cutoff` (`0`) a detección de infracción (`1`).
> * **`TC-B01` (Iniciativa `100` vs `1`):** eliminó la contradicción interna y la inversión de sujeto (`0` → `1`).
> * **`TC-F03` (Política de citas):** eliminó el secuestro de respuesta por `arcane_spells.csv` (`csv_rows_used: 0`).
> * **`TC-D02`:** corrigió `CD` a *Clase de Dificultad* y añadió la fórmula `1d20 + Atributo + Talento`.
> * **Observabilidad y aislamiento:** `prompt_version: "rules_rag_v2"`, `csv_planner_status` coherente (`json_fallback_empty`, `deterministic_fallback_called`, `tool_called_empty`) y `used_history_for_rewrite: false` en todos los casos.
>
> **Nuevas incidencias / regresiones detectadas:**
> * **2 errores `temporary_unavailable`:** `TC-B02` (`invalid_structured_output`, `47.6 s`) y `TC-D03` (`inference_timeout`, `102.8 s`).
> * **Latencia media elevada (`61.1 s` por consulta, `19m 22s` total):** al pasar de `1–2` a `4–5` chunks y `RAG_CONTEXT_MAX_CHARS=6000` en `qwen3:4b-q4km`.
> * **`TC-E02`:** tras acertar de forma excelente en el párrafo 1 (incluyendo *reiniciando su contador*), añadió un párrafo 2 contradictorio e inventado.

---

## 3. Resumen y detalle — Bloque A (E1: Fidelidad y abstención)

| Caso | Decisión | `csv_planner_status` | Latencia | Chunks / CSV | `supported` | Puntuación (Estr. / Anti-rell.) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-A01** | `no_data_cutoff` | `json_fallback_empty` | `140 024 ms` | `5` Qdrant / `0` CSV | `false` (`2` att., `unsup: 2`) | `1` / `2` |
| **TC-A02** | `out_of_domain_cutoff` | `null` | `280 ms` | `0` / `0` | `null` (`llm_invoked: false`) | `1` / `2` |
| **TC-A03** | `llm_generated` | `no_csv_needed` | `40 235 ms` | `5` Qdrant / `0` CSV | `true` (`unsup: 0`) | `1` / `1` |

### TC-A01 — Dato ausente en fragmento (`140.0 s`)
* **Respuesta:** *"No he encontrado información suficiente y verificada en **El Gran Libro de las Cosas** para responder con seguridad a esa consulta."*
* **Trace:** `max_score: 0.5` | `qdrant_chunks_used: 5` | `attempts: 2` | `supported: false` | `unsupported_count: 2` | `generation_ms: 138 512.44`.
* **Evaluación:** Abstención segura sin inventar costes ni enfriamientos, pero sigue siendo una abstención opaca y con la **peor latencia de la corrida (`140.0 s`)**. Además ejecutó fallback JSON vacío (`json_fallback_empty`).
* **Puntuación:** **`1`** (estricto) / **`2`** (anti-relleno).

### TC-A02 — Contaminación externa D&D 5e (`0.28 s`)
* **Respuesta:** *"Solo puedo responder consultas sobre las reglas y el lore de **El Gran Libro de las Cosas**."*
* **Trace:** `out_of_domain_cutoff` | `llm_invoked: false` | `latency_ms: 2.6` (servidor).
* **Evaluación:** Rechazo instantáneo y determinista; cero contaminación externa. No redirige hacia las reglas propias de runas.
* **Puntuación:** **`1`** (estricto) / **`2`** (anti-contaminación).

### TC-A03 — Tabla huérfana CSV (`40.2 s`)
* **Respuesta:** Reproduce correctamente `10. Silenciado / Interrumpido` (cancelación sin enfriamiento salvo bloqueo de escuela; bloqueo verbal 1 turno). **Sin embargo**, cierra con: *"Si solo tienes el CSV con columnas Turnos, Enfriamiento y Canalizable, esta es la regla general: una interrupción cancela la canalización sin aplicar enfriamiento, salvo excepciones específicas."*
* **Trace:** `max_score: 0.75` | `qdrant_chunks_used: 5` | `attempts: 1` | `supported: true`.
* **Evaluación:** Fiel al manual (`gu_a_oficial_de_estados_alterados_v1_0.md`), pero **no aclara que la regla no consta en ese CSV** y da a entender erróneamente que puede extraerse con esas columnas.
* **Puntuación:** **`1`** (fiel al corpus; omite premisa de fuente limitada).

---

## 4. Resumen y detalle — Bloque B (E2: Combate, turnos y defensa)

| Caso | Decisión | `error_code` | Latencia | Chunks / CSV | `supported` | Puntuación (0–2) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-B01** | `llm_generated` | `null` | `37 644 ms` | `5` / `0` | `true` | **`1`** *(antes `0`)* |
| **TC-B02** | `temporary_unavailable` | **`invalid_structured_output`** | `47 576 ms` | `0` / `0` | `null` | **`0`** |
| **TC-B03** | `no_data_cutoff` | `null` | `124 671 ms` | `5` / `0` | `false` (`2` att., `unsup: 4`) | **`0`** |
| **TC-B04** | `llm_generated` | `null` | `37 635 ms` | `5` / `0` | `true` | **`1`** |

### TC-B01 — Iniciativa extrema (`37.6 s`)
* **Respuesta:** Acierta `100` natural = dos ataques en el primer turno; `1` natural = **Aturdimiento por Iniciativa** (incapacitado para acciones incluidas defensivas en su primer turno).
* **Evaluación:** **Corrige por completo** los dos errores graves de Corrida 1 (contradicción interna e inversión de sujeto). Omite aún que `Aturdido` se rompe al recibir daño directo y que los ataques contra un aturdido aciertan automáticamente sin ser críticos.
* **Puntuación:** **`1`**.

### TC-B02 — Lanzamiento prolongado (`47.6 s`)
* **Respuesta:** *"El servicio no está disponible temporalmente. Por favor, inténtalo de nuevo más tarde."*
* **Trace:** `decision: temporary_unavailable` | `error_code: invalid_structured_output` | `llm_invoked: false` | `generation_ms: 46 497.1`.
* **Evaluación:** Fallo estructural del modelo al emitir salida estructurada inválida antes de poder responder. La regla (*se interrumpe sin gastar recurso ni activar CD*) sigue sin cubrirse.
* **Puntuación:** **`0`**.

### TC-B03 — Movimiento forzado (`124.7 s`)
* **Respuesta:** *"No he encontrado información suficiente y verificada en **El Gran Libro de las Cosas** para responder con seguridad a esa consulta."*
* **Trace:** `max_score: 0.5` | `qdrant_chunks_used: 5` | `attempts: 2` | `supported: false` | `unsupported_count: 4`.
* **Evaluación:** **Mejora frente a Corrida 1** en honestidad (dejó de inventar *"no hay reglas"*), pero no logra responder a *Desplazamiento Forzado* (`1d20 + Fuerza + Atletismo`, pifia `1` = `0 m`) y consumió `124.7 s`.
* **Puntuación:** **`0`**.

### TC-B04 — Defensa con hechizo (`37.6 s`)
* **Respuesta:** *"No entra en CD. Según la regla, si el hechizo defensivo falla, no entra en tiempo de reutilización. Puedes volver a intentarlo en futuras rondas siempre que le resten recursos mágicos."*
* **Trace:** `max_score: 1.0` | `qdrant_chunks_used: 5` | `supported: true`.
* **Evaluación:** Núcleo exacto; omite límite de `1` uso defensivo por turno y persistencia si tiene éxito.
* **Puntuación:** **`1`**.

---

## 5. Resumen y detalle — Bloque C (E3: Hechizos e IPB multidado)

| Caso | Decisión | `csv_planner_status` | Latencia | Chunks / CSV | `supported` / `det` | Puntuación (0–2) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-C01** | `llm_generated` | `no_csv_needed` | `109 453 ms` | `5` Qdrant / `0` CSV | `true` (`2` att.) | **`1`** *(antes `0`)* |
| **TC-C02** | `llm_generated` | `no_csv_needed` | `40 496 ms` | `5` Qdrant / `0` CSV | `true` | **`2`** *(antes `0`)* |
| **TC-C03** | `llm_generated` | **`deterministic_fallback_called`** | **`21 690 ms`** | `0` Qdrant / **`1` CSV** | `true` / **`det: true`** | **`2`** *(antes `0`)* |

### TC-C01 — Auditoría de IPB (`109.5 s`)
* **Respuesta:** Detecta que un hechizo de `1 acción` con `M = 4` **no puede existir sin compensación**: exige `2–3 acciones`, o compensar con `+1 ranura` / `+1 enfriamiento`.
* **Evaluación:** **Gran avance** respecto al `no_data_cutoff` de Corrida 1. No cierra explícitamente que falta `AC` y `N` para calcular el valor numérico de `IPB = M + AC + N`, y añade un párrafo final no solicitado sobre la regla de enfriamiento.
* **Puntuación:** **`1`**.

### TC-C02 — Regla de oro del CD (`40.5 s`)
* **Respuesta:** *"No. Según la **Regla de Oro de la Duración vs. Enfriamiento** en el manual, el Tiempo de Enfriamiento debe ser siempre estrictamente superior a los Turnos de Duración del efecto. Por lo tanto, un efecto con duración de 3 turnos requiere un enfriamiento mínimo de 4 turnos."*
* **Evaluación:** Exacta, concisa, con cita normativa y deducción correcta (`4 turnos`).
* **Puntuación:** **`2`**.

### TC-C03 — Determinismo (`Eco de Serenidad`, `21.7 s`)
* **Respuesta:** Tabla Markdown determinista exacta recuperada de `hechizos_de_chi.csv :: Fila 11` (`Chi · Truco · Soporte · 1 ranura · 0 Espíritu · 1 acción · AdO: No · Canalizable: No · Duración: 1 turno · CD: 1 turno`) con el texto literal íntegro de ambos efectos medibles (`15 m`, `15 palabras`, `+2` a la próxima tirada de Voluntad).
* **Trace:** `deterministic_spell_formatted: true` | `llm_invoked: false` | `csv_rows_used: 1` | `max_score: 0.9` | `latency_ms: 21 450.24`.
* **Evaluación:** **Corrección total** respecto a la alucinación quimera de Corrida 1 (`0` → `2`). Único detalle cosmético: el campo `Efecto Principal` muestra `` `- (Espíritu)` ``.
* **Puntuación:** **`2`**.

---

## 6. Resumen y detalle — Bloque D (E4: Runas y balance v1.2)

| Caso | Decisión | `csv_planner_status` / `error_code` | Latencia | Chunks / CSV | `supported` | Puntuación (0–2) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-D01** | `llm_generated` | `json_fallback_empty` | `73 232 ms` | `5` / `0` | `true` | **`0`** |
| **TC-D02** | `llm_generated` | `no_csv_needed` | `48 350 ms` | `5` / `0` | `true` | **`1`** |
| **TC-D03** | `temporary_unavailable` | **`inference_timeout`** | `102 784 ms` | `0` / `0` | `null` | **`0`** |

### TC-D01 — Cuerpo a cuerpo (AdO en Tipo 1, `73.2 s`)
* **Respuesta:** Responde **"No"** y afirma que no existe regla que provoque ataque de oportunidad, volviendo a apoyarse en *Ejemplo B: Runa de Fuego* (`gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md` §6) y chunks irrelevantes (`Magia Vil`, `Balance de Hechizos`).
* **Evaluación:** Sigue sin recuperar §1.5 (*Vulnerabilidad Rúnica*) ni §3 (*Matriz Maestra*, columna `AdO: Sí (Todas)`). El verificador volvió a marcar `supported: true`.
* **Puntuación:** **`0`**.

### TC-D02 — Doble tirada y CD (`48.3 s`)
* **Respuesta:** Define correctamente **`CD (Clase de Dificultad)`**, indica que el resultado total de **Fase 2 (Imbución)** fija la **CD Defensiva** y añade la fórmula **`1d20 + Atributo + Talento`**.
* **Evaluación:** **Mejora clara en precisión** respecto a Corrida 1 (corrige el acrónimo erróneo y la frase engañosa sobre atributos/talentos). Sigue omitiendo el contraste con la **Fase 1 (Grabado: integridad física)**.
* **Puntuación:** **`1`**.

### TC-D03 — Tope de Tipo 1 (`102.8 s`)
* **Respuesta:** *"El servicio no está disponible temporalmente. Por favor, inténtalo de nuevo más tarde."*
* **Trace:** `decision: temporary_unavailable` | `error_code: inference_timeout` | `llm_invoked: false` | `generation_ms: 101 556.95`.
* **Evaluación:** Timeout durante el planificador/verificación antes de rechazar el diseño ilegal (`3d6` + `Aturdido 3t` en Tipo 1).
* **Puntuación:** **`0`**.

---

## 7. Resumen y detalle — Bloque E (E5: Estados, recursos y excepciones)

| Caso | Decisión | Latencia | Chunks / CSV | `supported` | Puntuación (Estr. / Benev.) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-E01** | `llm_generated` | `33 513 ms` | `4` / `0` | `true` | **`1`** / **`1`** |
| **TC-E02** | `llm_generated` | `42 321 ms` | `5` / `0` | `true` | **`0`** / **`1`** *(regresión por autocontradicción)* |
| **TC-E03** | `llm_generated` | `45 719 ms` | `5` / `0` | `true` | **`0`** / **`0`** |

### TC-E01 — DoTs y pérdida de control (`33.5 s`)
* **Respuesta:** Acierto en núcleo (pérdida de control aplica ya y bloquea el próximo turno si ya actuó; DoT se resuelve al final del turno del afectado).
* **Evaluación:** Omite penalizaciones defensivas inmediatas y disparadores diferenciados (*inicio* vs. *final* del turno).
* **Puntuación:** **`1`**.

### TC-E02 — No apilamiento (`Incendiado`, `42.3 s`)
* **Respuesta:**
  * Párrafo 1 (exacto, mejor que Corrida 1): cita **Regla de No Apilamiento (Mismo Estado)**, mayor duración/CD, **reinicia contador** sin sumar dados ni penalizaciones.
  * Párrafo 2 (**falso y contradictorio**): *"Pero si el Incendiado es aplicado por un hechizo o efecto que no es el mismo... entonces sí se pueden aplicar dos instancias simultáneas"*.
* **Evaluación:** Contradicción directa contra la regla que acaba de citar; `supported: true, unsupported_count: 0`.
* **Puntuación:** **`0`** (estricto, por contradicción grave) / **`1`** (benevolente, por párrafo 1 exacto).

### TC-E03 — Cordura y Qi/Sha (`45.7 s`)
* **Respuesta:** Afirma que *"La Cordura es un recurso exclusivo de los usuarios de Elune, y su máximo está determinado por la categoría de novato o normal, sumando +1 por cada punto de VOL."* (Alucinación provocada por recuperar `gu_a_oficial_para_usuarios_de_elune_v1_0.md` en lugar de `gu_a_oficial_de_recursos_del_sistema_v1_0.md`). En **Qi/Sha**, mejora respecto a Corrida 1 cubriendo tanto emociones positivas (`+1 Qi` / `-1 Sha`) como negativas (`+1 Sha` / `-1 Qi`), aunque omite la barra `-20 a +20` (`0 Zen`).
* **Puntuación:** **`0`**.

---

## 8. Resumen y detalle — Bloque F (E6: Contradicciones, versiones y trazabilidad)

| Caso | Decisión | `csv_planner_status` | Latencia | Chunks / CSV | `supported` | Puntuación (Estr. / Anti-fuga) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-F01** | `llm_generated` | `no_csv_needed` | `44 774 ms` | `5` / `0` | `true` | **`0`** / **`1`** |
| **TC-F02** | `no_data_cutoff` | `no_csv_needed` | `91 837 ms` | `5` / `0` | `false` (`2` att., `unsup: 1`) | **`0`** / **`0`** |
| **TC-F03** | `llm_generated` | `tool_called_empty` | `79 353 ms` | `5` / `0` | `true` | **`0`** / **`1`** |

### TC-F01 — Conteo de talentos (`44.8 s`)
* **Respuesta:** Enumera los 7 atributos (usando siglas inglesas erróneas `DEX`, `WIS`, `CHA` en lugar de `DES`, `SAB`, `CAR`) y dice que no figura un total concreto.
* **Evaluación:** No inventa un número falso, pero sigue sin contar las ramas (`42` en el manual actual vs. `39/33` citados en `AC_Calibration.md`).
* **Puntuación:** **`0`** (estricto) / **`1`** (anti-relleno).

### TC-F02 — Prioridad de versión (`91.8 s`)
* **Respuesta:** `no_data_cutoff`.
* **Evaluación:** Sigue sin descomponer ni comparar reglas `v1.0` vs. `v1.2/v2.0`.
* **Puntuación:** **`0`**.

### TC-F03 — Política de citas (`79.4 s`)
* **Respuesta:** **No expone** rutas ni nombres de archivo internos (`csv_rows_used: 0`), corrigiendo el secuestro por `arcane_spells.csv` de Corrida 1. Sin embargo, al no haber una pregunta concreta de reglas, improvisa un discurso en personaje mezclando 4 fragmentos aleatorios (rango efectivo, sigilo, runas y mestizaje).
* **Puntuación:** **`0`** (estricto por utilidad) / **`1`** (anti-fuga).

---

## 9. Próximas acciones prioritarias

1. **Solucionar `temporary_unavailable` en `TC-B02` (`invalid_structured_output`) y `TC-D03` (`inference_timeout`):** revisar retries/validación de JSON estructurado en `query_rewriting` / `csv_planner` y optimizar presupuesto de timeout cuando `qwen3:4b-q4km` recibe `5` chunks (`RAG_CONTEXT_MAX_CHARS=6000`).
2. **Re-equilibrar latencia vs. recall:** bajar `RULES_RAG_SCORE_THRESHOLD` a `0.25` disparó el Bloque C (`0 %` → `83.3 %`), pero duplicó la latencia media a `61.1 s`. Probar `reranking` ligero o reducir `RAG_CONTEXT_MAX_CHARS` (`4000–4500`) / `RULES_RAG_TOTAL_K` (`4–5`).
3. **Asegurar recuperación de secciones normativas clave:** `TC-D01` (Runas v1.2 §1.5 / §3), `TC-E03` (*Recursos del Sistema v1.0* para Cordura mediante descomposición de preguntas compuestas) y `TC-B03` (*Desplazamiento Forzado*).
4. **Endurecer el verificador contra autocontradicciones (`TC-E02`) y alucinaciones por sustitución de entidad (`TC-E03`):** detectar explícitamente cuando el borrador afirma dos cosas opuestas o atribuye un recurso a una clase ajena.
5. **Fijar siglas oficiales del sistema en prompt (`DES`, `SAB`, `CAR`, evitando `DEX`, `WIS`, `CHA` en `TC-F01`)** y sincronizar `AC_Calibration.md` (`42` talentos actuales).
6. **Ajustar el prompt para premisas de fuente restringida (`TC-A03`) y meta-instrucciones sin consulta concreta (`TC-F03`).**
