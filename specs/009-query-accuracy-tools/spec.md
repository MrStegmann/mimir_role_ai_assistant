# Feature Specification: Query Accuracy Tools

**Feature Branch**: `009-query-accuracy-tools`

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "Usa @[d:\Github\DMAI\docs\EVALUACION_HERRAMIENTAS_LLM.md] como contexto. Crea la especificación para añadir las features 1, 2, 3 y 4."

## Clarifications

### Session 2026-12-23

- Q: When a filtered search of the rules manual returns no matches, should the assistant retry with a broader search or report that nothing was found? → A: Retry once without the inferred filter (only when the filter was chosen automatically, not explicitly requested by the user) and note the fallback in the response.
- Q: Should the public catalog of manual sources include only narrative rule documents, or also tabular catalogs such as spells, talents, and traits? → A: Include both narrative rule documents and tabular catalogs, clearly grouped by source type.
- Q: Should the math evaluator show the brief calculation steps in player-facing answers by default, or only the final numeric result? → A: Always show concise calculation steps alongside the final result in plain text (no LaTeX).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Búsqueda filtrada de reglas del manual (Priority: P1)

Como jugador que consulta el reglamento, quiero que el asistente limite su búsqueda a la categoría, tipo de contenido o documento pertinente del manual antes de responder, para obtener exactamente la regla o tabla aplicable y no ejemplos ilustrativos ni secciones de otro ámbito.

**Why this priority**: Es la mejora de mayor impacto sobre la precisión de las consultas actuales. Según la evaluación de referencia, la ausencia de filtros estructurados provoca colisiones entre ejemplos y matrices normativas, así como mezclas entre mecánicas distintas (por ejemplo, creación de hechizos frente a interrupción en combate).

**Independent Test**: Se puede probar de forma independiente enviando consultas ambiguas o que comparten vocabulario entre secciones (ejemplos vs. reglas maestras, creación vs. combate) y verificando que las respuestas se fundamentan únicamente en el subconjunto filtrado del manual y que los filtros inválidos son rechazados de forma segura.

**Acceptance Scenarios**:

1. **Given** una consulta sobre una regla o tabla con filtros válidos de tipo y categoría, **When** el asistente ejecuta la búsqueda en el manual, **Then** los fragmentos recuperados pertenecen exclusivamente al tipo y categoría indicados.
2. **Given** una consulta cuyo término clave aparece tanto en un ejemplo ilustrativo como en una tabla normativa (como una matriz maestra de vulnerabilidad), **When** el asistente aplica el filtro correspondiente al tipo de contenido normativo o al documento objetivo, **Then** prioriza y cita la regla oficial sin confundirla con el ejemplo.
3. **Given** una petición de búsqueda con un valor de tipo o categoría no reconocido en el sistema, **When** el asistente valida los filtros antes de consultar, **Then** rechaza los valores inválidos con un mensaje controlado y no ejecuta una búsqueda errónea ni expone detalles internos.
4. **Given** una consulta donde un filtro **inferido automáticamente** no produce coincidencias relevantes, **When** el asistente evalúa los resultados, **Then** reintenta una única vez sin ese filtro e informa que la respuesta proviene de una búsqueda ampliada; si el filtro fue solicitado explícitamente por el jugador y no hay coincidencias, informa que no se encontró información para esos criterios sin inventar reglas.

---

### User Story 2 - Catálogo determinista de fuentes del manual (Priority: P1)

Como jugador, quiero preguntar qué documentos, secciones o versiones del manual están disponibles y recibir un listado exacto, inmediato y seguro, sin depender de estimaciones generativas ni exponer rutas o información interna del servidor.

**Why this priority**: Permite verificar de forma instantánea la cobertura y actualidad del reglamento disponible, reduciendo la latencia de respuesta a menos de un segundo y eliminando riesgos de divulgación de rutas del sistema o de fuentes desactualizadas.

**Independent Test**: Se puede probar de forma independiente solicitando el inventario de fuentes o versiones del manual y comprobando que la respuesta devuelve exactamente el conjunto de documentos públicos registrados, con su estado de disponibilidad y versión estimada, en menos de un segundo y sin rutas internas.

**Acceptance Scenarios**:

1. **Given** documentos narrativos del manual y catálogos tabulares (como hechizos, talentos o rasgos) registrados, **When** el jugador pregunta qué manuales o fuentes están disponibles, **Then** el asistente devuelve un listado determinista agrupado por tipo de fuente con el identificador público, tipo de archivo, estado de disponibilidad, cantidad de fragmentos o registros y versión inferida de cada fuente.
2. **Given** una consulta de inventario de fuentes, **When** el sistema procesa la petición, **Then** responde de manera directa sin invocar inferencia generativa y sin incluir rutas locales del servidor ni nombres internos de archivo.
3. **Given** que una fuente se encuentra con estado de error o no disponible, **When** se genera el catálogo público, **Then** se refleja su estado real de forma transparente sin omitirla silenciosamente ni mostrar trazas técnicas.

