# Feature Specification: Bot de Discord, Seguridad y Gestión de Hilos Privados

**Feature Branch**: `003-discord-bot-security-threads`

**Created**: 2026-11-27

**Last Updated**: 2026-12-17

**Status**: Draft

**Input**: User description: "Keep `docs/scrum/sprint-3/TODO` as a context for specify" | Update (2026-12-17, Constitución v4.0.0): "Reconciliar Discord con `api-agent`: todas las consultas de reglas, hechizos, creación de personajes y gestión de fichas/campañas/notas pasan por `api-agent` (eliminando la conexión directa a Ollama desde Discord), conservando las validaciones de `GUILD_ID`, `PLAYER_ROLE_ID`, `SPECIALIZED_CHANNEL_ID`, cola FIFO, rate limiting y splitter `> 2000` chars. Restringir creación/guardado/gestión de fichas, campañas y notas a slash commands ejecutados en `SPECIALIZED_CHANNEL_ID` que abran o vinculen hilos privados exclusivos para el usuario creador."

## Clarifications

### Session 2026-11-27

- Q: When an unauthorized user sends a Direct Message to the bot, how should the bot respond? → A: Reply with a brief, generic access-denied message (without revealing internal server or role details) and block backend calls.
- Q: How should authorized players start a new private thread in the specialized channel? → A: Via slash commands restricted to `SPECIALIZED_CHANNEL_ID` (originalmente `/asistente`, ampliado en v4.0.0 a los comandos de gestión de fichas, campañas y notas).
- Q: How should the bot handle a new message sent by the same player in a thread or DM while their previous query is still being processed? → A: Queue messages per session and process them sequentially in arrival order.
- Q: How should Direct Message (DM) conversations from an authorized player be identified and persisted as sessions compared to private threads? → A: Use a persistent per-user DM session identifier (same session model as private threads).

### Session 2026-12-02 (Superada por v4.0.0)

- Q: ¿El bot de Discord debe conectarse directamente al servicio local de Ollama (reemplazando la llamada a `api-agent`), o seguir comunicándose con `api-agent` para que sea este quien consuma Ollama? → A: *(Superada en 2026-12-17 por Constitución v4.0.0)* La conexión directa a Ollama dejó sin uso el grafo LangGraph, `rules_rag`, Qdrant y `character_flow`. En v4.0.0 se restablece el flujo unificado `discord-bot` → `api-agent`.

### Session 2026-12-17 (Reconciliación v4.0.0)

- Q: ¿Cómo debe comunicarse `discord-bot` para responder consultas de reglas, hechizos, creación de personajes y gestión de fichas/campañas/notas? → A: Exclusivamente a través de `api-agent` (`AGENT_API_URL` y `AGENT_API_TIMEOUT_SECONDS` en `.env`), prohibiendo llamadas directas desde `discord-bot` hacia Ollama.
- Q: ¿Dónde y cómo pueden ejecutarse las acciones de creación, guardado y gestión de fichas de personaje, campañas e información/notas? → A: Únicamente mediante comandos slash autorizados ejecutados en `SPECIALIZED_CHANNEL_ID`, creando o vinculando hilos privados (`ChannelType.private_thread`, `invitable=False`) exclusivos para el usuario creador y rechazando accesos de terceros.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Guardia de Seguridad para Mensajes Directos (Priority: P1)

Como administrador del servidor de Discord, quiero que el bot solo responda mensajes directos (DM) de usuarios que pertenezcan al servidor configurado y posean el rol de jugador autorizado, rechazando localmente cualquier petición no autorizada antes de contactar con el LLM, para evitar accesos indebidos y consumo innecesario de recursos de inferencia local.

**Why this priority**: Es la barrera de seguridad principal del bot. Sin control de acceso en mensajes directos, cualquier usuario externo o miembro sin permisos podría consumir recursos de cómputo local e interactuar con el asistente.

**Independent Test**: Se puede probar enviando mensajes directos al bot desde tres perfiles distintos (un usuario externo al servidor, un miembro del servidor sin el rol autorizado y un miembro con el rol autorizado) y verificando que solo el tercero genera una consulta hacia el LLM configurado.

**Acceptance Scenarios**:

1. **Given** un usuario que no pertenece al servidor configurado, **When** envía un mensaje directo al bot, **Then** el bot rechaza la petición localmente con un aviso breve de acceso denegado y no envía ninguna consulta al LLM.
2. **Given** un usuario que pertenece al servidor configurado pero no tiene el rol de jugador autorizado, **When** envía un mensaje directo al bot, **Then** el bot rechaza la petición localmente y no envía ninguna consulta al LLM.
3. **Given** un usuario que pertenece al servidor configurado y posee el rol de jugador autorizado, **When** envía un mensaje directo al bot, **Then** el bot valida su autorización y procesa su consulta normalmente hacia el LLM.

---

### User Story 2 - Creación y Aislamiento de Hilos Privados en Canal Especializado (Priority: P1)

Como jugador con el rol autorizado, quiero iniciar una sesión privada con el asistente desde el canal especializado del servidor para que el bot cree un hilo privado visible únicamente para mí y para el bot, registrando la sesión de forma persistente y manteniendo la conversación aislada por hilo, para poder crear mi personaje o hacer consultas extensas sin saturar el chat general ni exponer mi ficha a otros jugadores.

**Why this priority**: Es el flujo principal de uso dentro del servidor de Discord y garantiza la privacidad de las fichas de personaje y el aislamiento de cada sesión de jugador.

**Independent Test**: Se puede probar invocando el punto de entrada del asistente en el canal especializado con un jugador autorizado, comprobando la creación del hilo privado, el registro persistente de la sesión, el mensaje de bienvenida y que los mensajes enviados por otro usuario dentro del mismo hilo son ignorados por el bot.

**Acceptance Scenarios**:

1. **Given** un jugador con el rol autorizado en el canal especializado, **When** ejecuta el comando `/asistente`, **Then** el bot crea un hilo privado no invitable, añade únicamente al jugador solicitante, registra la asociación entre hilo y jugador de forma persistente, envía un mensaje de bienvenida dentro del hilo y confirma al jugador de forma privada que su sesión está lista.
2. **Given** un usuario sin el rol de jugador autorizado o fuera del canal especializado, **When** intenta iniciar una sesión privada con el asistente, **Then** el bot deniega la acción con un aviso privado y no crea ningún hilo.
3. **Given** un hilo privado activo asociado a un jugador propietario, **When** otro usuario (incluido un moderador o administrador que acceda al hilo) escribe un mensaje en dicho hilo, **Then** el bot ignora el mensaje y no lo envía al LLM ni altera el estado de la sesión.
4. **Given** un mismo jugador con dos hilos privados distintos, **When** envía consultas en cada hilo, **Then** cada hilo mantiene su historial y contexto de conversación completamente independientes.

---

### User Story 3 - Integración Unificada con `api-agent` Configurada Exclusivamente por Entorno (Priority: P1)

Como operador y jugador del servidor de Discord, quiero que el bot enrute todas las consultas autorizadas (reglas, hechizos, creación de personajes y gestión de fichas/campañas/notas) hacia el servicio **`api-agent`** configurado exclusivamente mediante variables de entorno en `.env` (`AGENT_API_URL` y `AGENT_API_TIMEOUT_SECONDS`) sin valores hardcodeados en el código, para aprovechar el grafo LangGraph, `rules_rag`, Qdrant, `character_flow` y la persistencia unificada en MongoDB.

**Why this priority**: Es el núcleo de integración del sistema: elimina la desconexión entre Discord y el backend RAG/agente, garantizando que los jugadores reciban respuestas verificadas contra el manual y puedan gestionar su progreso de forma persistente.

**Independent Test**: Se puede probar configurando `AGENT_API_URL` únicamente en `.env`, verificando que no existen URLs ni credenciales hardcodeadas en `discord/src/`, arrancando el bot junto con `api-agent` y enviando una consulta autorizada en Discord para confirmar que se invoca `POST /agent/query` y se entrega la respuesta en Discord.

**Acceptance Scenarios**:

1. **Given** que `AGENT_API_URL` está definida con una URL válida en `.env` y el servicio `api-agent` está operativo, **When** un jugador autorizado envía una consulta en un DM o hilo privado, **Then** el bot envía la petición a `api-agent` (`POST /agent/query`) con su `session_key` y entrega la respuesta en Discord sin conectarse directamente a Ollama.
2. **Given** que `AGENT_API_URL` falta o está vacía en `.env`, **When** se intenta iniciar el bot, **Then** el arranque falla inmediatamente con un error de configuración claro, sin recurrir a valores hardcodeados ni valores por defecto en el código base.
3. **Given** el código base de `discord/`, **When** se audita el flujo de consultas, **Then** no existen llamadas directas desde el bot hacia Ollama ni secretos/URLs hardcodeados.

---

### User Story 6 - Comandos Exclusivos en Canal Especializado para Fichas, Campañas y Notas en Hilos Privados (Priority: P1)

Como jugador autorizado, quiero que las funciones de creación, guardado y gestión de fichas de personaje, campañas e información/notas estén disponibles únicamente mediante comandos slash ejecutados en el canal especializado (`SPECIALIZED_CHANNEL_ID`), abriendo o vinculando un hilo privado exclusivo para mí, para mantener mis datos de partida aislados y protegidos frente a terceros.

**Why this priority**: Evita que las acciones de escritura/gestión de estado se ejecuten desde canales públicos o DMs no estructurados y garantiza que cada hilo privado pertenezca exclusivamente al usuario creador.

**Independent Test**: Se puede probar invocando los comandos de ficha, campaña y notas dentro y fuera de `SPECIALIZED_CHANNEL_ID`, con usuario autorizado y no autorizado, y comprobando que solo un jugador autorizado en `SPECIALIZED_CHANNEL_ID` obtiene un hilo privado exclusivo (`invitable=False`) vinculado a su usuario y que cualquier tercero es rechazado.

**Acceptance Scenarios**:

1. **Given** un jugador con el rol autorizado en `SPECIALIZED_CHANNEL_ID`, **When** ejecuta un comando de creación/gestión de ficha, campaña o guardado de notas/información, **Then** el bot crea o vincula un hilo privado no invitable exclusivo para ese usuario creador, registra la propiedad en `discord_threads` y enruta la acción hacia `api-agent`.
2. **Given** un jugador intenta ejecutar un comando de creación/guardado/gestión de fichas, campañas o notas fuera de `SPECIALIZED_CHANNEL_ID` (p. ej. en otro canal o en DM), **When** invoca el comando, **Then** el bot rechaza la acción con un aviso efímero sin modificar datos ni crear hilos.
3. **Given** un hilo privado vinculado a una ficha, campaña o nota de un usuario creador, **When** otro usuario intenta interactuar o invocar acciones sobre ese hilo, **Then** el bot rechaza o ignora la petición preservando el aislamiento exclusivo del creador.

---

### User Story 4 - Comunicación Asíncrona, Indicador de Espera y Manejo de Errores (Priority: P2)

Como jugador, quiero ver un indicador visual de que el asistente está procesando mi consulta mientras el LLM local genera la respuesta y recibir avisos claros si ocurre algún problema temporal, para tener una experiencia fluida en Discord sin sentir que el bot se ha quedado bloqueado.

**Why this priority**: La inferencia local en Ollama puede tardar varios segundos; sin retroalimentación visual ni manejo elegante de fallos, el jugador no sabe si su mensaje fue recibido o si el hilo quedó inutilizable tras un error.

**Independent Test**: Se puede probar enviando una consulta válida y verificando la aparición del indicador "escribiendo..." durante el tiempo de espera, así como simulando un fallo, indisponibilidad de Ollama o tiempo de espera agotado y comprobando que el hilo sigue operativo para la siguiente consulta.

**Acceptance Scenarios**:

1. **Given** una consulta válida de un jugador autorizado (en DM o en su hilo privado), **When** el bot espera la respuesta del LLM, **Then** Discord muestra el indicador "escribiendo..." de forma continua sin bloquear otras conversaciones concurrentes.
2. **Given** que el servicio local de Ollama tarda más del tiempo límite configurado, no está disponible, devuelve un error de servicio o aplica limitación de tasa, **When** falla la petición, **Then** el bot informa al jugador con un mensaje amigable y claro, y permite enviar nuevas consultas a continuación sin reiniciar el hilo ni el bot.

---

### User Story 5 - Formateo y División Inteligente de Respuestas Largas (Priority: P2)

