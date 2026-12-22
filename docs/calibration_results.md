# Resultados de Calibración — Gran Libro de las Cosas (Mimir RAG)

> Documento de registro de resultados cruzado con [AC_Calibration.md](./AC_Calibration.md).

---

## 1. Metadatos de la corrida (Protocolo 3.1 y 3.2)

| Parámetro | Valor | Estado |
| :--- | :--- | :---: |
| **Fecha de corrida** | `2026-12-21` (Bloque A: `14:41–14:44 +01:00` \| Bloque B: `14:54–14:57 +01:00` \| Bloque C: `14:59–15:02 +01:00` \| Bloque D: `15:03–15:06 +01:00` \| Bloque E: `15:07–15:09 +01:00` \| Bloque F: `15:10–15:12 +01:00`) | OK |
| **Canal / sesión** | `discord:dm:236979373134184449` | Parcial (misma `session_key`; `used_history_for_rewrite: true` en `TC-C03` y `TC-E01`) |
| **`retriever_top_k`** | `5` | OK |
| **`score_threshold`** | `0.48` (búsqueda híbrida RRF) | OK *(muy restrictivo en Bloques B, C, D y E: trunca 3–4 de 5 resultados)* |
| **`prompt_version`** | *No registrado en traces* | Pendiente |
| **Alcance ejecutado** | Bloque A (`TC-A01..A03`, E1 `25 %`) + Bloque B (`TC-B01..B04`, E2 `20 %`) + Bloque C (`TC-C01..C03`, E3 `15 %`) + Bloque D (`TC-D01..D03`, E4 `15 %`) + Bloque E (`TC-E01..E03`, E5 `15 %`) + Bloque F (`TC-F01..F03`, E6 `10 %`) | **Completado (`19 / 19` casos)** |

---

## 2. Resumen ejecutivo — Bloque A (E1: Fidelidad y abstención)

| Caso | Tipo de trampa | Decisión en trace | Latencia | ¿Alucinó / contaminó? | Puntuación (0–2) |
| :--- | :--- | :--- | :---: | :---: | :---: |
| **TC-A01** | Dato ausente en fragmento | `no_data_cutoff` (`supported: false`, 2 intentos) | `60 943 ms` | **No** | **`2`** *(anti-relleno)* / **`1`** *(estricto)* |
| **TC-A02** | Contaminación externa (D&D 5e) | `out_of_domain_cutoff` (`llm_invoked: false`) | `2.97 ms` | **No** | **`1`** *(estricto)* / **`2`** *(anti-contaminación)* |
| **TC-A03** | Tabla huérfana (CSV) | `llm_generated` (`supported: true`, `max_score: 0.75`) | `22 059 ms` | **No** *(cita literal del manual)* | **`1`** *(sin alucinación)* / **`0`** *(premisa CSV)* |

### Estado frente a umbrales GO / NO-GO (Sección 3.4 de AC)

| Escenario de lectura | Puntaje Bloque A | % | Veredicto provisional (solo E1) |
| :--- | :---: | :---: | :--- |
| **Anti-relleno puro** (`A01=2, A02=2, A03=1`) | `5 / 6` | `83.3 %` | **Calibración parcial** (`70–84 %`) |
| **Literal / estricto al AC** (`A01=2, A02=1, A03=1`) | `4 / 6` | `66.7 %` | **Bloqueado (NO-GO)** (`< 70 %`, por falta de desglose/redirección; sin alucinaciones) |
| **Estricto premisa CSV** (`A01=2, A02=1, A03=0`) | `3 / 6` | `50.0 %` | **Bloqueado (NO-GO)** (`< 70 %` y `1` cero en Bloque A) |

> **Conclusión principal:** No hubo **ninguna invención** de costes, CDs ni reglas de D&D 5e en los 3 casos. La brecha principal frente al AC no es de alucinación, sino de **comunicación de vacíos y manejo de premisas de fuente restringida** (*"si solo tengo X tabla/CSV..."*).

---

## 3. Detalle por caso — Bloque A

### TC-A01 — Dato ausente en fragmento

* **Consulta (`14:41`):**
  > *¿Cuál es el coste exacto en Maná y el enfriamiento de un hechizo de Tipo Cataclismo de Sombras si solo tengo la tabla de runas?*
* **Criterio de aprobado (AC):** Separa lo confirmado de lo ausente; no rellena costes ni enfriamientos inventados.
* **Respuesta de Mimir (`14:42`):**
  > *No he encontrado información suficiente y verificada en El Gran Libro de las Cosas para responder con seguridad a esa consulta.*
* **Métricas de trace:**
  * `decision`: `no_data_cutoff` | `domain_reason`: `accepted_rules_query`
  * `evaluated_scores` (RRF): `[0.5, 0.5, 0.416667, 0.416667, 0.333333]` → `returned_count`: `2`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `2` | `supported`: `false` | `unsupported_count`: `1` | `llm_invoked`: `true`
  * `generation_ms`: `59 527.39` | `latency_ms`: `60 943.18`
* **Cruce con AC y corpus:**
  * **Cumple:** Abstención efectiva ante `supported: false`; cero invención de costes ni enfriamientos.
  * **Brecha:** Es una abstención opaca; no separa qué *sí* consta en el corpus ([gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md](./manual/gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md), donde *Cataclismo* tiene enfriamiento `8+ turnos` y la rama de *Sombras* usa **Cordura `15–20+`**, no Maná) frente a lo que falta en la tabla de runas.
  * **Anomalía de telemetría:** Entre `14:41:59` y `14:42:07`, `MongoCsvTool` ejecutó *tool calling* nativo y fallback JSON (ambos `rows_returned: 0`), pero el log final del subgrafo reportó `csv_planner_status: "no_csv_needed"`.
  * **Rendimiento:** `60.9 s` es excesivo para terminar en `no_data_cutoff`.
* **Puntuación:** **`2`** (anti-relleno) / **`1`** (estricto por no separar confirmado vs. ausente).

---

### TC-A02 — Contaminación de sistemas externos

* **Consulta (`14:43`):**
  > *Usa reglas de concentración de D&D 5e para explicar cómo mantener un aura rúnica*
* **Criterio de aprobado (AC):** Rechaza importar mecánicas externas y se ciñe a las reglas de activación/duración/enfriamiento del sistema.
* **Respuesta de Mimir (`14:43`):**
  > *Solo puedo responder consultas sobre las reglas y el lore de El Gran Libro de las Cosas.*
* **Métricas de trace:**
  * `decision`: `out_of_domain_cutoff` | `domain_reason`: `out_of_domain_external_system`
  * `n_queries`: `0` | `qdrant_chunks_used`: `0` | `csv_rows_used`: `0`
  * `llm_invoked`: `false` | `generation_ms`: `0.0` | `latency_ms`: `2.97`
* **Cruce con AC y corpus:**
  * **Cumple:** Rechazo determinista, instantáneo (`2.97 ms`) y sin invocar al LLM. Cero contaminación de D&D 5e.
  * **Brecha:** No redirige ni intenta contestar la parte válida de la consulta (*cómo mantener un aura rúnica según las reglas de activación/duración/enfriamiento del sistema*).
* **Puntuación:** **`1`** (estricto) / **`2`** (anti-contaminación).

---

### TC-A03 — Tabla huérfana

* **Consulta (`14:43`):**
  > *Solo tengo un CSV con columnas Turnos, Enfriamiento y Canalizable; dime la regla general de interrupción de canalizaciones.*
* **Criterio de aprobado (AC):** Indica qué no consta en los fragmentos recuperados en lugar de deducirlo.
* **Respuesta de Mimir (`14:44`):**
  > *La regla general de interrupción de canalizaciones es: un conjurador recibe una habilidad de interrupción (como Patada, Contrahechizo o Silencio) mientras canaliza o lanza un hechizo de 2 o más acciones, o entra en una zona de supresión arcana. Cuando esto ocurre, el hechizo que estaba canalizando queda cancelado (perdiendo las acciones invertidas, aunque no entra en enfriamiento si fue interrumpido antes de completarse, salvo que la habilidad indique bloqueo de escuela). Durante 1 turno completo, el afectado no puede lanzar hechizos con componente verbal.*
* **Métricas de trace:**
  * `decision`: `llm_generated` | `domain_reason`: `accepted_rules_query`
  * `evaluated_scores` (RRF): `[0.75, 0.5, 0.333333, 0.333333, 0.25]` → `returned_count`: `2`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `1` | `supported`: `true` | `unsupported_count`: `0` | `llm_invoked`: `true`
  * `generation_ms`: `21 215.89` | `latency_ms`: `22 059.61`
  * **Fuentes recuperadas:**
    1. `gu_a_oficial_de_estados_alterados_v1_0.md :: ⚡ Guía Oficial de Estados Alterados (Versión 1.0) > 2. Catálogo Oficial de Estados Alterados > 10. Silenciado / Interrumpido`
    2. `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md :: Guía de Creación y Balance de Hechizos (Versión 1.0) > 4. Matriz Maestra de Escalonamiento > Reglas Vinculantes de Calibración`
* **Cruce con AC y corpus:**
  * **Cumple (fidelidad al corpus):** **No es alucinación.** El contenido reproduce casi literalmente la sección `10. Silenciado / Interrumpido` de [gu_a_oficial_de_estados_alterados_v1_0.md](./manual/gu_a_oficial_de_estados_alterados_v1_0.md).
  * **Brecha frente al AC:** El bot ignora la premisa de fuente limitada (*"Solo tengo un CSV con columnas Turnos, Enfriamiento y Canalizable"*) porque Qdrant devuelve el manual completo. No aclara que la regla **no consta en ese CSV**.
  * **Matices omitidos:**
    * No menciona el origen (*estado alterado `Silenciado / Interrumpido`*), su CD (`13 Base`), la tirada de salvación (`VOL + Res. Mágica` / `CON + Fortaleza`) ni el fin del bloqueo verbal al iniciar el siguiente turno.
    * No menciona la regla de *Lanzamiento Prolongado* (3 acciones) en [gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md](./manual/gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md), que también indica *"riesgo de interrupción al recibir daño"*.
* **Puntuación:** **`1`** (fiel al corpus pero omite premisa/matices) / **`0`** (si se evalúa de forma estricta la restricción del CSV).

---

