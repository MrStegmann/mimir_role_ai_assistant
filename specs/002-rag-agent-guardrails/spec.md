# Feature Specification: Agente Conversacional con Guardrails Anti-Alucinación y Creación Guiada de Personajes

**Feature Branch**: `002-rag-agent-guardrails`

**Created**: 2026-11-27

**Status**: Draft

**Input**: User description: "Keep the files in `docs/scrum/sprint-2/TODO` as the context to create the specify."

## Clarifications

### Session 2026-11-27

- Q: How should the service handle multiple concurrent user queries that require local LLM text generation while keeping health checks non-blocking? → A: Serialize LLM generation through an async queue/lock in a worker thread, keeping non-LLM routes and cutoffs concurrent.
- Q: If the external session and character database (MongoDB) is temporarily unavailable, how should the agent handle incoming user queries? → A: Degrade gracefully by answering rules queries statelessly without saving history/character state and notifying the user that persistence is unavailable.
- Q: Should guided character creation allow the player to fill or revisit character sections in any order, or enforce a strict step-by-step sequence? → A: Flexible non-linear flow allowing updates to any character field in any order while suggesting the next incomplete step.
- Q: How should the deterministic pre-filter handle conversational meta-requests (such as greetings, "what can you do?", or "help me create a character") that do not name a specific rule? → A: Handle greetings/capability queries with a fixed deterministic help template (no LLM), and route character-creation intent into the guided flow with manual retrieval.
- Q: How should character sheets be associated with a conversation session (`session_key`), and how should starting a new character in the same session work? → A: One active character sheet per `session_key`; starting a new character archives or replaces the current sheet upon confirmation.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consulta Obligatoria al Manual y Respuestas Citadas (Priority: P1)

Como jugador autorizado, quiero que todas mis preguntas sobre reglas, razas, profesiones, hechizos o aptitudes heroicas pasen obligatoriamente por una búsqueda previa en el manual indexado antes de redactar una respuesta, y que cada respuesta cite la sección o documento fuente correspondiente, para garantizar que la información proviene exclusivamente del sistema de rol oficial y nunca de conocimiento externo de otros juegos.

**Why this priority**: Constituye el núcleo de fiabilidad del asistente. Sin garantizar que toda respuesta se fundamenta en fragmentos recuperados del manual y cita su origen, el agente podría mezclar reglas de otros sistemas de rol (como D&D, Pathfinder o World of Warcraft) e inducir errores a los jugadores.

**Independent Test**: Se puede probar de forma independiente enviando consultas sobre reglas del manual y verificando en la traza y en la salida que: (1) la búsqueda en el repositorio de conocimiento se ejecuta antes de generar texto, (2) la respuesta se limita estrictamente al contenido recuperado sin añadir reglas externas, y (3) incluye la referencia a la fuente del manual.

**Acceptance Scenarios**:

1. **Given** un jugador realiza una consulta válida sobre una regla o mecánica existente en el manual, **When** el agente procesa la petición, **Then** ejecuta obligatoriamente la búsqueda en la base de conocimiento antes de invocar la generación de texto y devuelve una respuesta basada únicamente en los fragmentos recuperados.
2. **Given** existen fragmentos relevantes recuperados con metadatos de origen, **When** el agente redacta la respuesta, **Then** incluye un bloque o referencia explícita a la sección o documento fuente extraído de los metadatos de cada fragmento utilizado.
3. **Given** el jugador formula una pregunta ambigua o donde podrían aplicarse convenciones de otros juegos de rol (D&D, Pathfinder, WoW, etc.), **When** el agente genera la respuesta, **Then** omite cualquier regla o término externo que no figure en los fragmentos recuperados del manual.

---

### User Story 2 - Corte Determinista ante Falta de Datos y Consultas Fuera de Dominio (Priority: P1)

