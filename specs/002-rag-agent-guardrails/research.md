# Phase 0 Research: Agente Conversacional con Guardrails Anti-Alucinación, RAG para Ollama y Creación Guiada de Personajes

**Feature**: `002-rag-agent-guardrails` | **Date**: 2026-12-02

## 1. Integración con Ollama Configurada Exclusivamente en `.env` (Cero Hardcoding)

- **Decision**: Sustituir la inferencia acoplada a `Qwen/Qwen2.5-0.5B-Instruct` en `api-agent` por un cliente asíncrono **`OllamaLLMClient`** (`httpx.AsyncClient` hacia `${OLLAMA_BASE_URL}/api/chat` con `stream=False`) que implementa la interfaz `LLMClient`. Tanto `api-agent` como `discord-bot` validan `OLLAMA_BASE_URL` y `OLLAMA_MODEL` mediante `pydantic-settings` como campos obligatorios sin valores por defecto ni URLs/modelos hardcodeados (FR-002, Constitución v3.0.0 Principio IV).
- **Startup Validation & Determinism**:
  - Si `OLLAMA_BASE_URL` o `OLLAMA_MODEL` falta, está vacío o `OLLAMA_BASE_URL` no tiene esquema `http://`/`https://`, `Settings()` lanza `ValidationError` de forma inmediata y explícita al arrancar el servicio.
  - Las peticiones a Ollama envían `options: {"temperature": settings.ollama_temperature}` (configurable en `.env`, valor recomendado `0.0`–`0.1` para respuestas reproducibles y fieles al contexto recuperado, US4-AS3).
  - Durante `lifespan`, `api-agent` no bloquea el arranque descargando pesos de un LLM en Hugging Face; verifica conectividad con Ollama de forma no bloqueante en `/health` con timeout acotado (`HEALTH_COMPONENT_TIMEOUT_SECONDS`).
- **Rationale**: Cumple FR-002 y la Constitución v3.0.0, elimina el acoplamiento a `Qwen/Qwen2.5-0.5B-Instruct` y permite utilizar modelos locales más capaces en Ollama manteniendo la reproducibilidad.
- **Alternatives considered**:
  - *Mantener `Qwen/Qwen2.5-0.5B-Instruct` como fallback silencioso*: Prohibido explícitamente por FR-002 y la Constitución v3.0.0.
  - *Usar LangChain `ChatOllama`*: Introduce una dependencia adicional innecesaria cuando `httpx.AsyncClient` con esquemas Pydantic v2 ya está probado en `discord-bot` y da control total sobre timeouts y errores tipados.

## 2. Exposición Dual-Mode de RAG y Guardrails (FR-001)

- **Decision**: Exponer las capacidades de RAG (Qdrant + MongoDB) y guardrails anti-alucinación en **doble modo**:
  1. **Modo A — Servicio completo (`POST /agent/query`)**: `api-agent` ejecuta el grafo LangGraph completo e invoca a Ollama mediante `OllamaLLMClient`.
  2. **Modo B — Contexto y Guardrails validados (`POST /agent/context`)**: `api-agent` ejecuta el pre-filtro determinista, la recuperación en Qdrant (`RAG_SCORE_THRESHOLD`), la lectura autorizada en MongoDB y la actualización no lineal de ficha, devolviendo un `GuardedContextResponse` (`allow_llm`, `cutoff_message`, `system_prompt`, `user_prompt`, `sources`, `max_score`, `character_sheet`, `next_suggested_step`, `persistence_available`). Los consumidores directos de Ollama (como `discord-bot`) consultan este contexto antes de invocar a Ollama y respetan `allow_llm=False` devolviendo `cutoff_message` sin llamar a Ollama.
