# Data Model: Flujo de Consultas al Manual — El Gran Libro de las Cosas (Subgrafo RAG de Reglas y Lore)

**Feature**: `006-rules-rag-subgraph` | **Date**: 2026-12-17 | **Constitución**: v4.0.0

Todos los contratos son **Pydantic v2** (`extra="forbid"`, `model_config=ConfigDict(...)`); configuración tipada con `pydantic-settings`. **Cero datos sensibles** (Principio V): no se guardan URIs con credenciales/hosts privados, API keys, tokens Discord/HF, secretos JWT, contraseñas, hashes ni identificadores reales de servidor/roles/canales. Idioma español. Este documento referencia `research.md` y `contracts/rules-rag-contracts.md`.

---

## 1. `RulesRAGState` (estado LangGraph, `TypedDict, total=False`)

Estado **fresco por invocación**, **aislado por `session_key`**, sin estado global mutable compartido; el estado del subgrafo no se persiste entre turnos (lo persistido es `CleanTurn`, no estado interno).

| Campo | Tipo | Origen / Notas |
|-------|------|----------------|
| `session_key` | `str` | `discord:thread:<id>\|discord:dm:<id>\|admin:<id>`; `SESSION_KEY_PATTERN`; **aislamiento FR-004** |
| `query` | `str` | pregunta actual, `strip`, 1..4000 (no vacía; `AgentQueryRequest`) |
| `history` | `list[CleanTurn]` | **limpia**; solo `role/content`; sin fragmentos/`sources`; acotada `RULES_RAG_HISTORY_TURNS` ≤4 (mín 2 cuando aplica); cargada por sesión; **solo para `query_construction`** (FR-006/012) |
| `domain` | `DomainDecision` | salida `domain_filter` (FR-001/002/003) |
| `autonomous_queries` | `list[str]` | 1..2 (FR-005); fallback FR-008 |
| `used_history_for_rewrite` | `bool` | trazabilidad; si referencia implícita y hay historial (FR-006) |
| `retrieved_per_query` | `list[list[EvidenceFragment]]` | resultados Qdrant por consulta, crudos sobre umbral, k≤5 (FR-009) |
| `evidence` | `EvidenceBundle` | combinado: merged, dedup `chunk_id`, `score` desc, total ≤6; `max_score`; `threshold` (FR-009) |
| `has_sufficient_evidence` | `bool` | `len(evidence.items)>=1` (FR-010); sin evidencia ⇒ no generar |
| `attempts` | `int` | intentos de generación; `0..2`; máx **2** total (1 inicial + 1 reintento; FR-016/017; SC-004) |
| `draft` | `str` | borrador actual; **nunca** entra a `history` |
| `fidelity` | `FidelityVerdict` | salida `fidelity_verify` (FR-014) |
| `unsupported_claims` | `list[UnsupportedClaim]` | del veredicto; instrucción de corrección en reintento (FR-016) |
| `decision` | `RulesRAGDecision` | ver §6; mapeo FR-003/017/020 |
| `response` | `str` | texto final; tono natural en español o plantilla Markdown determinista de hechizo (FR-021); `<1800` ideal (no truncar reglas; SC-006); **sin secretos**; sin historial embebido |
| `sources` | `list[str]` | `fuente` únicos (`payload.fuente`, orden de ranking); informativo; **no exigir cita visible**; `AgentQueryResponse.sources` |
| `max_score` | `float \| None` | máx `score`; `None` si sin resultados |
| `llm_invoked` | `bool` | `false` en cortes sin inferencia (dominio/umbral); `true` si se usó inferencia |
| `error_code` | `str \| None` | `RulesRAGErrorCode`; **sin** mensaje de excepción/URI/secreto expuesto |

## 2. `CleanTurn`

| Campo | Tipo | Validación |
|-------|------|------------|
| `role` | `Literal["user","assistant"]` | — |
| `content` | `str` | no vacío; `strip`; **sin fragmentos recuperados**; sin `sources`; sin estado interno |

> Construido a partir de `ConversationTurn`; se **elimina** `sources`, `timestamp`, `character_sheet`, etc. `history` acotado. **Nunca** contiene texto de chunks del manual recuperados. (FR-004/006/012; Assumption spec.)

## 3. `DomainDecision` (`domain_filter`, FR-001/002/003; determinista, sin LLM)

| Campo | Tipo | Validación |
|-------|------|------------|
| `accepted` | `bool` | — |
| `reason_code` | `RulesDomainReason` | `accepted_rules_query` \| `out_of_domain_general` \| `out_of_domain_external_system` \| `prompt_injection` \| `internal_config_request` \| `empty` \| `off_domain_topic` \| `mixed_external_comparison` |
| `rationale` | `str` | justificación breve y objetiva; no revela instrucciones internas |
| `rejected_terms` | `list[str]` | términos que dispararon rechazo; **sanitizados**; no secretos |

- Rechazo ⇒ `OUT_OF_DOMAIN_MESSAGE`, `decision="out_of_domain_cutoff"`, `llm_invoked=false`, sin buscar ni generar (US2/FR-001/002/003; SC-001).
- Aceptación ⇒ continúa `query_construction`. Pregunta de seguimiento con referencia implícita aceptada; cambio a otro tema del manual aceptado (FR-007). 

