# Feature Specification: Desambiguación Interactiva de Consultas (Reglas vs. Hechizos y Habilidades)

**Feature Branch**: `008-intent-disambiguation-hitl`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "El objetivo es, ante una ambigüedad, en lugar de que el modelo decida cuál es la respuesta más correcta tratando de adivinar la intención, le pregunte al usuario si lo que está es consultando las reglas o sobre un hechizo. La funcionalidad es crear un nodo intermedio que interrumpa el flujo para preguntar al usuario siempre que exista una ambigüedad o posible respuesta que pueda ir por hechizos/habilidades o por reglas del manual, con lo que pregunta al usuario qué es lo que quiere consultar y según la respuesta entonces realice la búsqueda correcta. Flujo esperado: Usuario envia el mensaje 'explicame el karma' -> modelo detecta que hay respuestas en regla y hechizos y detiene el flujo para clarificar preguntando al usuario '¿Qué buscas exactamente? ¿La mecánica de Karma de los usuarios de Chi o el hechizo Toque de Karma?' -> A) El usuario responde 'Sobre la mecánica' -> El modelo infiere y resuelve para buscar en la base de datos vectorial | B) El usuario responde 'El hechizo' -> El modelo infiere y resuelve para buscar el hechizo. Esto debería sustituir la toma de decisión autónoma y entregar resultados predictivos por búsqueda determinista sobre intención con preguntas human-in-the-loop"

## Clarifications

### Session 2026-12-22

- Q: ¿La interrupción para pedir aclaración debe activarse únicamente cuando haya ambigüedad entre reglas del manual y hechizos/habilidades, o también cuando una consulta coincida con varios hechizos o habilidades distintos? → A: Solo cuando existan coincidencias simultáneas entre reglas del manual y hechizos/habilidades (ambigüedad entre fuentes).
- Q: ¿Cómo debe responder el usuario a la pregunta de aclaración en el chat? → A: Solo mediante respuesta de texto libre en el siguiente mensaje (ej. *"Sobre la mecánica"* o *"El hechizo"*), manteniendo uniformidad entre Discord y Backoffice.
- Q: Cuando un término coincida con reglas del manual y varios hechizos o habilidades al mismo tiempo, ¿cuántas opciones concretas debe enumerar como máximo la pregunta de aclaración? → A: Máximo 5 opciones concretas en total (la opción de reglas del manual más hasta 4 hechizos/habilidades más relevantes, indicando si hay más).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Interrupción ante Ambigüedad entre Reglas y Hechizos/Habilidades (Priority: P1)

Como jugador que consulta al asistente sobre un concepto del juego, quiero que cuando mi pregunta pueda referirse tanto a una regla o mecánica del manual como a un hechizo o habilidad, el asistente detenga el flujo y me pregunte claramente a cuál de las dos opciones me refiero, en lugar de intentar adivinar y darme una respuesta equivocada o mezclada.

**Why this priority**: Es el núcleo de la funcionalidad. Eliminar las suposiciones autónomas evita entregar información incorrecta o irrelevante y garantiza que el usuario mantenga el control sobre qué fuente desea consultar.

**Independent Test**: Se puede probar enviando una consulta ambigua conocida (por ejemplo, *"explícame el karma"*) cuando existen coincidencias tanto en las reglas del manual como en los hechizos o habilidades, y verificando que el asistente NO devuelve todavía la explicación final, sino una pregunta clara de aclaración que nombra explícitamente las opciones concretas encontradas en ambas fuentes.

**Acceptance Scenarios**:

