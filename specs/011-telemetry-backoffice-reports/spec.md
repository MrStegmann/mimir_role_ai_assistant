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
- Q: ¿Qué formato de archivo final debe generar el reporte de telemetría profesional a partir de los registros seleccionados? → A: Opción C — archivo Markdown (`.md`) estructurado con tablas y resumen ejecutivo.
- Q: ¿La selección de registros en la tabla de Telemetría debe mantenerse al cambiar de página o reiniciarse en cada cambio de página? → A: Opción A — mantener la selección al cambiar de página y reiniciarla únicamente al cambiar los filtros activos o al limpiarla manualmente.
- Q: En la página única de detalle de un registro, ¿qué opciones de descarga deben ofrecerse para esa interacción individual? → A: Opción B — descarga de logs en `JSON` y `CSV`, más opción de generar el reporte profesional en Markdown (`.md`) para ese registro.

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

### User Story 3 - Inspección Detallada en Página Única de una Interacción del LLM (Priority: P2)

Como administrador, quiero abrir una **página única y dedicada** para cualquier registro de telemetría (en lugar de un panel lateral superpuesto con fondo difuminado) para leer con claridad íntegras la pregunta del usuario, la respuesta del LLM y todo el contexto operativo (tiempos, fuentes o puntuaciones de recuperación, controles activados y estado de ejecución), descargar los logs de ese registro y volver atrás fácilmente al listado conservando mi contexto de búsqueda.

**Why this priority**: Permite pasar de la visión agregada al diagnóstico preciso de alucinaciones, respuestas incompletas, latencias elevadas o falsos positivos de guardrails en un espacio de lectura cómodo, sin distracciones ni pérdida de contexto, y con descarga directa de evidencia por interacción.

**Independent Test**: Seleccionar cualquier fila en la tabla de Telemetría y confirmar que se navega a una página única y dedicada (sin panel lateral ni fondo difuminado), que muestra el texto íntegro de la pregunta y respuesta junto a todos sus metadatos operativos, que permite descargar los logs de ese registro individual y que la opción **Volver atrás** regresa al listado manteniendo los filtros y la página actuales.

**Acceptance Scenarios**:

1. **Given** el administrador visualiza el listado de Telemetría, **When** selecciona una interacción específica, **Then** el sistema abre una página única y dedicada exclusivamente a ese registro (sin superposición lateral ni desenfoque de fondo) que muestra pregunta completa, respuesta completa del LLM, fecha/hora, origen, referencia de sesión, usuario seudonimizado, estado/decisión, tiempo de espera en cola, tiempo de generación, latencia total, riesgo de tiempo de espera, lista de fuentes/documentos recuperados con sus puntuaciones, nombres de herramientas o flujos ejecutados y detalle de guardrails o fallos si se activaron.
2. **Given** el administrador se encuentra en la página única de detalle de un registro, **When** pulsa la acción de descarga correspondiente, **Then** puede descargar los logs de esa única interacción en formato `JSON` o `CSV`, o generar su reporte profesional en Markdown (`.md`).
3. **Given** el administrador se encuentra en la página única de detalle de un registro, **When** pulsa la opción **Volver atrás** (o usa la navegación atrás del navegador), **Then** regresa al listado de Telemetría conservando los filtros, el rango de fechas y la página que tenía activos.
4. **Given** la interacción fue larga (pregunta o respuesta extensa), **When** se visualiza en la tabla principal frente a la página de detalle, **Then** la tabla presenta un extracto truncado legible y la página de detalle muestra el contenido completo con formato adecuado y opción de copia rápida.
5. **Given** el administrador intenta abrir directamente la página de detalle de un registro inexistente o eliminado por retención, **When** se carga la vista, **Then** el sistema muestra un estado claro de registro no encontrado con un enlace o botón para volver al listado de Telemetría.

---

### User Story 4 - Exportación Individual, Selección de Registros y Reportes Profesionales de Telemetría (Priority: P2)

Como administrador, quiero exportar los logs de un registro individual, seleccionar un grupo específico de registros en el listado para descargar únicamente sus logs, y generar un **reporte de telemetría profesional** listo para auditoría o presentación a partir de los registros seleccionados (además de mantener la exportación por filtros activos).

**Why this priority**: Habilita flujos reales de auditoría e informes ejecutivos focalizados en incidentes o muestras concretas sin obligar al administrador a filtrar manualmente o limpiar hojas de cálculo con registros no deseados.

