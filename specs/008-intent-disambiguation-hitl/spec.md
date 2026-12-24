# Feature Specification: Desambiguación Interactiva de Consultas (Reglas vs. Hechizos y Habilidades)

**Feature Branch**: `008-intent-disambiguation-hitl`

**Created**: 2026-12-22

**Updated**: 2026-12-24

**Status**: Implemented (reconciled with codebase)

## Clarifications & Audit Reconciliation (2026-12-24)

- **Persistencia real**: El estado pendiente se almacena por sesión en `character_sessions.pending_disambiguation` (`PendingDisambiguation` en `persistence/schemas.py`).
- **Orden exacto en `workflow.py`**:
  - En `ainvoke()`: (1) resolver `pending_disambiguation` existente → (2) pre-filtro y `pending_reset_confirmation` → (3) sonda de ambigüedad cruzada (solo si `not pending_reset` y `intent_hint == "rules_query"` y sin señal explícita de fuente) → (4) `rules_rag_subgraph`.
  - En `prepare_context()` (`/agent/context`): el cortocircuito determinista de `catalog_info_tool.render_markdown()` se ejecuta **antes** de la sonda de ambigüedad.
- **Opciones estrictamente acotadas**: `DisambiguationOption` (`option_id` `1..5`, `category: "rules" | "spell_ability"`). `PendingDisambiguation` exige `2..5` opciones secuenciales que incluyan ambas categorías, más `additional_matches_count` y `retry_count` (`0..1`).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Interrupción ante Ambigüedad Cruzada entre Fuentes (Priority: P1)

Como jugador, quiero que cuando mi consulta coincida simultáneamente con reglas del manual (Qdrant) y hechizos/habilidades (MongoDB CSV) sin haber especificado la fuente, el asistente interrumpa el flujo y me pregunte cuál busco.

**Acceptance Scenarios**:

1. **Given** una consulta sin señal explícita de fuente (`detect_explicit_source(query)` es `None`), **When** `_try_detect_disambiguation` ejecuta la sonda concurrente en Qdrant (`>= threshold`) y MongoDB CSV usando `extract_search_term(query)`, **Then** si ambas fuentes devuelven coincidencias, construye `PendingDisambiguation` (`build_disambiguation_options`: opción 1 siempre `"rules"`, hasta 4 opciones `"spell_ability"` deduplicadas, y `additional_matches_count`), lo persiste en `character_sessions` y devuelve `decision="disambiguation_requested"` sin adelantar reglas ni estadísticas.
2. **Given** que falla temporalmente una de las fuentes durante la sonda, **When** se captura la excepción, **Then** devuelve `decision="temporary_unavailable"` sin fingir ausencia de ambigüedad.

---

### User Story 2 - Resolución Determinista tras Respuesta en Texto Libre (Priority: P1)

Como jugador con una aclaración pendiente, quiero responder en texto libre para que el asistente ejecute la búsqueda exclusivamente en la fuente elegida (o ambas si lo pido).

**Acceptance Scenarios**:

1. **Given** `pending_disambiguation` activo en la sesión, **When** llega el siguiente mensaje del usuario, **Then** `resolve_disambiguation_reply()` evalúa en orden estricto de prioridad:
   1. Texto vacío → `ambiguous_reply`.
   2. `_CANCEL_RE` → `cancel` (limpia estado, `DISAMBIGUATION_CANCELLED_MESSAGE`, `decision="disambiguation_cancelled"`).
   3. `_BOTH_RE` → `select_both` (recupera ambas fuentes separadas).
   4. `_VAGUE_REPLY_RE` → `ambiguous_reply`.
   5. Coincidencia exacta/parcial por nombre (`_match_option_by_name`) → `select_rules` / `select_spell`.
   6. Ordinal `1..5` (`_ORDINAL_PATTERNS`, solo si `<= 5` palabras) → `select_rules` / `select_spell`.
   7. Palabras clave de categoría (`_RULES_REPLY_RE` / `_SPELLS_REPLY_RE`) → ambas / reglas / hechizo único (si hay varios hechizos → `ambiguous_reply`).
   8. Cambio de tema (`_NEW_QUERY_INTERROGATIVE_RE` o `>= 2` tokens de contenido no relacionados) → `new_query` (descarta pendiente y procesa la nueva consulta desde cero).
   9. Fallback → `ambiguous_reply`.
2. **Given** `ambiguous_reply`, **When** `pending.retry_count < 1`, **Then** reintenta una única vez (`format_disambiguation_retry`, incrementa `retry_count`); si ya agotó el reintento, limpia estado y devuelve `DISAMBIGUATION_EXHAUSTED_MESSAGE` (`decision="disambiguation_cancelled"`).

---

### User Story 3 - Ejecución Directa sin Interrupción y Aislamiento (Priority: P2)

Como jugador, quiero no sufrir preguntas de aclaración en consultas inequívocas y que mi estado pendiente nunca interfiera con otras sesiones.

**Acceptance Scenarios**:

1. **Given** consultas con señal explícita de fuente, coincidencias en una sola fuente, saludos, ayuda, fuera de dominio o sin coincidencias, **When** se evalúa el flujo, **Then** no activa desambiguación.
2. **Given** dos sesiones distintas (`session_key` A y B), **When** A tiene `pending_disambiguation`, **Then** B opera de forma completamente independiente.

## Requirements *(mandatory)*

- **FR-001**: Detectar ambigüedad cruzada entre Qdrant (`rules`) y MongoDB CSV (`spell_ability`) solo cuando `intent_hint == "rules_query"`, sin `pending_reset_confirmation` y sin fuente explícita.
- **FR-002**: Emitir pregunta en texto libre con `2..5` opciones (opción 1 `"rules"` + hasta `4` `"spell_ability"`), indicando coincidencias adicionales (`additional_matches_count`), sin adelantar contenido de las opciones.
- **FR-003**: Persistir `PendingDisambiguation` en `character_sessions` aislado por `session_key`.
- **FR-004**: Evaluar la aclaración pendiente antes que cualquier otro paso y resolverla según la prioridad determinista de `resolve_disambiguation_reply()`.
- **FR-005**: Soportar máximo `1` reintento ante respuestas vagas (`retry_count: 0..1`), cancelación explícita, elección de ambas fuentes y descarte automático ante cambio de tema (`new_query`).
- **FR-006**: Ante indisponibilidad de una fuente durante la sonda, devolver `temporary_unavailable`.

## Key Entities

- **DisambiguationOption**: `option_id` (`1..5`), `label`, `category` (`"rules" | "spell_ability"`), referencia de búsqueda.
- **PendingDisambiguation**: consulta original, `options` (`2..5`, ambas categorías obligatorias), `additional_matches_count`, `retry_count` (`0..1`).

## Success Criteria *(mandatory)*

- **SC-001**: 100% de consultas ambiguas entre reglas y hechizos/habilidades interrumpen el flujo sin elegir autónomamente.
- **SC-002**: 0% de fugas de estado pendiente entre sesiones distintas.
- **SC-003**: 0% de respuestas adelantadas durante la emisión de la pregunta de aclaración.
- **SC-004**: 100% de consultas inequívocas responden directamente sin interrupción.

## Assumptions

- Exclusivamente texto libre (sin botones ni selectores interactivos de Discord).
- Funciona de forma uniforme en Discord y Backoffice vía `api-agent`.