Como jugador, quiero recibir respuestas extensas del LLM (como reglas detalladas, tablas o listas de hechizos) divididas en mensajes consecutivos bien formateados cuando superen el límite de caracteres de Discord, para poder leer toda la información completa sin errores de envío ni bloques de formato rotos.

**Why this priority**: Discord rechaza cualquier mensaje que supere los 2000 caracteres y las respuestas generadas por el LLM suelen ser extensas; sin división inteligente, las respuestas largas fallarían o llegarían truncadas.

**Independent Test**: Se puede probar enviando respuestas simuladas de más de 4000 caracteres con párrafos, listas y bloques de código/formato Markdown, verificando que ningún fragmento supera los 2000 caracteres y que todos los bloques de formato quedan correctamente cerrados y reabiertos.

**Acceptance Scenarios**:

1. **Given** una respuesta del LLM de 2000 caracteres o menos, **When** el bot la envía a Discord, **Then** se entrega en un único mensaje sin modificaciones innecesarias.
2. **Given** una respuesta del LLM superior a 2000 caracteres, **When** el bot la prepara para Discord, **Then** la divide en fragmentos secuenciales de máximo 2000 caracteres priorizando saltos de párrafo y saltos de línea sin partir palabras cuando sea posible.
3. **Given** una respuesta larga que contiene bloques de formato delimitados por triple acento grave (` ``` `) que cruzan el punto de corte, **When** el bot divide el mensaje, **Then** cierra el bloque al final del fragmento actual y lo reabre al inicio del siguiente manteniendo el formato válido en Discord.

---

### Edge Cases

- ¿Qué ocurre si un jugador pierde el rol de jugador autorizado mientras ya tiene un hilo privado abierto? El bot debe volver a comprobar la membresía y el rol en cada mensaje antes de reenviar la consulta al LLM.
- ¿Qué ocurre si un usuario escribe en un hilo del canal especializado que no fue creado ni registrado por el bot como sesión del asistente? El bot ignora el mensaje para no interferir con hilos ajenos.
- ¿Qué ocurre si `OLLAMA_BASE_URL` o `OLLAMA_MODEL` no están definidas o tienen un valor vacío en `.env` al arrancar el bot? El sistema rechaza el arranque inmediatamente con un mensaje de error de validación explícito, sin aplicar ningún valor por defecto hardcodeado en el código.
- ¿Qué ocurre si la instancia local de Ollama no está arrancada, la dirección en `OLLAMA_BASE_URL` es inalcanzable o el modelo especificado en `OLLAMA_MODEL` no está instalado en Ollama? El bot captura el error de conexión o de modelo no encontrado, muestra un aviso claro al jugador en Discord sin exponer detalles internos sensibles y mantiene la sesión operativa para consultas posteriores.
- ¿Qué ocurre si el LLM devuelve una respuesta vacía o solo espacios en blanco? El bot evita enviar un mensaje vacío a Discord (que sería rechazado) e informa al jugador con un aviso amigable para reintentar.
- ¿Qué ocurre si una sola línea o bloque continuo supera por sí solo los 2000 caracteres sin saltos de línea? El divisor debe aplicar un corte seguro respetando el límite máximo de 2000 caracteres (incluyendo los delimitadores de cierre/reapertura de bloques si aplica) para garantizar que Discord acepte el envío.
- ¿Qué ocurre si el jugador envía mensajes mientras el LLM aún está procesando una consulta anterior en la misma sesión? El bot encola los mensajes por sesión y los procesa secuencialmente en orden de llegada, evitando condiciones de carrera sin bloquear otras sesiones concurrentes.
- ¿Qué ocurre si el canal padre tiene permisos mal configurados que permiten a los jugadores gestionar hilos? La guía de configuración del servidor debe indicar explícitamente la restricción de gestionar hilos para el rol de jugador, asegurando la privacidad entre jugadores.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El bot DEBE habilitar los permisos de escucha necesarios en Discord para inspeccionar miembros del servidor y el contenido de los mensajes recibidos.
- **FR-002**: Ante cualquier mensaje directo (DM), el bot DEBE verificar que el autor pertenece al servidor configurado y posee el rol de jugador autorizado antes de realizar cualquier llamada al LLM.
- **FR-003**: Si la verificación de pertenencia al servidor o de rol falla en un mensaje directo, el bot DEBE rechazar la petición localmente con una respuesta breve de acceso denegado sin generar tráfico hacia el LLM.
- **FR-004**: El bot DEBE restringir los comandos slash (`/asistente` y los comandos de creación/guardado/gestión de fichas, campañas y notas) al `SPECIALIZED_CHANNEL_ID` configurado y únicamente a usuarios con el rol de jugador autorizado (`PLAYER_ROLE_ID`) en `GUILD_ID`.
- **FR-005**: Al activar un comando en `SPECIALIZED_CHANNEL_ID`, el bot DEBE crear (o vincular si así lo indica el comando para una entidad propia) un hilo privado no invitable por terceros (`invitable=False`), añadir exclusivamente al usuario creador, registrar la relación entre identificador de hilo, propietario y propósito en MongoDB (`discord_threads`), enviar un mensaje de bienvenida dentro del hilo y responder de forma efímera al solicitante.
- **FR-006**: El bot DEBE escuchar mensajes únicamente en mensajes directos autorizados y en hilos privados registrados del canal especializado, ignorando mensajes propios o de otros bots.
- **FR-007**: Dentro de un hilo privado registrado, el bot DEBE verificar que el autor del mensaje coincide con el propietario registrado del hilo y mantiene el rol de jugador autorizado, ignorando mensajes de cualquier otro usuario.
- **FR-008**: Cada sesión de conversación DEBE identificarse de forma única mediante `session_key` (`discord:thread:<thread_id>` o `discord:dm:<user_id>`), manteniendo su historial aislado en MongoDB (`discord_session_history` / `character_sessions`) y enviando `session_key` a `api-agent` para preservar continuidad y búsqueda bajo demanda sin mezclar conversaciones entre hilos ni entre usuarios.
- **FR-009**: El proyecto DEBE documentar y verificar la configuración de permisos del canal especializado para que el rol de jugador no disponga del permiso de gestionar hilos (`Manage Threads`), preservando la privacidad entre jugadores.
- **FR-010**: Mientras espera la respuesta de `api-agent`, el bot DEBE mantener activo el indicador de "escribiendo..." en el canal o hilo correspondiente de forma asíncrona y no bloqueante, encolando (cola FIFO por sesión) y procesando secuencialmente los mensajes adicionales dentro de la misma sesión, aplicando además rate limiting por usuario (`USER_COOLDOWN_SECONDS`).
- **FR-011**: Ante tiempos de espera agotados, errores de red, indisponibilidad de `api-agent` o respuestas de indisponibilidad temporal, el bot DEBE responder con un mensaje informativo amigable y dejar la sesión lista para recibir nuevas consultas.
- **FR-012**: El bot DEBE dividir cualquier respuesta superior a 2000 caracteres en fragmentos secuenciales de máximo 2000 caracteres priorizando saltos de párrafo y saltos de línea.
- **FR-013**: El divisor de mensajes DEBE detectar bloques de código o formato (` ``` `) abiertos en el punto de corte para cerrarlos al final del fragmento saliente y reabrirlos al comienzo del fragmento siguiente.
- **FR-014**: El bot de Discord DEBE conectarse exclusivamente a `api-agent` (prohibiéndose la conexión directa a Ollama desde `discord-bot`) para procesar consultas de reglas, hechizos, creación guiada de personajes y gestión de fichas/campañas/notas.
- **FR-015**: La ubicación y timeout de `api-agent` DEBEN configurarse obligatoriamente mediante `AGENT_API_URL` y `AGENT_API_TIMEOUT_SECONDS` en `.env` (sin valores hardcodeados ni defaults para `AGENT_API_URL`), fallando explícitamente al arrancar si falta o está vacía.
- **FR-016**: Las funciones de creación, guardado y gestión de fichas de personaje, campañas e información/notas DEBEN ejecutarse únicamente mediante comandos slash en `SPECIALIZED_CHANNEL_ID` que creen o vinculen hilos privados exclusivos para el usuario creador, rechazando cualquier intento desde otros canales, DMs o por terceros.
- **FR-017**: Cuando un jugador autorizado envía una consulta válida en un DM o hilo privado, el bot DEBE reenviarla a `POST {AGENT_API_URL}/agent/query` con su `session_key` y entregar la respuesta devuelta en Discord.

