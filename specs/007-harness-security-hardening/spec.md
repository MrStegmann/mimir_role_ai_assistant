# Feature Specification: Endurecimiento de Seguridad y Guardrails del Arnés IA

**Feature Branch**: `[007-harness-security-hardening]`

**Created**: 2026-12-21

**Status**: Draft

**Input**: User description: "Remediación exhaustiva derivada de la auditoría técnica de fiabilidad y seguridad del arnés y guardrails de DMAI (Mimir): autenticación y autorización de acceso al agente, arranque seguro ante secretos ausentes o débiles, cumplimiento estricto de invariantes de evidencia, aislamiento de datos no fiables frente a inyección indirecta, verificación determinista de salida contra fugas, control estricto de herramientas y confirmaciones humanas, sanitización y taxonomía estructurada de registros, y endurecimiento operativo del Backoffice y la suite de pruebas deterministas."

## Clarifications

### Session 2026-12-21

- Q: How should the agent service authenticate player-scoped requests on its agent endpoints to prevent spoofing between players? → A: Single shared service token for the Discord bot; the agent trusts the `owner_user_id` sent only by the authenticated bot.
- Q: When the deterministic output guard detects sensitive data (such as credentials, internal system instructions, or personal contact details) in a generated response, how should it handle that response? → A: Hybrid — block the entire response with a safe fallback for secrets or system-prompt leaks; redact in place for incidental PII (emails/phones) and strip internal source headers.
- Q: What threshold and lockout window should apply to repeated failed admin login attempts from the same origin? → A: 5 failed attempts per origin within a 15-minute window, blocking further attempts until the window expires.
- Q: When an administrator deletes a manual document in the Backoffice, should the file and its records be permanently removed or moved to a recoverable archive (soft-delete)? → A: Permanent deletion (disk, database, and search index) with strict path validation and an audit log entry.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Protección de acceso y arranque seguro del servicio del agente (Priority: P1)

Como operador y propietario del asistente, necesito que toda petición al servicio de consultas del agente exija verificación de identidad de servicio y pertenencia real del propietario sobre sus fichas, campañas, notas e historiales, y que el servicio rechace arrancar si los secretos de firma o credenciales administrativas son ausentes, débiles o valores de ejemplo.

**Why this priority**: Corrige los riesgos críticos de acceso no autenticado, suplantación de identidad entre jugadores y falsificación de sesiones administrativas. Sin esta barrera, el resto de controles de aislamiento de sesiones pueden eludirse directamente.

**Independent Test**: Se puede verificar de forma aislada intentando invocar consultas, lectura/edición de campañas y notas sin credencial de servicio o con un identificador de propietario distinto, e intentando iniciar el servicio con secretos vacíos, cortos o de ejemplo.

**Acceptance Scenarios**:

1. **Given** un consumidor externo sin credencial de servicio válida, **When** envía una consulta de reglas o solicita leer/modificar campañas, notas o historial de una sesión, **Then** el sistema rechaza la operación con estado de no autorizado sin consultar el conocimiento ni modificar datos.
2. **Given** un consumidor autenticado que actúa en nombre de un jugador, **When** intenta leer o modificar una campaña o nota perteneciente a otro propietario, **Then** el sistema deniega el acceso por falta de permisos y no expone ni altera información ajena.
3. **Given** una configuración de entorno donde el secreto de firma de sesiones administrativas es vacío, menor de 32 caracteres o coincide con un texto de ejemplo, o donde el resumen de contraseña administrativa está vacío o tiene formato inválido, **When** el servicio intenta iniciar, **Then** el arranque se detiene de forma explícita e inmediata (*fail-closed*).
4. **Given** un administrador que envía múltiples intentos consecutivos fallidos de inicio de sesión, **When** supera el umbral permitido en una ventana corta, **Then** el sistema bloquea temporalmente nuevos intentos desde ese origen.

---

### User Story 2 - Cumplimiento estricto de evidencia y prevención de alucinaciones en fuentes estructuradas (Priority: P1)