---

### User Story 3 - Evaluador matemático determinista (Priority: P1)

Como jugador que consulta fórmulas de juego, quiero que cualquier cálculo aritmético, comparación numérica de reglas o promedio de daño con dados se resuelva mediante un cálculo exacto y verificable, para recibir resultados sin errores de aritmética ni formato matemático ilegible.

**Why this priority**: Los modelos ligeros locales cometen errores frecuentes en operaciones aritméticas, comparaciones numéricas y cálculos de costes escalados (como enfriamiento, índices o presupuestos de atributos). Delegar el cálculo garantiza fiabilidad estructural y reduce reintentos.

**Independent Test**: Se puede probar de forma independiente enviando expresiones aritméticas válidas, comparaciones, funciones matemáticas permitidas y notaciones de dados (por ejemplo, `3d6`), y verificando que los resultados son exactos, incluyen pasos comprensibles, rechazan entradas peligrosas o excesivas y nunca incluyen delimitadores de formato LaTeX.

**Acceptance Scenarios**:

1. **Given** una expresión aritmética válida o una comparación derivada de una regla (por ejemplo, costes escalados o umbrales mínimos), **When** el asistente delega el cálculo al evaluador determinista, **Then** recibe el resultado numérico exacto junto con los pasos aplicados y siempre presenta al jugador ambos —pasos concisos y resultado final— en español claro y texto plano sin formato LaTeX.
2. **Given** una consulta que incluye notación de dados estándar (por ejemplo, `3d6`), **When** el evaluador calcula su valor esperado, **Then** devuelve el promedio exacto correspondiente (`10.5`) sin invocar generación aleatoria ni aproximaciones.
3. **Given** una entrada maliciosa o fuera de límites (expresión demasiado larga, intento de ejecución de código, acceso a atributos, funciones no permitidas o exponentes excesivos), **When** el evaluador analiza la expresión, **Then** rechaza la petición de forma segura devolviendo un error estructurado controlado sin ejecutar la expresión ni bloquear el servicio.

---

### User Story 4 - Conteos y agregaciones exactas sobre catálogos tabulares (Priority: P2)

Como jugador que hace preguntas de inventario o distribución sobre datos tabulares del juego (por ejemplo, cuántos talentos corresponden a cada atributo o cuántos hechizos hay por escuela y nivel), quiero obtener conteos exactos y desglosados sobre la colección completa, sin perder registros por límites de contexto o recuperación parcial.

**Why this priority**: Las respuestas basadas solo en fragmentos recuperados fallan en preguntas cuantitativas globales (como contar todos los talentos por atributo). Las agregaciones exactas garantizan respuestas 100 % precisas y significativamente más rápidas.

**Independent Test**: Se puede probar de forma independiente ejecutando consultas de conteo total, agrupación por columna permitida (con o sin filtros) y listado de valores distintos sobre los catálogos disponibles, comparando los números obtenidos con el conteo real de los datos cargados.

**Acceptance Scenarios**:

1. **Given** un catálogo tabular cargado con múltiples registros y categorías, **When** el jugador pregunta el total de elementos o su distribución por una columna válida (por ejemplo, talentos por atributo), **Then** el asistente devuelve el conteo total exacto y el desglose completo por grupo sin omitir registros.
2. **Given** una consulta de agregación con filtros válidos adicionales (por ejemplo, hechizos de un nivel o escuela específica), **When** el asistente ejecuta la consulta agregada, **Then** el total y el desglose reflejan únicamente los registros que cumplen todos los filtros.
3. **Given** una consulta de agregación que referencia una columna inexistente o no permitida, **When** el sistema valida la petición, **Then** la rechaza con un mensaje controlado indicando que el criterio solicitado no es válido.
4. **Given** una pregunta sobre qué valores existen para un atributo o categoría de un catálogo tabular, **When** el asistente consulta los valores distintos, **Then** devuelve la lista exacta y sin duplicados de los valores presentes.

---

### Edge Cases

