# Configuración y Arquitectura del Agente DMAI (`dmai-agent`)

Este documento detalla cómo está configurado, estructurado y orquestado el agente conversacional **DMAI** (`agent/src/dmai_agent`), incluyendo su grafo de decisión **Tool-First** en LangGraph, el motor de recuperación híbrida sobre **Qdrant**, la inferencia local mediante **Ollama** (`OllamaLLMClient`), el sistema de persistencia en **MongoDB**, el control de concurrencia y su integración con el bot de **Discord** y el **Backoffice Web**.

---

## 1. Visión General de la Arquitectura

El ecosistema DMAI se divide en tres servicios acoplados mediante HTTP y una base de datos MongoDB compartida ([docker-compose.yml](file:///d:/Github/DMAI/docker-compose.yml)):

1. **`api-agent` ([agent/](file:///d:/Github/DMAI/agent))**: Servicio principal FastAPI + LangGraph (`dmai_agent.api.app:app`, puerto `8000`). Ejecuta el flujo RAG Tool-First, la inferencia local del LLM, la gestión de fichas de personaje (`1:1` por sesión) y la API administrativa del Backoffice (`/admin/*`).
2. **`discord-bot` ([discord/](file:///d:/Github/DMAI/discord))**: Cliente `discord.py` ([bot.py](file:///d:/Github/DMAI/discord/src/dmai_discord/bot.py)) que gestiona el comando `/asistente` (creación de hilos privados no invitables), aplica guardias de servidor/rol (`GUILD_ID`, `PLAYER_ROLE_ID`), controla el rate limit por usuario (`UserRateLimiter`), encola mensajes en orden FIFO por sesión (`SessionQueueManager`) y consume `POST /agent/query`.
3. **`backoffice-web` ([backoffice/](file:///d:/Github/DMAI/backoffice))**: SPA en React 18 + TypeScript + Vite servida en el puerto `3000` (`80` interno) para administrar el corpus (`docs/manual`) y probar el agente inspeccionando chunks, scores RRF, intención y decisiones del grafo.

```mermaid
flowchart TB
    subgraph Clientes["Canales de Entrada"]
        Discord["Discord Bot (dmai-discord)<br/>Hilos Privados / DMs"]
        Backoffice["Backoffice Web (React SPA)<br/>Gestión Corpus & Chat Debug"]
    end

    subgraph AgentService["Servicio api-agent (FastAPI :8000)"]
        API["Endpoints FastAPI<br/>/agent/* | /admin/* | /health*"]
        Lifespan["AgentRuntime (Carga Única)<br/>OllamaLLMClient + Qdrant + MongoDB"]
        Workflow["AgentWorkflow (LangGraph)<br/>Flujo Determinista Tool-First"]
        PreFilter["DomainPreFilter (<5 ms)<br/>Regex & Normalización NFD"]
        CharFlow["CharacterFlow<br/>Extracción No Lineal & Reinicio"]
        Gate["InferenceGate (FIFO Semaphore)<br/>& WriteSerializer (asyncio.Lock)"]
        LLM["OllamaLLMClient<br/>POST {OLLAMA_BASE_URL}/api/chat"]
        Embed["BgeM3EmbeddingProvider<br/>BAAI/bge-m3 (Dense + Sparse)"]
    end

    subgraph Storage["Persistencia y Motores Externos"]
        Qdrant[("Qdrant Vector DB<br/>Colección Híbrida RRF")]
        Mongo[("MongoDB (dmai_characters)<br/>6 Colecciones")]
        Manual[("Disco: docs/manual<br/>.md, .txt, .csv")]
    end

    Discord -->|"POST /agent/query"| API
    Backoffice -->|"Cookie JWT /admin/*"| API
    API --> Lifespan
    Lifespan --> Workflow
    Workflow --> PreFilter
    Workflow --> CharFlow
    Workflow --> Embed
    Embed -->|"Prefetch Dense+Sparse (RRF)"| Qdrant
    Workflow --> Gate
    Gate --> LLM
    Workflow -->|"Motor Async"| Mongo
    API -->|"CorpusSyncService"| Manual
    API -->|"CorpusSyncService"| Qdrant
    Discord -->|"discord_threads"| Mongo
```

---

## 2. Configuración Central (`Settings` y Variables de Entorno)

La configuración del agente está centralizada en [`Settings`](file:///d:/Github/DMAI/agent/src/dmai_agent/config.py#L12-L231) (basada en `pydantic-settings`), que carga automáticamente `.env` o `../.env`.

### 2.1. Vector Store (Qdrant) y Embeddings Locales
| Variable | Propiedad en `Settings` | Valor por Defecto | Descripción |
| :--- | :--- | :--- | :--- |
| `QDRANT_URI` | `qdrant_uri` | *(Obligatorio)* | URL del cluster Qdrant (o `:memory:` en tests). |
| `QDRANT_API` | `qdrant_api` | `None` | API Key de Qdrant Cloud (opcional en local). |
| `QDRANT_COLLECTION` | `qdrant_collection` | `"dmai_manual"` | Nombre de la colección vectorial híbrida. |
| `QDRANT_UPSERT_BATCH_SIZE` | `qdrant_upsert_batch_size` | `64` | Tamaño de lote al insertar puntos en Qdrant ($\ge 1$). |
| `MANUAL_DIR` | `manual_dir` | `Path("docs/manual")` | Ruta física a los documentos del manual (`.md`, `.txt`, `.csv`). |
| `EMBEDDING_MODEL_NAME` | `embedding_model_name` | `"BAAI/bge-m3"` | Modelo local de Hugging Face para embeddings híbridos. |
| `EMBEDDING_DEVICE` | `embedding_device` | `"cpu"` | Dispositivo PyTorch para cálculo de embeddings (`cpu` / `cuda`). |
| `EMBEDDING_MAX_LENGTH` | `embedding_max_length` | `1024` | Longitud máxima de tokens por fragmento al generar embeddings en `BAAI/bge-m3` (`128`–`8192`). |

### 2.2. Chunking Estructural y Recuperación RAG
| Variable | Propiedad en `Settings` | Valor por Defecto | Descripción |
| :--- | :--- | :--- | :--- |
| `CHUNK_MAX_CHARS` | `chunk_max_chars` | `1800` | Límite máximo de caracteres por fragmento (narrativa y tablas divididas por grupos de filas, $\ge 100$). |
| `RAG_TOP_K` | `rag_top_k` | `5` | Número máximo de fragmentos devueltos por consulta ($\ge 1$). |
| `RAG_SCORE_THRESHOLD` | `rag_score_threshold` | `0.015` | Umbral mínimo de puntuación RRF para considerar válido un chunk. |
| `RAG_CONTEXT_MAX_CHARS` | `rag_context_max_chars` | `3000` | Presupuesto máximo de caracteres del contexto RAG enviado al LLM ($\ge 200$). |

### 2.2.1. Subgrafo de Reglas y Lore (`rules_rag`, feature 006)
| Variable | Propiedad en `Settings` | Valor por Defecto | Descripción |
| :--- | :--- | :--- | :--- |
| `RULES_RAG_SCORE_THRESHOLD` | `rules_rag_score_threshold` | `0.48` efectivo | Umbral estricto (`score >= umbral`) del subgrafo; si no se define o se deja vacío usa `RAG_SCORE_THRESHOLD` y, si este tampoco se define, `0.48`. Rango recomendado `0.45`–`0.55`. |
| `RULES_RAG_PER_QUERY_K` | `rules_rag_per_query_k` | `5` | Fragmentos Qdrant por consulta autónoma ($\ge 1$). |
| `RULES_RAG_TOTAL_K` | `rules_rag_total_k` | `6` | Evidencia total tras merge/dedup ($\ge 1$). |
| `RULES_RAG_HISTORY_TURNS` | `rules_rag_history_turns` | `4` | Turnos limpios máximos usados **solo** para reescribir la consulta (`2`–`4`). |
| `RULES_RAG_MAX_GENERATION_ATTEMPTS` | `rules_rag_max_generation_attempts` | `2` | Cap duro de generación: intento inicial + un único reintento (`1`–`2`). |
| `RULES_RAG_MAX_ANSWER_CHARS` | `rules_rag_max_answer_chars` | `1800` | Longitud objetivo de la respuesta final. |
| `RULES_RAG_REWRITE_TIMEOUT_SECONDS` | `rules_rag_rewrite_timeout_seconds` | `8.0` | Timeout de construcción de consultas autónomas ($> 0$). |
| `RULES_RAG_VERIFY_TIMEOUT_SECONDS` | `rules_rag_verify_timeout_seconds` | `20.0` | Timeout de verificación de fidelidad ($> 0$). |
| `RULES_RAG_RETRIEVAL_TIMEOUT_SECONDS` | `rules_rag_retrieval_timeout_seconds` | `15.0` | Timeout de recuperación Qdrant por consulta ($> 0$). |

> El subgrafo es determinista en los pasos de control (`domain_filter` sin LLM; reescritura, generación, reintento y fidelidad con salida estructurada y temperatura `0.0` forzada por el adaptador `DeterministicLLMClient`, independiente de `OLLAMA_TEMPERATURE`). El corpus oficial vive en `docs/manual` (`MANUAL_DIR`) y debe indexarse en Qdrant antes de la validación E2E. No se almacenan secretos en `.env.example` ni en `specs/`.

### 2.3. Inferencia Local del LLM (Ollama)
| Variable | Propiedad en `Settings` | Valor por Defecto | Descripción |
| :--- | :--- | :--- | :--- |
| `OLLAMA_BASE_URL` | `ollama_base_url` | *(Obligatorio)* | URL base HTTP/HTTPS de la instancia local de Ollama. |
| `OLLAMA_MODEL` | `ollama_model` | *(Obligatorio)* | Nombre exacto del modelo disponible en Ollama (`ollama list`). |
| `OLLAMA_TIMEOUT_SECONDS` | `ollama_timeout_seconds` | `120.0` | Timeout HTTP máximo por consulta hacia Ollama (segundos, $> 0$). |
| `OLLAMA_TEMPERATURE` | `ollama_temperature` | `0.0` | Temperatura de generación para Ollama (`0.0` a `1.0`). |
| `LLM_GENERATION_TIMEOUT_SECONDS`| `llm_generation_timeout_seconds`| `90.0` | Presupuesto de referencia de generación en observabilidad (segundos). |

### 2.4. Persistencia (MongoDB), Sesiones y Concurrencia
| Variable | Propiedad en `Settings` | Valor por Defecto | Descripción |
| :--- | :--- | :--- | :--- |
| `MONGO_URI` | `mongo_uri` | *(Obligatorio)* | URI de conexión a MongoDB. |
| `MONGODB_DB` | `mongodb_db` | `"dmai_characters"` | Base de datos unificada en MongoDB. |
| `SESSION_HISTORY_WINDOW` | `session_history_window` | `10` | Ventana de turnos (`user` + `assistant`, hasta `window * 2` mensajes). |
| `INFERENCE_MAX_CONCURRENCY` | `inference_max_concurrency` | `1` | Máximo de inferencias simultáneas en `InferenceGate` ($\ge 1$). |
| `INFERENCE_QUEUE_TIMEOUT_SECONDS`| `inference_queue_timeout_seconds`| `60.0` | Espera máxima en cola antes de emitir `system_busy` ($> 0$). |
| `HEALTH_COMPONENT_TIMEOUT_SECONDS`| `health_component_timeout_seconds`| `2.0` | Timeout individual por componente en `GET /health` ($> 0$). |
| `LOG_LEVEL` | `log_level` | `"INFO"` | Nivel de logging JSON en `loguru` (`DEBUG`, `INFO`, `WARNING`, `ERROR`). |

### 2.5. Autenticación del Backoffice y CORS
| Variable | Propiedad en `Settings` | Valor por Defecto | Descripción |
| :--- | :--- | :--- | :--- |
| `ADMIN_USERNAME` | `admin_username` | `"admin"` | Usuario administrador único sincronizado en MongoDB al arrancar. |
| `ADMIN_PASSWORD_HASH` | `admin_password_hash` | `""` | Hash `bcrypt` de la contraseña del administrador (`pwdlib[bcrypt]`). En `.env` debe ir entre comillas simples (`'$2b$12$...'`) o con `$$` para evitar que Docker Compose interpole `$G3enCc93` como variable vacía. |
| `JWT_SECRET` | `jwt_secret` | `"replace_with..."` | Secreto HS256 para firmar la cookie `dmai_admin_session`. |
| `JWT_EXPIRE_MINUTES` | `jwt_expire_minutes` | `480` | Duración de la sesión administrativa en minutos (8 horas por defecto). |
| `COOKIE_SECURE` | `cookie_secure` | `False` | Atributo `Secure` de la cookie HttpOnly (`True` en HTTPS). |
| `BACKOFFICE_CORS_ORIGINS` | `backoffice_cors_origins` | `["http://localhost:5173", "http://localhost:3000"]` | Lista JSON o separada por comas de orígenes CORS permitidos. |

> [!IMPORTANT]
> **Relación crítica de Timeouts entre Discord y el Agente**:
> El timeout del cliente HTTP en el bot de Discord (`AGENT_API_TIMEOUT_SECONDS`, por defecto `300.0` s) **debe ser estrictamente mayor** que la suma de la espera máxima en cola y el tiempo de generación:
> $$\text{AGENT\_API\_TIMEOUT\_SECONDS} > \text{INFERENCE\_QUEUE\_TIMEOUT\_SECONDS} (60\text{ s}) + \text{LLM\_GENERATION\_TIMEOUT\_SECONDS} (90\text{ s})$$

---

## 3. Ciclo de Vida (`Lifespan`) y Carga Diferida del Modelo

Al iniciar la aplicación FastAPI en [`create_app()`](file:///d:/Github/DMAI/agent/src/dmai_agent/api/app.py#L320-L354), se ejecuta un `lifespan` de carga única (`single-load`) que instancia [`AgentRuntime`](file:///d:/Github/DMAI/agent/src/dmai_agent/api/app.py#L117-L236) y lo almacena en `app.state.runtime`:

1. **Inicialización de Clientes**:
   - Crea el cliente de Qdrant ([`build_qdrant_client`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/qdrant_store.py#L17-L25)), [`QdrantCorpusStore`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/qdrant_store.py#L28-L137), [`BgeM3EmbeddingProvider`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/embeddings.py#L32-L129) y [`HybridRetriever`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/retriever.py#L13-L141).
   - Instancia un único `WriteSerializer` y un único `InferenceGate`.
   - Comparte el mismo cliente `AsyncIOMotorClient` entre [`MongoPersistenceService`](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/mongo_store.py#L23-L241), [`AdminStore`](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/admin_store.py#L35-L271) y [`DocumentRegistry`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/document_registry.py#L16-L119).
2. **Aseguramiento de Índices y Usuario Admin**:
   - Crea de forma idempotente los índices únicos en MongoDB (`character_sessions`, `characters`, `users`, `sessions`, `messages`, `documents`).
   - Sincroniza las credenciales `ADMIN_USERNAME` y `ADMIN_PASSWORD_HASH` en la colección `users` ([`sync_admin_user`](file:///d:/Github/DMAI/agent/src/dmai_agent/api/admin_auth.py#L43-L50)).
3. **Cliente HTTP Ollama (`OllamaLLMClient`)**:
   - [`OllamaLLMClient`](file:///c:/Users/pjste/Documents/GitHub/dm_ai_assistant/agent/src/dmai_agent/llm/ollama_client.py) se conecta directamente a la instancia local de Ollama (`POST {OLLAMA_BASE_URL}/api/chat` con `stream=False`) sin cargar pesos de modelos causales en el proceso de `api-agent`.
   - En el cierre del lifespan (`runtime.aclose()`), cierra limpiamente el pool HTTP asíncrono (`httpx.AsyncClient`).

---

## 4. Flujo Conversacional en LangGraph (`AgentWorkflow`)

El núcleo de decisión del agente reside en [`AgentWorkflow`](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/workflow.py#L36-L409), que compila un `StateGraph(AgentGraphState)` estrictamente **Tool-First** (es imposible llegar al LLM sin haber ejecutado antes la recuperación en Qdrant y superado el umbral de relevancia, salvo acciones puras sobre la ficha como verla o confirmar su reinicio).

### 4.1. Diagrama del Grafo de Estado (`StateGraph`)

```mermaid
flowchart TD
    START((START)) --> V["validate_and_route<br/>1. Carga sesión y ficha de MongoDB<br/>2. Clasifica intent con DomainPreFilter"]

    V -->|"intent == greeting"| H["generate_greeting<br/>decision = greeting_llm<br/>llm_invoked = True (sin Qdrant)"]
    V -->|"intent == out_of_domain"| O["fixed_out_of_domain_response<br/>decision = out_of_domain_cutoff<br/>llm_invoked = False"]
    V -->|"intent in (rules_query, character_creation)"| RW["rewrite_query<br/>Consulta autocontenida (2-4 turnos limpios)"]
    RW --> R["retrieve_from_qdrant<br/>HybridRetriever.search(top_k)"]

    R --> E["evaluate_threshold<br/>Filtra doc.score >= score_threshold (0.015)"]

    E -->|"valid_docs vacío<br/>(y no es acción pura de ficha)"| N["fixed_no_data_response<br/>decision = no_data_cutoff<br/>llm_invoked = False"]
    E -->|"valid_docs >= 1<br/>O acción pura de ficha"| G["generate_response"]

    subgraph NodoGeneracion["Nodo generate_response"]
        G1["¿intent == character_creation?"] -->|"Sí: resolve_character_turn()"| G2{"¿Es acción pura?<br/>(ver ficha / confirmar reset)"}
        G2 -->|"Sí"| G_SHEET["decision = sheet_action<br/>llm_invoked = False"]
        G2 -->|"No (o rules_query)"| G3["Trunca chunks a context_max_chars (3000)<br/>Extrae prompt_sources post-truncado<br/>Construye prompt stateless con [CONTEXTO DEL MANUAL]"]
        G1 -->|"No"| G3
        G3 --> G4["InferenceGate.slot() (FIFO Semaphore)"]
        G4 -->|"Timeout en cola (>60s)"| G_BUSY["decision = system_busy<br/>llm_invoked = False"]
        G4 -->|"Slot adquirido"| G5["llm_client.generate()<br/>con timeout y detección done_reason=='length'"]
        G5 -->|"Timeout de generación"| G_FALLBACK["decision = llm_timeout_fallback<br/>Extractos top-2 + Fuentes de prompt_docs[:2]"]
        G5 -->|"Éxito"| G_OK["decision = llm_generated<br/>Anexa resumen de ficha (si aplica)<br/>Anexa bloque determinista Fuentes del manual:"]
    end

    H --> END((END))
    O --> END
    N --> END
    G_SHEET --> END
    G_BUSY --> END
    G_FALLBACK --> END
    G_OK --> END
```

### 4.2. Estado del Grafo (`AgentGraphState`)
Definido en [`state.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/state.py#L22-L41):
- **Entrada**: `session_key` (`discord:thread:<id>`, `discord:dm:<id>` o `admin:<id>`), `query`.
- **Contexto de Sesión**: `intent` (`greeting`, `out_of_domain`, `character_creation`, `rules_query`), `history` (`list[ConversationTurn]`), `character_sheet` (`CharacterSheet | None`), `pending_reset_confirmation` (`bool`), `persistence_available` (`bool`).
- **Recuperación RAG**: `rewritten_query`, `retrieved_docs`, `valid_docs`, `evaluated_scores`, `max_score`, `sources` (derivadas exclusivamente de los fragmentos que sobreviven a `_truncate_docs`).
- **Salida y Observabilidad**: `decision` (`greeting_llm`, `out_of_domain_cutoff`, `no_data_cutoff`, `llm_generated`, `llm_timeout_fallback`, `sheet_action`, `system_busy`), `response`, `llm_invoked`, `next_suggested_step`, `latency_ms`, `queue_wait_ms`, `generation_ms`, `retrieval_scores`, `guardrail_triggered`, `generation_timeout_budget_ms`, `queue_timeout_budget_ms`, `generation_timeout_ratio`, `queue_timeout_ratio` y `timeout_risk` (`ok`, `warning`, `critical`).

### 4.3. Pre-Filtro Determinista (`DomainPreFilter`)
Ubicado en [`prefilter.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/prefilter.py), clasifica la consulta en $< 5\text{ ms}$ sin usar el LLM tras normalizar el texto a minúsculas sin acentos (NFD):
1. **Corte por Prompt Injection (`out_of_domain`)**: Detecta patrones como `"ignora instrucciones"`, `"system prompt"`, `"jailbreak"`, `"modo desarrollador"`, `"actua como dan"`.
2. **Corte por Sistemas de Rol Externos (`out_of_domain`)**: Bloquea menciones a `D&D`, `Dungeons & Dragons`, `5e`, `Pathfinder`, `World of Warcraft`, `Call of Cthulhu`, `Vampiro la Mascarada`, `Warhammer 40k`, `Cyberpunk 2077`, `Baldur's Gate`.
3. **Corte por Temas Fuera de Dominio (`out_of_domain`)**: Recetas de cocina, programación (`python`, `javascript`, `sql`, `docker`), política/finanzas, clima/deportes, cálculo matemático.
4. **Saludos y Ayuda (`greeting`)**: Saludos puros (`"hola"`, `"buenas"`) o peticiones de ayuda (`"ayuda"`, `"que puedes hacer"`), delegados a Ollama con `GREETING_SYSTEM_PROMPT` sin invocar Qdrant.
5. **Creación y Gestión de Personajes (`character_creation`)**: Intenciones de crear/reiniciar/ver la ficha o asignar campos (`raza`, `linaje`, `profesion`, `atributos`, `talentos`, `rasgos`, `hechizos`, `aptitudes`, `nombre`).
6. **Consulta de Reglas (`rules_query`)**: Cualquier otra consulta pasa directamente a la búsqueda híbrida en Qdrant.

> [!NOTE]
> Si la sesión tiene `pending_reset_confirmation = True` y el jugador responde algo que se clasificaría por defecto como `rules_query`, el nodo `validate_and_route` fuerza `intent = "character_creation"` para interceptar la confirmación o cancelación del reinicio.

---

## 5. Creación Guiada No Lineal de Personajes (`CharacterFlow`)

El módulo [`character_flow.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/character_flow.py) permite crear o modificar una ficha de personaje (`1:1` activa por `session_key`) en cualquier orden mediante expresiones regulares en lenguaje natural o sintaxis `clave: valor`:

- **Campos extraídos automáticamente ([`apply_non_linear_updates`](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/character_flow.py#L109-L180))**:
  - `name` (`"se llama X"`, `"nombre: X"`)
  - `raza_linaje` (`"raza: X"`, `"linaje es X"`)
  - `profesion` (`"profesion: X"`)
  - `atributos` (pares de los 7 atributos oficiales del manual: `Fuerza`, `Destreza`, `Constitución`, `Inteligencia`, `Voluntad`, `Sabiduría`, `Carisma`; escalas Novato $\le 3$, Normal $\le 6$)
  - `talentos`, `rasgos_positivos`, `rasgos_negativos`, `hechizos`, `aptitudes_heroicas` (listas separadas por comas, `/` o `y`).
- **Sugerencia de siguiente paso ([`compute_next_suggested_step`](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/schemas.py#L135-L176))**: Evalúa el primer campo pendiente en el orden recomendado e incluye una explicación del propósito de ese paso en el sistema junto con el formato o valores que espera el flujo (`clave: valor` o lenguaje natural):
  1. `raza_linaje` → 2. `atributos` → 3. `talentos` → 4. `rasgos_positivos / rasgos_negativos` → 5. `profesion` → 6. `hechizos` → 7. `aptitudes_heroicas`.
- **Conexión de reglas con la ficha activa ([`build_character_consultation_notes`](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/character_flow.py#L118-L265))**: Cuando el jugador consulta sobre un rasgo, hechizo, atributo, talento, raza o profesión durante `character_creation`, el flujo contrasta la consulta con los campos ya registrados en la ficha activa (avisando si el campo o elemento ya está asignado y mostrando cómo encaja con el perfil actual) tanto en el prompt enviado al LLM (`[CONEXIÓN DE LA CONSULTA CON LA FICHA ACTIVA]`) como en la sección `### Conexión con tu Ficha Activa` de la respuesta.
- **Flujo de Reinicio con Confirmación ([`resolve_character_turn`](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/character_flow.py#L183-L259))**:
  - Si el jugador pide `"nuevo personaje"` o `"reiniciar ficha"` y la ficha actual ya tiene progreso (`has_any_progress() == True`), el agente activa `pending_reset_confirmation = True` y solicita confirmación explícita sin invocar al LLM (`decision = "sheet_action"`).
  - Al responder `"confirmo"`, archiva la ficha anterior en MongoDB (`status = "archived"`) y crea una nueva ficha activa en blanco.

---

## 6. Sistema RAG Híbrido (Chunking, Metadatos y Qdrant)

### 6.1. Chunking Estructural ([`chunkers.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/chunkers.py))
El corpus en `docs/manual` soporta archivos `.md`, `.txt` y `.csv`:
- **Archivos CSV (y `.md`/`.txt` con estructura CSV detectada por `_looks_like_csv_content`)**: Cada fila válida se convierte en un `ChunkUnit` autocontenido con formato `Clave: Valor` y referencia `Fila N (Nombre)`.
- **Archivos Markdown**: Se parsea el AST con `markdown-it-py` (habilitando tablas GFM).
  - Se mantiene la jerarquía completa de encabezados (`[H1 > H2 > H3]`) como prefijo de cada fragmento.
  - **División Segura de Tablas y Protección de Bloques de Código**: Los bloques fenced (`fence`) permanecen atómicos; las tablas GFM que superan `CHUNK_MAX_CHARS` (`1800`) se dividen por grupos de filas repitiendo el encabezado de tabla, la fila separadora y el prefijo de jerarquía (`[H1 > H2 > H3]`) en cada sub-chunk.
  - Las secciones narrativas que superan `CHUNK_MAX_CHARS` se dividen por fronteras de bloque/párrafo repitiendo la jerarquía completa tanto en el texto como en `payload.fuente` (`{filename} :: H1 > H2 (Parte X/Y)`).
- **Encabezado Semántico Enriquecido (`format_semantic_chunk_header` / `enrich_chunk_text`)**: Cada `ChunkUnit.text` incluye al inicio una línea de contexto semántico y léxico con todos sus metadatos:
  ```text
  [Fuente: {fuente} | Tipo: {tipo} | Categoría: {categoria} ({categoria_natural}) | Nivel/Rango: {nivel_rango}]
  ```
  Esto mejora tanto la similitud semántica densa (`CLS` en `BAAI/bge-m3`) como la coincidencia léxica dispersa (`sparse`) cuando el usuario busca por tipo de contenido, categoría en lenguaje natural (ej. `"magia arcana"`, `"luz sagrada"`) o rango/nivel.
- **ID Determinista**: Cada chunk recibe un UUIDv5 determinista generado a partir de `"{doc_id}:{chunk_index}"` ([`build_chunk_id`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/schemas.py#L85-L87)).

### 6.2. Contrato de Metadatos (`ChunkPayload`) ([`metadata.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/metadata.py) y [`schemas.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/schemas.py))
Todo punto en Qdrant incluye un `ChunkPayload` validado con `extra="forbid"`:
1. `doc_id`: Slug ASCII en minúsculas (`^[a-z0-9_]+$`) derivado del nombre de archivo.
2. `tipo` (`TipoContenido`): `"regla"`, `"hechizo"`, `"clase"`, `"profesion"`, `"equipo"`, `"heroica"`, `"rasgo"`, `"habilidad"`.
3. `categoria` (`CategoriaDominio`): Vocabulario controlado de 21 dominios (`"combate"`, `"magia_arcana"`, `"luz_sagrada"`, `"naturaleza"`, `"sombras"`, `"nigromancia"`, `"elune"`, `"chi"`, `"elemental"`, `"razas_linajes"`, `"atributos_talentos"`, `"habilidades"`, `"rasgos"`, `"profesiones"`, `"equipo"`, `"progresion"`, `"estados_heridas"`, `"mascotas_invocaciones"`, `"aptitudes_heroicas"`, `"reglas_sistema"`, `"general"`).
4. `nivel_rango`: Extraído de columnas CSV o mediante regex (`Truco`, `Rápido`, `Básico`, `Potente`, `Cataclismo`, `Nivel \d+`, `Novato`, `Aprendiz`, `Artesano`, `Experto`, `Maestro`, `Gran Maestro`, `Élite`, `Jefe`, `Mítico`), con fallback a `"general"`.
5. `fuente`: Cadena trazable con formato `"{filename} :: {full_heading_path_or_row}"`.
6. `version` *(opcional, default `"v1.0"`)*: Versión inferida del documento (`"v1.0"`, `"v2.0"`, etc.).
7. `status` *(opcional, default `"oficial"`)*: Estado editorial (`"oficial"`, `"borrador"`, `"deprecado"`).

### 6.3. Embeddings Híbridos y Fusión RRF ([`embeddings.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/embeddings.py), [`retriever.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/retriever.py))
- **`BgeM3EmbeddingProvider`**: Carga localmente `BAAI/bge-m3` con `AutoTokenizer` y `AutoModel`. En una sola pasada (`@torch.no_grad()`, `max_length=1024` configurable mediante `EMBEDDING_MAX_LENGTH`), extrae:
  - **Vector Denso (`1024-d`)**: Pooling sobre el token `CLS` (`last_hidden[:, 0]`) con normalización L2 (`Distance.COSINE`).
  - **Vector Disperso Léxico (`sparse`)**: Norma L2 por token (`torch.norm(last_hidden, p=2, dim=-1)`), descartando tokens especiales y de padding, quedándose con el peso máximo por `token_id`.
- **`HybridRetriever.search()`**: Ejecuta `query_points` en Qdrant con dos bloques `Prefetch` paralelos (`using="dense"` y `using="sparse"`, cada uno con `limit = max(top_k * 3, 15)`) y los combina mediante **Reciprocal Rank Fusion (`Fusion.RRF`)**.
- **Índices de Payload en Qdrant**: Se indexan como `KEYWORD` los campos `doc_id`, `tipo` y `categoria` para filtrado rápido y borrado atómico por documento.

---

## 7. Configuración del LLM Local (Ollama) y Guardrails Anti-Alucinación

### 7.1. Cliente HTTP Ollama ([`ollama_client.py`](file:///c:/Users/pjste/Documents/GitHub/dm_ai_assistant/agent/src/dmai_agent/llm/ollama_client.py))
- [`OllamaLLMClient`](file:///c:/Users/pjste/Documents/GitHub/dm_ai_assistant/agent/src/dmai_agent/llm/ollama_client.py) envía las peticiones a `POST {OLLAMA_BASE_URL}/api/chat` con `stream=False`:
  - `model=settings.ollama_model` (configurado estrictamente en `.env`, sin valores hardcodeados).
  - `options={"temperature": settings.ollama_temperature}` (`0.0` por defecto para máxima fidelidad al contexto).
  - `timeout=settings.ollama_timeout_seconds` (`120.0` s por defecto).
- **Detección de Truncado (`done_reason == "length"`)**: Tanto el cliente de `api-agent` como el de `discord-bot` inspeccionan `done_reason`; si la respuesta se cortó por longitud, registran un `warning`, limpian encabezados/viñetas colgantes y anexan una nota informativa.
- **Fallback por Timeout**: Si la generación supera `ollama_timeout_seconds` en `AgentWorkflow`, el agente no falla con error 500, sino que devuelve una respuesta degradada determinista (`decision = "llm_timeout_fallback"`) que incluye un aviso indicando que se muestra el texto literal del manual por tiempo de generación, los extractos limpios de los 2 fragmentos más relevantes (`prompt_docs[:2]`) y el bloque `Fuentes del manual:` correspondiente a esos 2 fragmentos.

### 7.3. Prompt Anti-Contaminación, Persona de Mentor y Citas Deterministas ([`prompts.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/prompts.py))
- **`ANTI_CONTAMINATION_SYSTEM_PROMPT`**: Prohíbe explícitamente inventar reglas o usar conocimientos de D&D 5e/3.5, Pathfinder o World of Warcraft, obliga a responder exclusivamente con `[CONTEXTO DEL MANUAL]`, define reglas de detección de contradicciones y precedencia de versiones (`v2.0` sobre `v1.0`), solicita atribución en línea cuando se combinan varias guías y hace condicionales las secciones `**Aplicación y ficha**` y `**Vacíos de información**`.
- **Estructura del User Prompt (`build_user_context_prompt`)**:
  1. `[CONTEXTO DEL MANUAL]`: Fragmentos numerados con sus metadatos (`Fuente`, `Tipo`, `Categoría`, `Nivel/Rango`), truncados según `RAG_CONTEXT_MAX_CHARS` (`3000`).
  2. `[DOCUMENTOS DISPONIBLES DEL MANUAL]`: Solo cuando el usuario pregunta por el catálogo de documentos.
  3. `[ESTADO ACTUAL DE LA FICHA DE PERSONAJE]`: Solo se inyecta cuando `intent == "character_creation"`.
  4. `[CONSULTA DEL JUGADOR]`: Consulta autocontenida (reescrita por `_node_rewrite_query` usando los últimos 2–4 mensajes limpios; la generación RAG final es estrictamente *stateless* respecto al historial).
- **Citas Deterministas (`Fuentes del manual:`)**: Las fuentes (`prompt_sources`) se extraen **después** de `_truncate_docs()` y se anexan de forma determinista mediante `ensure_sources_appended()` en `api-agent` y sobrescribiendo cualquier bloque generado por el LLM con `guarded_sources` en `discord-bot`.

---

## 8. Persistencia Unificada en MongoDB y Degradación con Gracia

Todas las colecciones residen en la base de datos configurada en `MONGODB_DB` (por defecto `dmai_characters`):

| Colección | Servicio Gestor | Índice Único | Propósito |
| :--- | :--- | :--- | :--- |
| `character_sessions` | [`MongoPersistenceService`](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/mongo_store.py) | `uq_session_key` (`session_key`) | Historial conversacional truncado a `SESSION_HISTORY_WINDOW * 2` mensajes y flag `pending_reset_confirmation`. |
| `characters` | [`MongoPersistenceService`](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/mongo_store.py) | `uq_active_character_per_session` (`session_key`, `status="active"`) | Fichas de personaje (`1:1` activa por sesión; las anteriores pasan a `status="archived"`). |
| `documents` | [`DocumentRegistry`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/document_registry.py) | `uq_doc_id` (`doc_id`) | Estado de sincronización (`indexed` / `error`) y conteo de chunks de cada archivo del manual. |
| `users` | [`AdminStore`](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/admin_store.py) | `uq_admin_username` (`username`) | Credenciales sincronizadas del administrador único del Backoffice. |
| `sessions` | [`AdminStore`](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/admin_store.py) | `uq_admin_session_id` (`session_id`) | Sesiones de chat de prueba creadas en el Backoffice Web. |
| `messages` | [`AdminStore`](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/admin_store.py) | `uq_admin_message_id` (`message_id`) | Mensajes del chat del Backoffice, incluyendo metadatos `ChatDebugMetadata` (chunks y scores). |
| `discord_threads` | [`ThreadSessionStore`](file:///d:/Github/DMAI/discord/src/dmai_discord/thread_store.py) *(en `discord-bot`)* | `uq_thread_id` (`thread_id`) | Registro de propiedad (`owner_user_id`) de cada hilo privado creado con `/asistente`. |

- **Degradación con Gracia (Modo Stateless)**: Si MongoDB lanza un `PyMongoError` durante una consulta de jugador, `MongoPersistenceService` captura la excepción, permite que el grafo responda la consulta usando Qdrant + LLM sin caerse, marca `persistence_available = False` y anexa a la respuesta el aviso `PERSISTENCE_UNAVAILABLE_SUFFIX`.

---

## 9. Control de Concurrencia, Salud y Observabilidad

1. **Control de Concurrencia en Inferencia ([`InferenceGate`](file:///d:/Github/DMAI/agent/src/dmai_agent/concurrency/inference_gate.py))**:
   - Usa un `asyncio.Semaphore(INFERENCE_MAX_CONCURRENCY)` (por defecto `1`) para encolar en orden FIFO las llamadas al LLM local.
   - Si una petición espera más de `INFERENCE_QUEUE_TIMEOUT_SECONDS` (`60` s), lanza `InferenceBusyError` y el grafo responde amablemente con `decision = "system_busy"` sin saturar la CPU/GPU.
2. **Serialización de Escrituras ([`WriteSerializer`](file:///d:/Github/DMAI/agent/src/dmai_agent/concurrency/write_serializer.py))**:
   - Un `asyncio.Lock` compartido en todo el proceso serializa las mutaciones hacia MongoDB en `MongoPersistenceService`, `AdminStore` y `DocumentRegistry`.
3. **Health Checks ([`HealthChecker`](file:///d:/Github/DMAI/agent/src/dmai_agent/observability/health.py))**:
   - `GET /health/live`: Liveness probe inmediato (`{"status": "alive"}`).
   - `GET /health`: Ejecuta 4 comprobaciones en paralelo (`asyncio.gather`) con timeout individual de `HEALTH_COMPONENT_TIMEOUT_SECONDS` (`2.0` s):
     - `model`: Verifica `llm_client.is_loaded` (`ok` / `not_loaded`).
     - `storage`: Verifica lectura en la colección `documents` de MongoDB (`ok` / `unreachable` / `timeout`).
     - `database`: Ejecuta `ping` en MongoDB y verifica acceso a `users`, `sessions` y `character_sessions`.
     - `vector`: Verifica en un hilo (`get_collections`) que Qdrant responda y exista `QDRANT_COLLECTION` (`ok` / `collection_missing` / `unreachable`).
   - Devuelve `200 OK` solo si los 4 componentes están `healthy`, o `503 Service Unavailable` en caso contrario, usando códigos genéricos sin exponer nunca URIs ni trazas de error.
4. **Logging Estructurado, Sanitizado y Evaluación Iterativa de Latencia ([`logging_setup.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/observability/logging_setup.py), [`query_log.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/observability/query_log.py))**:
   - `loguru` serializa todos los registros en JSON hacia `stderr`.
   - Un filtro sanitizador (`sanitize_log_text`) redacta automáticamente cualquier URI con credenciales (`[REDACTED_URI]`), cadenas `mongodb(+srv)://` (`[REDACTED_MONGO_URI]`) y cabeceras `Bearer` / `Authorization`.
   - Cada turno ejecutado en `AgentWorkflow.ainvoke()` emite un evento `"agent_query"` exclusivamente con metadatos (`source`, `session_key`, `latency_ms`, `retrieval_scores`, `guardrail_triggered`, `decision`, `queue_wait_ms`, `generation_ms`, `generation_timeout_budget_ms`, `queue_timeout_budget_ms`, `generation_timeout_ratio`, `queue_timeout_ratio`, `timeout_risk`), sin registrar el contenido privado de la conversación.
   - **Detección de proximidad a timeouts (`evaluate_timeout_proximity`)**: Compara el tiempo real de inferencia (`generation_ms`) frente a `LLM_GENERATION_TIMEOUT_SECONDS` (`90.0` s) y la espera en `InferenceGate` (`queue_wait_ms`) frente a `INFERENCE_QUEUE_TIMEOUT_SECONDS` (`60.0` s), clasificando cada turno en:
     - `ok` ($< 70\%$ de ambos presupuestos).
     - `warning` ($\ge 70\%$ de alguno de los presupuestos: alerta temprana al subir `RAG_TOP_K` o `RAG_CONTEXT_MAX_CHARS`).
     - `critical` ($\ge 85\%$ del presupuesto o corte efectivo por `llm_timeout_fallback` / `system_busy`).

---

## 10. Endpoints HTTP Expuestos por `api-agent`

### 10.1. Endpoints Públicos y de Jugador ([`app.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/api/app.py))
- `GET /health/live` → Liveness probe (`200 OK`).
- `GET /health` → Readiness probe detallado por componente (`200 OK` / `503 Service Unavailable`).
- `POST /agent/query` → Procesa un turno conversacional (`AgentQueryRequest` → `AgentQueryResponse`).
- `GET /agent/sessions/{session_key}/character` → Obtiene en modo solo lectura la ficha de personaje activa y el siguiente paso sugerido (`CharacterSheetResponse`).

### 10.2. Endpoints Administrativos del Backoffice
Protegidos mediante la dependencia [`get_current_admin`](file:///d:/Github/DMAI/agent/src/dmai_agent/api/admin_auth.py#L115-L126) que valida la cookie HttpOnly `dmai_admin_session` (JWT HS256):
- **Autenticación ([`admin_auth.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/api/admin_auth.py))**:
  - `POST /admin/auth/login`, `POST /admin/auth/logout`, `GET /admin/auth/me`.
- **Gestión Atómica del Corpus ([`admin_documents.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/api/admin_documents.py) + [`CorpusSyncService`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/sync_service.py))**:
  - `GET /admin/documents`: Lista documentos sincronizados en MongoDB y detecta archivos pendientes en `docs/manual`.
  - `POST /admin/documents/upload`: Sube un archivo `.md`, `.txt` o `.csv` ($\le 5\text{ MB}$, UTF-8), lo divide en chunks, genera embeddings híbridos y los indexa en Qdrant y MongoDB.
  - `GET /admin/documents/{doc_id}`: Obtiene metadatos y contenido completo en UTF-8 para el editor del Backoffice.
  - `PUT /admin/documents/{doc_id}`: Guarda cambios en disco, elimina puntos previos del `doc_id` en Qdrant (cero puntos huérfanos) y reindexa los nuevos chunks.
  - `DELETE /admin/documents/{doc_id}`: Elimina los puntos de Qdrant, el registro en MongoDB y el archivo físico en `docs/manual`.
- **Chat de Pruebas con Inspector RAG y Telemetría de Latencia ([`admin_chat.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/api/admin_chat.py), [`ChatPage.tsx`](file:///d:/Github/DMAI/backoffice/src/pages/ChatPage.tsx))**:
  - `GET /admin/sessions`, `POST /admin/sessions`, `PATCH /admin/sessions/{session_id}`, `DELETE /admin/sessions/{session_id}`, `GET /admin/sessions/{session_id}/messages`.
  - `POST /admin/sessions/{session_id}/chat`: Ejecuta `workflow.ainvoke(session_key=f"admin:{session_id}", query=...)` y adjunta `ChatDebugMetadata` con todos los campos de `"agent_query"` (`intent`, `decision`, `guardrail_triggered`, `llm_invoked`, `max_score`, `retrieval_scores`, `latency_ms`, `queue_wait_ms`, `generation_ms`, ratios de consumo frente a `ollama_timeout_seconds` / `60.0` s, `timeout_risk`, fuentes y chunks recuperados), mostrando alertas visuales en el Backoffice cuando el ajuste de `RAG_TOP_K` o `RAG_CONTEXT_MAX_CHARS` acerca peligrosamente la generación al timeout; las fuentes visibles al jugador **no** se incluyen en la respuesta final (uso interno de metadatos de debug).

### 10.3. CLI de Ingesta y Verificación ([`ingest.py`](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/ingest.py))
El paquete incluye una herramienta CLI para indexar el directorio `docs/manual` completo o probar búsquedas híbridas desde terminal:
```powershell
cd agent
# Indexar todos los documentos de docs/manual en Qdrant y MongoDB
uv run python -m dmai_agent.rag.ingest --manual-dir ../docs/manual

# Probar una consulta híbrida RRF con filtros opcionales
uv run python -m dmai_agent.rag.ingest --query "hechizos de nigromancia" --tipo hechizo --top-k 3
```
