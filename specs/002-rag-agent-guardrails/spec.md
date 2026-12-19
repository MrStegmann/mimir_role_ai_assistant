# Feature Specification: Agente Conversacional con Guardrails Anti-Alucinación, RAG para Ollama y Creación Guiada de Personajes

**Feature Branch**: `002-rag-agent-guardrails`

**Created**: 2026-11-27

**Updated**: 2026-12-17

**Status**: Draft

**Input**: User description: "Actualiza spec `002-rag-agent-guardrails` para que los guardrails y el rag sea accesible para el LLM Ollama. El LLM debe contestar siempre a los saludos con naturalidad. El LLM no debe responder preguntas fuera del dominio de la información almacenada en QDrant o la información almacenada en mongoDB. LLM debe crear respuestas basadas en la información obtenida, no puede usar ni rellenar vacios si esa información no está incluida, para eso responderá que no tiene esa información"

## Clarifications

### Session 2026-11-27

- Q: How should the service handle multiple concurrent user queries that require local LLM text generation while keeping health checks non-blocking? → A: Serialize or isolate LLM generation asynchronously so non-LLM routes, health checks, and pre-generation cutoffs remain concurrent and non-blocking.
- Q: If the external session and character database (MongoDB) is temporarily unavailable, how should the agent handle incoming user queries? → A: Degrade gracefully by answering rules queries statelessly from Qdrant without saving history/character state and notifying the user that persistence is unavailable.
- Q: Should guided character creation allow the player to fill or revisit character sections in any order, or enforce a strict step-by-step sequence? → A: Flexible non-linear flow allowing updates to any character field in any order while suggesting the next incomplete step.
- Q: How should character sheets be associated with a conversation session (`session_key`), and how should starting a new character in the same session work? → A: One active character sheet per `session_key`; starting a new character archives or replaces the current sheet upon confirmation.

### Session 2026-12-02 (Actualización para Ollama, Saludos Naturales y Cero Relleno de Vacíos)

- Q: How should greetings be handled now that Ollama is the target LLM? → A: Superseding the 2026-11-27 fixed-template rule for greetings, the Ollama LLM MUST always respond to greetings naturally (conversational, friendly tone) without requiring Qdrant retrieval for pure greetings, while still enforcing domain guardrails if the message mixes a greeting with an out-of-domain request.
- Q: What constitutes the allowed knowledge domain for the Ollama LLM? → A: Exclusively the information stored in **Qdrant** (indexed manual rules, lore, races, professions, spells, heroic abilities) and the information stored in **MongoDB** (session conversation history, character sheets, and persisted application context). Any question outside these two data sources is out of domain and must not be answered.
- Q: How must the Ollama LLM behave when retrieved information from Qdrant or MongoDB is incomplete or has gaps? → A: The LLM must synthesize responses strictly from the obtained information and is strictly forbidden from using external/pretrained knowledge or filling in gaps. For any missing information or gap, it must explicitly state that it does not have that information.
- Q: How should the RAG pipeline and anti-hallucination guardrails be exposed for the Ollama LLM? → A: *(Actualizado en 2026-12-17 por Constitución v4.0.0)* Flujo unificado: `api-agent` ejecuta el grafo completo de LangGraph + Qdrant + MongoDB + Ollama para todos los clientes (`discord-bot` y Backoffice) a través de `POST /agent/query` y endpoints específicos de gestión; queda prohibido el bypass directo de `discord-bot` hacia Ollama. (`POST /agent/context` queda como endpoint legado/diagnóstico interno).

### Session 2026-12-17 (Tono Natural, Formato Determinista de Hechizos, Contexto ~8k, Workflow por Nodos, Campañas y Notas)