1. **Given** que existe información relevante tanto en las reglas/mecánicas del manual como en los hechizos o habilidades para un término (por ejemplo, la mecánica de *Karma* y el hechizo *Toque de Karma*), **When** el usuario envía una consulta ambigua como *"explícame el karma"*, **Then** el sistema interrumpe el flujo de respuesta, guarda el estado de aclaración pendiente para esa sesión y responde con una pregunta directa en español natural que enumera las opciones concretas detectadas (por ejemplo: *"¿Qué buscas exactamente? ¿La mecánica de Karma de los usuarios de Chi o el hechizo Toque de Karma?"*).
2. **Given** que una consulta coincide con múltiples conceptos ambiguos entre reglas del manual y más de un hechizo o habilidad, **When** el sistema detiene el flujo para pedir aclaración, **Then** presenta de forma clara y concisa la distinción entre la categoría de reglas/mecánicas y los hechizos/habilidades candidatos para que el usuario pueda elegir sin esfuerzo.
3. **Given** que el sistema ha interrumpido el flujo por ambigüedad, **When** el usuario recibe la pregunta de aclaración, **Then** la respuesta no contiene reglas ni estadísticas adelantadas ni mezcladas de ninguna de las opciones en disputa.

---

### User Story 2 - Resolución Determinista de la Intención tras la Aclaración (Priority: P1)

Como jugador que acaba de responder a una pregunta de aclaración del asistente, quiero que el asistente interprete mi elección, recupere la consulta original pendiente y ejecute de forma determinista la búsqueda exclusivamente en la fuente que elegí (reglas del manual o catálogo de hechizos/habilidades), entregándome la respuesta esperada sin volver a preguntar.

**Why this priority**: Completa el ciclo interactivo con el usuario. Sin la resolución determinista y la reanudación de la consulta original, la pregunta de aclaración no aportaría valor real.

**Independent Test**: Partiendo de una aclaración pendiente generada por *"explícame el karma"*, se puede probar en dos ejecuciones independientes: (A) respondiendo *"Sobre la mecánica"* y comprobando que se consulta únicamente la fuente de reglas del manual y se devuelve la explicación de la mecánica de Karma; (B) respondiendo *"El hechizo"* y comprobando que se consulta únicamente la fuente de hechizos y se devuelve la ficha del hechizo Toque de Karma.

**Acceptance Scenarios**:

1. **Given** una aclaración pendiente en la sesión del usuario por la consulta *"explícame el karma"*, **When** el usuario responde indicando la opción de reglas o mecánica (por ejemplo, *"Sobre la mecánica"*, *"las reglas"*, *"el manual"* o *"la primera"*), **Then** el sistema resuelve la intención hacia las reglas del manual, limpia el estado de aclaración pendiente, ejecuta la búsqueda exclusivamente en la fuente de reglas/mecánicas usando la consulta original y entrega la respuesta correspondiente.
2. **Given** una aclaración pendiente en la sesión del usuario por la consulta *"explícame el karma"*, **When** el usuario responde indicando la opción de hechizo o habilidad (por ejemplo, *"El hechizo"*, *"la habilidad"*, *"Toque de Karma"* o *"la segunda"*), **Then** el sistema resuelve la intención hacia los hechizos/habilidades, limpia el estado de aclaración pendiente, ejecuta la búsqueda exclusivamente en el catálogo de hechizos/habilidades para la opción seleccionada y entrega la respuesta en su formato oficial correspondiente.
3. **Given** que la aclaración pendiente ya fue resuelta y entregada al usuario, **When** el usuario envía un nuevo mensaje en el siguiente turno, **Then** el flujo se evalúa desde cero sin arrastrar la aclaración anterior.

---

### User Story 3 - Ejecución Directa sin Interrupción en Consultas Inequívocas (Priority: P2)

Como jugador que realiza una pregunta clara y específica que solo aplica a una fuente (por ejemplo, preguntar explícitamente *"¿cómo funciona el hechizo Toque de Karma?"* o *"¿cuáles son las reglas de iniciativa?"*), quiero recibir la respuesta directamente sin que el asistente me haga preguntas innecesarias de aclaración.

**Why this priority**: Mantener la fluidez en consultas no ambiguas evita fricción y asegura que la interrupción ocurra únicamente cuando existe una ambigüedad real entre fuentes.

**Independent Test**: Se puede probar enviando consultas explícitas que apunten de forma inequívoca solo a un hechizo/habilidad, solo a una regla del manual, o a un tema sin coincidencias en ninguna fuente, y verificando que el asistente responde directamente sin pausar ni pedir aclaración.

