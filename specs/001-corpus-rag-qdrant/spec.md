# Feature Specification: Preparación del Corpus e Infraestructura de Búsqueda Híbrida

**Feature Branch**: `001-corpus-rag-qdrant`

**Created**: 2026-11-26

**Status**: Draft

**Input**: User description: "Keep the files in `docs/scrum/sprint-1/TODO` as the context to create the specify."

## Clarifications

### Session 2026-11-26

- Q: How should a document's unique identifier (`doc_id`) be derived so that initial manual ingestion and later updates reference the exact same document? → A: Normalized filename stem (e.g., `arcane_spells` from `arcane_spells.csv`).
- Q: How should the `categoria` metadata field be constrained and assigned across manual documents? → A: Controlled domain vocabulary mapped by document or section (with `"general"` fallback).
- Q: How should the hybrid search retriever handle minimum relevance thresholds and result limits when querying the corpus? → A: Configurable result limit and optional relevance threshold; return an empty list and log scores when no fragments qualify.
- Q: How should the Markdown chunker handle an unusually long prose section that contains no tables or stat blocks? → A: Split only oversized prose-only sections at paragraph boundaries, repeating parent heading context.

### Session 2026-12-17 (Cohesión de Subsecciones en Markdown)

- Q: How should the Markdown chunker handle consecutive small subsections (`###`, `####`) under the same parent section (`##`) so a single game mechanic (intro + procedure + table + clarifications) is not fragmented across 4 tiny chunks? → A: Coalesce consecutive child subsections under their parent `##` section into a single chunk whenever their combined length fits within the configurable chunk size limit (`CHUNK_MAX_CHARS`), preserving full context for retrieval.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Segmentación Estructural del Manual en Unidades Lógicas Completas (Priority: P1)

Como administrador del sistema, quiero que todos los documentos del manual (guías en formato Markdown `.md`, textos planos `.txt` y catálogos en formato CSV `.csv` ubicados en `docs/manual/`) se dividan automáticamente en unidades lógicas completas e íntegras (reglas completas, hechizos, clases, profesiones, equipo, aptitudes heroicas, rasgos, habilidades o tablas enteras), para evitar cortes de contexto y garantizar que la información recuperada sea siempre autocontenida y comprensible.

**Why this priority**: Sin una segmentación estructural que preserve unidades completas, cualquier búsqueda posterior recuperaría fragmentos rotos o tablas incompletas, degradando directamente la calidad y fiabilidad de las respuestas del asistente.

**Independent Test**: Se puede probar de forma independiente ejecutando el proceso de segmentación sobre los archivos reales (`.md`, `.txt` y `.csv`) de `docs/manual/` y verificando que cada fragmento resultante corresponde a una unidad lógica completa, sin tablas ni bloques de estadísticas partidos y sin filas de catálogos truncadas o mezcladas.

**Acceptance Scenarios**:

1. **Given** un archivo Markdown (`.md`) o de texto plano (`.txt`) del manual con encabezados jerárquicos (`#`, `##`, `###`), párrafos, listas, tablas y bloques de estadísticas, **When** el sistema segmenta el documento, **Then** cada unidad generada conserva el título padre como contexto (cuando exista), mantiene las tablas y bloques de estadísticas íntegros dentro de un único fragmento y registra la referencia de archivo y sección o párrafo origen.
2. **Given** un archivo CSV del manual (como catálogos de hechizos, aptitudes heroicas, rasgos o habilidades) con codificación UTF-8, comillas y campos multilínea, **When** el sistema procesa el archivo, **Then** cada fila válida genera exactamente una unidad autoexplicativa en formato clave-valor con las cabeceras de columna y los términos exactos del manual, sin truncar ni mezclar filas adyacentes.
3. **Given** el conjunto completo de documentos en `docs/manual/`, **When** el sistema procesa el corpus, **Then** todo el contenido se indexa de manera uniforme para todos los usuarios autorizados, sin aplicar exclusiones ni distinciones entre contenido de jugador y de Máster.

---

### User Story 2 - Etiquetado y Validación Uniforme de Metadatos (Priority: P1)

Como administrador del sistema, quiero que cada unidad lógica extraída del manual incluya un contrato de metadatos estructurado y validado antes de su indexación, para asegurar la consistencia del corpus y habilitar filtrados temáticos precisos en las consultas.

**Why this priority**: Los metadatos obligatorios son el contrato base que conecta la ingestión del corpus con los filtros de búsqueda y la sincronización por documento; sin su validación previa podrían indexarse puntos incompletos o inclasificables.