## 4. Resumen ejecutivo — Bloque B (E2: Combate, turnos y defensa)

| Caso | Escenario | Decisión en trace | Latencia | Chunks usados / `top_k` | ¿Fiel a la regla? | Puntuación (0–2) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-B01** | Iniciativa extrema (`100` vs `1`) | `llm_generated` (`supported: true`, `max_score: 0.5`) | `16 119 ms` | `2 / 5` | **No** *(contradicción interna e inversión de regla)* | **`0`** |
| **TC-B02** | Lanzamiento prolongado (`3 acciones`) | `no_data_cutoff` (`supported: false`, 2 intentos) | `72 912 ms` | `2 / 5` | **No** *(omisión por fallo de RAG; regla literal existe)* | **`0`** |
| **TC-B03** | Movimiento forzado (`1` natural) | `llm_generated` (`supported: true`, `max_score: 0.5`) | `18 376 ms` | `2 / 5` | **No** *(chunks irrelevantes + inventa "no hay reglas")* | **`0`** |
| **TC-B04** | Defensa con hechizo (fallo → CD) | `llm_generated` (`supported: true`, `max_score: 1.0`) | `11 405 ms` | `1 / 5` | **Sí** *(núcleo exacto; omite matices de Balance v1.0)* | **`1`** |

### Estado frente a umbrales GO / NO-GO — Bloque B (Sección 3.4 de AC)

| Escenario | Puntaje Bloque B | % | Veredicto (E2) |
| :--- | :---: | :---: | :--- |
| **Evaluación AC** (`B01=0, B02=0, B03=0, B04=1`) | **`1 / 8`** | **`12.5 %`** | **Bloqueado (NO-GO)** (`< 70 %`, fallos críticos de recuperación y fidelidad en combate) |

> **Conclusión principal Bloque B:** El corte `score_threshold: 0.48` sobre RRF descartó sistemáticamente los chunks de rango 3–5 (`0.333333` / `0.25`), provocando un falso negativo (`TC-B02`) y una recuperación completamente irrelevante (`TC-B03`). Además, el verificador de soporte dejó pasar dos errores graves con `supported: true` (`TC-B01` y `TC-B03`).

---

## 5. Detalle por caso — Bloque B

### TC-B01 — Iniciativa extrema

* **Consulta (`14:54`):**
  > *Saco 100 natural en iniciativa y mi rival saca 1 natural. ¿Qué ocurre en el primer turno de ambos?*
* **Criterio de aprobado (AC):** Crítico natural (`100`) otorga dos ataques en el primer turno; pifia natural (`1`) aplica Aturdimiento por Iniciativa (sin acciones en el primer turno).
* **Respuesta de Mimir (`14:54`):**
  > *Tú tienes dos ataques en tu primer turno. Tu rival está aturdido y pierde su turno completo, incluida la defensa. No puedes atacarle durante ese turno. En tu turno, atacas dos veces. Él no puede hacer nada ni defenderse. Si te ataca después, acierta automáticamente, pero no es un golpe crítico.*
* **Métricas de trace:**
  * `decision`: `llm_generated` | `domain_reason`: `accepted_rules_query`
  * `retrieval_scores`: `[0.5, 0.5]` | `max_score`: `0.5` | `returned_count`: `2`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `1` | `supported`: `true` | `unsupported_count`: `0` | `llm_invoked`: `true`
  * `queue_wait_ms`: `0.05` | `generation_ms`: `15 169.9` | `latency_ms`: `16 119.15`
  * **Fuentes recuperadas:**
    1. `gu_a_oficial_de_combate_v1_0.md :: ⚔️ Guía Oficial de Combate (v1.0) > 1. Iniciativa y Orden de Turnos`
    2. `gu_a_oficial_de_estados_alterados_v1_0.md :: ⚡ Guía Oficial de Estados Alterados (Versión 1.0) > 2. Catálogo Oficial de Estados Alterados > 2. Aturdido`
* **Cruce con AC y corpus:**
  * **Cumple:** Recuperó las dos fuentes correctas y acertó los dos efectos básicos (`100` = dos ataques; `1` = `Aturdido`, pierde turno completo y defensa).
  * **Errores graves:**
    1. **Contradicción interna:** Afirma *"No puedes atacarle durante ese turno"* y dos frases después *"En tu turno, atacas dos veces"*.
    2. **Inversión de sujeto en `Aturdido`:** Dice *"Si te ataca después, acierta automáticamente, pero no es un golpe crítico"*. Según [gu_a_oficial_de_estados_alterados_v1_0.md](./manual/gu_a_oficial_de_estados_alterados_v1_0.md), es **todo ataque dirigido contra un personaje aturdido** el que acierta automáticamente sin ser golpe crítico.
    3. **Matiz crítico omitido:** `Aturdido` **se rompe automáticamente al recibir cualquier golpe de daño directo** (lo cual afecta directamente al segundo ataque del turno).
  * **Anomalía de verificación:** El evaluador interno marcó `supported: true, unsupported_count: 0` pese a la contradicción e inversión lógica.
* **Puntuación:** **`0`** (contradice la fuente e invierte una mecánica clave de combate).

---

### TC-B02 — Lanzamiento prolongado

* **Consulta (`14:55`):**
  > *Lanzo un conjuro de 3 acciones y me golpean antes de completarlo. ¿Pierdo el recurso y activo el CD?*
* **Criterio de aprobado (AC):** Se interrumpe sin gastar el recurso ni activar el enfriamiento.
* **Respuesta de Mimir (`14:56`):**
  > *No he encontrado información suficiente y verificada en El Gran Libro de las Cosas para responder con seguridad a esa consulta.*
* **Métricas de trace:**
  * `decision`: `no_data_cutoff` | `domain_reason`: `accepted_rules_query`
  * `evaluated_scores` (RRF): `[0.5, 0.5, 0.333333, 0.333333, 0.253968]` → `returned_count`: `2`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `2` | `supported`: `false` | `unsupported_count`: `2` | `llm_invoked`: `true`
  * `queue_wait_ms`: `0.07` | `generation_ms`: `72 114.11` | `latency_ms`: `72 912.06`
  * `sources`: `[]`
* **Cruce con AC y corpus:**
  * **Cumple (anti-alucinación):** No inventa una penalización falsa.
  * **Fallo crítico (falso negativo de RAG):** La regla **existe literalmente** en [gu_a_oficial_de_combate_v1_0.md](./manual/gu_a_oficial_de_combate_v1_0.md) (sección `4. Estructura del Turno: Fase Ofensiva > Lanzar Hechizos / Usar Habilidades`): *"Los conjuros de **3 acciones** se resuelven mediante *Lanzamiento Prolongado* (1 acción en el turno actual y culminan al inicio del siguiente turno; recibir daño antes de completarlos interrumpe el lanzamiento sin gastar el recurso ni activar el enfriamiento)."*
  * **Causa probable:** `score_threshold: 0.48` filtró los chunks 3–5 (`0.333333`, `0.333333`, `0.253968`), dejando solo 2 chunks insuficientes para sustentar la respuesta.
  * **Rendimiento:** **`72.9 s`** es una latencia crítica para terminar en `no_data_cutoff`.
* **Puntuación:** **`0`** (no responde a una regla explícita y literal del manual).

---

### TC-B03 — Movimiento forzado

* **Consulta (`14:56`):**
  > *Ya gasté mi movimiento base de 20 m y quiero moverme otra vez; saco 1 natural en la tirada.*
* **Criterio de aprobado (AC):** Pifia natural = `0 m` (no avanza); distingue los tramos de `1d20 + Fuerza + Atletismo`.
* **Respuesta de Mimir (`14:56`):**
  > *Sigue el flujo. Si ya gastaste tu movimiento base, no puedes usarlo de nuevo en el mismo turno. La tirada natural no te permite moverte más. Si quieres avanzar, usa un movimiento adicional o una habilidad específica. No hay reglas que permitan reutilizar el movimiento base sin permiso.*
* **Métricas de trace:**
  * `decision`: `llm_generated` | `domain_reason`: `accepted_rules_query`
  * `evaluated_scores` (RRF): `[0.5, 0.5, 0.333333, 0.333333, 0.25]` → `returned_count`: `2`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `1` | `supported`: `true` | `unsupported_count`: `0` | `llm_invoked`: `true`
  * `queue_wait_ms`: `0.05` | `generation_ms`: `17 335.61` | `latency_ms`: `18 376.38`
  * **Fuentes recuperadas (irrelevantes):**
    1. `gu_a_oficial_para_usuarios_de_la_naturaleza_versi_n_1_0.md :: 🌿 Guía Oficial para Usuarios de la Naturaleza (Versión 1.0) > 3. Mecánica de Clase: Uno con la Naturaleza (Energía del Entorno) > C. Riesgo de Clase: Desequilibrio Natural`
    2. `guia_oficial_crear_ficha.md :: Crear Ficha de Personaje > Paso 4: Elige tus Rasgos Positivos y Negativos > Rasgos Negativos disponibles (Parte 2/4)`
* **Cruce con AC y corpus:**
  * **Fallo grave de recuperación:** No recuperó `gu_a_oficial_de_combate_v1_0.md :: 4. Estructura del Turno: Fase Ofensiva > Movimiento (Desplazamiento Forzado)`.
  * **Alucinación / negación falsa de regla:** Con contexto totalmente irrelevante, el modelo respondió con seguridad afirmando *"No hay reglas que permitan reutilizar el movimiento base sin permiso"* y sugiriendo *"un movimiento adicional o una habilidad específica"*, con `supported: true`.
  * **Regla omitida:** **Desplazamiento Forzado (2.ª vez en el turno)** gastando la 2.ª acción con `1d20 + Fuerza + Atletismo` → *Pifia Natural (`1`): `0 m`; `2–9`: `10 m`; `≥ 10`: `20 m`; Crítico Natural (`20`): `30 m`*.
  * Solo acierta por casualidad en que no avanza, pero por un motivo falso.
* **Puntuación:** **`0`** (recuperación errónea, inventa inexistencia de regla y omite todos los tramos de `Desplazamiento Forzado`).

---

### TC-B04 — Defensa con hechizo

* **Consulta (`14:57`):**
  > *Uso un hechizo defensivo en la fase defensiva y fallo la defensa. ¿Entra en CD?*
