# Reporte de Análisis y Detección de Fallos en Respuestas Basadas en Fuentes (RAG y Corpus)

> **Repositorio analizado:** `DMAI` (`agent/`, `discord/`, `docs/manual/`, `docs/`)  
> **Alcance:** Auditoría estática del pipeline RAG, chunking/embeddings, prompts del LLM, flujo de conversación/memoria, trazabilidad de citas, formato de salida y coherencia documental del corpus en `docs/manual/` (34 archivos, 744 chunks).  
> **Nota de alcance:** Se asume que la configuración de entorno (`.env`) y la integración operativa entre `api-agent` y `discord-bot` están correctamente configuradas y en funcionamiento; los hallazgos se centran en el código del pipeline, los prompts y el contenido del corpus.

---

## Resumen Ejecutivo

El repositorio implementa protecciones sólidas en `api-agent` (grafo determinista Tool-First en LangGraph, búsqueda híbrida RRF en Qdrant, generación determinista y corte fijo `no_data_cutoff`). Sin embargo, la auditoría detectó **fallos estructurales en el código del pipeline RAG y contradicciones reales dentro del corpus `docs/manual/`** que explican directamente los errores catalogados (falsos vacíos de información, contradicciones no señaladas, citas desalineadas y problemas de formato/jerarquía).

| Severidad | Hallazgo Principal | Ubicación |
| :--- | :--- | :--- |
| **Crítica (P0)** | **Contradicciones reales vigentes dentro de `docs/manual/`** (1 vs. 2 descansos cortos en Sombras, 15–30 vs. 30–60 min por descanso corto, 33 vs. 39 talentos, Suelo Putrefacto en turno 2 vs. turno 3) sin ninguna instrucción de detección de conflictos en el prompt. | `docs/manual/*.md`, `agent/src/dmai_agent/graph/prompts.py` |
| **Crítica (P0)** | **Truncamiento silencioso en embeddings (`max_length=512`) y chunks sobredimensionados sin subdividir**: 43 chunks superan los 1800 caracteres (y 2 superan los 3000) porque las secciones con tablas nunca se dividen, dejando reglas al final de la sección fuera de la ventana de vectorización o cortadas por `_truncate_docs()`. | `agent/src/dmai_agent/rag/chunkers.py`, `agent/src/dmai_agent/rag/embeddings.py`, `agent/src/dmai_agent/graph/workflow.py` |
| **Alta (P1)** | **Desalineación de citas (`Fuentes del manual:`)**: las fuentes se extraen de `valid_docs` *antes* de truncar con `_truncate_docs()`, citando fragmentos descartados; además, `bot.py` no reemplaza un bloque `"Fuentes del manual:"` si el LLM genera uno propio. | `agent/src/dmai_agent/graph/workflow.py`, `discord/src/dmai_discord/bot.py` |
| **Alta (P1)** | **Plantilla rígida obligatoria en el system prompt** (impone 4 apartados fijos incluyendo `**Vacíos de información**` y prohíbe viñetas anidadas) y ausencia de reglas explícitas sobre contradicciones, precedencia de versiones y citas por afirmación. | `agent/src/dmai_agent/graph/prompts.py` |
| **Media (P2)** | **Ausencia de control de versiones en el esquema RAG, falta de validación post-generación y desalineaciones en `character_flow.py` / `metadata.py` / `splitter.py` / `CONFIGURACION_AGENTE.md`.** | `agent/src/dmai_agent/rag/schemas.py`, `metadata.py`, `character_flow.py`, `ollama_client.py`, `discord/src/dmai_discord/splitter.py`, `docs/CONFIGURACION_AGENTE.md` |

---

## 1. Causas Comunes Detectadas en el Repositorio

### 1.1. Fragmentación y recuperación incompleta (RAG / selección de contexto)