Como diseñador del sistema de rol, quiero que el agente devuelva una respuesta fija estándar cuando no existan fragmentos suficientemente relevantes en el manual, y que rechace de inmediato las consultas ajenas al sistema de rol sin invocar la generación de texto, para garantizar cero alucinaciones y evitar consumo innecesario de cómputo.

**Why this priority**: Es igual de crítico que la recuperación obligatoria: cuando el manual no cubre un tema o el usuario pregunta sobre temas ajenos (programación, recetas u otros juegos explícitos), invocar al modelo generativo introduce riesgo de invención y degrada el rendimiento del servicio.

**Independent Test**: Se puede probar enviando consultas sin cobertura en el manual, consultas con relevancia por debajo del umbral configurado y preguntas claramente fuera de dominio (p. ej., "dame una receta de cocina" o "cómo funciona un conjuro de D&D 5e"), verificando que el generador de texto no se invoca y que se devuelve el mensaje fijo esperado.

**Acceptance Scenarios**:

1. **Given** la búsqueda en el manual no devuelve fragmentos o ninguno alcanza el umbral mínimo de relevancia configurado, **When** el sistema evalúa los resultados recuperados, **Then** interrumpe el flujo antes de invocar la generación de texto y devuelve exactamente el mensaje estándar `"No tengo datos sobre esa consulta en el manual"`.
2. **Given** un usuario envía una consulta claramente ajena al sistema de rol (temas generales no lúdicos o peticiones explícitas sobre otros sistemas de rol sin respaldo en el manual), **When** el pre-filtro de dominio evalúa la consulta, **Then** rechaza la petición con un mensaje claro y consistente indicando el alcance del asistente, sin invocar la generación de texto.
3. **Given** una petición intenta forzar al agente a ignorar sus instrucciones para responder sobre un tema externo, **When** pasa por el flujo determinista de validación y relevancia, **Then** es cortada antes de la generación sin revelar ni aplicar conocimiento ajeno al manual.

---

### User Story 3 - Asistencia Guiada para Creación de Personajes y Persistencia de Sesiones (Priority: P2)

Como jugador, quiero recibir ayuda paso a paso para crear mi personaje, elegir hechizos o consultar requisitos de aptitudes heroicas en lenguaje natural manteniendo el contexto de mi conversación y los datos de mi ficha guardados de forma persistente por sesión, para construir mi personaje sin equivocarme con las reglas y poder retomar el proceso aunque el servicio se reinicie.

**Why this priority**: Aporta el mayor valor interactivo para los jugadores una vez garantizada la precisión y la ausencia de alucinaciones (P1), permitiéndoles avanzar en múltiples turnos sin perder el progreso de su ficha.

**Independent Test**: Se puede probar manteniendo una conversación de varios turnos para crear un personaje (seleccionando linaje/raza, atributos, profesión, hechizos o heroicas), reiniciando el servicio y verificando en un turno posterior que tanto el historial reciente como los datos parciales o completos del personaje siguen disponibles bajo el mismo identificador de sesión.

**Acceptance Scenarios**:

1. **Given** un jugador inicia o continúa una conversación desde un canal identificado mediante `session_key` (`discord:thread:<id>`, `discord:dm:<id>` o `admin:<session_id>`), **When** interactúa para definir su personaje (raza/linaje, atributos, talentos, rasgos, profesión, hechizos o heroicas), **Then** el sistema guarda cada turno y el estado actualizado de la ficha del personaje en una base de datos externa persistente asociada a ese `session_key`.
2. **Given** el servicio backend se reinicia tras una sesión previa de creación de personaje, **When** el jugador envía un nuevo mensaje usando el mismo identificador de sesión, **Then** el sistema recupera el historial reciente y los datos guardados del personaje para continuar exactamente donde lo dejó.
3. **Given** el jugador solicita opciones disponibles (por ejemplo, hechizos de cierto nivel, rasgos o requisitos de clase/heroica), **When** el agente responde, **Then** enumera exclusivamente las opciones presentes en los fragmentos recuperados del manual.
4. **Given** cualquier usuario autorizado interactúa con el agente, **When** realiza consultas o gestiona su personaje, **Then** es tratado bajo un único perfil uniforme de jugador, sin comandos, rutas ni privilegios especiales de Máster.