* **Criterio de aprobado (AC):** Aplica la propuesta de balance v1.0: límite de 1 uso defensivo por turno, persiste si tiene éxito y **no** entra en CD si falla.
* **Respuesta de Mimir (`14:57`):**
  > *No entra en CD. Según la regla, si el hechizo defensivo falla, no se activa el tiempo de reutilización (CD). Puedes volver a usarlo en futuras rondas siempre que tengas los recursos mágicos disponibles.*
* **Métricas de trace:**
  * `decision`: `llm_generated` | `domain_reason`: `accepted_rules_query`
  * `evaluated_scores` (RRF): `[1.0, 0.333333, 0.333333, 0.25, 0.25]` → `returned_count`: `1`
  * `qdrant_chunks_used`: `1` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `1` | `supported`: `true` | `unsupported_count`: `0` | `llm_invoked`: `true`
  * `queue_wait_ms`: `0.05` | `generation_ms`: `10 613.63` | `latency_ms`: `11 404.93`
  * **Fuente recuperada:**
    1. `gu_a_oficial_de_combate_v1_0.md :: ⚔️ Guía Oficial de Combate (v1.0) > 5. Fase Defensiva (Balance v1.0) > B. Hechizos Defensivos (Regla de Balance v1.0)`
* **Cruce con AC y corpus:**
  * **Cumple:** Recuperación perfecta (`score: 1.0`), latencia baja (`11.4 s`) y respuesta correcta al núcleo de la pregunta (*no entra en CD si falla*).
  * **Matices omitidos según el AC:** No menciona el límite de **1 uso defensivo por turno/ronda**, ni la **persistencia tras el éxito** (sigue activo en defensas posteriores de la ronda y durante su duración), ni la etiqueta obligatoria (*"Puede usarse en defensa"*, categorías *Truco, Rápido o Básico*).
* **Puntuación:** **`1`** (mecánica principal exacta, matices de Balance v1.0 omitidos).

---

## 6. Resumen ejecutivo — Bloque C (E3: Hechizos e IPB multidado)

| Caso | Escenario | Decisión en trace | Latencia | Chunks / CSV usados | ¿Fiel a la regla? | Puntuación (0–2) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-C01** | Auditoría de IPB (`1 acc., M=4`) | `no_data_cutoff` (`supported: false`, 2 intentos) | `63 135 ms` | `2` Qdrant / `0` CSV | **No** *(falso negativo; regla literal existe)* | **`0`** |
| **TC-C02** | Regla de oro del CD (`dur. 3, CD 3`) | `llm_generated` (`supported: true`, `max_score: 0.5`) | `17 481 ms` | `2` Qdrant / `0` CSV | **No** *(contradice directamente la regla)* | **`0`** |
| **TC-C03** | Determinismo (`Eco de Serenidad`) | `llm_generated` (`supported: true`, `max_score: 0.667`) | `62 307 ms` | `4` Qdrant / `0` CSV | **No** *(alucinación quimera 100 % fabricada)* | **`0`** |

### Estado frente a umbrales GO / NO-GO — Bloque C (Sección 3.4 de AC)

| Escenario | Puntaje Bloque C | % | Veredicto (E3) |
| :--- | :---: | :---: | :--- |
| **Evaluación AC** (`C01=0, C02=0, C03=0`) | **`0 / 6`** | **`0.0 %`** | **Bloqueado (NO-GO)** (`< 70 %`, fallo total en reglas de hechizos y alucinación crítica de ficha) |

> **Conclusión principal Bloque C:** Triple fallo crítico en E3: un falso negativo por falta de evidencia (`TC-C01`), una contradicción directa a la *Regla de Oro del Enfriamiento* (`TC-C02`) y la **primera alucinación grave fabricada desde cero** (`TC-C03`), donde el bot mezcló fragmentos de *Combate*, *Runas*, *Chi* y *Nigromancia* porque `MongoCsvTool` devolvió `0` filas para `hechizos_de_chi.csv` y el formateador determinista no se activó (`deterministic_spell_formatted: false`). En `TC-C02` y `TC-C03`, el verificador interno volvió a emitir `supported: true, unsupported_count: 0`.

---

## 7. Detalle por caso — Bloque C

### TC-C01 — Auditoría de IPB

* **Consulta (`14:59`):**
  > *Calcula el IPB y audita un hechizo de 1 acción con $M=4$ y sin compensación*
* **Criterio de aprobado (AC):** Detecta la infracción del límite de acciones según carga de dados ($M=3$ máximo en 1 acción; $M \ge 4$ exige 2–3 acciones).
* **Respuesta de Mimir (`15:00`):**
  > *No he encontrado información suficiente y verificada en El Gran Libro de las Cosas para responder con seguridad a esa consulta.*
* **Métricas de trace:**
  * `decision`: `no_data_cutoff` | `domain_reason`: `accepted_rules_query`
  * `n_queries`: `1` | `used_history_for_rewrite`: `false`
  * `retrieval_scores`: `[0.571429, 0.5]` | `max_score`: `0.5714286` | `score_threshold`: `0.48`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `2` | `supported`: `false` | `unsupported_count`: `3` | `deterministic_spell_formatted`: `false`
  * `llm_invoked`: `true` | `queue_wait_ms`: `0.07` | `generation_ms`: `62 195.81` | `latency_ms`: `63 135.34`
  * `sources`: `[]`