1. **Chunks sobredimensionados que nunca se subdividen (`chunkers.py:261-265`):**
   - Al procesar los 34 archivos de `docs/manual/` con `chunk_manual_directory(max_chars=1800)` se generan **744 chunks**, de los cuales **43 superan los 1800 caracteres** y **2 superan por sí solos los 3000 caracteres**:
     - `gu_a_oficial_de_razas_y_linajes_v1_0.md :: 5. Diccionario Mecánico de Rasgos Especiales (Parte 2/2)` (**4321 caracteres**)
     - `gu_a_oficial_de_combate_v1_0.md :: Acciones Principales (Coste: 1 Acción salvo indicación)` (**3540 caracteres**)
     - `gu_a_oficial_de_reglas_del_sistema_versi_n_1_0.md :: Tabla Comparativa de Enfrentamientos por Raza...` (**2991 caracteres**)
   - Esto ocurre porque cualquier sección Markdown que contenga una tabla o bloque *fenced* (`has_protected`) se mantiene íntegra sin límite de tamaño. Posteriormente, `_truncate_docs()` (`workflow.py:403-416`) recorta los fragmentos al llegar al presupuesto `context_max_chars` y descarta los siguientes chunks de la lista.
2. **Truncamiento silencioso en la vectorización (`max_length=512`):**
   - `BgeM3EmbeddingProvider` (`agent/src/dmai_agent/rag/embeddings.py:39,72-73`) trunca todos los textos a **512 tokens** (~1500–1900 caracteres en español). Todo contenido situado más allá de los 512 tokens en esos 43 chunks largos queda **invisible** tanto para el vector denso como para el disperso.
3. **Aproximación no estándar de pesos dispersos en BGE-M3:**
   - En `agent/src/dmai_agent/rag/embeddings.py:82-105`, el vector *sparse* se calcula mediante la norma L2 de los *hidden states* (`torch.norm(last_hidden, p=2, dim=-1)`) en lugar de la capa lineal léxica entrenada de BGE-M3 (`sparse_linear`), reduciendo la discriminación léxica de términos exactos frente a tokens frecuentes.
4. **Recuperación sin filtros ni expansión multi-guía:**
   - En `workflow.py:352-357`, `self.retriever.search(...)` siempre se ejecuta con `filters=None` en una única consulta. Cuando una regla está repartida entre varias guías (por ejemplo, *Descansos* repartidos entre *Reglas del Sistema*, *Recursos del Sistema*, *Heridas y Sanación* y *Usuarios de Sombras*), es frecuente que el LLM reciba solo una parte de la normativa.

### 1.2. Versiones múltiples y documentos en conflicto