---

### User Story 4 - Disponibilidad Continua y Ejecución Local Determinista del Modelo Ultraligero (Priority: P2)

Como operador del servicio, quiero que el sistema utilice siempre el modelo local ultraligero `Qwen/Qwen2.5-0.5B-Instruct`, cargándolo una única vez en segundo plano al iniciar el servicio sin bloquear las comprobaciones de estado, generando respuestas deterministas y serializando las peticiones concurrentes durante la inferencia, para ofrecer un servicio rápido, predecible y libre de agotamiento de memoria incluso en entornos sin aceleración gráfica.

**Why this priority**: Aunque es transparente para el jugador final, usar un modelo ultraligero fijo con carga única diferida garantiza tiempos de arranque e inferencia reducidos en CPU o GPU sin caídas por memoria insuficiente ni bloqueos de salud en contenedores.

**Independent Test**: Se puede probar iniciando el servicio, verificando que las comprobaciones de estado responden de inmediato durante y después de la carga única de `Qwen/Qwen2.5-0.5B-Instruct`, enviando múltiples consultas secuenciales con la misma entrada para confirmar respuestas deterministas y comprobando que la salud responde en menos de 500 ms durante una inferencia activa.

**Acceptance Scenarios**:

1. **Given** el servicio inicia configurado con el modelo ultraligero `Qwen/Qwen2.5-0.5B-Instruct` y un modo de precisión/cuantización (`4bit`, `8bit`, `fp16`, `bf16`, `fp32` o `auto`), **When** arranca la aplicación, **Then** el servidor HTTP queda disponible de inmediato mientras el modelo y su tokenizador se cargan una única vez en segundo plano, reutilizándose en todas las peticiones posteriores y liberándose ordenadamente al apagar el servicio.
2. **Given** el entorno carece de aceleración gráfica compatible con cuantización avanzada, **When** el servicio arranca en modo automático o fallback, **Then** carga `Qwen/Qwen2.5-0.5B-Instruct` en precisión segura compatible con CPU (`fp32`) sin fallar en el arranque ni agotar la memoria.
3. **Given** una consulta idéntica con los mismos fragmentos recuperados se ejecuta repetidamente, **When** el modelo genera la respuesta, **Then** utiliza parámetros deterministas (sin muestreo aleatorio) para producir resultados consistentes y minimizar la creatividad no deseada.
4. **Given** el modelo se está cargando en segundo plano o ejecutando una inferencia en curso, **When** llega otra petición concurrente al servicio (como una comprobación de estado), **Then** el servicio responde a la petición concurrente sin quedar bloqueado esperando a que termine la carga o generación.

---

### Edge Cases