**Acceptance Scenarios**:

1. **Given** que el usuario formula una consulta explícitamente acotada a un hechizo o habilidad (por ejemplo, *"muéstrame el hechizo Toque de Karma"*), **When** el sistema evalúa la ambigüedad, **Then** determina que la intención no es ambigua y ejecuta directamente la búsqueda en el catálogo de hechizos/habilidades sin interrumpir al usuario.
2. **Given** que el usuario formula una consulta que solo tiene coincidencias relevantes en las reglas del manual y ninguna en hechizos/habilidades, **When** el sistema evalúa la ambigüedad, **Then** responde directamente consultando las reglas del manual sin pedir aclaración.
3. **Given** que el usuario formula una consulta para la cual no existe información en ninguna de las dos fuentes, **When** el sistema evalúa la ambigüedad, **Then** NO formula ninguna pregunta de aclaración y responde directamente con el aviso habitual de información no encontrada.

---

### User Story 4 - Aislamiento de Sesión y Manejo de Respuestas Inesperadas (Priority: P2)

Como jugador que conversa en sesiones simultáneas o que puede cambiar de opinión en mitad de una aclaración, quiero que mi pregunta de aclaración pendiente sea privada de mi conversación y que, si decido preguntar sobre otro tema distinto o doy una respuesta poco clara, el asistente gestione la situación de forma coherente y predecible.

**Why this priority**: Evita bloqueos conversacionales, contaminación entre usuarios o hilos distintos y frustración cuando el usuario no contesta exactamente con una frase esperada.

**Independent Test**: Se puede probar: (1) manteniendo una aclaración pendiente en una sesión A y comprobando que una sesión B no se ve afectada; (2) respondiendo a una aclaración pendiente con una pregunta nueva y completamente distinta; y (3) respondiendo con una frase ambigua que no permita elegir ninguna de las opciones presentadas.

**Acceptance Scenarios**:

1. **Given** que el usuario A tiene una aclaración pendiente en su conversación, **When** el usuario B (o el mismo usuario en otro hilo o conversación distinta) envía un mensaje, **Then** el estado de aclaración pendiente del usuario A no afecta ni interfiere con la consulta del usuario B.
2. **Given** una aclaración pendiente en la sesión del usuario, **When** el usuario ignora la pregunta y envía una nueva consulta claramente distinta (por ejemplo, *"¿cómo se calcula el daño por caída?"*), **Then** el sistema descarta la aclaración anterior y procesa la nueva consulta desde el inicio (incluida su propia evaluación de ambigüedad si corresponde).
3. **Given** una aclaración pendiente en la sesión del usuario, **When** el usuario responde de forma vaga o contradictoria sin permitir identificar una opción (por ejemplo, *"sí"* o *"no sé, tú dime"*), **Then** el sistema no adivina una respuesta por su cuenta: vuelve a presentar las opciones de forma breve una vez, y si persiste la indeterminación tras el reintento, cancela la aclaración pendiente e invita al usuario a reformular su consulta especificando si busca una regla o un hechizo/habilidad.

### Edge Cases

