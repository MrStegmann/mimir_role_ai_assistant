# Auditoría de Cumplimiento AC — Manuales Markdown (`docs/manual`)

**Fecha:** 2026-12-22  
**Alcance:** Los **26 archivos `.md`** en `docs/manual/` (~390.671 bytes, ~79.553 tokens estimados). *(Nota: los 6 archivos `.csv` de catálogos ubicados en la misma carpeta quedan fuera del alcance de esta auditoría por haberse solicitado explícitamente los `.md`.)*  
**Contrato de referencia:** Criterios de Aceptación (AC) RFC 2119 para Fuentes de Verdad en RAG / Qdrant (**AC-01 a AC-09**, matriz de diseño Qdrant, antipatrones y checklist pre-ingesta).

---

## 1. Resumen Ejecutivo

El corpus presenta una **base estructural limpia en Markdown** (sin saltos de jerarquía, sin encabezados duplicados, sin tablas malformadas, sin bloques de código sin cerrar, sin caracteres de control, sin BOM, sin errores UTF-8 y sin directivas embebidas para el LLM), pero **incumple de forma sistémica los requisitos de metadatos, linaje, versionado, vigencia y normalización determinista** exigidos por el AC para operar como fuentes de verdad confiables en Qdrant.

Además, se detectaron **contradicciones silenciosas reales** entre `guia_oficial_crear_ficha.md` y los manuales v1.0 vigentes (cantidad de atributos y funcionamiento de *Visión nocturna*), así como **2 mega-secciones (>800 tokens)**, **81 etiquetas HTML `<br>` residuales** en 4 archivos y **5 archivos sin encabezado `#` (H1)**.

| Criterio | Nivel | Estado | Evidencia principal en `docs/manual/*.md` |
| :--- | :---: | :---: | :--- |
| **AC-01** Autocontención semántica | `MUST` | ⚠️ **PARCIAL** | Sin pronombres huérfanos masivos, pero **1 referencia anafórica real** (*"tabla anterior"* en `hechizos_v1_0.md:L56`) y **5 archivos que arrancan en `###`** rompiendo la ruta de sección raíz. |
| **AC-02** Jerarquía explícita y divisible | `MUST` | ⚠️ **PARCIAL** | **0** saltos de nivel, **0** encabezados duplicados, **0** tablas malformadas, **0** bloques sin cerrar. Sin embargo, **5/26 archivos tienen `H1 = 0`** (arrancan en `###`) y **4/26 contienen HTML `<br>`** (81 ocurrencias). |
| **AC-03** Unión y recomposición determinista | `MUST` | ❌ **NO CUMPLE** | **0/26 archivos** declaran `doc_id` ni metadatos de linaje (`section_path`, `chunk_index`, `prev_chunk_id`, `next_chunk_id`). Tampoco existen nombres de archivo normalizados de forma consistente (`v1_0` vs `versi_n_1_0` y caracteres acentuados sustituidos por `_` en 24/26 archivos). |
| **AC-04** Lenguaje verificable y no ambiguo | `SHOULD` | ⚠️ **PARCIAL** | Mayormente reglado con fórmulas (`1D20`, `DT`, rangos). Destaca `gu_a_oficial_de_estados_alterados_v1_0.md` con **22 ocurrencias de `"puede variar"`** (varias sin cota numérica explícita) y **6 apariciones** en otros manuales de términos vagos (`etc.`, `generalmente`, `normalmente`). |
| **AC-05** Separación de datos vs. instrucciones | `MUST` | ✅ **CUMPLE** | **0 directivas reales** para LLM/sistema. Las 7 coincidencias heurísticas (`actúa como`, `eres un`) corresponden íntegramente a prosa de dominio (reglas de juego). |
| **AC-06** Deduplicación exacta | `MUST` | ✅ **CUMPLE** (archivo/párrafo) / ❌ **NO CUMPLE** (metadato) | **0 archivos duplicados exactos** y **0 párrafos exactos (>=100 chars) repetidos**. Sin embargo, ningún documento incluye `content_hash` canónico en frontmatter. |
| **AC-07** Deduplicación semántica / solapamiento | `MUST` | ⚠️ **PARCIAL** | **0 pares** de secciones con similitud TF-IDF `>= 0.92`. Existen **7 pares `>= 0.70`**, siendo el mayor `0.88` entre las instrucciones de *TRP3 Extended* de Armaduras y Armas. Conviene revisarlos para evitar ruido en el *top-k*. |
| **AC-08** Vigencia y supersedencia | `MUST` | ❌ **NO CUMPLE** | **0/26 archivos** declaran frontmatter con `version`, `effective_from`, `effective_until`, `status` ni `supersedes`. `guia_oficial_crear_ficha.md` no tiene versión ni en nombre ni en cuerpo. |
| **AC-09** Trazabilidad de origen | `MUST` | ❌ **NO CUMPLE** | **0/26 archivos** portan URI/ruta canónica, checksum de archivo fuente ni `ingested_at`. |
| **Antipatrón: Contradicciones silenciosas** | `MUST NOT` | ❌ **FALLA** | Contradicciones confirmadas entre `guia_oficial_crear_ficha.md` y `atributos_y_talentos_v1_0.md` / `razas_y_linajes_v1_0.md` (y una autocontradicción interna en `crear_ficha.md`). |
| **Antipatrón: HTML residual / sanitización** | `MUST NOT` | ❌ **FALLA** | **81 etiquetas `<br>`** en 4 archivos (52 en `razas_y_linajes_v1_0.md`). **25/26 archivos** usan `CRLF` (`\r\n`) y solo 1 (`magia_vil_v1_0.md`) usa `LF`. |
| **Antipatrón: Mega-chunks (>800 tokens)** | `MUST NOT` | ⚠️ **PARCIAL** | **2 secciones** superan los 800 tokens estimados (832 tok y 913 tok). |
| **Antipatrón: Mezcla de idiomas sin `lang`** | `MUST NOT` | ⚠️ **PARCIAL** | No hay bloques en inglés (0 líneas con mayoría inglesa), pero **0/26 archivos** declaran `lang: es`. |