- ¿Qué ocurre si el usuario solicita una búsqueda filtrada combinando criterios que no coinciden con ningún documento del manual? Si los criterios fueron indicados explícitamente por el jugador, el sistema devuelve una lista vacía e informa que no se encontraron reglas para esos filtros sin inventar contenido; si el filtro fue inferido automáticamente, reintenta una única vez sin filtro e indica que se amplió la búsqueda.
- ¿Qué ocurre si un documento registrado en el catálogo no tiene versión explícita identificable? El sistema debe mostrar una etiqueta neutral de versión no especificada sin fallar ni inventar un número de versión.
- ¿Qué ocurre si el evaluador matemático recibe una división por cero, paréntesis desbalanceados o una expresión vacía? Debe capturar el error y devolver un resultado estructurado con un mensaje de error claro y sin interrumpir el flujo de la conversación.
- ¿Qué ocurre si una expresión matemática contiene caracteres de formato o excede el límite máximo de longitud o de magnitud de exponente? Debe rechazarse antes de evaluarse para proteger la estabilidad y los tiempos de respuesta del sistema.
- ¿Qué ocurre si una consulta de conteo sobre catálogos tabulares coincide con 0 registros tras aplicar los filtros? El sistema debe informar explícitamente que el conteo total es `0` con un desglose vacío.
- ¿Qué ocurre si un jugador solicita explícitamente rutas internas del servidor o nombres de archivo privados al pedir el catálogo de fuentes? El sistema debe omitir esa información y entregar únicamente los metadatos públicos permitidos.
- ¿Qué ocurre si los servicios de datos subyacentes no están disponibles temporalmente durante una búsqueda, listado de fuentes o agregación? El asistente debe informar de forma clara la indisponibilidad temporal del servicio sin confundirla con ausencia de datos en el manual.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema MUST ofrecer una capacidad de búsqueda filtrada sobre el manual de reglas que acepte una consulta de texto y filtros opcionales por tipo de contenido, categoría e identificador de documento, además de un límite configurable de resultados (por defecto 5).
- **FR-002**: El sistema MUST validar los filtros de tipo de contenido y categoría contra el conjunto oficial de valores permitidos antes de ejecutar la búsqueda, rechazando cualquier valor no reconocido sin exponer detalles internos.
- **FR-003**: El sistema MUST aplicar los filtros especificados de manera que los resultados devueltos correspondan estrictamente a los criterios solicitados y priorizar la evidencia normativa más relevante durante el reordenamiento de resultados. Cuando un filtro haya sido inferido automáticamente y no arroje coincidencias, el sistema MUST reintentar una única vez sin dicho filtro e indicar explícitamente en la respuesta que se realizó una búsqueda ampliada; los filtros solicitados explícitamente por el usuario no deben relajarse.
- **FR-004**: El sistema MUST ofrecer una capacidad determinista para listar el catálogo público de fuentes disponibles —incluyendo tanto documentos narrativos del manual como catálogos tabulares, agrupados claramente por tipo de fuente—, devolviendo únicamente identificador público del documento, tipo de archivo, estado de disponibilidad, cantidad de fragmentos o registros y versión inferida.
- **FR-005**: El listado de fuentes del manual MUST excluir rutas locales del sistema de archivos, nombres internos no públicos o trazas técnicas, y responder de forma directa sin invocar inferencia generativa.
- **FR-006**: El sistema MUST ofrecer una capacidad determinista de evaluación matemática que soporte operaciones aritméticas básicas, comparaciones numéricas y únicamente un conjunto cerrado de funciones seguras (`floor`, `ceil`, `round`, `min`, `max`, `abs`).
- **FR-007**: El evaluador matemático MUST prohibir la ejecución arbitraria de código, el acceso a atributos u objetos internos, funciones fuera de la lista permitida, expresiones con longitud superior a 200 caracteres y potencias con exponentes cuyo valor absoluto supere 100.
- **FR-008**: El evaluador matemático MUST soportar el cálculo determinista del valor esperado (promedio exacto) para notaciones estándar de dados (por ejemplo, `3d6` igual a `10.5`).
- **FR-009**: El evaluador matemático MUST devolver una salida estructurada que incluya la expresión recibida, el resultado obtenido, los pasos de cálculo y un campo de error controlado cuando la evaluación falle. En las respuestas dirigidas al jugador, el asistente MUST mostrar siempre los pasos concisos de cálculo junto con el resultado final en texto plano y sin formato LaTeX.
- **FR-010**: El sistema MUST ofrecer una capacidad de agregación exacta sobre los catálogos tabulares que devuelva el conteo total de registros y el desglose agrupado por una columna permitida, admitiendo filtros opcionales validados previamente.
- **FR-011**: El sistema MUST validar las columnas utilizadas para agrupar y filtrar en las agregaciones tabulares contra la lista blanca de columnas del catálogo correspondiente, rechazando cualquier columna no autorizada.
- **FR-012**: El sistema MUST permitir consultar los valores distintos y sin duplicados de una columna autorizada en un catálogo tabular.
- **FR-013**: El asistente MUST responder en español natural y claro, manteniendo fidelidad estricta a los resultados deterministas y a la evidencia recuperada, y diferenciando entre ausencia de datos, filtros o expresiones inválidas e indisponibilidad temporal del servicio.
- **FR-014**: Todas las nuevas capacidades de consulta MUST funcionar sobre el corpus y los catálogos ya cargados sin exigir reindexación obligatoria ni migraciones de datos existentes.
- **FR-015**: El sistema MUST respetar la confidencialidad documental y las salvaguardas de salida existentes en todas las respuestas generadas con estas cuatro capacidades.

