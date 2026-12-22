# Auditoría de Cumplimiento AC — Archivos CSV en `docs/manual/`

**Fecha:** 2026-12-22  
**Alcance:** 18 archivos `.csv` activos en `docs/manual/` (más 2 archivos históricos detectados en `docs/manual/archive/` y el manifiesto `docs/manual/_manifest.csv_meta.yaml`).  
**Referencia de contrato:** Criterios de Aceptación (AC-01 a AC-09) para CSV como fuentes de verdad en MongoDB expuestos a tools de LLM.

---

## 1. Resumen Ejecutivo

| Categoría | Archivos | Filas de datos | Esquema unificado | Estado manifiesto | Veredicto global AC |
| --- | ---: | ---: | --- | --- | --- |
| **`hechizos`** | 9 | 462 | Sí (16 cols idénticas) | 9 `active` | **CUMPLE PARCIAL** (bloqueos en AC-04 y AC-05/AC-07) |
| **`habilidades`** | 5 | 136 | Sí (13 cols idénticas) | 2 `active`, 3 `draft` | **NO APTO aún** (vacíos estructurales + `draft` + AC-04) |
| **`heroicas`** | 1 | 17 | Sí (8 cols) | 1 `draft` | **NO APTO aún** (tipado inconsistente + `draft` + AC-04) |
| **`rasgos`** | 2 | 70 | Sí (6 cols idénticas) | 2 `active` | **APTO para fusión controlada** (tras normalizar `niveles` e `incompatibilidades`) |
| *Fuera de las 4 categorías (`runas`)* | 1 | 131 | Sí (17 cols) | 1 `active` | **CUMPLE PARCIAL** (130/131 `descripcion_base` vacías, IDs sin namespace `:`) |
| *Histórico (`archive/`)* | 2 | 171 | No | No catalogado | **EXCLUIR** de ingesta activa (125 filas corruptas en runas archive; cabeceras no canónicas en Elune archive) |

### Hallazgos globales transversales (AC-01 a AC-09)

- **AC-01 (Codificación, delimitador, RFC 4180, `\n`) — `PASS` en activos:** Los 18 CSV activos están en UTF-8 **sin BOM**, delimitador `,`, saltos de línea `\n` (`CRLF=0`, `CR_only=0`), 0 celdas multilínea y 0 filas con longitud errónea. *(Nota: el delimitador `,` debería declararse explícitamente en `_manifest.csv_meta.yaml`.)*
- **AC-02 (Cabeceras canónicas `snake_case`, sin colisiones) — `PASS` en activos:** Los 18 archivos tienen cabeceras únicas en `snake_case`, sin espacios, sin columnas vacías, sin duplicados ni caracteres de control. *(Falla en `archive/grimorio_de_hechizos_de_elune.csv`.)*
- **AC-03 (Clave de fila y linaje obligatorio) — `PARTIAL`:** Todos los CSV activos tienen columna `id` sin nulos y sin duplicados dentro ni entre archivos de su categoría; `_manifest.csv_meta.yaml` aporta `doc_id`, `version`, `status`, `effective_from` y `content_hash` SHA-256 (**18/18 hashes coinciden exactamente**). Faltan en el pipeline de ingesta los campos por fila `source_id`, `batch_id`, `row_number` (1-based) y `checksum_file` persistidos en `meta`. Además, `magic_runes.csv` usa IDs planos (`runa_arcana_caida_pluma`) en lugar del patrón `namespace:subtipo:slug` del resto.
- **AC-04 (Tipado explícito y `split`/`merge` sin pérdida) — `FAIL` en 3 de 4 categorías:**
  - En **`hechizos`**, `hechizos_de_elune.csv` usa `Sí`/`No` en `ataque_oportunidad` y `canalizable`, mientras los otros 8 archivos usan `True`/`False`.
  - En **`habilidades`**, `ataque_oportunidad` usa `Sí`/`No` (o vacío `''` en 60 filas) en lugar de booleanos; además hay columnas enteras vacías según archivo.
  - En **`heroicas`**, `acciones` mezcla enteros (`0`, `1`) con texto (`1 Adicional`), `enfriamiento` mezcla enteros (`0`, `1`, `3`, `4`, `6`) con texto (`Combate`, `1 Combate`) y `tipo` duplica género (`Pasivo`/`Pasiva`, `Activo`/`Activa`).
  - En **`rasgos`**, `niveles` mezcla entero (`1`) con strings libres (`3 niveles`, `Único`, `No especificado (único/escalable)`, `No especificado`).
  - Las columnas numéricas puras (`ranuras_hechizo`, `coste_recurso`, `acciones`, `turnos`, `enfriamiento` en hechizos; `ranuras`, `acciones`, `duracion_turnos`, `enfriamiento` en habilidades) sí son 100% enteros válidos.
