# Feature Specification: Herramientas de Precisión de Consultas (`query_accuracy_tools`)

**Feature Branch**: `009-query-accuracy-tools`

**Created**: 2026-12-23

**Updated**: 2026-12-25

**Status**: Updated (pendiente de plan e implementación de normalización CSV)

**Input**: Features 1, 2, 3 y 4 descritas en `docs/EVALUACION_HERRAMIENTAS_LLM.md` (`search_rules_manual`, `list_manual_sources`, `math_eval`, `count_catalog_stats`) + actualización del corpus CSV en `docs/manual/` para normalización de headers y contenido y prevención de falsos positivos en búsquedas tabulares.

## Clarifications

### Session 2026-12-25

- Q: When a player explicitly asks about an example heroic aptitude stored in the draft catalog (`heroics-examples.csv`), should the agent withhold those rows or return them clearly labeled as drafts? → A: Return 0 rows with a clear notice that `heroics-examples` is in `draft` status, unless draft records are explicitly requested (`include_draft=true`).
- Q: When a caller or the model sends a legacy CSV column name (such as `Tipo de hechizo`, `Maná`, or `Ranuras de hechizo`) instead of the canonical header (`tipo_hechizo`, `coste_recurso`, `ranuras_hechizo`), should the tool map it automatically or reject it strictly? → A: Reject obsolete column names strictly with `invalid_column`, accepting only canonical headers (case- and accent-insensitive).
- Q: Because `runes.csv` now supersedes `magic_runes.csv` (`catalogo_runas_magicas`), how should the search and stats tools handle queries or leftover catalog records referencing `magic_runes`? → A: Use only `runes` as active; exclude/ignore superseded `catalogo_runas_magicas` (`magic_runes`) records and return `collection_not_found` if `magic_runes` is queried directly.
- Q: When a caller filters the `runes` catalog with `escuela: "elemental"` (where `elemental` is actually a value of `dominio`, not `escuela`), should the tool reject it or automatically filter by `dominio: "elemental"`? → A: Reject `escuela: "elemental"` strictly with `unregistered_magic_type` and hint that `elemental` belongs to `dominio`.

## Clarifications & Audit Reconciliation (2026-12-24 / 2026-12-25)

