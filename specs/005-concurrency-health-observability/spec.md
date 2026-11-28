# Feature Specification: Control de concurrencia, rate limiting y observabilidad operativa

**Feature Branch**: `005-concurrency-health-observability`

**Created**: 2026-11-27

**Status**: Draft

**Input**: User description: "Keep `docs/scrum/sprint-5/TODO` as a context for specify" (HU-5.1, T-5.1.1, T-5.1.2, T-5.1.3)

## Clarifications

### Session 2026-11-27

- Q: Si una consulta lleva demasiado tiempo esperando turno en la cola de inferencia, ¿qué debe pasar con ella? → A: Espera hasta un tiempo máximo configurable (p. ej. 60 s); después recibe un aviso de "sistema ocupado, inténtalo de nuevo".
- Q: ¿Debe el endpoint de estado exigir autenticación o puede ser público? → A: Público, con detalle genérico por componente (sin URIs ni credenciales).
- Q: ¿Debe el límite de frecuencia por usuario aplicarse también a administradores o solo a jugadores? → A: Se aplica a todos los usuarios por igual, sin excepciones.
- Q: ¿Debe el registro estructurado de cada consulta incluir el texto de la pregunta y la respuesta, o solo metadatos? → A: Solo metadatos, sin texto de pregunta ni de respuesta.
- Q: ¿Qué debe ocurrir con el estado global cuando falla un componente que no impide responder consultas básicas? → A: Cualquier componente caído marca el servicio como no disponible (los cuatro son críticos).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consultas simultáneas sin fallos ni pérdida de datos (Priority: P1)

Como administrador del sistema, quiero que cuando varios jugadores y el Backoffice consulten al asistente a la vez, las peticiones al modelo local se atiendan de forma ordenada (en cola) y que las escrituras de datos persistentes no entren en conflicto, para evitar errores por falta de memoria del hardware local y datos corruptos o perdidos.

**Why this priority**: Es la protección esencial de estabilidad. Sin ella, la carga concurrente puede tumbar el servicio o corromper el historial.

**Independent Test**: Lanzar de forma simultánea decenas de consultas y escrituras sobre el backend y verificar que todas terminan correctamente, que la inferencia se ejecuta sin exceder el límite de ejecuciones simultáneas configurado y que ningún dato persistido se pierde ni se corrompe.

**Acceptance Scenarios**:

1. **Given** el límite de inferencias simultáneas es 1, **When** llegan varias consultas a la vez, **Then** se procesan una tras otra en orden de llegada y todas reciben respuesta sin error de memoria.
2. **Given** múltiples operaciones de escritura concurrentes (alta, actualización, borrado) sobre el almacenamiento persistente, **When** se ejecutan en paralelo, **Then** todas se aplican de forma consistente y sin corrupción.
3. **Given** el límite de concurrencia es configurable, **When** el administrador lo modifica, **Then** el sistema respeta el nuevo valor sin cambios de código.

---

### User Story 2 - Límite de frecuencia por usuario en Discord (Priority: P2)

Como jugador, si envío mensajes demasiado seguidos al asistente en Discord, recibo un aviso amable con los segundos que debo esperar, para entender por qué no obtengo respuesta inmediata. Como administrador, quiero que esos mensajes excedentes no lleguen al backend.

**Why this priority**: Reduce la carga evitando que un solo usuario sature la cola, pero depende menos críticamente que la protección del backend.

**Independent Test**: Enviar dos consultas consecutivas dentro del intervalo configurado desde el mismo usuario y verificar que la segunda recibe aviso con tiempo restante y no genera ninguna petición al backend.

**Acceptance Scenarios**:

1. **Given** un intervalo de espera configurado (p. ej. 5 segundos), **When** un usuario envía una segunda consulta antes de que transcurra, **Then** recibe un aviso breve con los segundos restantes y la consulta no se procesa.
2. **Given** el usuario ya esperó el intervalo completo, **When** envía una nueva consulta, **Then** se procesa con normalidad.
3. **Given** dos usuarios distintos consultan al mismo tiempo, **When** uno está en espera, **Then** el otro no se ve afectado.
4. **Given** el límite aplica por igual, **When** el usuario escribe por mensaje directo o en su hilo privado del asistente, **Then** se aplica el mismo control en ambos canales.

---