- **El usuario responde *"ambas"* o pide ver las dos opciones**: El sistema reconoce la intención explícita de consultar ambas fuentes y entrega de forma ordenada y separada tanto la explicación de la regla/mecánica del manual como la información del hechizo/habilidad correspondiente, sin mezclar los datos de una con los de la otra.
- **El usuario cancela la aclaración**: Si el usuario responde indicando que ya no desea consultar nada (por ejemplo, *"déjalo"*, *"cancelar"* o *"nada"*), el sistema limpia el estado pendiente y confirma brevemente que ha cancelado la consulta.
- **Mismo término en una regla y en múltiples hechizos/habilidades**: Si hay una regla del manual y varios hechizos relacionados con el mismo término, la pregunta de aclaración enumera como máximo 5 opciones concretas en total (la opción de reglas del manual más hasta 4 hechizos/habilidades más relevantes), indicando brevemente si existen coincidencias adicionales.
- **Respuestas coloquiales o con faltas de ortografía**: El sistema interpreta variaciones naturales de la respuesta del usuario (por ejemplo, *"la regla"*, *"mecanica"*, *"hechizo"*, *"el 1"*, *"el 2"*, o mencionar directamente el nombre del hechizo propuesto).
- **Indisponibilidad de una de las fuentes durante la detección**: Si al evaluar una consulta falla temporalmente una de las fuentes de conocimiento, el sistema no finge ausencia de ambigüedad ni inventa opciones; comunica el fallo temporal de forma diferenciada para que el usuario pueda reintentar más tarde.
- **Consultas fuera de dominio o saludos**: Las peticiones ajenas al juego, saludos o comandos de ayuda no activan el paso de desambiguación; siguen su flujo habitual de respuesta o rechazo.
- **Expiración de la sesión o reinicio del contexto**: Si una sesión expira o se reinicia mientras había una aclaración pendiente, el estado pendiente se descarta y el siguiente mensaje del usuario se trata como una consulta nueva.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema DEBE evaluar, antes de generar una respuesta final a una consulta del juego, si la petición presenta ambigüedad entre el contenido de reglas/mecánicas del manual y el contenido de hechizos/habilidades.
- **FR-002**: El sistema DEBE sustituir la selección autónoma de intención por una interrupción explícita al usuario siempre que detecte coincidencias relevantes simultáneamente en reglas/mecánicas del manual y en hechizos/habilidades sin que la consulta original haya especificado de forma inequívoca cuál desea consultar.
- **FR-003**: Al interrumpir el flujo por ambigüedad, el sistema DEBE formular una pregunta clara, breve y en español natural como mensaje de texto conversacional que identifique explícitamente hasta 5 opciones concretas en total (la opción de reglas/mecánicas del manual más hasta 4 hechizos o habilidades candidatos, indicando si hay coincidencias adicionales), esperando la respuesta de texto libre del usuario en el siguiente turno.
- **FR-004**: El sistema DEBE evitar incluir en la pregunta de aclaración detalles, cifras, efectos o respuestas adelantadas de cualquiera de las opciones candidatas hasta que el usuario confirme su intención.
- **FR-005**: El sistema DEBE persistir el estado de aclaración pendiente de forma aislada por sesión de usuario/conversación, conservando al menos la consulta original, las opciones ofrecidas, el destino correspondiente a cada opción y el contador de reintentos de aclaración.
- **FR-006**: Cuando exista una aclaración pendiente en la sesión y el usuario envíe un mensaje, el sistema DEBE evaluar primero si ese mensaje responde a la aclaración pendiente antes de tratarlo como una consulta nueva.
- **FR-007**: Una vez que la respuesta del usuario identifique de forma inequívoca la intención elegida (reglas/mecánicas o hechizo/habilidad), el sistema DEBE ejecutar de manera determinista la búsqueda exclusivamente en la fuente correspondiente utilizando la consulta original y la opción seleccionada, sin repetir el paso de desambiguación.
- **FR-008**: Si el usuario responde pidiendo explícitamente ambas opciones, el sistema DEBE recuperar y presentar de forma diferenciada tanto la información de reglas/mecánicas como la de los hechizos/habilidades ofrecidos.
- **FR-009**: El sistema NO DEBE interrumpir el flujo con una pregunta de aclaración cuando la consulta sea explícita sobre una única fuente, cuando solo existan coincidencias en una de las dos fuentes (incluso si hay varios hechizos/habilidades o varias reglas dentro de esa misma fuente sin conflicto con la otra), cuando no existan coincidencias en ninguna, o cuando la petición sea un saludo, ayuda o esté fuera de dominio.
- **FR-010**: Si la respuesta del usuario a una aclaración pendiente no permite determinar la elección (por ejemplo, una afirmación genérica), el sistema DEBE abstenerse de adivinar y volver a mostrar las opciones una sola vez; si tras el reintento sigue sin resolverse, DEBE limpiar el estado pendiente y pedir al usuario que reformule la consulta.
- **FR-011**: Si el usuario responde a una aclaración pendiente con un tema nuevo y no relacionado o pide cancelar, el sistema DEBE descartar el estado de aclaración pendiente y atender la nueva consulta o confirmar la cancelación.
- **FR-012**: Una vez resuelta, cancelada o descartada una aclaración pendiente, el sistema DEBE eliminar dicho estado de la sesión para que no afecte a los turnos posteriores.

