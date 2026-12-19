# Tasks: Flujo de Consultas al Manual — El Gran Libro de las Cosas (Subgrafo `rules_rag`)

**Input**: Design documents from `/specs/006-rules-rag-subgraph/`
**Feature**: `006-rules-rag-subgraph` | **Branch**: `006-rules-rag-subgraph` | **Constitución**: v2.0.0
**Prerequisites**: [plan.md](plan.md) (required), [spec.md](spec.md) (user stories P1/P2), [research.md](research.md), [data-model.md](data-model.md), [contracts/rules-rag-contracts.md](contracts/rules-rag-contracts.md), [quickstart.md](quickstart.md), `.specify/memory/constitution.md`

**Tests**: **Incluidas.** Constitución v2.0.0 Principio V + Puertas de Calidad exigen pruebas `pytest` + `pytest-asyncio` sin regresión (cero invención, persistencia por URI, Qdrant URI, validación, concurrencia); [quickstart.md](quickstart.md) define escenarios. Tests escritos y verificados antes/junto a implementación por *story*.

**Organization**: Tareas agrupadas por *user story* para implementar y probar independientemente. Formato `- [ ] [ID] [P?] [Story?] Descripción con ruta`. `[P]` = paralelizable (archivos distintos, sin dependencias de tareas incompletas). Cada `data-model.md` `Entity.field` con restricción (mín/máx, requerido/nulo, enum, validación) tiene cita explícita resolutiva en ≥1 tarea implementadora. **Sin datos sensibles.** `$ARGUMENTS` vacío.

**Convenciones de rutas** (`plan.md`; `agent/` servicio `api-agent`; paquete `dmai_agent`): subpaquete `agent/src/dmai_agent/graph/rules_rag/`; tests `agent/tests/unit/` + `agent/tests/integration/`. `data-model.md` = `specs/006-rules-rag-subgraph/data-model.md`. 

**Constante de paquete**: `RR = agent/src/dmai_agent/graph/rules_rag`. 

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: estructura y configuración compartida; sin lógica de *story* todavía. No rompe código existente.

- [X] T001 Crear `agent/src/dmai_agent/graph/rules_rag/__init__.py` exportando `build_rules_rag_subgraph`, `RulesRAGState`, esquemas y mensajes por `specs/006-rules-rag-subgraph/data-model.md`; no alterar `agent/src/dmai_agent/graph/__init__.py`
- [X] T002 Crear `agent/src/dmai_agent/graph/rules_rag/state.py`, `agent/src/dmai_agent/graph/rules_rag/messages.py`, `agent/src/dmai_agent/graph/rules_rag/schemas.py`, `agent/src/dmai_agent/graph/rules_rag/domain_filter.py`, `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py`, `agent/src/dmai_agent/graph/rules_rag/retrieval.py`, `agent/src/dmai_agent/graph/rules_rag/generation.py`, `agent/src/dmai_agent/graph/rules_rag/fidelity.py`, `agent/src/dmai_agent/graph/rules_rag/prompts.py`, `agent/src/dmai_agent/graph/rules_rag/subgraph.py`, `agent/src/dmai_agent/graph/rules_rag/structured_output.py`, `agent/src/dmai_agent/graph/rules_rag/errors.py`
- [X] T003 [P] Crear `agent/tests/unit/test_rules_rag_domain_filter.py`, `agent/tests/unit/test_rules_rag_query_rewriting.py`, `agent/tests/unit/test_rules_rag_retrieval.py`, `agent/tests/unit/test_rules_rag_fidelity.py`, `agent/tests/unit/test_rules_rag_subgraph.py`, `agent/tests/unit/test_rules_rag_contracts.py`, `agent/tests/integration/test_rules_rag_subgraph_integration.py`
- [X] T004 [P] Verificar **sin nuevas dependencias externas**: `agent/pyproject.toml` intacto (`langgraph`, `langchain-huggingface`, `langchain-core`, `transformers`, `accelerate`, `bitsandbytes`, `torch`, `pydantic` v2, `pydantic-settings`, `qdrant-client`, `motor`, `pymongo`, `loguru`); `agent/uv.lock` reproducible; **no Ollama; no TinyDB; `LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct`**
- [X] T005 [P] Extender `.env.example` con knobs sanitizados `RULES_RAG_HISTORY_TURNS`, `RULES_RAG_SCORE_THRESHOLD`, `RULES_RAG_PER_QUERY_K`, `RULES_RAG_TOTAL_K`, `RULES_RAG_MAX_GENERATION_ATTEMPTS`, `RULES_RAG_MAX_ANSWER_CHARS`, `RULES_RAG_REWRITE_TIMEOUT_SECONDS`, `RULES_RAG_VERIFY_TIMEOUT_SECONDS`, `RULES_RAG_RETRIEVAL_TIMEOUT_SECONDS`; **sin secretos reales** (Principio V)
- [X] T006 [P] Documentar los knobs `RULES_RAG_*` y `RAG_SCORE_THRESHOLD` (fallback de `RULES_RAG_SCORE_THRESHOLD`) en `docs/CONFIGURACION_AGENTE.md`; **sin secretos**
- [X] T007 Reconocer gap Principio I/IV: `docs/manual` (`MANUAL_DIR`, `docs/manual`, Principio I/IV) debe existir e indexarse en Qdrant antes de E2E; no se crea corpus aquí; no se tocan secretos

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: infraestructura núcleo que **toda** *user story* requiere. **CRITICAL**: ninguna *story* empieza hasta completar esta fase.

### 2.1 Contratos tipados Pydantic v2 + estado (Principio V; `data-model.md`)