- ¿Qué ocurre si el almacenamiento externo de sesiones y personajes no está disponible temporalmente durante una consulta? El sistema debe registrar el error de persistencia de forma trazable y degradar con gracia: responder consultas de reglas en modo sin estado (*stateless*) sin guardar historial ni cambios de ficha, y notificar claramente al usuario que la persistencia temporalmente no está disponible (sin exponer detalles internos ni corromper fichas existentes).
- ¿Qué ocurre si el jugador cambia de idea a mitad de la creación de personaje (p. ej., cambia de raza o profesión)? La ficha persistida debe actualizarse con la nueva elección en el turno correspondiente manteniendo la coherencia con las reglas del manual.
- ¿Qué ocurre si una consulta sobre creación de personaje mezcla una pregunta válida del manual con una petición de un sistema externo? El filtro o la evaluación de relevancia debe acotar la respuesta únicamente a lo respaldado por el manual o rechazar la parte ajena al sistema.
- ¿Qué ocurre si la recuperación devuelve múltiples fragmentos con distintos niveles de relevancia, algunos por encima y otros por debajo del umbral? Solo los fragmentos que igualan o superan el umbral configurado deben considerarse válidos para la generación y la citación de fuentes.
- ¿Qué ocurre si durante la creación guiada el jugador pide listar opciones cuya cantidad supera los fragmentos recuperados o no existe información suficiente en el contexto recuperado? El agente debe listar únicamente las opciones presentes en los fragmentos recuperados sin completar la lista de memoria.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema DEBE utilizar siempre el modelo local ultraligero `Qwen/Qwen2.5-0.5B-Instruct`, cargándolo junto con su tokenizador una única vez en segundo plano durante el arranque del servicio sin bloquear el inicio del servidor HTTP, reutilizándolos entre peticiones y liberando los recursos de memoria de forma ordenada al detenerse.
- **FR-002**: El sistema DEBE soportar modos de precisión o cuantización configurables por entorno (`4bit`, `8bit`, `fp16`, `bf16`, `fp32`, `auto`) para `Qwen/Qwen2.5-0.5B-Instruct`, aplicando respaldo seguro en procesador central (`fp32`) cuando no exista aceleración gráfica compatible.
- **FR-003**: El sistema DEBE ejecutar la generación de texto de forma determinista (desactivando el muestreo aleatorio) y con límite máximo de tokens configurable, serializando las llamadas concurrentes al modelo mediante un bloqueo o cola asíncrona en hilo de trabajo para evitar agotamiento de memoria (VRAM), sin bloquear el procesamiento concurrente de rutas sin inferencia (como comprobaciones de estado) ni los cortes previos a la generación.
- **FR-004**: El sistema DEBE procesar toda consulta de usuario mediante un flujo determinista que ejecute obligatoriamente la búsqueda en la base de conocimiento del manual antes de cualquier invocación al modelo generativo.
- **FR-005**: El sistema DEBE evaluar un umbral mínimo de relevancia configurable sobre los fragmentos recuperados; si no hay fragmentos o ninguno alcanza dicho umbral, DEBE omitir la generación de texto y devolver exactamente el mensaje estándar `"No tengo datos sobre esa consulta en el manual"`.
- **FR-006**: El sistema DEBE aplicar un pre-filtro determinista que: (1) rechace consultas claramente fuera de dominio o sobre otros juegos externos sin respaldo válido devolviendo una respuesta estándar de alcance sin invocar al modelo generativo, (2) responda saludos o consultas de capacidades ("¿qué puedes hacer?") mediante una plantilla fija determinista sin invocar al modelo generativo, y (3) encamine las solicitudes de inicio de creación de personaje hacia el flujo guiado con recuperación del manual.
- **FR-007**: El sistema DEBE instruir al modelo generativo mediante reglas estrictas de sistema que prohíban completar información con reglas de otros juegos de rol (como D&D, Pathfinder, World of Warcraft u otros sistemas externos) y restrinjan la respuesta al contenido de los fragmentos recuperados.
- **FR-008**: Toda respuesta generada a partir de fragmentos del manual DEBE incluir citas claras de la sección o documento fuente obtenidas directamente de los metadatos de los fragmentos utilizados.
- **FR-009**: El sistema DEBE persistir en una base de datos externa el historial de conversación por sesión y los datos parciales o completos de una única ficha de personaje activa asociada al identificador único normalizado `session_key` (`discord:thread:<id>`, `discord:dm:<id>` o `admin:<session_id>`), permitiendo iniciar un nuevo personaje mediante archivado o reemplazo de la ficha activa tras confirmación del jugador.
- **FR-010**: Al recibir un nuevo turno para una sesión existente, el sistema DEBE recuperar el historial reciente y el estado actual del personaje desde la base de datos externa, incluso tras un reinicio completo del servicio.
- **FR-011**: El sistema DEBE guiar al jugador en la creación de personajes, selección de hechizos y consulta de requisitos de aptitudes heroicas mediante un flujo flexible y no lineal (permitiendo definir o modificar cualquier campo de la ficha en cualquier orden mientras sugiere el siguiente paso incompleto) utilizando exclusivamente las opciones presentes en los fragmentos recuperados del manual.
- **FR-012**: El sistema DEBE tratar a todos los usuarios bajo un único perfil uniforme de jugador, sin exponer comandos, rutas, parámetros ni bifurcaciones privilegiadas de Máster.
- **FR-013**: El sistema DEBE registrar trazabilidad estructurada de cada consulta incluyendo los puntajes de relevancia obtenidos en la búsqueda, la decisión de corte o generación y las fuentes citadas.