### Key Entities *(include if feature involves data)*

- **Sesión de Asistente**: Vincula de forma persistente un identificador único de sesión (identificador de hilo privado o identificador de sesión DM por usuario) con el identificador del jugador propietario y el contexto conversacional asociado.
- **Jugador Autorizado**: Miembro del servidor de Discord configurado que posee el rol requerido para interactuar con el asistente tanto por mensaje directo como en hilos privados.
- **Configuración de LLM Local (Ollama)**: Conjunto obligatorio de parámetros cargados exclusivamente desde `.env` (`OLLAMA_BASE_URL` y `OLLAMA_MODEL`), sin valores por defecto en código, que determina el punto de conexión y el modelo de lenguaje local utilizado para responder consultas.
- **Fragmento de Respuesta**: Subunidad de texto de hasta 2000 caracteres generada a partir de una respuesta extensa del LLM, con delimitadores de formato balanceados para su envío secuencial en Discord.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de los mensajes directos enviados por usuarios sin el rol autorizado o fuera del servidor configurado son rechazados localmente sin generar ninguna petición al LLM.
- **SC-002**: Un jugador autorizado puede abrir un hilo privado desde el canal especializado y recibir el mensaje de bienvenida en menos de 3 segundos en condiciones normales de red.
- **SC-003**: El 100% de los mensajes enviados dentro de un hilo privado por usuarios distintos al propietario registrado son ignorados sin producir respuestas ni alterar el contexto de la sesión.
- **SC-004**: El 100% de las respuestas del LLM superiores a 2000 caracteres (probadas hasta al menos 4000 caracteres con listas y bloques de formato) se entregan en fragmentos secuenciales sin superar los 2000 caracteres por mensaje ni dejar bloques de formato sin cerrar.
- **SC-005**: Ante una caída, indisponibilidad de Ollama o tiempo de espera agotado, el jugador recibe un aviso claro y puede enviar una nueva consulta en el mismo hilo inmediatamente después sin intervención manual ni reinicio del bot.
- **SC-006**: El bot de Discord establece conexión con el LLM local de Ollama configurado en `.env` y el 100% de las consultas válidas enviadas por jugadores autorizados en DM o hilo privado reciben una respuesta generada por dicho LLM en Discord en condiciones normales de operación.
- **SC-007**: El 100% de la configuración de conexión y modelo de Ollama (`OLLAMA_BASE_URL` y `OLLAMA_MODEL`) existe exclusivamente en `.env`, con 0 valores hardcodeados o valores por defecto en el código base, y el 100% de los intentos de arranque sin alguna de estas variables fallan de forma controlada con un error descriptivo.

