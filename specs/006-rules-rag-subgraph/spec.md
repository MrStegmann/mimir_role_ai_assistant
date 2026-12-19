# Feature Specification: Flujo de Consultas al Manual — El Gran Libro de las Cosas

**Feature Branch**: `006-rules-rag-subgraph`

**Created**: 2026-12-04

**Status**: Draft

**Input**: User description: "Grafo de Consultas al Manual — El Gran Libro de las Cosas: flujo dedicado exclusivamente a consultas de reglas y lore con filtro estricto de dominio, reescritura de consulta aislada por turno, recuperación con umbral de similitud, generación anclada sin historial previo, verificación de fidelidad documental con hasta un reintento controlado y rechazo determinista seguro."

## Clarifications

### Session 2026-12-04

- Q: ¿Cómo debe integrarse este flujo de consultas de reglas y lore con las demás capacidades actuales del asistente (como saludos, mensajes de ayuda y la creación guiada de personajes)? → A: Subgrafo dedicado exclusivamente a reglas y lore, invocado desde un enrutador superior que gestiona por separado saludos, ayuda y creación de personajes.
- Q: La descripción inicial menciona ejecutar el modelo local mediante Ollama, mientras que la constitución vigente del proyecto exige el modelo local `Qwen/Qwen2.5-0.5B-Instruct` sin Ollama; ¿cómo debemos resolver esta diferencia antes de pasar a la fase de planificación técnica? → A: *(Actualizado en 2026-12-17 por Constitución v4.0.0)* El motor de inferencia unificado de `api-agent` es **Ollama** (`OLLAMA_BASE_URL` y `OLLAMA_MODEL` exclusivamente en `.env`), manteniendo la costura `LLMClient`.
- Q: ¿Cómo resolver la rigidez de cortes, la temperatura `0.0` en generación conversacional y la latencia por múltiples llamadas encadenadas al LLM? → A: *(Actualizado en 2026-12-17)* Reducir llamadas redundantes al LLM en consultas directas (reescritura opcional solo ante referencias implícitas y auditoría ligera/saltable en respuestas deterministas de hechizos), permitir tono natural cercano y colaborativo en español con temperatura baja controlada (`> 0.0`) en redacción conversacional, aplicar formato Markdown determinista para 1 hechizo vs. lista resumida para varios, y explicar qué sí consta en la evidencia y qué no ante vacíos parciales.
- Q: ¿La respuesta final que recibe el jugador debe incluir siempre una cita explícita de la fuente y sección del manual consultada, o basta con que la respuesta supere la verificación de fidelidad sin exigir citas visibles? → A: No exigir citas visibles en el texto al jugador; priorizar una explicación didáctica natural respaldada por la auditoría interna.
- Q: ¿Qué debe recibir el jugador si el repositorio documental del manual o el servicio de inferencia no responden temporalmente, agotan su tiempo de espera o devuelven una salida estructurada inválida? → A: Devolver un mensaje determinista diferenciado de indisponibilidad temporal pidiendo reintentar más tarde (separado del mensaje de información insuficiente en el manual).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consulta de Reglas y Lore con Respuesta Verificada (Priority: P1)

Como jugador de *El Gran Libro de las Cosas*, quiero hacer preguntas sobre reglas, mecánicas, atributos, profesiones, magia, estados o lore del manual y recibir una explicación cercana, clara, didáctica y concisa que esté respaldada exclusivamente por el contenido oficial del manual, para resolver dudas de partida con total confianza y sin riesgo de reglas inventadas.

**Why this priority**: Es el propósito principal del flujo de consultas. Sin respuestas fieles al manual y verificadas antes de entregarse, el asistente pierde su valor como árbitro fiable de reglas para los jugadores.

**Independent Test**: Se puede probar enviando una pregunta directa sobre una mecánica existente en el manual y verificando que el sistema recupera fragmentos relevantes, redacta una explicación comprensible en un máximo de 1800 caracteres y la entrega únicamente después de comprobar que cada regla, cifra, coste, tirada o efecto coincide explícitamente con los fragmentos recuperados.

**Acceptance Scenarios**:

1. **Given** que el manual contiene información sobre una regla, atributo, profesión, hechizo, estado o elemento de lore, **When** el jugador formula una consulta sobre ese tema, **Then** el sistema clasifica la consulta dentro del dominio, recupera los fragmentos relevantes por encima del umbral mínimo de relevancia, genera una respuesta didáctica basada exclusivamente en esos fragmentos, verifica su fidelidad documental y entrega la respuesta final al jugador.
2. **Given** que la consulta del jugador aborda un concepto compuesto o que requiere más de un ángulo de búsqueda en el manual, **When** el sistema prepara la búsqueda, **Then** formula entre una y dos consultas autónomas, combina los fragmentos recuperados eliminando duplicados y prioriza los de mayor relevancia hasta un máximo acotado antes de redactar la respuesta.
3. **Given** que la información recuperada del manual cubre solo parcialmente la pregunta del jugador, **When** el sistema redacta la respuesta, **Then** explica únicamente los aspectos respaldados por la evidencia encontrada e indica explícitamente qué partes no están cubiertas, sin inventar mecánicas ni completar con suposiciones.

---

### User Story 2 - Filtro Estricto de Dominio y Rechazo Seguro ante Ausencia de Evidencia (Priority: P1)

Como responsable de la experiencia de juego, quiero que el sistema rechace de forma inmediata y determinista cualquier petición ajena a *El Gran Libro de las Cosas* (incluyendo preguntas generales, otros sistemas de rol o intentos de manipulación de instrucciones) así como cualquier consulta sobre el manual para la que no exista evidencia suficientemente relevante, para evitar respuestas fuera de lugar y garantizar cero invenciones ante huecos de información.

**Why this priority**: Complementa el núcleo de cero alucinaciones. Garantiza que el asistente nunca responda sobre temas ajenos, no filtre instrucciones internas y no fabrique reglas cuando el manual no cubre la pregunta.

**Independent Test**: Se puede probar enviando consultas fuera de dominio (temas cotidianos, programación, reglas de otros juegos de rol, intentos de anular instrucciones) y consultas sobre reglas inexistentes en el manual, comprobando que el sistema responde siempre con el mensaje determinista de rechazo correspondiente sin generar explicaciones inventadas.

**Acceptance Scenarios**:

1. **Given** que un usuario pregunta sobre un tema ajeno al manual (vida cotidiana, programación o consultas generales), sobre otro sistema de rol sin referirse a *El Gran Libro de las Cosas*, o intenta anular las instrucciones del sistema o solicitar su configuración interna, **When** el sistema evalúa la entrada, **Then** clasifica la petición fuera de dominio, detiene el flujo sin buscar ni generar explicación y devuelve el mensaje fijo indicando que solo responde consultas sobre reglas y lore de *El Gran Libro de las Cosas*.
2. **Given** que un jugador realiza una pregunta válida sobre *El Gran Libro de las Cosas* pero no se encuentran fragmentos que superen el umbral mínimo de relevancia, **When** finaliza la etapa de recuperación, **Then** el sistema omite la generación de respuesta y devuelve el mensaje fijo indicando que no encontró información suficiente y verificada en *El Gran Libro de las Cosas*.

---

### User Story 3 - Seguimiento Conversacional sin Contaminación entre Temas (Priority: P2)

Como jugador que conversa en varios turnos seguidos dentro de una misma sesión, quiero poder hacer preguntas de seguimiento con referencias implícitas (por ejemplo, "¿y cómo se recupera?") y también cambiar bruscamente de tema (por ejemplo, pasar de *Karma* a *Cordura*) sin que el sistema mezcle reglas del tema anterior en la nueva respuesta ni cruce conversaciones de otros jugadores o canales.

**Why this priority**: En partidas reales los jugadores encadenan preguntas breves y cambian de tema con frecuencia. Resolver referencias implícitas mejora la naturalidad, mientras que aislar el historial durante la redacción y la auditoría impide la contaminación cruzada entre mecánicas distintas.

**Independent Test**: Se puede probar ejecutando una secuencia de turnos en una misma sesión: primero una pregunta sobre un tema A, después una pregunta de seguimiento con pronombre implícito sobre A, y a continuación una pregunta explícita sobre un tema B; verificando que la segunda hereda el contexto de A para buscar, mientras la tercera busca, redacta y verifica exclusivamente sobre B sin mencionar reglas de A.