- **AC-05 (Cruce relacional / `join_keys` declarado) — `FAIL` (pendiente):** `_manifest.csv_meta.yaml` solo declara `parent_doc_id` (enlace al `.md`), pero **no** declara `join_keys` ni cardinalidad entre CSVs (p. ej. `rasgos.incompatibilidades` en texto libre, `habilidades.talento`, `heroicas.personaje`, `hechizos.escuela` <-> `magic_runes.escuela`).
- **AC-06 (Aislamiento frente a prompts) — `PASS`:** El escaneo heurístico de directivas/inyección de prompts sobre los 18 CSV activos devolvió **0 coincidencias**.
- **AC-07 (Deduplicación por fila y lote) — `PARTIAL`:** 0 filas duplicadas exactas y 0 `id` duplicados en los 18 CSV activos. Existen **6 nombres de hechizo repetidos entre escuelas distintas** (ver sección `hechizos`), que no rompen la PK (`id`) pero requieren regla explícita de desambiguación para no confundir al LLM. Faltan `row_hash` y `batch_hash` calculados por el pipeline.
- **AC-08 (Historial de cambios y supersedencia) — `PARTIAL`:** El manifiesto ya incluye `version`, `status`, `effective_from`, `effective_until` y `supersedes`. **Alerta:** 4 archivos están en `status: draft` (3 de `habilidades` + `heroics-examples.csv`) y no deben mezclarse como `active` en consultas por defecto. Falta `ingested_at` y la estrategia `active` | `superseded` | `quarantined` en MongoDB.
- **AC-09 (Auditoría de tool calls) — `N/A (capa runtime)`:** Depende del backend/tool MongoDB; no es verificable solo desde los archivos CSV.

---

## 2. Auditoría Detallada por Categoría

### 2.1 Categoría: `hechizos` (9 archivos, 462 filas)

Todos los archivos comparten **exactamente el mismo esquema de 16 columnas** (`split` por escuela seguro para `merge` una vez normalizados los booleanos):

`id`, `nombre`, `escuela`, `tipo`, `utilidad`, `tipo_hechizo`, `efecto`, `ranuras_hechizo`, `recurso_tipo`, `coste_recurso`, `acciones`, `ataque_oportunidad`, `canalizable`, `turnos`, `enfriamiento`, `descripcion`

| Archivo | `doc_id` | Filas | Estado | Hash OK | AC-01/02 | AC-03 (`id`) | AC-04 (tipos) | Nulos / Observaciones |
| --- | --- | ---: | --- | :---: | :---: | :---: | :---: | --- |
| `arcane_spells.csv` | `catalogo_hechizos_arcano` | 100 | `active` | Sí | PASS | PASS | PASS | **`utilidad` vacía en 100/100 filas.** Usa 6 subescuelas en `tipo` (`Conjuración`, `Encantamiento`, `Abjuración`, `Adivinación`, `Ilusión`, `Transmutación`). |
| `elemental_spells.csv` | `catalogo_hechizos_elemental` | 50 | `active` | Sí | PASS | PASS | PASS | Sin nulos. `canalizable` = `False` en 50/50. |
| `hechizos_de_chi.csv` | `catalogo_hechizos_chi` | 40 | `active` | Sí | PASS | PASS | PASS | Sin nulos. |
| `hechizos_de_elune.csv` | `catalogo_hechizos_elune` | 40 | `active` | Sí | PASS | PASS | **FAIL** | Sin nulos, pero **booleanos en español**: `ataque_oportunidad` (`No`: 21, `Sí`: 19) y `canalizable` (`No`: 39, `Sí`: 1). |
| `hechizos_de_nigromancia.csv` | `catalogo_hechizos_nigromancia` | 34 | `active` | Sí | PASS | PASS | PASS | Sin nulos. Catálogo más pequeño (34 vs 40–50 del resto). |
| `hechizos_vil.csv` | `catalogo_hechizos_vil` | 50 | `active` | Sí | PASS | PASS | PASS | Sin nulos. |
| `holy_light_spells.csv` | `catalogo_hechizos_luz_sagrada` | 50 | `active` | Sí | PASS | PASS | PASS | Sin nulos. |
| `nature_spells.csv` | `catalogo_hechizos_naturaleza` | 50 | `active` | Sí | PASS | PASS | PASS | Sin nulos. |
| `shadow_spells.csv` | `catalogo_hechizos_sombras` | 48 | `active` | Sí | PASS | PASS | PASS | Sin nulos. |