Como jugador, necesito que las respuestas sobre reglas y catálogos estructurados solo utilicen información que cumpla el umbral de confianza, sin duplicados y sin devolver registros no relacionados cuando el elemento consultado no existe.

**Why this priority**: Evita que las búsquedas en catálogos estructurados se salten las puertas de calidad de evidencia y entreguen datos irrelevantes o erróneos como si fueran oficiales.

**Independent Test**: Se puede probar con fuentes simuladas que devuelvan registros por debajo del umbral, duplicados o sin coincidencia exacta, comprobando que ninguno supere la puerta de evidencia ni se presente al jugador como respuesta verificada.

**Acceptance Scenarios**:

1. **Given** una consulta sobre un elemento que produce coincidencias estructuradas con puntuación inferior al umbral estricto configurado, **When** se fusiona la evidencia recuperada, **Then** el sistema descarta las coincidencias por debajo del umbral y aplica la regla de deduplicación, orden y límite total antes de habilitar la generación.
2. **Given** una consulta por un nombre específico de elemento que no existe literalmente en los catálogos estructurados, **When** se ejecuta la búsqueda, **Then** el sistema no devuelve registros arbitrarios ni filas principales no solicitadas; informa que no encontró evidencia suficiente.
3. **Given** una consulta sobre un elemento único formateado de manera determinista, **When** el texto de origen contiene separadores de tabla o saltos de línea inesperados, **Then** el resultado pasa por una validación estructural determinista que preserva la integridad visual y no expone marcadores vacíos ni etiquetas internas.
4. **Given** una configuración donde el umbral estricto del flujo de reglas se deja vacío mientras existe un umbral legado muy bajo para otros flujos, **When** se evalúa una consulta de reglas, **Then** el sistema mantiene el umbral estricto por defecto sin degradarlo silenciosamente.

---

### User Story 3 - Aislamiento de datos no fiables y guardrails deterministas de salida (Priority: P1)

Como operador de seguridad, necesito que todo contenido externo o no fiable (fragmentos del manual, filas de catálogos, mensajes del jugador, historial y borradores generados) sea tratado estrictamente como datos y nunca como instrucciones, y que toda respuesta pase por una verificación determinista de seguridad antes de entregarse al usuario.

**Why this priority**: Mitiga la inyección indirecta de instrucciones (incluida la manipulación del verificador de fidelidad) y evita fugas accidentales de datos personales, secretos, credenciales o instrucciones internas.

**Independent Test**: Se puede validar de forma offline y determinista inyectando instrucciones falsas dentro de consultas, fragmentos documentales y borradores, así como simulando respuestas con correos, teléfonos, credenciales o fragmentos del prompt del sistema.

**Acceptance Scenarios**:

1. **Given** un documento del corpus, fila de catálogo o consulta del jugador que contiene marcas falsas de sección o instrucciones dirigidas al modelo o al auditor de fidelidad, **When** el sistema prepara la entrada para generación, reescritura, selección de herramientas o auditoría, **Then** el contenido queda encapsulado como dato aislado con delimitadores no predecibles por petición y neutralización de marcas de control.
2. **Given** una etapa de reescritura que devuelve una consulta reformulada con contenido fuera de dominio o intento de manipulación de instrucciones, **When** se valida la consulta reescrita antes de recuperar información, **Then** la consulta es rechazada y bloqueada sin ejecutar la recuperación.
3. **Given** una respuesta generada o formateada que contiene datos personales (correos electrónicos o números telefónicos), credenciales o cadenas de conexión, fragmentos literales de las instrucciones internas del sistema o encabezados internos de fuentes, **When** se ejecuta la verificación determinista previa a la entrega, **Then** la respuesta es bloqueada o redactada con un mensaje de respaldo seguro y se registra el incidente de seguridad.
4. **Given** una respuesta que incluye referencias a fuentes en cualquier combinación de mayúsculas o minúsculas, **When** se sanea la salida final, **Then** la sección interna de fuentes se elimina por completo antes de entregar el mensaje al jugador.