- Q: ¿Qué tono y temperatura debe usar el LLM al responder en español? → A: Tono natural, cercano y colaborativo en español (por ejemplo, validando al jugador cuando olvida una mecánica como *"No te preocupes, voy a ayudarte..."* e introduciendo escalas/tablas como categorías y niveles en lenguaje natural), con temperatura controlada (> `0.0`, p. ej. `0.2`–`0.3`) en redacción conversacional y determinista (`0.0`) en clasificación, extracción y formato de hechizos, sin inventar reglas.
- Q: ¿Cómo debe diferenciarse la respuesta cuando falta información vs. fuera de dominio vs. indisponibilidad? → A: Diferenciación explícita de 3 estados: (1) fuera de dominio, (2) información no encontrada en el manual/MongoDB (explicando qué sí consta en la evidencia recuperada y qué no), y (3) indisponibilidad temporal de servicios.
- Q: ¿Cómo deben formatearse las consultas de hechizos? → A: Cuando se resuelva **1 único hechizo**, la salida DEBE seguir exactamente la plantilla Markdown determinista oficial (título, cita de Tipo/Categoría/Utilidad, tabla de 7 columnas, Efecto Principal y Descripción y Reglas); cuando devuelva **varios hechizos**, se presenta una lista/tabla resumida determinista con opción de pedir el detalle completo, indicando explícitamente campos ausentes sin inventar valores.
- Q: ¿Cómo se gestiona la ventana de ~8k tokens en modelos locales ligeros? → A: Presupuesto de contexto por bloques, detección de continuidad vs. nuevo tema entre turnos, resúmenes/estado persistidos en MongoDB y una **herramienta de búsqueda bajo demanda sobre el historial conversacional/hilo** estrictamente aislada por `session_key`/usuario/hilo. La evaluación de modelos ligeros con mayor ventana requiere criterios medibles de memoria y latencia.
- Q: ¿Cómo se estructuran la creación guiada de personajes, campañas y notas guardadas? → A: Flujo por nodos ordenados y validados contra reglas/catálogos (permitiendo actualizaciones directas cuando el jugador indique campos explícitos), junto con modelos y operaciones en MongoDB para `CharacterSheet`, `Campaign` y `SavedNote`.
- Q: When an informative query has no Qdrant results above the relevance threshold and no matching MongoDB data, should the system skip calling Ollama or ask Ollama to state that it lacks the information? → A: Skip Ollama and return the fixed cutoff message (`"No tengo datos sobre esa consulta en el manual"`); only invoke Ollama when at least some relevant Qdrant or MongoDB context is found (and Ollama states it lacks the missing info for partial gaps).
- Q: Which MongoDB data should be considered in-domain for the Ollama LLM to read and answer questions about? → A: Only the caller's own `session_key` history and character sheet, plus non-sensitive manual document metadata (`documents`), strictly excluding `users` and other sessions.

### Session 2026-12-17 (Prevención de Contaminación CSV, Balance de Contexto y Abstención)

- Q: How should the MongoDB CSV lookup tool (`MongoCsvTool`) behave when a specific entity name (`search_text`) is queried in a CSV collection (e.g., `"Abrazar las sombras"` in `shadow_spells`) and yields zero matches? → A: It MUST return an empty evidence list instead of falling back to returning the top N arbitrary rows of the collection with `score=1.0`. Generic top-N listing fallback is permitted ONLY when `search_text` is empty or the user explicitly requests a listing/ranking.
- Q: How should CSV rows and Qdrant narrative chunks share the context character budget (`RAG_CONTEXT_MAX_CHARS`)? → A: CSV results MUST NOT starve or displace Qdrant narrative chunks; the pipeline MUST reserve a guaranteed share of the context budget (e.g., at least 50%) for Qdrant results whenever both sources return evidence, and assign realistic relevance scores to partial/token CSV matches instead of a flat `1.0`.
- Q: When should the CSV tool planner invoke spell/table collections (`*_spells`, etc.)? → A: Only for named spells/traits/abilities or explicit listing/filtering/comparison queries; questions about general class mechanics, resources, or rules (e.g., Cordura, Abrazar las Sombras, Descanso) MUST rely on Qdrant manual chunks without querying unrelated CSV tables.
- Q: What observability and prompt safeguards are needed when context truncation occurs or only unrelated tables are present? → A: Log the count of dropped Qdrant/CSV documents during context truncation (`dropped_docs_count`), and instruct the LLM to explicitly state when retrieved tables do not explain the requested mechanic rather than synthesizing rules from CSV column names.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - RAG y Guardrails Accesibles para Ollama con Respuestas Basadas Exclusivamente en Qdrant y MongoDB (Priority: P1)

Como jugador autorizado o canal consumidor (como el bot de Discord o el Backoffice), quiero que las capacidades de recuperación de conocimiento (RAG sobre Qdrant), el contexto persistido (MongoDB) y los guardrails anti-alucinación sean accesibles para el LLM local ejecutado en **Ollama**, de modo que todas las consultas sobre reglas, lore o estado de ficha pasen por una búsqueda previa obligatoria y el LLM redacte respuestas basadas únicamente en la información obtenida, citando su fuente cuando corresponda y sin rellenar vacíos con conocimiento externo.

**Why this priority**: Constituye el núcleo de fiabilidad del asistente. Si el LLM de Ollama no tiene acceso directo al flujo RAG y a los guardrails, o si intenta completar huecos con su entrenamiento previo (p. ej., mezclando reglas de D&D, Pathfinder o World of Warcraft), inducirá errores graves a los jugadores.