### Key Entities

- **Consulta Pendiente de Aclaración**: Estado temporal asociado a una única sesión de conversación que representa una pregunta interrumpida en espera de confirmación del usuario. Contiene la consulta original, la lista de opciones presentadas, la intención/fuente vinculada a cada opción y el número de intentos de aclaración realizados.
- **Opción de Desambiguación**: Cada una de las alternativas ofrecidas al usuario durante la interrupción, caracterizada por su etiqueta descriptiva (por ejemplo, *"La mecánica de Karma de los usuarios de Chi"* o *"El hechizo Toque de Karma"*), su categoría de destino (reglas del manual vs. hechizo/habilidad) y el término o referencia de búsqueda específico asociado.
- **Decisión de Intención Resuelta**: Resultado determinista tras la respuesta del usuario que indica la ruta exacta de búsqueda a ejecutar: solo reglas/mecánicas, solo hechizo/habilidad (con la referencia elegida), ambas fuentes separadas, cancelación o nueva consulta.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: En el 100% de las consultas de prueba ambiguas con coincidencias reales tanto en reglas del manual como en hechizos/habilidades (como *"explícame el karma"*), el sistema interrumpe el flujo y solicita aclaración en lugar de elegir una fuente de forma autónoma.
- **SC-002**: Al menos el 95% de las respuestas claras del usuario a una aclaración pendiente (indicando la mecánica, el hechizo, el nombre exacto de la opción o su posición) se resuelven en el primer turno de respuesta hacia la fuente correcta de manera determinista.
- **SC-003**: En el 100% de las consultas de prueba inequívocas (que especifican la fuente o solo tienen coincidencias en una), el usuario recibe la respuesta directamente sin sufrir interrupciones innecesarias.
- **SC-004**: Cero (0%) fugas de estado de aclaración pendiente entre usuarios, canales o hilos distintos en pruebas concurrentes.
- **SC-005**: Cero (0%) respuestas adelantadas o mezcladas entre reglas y hechizos durante el turno en que se emite la pregunta de aclaración, y el usuario puede completar el flujo completo (consulta → aclaración → respuesta final) en exactamente 2 turnos de usuario en el caso feliz.

## Assumptions

- Las dos fuentes principales entre las que existe ambigüedad para esta funcionalidad son: (1) las reglas, mecánicas y lore del manual, y (2) el catálogo de hechizos y habilidades.
- El mecanismo de interrupción y reanudación se aplica a todas las conversaciones activas del asistente (tanto desde Discord como desde el entorno de pruebas del Backoffice) usando el mismo aislamiento de sesión existente y exclusivamente mediante mensajes de texto libre (los botones o selectores visuales quedan fuera de alcance para esta versión).
- La aclaración pendiente se mantiene activa en la misma sesión hasta que el usuario responda, cambie de tema, cancele o la sesión expire según la política de expiración vigente del sistema.
- En el caso de respuestas ambiguas o indecisas del usuario, se realiza un máximo de un (1) reintento de aclaración antes de descartar el estado pendiente para evitar bucles infinitos.
- Cuando se ofrece un listado de opciones ambiguas en la pregunta de aclaración, se muestran como máximo 5 opciones concretas (reglas del manual + hasta 4 hechizos/habilidades más relevantes) para mantener la pregunta breve, legible y cómoda en un entorno de chat.
- El tono de la pregunta de aclaración sigue el estilo natural, cercano y colaborativo en español del asistente.
- Las búsquedas finales ejecutadas tras resolver la intención reutilizan los formatos de respuesta vigentes (explicación fiel al manual para reglas y formato oficial para hechizos/habilidades).