**Independent Test**: Se puede probar ejecutando la clasificación y validación de metadatos sobre todas las unidades generadas a partir de `docs/manual/`, comprobando que el 100% cumple el esquema con sus cinco campos obligatorios no vacíos.

**Acceptance Scenarios**:

1. **Given** una unidad lógica generada desde un archivo Markdown (`.md`), texto plano (`.txt`) o CSV (`.csv`) del manual, **When** se asignan y validan sus metadatos, **Then** la unidad contiene valores no vacíos para `doc_id`, `tipo` (dentro de los valores permitidos: `regla`, `hechizo`, `clase`, `profesion`, `equipo`, `heroica`, `rasgo`, `habilidad`), `categoria`, `nivel_rango` (con un valor explícito como `"general"` cuando no aplique nivel) y `fuente`.
2. **Given** una unidad con algún campo obligatorio vacío o un `tipo` fuera del catálogo permitido, **When** se ejecuta la validación previa a la indexación, **Then** el sistema rechaza la unidad con un error explícito evitando que se indexen datos inconsistentes.

---

### User Story 3 - Búsqueda Híbrida (Semántica y Léxica) con Filtros de Metadatos (Priority: P2)

Como sistema asistente, quiero consultar la colección vectorial combinando recuperación semántica (vectores densos) y recuperación léxica exacta (vectores dispersos) mediante fusión RRF, con soporte de filtros opcionales por metadatos, para responder con precisión tanto a preguntas conceptuales abiertas como a búsquedas por nombres exactos de hechizos, rasgos o reglas.

**Why this priority**: La búsqueda híbrida habilita la recuperación precisa del conocimiento segmentado, permitiendo que el resto del sistema consulte reglas y catálogos sin perder coincidencias literales ni comprensión semántica.

**Independent Test**: Se puede probar inicializando la colección de búsqueda, indexando un conjunto de unidades validadas y ejecutando consultas conceptuales, consultas por nombre exacto y consultas filtradas por `tipo`, `categoria` o `doc_id`, verificando la devolución de texto, puntuación de relevancia y metadatos completos.

**Acceptance Scenarios**:

1. **Given** una instancia del motor de búsqueda vectorial recién iniciada o ya existente, **When** se ejecuta la inicialización de la colección, **Then** la colección queda configurada de forma idempotente para vectores densos y dispersos junto con índices de metadatos sobre `doc_id`, `tipo` y `categoria`, sin fallar en arranques sucesivos.
2. **Given** una colección con unidades indexadas, **When** se realiza una consulta (conceptual o con un término exacto del manual), **Then** el sistema ejecuta ambas ramas de búsqueda (densa y dispersa), las fusiona mediante *Reciprocal Rank Fusion* (RRF) y devuelve cada fragmento con su texto, puntuación de relevancia (`score`) y sus 5 campos de metadatos.
3. **Given** una consulta que incluye filtros opcionales por `tipo`, `categoria` o `doc_id`, **When** se ejecuta la búsqueda híbrida, **Then** los resultados se restringen únicamente a las unidades que cumplen el filtro sin romper la fusión híbrida.

---

### User Story 4 - Sincronización Atómica por Documento entre Índice Vectorial y Registro de Documentos (Priority: P2)

Como administrador del sistema, quiero que las operaciones de reindexación y eliminación de documentos actualicen de forma sincronizada y por `doc_id` tanto el índice vectorial como el registro persistente de documentos, para evitar vectores huérfanos, duplicados o estados desactualizados tras cambios en el Backoffice o cargas iniciales.

**Why this priority**: Mantiene la integridad del corpus a lo largo del tiempo ante actualizaciones o borrados de manuales, evitando respuestas basadas en versiones obsoletas o duplicadas.

**Independent Test**: Se puede probar ejecutando el ciclo completo de subida/indexación, actualización (reindexación) y eliminación de un `doc_id` (incluyendo un escenario de fallo simulado), verificando que no queden puntos previos tras reindexar, que el borrado elimine vectores y registro, y que el estado (`indexed` o `error`) quede reflejado en el registro de documentos.

**Acceptance Scenarios**:

1. **Given** un documento previamente indexado identificado por su `doc_id`, **When** se ejecuta la operación de reindexación con nuevas unidades, **Then** el sistema elimina todos los puntos previos asociados a ese `doc_id` antes de insertar los nuevos en lotes, evitando duplicados, y actualiza el estado (`indexed`) y la fecha en el registro persistente de documentos.
2. **Given** un documento existente identificado por su `doc_id`, **When** se ejecuta la operación de borrado, **Then** se eliminan todos sus puntos del índice vectorial y su registro en el almacenamiento persistente de documentos.
3. **Given** un error durante el proceso de reindexación de un `doc_id`, **When** falla la operación, **Then** el sistema registra el estado de error (`error`) en el registro de documentos para visibilidad del administrador.

---

### Edge Cases

- ¿Qué ocurre si un archivo Markdown o de texto plano (`.txt`) no contiene encabezados jerárquicos o tiene secciones vacías? El sistema debe generar al menos una unidad coherente por límites de párrafo cuando exista contenido útil, omitiendo secciones vacías sin fallar.
- ¿Qué ocurre si una mecánica de clase o regla está redactada con varios subencabezados cortos (`###`) para procedimiento, tabla y clarificaciones dentro de un mismo apartado `##`? Si el conjunto cabe dentro del límite `CHUNK_MAX_CHARS`, el segmentador debe agruparlo en un único fragmento completo para que el buscador híbrido recupere la regla íntegra en un solo resultado.
- ¿Qué ocurre si una tabla Markdown o un bloque de estadísticas es extenso? Debe mantenerse íntegro dentro de una sola unidad lógica en lugar de dividirse a la mitad.
- ¿Qué ocurre con archivos CSV que contienen comas dentro de campos entrecomillados, saltos de línea internos o caracteres acentuados en español? El lector CSV debe procesarlos en UTF-8 respetando los delimitadores y saltos internos sin partir ni mezclar filas.
- ¿Qué ocurre si se ejecuta la inicialización de la colección cuando ya existe y contiene datos? La operación debe ser idempotente, preservando los datos existentes sin lanzar errores.
- ¿Qué ocurre si se solicita reindexar o eliminar un `doc_id` que aún no tiene puntos en el índice vectorial? La operación de borrado previo debe completarse sin error y continuar con el flujo normal de inserción o limpieza de registro.
- ¿Qué ocurre si una consulta híbrida no encuentra fragmentos que superen el umbral mínimo de relevancia configurado? El buscador debe registrar las puntuaciones evaluadas y devolver una lista vacía sin inventar ni forzar resultados irrelevantes.
- ¿Qué ocurre si falla la inserción por lotes tras haber eliminado los puntos previos de un `doc_id`? El estado en el registro de documentos debe quedar marcado como `error` para que el administrador pueda reintentar la indexación.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema DEBE leer y segmentar los archivos Markdown (`.md`) y de texto plano (`.txt`) de `docs/manual/` siguiendo su jerarquía de encabezados (o límites de párrafo cuando no existan encabezados) y conservando el título padre como contexto de cada unidad; cuando existan subsecciones consecutivas pequeñas (`###`, `####`) pertenecientes a una misma sección padre (`##`), DEBE agruparlas en una única unidad cohesionada siempre que su tamaño combinado no supere el límite configurable (`CHUNK_MAX_CHARS`), y solo si una sección puramente narrativa (sin tablas ni bloques de estadísticas) supera dicho límite, DEBE dividirse por límites de párrafo repitiendo el contexto de encabezados padre.
- **FR-002**: El sistema DEBE detectar tablas Markdown y bloques de estadísticas para mantenerlos íntegros dentro de una misma unidad lógica, sin fragmentarlos entre dos unidades distintas.
- **FR-003**: El sistema DEBE normalizar espacios redundantes y conservar la referencia del archivo y sección de origen en el campo `fuente` de cada unidad.
- **FR-004**: El sistema DEBE procesar archivos CSV (`.csv`) de `docs/manual/` con soporte UTF-8, comillas y campos multilínea, transformando cada fila válida en exactamente una unidad autoexplicativa en formato clave-valor que incluya las cabeceras de columna y conserve los términos exactos del manual.
- **FR-005**: El sistema DEBE procesar e indexar todo el contenido del manual de forma uniforme, considerándolo apto para todos los usuarios autorizados sin exclusiones por rol (jugador o Máster).
- **FR-006**: El sistema DEBE asignar y validar un esquema de metadatos obligatorio para cada unidad antes de generar sus vectores, exigiendo cinco campos no vacíos: `doc_id` (derivado del nombre base normalizado del archivo origen sin extensión, p. ej. `arcane_spells`), `tipo` (valores permitidos: `regla`, `hechizo`, `clase`, `profesion`, `equipo`, `heroica`, `rasgo`, `habilidad`), `categoria` (vocabulario de dominio controlado mapeado por documento o sección, con respaldo `"general"`), `nivel_rango` (usando un valor explícito como `"general"` cuando no aplique) y `fuente`.
- **FR-007**: El sistema DEBE inicializar de manera idempotente la colección vectorial configurada para almacenar conjuntamente vectores densos y vectores dispersos por punto, junto con índices de metadatos sobre `doc_id`, `tipo` y `categoria`.
- **FR-008**: El sistema DEBE ejecutar consultas híbridas combinando recuperación por vector denso y recuperación por vector disperso mediante fusión RRF (*Reciprocal Rank Fusion*), admitiendo un límite de resultados y un umbral mínimo de relevancia (`score_threshold`) configurables, devolviendo una lista vacía cuando ningún fragmento supere el umbral y registrando las puntuaciones obtenidas en trazas estructuradas, o bien devolviendo cada unidad recuperada con su texto, puntuación (`score`) y metadatos completos.
- **FR-009**: El buscador híbrido DEBE soportar filtros opcionales por `tipo`, `categoria` o `doc_id` sin alterar el funcionamiento de la fusión híbrida.
- **FR-010**: El sistema DEBE proporcionar operaciones sincronizadas por `doc_id` para eliminar todos los puntos asociados a un documento y para reindexar un documento (eliminando los puntos previos antes de insertar los nuevos en lotes), actualizando el estado (`indexed` o `error`) y la fecha de actualización en el registro persistente de documentos.

