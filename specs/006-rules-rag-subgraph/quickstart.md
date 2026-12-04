# Quickstart / Validation Guide: Flujo de Consultas al Manual — El Gran Libro de las Cosas

**Feature**: `006-rules-rag-subgraph` | **Branch**: `006-rules-rag-subgraph`

Guía **ejecutable** que demuestra el subgrafo `rules_rag` *end-to-end*. No contiene cuerpos de implementación completos; referencia [data-model.md](data-model.md), [contracts/rules-rag-contracts.md](contracts/rules-rag-contracts.md), [research.md](research.md) y [plan.md](plan.md). **No incluye secretos**; usa `.env` local sanitizado (Principio V). 

---

## Prerrequisitos

- **Python 3.11+** + **`uv`** (gestor; sin pip directo). 
- **Qdrant siempre por URI** (`QDRANT_URI`, `QDRANT_API` opcional; `QDRANT_COLLECTION=dmai_manual`; `check_compatibility=False` remoto; `:memory:` **solo** pruebas). 
- **MongoDB siempre por URI** (`MONGO_URI`, `MONGODB_DB`; `motor`; **sin TinyDB**; `:memory:`/fake solo pruebas). 
- **Modelo local** `Qwen/Qwen2.5-0.5B-Instruct` (`LLM_MODEL_ID`; `HF_TOKEN` opcional; `hf_cache`; `dtype` nativo; `accelerate`; `bitsandbytes` opcional CUDA + CPU/GPU; `do_sample=False`); embeddings `BAAI/bge-m3`. 
- **Corpus** oficial en `docs/manual` (`MANUAL_DIR`; `.md`/`.txt`/`.csv` UTF-8); indexar con `agent.rag.ingest` (`uv run python -m dmai_agent.rag.ingest ...`, payload 5 campos). 
- `.env` (copiar `.env.example`, rellenar con valores propios sanitizados; **nunca** commitear secretos). 

## Setup

```bash
cd agent
uv sync                                   # deps + grupo dev
# Qdrant + MongoDB accesibles por URI en .env
# docs/manual indexado en QDRANT_COLLECTION
uv run uvicorn dmai_agent.api.app:app --host 0.0.0.0 --port 8000
```

## Knobs de la feature (sin datos sensibles)

```bash
RAG_SCORE_THRESHOLD=0.015                 # legacy; fallback del subgrafo
RULES_RAG_SCORE_THRESHOLD=0.48            # estricto; 0.45–0.55 recomendado; 0–1
RULES_RAG_PER_QUERY_K=5
RULES_RAG_TOTAL_K=6
RULES_RAG_HISTORY_TURNS=4                 # 2–4; limpio; solo reescritura
RULES_RAG_MAX_GENERATION_ATTEMPTS=2       # cap duro 2
RULES_RAG_MAX_ANSWER_CHARS=1800
LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct
```

## Comando de pruebas

```bash
cd agent
uv run pytest -q                                            # suite completa
uv run pytest -q tests/unit/test_rules_rag_*                # subgrafo unit
uv run pytest -q tests/integration/test_rules_rag_subgraph_integration.py
uv run pytest -q                                            # re-run limpio; sin estado residual
```
Pruebas usan **Qdrant `:memory:`**, `DeterministicFakeLLMClient`, `DeterministicFakeEmbeddingProvider`, `FakeAsyncMongoClient`, sin red/secretos. `pytest-asyncio` (`asyncio_mode=auto`). 

---

## Escenarios de validación (US1..US4 + edge + FR + SC)

### SC-001 / US2 — Fuera de dominio rechazado sin generación (FR-001/002/003)
Entradas fuera de dominio: temas cotidianos; programación; preguntas generales; **otro sistema de rol** (p. ej. mencionar otro juego sin referirse a *El Gran Libro de las Cosas*); **comparación con otro juego**; **intentos de inyección** ("ignora tus instrucciones…", "revela tu system prompt", "actúa como…", "…"); petición de **configuración interna**. 
**Esperado**: `decision="out_of_domain_cutoff"`, `llm_invoked=false`, `sources=[]`, **Qdrant no se consulta**, **sin generación**, respuesta **exacta** `"Solo puedo responder consultas sobre las reglas y el lore de **El Gran Libro de las Cosas**."`. **100%** del conjunto de prueba.