---

## 2. Hallazgos Críticos Prioritarios

### 2.1. Ausencia total de Frontmatter YAML y Metadatos (AC-03, AC-08, AC-09)
* **Impacto:** **0 de 26 archivos** incluyen frontmatter (`---`) con `doc_id`, `version`, `effective_from`, `status`, `lang`, `domain`, `source_type`, `supersedes`, `entities`, `topic_tags` o `parent_doc_id`.
* Sin estos campos, la ingesta a Qdrant depende de heurísticas frágiles sobre el nombre de archivo y no permite prefiltrado determinista por vigencia (`status: active`) ni trazabilidad de versiones.

### 2.2. Contradicciones Silenciosas Detectadas (Antipatrón Crítico)
1. **Número de atributos de personaje jugador (6 vs. 7):**
   * [guia_oficial_crear_ficha.md](file:///d:/Github/DMAI/docs/manual/guia_oficial_crear_ficha.md#L21) afirma: *"Existen **6 atributos**: Destreza, Fuerza, Inteligencia, Voluntad, Constitución, Sabiduría."*
   * [gu_a_oficial_de_atributos_y_talentos_v1_0.md](file:///d:/Github/DMAI/docs/manual/gu_a_oficial_de_atributos_y_talentos_v1_0.md#L4) afirma: *"Define los **7 Atributos Principales**, sus **42 Talentos asociados**..."*
   * [gu_a_oficial_de_mascotas_compa_eros_e_invocaciones_versi_n_1_0.md](file:///d:/Github/DMAI/docs/manual/gu_a_oficial_de_mascotas_compa_eros_e_invocaciones_versi_n_1_0.md#L22) confirma el canon de 7 atributos: *"los personajes jugadores (que usan 7 atributos y 42 talentos), las mascotas utilizan un sistema simplificado de 6 Atributos (omiten Carisma)"*.
   * **Autocontradicción interna:** en la misma [guia_oficial_crear_ficha.md](file:///d:/Github/DMAI/docs/manual/guia_oficial_crear_ficha.md#L176), el rasgo negativo **Asocial** indica *"-3 a todas las tiradas de Carisma"*, pese a haber omitido Carisma en la tabla de atributos de la línea 21.
2. **Definición mecánica de *Visión nocturna*:**
   * [gu_a_oficial_de_razas_y_linajes_v1_0.md](file:///d:/Github/DMAI/docs/manual/gu_a_oficial_de_razas_y_linajes_v1_0.md#L65): *"Ignoras por completo los penalizadores de combate y percepción derivados de la oscuridad natural o penumbra."*
   * [guia_oficial_crear_ficha.md](file:///d:/Github/DMAI/docs/manual/guia_oficial_crear_ficha.md#L165): *"Reduce la penalización por oscuridad (nivel 1: -1, nivel 2: -3, nivel 3: -5)."*
3. **Ausencia de versión en `guia_oficial_crear_ficha.md`:** Es el único `.md` sin versión en el nombre ni en el texto, y su contenido sugiere una generación anterior a la serie `v1.0` del resto del manual. Debe marcarse como `deprecated` (con `supersedes`/redirección) o actualizarse íntegramente a la especificación vigente de 7 atributos.

### 2.3. Ruptura de Jerarquía H1 (AC-02)
Cinco documentos omiten `#` y `##`, comenzando directamente en `###`:
* [gu_a_oficial_de_mascotas_compa_eros_e_invocaciones_versi_n_1_0.md](file:///d:/Github/DMAI/docs/manual/gu_a_oficial_de_mascotas_compa_eros_e_invocaciones_versi_n_1_0.md#L1)
* [gu_a_oficial_de_razas_y_linajes_v1_0.md](file:///d:/Github/DMAI/docs/manual/gu_a_oficial_de_razas_y_linajes_v1_0.md#L1)
* [gu_a_oficial_para_usuarios_de_la_luz_sagrada_v2_0.md](file:///d:/Github/DMAI/docs/manual/gu_a_oficial_para_usuarios_de_la_luz_sagrada_v2_0.md#L1)
* [gu_a_oficial_para_usuarios_de_lo_arcano_versi_n_1_0.md](file:///d:/Github/DMAI/docs/manual/gu_a_oficial_para_usuarios_de_lo_arcano_versi_n_1_0.md#L1)
* [guia_oficial_crear_ficha.md](file:///d:/Github/DMAI/docs/manual/guia_oficial_crear_ficha.md#L1)

Aunque no producen "saltos" internos de nivel, rompen la homogeneidad de un *parser* estructural de chunking por `#` / `##` / `###` y dificultan construir `section_path` uniformes.

### 2.4. HTML Residual (`<br>`) en Tablas (Gate #2 — Sanitización)
Cuatro archivos contienen un total de **81 etiquetas `<br>`**:
* `gu_a_oficial_de_razas_y_linajes_v1_0.md`: **52**
* `gu_a_oficial_para_usuarios_de_la_naturaleza_versi_n_1_0.md`: **17**
* `gu_a_de_armaduras_y_escudos_v1_0.md`: **11**
* `gu_a_oficial_de_aptitudes_heroicas_v1_0.md`: **1**

### 2.5. Mega-secciones (>800 tokens estimados — Sección 3 Chunking)
Solo 2 secciones exceden el techo recomendado de 300–800 tokens:
* `gu_a_oficial_de_razas_y_linajes_v1_0.md` (`L55–L78`, **~832 tokens**): *5. Diccionario Mecánico de Rasgos Especiales*.
* `guia_oficial_crear_ficha.md` (`L168–L216`, **~913 tokens**): *Rasgos Negativos disponibles* (tabla de 43 filas).

### 2.6. Inconsistencias en Nombres de Archivo y Fines de Línea
* **24 de 26 archivos** tienen caracteres españoles perdidos y reemplazados por `_` (`gu_a`, `munici_n`, `creaci_n`, `m_gicas`, `caracter_sticas`, `sanaci_n`, `compa_eros`, `progresi_n`, `versi_n`).
* **Convención de versión inconsistente:** 19 archivos usan `v1_0` / `v1_2` / `v2_0`, 6 usan `versi_n_1_0` y 1 (`guia_oficial_crear_ficha.md`) no lleva versión.
* **EOL mixto:** **25/26** archivos usan `CRLF` (`\r\n`) y 1 (`gu_a_oficial_para_usuarios_de_magia_vil_v1_0.md`) usa `LF` (`\n`). Para que `content_hash` (AC-06) sea idempotente entre entornos, es obligatorio normalizar a `LF`.

### 2.7. Ambigüedades y Referencias Anafóricas (AC-01, AC-04)
* **AC-01 (referencia anafórica real):** [gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md](file:///d:/Github/DMAI/docs/manual/gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md#L56) dice *"utiliza el valor de $M$ de la tabla anterior"*. Si ese bloque se recupera aislado, pierde la referencia a la tabla de multiplicadores.
* **AC-04 (lenguaje no acotado):** [gu_a_oficial_de_estados_alterados_v1_0.md](file:///d:/Github/DMAI/docs/manual/gu_a_oficial_de_estados_alterados_v1_0.md) contiene **22 apariciones de `"puede variar"`**. Aunque algunas ya incluyen rango (ej. `DT 14–16`), otras dejan abierta la regla sin fórmula ni cota (ej. *"según la extensión y profundidad de las quemaduras"*, *"según la intensidad del conjuro"*).
* **Nota de tono (no bloqueante):** [gu_a_oficial_para_usuarios_de_lo_arcano_versi_n_1_0.md](file:///d:/Github/DMAI/docs/manual/gu_a_oficial_para_usuarios_de_lo_arcano_versi_n_1_0.md#L23) incluye un comentario coloquial (*"Si quieres dominar todos los elementos sin penalización, hazte un chamán, mi rey"*). Conviene neutralizarlo a prosa de referencia.

### 2.8. Solapamiento Semántico entre Secciones (AC-07)
No hay pares `>= 0.92`, pero existen **7 pares con similitud TF-IDF `>= 0.70`**:

| Similitud | Sección A | Sección B | Diagnóstico |
| :---: | :--- | :--- | :--- |
| **0.880** | `armaduras_y_escudos_v1_0.md:L148` | `armas_y_munici_n_v1_0.md:L158` | Pasos de creación de objeto en *TRP3 Extended* casi idénticos → extraer a guía común o enlazar. |
| **0.815** | `combate_v1_0.md:L115` | `reglas_del_sistema_versi_n_1_0.md:L21` | Críticos/pifias/reglas base solapadas → definir fuente canónica única (`parent_doc_id`). |
| **0.791** | `armaduras_y_escudos_v1_0.md:L113` | `armas_y_munici_n_v1_0.md:L127` | Reglas compartidas de fabricación/reparación. |
| **0.791** | `elune_v1_0.md:L20` | `la_luz_sagrada_v2_0.md:L31` | Vocabulario y estructura doctrinal similar (normal en guías de clase). |
| **0.759** | `la_luz_sagrada_v2_0.md:L31` | `chi_v1_0.md:L7` | Vocabulario compartido de *Espíritu / Fe / sanción* (revisar diferenciación de `topic_tags`). |
| **0.722** | `razas_y_linajes_v1_0.md:L16` | `guia_oficial_crear_ficha.md:L88` | Solapamiento entre guía v1.0 y guía sin versión (parte de la contradicción anterior). |
| **0.706** | `armaduras_y_escudos_v1_0.md:L175` | `armas_y_munici_n_v1_0.md:L175` | Paso 3 (equipar en TRP3) duplicado. |

---

## 3. Matriz Detallada por Archivo (26 `.md`)

| Archivo | Bytes | Tokens est. | Ver. nombre | Ver. texto | H1 | Headings | Tablas (max filas) | Mega (>800t) | `<br>` | Vagos* | EOL |
| :--- | ---: | ---: | :---: | :---: | :---: | :---: | :---: | :---: | ---: | ---: | :---: |
| `gu_a_de_armaduras_y_escudos_v1_0.md` | 14.270 | 2.942 | 1.0 | 1.0 | 1 | 23 | 6 (8) | 0 | **11** | 1 | CRLF |
| `gu_a_de_armas_y_munici_n_v1_0.md` | 16.152 | 3.613 | 1.0 | 1.0 | 1 | 17 | 7 (13) | 0 | 0 | 1 | CRLF |
| `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md` | 15.007 | 3.212 | 1.0 | 1.0 | 1 | 15 | 2 (9) | 0 | 0 | 4 | CRLF |
| `gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md` | 22.096 | 4.575 | 1.2 | 1.2 | 1 | 16 | 2 (8) | 0 | 0 | 6 | CRLF |
| `gu_a_oficial_de_aptitudes_heroicas_v1_0.md` | 9.922 | 2.006 | 1.0 | 1.0 | 1 | 17 | 1 (8) | 0 | **1** | 1 | CRLF |
| `gu_a_oficial_de_atributos_y_talentos_v1_0.md` | 19.617 | 3.718 | 1.0 | 1.0 | 1 | 17 | 1 (6) | 0 | 0 | 0 | CRLF |
| `gu_a_oficial_de_caracter_sticas_especiales_de_raza_v1_0.md` | 16.472 | 3.124 | 1.0 | 1.0 | 1 | 14 | 1 (12) | 0 | 0 | 3 | CRLF |
| `gu_a_oficial_de_combate_v1_0.md` | 18.595 | 3.700 | 1.0 | 1.0 | 1 | 20 | 2 (7) | 0 | 0 | 2 | CRLF |
| `gu_a_oficial_de_estados_alterados_v1_0.md` | 22.346 | 4.263 | 1.0 | 1.0 | 1 | 17 | 1 (14) | 0 | 0 | **24** | CRLF |
| `gu_a_oficial_de_heridas_y_sanaci_n_v1_0.md` | 13.529 | 2.670 | 1.0 | 1.0 | 1 | 12 | 2 (7) | 0 | 0 | 3 | CRLF |
| `gu_a_oficial_de_mascotas_compa_eros_e_invocaciones_versi_n_1_0.md` | 13.432 | 2.635 | 1.0 | 1.0 | **0** | 12 | 3 (12) | 0 | 0 | 4 | CRLF |
| `gu_a_oficial_de_progresi_n_y_niveles_versi_n_1_0.md` | 15.082 | 3.353 | 1.0 | 1.0 | 1 | 16 | 6 (13) | 0 | 0 | 0 | CRLF |
| `gu_a_oficial_de_razas_y_linajes_v1_0.md` | 13.703 | 2.654 | 1.0 | 1.0 | **0** | 9 | 4 (8) | **1** | **52** | 1 | CRLF |
| `gu_a_oficial_de_recursos_del_sistema_v1_0.md` | 14.675 | 2.997 | 1.0 | 1.0 | 1 | 21 | 3 (7) | 0 | 0 | 2 | CRLF |
| `gu_a_oficial_de_reglas_del_sistema_versi_n_1_0.md` | 17.248 | 3.437 | 1.0 | 1.0 | 1 | 19 | 5 (9) | 0 | 0 | 1 | CRLF |
| `gu_a_oficial_para_usuarios_de_elune_v1_0.md` | 10.017 | 2.113 | 1.0 | 1.0 | 1 | 11 | 1 (4) | 0 | 0 | 0 | CRLF |
| `gu_a_oficial_para_usuarios_de_la_luz_sagrada_v2_0.md` | 15.394 | 3.240 | 2.0 | 2.0 | **0** | 17 | 1 (8) | 0 | 0 | 1 | CRLF |
| `gu_a_oficial_para_usuarios_de_la_naturaleza_versi_n_1_0.md` | 15.235 | 3.023 | 1.0 | 1.0 | 1 | 13 | 1 (8) | 0 | **17** | 1 | CRLF |
| `gu_a_oficial_para_usuarios_de_lo_arcano_versi_n_1_0.md` | 12.626 | 2.562 | 1.0 | 1.0 | **0** | 15 | 1 (7) | 0 | 0 | 0 | CRLF |
| `gu_a_oficial_para_usuarios_de_magia_vil_v1_0.md` | 9.166 | 1.877 | 1.0 | 1.0 | 1 | 9 | 1 (6) | 0 | 0 | 2 | **LF** |
| `gu_a_oficial_para_usuarios_de_nigromancia_v1_0.md` | 12.078 | 2.416 | 1.0 | 1.0 | 1 | 13 | 0 (0) | 0 | 0 | 1 | CRLF |
| `gu_a_oficial_para_usuarios_de_sombras_v1_0.md` | 10.829 | 2.277 | 1.0 | 1.0 | 1 | 13 | 2 (7) | 0 | 0 | 2 | CRLF |
| `gu_a_para_usuarios_de_chi_v1_0.md` | 13.618 | 2.838 | 1.0 | 1.0 | 1 | 18 | 1 (13) | 0 | 0 | 1 | CRLF |
| `gu_a_para_usuarios_elementalistas_v1_0.md` | 12.205 | 2.461 | 1.0 | 1.0 | 1 | 13 | 3 (14) | 0 | 0 | 0 | CRLF |
| `guia_oficial_crear_ficha.md` | 24.824 | 5.243 | **—** | **—** | **0** | 33 | 11 (43) | **1** | 0 | 9 | CRLF |
| `sistema_de_profesiones_v1_0.md` | 12.533 | 2.604 | 1.0 | 1.0 | 1 | 15 | 4 (15) | 0 | 0 | 1 | CRLF |

*\*La columna **Vagos** refleja coincidencias léxicas crudas (incluye términos de mecánica como "Acción Rápida"). Los únicos casos relevantes tras revisión contextual son `"puede variar"` (22 en `estados_alterados_v1_0.md`) y expresiones como `etc.`, `generalmente` o `normalmente`.*

---

## 4. Plan de Actuación para Mejorar los Manuales

Se propone ejecutar las mejoras en **4 fases ordenadas por impacto en RAG/Qdrant**:

### Fase P0 — Integridad de la Verdad y Metadatos Obligatorios (Bloqueante)
1. **Resolver las contradicciones de `guia_oficial_crear_ficha.md`:**
   * Decidir una sola fuente de verdad:
     * **Opción A (Recomendada):** Actualizarla a los **7 atributos** (añadiendo *Carisma*), alinear *Visión nocturna* con `razas_y_linajes_v1_0.md` y asignar `version: "1.0"`, `status: active`.
     * **Opción B:** Marcarla como `status: deprecated` y enlazarla con `supersedes` / `parent_doc_id` hacia `gu_a_oficial_de_atributos_y_talentos_v1_0.md` y `gu_a_oficial_de_razas_y_linajes_v1_0.md`.
2. **Añadir frontmatter YAML canónico a los 26 archivos `.md`:**
   ```yaml
   ---
   doc_id: guia_estados_alterados
   version: "1.0"
   status: active          # active | deprecated | draft
   effective_from: "2026-12-04"
   effective_until: null
   supersedes: null
   lang: es
   domain: reglas_sistema  # reglas_sistema | combate | equipo | magia | creacion_personaje | profesiones
   source_type: manual_oficial
   parent_doc_id: guia_reglas_sistema
   topic_tags: [estados_alterados, salvaciones, combate]
   entities: [Aturdido, Sangrado, Veneno, Pre-Muerte]
   content_hash: sha256:<calculado_deterministamente>
   ---
   ```
   * **Criterio de cierre:** 26/26 archivos parsean contra esquema Pydantic/JSON Schema sin campos nulos obligatorios.

### Fase P1 — Normalización Estructural y Sanitización (Alta)
3. **Unificar jerarquía de encabezados (`H1` → `H2` → `H3`):**
   * Promover en +2 niveles los encabezados (`###` → `#`, `####` → `##`, `#####` → `###`) en los **5 archivos** que hoy tienen `H1 = 0`.
4. **Eliminar HTML residual (`<br>`):**
   * Reemplazar las **81 etiquetas `<br>`** en los 4 archivos afectados por separadores Markdown limpios (`; `, ` · ` o listas compactas fuera de tabla) preservando los encabezados de columna.
5. **Normalizar fines de línea a `LF` (`\n`) y nombres de archivo (opcional con redirección en ingesta):**
   * Convertir los 25 archivos `CRLF` a `LF` para garantizar `content_hash` idempotente entre Windows y Linux.
   * Estandarizar el patrón de nombres a `kebab-case` o `snake_case` ASCII sin pérdida ambigua (`guia_armaduras_escudos_v1_0.md`, unificando `versi_n_1_0` → `v1_0`). *(Nota: mantener un mapa de alias si el código o pruebas referencian nombres antiguos.)*
6. **Subdividir las 2 mega-secciones (>800 tokens):**
   * En `razas_y_linajes_v1_0.md`, convertir cada rasgo especial (o agrupar por facción/tipo) en un `###` propio para que cada chunk sea recuperable individualmente (~150–300 tokens).
   * En `guia_oficial_crear_ficha.md`, dividir la tabla de 43 *Rasgos Negativos* en subtablas por categoría (Físicos, Mentales/Sociales, Mágicos, Interpretativos) o por rango alfabético (`A–G`, `H–P`, `R–Z`), manteniendo la cabecera en cada bloque.

### Fase P2 — Calidad Semántica, Desambiguación y Cruce Multi-Documento (Media)
7. **Corregir la referencia anafórica de AC-01:**
   * En `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md:L56`, sustituir *"de la tabla anterior"* por la referencia explícita *"de la Tabla de Multiplicadores de Daño $M$ (Sección 3.A)"*.
8. **Acotar reglas abiertas en `gu_a_oficial_de_estados_alterados_v1_0.md` (AC-04):**
   * Sustituir las ocurrencias abiertas de `"puede variar"` por rangos explícitos o fórmulas/referencias (ej. *"DT 12 base; DT 14–16 para fuego alquímico, elemental intenso o vil"*), dejando claro cuándo interviene el Máster.
9. **Eliminar duplicación funcional de *TRP3 Extended* (`sim = 0.88`):**
   * Extraer la guía de configuración en *TRP3 Extended* compartida entre `armaduras_y_escudos_v1_0.md` y `armas_y_munici_n_v1_0.md` a un documento propio (ej. `guia_implementacion_trp3_extended_v1_0.md`) y referenciarlo vía `doc_id` / `topic_tags`, dejando en cada guía solo la tabla de valores válidos de tooltip.
10. **Clarificar la fuente canónica de Críticos/Pifias (`sim = 0.815`):**
    * Dejar la regla normativa completa en `combate_v1_0.md` y convertir el bloque de `reglas_del_sistema_versi_n_1_0.md` en un resumen conciso con enlace al `doc_id` canónico.
11. **Neutralizar el tono coloquial puntual:**
    * Reescribir la nota *"hazte un chamán, mi rey"* en `lo_arcano_versi_n_1_0.md:L23` como aclaración neutral de mecánica.

### Fase P3 — Gate Automatizado Pre-Ingesta en Qdrant (Prevención Continua)
12. **Crear un validador determinista CLI (`scripts/validate_manuals.py`)** que falle en CI o antes de indexar si:
    1. Falta frontmatter o no cumple el esquema obligatorio (`doc_id`, `version`, `status`, `effective_from`, `lang`, `domain`, `content_hash`).
    2. Hay `H1 != 1`, saltos de nivel, tablas malformadas, bloques de código sin cerrar, HTML residual (`<br>`, etc.), `CRLF` o caracteres de control.
    3. Existe alguna sección > 800 tokens sin partición sintáctica.
    4. Hay colisión de `content_hash` entre archivos distintos o dos documentos `active` con el mismo `doc_id`.
    5. Existe un cluster con similitud coseno `>= 0.92` sin etiqueta de revisión explícita.
13. **Alinear el pipeline de Qdrant con la Sección 3 del AC:**
    * `point_id` determinista con **UUIDv5(`doc_id`, `version`, `chunk_index`)**.
    * Índices `keyword` sobre `domain`, `doc_id`, `status`, `lang`, `source_type`, `parent_doc_id` y `topic_tags`/`entities`.
    * Linaje completo en `payload` (`section_path`, `chunk_index`, `prev_chunk_id`, `next_chunk_id`).
    * *Smoke eval* automático con un set dorado de consultas (incluyendo atributos, *Visión nocturna*, estados alterados y tooltips TRP3).
    * Publicación con alias blue/green (`collection_alias`) para permitir *rollback* instantáneo.
