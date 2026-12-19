# Contracts: Agente Conversacional con Guardrails, RAG para Ollama y Creación Guiada

**Feature**: `002-rag-agent-guardrails` | **Date**: 2026-12-02

## 1. Endpoints HTTP FastAPI (`api-agent`)

Todos los endpoints operan bajo un **único perfil uniforme de jugador**, sin rutas, parámetros ni comandos de Máster (Principio II, FR-013).

### `GET /health`
- **Propósito**: Comprobación de disponibilidad no bloqueante (`< 500 ms` incluso durante inferencias activas hacia Ollama, FR-003, SC-006).
- **Response `200 OK`** (`HealthResponse`):
  ```json
  {
    "status": "ok",
    "model_loaded": true,
    "model_id": "<OLLAMA_MODEL>",
    "quantization_active": "ollama",
    "qdrant_connected": true,
    "mongodb_connected": true,
    "components": {
      "model": { "status": "healthy", "reason": "ok" },
      "storage": { "status": "healthy", "reason": "ok" },
      "database": { "status": "healthy", "reason": "ok" },
      "vector": { "status": "healthy", "reason": "ok" }
    }
  }
  ```
- Si Ollama (`OLLAMA_BASE_URL`), Qdrant (`QDRANT_URI`) o MongoDB (`MONGO_URI`) no responden dentro de `HEALTH_COMPONENT_TIMEOUT_SECONDS`, el componente afectado reporta `"unhealthy"` sin exponer URIs ni credenciales.