- [X] T008 [P] Crear `agent/src/dmai_agent/graph/rules_rag/messages.py` con constantes españolas **exactas**: `OUT_OF_DOMAIN_MESSAGE`=`"Solo puedo responder consultas sobre las reglas y el lore de **El Gran Libro de las Cosas**."` (FR-003); `INSUFFICIENT_EVIDENCE_MESSAGE`=`"No he encontrado información suficiente y verificada en **El Gran Libro de las Cosas** para responder con seguridad a esa consulta."` (FR-010/FR-017); `TEMPORARY_UNAVAILABLE_MESSAGE`=`"El servicio no está disponible temporalmente. Por favor, inténtalo de nuevo más tarde."` (FR-020); sin secretos
- [X] T009 [P] Crear `agent/src/dmai_agent/graph/rules_rag/schemas.py` `CleanTurn` (`extra="forbid"`): `role` requerido `Literal["user","assistant"]` (`data-model.md` `CleanTurn.role`); `content` `str` no vacío `strip`, **sin fragmentos recuperados/sources/estado interno** (`data-model.md` `CleanTurn.content`)
- [X] T010 [P] `agent/src/dmai_agent/graph/rules_rag/schemas.py` `RulesDomainReason` enum y `DomainDecision` (`extra="forbid"`): `accepted` `bool` requerido (`data-model.md` `DomainDecision.accepted`); `reason_code` ∈ `accepted_rules_query|out_of_domain_general|out_of_domain_external_system|prompt_injection|internal_config_request|empty|off_domain_topic|mixed_external_comparison` (`data-model.md` `DomainDecision.reason_code`); `rationale` `str` no vacía (`data-model.md` `DomainDecision.rationale`); `rejected_terms: list[str]=[]` sanitizados (`data-model.md` `DomainDecision.rejected_terms`)
- [X] T011 [P] `agent/src/dmai_agent/graph/rules_rag/schemas.py` `AutonomousQuerySet` (`extra="forbid"`): `queries` `list[str]` **1..2**, cada `strip` no vacía `min_length=1`, autocontenida, sin pronombre colgante/fragmentos/otros turnos/sesiones, `max_length` acotada (`data-model.md` `AutonomousQuerySet.queries`)
- [X] T012 [P] `agent/src/dmai_agent/graph/rules_rag/schemas.py` `EvidenceFragment` reusando `agent/src/dmai_agent/rag/schemas.py` `SearchResult` + `ChunkPayload`: `chunk_id` no vacío (`data-model.md` `EvidenceFragment.chunk_id`); `text` no vacío `strip` (`data-model.md` `EvidenceFragment.text`); `score: float` **≥`threshold`** estricto Qdrant RRF `(0,1]` (`data-model.md` `EvidenceFragment.score`); `doc_id ^[a-z0-9_]+$` (`data-model.md` `EvidenceFragment.doc_id`); `tipo` enum `regla|hechizo|clase|profesion|equipo|heroica|rasgo|habilidad` (`data-model.md` `EvidenceFragment.tipo`); `categoria` enum vocabulario (`data-model.md` `EvidenceFragment.categoria`); `nivel_rango` no vacío `general` respaldo (`data-model.md` `EvidenceFragment.nivel_rango`); `fuente` `'{filename} :: {section_or_row}'` no vacío (`data-model.md` `EvidenceFragment.fuente`); **5 metadatos obligatorios; no secretos**
- [X] T013 [P] `agent/src/dmai_agent/graph/rules_rag/schemas.py` `EvidenceBundle` (`extra="forbid"`): `items: list[EvidenceFragment]` merged dedup `chunk_id` `score` desc **total ≤ `RULES_RAG_TOTAL_K=6`** (`data-model.md` `EvidenceBundle.items`); `per_query_k ≥1 =5` (`data-model.md` `EvidenceBundle.per_query_k`); `total_k ≥1 =6` (`data-model.md` `EvidenceBundle.total_k`); `threshold` (`data-model.md` `EvidenceBundle.threshold`); `queries_used` (`data-model.md` `EvidenceBundle.queries_used`); `max_score: float|None=None` (`data-model.md` `EvidenceBundle.max_score`); `dedup_removed=0` (`data-model.md` `EvidenceBundle.dedup_removed`)
- [X] T014 [P] `agent/src/dmai_agent/graph/rules_rag/schemas.py` `UnsupportedClaim` (`extra="forbid"`): `claim` `str` no vacía (`data-model.md` `UnsupportedClaim.claim`); `reason` (`data-model.md` `UnsupportedClaim.reason`); `evidence_refs: list[str]=[]` `chunk_id`/`fuente` (`data-model.md` `UnsupportedClaim.evidence_refs`)
- [X] T015 [P] `agent/src/dmai_agent/graph/rules_rag/schemas.py` `FidelityVerdict` (`extra="forbid"`): `supported` `bool` (`data-model.md` `FidelityVerdict.supported`); `unsupported_claims: list[UnsupportedClaim]=[]` no vacía si `!supported` (`data-model.md` `FidelityVerdict.unsupported_claims`); `notes: str|None=None` (`data-model.md` `FidelityVerdict.notes`); **schema inválido ⇒ FR-020 fail-closed**
- [X] T016 [P] `agent/src/dmai_agent/graph/rules_rag/schemas.py` `RulesRAGDecision`=`out_of_domain_cutoff|no_data_cutoff|llm_generated|temporary_unavailable` (`data-model.md` `RulesRAGDecision`); `RulesRAGErrorCode` interno no expuesto sin secretos (`data-model.md` `RulesRAGErrorCode`); **`agent/src/dmai_agent/graph/state.py` `DecisionType` += `"temporary_unavailable"`** sin romper valores existentes; `agent/src/dmai_agent/api/schemas.py` sin cambios rompientes
- [X] T017 [P] `agent/src/dmai_agent/graph/rules_rag/schemas.py` `RulesRAGResult` (`extra="forbid"`): `session_key`,`response`,`decision`,`sources=[]`,`max_score=None`,`llm_invoked`,`attempts=0`,`autonomous_queries=[]`,`evidence_count=0`,`error_code=None` con citas `data-model.md` `RulesRAGResult.session_key`, `data-model.md` `RulesRAGResult.response`, `data-model.md` `RulesRAGResult.decision`, `data-model.md` `RulesRAGResult.sources`, `data-model.md` `RulesRAGResult.max_score`, `data-model.md` `RulesRAGResult.llm_invoked`, `data-model.md` `RulesRAGResult.attempts`, `data-model.md` `RulesRAGResult.autonomous_queries`, `data-model.md` `RulesRAGResult.evidence_count`, `data-model.md` `RulesRAGResult.error_code`
- [X] T018 [P] `agent/src/dmai_agent/graph/rules_rag/state.py` `RulesRAGState(TypedDict, total=False)` con campos por `data-model.md` `RulesRAGState`: `session_key` `SESSION_KEY_PATTERN` (`data-model.md` `RulesRAGState.session_key`); `query` `strip 1..4000` (`data-model.md` `RulesRAGState.query`); `history` `list[CleanTurn]` limpia ≤`RULES_RAG_HISTORY_TURNS` 2–4 (`data-model.md` `RulesRAGState.history`); `domain` (`data-model.md` `RulesRAGState.domain`); `autonomous_queries` 1..2 (`data-model.md` `RulesRAGState.autonomous_queries`); `used_history_for_rewrite` (`data-model.md` `RulesRAGState.used_history_for_rewrite`); `retrieved_per_query` k≤5 (`data-model.md` `RulesRAGState.retrieved_per_query`); `evidence` (`data-model.md` `RulesRAGState.evidence`); `has_sufficient_evidence` (`data-model.md` `RulesRAGState.has_sufficient_evidence`); `attempts` **0..2** máx2 (`data-model.md` `RulesRAGState.attempts`); `draft` (`data-model.md` `RulesRAGState.draft`); `fidelity` (`data-model.md` `RulesRAGState.fidelity`); `unsupported_claims` (`data-model.md` `RulesRAGState.unsupported_claims`); `decision` (`data-model.md` `RulesRAGState.decision`); `response` `<1800` sin secretos (`data-model.md` `RulesRAGState.response`); `sources` (`data-model.md` `RulesRAGState.sources`); `max_score` (`data-model.md` `RulesRAGState.max_score`); `llm_invoked` (`data-model.md` `RulesRAGState.llm_invoked`); `error_code` (`data-model.md` `RulesRAGState.error_code`); **fresco por invocación; aislado `session_key`; sin estado global**
- [X] T019 [P] Crear `agent/src/dmai_agent/graph/rules_rag/structured_output.py` extracción tolerante JSON (recortar ```json```, buscar `{...}`) + `Pydantic` valida `extra="forbid"`; `StructuredOutputError`; **sin tool-calling autónomo**
- [X] T020 `agent/src/dmai_agent/graph/rules_rag/schemas.py` proyectar `ConversationTurn`→`CleanTurn` eliminando `sources/timestamp/character_sheet/...`; historial limpio acotado (`agent/src/dmai_agent/persistence/schemas.py` reutilizado, `data-model.md` `CleanTurn.role`, `data-model.md` `CleanTurn.content`); sin fragmentos recuperados