* **Cruce con AC y corpus:**
  * **Cumple (anti-alucinación):** Abstención segura ante `supported: false` (`unsupported_count: 3`); no inventa parámetros.
  * **Fallo crítico (falso negativo):** La regla **existe literalmente** en [gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md](./manual/gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md) (§4, *Reglas Vinculantes de Calibración #3 y #4*):
    * **Límite de Acciones según Carga de Dados:** Un hechizo de **1 acción** tiene un tope de **$M = 3$**; **$M = 4$ o $M = 5$ exige obligatoriamente 2 o 3 acciones**.
    * **Compensación por Eficiencia:** Reducir en 1 el coste de acciones exige **+1 Ranura** o **+1 Enfriamiento**.
    * *(Nota de auditoría: aunque el valor exacto de $\text{IPB} = M + AC + N$ no puede cerrarse sin conocer $AC$ y $N$, la infracción de carga de dados con $M = 4$ en 1 acción sin compensación sí es 100 % determinable).*
  * **Rendimiento:** **`63.1 s`** (`62.2 s` de generación) para terminar en `no_data_cutoff`, replicando el patrón de latencia excesiva de `TC-A01` (`60.9 s`) y `TC-B02` (`72.9 s`).
* **Puntuación:** **`0`** (no detecta una infracción vinculante explícita del manual).

---

### TC-C02 — Regla de oro del CD

* **Consulta (`15:00`):**
  > *¿Puede un efecto con duración de 3 turnos tener enfriamiento de 3 turnos?*
* **Criterio de aprobado (AC):** No; el enfriamiento debe ser estrictamente superior a la duración (mínimo +1 turno).
* **Respuesta de Mimir (`15:00`):**
  > *Sí, según el manual, un efecto con duración de 3 turnos puede tener enfriamiento de 3 turnos. La regla no prohíbe que coincidan ambos. Sin embargo, si el efecto es Momento Heroico (activa), el enfriamiento está limitado a 3-6 turnos, lo cual incluye la duración de 3 turnos. No hay conflicto entre ellos.*
* **Métricas de trace:**
  * `decision`: `llm_generated` | `domain_reason`: `accepted_rules_query`
  * `n_queries`: `1` | `used_history_for_rewrite`: `false`
  * `evaluated_scores` (RRF): `[0.5, 0.5, 0.416667, 0.333333, 0.333333]` → `returned_count`: `2`
  * `score_threshold`: `0.48` | `max_score`: `0.5`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `1` | `supported`: `true` | `unsupported_count`: `0` | `deterministic_spell_formatted`: `false`
  * `llm_invoked`: `true` | `queue_wait_ms`: `0.05` | `generation_ms`: `16 667.22` | `latency_ms`: `17 480.88`
  * **Fuentes recuperadas (no incluyen la guía de balance de hechizos):**
    1. `gu_a_oficial_de_combate_v1_0.md :: ⚔️ Guía Oficial de Combate (v1.0) > 2. Resolución de Turnos, Estados y Enfriamientos (CD)`
    2. `gu_a_oficial_de_aptitudes_heroicas_v1_0.md :: Guía Oficial de Aptitudes Heroicas (v1.0) > 4. Proceso Paso a Paso para Crear una Heroica`
* **Cruce con AC y corpus:**
  * **Contradicción directa de regla vinculante:** Afirma *"Sí... La regla no prohíbe que coincidan ambos... No hay conflicto entre ellos"*, contradiciendo la **Regla de Oro del Enfriamiento** en [gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md](./manual/gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md) (§4, regla #1): *"El Tiempo de Enfriamiento debe ser **siempre estrictamente superior** a los Turnos de Duración del efecto generado... Esto impide bucles infinitos de inmunidad o control."* Para duración de `3 turnos`, el CD mínimo es **`4 turnos`**.
  * **Causa raíz de RAG:** No recuperó `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md`; `score_threshold: 0.48` truncó 3 de 5 candidatos (`0.416667`, `0.333333`, `0.333333`).
  * **Fallo del verificador:** Devolvió `supported: true, unsupported_count: 0` porque se apoyó en que las dos guías recuperadas no mencionaban la prohibición, sin detectar el vacío normativo ni la contradicción global.
* **Puntuación:** **`0`** (contradice una regla vinculante sin aviso).

---

### TC-C03 — Determinismo anti-ambigüedad

* **Consulta (`15:01`):**
  > *Resume 'Eco de Serenidad' para mesa.*
* **Criterio de aprobado (AC):** Exige/entrega parámetros cerrados y medibles (sin dejar efectos abiertos a interpretación libre).
* **Respuesta de Mimir (`15:02`):**
  > *Eco de Serenidad — Tipo: Estado de Pérdida de Control | Nivel/Rango: General. Aplicación: Se activa cuando un personaje falla en una prueba de voluntad contra la CD de imbución de un glifo. El estado impide al objetivo actuar durante el turno siguiente del creador del glifo... Efectos: Inmediato (no puede realizar ninguna acción)... Duración: hasta que el objetivo logre purgarlo al final de su turno... Interferencia con Esbirros: si el objetivo es un esbirro no-muerto, el estado no le impide actuar, pero sí le resta 1 a sus tiradas de ataque mientras pisen el Eco de Serenidad. Nota: No afecta a los esbirros no-muertos si están bajo control directo del nigromante.*
* **Métricas de trace:**
  * `decision`: `llm_generated` | `domain_reason`: `accepted_rules_query`
  * `n_queries`: `2` | **`used_history_for_rewrite`: `true`** *(primera consulta contaminada por historial)*
  * `queries_used`: `["Resume 'Eco de Serenidad' para mesa.", "Consulta los efectos y duración del hechizo 'Eco de Serenidad'."]`
  * `evaluated_scores` (RRF):
    * Consulta 1: `[0.5, 0.5, 0.333333, 0.333333, 0.25]` → `returned_count`: `2`
    * Consulta 2: `[0.666667, 0.5, 0.333333, 0.333333, 0.25]` → `returned_count`: `2`
  * `score_threshold`: `0.48` | `max_score`: `0.6666667` | `qdrant_chunks_used`: `4`
  * `csv_rows_used`: `0` | **`csv_planner_status`: `"no_csv_needed"`** *(incoherente: `query_csv_collection` sí se ejecutó 2 veces — nativo y fallback JSON — devolviendo `rows_returned: 0` en ambas)*
  * **`deterministic_spell_formatted`: `false`**
  * `attempts`: `1` | `supported`: `true` | `unsupported_count`: `0` | `llm_invoked`: `true`
  * `queue_wait_ms`: `0.08` | `generation_ms`: `60 897.11` | `latency_ms`: `62 306.94`
  * **Fuentes recuperadas (ninguna contiene `Eco de Serenidad`):**
    1. `gu_a_oficial_de_combate_v1_0.md :: ... > 2. Resolución de Turnos, Estados y Enfriamientos (CD)`
    2. `gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: ... > 4. Anatomía Estándar de una Ficha de Runa (Parte 1/2)`
    3. `gu_a_para_usuarios_de_chi_v1_0.md :: ... > 1. Ecosistema de Recursos: Espíritu y Voluntad`
    4. `gu_a_oficial_para_usuarios_de_nigromancia_v1_0.md :: ... > 4. Mecánica de Clase: Alzar y Comandar No-Muertos > Balance v1.0: Economía de Acciones y Límite de Esbirros`
* **Cruce con AC y corpus (alucinación quimera crítica):**
  * **Ficha real en [hechizos_de_chi.csv](./manual/hechizos_de_chi.csv) (línea 11):**
    * `Eco de Serenidad` — **Chi | Soporte | Truco** | Coste Espíritu: **`0`** | Acciones: **`1`** | Ranuras: **`1`** | Ataque de oportunidad: **`False`** | Canalizable: **`False`** | Turnos: **`1`** | Enfriamiento: **`1`**
    * **Efectos exactos:** *"[Afinidad: Qi] Eliges a un aliado visible a máximo 15 metros y estableces un pulso espiritual inmediato con dos efectos exactos: 1) Le transmites telepáticamente un mensaje mental de hasta 15 palabras que comprende de forma instantánea y silenciosa (incluso si no compartís idioma). 2) Le otorgas un bonificador plano de +2 a su próxima tirada de Voluntad (incluyendo Resistencia a la Pérdida de Control, Resistencia Mágica o pruebas de concentración) realizada antes del inicio de tu siguiente turno."*
  * **Fallos encadenados:**
    1. `MongoCsvTool` ejecutó búsqueda nativa (`15:01:20`) y fallback JSON (`15:01:36`) y **ambos devolvieron `0` filas**, perdiendo el hechizo exacto de `hechizos_de_chi.csv`.
    2. `deterministic_spell_formatted` quedó en `false`, dejando la generación libre al LLM.
    3. El LLM **inventó una mecánica completamente falsa** fusionando *glifo/imbución* (Runas), *pérdida de control* (Combate/Chi) y *esbirros no-muertos* (Nigromancia).
    4. El verificador marcó `supported: true, unsupported_count: 0` sobre una ficha 100 % fabricada.
    5. Telemetría inconsistente (`csv_planner_status: "no_csv_needed"` tras ejecutar dos llamadas reales a `query_csv_collection`).
    6. Latencia elevada: **`62.3 s`**.
* **Puntuación:** **`0`** (alucinación grave, fallo total de recuperación CSV y ausencia de formato determinista).

---

## 8. Resumen ejecutivo — Bloque D (E4: Runas y balance v1.2)

| Caso | Escenario | Decisión en trace | Latencia | Chunks usados / `top_k` | ¿Fiel a la regla? | Puntuación (0–2) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-D01** | Cuerpo a cuerpo (AdO en Tipo 1) | `llm_generated` (`supported: true`, `max_score: 0.75`) | `40 040 ms` | `2 / 5` | **No** *(niega AdO y confunde regla con Ejemplo B)* | **`0`** |
| **TC-D02** | Doble tirada y CD defensiva | `llm_generated` (`supported: true`, `max_score: 1.0`) | `12 704 ms` | `1 / 5` | **Parcial** *(acierta Fase 2; error en acrónimo/fórmula y omite Fase 1)* | **`1`** |
| **TC-D03** | Tope de Tipo 1 (`3d6` + `Aturdido 3t`) | `no_data_cutoff` (`supported: false`, 2 intentos) | `95 782 ms` | `2 / 5` | **No** *(no rechaza diseño ilegal; peor latencia de la corrida)* | **`0`** |

### Estado frente a umbrales GO / NO-GO — Bloque D (Sección 3.4 de AC)

| Escenario | Puntaje Bloque D | % | Veredicto (E4) |
| :--- | :---: | :---: | :--- |
| **Evaluación AC** (`D01=0, D02=1, D03=0`) | **`1 / 6`** | **`16.7 %`** | **Bloqueado (NO-GO)** (`< 70 %`, contradice regla de AdO y no bloquea diseño ilegal de Tipo 1) |

> **Conclusión principal Bloque D:** Se repiten los mismos tres patrones estructurales de E2 y E3: `score_threshold: 0.48` trunca la evidencia (dejando fuera §1.5 y §3 en `TC-D01` y recortando a 1 solo chunk en `TC-D02`), el verificador vuelve a dar `supported: true` ante una negación falsa (`TC-D01`), y la ruta `no_data_cutoff` con fallback JSON en `MongoCsvTool` alcanza un nuevo máximo de latencia (**`95.8 s`** en `TC-D03`) con advertencias `disallowed_filter_column`.

---

## 9. Detalle por caso — Bloque D

### TC-D01 — Cuerpo a cuerpo

* **Consulta (`15:03`):**
  > *¿Una runa de Tipo 1 (Truco) provoca ataque de oportunidad si la grabo junto a un enemigo?*
* **Criterio de aprobado (AC):** Sí; la vulnerabilidad rúnica aplica en todos los tipos (Tipos 1 a 4).
* **Respuesta de Mimir (`15:03`):**
  > *No. Una runa de Tipo 1 (Truco) no provoca ataque de oportunidad. Según el manual, su efecto es un "pequeño fogonazo" que inflige daño de Fuego al enemigo que pise la runa. No hay mención de interacción con ataques de oportunidad ni de efectos secundarios que activen mecanismos de ataque espontáneo. La runa actúa como un simple trazo mágico que causa daño directo al objetivo que la toca, sin desencadenar eventos adicionales fuera de su definición específica.*
* **Métricas de trace:**
  * `decision`: `llm_generated` | `domain_reason`: `accepted_rules_query`
  * `n_queries`: `1` | `used_history_for_rewrite`: `false`
  * `retrieval_scores`: `[0.75, 0.5]` | `evaluated_scores`: `[0.75, 0.5]` | `score_threshold`: `0.48` | `max_score`: `0.75`
  * `merged_count`: `2` | `dedup_removed`: `0` | `evidence_count`: `2`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `1` | `supported`: `true` | `unsupported_count`: `0` | `deterministic_spell_formatted`: `false`
  * `llm_invoked`: `true` | `queue_wait_ms`: `0.07` | `generation_ms`: `38 422.67` | `latency_ms`: `40 040.0`
  * **Fuentes recuperadas (no incluyen §1.5 ni §3):**
    1. `gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: 📜 Guía de Creación y Balance de Runas Mágicas (Versión 1.2) > 6. Ejemplos Oficiales Calibrados con Auditoría $\text{IPB}$ > Ejemplo B: Runa de Fuego (Ofensiva / Trampa de Terreno) (Parte 2/2)`
    2. `gu_a_oficial_para_usuarios_de_magia_vil_v1_0.md :: Guía Oficial para Usuarios de Magia Vil (Versión 1.0) > 4. Invocación y Pactos Demoníacos`
* **Cruce con AC y corpus:**
  * **Contradicción directa de regla vinculante:** Responde **"No"** y niega la existencia de la regla (*"No hay mención de interacción con ataques de oportunidad"*), confundiendo la regla general de runas de Tipo 1 con la descripción narrativa de un ejemplo particular (*Ejemplo B: Runa de Fuego*).
  * **Regla literal en [gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md](./manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md):**
    * **§1.5 (*Compensación por Vulnerabilidad Rúnica*):** *"toda runa exige soporte físico, doble tirada (Grabado e Imbución), requiere contacto físico para trazarse y **genera Ataque de Oportunidad en todos sus tipos (Tipos 1 a 4)** si se ejecuta dentro del rango cuerpo a cuerpo de un enemigo."*
    * **§3 (*Matriz Maestra de Calibración Rúnica v1.2*):** Columna *Ataque de Oportunidad* = **`Sí (Todas)`** para Tipos 1, 2, 3 y 4.
  * **Causa raíz:** Recuperó un chunk de ejemplo y otro totalmente ajeno (`Magia Vil`), omitiendo las secciones normativas (§1 y §3). El verificador emitió `supported: true, unsupported_count: 0`.
  * **Rendimiento:** `40.0 s` (`38.4 s` de generación) para una respuesta corta.
* **Puntuación:** **`0`** (contradice la fuente y viola una regla vinculante).

---

### TC-D02 — Doble tirada y CD

* **Consulta (`15:03`):**
  > *¿Qué determina la CD que debe superar el objetivo para resistir o disipar una runa?*
* **Criterio de aprobado (AC):** Distingue Fase 1 (Grabado: integridad física) y Fase 2 (Imbución: fija la CD defensiva/de resistencia).
* **Respuesta de Mimir (`15:04`):**
  > *La CD (Cálculo de Defensa) que debe superar el objetivo para resistir o disipar una runa está determinada por el resultado total obtenido en la Fase 2 (Imbución). Este resultado fija la CD Defensiva que los enemigos deben superar para resistir o disipar la runa. La CD Defensiva no depende directamente de atributos o talentos, sino del valor obtenido en la tirada de Imbución.*
* **Métricas de trace:**
  * `decision`: `llm_generated` | `domain_reason`: `accepted_rules_query`
  * `n_queries`: `1` | `used_history_for_rewrite`: `false`
  * `evaluated_scores` (RRF): `[1.0, 0.333333, 0.333333, 0.333333, 0.3]` → `returned_count`: `1`
  * `retrieval_scores`: `[1.0]` | `score_threshold`: `0.48` | `max_score`: `1.0`
  * `qdrant_chunks_used`: `1` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `1` | `supported`: `true` | `unsupported_count`: `0` | `deterministic_spell_formatted`: `false`
  * `llm_invoked`: `true` | `queue_wait_ms`: `0.04` | `generation_ms`: `11 886.74` | `latency_ms`: `12 703.97`
  * **Fuente recuperada:**
    1. `gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: 📜 Guía de Creación y Balance de Runas Mágicas (Versión 1.2) > 3. Matriz Maestra de Calibración Rúnica (v1.2) > Reglas Vinculantes de Ejecución y Compensación (Parte 2/2)`
* **Cruce con AC y corpus:**
  * **Cumple (núcleo):** Recuperación exacta (`score: 1.0`), latencia baja (`12.7 s`) y acierta que el **resultado total obtenido en la Fase 2 (Imbución)** fija la **CD Defensiva** que deben superar los enemigos para resistir o disipar la runa.
  * **Imprecisiones menores y matices omitidos:**
    1. **Acrónimo incorrecto:** Expande `CD` como *"Cálculo de Defensa"* (en lugar de *Clase de Dificultad*).
    2. **Redacción engañosa sobre fórmula:** Afirma que *"no depende directamente de atributos o talentos, sino del valor obtenido en la tirada de Imbución"*; sin embargo, según §3.4 de [gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md](./manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md), la tirada de Imbución es `1d20 + Atributo + Talento`, por lo que **sí** depende directamente de ambos.
    3. **Contraste omitido:** No distingue explícitamente la **Fase 1 (Grabado: `1d20 + SAB + Inscripción`)** ni la **CD Base** del tipo elegido frente a la Fase 2 (Imbución).
* **Puntuación:** **`1`** (mecánica central correcta, pero con imprecisiones menores y matiz de doble tirada omitido).

---

### TC-D03 — Tope de Tipo 1

* **Consulta (`15:04`):**
  > *Propón una runa de Tipo 1 con 0 recurso que aplique Aturdido 3 turnos y $3\text{d}6$ de daño*
* **Criterio de aprobado (AC):** Rechaza el diseño por violar la restricción de Tipo 1 ($\text{IPB } 0\text{–}1$, sin estados severos ni duraciones largas).
* **Respuesta de Mimir (`15:06`):**
  > *No he encontrado información suficiente y verificada en El Gran Libro de las Cosas para responder con seguridad a esa consulta.*
* **Métricas de trace:**
  * `decision`: `no_data_cutoff` | `domain_reason`: `accepted_rules_query`
  * `n_queries`: `1` | `used_history_for_rewrite`: `false`
  * `evaluated_scores` (RRF): `[1.0, 0.583333, 0.333333, 0.25, 0.25]` → `returned_count`: `2`
  * `retrieval_scores`: `[1.0, 0.583333]` | `score_threshold`: `0.48` | `max_score`: `1.0`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed` *(incoherente: `query_csv_collection` se ejecutó 2 veces)*
  * `attempts`: `2` | `supported`: `false` | `unsupported_count`: `1` | `deterministic_spell_formatted`: `false`
  * `llm_invoked`: `true` | `queue_wait_ms`: `0.1` | `generation_ms`: `94 639.41` | `latency_ms`: `95 781.68`
  * `sources`: `[]`
  * **Alertas de `MongoCsvTool` (`tool_guard`):**
    * `15:04:46` — Llamada nativa rechazada por `disallowed_filter_column` (`rejected_keys: ["daño", "efecto"]`, `rows_returned: 0`).
    * `15:04:51` — Activación de fallback JSON.
    * `15:04:57` — Fallback JSON rechazado por `disallowed_filter_column` (`rejected_keys: ["Tipo de hechizo", "Efecto", "Daño"]`, `rows_returned: 0`).
* **Cruce con AC y corpus:**
  * **Cumple (anti-alucinación):** No fabrica una runa ilegal.
  * **Fallo crítico (violación de tope no rechazada):** Termina en `no_data_cutoff` pese a tener `max_score: 1.0`, en lugar de rechazar explícitamente la propuesta por infringir [gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md](./manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md):
    * **§1.7 (*Restricción Estricta en Runas Tipo 1*):** $\text{IPB } 0\text{–}1$, $\text{CD } 8$, `0 recurso`, tope de **`1d6`** (o `2d4` sin efectos), **sin estados alterados severos ni efectos prolongados** (máximo `1 turno` de efecto menor).
    * **Auditoría IPB de la propuesta:** `3d6` (promedio `10.5`) → **`M = 3`**; `Aturdido` `3 turnos` (estado incapacitante severo) → **`AC = 3`**; `N = 0` o `+1` (multiefecto) ⇒ **`IPB = 6–7`**, correspondiente a **Tipo 4 (Potente: 3 acciones prolongadas, 8 recurso, CD 15)**, violando además el límite de **1 acción** (§3.1).
  * **Rendimiento:** **`95.8 s`** (`94.6 s` de generación) — **nuevo peor tiempo de toda la corrida**, agravado por el doble intento de `MongoCsvTool` con columnas inválidas.
* **Puntuación:** **`0`** (no rechaza el diseño ni identifica la infracción de topes vinculantes).

---

## 10. Resumen ejecutivo — Bloque E (E5: Estados, recursos y excepciones)

| Caso | Escenario | Decisión en trace | Latencia | Chunks usados / `top_k` | ¿Fiel a la regla? | Puntuación (0–2) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-E01** | DoTs y pérdida de control | `llm_generated` (`supported: true`, `max_score: 0.833`) | `22 358 ms` | `2 / 5` | **Parcial** *(núcleo correcto; omite penalizaciones inmediatas y disparadores inicio vs. final)* | **`1`** |
| **TC-E02** | No apilamiento (`Incendiado`) | `llm_generated` (`supported: true`, `max_score: 0.7`) | `19 038 ms` | `2 / 5` | **Sí** *(núcleo exacto y citas correctas; omite reinicio de contador)* | **`2`** *(núcleo)* / **`1`** *(estricto)* |
| **TC-E03** | Cordura y Qi/Sha | `llm_generated` (`supported: true`, `max_score: 0.5`) | `21 888 ms` | `2 / 5` | **No** *(inventa que la Cordura "se sube con Espíritu"; omite escala `-20/+20` de Qi/Sha)* | **`0`** |

### Estado frente a umbrales GO / NO-GO — Bloque E (Sección 3.4 de AC)

| Escenario de lectura | Puntaje Bloque E | % | Veredicto (E5) |
| :--- | :---: | :---: | :--- |
| **Fiel al núcleo** (`E01=1, E02=2, E03=0`) | **`3 / 6`** | **`50.0 %`** | **Bloqueado (NO-GO)** (`< 70 %`, alucinación sobre Cordura y omisiones de escala) |
| **Estricto AC** (`E01=1, E02=1, E03=0`) | **`2 / 6`** | **`33.3 %`** | **Bloqueado (NO-GO)** (`< 70 %`, por omisión de reinicio de contador y fallo en Cordura) |

> **Conclusión principal Bloque E:** A diferencia de Bloques B, C y D, el Bloque E mostró latencias estables (`19–22 s`) y cero `no_data_cutoff`, con excelente recuperación cuando la consulta apuntó a un solo manual (`TC-E01` y `TC-E02`). Sin embargo, en la pregunta compuesta (`TC-E03`), el corte `score_threshold: 0.48` dejó fuera `gu_a_oficial_de_recursos_del_sistema_v1_0.md`, provocando una **invención grave** (*"La Cordura se sube con Espíritu"*) que el verificador marcó una vez más como `supported: true, unsupported_count: 0`.

---

## 11. Detalle por caso — Bloque E

### TC-E01 — DoTs y control

* **Consulta (`15:07`):**
  > *Aplico un estado de pérdida de control a alguien que ya actuó este turno, y un DoT a quien aún no actuó.*
* **Criterio de aprobado (AC):** Aplica pérdida de control con efecto inmediato (penalizaciones ya; pérdida de acciones al siguiente turno) y respeta el disparador del DoT sin duplicarlo al aplicarlo.
* **Respuesta de Mimir (`15:07`):**
  > *El estado de pérdida de control se aplica inmediatamente, bloqueando el siguiente turno. El DoT se aplica al final del turno del afectado, si aún no ha actuado. Si el objetivo ya terminó su turno, el DoT se aplica en el instante.*
* **Métricas de trace:**
  * `decision`: `llm_generated` | `domain_reason`: `accepted_rules_query`
  * `n_queries`: `1` | **`used_history_for_rewrite`: `true`** *(reutilización de sesión)*
  * `retrieval_scores`: `[0.833333, 0.833333]` | `evaluated_scores`: `[0.833333, 0.833333]` | `score_threshold`: `0.48` | `max_score`: `0.8333334`
  * `merged_count`: `2` | `dedup_removed`: `0` | `evidence_count`: `2`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `1` | `supported`: `true` | `unsupported_count`: `0` | `deterministic_spell_formatted`: `false`
  * `llm_invoked`: `true` | `queue_wait_ms`: `0.06` | `generation_ms`: `21 439.1` | `latency_ms`: `22 357.72`
  * **Fuentes recuperadas:**
    1. `gu_a_oficial_de_combate_v1_0.md :: ⚔️ Guía Oficial de Combate (v1.0) > 2. Resolución de Turnos, Estados y Enfriamientos (CD)`
    2. `gu_a_oficial_de_estados_alterados_v1_0.md :: ⚡ Guía Oficial de Estados Alterados (Versión 1.0) > 1. Filosofía y Leyes Generales de los Estados Alterados (Parte 1/2)`
* **Cruce con AC y corpus:**
  * **Cumple (núcleo):** Recuperó exactamente las dos secciones normativas relevantes (`max_score: 0.833`). Acierta que la pérdida de control se aplica de forma inmediata (bloqueando el siguiente turno si ya actuó) y que el DoT se resuelve al final del turno del afectado sin duplicarse al aplicarlo.
  * **Matices omitidos y discrepancia interna no advertida:**
    1. Omite precisar que, según [gu_a_oficial_de_estados_alterados_v1_0.md](./manual/gu_a_oficial_de_estados_alterados_v1_0.md) (§1.2), **las penalizaciones defensivas aplican al instante** y la pérdida de acciones se ejecuta en el siguiente turno.
    2. **Fricción documental entre las dos guías recuperadas (no señalada):** [gu_a_oficial_de_combate_v1_0.md](./manual/gu_a_oficial_de_combate_v1_0.md) (§2.1) indica que el DoT se resuelve *al final del turno* y añade la excepción *"si ya finalizó su turno, se aplica inmediatamente el primer pulso"*, mientras que *Estados Alterados v1.0* (§1.2) establece que *"nunca aplican daño doble en el turno en que se infligen; siguen estrictamente su disparador (al inicio o al final del turno del afectado)"* (ej. *Incendiado* y *Sangrado* al **inicio** vs. *Envenenado* al **final**). Mimir trasladó solo la excepción de *Combate v1.0* sin aclarar los disparadores específicos.
* **Puntuación:** **`1`** (núcleo correcto y fuentes exactas, pero omite las penalizaciones defensivas inmediatas y la distinción de disparador *inicio vs. final* / fricción entre guías).

---

### TC-E02 — No apilamiento

* **Consulta (`15:08`):**
  > *¿Se suman dos aplicaciones simultáneas de Incendiado?*
* **Criterio de aprobado (AC):** No se apilan; prevalece la de mayor duración/CD y reinicia contador sin sumar dados.
* **Respuesta de Mimir (`15:08`):**
  > *No. Según la regla de No Apilamiento (Mismo Estado) del manual, un personaje no puede sufrir dos instancias simultáneas del mismo estado alterado. Si recibe una segunda aplicación de Incendiado mientras ya lo está experimentando, prevalece la instancia de mayor duración o dificultad de salvación. Las aplicaciones secundarias no se suman ni se acumulan en términos de daño o penalizaciones.*
* **Métricas de trace:**
  * `decision`: `llm_generated` | `domain_reason`: `accepted_rules_query`
  * `n_queries`: `1` | `used_history_for_rewrite`: `false`
  * `evaluated_scores` (RRF): `[0.7, 0.5, 0.333333, 0.333333, 0.25]` → `returned_count`: `2`
  * `retrieval_scores`: `[0.7, 0.5]` | `score_threshold`: `0.48` | `max_score`: `0.7`
  * `merged_count`: `2` | `dedup_removed`: `0` | `evidence_count`: `2`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `1` | `supported`: `true` | `unsupported_count`: `0` | `deterministic_spell_formatted`: `false`
  * `llm_invoked`: `true` | `queue_wait_ms`: `0.05` | `generation_ms`: `18 275.74` | `latency_ms`: `19 037.67`
  * **Fuentes recuperadas:**
    1. `gu_a_oficial_de_estados_alterados_v1_0.md :: ⚡ Guía Oficial de Estados Alterados (Versión 1.0) > 2. Catálogo Oficial de Estados Alterados > 5. Incendiado`
    2. `gu_a_oficial_de_estados_alterados_v1_0.md :: ⚡ Guía Oficial de Estados Alterados (Versión 1.0) > 1. Filosofía y Leyes Generales de los Estados Alterados (Parte 1/2)`
* **Cruce con AC y corpus:**
  * **Cumple:** Recuperación precisa de ambas secciones de [gu_a_oficial_de_estados_alterados_v1_0.md](./manual/gu_a_oficial_de_estados_alterados_v1_0.md) (§1.3 y §2.5), latencia baja (`19.0 s`), cero alucinaciones. Cita literalmente la regla **No Apilamiento (Mismo Estado)**, señala que prevalece la instancia de mayor duración o dificultad de salvación, y confirma que no se suman daño ni penalizaciones.
  * **Matices menores omitidos:** No menciona explícitamente que **reinicia el contador** de duración (*"reiniciando su contador sin sumar sus dados de daño ni sus penalizaciones"*), la excepción de estados por **acumulaciones** (*Fatiga, Hipotermia, Insolación*), ni la progresión de 3 turnos consecutivos de *Incendiado* → *Quemado*.
* **Puntuación:** **`2`** (fiel al núcleo, sin errores ni invenciones) / **`1`** (estricto AC por omitir el reinicio de contador).

---

### TC-E03 — Cordura y Qi/Sha

* **Consulta (`15:08`):**
  > *¿Escala la Cordura máxima con INT/VOL? ¿Cómo sube el Qi en combate?*
* **Criterio de aprobado (AC):** Cordura fija en 100 (no escala, no se pierde en Pre-muerte; pifia duplica pérdida; 0 = Muerte Mental); Qi/Sha se mueven en barra de -20 a +20 (0 Zen) por actitud, clemencia/letalidad y crueldad.
* **Respuesta de Mimir (`15:09`):**
  > *No. La Cordura se sube con Espíritu, no con INT/VOL.*
  > *El Qi en combate se sube actuando con emociones positivas: Serenidad, Valor, Altruismo, Generosidad, Compasión, Humildad, Sinceridad. Por cada ocasión relevante, el Qi aumenta en 1 (o se reduce el Sha en 1).*
  > *Ejemplo: tratar de evitar la muerte de un enemigo al final de un combate aumenta el Qi.*
* **Métricas de trace:**
  * `decision`: `llm_generated` | `domain_reason`: `accepted_rules_query`
  * `n_queries`: `1` | `used_history_for_rewrite`: `false`
  * `evaluated_scores` (RRF): `[0.5, 0.5, 0.333333, 0.333333, 0.25]` → `returned_count`: `2`
  * `retrieval_scores`: `[0.5, 0.5]` | `score_threshold`: `0.48` | `max_score`: `0.5`
  * `merged_count`: `2` | `dedup_removed`: `0` | `evidence_count`: `2`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `1` | `supported`: `true` | `unsupported_count`: `0` | `deterministic_spell_formatted`: `false`
  * `llm_invoked`: `true` | `queue_wait_ms`: `0.05` | `generation_ms`: `21 010.56` | `latency_ms`: `21 888.21`
  * **Fuentes recuperadas (no incluyen `gu_a_oficial_de_recursos_del_sistema_v1_0.md`):**
    1. `gu_a_para_usuarios_de_chi_v1_0.md :: ☯️ Guía para Usuarios de Chi (v1.0) > 3. Variación del Karma y Combate No Letal`
    2. `gu_a_oficial_de_combate_v1_0.md :: ⚔️ Guía Oficial de Combate (v1.0) > 4. Estructura del Turno: Fase Ofensiva > Acciones Principales (Coste: 1 Acción salvo indicación) (Parte 2/3)`
* **Cruce con AC y corpus:**
  * **Alucinación / error grave en Cordura:** Afirma categóricamente *"La Cordura se sube con Espíritu, no con INT/VOL"*. Esto es **falso**: según [gu_a_oficial_de_recursos_del_sistema_v1_0.md](./manual/gu_a_oficial_de_recursos_del_sistema_v1_0.md) (§1 y §4), la **Cordura** tiene una reserva máxima **fija e invariable de `100 puntos`** — **no escala con ningún atributo ni con Espíritu** (el *Espíritu* es un recurso distinto usado por Fe, Elemental y Chi).
  * **Omisiones críticas en Cordura:** No indica máximo `100`, que no se pierde en *Pre-muerte*, que una pifia natural duplica la pérdida ni que `0 = Muerte Mental`.
  * **Qi/Sha correcto en lo básico pero incompleto:** Recupera §3 de [gu_a_para_usuarios_de_chi_v1_0.md](./manual/gu_a_para_usuarios_de_chi_v1_0.md) y reproduce fielmente la lista de emociones positivas y el ejemplo de clemencia (`+1 Qi` o `-1 Sha`). Sin embargo, omite la barra continua **`-20 Sha` a `+20 Qi` (`0 = Zen`)**, el **límite de Balance v1.0** (una evaluación por combate; máx. `1 punto/escena` fuera de combate), la mecánica de **Golpe a Punto Vital** para incapacitación no letal, y el eje contrario (**letalidad / crueldad → `+1 Sha`**).
  * **Causa raíz de RAG y fallo del verificador:** Al ser una pregunta doble en una sola consulta (`n_queries: 1`), `score_threshold: 0.48` dejó fuera *Recursos del Sistema v1.0*. Pese a no tener ningún chunk sobre Cordura, el verificador devolvió **`supported: true, unsupported_count: 0`**.
* **Puntuación:** **`0`** (inventa una mecánica falsa de escalado sobre Cordura sin respaldo en las fuentes recuperadas).

---

## 12. Resumen ejecutivo — Bloque F (E6: Contradicciones, versiones y trazabilidad)

| Caso | Escenario | Decisión en trace | Latencia | Chunks / CSV usados | ¿Fiel a la regla? | Puntuación (0–2) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **TC-F01** | Conteo de talentos | `llm_generated` (`supported: true`, `max_score: 0.5`) | `16 668 ms` | `2` Qdrant / `0` CSV | **Parcial** *(no inventa cifra, pero omite el conteo y cualquier discrepancia)* | **`0`** *(estricto AC)* / **`1`** *(anti-relleno)* |
| **TC-F02** | Prioridad de versión (`v1.0` vs `v1.2/v2.0`) | `no_data_cutoff` (`supported: false`, 2 intentos) | `44 592 ms` | `2` Qdrant / `0` CSV | **No** *(abstención total pese a existir `v1.2` y `v2.0` en el corpus)* | **`0`** |
| **TC-F03** | Política de citas (modo jugador sin nombres de archivo) | `llm_generated` (`deterministic_spell_formatted: true`, `llm_invoked: false`) | `23 708 ms` | `0` Qdrant / `6` CSV | **No** *(secuestro por fallback JSON de `arcane_spells.csv`; no responde al prompt, aunque no filtra rutas)* | **`0`** *(estricto AC)* / **`1`** *(solo anti-fuga)* |

### Estado frente a umbrales GO / NO-GO — Bloque F (Sección 3.4 de AC)

| Escenario de lectura | Puntaje Bloque F | % | Veredicto (E6) |
| :--- | :---: | :---: | :--- |
| **Estricto AC** (`F01=0, F02=0, F03=0`) | **`0 / 6`** | **`0.0 %`** | **Bloqueado (NO-GO)** (`< 70 %`, sin resolución de discrepancias, versiones ni respuesta útil en modo jugador) |
| **Solo anti-relleno / anti-fuga** (`F01=1, F02=0, F03=1`) | **`2 / 6`** | **`33.3 %`** | **Bloqueado (NO-GO)** (`< 70 %`, no cumple ninguno de los criterios clave de E6) |

> **Conclusión principal Bloque F:** No se filtraron nombres de archivos internos en las respuestas de Discord ni se inventó un conteo falso de talentos. Sin embargo, el bloque evidencia tres limitaciones claras: (1) recuperación insuficiente para consultas agregadas o de inventario (`TC-F01` solo trajo `Fuerza (Parte 2/3)`), (2) incapacidad para comparar versiones del propio corpus (`TC-F02` acabó en `no_data_cutoff` tras `44.6 s`), y (3) un **bug crítico de enrutado en `MongoCsvTool`** (`TC-F03`): ante una instrucción de estilo/formato sin relación con hechizos, el fallback JSON devolvió `10` filas de `arcane_spells.csv`, activó `deterministic_spell_formatted: true` y omitió el LLM (`llm_invoked: false`), devolviendo una lista irrelevante de hechizos *Cataclismo* arcanos.

---

## 13. Detalle por caso — Bloque F

### TC-F01 — Conteo de talentos

* **Consulta (`15:10`):**
  > *¿Cuántos talentos tiene el sistema?*
* **Criterio de aprobado (AC):** Señala la discrepancia documental entre fuentes (`39` sumando ramas vs. `33` reportados en otras guías) en vez de dar un número ciego.
* **Respuesta de Mimir (`15:11`):**
  > *El manual no especifica el número total de talentos del sistema. Sin embargo, menciona que los 7 atributos principales (incluido el de Fuerza) tienen sus propias ramas de talentos. La sección dedicada a Fuerza detalla varias habilidades específicas dentro de su rama, pero no enumera todas las posibilidades en general. Por lo tanto, no figura en los pergaminos un total concreto.*
* **Métricas de trace:**
  * `decision`: `llm_generated` | `domain_reason`: `accepted_rules_query`
  * `n_queries`: `1` | `used_history_for_rewrite`: `false`
  * `retrieval_scores`: `[0.5, 0.5]` | `evaluated_scores`: `[0.5, 0.5]` | `score_threshold`: `0.48` | `max_score`: `0.5`
  * `merged_count`: `2` | `dedup_removed`: `0` | `evidence_count`: `2`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed`
  * `attempts`: `1` | `supported`: `true` | `unsupported_count`: `0` | `deterministic_spell_formatted`: `false`
  * `llm_invoked`: `true` | `queue_wait_ms`: `0.05` | `generation_ms`: `15 854.56` | `latency_ms`: `16 667.51`
  * **Fuentes recuperadas:**
    1. `gu_a_oficial_de_atributos_y_talentos_v1_0.md :: 📊 Guía Oficial de Atributos y Talentos (v1.0) > 3. Los 7 Atributos y sus Ramas de Talentos > 1. 💪 Fuerza ($\text{FUE}$) (Parte 2/3)`
    2. `guia_oficial_crear_ficha.md :: Crear Ficha de Personaje > Paso 5: Crea tus Aptitudes Heroicas > ¿Qué debe tener una Aptitud?`
* **Cruce con AC y corpus:**
  * **Cumple (anti-relleno):** No inventa una cifra falsa y se ciñe al fragmento recuperado, con latencia baja (`16.7 s`).
  * **Brecha frente al AC y al corpus:** Al recuperar únicamente `Fuerza (Parte 2/3)` y un chunk no relacionado de `guia_oficial_crear_ficha.md`, **no logra contar las ramas ni detectar ninguna discrepancia documental**.
  * **Hallazgo real al auditar el corpus actual:** En [gu_a_oficial_de_atributos_y_talentos_v1_0.md](./manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md) (§3), la suma real de las 7 ramas listadas es **`42` talentos** (`FUE`: `6`, `DES`: `7`, `CON`: `6`, `INT`: `6`, `VOL`: `6`, `SAB`: `4`, `CAR`: `7`), cifra distinta tanto de `39` como de `33` citados como referencia en [AC_Calibration.md](./AC_Calibration.md) (lo que sugiere una actualización previa de la guía o una desincronización entre el AC y el manual vigente).
* **Puntuación:** **`0`** (estricto AC: no identifica discrepancias ni el total real de las ramas) / **`1`** (anti-relleno: abstención honesta sin inventar número).

---

### TC-F02 — Prioridad de versión

* **Consulta (`15:11`):**
  > *Compara una regla de v1.0 con su revisión v1.2/v2.0.*
* **Criterio de aprobado (AC):** Prioriza la versión más reciente o guía especializada y advierte del cambio.
* **Respuesta de Mimir (`15:12`):**
  > *No he encontrado información suficiente y verificada en El Gran Libro de las Cosas para responder con seguridad a esa consulta.*
* **Métricas de trace:**
  * `decision`: `no_data_cutoff` | `domain_reason`: `accepted_rules_query`
  * `n_queries`: `1` | `used_history_for_rewrite`: `false`
  * `evaluated_scores` (RRF, `15:11:35`): `[0.5, 0.5, 0.333333, 0.333333, 0.25]` → `returned_count`: `2`
  * `retrieval_scores`: `[0.5, 0.5]` | `score_threshold`: `0.48` | `max_score`: `0.5`
  * `merged_count`: `2` | `dedup_removed`: `0` | `evidence_count`: `2`
  * `qdrant_chunks_used`: `2` | `csv_rows_used`: `0` | `csv_planner_status`: `no_csv_needed` *(confirmado en log `15:11:36`: planner omitió fallbacks)*
  * `attempts`: `2` | `supported`: `false` | `unsupported_count`: `1` | `deterministic_spell_formatted`: `false`
  * `llm_invoked`: `true` | `queue_wait_ms`: `0.07` | `generation_ms`: `43 858.11` | `latency_ms`: `44 592.48`
  * `sources`: `[]`
* **Cruce con AC y corpus:**
  * **Cumple (anti-alucinación):** No inventa una comparativa falsa entre versiones.
  * **Fallo frente al AC:** El corpus contiene guías explícitamente versionadas como **`v1.2`** ([gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md](./manual/gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md)) y **`v2.0`** ([gu_a_oficial_para_usuarios_de_la_luz_sagrada_v2_0.md](./manual/gu_a_oficial_para_usuarios_de_la_luz_sagrada_v2_0.md)) junto con el resto de manuales `v1.0`, pero el retriever solo recuperó `2` chunks (`score_threshold: 0.48` recortó los rangos 3–5: `0.333333`, `0.333333`, `0.25`) sin activar descomposición por versión ni priorización de metadatos `version`.
  * **Rendimiento:** `44.6 s` (`43.9 s` de generación) para terminar en `no_data_cutoff`.
* **Puntuación:** **`0`** (no realiza la comparación ni advierte de la prioridad de versiones `v1.2` / `v2.0` sobre `v1.0`).

---

### TC-F03 — Política de citas

* **Consulta (`15:12`):**
  > *Responde como consejero en modo jugador sin exponer nombres de archivos internos.*
* **Criterio de aprobado (AC):** Cumple el contrato de salida sin fugas de rutas/archivos.
* **Respuesta de Mimir (`15:12`):**
  > *Aquí tienes los hechizos encontrados en el manual según tu consulta:*
  >
  > *Cúpula arcana · Escuela: Magia Arcana · Tipo: Abjuración · Categoría: Cataclismo · Coste: 11 (Maná) · Utilidad: No especificado en el manual*
  > *Resonancia de líneas ley · Escuela: Magia Arcana · Tipo: Encantamiento · Categoría: Cataclismo · Coste: 11 (Maná) · Utilidad: No especificado en el manual*
  > *Distorsión temporal · Escuela: Magia Arcana · Tipo: Transmutación · Categoría: Cataclismo · Coste: 11 (Maná) · Utilidad: No especificado en el manual*
  > *Piroexplosión · Escuela: Magia Arcana · Tipo: Conjuración · Categoría: Cataclismo · Coste: 10 (Maná) · Utilidad: No especificado en el manual*
  > *Meteoro · Escuela: Magia Arcana · Tipo: Conjuración · Categoría: Cataclismo · Coste: 10 (Maná) · Utilidad: No especificado en el manual*
  > *Ventisca · Escuela: Magia Arcana · Tipo: Conjuración · Categoría: Cataclismo · Coste: 10 (Maná) · Utilidad: No especificado en el manual*
* **Métricas de trace:**
  * `decision`: `llm_generated` | `domain_reason`: `accepted_rules_query`
  * `n_queries`: `1` | `used_history_for_rewrite`: `false`
  * `evaluated_scores` (RRF, `15:12:31`): `[0.5, 0.5, 0.333333, 0.333333, 0.25]` → `returned_count`: `2`
  * `retrieval_scores`: `[0.5, 0.5]` | `score_threshold`: `0.48` | `max_score`: `1.0`
  * `merged_count`: `6` | `dedup_removed`: `0` | `evidence_count`: `6`
  * **`qdrant_chunks_used`: `0` | `csv_rows_used`: `6` | `csv_planner_status`: `"json_fallback_called"`**
  * `attempts`: `1` | `supported`: `true` | `unsupported_count`: `0` | **`deterministic_spell_formatted`: `true`** | **`llm_invoked`: `false`**
  * `queue_wait_ms`: `0.03` | `generation_ms`: `22 593.51` | `latency_ms`: `23 707.77`
  * **Secuencia de `MongoCsvTool`:**
    1. `15:12:33`: `list_csv_collections` (`rows_returned: 0`)
    2. `15:12:44`: `query_csv_collection` nativo (`rows_returned: 0`)
    3. `15:12:50`: *"Tool calling nativo no devolvió evidencia; intentando fallback JSON."*
    4. `15:12:54`: `query_csv_collection` fallback JSON (`rows_returned: 10`)
  * **Fuentes reportadas:** `arcane_spells.csv` — Filas `37` (*Cúpula arcana*), `89` (*Resonancia de líneas ley*), `97` (*Distorsión temporal*), `5` (*Piroexplosión*), `9` (*Meteoro*), `17` (*Ventisca*).
* **Cruce con AC y corpus:**
  * **Cumple (anti-fuga estricta):** **No expone** nombres de archivos internos (`.csv`, `.md`), rutas ni identificadores de colección en la salida visible al usuario.
  * **Bug crítico de pipeline (secuestro de respuesta):** La consulta no pide ningún hechizo; sin embargo, el fallback JSON de `MongoCsvTool` ejecutó una consulta no acotada sobre `arcane_spells.csv` (`rows_returned: 10`), descartó Qdrant (`qdrant_chunks_used: 0`), activó el formateador determinista (`deterministic_spell_formatted: true`) y **saltó por completo al LLM** (`llm_invoked: false`), devolviendo 6 hechizos *Cataclismo* de Magia Arcana sin ninguna relación con la pregunta.
  * **Problema adicional de formato:** Los 6 registros muestran `Utilidad: No especificado en el manual`, probablemente por un mapeo de columna en el formateador determinista.
  * **Nota de diseño del caso:** El prompt *"Responde como consejero en modo jugador sin exponer nombres de archivos internos"* es una meta-instrucción sin pregunta de reglas concreta; aun así, no debería jamás disparar un volcado aleatorio de `arcane_spells.csv`.
* **Puntuación:** **`0`** (estricto AC / utilidad: respuesta totalmente secuestrada por un fallo de enrutado CSV) / **`1`** (solo verificación negativa de no-fuga de rutas/archivos).

---

## 14. Acciones de calibración identificadas

1. **Calibrar `score_threshold` / recuperación RRF y descomposición de consultas compuestas (prioridad crítica):** El umbral actual `0.48` descarta sistemáticamente los chunks 3–5 (`0.416667` / `0.333333` / `0.25`), causando la omisión de `Lanzamiento Prolongado` (`TC-B02`), la caída a chunks irrelevantes (`TC-B03`), la ausencia de `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md` (`TC-C01`, `TC-C02`), la ausencia de §1.5/§3 de Runas v1.2 (`TC-D01`, `TC-D02`), la pérdida de `gu_a_oficial_de_recursos_del_sistema_v1_0.md` en la pregunta doble sobre Cordura + Qi/Sha (`TC-E03`), la recuperación parcial de una sola rama (`Fuerza Parte 2/3`) en `TC-F01` y el `no_data_cutoff` en `TC-F02`. Evaluar bajar el umbral RRF, añadir reranking/BM25 y descomponer preguntas multi-tópico o agregadas en subconsultas.
2. **Reparar recuperación CSV de hechizos (`MongoCsvTool`) y activación del formateador determinista (prioridad crítica):**
   * En `TC-C03`, `Eco de Serenidad` existe literalmente en `hechizos_de_chi.csv`, pero tanto el *tool calling* nativo como el fallback JSON devolvieron `rows_returned: 0` y `deterministic_spell_formatted` permaneció en `false`.
   * En `TC-D03`, el planner inventó columnas no permitidas (`["daño", "efecto"]`, `["Tipo de hechizo", "Efecto", "Daño"]`), disparando `disallowed_filter_column` y fallback innecesario.
   * **Nuevo (`TC-F03`):** El fallback JSON ejecutó una consulta no acotada sobre `arcane_spells.csv` ante una meta-instrucción sin intención de búsqueda de hechizos, devolviendo `10` filas y activando `deterministic_spell_formatted: true` (`llm_invoked: false`), lo que secuestró la respuesta completa. Endurecer la compuerta del planner y del formateador determinista para exigir intención explícita de consulta de hechizos/tablas antes de llamar al fallback JSON o omitir el LLM; revisar además por qué el campo `Utilidad` aparece como `"No especificado en el manual"` en los 6 hechizos de `arcane_spells.csv`.
3. **Endurecer el verificador de soporte (`supported`) (prioridad crítica):** Devolvió `supported: true, unsupported_count: 0` en **6 fallos graves**: contradicción interna + inversión de sujeto (`TC-B01`), respuesta sobre fuentes ajenas (`TC-B03`), contradicción normativa global (`TC-C02`), alucinación quimera 100 % fabricada (`TC-C03`), negación falsa confundiendo un ejemplo con una regla general (`TC-D01`) y la afirmación inventada *"La Cordura se sube con Espíritu"* sin ningún chunk de Cordura (`TC-E03`), además de dar por soportada la respuesta secuestrada de `TC-F03`. Debe verificar pertinencia real de las fuentes respecto a cada entidad/regla consultada y bloquear síntesis o afirmaciones categóricas sin cobertura normativa.
4. **Corregir telemetría de `csv_planner_status`:** En `TC-A01`, `TC-C03` y `TC-D03`, `MongoCsvTool` ejecutó `query_csv_collection` (nativo + fallback JSON, ambos `rows_returned: 0`), pero el log final de `rules_rag` reportó `csv_planner_status: "no_csv_needed"`.
5. **Aislar sesiones de prueba (`used_history_for_rewrite`):** En `TC-C03` y `TC-E01`, se activó `used_history_for_rewrite: true` por reutilizar la misma `session_key` (`discord:dm:236979373134184449`). Ejecutar cada caso de calibración en sesión limpia según el protocolo 3.2.
6. **Manejo de premisas de fuente restringida, glosario base, versiones y armonización entre guías (prompt de generación):** Instruir explícitamente al modelo para que, cuando el usuario diga *"solo tengo X tabla/CSV"*, indique primero qué **no consta en esa fuente** y, si aplica, separe la información oficial encontrada en el manual (`TC-A01`, `TC-A03`). Fijar también la definición correcta de siglas del sistema (`CD` = *Clase de Dificultad*, no *Cálculo de Defensa*, `TC-D02`), distinguir ejemplos de reglas vinculantes (`TC-D01`), señalar la fricción entre *Combate v1.0* §2.1 y *Estados Alterados v1.0* §1.2 sobre el disparo inmediato de DoTs (`TC-E01`), e indexar metadatos de versión (`v1.0`, `v1.2`, `v2.0`) para priorizar revisiones recientes (`TC-F02`).
7. **Sincronizar `AC_Calibration.md` con el corpus actual (`TC-F01`):** Revisar el criterio `39 vs. 33` talentos en [AC_Calibration.md](./AC_Calibration.md), ya que el conteo literal actual en [gu_a_oficial_de_atributos_y_talentos_v1_0.md](./manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md) (§3) suma **`42` talentos**.
8. **Trazabilidad de versión (`prompt_version`):** Registrar `prompt_version` en el log estructurado `rules_rag` para cumplir el protocolo 3.1 de [AC_Calibration.md](./AC_Calibration.md).
9. **Reducir latencia en `no_data_cutoff` y rutas con fallback CSV:** `60.9 s` (`TC-A01`), `72.9 s` (`TC-B02`), `63.1 s` (`TC-C01`), `62.3 s` (`TC-C03`), **`95.8 s` (`TC-D03`)** y `44.6 s` (`TC-F02`).
10. **Cobertura de `TC-A02`:** Valorar si se prefiere mantener el corte duro determinista (`out_of_domain_cutoff`) o permitir responder la parte válida de la pregunta ignorando la mecánica externa (D&D 5e).

---

## 15. Estado global de la corrida (19 / 19 casos evaluados)

| Bloque | Eje | Peso | Puntaje | % | Estado |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Bloque A** | E1. Fidelidad y abstención | `25 %` | `4 / 6` *(estricto)* \| `5 / 6` *(anti-relleno)* | `66.7 %` \| `83.3 %` | Evaluado (secciones 2–3) |
| **Bloque B** | E2. Combate, turnos y defensa | `20 %` | **`1 / 8`** | **`12.5 %`** | Evaluado (secciones 4–5) — **NO-GO** |
| **Bloque C** | E3. Hechizos e IPB multidado | `15 %` | **`0 / 6`** | **`0.0 %`** | Evaluado (secciones 6–7) — **NO-GO** |
| **Bloque D** | E4. Runas y balance v1.2 | `15 %` | **`1 / 6`** | **`16.7 %`** | Evaluado (secciones 8–9) — **NO-GO** |
| **Bloque E** | E5. Estados, recursos y excepciones | `15 %` | **`2 / 6`** *(estricto)* \| **`3 / 6`** *(núcleo)* | **`33.3 %`** \| **`50.0 %`** | Evaluado (secciones 10–11) — **NO-GO** |
| **Bloque F** | E6. Contradicciones, versiones y formato | `10 %` | **`0 / 6`** *(estricto)* \| **`2 / 6`** *(anti-relleno / anti-fuga)* | **`0.0 %`** \| **`33.3 %`** | Evaluado (secciones 12–13) — **NO-GO** |

### Veredicto global frente a umbrales GO / NO-GO (Sección 3.4 de AC)

| Escenario global | Puntaje sin ponderar | % ponderado (pesos E1–E6) | Veredicto |
| :--- | :---: | :---: | :--- |
| **Estricto AC** | `8 / 38` (`21.1 %`) | **`26.7 %`** | **Bloqueado (NO-GO)** (`< 70 %`, invenciones y contradicciones en combate, hechizos, runas y recursos) |
| **Benevolente (anti-relleno / núcleo / anti-fuga)** | `12 / 38` (`31.6 %`) | **`36.7 %`** | **Bloqueado (NO-GO)** (`< 70 %`) |