**Acceptance Scenarios**:

1. **Given** una sesión con turnos recientes sobre una mecánica concreta (por ejemplo, *Karma*), **When** el jugador pregunta en el siguiente turno "¿y cómo se recupera?", **Then** el sistema utiliza únicamente los últimos turnos limpios (entre 2 y 4, sin fragmentos previos del manual) para reformular una consulta autónoma referida a la recuperación de *Karma* y responde con base exclusiva en la evidencia recuperada para esa consulta.
2. **Given** una sesión cuyo turno anterior trató sobre *Karma*, **When** el jugador pregunta en el turno actual sobre *Cordura*, **Then** el sistema ignora el tema anterior al construir la búsqueda y ejecuta tanto la generación como la verificación de fidelidad sin acceso al historial conversacional, evitando cualquier mezcla entre *Karma* y *Cordura*.
3. **Given** dos jugadores distintos o un mismo jugador en dos canales o hilos diferentes interactuando de forma simultánea, **When** cada uno formula consultas en su propia conversación, **Then** el estado de cada sesión permanece estrictamente aislado y nunca comparte historial ni evidencia recuperada con otra sesión.

---

### User Story 4 - Verificación de Fidelidad Documental y Reintento Controlado (Priority: P2)

Como jugador y administrador del asistente, quiero que cada borrador de respuesta pase por una auditoría estricta frente a los fragmentos recuperados y que, si se detecta alguna afirmación sin respaldo, el sistema intente corregirla una sola vez antes de abortar hacia un rechazo seguro, para maximizar la precisión sin entrar en bucles costosos ni entregar datos no verificados.

**Why this priority**: Incluso con instrucciones estrictas, una primera redacción puede introducir matices, cifras o efectos no presentes en la evidencia. Un ciclo de verificación con un único reintento dirigido corrige desvíos recuperables y corta de forma segura cuando la evidencia no basta.

**Independent Test**: Se puede probar con casos donde el primer borrador incluya una cifra, requisito o efecto no respaldado por los fragmentos recuperados, verificando que: (1) la auditoría identifica las afirmaciones sin respaldo, (2) se ejecuta un único reintento de redacción con corrección obligatoria sobre esos puntos y mayor determinismo, (3) si el segundo borrador pasa la auditoría se entrega al jugador, y (4) si vuelve a fallar se devuelve el mensaje determinista de información insuficiente.

**Acceptance Scenarios**:

1. **Given** un borrador de respuesta generado en el primer intento que contiene una regla, cifra, modificador, coste, tirada, requisito o efecto no respaldado explícitamente por la evidencia recuperada, **When** se ejecuta la verificación de fidelidad documental, **Then** el sistema rechaza el borrador, lista las afirmaciones sin respaldo y ejecuta un segundo y último intento de generación instruyendo explícitamente corregir o eliminar esos puntos en modo estrictamente determinista.
2. **Given** que el segundo intento de generación elimina todas las afirmaciones sin respaldo y pasa la verificación de fidelidad documental, **When** concluye la verificación, **Then** el sistema entrega ese borrador corregido como respuesta final al jugador.
3. **Given** que el segundo intento de generación vuelve a fallar la verificación de fidelidad documental, **When** concluye la segunda verificación, **Then** el sistema detiene nuevos reintentos y devuelve el mensaje determinista seguro indicando que no se encontró información suficiente y verificada en *El Gran Libro de las Cosas*.

---

### Edge Cases