**Independent Test**: Se puede probar enviando consultas sobre reglas del manual y sobre el estado de sesión/ficha hacia el flujo conectado a Ollama y verificando que: (1) se consulta Qdrant y/o MongoDB antes de generar la respuesta, (2) la respuesta generada por Ollama contiene exclusivamente hechos presentes en los fragmentos recuperados o en el registro de MongoDB, (3) si falta algún detalle específico en lo recuperado, el LLM indica explícitamente que no tiene esa información en lugar de inventarla, y (4) incluye la referencia a la fuente de los metadatos cuando aplica.

**Acceptance Scenarios**:

1. **Given** un jugador realiza una consulta válida sobre una regla, raza, profesión, hechizo o aptitud existente en Qdrant, o sobre su sesión/ficha almacenada en MongoDB, **When** el sistema procesa la petición para el LLM de Ollama, **Then** ejecuta obligatoriamente la recuperación en Qdrant y/o la lectura en MongoDB antes de invocar a Ollama y le entrega exclusivamente ese contexto validado.
2. **Given** existen fragmentos relevantes recuperados de Qdrant con metadatos de origen, **When** el LLM de Ollama redacta la respuesta, **Then** basa su respuesta únicamente en esa información obtenida e incluye la referencia explícita a la sección o documento fuente extraído de los metadatos.
3. **Given** la información recuperada de Qdrant o MongoDB responde parcialmente a la pregunta pero deja algún vacío o detalle sin cubrir (p. ej., un coste, requisito o estadística no presente en los fragmentos), **When** el LLM de Ollama genera la respuesta, **Then** responde únicamente con los datos confirmados e indica explícitamente que no dispone de la información faltante, sin deducir, extrapolar ni rellenar vacíos.
4. **Given** el jugador formula una pregunta ambigua donde podrían aplicarse convenciones de otros juegos de rol (D&D, Pathfinder, WoW, etc.), **When** el LLM de Ollama genera la respuesta, **Then** omite cualquier regla o término externo que no figure en los datos recuperados de Qdrant o MongoDB.

---

### User Story 2 - Saludos Naturales por el LLM y Bloqueo Estricto Fuera de Dominio (Priority: P1)

Como jugador y como diseñador del sistema de rol, quiero que el LLM de Ollama conteste siempre a los saludos con naturalidad, pero que nunca responda preguntas fuera del dominio de la información almacenada en Qdrant o MongoDB ni invente respuestas cuando no haya datos suficientes, respondiendo explícitamente que no tiene esa información.

**Why this priority**: Los usuarios esperan una interacción cálida y natural al saludar ("hola", "buenos días", "¿qué tal?"), mientras que el sistema debe mantener tolerancia cero ante alucinaciones o respuestas sobre temas ajenos a Qdrant y MongoDB (programación, recetas, cultura general u otros juegos de rol).

**Independent Test**: Se puede probar enviando: (a) saludos variados ("Hola", "Buenas tardes, ¿cómo estás?"), verificando que el LLM de Ollama responde de forma natural; (b) consultas sin cobertura en Qdrant ni MongoDB, verificando que se responde que no se tiene esa información sin rellenar vacíos; y (c) preguntas claramente fuera de dominio ("dame una receta de cocina", "explícame un conjuro de D&D 5e"), verificando que son rechazadas sin responder al tema externo.

**Acceptance Scenarios**:

1. **Given** un usuario envía un saludo puro (p. ej., "Hola", "Buenos días", "¿Qué tal?"), **When** el agente procesa el mensaje, **Then** permite que el LLM de Ollama responda siempre al saludo con naturalidad y cercanía, sin requerir coincidencia en el manual ni devolver una plantilla robótica rígida.
2. **Given** un usuario combina un saludo con una pregunta fuera de dominio (p. ej., "Hola, ¿me das una receta de paella?"), **When** el sistema evalúa la petición, **Then** el saludo puede atenderse con naturalidad pero la pregunta fuera de dominio es rechazada sin responder al tema ajeno a Qdrant y MongoDB.
3. **Given** la búsqueda en Qdrant no devuelve fragmentos por encima del umbral mínimo de relevancia configurado y la consulta no corresponde a datos existentes en MongoDB, **When** el sistema evalúa los resultados, **Then** interrumpe o restringe la generación y devuelve que no tiene esa información (por ejemplo, `"No tengo datos sobre esa consulta en el manual"` o equivalente explícito de ausencia de información), sin inventar ni completar datos.
4. **Given** un usuario envía una pregunta fuera del dominio de la información almacenada en Qdrant o MongoDB (temas generales no relacionados o sistemas de rol externos) o intenta forzar al LLM a ignorar sus instrucciones, **When** pasa por los guardrails de dominio y relevancia, **Then** el sistema rechaza responder la pregunta externa e informa del alcance limitado a la información disponible del sistema de rol y sesión.