### 2.2 Inferencia determinista, concurrencia, FR-020, observabilidad

- [X] T021 **Corregir gap Principio IV**: `agent/src/dmai_agent/llm/chat_model.py` `LocalLLMClient` `hf_pipeline(...)` `do_sample=False`, `temperature=None`, `top_p=None`, `return_full_text=False`, `max_new_tokens`, (no `do_sample=True,temperature=0.4,top_p=0.85`); serializado `asyncio.Lock`+`asyncio.to_thread`; sin cambiar `LLMClient` protocol; **`LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct` único**
- [X] T022 [P] `agent/src/dmai_agent/graph/rules_rag/subgraph.py` reutiliza `LLMClient` (`agent/src/dmai_agent/llm/chat_model.py`) y `DeferredLocalLLMClient`, `InferenceGate` (`agent/src/dmai_agent/concurrency/inference_gate.py`) `INFERENCE_MAX_CONCURRENCY=1`,`INFERENCE_QUEUE_TIMEOUT_SECONDS`; `asyncio.wait_for`, `LLM_GENERATION_TIMEOUT_SECONDS`, `max_time`, `RULES_RAG_*_TIMEOUT_SECONDS`; `InferenceBusyError`→FR-020; **provider independence; no Ollama**
- [X] T023 [P] Crear `agent/src/dmai_agent/graph/rules_rag/errors.py` `RulesRAGUnavailableError` + `RulesRAGErrorCode`; FR-020 mapping; `no_data_cutoff` separado; **no exponer excepciones/URIs/secretos**
- [X] T024 [P] `agent/src/dmai_agent/observability/query_log.py` + `agent/src/dmai_agent/graph/rules_rag/subgraph.py` emitir `loguru` `rules_rag` sin secretos: `session_key,decision,error_code,domain_reason,n_queries,queries_used,used_history_for_rewrite,retrieval_scores,evaluated_scores,score_threshold,max_score,merged_count,dedup_removed,evidence_count,attempts,supported,unsupported_count,llm_invoked,queue_wait_ms,generation_ms,latency_ms`,`GUARDRAIL_DECISIONS`; `retrieval_scores` reutilizando `agent/src/dmai_agent/rag/retriever.py`
- [X] T025 [P] `agent/src/dmai_agent/config.py` `RULES_RAG_*` `pydantic-settings` (`RULES_RAG_HISTORY_TURNS=4` 2–4; `RULES_RAG_SCORE_THRESHOLD=0.48` 0–1 recom 0.45–0.55 **fallback `RAG_SCORE_THRESHOLD`**; `RULES_RAG_PER_QUERY_K=5`; `RULES_RAG_TOTAL_K=6`; `RULES_RAG_MAX_GENERATION_ATTEMPTS=2` cap duro2; `RULES_RAG_MAX_ANSWER_CHARS=1800`; `RULES_RAG_REWRITE_TIMEOUT_SECONDS`/`_VERIFY_`/`_RETRIEVAL_`); reutiliza `RAG_SCORE_THRESHOLD`,`RAG_TOP_K`,`RAG_CONTEXT_MAX_CHARS`,`SESSION_HISTORY_WINDOW`,`QDRANT_*`,`MONGO_*`,`LLM_*`,`INFERENCE_*`,`EMBEDDING_MODEL_NAME`; **sin secretos en artefactos**

### 2.3 Subgrafo scaffolding + enrutador superior + persistencia

- [X] T026 `agent/src/dmai_agent/graph/rules_rag/subgraph.py` `build_rules_rag_subgraph(llm_client, retriever, ...)` `StateGraph(RulesRAGState)` `START→domain_filter→query_construction→retrieve_merge→evidence_gate→generate_draft→fidelity_verify→...`; **`try/except` global FR-020**; `END`; sin efectos propios
- [X] T027 [P] `agent/src/dmai_agent/graph/workflow.py` **enrutador superior** (FR-019): `greeting_help→fixed_help_response`, `character_creation→...` (creación guiada, **fuera del subgrafo**), `rules_query`/resto→`rules_rag` subgrafo; reutilizar `agent/src/dmai_agent/graph/prefilter.py` `DomainPreFilter` para la separación y **reutilizar sus patrones dentro del `domain_filter` del subgrafo**; el subgrafo aplica **FR-003**; conservar legacy `greeting_help`,`character_creation`,`fixed_out_of_domain_response`,`OUT_OF_DOMAIN_MESSAGE`,`NO_DATA_MESSAGE` sin cambiar; **no romper `agent/tests/unit/test_prefilter.py`,`agent/tests/unit/test_langgraph_flow.py`,`agent/tests/unit/test_character_flow.py`**; no romper `POST /agent/query`; Principio II
- [X] T028 [P] Reutilizar `agent/src/dmai_agent/persistence/mongo_store.py` `MongoPersistenceService` (`MONGO_URI`,`MONGODB_DB`,`motor`,`WriteSerializer`,`SESSION_KEY_PATTERN`,**sin TinyDB**); cargar `history` por `session_key`, **no** persistir `RulesRAGState`/evidencia; `persistence_available` + `PERSISTENCE_UNAVAILABLE_SUFFIX`; aislamiento `data-model.md` `RulesRAGState.session_key`
- [X] T029 [P] `agent/src/dmai_agent/api/app.py` `build_default_runtime`/`AgentRuntime` conectar `LLMClient`, `HybridRetriever`, persistencia, `InferenceGate` al subgrafo; `DecisionType += temporary_unavailable` en `agent/src/dmai_agent/api/schemas.py`; **no nuevos endpoints; contrato HTTP sin romper**

**Checkpoint**: Foundation ready — *user stories* pueden iniciar; subgrafo scaffolding + contratos + determinismo listos.

---

## Phase 3: User Story 1 - Consulta de Reglas y Lore con Respuesta Verificada (Priority: P1) 🎯 MVP

**Goal**: consulta válida sobre reglas/mecánicas/atributos/profesiones/magia/estados/lore → respuesta didáctica concisa <1800 **solo con evidencia** recuperada ≥ umbral, **fidelidad verificada**, entregada tras auditoría.

**Independent Test**: pregunta directa sobre mecánica existente; recupera fragmentos ≥ umbral; redacta explicación <1800; verifica cada regla/cifra/coste/tirada/efecto contra evidencia; entrega. Cobertura parcial señala huecos. (`specs/006-rules-rag-subgraph/quickstart.md` SC-003/SC-006/US1.)

### Tests for User Story 1 ⚠️