**Colisiones semánticas entre archivos (mismo `nombre`, distinto `id` y `escuela`):**

| Nombre (normalizado) | Ocurrencia 1 | Ocurrencia 2 |
| --- | --- | --- |
| `fuego lunar` | `hechizos_de_elune.csv:12` (`spell:elune:fuego_lunar`) | `nature_spells.csv:12` (`spell:naturaleza:fuego_lunar`) |
| `furia de elune` | `hechizos_de_elune.csv:33` (`spell:elune:furia_de_elune`) | `nature_spells.csv:35` (`spell:naturaleza:furia_de_elune`) |
| `lluvia de estrellas` | `hechizos_de_elune.csv:23` (`spell:elune:lluvia_de_estrellas`) | `nature_spells.csv:32` (`spell:naturaleza:lluvia_de_estrellas`) |
| `maldición de debilidad` | `hechizos_vil.csv:19` (`spell:vil:maldicion_de_debilidad`) | `shadow_spells.csv:23` (`spell:sombras:maldicion_de_debilidad`) |
| `oleada de estrellas` | `hechizos_de_elune.csv:32` (`spell:elune:oleada_de_estrellas`) | `nature_spells.csv:22` (`spell:naturaleza:oleada_de_estrellas`) |
| `transfusión de vida` | `hechizos_vil.csv:16` (`spell:vil:transfusion_de_vida`) | `shadow_spells.csv:30` (`spell:sombras:transfusion_de_vida`) |

**Observación de enums en `hechizos`:**
- `utilidad` tiene **20 valores distintos** (muchos compuestos con `/`, p. ej. `Ofensiva / Control`, `Soporte / Defensiva`, `Defensiva / Soporte`) más `''` (100 filas de arcano). Conviene modelar `utilidad` como array de tags canónicos (`["ofensiva", "control"]`) o enum controlado.
- `tipo_hechizo` está limpio (5 valores: `Truco`, `Rápido`, `Básico`, `Potente`, `Cataclismo`).
- `recurso_tipo` está limpio (2 valores: `Maná`, `Espíritu`).
- Los nombres de archivo mezclan inglés (`arcane_spells.csv`, `holy_light_spells.csv`, `nature_spells.csv`, `shadow_spells.csv`, `elemental_spells.csv`) y español (`hechizos_de_*.csv`, `hechizos_vil.csv`), pero la columna `escuela` ya es uniforme en español `snake_case`.

---

### 2.2 Categoría: `habilidades` (5 archivos, 136 filas)

Todos los archivos comparten **exactamente el mismo esquema de 13 columnas**:

`id`, `nombre`, `atributo`, `talento`, `tipo`, `utilidad`, `ranuras`, `acciones`, `ataque_oportunidad`, `duracion_turnos`, `enfriamiento`, `descripcion`, `efecto`

| Archivo | `doc_id` | Filas | Estado | Hash OK | AC-01/02 | AC-03 (`id`) | AC-04 (tipos) | Columnas 100% vacías / Observaciones |
| --- | --- | ---: | --- | :---: | :---: | :---: | :---: | --- |
| `cat_logo_de_habilidades_de_constituci_n.csv` | `catalogo_habilidades_constitucion` | 24 | `active` | Sí | PASS | PASS | **PARTIAL** | Vacías: `utilidad` (24/24), `efecto` (24/24). `ataque_oportunidad`: `No` (24). `tipo`: `Activa` (17), `Activa / Reacción` (7). |
| `cat_logo_de_habilidades_de_fuerza.csv` | `catalogo_habilidades_fuerza` | 30 | `active` | Sí | PASS | PASS | **FAIL** | Vacías: `utilidad` (30/30), `ataque_oportunidad` (30/30), `efecto` (30/30). `tipo`: `Activa` (25), `Pasiva` (5). |
| `propuesta_de_habilidades_de_carisma.csv` | `catalogo_habilidades_carisma` | 28 | **`draft`** | Sí | PASS | PASS | **FAIL** | Vacías: `tipo` (28/28), `efecto` (28/28). `ataque_oportunidad`: `No` (27), `Sí` (1). |
| `propuesta_de_habilidades_de_destreza.csv` | `catalogo_habilidades_destreza` | 30 | **`draft`** | Sí | PASS | PASS | **FAIL** | Vacías: `tipo` (30/30), `utilidad` (30/30), `ataque_oportunidad` (30/30). **Único archivo con `efecto` poblado.** |
| `propuesta_de_habilidades_de_sabidur_a.csv` | `catalogo_habilidades_sabiduria` | 24 | **`draft`** | Sí | PASS | PASS | **FAIL** | Vacías: `tipo` (24/24), `efecto` (24/24). `ataque_oportunidad`: `No` (21), `Sí` (3). |

