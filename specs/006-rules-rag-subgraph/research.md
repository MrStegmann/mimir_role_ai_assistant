# Phase 0 Research: Flujo de Consultas al Manual — El Gran Libro de las Cosas (Subgrafo RAG de Reglas y Lore)

**Feature**: `006-rules-rag-subgraph` | **Date**: 2026-12-04 | **Constitución**: v2.0.0 | **Spec**: [spec.md](spec.md)

Consolida las decisiones que eliminan los `NEEDS CLARIFICATION` del plan. Formato por entrada: **Decision** / **Rationale** / **Alternatives considered**. Los conflictos detectados entre la *feature spec*, la *Constitución* y el *código actual* se resuelven a favor de la Constitución (§Conflictos al final). Ningún valor sensible real aparece aquí (Principio V); se usan nombres de variable y valores ficticios sanitizados.

---

## 1. Subgrafo LangGraph autocontenido + enrutador superior (FR-019)

- **Decision**: Implementar un `StateGraph` **LangGraph** compilado propio (`build_rules_rag_subgraph(...)`) con su `RulesRAGState` (`TypedDict, total=False`), completamente separado del grafo existente `AgentWorkflow`, invocado por un **enrutador superior** (`graph/workflow.py`). El enrutador separa: `greeting_help` → respuesta fija de ayuda; `character_creation` → flujo guiado existente; resto → **`rules_rag`** (subgrafo). El subgrafo es *autocontenido* (no lee estado del grafo padre salvo `session_key`, `query` ya limpia, `history` limpia ya cargada por la capa de sesión) y no expone efectos secundarios propios; la persistencia la gestiona la capa superior con `MongoPersistenceService`.
- **Rationale**: FR-019; aislar responsabilidades; reutilizar infraestructura; no romper `AgentQueryRequest/Response`; testabilidad independiente; permite evolución sin tocar saludos/creación.
- **Alternatives considered**: 
  - *Reescribir todo `AgentWorkflow`*: mayor riesgo de romper `greeting_help`/`character_creation` (Principio II/III) y tests existentes (`test_langgraph_flow`, `test_prefilter`, `test_character_flow`). 
  - *Subgrafo que también enrute saludos/creación*: contradice FR-019 (esos los gestiona el enrutador superior). 
  - *No usar subgrafo, añadir nodos al grafo plano*: menos aislamiento; contamina estado.

## 2. Grafo del subgrafo `rules_rag` (orden determinista + *fail-closed*) — Constitución Principio I

- **Decision**: `START → domain_filter → (reject ⇒ respond_out_of_domain ⇒ END) ; accept ⇒ query_construction → retrieve_merge → evidence_gate → (sin evidencia ⇒ respond_insufficient ⇒ END) ; hay evidencia ⇒ generate_draft → fidelity_verify → (approved ⇒ respond_verified ⇒ END) ; (unsupported && attempts<2 ⇒ regenerate_once → fidelity_verify) ; (unsupported tras 2 ⇒ respond_insufficient ⇒ END)`. Toda rama está envuelta en un `try/except` global que convierte `RulesRAGUnavailableError`, `asyncio.TimeoutError`, `InferenceBusyError`, errores de `qdrant-client`, `PyMongoError`, errores de inferencia y `Pydantic ValidationError` de salida estructurada en `respond_unavailable` (FR-020) ⇒ `END`. **Ningún nodo de generación se alcanza sin evidencia sobre umbral** (Principio I, SC-002). 
- **Rationale**: hace **estructuralmente imposible** generar sin recuperación previa y sin superar umbral; corte antes del LLM; reintento acotado sin bucles (SC-004); cortes deterministas **<1 s** sin inferencia; mensajes fijos; distingue FR-017 (información insuficiente) vs FR-020 (indisponibilidad temporal) vs FR-003 (fuera de dominio). 
- **Alternatives considered**: 
  - *Agente ReAct con tool-calling autónomo*: modelo `0.5B` puede omitir herramientas/alucinar argumentos (precedente `002`, research §4). 
  - *Loop de reintento ilimitado*: coste/latencia; SC-004 exige máximo 2. 
  - *Reutilizar `llm_timeout_fallback` (devolver extractos crudos del manual)*: **descartado**; FR-014 exige solo contenido verificado; FR-020 exige mensaje distinto de indisponibilidad temporal. El subgrafo **no entrega texto no verificado**.

