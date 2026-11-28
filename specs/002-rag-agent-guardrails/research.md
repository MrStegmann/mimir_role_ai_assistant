# Phase 0 Research: Agente Conversacional con Guardrails Anti-Alucinación y Creación Guiada de Personajes

**Feature**: `002-rag-agent-guardrails` | **Date**: 2026-11-27

## 1. Modelo Ultraligero Fijo (`Qwen/Qwen2.5-0.5B-Instruct`) y Calentamiento No Bloqueante en `lifespan`

- **Decision**: Estandarizar como único modelo generativo local **`Qwen/Qwen2.5-0.5B-Instruct`** (`LLM_MODEL_ID="Qwen/Qwen2.5-0.5B-Instruct"`), cargado una sola vez mediante `DeferredLocalLLMClient` y `runtime.start_background_warmup()` dentro del `lifespan` de FastAPI. El servidor Uvicorn abre el puerto `8000` de inmediato (reportando `status="degraded"` y `model_loaded=False` en `/health` durante la descarga/carga inicial) mientras un hilo de trabajo carga `AutoTokenizer` y `AutoModelForCausalLM` bajo un `asyncio.Lock` de carga única, pasando a `status="ok"` y `model_loaded=True` al finalizar.
- **Hardware, `dtype` & Caching Strategy**:
  - Usar el argumento moderno `dtype=` (nunca el obsoleto `torch_dtype=`) en `AutoModelForCausalLM.from_pretrained`.
  - Cuando `LLM_QUANTIZATION` es `4bit` u `8bit` y `torch.cuda.is_available()` es `True`, construir `BitsAndBytesConfig` con `device_map="auto"`.
  - En entornos CPU o contenedores `python:3.11-slim` sin GPU, `Qwen/Qwen2.5-0.5B-Instruct` (~1 GB en disco, ~2 GB en RAM `fp32` con `low_cpu_mem_usage=True`) se ejecuta de forma rápida y segura sin riesgo de muertes por OOM (`ExitCode 137`) (FR-001, FR-002).
  - Montar `./hf_cache:/root/.cache/huggingface` (`HF_HOME=/root/.cache/huggingface`), soportar `HF_TOKEN` opcional desde entorno y definir `start_period: 300s` en el healthcheck de `api-agent`.
  - En el cierre del `lifespan` (`aclose()`), cancelar cualquier tarea de calentamiento en vuelo, liberar referencias del modelo/pipeline y ejecutar `gc.collect()` + `torch.cuda.empty_cache()` si CUDA está disponible.
- **Rationale**: Usar siempre `Qwen/Qwen2.5-0.5B-Instruct` elimina cuellos de botella de descarga (~15 GB en modelos 7B) y agotamiento de RAM en contenedores Docker CPU, mientras que `DeferredLocalLLMClient` evita que `api-agent` bloquee el arranque de servicios dependientes como `discord-bot`.
- **Alternatives considered**:
  - *Modelos pesados (`7B` / `3B`) con carga síncrona en `lifespan`*: Descartados; provocaban timeouts de healthcheck en Docker Compose y agotamiento de memoria (~28 GB RAM en CPU `fp32`).
  - *Servidor de inferencia externo (vLLM/Ollama)*: Contradice la Constitución v2.0.0 (Principio IV).

## 2. Wrapper Determinista (`langchain-huggingface`) y Serialización Asíncrona

- **Decision**: Envolver el pipeline de Hugging Face (`transformers.pipeline("text-generation", ...)`) en `langchain_huggingface.HuggingFacePipeline` y `ChatHuggingFace` con parámetros deterministas estrictos: `do_sample=False`, `temperature=None`, `top_p=None`, `return_full_text=False`, y `max_new_tokens=settings.llm_max_new_tokens`.
- **Concurrency & Non-Blocking Execution**:
  - Encapsular la invocación del modelo detrás de la interfaz `LLMClient` protegida por un `asyncio.Lock` dedicado y ejecutada mediante `asyncio.to_thread(...)` (FR-003).
  - Así, múltiples consultas concurrentes se serializan ordenadamente sin duplicar carga ni disparar consumo de memoria, mientras que `/health` y los cortes deterministas previos a la generación responden concurrentemente en `< 500 ms` / `< 1 s` sin esperar al lock de inferencia (SC-002, SC-005).