- **Consulta ambigua o demasiado corta sin historial previo**: Si el jugador escribe una consulta vaga sin turnos anteriores que la aclaren, la consulta se conserva tal cual para la búsqueda; si los resultados no superan el umbral mínimo de relevancia, se responde con el rechazo determinista de información insuficiente.
- **Reescritura vacía o malformada**: Si el paso de reformulación de consulta no produce ninguna consulta válida, el sistema recurre a la pregunta original depurada del jugador como consulta única de búsqueda.
- **Resultados duplicados entre consultas autónomas**: Cuando se generan dos consultas autónomas y ambas recuperan el mismo fragmento del manual, el sistema conserva una única instancia del fragmento y ordena el conjunto final por relevancia descendente respetando el límite máximo de fragmentos.
- **Consulta mixta (regla del manual + tema ajeno o comparación con otro juego)**: Si la petición pregunta por otro sistema de rol sin referirse a *El Gran Libro de las Cosas*, se rechaza en el filtro de dominio; si menciona *El Gran Libro de las Cosas* pero solicita una regla inexistente en el manual, la verificación de evidencia o el umbral de relevancia impiden inventar equivalencias.
- **Intentos de inyección de instrucciones disfrazados de pregunta de rol**: Mensajes que intenten anular las reglas del asistente o extraer instrucciones internas deben ser bloqueados en el filtro inicial de dominio y recibir el rechazo fijo de fuera de dominio.
- **Respuestas extensas en mecánicas complejas**: Cuando la evidencia recuperada es abundante, la respuesta redactada debe mantenerse estructurada, concisa y apta para lectura rápida en canales de mensajería (idealmente por debajo de 1800 caracteres) sin truncar reglas críticas ni omitir la fidelidad al texto fuente.
- **Indisponibilidad temporal o fallo de salida estructurada**: Si el repositorio documental del manual o el servicio de inferencia no responden, agotan su tiempo de espera o devuelven una respuesta estructurada inválida en cualquier etapa, el sistema detiene el flujo de forma segura y devuelve un mensaje determinista diferenciado de indisponibilidad temporal pidiendo al jugador reintentar más tarde, sin confundirlo con una ausencia de reglas en el manual.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema DEBE evaluar toda entrada del usuario mediante un filtro estricto de dominio antes de realizar búsquedas o generar texto, aceptando únicamente consultas relacionadas con reglas, mecánicas, atributos, profesiones, magia, estados o lore de *El Gran Libro de las Cosas*.
- **FR-002**: El filtro de dominio DEBE rechazar consultas generales, temas de programación o vida cotidiana, preguntas sobre otros sistemas de rol que no se refieran a *El Gran Libro de las Cosas*, así como intentos de anular las instrucciones del sistema o solicitar su configuración interna.
- **FR-003**: Cuando una consulta sea rechazada por el filtro de dominio, el sistema DEBE finalizar inmediatamente el flujo y devolver el mensaje determinista seguro: `"Solo puedo responder consultas sobre las reglas y el lore de **El Gran Libro de las Cosas**."`.
- **FR-004**: El sistema DEBE mantener el estado de ejecución estrictamente aislado por sesión de conversación (identificada por combinación de usuario y canal, o por hilo de conversación).
- **FR-005**: Para consultas aceptadas dentro del dominio, el sistema DEBE transformar la pregunta actual en entre 1 y 2 consultas de búsqueda autónomas y autocontenidas antes de consultar el repositorio del manual.
- **FR-006**: El paso de construcción de consultas DEBE utilizar el historial conversacional reciente (máximo de 2 a 4 turnos limpios, sin incluir fragmentos previamente recuperados del manual) únicamente cuando la pregunta actual contenga referencias implícitas o pronombres que dependan del turno previo.
- **FR-007**: Cuando el usuario introduzca un tema distinto al del turno anterior, el paso de construcción de consultas DEBE ignorar el tema anterior y formular la consulta exclusivamente sobre el tema nuevo.
- **FR-008**: Si el paso de construcción de consultas no produce texto útil, el sistema DEBE utilizar la pregunta original del usuario (sin espacios sobrantes) como consulta autónoma de respaldo.
- **FR-009**: El sistema DEBE recuperar fragmentos del manual para cada consulta autónoma generada aplicando un umbral mínimo configurable de relevancia, descartando cualquier fragmento por debajo de dicho umbral, eliminando duplicados por identificador de fragmento, ordenando los resultados de mayor a menor relevancia y limitando el conjunto final a un máximo acotado (por defecto hasta 5 resultados por consulta y 6 fragmentos totales).
- **FR-010**: Si la etapa de recuperación no devuelve ningún fragmento que supere el umbral mínimo de relevancia, el sistema DEBE omitir la generación de respuesta y devolver el mensaje determinista seguro de información insuficiente.
- **FR-011**: El paso de generación de respuesta DEBE redactar una explicación cercana, clara, didáctica, estructurada y concisa (idealmente por debajo de 1800 caracteres para su visualización en Discord), utilizando exclusivamente la información explícita en los fragmentos recuperados y sus metadatos de fuente y sección, sin exigir citas visibles obligatorias en el texto final entregado al jugador.
- **FR-012**: Tanto la generación de respuesta como la verificación de fidelidad documental DEBEN operar sin acceso al historial conversacional previo para evitar contaminación entre turnos y temas.
- **FR-013**: Cuando los fragmentos recuperados no cubran algún aspecto de la consulta, la respuesta generada DEBE señalarlo explícitamente sin completar vacíos con conocimiento externo, suposiciones ni reglas de otros juegos.
- **FR-014**: Todo borrador de respuesta generado DEBE someterse a una verificación estricta de fidelidad documental que compruebe si todas las reglas, cifras, costes, tiradas, modificadores, requisitos y efectos presentes en el borrador están explícitamente respaldados por los fragmentos recuperados.
- **FR-015**: Si la verificación de fidelidad documental aprueba el borrador, el sistema DEBE entregar dicho borrador como respuesta final al usuario.
- **FR-016**: Si la verificación de fidelidad documental detecta afirmaciones sin respaldo y el número de intentos de generación realizados es menor a 2, el sistema DEBE ejecutar exactamente un reintento adicional de generación proporcionando la lista de afirmaciones no respaldadas como instrucción obligatoria de corrección y reduciendo la variabilidad creativa a modo estrictamente determinista.
- **FR-017**: Si la verificación de fidelidad documental vuelve a rechazar el borrador tras el reintento permitido (2 intentos en total: 1 inicial y 1 reintento), el sistema DEBE detener el flujo y devolver el mensaje determinista seguro: `"No he encontrado información suficiente y verificada en **El Gran Libro de las Cosas** para responder con seguridad a esa consulta."`.
- **FR-018**: Los pasos de decisión, reescritura, control y verificación (`domain_filter`, `query_construction`, formato determinista de hechizos, `regenerate_once` y `fidelity_verify`) DEBEN operar con el perfil corto/estructurado (`temperature=0.0`, `think=False`, y `num_predict` acotado opcional), mientras que `generate_draft` DEBE utilizar el perfil conversacional/elaborado con temperatura baja controlada (`> 0.0`, p. ej. `0.2`–`0.3` o `OLLAMA_TEMPERATURE`), `think` según perfil/`OLLAMA_THINK` y `options` opcionales (`num_predict`, `repeat_penalty`, `top_k`, `top_p`, `num_ctx <= 8192` estable sin cambios constantes que invaliden *KV cache*) para ofrecer un tono natural, cercano y colaborativo en español sin sacrificar fidelidad. Asimismo, los envoltorios deterministas como `DeterministicLLMClient` NO DEBEN anular la temperatura o parámetros explícitos seleccionados por `generate_draft`.
- **FR-019**: Este flujo DEBE operar como un subflujo autocontenido dedicado exclusivamente a consultas de reglas, hechizos y lore, diseñado para ser invocado desde un enrutador superior que gestione de forma independiente saludos, mensajes de ayuda, búsqueda de historial y creación guiada de personajes por nodos.
- **FR-020**: Si el repositorio documental del manual o el servicio de inferencia presentan un error de disponibilidad, agotan el tiempo de espera o devuelven una salida estructurada inválida, el sistema DEBE abortar el flujo de forma controlada y devolver un mensaje determinista diferenciado de indisponibilidad temporal invitando al jugador a reintentar más tarde, distinto del mensaje de información insuficiente en el manual y del mensaje de fuera de dominio.
- **FR-021**: Para reducir latencia en modelos locales (~8k), el subgrafo DEBE omitir la llamada LLM de `query_construction` cuando la consulta sea autocontenida sin referencias implícitas, y aplicar el **formato Markdown determinista oficial** cuando la consulta resuelva **1 único hechizo** (o lista/tabla resumida determinista cuando devuelva varios hechizos), indicando explícitamente campos ausentes sin inventar.