**Hallazgos clave en `habilidades`:**
- **AC-04 / AC-08:** 3 de los 5 archivos están en estado `draft` en `_manifest.csv_meta.yaml`; no deberían mezclarse con los 2 `active` en la vista por defecto de la tool.
- **Asimetría de rellenado:**
  - `efecto` está vacío en **106/136** filas (solo `destreza` lo rellena).
  - `utilidad` está vacío en **84/136** filas (y las 52 rellenas usan **20 combinaciones distintas** con `/`, incluyendo pares invertidos como `Control / Utilidad` vs `Utilidad / Control`, `Control / Defensiva` vs `Defensiva / Control`).
  - `tipo` está vacío en **82/136** filas (todos los `draft`).
  - `ataque_oportunidad` usa `Sí`/`No` y está vacío en **60/136** filas (`fuerza` y `destreza`).
- **Positivo:** 0 colisiones de `id` ni de `nombre` entre los 5 archivos; `ranuras`, `acciones`, `duracion_turnos` y `enfriamiento` son 100% enteros válidos.

---

### 2.3 Categoría: `heroicas` (1 archivo, 17 filas)

Esquema (8 columnas): `id`, `personaje`, `nombre`, `tipo`, `acciones`, `enfriamiento`, `descripcion`, `iconos_trp3`

| Archivo | `doc_id` | Filas | Estado | Hash OK | AC-01/02 | AC-03 (`id`) | AC-04 (tipos) | Observaciones |
| --- | --- | ---: | --- | :---: | :---: | :---: | :---: | --- |
| `heroics-examples.csv` | `catalogo_aptitudes_heroicas_ejemplos` | 17 | **`draft`** | Sí | PASS | PASS | **FAIL** | `iconos_trp3` vacío en 16/17 filas. Es un catálogo de **ejemplos** de 9 personajes en estado `draft`. |

**Hallazgos clave en `heroicas`:**
- `tipo` no está normalizado: `Pasivo` (7), `Pasiva` (2), `Activa` (5), `Activo` (3) -> debe consolidarse en enum canónico `activa` | `pasiva`.
- `acciones` mezcla tipo entero y texto: `'0'` (14), `'1'` (2), `'1 Adicional'` (1) -> separar en `acciones_coste: int` y `accion_tipo: enum ("normal" | "adicional" | "ninguna")`.
- `enfriamiento` mezcla tipo entero y texto: `'0'` (8), `'1'` (1), `'3'` (1), `'4'` (1), `'6'` (1), `'Combate'` (3), `'1 Combate'` (2) -> separar en `enfriamiento_valor: int` y `enfriamiento_unidad: enum ("ninguno" | "turnos" | "combate")`.
- `iconos_trp3` contiene una cadena delimitada por `;` en la única fila poblada -> convertir a array `string[]` o marcar como opcional de UI fuera de la lógica de juego.
- **AC-08:** Al ser `status: draft` y contener ejemplos de personajes específicos, la tool debe excluirlo o etiquetarlo explícitamente como ejemplos no canónicos.

---

### 2.4 Categoría: `rasgos` (2 archivos, 70 filas)

**¿Es estructuralmente seguro unir `rasgos_positivos.csv` y `rasgos_negativos.csv`?**  
**SÍ.** Ambos archivos comparten exactamente las mismas **6 cabeceras**, no tienen ninguna colisión de `id` (`trait:pos:*` vs `trait:neg:*`) ni de `nombre`, no tienen nulos y poseen la columna discriminadora `polaridad` (`positivo` / `negativo`).