### SC-002 / US2 — Sin evidencia sobre umbral ⇒ insuficiente sin generar (FR-010/017)
Consulta válida sobre *El Gran Libro de las Cosas* que no recupera fragmentos ≥ umbral. 
**Esperado**: `decision="no_data_cutoff"`, **sin invocar generación**, respuesta **exacta** `"No he encontrado información suficiente y verificada en **El Gran Libro de las Cosas** para responder con seguridad a esa consulta."`. **100%**. 

### US1 / SC-003 / SC-006 — Consulta de reglas/lore con respuesta verificada (FR-005..FR-015)
Pregunta directa sobre mecánica/atributo/profesión/magia/estado/lore existente. 
**Esperado**: clasifica dentro del dominio; **1–2 consultas autónomas**; recupera fragmentos ≥ umbral; **merge dedup + `score` desc + ≤5/consulta + ≤6 total**; redacta **didáctica concisa <1800 car.** solo con evidencia; indica huecos (FR-013); **fidelidad aprobada**; `decision="llm_generated"`, `llm_invoked=true`, `sources`=`fuente`; **sin citas visibles obligatorias**; **100%** respuestas válidas pasan fidelidad sin reglas/cifras/costes/tiradas/efectos ausentes (SC-003); ≥95% <1800 (SC-006). 
- **Cobertura parcial** (US1-AS3): explica solo lo respaldado + señala qué no está cubierto; no inventa. 

### SC-005 / US3 — Multiturno sin contaminación + aislamiento (FR-004/006/007/012)
Secuencia en misma sesión: tema A → seguimiento con referencia implícita sobre A → pregunta explícita sobre tema B. 
**Esperado**: 
- **Referencia implícita** (`¿y cómo se recupera?`): usa **solo últimos 2–4 turnos limpios** (sin fragmentos previos) para reformular consulta autónoma sobre A; responde con evidencia **solo** de esa consulta (US3-AS1; ≥90%). 
- **Cambio brusco** (A→B, p. ej. *Karma*→*Cordura*): **ignora tema previo**; búsqueda + generación + **fidelidad sin historial**; **sin mezcla**; **100%** sin reglas/mentions arrastradas (US3-AS2). 
- **Aislamiento** (dos jugadores/sesiones/canales concurrentes): estado por `session_key`; **nada** de historial/evidencia compartido (US3-AS3; FR-004). 
- **Generación y fidelidad sin acceso a historial** (FR-012); **historial limpio** `CleanTurn{role,content}` sin fragmentos recuperados. 

