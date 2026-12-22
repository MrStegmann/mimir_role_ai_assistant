# Research: Desambiguación Interactiva de Consultas (Reglas vs. Hechizos y Habilidades)

**Feature**: `008-intent-disambiguation-hitl`  
**Date**: 2026-12-22

## 1. Ubicación del nodo de interrupción y resolución HITL

- **Decision**: Implementar la lógica pura de detección, formateo de pregunta y resolución en un nuevo módulo `agent/src/dmai_agent/graph/disambiguation.py`, e integrarla como paso de interrupción/reanudación en el enrutador superior `AgentWorkflow` (`agent/src/dmai_agent/graph/workflow.py`).
- **Rationale**:
  - El Principio I de la constitución exige un flujo unificado en `api-agent` para Discord y Backoffice. Al residir en `AgentWorkflow`, tanto `ainvoke()` (usado por `POST /agent/query` y `POST /admin/sessions/{session_id}/chat`) como `prepare_context()` (`POST /agent/context`) heredan exactamente el mismo comportamiento.
  - `RulesRAGSubgraph` mantiene un contrato estrictamente sin estado entre invocaciones (`RulesRAGState` nunca se persiste). En cambio, `AgentWorkflow` ya carga y persiste el contexto de sesión mediante `MongoPersistenceService` en `character_sessions`.
  - Evita duplicar estado o heurísticas en `discord-bot` o en el Backoffice React.
- **Alternatives considered**:
  - *Implementarlo dentro de `RulesRAGSubgraph`*: descartado porque `RulesRAGState` prohíbe persistencia de estado multi-turno y requiere que el subgrafo sea aislado por invocación.
  - *Implementarlo en `discord-bot`*: descartado porque rompería la paridad con el Backoffice y violaría la centralización de orquestación en `api-agent`.
  - *Usar `langgraph.types.interrupt()` con checkpointer propio*: descartado para esta iteración porque requeriría añadir un checkpointer MongoDB separado cuando `character_sessions` ya resuelve la persistencia aislada por `session_key` con `WriteSerializer` y degradación ante errores.

## 2. Persistencia del estado de aclaración pendiente

- **Decision**: Añadir el campo opcional `pending_disambiguation: PendingDisambiguation | None = None` al modelo `CharacterSession` en `agent/src/dmai_agent/persistence/schemas.py`, almacenado en la colección MongoDB existente `character_sessions`.
- **Rationale**:
  - La colección `character_sessions` ya posee índice único por `session_key` (`uq_session_key`) con validación estricta del patrón `^(discord:thread:<id>|discord:dm:<id>|admin:<id>)$`, garantizando 0% de fugas entre usuarios, canales o hilos (SC-004).
  - Reutiliza `load_session_context()` y `save_turn()` serializados mediante `WriteSerializer`, sin introducir nuevas colecciones ni migraciones destructivas.
  - El campo es opcional con valor por defecto `None`, manteniendo compatibilidad total con sesiones existentes en MongoDB.
- **Alternatives considered**:
  - *Colección MongoDB dedicada (`pending_disambiguations`)*: descartada porque añadiría una consulta/escritura extra en cada turno y duplicaría la lógica de aislamiento y limpieza por `session_key`.
  - *Estado en memoria del proceso*: descartado porque se perdería en reinicios del contenedor y no sería consistente entre instancias.

## 3. Detección de ambigüedad entre fuentes (Reglas vs. Hechizos/Habilidades)

- **Decision**: Estrategia determinista en dos fases antes de generar cualquier respuesta final:
  1. **Filtro rápido sin LLM**: Omitir desambiguación si el `intent` es `greeting`, `out_of_domain` o `character_creation`, o si la consulta original ya especifica de forma inequívoca la fuente (p. ej., *"hechizo Toque de Karma"*, *"reglas de iniciativa"*, *"mecánica de karma"*). Extraer el término nuclear de búsqueda eliminando fórmulas conversacionales españolas (*"explícame"*, *"qué es"*, *"háblame de"*, artículos).
  2. **Sondeo paralelo ligero de ambas fuentes**: Ejecutar en paralelo con `asyncio.gather(..., return_exceptions=True)`:
     - **Qdrant** (`retriever.search`): solo fragmentos de reglas/mecánicas del manual (excluyendo fragmentos provenientes de CSV como `.csv ::` o `mongodb_csv_`) con `score >= score_threshold`.
     - **MongoDB CSV** (`csv_store.search_all_collections` / búsqueda acento-insensible): filas de catálogos de hechizos/habilidades con coincidencia sobre el nombre/entrada.
- **Rationale**:
  - Cumple estrictamente la clarificación de `spec.md`: la interrupción solo se activa cuando existen coincidencias simultáneas en **ambas** fuentes (reglas del manual **y** hechizos/habilidades).
  - Al excluir fragmentos CSV del sondeo de Qdrant, se evitan falsos positivos donde un hechizo indexado en Qdrant aparenta ser una regla del manual.
  - Si cualquiera de las dos sondas falla con excepción técnica, el sistema devuelve `temporary_unavailable` en lugar de fingir ausencia de ambigüedad o inventar opciones.
  - Latencia mínima y 100% determinista sin gastar una llamada extra a Ollama en la detección.