**Independent Test**: Marcar varios registros específicos en la tabla de Telemetría (y probar también la exportación individual desde la página de detalle y desde una fila), descargar sus logs en CSV/JSON y generar el reporte profesional de telemetría, verificando que los archivos generados contienen exactamente los registros seleccionados y que el resumen estadístico del reporte coincide únicamente con ese subconjunto.

**Acceptance Scenarios**:

1. **Given** el administrador visualiza el listado de Telemetría o la página única de detalle de un registro, **When** solicita exportar los logs de ese único registro, **Then** el sistema descarga un archivo (`CSV` o `JSON`) que contiene exclusivamente la información completa de esa interacción.
2. **Given** el administrador visualiza el listado paginado de Telemetría, **When** marca casillas de selección individual (o la casilla para seleccionar/deseleccionar todos los registros visibles en la página actual), **Then** la interfaz muestra un contador claro de registros seleccionados, una acción para limpiar la selección y las acciones contextuales de **Exportar logs seleccionados** y **Generar reporte profesional**.
3. **Given** el administrador tiene uno o más registros seleccionados, **When** solicita **Exportar logs seleccionados** en formato tabular (`CSV`) o estructurado (`JSON`), **Then** el sistema descarga un archivo que incluye únicamente los registros seleccionados con pregunta, respuesta, metadatos de telemetría y campos de auditoría.
4. **Given** el administrador tiene uno o más registros seleccionados, **When** solicita **Generar reporte profesional**, **Then** el sistema genera y descarga un archivo **Markdown (`.md`)** estructurado con formato profesional listo para lectura, documentación o auditoría, que incluye encabezado del reporte, fecha de generación, alcance de la selección (cantidad y rango temporal), resumen ejecutivo en tablas con indicadores clave calculados exclusivamente sobre los registros seleccionados (latencia media y percentil 95, tasa de errores/fallbacks, distribución por decisión, origen y riesgo de tiempo de espera) y fichas detalladas de cada interacción seleccionada.
5. **Given** el administrador tiene filtros activos en la sección de Telemetría, **When** solicita exportar el informe completo según filtros en formato tabular (`CSV`) o estructurado (`JSON`), **Then** el sistema genera y descarga el archivo con los registros coincidentes (aplicando el límite máximo seguro e informando claramente si fue acotado).
6. **Given** no hay registros para los filtros activos o no se ha seleccionado ningún registro para una acción de selección, **When** se intenta exportar o generar un reporte, **Then** la interfaz impide la descarga de archivos vacíos confusos y muestra un mensaje claro indicando que debe seleccionar registros o ajustar los filtros.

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
- **Contenido con caracteres especiales o saltos de línea**: Las preguntas, respuestas en formato enriquecido (Markdown, tablas, listas de hechizos) y emojis deben conservarse íntegramente y escaparse de forma segura al visualizarse o exportarse en formato tabular (`CSV`) o en el reporte profesional, evitando inyección de fórmulas en hojas de cálculo o alteración del formato del informe.
- **Acceso directo o registro inexistente en página única de detalle**: Si el administrador navega a una página de detalle con un identificador inválido, inexistente o ya eliminado por la política de retención, la aplicación debe mostrar una vista clara de "registro no encontrado" con opción de regresar al listado sin cerrar sesión ni producir errores no controlados.
- **Cambio de filtros o paginación con registros seleccionados**: La selección se mantiene al cambiar de página para permitir agrupar registros de distintas páginas en un mismo reporte o exportación; la interfaz muestra siempre el conteo total exacto de registros seleccionados. Al modificar los filtros activos, la selección se reinicia para evitar exportar o reportar accidentalmente registros que ya no corresponden al contexto filtrado.
- **Selección masiva o exportación sin selección**: Las acciones de exportación sobre selección y generación de reporte profesional deben permanecer deshabilitadas o mostrar un aviso claro cuando no haya registros seleccionados, y aplicar un límite máximo seguro de registros si la selección excede la capacidad razonable de un único reporte.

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
- **FR-009**: El administrador DEBE poder abrir una **página única y dedicada** para cualquier interacción del listado (en lugar de un panel lateral superpuesto o `aside` con fondo difuminado), donde pueda inspeccionar la pregunta y respuesta completas, metadatos temporales y de sesión, identificador seudonimizado, métricas de latencia, fuentes/documentos recuperados con sus puntuaciones (si aplica), herramientas o flujos ejecutados y detalles de controles de seguridad o fallos. Esta página DEBE incluir una opción explícita de **Volver atrás** que regrese al listado conservando filtros y página previos, opciones para copiar pregunta y respuesta, y acciones directas para **descargar los logs de ese registro individual (`JSON` y `CSV`) o generar su reporte profesional en Markdown (`.md`)**.
- **FR-010**: El administrador DEBE poder exportar y descargar logs en formato tabular (`CSV`, con protección frente a inyección de fórmulas) y estructurado (`JSON`) en tres alcances distintos: (a) todos los registros coincidentes con los filtros activos, (b) un único registro de forma individual (desde su página única de detalle o desde la fila del listado), y (c) un grupo explícito de registros seleccionados manualmente.
- **FR-011**: Los informes y exportaciones DEBEN aplicar un límite máximo seguro de registros por descarga e informar claramente al administrador si el resultado fue acotado por dicho límite, o impedir la descarga mostrando un mensaje claro si no existen registros coincidentes o no hay registros seleccionados.
- **FR-012**: El sistema DEBE validar que los rangos de fechas y parámetros de paginación/filtro sean consistentes y devolver mensajes claros de error o estados vacíos comprensibles ante indisponibilidad de almacenamiento o ausencia de resultados.
- **FR-013**: El listado de Telemetría DEBE permitir seleccionar registros de forma individual o en grupo mediante casillas de verificación por fila, una opción para seleccionar o deseleccionar todos los registros visibles de la página actual y una acción para limpiar la selección. La selección DEBE mantenerse al cambiar de página (reiniciándose únicamente al cambiar los filtros activos o al limpiarla manualmente), mostrando en todo momento un contador total con la cantidad de registros seleccionados y habilitando las acciones contextuales de **Exportar logs seleccionados** y **Generar reporte profesional**.
- **FR-014**: El administrador DEBE poder generar y descargar un **reporte de telemetría profesional** en formato **Markdown (`.md`) estructurado** a partir de un único registro (desde su página única de detalle) o de un grupo de registros seleccionados, que incluya: encabezado descriptivo con título y fecha de generación, resumen del alcance seleccionado (cantidad de registros y rango temporal cubierto), resumen ejecutivo en tablas con indicadores calculados únicamente sobre la selección (latencia media y percentil 95, tasa de errores/fallbacks, distribución por decisión, distribución por origen y conteo de riesgos de tiempo de espera), y el detalle auditable de cada registro seleccionado (pregunta, respuesta, métricas, fuentes/puntuaciones, herramientas/flujos ejecutados y controles/errores activados).
- **FR-015**: La página única de detalle de un registro DEBE gestionar correctamente identificadores inválidos, inexistentes o eliminados por retención, mostrando un mensaje claro de registro no encontrado junto con una acción para volver al listado de Telemetría.