- **Rationale**: Garantiza reproducibilidad de respuestas ante entradas idénticas (US4-AS3) y protege la estabilidad del proceso FastAPI.
- **Alternatives considered**:
  - *Ejecución directa en el event loop*: Bloquearía Uvicorn impidiendo responder `/health` durante la inferencia.

## 3. Pre-Filtro Determinista de Dominio e Intenciones (Sin LLM)

- **Decision**: Implementar un nodo inicial `validate_and_route` basado en reglas deterministas (normalización de texto + listas de palabras clave/patrones regex compilados, sin llamadas a LLM) con cuatro salidas claras:
  1. **`greeting_help`**: Saludos puros o preguntas de capacidades (`"hola"`, `"buenas"`, `"qué puedes hacer"`, `"ayuda"`, `"/ayuda"`). Devuelve una plantilla fija determinista explicando el alcance del asistente sin invocar Qdrant ni el LLM.
  2. **`out_of_domain`**: Consultas explícitamente ajenas al sistema de rol (recetas, programación, finanzas, política, etc.), peticiones explícitas sobre otros juegos de rol externos (`"d&d"`, `"dungeons & dragons"`, `"5e"`, `"pathfinder"`, `"world of warcraft"`, `"wow"`, `"vampiro"`, `"call of cthulhu"`, etc.) o intentos de *prompt injection*. Devuelve una plantilla fija de rechazo sin invocar al LLM (FR-006, US2).
  3. **`character_creation`**: Consultas con intención explícita de crear, modificar, revisar o reiniciar un personaje. Se enruta obligatoriamente hacia la recuperación en Qdrant junto con el contexto de la ficha activa en MongoDB.
  4. **`rules_query`**: Consultas válidas de reglas, hechizos, razas, rasgos o aptitudes heroicas. Se enruta obligatoriamente hacia `retrieve_from_qdrant`.
- **Rationale**: Cumple FR-006 y SC-002 (< 1 s, cero coste de inferencia en cortes) y descarga de decisiones de guardia al modelo ultraligero `0.5B`.
- **Alternatives considered**:
  - *Clasificador por LLM*: Introduce latencia, no determinismo y riesgo de alucinación/jailbreak antes del guardrail.

## 4. Grafo Determinista Tool-First en LangGraph

- **Decision**: Construir un `StateGraph` en **LangGraph** (`AgentGraphState` como `TypedDict`) con flujo unidireccional determinista:
  - `START` → `validate_and_route`
  - Condicional desde `validate_and_route`:
    - `greeting_help` → `fixed_help_response` → `END`
    - `out_of_domain` → `fixed_out_of_domain_response` → `END`
    - `rules_query` | `character_creation` → `retrieve_from_qdrant`
  - `retrieve_from_qdrant` (contra Qdrant conectado siempre por `QDRANT_URI`) → `evaluate_threshold`:
    - Invoca `HybridRetriever.search(query, filters=..., limit=top_k, score_threshold=threshold)`.
    - Calcula `max_score` y filtra fragmentos válidos (`score >= threshold`).
    - Si `len(valid_docs) == 0` y no es una acción pura de visualización/confirmación de ficha ya persistida: → `fixed_no_data_response` (devuelve exactamente `"No tengo datos sobre esa consulta en el manual"`) → `END`.
    - Si `len(valid_docs) > 0`: → `generate_response` → `END`.
- **Rationale**: Hace estructuralmente imposible que `Qwen/Qwen2.5-0.5B-Instruct` se ejecute sin recuperación previa y evaluación de umbral (Principio I, SC-001).
- **Alternatives considered**:
  - *Agente ReAct con tool-calling autónomo*: Un modelo de `0.5B` puede omitir llamadas a herramientas o alucinar argumentos; el grafo determinista elimina por diseño esa superficie de fallo.

## 5. System Prompt Anti-Contaminación y Citas Programáticas de Fuentes

