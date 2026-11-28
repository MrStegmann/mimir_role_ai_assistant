# Data Model: Agente Conversacional con Guardrails Anti-Alucinación y Creación Guiada de Personajes

**Feature**: `002-rag-agent-guardrails` | **Date**: 2026-11-27

## 1. Entidades de Configuración (`Settings`)

Extensión de `dmai_agent.config.Settings` (`pydantic-settings`) conectando Qdrant y MongoDB siempre por URI y fijando el modelo ultraligero:

| Campo | Tipo | Valor / Regla | Descripción |
|-------|------|---------------|-------------|
| `qdrant_uri` | `str` | Requerido (`QDRANT_URI`) | URI de conexión al servicio Qdrant (alias `QDRANT_URL`). |
| `qdrant_api` | `str \| None` | `None` (`QDRANT_API`) | Clave API opcional para instancias Qdrant autenticadas (nunca expuesta en logs ni specs). |
| `llm_model_id` | `Literal["Qwen/Qwen2.5-0.5B-Instruct"]` | `"Qwen/Qwen2.5-0.5B-Instruct"` | Identificador fijo obligatorio del modelo causal ultraligero en Hugging Face (rechaza cualquier otro valor en validación). |
| `llm_quantization` | `Literal["auto", "4bit", "8bit", "fp16", "bf16", "fp32"]` | `"auto"` | Modo de precisión/cuantización para carga única. |
| `llm_device` | `Literal["auto", "cuda", "cpu"]` | `"auto"` | Dispositivo destino; en `auto` usa CUDA si está disponible y CPU `fp32` en caso contrario. |
| `llm_max_new_tokens` | `int` (`>= 32`) | `512` | Límite máximo de tokens generados por respuesta. |
| `rag_score_threshold` | `float \| None` | `0.015` | Umbral mínimo de relevancia sobre resultados RRF de Qdrant; por debajo se activa el corte fijo. |
| `mongo_uri` | `str` | Requerido (`MONGO_URI`) | URI de conexión asíncrona a MongoDB (alias `MONGODB_URI`). |
| `mongodb_db` | `str` | Requerido (`MONGODB_DB`) | Nombre de la base de datos en MongoDB. |
| `session_history_window` | `int` (`>= 1`) | `10` | Número máximo de turnos recientes cargados como contexto de conversación. |

---

## 2. Estado del Grafo LangGraph (`AgentGraphState`)

`TypedDict` que recorre el grafo determinista *Tool-First*:

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `session_key` | `str` | Clave única normalizada (`discord:thread:<id>`, `discord:dm:<id>`, `admin:<session_id>`). |
| `query` | `str` | Consulta original del jugador (recortada). |
| `intent` | `Literal["greeting_help", "out_of_domain", "character_creation", "rules_query"]` | Clasificación producida por el pre-filtro determinista. |
| `history` | `list[ConversationTurn]` | Ventana reciente de turnos cargados desde MongoDB (vacía si `persistence_available=False`). |
| `character_sheet` | `CharacterSheet \| None` | Ficha activa del jugador en la sesión (o `None` si aún no existe / BD caída). |
| `retrieved_docs` | `list[SearchResult]` | Todos los fragmentos devueltos por `HybridRetriever.search` antes del filtro estricto. |
| `valid_docs` | `list[SearchResult]` | Fragmentos con `score >= rag_score_threshold`. |
| `max_score` | `float \| None` | Mayor puntuación observada entre los candidatos evaluados. |
| `sources` | `list[str]` | Lista deduplicada de referencias `payload.fuente` de los fragmentos utilizados. |
| `decision` | `Literal["help_template", "out_of_domain_cutoff", "no_data_cutoff", "llm_generated", "sheet_action"]` | Decisión final tomada por el grafo. |
| `response` | `str` | Respuesta final devuelta al jugador (incluyendo citas o aviso de persistencia si aplica). |
| `llm_invoked` | `bool` | Bandera de observabilidad (`False` en todos los cortes deterministas). |
| `persistence_available` | `bool` | Indica si MongoDB respondió correctamente en el turno actual. |

### Transiciones de Estado del Grafo

```text
START
  └─▶ validate_and_route
        ├─[greeting_help]────────▶ fixed_help_response ──────────▶ END (decision="help_template", llm_invoked=False)
        ├─[out_of_domain]────────▶ fixed_out_of_domain_response ─▶ END (decision="out_of_domain_cutoff", llm_invoked=False)
        └─[rules_query | character_creation]
              └─▶ retrieve_from_qdrant
                    └─▶ evaluate_threshold
                          ├─[valid_docs == [] and not is_pure_sheet_action]─▶ fixed_no_data_response ─▶ END (decision="no_data_cutoff", llm_invoked=False)
                          ├─[is_pure_sheet_action]──────────────────────────▶ generate_response ──────▶ END (decision="sheet_action", llm_invoked=False)
                          └─[valid_docs != [] and not is_pure_sheet_action]─▶ generate_response ──────▶ END (decision="llm_generated", llm_invoked=True)
```

