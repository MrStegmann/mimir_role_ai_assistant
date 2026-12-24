# Feature Specification: Herramientas de Precisión de Consultas (`query_accuracy_tools`)

**Feature Branch**: `009-query-accuracy-tools`

**Created**: 2026-12-23

**Updated**: 2026-12-24

**Status**: Implemented (reconciled with codebase)

**Input**: Features 1, 2, 3 y 4 descritas en `docs/EVALUACION_HERRAMIENTAS_LLM.md` (`search_rules_manual`, `list_manual_sources`, `math_eval`, `count_catalog_stats`).

## Clarifications & Audit Reconciliation (2026-12-24)

- **Límites reales de `MathTool` (`tools/math_tool.py`)**: Además de `MAX_EXPRESSION_LENGTH=200` y `MAX_EXPONENT_ABS=100`, el código impone `MAX_DICE_COUNT=1000` y `MAX_DICE_SIDES=10000`. Se integra en `rules_rag` `generate_draft` mediante tool-calling nativo (`temperature=0.1`, `max_tool_rounds=3`) cuando `has_math_signal(query)` es `True`.
- **Validación *fail-closed* de escuelas de magia en `MongoCsvTool`**: `resolve_requested_magic_school` valida el nombre solicitado contra los valores distintos reales de `Escuela` en MongoDB `spells`, devolviendo `error="unregistered_magic_type"` (`"Ese tipo de magia no está registrada."`) si no existe.
- **Límite de resultados de `RulesSearchRequest`**: `top_k` acotado a `1..20` (default `5`), `timeout_seconds=15.0`, `filter_source` en `("explicit", "inferred")`.
- **Agrupación en `CatalogInfoTool`**: Proyecta estrictamente `ManualSourceEntry(doc_id, file_type, status, chunk_count, version)` (`extra="forbid"`, sin rutas internas) agrupando `narrative_documents` (`md|txt`) vs `tabular_catalogs` (`csv`).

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
3. **Given** una consulta en `MongoCsvTool` con `Escuela` no registrada en `spells`, **When** `resolve_requested_magic_school` la verifica, **Then** devuelve `error="unregistered_magic_type"`.

## Requirements *(mandatory)*

- **FR-001**: `RulesSearchTool` DEBE validar `tipo`, `categoria`, `doc_id` y `top_k` (`1..20`), aplicar filtros en Qdrant y relajar una sola vez solo filtros `inferred` sin resultados.
- **FR-002**: `CatalogInfoTool` DEBE devolver únicamente `doc_id`, `file_type`, `status`, `chunk_count` y `version`, agrupados en narrativos y tabulares, sin rutas internas ni LLM.
- **FR-003**: `MathTool` DEBE evaluar con AST seguro (sin `eval`), límites `200` chars, exponente `|e| <= 100`, dados `<= 1000d10000`, lista blanca de funciones y salida en texto plano sin LaTeX.
- **FR-004**: `MongoCsvTool` DEBE proveer `list_csv_collections`, `query_csv_collection` (límite `1..50`, sin fallback top-N arbitrario ante búsqueda literal vacía) y `count_catalog_stats` con validación estricta de columnas.
- **FR-005**: `MongoCsvTool` DEBE validar escuelas mágicas contra valores reales en MongoDB (`unregistered_magic_type`).
- **FR-006**: Las cuatro herramientas DEBEN operar sobre el corpus y catálogos ya cargados sin requerir reingesta obligatoria.

## Key Entities

- **RulesSearchRequest**: `query`, `tipo?`, `categoria?`, `doc_id?`, `top_k` (`1..20`), `filter_source` (`explicit|inferred`).
- **ManualSourceEntry / ManualCatalogResponse**: proyección pública agrupada en `narrative_documents` y `tabular_catalogs`.
- **MathToolResult**: expresión, resultado, pasos y código de error controlado.
- **CatalogStatsRequest / Result**: conteo total, desglose agrupado y `distinct_values` opcional.

## Success Criteria *(mandatory)*

- **SC-001**: 100% de consultas de catálogo de fuentes resueltas sin LLM y sin rutas del servidor.
- **SC-002**: 100% de expresiones válidas/dados evaluadas exactamente sin LaTeX y 100% de entradas inseguras rechazadas.
- **SC-003**: 100% de conteos/agregaciones/valores distintos exactos frente a MongoDB.
- **SC-004**: 100% de filtros inválidos o escuelas de magia inexistentes rechazados de forma cerrada.

## Assumptions

- Excluye las futuras Features 5–8 de `docs/EVALUACION_HERRAMIENTAS_LLM.md` (`roll_dice` aleatorio, `get_character_sheet`, `validate_character_rules`, `combat_tracker`).
