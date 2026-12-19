# Data Model: Agente Conversacional con Guardrails Anti-Alucinación, RAG para Ollama y Creación Guiada de Personajes

**Feature**: `002-rag-agent-guardrails` | **Date**: 2026-12-02

## 1. Configuración de Ollama y Entorno (`OllamaSettings` en `.env`)

Validada mediante `pydantic-settings` al iniciar `api-agent` y `discord-bot` **sin valores por defecto ni hardcoding** (FR-002):

| Variable | Tipo | Obligatoria | Reglas de Validación |
| --- | --- | --- | --- |
| `OLLAMA_BASE_URL` | `str` | Sí | No vacía, esquema `http://` o `https://` válido, sin trailing slash |
| `OLLAMA_MODEL` | `str` | Sí | No vacía; identificador exacto del modelo en Ollama (actualmente `rol-qwen3:latest`, ~8.2B `Q3_K_M`, sin modelos adicionales) |
| `OLLAMA_TIMEOUT_SECONDS` | `float` | No (default `120.0`) | `> 0.0`; tiempo máximo HTTP hacia `/api/chat` |
| `OLLAMA_TEMPERATURE` | `float` | No (default `0.2`) | `0.0 <= T <= 1.0`; temperatura base conversacional cuando la llamada no especifica perfil (`0.0` en tareas deterministas) |
| `OLLAMA_THINK` | `bool \| None` | No (default `None`) | `true`/`false` o `None` (omite el campo); valor base de *thinking* sobrescribible por llamada según perfil de tarea |
| `CONTEXT_WINDOW_MAX_TOKENS` | `int` | No (default `8192`) | Presupuesto total de ventana de contexto del modelo local (`num_ctx = 8192`) |

### 1.1 Perfiles de Inferencia Dinámica (`InferenceProfile` / `options` de Ollama)

Sin introducir modelos adicionales, Python selecciona por tarea los parámetros enviados a `OllamaLLMClient.generate()` / `generate_with_tools()`:

| Perfil | Casos de uso | `temperature` | `think` | `options` opcionales |
| --- | --- | --- | --- | --- |
| `structured_routing` | Reescritura (`query_construction`), planificación CSV, extracción/validación estructurada, `fidelity_verify`, `regenerate_once` | `0.0` | `False` | `num_predict` acotado opcional; `num_ctx` estable (sin cambios por turno) |
| `conversational_rag` | Saludos naturales, síntesis narrativa RAG, creación guiada de personajes | `> 0.0` (p. ej. `0.2`–`0.3` o `OLLAMA_TEMPERATURE`) | `OLLAMA_THINK` / según perfil | `num_predict`, `repeat_penalty`, `top_k`, `top_p` opcionales; `num_ctx <= 8192` solo si se requiere explícitamente |

> **Regla de estabilidad de *KV cache***: Se evita cambiar `num_ctx` entre llamadas; cualquier `num_ctx` explícito debe mantenerse dentro de `<= 8192` y estable para no forzar reasignación de memoria en Ollama. Asimismo, `DeterministicLLMClient` respeta la `temperature` (y `think` / `options`) explícita del perfil en lugar de forzar `0.0` incondicionalmente.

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

### Transiciones de Estado de Ficha (Workflow por Nodos)
1. **Workflow por nodos (`character_flow`)**: Pasos ordenados (`raza_linaje` → `atributos` → `talentos` → `rasgos` → `profesion` → `hechizos` → `aptitudes_heroicas` → `resumen`), validando cada selección contra los catálogos/reglas de MongoDB/Qdrant.
2. **Actualizaciones directas explícitas**: Si el jugador indica campos explícitos en cualquier orden, el workflow actualiza esos campos validados y sugiere el siguiente nodo pendiente (`compute_next_suggested_step`).
3. **Solicitud y confirmación de reinicio**: Al pedir un nuevo personaje existiendo uno activo, `pending_reset_confirmation` pasa a `True`; si confirma, la ficha activa pasa a `status="archived"` y se crea una nueva `status="active"`.

---

## 5. Nuevas Entidades para Contexto ~8k, Búsqueda de Historial, Hechizos, Campañas y Notas

### 5.1 `SessionSummary` (Colección `session_summaries` en `MONGODB_DB`)
- `session_key`: `str` (índice único, aislado por sesión)
- `active_topic`: `str | None` (último tema detectado para evaluar continuidad vs. cambio de tema)
- `summary_text`: `str` (resumen compacto persistido cuando el historial excede el presupuesto de bloque ~8k)
- `summarized_turn_count`: `int`
- `updated_at`: `datetime` (UTC)

### 5.2 `HistorySearchResult` (Salida de `HistorySearchTool`, aislada por `session_key` / `owner_user_id` / `thread_id`)
- `session_key`: `str` (filtro obligatorio; nunca cruza sesiones ni usuarios)
- `matches`: `list[ConversationTurn]` (turnos anteriores recuperados bajo demanda dentro de la misma sesión/hilo)
- `total_searched`: `int`

### 5.3 `Campaign` (Colección `campaigns` en `MONGODB_DB`)
- `campaign_id`: `str` (UUID, índice único)
- `owner_user_id`: `str` (ID de Discord del creador; aislamiento estricto de lectura/escritura)
- `session_key`: `str` (hilo privado vinculado `discord:thread:<id>`)
- `title`: `str` (`1..120` chars)
- `description`: `str` (`0..2000` chars)
- `status`: `Literal["active", "paused", "archived"]`
- `character_ids`: `list[str]`
- `created_at` / `updated_at`: `datetime` (UTC)

### 5.4 `SavedNote` (Colección `saved_notes` en `MONGODB_DB`)
- `note_id`: `str` (UUID, índice único)
- `owner_user_id`: `str` (ID de Discord del creador; aislamiento estricto)
- `session_key`: `str` (hilo privado vinculado `discord:thread:<id>`)
- `campaign_id`: `str | None`
- `title`: `str` (`1..120` chars)
- `content`: `str` (`1..4000` chars)
- `tags`: `list[str]`
- `created_at` / `updated_at`: `datetime` (UTC)

### 5.5 `SpellDetailOutput` (Formato Determinista para 1 Hechizo vs. Lista)
- **Modo 1 hechizo**: `nombre`, `tipo`, `categoria`, `utilidad`, `ranuras`, `coste`, `acciones`, `ataque_oportunidad`, `canalizable`, `duracion`, `enfriamiento`, `efecto_principal`, `descripcion_reglas` (campos ausentes en fuente marcados explícitamente como `"No especificado en el manual"` sin inventar).
- **Modo lista (`> 1` hechizos)**: tabla/lista resumida determinista con `nombre`, `tipo`, `categoria` y `coste`, invitando a solicitar el detalle completo de un hechizo concreto.