---

## 3. Persistencia en MongoDB vía URI (`character_sessions` y `characters`)

### 3.1 `ConversationTurn` (Subdocumento en `character_sessions`)

| Campo | Tipo | Reglas de Validación |
|-------|------|----------------------|
| `role` | `Literal["user", "assistant"]` | Obligatorio. |
| `content` | `str` | No vacío tras `.strip()`. |
| `timestamp` | `datetime` (UTC) | Generado automáticamente si no se provee. |
| `sources` | `list[str]` | Metadatos `fuente` citados (solo para `assistant`). |

### 3.2 `CharacterSession` (Colección `character_sessions`)

| Campo | Tipo | Reglas / Índices |
|-------|------|------------------|
| `session_key` | `str` | **Índice único** `uq_session_key`. Patrón `^(discord:thread:[A-Za-z0-9_-]+|discord:dm:[A-Za-z0-9_-]+|admin:[A-Za-z0-9_-]+)$`. |
| `channel_type` | `Literal["discord_thread", "discord_dm", "admin"]` | Derivado del prefijo de `session_key`. |
| `recent_messages` | `list[ConversationTurn]` | Acotado a los últimos `session_history_window * 2` mensajes (pares usuario/asistente). |
| `active_character_id` | `str \| None` | Referencia al `character_id` activo en `characters`. |
| `pending_reset_confirmation` | `bool` | Por defecto `False`; `True` cuando el jugador pide iniciar un nuevo personaje existiendo uno activo. |
| `created_at` | `datetime` (UTC) | Fecha de creación. |
| `updated_at` | `datetime` (UTC) | Actualizado en cada turno persistido. |

### 3.3 `CharacterSheet` (Colección `characters`)

Relación **1:1 activa** por `session_key` (índice único parcial `uq_active_character_per_session` en `{ "session_key": 1, "status": 1 }` con `partialFilterExpression: { "status": "active" }`).

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `character_id` | `str` | UUIDv4 generado al crear la ficha. |
| `session_key` | `str` | Sesión propietaria. |
| `status` | `Literal["active", "archived"]` | Estado de la ficha; solo una `active` por `session_key`. |
| `name` | `str \| None` | Nombre opcional del personaje. |
| `raza_linaje` | `str \| None` | Raza o linaje elegido del manual. |
| `atributos` | `dict[str, int]` | Mapa atributo → puntuación (ej. `Fuerza`, `Agilidad`, etc.). |
| `talentos` | `list[str]` | Talentos seleccionados. |
| `rasgos_positivos` | `list[str]` | Rasgos positivos elegidos. |
| `rasgos_negativos` | `list[str]` | Rasgos negativos elegidos. |
| `profesion` | `str \| None` | Profesión elegida del manual. |
| `hechizos` | `list[str]` | Hechizos seleccionados. |
| `aptitudes_heroicas` | `list[str]` | Aptitudes heroicas seleccionadas o en progreso. |
| `updated_at` | `datetime` (UTC) | Última modificación. |
| `created_at` | `datetime` (UTC) | Fecha de creación. |

### Orden Recomendado de Sugerencia No Lineal

El jugador puede actualizar cualquier campo en cualquier orden; la función `compute_next_suggested_step(sheet)` sugiere el primer campo incompleto siguiendo la secuencia:
1. `raza_linaje`
2. `atributos`
3. `talentos`
4. `rasgos_positivos` / `rasgos_negativos`
5. `profesion`
6. `hechizos`
7. `aptitudes_heroicas`

---

## 4. Contratos HTTP Pydantic v2 (FastAPI)

### `AgentQueryRequest`
- `session_key: str` (validado con el patrón de origen `discord:thread:<id>`, `discord:dm:<id>`, `admin:<session_id>`)
- `query: str` (no vacío, `min_length=1`, `max_length=4000`)

### `AgentQueryResponse`
- `session_key: str`
- `response: str`
- `intent: Literal["greeting_help", "out_of_domain", "character_creation", "rules_query"]`
- `decision: Literal["help_template", "out_of_domain_cutoff", "no_data_cutoff", "llm_generated", "sheet_action"]`
- `sources: list[str]`
- `max_score: float | None`
- `llm_invoked: bool`
- `persistence_available: bool`
- `character_sheet: CharacterSheet | None`
- `next_suggested_step: str | None`

### `HealthResponse`
- `status: Literal["ok", "degraded"]`
- `model_loaded: bool`
- `model_id: str` (`"Qwen/Qwen2.5-0.5B-Instruct"`)
- `quantization_active: str`
- `qdrant_connected: bool`
- `mongodb_connected: bool`

### `CharacterSheetResponse`
- `session_key: str` (validado con el patrón de origen `discord:thread:<id>`, `discord:dm:<id>`, `admin:<session_id>`)
- `character_sheet: CharacterSheet`
- `next_suggested_step: str`
- `persistence_available: bool`