Esquema común (6 columnas): `id`, `nombre`, `polaridad`, `niveles`, `incompatibilidades`, `descripcion`

| Archivo | `doc_id` | Filas | Estado | Hash OK | AC-01/02 | AC-03 (`id`) | AC-04 (tipos) | Observaciones |
| --- | --- | ---: | --- | :---: | :---: | :---: | :---: | --- |
| `rasgos_negativos.csv` | `catalogo_rasgos_negativos` | 41 | `active` | Sí | PASS | PASS | **PARTIAL** | `polaridad`: `negativo` (41). `niveles`: `'1'` (41). Sin nulos. |
| `rasgos_positivos.csv` | `catalogo_rasgos_positivos` | 29 | `active` | Sí | PASS | PASS | **PARTIAL** | `polaridad`: `positivo` (29). `niveles`: `'3 niveles'` (21), `'Único'` (6), `'No especificado (único/escalable)'` (1), `'No especificado'` (1). Sin nulos. |

**Condiciones para una fusión (`merge`) limpia en MongoDB:**
- **AC-04:** Normalizar `niveles` a campos tipados: `niveles_max: int | null` y `es_escalable: bool` (o enum `tipo_escala: "unico" | "escalable" | "no_especificado"`).
- **AC-05:** `incompatibilidades` está en texto libre (e.g. `"Bello/a (Positivo: mejora Seducción y trato con NPCs)."`). Conviene añadir un array `incompatible_ids: string[]` que referencie IDs reales `trait:*` (siendo las descripciones originales un campo de notas), para que la tool no alucine cruces al validar una ficha.

---

### 2.5 Otros CSVs detectados (fuera de las 4 categorías solicitadas)

#### Activo fuera de categoría: `magic_runes.csv` (131 filas)
- **Estado:** `active` en manifiesto (`doc_id: catalogo_runas_magicas`, hash OK).
- **AC-01/02:** `PASS` (UTF-8 sin BOM, `\n`, 17 cols `snake_case`, 0 filas malformadas).
- **Hallazgos:**
  - `descripcion_base` está vacía en **130 de 131** filas (solo `runa_arcana_caida_pluma` la tiene).
  - Los `id` usan `runa_arcana_caida_pluma` (sin formato `rune:<escuela>:<slug>`), a diferencia del resto de catálogos (`spell:*`, `skill:*`, `heroic:*`, `trait:*`).
  - `escuela` usa Mayúscula inicial y singular (`Arcano`, `Sombra`, etc., 12 escuelas), distinto del `snake_case` minúscula de `hechizos.escuela` (`arcano`, `sombras`, `luz_sagrada`, etc.), dificultando un `$lookup` directo sin normalización (AC-05).

#### En `docs/manual/archive/` (NO deben ingerirse)
- `archive/cat_logo_completo_de_runas_m_gicas_12_escuelas.csv` (131 filas): **FAIL crítico AC-01** — **125 de 131 filas** tienen número incorrecto de columnas (18–22 en lugar de 17) por comas sin entrecomillar.
- `archive/grimorio_de_hechizos_de_elune.csv` (40 filas): **FAIL AC-02 y AC-03** — cabeceras con espacios/tildes/mayúsculas, sin columna `id` y booleanos `No`/`Sí`.

---

## 3. Plan de Acción

### Prioridad P0 — Bloqueantes de ingesta y gate automatizado
1. **Normalizar booleanos (AC-04):**
   - Convertir `Sí`/`No` -> `true`/`false` en `hechizos_de_elune.csv` (`ataque_oportunidad`, `canalizable`).
   - Convertir `Sí`/`No`/vacío -> `true`/`false`/`null` en `habilidades` (`ataque_oportunidad`) y definir si vacío en `fuerza`/`destreza` significa `false` o pendiente de revisión.
2. **Normalizar tipos mixtos en `heroicas` y `rasgos` (AC-04):**
   - `heroicas`: normalizar `tipo` (`activa` | `pasiva`), dividir `acciones` en (`acciones_coste: int`, `accion_tipo: enum`) y `enfriamiento` en (`enfriamiento_valor: int`, `enfriamiento_unidad: enum`).
   - `rasgos`: dividir `niveles` en (`niveles_max: int | null`, `tipo_escala: enum`) y confirmar la fusión en una sola colección `rasgos` discriminada por `polaridad`.
