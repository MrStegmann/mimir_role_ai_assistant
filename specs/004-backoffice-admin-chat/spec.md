# Feature Specification: Backoffice Web de Administración y Chat

**Feature Branch**: `004-backoffice-admin-chat`

**Created**: 2026-11-27

**Status**: Draft

**Input**: User description: "keep `docs/scrum/sprint-4/TODO` as a context for specify"

## Clarifications

### Session 2026-11-27

- Q: How should the Backoffice web interface and backend transport and store the administrator's authentication token? → A: `HttpOnly` secure cookie (managed automatically by the browser).
- Q: What should happen when the administrator uploads a manual file whose sanitized filename already exists in the system? → A: Reject the upload with a conflict error and keep the existing document untouched.
- Q: What maximum file size should be enforced when uploading a manual document (`.md`, `.txt`, or `.csv`)? → A: 5 MB maximum per file.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Autenticación Estricta de Administrador Único (Priority: P1)

Como administrador del sistema, quiero que el acceso tanto a la interfaz web del Backoffice como a todas sus operaciones administrativas esté protegido mediante una cuenta única de administrador cuyas credenciales se almacenen de forma segura en MongoDB, para impedir que personas no autorizadas consulten, modifiquen o eliminen los manuales del asistente o consuman recursos de inferencia desde la web.

**Why this priority**: Es la barrera de seguridad fundamental del Backoffice. Sin protección de acceso respaldada por persistencia centralizada segura, cualquier usuario con acceso a la red podría alterar el conocimiento del asistente o utilizar el modelo de forma indebida.

**Independent Test**: Se puede probar de forma independiente intentando acceder a las vistas administrativas y a las operaciones de datos sin sesión, con credenciales incorrectas, con una sesión expirada y con credenciales válidas almacenadas en MongoDB, verificando que solo el administrador autenticado obtiene acceso y que cualquier fallo redirige al inicio de sesión.

**Acceptance Scenarios**:

1. **Given** un usuario no autenticado que intenta acceder a cualquier vista o recurso del Backoffice, **When** realiza la solicitud, **Then** el sistema rechaza el acceso a los datos administrativos y redirige automáticamente a la pantalla de inicio de sesión.
2. **Given** un usuario en la pantalla de inicio de sesión, **When** introduce credenciales válidas del administrador único verificadas contra MongoDB, **Then** el sistema inicia una sesión segura con expiración configurable y permite navegar a las vistas de gestión de manuales y chat.
3. **Given** un usuario en la pantalla de inicio de sesión, **When** introduce un usuario o contraseña incorrectos, **Then** el sistema deniega el acceso, muestra un mensaje de error claro y no revela detalles internos de las credenciales.
4. **Given** un administrador con sesión activa cuyo tiempo de validez ha expirado o que cierra sesión manualmente, **When** intenta realizar una acción o recarga la página, **Then** el sistema limpia la sesión local y redirige automáticamente a la pantalla de inicio de sesión.

---

### User Story 2 - Gestión de Archivos del Manual y Sincronización de Conocimiento (Priority: P2)

Como administrador del sistema, quiero visualizar el listado de documentos del manual con su estado de sincronización, subir nuevos archivos, editar los existentes directamente desde el navegador y eliminar archivos obsoletos, para mantener actualizado el conocimiento del asistente sin necesidad de acceder al servidor ni usar comandos de consola.

**Why this priority**: Aporta el valor operativo principal del Backoffice al permitir mantener el corpus de reglas actualizado y sincronizado con el índice de búsqueda de forma visual y segura.

**Independent Test**: Se puede probar de forma independiente subiendo un archivo válido, verificando que aparece en el listado como sincronizado, editando su contenido desde el navegador, guardando para reindexar y finalmente eliminándolo con confirmación.

**Acceptance Scenarios**:

1. **Given** un administrador autenticado en la vista de documentos, **When** carga la pantalla, **Then** visualiza todos los documentos registrados en MongoDB con su nombre, formato, fecha de última modificación y estado de sincronización en el índice de búsqueda.
2. **Given** un administrador que selecciona o arrastra un archivo en formato permitido (`.md`, `.txt` o `.csv`), **When** confirma la subida, **Then** el sistema valida el formato, almacena el archivo, registra sus metadatos en MongoDB, ejecuta la indexación automática en Qdrant y actualiza el listado mostrando el progreso y el estado sincronizado.
3. **Given** un administrador que intenta subir un archivo con un formato no permitido, **When** selecciona el archivo, **Then** el sistema bloquea la subida y muestra un mensaje de error claro indicando los formatos aceptados.
4. **Given** un administrador que abre un documento existente en el editor del navegador, **When** modifica el contenido (con opción de previsualización) y pulsa guardar y reindexar, **Then** el sistema guarda los cambios, actualiza la fecha de modificación en MongoDB y reindexa el documento en Qdrant sin generar entradas duplicadas.
5. **Given** un administrador que pulsa eliminar sobre un documento, **When** aparece el diálogo de confirmación y confirma la acción, **Then** el sistema elimina el archivo almacenado, su registro de metadatos en MongoDB y todos sus fragmentos indexados en Qdrant, actualizando el listado.