- **Alternatives considered**:
  - *Clasificación por LLM para detectar ambigüedad*: descartada porque es no determinista, añade latencia (~2–8 s en modelo local) y podría seguir adivinando la intención en lugar de interrumpir de forma confiable (SC-001 exige 100%).
  - *Desambiguar también entre varios hechizos cuando no hay conflicto con reglas*: descartado explícitamente en las clarificaciones de la especificación.

## 4. Construcción de la pregunta de aclaración (límite de 5 opciones y cero filtraciones)

- **Decision**: Generar la pregunta de aclaración de forma **determinista** en español natural (tono cercano de Mimir, sin emojis), enumerando como máximo **5 opciones concretas** (1 opción de reglas/mecánicas del manual + hasta 4 hechizos/habilidades más relevantes) e indicando si existen coincidencias adicionales.
- **Rationale**:
  - Garantiza FR-004 (cero estadísticas, cifras, efectos ni reglas adelantadas) y SC-005 (cero mezcla de contenido en el turno de aclaración).
  - Cumple el límite máximo de 5 opciones definido en las clarificaciones y mantiene los mensajes concisos para Discord y Backoffice.
  - Para exactamente 2 opciones (caso típico como *"explícame el karma"*), usa formato directo conversacional: *"¿Qué buscas exactamente? ¿La mecánica de Karma de los usuarios de Chi o el hechizo Toque de Karma?"*.
  - Para 3–5 opciones, presenta una lista numerada concisa (1..N) seguida de una nota breve si hay coincidencias adicionales.
- **Alternatives considered**:
  - *Redactar la pregunta con Ollama*: descartado porque añade riesgo de filtrar detalles de los fragmentos, introducir emojis o alterar los nombres exactos de las opciones.

## 5. Resolución de la respuesta de texto libre del usuario

- **Decision**: Evaluar la respuesta pendiente **antes** del prefiltro general de dominio y del enrutamiento a `rules_rag`, usando un clasificador determinista en español insensible a tildes y mayúsculas que distingue 6 resultados:
  1. `cancel` (*"cancelar"*, *"déjalo"*, *"nada"*, *"olvídalo"*).
  2. `select_both` (*"ambas"*, *"ambos"*, *"las dos"*, *"los dos"*).
  3. `select_rules` / `select_spell` por ordinal (*"la primera"*, *"el 2"*, *"opción 1"*), por nombre exacto/parcial de la opción (*"toque de karma"*), o por palabra clave de categoría (*"reglas"*, *"mecánica"*, *"manual"* vs. *"hechizo"*, *"habilidad"*).
  4. `ambiguous_reply` (afirmaciones genéricas o indecisas como *"sí"*, *"no sé, tú dime"*, *"cualquiera"*).
  5. `new_query` (cambio de tema evidente con nueva pregunta o términos sin relación con las opciones pendientes).
- **Rationale**:
  - Respuestas cortas como *"la segunda"*, *"el hechizo"*, *"ambas"* o *"cancelar"* podrían ser rechazadas como fuera de dominio si pasaran primero por `DomainPreFilter` o `RulesDomainFilter`.
  - Si hay varias opciones de hechizo y el usuario responde solo *"el hechizo"* sin precisar cuál, se trata como `ambiguous_reply` (no adivinar).
  - Limita el reintento a `max_retries = 1`: al segundo intento no resuelto se limpia `pending_disambiguation` y se invita al usuario a reformular.
  - Al resolver `select_rules`, `select_spell` o `select_both`, se limpia el estado pendiente y se ejecuta la búsqueda **exclusivamente** en la fuente elegida (sin volver a pasar por desambiguación).
- **Alternatives considered**:
  - *Botones o selectores de Discord*: fuera de alcance explícitamente según las clarificaciones de `spec.md`; además romperían la uniformidad de texto libre con el Backoffice.

## 6. Compatibilidad de contratos HTTP y clientes

- **Decision**: Ampliar `DecisionType` en `agent/src/dmai_agent/graph/state.py` con dos valores: `"disambiguation_requested"` y `"disambiguation_cancelled"`. No modificar esquemas de `discord-bot` ni del Backoffice porque ambos tipan `decision` como `str` genérico.
- **Rationale**:
  - Verificado en el repositorio: `discord/src/dmai_discord/agent_client.py` declara `decision: str` y `backoffice/src/pages/ChatPage.tsx` solo comprueba igualdad para insignias específicas de cutoff.
  - Total retrocompatibilidad sin requerir cambios en los contenedores de Discord ni Backoffice para el flujo conversacional de texto libre.
- **Alternatives considered**:
  - *Reutilizar `no_data_cutoff`*: descartado porque semánticamente confundiría una pausa interactiva con ausencia de información en el manual y alteraría las métricas de observabilidad.

## 7. Cumplimiento de la Constitución v4.0.0

- Todo el flujo sigue pasando por `api-agent` (Principio I).
- Cero variables nuevas requeridas en `.env`, cero hardcoding de URLs/modelos (Principio IV).
- Contratos Pydantic v2 con `extra="forbid"` y sin exposición de secretos ni datos sensibles en artefactos (Principio V).
- Pruebas automatizadas previstas con `pytest` y `pytest-asyncio` cubriendo unidad, integración con `AgentWorkflow` y aislamiento multi-sesión.