- **Rationale**: Satisface FR-001 y reconcilia la arquitectura de `api-agent` con el consumo directo de Ollama desde `discord-bot` definido en la Constitución v3.0.0.
- **Alternatives considered**:
  - *Duplicar la lógica de embeddings (`BAAI/bge-m3`), Qdrant y guardrails dentro de `discord-bot`*: Aumentaría el consumo de RAM duplicando el modelo de embeddings y crearía divergencia entre ambos servicios.

## 3. Saludos Naturales por Ollama y Manejo de Mensajes Mixtos (FR-005, FR-006)

- **Decision**: Actualizar `DomainPreFilter` para clasificar las intenciones en:
  1. **`greeting`** (saludo puro, p. ej. `"Hola"`, `"Buenos días"`, `"¿Qué tal?"`, `"Hey"`): ya **NO** devuelve una plantilla robótica fija. En su lugar, habilita `allow_llm=True` hacia Ollama sin requerir recuperación previa en Qdrant, usando un `GREETING_SYSTEM_PROMPT` breve que instruye a responder con naturalidad y cercanía en español como asistente del juego de rol.
  2. **`out_of_domain`**: consultas sobre temas ajenos a Qdrant/MongoDB (recetas, programación, cultura general, finanzas, etc.), sistemas de rol externos (`D&D`, `5e`, `Pathfinder`, `WoW`, `Call of Cthulhu`, etc.) o intentos de *prompt injection*. Se rechaza determinísticamente sin invocar a Ollama (`OUT_OF_DOMAIN_MESSAGE`).
  3. **Mensajes mixtos (`saludo + fuera de dominio`)**: si el mensaje contiene un saludo inicial acompañado de una petición claramente fuera de dominio (p. ej. `"Hola, ¿me das una receta de paella?"`), se responde con un saludo breve y natural seguido del rechazo estricto fuera de dominio, sin responder nunca al tema externo (US2-AS2). Si mezcla saludo + pregunta del manual (p. ej. `"Hola, ¿cómo funciona la iniciativa?"`), se enruta a `rules_query` para consultar Qdrant y responder naturalmente.
  4. **`character_creation`** y **`rules_query`**: pasan obligatoriamente por recuperación en Qdrant y lectura autorizada en MongoDB.
- **Rationale**: Cumple FR-005, FR-006, US2-AS1 y US2-AS2 manteniendo latencia cero de Qdrant en saludos puros y tolerancia cero ante temas externos.
- **Alternatives considered**:
  - *Dejar que Ollama decida si una pregunta es fuera de dominio*: Riesgo de *prompt injection* y de que Ollama responda con conocimiento preentrenado.

## 4. Cero Relleno de Vacíos, Corte sin Ollama y Citas Obligatorias (FR-007, FR-008, FR-009)

- **Decision**:
  - **Corte previo sin Ollama (FR-007)**: Para consultas informativas (`rules_query`) que no encuentren fragmentos en Qdrant con `score >= RAG_SCORE_THRESHOLD` **ni** datos aplicables en el contexto autorizado de MongoDB, el sistema **omite por completo la llamada a Ollama** y devuelve exactamente `"No tengo datos sobre esa consulta en el manual"` (`no_data_cutoff`).
  - **Cero relleno de vacíos (FR-008)**: Cuando existen fragmentos relevantes en Qdrant o datos en MongoDB pero hay vacíos parciales, se invoca a Ollama con `ANTI_CONTAMINATION_SYSTEM_PROMPT` reforzado que prohíbe explícitamente usar conocimiento externo o deducir/rellenar huecos y exige declarar explícitamente que no se tiene esa información para cualquier detalle ausente.
  - **Citas garantizadas (FR-009, SC-004)**: Toda respuesta generada por Ollama a partir de fragmentos de Qdrant incluye citas claras de la fuente (`payload.fuente`) obtenidas de los metadatos. Se mantiene `ensure_sources_appended` como garantía programática final cuando el modelo no incluya explícitamente las referencias en el cuerpo.
- **Rationale**: Garantiza 100% de cumplimiento de SC-003 y SC-004 independientemente de las variaciones de redacción del modelo configurado en Ollama.

