# Feature Specification: Sección de Telemetría en Backoffice y Pipeline de Registro de Interacciones LLM

**Feature Branch**: `011-telemetry-backoffice-reports`

**Created**: 2026-12-24

**Status**: Draft

**Input**: User description: "Tu tarea es implementar una sección del backoffice para consultar datos de telemtría. Además, crear una pipeline en el código para registrar en mongoDB las preguntas del usuario y las respuestas del LLM que permita al usuario obtener informes detallados de las respuestas del LLM en producción."

## Clarifications

### Session 2026-12-24

- Q: ¿Qué nivel de contexto de ejecución debe guardarse en cada registro de telemetría para los informes de producción? → A: Opción B — pregunta, respuesta final, métricas numéricas, lista de fuentes/documentos recuperados con sus puntuaciones y nombres de herramientas o flujos ejecutados (sin volcar el texto íntegro de cada fragmento).
- Q: ¿Cómo debe registrarse la identidad del usuario en los registros de telemetría guardados en MongoDB? → A: Opción B — guardar un identificador de usuario seudonimizado (hash unidireccional estable) junto con la referencia de sesión, sin almacenar identificadores reales de Discord.
- Q: ¿Qué política de retención por defecto debe aplicarse a los registros de telemetría almacenados en MongoDB? → A: Opción B — retención automática de 90 días (configurable mediante variable de entorno), eliminando automáticamente los registros más antiguos.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Registro Automático de Preguntas, Respuestas y Telemetría en MongoDB (Priority: P1)

Como administrador del sistema, quiero que cada interacción procesada por el asistente (tanto desde Discord como desde el chat de prueba del Backoffice) se registre automáticamente en MongoDB con la pregunta del usuario, la respuesta final del LLM y sus métricas operativas asociadas, sin bloquear ni degradar la respuesta entregada al usuario.

**Why this priority**: Sin la pipeline de captura persistente no existen datos reales en producción para consultar en el Backoffice ni para elaborar informes de calidad del LLM.

**Independent Test**: Enviar consultas desde el chat de pruebas y/o desde Discord (incluyendo respuestas exitosas, respuestas rechazadas por filtros de dominio/seguridad y fallos por tiempo de espera) y comprobar que cada una genera exactamente un registro completo y correlacionable en la colección de telemetría de MongoDB sin alterar el texto recibido por el usuario.

**Acceptance Scenarios**:

1. **Given** un usuario autorizado envía una pregunta al asistente y obtiene una respuesta del LLM, **When** finaliza el procesamiento del turno, **Then** el sistema registra de forma persistente un documento en MongoDB que incluye identificador único de interacción, fecha y hora UTC, origen (`discord` o `backoffice`), referencia de sesión, pregunta del usuario, respuesta entregada, estado/decisión final, tiempos de espera y generación, riesgo de tiempo de espera, y metadatos de recuperación o controles aplicados.
2. **Given** una consulta termina en error controlado, fuera de dominio, información no encontrada, bloqueo de seguridad o saturación de cola, **When** se completa el manejo de la respuesta, **Then** la pipeline registra igualmente el evento con su tipo de decisión, motivo y capa afectada (si aplica).
3. **Given** la escritura en MongoDB de un registro de telemetría falla temporalmente o tarda más de lo esperado, **When** se procesa la pregunta del usuario, **Then** el usuario recibe su respuesta con normalidad y el fallo de telemetría queda reflejado únicamente en los registros operativos sanitizados sin exponer secretos ni contenido sensible en la salida estándar.

---

### User Story 2 - Consulta y Filtrado de Telemetría en el Backoffice (Priority: P1)

Como administrador autenticado en el Backoffice, quiero acceder a una nueva sección de **Telemetría** que muestre métricas agregadas de producción y un listado paginado y filtrable de interacciones registradas para evaluar rápidamente el estado y la calidad del asistente.

**Why this priority**: Cumple directamente el objetivo principal de consultar los datos de telemetría desde una interfaz visual clara y centralizada para el administrador.