## 4. `AutonomousQuerySet` (`query_construction`, FR-005..FR-008; salida estructurada)

| Campo | Tipo | Validación |
|-------|------|------------|
| `queries` | `list[str]` | **1..2**; cada `strip`, no vacía; autocontenida/autoexplicativa; sin pronombre colgante; sin fragmentos del manual; sin datos de otros turnos/sesiones; longitud acotada; `min_length=1`/`max_length` |

- Válido ⇒ `queries`. **FR-008**: vacía/malformada/sin usar schema/sin consulta válida ⇒ *fallback* `[original_query_cleaned]`. **Inferencia caída/*timeout*** ⇒ FR-020. 

## 5. `EvidenceFragment` (= `SearchResult`, Qdrant; FR-009)

| Campo | Tipo | Validación |
|-------|------|------------|
| `chunk_id` | `str` | UUIDv5 `{doc_id}:{chunk_index}`; **dedup**; no vacío |
| `text` | `str` | unidad lógica completa (no fragmenta tablas/reglas); no vacía; `strip` |
| `score` | `float` | **≥ `threshold`** (estricto); `score >= RAG_SCORE_THRESHOLD`/`RULES_RAG_SCORE_THRESHOLD`; Qdrant RRF `(0,1]`; `round(...,6)` |
| `doc_id` | `str` | `^[a-z0-9_]+$`; no vacío |
| `tipo` | `TipoContenido` | `regla\|hechizo\|clase\|profesion\|equipo\|heroica\|rasgo\|habilidad` |
| `categoria` | `CategoriaDominio` | vocabulario controlado (`combate`,`magia_arcana`,`razas_linajes`,`estados_heridas`,...,`general`) |
| `nivel_rango` | `str` | no vacío; `general` respaldo |
| `fuente` | `str` | `'{filename} :: {section_or_row}'`; no vacío; trazabilidad; **no secretos** |

> 5 metadatos obligatorios (Constitución Principio I). Reutiliza `rag.schemas.SearchResult` + `ChunkPayload`. Fragmento con *payload* inválido se descarta; si no queda evidencia ⇒ FR-017. 

## 6. `EvidenceBundle` (`retrieve_merge`, FR-009/010)

| Campo | Tipo | Notas |
|-------|------|-------|
| `items` | `list[EvidenceFragment]` | merged; dedup `chunk_id` (mejor score); `score` desc; **total ≤ `RULES_RAG_TOTAL_K=6`** |
| `per_query_k` | `int` | `RULES_RAG_PER_QUERY_K=5`; ≥1 |
| `total_k` | `int` | `RULES_RAG_TOTAL_K=6`; ≥1 |
| `threshold` | `float` | umbral aplicado |
| `queries_used` | `list[str]` | consultas autónomas |
| `max_score` | `float \| None` | — |
| `dedup_removed` | `int` | observabilidad |

## 7. `UnsupportedClaim` + `FidelityVerdict` (`fidelity_verify`, FR-014; salida estructurada; determinista; sin historial; *fail-closed*)

`UnsupportedClaim`:
| Campo | Tipo | Notas |
|-------|------|-------|
| `claim` | `str` | afirmación concreta sin respaldo; no vacía |
| `reason` | `str` | por qué no está explícitamente respaldada |
| `evidence_refs` | `list[str]` | `chunk_id`/`fuente` relevantes (puede estar vacío) |

`FidelityVerdict`:
| Campo | Tipo | Notas |
|-------|------|-------|
| `supported` | `bool` | `true` **solo** si todas las reglas/cifras/costes/tiradas/modificadores/requisitos/efectos están explícitamente respaldadas |
| `unsupported_claims` | `list[UnsupportedClaim]` | vacía si `supported`; no vacía si `!supported` |
| `notes` | `str \| None` | — |

- **schema inválido/no parseable** ⇒ FR-020 *fail-closed* (no `supported=true`; no consume reintento FR-016). **inferencia caída/*timeout*** ⇒ FR-020. 
- `supported=true` ⇒ `respond_verified` FR-015. `!supported && attempts<2` ⇒ `regenerate_once` FR-016 + re-verificar. `!supported && attempts==2` ⇒ `respond_insufficient` FR-017. 

## 8. `RulesRAGDecision` + `RulesRAGErrorCode`

`RulesRAGDecision` (mapea `DecisionType`, extendido): `out_of_domain_cutoff` (FR-003) | `no_data_cutoff` (FR-010/FR-017) | `llm_generated` (FR-015) | `temporary_unavailable` (FR-020). 
`RulesRAGErrorCode` (interno; **no** expuesto al usuario; sin secretos): `qdrant_unavailable` | `qdrant_timeout` | `inference_unavailable` | `inference_timeout` | `invalid_structured_output` | `inference_busy` | `domain_*`... ; `decision="temporary_unavailable"`. 

## 9. `RulesRAGResult` (salida del subgrafo → adaptada a `AgentQueryResponse`)

| Campo | Tipo |
|-------|------|
| `session_key` | `str` |
| `response` | `str` |
| `decision` | `RulesRAGDecision` |
| `sources` | `list[str]` |
| `max_score` | `float \| None` |
| `llm_invoked` | `bool` |
| `attempts` | `int` |
| `autonomous_queries` | `list[str]` |
| `evidence_count` | `int` |
| `error_code` | `str \| None` |

Externo `AgentQueryResponse` (sin romper): `session_key,response,intent="rules_query",decision,sources,max_score,llm_invoked,persistence_available,character_sheet,next_suggested_step`. `DecisionType` += `temporary_unavailable`. 

## 10. Configuración (`pydantic-settings`, sin secretos en artefactos)

Knobs del subgrafo (feature spec Assumption; sin alterar contrato funcional; nombres sanitizados): 
`RULES_RAG_HISTORY_TURNS=4` (2–4); `RULES_RAG_SCORE_THRESHOLD=0.48` (0.45–0.55 recom.; 0–1; **fallback `RAG_SCORE_THRESHOLD`**); `RULES_RAG_PER_QUERY_K=5`; `RULES_RAG_TOTAL_K=6`; `RULES_RAG_MAX_GENERATION_ATTEMPTS=2` (**cap duro 2**, no se excede; SC-004); `RULES_RAG_MAX_ANSWER_CHARS=1800`; `RULES_RAG_REWRITE_TIMEOUT_SECONDS`, `RULES_RAG_VERIFY_TIMEOUT_SECONDS`, `RULES_RAG_RETRIEVAL_TIMEOUT_SECONDS`. 
Reutiliza: `RAG_SCORE_THRESHOLD`, `RAG_TOP_K`, `RAG_CONTEXT_MAX_CHARS`, `SESSION_HISTORY_WINDOW`, `QDRANT_URI`,`QDRANT_API`,`QDRANT_COLLECTION`, `MONGO_URI`,`MONGODB_DB`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL` (modelo único `rol-qwen3:latest`, ~8.2B `Q3_K_M`, `num_ctx = 8192`, sin modelos adicionales), `OLLAMA_TIMEOUT_SECONDS`, `OLLAMA_TEMPERATURE`, `OLLAMA_THINK`, `INFERENCE_MAX_CONCURRENCY`, `INFERENCE_QUEUE_TIMEOUT_SECONDS`, `EMBEDDING_MODEL_NAME=BAAI/bge-m3`, `DISCORD_MAX_MESSAGE_LEN`. Secretos (`QDRANT_API`,`MONGO_URI`,`DISCORD_TOKEN`,`HF_TOKEN`,`JWT_SECRET`,`ADMIN_PASSWORD_HASH`,...) **solo** por entorno/`.env`, nunca en `specs/`.

### 10.1 Perfiles de Inferencia por Etapa en `rules_rag`
- `query_construction`, `fidelity_verify`, `regenerate_once`: perfil corto/estructurado (`temperature=0.0`, `think=False`, `num_predict` acotado opcional).
- `generate_draft`: perfil conversacional/elaborado (`temperature > 0.0`, p. ej. `0.2`–`0.3` o `OLLAMA_TEMPERATURE`; `think` según perfil/`OLLAMA_THINK`; `options` opcionales `num_predict`, `repeat_penalty`, `top_k`, `top_p`, `num_ctx <= 8192` estable sin cambios por llamada). `DeterministicLLMClient` preserva la `temperature` explícita de `generate_draft` sin forzar `0.0`.

## 11. Persistencia (MongoDB por URI; sin TinyDB; Principio IV)

Sin nuevas colecciones. Reutiliza `character_sessions` (`session_key`, `recent_messages: list[ConversationTurn]`, `channel_type`, ...) y `sessions/messages` (`admin`), `discord_threads`, `documents`. `recent_messages` truncado; se proyecta a `CleanTurn`. `persistence_available` + `PERSISTENCE_UNAVAILABLE_SUFFIX`; degradación *stateless*; **no** persiste evidencia recuperada ni `RulesRAGState`. 

## 12. Transiciones de estado (resumen)

```text
(entrada) → domain_filter
   reject ───────────────────────────────► respond_out_of_domain (FR-003) → END
   accept ─► query_construction (FR-005..008) ─► retrieve_merge (FR-009)
       └─(inference/Qdrant/timeout/invalid → FR-020 respond_unavailable → END)   [aplica a TODA etapa]
   retrieve_merge ─► evidence_gate
        sin evidencia ────────────────────► respond_insufficient (FR-010/017) → END
        hay evidencia ─► generate_draft (FR-011/012/013; sin historial)
             attempts=1 ─► fidelity_verify (FR-014; sin historial; estructurado; fail-closed)
                 approved ────────────────► respond_verified (FR-015) → END
                 unsupported ─► regenerate_once (FR-016; attempts=2; +unsupported_claims; más determinista) ─► fidelity_verify
                     approved ────────────► respond_verified (FR-015) → END
                     unsupported ─────────► respond_insufficient (FR-017) → END
(FR-020 en cualquier etapa) → respond_unavailable (temporary_unavailable) → END
```