- **Decision**: Estructurar el prompt de sistema conciso en español restringiendo la respuesta exclusivamente a `[CONTEXTO DEL MANUAL]` y prohibiendo conocimiento de D&D, Pathfinder, WoW u otros juegos, complementado por `format_sources_block` que adjunta de forma programática el bloque `Fuentes del manual:` a partir de `payload.fuente` de los fragmentos utilizados.
- **Rationale**: Garantizar el bloque de fuentes de forma programática asegura el 100% de cumplimiento de SC-003 con el modelo ultraligero `Qwen/Qwen2.5-0.5B-Instruct` sin depender de que el modelo formatee manualmente las referencias.
- **Alternatives considered**:
  - *Confiar solo en que el LLM escriba la cita*: Riesgo de omisión o formato inconsistente en modelos compactos de `0.5B`.

## 6. Persistencia Asíncrona en MongoDB siempre por URI y Degradación con Gracia

- **Decision**: Usar **`motor`** (`AsyncIOMotorClient`) conectado siempre a través de `MONGO_URI` (alias `MONGODB_URI`) y `MONGODB_DB` en `Settings` (`pydantic-settings`), con timeouts cortos (`serverSelectionTimeoutMS=2000`, `connectTimeoutMS=2000`), eliminando por completo TinyDB del proyecto.
- **Collections & Session Key**:
  - Clave única de sesión: `session_key` con formato determinista `discord:thread:<id>`, `discord:dm:<id>` o `admin:<session_id>`.
  - Colección `character_sessions`: almacena `session_key`, `channel_type`, `recent_messages` (ventana acotada a `SESSION_HISTORY_WINDOW * 2` mensajes), `active_character_id`, `pending_reset_confirmation` (`bool`), `created_at`, `updated_at`.
  - Colección `characters`: almacena la ficha estructurada (`character_id`, `session_key`, `status`: `"active"` | `"archived"`, `raza_linaje`, `profesion`, `atributos`, `talentos`, `rasgos_positivos`, `rasgos_negativos`, `hechizos`, `aptitudes_heroicas`, `created_at`, `updated_at`) con índice único parcial en `(session_key, status)` para `status="active"`.
- **Graceful Degradation**:
  - Todas las operaciones en `MongoPersistenceService` capturan `PyMongoError`, registran el fallo sin exponer `MONGO_URI` y devuelven `persistence_available=False`, respondiendo consultas de reglas en modo *stateless* con aviso claro al usuario.
- **Rationale**: Cumple FR-009, FR-010 y el Principio IV de la Constitución v2.0.0 (MongoDB siempre por URI).
- **Alternatives considered**:
  - *Contenedor local fijo o archivo JSON local*: Descartado por la Constitución v2.0.0.

## 7. Flujo Guiado No Lineal de Creación de Personajes

- **Decision**: Modelar `CharacterSheet` con los campos del manual, extraer actualizaciones parciales en cualquier orden mediante patrones deterministas normalizados (`apply_non_linear_updates` / `resolve_character_turn` sobre `nombre`, `raza_linaje`, `profesion`, pares `atributo=valor`, `talentos`, `rasgos_positivos`, `rasgos_negativos`, `hechizos` y `aptitudes_heroicas`) sin depender de JSON generado por el modelo `0.5B`, respaldar toda orientación generativa exclusivamente con `valid_docs` de Qdrant, calcular `compute_next_suggested_step(sheet)` sugiriendo el primer paso incompleto (`raza_linaje` → `atributos` → `talentos` → `rasgos_positivos`/`rasgos_negativos` → `profesion` → `hechizos` → `aptitudes_heroicas`) y gestionar acciones puras de ficha (`is_pure_sheet_action`: ver ficha activa, solicitar reinicio y confirmar/cancelar reinicio `pending_reset_confirmation` antes de archivar con `status="archived"`) produciendo `decision="sheet_action"` y `llm_invoked=False`.
- **Rationale**: Satisface el flujo flexible no lineal y la regla 1:1 activa por sesión en MongoDB.
- **Alternatives considered**:
  - *Máquina de estados rígida por pasos*: Impediría modificar elecciones previas libremente.