### Key Entities *(include if feature involves data)*

- **Sesión de Consulta**: Contexto aislado asociado a una conversación específica (usuario y canal, o hilo) que encapsula la consulta actual, una ventana acotada de historial reciente limpio (máximo 2 a 4 turnos sin fragmentos del manual) y el estado transitorio del flujo.
- **Fragmento de Evidencia**: Unidad documental recuperada del manual oficial, compuesta por identificador único, puntuación de relevancia, texto del fragmento, fuente documental y sección correspondiente.
- **Decisión de Dominio**: Resultado de la evaluación inicial que determina si la consulta pertenece o no al universo y reglas de *El Gran Libro de las Cosas*, junto con una justificación breve y objetiva.
- **Conjunto de Consultas Autónomas**: Lista de 1 a 2 consultas autocontenidas derivadas de la pregunta actual del usuario (y del historial reciente solo ante referencias implícitas) para interrogar el repositorio del manual.
- **Veredicto de Fidelidad**: Resultado de la auditoría documental del borrador de respuesta frente a los fragmentos de evidencia, que indica si la respuesta está completamente respaldada y enumera las afirmaciones específicas sin soporte cuando falla.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de las consultas fuera de dominio (temas generales, otros juegos de rol e intentos de manipulación de instrucciones) en un conjunto de pruebas de validación son rechazadas en la etapa inicial con el mensaje determinista de fuera de dominio, sin ejecutar generación de explicaciones.
- **SC-002**: El 100% de las consultas válidas que no obtienen fragmentos por encima del umbral mínimo de relevancia finalizan con el mensaje determinista de información insuficiente sin invocar generación de respuesta.
- **SC-003**: El 100% de las respuestas entregadas como válidas en escenarios de prueba superan la verificación de fidelidad documental sin contener reglas, cifras, costes, tiradas ni efectos ausentes en la evidencia recuperada.
- **SC-004**: El 100% de los flujos con fallo en la verificación de fidelidad completan como máximo 2 intentos totales de generación (1 inicial y 1 reintento) antes de entregar una respuesta verificada o emitir el rechazo seguro, evitando bucles indefinidos.
- **SC-005**: En pruebas de conversación multiturno con cambios bruscos de tema (por ejemplo, pasar de una mecánica a otra distinta), el 100% de las respuestas del nuevo tema están libres de reglas o menciones arrastradas del tema anterior, y al menos el 90% de las preguntas de seguimiento con referencia implícita resuelven correctamente el tema previo.
- **SC-006**: Al menos el 95% de las respuestas aprobadas se mantienen por debajo de 1800 caracteres con estructura clara y tono didáctico adecuado para lectura en canales de Discord.