- **Límites reales de `MathTool` (`tools/math_tool.py`)**: Además de `MAX_EXPRESSION_LENGTH=200` y `MAX_EXPONENT_ABS=100`, el código impone `MAX_DICE_COUNT=1000` y `MAX_DICE_SIDES=10000`. Se integra en `rules_rag` `generate_draft` mediante tool-calling nativo (`temperature=0.1`, `max_tool_rounds=3`) cuando `has_math_signal(query)` es `True`.
- **Validación *fail-closed* de escuelas de magia**: La validación del tipo/escuela de magia solicitado se realiza contra los valores distintos reales almacenados en la colección objetivo (`spells` o `runes`), devolviendo `error="unregistered_magic_type"` (`"Ese tipo de magia no está registrada."`) si no existe.
- **Límite de resultados de `RulesSearchRequest`**: `top_k` acotado a `1..20` (default `5`), `timeout_seconds=15.0`, `filter_source` en `("explicit", "inferred")`.
- **Agrupación en `CatalogInfoTool`**: Proyecta estrictamente `ManualSourceEntry(doc_id, file_type, status, chunk_count, version)` (`extra="forbid"`, sin rutas internas) agrupando `narrative_documents` (`md|txt`) vs `tabular_catalogs` (`csv`).
- **Auditoría del corpus CSV actualizado en `docs/manual/` (2026-12-25)**:
  - **6 archivos CSV canónicos** declarados en `_manifest.csv_meta.yaml` (UTF-8, delimitador `,`, salto `\n`, comillas `"`):
    - `spells.csv` (`active`, 462 registros, 17 columnas): `id`, `nombre`, `escuela` (9 valores en `snake_case`: `arcano`, `chi`, `elemental`, `elune`, `luz_sagrada`, `naturaleza`, `nigromancia`, `sombras`, `vil`), `utilidad` (`defensivo`, `ofensivo`, `soporte`), `es_sanacion` (`false`, `true`), `etiquetas` (separado por `|`), `tipo_hechizo` (`basico`, `cataclismo`, `potente`, `rapido`, `truco`), `efecto`, `ranuras_hechizo` (`1..5`), `recurso_tipo` (`espiritu`, `mana`), `coste_recurso` (`0..12`), `acciones` (`1..3`), `ataque_oportunidad` (`false`, `true`), `canalizable` (`false`, `true`), `turnos` (`0..6`), `enfriamiento` (`1..9`), `descripcion`.
    - `skills.csv` (`active`, 136 registros, 15 columnas): `id`, `nombre`, `atributo` (`carisma`, `constitucion`, `destreza`, `fuerza`, `sabiduria`), `talento` (27 valores), `tipo` (`activa`, `pasiva`, `reaccion`), `utilidad` (`defensivo`, `ofensivo`, `soporte`), `es_sanacion` (`false`, `true`), `etiquetas` (separado por `|`), `ranuras` (`1..3`), `acciones` (`0..2`), `ataque_oportunidad` (`false`, `true`), `duracion_turnos` (`0..4`), `enfriamiento` (`0, 2..6`), `descripcion`, `efecto`.
    - `runes.csv` (`active`, 131 registros, 22 columnas; `supersedes: catalogo_runas_magicas` / `magic_runes.csv`): `id`, `nombre`, `escuela` (12 valores en `snake_case`: `agua`, `aire`, `arcano`, `chi`, `elune`, `fuego`, `luz_sagrada`, `naturaleza`, `nigromancia`, `sombras`, `tierra`, `vil`), `dominio` (9 valores alineados 1:1 con `spells.escuela`: `arcano`, `chi`, `elemental`, `elune`, `luz_sagrada`, `naturaleza`, `nigromancia`, `sombras`, `vil`), `tipo` (`aura`, `inmediata`, `trampa`), `utilidad` (`defensivo`, `ofensivo`, `soporte`), `es_sanacion` (`false`, `true`), `etiquetas` (separado por `|`), `recurso` (`cordura`, `espiritu`, `mana`), `activacion`, `descripcion_base`, `preparacion`, `salvacion`, `image_url`, `trazado_tipo_1..4`, `escalado_tipo_1..4`.
    - `rasgos_positivos.csv` (`active`, 29 registros, 8 columnas) y `rasgos_negativos.csv` (`active`, 41 registros, 8 columnas) unificados en el catálogo `rasgos`: `id`, `nombre`, `polaridad` (`positivo`, `negativo`), `niveles_max` (`""`, `1`, `3`), `tipo_escala` (`escalable`, `no_especificado`, `unico`), `incompatibilidades`, `incompatible_ids` (referencias `trait:pos:*` / `trait:neg:*` separadas por `;`), `descripcion`.
    - `heroics-examples.csv` (`draft`, 17 registros, 10 columnas): `id`, `personaje` (9 valores), `nombre`, `tipo` (`activa`, `pasiva`), `acciones_coste` (`0`, `1`), `accion_tipo` (`adicional`, `ninguna`, `normal`), `enfriamiento_valor` (`0`, `1`, `3`, `4`, `6`), `enfriamiento_unidad` (`combate`, `ninguno`, `turnos`), `descripcion`, `iconos_trp3`.
  - **Desajustes detectados frente al comportamiento actual de las herramientas de búsqueda**:
    1. Se siguen consultando y anunciando cabeceras heredadas (`Escuela`, `Tipo`, `Tipo de hechizo`, `Maná`, `Ranuras de hechizo`) en lugar de las canónicas (`escuela`, `tipo_hechizo`, `coste_recurso`, `recurso_tipo`, `ranuras_hechizo`).
    2. Los alias internos de escuela normalizan `"luz_sagrada"`/`"luz"` a `"luz"` y `"sombras"`/`"sombra"` a `"sombra"`, mientras que el corpus canónico actual usa `luz_sagrada` y `sombras`.
    3. Las búsquedas por columnas categóricas, booleanas y numéricas distintas de `escuela` aplican coincidencia parcial por subcadena, generando falsos positivos (p. ej. `coste_recurso: "1"` coincide con `10`, `11`, `12`; `acciones: "1"` o `ranuras: "1"` con valores de dos dígitos o rangos distintos).
    4. La validación de escuela mágica asume únicamente las 9 escuelas de `spells` (`elemental`), lo que puede rechazar erróneamente consultas sobre runas elementales (`agua`, `aire`, `fuego`, `tierra`) presentes en `runes` (cuyo campo `dominio` sí se alinea 1:1 con las 9 escuelas de `spells`).
    5. Los campos multivalor delimitados (`etiquetas` con `|` en `spells`, `skills` y `runes`; `incompatible_ids` e `iconos_trp3` con `;`) requieren coincidencia por token individual para evitar coincidencias parciales dentro de otras etiquetas.
    6. `heroics-examples.csv` tiene estado `draft` en el manifiesto; debe seguir excluido por defecto de consultas activas, pero devolver una respuesta transparente cuando el usuario consulta explícitamente ejemplos heroicos en borrador.
    7. `runes.csv` sustituye a `magic_runes.csv` (`supersedes: catalogo_runas_magicas`), incorporando `dominio`, `tipo`, `utilidad`, `es_sanacion` y `etiquetas`, y normalizando `recurso` a minúsculas sin tildes (`cordura`, `espiritu`, `mana`).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Búsqueda Filtrada de Reglas (`search_rules_manual`, Priority: P1)