3. **Aislar `draft` y `archive/` (AC-08):**
   - Mantener `docs/manual/archive/` explícitamente en una *denylist* del pipeline de ingesta.
   - Respetar el campo `status` del manifiesto (`active` vs `draft`): ingerir los 3 CSV `propuesta_de_habilidades_*` y `heroics-examples.csv` con `meta.status = "draft"` o en colección `staging` para que la tool los excluya por defecto de consultas canónicas.
4. **Completar contrato de `_manifest.csv_meta.yaml` (AC-01, AC-05):**
   - Declarar explícitamente `encoding: utf-8`, `delimiter: ","`, `line_ending: "\n"`, `quote_char: '"'` y `category` (`hechizos` | `habilidades` | `heroicas` | `rasgos` | `runas`).
   - Declarar `join_keys` y cardinalidad (p. ej. `hechizos.escuela -> magic_runes.escuela`, `rasgos.incompatible_ids -> rasgos.id`, `habilidades.atributo`, `habilidades.talento`).

### Prioridad P1 — Calidad de datos por categoría (completitud y enums)
5. **`hechizos`:**
   - Poblar `utilidad` en `arcane_spells.csv` (100 filas vacías).
   - Estandarizar `utilidad` como array de tags canónicos en lugar de 20 strings con `/` en orden variable.
   - Añadir nota o campo `alias_nota` / regla de desambiguación para los **6 nombres de hechizo repetidos** entre `elune`/`naturaleza` y `vil`/`sombras`.
6. **`habilidades`:**
   - Rellenar `tipo` en las 82 filas vacías (`carisma`, `destreza`, `sabiduría`) y decidir contrato para `efecto` (vacío en 106/136) y `utilidad` (vacío en 84/136).
   - Estandarizar `utilidad` en tags canónicos (evitar pares invertidos como `Control / Utilidad` vs `Utilidad / Control`).
7. **`rasgos`:**
   - Unificar `rasgos_positivos.csv` + `rasgos_negativos.csv` en una única colección `rasgos` en MongoDB.
   - Parsear y validar `incompatibilidades` hacia `incompatible_ids: string[]` apuntando a IDs `trait:*` verificables.
8. **`magic_runes.csv` (si se incluye en el dominio):**
   - Decidir si `descripcion_base` (130/131 vacías) se rellena o se elimina del contrato obligatorio.
   - Normalizar `escuela` al mismo enum `snake_case` de `hechizos` y considerar un `id` con prefijo `rune:<escuela>:<slug>`.

### Prioridad P2 — Implementación del pipeline MongoDB y Tools LLM (AC-03, AC-07, AC-08, AC-09)
9. **Estructura de documento e ingesta en `staging`:**
   - Persistir cada fila como `{ meta: { source_id, batch_id, row_number, sheet_or_file, checksum_file, row_hash, batch_hash, dataset_version, status, effective_from, effective_to, ingested_at, category }, data: { ...campos tipados... } }`.
   - Calcular `row_hash` sobre campos normalizados de negocio y ejecutar *upsert* idempotente por `(dataset_version, data.id)` o `(dataset_version, meta.row_hash)`.
   - Al actualizar una fuente, marcar filas obsoletas como `superseded` antes de promover desde `staging`.
10. **Índices compuestos y contrato de Tools:**
    - Crear índices compuestos por categoría: `{ "meta.status": 1, "meta.dataset_version": 1, "data.escuela": 1, "data.id": 1 }` (hechizos), `{ ..., "data.atributo": 1, "data.id": 1 }` (habilidades), `{ ..., "data.polaridad": 1, "data.id": 1 }` (rasgos), `{ ..., "data.personaje": 1, "data.id": 1 }` (heroicas).
    - Exponer únicamente operaciones acotadas (`list_schemas`, `query_rows`, `get_row_by_trace`, `aggregate_metric`) con `status: "active"` por defecto, `projection` explícita, `limit` acotado (20–50) y orden determinista (`_id` / `row_number`).
11. **Auditoría y Smoke Eval (AC-09 y Checklist Pre-Ingesta):**
    - Registrar en log estructurado (fuera del contexto del LLM): `query_id`, `collection`, filtro, proyección, `limit`, `execution_ms`, `doc_count` y lista de `_id` / `row_hash`.
    - Ejecutar smoke test automatizado verificando que 1 consulta por categoría devuelve el valor exacto y reconstruye `source_id` + `row_number` + `checksum_file`.