---

### User Story 3 - Interfaz de Chat de Pruebas y Barra Lateral de Sesiones (Priority: P3)

Como administrador del sistema, quiero una vista de chat dentro del Backoffice con una barra lateral izquierda que liste mis sesiones de conversación (con opciones para crear, renombrar y eliminar sesiones) y un área principal para conversar con el asistente e inspeccionar las fuentes recuperadas, para probar el comportamiento del RAG y verificar respuestas antes de que lleguen a los jugadores.

**Why this priority**: Permite al administrador validar la calidad de las respuestas, depurar el umbral de recuperación y simular consultas de jugadores en un entorno controlado, completando el ciclo de gestión y prueba del asistente.

**Independent Test**: Se puede probar creando una nueva sesión desde la barra lateral, enviando una consulta al asistente, desplegando los fragmentos y puntuaciones recuperadas, renombrando la sesión desde el menú contextual y eliminándola posteriormente.

**Acceptance Scenarios**:

1. **Given** un administrador autenticado en la vista de chat, **When** accede a la pantalla, **Then** ve un diseño dividido con una barra lateral izquierda (fija o colapsable) que muestra el botón "Nueva sesión" y el listado ordenado de sesiones guardadas en MongoDB, junto con un área principal para la conversación.
2. **Given** el administrador en la barra lateral de sesiones, **When** pulsa "Nueva sesión", **Then** se crea una nueva sesión persistente en MongoDB, se añade al listado y queda seleccionada en el área principal lista para recibir mensajes.
3. **Given** una sesión existente en la barra lateral, **When** el administrador abre el menú contextual de tres puntos (`...`) y elige "Renombrar", **Then** puede editar el título de la sesión y el nuevo nombre queda guardado en MongoDB y visible en el listado.
4. **Given** una sesión existente en la barra lateral, **When** el administrador abre el menú contextual de tres puntos (`...`) y elige "Eliminar" y confirma, **Then** la sesión y todo su historial de mensajes se eliminan de forma permanente de MongoDB y desaparecen del listado.
5. **Given** una sesión activa en el área principal, **When** el administrador envía una consulta, **Then** la consulta atraviesa exactamente las mismas reglas de cero invención y motor de respuesta unificado en `api-agent` (Ollama configurado por `.env`, Constitución v4.0.0) que utilizan los jugadores, mostrando la respuesta formateada y permitiendo desplegar opcionalmente los fragmentos de origen y puntuaciones de relevancia recuperados para depuración.

---

### Edge Cases

- ¿Qué ocurre si el administrador intenta abandonar o cerrar el editor de documentos teniendo cambios sin guardar? El sistema debe advertirle de los cambios pendientes antes de descartarlos.
- ¿Qué ocurre si se sube un archivo con un nombre que contiene caracteres inseguros o rutas relativas (path traversal) o si ya existe un archivo con el mismo nombre? El sistema debe sanitizar el nombre del archivo; si el nombre resultante ya existe, debe rechazar la subida con un error de conflicto sin sobrescribir el documento existente.
- ¿Qué ocurre si falla la sincronización con el índice de búsqueda al subir, editar o eliminar un documento? El sistema debe reflejar un estado de error claro en el registro del documento en MongoDB e informar al administrador sin corromper los metadatos existentes.
- ¿Qué ocurre si el administrador envía una consulta en el chat de pruebas que no supera el umbral de relevancia del corpus? El asistente debe responder con el mismo mensaje fijo de ausencia de datos que reciben los jugadores, sin inventar información.
- ¿Qué ocurre si el administrador renombra una sesión con un título vacío o solo espacios? El sistema debe validar el título y rechazar cambios vacíos manteniendo el nombre anterior.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema DEBE restringir el acceso al Backoffice web y a todas las operaciones administrativas a una única cuenta de administrador cuyas credenciales de autenticación (nombre de usuario y hash seguro de contraseña, nunca en texto plano) se almacenen y verifiquen en MongoDB conectado siempre por URI.
- **FR-002**: El sistema DEBE emitir una sesión autenticada mediante cookie `HttpOnly` con expiración configurable tras validar las credenciales del administrador, y rechazar cualquier petición administrativa sin cookie de sesión válida.
- **FR-003**: La interfaz web DEBE proteger todas las rutas privadas enviando las credenciales de cookie automáticamente en cada petición, redirigiendo a la pantalla de inicio de sesión cuando no exista sesión activa o cuando una operación devuelva rechazo de autenticación por expiración o invalidez.
- **FR-004**: El sistema DEBE permitir cerrar la sesión activa del administrador de forma explícita, eliminando/invalidando la cookie de sesión en el navegador.
- **FR-005**: El sistema DEBE listar todos los documentos del manual registrados en MongoDB, mostrando como mínimo su nombre, extensión/formato, fecha de última modificación, cantidad de fragmentos y estado de sincronización con Qdrant.
- **FR-006**: El sistema DEBE permitir subir nuevos documentos en formatos `.md`, `.txt` y `.csv` con un tamaño máximo de 5 MB por archivo, validando el formato y tamaño tanto en cliente como en servidor, sanitizando el nombre del archivo, rechazando nombres duplicados con un error de conflicto, almacenándolo de forma persistente y ejecutando automáticamente su procesamiento e indexación en Qdrant y su registro en MongoDB.
- **FR-007**: El sistema DEBE permitir abrir cualquier documento existente en un editor de texto/Markdown en el navegador (con previsualización opcional y detección de cambios sin guardar), guardar las modificaciones y reindexar automáticamente su contenido sin dejar vectores duplicados.
- **FR-008**: El sistema DEBE exigir confirmación explícita mediante un diálogo modal antes de eliminar un documento, y al confirmarse debe borrar el archivo físico, su registro de metadatos en MongoDB y todos sus fragmentos asociados en Qdrant.
- **FR-009**: El sistema DEBE proporcionar una vista de chat con barra lateral izquierda colapsable/fija para gestionar sesiones de prueba administrativas en MongoDB (crear, listar ordenadas por fecha, renombrar y eliminar con su historial).
- **FR-010**: Cada elemento de sesión en la barra lateral DEBE ofrecer un menú contextual de tres puntos (`...`) con las acciones **Renombrar** y **Eliminar**.
- **FR-011**: Las consultas enviadas desde el chat del Backoffice DEBEN ejecutarse exactamente a través del mismo motor de respuesta unificado en `api-agent` (Ollama vía `.env` + Qdrant por URI + MongoDB por URI, Constitución v4.0.0) y las mismas salvaguardas de cero invención y rol uniforme de jugador que atienden a los usuarios finales.
- **FR-012**: Cada respuesta del asistente en el chat del Backoffice DEBE poder mostrar de forma opcional y desplegable los metadatos de depuración (fragmentos recuperados, fuentes y puntuaciones de relevancia).

