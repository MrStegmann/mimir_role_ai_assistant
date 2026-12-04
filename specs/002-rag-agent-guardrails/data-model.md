# Data Model: Agente Conversacional con Guardrails Anti-Alucinación, RAG para Ollama y Creación Guiada de Personajes

**Feature**: `002-rag-agent-guardrails` | **Date**: 2026-12-02

## 1. Configuración de Ollama y Entorno (`OllamaSettings` en `.env`)

Validada mediante `pydantic-settings` al iniciar `api-agent` y `discord-bot` **sin valores por defecto ni hardcoding** (FR-002):

| Variable | Tipo | Obligatoria | Reglas de Validación |
| --- | --- | --- | --- |
| `OLLAMA_BASE_URL` | `str` | Sí | No vacía, esquema `http://` o `https://` válido, sin trailing slash |
| `OLLAMA_MODEL` | `str` | Sí | No vacía; identificador exacto del modelo en Ollama |
| `OLLAMA_TIMEOUT_SECONDS` | `float` | No (default `120.0`) | `> 0.0`; tiempo máximo HTTP hacia `/api/chat` |
| `OLLAMA_TEMPERATURE` | `float` | No (default `0.0`) | `0.0 <= T <= 1.0`; baja aleatoriedad para respuestas fieles al contexto |

## 2. Estado del Grafo LangGraph (`AgentGraphState`)

Estructura `TypedDict` que recorre el grafo determinista *Tool-First* de `api-agent`:

| Campo | Tipo | Descripción |
| --- | --- | --- |
| `session_key` | `str` | Clave única normalizada (`discord:thread:<id>`, `discord:dm:<id>`, `admin:<session_id>`) |
| `query` | `str` | Consulta original del jugador |
| `intent` | `Literal["greeting", "out_of_domain", "character_creation", "rules_query"]` | Intención clasificada determinísticamente por `DomainPreFilter` |
| `mixed_greeting` | `bool` | `True` si la consulta combina un saludo con una petición (p. ej. saludo + fuera de dominio) |
| `history` | `list[ConversationTurn]` | Ventana reciente de turnos recuperados de MongoDB (solo del `session_key` propio) |
| `character_sheet` | `CharacterSheet \| None` | Ficha activa 1:1 del jugador en MongoDB |
| `pending_reset_confirmation` | `bool` | Indica si existe una solicitud pendiente de confirmación para reiniciar ficha |
| `retrieved_docs` | `list[SearchResult]` | Fragmentos devueltos por Qdrant (`QDRANT_URI`) |
| `valid_docs` | `list[SearchResult]` | Subconjunto de `retrieved_docs` con `score >= rag_score_threshold` |
| `evaluated_scores` | `list[float]` | Puntajes de relevancia evaluados (para trazabilidad FR-014) |
| `max_score` | `float \| None` | Puntaje máximo obtenido en Qdrant |
| `sources` | `list[str]` | Lista deduplicada de `payload.fuente` de `valid_docs` |
| `allow_llm` | `bool` | `True` solo si el turno está autorizado a invocar Ollama (saludo puro o contexto válido en Qdrant/MongoDB) |
| `system_prompt` | `str \| None` | Prompt de sistema preparado para Ollama (saludo natural o anti-alucinación estricto) |
| `user_prompt` | `str \| None` | Prompt de usuario con `[CONTEXTO DEL MANUAL]`, `[ESTADO ACTUAL DE LA FICHA DE PERSONAJE]` e `[HISTORIAL RECIENTE DE LA SESIÓN]` |
| `decision` | `Literal["greeting_llm", "out_of_domain_cutoff", "no_data_cutoff", "llm_generated", "llm_timeout_fallback", "sheet_action", "system_busy"]` | Decisión final del grafo (FR-014) |
| `response` | `str` | Respuesta final o mensaje de corte determinista |
| `llm_invoked` | `bool` | `True` si se invocó a Ollama en este turno |
| `persistence_available` | `bool` | `True` si MongoDB respondió correctamente; `False` en degradación *stateless* |
| `next_suggested_step` | `str \| None` | Siguiente campo incompleto sugerido en creación de personaje |