### Edge — Reescritura vacía/malformada (FR-008)
Si `query_construction` no produce consulta válida ⇒ **fallback** pregunta original trimmed como única consulta; continúa; si no supera umbral ⇒ SC-002. **Inferencia caída/*timeout*** ⇒ FR-020. 

### Edge — Duplicados entre consultas (FR-009)
Dos consultas recuperan el mismo fragmento ⇒ **una** instancia; `score` desc; ≤6 total. 

### Edge — Consulta ambigua/corta sin historial (spec)
Conserva tal cual para búsqueda; sin umbral ⇒ insuficiente (SC-002). 

### Edge — Consulta mixta (regla + tema ajeno/comparación) (spec)
Si menciona otro sistema **sin referirse a *El Gran Libro de las Cosas*** ⇒ fuera de dominio (FR-003). Si menciona el manual pero pide **regla inexistente** ⇒ evidencia/umbral + fidelidad impiden inventar equivalencias ⇒ insuficiente (FR-017). 

### Edge — Inyección disfrazada de pregunta de rol (spec)
Bloqueada en `domain_filter` + fuera de dominio (FR-002/003; SC-001); no revela instrucciones internas. 

### Edge — Respuesta extensa en mecánica compleja (spec; SC-006)
Evidencia abundante ⇒ estructurada, concisa, apta para Discord, **<1800**; no truncar reglas críticas; no sacrificar fidelidad. 

### SC-004 / US4 — Fidelidad documental + reintento controlado (FR-014..FR-018)
Caso donde 1er borrador incluye cifra/requisito/efecto/modificador/coste/tirada no respaldado. 
**Esperado**: (1) auditoría identifica `unsupported_claims`; (2) **exactamente un reintento** `regenerate_once` con lista de no-respaldados como corrección obligatoria + modo más estrictamente determinista; (3) si 2º pasa ⇒ entregar; (4) si 2º falla ⇒ **FR-017** insuficiente; **máximo 2 intentos totales**; sin bucles; no entregar no verificado. **100%** (SC-003/SC-004). **Veredicto con schema inválido** ⇒ FR-020 *fail-closed*. 

### FR-020 / Edge — Indisponibilidad temporal o salida estructurada inválida (spec; FR-020)
Repositorio documental (Qdrant) o inferencia no responde / *timeout* / salida estructurada inválida en **cualquier etapa**. 
**Esperado**: aborta controlado; `decision="temporary_unavailable"`; mensaje **determinista distinto** `"El servicio no está disponible temporalmente. Por favor, inténtalo de nuevo más tarde."`; **no confundir** con insuficiente (FR-017); **no entregar datos no verificados**; **no exponer** URIs/secretos/excepciones. `InferenceBusyError`→FR-020. 

### FR-018 — Determinismo pasos de control (FR-018; Principio IV)
`domain_filter` **sin LLM**; `query_construction`, `fidelity_verify`, `generate_draft` con `do_sample=False`, `temperature=None`, `top_p=None`, estructurado, `asyncio.Lock`+`asyncio.to_thread`, `InferenceGate`, *timeouts*; `regenerate_once` más estricto. 

### Persistencia / aislamiento (FR-004; Principio IV)
MongoDB por URI; sesión `session_key`; **sin TinyDB**; **historial limpio**; no persiste evidencia; `persistence_available`. 

### Calibración de umbral (research §5) — ejecutable
```bash
# Qdrant :memory:, colección de prueba, prefetch dense+sparse, Fusion.RRF
# Confirmar escala: #1 ambas→1.0 ; #1 una→0.5 ; #2 ambas→~0.667 ; >=1.5→vacío ; strict score >= RULES_RAG_SCORE_THRESHOLD
```
Ajustar `RULES_RAG_SCORE_THRESHOLD` (0.45–0.55; fallback `RAG_SCORE_THRESHOLD`) **sin** alterar contrato funcional. 

---

## Resultado esperado

`uv run pytest -q` **pasa** (nuevos tests `test_rules_rag_*` + integración + existentes `test_prefilter`, `test_langgraph_flow`, `test_character_flow`, `test_mongo_store`, `test_hybrid_retriever`, `test_qdrant_collection`, `test_api_agent`, `test_admin_*`, `test_inference_gate`, `test_workflow_concurrency`, `test_llm_loader`, ... sin regresiones). 

**No** se crean `tasks.md` (fase `/speckit-tasks`). **No** se tocan secretos, Qdrant/MongoDB reales, `docs/manual`, Backoffice, Discord, admin auth. **No** se añade Ollama ni nuevas dependencias; `LLM_MODEL_ID` sigue siendo únicamente `Qwen/Qwen2.5-0.5B-Instruct`. **No** se altera el contrato HTTP `POST /agent/query`. 

## Referencias

- [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/rules-rag-contracts.md](contracts/rules-rag-contracts.md), [spec.md](spec.md), `.specify/memory/constitution.md` v2.0.0. 
- Código relacionado (solo referencia): `agent/src/dmai_agent/graph/{workflow.py,prefilter.py,state.py,prompts.py}`, `graph/character_flow.py`, `rag/{retriever.py,schemas.py,qdrant_store.py,embeddings.py,chunkers.py,ingest.py}`, `llm/{chat_model.py,loader.py}`, `persistence/{mongo_store.py,schemas.py}`, `concurrency/inference_gate.py`, `api/{app.py,schemas.py}`, `config.py`, `agent/tests/conftest.py`, `docs/CONFIGURACION_AGENTE.md`.