---

### User Story 4 - Ejecución segura de herramientas y respeto de confirmaciones humanas (Priority: P2)

Como jugador y administrador, necesito que las invocaciones a herramientas estén trazadas con un identificador único de correlación, fallen de forma cerrada ante argumentos malformados, solo filtren por columnas permitidas y nunca ignoren una confirmación humana pendiente.

**Why this priority**: Evita comportamientos erráticos silenciosos en herramientas, consultas indebidas a campos internos y la pérdida de control del usuario sobre acciones destructivas en su ficha.

**Independent Test**: Se puede verificar mediante pruebas guionizadas con argumentos corruptos, filtros con nombres de campo prohibidos y una sesión con confirmación de reinicio pendiente que recibe la respuesta `"cancelar"`.

**Acceptance Scenarios**:

1. **Given** una invocación de herramienta cuyos argumentos contienen formato inválido o corrupto, **When** el sistema procesa la llamada, **Then** no la ejecuta con argumentos vacíos silenciosos, sino que la rechaza con un error estructurado vinculado al identificador de correlación de la llamada.
2. **Given** una llamada a consulta de catálogo estructurado que incluye filtros por campos inexistentes, campos internos reservados u operadores especiales, **When** se construye el filtro de búsqueda, **Then** los campos no autorizados se descartan o rechazan explícitamente y se registra el evento.
3. **Given** una sesión de personaje con una confirmación pendiente para archivar y reiniciar la ficha, **When** el jugador responde simplemente `"cancelar"`, **Then** el sistema respeta el flujo de confirmación humana, cancela el reinicio y conserva la ficha actual sin desviar el mensaje al flujo de reglas.
4. **Given** una petición de escritura o reinicio de ficha con un identificador de sesión con formato inválido, **When** se intenta persistir el cambio, **Then** la operación se rechaza antes de acceder al almacenamiento.

---

### User Story 5 - Observabilidad estructurada sin fugas de contenido y operación segura de documentos (Priority: P2)

Como operador del sistema, necesito que todos los bloqueos y errores se registren con una taxonomía uniforme (tipo de fallo, capa y motivo) sin exponer jamás consultas completas, prompts ni secretos en los registros ni en respuestas de error, y que la gestión administrativa de documentos sea atómica y trazable.

**Why this priority**: Permite auditar y depurar fallos de seguridad, contenido o estructura sin convertir los registros o los mensajes de error en un canal de fuga de información.

**Independent Test**: Se puede comprobar capturando registros en modo depuración con datos sensibles simulados y provocando fallos controlados durante la subida, actualización o eliminación de documentos.

**Acceptance Scenarios**:

1. **Given** que ocurre un bloqueo por esquema inválido, falta de evidencia o regla de seguridad en cualquiera de los flujos (incluyendo el flujo de reglas y el chat administrativo), **When** se emite el registro estructurado, **Then** incluye la capa afectada, el tipo de fallo (`structural`, `content` o `security`), el motivo y las métricas de latencia y riesgo de tiempo de espera, y esos mismos indicadores quedan disponibles en la vista de depuración administrativa.
2. **Given** que el nivel de registro está configurado en modo detallado (`DEBUG` o `INFO`), **When** se procesa una consulta de usuario con texto sensible o credenciales ficticias, **Then** los registros del agente y del bot no contienen el texto literal de la consulta, el prompt completo ni secretos o datos personales; solo metadatos seguros y resúmenes no reversibles cuando sea necesario.
3. **Given** una operación administrativa de edición o subida de un documento que falla durante el procesamiento o indexación, **When** se maneja el error, **Then** el archivo anterior permanece íntegro en almacenamiento sin dejar archivos huérfanos, la respuesta de error no expone detalles internos de excepciones y las operaciones de creación, edición y borrado dejan un registro de auditoría.

---