## 5. Ámbito Autorizado en MongoDB y Aislamiento de Sesión (FR-006, FR-010, FR-011)

- **Decision**: El dominio autorizado de MongoDB para responder consultas del LLM se restringe estrictamente a:
  1. El historial reciente (`character_sessions`) y la ficha de personaje activa 1:1 (`characters`) pertenecientes exclusivamente al `session_key` del solicitante (`discord:thread:<id>`, `discord:dm:<id>` o `admin:<session_id>`).
  2. Metadatos no sensibles de documentos del manual (`documents`, p. ej. títulos o fuentes indexadas si el jugador pregunta qué documentos están cargados).
  - Se excluyen **estrictamente** la colección `users` (credenciales administrativas) y cualquier documento perteneciente a otro `session_key`.
  - Ante indisponibilidad temporal de MongoDB (`PyMongoError`), el sistema degrada a modo *stateless* con Qdrant + Ollama y añade el aviso controlado al usuario sin exponer `MONGO_URI`.
- **Rationale**: Cumple FR-006, FR-010 y FR-011 con aislamiento estricto de datos por sesión.

## 6. Concurrencia No Bloqueante (FR-003, SC-006)

- **Decision**: Mantener `InferenceGate` (`asyncio.Semaphore` con `INFERENCE_MAX_CONCURRENCY` e `INFERENCE_QUEUE_TIMEOUT_SECONDS`) únicamente alrededor de la llamada asíncrona hacia Ollama (`httpx.AsyncClient`). Las rutas `/health`, `/health/live` y los cortes deterministas (`out_of_domain_cutoff`, `no_data_cutoff`, `sheet_action`) no adquieren el `InferenceGate`, respondiendo en `< 500 ms` aunque haya inferencias Ollama en curso.
- **Rationale**: Cumple FR-003 y SC-006 sin bloquear el event loop de FastAPI.

### 5. Prevención de Contaminación CSV y Balance de Presupuesto de Contexto (2026-12-17)

- **Decision**:
  1. Restringir el fallback #2 de `MongoCsvTool.execute` (`csv_mongo_tool.py`) para que **solo** devuelva filas principales cuando `search_text` esté vacío o la consulta exprese explícitamente intención de listado/ranking (`_RANKING_HINT_RE`); si `search_text` contiene un nombre específico sin coincidencia literal ni por tokens, devolver `rows: []` (0 evidencias).
  2. Reforzar `CSV_TOOL_PLANNER_SYSTEM_PROMPT` para que no consulte colecciones `*_spells` u otras tablas ante preguntas sobre mecánicas generales de clase o recursos (p. ej. Cordura, Abrazar las Sombras, Descanso).
  3. Asignar puntuación diferenciada a coincidencias parciales por token en CSV (`< 1.0`, p. ej. `0.45`) en lugar de `1.0` plano, y en `workflow.py` (`_truncate_docs` / ensamblaje de resultados) reservar al menos el 50% de `RAG_CONTEXT_MAX_CHARS` para fragmentos de Qdrant cuando existan resultados de ambas fuentes.
  4. Añadir regla explícita en `ANTI_CONTAMINATION_SYSTEM_PROMPT` prohibiendo inferir mecánicas generales desde columnas/filas de tablas CSV, y registrar `dropped_docs_count` en `_log_turn`.
- **Rationale**: Evita que 15 filas no coincidentes de `shadow_spells.csv` con `score=1.0` consuman todo `RAG_CONTEXT_MAX_CHARS` y expulsen los fragmentos narrativos de Qdrant, eliminando la causa raíz de alucinaciones observada en producción.
- **Alternatives considered**:
  - *Aumentar únicamente `RAG_CONTEXT_MAX_CHARS`*: Incrementaría la latencia de Ollama en CPU y mantendría el ruido de 15 hechizos irrelevantes en el prompt.