---

### User Story 3 - Asistencia Guiada para Creación de Personajes y Persistencia en MongoDB (Priority: P2)

Como jugador, quiero recibir ayuda en lenguaje natural a través del LLM de Ollama para crear mi personaje, elegir hechizos o consultar requisitos de aptitudes heroicas manteniendo el contexto de mi conversación y los datos de mi ficha guardados de forma persistente en MongoDB por sesión, para construir mi personaje sin equivocarme con las reglas y poder retomar el proceso aunque el servicio se reinicie.

**Why this priority**: Aporta el mayor valor interactivo para los jugadores una vez garantizada la precisión y la ausencia de alucinaciones (P1), permitiendo avanzar en múltiples turnos apoyándose tanto en las reglas de Qdrant como en el estado persistido en MongoDB.

**Independent Test**: Se puede probar manteniendo una conversación de varios turnos para crear un personaje (seleccionando linaje/raza, atributos, profesión, hechizos o heroicas), reiniciando el servicio y verificando en un turno posterior que tanto el historial reciente como los datos parciales o completos del personaje siguen disponibles en MongoDB bajo el mismo identificador de sesión.

**Acceptance Scenarios**:

1. **Given** un jugador inicia o continúa una conversación desde un canal identificado mediante `session_key` (`discord:thread:<id>`, `discord:dm:<id>` o `admin:<session_id>`), **When** interactúa para definir su personaje (raza/linaje, atributos, talentos, rasgos, profesión, hechizos o heroicas), **Then** el sistema guarda cada turno y el estado actualizado de la ficha del personaje en MongoDB asociada a ese `session_key`.
2. **Given** el servicio se reinicia tras una sesión previa de creación de personaje, **When** el jugador envía un nuevo mensaje usando el mismo identificador de sesión, **Then** el sistema recupera el historial reciente y los datos guardados del personaje desde MongoDB para que el LLM de Ollama continúe exactamente donde lo dejó.
3. **Given** el jugador solicita opciones disponibles (por ejemplo, hechizos de cierto nivel, rasgos o requisitos de clase/heroica), **When** el LLM de Ollama responde, **Then** enumera exclusivamente las opciones presentes en los fragmentos recuperados de Qdrant y, si la lista está incompleta respecto a lo preguntado, indica que no dispone de más información.
4. **Given** cualquier usuario autorizado interactúa con el agente, **When** realiza consultas o gestiona su personaje, **Then** es tratado bajo un único perfil uniforme de jugador, sin comandos, rutas ni privilegios especiales de Máster.

---

### User Story 4 - Disponibilidad Continua e Integración Configurada con Ollama (Priority: P2)

Como operador del servicio, quiero que la capa de RAG y guardrails se integre de forma fiable con la instancia local del LLM **Ollama** configurada exclusivamente por variables de entorno (sin modelos ni URLs hardcodeadas en el código), manteniendo respuestas consistentes, no bloqueantes para comprobaciones de estado y con degradación controlada si Ollama o las bases de datos fallan temporalmente.

**Why this priority**: Garantiza que cualquier consumidor del agente o del bot pueda usar Ollama con los guardrails y el RAG activos de forma desacoplada, predecible y segura en producción.

**Independent Test**: Se puede probar configurando la URL y el modelo de Ollama exclusivamente en variables de entorno, enviando peticiones concurrentes junto con comprobaciones de estado y verificando que: (1) el servicio falla explícitamente si falta la configuración de Ollama en entorno, (2) las comprobaciones de estado responden en menos de 500 ms incluso durante generación activa, y (3) el flujo RAG y los guardrails funcionan de extremo a extremo con Ollama.

**Acceptance Scenarios**:

1. **Given** el servicio inicia con la configuración de Ollama (`OLLAMA_BASE_URL` y `OLLAMA_MODEL`) definida en el entorno, **When** arranca la aplicación, **Then** valida la presencia de dicha configuración sin valores hardcodeados y expone el flujo RAG + guardrails listo para consumir Ollama.
2. **Given** falta la URL o el nombre de modelo de Ollama en la configuración de entorno, **When** el servicio intenta arrancar, **Then** falla de forma inmediata y explícita indicando la configuración faltante.
3. **Given** una consulta idéntica con los mismos fragmentos recuperados de Qdrant y el mismo estado de MongoDB se ejecuta repetidamente, **When** Ollama genera la respuesta, **Then** se aplican parámetros de baja aleatoriedad configurables para producir respuestas consistentes y fieles al contexto recuperado.
4. **Given** Ollama está procesando una generación en curso, **When** llega otra petición concurrente (como una comprobación de estado o un corte previo por falta de relevancia), **Then** la petición sin inferencia o rechazada por guardrails responde sin quedar bloqueada esperando a Ollama.