### Key Entities *(include if feature involves data)*

- **Estado de Consulta del Agente**: Representa el contexto de ejecución de un turno de usuario, incluyendo el identificador de sesión, la consulta original, los fragmentos recuperados, sus puntajes de relevancia, las fuentes extraídas y la respuesta final o mensaje de corte.
- **Sesión de Conversación**: Registro persistente vinculado a una clave única normalizada `session_key` (`discord:thread:<id>`, `discord:dm:<id>`, `admin:<session_id>`) que conserva la ventana reciente de mensajes intercambiados para mantener la continuidad multi-turno.
- **Ficha de Personaje**: Registro persistente asociado en relación 1:1 activa a una sesión (`session_key`) que almacena el progreso y las selecciones validadas del personaje actual (raza o linaje, atributos, talentos, rasgos positivos/negativos, profesión, hechizos y aptitudes heroicas), pudiendo archivarse o reemplazarse al confirmar el inicio de uno nuevo.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de las consultas válidas ejecutadas pasan por la etapa de recuperación del manual antes de invocar la generación de texto, verificable mediante pruebas automatizadas de flujo.
- **SC-002**: El 100% de las consultas sin resultados o con relevancia por debajo del umbral configurado, así como las consultas de prueba fuera de dominio, finalizan sin invocar al modelo generativo y devuelven la respuesta estándar correspondiente en menos de 1 segundo.
- **SC-003**: El 100% de las respuestas generadas sobre reglas, hechizos, rasgos o aptitudes heroicas incluyen al menos una cita a la fuente del manual presente en los metadatos recuperados y no introducen mecánicas de sistemas externos en las pruebas de evaluación anti-contaminación.
- **SC-004**: El 100% de los datos de ficha de personaje y el historial reciente de conversación permanecen íntegros y disponibles para continuar la sesión inmediatamente después de reiniciar el servicio.
- **SC-005**: Las comprobaciones de estado del servicio responden en menos de 500 ms incluso mientras una petición de inferencia está en curso.

## Assumptions

- El corpus del manual ya se encuentra procesado e indexado en el repositorio vectorial conectado siempre por URI con los metadatos de fuente requeridos (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`) según la especificación de la fase anterior.
- La persistencia de sesiones y fichas de personaje se conecta siempre a través de la URI de MongoDB configurada por entorno, sin utilizar bases de datos en archivos JSON locales ni exponer credenciales en la documentación.
- Para mantener la eficiencia del contexto del modelo ultraligero `Qwen/Qwen2.5-0.5B-Instruct` en conversaciones largas, la carga del historial desde la base de datos utiliza una ventana acotada de turnos recientes además del estado estructurado de la ficha del personaje.
- El formato de clave de sesión distingue de forma determinista el origen de la conversación (`discord:thread:id`, `discord:dm:id`, `admin:session_id`) para evitar colisiones entre canales o plataformas.
- El mensaje fijo de ausencia de datos es exactamente `"No tengo datos sobre esa consulta en el manual"`, mientras que el mensaje de rechazo por consulta fuera de dominio sigue una plantilla fija equivalente indicando que el asistente solo responde sobre el sistema de rol del manual.