### Key Entities

- **Registro de Telemetría de Interacción**: Representa un único turno completo entre un usuario y el asistente en producción. Incluye identidad única, fecha/hora UTC, origen (`discord` o `backoffice`), referencia de sesión, identificador de usuario seudonimizado (hash unidireccional estable), pregunta del usuario (sanitizada frente a secretos y acotada en tamaño), respuesta del asistente, estado/decisión, indicadores de truncamiento, latencias (cola, generación y total), riesgo de tiempo de espera, lista de fuentes/documentos recuperados con sus puntuaciones (cantidad, fuente e identificador documental sin texto íntegro de fragmentos), nombres de herramientas o flujos ejecutados y detalles de control/seguridad activados.
- **Resumen Agregado de Telemetría**: Vista analítica calculada sobre un conjunto filtrado de registros que agrupa volumen total, latencias (promedio y percentil 95), conteos por decisión, por origen y por nivel de riesgo de tiempo de espera, y tasa de incidencias.
- **Exportación de Logs de Telemetría**: Archivo descargable (`CSV` o `JSON`) con los registros completos y metadatos de auditoría correspondientes a un único registro individual, a un grupo de registros seleccionados o a los filtros activos.
- **Reporte Profesional de Telemetría**: Archivo **Markdown (`.md`)** estructurado con tablas y resumen ejecutivo, generado exclusivamente a partir de un conjunto seleccionado de registros para auditoría, revisión técnica o documentación. Consolida encabezado y alcance de la selección, indicadores ejecutivos recalculados sobre ese subconjunto y el detalle íntegro de cada interacción seleccionada.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Al menos el 99.5% de las interacciones procesadas por el asistente (exitosas, controladas o con timeout) quedan registradas en MongoDB con todos sus campos obligatorios en condiciones normales de disponibilidad de base de datos.
- **SC-002**: Un fallo inducido o desconexión temporal de MongoDB al guardar un registro de telemetría tiene un impacto del 0% en la tasa de entrega de respuestas al usuario (el usuario sigue recibiendo su respuesta sin errores visibles).
- **SC-003**: El administrador autenticado puede acceder a la sección de Telemetría, aplicar filtros por fecha y origen, navegar a la página única de detalle de una interacción, descargar sus logs y volver atrás conservando el estado del listado en menos de 10 segundos desde el inicio de la navegación.
- **SC-004**: Las consultas paginadas y el cálculo de indicadores resumen en el Backoffice responden en menos de 2 segundos para volúmenes de hasta 10.000 registros de telemetría.
- **SC-005**: El 100% de las exportaciones en CSV y JSON coinciden exactamente con el alcance solicitado (registro individual, selección manual o filtros activos, respetando el límite máximo comunicado al usuario), y el 0% de los logs operativos de consola exponen texto crudo de preguntas, respuestas o secretos.
- **SC-006**: El 100% de los intentos de acceso no autenticado a los datos o vistas de Telemetría son bloqueados.
- **SC-007**: El 100% de los reportes profesionales de telemetría generados desde una selección manual incluyen exactamente los registros seleccionados y presentan métricas agregadas que coinciden fielmente con dicho subconjunto.

