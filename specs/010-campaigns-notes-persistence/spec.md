# Feature Specification: Persistencia de Campañas, Notas Guardadas, Resúmenes de Sesión y Búsqueda de Historial

**Feature Branch**: `010-campaigns-notes-persistence`

**Created**: 2026-12-24

**Status**: Partially Implemented (documented from codebase audit)

**Input**: Auditoría del código actual (`api/app.py`, `persistence/mongo_store.py`, `persistence/schemas.py`, `tools/history_search_tool.py`, `discord/src/dmai_discord/agent_client.py`). Estas capacidades ya existen en el código base (parcial o totalmente) pero no contaban con una especificación dedicada.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Gestión de Campañas Aisladas por Propietario (Priority: P1)

Como jugador autenticado vía servicio (`X-Agent-Service-Token`), quiero crear, listar y actualizar mis campañas asociadas a un `session_key` en MongoDB (`campaigns`), garantizando que ningún otro jugador pueda leerlas ni modificarlas.

**Acceptance Scenarios**:

1. **Given** `POST /agent/campaigns` con `CampaignCreateRequest {owner_user_id, session_key, title(1..120), description(<=2000)}`, **When** se invoca con token de servicio válido, **Then** `MongoPersistenceService.create_campaign` persiste la entidad `Campaign` en MongoDB `campaigns` y la devuelve (`200`).
2. **Given** `GET /agent/campaigns?owner_user_id=...&session_key=...`, **When** se consulta, **Then** devuelve únicamente las campañas cuyo `owner_user_id` coincide (y `session_key` si se especifica).
3. **Given** `PATCH /agent/campaigns/{campaign_id}` con `CampaignUpdateRequest {owner_user_id, title?, description?, status?: "active"|"paused"|"archived"}`, **When** `owner_user_id` no coincide con el propietario real, **Then** lanza `PermissionError` y devuelve `403` (`"No tienes permisos para acceder a este recurso."`); si no existe devuelve `404` (`"Campaña no encontrada."`).

---

### User Story 2 - Notas Guardadas Aisladas por Propietario (Priority: P1)

Como jugador, quiero guardar notas de partida (opcionalmente vinculadas a una campaña) y buscarlas por texto o etiquetas dentro de mis propias notas en MongoDB (`saved_notes`).

**Acceptance Scenarios**:

1. **Given** `POST /agent/notes` con `SavedNoteCreateRequest {owner_user_id, session_key, campaign_id?, title(1..120), content(1..4000), tags[]}`, **When** se invoca con token de servicio válido, **Then** `MongoPersistenceService.create_note` guarda `SavedNote` en `saved_notes` y la devuelve (`200`).
2. **Given** `GET /agent/notes?owner_user_id=...&session_key=...&query=...`, **When** se consulta con `query`, **Then** `list_notes` filtra por coincidencia de subcadena sobre `title`, `content` y `tags`, estrictamente aislado al `owner_user_id`.

---

### User Story 3 - Búsqueda bajo Demanda en Historial de Sesión (`HistorySearchTool`) (Priority: P2)

Como jugador, quiero buscar referencias a turnos anteriores dentro de mi propia conversación (`session_key`) mediante un endpoint dedicado y una herramienta interna estrictamente aislada.

**Acceptance Scenarios**:

1. **Given** `POST /agent/sessions/{session_key}/history/search` con `HistorySearchRequest {query(1..500), limit(1..20, default 5)}`, **When** se invoca con `X-Agent-Service-Token`, **Then** `persistence.search_session_history` busca únicamente en `recent_messages` de ese `session_key` en `character_sessions` y devuelve `HistorySearchResult {session_key, query, matches, total_searched}`.
2. **Given** un fallo de conexión con MongoDB durante la búsqueda, **When** `search_session_history` captura `PyMongoError`, **Then** degrada devolviendo resultado vacío con trazabilidad.

---

### User Story 4 - Resúmenes de Sesión (`session_summaries`) (Priority: P3 — Implementación Parcial)

Como sistema con presupuesto de contexto ~8k tokens, quiero almacenar resúmenes compactos de conversaciones por `session_key` en MongoDB (`session_summaries`).

**Estado actual real en código**:
- Esquema `SessionSummary` y métodos `get_session_summary` / `upsert_session_summary` implementados en `persistence/schemas.py` y `persistence/mongo_store.py`.
- **Pendiente de cablear**: No existe endpoint HTTP en `api/app.py`, ni nodo automático de compactación/resumen, ni inyección real en `build_user_context_prompt`.