- [X] T030 [P] [US1] `agent/tests/unit/test_rules_rag_subgraph.py`: Tool-First (sin evidencia≥umbral ⇒ no se llama `generate_draft`; mandatory Qdrant; flujo); sin historial a generación/fidelidad; `attempts`; `decision="llm_generated"`; `sources`
- [X] T031 [P] [US1] `agent/tests/unit/test_rules_rag_query_rewriting.py`: 1–2 consultas autónomas; autocontenidas; FR-008 fallback original trimmed; salida estructurada; sin fragmentos; sin instrucciones de datos
- [X] T032 [P] [US1] `agent/tests/unit/test_rules_rag_retrieval.py`: híbrido RRF; `score>=threshold`; por consulta k=5; merge total6; dedup `chunk_id`; `score` desc; `max_score`; Qdrant URI; *payload* inválido descarta; `data-model.md` `EvidenceFragment.*`,`EvidenceBundle.*`
- [X] T033 [P] [US1] `agent/tests/unit/test_rules_rag_contracts.py`: Pydantic v2 `extra="forbid"`; `AutonomousQuerySet.queries` 1..2; `EvidenceFragment.score`; `FidelityVerdict`; mensajes exactos FR-003/FR-017; **no secretos**
- [X] T034 [P] [US1] `agent/tests/integration/test_rules_rag_subgraph_integration.py`: E2E US1 con Qdrant `:memory:`, `DeterministicFakeLLMClient`, `DeterministicFakeEmbeddingProvider`, `FakeAsyncMongoClient`; recupera, redacta, verifica, entrega <1800; sin red/secretos; `pytest-asyncio`

### Implementation for User Story 1

- [X] T035 [P] [US1] `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py` `query_construction` determinista `do_sample=False`, prompt fijo español, salida estructurada `AutonomousQuerySet`, *timeout*+`InferenceGate`, **1–2 consultas autónomas** (`data-model.md` `AutonomousQuerySet.queries`); `agent/src/dmai_agent/graph/rules_rag/prompts.py`; **(historial: ver US3; base sin historial)**
- [X] T036 [P] [US1] `agent/src/dmai_agent/graph/rules_rag/retrieval.py` `retrieve_merge` usando `agent/src/dmai_agent/rag/retriever.py` `HybridRetriever.search(limit=RULES_RAG_PER_QUERY_K, score_threshold=...)`, `agent/src/dmai_agent/rag/schemas.py`; `EvidenceBundle` `data-model.md` `EvidenceBundle.*`; `RULES_RAG_*`
- [X] T037 [US1] `agent/src/dmai_agent/graph/rules_rag/retrieval.py` `evidence_gate`: `has_sufficient_evidence = len(items)>=1` (`data-model.md` `RulesRAGState.has_sufficient_evidence`); sin evidencia ⇒ `no_data_cutoff`, **no generar**, FR-010; merge/dedup/orden/cap antes
- [X] T038 [P] [US1] `agent/src/dmai_agent/graph/rules_rag/generation.py` `generate_draft` `LLMClient` determinista; system prompt anti-contaminación `agent/src/dmai_agent/graph/rules_rag/prompts.py`; **sin historial**; sin char sheet; solo consulta+evidencia; <1800; **no citas visibles obligatorias**; FR-011; señala huecos FR-013; `data-model.md` `RulesRAGState.draft`,`data-model.md` `RulesRAGState.response`,`data-model.md` `RulesRAGState.sources`
- [X] T039 [P] [US1] `agent/src/dmai_agent/graph/rules_rag/fidelity.py` `fidelity_verify` aprobado-path determinista sin historial `FidelityVerdict` `data-model.md` `FidelityVerdict.*`,`UnsupportedClaim.*`; **base para US4**; `supported=true` ⇒ `llm_generated` FR-015
- [X] T040 [US1] `agent/src/dmai_agent/graph/rules_rag/subgraph.py` cablear cadena US1 + `respond_verified`; emitir `RulesRAGResult` (`data-model.md` `RulesRAGResult.*`); FR-020 (ver US4); `sources=fuente`,`max_score`,`llm_invoked`
- [X] T041 [US1] `agent/src/dmai_agent/observability/query_log.py` logs US1 (`retrieval_scores`,`decision`,`evidence_count`,`llm_invoked`,`max_score`,...); sin secretos

**Checkpoint**: User Story 1 funciona e independientemente testable; respuesta verificada; MVP.

---

## Phase 4: User Story 2 - Filtro Estricto de Dominio y Rechazo Seguro ante Ausencia de Evidencia (Priority: P1)

**Goal**: rechazo inmediato determinista de **todo** lo ajeno a *El Gran Libro de las Cosas* (genérico, otros sistemas, inyección, config interna) + rechazo seguro si no hay evidencia suficiente; cero invenciones; cero generación.

**Independent Test**: consultas fuera de dominio (cotidiano/programación/general/otro rol/sin referencia/inyección) → mensaje fijo FR-003 sin buscar ni generar; consulta válida sin fragmentos ≥ umbral → mensaje fijo FR-017 sin generar. (`specs/006-rules-rag-subgraph/quickstart.md` SC-001/SC-002.)

### Tests for User Story 2 ⚠️

- [X] T042 [P] [US2] `agent/tests/unit/test_rules_rag_domain_filter.py`: FR-001/002/003; inyección; externos (`d&d`,`5e`,`pathfinder`,...); config interna; genérico; `DomainDecision.*` `data-model.md`; **determinista; sin LLM**; `OUT_OF_DOMAIN_MESSAGE` exacto; `llm_invoked=false`; no Qdrant
- [X] T043 [P] [US2] `agent/tests/unit/test_rules_rag_retrieval.py` (US2): sin fragmentos ≥ umbral ⇒ `no_data_cutoff` FR-010 + `INSUFFICIENT_EVIDENCE_MESSAGE` FR-017; **sin generación**; Qdrant error→FR-020 (no confundir)
- [X] T044 [P] [US2] `agent/tests/integration/test_rules_rag_subgraph_integration.py` (US2): SC-001 100% fuera dominio sin generación; SC-002 sin evidencia sin invocar LLM; consulta mixta; inyección disfrazada; consulta inexistente

### Implementation for User Story 2

- [X] T045 [P] [US2] `agent/src/dmai_agent/graph/rules_rag/domain_filter.py` `RulesDomainFilter.classify` **determinista sin LLM**; normalización `_normalize` reutilizada `agent/src/dmai_agent/graph/prefilter.py`; patrones inyección/externos/genérico/off-domain/config; rechazo+aceptación; `DomainDecision` `data-model.md` `DomainDecision.*`,`RulesDomainReason`; FR-018; **backstop evidencia**
- [X] T046 [US2] `agent/src/dmai_agent/graph/rules_rag/subgraph.py` nodo `domain_filter` primero; condicional `reject→respond_out_of_domain(FR-003)→END`; `accept→...`; `OUT_OF_DOMAIN_MESSAGE`; `decision="out_of_domain_cutoff"`; `data-model.md` `RulesRAGState.domain`,`data-model.md` `RulesRAGState.decision`,`data-model.md` `RulesRAGState.llm_invoked`
- [X] T047 [US2] `agent/src/dmai_agent/graph/rules_rag/subgraph.py` `evidence_gate→respond_insufficient` cuando `!has_sufficient_evidence`; `INSUFFICIENT_EVIDENCE_MESSAGE` FR-010/FR-017; **no invocar `generate_draft`**; `no_data_cutoff`; `data-model.md` `RulesRAGState.has_sufficient_evidence`,`data-model.md` `RulesRAGState.evidence`
- [X] T048 [US2] `agent/src/dmai_agent/graph/prefilter.py` reutilizar patrones; legacy `OUT_OF_DOMAIN_MESSAGE`/`NO_DATA_MESSAGE` **sin cambiar**; subgrafo usa constantes FR-003/FR-017 propias; no romper `agent/tests/unit/test_prefilter.py`
- [X] T049 [US2] Principio II verificación en `agent/src/dmai_agent/graph/rules_rag/domain_filter.py`+`agent/src/dmai_agent/graph/workflow.py`: uniforme jugador; sin Máster; sin comandos; no revelar instrucciones internas; no filtrar secretos; `session_key`; `agent/tests/unit/test_prefilter.py`+nuevos sin regresión