1. **Ausencia de control de versiones o vigencia en el esquema RAG:**
   - `ChunkPayload` (`agent/src/dmai_agent/rag/schemas.py`) solo almacena 5 campos (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`). No existen campos `version` ni `status` (`vigente` / `borrador` / `deprecado`).
   - `normalize_doc_id()` (`chunkers.py:51-59`) incluye el sufijo de versión en el `doc_id` (ej. `gu_a_oficial_para_usuarios_de_la_luz_sagrada_v2_0`). Al subir una nueva versión por el Backoffice (`admin_documents.py:143-160`), no se reemplaza ni deprecia la versión anterior: ambas coexisten en Qdrant con el mismo peso.
2. **Coexistencia de versiones y referencias a borradores en `docs/manual/`:**
   - Conviven guías `v1.0` / `Versión 1.0` con `gu_a_oficial_para_usuarios_de_la_luz_sagrada_v2_0.md` (`Versión 2.0`), menciones a `"borrador original"` (`gu_a_para_usuarios_de_chi_v1_0.md:107`) y referencias a archivos fuente antiguos inexistentes (`Recursos.md`, `Atributos.md`, `Estados.md`).
3. **Documentación técnica del repositorio en conflicto con el código:**
   - `docs/CONFIGURACION_AGENTE.md` describe comportamientos de versiones previas del agente que ya no coinciden con el código vigente (ver Sección 2.B).

### 1.3. Ruido de historiales de chat previos

1. **Contaminación indirecta vía *Query Rewriter* (`workflow.py:309-348`):**
   - Aunque `build_user_context_prompt()` (`prompts.py:189`) descarta correctamente el historial en la generación final (`_ = history`), `_node_rewrite_query()` sí inyecta hasta 4 mensajes recientes en `QUERY_REWRITER_SYSTEM_PROMPT`. Si un turno previo contiene una imprecisión, una propuesta descartada o ambigüedad temática, el reescritor puede arrastrar esos términos a `rewritten_query`, que además sustituye a la pregunta original del jugador en el prompt final (`workflow.py:569-571`: `effective_query = state.get("rewritten_query") or query`).
2. **Sanitización parcial del historial en `prompts.py:90-99`:**
   - `sanitize_turn_content()` elimina `[CONTEXTO DEL MANUAL]`, `--- Fragmento ` y `Fuentes del manual:`, pero conserva bloques extensos de respuestas anteriores del asistente (incluidos resúmenes de ficha o notas de error) que pueden sesgar la reescritura de consulta.

### 1.4. Generación por plantilla o estructura rígida

1. **Bloques fijos impuestos en `ANTI_CONTAMINATION_SYSTEM_PROMPT` (`agent/src/dmai_agent/graph/prompts.py:29-33`):**
   - El prompt impone sistemáticamente 4 apartados fijos:
     - `**Respuesta directa**`
     - `**Funcionamiento y condiciones**`
     - `**Aplicación y ficha**`
     - `**Vacíos de información**`
   - Incluir siempre `**Vacíos de información**` en la estructura induce a modelos locales a redactar vacíos artificiales o relleno genérico cuando la información sí está completa, o a reportar vacíos por fragmentos no recuperados/truncados.
2. **Prohibición rígida de viñetas anidadas (`prompts.py:29`):**
   - La regla `"SIN ENCABEZADOS VACÍOS NI VIÑETAS ANIDADAS"` choca con la estructura real del manual (que utiliza sub-viñetas para excepciones, costes y notas de balance), favoreciendo el aplanamiento de jerarquías.
3. **Ausencia de validación post-generación y de detección de corte por longitud:**
   - Ni `agent/src/dmai_agent/llm/ollama_client.py:150-157` ni `discord/src/dmai_discord/ollama_client.py:366-386` verifican `done_reason == "length"` ni aplican una comprobación estructural para detectar ítems numerados vacíos (`5.`), encabezados huérfanos o frases cortadas a mitad.

### 1.5. Sesgo de completitud y parametrización previa

1. **Atributos y escalas externas hardcodeados en `character_flow.py`:**
   - En `agent/src/dmai_agent/graph/character_flow.py:44-47` y `119`, la expresión regular `ATRIBUTO_PAIR_RE` acepta atributos ajenos al sistema (`Agilidad`, `Intelecto`, `Espíritu`, `Aguante`, `Percepción`) y **omite `Inteligencia`**, que sí es uno de los 7 atributos oficiales del manual (`gu_a_oficial_de_atributos_y_talentos_v1_0.md:84`).
   - En `character_flow.py:204,208`, las notas inyectadas al prompt sugieren ejemplos con escalas tipo D&D (`Fuerza 15, Intelecto 14`, `Fuerza 14, Agilidad 12`), cuando los techos reales del manual son `3` (Novato) y `6` (Normal). Esto induce al LLM a razonar con escalas paramétricas externas en flujos de creación de ficha.

### 1.6. Instrucciones de *grounding* poco estrictas

Analizando `ANTI_CONTAMINATION_SYSTEM_PROMPT` (`agent/src/dmai_agent/graph/prompts.py:18-33`):
- **No exige detectar ni reportar contradicciones entre fragmentos** cuando dos guías recuperadas discrepan en una misma regla.
- **No define regla de precedencia entre versiones** (`v2.0` vs. `v1.0`) ni exige distinguir una norma vigente de una nota histórica (`"En el borrador original..."`) o de una propuesta de ejemplo.
- **No obliga a atribuir cada dato a su documento/sección exacta dentro del texto** cuando intervienen múltiples guías (solo incluye una indicación genérica en el punto 5).

---

## 2. Catálogo de Fallos Detectados en el Repositorio

### A. Errores de fidelidad y evidencia

| Tipo de fallo | Evidencia concreta en el repositorio | Impacto operativo |
| :--- | :--- | :--- |
| **Falsos "vacíos de información"** | 43 chunks > 1800 caracteres truncados en vectorización a `512` tokens (`embeddings.py:39`) + corte por caracteres en `_truncate_docs()` (`workflow.py:403-416`) + recuperación en un solo paso sin expansión multi-guía + apartado obligatorio `**Vacíos de información**` (`prompts.py:33`). | Cuando una regla reside en otra guía (ej. límite de descansos cortos) o en el tramo final de una sección con tabla, no llega al LLM y este reporta un falso vacío. |
| **Alucinaciones o invenciones** | Aunque `api-agent` aplica `ANTI_CONTAMINATION_SYSTEM_PROMPT`, no existe verificación posterior de que los números, talentos o reglas citados aparezcan en `prompt_docs`, y `character_flow.py:45,204,208` inyecta nombres y valores de atributos inexistentes en el manual (`Intelecto 14`, `Agilidad 12`). | Riesgo de mezclar escalas o nombres de atributos ajenos al sistema durante creación o consulta de ficha. |
| **Extrapolación indebida** | `prompts.py:18-33` no prohíbe generalizar una regla específica de una clase/guía (ej. límite de descansos de Sombras) ni diferenciar reglas cerradas de ejemplos ilustrativos o propuestas (`gu_a_oficial_de_aptitudes_heroicas_v1_0.md:38,70`). | El modelo puede presentar una regla particular de una guía como norma general del sistema. |
| **Omisión de información relevante** | `_truncate_docs()` (`workflow.py:412-414`) corta el texto a mitad de chunk (`doc.text[:remaining].rstrip() + "..."`), eliminando excepciones, topes o condiciones ubicadas al final de la sección (donde suelen estar los bloques `⚖️ Balance v1.0`). También `_build_timeout_fallback()` (`workflow.py:419,483-495`) recorta los top-2 chunks a 500 caracteres. | Se omiten límites críticos (topes de acumulación, costes de acción o condiciones de finalización) que alteran el funcionamiento real de la regla. |

---

### B. Errores de coherencia entre fuentes

#### 1. Contradicciones reales no señaladas dentro del corpus `docs/manual/`

El análisis cruzado de los 34 archivos en `docs/manual/` detectó **contradicciones directas vigentes** que el sistema actual no detecta ni reporta:

1. **Límite de Descansos Cortos para Usuarios de Sombras (`1` vs. `2`):**
   - `docs/manual/gu_a_oficial_de_recursos_del_sistema_v1_0.md` (líneas 91, 123, 132): establece un máximo de **2 Descansos Cortos** entre cada Descanso Largo (*"Un usuario de Sombras solo puede beneficiarse de un máximo de **2 Descansos Cortos** entre cada Descanso Largo"*).
   - `docs/manual/gu_a_oficial_para_usuarios_de_sombras_v1_0.md` (línea 78): establece un máximo de **un (1) Descanso Corto** entre cada Descanso Largo (*"Un usuario de Sombras solo puede beneficiarse de **un (1) Descanso Corto** entre cada Descanso Largo"*).
2. **Duración del Descanso Corto (`15–30 min` vs. `30–60 min`):**
   - `docs/manual/gu_a_oficial_de_caracter_sticas_especiales_de_raza_v1_0.md` (línea 69) y `docs/manual/gu_a_oficial_de_heridas_y_sanaci_n_v1_0.md` (línea 130): definen el Descanso Corto como **`15 - 30 min`**.
   - `docs/manual/gu_a_oficial_de_recursos_del_sistema_v1_0.md` (línea 123) y `docs/manual/gu_a_oficial_de_reglas_del_sistema_versi_n_1_0.md` (línea 135): definen el Descanso Corto como **`30 - 60 minutos`**.
3. **Conteo total de Talentos del sistema (`33` vs. `39`):**
   - `docs/manual/gu_a_oficial_de_mascotas_compa_eros_e_invocaciones_versi_n_1_0.md` (línea 22): afirma que los personajes jugadores usan *"7 atributos y **33 talentos**"*.
   - `docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md` (líneas 44–129): define explícitamente **39 talentos** (Fuerza: 5, Destreza: 6, Constitución: 6, Inteligencia: 6, Voluntad: 6, Sabiduría: 3, Carisma: 7).
4. **Disparador y efecto de *Suelo Putrefacto* (2.º turno vs. 3.º turno):**
   - `docs/manual/gu_a_oficial_de_combate_v1_0.md` (línea 171): *"Tras permanecer **2 turnos** en la zona, el personaje pierde **1 punto de Vida y 1 punto de todos sus atributos y talentos**..."*.
   - `docs/manual/gu_a_oficial_para_usuarios_de_nigromancia_v1_0.md` (línea 31): *"A partir del **inicio de su 3.º turno consecutivo** dentro del Suelo Putrefacto, sufre automáticamente **1 punto de daño directo** (ignora armadura)..."*.
5. **Inconsistencia en nombres de talentos y talentos no definidos:**
   - `gu_a_oficial_de_atributos_y_talentos_v1_0.md:91` define el talento **`Nigromancia`**, mientras que `gu_a_oficial_para_usuarios_de_nigromancia_v1_0.md:89,93` lo denomina **`Nigromántico`**.
   - `gu_a_oficial_de_combate_v1_0.md:137` referencia los talentos **`Ambidiestro Ágil`** y **`Ambidiestro Robusto`**, y `gu_a_oficial_de_reglas_del_sistema_versi_n_1_0.md:61` referencia el talento **`Centinela`**; ninguno figura en el catálogo oficial de `gu_a_oficial_de_atributos_y_talentos_v1_0.md`.

#### 2. Mezcla de versiones y documentación interna desincronizada

- **Corpus:** conviven `v1.0` y `v2.0` (`gu_a_oficial_para_usuarios_de_la_luz_sagrada_v2_0.md`) sin metadato de versión ni regla de precedencia en Qdrant ni en el prompt.
- **Documentación técnica (`docs/CONFIGURACION_AGENTE.md` vs. código actual):**
  - Afirma que las fuentes *"nunca se anexan a la respuesta final visible al jugador"* (líneas 148, 162, 254, 263, 331), pero `prompts.py:68-77`, `workflow.py:624,656` y `bot.py:376-378` sí anexan `Fuentes del manual:`.
  - Afirma que `build_user_context_prompt` inyecta `[HISTORIAL RECIENTE DE LA SESIÓN]` (línea 261), pero `prompts.py:189` lo ignora intencionalmente.
  - Afirma que `greeting_help` usa `HELP_TEMPLATE` sin LLM (líneas 144, 186), pero `workflow.py:212-272` invoca Ollama con `GREETING_SYSTEM_PROMPT` y `HELP_TEMPLATE` en `prefilter.py:12` es código muerto.

#### 3. Confusión entre regla oficial y propuesta/borrador

- `gu_a_para_usuarios_de_chi_v1_0.md:107` conserva texto meta de borrador (*"En el borrador original no se especificaba..."*).
- `gu_a_oficial_de_aptitudes_heroicas_v1_0.md:38,70` mezcla reglas oficiales con guías de propuestas al Máster; el prompt no exige diferenciar norma cerrada de propuesta o ejemplo.

---

### C. Errores de atribución y trazabilidad

1. **Citas de fragmentos que nunca se enviaron al LLM (bug directo):**
   - En `agent/src/dmai_agent/graph/workflow.py:369`, `sources = extract_unique_sources(valid_docs)` se calcula sobre **todos** los `valid_docs` recuperados.
   - Más adelante (`workflow.py:568` y `823`), `prompt_docs = self._truncate_docs(valid_docs)` descarta los chunks que exceden `context_max_chars`.
   - Sin embargo, en `workflow.py:624,656,846` se devuelve `sources` (lista completa previa al truncado) en lugar de `extract_unique_sources(prompt_docs)`. El jugador recibe citas de secciones que el LLM jamás leyó.
2. **El bot de Discord no reemplaza citas inventadas por el LLM:**
   - En `discord/src/dmai_discord/bot.py:376-378`:
     ```python
     if guarded_sources and "Fuentes del manual:" not in response_text:
     ```
   - Si el LLM escribe su propio bloque `"Fuentes del manual:"` con títulos erróneos o incompletos, el bot **no lo sustituye** por las fuentes verificadas `guarded_sources` (a diferencia de `ensure_sources_appended()` en `agent/src/dmai_agent/graph/prompts.py:74-77`).
3. **Pérdida de jerarquía en `payload.fuente`:**
   - En `agent/src/dmai_agent/rag/chunkers.py:310-318`, `section_ref` solo conserva `section.heading_path[-1]` (el último subencabezado, ej. `"Procedimiento de Resolución"`), descartando la ruta padre (`H1 > H2`) en `payload.fuente`. En guías con subencabezados repetidos o genéricos (*"Balance v1.0"*, *"Reglas de Uso"*), la cita resulta ambigua.
4. **Referencias a archivos fuente inexistentes y mapas de metadatos desactualizados:**
   - Múltiples guías en `docs/manual/` citan archivos legacy que no existen en el corpus (`Recursos.md`, `Atributos.md`, `Estados.md`).
   - En `agent/src/dmai_agent/rag/metadata.py:19,22,58,64`, `DOC_TIPO_MAP` y `DOC_CATEGORIA_MAP` conservan nombres obsoletos (`grimorio_de_hechizos_de_elune`, `lista_de_hechizos_de_nigromancia_csv`) frente a los archivos actuales (`hechizos_de_elune.csv`, `hechizos_de_nigromancia.csv`), y clasifican `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0` como `categoria="magia_arcana"` pese a ser una guía general para todas las escuelas.
5. **Falta de distinción entre fuentes dentro del cuerpo de la respuesta:**
   - Al listar todas las fuentes únicamente en bloque al final (`Fuentes del manual:`), cuando intervienen varias guías no queda trazado qué dato concreto proviene de cada documento.

---

### D. Errores de formato, estructura y redacción

1. **Secciones o puntos vacíos / truncados:**
   - No se comprueba `done_reason == "length"` en ninguno de los clientes Ollama (`agent/src/dmai_agent/llm/ollama_client.py:150-157`, `discord/src/dmai_discord/ollama_client.py:366-386`) ni existe limpieza post-generación para detectar numeraciones vacías (`5.`), encabezados sin cuerpo o frases truncadas.
   - En `workflow.py:412-414` y `483-488`, el truncamiento por caracteres corta párrafos y tablas a mitad con `"..."`.
2. **Pérdida de jerarquía o formato (tablas y listas):**
   - `discord/src/dmai_discord/splitter.py:28-55` protege bloques de código `` ``` ``, pero **no protege tablas Markdown (`| ... |`)**: una respuesta > 2000 caracteres que contenga una tabla se parte en mitad de la tabla rompiendo el formato en Discord.
   - `ANTI_CONTAMINATION_SYSTEM_PROMPT` (`prompts.py:29`) prohíbe las viñetas anidadas (*"SIN ENCABEZADOS VACÍOS NI VIÑETAS ANIDADAS"*), aplanando reglas jerárquicas del manual.
   - Las guías en `docs/manual/` contienen abundante sintaxis LaTeX (`$1\text{D}20 + \text{CON}$`), que **Discord no renderiza**, degradando la legibilidad si el LLM la reproduce literalmente (y especialmente en `_build_timeout_fallback()`).
3. **Ambigüedad en condiciones o penalizadores:**
   - Al truncarse chunks largos en `workflow.py:412-414` o quedar fuera de los primeros `512` tokens en `embeddings.py:39`, pueden entregarse penalizadores (ej. `-1`, `-2`) separados de su condición de activación, tiradas afectadas o modo de eliminación.
4. **Relleno genérico:**
   - Al forzar la plantilla fija de 4 apartados (`prompts.py:29-33`), el modelo tiende a rellenar secciones que no aplican (`**Aplicación y ficha**`, `**Vacíos de información**`) con frases genéricas sin contenido documental real.
5. **Incumplimiento de restricciones de estilo o alcance:**
   - `DomainPreFilter` (`agent/src/dmai_agent/graph/prefilter.py:39-54`) filtra únicamente una lista cerrada de expresiones regulares (`EXTERNAL_SYSTEM_PATTERNS`, `OUT_OF_DOMAIN_TOPIC_PATTERNS`), y no existe validador posterior sobre la respuesta generada para detectar incumplimientos de estilo o formato.

---

## 3. Plan de Remediación Priorizado

### Prioridad P0 (Crítica — Coherencia del corpus y cobertura de recuperación)
1. **Resolver las contradicciones reales en `docs/manual/`:**
   - Unificar límite de descansos cortos en Sombras (`1` vs. `2`).
   - Unificar duración del descanso corto (`15–30 min` vs. `30–60 min`).
   - Corregir el conteo de talentos (`33` → `39`) en `gu_a_oficial_de_mascotas_compa_eros_e_invocaciones_versi_n_1_0.md:22`.
   - Alinear *Suelo Putrefacto* entre `combate_v1_0.md:171` y `nigromancia_v1_0.md:31`.
   - Unificar `Nigromancia` / `Nigromántico`, retirar menciones a borradores (`gu_a_para_usuarios_de_chi_v1_0.md:107`) y archivos inexistentes (`Recursos.md`, `Atributos.md`, `Estados.md`), y aclarar los talentos no catalogados (`Ambidiestro Ágil/Robusto`, `Centinela`).
2. **Eliminar el truncamiento silencioso en embeddings y chunking:**
   - Aumentar `max_length` en `BgeM3EmbeddingProvider` (`embeddings.py:39`) de `512` a al menos `1024`–`2048` (BGE-M3 soporta hasta 8192 tokens).
   - Subdividir tablas Markdown extensas por grupos de filas repitiendo la fila de cabecera en `chunkers.py:248-288`, evitando chunks > 3000 caracteres que bloqueen el presupuesto de contexto.

### Prioridad P1 (Alta — Trazabilidad y *grounding* estricto)
3. **Corregir desalineación de citas:**
   - En `workflow.py:568,656,823,846`, calcular `sources = extract_unique_sources(prompt_docs)` **después** de `_truncate_docs()`.
   - En `discord/src/dmai_discord/bot.py:376-378`, aplicar la misma lógica de sustitución determinista que `ensure_sources_appended()` en lugar de omitir el bloque si `"Fuentes del manual:"` ya aparece en la salida del LLM.
   - Incluir la jerarquía completa de encabezados (`H1 > H2 > H3`) en `payload.fuente`.
4. **Endurecer `ANTI_CONTAMINATION_SYSTEM_PROMPT` y flexibilizar la plantilla (`prompts.py:18-33`):**
   - Exigir explícitamente **detectar y reportar contradicciones** entre fragmentos citando ambas fuentes y aclarar qué versión prima si difieren.
   - Hacer opcionales los apartados `**Aplicación y ficha**` y `**Vacíos de información**` (incluirlos *solo* cuando correspondan) para evitar relleno forzado y falsos vacíos.
   - Pedir citas en línea por afirmación cuando intervengan múltiples guías.

### Prioridad P2 (Media — Higiene de código, formato y documentación)
5. **Validar salida LLM y proteger formato en Discord:** verificar `done_reason == "length"` en ambos clientes Ollama, limpiar encabezados/ítems vacíos tras la generación y proteger tablas Markdown en `discord/src/dmai_discord/splitter.py`.
6. **Corregir `character_flow.py`, `metadata.py` y documentación:** añadir `Inteligencia` y retirar atributos/escalas externos en `character_flow.py:44-47,204,208`, actualizar `DOC_TIPO_MAP`/`DOC_CATEGORIA_MAP` en `metadata.py`, añadir `version`/`status` en `ChunkPayload`, y sincronizar `docs/CONFIGURACION_AGENTE.md` con el comportamiento real del código.