### Key Entities

- **Unidad de Conocimiento (Chunk)**: Fragmento atómico y autoexplicativo extraído del manual (regla, tabla íntegra, hechizo, clase, profesión, equipo, aptitud heroica, rasgo o habilidad) que contiene texto normalizado y sus metadatos obligatorios.
- **Contrato de Metadatos (Payload)**: Conjunto estructurado de cinco atributos obligatorios asociados a cada unidad indexada (`doc_id` como nombre base normalizado del archivo origen sin extensión, `tipo`, `categoria`, `nivel_rango`, `fuente`) que permite trazabilidad y filtrado en búsquedas.
- **Registro de Documento**: Entidad persistente identificada por `doc_id` que almacena el estado de sincronización del documento en el corpus (`indexed`, `error`) y su marca temporal de actualización.
- **Resultado de Búsqueda**: Unidad recuperada por el buscador híbrido que expone su contenido textual, su puntuación de relevancia (`score`) y su contrato completo de metadatos.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de los archivos `.md`, `.txt` y `.csv` en `docs/manual/` se segmentan en unidades lógicas completas, verificando que 0 tablas o bloques de estadísticas quedan divididos entre fragmentos y 0 filas válidas de CSV quedan truncadas o mezcladas.
- **SC-002**: El 100% de las unidades generadas superan la validación del contrato de metadatos con los 5 campos obligatorios (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`) completos y no vacíos antes de su indexación.
- **SC-003**: La inicialización de la colección de búsqueda puede ejecutarse repetidamente sin errores ni pérdida de información existente (100% idempotente).
- **SC-004**: Las consultas híbridas sobre términos exactos del manual (nombres de hechizos, rasgos o habilidades) y sobre preguntas conceptuales devuelven resultados relevantes con su puntuación y metadatos completos, respetando los filtros opcionales por `tipo`, `categoria` o `doc_id`.
- **SC-005**: Tras cualquier operación de carga, reindexación o borrado por `doc_id`, el índice vectorial contiene 0 puntos duplicados u huérfanos para ese `doc_id` y el registro de documentos refleja el estado real (`indexed` o `error`) en el 100% de las ejecuciones.

## Assumptions

- Todos los archivos fuente ubicados en `docs/manual/` están codificados en UTF-8 y siguen formatos estándar de Markdown (`.md`), texto plano (`.txt`) y CSV (`.csv`).
- Todo el contenido del manual en `docs/manual/` se considera público para los usuarios autorizados bajo el perfil único de jugador definido en la Constitución del proyecto.
- La conexión tanto al motor de búsqueda vectorial como a la base de datos documental del registro de documentos se realiza siempre a través de sus respectivas URIs configuradas por variables de entorno, sin exponer credenciales ni URIs reales en la documentación.
- La generación de representaciones vectoriales densas y dispersas se realiza localmente sin depender de servicios externos de inferencia.