**Independent Test**: Iniciar sesión como administrador en el Backoffice, navegar a la sección de Telemetría con registros de prueba previamente cargados en MongoDB, verificar que los indicadores resumen coinciden con los datos reales y aplicar filtros combinados por fechas, origen, estado/decisión y búsqueda de texto.

**Acceptance Scenarios**:

1. **Given** el administrador ha iniciado sesión en el Backoffice, **When** accede a la sección de Telemetría, **Then** visualiza un resumen de indicadores clave del período seleccionado (total de interacciones, latencia media y percentil 95, tasa de errores/fallbacks, distribución por decisión, distribución por origen y conteo de alertas de riesgo de tiempo de espera).
2. **Given** existen múltiples interacciones registradas en MongoDB, **When** el administrador aplica filtros (rango de fechas, origen `discord` / `backoffice`, decisión o estado, nivel de riesgo de tiempo de espera o coincidencia de texto en pregunta/respuesta), **Then** tanto los indicadores resumen como la tabla paginada se actualizan reflejando únicamente los registros que cumplen los criterios.
3. **Given** no existen registros para los filtros seleccionados o el período carece de actividad, **When** se realiza la consulta, **Then** la interfaz muestra un estado vacío comprensible y ofrece limpiar los filtros.
4. **Given** un usuario no autenticado intenta acceder a la sección de Telemetría o a sus datos, **When** solicita la vista o la información, **Then** el sistema rechaza el acceso y lo redirige o responde indicando falta de autenticación.

---

### User Story 3 - Inspección Detallada de una Interacción del LLM (Priority: P2)

Como administrador, quiero abrir el detalle completo de cualquier registro de telemetría para leer íntegras la pregunta del usuario, la respuesta del LLM y todo el contexto operativo (tiempos, fuentes o puntuaciones de recuperación, controles activados y estado de ejecución) con el fin de auditar la calidad y fidelidad de las respuestas en producción.

**Why this priority**: Permite pasar de la visión agregada al diagnóstico preciso de alucinaciones, respuestas incompletas, latencias elevadas o falsos positivos de guardrails.

**Independent Test**: Seleccionar cualquier fila en la tabla de Telemetría y confirmar que el panel de detalle muestra el texto íntegro de la pregunta y de la respuesta, los metadatos de latencia, la decisión final, los eventos de control/seguridad asociados y permite cerrar el detalle manteniendo los filtros y la página actuales.

**Acceptance Scenarios**:

1. **Given** el administrador visualiza el listado de Telemetría, **When** selecciona una interacción específica, **Then** se abre una vista de detalle que muestra pregunta completa, respuesta completa del LLM, fecha/hora, origen, referencia de sesión, estado/decisión, tiempo de espera en cola, tiempo de generación, latencia total, riesgo de tiempo de espera, lista de fuentes/documentos recuperados con sus puntuaciones, nombres de herramientas o flujos ejecutados y detalle de guardrails o fallos si se activaron.
2. **Given** la interacción fue larga (pregunta o respuesta extensa), **When** se visualiza en la tabla principal frente a la vista de detalle, **Then** la tabla presenta un extracto truncado legible y la vista de detalle muestra el contenido completo con formato adecuado y opción de copia rápida.

---

### User Story 4 - Generación y Exportación de Informes Detallados (Priority: P2)

Como administrador, quiero generar y descargar informes detallados basados en el rango de fechas y filtros activos para analizar las respuestas del LLM en producción, compartir resultados de auditoría o evaluar regresiones entre versiones del sistema.

**Why this priority**: Habilita el caso de uso explícito de obtener informes detallados sobre las respuestas del LLM más allá de la inspección visual fila por fila.

**Independent Test**: Filtrar un subconjunto de interacciones por rango de fechas y origen, solicitar la exportación del informe detallado en formato estructurado o tabular, y comprobar que el archivo descargado contiene exactamente los registros filtrados y el resumen agregado correspondiente.

**Acceptance Scenarios**:

1. **Given** el administrador tiene filtros activos en la sección de Telemetría, **When** solicita generar un informe detallado en formato tabular (CSV) o estructurado (JSON), **Then** el sistema genera y descarga un archivo que incluye los registros coincidentes con pregunta, respuesta, metadatos de telemetría y campos de auditoría.
2. **Given** la solicitud de exportación supera un límite razonable de registros en una sola descarga, **When** el administrador solicita el informe, **Then** el sistema aplica un límite máximo seguro e informa claramente cuántos registros se incluyeron o invita a acotar el rango de fechas.
3. **Given** se solicita un informe sobre un filtro sin resultados, **When** se intenta exportar, **Then** la interfaz informa que no hay datos para exportar y evita generar archivos vacíos confusos.

---

### User Story 5 - Privacidad, Retención y Sanitización de Secretos (Priority: P3)

Como responsable de la operación del sistema, quiero que la pipeline de telemetría preserve la confidencialidad de credenciales y mantenga la política de logs operativos limpios, permitiendo además controlar la retención de los registros de preguntas y respuestas en MongoDB.

**Why this priority**: Evita que la nueva capacidad de almacenar preguntas y respuestas en MongoDB introduzca fugas de credenciales, tokens o información sensible en registros externos o crecimiento descontrolado del almacenamiento.

**Independent Test**: Enviar una pregunta que contenga un patrón de credencial o token ficticio, comprobar que el registro guardado en MongoDB redacta los patrones de secretos sensibles, que los logs operativos de consola siguen sin contener el texto de la pregunta ni de la respuesta, y verificar que existe una política configurable de retención de registros antiguos.

**Acceptance Scenarios**:

1. **Given** un usuario introduce accidentalmente un patrón sensible (credenciales en URIs, tokens de acceso, claves o secretos) dentro de su pregunta, **When** la pipeline guarda el registro en MongoDB, **Then** los patrones de secretos son redactados automáticamente antes de persistirse.
2. **Given** la pipeline registra una pregunta y respuesta en MongoDB, **When** se emiten los registros operativos de consola del servicio, **Then** dichos registros continúan conteniendo exclusivamente metadatos técnicos sanitizados (sin texto crudo de preguntas ni respuestas).
3. **Given** la retención configurable está activa en el entorno, **When** un registro supera la antigüedad máxima configurada, **Then** el sistema lo marca o elimina automáticamente conforme a la política de retención sin afectar registros recientes.

---

### Edge Cases