Como jugador, quiero que la búsqueda sobre el manual pueda acotarse por `tipo`, `categoria` o `doc_id`, priorizando evidencia normativa y relajando una sola vez solo los filtros inferidos automáticamente.

**Acceptance Scenarios**:

1. **Given** una llamada a `search_rules_manual(query, tipo?, categoria?, doc_id?, top_k=5)`, **When** `RulesSearchRequest` (`extra="forbid"`) valida `tipo` ∈ `VALID_TIPOS`, `categoria` ∈ `VALID_CATEGORIAS`, `doc_id` (`^[a-z0-9_]+$`) y `top_k` (`1..20`), **Then** ejecuta búsqueda híbrida en Qdrant filtrada (timeout `15.0s`).
2. **Given** un valor de filtro no válido, **When** falla validación, **Then** devuelve `error="invalid_filter"` sin exponer detalles internos.
3. **Given** `filter_source == "inferred"` (de `infer_rules_filter`) y `0` resultados, **When** `RulesSearchTool` evalúa el retorno, **Then** reintenta una única vez con `filters=None` (`broadened_fallback=True`, mensaje `_BROADENED_FALLBACK_MESSAGE`). Si `filter_source == "explicit"`, nunca relaja el filtro.

---

### User Story 2 - Catálogo Determinista de Fuentes (`list_manual_sources`, Priority: P1)

Como jugador, quiero consultar qué documentos narrativos y catálogos tabulares están disponibles, sin invocar LLM ni exponer rutas locales.

**Acceptance Scenarios**:

1. **Given** una consulta de inventario documental, **When** `CatalogInfoTool.render_markdown()` o `execute()` lee `DocumentRegistry.list_records()`, **Then** proyecta `ManualSourceEntry(doc_id, file_type, status, chunk_count, version)` (`extra="forbid"`, versión extraída vía `VERSION_RE` o `"no especificada"`), agrupando en `narrative_documents` (`md|txt`) y `tabular_catalogs` (`csv`), sin rutas del sistema de archivos.
2. **Given** un fallo o ausencia de `DocumentRegistry`, **When** se invoca la herramienta, **Then** devuelve `error="service_unavailable"` en español.