## Assumptions

- **Reutilización de autenticación existente**: Se reutiliza la única cuenta de administrador y el mecanismo de sesión ya existente en el Backoffice y en el servicio del agente; no se introduce gestión multi-usuario ni roles adicionales para el Backoffice.
- **Persistencia en MongoDB**: El registro de telemetría se almacena en una colección dedicada dentro de la misma base de datos MongoDB configurada por entorno, reutilizando las convenciones de conexión existentes y sin almacenamiento en archivos locales.
- **Relación con la observabilidad operativa existente**: Los registros estructurados de consola (solo metadatos sanitizados) continúan operando sin cambios; la nueva colección de MongoDB es el repositorio autorizado para almacenar las preguntas y respuestas completas con fines de auditoría e informes en producción.
- **Retención por defecto**: Retención automática confirmada de 90 días (configurable mediante variable de entorno) con eliminación automática de registros vencidos, y un límite máximo de caracteres por pregunta/respuesta (por defecto 8.000 para preguntas y 16.000 para respuestas, configurables) para evitar crecimiento desmedido de la base de datos.
- **Límite de exportación por defecto**: Se asume un máximo de 5.000 registros por descarga de informe directo por filtros para mantener tiempos de respuesta predecibles y bajo consumo de memoria. Para los reportes profesionales generados a partir de una selección manual, se aplicará un límite seguro razonable que evite generar documentos excesivamente pesados o ilegibles (por ejemplo, hasta 500 registros seleccionados por reporte).
- **Formato del reporte profesional**: Confirmado en formato **Markdown (`.md`)** estructurado con tablas, resumen ejecutivo y fichas detalladas por interacción (compatible con lectores Markdown, repositorios y documentación técnica).
- **Comportamiento de selección**: La selección de registros se gestiona dentro de la sesión de consulta actual y **persiste al cambiar de página** para permitir combinar registros de varias páginas en un único reporte o exportación; la casilla de encabezado selecciona o deselecciona los registros visibles en la página actual, y al cambiar los filtros activos se reinicia la selección para garantizar coherencia entre lo filtrado y lo exportado.
- **Idioma**: Toda la interfaz de la nueva sección de Telemetría, etiquetas, estados vacíos, mensajes de error y metadatos visibles de los informes estarán en español, coherente con el resto del Backoffice.
- **Fuera de alcance para esta versión**: Alertas proactivas por correo/Discord, comparación automática A/B entre modelos de lenguaje, calificación manual (thumbs up/down) por parte de jugadores y paneles de métricas en tiempo real con transmisión continua (streaming).