- **Interrupciones o cancelaciones durante la inferencia**: Si la petición del usuario se cancela o expira por tiempo máximo antes de obtener respuesta del LLM, la pipeline debe registrar el evento con estado de fallo/timeout, la pregunta recibida, el tiempo transcurrido y una indicación explícita de ausencia de respuesta generada.
- **Preguntas o respuestas muy extensas**: El almacenamiento debe truncar de forma controlada o definir un tamaño máximo seguro por campo (indicando mediante una bandera que el contenido fue truncado) para evitar sobrecargar el almacenamiento o degradar el rendimiento de las consultas.
- **Indisponibilidad de MongoDB**: Si la base de datos no está disponible al consultar el Backoffice, la sección de Telemetría debe mostrar un mensaje claro de error y opción de reintentar, sin cerrar la sesión del administrador. Si falla durante el guardado de una interacción, no debe interrumpir la respuesta al usuario.
- **Falta de metadatos opcionales en registros históricos o de flujos no-RAG**: Las consultas de conversación general, creación de personajes, gestión de campañas/notas o comandos con error previo al LLM pueden no tener puntuaciones de recuperación documental ni tiempos de generación; la interfaz y los informes deben representar esos valores como "no aplica" o vacíos sin fallar.
- **Fechas inválidas o rangos invertidos**: Si el administrador introduce una fecha de inicio posterior a la fecha de fin, la interfaz debe impedir la consulta y mostrar un mensaje de validación claro.
- **Múltiples pestañas o concurrencia**: Varias interacciones simultáneas (dentro de los límites de concurrencia del asistente) deben registrarse cada una con su propio identificador único sin sobrescribirse ni mezclar preguntas con respuestas de otros turnos.
- **Contenido con caracteres especiales o saltos de línea**: Las preguntas, respuestas en formato enriquecido (Markdown, tablas, listas de hechizos) y emojis deben conservarse íntegramente y escaparse de forma segura al visualizarse o exportarse en formato tabular (CSV), evitando inyección de fórmulas en hojas de cálculo.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema DEBE ejecutar automáticamente una pipeline de registro de telemetría tras finalizar cada interacción de usuario con el asistente, independientemente de su origen (`discord` o `backoffice`) y de su resultado (respuesta exitosa, no encontrada, fuera de dominio, bloqueo de seguridad, saturación o error/timeout).
- **FR-002**: Cada registro persistido en la colección de telemetría de MongoDB DEBE almacenar: identificador único, marca temporal en UTC, origen, referencia de sesión (aislada y sin exponer credenciales), identificador de usuario seudonimizado mediante hash unidireccional estable (sin almacenar identificadores reales de Discord), texto de la pregunta del usuario, texto de la respuesta final (si existió), estado/decisión final, métricas de latencia (espera en cola, generación LLM y duración total), indicador de riesgo de tiempo de espera (`ok`, `warning`, `critical`), indicador de truncamiento si aplica, lista de fuentes/documentos recuperados con sus puntuaciones (sin volcar el texto íntegro de cada fragmento), nombres de herramientas o flujos ejecutados y detalle de controles/guardrails cuando corresponda.
- **FR-003**: La captura y persistencia de telemetría DEBE ejecutarse de forma no bloqueante o resiliente a fallos, garantizando que cualquier error al escribir en MongoDB nunca impida ni altere la respuesta al usuario.
- **FR-004**: El sistema DEBE redactar patrones de secretos y credenciales conocidas (URIs con credenciales, tokens, claves privadas, hashes) antes de persistir el texto de preguntas o respuestas en MongoDB, seudonimizar el identificador de usuario mediante hash unidireccional estable, y mantener simultáneamente los registros operativos de consola libres de texto crudo de consultas y respuestas.
- **FR-005**: El sistema DEBE aplicar una política de retención automática de 90 días por defecto (configurable mediante variable de entorno) eliminando los registros de telemetría que superen dicha antigüedad, y soportar la activación/desactivación de la pipeline y límites máximos de longitud por campo de texto.
- **FR-006**: El Backoffice DEBE incorporar una nueva sección de navegación denominada **Telemetría**, accesible exclusivamente para el administrador autenticado; cualquier acceso no autenticado a la vista o a sus datos DEBE ser rechazado.
- **FR-007**: La sección de Telemetría DEBE mostrar un panel de indicadores agregados calculados sobre los filtros activos: total de interacciones, latencia media y percentil 95, tasa de respuestas fallidas/degradadas, distribución por decisión, distribución por origen y cantidad de eventos con riesgo de tiempo de espera (`warning` y `critical`).
- **FR-008**: La sección de Telemetría DEBE ofrecer un listado paginado de interacciones con filtros combinables por rango de fechas, origen, estado/decisión, nivel de riesgo de tiempo de espera, estado de guardrail y búsqueda de texto en pregunta o respuesta.
- **FR-009**: El administrador DEBE poder abrir una vista de detalle para cualquier interacción del listado donde pueda inspeccionar la pregunta y respuesta completas, metadatos temporales y de sesión, métricas de latencia, puntuaciones de recuperación (si aplica) y detalles de controles de seguridad o fallos, con opción de copiar pregunta y respuesta.
- **FR-010**: El administrador DEBE poder generar y descargar informes detallados de las interacciones correspondientes a los filtros activos en al menos dos formatos: tabular (`CSV`, con protección frente a inyección de fórmulas) y estructurado (`JSON`, incluyendo metadatos del informe y resumen agregado junto al detalle de registros).
- **FR-011**: Los informes exportables DEBEN aplicar un límite máximo seguro de registros por descarga e informar claramente al administrador si el resultado fue acotado por dicho límite o si no existen registros para exportar.
- **FR-012**: El sistema DEBE validar que los rangos de fechas y parámetros de paginación/filtro sean consistentes y devolver mensajes claros de error o estados vacíos comprensibles ante indisponibilidad de almacenamiento o ausencia de resultados.

### Key Entities