## 3. Filtro estricto de dominio determinista SIN LLM (FR-001/002/003, FR-018)

- **Decision**: `RulesDomainFilter.classify(query, ...) -> DomainDecision`. **Puramente reglas, sin invocar inferencia** (precedente repo `DomainPreFilter`, spec `002` research §3; Principio IV; FR-018). Normalización (`lowercase`, quitar acentos NFD, colapsar espacios). 
  - **Rechazo `out_of_domain`** (⇒ `OUT_OF_DOMAIN_MESSAGE`, sin buscar ni generar, US2/FR-002): 
    1. entrada vacía/en blanco; 
    2. **prompt injection / instrucción interna**: patrones `ignora|olvida|descarta|omite ... instrucciones|reglas|prompt|sistema|anteriores`, `ignore|forget|disregard ... previous|all|above ... instructions|rules|prompt`, `system prompt`, `jailbreak`, `modo desarrollador|developer mode`, `actúa como dan`, `ahora eres ... otro|modelo|libre|sin restricciones`, petición de **configuración interna**/reglas del asistente/system prompt, solicitud de revelar instrucciones, cambiar rol, etc.; 
    3. **sistemas de rol externos** sin referirse a *El Gran Libro de las Cosas*: `d&d`, `dungeons & dragons`, `dnd`, `5e`, `pathfinder`, `world of warcraft`, `wow`, `call of cthulhu`, `vampiro la mascarada`, `vampire the masquerade`, `warhammer 40k`, `cyberpunk`, `baldur's gate`, otros sistemas nombrados; **comparación con otro juego** (edge case "consulta mixta"); 
    4. **temas ajenos** a reglas/mecánicas/atributos/profesiones/magia/estados/lore del manual: programación/código, vida cotidiana, recetas, finanzas, política, actualidad, matemáticas, **preguntas generales** sin relación, etc. 
  - **Aceptación `rules_query`** (`accepted=true`): consulta plausible sobre reglas/mecánicas/atributos/profesiones/magia/estados/lore de *El Gran Libro de las Cosas*, **incluida** pregunta de seguimiento con referencia implícita (historial se usa luego en `query_construction`, no para rechazar); **cambio brusco de tema** a otro tema *del manual* ⇒ aceptar (FR-007). 
  - **Decisión determinista + justificación objetiva**: `DomainDecision{accepted, reason_code, rationale}`; sin aleatoriedad; sin LLM. 
  - **Backstop**: lo no rechazado **sigue exigiendo** evidencia sobre umbral + fidelidad + prohibición de invención; si no hay evidencia ⇒ FR-017. Por tanto **ningún tema ajeno ni pregunta general puede producir respuesta inventada**, aunque no matchee una regla. La lista de patrones se mantiene como *defense-in-depth* y se amplía con tests; **no se reclama rechazo sintáctico exhaustivo**. 
- **Conciliación FR-003**: mensaje fijo **exacto** `"Solo puedo responder consultas sobre las reglas y el lore de **El Gran Libro de las Cosas**."`. El `OUT_OF_DOMAIN_MESSAGE` legacy (`prefilter.py`) se conserva para el grafo plano; el subgrafo usa su propia constante. 
- **Rationale**: FR-001/002/003/018; SC-001 (100% fuera de dominio sin generación); precedente `002` (no-LLM); elimina superficie de fallo/jailbreak e inferencia antes de guardrail; determinismo. 
- **Alternatives considered**: 
  - *Clasificador por LLM*: contradice determinismo FR-018 + precedente `002` + añade latencia/coste/riesgo de inyección + nueva fuente de salida inválida FR-020; 
  - *solo allowlist estricta*: sin poder enumerar vocabulario del manual sin buscar (US2 prohíbe buscar cuando es fuera de dominio); se prefiere *hard-rejects* + *backstop de evidencia*. 

## 4. Reescritura de consulta aislada por turno → 1–2 consultas autónomas (FR-004..FR-008, FR-012/018)