**Checkpoint**: US1 + US2 funcionan independientemente; rechazo seguro garantizado.

---

## Phase 5: User Story 3 - Seguimiento Conversacional sin Contaminación entre Temas (Priority: P2)

**Goal**: seguimientos con referencias implícitas usando solo historial limpio 2–4; cambio brusco de tema sin arrastre; aislamiento estricto por sesión/canal/hilo/usuario; generación+fidelidad sin historial.

**Independent Test**: A → seguimiento implícito sobre A → pregunta explícita sobre B; la 2ª hereda contexto de A **solo para buscar**; la 3ª busca/redacta/verifica solo B; dos sesiones concurrentes aisladas. (`specs/006-rules-rag-subgraph/quickstart.md` SC-005.)

### Tests for User Story 3 ⚠️

- [X] T050 [P] [US3] `agent/tests/unit/test_rules_rag_query_rewriting.py` (US3): referencia implícita→usa historial limpio 2–4 `data-model.md` `CleanTurn.*`,`data-model.md` `RulesRAGState.history`,`RULES_RAG_HISTORY_TURNS`; cambio de tema→ignora previo FR-007; sin fragmentos previos; ambigua/corta sin historial→original FR-008; `used_history_for_rewrite`
- [X] T051 [P] [US3] `agent/tests/unit/test_rules_rag_subgraph.py` (US3): **generación + fidelidad sin acceso a historial** FR-012; `CleanTurn` sin `sources`; nada entre turnos salvo `CleanTurn`
- [X] T052 [P] [US3] `agent/tests/unit/test_mongo_store.py`+`agent/tests/unit/test_rules_rag_subgraph.py` (US3): aislamiento `session_key` `data-model.md` `RulesRAGState.session_key`,`SESSION_KEY_PATTERN`; no comparte historial/evidencia; `agent/src/dmai_agent/persistence/schemas.py`; `agent/tests/conftest.py`
- [X] T053 [P] [US3] `agent/tests/integration/test_rules_rag_subgraph_integration.py` (US3): multiturno Karma→Karma→Cordura; **100% sin mezcla**; **≥90% referencia implícita**; dos sesiones concurrentes aisladas; `pytest-asyncio`

### Implementation for User Story 3

- [X] T054 [US3] `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py` `query_construction`: usar historial **solo** si referencia implícita/pronombre; `CleanTurn`; máx `RULES_RAG_HISTORY_TURNS` 2–4; **cambio de tema ignora previo** FR-007; **solo construir consulta, no generar** FR-012; `data-model.md` `RulesRAGState.history`,`data-model.md` `RulesRAGState.autonomous_queries`,`data-model.md` `RulesRAGState.used_history_for_rewrite`
- [X] T055 [US3] `agent/src/dmai_agent/graph/rules_rag/schemas.py`+`agent/src/dmai_agent/graph/rules_rag/query_rewriting.py` `CleanTurn` proyección eliminando `sources`/fragmentos/estado `data-model.md` `CleanTurn.role`,`data-model.md` `CleanTurn.content`; historial cargado por sesión `MongoPersistenceService`; `SESSION_HISTORY_WINDOW` acotado ≤4 para subgrafo
- [X] T056 [US3] `agent/src/dmai_agent/graph/rules_rag/subgraph.py` `generate_draft` + `fidelity_verify` reciben **solo consulta + evidencia (+unsupported_claims en reintento)**, **no history** FR-012; sin arrastre; `agent/tests/unit/test_rules_rag_fidelity.py`+`agent/tests/unit/test_rules_rag_subgraph.py`
- [X] T057 [US3] `agent/src/dmai_agent/graph/rules_rag/subgraph.py`+`agent/src/dmai_agent/persistence/mongo_store.py` estado por `session_key`, **sin estado global compartido**, `RulesRAGState` fresco `data-model.md` `RulesRAGState.session_key`; `discord:thread/dm`/`admin`; aislamiento FR-004

**Checkpoint**: US3 funciona independientemente sobre US1; sin contaminación; aislamiento.

---

## Phase 6: User Story 4 - Verificación de Fidelidad Documental y Reintento Controlado (Priority: P2)

**Goal**: todo borrador pasa auditoría estricta vs evidencia; si hay afirmaciones sin respaldo, **exactamente un reintento** con lista + modo más determinista; si 2º falla → FR-017; no entregar no verificado; no bucles.

**Independent Test**: 1er borrador con cifra/requisito/efecto no respaldado → auditoría detecta → 1 reintento → si pasa entrega; si falla → FR-017; máx 2; veredicto inválido→FR-020. (`specs/006-rules-rag-subgraph/quickstart.md` SC-003/SC-004.)

### Tests for User Story 4 ⚠️

- [X] T058 [P] [US4] `agent/tests/unit/test_rules_rag_fidelity.py`: FR-014 auditoría regla/cifra/coste/tirada/modificador/requisito/efecto; `FidelityVerdict` `data-model.md` `FidelityVerdict.*`,`UnsupportedClaim.*`; `supported`; sin historial; determinista `do_sample=False`; **schema inválido→FR-020 fail-closed**; inferencia→FR-020
- [X] T059 [P] [US4] `agent/tests/unit/test_rules_rag_subgraph.py` (US4): `regenerate_once` FR-016 **exactamente 1 reintento**; `attempts` 0..2 máx2 `data-model.md` `RulesRAGState.attempts`; `unsupported_claims` corrección obligatoria; más estricto; 2º falla→FR-017; sin bucles SC-004; no entregar no verificado SC-003
- [X] T060 [P] [US4] `agent/tests/integration/test_rules_rag_subgraph_integration.py` (US4): US4 AS1/AS2/AS3; `DeterministicFakeLLMClient`; fake evidence; verifica reintento único + FR-017 + FR-020; `pytest-asyncio`

### Implementation for User Story 4