- **Registro de Telemetría de Interacción**: Representa un único turno completo entre un usuario y el asistente en producción. Incluye identidad única, fecha/hora UTC, origen (`discord` o `backoffice`), referencia de sesión, identificador de usuario seudonimizado (hash unidireccional estable), pregunta del usuario (sanitizada frente a secretos y acotada en tamaño), respuesta del asistente, estado/decisión, indicadores de truncamiento, latencias (cola, generación y total), riesgo de tiempo de espera, lista de fuentes/documentos recuperados con sus puntuaciones (cantidad, fuente e identificador documental sin texto íntegro de fragmentos), nombres de herramientas o flujos ejecutados y detalles de control/seguridad activados.
- **Resumen Agregado de Telemetría**: Vista analítica calculada sobre un conjunto filtrado de registros que agrupa volumen total, latencias (promedio y percentil 95), conteos por decisión, por origen y por nivel de riesgo de tiempo de espera, y tasa de incidencias.
- **Informe Detallado de Producción**: Documento exportable (en formato tabular o estructurado) que consolida un rango de filtros, el resumen agregado del período y la lista detallada de registros de telemetría para auditoría o análisis externo.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Al menos el 99.5% de las interacciones procesadas por el asistente (exitosas, controladas o con timeout) quedan registradas en MongoDB con todos sus campos obligatorios en condiciones normales de disponibilidad de base de datos.
- **SC-002**: Un fallo inducido o desconexión temporal de MongoDB al guardar un registro de telemetría tiene un impacto del 0% en la tasa de entrega de respuestas al usuario (el usuario sigue recibiendo su respuesta sin errores visibles).
- **SC-003**: El administrador autenticado puede acceder a la sección de Telemetría, aplicar filtros por fecha y origen, e inspeccionar el detalle completo de una interacción en menos de 10 segundos desde el inicio de la navegación.
- **SC-004**: Las consultas paginadas y el cálculo de indicadores resumen en el Backoffice responden en menos de 2 segundos para volúmenes de hasta 10.000 registros de telemetría.
- **SC-005**: El 100% de las exportaciones en CSV y JSON coinciden exactamente con los filtros activos (respetando el límite máximo comunicado al usuario), y el 0% de los logs operativos de consola exponen texto crudo de preguntas, respuestas o secretos.
- **SC-006**: El 100% de los intentos de acceso no autenticado a los datos o vistas de Telemetría son bloqueados.

## Assumptions

- **Reutilización de autenticación existente**: Se reutiliza la única cuenta de administrador y el mecanismo de sesión ya existente en el Backoffice y en el servicio del agente; no se introduce gestión multi-usuario ni roles adicionales para el Backoffice.
- **Persistencia en MongoDB**: El registro de telemetría se almacena en una colección dedicada dentro de la misma base de datos MongoDB configurada por entorno, reutilizando las convenciones de conexión existentes y sin almacenamiento en archivos locales.
- **Relación con la observabilidad operativa existente**: Los registros estructurados de consola (solo metadatos sanitizados) continúan operando sin cambios; la nueva colección de MongoDB es el repositorio autorizado para almacenar las preguntas y respuestas completas con fines de auditoría e informes en producción.
- **Retención por defecto**: Retención automática confirmada de 90 días (configurable mediante variable de entorno) con eliminación automática de registros vencidos, y un límite máximo de caracteres por pregunta/respuesta (por defecto 8.000 para preguntas y 16.000 para respuestas, configurables) para evitar crecimiento desmedido de la base de datos.
- **Límite de exportación por defecto**: Se asume un máximo de 5.000 registros por descarga de informe directo para mantener tiempos de respuesta predecibles y bajo consumo de memoria.
- **Idioma**: Toda la interfaz de la nueva sección de Telemetría, etiquetas, estados vacíos, mensajes de error y metadatos visibles de los informes estarán en español, coherente con el resto del Backoffice.
- **Fuera de alcance para esta versión**: Alertas proactivas por correo/Discord, comparación automática A/B entre modelos de lenguaje, calificación manual (thumbs up/down) por parte de jugadores y paneles de métricas en tiempo real con transmisión continua (streaming).