---

### User Story 3 - Evaluador Matemático Determinista (`math_eval`, Priority: P1)

Como jugador, quiero que operaciones aritméticas, comparaciones y promedios exactos de dados se calculen de forma exacta en AST seguro sin LaTeX.

**Acceptance Scenarios**:

1. **Given** `math_eval(expression)` en `MathTool`, **When** evalúa mediante AST seguro (sin `eval`), **Then** admite `+`, `-`, `*`, `/`, `//`, `%`, `**`, unarios `+`/`-`, comparaciones `==`, `!=`, `<`, `<=`, `>`, `>=`, funciones `floor`, `ceil`, `round`, `min`, `max`, `abs` y valor esperado exacto de dados `NdS` (`N * (S + 1) / 2`).
2. **Given** una expresión vacía, `> 200` chars, exponente `|e| > 100`, `N > 1000` o `S > 10000`, división por cero, función prohibida o sintaxis insegura, **When** se analiza, **Then** devuelve error estructurado (`empty_expression`, `expression_too_long`, `exponent_too_large`, `invalid_dice_notation`, `division_by_zero`, `disallowed_function`, `unsupported_syntax`).
3. **Given** una respuesta al jugador con cálculo matemático, **Then** muestra pasos concisos y resultado final en texto plano sin LaTeX.

---

### User Story 4 - Conteos y Agregaciones Exactas (`count_catalog_stats`, Priority: P2)

Como jugador, quiero obtener conteos totales, agrupaciones y valores distintos exactos sobre los catálogos tabulares en MongoDB.

**Acceptance Scenarios**:

1. **Given** `count_catalog_stats(collection, group_by_column?, filters?, include_distinct=False)` en `MongoCsvTool`, **When** valida con `CatalogStatsRequest` (`extra="forbid"`) y `store.validate_filter_columns`, **Then** ejecuta agregación MongoDB (`$match`/`$group`/`$sort`, con respaldo Python para dobles de prueba) devolviendo total exacto, desglose y opcionalmente valores distintos sin duplicados.
2. **Given** una columna desconocida, reservada (`_`) o con operador (`$`), **When** falla validación, **Then** devuelve `error="invalid_column"`.
3. **Given** una consulta sobre un catálogo de hechizos con un valor de `escuela` no registrado en `spells`, **When** se verifica contra los valores distintos reales, **Then** devuelve `error="unregistered_magic_type"`.

---

### User Story 5 - Alineación Canónica y Prevención de Falsos Positivos en Búsquedas Tabulares (Priority: P1)

Como jugador, quiero que las búsquedas, filtros, ordenaciones y conteos sobre los catálogos CSV normalizados utilicen los nombres de columna y valores canónicos reales del corpus actualizado, sin devolver falsos positivos por coincidencias parciales ni rechazar erróneamente opciones válidas de otros catálogos (como runas elementales).

**Acceptance Scenarios**:

1. **Given** una consulta o filtro sobre `spells`, `skills`, `runes`, `rasgos` o `heroics_examples`, **When** las herramientas exponen el esquema de opciones y resuelven el filtro, **Then** utilizan exclusivamente las columnas canónicas actuales (p. ej. `escuela`, `dominio`, `tipo_hechizo`, `utilidad`, `es_sanacion`, `etiquetas`, `recurso_tipo`, `coste_recurso`, `ranuras_hechizo`, `ataque_oportunidad`, `canalizable`, `atributo`, `talento`, `tipo`, `recurso`, `polaridad`, `tipo_escala`, `personaje`, `accion_tipo`, `enfriamiento_unidad`) y los valores reales registrados en el catálogo.
2. **Given** un filtro sobre una columna categórica, booleana o numérica (p. ej. `coste_recurso="1"`, `es_sanacion="true"`, `tipo="activa"`, `tipo="trampa"`, `dominio="elemental"`, `escuela="sombras"`, `escuela="luz_sagrada"`, `recurso="mana"`, `polaridad="negativo"`), **When** se ejecuta la búsqueda o conteo, **Then** aplica coincidencia exacta normalizada (sin distinguir mayúsculas ni tildes) de modo que `"1"` nunca coincida con `"10"`, `"11"` ni `"12"`, ni un término corto coincida como subcadena dentro de otro valor.
3. **Given** una consulta del jugador con alias en lenguaje natural (p. ej. `"magia arcana"`/`"arcana"` → `arcano`, `"luz"`/`"luz sagrada"` → `luz_sagrada`, `"sombra"`/`"sombras"` → `sombras`, `"magia vil"`/`"fel"` → `vil`), **When** el valor canónico existe en el catálogo consultado, **Then** lo traduce de forma determinista al valor exacto registrado antes de filtrar; si no existe, falla de forma cerrada (`unregistered_magic_type` o resultado vacío controlado).
4. **Given** una consulta sobre runas mágicas que especifica una escuela elemental (`agua`, `aire`, `fuego` o `tierra`) o el dominio general `elemental`, **When** se valida el filtro solicitado, **Then** la validación se realiza contra el catálogo `runes` (`escuela` para las 12 subescuelas y `dominio` para los 9 dominios alineados con `spells`) y no se rechaza erróneamente por no existir como escuela independiente en `spells`.
5. **Given** un filtro sobre una columna multivalor delimitada (`etiquetas` separadas por `|`, o `incompatible_ids` / `iconos_trp3` separados por `;`), **When** se busca un token concreto, **Then** coincide únicamente con tokens completos (sin falsos positivos por subcadena parcial).
6. **Given** una consulta sobre ejemplos de aptitudes heroicas (`heroics-examples.csv`, estado `draft`), **When** no se solicita incluir borradores, **Then** permanecen excluidos de los conteos y búsquedas activas y la respuesta informa claramente que el catálogo está en borrador (sin presentar un catálogo inexistente ni mezclar borradores en estadísticas activas).

## Edge Cases

- **Colisión numérica en filtros**: Filtrar `coste_recurso: "1"`, `turnos: "1"` o `enfriamiento: "1"` en `spells` o `skills` no debe devolver filas con `10`, `11` o `12`.
- **Nombres de columna heredados en peticiones antiguas o generadas por el modelo**: Solo se aceptan las cabeceras canónicas reales del catálogo objetivo (insensible a mayúsculas y tildes, p. ej. `Escuela` resuelve a `escuela`); los nombres heredados que ya no existen en el CSV (p. ej. `Tipo de hechizo`, `Maná`, `Ranuras de hechizo`) se rechazan de forma estricta con `invalid_column`.
- **Diferencia entre `spells` y `runes`**: Ambos catálogos usan valores normalizados en minúsculas sin tilde (`recurso_tipo` en `spells`: `mana`/`espiritu`; `recurso` en `runes`: `mana`/`espiritu`/`cordura`), y `runes.dominio` comparte exactamente los mismos 9 valores que `spells.escuela` (`elemental` agrupa las escuelas rúnicas `agua`, `aire`, `fuego`, `tierra`); las búsquedas no deben confundir columnas ni valores entre ambos catálogos.
- **Valores vacíos o `no_especificado` en `rasgos`**: `rasgos_positivos.csv` contiene filas con `niveles_max` vacío y `tipo_escala: "no_especificado"`; los conteos deben agruparlos explícitamente sin perder registros.
- **Búsqueda literal inexistente**: Ante una búsqueda o filtro que no tenga coincidencia literal exacta, la herramienta nunca debe devolver filas arbitrarias de relleno.
- **Consulta sobre catálogos en estado `draft`**: `heroics-examples.csv` no debe aparecer mezclado con resultados `active` por defecto; si se consulta de forma explícita, el sistema debe diferenciar claramente entre “no hay registros activos porque el catálogo está en borrador” y “catálogo no registrado”.