## Assumptions

- Existe una instancia operativa de Ollama ejecutándose en el mismo equipo y accesible a través de la dirección especificada en `OLLAMA_BASE_URL`, con el modelo indicado en `OLLAMA_MODEL` disponible localmente.
- Todas las credenciales y parámetros de entorno del bot (token de Discord, identificadores de servidor/rol/canal, `OLLAMA_BASE_URL`, `OLLAMA_MODEL` y URI de conexión a la base de datos de sesiones) se gestionan exclusivamente mediante `.env` y se validan al arranque, sin valores hardcodeados en código ni exposición de valores reales en las especificaciones.
- La persistencia de propiedad de hilos privados se conecta siempre a través de la URI de MongoDB configurada por entorno, compartiendo el mismo motor documental unificado del proyecto sin emplear archivos JSON locales.
- La política ante un mensaje directo no autorizado es devolver un mensaje breve y genérico de acceso denegado sin revelar detalles internos de configuración ni contactar con el LLM.
- El tiempo máximo de espera de cada petición hacia el LLM será configurable mediante variables de entorno para adaptarse al rendimiento del modelo ejecutado en Ollama en el equipo local.
- La guía de configuración de permisos del canal especializado en Discord forma parte de la documentación operativa del repositorio.
- **Nota de alineación constitucional**: Especificación alineada con `.specify/memory/constitution.md` (**v4.0.0**), que establece el flujo unificado `discord-bot` → `api-agent` → Ollama/Qdrant/MongoDB y los hilos privados exclusivos por comando en `SPECIALIZED_CHANNEL_ID`.