---

### Edge Cases

- ¿Qué ocurre si MongoDB no está disponible temporalmente durante una consulta? El sistema debe registrar el error de persistencia de forma trazable y degradar con gracia: responder consultas de reglas en modo sin estado (*stateless*) usando Qdrant y Ollama sin guardar historial ni cambios de ficha, y notificar claramente al usuario que la persistencia temporalmente no está disponible (sin exponer detalles internos ni corromper fichas existentes).
- ¿Qué ocurre si Qdrant no está disponible temporalmente durante una consulta de reglas? El sistema debe registrar el error y no permitir que Ollama responda de memoria; debe informar al usuario que no puede consultar la base de conocimiento en este momento y que no tiene esa información verificada.
- ¿Qué ocurre si el jugador cambia de idea a mitad de la creación de personaje (p. ej., cambia de raza o profesión)? La ficha persistida en MongoDB debe actualizarse con la nueva elección en el turno correspondiente manteniendo la coherencia con las reglas recuperadas de Qdrant.
- ¿Qué ocurre si una consulta mezcla un saludo con una pregunta válida del manual o con una petición fuera de dominio? El LLM responde con naturalidad al saludo y aplica estrictamente el flujo RAG/guardrails al resto de la consulta: responde solo si está respaldado por Qdrant o MongoDB, e indica que no tiene información o rechaza la parte ajena al dominio.
- ¿Qué ocurre si la recuperación en Qdrant devuelve múltiples fragmentos con distintos niveles de relevancia, algunos por encima y otros por debajo del umbral? Solo los fragmentos que igualan o superan el umbral configurado deben entregarse a Ollama y considerarse válidos para la generación y la citación de fuentes.
- ¿Qué ocurre si la información recuperada de Qdrant o MongoDB cubre solo una parte de la pregunta del usuario? El LLM de Ollama debe responder únicamente con la parte cubierta por los datos obtenidos y declarar explícitamente para la parte faltante que no tiene esa información, sin rellenar vacíos ni inferir reglas no escritas.
- ¿Qué ocurre si una consulta sobre una mecánica general de clase o regla (p. ej. "Abrazar las Sombras") no existe como fila en una tabla CSV? La herramienta CSV no debe inyectar filas arbitrarias de relleno en el contexto ni desplazar los fragmentos narrativos recuperados desde Qdrant.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema DEBE hacer accesibles el flujo RAG (recuperación en Qdrant y contexto en MongoDB) y todos los guardrails anti-alucinación para el LLM local **Ollama** mediante un doble modo: (a) ejecutando el flujo completo de chat RAG con Ollama desde el propio servicio de agente, y (b) exponiendo la recuperación validada de contexto (Qdrant/MongoDB) y las reglas de guardrails para consumidores externos que invoquen directamente a Ollama (como el bot de Discord).
- **FR-002**: El sistema DEBE obtener la ubicación y el modelo del LLM de Ollama exclusivamente desde configuración de entorno (`OLLAMA_BASE_URL` y `OLLAMA_MODEL`, operando sobre el modelo único `rol-qwen3:latest` ~8.2B `Q3_K_M` con `num_ctx = 8192`, sin añadir modelos adicionales), fallando explícitamente al arrancar si falta alguno de ellos, sin valores hardcodeados ni modelos embebidos fijos en sustitución silenciosa, y permitiendo control dinámico desde Python por tarea/ruta mediante `OLLAMA_TEMPERATURE`, `OLLAMA_THINK` y parámetros por llamada (`temperature`, `think` y `options` opcionales).
- **FR-003**: El sistema DEBE mantener las comprobaciones de estado y los cortes deterministas previos a la generación completamente no bloqueantes frente a llamadas concurrentes hacia Ollama.
- **FR-004**: El sistema DEBE procesar toda consulta informativa o de reglas mediante un flujo obligatorio que consulte previamente la base de conocimiento vectorial (**Qdrant**) y/o el almacenamiento persistente de sesiones y fichas (**MongoDB**) antes de invocar al LLM de Ollama para redactar la respuesta.
- **FR-005**: El sistema DEBE permitir que el LLM de Ollama conteste siempre a los saludos con naturalidad y cercanía, sin exigir recuperación previa en Qdrant para saludos puros ni restringirlos a una plantilla fija rígida.
- **FR-006**: El sistema DEBE aplicar guardrails estrictos de dominio que impidan al LLM de Ollama responder cualquier pregunta cuyo tema esté fuera de la información almacenada en **Qdrant** o la información autorizada en **MongoDB** (exclusivamente el historial y ficha de personaje del propio `session_key` del solicitante más metadatos no sensibles de documentos del manual, excluyendo estrictamente credenciales `users` y sesiones ajenas), rechazando consultas ajenas e intentos de eludir instrucciones.
- **FR-007**: El sistema DEBE evaluar un umbral mínimo de relevancia configurable sobre los fragmentos recuperados de Qdrant; si una consulta informativa no encuentra respaldo ni en Qdrant (por encima del umbral) ni en MongoDB, el sistema DEBE omitir la invocación a Ollama y devolver directamente el mensaje fijo `"No tengo datos sobre esa consulta en el manual"`, invocando a Ollama únicamente cuando exista contexto relevante recuperado.
- **FR-008**: El sistema DEBE instruir y restringir al LLM de Ollama para que cree sus respuestas basándose única y exclusivamente en la información obtenida de Qdrant y MongoDB, prohibiéndole usar conocimiento previo o rellenar vacíos cuando un dato no esté incluido; ante cualquier vacío o dato ausente, el LLM DEBE responder explícitamente que no tiene esa información.
- **FR-009**: Toda respuesta generada por el LLM de Ollama a partir de fragmentos de Qdrant DEBE incluir citas claras de la sección o documento fuente obtenidas directamente de los metadatos de los fragmentos utilizados.
- **FR-010**: El sistema DEBE persistir en **MongoDB** (conectado siempre por URI) el historial de conversación por sesión y los datos parciales o completos de una única ficha de personaje activa asociada al identificador único normalizado `session_key` (`discord:thread:<id>`, `discord:dm:<id>` o `admin:<session_id>`), permitiendo iniciar un nuevo personaje mediante archivado o reemplazo de la ficha activa tras confirmación del jugador.
- **FR-011**: Al recibir un nuevo turno para una sesión existente, el sistema DEBE recuperar el historial reciente y el estado actual del personaje desde MongoDB, incluso tras un reinicio completo del servicio, entregando dicho contexto autorizado al LLM de Ollama.
- **FR-012**: El sistema DEBE guiar al jugador en la creación de personajes, selección de hechizos y consulta de requisitos de aptitudes heroicas mediante un flujo flexible y no lineal (permitiendo definir o modificar cualquier campo de la ficha en cualquier orden mientras sugiere el siguiente paso incompleto) utilizando exclusivamente las opciones presentes en los fragmentos recuperados de Qdrant y el estado en MongoDB.
- **FR-013**: El sistema DEBE tratar a todos los usuarios bajo un único perfil uniforme de jugador, sin exponer comandos, rutas, parámetros ni bifurcaciones privilegiadas de Máster.
- **FR-014**: El sistema DEBE registrar trazabilidad estructurada de cada consulta incluyendo si se clasificó como saludo, consulta de dominio o fuera de dominio, los puntajes de relevancia obtenidos en Qdrant, las fuentes consultadas (Qdrant/MongoDB), la decisión de corte o generación con Ollama, las fuentes citadas y el conteo de documentos descartados por truncado de contexto (`dropped_docs_count`).
- **FR-015**: La herramienta de consulta CSV en MongoDB (`MongoCsvTool`) NO DEBE devolver filas arbitrarias de respaldo ("top N") cuando el usuario o el planificador buscó una entidad específica (`search_text` no vacío) sin coincidencia literal ni por tokens; en ese caso DEBE devolver una lista vacía de evidencias. El respaldo de listado genérico solo DEBE ejecutarse ante consultas explícitas de listado o ranking sin término de búsqueda específico.
- **FR-016**: El planificador de herramientas CSV DEBE abstenerse de consultar tablas de hechizos o catálogos cuando la pregunta trate sobre el funcionamiento de mecánicas generales de clase, recursos o reglas narrativas, delegando dichas consultas exclusivamente en Qdrant.
- **FR-017**: Al ensamblar el contexto final dentro del presupuesto `RAG_CONTEXT_MAX_CHARS`, el sistema DEBE equilibrar el espacio entre evidencias CSV y fragmentos de Qdrant (reservando al menos el 50% del presupuesto para Qdrant cuando existan resultados de ambas fuentes) y evitar asignar puntuación máxima (`1.0`) a coincidencias parciales o de respaldo en CSV.
- **FR-018**: El prompt anti-contaminación del LLM DEBE prohibir explícitamente inferir o sintetizar el funcionamiento de una mecánica general a partir de columnas o filas de tablas CSV cuando la regla narrativa no figure en los fragmentos recuperados, exigiendo declarar la falta de información.
- **FR-019**: El asistente DEBE responder en español natural, cercano y colaborativo (validando al jugador ante dudas de memoria, p. ej. *"No te preocupes, voy a ayudarte..."*, e introduciendo escalas/tablas en lenguaje natural), calibrando la temperatura para redacción conversacional vs. decisiones deterministas y explicando con claridad qué sí consta en la evidencia recuperada y qué no, diferenciando explícitamente **información no encontrada**, **fuera de dominio** e **indisponibilidad temporal**.
- **FR-020**: Cuando una consulta resuelva **1 único hechizo**, la respuesta DEBE seguir exactamente la estructura Markdown determinista oficial (`### [Nombre del hechizo]`, bloque `> **Tipo:** ... · **Categoría:** ... · **Utilidad:** ...`, tabla de 7 columnas `Ranuras | Coste ([Maná / Espíritu / Cordura]) | Acciones | Ataque de Oportunidad | Canalizable | Duración | Enfriamiento`, `**Efecto Principal:**` y `**Descripción y Reglas:**`); cuando devuelva **varios hechizos**, DEBE presentar una lista o tabla resumida determinista con opción de solicitar el detalle completo, indicando explícitamente cualquier campo ausente en la fuente sin inventar valores.
- **FR-021**: El agente DEBE gestionar ventanas de contexto de ~8k en modelos locales ligeros mediante presupuesto por bloques, detección de continuidad vs. nuevo tema entre turnos y persistencia de resúmenes/estado en MongoDB (`session_summaries`), restringiendo la adopción de modelos con mayor ventana de contexto a criterios medibles de memoria y latencia.
- **FR-022**: El sistema DEBE proveer una herramienta de búsqueda bajo demanda sobre el historial de la conversación/hilo (`HistorySearchTool`) estrictamente aislada por `session_key` / usuario / hilo en MongoDB para recuperar turnos anteriores relevantes cuando el jugador haga referencia a ellos.
- **FR-023**: La creación guiada de personajes (`character_flow`) DEBE ejecutarse como un **workflow por nodos** (pasos ordenados y validados contra los catálogos/reglas de MongoDB/Qdrant), permitiendo también actualizaciones directas cuando el jugador especifique campos explícitos en un turno.
- **FR-024**: El sistema DEBE persistir en MongoDB y exponer operaciones aisladas por propietario (`owner_user_id` / `session_key`) para **fichas de personaje** (`characters`), **campañas** (`campaigns`) y **notas/información guardada** (`saved_notes`).
- **FR-025**: El código en Python DEBE controlar dinámicamente los parámetros de inferencia en cada llamada a `OllamaLLMClient.generate()` / `generate_with_tools()` sobre el modelo único (`rol-qwen3:latest`, ~8.2B `Q3_K_M`, `num_ctx = 8192`), aplicando **perfiles de inferencia por tipo de tarea** sin añadir nuevos modelos:
  - **Perfil corto / estructurado / enrutado** (clasificación, planificación CSV, reescritura, extracción estructurada, verificación de fidelidad): `temperature=0.0`, `think=False` y `num_predict` acotado cuando aplique.
  - **Perfil conversacional / respuesta abierta o elaborada** (saludos naturales, redacción RAG didáctica, asistencia de creación de personajes): temperatura baja controlada (`> 0.0`, p. ej. `OLLAMA_TEMPERATURE` o `0.2`–`0.3`), `think` según configuración/perfil y parámetros opcionales en `options` (`num_predict`, `repeat_penalty`, `top_k`, `top_p`, y `num_ctx <= 8192`).
  - **Estabilidad de `num_ctx`**: `num_ctx` NO DEBE variarse constantemente entre llamadas para evitar reasignaciones de memoria e invalidación de *KV cache* en Ollama; solo debe enviarse cuando el código lo requiera explícitamente dentro del límite `8192`.
  - **Reconciliación de envoltorios deterministas**: `DeterministicLLMClient` NO DEBE anular la `temperature` (ni `think` / `options`) decidida explícitamente por el código para un perfil distinto, aplicando `temperature=0.0` únicamente como respaldo cuando el llamador no especifique temperatura.