## Requirements *(mandatory)*

- **FR-001**: `RulesSearchTool` DEBE validar `tipo`, `categoria`, `doc_id` y `top_k` (`1..20`), aplicar filtros en Qdrant y relajar una sola vez solo filtros `inferred` sin resultados.
- **FR-002**: `CatalogInfoTool` DEBE devolver únicamente `doc_id`, `file_type`, `status`, `chunk_count` y `version`, agrupados en narrativos y tabulares, sin rutas internas ni LLM.
- **FR-003**: `MathTool` DEBE evaluar con AST seguro (sin `eval`), límites `200` chars, exponente `|e| <= 100`, dados `<= 1000d10000`, lista blanca de funciones y salida en texto plano sin LaTeX.
- **FR-004**: `MongoCsvTool` DEBE proveer `list_csv_collections`, `query_csv_collection` (límite `1..50`, sin fallback top-N arbitrario ante búsqueda literal vacía) y `count_catalog_stats` con validación estricta de columnas.
- **FR-005**: `MongoCsvTool` DEBE validar escuelas y dominios mágicos contra valores reales del catálogo objetivo en MongoDB (`spells.escuela`, `runes.escuela` y `runes.dominio`), devolviendo `unregistered_magic_type` cuando no existan (incluyendo si se envía `escuela: "elemental"` en `runes`, indicando que `elemental` corresponde al campo `dominio`) y permitiendo las 4 escuelas elementales en `runes.escuela` y `elemental` en `runes.dominio`.
- **FR-006**: Las herramientas DEBEN operar sobre el corpus y catálogos vigentes declarados en `_manifest.csv_meta.yaml` sin exponer rutas internas ni credenciales; los catálogos sustituidos (`supersedes`, como `catalogo_runas_magicas` / `magic_runes`) DEBEN excluirse de listados, búsquedas y conteos activos, devolviendo `collection_not_found` si se consultan directamente.
- **FR-007**: Los esquemas de opciones, descripciones, resúmenes de catálogo e instrucciones internas de las herramientas tabulares DEBEN reflejar y aceptar exclusivamente las cabeceras y enumeraciones canónicas actuales (`escuela`, `dominio`, `tipo_hechizo`, `coste_recurso`, `recurso_tipo`, `ranuras_hechizo`, `utilidad`, `es_sanacion`, `etiquetas`, `ataque_oportunidad`, `canalizable`, `atributo`, `talento`, `tipo`, `recurso`, `polaridad`, `tipo_escala`, `niveles_max`, `personaje`, `accion_tipo`, `enfriamiento_unidad`, con coincidencia insensible a mayúsculas y tildes), rechazando estrictamente nombres de columna obsoletos (`Tipo de hechizo`, `Maná`, `Ranuras de hechizo`) con `invalid_column`.
- **FR-008**: La resolución de alias de escuelas y columnas DEBE converger a los valores canónicos reales del corpus (`luz_sagrada`, `sombras`, `arcano`, `vil`, `chi`, `elemental`, `elune`, `naturaleza`, `nigromancia`, y en runas además `agua`, `aire`, `fuego`, `tierra`), evitando discrepancias entre alias internos y datos almacenados.
- **FR-009**: Las búsquedas y conteos filtrados por columnas categóricas, booleanas y numéricas DEBEN aplicar coincidencia exacta insensible a mayúsculas y tildes (sin subcadenas parciales), evitando falsos positivos entre valores cortos, etiquetas similares o números de distinto orden de magnitud.
- **FR-010**: Las búsquedas sobre columnas multivalor delimitadas (`etiquetas` con `|`, `incompatible_ids` e `iconos_trp3` con `;`) DEBEN evaluarse por token completo para evitar coincidencias accidentales dentro de otros identificadores o etiquetas.
- **FR-011**: El catálogo en estado `draft` (`heroics-examples.csv`) DEBE mantenerse excluido de consultas y estadísticas activas por defecto (`0` filas devueltas salvo que se solicite explícitamente incluir borradores), informando claramente que el catálogo está en estado `draft` cuando el usuario lo consulte directamente.
- **FR-012**: La ordenación por defecto de poder/coste en `spells` y catálogos equivalentes DEBE priorizar únicamente columnas canónicas existentes (`tipo_hechizo`, `coste_recurso`, `ranuras_hechizo`), respetando el orden numérico y por rango (`truco < rapido < basico < potente < cataclismo`).