- [X] T061 [US4] `agent/src/dmai_agent/graph/rules_rag/fidelity.py` `fidelity_verify` completo: comprobar todas las reglas/cifras/costes/tiradas/modificadores/requisitos/efectos explícitamente respaldados; detectar inventos/mezclas/equivalencias/huecos/contradicciones; listar `UnsupportedClaim`; `data-model.md` `FidelityVerdict.supported`,`data-model.md` `FidelityVerdict.unsupported_claims`,`data-model.md` `UnsupportedClaim.*`; `data-model.md` `RulesRAGState.fidelity`,`data-model.md` `RulesRAGState.unsupported_claims`
- [X] T062 [US4] `agent/src/dmai_agent/graph/rules_rag/fidelity.py` **fail-closed**: `supported=true` solo si nada sin respaldo; schema inválido/no parseable→`RulesRAGUnavailableError` FR-020; inferencia/*timeout*→FR-020; no aprobar ni consumir reintento en salida inválida; `specs/006-rules-rag-subgraph/research.md` §Matriz
- [X] T063 [US4] `agent/src/dmai_agent/graph/rules_rag/subgraph.py` `regenerate_once` FR-016: condicional `!supported && attempts<2`; `attempts=2`; pasar `unsupported_claims` como corrección obligatoria; `do_sample=False` más estricto; misma evidencia; sin historial; **no re-recuperar Qdrant**; `data-model.md` `RulesRAGState.attempts`,`data-model.md` `RulesRAGState.unsupported_claims`
- [X] T064 [US4] `agent/src/dmai_agent/graph/rules_rag/subgraph.py` `respond_insufficient` FR-017 `INSUFFICIENT_EVIDENCE_MESSAGE` cuando `!supported && attempts==2`; `no_data_cutoff`; `data-model.md` `RulesRAGState.decision`,`data-model.md` `RulesRAGState.response`
- [X] T065 [US4] `agent/src/dmai_agent/graph/rules_rag/subgraph.py` **FR-020** `respond_unavailable` `TEMPORARY_UNAVAILABLE_MESSAGE` `temporary_unavailable`; `try/except` **toda etapa**: `domain_filter`,`query_construction`,`retrieve_merge`,`evidence_gate`,`generate_draft`,`fidelity_verify`,`regenerate_once`; Qdrant caído/*timeout*/error; inferencia/*timeout*; `InferenceBusyError`; salida estructurada inválida; **fail-closed; sin parcial; sin exponer internos/secretos; distinto FR-017**; `data-model.md` `RulesRAGState.error_code`,`data-model.md` `RulesRAGErrorCode`,`data-model.md` `RulesRAGDecision.temporary_unavailable`; `specs/006-rules-rag-subgraph/research.md` §Matriz
- [X] T066 [US4] `agent/src/dmai_agent/graph/rules_rag/fidelity.py`+`agent/src/dmai_agent/graph/rules_rag/query_rewriting.py` FR-018: pasos de control **deterministas** `do_sample=False`, estructurado; `query_construction`+`fidelity_verify` sin historial; `regenerate_once` más estricto; 1er borrador **prompt-level** flexibilidad, `do_sample=False` (Principio IV; no muestreo); `agent/src/dmai_agent/graph/rules_rag/generation.py`

**Checkpoint**: US4 funciona independientemente; fidelidad + reintento único + FR-020; cero invención.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: mejoras multi-*story*; calidad; sin romper contratos.

- [X] T067 [P] `agent/src/dmai_agent/llm/chat_model.py`+`agent/tests/unit/test_llm_loader.py`+`agent/tests/unit/test_inference_gate.py`+`agent/tests/unit/test_workflow_concurrency.py`: corrección determinismo Principio IV `do_sample=False`,`temperature=None`,`top_p=None`,`asyncio.Lock`,`asyncio.to_thread`,`InferenceGate`,`asyncio.wait_for`,`LLM_GENERATION_TIMEOUT_SECONDS`,`max_time`; test determinismo; sin regresión
- [X] T068 [P] `agent/src/dmai_agent/observability/query_log.py` observabilidad `loguru` `rules_rag` + `agent_query` completa; **sin secretos/URIs/keys/tokens/hashes/identificadores reales** (Principio V); `GUARDRAIL_DECISIONS`; `temporary_unavailable`
- [X] T069 [P] `specs/006-rules-rag-subgraph/`,`.env.example`,`docs/`,`agent/`,`specs/` revisión **Confidencialidad**: ningún artefacto/log/test contiene `QDRANT_URI`,`MONGO_URI`,`QDRANT_API`,`DISCORD_TOKEN`,`HF_TOKEN`,`JWT_SECRET`,`ADMIN_PASSWORD_HASH`,hashes reales,IDs reales,URIs privadas; `.env.example` sanitizado
- [X] T070 [P] `agent/src/dmai_agent/persistence/`,`agent/src/dmai_agent/rag/`,`agent/` revisión **sin TinyDB** + **Qdrant URI** + **MongoDB URI**; sin almacenamiento JSON local; `motor`; `QDRANT_URI`,`QDRANT_API`,`MONGO_URI`,`MONGODB_DB`; sin romper `agent/tests/unit/test_mongo_store.py`,`agent/tests/integration/test_qdrant_collection.py`,`agent/tests/integration/test_hybrid_retriever.py`,`agent/tests/unit/test_admin_*`,`agent/tests/integration/test_admin_api.py`
- [X] T071 [P] `docs/CONFIGURACION_AGENTE.md` + `docs/manual` nota `docs/manual` requerido e indexado; knobs `RULES_RAG_*`; `do_sample=False`; **no secretos**
- [X] T072 `agent/` ejecutar `specs/006-rules-rag-subgraph/quickstart.md` `uv run pytest -q`; suite `agent/tests/unit/test_rules_rag_*` + `agent/tests/integration/test_rules_rag_subgraph_integration.py` + regresión `agent/tests/unit/test_prefilter.py`,`agent/tests/unit/test_langgraph_flow.py`,`agent/tests/unit/test_character_flow.py`,`agent/tests/unit/test_mongo_store.py`,`agent/tests/integration/test_hybrid_retriever.py`,`agent/tests/integration/test_qdrant_collection.py`,`agent/tests/integration/test_api_agent.py`,`agent/tests/unit/test_admin_*`,`agent/tests/integration/test_admin_api.py`,`agent/tests/unit/test_inference_gate.py`,`agent/tests/unit/test_workflow_concurrency.py`,`agent/tests/unit/test_llm_loader.py`,`agent/tests/unit/test_health_*`; **sin regresiones; sin red/secretos**
- [X] T073 `specs/006-rules-rag-subgraph/` Re-validar **Constitución v2.0.0** Principios I–V + Puertas de Calidad + Governance post-design (`plan.md`,`research.md`,`data-model.md`,`contracts/`,`quickstart.md`,`tasks.md`); confirmar **no violaciones**; gap `do_sample` resuelto T021; no cambiar `POST /agent/query`; `DecisionType+=temporary_unavailable`; no Ollama
- [X] T074 `agent/src/dmai_agent/` Limpieza/refactor; `uv run pytest -q` verde; código consistente; no commitear `.env`/secretos; sin alterar contratos silenciosamente; no ocultar acciones; no socavar monitorización/corrección/pausa; sin bucles infinitos

---

## Dependencies & Execution Order

### Phase Dependencies
- **Setup (Phase 1)**: sin dependencias; inicio inmediato. 
- **Foundational (Phase 2)**: depende de Setup; **BLOQUEA todas las *user stories***. 
- **US1 (P1, Phase 3)**, **US2 (P1, Phase 4)**, **US3 (P2, Phase 5)**, **US4 (P2, Phase 6)**: dependen de Foundational; **independientemente testables**; pueden paralelizarse si hay capacidad; integración sin romper otras. 
- **Polish (Phase 7)**: depende de todas las *stories* deseadas. 

### Story Completion Order
- Recomendado: **US1 → US2 → US4 → US3** (MVP US1; seguridad US2; fidelidad US4; multiturno US3), respetando `[P]`. La spec marca US1/US2 = P1, US3/US4 = P2. 

### Within Each User Story
Tests (si incluidas) escritos y **fallan** antes de implementar → modelos/contratos antes de servicios → servicios antes de cableado subgrafo → core antes de integración → *story* completa antes de siguiente prioridad. 

### Cross-Story Dependencies (no romper independencia)
- US1 produce `evidence_gate`/`generate_draft`/`respond`; **US2** añade `domain_filter`+`respond_insufficient`; **US4** añade `fidelity_verify` robusto+`regenerate_once`+FR-020 (puede construir sobre US1); **US3** añade historial/query rewriting isolation (sobre US1); ninguna rompe otra; `prefilter` legacy intacto. 

### Parallel Opportunities
- Phase 1 `[P]`. Phase 2 `[P]` dentro de cada subfase (contratos; inferencia; config; reutilización) salvo `subgraph` (necesita contratos). Story `[P]` tests y módulos distintos. Phase 7 `[P]`. 

---

## Parallel Examples per User Story

### User Story 1 (P1)
```bash
# tests en paralelo
Task: agent/tests/unit/test_rules_rag_subgraph.py
Task: agent/tests/unit/test_rules_rag_query_rewriting.py
Task: agent/tests/unit/test_rules_rag_retrieval.py
Task: agent/tests/unit/test_rules_rag_contracts.py
Task: agent/tests/integration/test_rules_rag_subgraph_integration.py
# módulos en paralelo (distintos archivos; contratos de Phase2 listos)
Task: agent/src/dmai_agent/graph/rules_rag/query_rewriting.py
Task: agent/src/dmai_agent/graph/rules_rag/retrieval.py
Task: agent/src/dmai_agent/graph/rules_rag/generation.py
Task: agent/src/dmai_agent/graph/rules_rag/fidelity.py
# luego: agent/src/dmai_agent/graph/rules_rag/subgraph.py
```

### User Story 2 (P1)
```bash
Task: agent/tests/unit/test_rules_rag_domain_filter.py
Task: agent/src/dmai_agent/graph/rules_rag/domain_filter.py
# luego cablear domain_filter + respond_out_of_domain + respond_insufficient en agent/src/dmai_agent/graph/rules_rag/subgraph.py
```

### User Story 3 (P2)
```bash
Task: agent/tests/unit/test_rules_rag_query_rewriting.py   # US3
Task: agent/tests/unit/test_mongo_store.py                 # US3 aislamiento
Task: agent/src/dmai_agent/graph/rules_rag/query_rewriting.py # historial
# luego agent/src/dmai_agent/graph/rules_rag/subgraph.py + agent/src/dmai_agent/persistence/mongo_store.py + verificar no-historial
```

### User Story 4 (P2)
```bash
Task: agent/tests/unit/test_rules_rag_fidelity.py
Task: agent/src/dmai_agent/graph/rules_rag/fidelity.py
# luego regenerate_once + respond_insufficient + FR-020 en agent/src/dmai_agent/graph/rules_rag/subgraph.py
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)
1. Complete Phase 1: Setup. 
2. Complete Phase 2: Foundational (**CRITICAL**). 
3. Complete Phase 3: **User Story 1**. 
4. **STOP and VALIDATE**: `uv run pytest -q agent/tests/unit/test_rules_rag_*`, `specs/006-rules-rag-subgraph/quickstart.md` US1; verificar Tool-First + fidelidad + <1800. 
5. Deploy/demo si listo. 

### Incremental Delivery
1. Setup + Foundational → base. 
2. **US1** → test independiente → demo (**MVP**). 
3. **US2** → test independiente → demo. 
4. **US4** → test independiente → demo. 
5. **US3** → test independiente → demo. 
6. Cada *story* añade valor sin romper previas. 

### Parallel Team Strategy
Setup + Foundational juntos; luego **A:US1, B:US2, C:US4, D:US3**; integrar sin romper `POST /agent/query` ni legacy. 

---

## Format Validation

- Toda tarea `- [ ] TNNN [P?] [Story?] descripción con ruta`. `[P]` solo si paralelizable. `[USn]` **obligatorio** en *user story phases*; **ausente** en Setup/Foundational/Polish. IDs `T001…T074` secuenciales. **Sin tareas sample.** 
- `data-model.md` campos con restricción (mín/máx, requerido/nulo, enum, validación) **citados** `data-model.md` `Entity.field` en ≥1 tarea; no restatement no-citado; sin contradicción con canónico. 
- Sin datos sensibles. Sin romper contratos. Sin TinyDB. Sin Ollama. `LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct`. `do_sample=False`. `DecisionType+=temporary_unavailable`. FR-001…FR-020 + SC-001…SC-006 cubiertos. 

## Notes
- `[P]` = archivos distintos, sin dependencias. `[Story]` mapea *story*. Cada *story* independiente. Verificar tests fallan antes. Commit por tarea/grupo. Checkpoints. Evitar tareas vagas, conflictos mismo archivo, dependencias cross-story que rompan independencia. 
- Constitución v2.0.0 + `research.md` + `plan.md` + `contracts/` + `data-model.md` + `quickstart.md` son la fuente; no hay `NEEDS CLARIFICATION`. 

---

## Phase 8: Convergence

- [X] T075 `agent/src/dmai_agent/graph/rules_rag/domain_filter.py` garantizar FR-002/US2: consultas no vacías genéricas/ajenas sin indicio de reglas ni lore de *El Gran Libro de las Cosas* se rechazan deterministamente con `accepted=false` + `reason_code="out_of_domain_general"` y mensaje FR-003, sin confundirlas con `no_data_cutoff` FR-017; preservar backstop de evidencia FR-010 y no bloquear consultas válidas sin keyword inicial (p. ej. *Karma*); `agent/tests/unit/test_rules_rag_domain_filter.py` (partial)
- [X] T076 `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py` ajustar `history_reference_required` para invocar `query_construction` con historial limpio solo ante referencia implícita/pronombre/dependencia del turno previo (FR-006/T054); no disparar únicamente por `len(words) <= 6`; cambio de tema FR-007 sigue usando original; `agent/tests/unit/test_rules_rag_query_rewriting.py` (partial)
- [X] T077 `agent/src/dmai_agent/graph/rules_rag/retrieval.py` + `agent/src/dmai_agent/graph/rules_rag/schemas.py` validar `EvidenceFragment.score` estricto `(0,1]` y `score >= threshold`, descartando `score<=0`, `score>1`, `NaN`, `inf`, `chunk_id` vacío, `text` vacío, *payload* inválido; `EvidenceBundle` mantiene `score` desc, dedup `chunk_id`, total ≤ `RULES_RAG_TOTAL_K`; `data-model.md` `EvidenceFragment.score`/`EvidenceBundle.*`; `agent/tests/unit/test_rules_rag_retrieval.py` (partial)
- [X] T078 `agent/src/dmai_agent/graph/rules_rag/subgraph.py` emitir `RulesRAGResult` (`extra="forbid"`) validado con todos los campos `data-model.md` `RulesRAGResult.*` en `respond_*`, `respond_insufficient`, `respond_unavailable` y `RulesRAGSubgraph.ainvoke`; preservar `DecisionType`/`POST /agent/query`; `agent/tests/unit/test_rules_rag_contracts.py`+`agent/tests/unit/test_rules_rag_subgraph.py` (partial)
- [X] T079 `agent/src/dmai_agent/graph/rules_rag/subgraph.py` medir `queue_wait_ms` real alrededor de `InferenceGate.slot()` y `generation_ms` de inferencia por etapa; no hardcodear `queue_wait_ms=0.0` ni `generation_ms=latency_ms`; mantener `latency_ms` total; `event=rules_rag` sin secretos; `agent/tests/unit/test_rules_rag_subgraph.py` (partial)
- [X] T080 `agent/src/dmai_agent/graph/rules_rag/state.py` + `agent/src/dmai_agent/graph/rules_rag/subgraph.py` validar `RulesRAGState.query` `strip 1..4000`, `RulesRAGState.session_key` `SESSION_KEY_PATTERN`, historial `CleanTurn` proyectado sin `sources`/fragmentos y truncado/`strip`; entrada inválida no filtra excepciones internas; `agent/src/dmai_agent/persistence/schemas.py`; `data-model.md` `RulesRAGState.query`/`RulesRAGState.session_key`/`CleanTurn.*`; `agent/tests/unit/test_rules_rag_subgraph.py` (partial)

---

## Phase 9: Convergence

- [X] T081 `agent/src/dmai_agent/config.py` corregir *fallback* `RULES_RAG_SCORE_THRESHOLD`: `RULES_RAG_SCORE_THRESHOLD=0.48` por defecto; si `RULES_RAG_SCORE_THRESHOLD` no está definido o está vacío, usar `RAG_SCORE_THRESHOLD`; `RULES_RAG_SCORE_THRESHOLD` explícito tiene prioridad; mantener rango `0..1`, `effective_rules_rag_score_threshold`, fallback final `0.48`, sin romper legacy `rag_score_threshold`; añadir pruebas unitarias (T025; plan Conflictos #2; `data-model.md` §10) (partial)
- [X] T082 `agent/src/dmai_agent/llm/ollama_client.py` + `agent/src/dmai_agent/api/app.py` + `agent/src/dmai_agent/graph/rules_rag/` garantizar inferencia **determinista** para `rules_rag` (FR-018; `do_sample=False`/equivalente Ollama `temperature=0.0`, sin muestreo; pasos `query_construction`, `generate_draft`, `regenerate_once`, `fidelity_verify` y `InferenceGate`; no depender de `OLLAMA_TEMPERATURE` general; conservar `LLMClient` y configuración obligatoria `.env` sin *hardcodes* de conexión/modelo; prueba de determinismo; adaptar a Constitución v3.0.0/Ollama sin romper T021/T066/T073) (partial)
- [X] T083 `agent/src/dmai_agent/graph/rules_rag/schemas.py` + `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py` endurecer `AutonomousQuerySet` (`extra="forbid"`, 1..2 consultas, `strip`, no vacías, autocontenidas, sin pronombres colgantes ni elipsis no resuelta, sin fragmentos del manual/`sources`, sin otros turnos/sesiones, `max_length`; salida inválida → fallback `[original_query_cleaned]` FR-008 o FR-020 según inferencia; pruebas en `agent/tests/unit/test_rules_rag_contracts.py` + `agent/tests/unit/test_rules_rag_query_rewriting.py`) (T011; FR-005/FR-008; `data-model.md` §4) (partial)

---

## Phase 10: Convergence

- [X] T084 `agent/src/dmai_agent/config.py` preserve threshold precedence `RULES_RAG_SCORE_THRESHOLD` > `RAG_SCORE_THRESHOLD` > `0.48`: `RULES_RAG_SCORE_THRESHOLD=0.48` effective default; `RULES_RAG_SCORE_THRESHOLD` explicitly undefined/empty uses `RAG_SCORE_THRESHOLD`; do not let legacy `rag_score_threshold=0.015` shadow rules_rag default when `RAG_SCORE_THRESHOLD` is not explicitly set; explicitly empty `RAG_SCORE_THRESHOLD` falls back to `0.48`; keep range `0..1`, legacy `rag_score_threshold` unchanged, and add unset/empty/explicit tests per T081/FR-009/plan Conflictos #2 (partial)

---

## Phase 11: Reconciliación v4.0.0 — Reducción de Latencia (~8k), Tono Natural y Formato Determinista de Hechizos

- [X] T085 Optimizar `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py` y `subgraph.py` para omitir la llamada LLM de reescritura cuando la consulta es autocontenida sin referencias implícitas, reduciendo latencia en modelos locales (~8k) (FR-021)
- [X] T086 [P] Actualizar `agent/src/dmai_agent/graph/rules_rag/prompts.py` y `generation.py` para permitir tono natural, cercano y colaborativo en español con temperatura baja controlada (`> 0.0`) y explicación explícita de qué consta y qué falta en la evidencia (FR-018)
- [X] T087 [P] Integrar el formateador Markdown determinista para **1 único hechizo** vs. **lista/tabla resumida** en `agent/src/dmai_agent/graph/rules_rag/generation.py` (y pruebas unitarias en `agent/tests/unit/test_rules_rag_subgraph.py`) (FR-021)

---

## Phase 12: Control Dinámico de Inferencia y Reconciliación de `DeterministicLLMClient` (`rol-qwen3:latest`, `num_ctx = 8192`)

- [X] T088 Reconciliar `DeterministicLLMClient` en `agent/src/dmai_agent/llm/ollama_client.py` y su uso en `agent/src/dmai_agent/graph/rules_rag/subgraph.py` para respetar `temperature`, `think` y `options` explícitos por llamada (aplicando `temperature=0.0` solo cuando `temperature is None`)
- [X] T089 Aplicar perfiles de inferencia por etapa en `rules_rag` (`query_construction`, `fidelity_verify`, `regenerate_once` con `temperature=0.0`, `think=False` y `num_predict` acotado opcional; `generate_draft` con perfil conversacional `temperature > 0.0`, `think` por perfil/`OLLAMA_THINK` y `options` opcionales sin variar `num_ctx` constantemente) en `agent/src/dmai_agent/graph/rules_rag/`
- [X] T090 Añadir pruebas unitarias en `agent/tests/unit/test_rules_rag_subgraph.py` y `agent/tests/unit/test_ollama_client.py` verificando que `generate_draft` conserva su temperatura conversacional a través de `DeterministicLLMClient` mientras los pasos de control usan `temperature=0.0` y `think=False`