### Key Entities

- **Cuenta de Administrador Único**: Identidad exclusiva para operar el Backoffice, definida por nombre de usuario y hash seguro de contraseña persistidos en la colección `users` de MongoDB conectada por URI.
- **Sesión de Autenticación**: Credencial temporal emitida tras un inicio de sesión válido con tiempo de expiración configurable.
- **Documento del Manual**: Archivo de conocimiento (`.md`, `.txt` o `.csv`) con identificador único, nombre, extensión, contenido textual, fecha de última modificación, estado de sincronización y conteo de fragmentos registrados en MongoDB `documents` e indexados en Qdrant por URI.
- **Sesión de Chat Administrativa**: Conversación de prueba persistida en MongoDB `sessions` con identificador único, título editable, marca de fecha/hora de creación y actualización, e historial ordenado de mensajes.
- **Mensaje de Chat**: Entrada persistida en MongoDB `messages` con emisor (administrador o asistente), contenido textual formateable, marca temporal y, en respuestas del asistente, metadatos opcionales de fuentes y puntuaciones recuperadas.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de los intentos de acceso a vistas o acciones administrativas sin sesión válida son bloqueados y redirigidos a la pantalla de inicio de sesión en menos de 1 segundo.
- **SC-002**: Un administrador puede subir un documento válido, visualizar su estado sincronizado, editarlo en el navegador y verificar su reindexación completa sin usar consola ni herramientas externas en menos de 2 minutos.
- **SC-003**: El 100% de las eliminaciones confirmadas de documentos dejan cero registros residuales tanto en el almacenamiento de archivos como en MongoDB `documents` y en Qdrant.
- **SC-004**: Un administrador puede crear, renombrar, consultar y eliminar una sesión de chat de pruebas obteniendo respuestas consistentes con el comportamiento en producción y visualizando las fuentes y puntuaciones recuperadas en el 100% de las consultas con resultados.

## Assumptions

- El sistema está pensado para un único administrador por despliegue; la gestión multiusuario o de roles diferenciados dentro del Backoffice queda fuera de alcance.
- Se elimina cualquier uso de TinyDB o archivos JSON locales: las credenciales de autenticación, el registro de documentos y las sesiones/mensajes del Backoffice residen en MongoDB conectado siempre por URI, mientras que el índice vectorial reside en Qdrant conectado siempre por URI, sin exponer datos sensibles en la documentación.
- Los documentos del manual se gestionan en formato de texto plano o estructurado ligero (`.md`, `.txt`, `.csv`); otros formatos binarios como PDF o DOCX quedan fuera de alcance en esta fase.
- El historial de sesiones del chat del Backoffice es independiente de las conversaciones de jugadores en Discord, aunque comparte el mismo motor de inferencia con `Qwen/Qwen2.5-0.5B-Instruct` y reglas de cero invención.
- Cuando se crea una nueva sesión de chat sin título explícito, se asigna un título inicial por defecto (por ejemplo, "Nueva sesión") que el administrador puede renombrar en cualquier momento.