## Key Entities

- **RulesSearchRequest**: `query`, `tipo?`, `categoria?`, `doc_id?`, `top_k` (`1..20`), `filter_source` (`explicit|inferred`).
- **ManualSourceEntry / ManualCatalogResponse**: proyección pública agrupada en `narrative_documents` y `tabular_catalogs`.
- **MathToolResult**: expresión, resultado, pasos y código de error controlado.
- **CatalogStatsRequest / Result**: conteo total, desglose agrupado y `distinct_values` opcional.
- **CanonicalCatalogSchema**: definición de cada catálogo tabular activo/borrador (`spells`, `skills`, `runes`, `rasgos`, `heroics_examples`), incluyendo sus columnas canónicas, tipo de coincidencia (exacta, token multivalor o búsqueda de texto libre), valores enumerados permitidos y estado de publicación (`active` | `draft`).

## Success Criteria *(mandatory)*

- **SC-001**: 100% de consultas de catálogo de fuentes resueltas sin LLM y sin rutas del servidor.
- **SC-002**: 100% de expresiones válidas/dados evaluadas exactamente sin LaTeX y 100% de entradas inseguras rechazadas.
- **SC-003**: 100% de conteos/agregaciones/valores distintos exactos frente a MongoDB.
- **SC-004**: 100% de filtros inválidos o escuelas de magia inexistentes rechazados de forma cerrada.
- **SC-005**: 0 referencias activas a cabeceras heredadas (`Escuela`, `Tipo`, `Tipo de hechizo`, `Maná`) o alias no canónicos (`luz`, `sombra` como valores de destino) en los resúmenes y opciones de las herramientas tabulares.
- **SC-006**: 0% de falsos positivos en pruebas de regresión de filtros exactos numéricos (`1` vs `10..12`), booleanos (`true`/`false`), categóricos (`luz_sagrada`, `sombras`, `activa`, `trampa`, `elemental`, `negativo`, `mana`) y tokens multivalor (`etiquetas`, `incompatible_ids`).
- **SC-007**: 100% de consultas sobre las 12 escuelas y 9 dominios de `runes` (incluidas `agua`, `aire`, `fuego`, `tierra` y `elemental`) y las 9 escuelas de `spells` resueltas contra su propio catálogo sin falsos errores de escuela no registrada.
- **SC-008**: 100% de consultas sobre el catálogo `draft` (`heroics-examples.csv`) excluidas de estadísticas activas por defecto y comunicadas con estado explícito cuando se solicitan directamente.

## Assumptions

- Excluye las futuras Features 5–8 de `docs/EVALUACION_HERRAMIENTAS_LLM.md` (`roll_dice` aleatorio, `get_character_sheet`, `validate_character_rules`, `combat_tracker`).
- Los archivos CSV actualizados en `docs/manual/` y su manifiesto `_manifest.csv_meta.yaml` son la fuente de verdad canónica para los nombres de columna, formatos y valores enumerados; no se alteran los datos de los CSV como parte de esta especificación.
- Las colecciones en MongoDB reflejan (o se re-importarán con) la versión vigente de los CSV declarados en `_manifest.csv_meta.yaml`.