### User Story 3 - Comprobación de estado del sistema (Priority: P2)

Como administrador o script de operación, quiero consultar un único punto de estado que me indique si cada componente crítico (modelo en memoria, almacenamiento persistente, base de datos de usuarios/sesiones y base vectorial) está operativo, para detectar y diagnosticar fallos rápidamente.

**Why this priority**: Habilita la operación y el diagnóstico, pero no afecta directamente a los jugadores.

**Independent Test**: Consultar el estado con todos los componentes disponibles (resultado correcto) y repetir con cada componente degradado por separado (resultado de no disponible con detalle del componente afectado).

**Acceptance Scenarios**:

1. **Given** todos los componentes operativos, **When** se consulta el estado, **Then** se informa disponibilidad correcta con el estado individual de cada componente.
2. **Given** al menos un componente no disponible, **When** se consulta el estado, **Then** se informa servicio no disponible indicando qué componente falla y por qué.
3. **Given** la colección vectorial requerida no existe, **When** se consulta el estado, **Then** el componente vectorial se reporta como no saludable.
4. **Given** el modelo aún no se ha cargado en memoria, **When** se consulta el estado, **Then** se reporta como no saludable.

---

### User Story 4 - Trazabilidad estructurada de consultas (Priority: P3)

Como administrador, quiero que cada consulta al agente quede registrada de forma estructurada (origen, sesión, tiempo de respuesta, puntuaciones de recuperación y si se activó el corte por falta de datos), para auditar la calidad de la recuperación y analizar incidencias.

**Why this priority**: Aporta observabilidad y calidad analítica; el servicio funciona sin ella.

**Independent Test**: Realizar consultas desde Discord y desde el Backoffice y comprobar que cada una genera un registro con todos los campos requeridos, incluyendo casos con y sin resultados suficientes.

**Acceptance Scenarios**:

1. **Given** una consulta procesada, **When** finaliza, **Then** existe un registro estructurado con origen (Discord o administración), identificador de sesión, tiempo de respuesta, puntuaciones de recuperación y resultado del corte por falta de datos.
2. **Given** el nivel de registro es configurable, **When** el administrador lo cambia, **Then** el volumen de detalle emitido se ajusta.
3. **Given** una consulta sin resultados suficientes, **When** se activa el corte, **Then** el registro lo refleja explícitamente.

---

### Edge Cases

- Una consulta espera en cola más del tiempo máximo configurable (p. ej. 60 s): se abandona su espera y el usuario recibe un aviso de "sistema ocupado, inténtalo de nuevo".
- Una inferencia falla estando en cola: debe liberar su turno para no bloquear las siguientes.
- Valor de espera por usuario inválido, ausente o cero: se aplica un valor por defecto seguro o se desactiva el límite de forma explícita.
- Reinicio del bot: los tiempos de espera en memoria se reinician y es aceptable.
- El estado del sistema se consulta mientras hay una inferencia en curso: debe responder rápido sin ser bloqueado por la cola.
- Un componente tarda en responder en la comprobación de estado: se reporta como no disponible tras un tiempo máximo en lugar de colgar la consulta.
- Registros de consulta no deben incluir credenciales, tokens ni URIs privadas.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema MUST limitar el número de inferencias del modelo local ejecutadas simultáneamente a un valor configurable (por defecto 1), encolando el resto en orden de llegada.
- **FR-001a**: El sistema MUST aplicar un tiempo máximo de espera en cola configurable (p. ej. 60 s); al superarlo MUST cancelar la espera, MUST NOT ejecutar la inferencia y MUST responder con un aviso de "sistema ocupado, inténtalo de nuevo".
- **FR-002**: El sistema MUST liberar el turno de inferencia aunque la ejecución falle o se cancele.
- **FR-003**: El sistema MUST serializar las operaciones de escritura (alta, actualización, borrado) sobre el almacenamiento persistente para evitar pérdida o corrupción de datos bajo concurrencia.
- **FR-004**: El bot de Discord MUST aplicar un intervalo mínimo configurable entre consultas de un mismo usuario, independiente para cada usuario y sin exenciones por rol (se aplica por igual a administradores).
- **FR-005**: El intervalo de espera MUST aplicarse tanto en mensajes directos como en hilos privados del asistente.
- **FR-006**: Cuando un usuario está en espera, el bot MUST responder con un aviso breve que indique los segundos restantes y MUST NOT enviar la consulta al backend.
- **FR-007**: El sistema MUST ofrecer una comprobación de estado que verifique: (a) modelo y tokenizador cargados en memoria, (b) acceso al almacenamiento persistente, (c) conectividad con la base de datos de usuarios y sesiones, (d) conectividad con la base vectorial y existencia de la colección requerida.
- **FR-008**: La comprobación de estado MUST tratar los cuatro componentes como críticos: devuelve éxito global solo si todos están sanos y, si falla cualquiera, MUST devolver indicación de servicio no disponible con el detalle por componente.
- **FR-009**: La comprobación de estado MUST ser accesible sin autenticación, MUST mostrar por componente solo estado y motivo genérico, MUST aplicar un tiempo máximo por componente y MUST NOT exponer información sensible (credenciales, URIs).
- **FR-010**: El backend MUST emitir registros estructurados con nivel de detalle configurable.
- **FR-011**: Cada consulta al agente MUST registrar: origen (`discord` o `admin`), identificador de sesión, tiempo de respuesta, puntuaciones de recuperación devueltas y si se activó el corte por falta de datos (guardrails).
- **FR-012**: Los registros MUST NOT contener el texto de la pregunta ni de la respuesta (solo metadatos), ni credenciales, tokens, claves ni URIs privadas.
- **FR-013**: Los parámetros (límite de inferencias simultáneas, tiempo máximo de espera en cola, intervalo de espera por usuario, nivel de registro) MUST ser configurables por entorno sin modificar código.
- **FR-014**: El comportamiento concurrente, el rate limiting y la comprobación de estado MUST estar cubiertos por pruebas automatizadas, incluyendo simulación de peticiones simultáneas.

