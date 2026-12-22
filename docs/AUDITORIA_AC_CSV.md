# Auditoría de Cumplimiento AC — Catálogos CSV (`docs/manual`)

**Fecha:** 2026-12-22  
**Alcance:** Los **20 archivos `.csv`** en `docs/manual/` (**492.643 bytes**, **~121.187 tokens estimados**, **987 filas brutas / 816 únicas** tras deduplicar los 2 pares espejo).  
**Criterios de referencia:**
1. **AC-01 a AC-09** (RFC 2119 para Fuentes de Verdad en RAG / Qdrant, alineado con [AUDITORIA_AC_MANUALES.md](file:///d:/Github/DMAI/docs/AUDITORIA_AC_MANUALES.md)).
2. **Cruce mecánico** contra [gu_a_de_armaduras_y_escudos_v1_0.md](file:///d:/Github/DMAI/docs/manual/gu_a_de_armaduras_y_escudos_v1_0.md) (`guia_armaduras_y_escudos` v1.0).

---

## 1. Resumen Ejecutivo

Los catálogos CSV están **separados lógicamente en dos bloques** para esta auditoría:

| Bloque | Archivos | Bytes | Tokens est. | Filas brutas | Filas únicas | CRLF / LF | BOM |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A. Hechizos y Runas** | 12 (10 hechizos + 2 runas) | 434.470 | ~106.865 | 764 | 593 | 10 / 2 | 0 |
| **B. Habilidades, Heroicas y Rasgos** | 8 (5 habilidades + 1 heroicas + 2 rasgos) | 58.173 | ~14.322 | 223 | 223 | 3 / 5 | 2 |
| **Total corpus CSV** | **20** | **492.643** | **~121.187** | **987** | **816** | **13 / 7** | **2** |

### Matriz de Cumplimiento AC-01 a AC-09 (Global vs. por Bloque)

| Criterio | Nivel | Hechizos y Runas (12) | Habilidades y Rasgos (8) | Evidencia principal |
| :--- | :---: | :---: | :---: | :--- |
| **AC-01** Autocontención semántica | `MUST` | ✅ **CUMPLE** | ⚠️ **PARCIAL** | **0** referencias anafóricas (`tabla anterior`, etc.) en ambos bloques. En `heroics-examples.csv` hay 13 celdas multilínea con formato TRP3 que requieren normalización para ser autocontenidas al vectorizar. |
| **AC-02** Jerarquía / integridad tabular | `MUST` | ❌ **NO CUMPLE** | ❌ **NO CUMPLE** | **Hechizos/Runas:** `magic_runes.csv` y su espejo tienen **125/131 filas con columnas desalineadas** (comas sin entrecomillar) y **4 esquemas distintos**. **Habilidades:** `cat_logo_de_habilidades_de_constituci_n.csv` tiene **20/24 filas con columnas rotas**, **7 esquemas distintos** en 8 archivos, **8 etiquetas XML/HTML** en `heroics-examples.csv` y **2 archivos con BOM UTF-8**. |
| **AC-03** Unión y recomposición determinista | `MUST` | ❌ **NO CUMPLE** | ❌ **NO CUMPLE** | **0/20** tienen sidecar de metadatos (`doc_id`, `chunk_index`, `prev_chunk_id`, `next_chunk_id`). Solo **2/20** (runas) incluyen columna `id`. Nombres de archivo inconsistentes (inglés vs. español, acentos perdidos como `constituci_n` / `sabidur_a`). |
| **AC-04** Lenguaje verificable y no ambiguo | `SHOULD` | ⚠️ **PARCIAL** | ⚠️ **PARCIAL** | La mayoría usa fórmulas cerradas (`1d6`, `DT`, turnos). Solo 1 caso léxico real de vaguedad en hechizos (*"normalmente"* en `hechizos_de_chi.csv:L6`; el resto de coincidencias de `"alrededor de"` son radios espaciales AoE). Sin embargo, el **cruce con Armaduras y Escudos** revela reglas abiertas/incompletas (ej. `Ignorar Dolor`, `Machaque colosal`, `Muro de escudo`). |
| **AC-05** Separación datos vs. instrucciones | `MUST` | ✅ **CUMPLE** | ✅ **CUMPLE** | **0** intentos de *prompt injection* o directivas al LLM en las 987 filas. |
| **AC-06** Deduplicación exacta | `MUST` | ❌ **NO CUMPLE** | ✅ **CUMPLE** *(sin hash)* | **2 pares espejo 100% idénticos** (tras normalizar EOL): `grimorio_de_hechizos_de_elune.csv` ≡ `hechizos_de_elune.csv` (40 filas) y `cat_logo_completo_de_runas_m_gicas_12_escuelas.csv` ≡ `magic_runes.csv` (131 filas). **0/20** declaran `content_hash`. |
| **AC-07** Deduplicación semántica / colisiones | `MUST` | ⚠️ **PARCIAL** | ❌ **NO CUMPLE** | **Hechizos:** 0 pares `>= 0.92`, pero 4 pares `>= 0.79` (3 Resguardos arcanos y *Resurrección Ancestral Suprema* vs *Renacimiento Verdadero* = `0.841`) y **6 nombres repetidos entre escuelas**. **Habilidades:** **2 pares TF-IDF `>= 0.92`** entre rasgos opuestos (*Desastroso*/*Buen aprendiz* `0.952`, *Sordera*/*Oído agudo* `0.927`). Además, **2 colisiones exactas de nombre entre ambos bloques** (*Desvanecerse* y *Silencio Absoluto*). |
| **AC-08** Vigencia y supersedencia | `MUST` | ❌ **NO CUMPLE** | ❌ **NO CUMPLE** | **0/20** tienen `version`, `status`, `effective_from`, `effective_until` ni `supersedes`. **4 archivos de habilidades** llevan prefijo/sufijo de borrador (`propuesta_*`, `-examples`) sin estado formal. |
| **AC-09** Trazabilidad de origen | `MUST` | ❌ **NO CUMPLE** | ❌ **NO CUMPLE** | **0/20** tienen archivo sidecar con URI canónica, checksum ni `ingested_at`. |
| **Antipatrón: Contradicciones silenciosas** | `MUST NOT` | ⚠️ **PARCIAL** | ❌ **FALLA** | En cruce con `guia_armaduras_y_escudos` v1.0, **`Golpe de escudo`** (`cat_logo_de_habilidades_de_fuerza.csv:L17`) contradice la escala de daño por tipo de escudo y la terminología `Brutalidad`. |
| **Antipatrón: Mezcla de idiomas sin `lang`** | `MUST NOT` | ⚠️ **PARCIAL** | ⚠️ **PARCIAL** | El contenido de las celdas está en español (`0` bloques en inglés), pero **6 nombres de archivo** y varias columnas usan inglés (`spells`, `magic_runes`, `heroics-examples`, `image_url`, `Cooldown`) y **0/20** declaran `lang: es`. |
| **Antipatrón: Mega-filas (>800 tokens)** | `MUST NOT` | ✅ **CUMPLE** | ✅ **CUMPLE** | Ninguna fila supera 800 tokens (máx. Hechizos/Runas: **340 tok**; máx. Habilidades: **167 tok**). |

---

## 2. Bloque A — Hechizos y Runas (12 archivos)

### 2.1. Inventario y métricas por archivo

| Archivo | Bytes | Tok est. | Filas | Cols | Esquema | EOL | Filas col. rotas | ID fila | Colisiones / Dups |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| [arcane_spells.csv](file:///d:/Github/DMAI/docs/manual/arcane_spells.csv) | 17.719 | ~4.347 | 100 | 12 | `S1` (sin `Utilidad`) | CRLF | 0 | No | 3 Resguardos muy similares (`0.80–0.86`) |
| [elemental_spells.csv](file:///d:/Github/DMAI/docs/manual/elemental_spells.csv) | 21.560 | ~5.291 | 50 | 13 | `S3` (`Espíritu`) | CRLF | 0 | No | Sim. `0.841` con *Renacimiento Verdadero* |
| [grimorio_de_hechizos_de_elune.csv](file:///d:/Github/DMAI/docs/manual/grimorio_de_hechizos_de_elune.csv) | 14.154 | ~3.488 | 40 | 13 | `S3` (`Espíritu`) | **LF** | 0 | No | **Espejo exacto de `hechizos_de_elune.csv`** |
| [hechizos_de_elune.csv](file:///d:/Github/DMAI/docs/manual/hechizos_de_elune.csv) | 14.194 | ~3.498 | 40 | 13 | `S3` (`Espíritu`) | CRLF | 0 | No | **Espejo exacto** + 4 nombres en `nature_spells.csv` |
| [hechizos_de_chi.csv](file:///d:/Github/DMAI/docs/manual/hechizos_de_chi.csv) | 19.443 | ~4.783 | 40 | 13 | `S3` (`Espíritu`) | CRLF | 0 | No | 1 vaguedad real (*"normalmente"*, L6) |
| [hechizos_de_nigromancia.csv](file:///d:/Github/DMAI/docs/manual/hechizos_de_nigromancia.csv) | 15.160 | ~3.711 | 34 | 13 | `S4` (`Maná`) | CRLF | 0 | No | — |
| [hechizos_vil.csv](file:///d:/Github/DMAI/docs/manual/hechizos_vil.csv) | 18.193 | ~4.475 | 50 | 13 | `S4` (`Maná`) | CRLF | 0 | No | 2 nombres compartidos con `shadow_spells.csv` |
| [holy_light_spells.csv](file:///d:/Github/DMAI/docs/manual/holy_light_spells.csv) | 21.596 | ~5.315 | 50 | 13 | `S3` (`Espíritu`) | CRLF | 0 | No | — |
| [nature_spells.csv](file:///d:/Github/DMAI/docs/manual/nature_spells.csv) | 22.072 | ~5.433 | 50 | 13 | `S4` (`Maná`) | CRLF | 0 | No | 4 nombres compartidos con *Elune* |
| [shadow_spells.csv](file:///d:/Github/DMAI/docs/manual/shadow_spells.csv) | 10.550 | ~2.585 | 48 | 13 | `S4` (`Maná`) | CRLF | 0 | No | 2 con *Vil* + **2 con *Destreza*** |
| [cat_logo_completo_de_runas_m_gicas_12_escuelas.csv](file:///d:/Github/DMAI/docs/manual/cat_logo_completo_de_runas_m_gicas_12_escuelas.csv) | 129.849 | ~31.953 | 131 | 17 | `S2` (runas) | **LF** | **125** | Sí (`id`) | **Espejo exacto de `magic_runes.csv`** |
| [magic_runes.csv](file:///d:/Github/DMAI/docs/manual/magic_runes.csv) | 129.980 | ~31.986 | 131 | 17 | `S2` (runas) | CRLF | **125** | Sí (`id`) | **Espejo exacto**, 82/131 `image_url` corruptos |

### 2.2. Hallazgos críticos en Hechizos y Runas
1. **Corrupción estructural grave en Runas (`magic_runes.csv` y espejo):**
   * **125 de 131 filas** tienen entre 18 y 22 campos en vez de 17 debido a comas sin entrecomillar en `preparacion` y trazados.
   * Como consecuencia, **82 filas** desplazan texto de `salvacion` o `preparacion` dentro de `image_url` (ej. L2 `runa_arcana_caida_pluma` pone *"No aplica (objetivo voluntario)."* en `image_url`).
   * En L3 (`runa_arcana_poder`) **falta el campo `descripcion_base`**, desplazando toda la fila a la izquierda.
2. **Duplicados exactos a nivel de archivo (AC-06):**
   * `grimorio_de_hechizos_de_elune.csv` (LF) y `hechizos_de_elune.csv` (CRLF) son **byte a byte idénticos** tras normalizar fines de línea.
   * `cat_logo_completo_de_runas_m_gicas_12_escuelas.csv` (LF) y `magic_runes.csv` (CRLF) son **byte a byte idénticos** tras normalizar fines de línea.
   * **Riesgo RAG:** al indexar ambos pares, se duplican 171 registros en Qdrant y se consume espacio del *top-k* con resultados idénticos.
3. **Deriva de esquemas (4 variantes):**
   * `S1` (`arcane_spells.csv`): 12 cols, `Descripción` al final y **sin columna `Utilidad`**.
   * `S2` (Runas): 17 cols en `snake_case`.
   * `S3` (`elemental`, `elune`, `chi`, `holy_light`): 13 cols con recurso **`Espíritu`**.
   * `S4` (`nigromancia`, `vil`, `nature`, `shadow`): 13 cols con recurso **`Maná`**.
4. **Nombres duplicados entre escuelas (6 casos):**
   * *Elune* ↔ *Naturaleza*: `Fuego Lunar`, `Lluvia de Estrellas`, `Oleada de Estrellas`, `Furia de Elune`.
   * *Vil* ↔ *Sombras*: `Transfusión de Vida`, `Maldición de Debilidad`.
   * *Nota:* sin `doc_id`/escuela obligatorio en el `payload` o en el nombre canónico, una consulta directa en RAG puede mezclar costes o efectos de distintas escuelas.

---

## 3. Bloque B — Habilidades, Heroicas y Rasgos (8 archivos)

### 3.1. Inventario y métricas por archivo

| Archivo | Bytes | Tok est. | Filas | Cols | Esquema | EOL | BOM | Filas col. rotas | Hallazgos clave |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| [cat_logo_de_habilidades_de_constituci_n.csv](file:///d:/Github/DMAI/docs/manual/cat_logo_de_habilidades_de_constituci_n.csv) | 7.296 | ~1.796 | 24 | 9 | `H1` | LF | No | **20** | Comas sin entrecomillar en descripción (10–11 cols) |
| [cat_logo_de_habilidades_de_fuerza.csv](file:///d:/Github/DMAI/docs/manual/cat_logo_de_habilidades_de_fuerza.csv) | 8.845 | ~2.187 | 30 | 8 | `H2` | LF | No | 0 | **Contradicción `Golpe de escudo`** con guía de armaduras |
| [propuesta_de_habilidades_de_carisma.csv](file:///d:/Github/DMAI/docs/manual/propuesta_de_habilidades_de_carisma.csv) | 8.876 | ~2.184 | 28 | 9 | `H4` | LF | No | 0 | Estado `propuesta_` sin metadato `status` |
| [propuesta_de_habilidades_de_destreza.csv](file:///d:/Github/DMAI/docs/manual/propuesta_de_habilidades_de_destreza.csv) | 9.069 | ~2.226 | 30 | 8 | `H5` | LF | No | 0 | Estado `propuesta_` + **2 colisiones con `shadow_spells.csv`** |
| [propuesta_de_habilidades_de_sabidur_a.csv](file:///d:/Github/DMAI/docs/manual/propuesta_de_habilidades_de_sabidur_a.csv) | 8.106 | ~1.998 | 24 | 9 | `H4` | LF | No | 0 | Estado `propuesta_` sin metadato `status` |
| [heroics-examples.csv](file:///d:/Github/DMAI/docs/manual/heroics-examples.csv) | 4.890 | ~1.208 | 17 | 6 | `H3` | CRLF | No | 0 | **13 celdas multilínea** + **8 tags XML/HTML** (`<HP>`, `<img>`) |
| [rasgos_negativos.csv](file:///d:/Github/DMAI/docs/manual/rasgos_negativos.csv) | 6.390 | ~1.570 | 41 | 3 | `H6` | CRLF | **Sí** | 0 | BOM `\ufeffRasgo`; pares espejo con rasgos positivos |
| [rasgos_positivos.csv](file:///d:/Github/DMAI/docs/manual/rasgos_positivos.csv) | 4.701 | ~1.153 | 29 | 4 | `H7` | CRLF | **Sí** | 0 | BOM `\ufeffRasgo`; 2 pares `>= 0.92` con rasgos negativos |

### 3.2. Hallazgos críticos en Habilidades, Heroicas y Rasgos
1. **Corrupción estructural en Constitución:** **20 de 24 filas** en `cat_logo_de_habilidades_de_constituci_n.csv` tienen 10–11 columnas en vez de 9 por comas sin entrecomillar en `Descripción y Efecto Mecánico` (p. ej. `Última Carga`, `Ignorar Dolor`, `Regeneración Frenética`, `Piel de Hierro`).
2. **Deriva extrema de esquemas (7 variantes para 8 archivos):**
   * Solo `propuesta_de_habilidades_de_carisma.csv` y `propuesta_de_habilidades_de_sabidur_a.csv` comparten esquema (`H4`).
   * Los mismos conceptos cambian de nombre entre archivos: `Duración (Turnos)` / `Turnos de Efecto` / `Turnos` / `Duracion`; `Enfriamiento` / `Turnos de Enfriamiento (Cooldown)`; `Ranuras` / `Coste de Ranuras`; `Descripción y Efecto Mecánico` / `Descripción` / `Descripcion`.
3. **Etiquetas no estándar / HTML residual en `heroics-examples.csv`:**
   * Fila L3 (*Al Valhalla*) contiene `<HP>` y etiquetas TRP3 `<img>Interface/Icons/...</img>` (8 etiquetas totales), además de 13 celdas multilínea que rompen ingestores CSV simples línea-a-línea.
4. **BOM UTF-8 en Rasgos:**
   * `rasgos_negativos.csv` y `rasgos_positivos.csv` empiezan por `\xef\xbb\xbf`, haciendo que lectores estándar vean la columna como `\ufeffRasgo`.
5. **Similitud léxica alta entre rasgos opuestos (AC-07):**
   * `Desastroso` (`rasgos_negativos.csv:L16`) vs `Buen aprendiz` (`rasgos_positivos.csv:L9`): similitud **0.952**.
   * `Sordera` (`rasgos_negativos.csv:L37`) vs `Oído agudo` (`rasgos_positivos.csv:L19`): similitud **0.927**.
   * `Corto de miras` vs `Tuerto` (`0.877`) y `Zopenco` vs `Cabezota` (`0.854`). *(Son pares mecánicamente opuestos con redacción casi idéntica; conviene incluir metadato `polarity: negative|positive` y reforzar la distinción en el embedding).*
6. **Colisiones de nombre cruzadas (Habilidades vs. Hechizos):**
   * **`Desvanecerse`:** habilidad de Sigilo (`propuesta_de_habilidades_de_destreza.csv:L17`) vs truco de Sombras (`shadow_spells.csv:L10`). Efectos y costes distintos.
   * **`Silencio Absoluto`:** habilidad de Sigilo (`propuesta_de_habilidades_de_destreza.csv:L20`, inmunidad auditiva) vs hechizo de Sombras (`shadow_spells.csv:L24`, silencio mágico). Efectos completamente distintos.

---

## 4. Cruce con `gu_a_de_armaduras_y_escudos_v1_0.md`

Se cruzaron las reglas activas de armaduras y escudos (`Red. Física`, `Red. Mágica`, `Durabilidad`, estado `ROTA`, `Brutalidad`, `Defensa Robusta` y `Golpe con Escudo`) contra todos los CSV deduplicados:

* **Bloque A (Hechizos y Runas):** **118 filas** mencionan `armadura`, `escudo` o términos afines (en su mayoría escudos mágicos de absorción/barrera como *Resguardo de fuego*, *Armadura de escarcha*, *Escudo de Tierra*, *Escudo Óseo* o runas grabables en armaduras/escudos). **Ningún hechizo** aclara si los escudos mágicos se consumen antes o después de la `Red. Física`/`Red. Mágica` de la armadura física ni si reducen la pérdida de `Durabilidad` de la pieza.
* **Bloque B (Habilidades, Heroicas y Rasgos):** **25 filas** referencian armaduras, escudos o `Defensa Robusta`. Hallazgos de coherencia específicos:

| Severidad | Origen CSV | Regla en `gu_a_de_armaduras_y_escudos_v1_0.md` | Conflicto / Vacío detectado |
| :---: | :--- | :--- | :--- |
| 🔴 **Alta** | `cat_logo_de_habilidades_de_fuerza.csv:L17` (**Golpe de escudo**) | Sección 5 (*Escudos*): Ligero `1d4 + Brutalidad`, Medio `1d6 + Brutalidad`, Pesado `1d8 + Brutalidad`. | La habilidad fija **`1d6 + FUE`** sin distinguir tipo de escudo ni usar el atributo `Brutalidad`. |
| 🟠 **Media** | `cat_logo_de_habilidades_de_constituci_n.csv:L3` (**Ignorar Dolor**) | Sección 1: *"Si una armadura mitiga daño, no se aplica el talento pasivo de Fortaleza ni Resistencia Mágica"*. | Dice *"No se acumula con la mitigación de armadura, pero sí la complementa"*, ambiguo respecto a si el 50% se calcula antes o después de la `Red. Física`. |
| 🟠 **Media** | `cat_logo_de_habilidades_de_fuerza.csv:L18` (**Muro de escudo**) | Sección 5: el bloqueo absorbe daño en la `Durabilidad` del escudo y los escudos pesados ya penalizan `-2 Mov`. | No especifica si el escudo pierde `Durabilidad` durante los 2 turnos ni si la reducción del 50% de movimiento se apila con el `-2 Mov` de escudo pesado o la sobrecarga. |
| 🟡 **Baja** | `cat_logo_de_habilidades_de_fuerza.csv:L13` (**Machaque colosal**) | Sección 1: protección **localizada** (`Cabeza`, `Pecho`, `Manos`, `Piernas`) y desgaste de `Durabilidad`. | *"Ignora su Reducción Física"* durante 2 turnos no aclara si aplica a todas las zonas o solo a la golpeada, ni si consume `Durabilidad`. |
| 🟡 **Baja** | `cat_logo_de_habilidades_de_constituci_n.csv:L5` (**Piel de Hierro**) | Sección 1: `Red. Física` localizada. | *"El daño que supere tu Reducción Física"* no distingue armadura física vs. mitigación pasiva. |

---

## 5. Plan de Actuación para Mejorar los Manuales CSV

Se organiza en **4 fases** ordenadas por impacto técnico y de consistencia en RAG/Qdrant:

### Fase P0 — Reparación de Datos Corruptos y Deduplicación (Bloqueante)
1. **Reparar el entrecomillado CSV (RFC 4180) en los 3 archivos con columnas rotas:**
   * `magic_runes.csv` (**125/131 filas** afectadas, incluida la columna `descripcion_base` ausente en L3 `runa_arcana_poder` y los 82 `image_url` desplazados).
   * `cat_logo_de_habilidades_de_constituci_n.csv` (**20/24 filas** afectadas).
   * *Criterio de cierre:* `0` filas con `len(row) != len(header)` usando el parser estándar `csv.reader`.
2. **Eliminar los 2 duplicados espejo exactos (AC-06):**
   * Conservar una sola fuente canónica por par (recomendado: `hechizos_de_elune.csv` y `magic_runes.csv`, o su equivalente ASCII normalizado) y retirar/mover a `archive/` los espejos `grimorio_de_hechizos_de_elune.csv` y `cat_logo_completo_de_runas_m_gicas_12_escuelas.csv`.
3. **Resolver el conflicto directo de `Golpe de escudo` con `guia_armaduras_y_escudos` v1.0:**
   * Actualizar `cat_logo_de_habilidades_de_fuerza.csv:L17` para referenciar el daño base del escudo equipado (`1d4 / 1d6 / 1d8 + Brutalidad` según Ligero/Medio/Pesado) o declarar explícitamente que la habilidad sobrescribe el daño del escudo.

### Fase P1 — Normalización de Esquemas, Codificación y Nombres (Alta)
4. **Unificar codificación y saltos de línea:**
   * Eliminar el **BOM UTF-8** de `rasgos_negativos.csv` y `rasgos_positivos.csv`.
   * Convertir todos los CSV a **`LF` (`\n`)** para garantizar `content_hash` determinista entre Windows y Linux.
5. **Sanitizar `heroics-examples.csv`:**
   * Eliminar las **8 etiquetas XML/HTML** (`<HP>`, `<img>...</img>`) sustituyéndolas por texto plano (`PV`, iconos fuera de la descripción o en columna separada `iconos_trp3`).
   * Aplanar o escapar explícitamente los saltos de línea internos en las 13 celdas multilínea.
6. **Estandarizar esquemas canónicos por bloque:**
   * **Hechizos (`spells`):** unificar `arcane_spells.csv` al esquema de 13 columnas (añadiendo `Utilidad`), renombrando la columna de recurso a `Recurso_Tipo` + `Coste_Recurso` (para evitar tener `Maná` en unos y `Espíritu` en otros).
   * **Habilidades (`skills`):** converger los 5 catálogos de atributos en un único esquema (`id, nombre, atributo, talento, tipo, utilidad, ranuras, acciones, ataque_oportunidad, duracion_turnos, enfriamiento, descripcion, efecto`).
   * **Rasgos (`traits`):** unificar `rasgos_positivos.csv` y `rasgos_negativos.csv` añadiendo `id`, `polaridad` (`positivo|negativo`) y `niveles` (vacío o `1` para negativos).
7. **Añadir IDs únicos deterministas (`id`)** a los 18 CSV que carecen de él (ej. `spell:sombras:desvanecerse`, `skill:destreza:desvanecerse`, `trait:neg:sordera`).

### Fase P2 — Metadatos Sidecar, Desambiguación y Cruce de Reglas (Media)
8. **Crear metadatos sidecar (`docs/manual/_manifest.csv_meta.yaml` o `*.meta.json`)** para los 18 CSV canónicos con los campos obligatorios de AC-03/AC-08/AC-09:
   ```yaml
   doc_id: catalogo_hechizos_sombras
   version: "1.0"
   status: active          # active | draft (propuestas) | deprecated
   effective_from: "2026-12-22"
   effective_until: null
   supersedes: null
   lang: es
   domain: magia           # magia | runas | habilidades | heroicas | rasgos
   source_type: catalogo_csv
   parent_doc_id: guia_usuarios_sombras
   content_hash: sha256:<calculado_en_LF>
   ```
   * Marcar formalmente los 3 archivos `propuesta_*` y `heroics-examples.csv` con `status: draft` (o promoverlos a `active` eliminando el prefijo `propuesta_`).
9. **Desambiguar colisiones de nombres:**
   * Aclarar en las descripciones o renombrar ligeramente las colisiones cruzadas (`Desvanecerse` y `Silencio Absoluto` entre *Destreza* y *Sombras*).
   * Añadir etiquetas de escuela/fuente explícitas en los 6 hechizos compartidos (*Elune* ↔ *Naturaleza*, *Vil* ↔ *Sombras*) para evitar confusión en búsquedas sin filtro.
10. **Cerrar vacíos de interacción con `gu_a_de_armaduras_y_escudos_v1_0.md`:**
    * Añadir una nota normativa en `gu_a_de_armaduras_y_escudos_v1_0.md` (o en `gu_a_oficial_de_combate_v1_0.md`) definiendo: (a) orden de absorción entre *escudos mágicos* y *armadura física*, (b) si la *durabilidad* se consume al ignorar `Red. Física` (*Machaque colosal*), y (c) interacción de *Ignorar Dolor* y *Muro de escudo* con `Brutalidad`/`Fortaleza` y penalizadores de movimiento.
11. **Corregir la vaguedad puntual** en `hechizos_de_chi.csv:L6` (*"se aplica normalmente a tu vida"* → *"se aplica íntegro a tus PV"*).

### Fase P3 — Gate Automatizado Pre-Ingesta en CI (Prevención Continua)
12. **Extender el validador (`scripts/validate_manuals.py`)** para que valide los `.csv` antes de indexar en Qdrant y falle si:
    1. Alguna fila tiene `len(row) != len(header)` (RFC 4180 estricto).
    2. Existe BOM UTF-8, `CRLF`, caracteres de control o etiquetas HTML/XML residuales.
    3. Hay colisión de `content_hash` normalizado (`LF`) entre dos archivos `active`.
    4. Falta entrada en el manifiesto sidecar o `id` único por fila.
    5. Existen dos entidades distintas con el mismo `nombre` sin `doc_id`/categoría diferenciada en el payload.
13. **Indexación semántica en Qdrant:**
    * Generar `point_id` con **UUIDv5(`doc_id`, `version`, `row_id`)**.
    * Indexar como `keyword` los campos `domain`, `doc_id`, `status`, `lang`, `source_type`, `polaridad`/`escuela`/`atributo` para evitar contaminación cruzada entre hechizos, habilidades y rasgos opuestos.