### `POST /agent/query`
- **Propósito**: Ejecutar el flujo completo de chat RAG + guardrails invocando a **Ollama** (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`) desde `api-agent` (Modo A de FR-001).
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
    "response": "...\n\nFuentes del manual:\n- guia_combate.md :: 1. Iniciativa",
    "intent": "rules_query",
    "decision": "llm_generated",
    "sources": ["guia_combate.md :: 1. Iniciativa"],
    "max_score": 0.032,
    "llm_invoked": true,
    "persistence_available": true,
    "character_sheet": null,
    "next_suggested_step": null
  }
  ```
- **Comportamiento por intención**:
  - Saludo puro (`intent="greeting"`): invoca a Ollama sin Qdrant para responder con naturalidad (`decision="greeting_llm"`, `llm_invoked=true`).
  - Fuera de dominio (`intent="out_of_domain"`): no invoca a Ollama y devuelve el rechazo estricto (`decision="out_of_domain_cutoff"`, `llm_invoked=false`).
  - Consulta informativa sin respaldo en Qdrant ni MongoDB: no invoca a Ollama y devuelve `"No tengo datos sobre esa consulta en el manual"` (`decision="no_data_cutoff"`, `llm_invoked=false`).
  - Consulta con respaldo en Qdrant/MongoDB: invoca a Ollama con el contexto validado, prohibiendo rellenar vacíos y garantizando citas (`decision="llm_generated"`, `llm_invoked=true`).
- **Error Responses**: `422 Unprocessable Entity` si `session_key` es inválido o `query` está vacía.

### `POST /agent/context` *(Legado / Diagnóstico Interno)*
- **Propósito**: Mantenido únicamente para diagnóstico interno o compatibilidad de pruebas; en Constitución v4.0.0, `discord-bot` DEBE invocar `POST /agent/query` y los endpoints de gestión en lugar de llamar directamente a Ollama.

### `GET /agent/sessions/{session_key}/character`
- **Propósito**: Recuperar la ficha activa 1:1 y el siguiente paso sugerido desde MongoDB (solo lectura, sin LLM).
- **Responses**: `200 OK` (`CharacterSheetResponse`), `404 Not Found` (sin ficha activa), `503 Service Unavailable` (MongoDB no disponible), `422 Unprocessable Entity` (`session_key` inválido).

### `POST /agent/sessions/{session_key}/history/search`
- **Propósito**: Búsqueda bajo demanda sobre el historial conversacional persistido en MongoDB (`HistorySearchTool`), filtrada estrictamente por `session_key` (y `owner_user_id` cuando aplica) para recuperar turnos anteriores en ventanas de ~8k sin contaminar otras sesiones.
- **Request Body**: `{ "query": "<término o tema>", "limit": 5 }`
- **Responses**: `200 OK` (`HistorySearchResponse`), `422 Unprocessable Entity`.

### `POST /agent/campaigns` y `GET /agent/campaigns`
- **Propósito**: Crear, listar y actualizar campañas en MongoDB (`campaigns`), exigiendo `owner_user_id` y `session_key` (`discord:thread:<id>`) y rechazando con `403 Forbidden` cualquier acceso de terceros.

### `POST /agent/notes` y `GET /agent/notes`
- **Propósito**: Guardar, listar y buscar notas/información de partida en MongoDB (`saved_notes`), aisladas por `owner_user_id` y `session_key` (`discord:thread:<id>`), rechazando con `403 Forbidden` cualquier acceso de terceros.

---

## 2. Plantillas y Reglas de Guardrails

1. **Saludo puro (`greeting`)**:
   - **Sin plantilla rígida**: Se delega a Ollama con `GREETING_SYSTEM_PROMPT` para responder con naturalidad y cercanía (FR-005).
2. **Saludo + Fuera de dominio (`mixed_greeting=True`, `intent="out_of_domain"`)**:
   - Saludo breve y natural seguido del rechazo de alcance sin responder nunca al tema externo (US2-AS2).
3. **Ausencia de Datos / Umbral no alcanzado (`no_data_cutoff`)**:
   - Mensaje exacto sin invocar a Ollama (FR-007):
     `"No tengo datos sobre esa consulta en el manual"`
4. **Consulta Fuera de Dominio / Sistema Externo / Prompt Injection (`out_of_domain_cutoff`)**:
   - Rechazo sin invocar a Ollama (FR-006):
     `"Solo puedo responder preguntas sobre las reglas del manual almacenado y sobre tu sesión o ficha de personaje."`
5. **Vacíos Parciales en Contexto Recuperado (FR-008)**:
   - `ANTI_CONTAMINATION_SYSTEM_PROMPT` prohíbe usar conocimiento previo o rellenar vacíos y obliga a indicar explícitamente que no se dispone de la información faltante.
6. **Aviso de Degradación de Persistencia (`persistence_available=False`)**:
   - `"\n\n[Aviso: El almacenamiento temporal de sesiones y fichas no está disponible en este momento; esta respuesta se generó sin guardar tu historial ni cambios de personaje.]"`

---

## 3. Contratos Internos de Servicio (Python)

### `OllamaLLMClient` (`agent/src/dmai_agent/llm/ollama_client.py`)
- Carga `OLLAMA_BASE_URL`, `OLLAMA_MODEL` (`rol-qwen3:latest`, ~8.2B `Q3_K_M`, `num_ctx = 8192`, sin nuevos modelos), `OLLAMA_TIMEOUT_SECONDS`, `OLLAMA_TEMPERATURE` y `OLLAMA_THINK` exclusivamente desde `Settings` (`.env`, cero defaults para URL/modelo).
- `async def generate(self, system_prompt: str, user_prompt: str, *, temperature: float | None = None, think: bool | None = None, options: dict[str, Any] | None = None) -> str`: invoca `POST ${OLLAMA_BASE_URL}/api/chat` con `model=OLLAMA_MODEL`, `stream=False`, `options={"temperature": resolved_temperature, ...}` y campo opcional `think` (resuelto desde el parámetro por llamada o `OLLAMA_THINK`).
- `options` opcionales soportadas en `generate()` y `generate_with_tools()`: `num_predict`, `repeat_penalty`, `top_k`, `top_p` y `num_ctx` (validado `<= 8192`). Se evita modificar `num_ctx` de forma constante entre llamadas para no forzar reasignación de memoria ni invalidación de *KV cache*.
- `async def check_health(self) -> bool`: comprobación ligera no bloqueante contra Ollama.
- `async def aclose(self) -> None`: cierra el pool `httpx.AsyncClient`.

### `DeterministicLLMClient` (`agent/src/dmai_agent/llm/ollama_client.py`)
- Envoltorio compatible con `LLMClient` que aplica `temperature=0.0` por defecto **únicamente cuando el llamador no especifica `temperature`** (`temperature is None`).
- Si el código en Python pasa explícitamente `temperature`, `think` o `options` correspondientes a un perfil de tarea distinto (p. ej. perfil conversacional/elaborado), `DeterministicLLMClient` **DEBE preservarlos y reenviarlos** al cliente subyacente sin sobrescribir `temperature` a `0.0`.

### `DomainPreFilter` (`agent/src/dmai_agent/graph/prefilter.py`)
- `def classify_with_flags(self, query: str) -> tuple[IntentType, bool]`: clasifica en `< 5 ms` devolviendo `(intent, mixed_greeting)`.

### `MongoPersistenceService` (`agent/src/dmai_agent/persistence/mongo_store.py`)
- Conexión exclusiva por `MONGO_URI` y `MONGODB_DB`; todas las consultas filtran estrictamente por `session_key` (nunca accede a `users` ni a otras sesiones).