## Endpoints HTTP (`api/app.py`, todos requieren `X-Agent-Service-Token`)

| Método | Ruta | Request / Query | Respuesta | Códigos |
|---|---|---|---|---|
| `POST` | `/agent/campaigns` | `CampaignCreateRequest` | `Campaign` | `200`, `401`, `422` |
| `GET` | `/agent/campaigns` | `owner_user_id`, `session_key?` | `list[Campaign]` | `200`, `401` |
| `PATCH` | `/agent/campaigns/{campaign_id}` | `CampaignUpdateRequest` | `Campaign` | `200`, `401`, `403`, `404` |
| `POST` | `/agent/notes` | `SavedNoteCreateRequest` | `SavedNote` | `200`, `401`, `422` |
| `GET` | `/agent/notes` | `owner_user_id`, `session_key?`, `query?` | `list[SavedNote]` | `200`, `401` |
| `POST` | `/agent/sessions/{session_key}/history/search` | `HistorySearchRequest` | `HistorySearchResult` | `200`, `401`, `422` |

## Brechas y Riesgos Detectados en Auditoría (sin modificar código)

1. **Integración en `discord-bot` (deshabilitada en prod)**: `AgentClient` implementa `create_campaign`, `list_campaigns`, `create_note` y `list_notes` (`discord/src/dmai_discord/agent_client.py`), pero en producción los comandos `/campana` y `/notas` en `bot.py` están deshabilitados (`"Este comando no está habilitado actualmente"`) y solo se enruta chat general vía `agent_client.query()`.
2. **Degradación `PyMongoError`**: `create_campaign`, `list_campaigns`, `update_campaign`, `create_note` y `list_notes` en `mongo_store.py` **no** capturan `PyMongoError` (a diferencia de sesiones/fichas/búsqueda de historial).
3. **Índices faltantes**: `MongoPersistenceService.ensure_indexes()` no crea índices todavía para `campaigns`, `saved_notes` ni `session_summaries`.
4. **Uso efectivo de `HistorySearchTool` en prompts**: `workflow.py` llama a `HistorySearchTool` cuando `should_search_history(query)` es `True`, pero `build_user_context_prompt` descarta el parámetro `history` (`_ = history`), por lo que la recuperación aún no influye en la generación final.
5. **Validación de `session_key` en API**: `CampaignCreateRequest` y `SavedNoteCreateRequest` delegan la validación del formato `session_key` al servicio/modelo interno (`_validate_session_key` / Pydantic) en lugar de validarlo en el esquema de entrada de FastAPI.

## Requirements *(mandatory)*

- **FR-001**: Todos los endpoints de campañas, notas y búsqueda de historial DEBEN exigir `X-Agent-Service-Token`.
- **FR-002**: Todas las lecturas y actualizaciones de `campaigns` y `saved_notes` DEBEN estar estrictamente aisladas por `owner_user_id` (`403` ante intento de modificación cruzada).
- **FR-003**: `HistorySearchTool` y `POST /agent/sessions/{session_key}/history/search` DEBEN restringir la búsqueda exclusivamente al `session_key` solicitado (`limit` `1..20`).
- **FR-004**: Los registros de `Campaign`, `SavedNote` y `SessionSummary` DEBEN persistirse en MongoDB conectado por URI (`campaigns`, `saved_notes`, `session_summaries`).

## Key Entities

- **Campaign (`campaigns`)**: `campaign_id`, `owner_user_id`, `session_key`, `title`, `description`, `status` (`active|paused|archived`), timestamps.
- **SavedNote (`saved_notes`)**: `note_id`, `owner_user_id`, `session_key`, `campaign_id?`, `title`, `content`, `tags[]`, timestamps.
- **SessionSummary (`session_summaries`)**: resumen compacto asociado a `session_key`.
- **HistorySearchResult**: `session_key`, `query`, `matches`, `total_searched`.

## Success Criteria *(mandatory)*

- **SC-001**: 100% de operaciones cruzadas entre distintos `owner_user_id` en `PATCH /agent/campaigns/{id}` rechazadas con `403`.
- **SC-002**: 100% de búsquedas en `history/search` aisladas al `session_key` del solicitante.
- **SC-003**: Contratos HTTP y esquemas Pydantic v2 (`extra="forbid"`) coherentes entre `api-agent` y `AgentClient`.