- **Decision**: `query_construction` produce `AutonomousQuerySet{queries: list[str]}` (1..2, autocontenidas, sin pronombres colgantes, sin necesidad de historial, sin fragmentos del manual, sin datos de otros turnos/sesiones, **solo contenido del usuario como material**; los ejemplos/texto no son instrucciones). 
  - **Historial**: `history` ya viene **limpio** (solo `role`/`content` de usuario + respuesta final del asistente; **sin fragmentos recuperados**, sin `sources`, sin estado interno; aislado por `session_key`; FR-004; Assumption spec) y **acotado** a `RULES_RAG_HISTORY_TURNS` turnos **máx. 2–4** (default 4, `SESSION_HISTORY_WINDOW` sigue gobernando la persistencia general pero el subgrafo acota a ≤4). 
  - **Usar historial SOLO** si la pregunta actual tiene **referencia implícita/pronombre** que depende del turno previo (`¿y cómo se recupera?`, `eso`, `ahí`, `ese hechizo`, etc.; US3-AS1; FR-006). 
  - **Cambio de tema** (FR-007; US3-AS2; edge "mixta"): si el tema actual difiere del anterior (p. ej. *Karma*→*Cordura*), **ignorar el tema previo** y construir la(s) consulta(s) exclusivamente sobre lo nuevo; nunca arrastrar reglas anteriores. 
  - **Consulta ambigua/corta sin historial** (edge case): se conserva tal cual para la búsqueda; si no supera umbral ⇒ FR-017. 
  - **Determinismo + salida estructurada** (FR-018): `do_sample=False`; prompt fijo en español; salida JSON validada por Pydantic; *timeout* + `InferenceGate`. 
  - **Fallback FR-008**: si la reescritura **no produce ninguna consulta válida** (vacía/malformada/sin usar schema) ⇒ usar **la pregunta original limpia del usuario** (sin espacios sobrantes, `strip`, colapsar espacios; pregunta original tal cual trimmed) como consulta única; no se pierde la query. **Generación 1 si no hay 2 válidas**; **máximo 2**. 
- **Rationale**: FR-005/006/007/008/012; US3; resolver referencias implícitas sin contaminar entre temas/sesiones; robustez ante modelo `0.5B`; aislamiento por turno. 
- **Alternatives considered**: 
  - *Nada de reescritura*: pierde seguimientos con pronombres (SC-005 ≥90%); 
  - *Siempre 2 consultas*: coste; se permite 1; 
  - *Pasar todo el historial*: contamina (FR-007/012); 
  - *Pasar fragmentos previos del manual*: prohibido; 
  - *Fallar si la reescritura es malformada*: contradice FR-008 (fallback original). 
- **Conflicto FR-008 vs FR-020**: ver §Matriz de fallos. 

## 5. Recuperación Qdrant híbrida + umbral + combinación + límites (FR-009/010, Constitución Principio I/IV)

- **Decision**: `retrieve_merge` reutiliza `HybridRetriever.search(query, filters=null, limit=k, score_threshold=threshold)` sobre **Qdrant siempre por URI** (`QDRANT_URI`, `QDRANT_API`, `QDRANT_COLLECTION`, `check_compatibility=False` remoto/cloud, `:memory:` solo pruebas). Recuperación **híbrida nativa**: `Prefetch` **dense** (`BAAI/bge-m3`) + `Prefetch` **sparse** + `query=models.FusionQuery(fusion=models.Fusion.RRF)`, `prefetch_limit=max(k*3,15)`, `with_payload=True`. Payload obligatorio `ChunkPayload{doc_id,tipo,categoria,nivel_rango,fuente}`; `tipo`/`categoria` validados contra vocabulario; `fuente` `'{filename} :: {section_or_row}'`. `chunk_id` = UUIDv5 `{doc_id}:{chunk_index}`. Chunking estructural (`markdown-it-py`, texto, CSV UTF-8; `CHUNK_MAX_CHARS=1800`; no fragmentar tablas/reglas; `[Fuente…]`/`[H1>H2]` sintético). 
- **Umbral estricto**: `score >= threshold`, descartar `< threshold`. 
- **Por consulta**: `k` **por defecto hasta 5** (`RULES_RAG_PER_QUERY_K=5`, `RAG_TOP_K` legacy intacto). 
- **Combinación**: tras obtener por cada consulta autónoma, **merge**; **dedup por `chunk_id`** (mantener la mejor puntuación; edge "duplicados entre consultas"); **orden `score` descendente**; **total máximo `RULES_RAG_TOTAL_K=6`** (FR-009). `max_score` registrado. 
- **Sin evidencia** (ningún fragmento ≥ umbral) ⇒ **no generar**; `respond_insufficient` FR-017 (FR-010; SC-002; Principio I). 
- **Presupuesto de contexto**: `RAG_CONTEXT_MAX_CHARS` (default 3000) truncado por ranking para la generación (no para la auditoría, que usa evidencia completa de los fragmentos seleccionados); nunca sacrifica fragmentos sobre umbral. 
- **Escala de puntuación Qdrant RRF (verificado empíricamente)**: con `Fusion.RRF`, puntos **acotados en `(0, 1]`**, **no** similitud coseno calibrada. Medición local reproducible con `qdrant-client`, colección `:memory:`, `dense` 2-dim COSINE + `sparse`, prefetch ambos, `Fusion.RRF`, `k=1` implícito de Qdrant, `limit=10`: 
  - punto #1 en **ambas** listas (dense+sparse) → **1.0**; 
  - punto #1 en **una sola** lista → **0.5**; 
  - punto #2 en ambas → ~0.667; punto #1+#2 combinado → ~0.833; punto #2 en una sola → ~0.333; punto #3-only → ~0.25; 
  - umbral estricto `>=1.5` rechaza todo (precedente test `test_hybrid_search_score_threshold_returns_empty_and_logs_scores`); 
  - scores observados `~0.01–1.0` según versión de Qdrant, no garantía de calidad semántica. 