### Key Entities

- **Turno de inferencia**: Permiso limitado para ejecutar el modelo; atributos: límite máximo configurable, orden de llegada.
- **Registro de espera por usuario**: Asociación entre usuario de Discord y el instante de su última consulta aceptada; determina los segundos restantes de espera.
- **Estado de componente**: Resultado de salud de cada componente (modelo, almacenamiento, base de datos, base vectorial) con estado y motivo.
- **Registro de consulta**: Entrada estructurada con origen, sesión, duración, puntuaciones de recuperación y resultado del corte por falta de datos.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Bajo una ráfaga de al menos 20 consultas simultáneas, el 100% recibe respuesta sin errores por falta de memoria ni caída del servicio.
- **SC-002**: Tras 100 escrituras concurrentes, el 100% de los datos esperados está presente y consistente, sin corrupción.
- **SC-003**: El 100% de las consultas enviadas por un usuario dentro del intervalo configurado son rechazadas con aviso y 0 llegan al backend.
- **SC-004**: El aviso de espera se muestra al jugador en menos de 1 segundo.
- **SC-005**: La comprobación de estado responde en menos de 5 segundos incluso con un componente caído, e identifica correctamente el componente afectado en el 100% de los casos de prueba.
- **SC-006**: El 100% de las consultas procesadas genera un registro estructurado con todos los campos requeridos.
- **SC-007**: El administrador puede diagnosticar qué componente falla con una única consulta de estado, sin revisar otros registros.

## Assumptions

- Esta especificación toma como contexto la historia HU-5.1 y las tareas T-5.1.1, T-5.1.2 y T-5.1.3 de `docs/scrum/sprint-5/TODO`.
- Los documentos de origen mencionan TinyDB; la constitución vigente (v2.0.0) establece que toda la persistencia reside en MongoDB sin TinyDB. Se interpreta el requisito de "escrituras seguras" y de "acceso al almacenamiento" sobre el almacenamiento persistente vigente, y no se verifica TinyDB como componente independiente.
- El límite de inferencias simultáneas por defecto es 1, apropiado para hardware local de un único equipo.
- El control de espera por usuario se mantiene en memoria del bot; reiniciar el bot lo reinicia y es aceptable.
- Un ejemplo de intervalo por defecto es 5 segundos.
- Las consultas del Backoffice no están sujetas al rate limiting de Discord, pero sí a la cola de inferencia compartida.
- Dependen de funcionalidades ya existentes: agente RAG con guardrails (002), bot de Discord con hilos privados (003) y Backoffice (004).