## 3. Contexto Validado para Consumidores Directos de Ollama (`GuardedContext`)

Modelo devuelto por `POST /agent/context` para consumidores directos de Ollama (como `discord-bot`) bajo el doble modo de exposición (FR-001):

| Campo | Tipo | Descripción |
| --- | --- | --- |
| `session_key` | `str` | Clave de sesión validada |
| `intent` | `IntentType` | Intención detectada |
| `decision` | `str` | `ready_for_ollama`, `out_of_domain_cutoff`, `no_data_cutoff` o `sheet_action` |
| `allow_llm` | `bool` | Indica si el consumidor puede invocar a Ollama (`False` en cortes deterministas) |
| `cutoff_message` | `str \| None` | Mensaje fijo o resultado de `sheet_action` cuando `allow_llm=False` |
| `system_prompt` | `str \| None` | Prompt de sistema para Ollama cuando `allow_llm=True` |
| `user_prompt` | `str \| None` | Prompt enriquecido con Qdrant + MongoDB autorizado cuando `allow_llm=True` |
| `sources` | `list[str]` | Fuentes deduplicadas de Qdrant para anexar o verificar citas |
| `max_score` | `float \| None` | Puntaje máximo en Qdrant |
| `persistence_available` | `bool` | Estado de disponibilidad de MongoDB |
| `character_sheet` | `CharacterSheet \| None` | Estado actual de la ficha activa |
| `next_suggested_step` | `str \| None` | Siguiente paso sugerido |

## 4. Entidades Persistentes en MongoDB (Conectado por `MONGO_URI`)

### Ámbito de Acceso Autorizado (FR-006)
- **Permitido para el LLM**: `character_sessions` y `characters` filtrados estrictamente por `session_key` del solicitante, más metadatos no sensibles de `documents` (`doc_id`, `fuente`, `tipo`).
- **Estrictamente excluido**: colección `users` y documentos de cualquier otro `session_key`.

### `character_sessions` (`ConversationSession`)
- `session_key`: `str` (único, indexado, patrón `discord:thread:<id>` | `discord:dm:<id>` | `admin:<session_id>`)
- `channel_type`: `Literal["discord_thread", "discord_dm", "admin"]`
- `recent_messages`: `list[ConversationTurn]` (acotada a `SESSION_HISTORY_WINDOW * 2`)
  - `role`: `Literal["user", "assistant"]`
  - `content`: `str`
  - `sources`: `list[str]`
  - `timestamp`: `datetime` (UTC)
- `active_character_id`: `str | None`
- `pending_reset_confirmation`: `bool`
- `created_at` / `updated_at`: `datetime` (UTC)

### `characters` (`CharacterSheet`)
Relación 1:1 activa por `session_key` (índice único parcial `{session_key: 1, status: 1}` para `status == "active"`):
- `character_id`: `str` (UUID)
- `session_key`: `str`
- `status`: `Literal["active", "archived"]`
- `name`: `str | None`
- `raza_linaje`: `str | None`
- `atributos`: `dict[str, int]`
- `talentos`: `list[str]`
- `rasgos_positivos`: `list[str]`
- `rasgos_negativos`: `list[str]`
- `profesion`: `str | None`
- `hechizos`: `list[str]`
- `aptitudes_heroicas`: `list[str]`
- `created_at` / `updated_at`: `datetime` (UTC)

### Transiciones de Estado de Ficha
1. **Creación / Actualización no lineal**: Cualquier campo puede definirse o modificarse en cualquier orden (`compute_next_suggested_step` sugiere el primer campo pendiente).
2. **Solicitud de reinicio**: Al pedir un nuevo personaje existiendo uno activo, `pending_reset_confirmation` pasa a `True` y se pide confirmación al jugador.
3. **Confirmación de reinicio**: Si confirma, la ficha activa pasa a `status="archived"` y se crea una nueva ficha `status="active"` vacía con `pending_reset_confirmation=False`. Si cancela, se conserva la ficha activa y `pending_reset_confirmation` vuelve a `False`.