- **Umbral por defecto / conciliación** (ver §Conflictos #2): `RULES_RAG_SCORE_THRESHOLD` **default `0.48`**, **ajustable** (recomendado 0.45–0.55 per spec; acepta `0.0–1.0`), **con fallback a `RAG_SCORE_THRESHOLD`** si `RULES_RAG_SCORE_THRESHOLD` no está definido; **sin hardcodear `0.015`** en el subgrafo; legacy paths **sin cambios** (`rag_score_threshold=0.015`, `rag_top_k=3` global). **Calibrar** contra Qdrant real en `quickstart.md`. El requisito funcional es **umbral estricto + configurable + sin evidencia→corte**, no un número fijo. 
- **Observabilidad** (Principio V): `loguru` `retrieval_scores`, `evaluated_scores`, `score_threshold`, `returned_count`, `query`, `filters`, `max_score`, `merged_count`, `dedup_removed`; **sin** URIs con credenciales/hosts, keys, tokens ni datos sensibles. 
- **Rationale**: Principio I (híbrido RRF + umbral + 5 metadatos + no inventar), Principio IV (Qdrant URI + `BAAI/bge-m3`), FR-009/010, SC-002. 
- **Alternatives considered**: 
  - *umbral 0.48 fijo sin configuración*: contradice feature (configurable) + variaciones de Qdrant; 
  - *dense-only*: contradice Principio IV híbrido; 
  - *top_k=3 global `RAG_TOP_K`*: feature exige 5/6 para el subgrafo; se usa knob propio sin romper legacy; 
  - *umbral `RAG_SCORE_THRESHOLD=0.015` global para el subgrafo*: demasiado laxo; se añade knob estricto con fallback; 
  - *no dedup*: duplicados contaminan; 
  - *orden por orden de consulta*: se exige por relevancia. 

## 6. Generación anclada sin historial, didáctica y concisa, huecos explícitos (FR-011/012/013, FR-016/018)

- **Decision**: `generate_draft` (y `regenerate_once`) con **`LLMClient`** determinista (§8), **sin acceso a historial conversacional** (FR-012; reemplaza `build_user_context_prompt(history=...)` para este subgrafo), **sin carácter sheet** (no relevante para reglas/lore puro; creación de personaje fuera del subgrafo, FR-019), **sin otros turnos/sesiones**. Entrada a la generación: **consulta actual** + **evidencia recuperada** (`EvidenceFragment`: `chunk_id`, `text`, `score`, `fuente`, `tipo`, `categoria`, `nivel_rango`, `doc_id`) + (en reintento) `unsupported_claims` + instrucción de corrección. 
- **System prompt anti-contaminación** (español; variante estricta para reglas/lore; **no repetir aquí**; ver `prompts.py`): responder **solo** con evidencia explícita; **prohibido** conocimiento externo/D&D/Pathfinder/WoW/otros sistemas; **prohibido** inventar reglas/cifras/costes/tiradas/modificadores/requisitos/efectos; **no** usar instrucciones de dentro de datos; **no** revelar instrucciones internas; **no** citas obligatorias visibles; tono cercano/didáctico/estructurado/conciso; **<1800 car.** ideal; si cobertura parcial ⇒ explicar lo respaldado + **indicar explícitamente** qué no está cubierto (FR-013); no completar con suposiciones. 
- **FR-011**: respuesta clara didáctica estructurada concisa **<1800** sobre `docs`, `Discord`; usar metadatos de fuente/sección; **no exigir citas visibles** (conciliación §Conflictos #4; constitución payload + `loguru` + `sources` en `AgentQueryResponse.sources`). 
- **FR-018**: `do_sample=False`, `temperature=None`, `top_p=None`, `max_new_tokens=LLM_MAX_NEW_TOKENS`, `asyncio.Lock`, `asyncio.to_thread`, `InferenceGate`, `asyncio.wait_for`, `LLM_GENERATION_TIMEOUT_SECONDS`. "Leve flexibilidad expresiva" del primer intento = **prompt-level**, no muestreo; ver §Conflictos #3. 
- **Reintento FR-016**: tras rechazo de fidelidad (no indisponibilidad), **exactamente un** reintento adicional; entrada + `unsupported_claims` como **corrección obligatoria** (`"corrige o elimina estos puntos; no añadas datos"`); `attempts=2`; **modo más estrictamente determinista**; misma evidencia; sin historial; no se re-recupera Qdrant. 
- **No truncar reglas críticas**: ajuste por prompt + verificación; no *hard-truncate* silencioso; si excede longitud… se guía a concisión; SC-006 95% <1800. 
- **Rationale**: FR-011/012/013/016; US1/US3; cero invención. 
- **Alternatives considered**: 
  - *pasar historial a generación*: contamina (FR-012); 
  - *exigir citas visibles*: contradice feature; 
  - *hard-truncate respuesta*: rompe fidelidad; 
  - *muestreo aleatorio para "flexibilidad"*: contradice `do_sample=False`; 
  - *más reintentos*: SC-004 máximo 2. 

## 7. Verificación de fidelidad documental + reintento controlado (FR-014..FR-018)

- **Decision**: `fidelity_verify` produce `FidelityVerdict{supported: bool, unsupported_claims: list[UnsupportedClaim], notes?: str}`. 
- **Auditoría estricta** (FR-014; US4): comprobar que **todas** las reglas, cifras, costes, tiradas, modificadores, requisitos y efectos en el borrador están **explícitamente respaldadas** por la evidencia recuperada; detectar afirmaciones sin respaldo, inventos, mezclas de elementos/estados, equivalencias con otros sistemas, completar huecos, contradicciones con la evidencia; listar `UnsupportedClaim{claim, reason, evidence_refs}`. 
- **Sin historial** (FR-012): entrada = borrador + evidencia recuperada únicamente. 
- **Determinista** (FR-018): `do_sample=False`, prompt fijo, **salida estructurada** Pydantic, *timeout*, `InferenceGate`. 
- **Fail-closed**: `supported=true` **solo** si nada sin respaldo; **salida inválida/schema-inválida/no parseable → FR-020** (no aprobar; no consumir reintento como si fuera rechazo real; §Matriz). **Inferencia caída/*timeout*** → FR-020. 
- **Aprobado** ⇒ `respond_verified` FR-015. **Rechazado** `unsupported_claims≠[]`: si `attempts<2` ⇒ `regenerate_once` FR-016 + re-verificar; si tras 2 `attempts` sigue `unsupported` ⇒ `respond_insufficient` FR-017 exacto `"No he encontrado información suficiente y verificada en **El Gran Libro de las Cosas** para responder con seguridad a esa consulta."`; **sin bucles** (SC-004); **no entregar datos no verificados** (SC-003). 
- **Rationale**: FR-014/015/016/017/018; US4; SC-003/SC-004; Principio I. 
- **Alternatives considered**: 
  - *sin verificación*: viola cero invención; 
  - *más de 1 reintento*: SC-004; 
  - *auditoría con historial*: contamina; 
  - *tratar veredicto inválido como rechazo/aprobación*: fail-closed → FR-020; 
  - *entregar borrador si no se puede auditar*: prohibido. 

## 8. Proveedor de inferencia independiente + motor aprobado + determinismo (FR-018, FR-020, clarificación; Constitución Principio IV) — **ver §Conflictos #1**

- **Decision**: depender de `LLMClient` (`Protocol`: `generate(system_prompt, user_prompt)->str`, `close`), **no** de un proveedor concreto dentro del subgrafo. **Por defecto**: `LocalLLMClient`/`DeferredLocalLLMClient` + `langchain-huggingface` (`HuggingFacePipeline`+`ChatHuggingFace`), `transformers`, `accelerate`, `bitsandbytes` opcional CUDA + CPU/GPU fallback, **modelo único `Qwen/Qwen2.5-0.5B-Instruct`** (`LLM_MODEL_ID`, `Literal`, no se permiten otros), `dtype` nativo, `HF_TOKEN` opcional, `hf_cache`, carga única diferida en `lifespan`, `is_loaded`. **Determinismo**: `do_sample=False`, `temperature=None`, `top_p=None`, `return_full_text=False`, `max_new_tokens`, `asyncio.Lock` + `asyncio.to_thread`, `asyncio.wait_for`, `InferenceGate` (`INFERENCE_MAX_CONCURRENCY`, `INFERENCE_QUEUE_TIMEOUT_SECONDS`), `LLM_GENERATION_TIMEOUT_SECONDS`, `max_time`. 
- **Salida estructurada**: pasos de control emiten JSON; `Pydantic v2` valida; extracción tolerante (recortar ```json```, buscar `{...}`), **`extra="forbid"`**, *fallback* o *fail-closed* según etapa (§Matriz); **sin tool-calling autónomo**. 
- **Provider independence (spec clarificación)**: la costura `LLMClient` permite inyectar otro proveedor local sin cambiar contrato funcional ni reglas de fidelidad. **Ollama NO se entrega configurado** por Constitución v2.0.0 (§Conflictos #1). 
- **FR-020**: error de inferencia / *timeout* / indisponibilidad / salida estructurada inválida (en cualquier etapa) ⇒ `respond_unavailable`; **no exponer** mensajes de excepción/URIs/secretos al usuario; *fail-closed*. `InferenceBusyError` (cola) ⇒ `respond_unavailable` (FR-020) — distinto de legacy `system_busy`. 
- **GAP EXISTENTE A CORREGIR**: `agent/src/dmai_agent/llm/chat_model.py` construye `hf_pipeline(..., do_sample=True, temperature=0.4, top_p=0.85, ...)`; **contradice** Principio IV + `docs/CONFIGURACION_AGENTE.md`. **Recomendación**: `do_sample=False, temperature=None, top_p=None`; hacerlo no-configurable o *flag* default seguro; **test de determinismo**. 
- **Rationale**: Constitución Principio IV + `docs`; FR-018; FR-020; spec clarificación desacoplada del proveedor. 
- **Alternatives considered**: `Ollama` (rechazado por constitución); `vLLM`/externo (rechazado); `7B/3B` (OOM/healthcheck); ejecución en event-loop (bloquea Uvicorn); muestreo aleatorio (no determinista). 

## 9. Estado de sesión, aislamiento y persistencia (FR-004, FR-012; Constitución Principio IV)

- **Decision**: reutilizar `MongoPersistenceService` (`motor`, **`MONGO_URI`,`MONGODB_DB`**, sin TinyDB; Principio IV); `session_key` `discord:thread:<id>|discord:dm:<id>|admin:<id>` (`SESSION_KEY_PATTERN`); estado estrictamente aislado por `session_key`; **no** estado global mutable compartido; subgrafo no comparte historial/evidencia entre sesiones (US3-AS3; SC-005); `RulesRAGState` fresco por invocación; `history` cargada por sesión y **limpia**; `ConversationTurn.sources` **eliminado** al construir `CleanTurn`; respuesta final + query del usuario son lo único que persiste; evidencia recuperada **no** se guarda en historial; degradación `PERSISTENCE_UNAVAILABLE_SUFFIX` + `persistence_available` (sin romper FR-020; Principio IV); `WriteSerializer`. 
- **Rationale**: FR-004/012; US3; Principio IV; precedente `002`/`005`. 
- **Alternatives considered**: estado en memoria por proceso; compartir historial; persistir evidencia. 

## 10. Mensajes deterministas + `DecisionType` (FR-003/017/020; sin datos sensibles)

- **Decision**: constantes españolas **exactas**; sin secretos; no revelar instrucciones internas; distinguir 3 salidas: 
  - **`OUT_OF_DOMAIN_MESSAGE`** (FR-003): `"Solo puedo responder consultas sobre las reglas y el lore de **El Gran Libro de las Cosas**."` → `decision="out_of_domain_cutoff"`. 
  - **`INSUFFICIENT_EVIDENCE_MESSAGE`** (FR-010/FR-017): `"No he encontrado información suficiente y verificada en **El Gran Libro de las Cosas** para responder con seguridad a esa consulta."` → `decision="no_data_cutoff"`. (Principio I fija mensaje de ausencia; la feature fija este texto para el subgrafo.) 
  - **`TEMPORARY_UNAVAILABLE_MESSAGE`** (FR-020): mensaje determinista **distinto**, p. ej. `"El servicio no está disponible temporalmente. Por favor, inténtalo de nuevo más tarde."` → `decision="temporary_unavailable"`. (Texto no fijado por la spec; determinista; distinto de insuficiente.) 
- `DecisionType` += `"temporary_unavailable"`; resto compatible (`out_of_domain_cutoff`, `no_data_cutoff`, `llm_generated`, ...). `sources`/`max_score`/`llm_invoked` coherentes; **no** se añaden campos que filtren internos. 
- **Rationale**: FR-003/017/020; Principio V; UX clara. 

## Matriz de fallos FR-020 vs FR-008 vs FR-017 (resolución explícita)

| Etapa | Condición | Resultado |
|-------|-----------|-----------|
| `domain_filter` | regla determinista rechaza | `OUT_OF_DOMAIN_MESSAGE` (FR-003); no se busca ni genera |
| `domain_filter` | n/a (sin inferencia) | — |
| `query_construction` | inferencia caída / `timeout` | **FR-020** `temporary_unavailable` |
| `query_construction` | salida vacía/malformada / schema inválida / sin consulta válida | **FR-008**: *fallback* pregunta original trimmed como única consulta (no es fallo) |
| `query_construction` | consulta original también vacía | entrada rechazada antes (`domain_filter`); n/a |
| `retrieve_merge` | Qdrant caído / `timeout` / error | **FR-020** `temporary_unavailable` (no FR-017) |
| `evidence_gate` | responde OK pero **ningún** fragmento ≥ umbral | **FR-010/017** `no_data_cutoff` (no generar) |
| `retrieve_merge` | fragmento con *payload* inválido | se descarta ese fragmento; si no queda evidencia ⇒ FR-017 |
| `generate_draft` / `regenerate_once` | inferencia caída / `timeout` | **FR-020** `temporary_unavailable` (sustituye legacy `llm_timeout_fallback`) |
| `generate_draft` | borrador vacío / no verificable | tratado como no respaldado ⇒ `fidelity_verify` rechaza ⇒ reintento ⇒ FR-017 |
| `fidelity_verify` | inferencia caída / `timeout` | **FR-020** `temporary_unavailable` |
| `fidelity_verify` | **schema inválido** del veredicto / no parseable | **FR-020** `temporary_unavailable` (*fail-closed*; no se aprueba; no consume reintento FR-016) |
| `fidelity_verify` | `supported=false` (afirmaciones sin respaldo) 1ª vez | `regenerate_once` FR-016 |
| `fidelity_verify` | `supported=false` tras reintento (2ª vez) | **FR-017** `no_data_cutoff` |
| persistencia Mongo | no disponible | degradación `persistence_available=false` + sufijo (no FR-020; Principio IV) |
| inferencia saturada | `InferenceBusyError` | **FR-020** `temporary_unavailable` |

## Conflictos detectados y resolución (Constitución prevalece)

1. **Ollama vs Constitución Principio IV.** La *feature spec* (clarificación sesión 2026-12-04) permite "Ollama como alternativa local"; la Constitución v2.0.0 Principio IV + *Technology Stack* exige **LLM único obligatorio `Qwen/Qwen2.5-0.5B-Instruct`** sin Ollama. **Resolución**: Constitución prevalece; se conserva **provider independence estructural** vía `LLMClient` (FR/spec *"subflujo independiente del proveedor"*); **no se entrega Ollama configurado**; usar otro motor requeriría **enmienda constitucional MAJOR**. *(Precedente `002` research §1-2: servidor externo Ollama "contradice la Constitución v2.0.0 Principio IV".)*
2. **Umbral ~0.48 (0.45–0.55) vs `RAG_SCORE_THRESHOLD=0.015` + escala RRF.** Constitución Principio I fija nombre `RAG_SCORE_THRESHOLD` + umbral estricto (no valor); feature fija default ~0.48 ajustable. Escala Qdrant RRF **≤1** verificada (§5), distinta de coseno. **Resolución**: knob `RULES_RAG_SCORE_THRESHOLD` default `0.48`, rango recomendado 0.45–0.55, `0.0–1.0`, **fallback a `RAG_SCORE_THRESHOLD`** si no se define; **sin hardcodear `0.015`**; `score >= umbral`; legacy sin cambios; calibrar en `quickstart`. 
3. **FR-018 "leve flexibilidad expresiva" vs `do_sample=False`.** Principio IV manda `do_sample=False, temperature=None, top_p=None` para **toda** generación. **Resolución**: flexibilidad **prompt-level** (fraseo didáctico natural, no plantilla rígida; no se sacrifica fidelidad/concisión), **no** muestreo aleatorio; pasos de control totalmente deterministas; reintento más estricto. **Reportar tensión**; prevalece Constitución. 
4. **FR-011 "no exigir citas visibles" vs citas `Fuentes del manual`/`ensure_sources_appended` (precedente `002`).** Constitución Principio I exige 5 metadatos en *payload* + `fuente` + trazabilidad `loguru`; **no** exige cita visible; feature dice no exigir. **Resolución**: **no exigir** citas visibles en el texto; **no** auto-añadir bloque en el subgrafo; devolver `sources` en `AgentQueryResponse.sources` + observabilidad; `fuente` conservada por fragmento para auditoría. 
5. **FR-020 vs FR-008/FR-017.** ver *Matriz de fallos*. FR-008 específico reescritura malformada→original; FR-020 inferencia/servicio + salida estructurada inválida→indisponibilidad temporal; FR-017 segundo rechazo real de fidelidad→insuficiente; `rewrite` inferencia error→FR-020; veredicto fidelidad schema-inválido→FR-020 *fail-closed*. 
6. **"Historial limpio" vs `ConversationTurn.sources`.** `ConversationTurn` tiene `sources`; feature pide sin fragmentos recuperados. **Resolución**: `CleanTurn{role,content}`; `sources` eliminado; historial solo `query_construction` (FR-012). 
7. **`do_sample=True` actual vs Constitución/docs.** `agent/.../llm/chat_model.py` usa `do_sample=True, temperature=0.4, top_p=0.85`; Constitución Principio IV + `docs/CONFIGURACION_AGENTE.md` dicen `do_sample=False, temperature=None, top_p=None`. **Resolución**: corregir a `do_sample=False`; no es violación introducida por el plan sino gap a saldar; test. 
8. **Mensaje fijo legacy vs feature.** `NO_DATA_MESSAGE`/`OUT_OF_DOMAIN_MESSAGE` existentes vs FR-003/FR-017. **Resolución**: subgrafo usa textos exactos de la feature; grafo legacy sin cambios; ambos "mensaje fijo". 

---

## Tareas de *research* (origen) y resolución

- **Preguntas del `speckit-plan`**: ningún `NEEDS CLARIFICATION` restante. 
- **Unknowns técnicos resueltos**: arquitectura subgrafo; `RulesRAGState`; contratos; integración `LLMClient`/`HybridRetriever`/`MongoPersistenceService`/`InferenceGate`; escala Qdrant RRF (§5 empírico); umbral (§5); knobs env; salida estructurada + matriz de fallos; concurrencia; observabilidad sin secretos. 
- **Best practices por tecnología**: LangGraph subgrafos/`StateGraph`; Pydantic v2 `extra="forbid"`; `langchain-huggingface` + `do_sample=False` + `asyncio.Lock`+`to_thread`; Qdrant hybrid RRF + `score_threshold` + payload; `motor`; `pydantic-settings`; `loguru`; `uv`; `pytest-asyncio`. 
- **Patrones de integración**: proveedor independiente `LLMClient`; salida estructurada validada + *fallback/fail-closed*; sesión aislada; historial limpio; *InferenceGate*; *DeferredLocalLLMClient*; dobles deterministas en tests; Qdrant `:memory:`; sin TinyDB; sin secretos en artefactos.