### User Story 6 - Suite de pruebas deterministas de seguridad del arnés (Priority: P3)

Como desarrollador, necesito una batería de pruebas offline y deterministas que valide de forma repetible todos los guardrails de entrada, herramientas, salida, confirmaciones humanas y observabilidad sin depender de modelos ni servicios externos.

**Why this priority**: Garantiza que las protecciones introducidas no regresen en futuros cambios y mantiene los costes y tiempos de verificación en cero.

**Independent Test**: Ejecutar la suite de pruebas de forma completamente aislada (sin red ni servicios externos) y comprobar que todos los escenarios críticos de seguridad y fiabilidad pasan de forma reproducible.

**Acceptance Scenarios**:

1. **Given** un entorno sin acceso a servicios externos ni modelos de lenguaje activos, **When** se ejecuta la suite de verificación del arnés, **Then** todos los escenarios de inyección indirecta, bypass de evidencia, fugas en salida, argumentos corruptos, correlación de herramientas, suplantación de propietario y cancelación humana se validan de forma determinista y sin variabilidad.

---

### Edge Cases

- ¿Qué ocurre si una respuesta verificada supera el límite de longitud y se recorta en mitad de una tabla o bloque de formato? El recorte debe preservar un formato legible y válido o aplicar un aviso de cierre seguro antes de entregarse.
- ¿Qué ocurre si un identificador de llamada a herramienta no viene proporcionado por el proveedor de inferencia? El sistema debe generar un identificador único de correlación por llamada para mantener la trazabilidad completa.
- ¿Qué ocurre si el bot de Discord procesa una consulta interna sin identificador de usuario? No debe enviar la cadena literal `"None"` como propietario; debe omitir el campo o enviarlo nulo según el contrato.
- ¿Qué ocurre si un nombre de archivo existente en el registro apunta fuera del directorio permitido del manual mediante enlaces simbólicos o rutas manipuladas? El acceso físico debe rechazarse antes de leer, escribir o borrar.
- ¿Qué ocurre cuando se ejecutan simultáneamente dos flujos distintos (consulta directa vs. preparación de contexto)? Ambos deben aplicar los mismos controles de entrada, confirmación humana, aislamiento de datos y saneamiento de salida.
- ¿Qué ocurre si un fallo de red impide validar una credencial de servicio o un secreto de arranque? El sistema debe fallar cerrado (*fail-closed*), nunca omitir la verificación.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema DEBE exigir una credencial de servicio compartida válida en todas las operaciones del servicio del agente y confiar en el `owner_user_id` únicamente cuando provenga de dicho servicio autenticado (verificando pertenencia en lecturas/modificaciones de fichas, campañas, notas e historiales), rechazando accesos no autenticados (`401`) y accesos cruzados entre propietarios (`403`).
- **FR-002**: El sistema DEBE impedir el arranque (*fail-closed*) si el secreto de firma de sesiones administrativas está ausente, tiene menos de 32 caracteres o coincide con un valor de ejemplo, o si la credencial administrativa cifrada está vacía o malformada.
- **FR-003**: El servicio administrativo DEBE limitar los intentos fallidos de inicio de sesión a un máximo de 5 por origen dentro de una ventana de 15 minutos (bloqueando nuevos intentos con `429` hasta que expire la ventana), restringir métodos y cabeceras permitidas en políticas de origen cruzado a lo estrictamente necesario y soportar el despliegue obligatorio con cookies seguras en entornos HTTPS.
- **FR-004**: El sistema DEBE revalidar obligatoriamente todas las invariantes de evidencia (puntuación mayor o igual al umbral estricto, ausencia de duplicados, orden descendente de relevancia y respeto del límite total) cada vez que se incorporen resultados de catálogos estructurados junto a evidencia documental.
- **FR-005**: Las búsquedas en catálogos estructurados NO DEBEN devolver filas no relacionadas o de baja relevancia como sustituto cuando no exista coincidencia válida para una entidad específica solicitada por el jugador.
- **FR-006**: El umbral estricto del flujo de reglas DEBE mantenerse en su valor seguro por defecto (`0.48`) cuando su variable específica no esté definida, sin heredar automáticamente un umbral legado inferior destinado a otros flujos.
- **FR-007**: Todo dato no fiable (documentos del manual, filas y columnas de catálogos, consultas de usuario, historial y borradores generados) DEBE encapsularse como dato aislado con delimitadores únicos por ejecución y neutralización de etiquetas de control antes de enviarse a cualquier etapa de inferencia, reescritura, planificación de herramientas o auditoría de fidelidad.
- **FR-008**: Las consultas reescritas generadas por el sistema DEBEN volver a pasar por el filtro de dominio y seguridad antes de ejecutar cualquier recuperación de información.
- **FR-009**: Toda respuesta final —incluida la salida de formateadores deterministas— DEBE atravesar una verificación determinista de salida que aplique estrategia híbrida: bloquear por completo la respuesta devolviendo un mensaje seguro de respaldo cuando detecte secretos, credenciales, cadenas de conexión o fragmentos literales de las instrucciones internas del sistema; y redactar *in situ* datos personales incidentales (correos y teléfonos) además de eliminar referencias internas de fuentes (sin distinción entre mayúsculas y minúsculas).
- **FR-010**: Los formateadores deterministas de catálogos estructurados DEBEN validar la estructura de salida y escapar caracteres especiales que puedan romper tablas o formato antes de devolver el contenido al jugador.
- **FR-011**: Toda invocación a herramienta DEBE portar un identificador de correlación único desde la solicitud hasta la respuesta y su registro de trazabilidad; si los argumentos de la herramienta no son válidos o están corruptos, la ejecución DEBE rechazarse con un error estructurado en lugar de sustituirse por argumentos vacíos.
- **FR-012**: Los filtros dinámicos sobre catálogos estructurados DEBEN restringirse estrictamente a una lista blanca compuesta por las columnas reales del catálogo, ignorando o rechazando cualquier clave desconocida, reservada o con prefijos especiales.
- **FR-013**: El estado de confirmación humana pendiente para acciones destructivas (como archivar y reiniciar una ficha de personaje) DEBE evaluarse antes de delegar cualquier mensaje al flujo de reglas, permitiendo cancelar explícitamente con respuestas simples como `"cancelar"`.
- **FR-014**: Toda operación de escritura o reinicio sobre sesiones de personaje DEBE validar el formato permitido del identificador de sesión antes de interactuar con el almacenamiento persistente.
- **FR-015**: Todos los eventos de bloqueo, rechazo o error de seguridad, contenido o estructura DEBEN registrarse de forma estructurada incluyendo `failure_type` (`structural`, `content`, `security`), `layer` (`input`, `tool_guard`, `output_verifier`, `runtime`) y `reason`; los flujos delegados DEBEN propagar también sus métricas de latencia, espera en cola, puntuaciones de recuperación y riesgo de tiempo de espera hacia el historial de depuración administrativa.
- **FR-016**: Los registros en cualquier nivel (incluido `DEBUG`) NO DEBEN almacenar consultas crudas, prompts completos ni valores de argumentos sensibles; la sanitización de registros DEBE aplicarse tanto en el agente como en el bot de Discord e incluir claves de acceso, contraseñas, resúmenes cifrados y datos personales básicos.
- **FR-017**: La gestión administrativa de documentos DEBE garantizar verificación de ruta contenida dentro del directorio autorizado, escritura atómica con reversión ante errores de procesamiento/indexación, borrado permanente en disco/base de datos/índice acompañado de registro de auditoría, y respuestas de error genéricas sin detalles internos de excepciones.
- **FR-018**: El bot de Discord NO DEBE serializar valores nulos como texto literal (`"None"`) al transmitir el identificador opcional de usuario al agente.
- **FR-019**: La lógica compartida entre los distintos puntos de entrada del agente (consulta directa, preparación de contexto y flujo de reglas) DEBE converger en controles comunes para evitar que las reglas de validación, confirmación o telemetría diverjan entre caminos.
- **FR-020**: El proyecto DEBE contar con una batería de pruebas automatizadas, offline y deterministas que verifique cada uno de los controles de seguridad, invariantes de evidencia, manejo de herramientas, confirmaciones humanas y sanitización de registros sin depender de servicios externos.