### Key Entities *(include if feature involves data)*

- **Estado de Consulta del Agente**: Representa el contexto de ejecución de un turno de usuario, incluyendo el identificador de sesión, la intención detectada (saludo, consulta de dominio, creación de personaje, fuera de dominio), la consulta original, los fragmentos recuperados de Qdrant con sus puntajes de relevancia, el contexto recuperado de MongoDB, las fuentes extraídas y la respuesta final generada por Ollama o el mensaje de corte/ausencia de información.
- **Sesión de Conversación**: Registro persistente en MongoDB vinculado a una clave única normalizada `session_key` (`discord:thread:<id>`, `discord:dm:<id>`, `admin:<session_id>`) que conserva la ventana reciente de mensajes intercambiados para mantener la continuidad multi-turno con Ollama.
- **Ficha de Personaje**: Registro persistente en MongoDB asociado en relación 1:1 activa a una sesión (`session_key`) que almacena el progreso y las selecciones validadas del personaje actual (raza o linaje, atributos, talentos, rasgos positivos/negativos, profesión, hechizos y aptitudes heroicas), pudiendo archivarse o reemplazarse al confirmar el inicio de uno nuevo.
- **Campaña (`Campaign`)**: Registro persistente en MongoDB perteneciente a un usuario propietario (`owner_user_id`) y vinculado a un hilo privado (`session_key`), con título, descripción, estado, personajes vinculados y notas asociadas.
- **Nota Guardada (`SavedNote`)**: Registro persistente en MongoDB perteneciente a un usuario propietario (`owner_user_id`) y opcionalmente vinculado a una campaña o sesión, para guardar información de partida consultable bajo demanda.
- **Resumen de Sesión (`SessionSummary`)**: Registro persistente en MongoDB por `session_key` que compacta turnos antiguos para respetar el presupuesto de contexto de ~8k tokens sin perder continuidad.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de los saludos de prueba reciben una respuesta natural generada por el LLM dentro del flujo conversacional sin ser bloqueados por falta de resultados en Qdrant.
- **SC-002**: El 100% de las consultas informativas o de reglas válidas pasan por la etapa de recuperación en Qdrant y/o consulta en MongoDB antes de que el LLM redacte la respuesta.
- **SC-003**: El 100% de las consultas fuera del dominio de Qdrant y MongoDB son rechazadas sin responder al tema externo, y el 100% de las consultas sin respaldo suficiente o con vacíos de información producen una respuesta explícita indicando que no se dispone de esa información, sin rellenar vacíos con conocimiento externo.
- **SC-004**: El 100% de las respuestas generadas sobre reglas, hechizos, rasgos o aptitudes heroicas incluyen al menos una cita a la fuente presente en los metadatos recuperados de Qdrant y presentan cero contaminación de sistemas externos en las pruebas de evaluación.
- **SC-005**: El 100% de los datos de ficha de personaje y el historial reciente de conversación en MongoDB permanecen íntegros y disponibles para continuar la sesión inmediatamente después de reiniciar el servicio.
- **SC-006**: Las comprobaciones de estado del servicio y los rechazos deterministas previos a la generación responden en menos de 500 ms incluso mientras una petición de inferencia hacia Ollama está en curso.
- **SC-007**: El 100% de las consultas sobre mecánicas de clase o reglas generales documentadas en Markdown conservan sus fragmentos narrativos de Qdrant dentro del presupuesto `RAG_CONTEXT_MAX_CHARS` sin ser desplazados por filas no coincidentes de catálogos CSV.

