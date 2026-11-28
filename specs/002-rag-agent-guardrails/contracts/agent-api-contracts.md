# Contracts: Agente Conversacional con Guardrails y Creación Guiada

**Feature**: `002-rag-agent-guardrails` | **Date**: 2026-11-27

## 1. Endpoints HTTP FastAPI (`api-agent`)

Todos los endpoints tratan a los usuarios bajo un **único perfil uniforme de jugador**, sin rutas, parámetros ni comandos de Máster (Principio II, FR-012).

### `GET /health`
- **Propósito**: Comprobación de disponibilidad no bloqueante (debe responder en `< 500 ms` tanto durante el calentamiento en segundo plano como durante una inferencia LLM en curso, SC-005).
- **Response `200 OK`** (`HealthResponse`):
  ```json
  {
    "status": "ok",
    "model_loaded": true,
    "model_id": "Qwen/Qwen2.5-0.5B-Instruct",
    "quantization_active": "fp32",
    "qdrant_connected": true,
    "mongodb_connected": true
  }
  ```
- Mientras `DeferredLocalLLMClient` completa la carga inicial en segundo plano (`model_loaded: false`) o si MongoDB/Qdrant no responden temporalmente por URI, `status` es `"degraded"`. Si solo MongoDB falla, el servicio sigue respondiendo consultas de reglas en modo *stateless*.

### `POST /agent/query`
- **Propósito**: Procesar una consulta de reglas o turno de creación guiada de personaje a través del grafo determinista *Tool-First*.
- **Request Body** (`AgentQueryRequest`):
  ```json
  {
    "session_key": "discord:thread:smoke-1",
    "query": "¿Cómo funciona la iniciativa en combate?"
  }
  ```
- **Response `200 OK`** (`AgentQueryResponse`):
  ```json
  {
    "session_key": "discord:thread:smoke-1",
    "response": "...\n\nFuentes del manual:\n- gu_a_oficial_de_combate_v1_0.md :: 1. Iniciativa y Orden de Turnos",
    "intent": "rules_query",
    "decision": "llm_generated",
    "sources": [
      "gu_a_oficial_de_combate_v1_0.md :: 1. Iniciativa y Orden de Turnos"
    ],
    "max_score": 0.032,
    "llm_invoked": true,
    "persistence_available": true,
    "character_sheet": null,
    "next_suggested_step": null
  }
  ```
- **Error Responses**:
  - `422 Unprocessable Entity`: `session_key` inválido o `query` vacía.

### `GET /agent/sessions/{session_key}/character`
- **Propósito**: Recuperar el estado actual de la ficha activa de personaje y el siguiente paso sugerido para una sesión desde MongoDB conectado por URI (solo lectura, sin LLM).
- **Response `200 OK`**: `CharacterSheetResponse` (`session_key`, `character_sheet`, `next_suggested_step`, `persistence_available`).
- **Response `404 Not Found`**: Si MongoDB está disponible (`persistence_available=True`) pero no existe ficha activa para `session_key`.
- **Response `503 Service Unavailable`**: Si MongoDB no responde temporalmente (`persistence_available=False`), devolviendo un mensaje controlado sin exponer detalles internos de `MONGO_URI`.
- **Response `422 Unprocessable Entity`**: Si `session_key` no cumple el patrón de origen permitido.

---

## 2. Plantillas Fijas Deterministas (Sin Invocación de LLM)

1. **Ausencia de Datos / Umbral no alcanzado (`no_data_cutoff`)**:
   - Mensaje exacto requerido por FR-005 / US2-AS1:
     `"No tengo datos sobre esa consulta en el manual"`
2. **Consulta Fuera de Dominio / Sistema Externo (`out_of_domain_cutoff`)**:
   - Plantilla fija indicando el alcance exclusivo:
     `"Solo puedo responder preguntas sobre las reglas oficiales del manual de este sistema de rol y ayudarte a crear tu personaje."`
3. **Saludo o Consulta de Capacidades (`help_template`)**:
   - Plantilla fija de bienvenida y capacidades indicando que puede resolver dudas de reglas del manual (con citas) y guiar la creación paso a paso de un personaje en cualquier orden.
4. **Aviso de Degradación de Persistencia (`persistence_available=False`)**:
   - Sufijo claro añadido cuando MongoDB no responde (sin revelar nunca la `MONGO_URI`):
     `"\n\n[Aviso: El almacenamiento temporal de sesiones y fichas no está disponible en este momento; esta respuesta se generó sin guardar tu historial ni cambios de personaje.]"`

---

## 3. Contratos Internos de Servicio (Python)

### `LLMClient` / `DeferredLocalLLMClient` (Inferencia Determinista Serializada con `Qwen/Qwen2.5-0.5B-Instruct`)
- `async def ensure_loaded(self) -> LLMClient`
  - Inicializa una única vez `Qwen/Qwen2.5-0.5B-Instruct` en un hilo de trabajo bajo `asyncio.Lock` usando `dtype=` nativo.
- `async def generate(self, system_prompt: str, user_prompt: str) -> str`
  - Espera la carga única si aún está calentando, adquiere `asyncio.Lock` de inferencia y ejecuta el modelo mediante `asyncio.to_thread(...)` con `do_sample=False` y `max_new_tokens` configurable.
- `def close(self) -> None`
  - Libera referencias del modelo/tokenizador y limpia caché CUDA si aplica.

### `DomainPreFilter`
- `def classify(self, query: str) -> Literal["greeting_help", "out_of_domain", "character_creation", "rules_query"]`
  - Ejecución puramente determinista en `< 5 ms`.

### `MongoPersistenceService` (Conexión siempre por `MONGO_URI`)
- `async def ping(self) -> bool`
- `async def ensure_indexes(self) -> bool`
- `async def load_session_context(self, session_key: str, window: int) -> tuple[list[ConversationTurn], CharacterSheet | None, bool, bool]`
  - Retorna `(recent_messages, active_character, pending_reset_confirmation, persistence_available)`.
- `async def save_turn(self, session_key: str, user_query: str, assistant_response: str, sources: list[str], character_sheet: CharacterSheet | None, pending_reset_confirmation: bool) -> bool`
- `async def archive_and_reset_character(self, session_key: str) -> CharacterSheet | None`

---

## 4. Contrato de Trazabilidad (`loguru`)

Cada ejecución del grafo DEBE emitir un evento estructurado (sin exponer URIs ni claves secretas) con:
- `session_key`: identificador de sesión
- `intent`: clasificación del pre-filtro
- `decision`: `help_template` | `out_of_domain_cutoff` | `no_data_cutoff` | `llm_generated` | `sheet_action`
- `evaluated_scores`: lista de *scores* evaluados en Qdrant
- `max_score`: puntuación máxima (`None` si no se consultó Qdrant)
- `score_threshold`: umbral aplicado
- `sources`: lista de `fuente` citadas
- `llm_invoked`: booleano
- `persistence_available`: booleano
- `latency_ms`: duración total del turno en milisegundos
