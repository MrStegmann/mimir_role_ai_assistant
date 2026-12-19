# Implementation Plan: Flujo de Consultas al Manual — El Gran Libro de las Cosas (Subgrafo RAG de Reglas y Lore)

**Branch**: `006-rules-rag-subgraph` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/006-rules-rag-subgraph/spec.md`

**Constitución**: v4.0.0 (`.specify/memory/constitution.md`, enmendada el 2026-12-17) — prevalece sobre cualquier práctica informal.

## Summary

Implementar un **subgrafo LangGraph autocontenido** (`rules_rag`) dedicado exclusivamente a consultas de **reglas y lore** del manual *El Gran Libro de las Cosas*, invocado por un **enrutador superior** que sigue gestionando por separado saludos/ayuda, creación guiada de personajes y persistencia de sesión. Dentro del subgrafo se aplica, de forma determinista y *fail-closed*, el flujo obligatorio de la Constitución (Principio I) reforzado con las garantías de la feature:

**Entrada → `domain_filter` (filtro estricto de dominio, determinista, sin LLM; rechazo inmediato FR-001/002/003) → `query_construction` (reescritura aislada por turno a 1–2 consultas autónomas, con historial limpio acotado de 2–4 turnos solo ante referencias implícitas, FR-004/005/006/007/008) → `retrieve_merge` (recuperación Qdrant híbrida densa+dispersa con fusión RRF, umbral estricto `RAG_SCORE_THRESHOLD`/`RULES_RAG_SCORE_THRESHOLD`, hasta 5 por consulta y 6 totales, dedup + orden por relevancia, FR-009) → `evidence_gate` (sin evidencia sobre umbral ⇒ mensaje fijo de información insuficiente sin generar, FR-010) → `generate_draft` (redacción didáctica concisa <1800 car., **sin acceso a historial**, evidencia explícita, señala huecos FR-011/012/013) → `fidelity_verify` (auditoría estricta de cada regla/cifra/coste/tirada/modificador/requisito/efecto contra la evidencia recuperada, **sin historial**, salida estructurada, FR-014) → aprobado ⇒ `respond_verified` (FR-015) ; rechazado ⇒ `regenerate_once` (un único reintento con lista de afirmaciones no respaldadas + modo estrictamente determinista, FR-016) → re-verificar → aprobado ⇒ entregar ; rechazado ⇒ `respond_insufficient` mensaje fijo seguro FR-017 → `END`.** 

Cualquier fallo del repositorio documental (Qdrant), de inferencia, *timeout* o salida estructurada inválida en **cualquier etapa** aborta de forma controlada con un **mensaje determinista distinto de indisponibilidad temporal** que invita a reintentar más tarde, distinguido del mensaje de información insuficiente (FR-020). Inferencia: **Ollama** sobre el modelo único actual (`rol-qwen3:latest`, ~8.2B `Q3_K_M`, `num_ctx = 8192`, sin añadir modelos adicionales) vía protocolo `LLMClient` (`OllamaLLMClient` con `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_TEMPERATURE` y `OLLAMA_THINK` en `.env`, Constitución v4.0.0 Principio IV). El código en Python controla dinámicamente cada llamada mediante perfiles de inferencia y parámetros por llamada (`temperature`, `think` y `options` opcionales: `num_predict`, `repeat_penalty`, `top_k`, `top_p`, `num_ctx <= 8192` evitando cambios constantes de `num_ctx` que invaliden *KV cache*): (1) `query_construction` solo invoca al LLM cuando hay referencias implícitas al historial y usa el perfil corto/estructurado (`temperature=0.0`, `think=False`), igual que `fidelity_verify` y `regenerate_once`; (2) `generate_draft` usa temperatura baja controlada (`> 0.0`) para tono cercano y colaborativo en español, reconciliando `DeterministicLLMClient` para que no sobrescriba la temperatura explícita del perfil; y (3) cuando la consulta resuelve hechizos se aplica el formateador Markdown determinista (1 hechizo vs. lista resumida).

Contratos tipados Pydantic v2, trazabilidad `loguru` (sin secretos ni datos sensibles, Principio V), persistencia sin cambios sobre **MongoDB por URI** (`MONGO_URI`, `MONGODB_DB`, `motor`, sin TinyDB; estado estrictamente aislado por `session_key`, FR-004) y embeddings `BAAI/bge-m3` + Qdrant **siempre por URI** (`QDRANT_URI`, `QDRANT_API`, sin TinyDB; Principio IV). 

**Decisiones detalladas y *research* en [research.md](research.md); modelo de datos en [data-model.md](data-model.md); contratos en [contracts/rules-rag-contracts.md](contracts/rules-rag-contracts.md); validación en [quickstart.md](quickstart.md).**

## Technical Context

**Language/Version**: Python 3.11+ (`requires-python >=3.11`, gestión con `uv`)

**Primary Dependencies**: FastAPI + Uvicorn; `langgraph`; `langchain-huggingface` + `langchain-core`; `transformers`; `accelerate`; `bitsandbytes` (opcional en CUDA); `torch`; `pydantic` v2; `pydantic-settings`; `qdrant-client`; `motor` / `pymongo`; `loguru`. Reutiliza los componentes ya existentes `HybridRetriever` (Qdrant híbrido denso+disperso RRF + `ChunkPayload`), `BgeM3EmbeddingProvider`, `QdrantCorpusStore`, `LLMClient`, `LocalLLMClient`, `DeferredLocalLLMClient`, `InferenceGate`, `MongoPersistenceService`, `DomainPreFilter`, `ConversationTurn`, `AgentQueryRequest/Response`. **Sin nuevos servicios externos; sin TinyDB; sin almacenamiento JSON local.** (Proveedor de inferencia independiente vía `LLMClient`; no se añade Ollama como dependencia; ver Constitución Principio IV.)

**Storage**: 
- **Qdrant siempre por URI** (`QDRANT_URI`, `QDRANT_API` opcional, `QDRANT_COLLECTION`, default `dmai_manual`, `check_compatibility=False` para endpoints remotos/cloud, `:memory:` solo en pruebas aisladas): recuperación híbrida nativa (vectores `dense` + `sparse`, `Fusion.RRF`), *payload* obligatorio `doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`, umbral `RAG_SCORE_THRESHOLD` estricto, filtros de metadatos; `QDRANT_URI`/`MONGO_URI` nunca expuestos en logs/artefactos. 
- **MongoDB siempre por URI** (`MONGO_URI`, `MONGODB_DB`, `motor`, async): persistencia unificada sin cambios (`character_sessions`, `characters`, `sessions`, `messages`, `discord_threads`, `documents`, `users`); sesión estrictamente aislada por `session_key`; **historial limpio** (solo `role`/`content` de usuario + respuesta final, sin fragmentos recuperados del manual); el subgrafo no crea estado compartido entre sesiones ni persiste evidencia recuperada en el historial. **Nada del subgrafo reduce la capacidad de monitorizar/corregir/pausar el agente.**

**Testing**: `pytest` + `pytest-asyncio` + `httpx`; dobles deterministas existentes (`DeterministicFakeLLMClient`, `FakeHybridRetriever`, `DeterministicFakeEmbeddingProvider`, `qdrant_memory_client` `:memory:`, `fake_mongo_client`, `FakeAsyncMongoClient`); Qdrant `:memory:`; `pydantic` validación de contratos; pruebas de subgrafo (unit + integración) que cubren cero invención, persistencia MongoDB por URI, Qdrant por URI, filtro de dominio, reescritura, umbral, dedup/límite, **aislamiento de sesión**, **ausencia de historial en generación/fidelidad**, **fidelidad + reintento único**, **indisponibilidad temporal FR-020**, salida estructurada inválida, *timeouts*, concurrencia (`InferenceGate`); `pytest -q`. Frontend `vitest` no se ve afectado. Constitución Principio V exige pasar `pytest` + `pytest-asyncio`. 

**Target Platform**: Linux contenedor (`api-agent`, Docker Compose con servicios de aplicación aislados + Qdrant/MongoDB externos por URI, volúmenes `./docs/manual` y `./hf_cache`, `HF_TOKEN` opcional, `dtype` nativo, calentamiento diferido en `lifespan` sin bloquear `/health`) / desarrollo Windows. Consumidores Discord y Backoffice sin cambios. 

**Project Type**: módulo de servicio *backend* (`agent/`, paquete `dmai_agent`, subpaquete `graph/rules_rag/`), invocado desde la app FastAPI `api-agent`; sin nuevos endpoints HTTP externos. 

**Performance Goals**: cortes deterministas (fuera de dominio, sin evidencia, sin reintentos) **sin invocar inferencia**; cualquier respuesta de reglas requiere primero recuperación Qdrant con fragmentos sobre umbral (Principio I); **máximo 2 intentos totales de generación** por consulta (SC-004); inferencia serializada `INFERENCE_MAX_CONCURRENCY=1` + `INFERENCE_QUEUE_TIMEOUT_SECONDS` + `LLM_GENERATION_TIMEOUT_SECONDS` + *timeout* por *stage*; respuesta idealmente **< 1800 caracteres** sin truncar reglas críticas (SC-006); `AGENT_API_TIMEOUT_SECONDS > INFERENCE_QUEUE_TIMEOUT_SECONDS + 2 × LLM_GENERATION_TIMEOUT_SECONDS + margen` (máx. 2 intentos + pasos estructurados; ver `docs/CONFIGURACION_AGENTE.md`); `/health` no bloqueante. 

**Constraints**: 
- **Principio I**: grafo LangGraph determinista, flujo obligatorio *Validación → Consulta Qdrant (URI) → Comprobación de umbral → Generación o Corte fijo*; **prohibido generar sin fragmentos por encima de `RAG_SCORE_THRESHOLD`**; chunking estructural (`markdown-it-py`, texto, CSV UTF-8) preservando unidades lógicas y los 5 metadatos; mensaje fijo de ausencia de datos / información insuficiente; mensaje distinto de indisponibilidad temporal FR-020. 
- **Principio II**: perfil único uniforme de **jugador**, sin comandos/rutas/privilegios de Máster; corpus solo apto para jugadores; aislamiento por sesión; no filtrar instrucciones internas; bloqueo de *prompt injection* en `domain_filter`. 
- **Principio III**: no afectado; reutiliza sesiones por `session_key`. 
- **Principio IV**: **`Qwen/Qwen2.5-0.5B-Instruct` único y obligatorio** (`LLM_MODEL_ID`), `do_sample=False`, `temperature=None`, `top_p=None`, `asyncio.Lock` + `asyncio.to_thread`, calentamiento diferido no bloqueante, `accelerate`, `bitsandbytes` opcional CUDA + CPU/GPU fallback; embeddings `BAAI/bge-m3`; **Qdrant por URI; MongoDB por URI; prohibido TinyDB**. 
- **Principio V**: Pydantic v2 + `pydantic-settings`; **cero datos sensibles** (credenciales, URIs con hosts/credenciales, API keys, tokens Discord/HF, secretos JWT, contraseñas, hashes, identificadores reales de servidor/roles/canales) en `specs/`, constitución, `.env.example`, logs ni artefactos de bug; `loguru` con scores; `pytest` + `pytest-asyncio`. 
- **Confidencialidad**: este artefacto no contiene valores reales de entorno; se usan nombres de variable y valores ficticios sanitizados. 
- **Hard lines (harness)**: no ocultar acciones, no socavar monitorización/corrección/pausa, no exfiltrar secretos, no desactivar validaciones, no cambiar contratos silenciosamente; reintento acotado sin bucles infinitos. 
- **Idioma**: respuestas y mensajes fijos en **español**; `query` 1..4000; `session_key` `discord:thread:<id>|discord:dm:<id>|admin:<id>`; `DISCORD_MAX_MESSAGE_LEN`. 

**Scale/Scope**: un subgrafo de reglas/lore; sesiones multiturno aisladas; ventana limpia 2–4 turnos para reescritura; concurrencia segura vía `InferenceGate`; sin escalado horizontal introducido por esta feature; el resto del grafo (`greeting_help`, `character_creation`, `out_of_domain` existente, creación guiada, `admin/*`, `/health`) permanece intacto.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.* Constitución **v2.0.0**.

- **I. Cero Invención y RAG Obligatorio (Tool-First)**: **PASS**. El subgrafo `rules_rag` es un `StateGraph` LangGraph con flujo determinista y *fail-closed* `domain_filter → query_construction → retrieve_merge → evidence_gate → generate_draft → fidelity_verify → (regenerate_once → fidelity_verify) → respond_*`. **Ninguna respuesta se genera sin recuperar previamente Qdrant** y exigir fragmentos con `score >= umbral`; sin evidencia ⇒ **no se invoca generación** y se devuelve mensaje fijo (FR-010/FR-017); fidelidad verificada contra evidencia recuperada con máximo 1 reintento; chunking estructural preservando unidades lógicas con los 5 metadatos `doc_id/tipo/categoria/nivel_rango/fuente`; historial **nunca** entra a generación ni a auditoría (FR-012). **Concilia** (no viola) Principio I: el mensaje fijo de ausencia se materializa como `NO_DATA/FR-017`, y se **añade** mensaje distinto de indisponibilidad temporal FR-020. La exclusiva-LangGraph y la prohibición de agente ReAct autónomo se mantienen. 
- **II. Rol Único de Jugador y Aislamiento de Accesos**: **PASS**. Subgrafo solo-jugador; sin comandos/rutas/privilegios de Máster; corpus apto para jugadores; **filtro estricto de dominio** + bloqueo de inyección y de extracción de configuración interna (FR-001/002); sesión estrictamente aislada por `session_key` (FR-004); no se comparte historial ni evidencia entre sesiones. El enrutador superior conserva saludos/ayuda y creación guiada fuera del subgrafo (FR-019). No se añade acceso administrativo. 
- **III. Backoffice Ligero y Autenticación Persistida en MongoDB**: **PASS**. No se altera; el subgrafo se sirve bajo `admin:<session>` existente sin nueva auth; `JWT`/`pwdlib`/`PyJWT`, `users`, `discord_threads`, React 18+/TS/Vite intactos. 
- **IV. Inferencia Ultraligera Fija y Persistencia Unificada por URI**: **PASS con cambio requerido**. Único modelo `Qwen/Qwen2.5-0.5B-Instruct`, `do_sample=False`, `temperature=None`, `top_p=None`, serializado `asyncio.Lock`+`asyncio.to_thread`, `InferenceGate`, calentamiento diferido `lifespan`, `accelerate`, `bitsandbytes` opcional, `dtype` nativo, `langchain-huggingface`, embeddings `BAAI/bge-m3`, Qdrant URI, MongoDB URI `motor`, **sin TinyDB**. **Proveedor independiente** estructuralmente vía `LLMClient`; **no se activa Ollama** (conflicto con "LLM único obligatorio"; requiere enmienda constitucional; `research.md` §Conflictos). **GAP EXISTENTE A CORREGIR**: `agent/src/dmai_agent/llm/chat_model.py` `LocalLLMClient` construye el pipeline con `do_sample=True, temperature=0.4, top_p=0.85`, contradiciendo Principio IV y `docs/CONFIGURACION_AGENTE.md` (`do_sample=False, temperature=None, top_p=None`); el plan exige `do_sample=False` y hacer los parámetros de muestreo no-aplicables/`None` (subgrafo usa cliente determinista; se documenta y se cubre con test de determinismo). 
- **V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable**: **PASS**. Pydantic v2 + `pydantic-settings`; **cero datos sensibles** en `specs/`, constitución, artefactos de bug ni logs; **no se filtran URIs con credenciales/hosts privados, API keys, tokens, secretos JWT, contraseñas, hashes ni identificadores reales**; salida estructurada validada; `loguru` con `retrieval_scores`/scores de Qdrant; `pytest` + `pytest-asyncio` cubriendo cero invención, persistencia URI, Qdrant URI, CRUD/roles (no se rompen), **fidelidad/reintento**, **FR-020**, **aislamiento**, **determinismo**; sin debilitar pruebas. 

**Reconciliación de conflictos** (detalle + evidencia en `research.md` §Conflictos): 
1. **Ollama vs Principio IV** (feature spec "clarificación" permite Ollama como alternativa local): la Constitución v2.0.0 prevalece; `LLM_MODEL_ID` único `Qwen/Qwen2.5-0.5B-Instruct`; se conserva *provider independence* en la costura de código `LLMClient` **sin entregar** Ollama configurado; activarlo = enmienda constitucional (MAJOR). 
2. **Umbral ~0.48 (0.45–0.55) vs `RAG_SCORE_THRESHOLD=0.015` actual + escala RRF**: la Constitución fija el **nombre** `RAG_SCORE_THRESHOLD` + umbral estricto, no el valor; la feature fija default ~0.48 ajustable. Qdrant con `Fusion.RRF` produce scores **acotados ≤1** (no similitud coseno calibrada). **Decisión**: knob `RULES_RAG_SCORE_THRESHOLD` (default `0.48`, rango recomendado 0.45–0.55, acepta 0.0–1.0) **con fallback a `RAG_SCORE_THRESHOLD` si `RULES_RAG_SCORE_THRESHOLD` no está definido**; umbral estricto `score >= umbral`; sin hardcodear 0.015; legacy paths sin cambios; validar escala real en `quickstart`. 
3. **FR-018 "leve flexibilidad expresiva" vs `do_sample=False`**: Principio IV manda `do_sample=False` para **todo**. La "flexibilidad" se interpreta como **prompt-level** (fraseo didáctico natural, no plantilla rígida; no prohibe concisión/estructura), **no muestreo aleatorio**. Pasos de control (dominio, reescritura, fidelidad) totalmente deterministas; reintento más estricto. Se **reporta** la tensión y la prevalencia constitucional. 
4. **Mensaje fijo FR-003/FR-017 vs `NO_DATA_MESSAGE`/`OUT_OF_DOMAIN_MESSAGE` existentes**: la feature (más específica) manda sus textos exactos en el subgrafo; el grafo *legacy* conserva sus constantes; ambos son "mensaje fijo de ausencia/fuera de dominio" del Principio I. 
5. **Salida estructurada inválida (FR-020) vs FR-008/FR-017**: matriz explícita en `research.md`. Reescritura malformada→fallback pregunta original (FR-008); **inferencia caída/*timeout***→FR-020; **veredicto de fidelidad con esquema inválido**→FR-020 *fail-closed* (no se cuenta como rechazo ni se aprueba); segundo rechazo real de fidelidad→FR-017. 
6. **FR-004 + `ConversationTurn.sources` + feature "historial limpio"**: se pasa `CleanTurn{role,content}`; `sources` y fragmentos recuperados se eliminan del historial; **historial solo para `query_construction`** (FR-012). 

**Post-Design Re-check**: **PASS** (ver `research.md`, `data-model.md`, `contracts/rules-rag-contracts.md`, `quickstart.md`): el subgrafo no introduce violaciones; los 4 conflictos anteriores se resuelven a favor de la Constitución; se conserva todo el stack; se **registra** el gap `do_sample=True`→`do_sample=False` a corregir; sin datos sensibles. 

## Project Structure

### Documentation (this feature)

```text
specs/006-rules-rag-subgraph/
├── plan.md                       # This file (/speckit-plan command output)
├── research.md                   # Phase 0 output (/speckit-plan command)
├── data-model.md                 # Phase 1 output (/speckit-plan command)
├── quickstart.md                 # Phase 1 output (/speckit-plan command)
├── contracts/
│   └── rules-rag-contracts.md    # Phase 1 output (contratos tipados + mensajes + env + mapeo de decisión FR-020)
├── checklists/
│   └── requirements.md           # Spec quality checklist (existente)
├── spec.md                       # Feature specification (entrada)
└── tasks.md                      # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
docker-compose.yml                # api-agent; volúmenes ./docs/manual + ./hf_cache; QDRANT_URI/MONGO_URI externos; sin BD local
.env.example                      # nombres sanitizados; LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct; RAG_SCORE_THRESHOLD; RULES_RAG_*

docs/
└── manual/                       # corpus oficial .md/.txt/.csv (MANUAL_DIR); indexado por agent.rag.ingest (sin tocar secretos)

agent/
├── pyproject.toml                # sin nuevas dependencias externas; langgraph; langchain-huggingface; pydantic v2; qdrant-client; motor
└── src/
    └── dmai_agent/
        ├── config.py             # + RULES_RAG_* (pydantic-settings); RAG_SCORE_THRESHOLD; LLM_MODEL_ID; sin secretos
        ├── concurrency/
        │   └── inference_gate.py # InferenceGate reutilizado
        ├── llm/
        │   ├── chat_model.py     # LLMClient; LocalLLMClient con do_sample=False/temperature=None/top_p=None; asyncio.Lock + to_thread
        │   └── loader.py         # carga única Qwen2.5-0.5B-Instruct, dtype nativo, accelerate, bitsandbytes opcional
        ├── rag/
        │   ├── retriever.py      # HybridRetriever (Qdrant URI; dense+sparse RRF; score_threshold; 5 metadatos)
        │   └── schemas.py        # ChunkPayload; SearchResult; SearchFilter (reutilizados)
        ├── persistence/
        │   ├── mongo_store.py    # MongoPersistenceService (MONGO_URI; sin TinyDB); sesión aislada; historial limpio
        │   └── schemas.py        # ConversationTurn; CharacterSession; SESSION_KEY_PATTERN (reutilizados)
        ├── observability/
        │   └── query_log.py      # loguru 'agent_query'/'rules_rag' sin secretos; retrieval_scores
        ├── graph/
        │   ├── prefilter.py      # DomainPreFilter (legacy; patrones reutilizados por domain_filter)
        │   ├── workflow.py       # grafo superior; ENRUTADOR invoca subgrafo rules_rag (FR-019)
        │   └── rules_rag/
        │       ├── __init__.py   # exports: build_rules_rag_subgraph, RulesRAGState, ...
        │       ├── state.py      # RulesRAGState (TypedDict); entrada/salida
        │       ├── messages.py   # mensajes fijos FR-003/FR-017/FR-020 (español; sin datos sensibles)
        │       ├── schemas.py    # Pydantic v2: CleanTurn, DomainDecision, AutonomousQuerySet, EvidenceFragment,
        │       │                 #   EvidenceBundle, UnsupportedClaim, FidelityVerdict, RulesRAGResult
        │       ├── domain_filter.py    # filtro estricto determinista SIN LLM (FR-001/002/003; FR-018; inyección; externos; config)
        │       ├── query_rewriting.py  # reescritura aislada por turno → 1–2 consultas autónomas; historial limpio 2–4; FR-008; salida estructurada
        │       ├── retrieval.py        # retrieve_merge: por consulta k=5; total 6; dedup chunk_id; orden score desc; umbral; FR-009; FR-020
        │       ├── generation.py       # generate_draft + regenerate_once; sin historial; <1800; FR-011/012/013/016; prompts anti-contaminación
        │       ├── fidelity.py         # fidelity_verify determinista sin historial; FidelityVerdict; fail-closed; FR-014..018
        │       ├── prompts.py          # prompts deterministas estructurados (español)
        │       └── subgraph.py         # StateGraph; nodos; aristas condicionales; FR-020 try/except → TEMPORARY_UNAVAILABLE
        ├── api/
        │   ├── schemas.py        # AgentQueryRequest/Response (reutilizados); DecisionType += 'temporary_unavailable'
        │   └── app.py            # FastAPI; conecta LLMClient/HybridRetriever/persistence; registra subgrafo; no nuevos endpoints públicos
        └── ...
agent/tests/
├── unit/
│   ├── test_rules_rag_domain_filter.py        # FR-001/002/003; inyección; externos; determinismo; sin LLM
│   ├── test_rules_rag_query_rewriting.py      # FR-005..FR-008; historial limpio 2–4; referencias implícitas; cambio de tema; fallback original
│   ├── test_rules_rag_retrieval.py            # FR-009; umbral; dedup; orden; k=5/6; FR-010; FR-020 Qdrant
│   ├── test_rules_rag_fidelity.py             # FR-014..FR-018; veredicto estructurado; reintento único; fail-closed; determinismo
│   ├── test_rules_rag_subgraph.py             # Tool-First; no historial en generación/fidelidad; aislamiento sesión; FR-020; 2 intentos máx; respuesta <1800
│   └── test_rules_rag_contracts.py            # Pydantic v2; mensajes exactos FR-003/FR-017; esquemas estructurados; no-secretos
└── integration/
    └── test_rules_rag_subgraph_integration.py # Qdrant :memory:; fake LLM; Mongo fake; E2E US1..US4; SC-001..SC-006; multiturno; concurrencia
```

**Structure Decision**: paquete `agent/src/dmai_agent/` conserva `llm/`, `rag/`, `persistence/`, `concurrency/`, `observability/`, `api/`, `graph/`; se añade subpaquete **`graph/rules_rag/`** con subgrafo LangGraph autocontenido (estado propio, filtro, reescritura, recuperación, generación, fidelidad, mensajes, contratos); **`graph/workflow.py`** actúa como **enrutador superior** que separa `greeting_help`, `character_creation`, resto y delega consultas de reglas/lore al subgrafo (FR-019) sin alterar `AgentQueryRequest/Response`. **No se introduce servicio ni persistencia nuevos; no se añade proveedor Ollama; no se toca Backoffice; no se rompe el contrato HTTP.** La Constitución (`uv`, MongoDB/Qdrant por URI, sin TinyDB, modelo único, `do_sample=False`, Principio V) gobierna. 

## Complexity Tracking

> Fill ONLY if Constitution Check has violations that must be justified.

**No hay violaciones de la Constitución que requieran justificación.** Los conflictos detectados no son violaciones del diseño sino diferencias entre la *feature spec*, la *Constitución* y el *código actual*, resueltas a favor de la Constitución (ver "Reconciliación de conflictos" arriba y `research.md` §Conflictos). Se registra **un gap de implementación preexistente a corregir** (no es violación introducida por este plan): `LocalLLMClient` usa `do_sample=True, temperature=0.4, top_p=0.85`; el plan exige `do_sample=False, temperature=None, top_p=None` (Principio IV). 

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|--------------------------------------|
| (ninguna) | — | — |