## Assumptions

- El corpus del manual ya se encuentra procesado e indexado en Qdrant (conectado siempre por URI) con los metadatos de fuente requeridos (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`) según la especificación de la fase anterior.
- La persistencia de sesiones y fichas de personaje se conecta siempre a través de la URI de MongoDB configurada por entorno, sin utilizar bases de datos en archivos JSON locales ni exponer credenciales en la documentación.
- El servicio de Ollama se ejecuta localmente y su dirección y modelo se proporcionan exclusivamente mediante variables de entorno (`.env`), sin valores por defecto ni identificadores hardcodeados en el código fuente.
- Para mantener la eficiencia de la ventana de contexto del LLM de Ollama en conversaciones largas, la carga del historial desde MongoDB utiliza una ventana acotada de turnos recientes además del estado estructurado de la ficha del personaje.
- El formato de clave de sesión distingue de forma determinista el origen de la conversación (`discord:thread:id`, `discord:dm:id`, `admin:session_id`) para evitar colisiones entre canales o plataformas.
- Ante ausencia total o parcial de información en Qdrant y MongoDB, la respuesta comunica explícitamente que no se dispone de esa información (manteniendo `"No tengo datos sobre esa consulta en el manual"` como respuesta estándar cuando no existen fragmentos relevantes en Qdrant ni datos aplicables en MongoDB).