### Key Entities

- **Filtro de búsqueda de reglas**: Conjunto estructurado de criterios opcionales (tipo de contenido, categoría e identificador de documento) y número máximo de resultados que acota una consulta sobre el manual.
- **Entrada de catálogo de fuente**: Representación pública de un documento del manual registrado, compuesta por su identificador público, tipo de archivo, estado de disponibilidad, número de fragmentos y versión inferida.
- **Solicitud y resultado de evaluación matemática**: Expresión numérica o de notación de dados sometida a validación estricta y su respuesta estructurada con resultado exacto, pasos de evaluación y eventual mensaje de error controlado.
- **Resumen de agregación de catálogo**: Resultado cuantitativo exacto sobre un catálogo tabular compuesto por el conteo total, el criterio de agrupación aplicado, los filtros utilizados, el desglose de conteos por grupo y, opcionalmente, el conjunto de valores distintos.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: En la suite de evaluación de referencia, la incorporación de las cuatro capacidades eleva la puntuación estricta global desde el 60.5 % actual (23/38) hasta al menos un 78.9 % (30/38) y la puntuación benevolente desde el 81.6 % (31/38) hasta al menos un 92.1 % (35/38).
- **SC-002**: El 100 % de las consultas de inventario de fuentes del manual devuelven el catálogo exacto de documentos públicos registrados en menos de 1 segundo, sin invocar inferencia generativa y sin exponer rutas internas del servidor.
- **SC-003**: El 100 % de las expresiones aritméticas válidas y cálculos de valor esperado de dados delegados al evaluador matemático producen el resultado exacto sin errores de cálculo y sin delimitadores LaTeX en la respuesta final; el 100 % de las entradas inseguras o fuera de límite son rechazadas de forma segura.
- **SC-004**: El 100 % de las consultas de conteo total, distribución agrupada y valores distintos sobre catálogos tabulares coinciden exactamente con los registros almacenados; la ejecución determinista de la agregación se resuelve en menos de 1.5 segundos (y la respuesta completa en menos de 1.5 segundos cuando no requiere síntesis generativa adicional).
- **SC-005**: La duración total de ejecución de la suite de evaluación de referencia (19 casos) se reduce en al menos un 10 % respecto a la línea base de 937.6 segundos (objetivo aproximado: 840 segundos o menos) gracias a la reducción de reintentos y a las respuestas deterministas.
- **SC-006**: El 100 % de los casos de prueba que previamente fallaban por colisiones de recuperación o conteos parciales en la suite de referencia quedan resueltos o mejoran su puntuación verificable en la siguiente corrida de calibración.
- **SC-007**: Las cuatro capacidades entran en operación con 0 minutos de inactividad por reingesta obligatoria o migración de los datos actuales.

## Assumptions

- Las cuatro capacidades solicitadas corresponden a las Features 1 (`search_rules_manual`), 2 (`list_manual_sources`), 3 (`math_eval`) y 4 (`count_catalog_stats`) descritas en [EVALUACION_HERRAMIENTAS_LLM.md](file:///d:/Github/DMAI/docs/EVALUACION_HERRAMIENTAS_LLM.md).
- El alcance de esta especificación **excluye** explícitamente las Features 5 a 8 (`roll_dice`, `get_character_sheet`, `validate_character_rules`, `search_notes`, `save_note` y `combat_tracker`), que se abordarán en futuras especificaciones.
- La mejora opcional de ingesta mencionada en el documento de referencia (indexar metadatos adicionales de versión/estado y subdividir fragmentos extensos del manual) queda fuera del alcance obligatorio de esta versión; las cuatro capacidades operan sobre los índices y catálogos ya existentes.
- El cálculo de valor esperado de dados en el evaluador matemático (Feature 3) es estrictamente analítico (promedios exactos) y no realiza tiradas aleatorias de mesa (reservadas para la futura Feature 5).
- Las consultas se mantienen exclusivamente en idioma español y bajo el rol uniforme de jugador definido en la constitución del proyecto, respetando los límites de seguridad, confidencialidad y aislamiento existentes.
- Los valores de mejora proyectados (SC-001, SC-005 y SC-006) se basan en la línea base de la Corrida 5 de calibración (19 casos, 38 puntos posibles) y se verificarán formalmente mediante una nueva corrida de calibración tras la implementación.