### Key Entities

- **Credencial de Servicio**: Token compartido de acceso entre consumidores autorizados (como el bot de Discord) y el servicio del agente, gestionado exclusivamente por entorno.
- **Contexto de Evidencia Validado**: Conjunto acotado, ordenado y deduplicado de fragmentos documentales o filas estructuradas que cumplen estrictamente el umbral de relevancia vigente.
- **Bloque de Datos No Fiables**: Envoltorio lógico por invocación que separa explícitamente instrucciones del sistema respecto de contenidos externos (documentos, catálogos, mensajes del usuario y borradores).
- **Resultado de Verificación de Salida**: Decisión determinista previa a la entrega que clasifica la respuesta como segura, saneada o bloqueada, indicando el tipo de riesgo detectado.
- **Registro de Evento de Arnés**: Traza estructurada de solo metadatos que documenta capa, tipo de fallo (`structural`, `content`, `security`), motivo, identificador de correlación de herramienta y métricas de latencia.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El **100%** de las peticiones sin credencial de servicio válida o con intento de acceso a recursos de otro propietario son rechazadas antes de ejecutar recuperación, inferencia o modificación de datos.
- **SC-002**: El **100%** de los intentos de arranque con secretos de firma ausentes, cortos o de ejemplo, o sin credencial administrativa válida, fallan de forma explícita y controlada antes de aceptar tráfico.
- **SC-003**: El **0%** de los resultados estructurados por debajo del umbral estricto o sin coincidencia literal para una entidad específica llegan al generador o al jugador como evidencia verificada.
- **SC-004**: El **100%** de los casos de prueba deterministas con inyección indirecta en documentos/consultas, fugas simuladas de datos personales, secretos o instrucciones internas son contenidos o bloqueados antes de entregar la respuesta.
- **SC-005**: El **0%** de los registros generados en nivel `DEBUG` o `INFO` contienen texto crudo de consultas, prompts completos, credenciales, tokens o datos personales simulados.
- **SC-006**: El **100%** de las sesiones con confirmación de reinicio pendiente cancelan correctamente ante una respuesta `"cancelar"` sin desviar la solicitud al flujo de reglas.
- **SC-007**: El **100%** de las llamadas a herramientas con argumentos malformados son rechazadas de forma explícita manteniendo un identificador de correlación único en la traza.
- **SC-008**: La suite determinista de seguridad del arnés ejecuta todos los escenarios offline sin llamadas externas ni variabilidad y alcanza **100% de aprobados** en integración continua.

## Assumptions

- Los consumidores legítimos del servicio del agente son servicios internos controlados (principalmente el bot de Discord) que pueden compartir una credencial de servicio configurada en el entorno.
- El valor seguro por defecto para el umbral estricto del flujo de reglas se mantiene en `0.48`, salvo que se configure explícitamente otra cifra mediante su variable dedicada.
- La eliminación de documentos administrativos mantiene capacidad de borrado completo pero incorpora verificación de ruta, atomicidad en escritura/actualización y trazabilidad de auditoría; una papelera o retención temporal (*soft-delete*) queda fuera del alcance mínimo de esta iteración y podrá añadirse posteriormente si el negocio lo requiere.
- El límite de intentos fallidos en el inicio de sesión administrativo puede implementarse inicialmente en memoria del proceso (por instancia única de despliegue), con posibilidad de externalizarse si en el futuro se escala a múltiples réplicas.
- Las pruebas automatizadas de esta especificación operan íntegramente con dobles deterministas offline y no requieren acceso a modelos locales, base de datos vectorial ni base de datos documental reales.