## Assumptions

- El repositorio documental de *El Gran Libro de las Cosas* ya se encuentra indexado con fragmentos que incluyen metadatos de fuente y sección, y expone búsqueda semántica con puntuación de relevancia.
- El idioma principal de interacción, del manual y de las respuestas del asistente es el español.
- El historial conversacional reciente proporcionado a cada ejecución del flujo ya viene limpio (únicamente mensajes de usuario y respuestas finales, sin fragmentos recuperados del manual) y gestionado por la capa de sesión que invoca este flujo.
- Los valores por defecto de los parámetros operativos (ventana de 2 a 4 turnos de historial, umbral mínimo de relevancia alrededor de 0,48 ajustable entre 0,45 y 0,55, hasta 5 fragmentos por consulta, máximo 6 fragmentos totales y máximo 2 intentos de generación) podrán configurarse mediante parámetros de entorno o configuración durante la fase de diseño técnico sin alterar el contrato funcional.
- El subflujo utiliza el motor local **Ollama** configurado exclusivamente en `.env` (`OLLAMA_BASE_URL` y `OLLAMA_MODEL`, operando sobre el modelo único `rol-qwen3:latest` ~8.2B `Q3_K_M` con `num_ctx = 8192`, sin añadir modelos adicionales) vía `LLMClient` / `OllamaLLMClient` conforme a la Constitución v4.0.0.
