# Contracts: Flujo de Consultas al Manual — El Gran Libro de las Cosas (Subgrafo `rules_rag`)

**Feature**: `006-rules-rag-subgraph` | **Date**: 2026-12-17 | **Constitución**: v4.0.0 | **Pydantic v2**

Subgrafo LangGraph **interno**; **no añade endpoints HTTP externos**. El contrato HTTP externo se **conserva**. Contratos tipados `Pydantic v2` (`extra="forbid"`, validación estricta, `model_dump`), config `pydantic-settings`. **Cero datos sensibles** (Principio V): ninguna URI con credenciales/host privado, API key, token Discord/HF, secreto JWT, contraseña, hash real ni identificador real de servidor/rol/canal en contratos, `specs/`, logs ni artefactos. Idioma español. 

---

## A. Contrato HTTP externo (SIN CAMBIOS + extensión mínima `DecisionType`)

### `POST /agent/query` (reutilizado; `AgentQueryRequest` / `AgentQueryResponse`)

**Request** `AgentQueryRequest` (`extra="forbid"`):
```json
{ "session_key": "discord:thread:smoke-1", "query": "¿Cómo funciona la iniciativa en combate?" }
```
- `session_key`: `discord:thread:<id>|discord:dm:<id>|admin:<id>` (`SESSION_KEY_PATTERN`); `422` si inválido. 
- `query`: `str`, `strip`, `1..4000`, no vacía; `422` si vacía. **Un perfil uniforme de jugador; sin Máster; sin comandos privilegiados** (Principio II). 

**Response** `AgentQueryResponse` (`extra="forbid"`) para consultas de reglas/lore:
```json
{
  "session_key": "discord:thread:smoke-1",
  "response": "...",
  "intent": "rules_query",
  "decision": "llm_generated",
  "sources": ["gu_a_oficial_de_combate_v1_0.md :: 1. Iniciativa y Orden de Turnos"],
  "max_score": 0.92,
  "llm_invoked": true,
  "persistence_available": true,
  "character_sheet": null,
  "next_suggested_step": null
}
```
- `intent="rules_query"`. 
- `decision` ∈ `DecisionType`, **`DecisionType` += `"temporary_unavailable"`**: 
  - `"out_of_domain_cutoff"` → `OUT_OF_DOMAIN_MESSAGE` (FR-003; `llm_invoked=false`, `sources=[]`, sin buscar ni generar); 
  - `"no_data_cutoff"` → `INSUFFICIENT_EVIDENCE_MESSAGE` (FR-010/FR-017; `llm_invoked` según si se verificó; `sources=[]`); 
  - `"llm_generated"` → respuesta **verificada** (FR-015; `llm_invoked=true`; `sources`=`fuente` usadas); 
  - `"temporary_unavailable"` → `TEMPORARY_UNAVAILABLE_MESSAGE` (FR-020; sin exponer internos; `sources=[]`). 
- `sources`: `fuente` únicos; **no exigir cita visible** (feature); `max_score`; `persistence_available`. 

**Errores**: `422`; no se devuelve excepción interna; FR-020 → `200` con `decision="temporary_unavailable"` y mensaje fijo (no 500 con detalle). 

### `GET /agent/sessions/{session_key}/character`, `/health`, `/health/live`, `/admin/*`: **sin cambios**.

---

## B. Mensajes deterministas y Formato de Hechizos (español; sin secretos; sin revelar instrucciones internas)

```python
# OUT_OF_DOMAIN_MESSAGE (FR-003) — EXACTO
"Solo puedo responder consultas sobre las reglas y el lore de **El Gran Libro de las Cosas**."

# INSUFFICIENT_EVIDENCE_MESSAGE (FR-010/FR-017) — EXACTO
"No he encontrado información suficiente y verificada en **El Gran Libro de las Cosas** para responder con seguridad a esa consulta."

# TEMPORARY_UNAVAILABLE_MESSAGE (FR-020) — determinista, DISTINTO de insuficiente
"El servicio no está disponible temporalmente. Por favor, inténtalo de nuevo más tarde."
```
- Cuando la consulta resuelva **1 único hechizo**, la salida DEBE cumplir exactamente la plantilla Markdown determinista especificada en `002-rag-agent-guardrails` (FR-020) y `006-rules-rag-subgraph` (FR-021), indicando campos ausentes sin inventar. Cuando devuelva **varios hechizos**, se entrega lista/tabla resumida determinista con opción de pedir el detalle completo. 

---

## C. `RulesRAGState` (LangGraph `TypedDict, total=False`)

Ver `data-model.md` §1. Claves relevantes: `session_key`, `query`, `history: list[CleanTurn]`, `domain: DomainDecision`, `autonomous_queries: list[str]`, `used_history_for_rewrite: bool`, `retrieved_per_query`, `evidence: EvidenceBundle`, `has_sufficient_evidence`, `attempts: int`, `draft`, `fidelity: FidelityVerdict`, `unsupported_claims`, `decision`, `response`, `sources`, `max_score`, `llm_invoked`, `error_code`. Estado fresco; aislado por `session_key`; sin estado global. 

---

## D. Esquemas Pydantic v2 (subpaquete `graph/rules_rag/schemas.py`; `extra="forbid"`)

```python
class CleanTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str            # no vacío; strip; SIN fragmentos recuperados; SIN sources

RulesDomainReason = Literal[
    "accepted_rules_query", "out_of_domain_general", "out_of_domain_external_system",
    "prompt_injection", "internal_config_request", "empty", "off_domain_topic",
    "mixed_external_comparison",
]

class DomainDecision(BaseModel):
    accepted: bool
    reason_code: RulesDomainReason
    rationale: str                       # breve/objetiva; no revela instrucciones internas
    rejected_terms: list[str] = []       # sanitizados; no secretos

class AutonomousQuerySet(BaseModel):
    queries: list[str]                   # 1..2; strip; no vacías; autocontenidas; min_length=1

# EvidenceFragment reutiliza rag.schemas.SearchResult + ChunkPayload:
#   chunk_id: str; text: str; score: float; payload: ChunkPayload
#   ChunkPayload: doc_id ^[a-z0-9_]+$; tipo; categoria; nivel_rango; fuente  (5 metadatos obligatorios)

class EvidenceBundle(BaseModel):
    items: list[SearchResult]            # merged; dedup chunk_id; score desc; total <= total_k
    per_query_k: int                     # RULES_RAG_PER_QUERY_K=5; >=1
    total_k: int                         # RULES_RAG_TOTAL_K=6; >=1
    threshold: float                     # score >= threshold (estricto)
    queries_used: list[str]
    max_score: float | None = None
    dedup_removed: int = 0

class UnsupportedClaim(BaseModel):
    claim: str                           # no vacío
    reason: str
    evidence_refs: list[str] = []        # chunk_id/fuente

class FidelityVerdict(BaseModel):
    supported: bool                      # true SOLO si todo respaldado explícitamente
    unsupported_claims: list[UnsupportedClaim] = []   # no vacía si !supported
    notes: str | None = None

RulesRAGDecision = Literal["out_of_domain_cutoff", "no_data_cutoff", "llm_generated", "temporary_unavailable"]

class RulesRAGResult(BaseModel):
    session_key: str
    response: str
    decision: RulesRAGDecision
    sources: list[str] = []
    max_score: float | None = None
    llm_invoked: bool
    attempts: int = 0
    autonomous_queries: list[str] = []
    evidence_count: int = 0
    error_code: str | None = None        # interno; NUNCA expuesto al usuario; sin secretos
```

**Salida estructurada de LLM (esquemas dedicados; JSON; validar; `extra="forbid"`):** `AutonomousQuerySet`, `FidelityVerdict`. (`DomainDecision` es determinista, sin LLM.) La **generación** produce texto libre (`draft`); la fidelidad lo valida. 

---

## E. Interfaz de inferencia (`LLMClient` / `OllamaLLMClient`; Constitución v4.0.0 Principio IV)

```python
class LLMClient(Protocol):                 # dmai_agent.llm.ollama_client.LLMClient
    async def generate(self, system_prompt: str, user_prompt: str) -> str: ...
    def close(self) -> None: ...
```
- **Motor único**: **Ollama** sobre el modelo actual (`rol-qwen3:latest`, ~8.2B `Q3_K_M`, `num_ctx = 8192`, sin añadir modelos adicionales), configurado exclusivamente en `.env` (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT_SECONDS`, `OLLAMA_TEMPERATURE`, `OLLAMA_THINK`) vía `OllamaLLMClient`.
- **Control dinámico por tarea desde Python**: `OllamaLLMClient.generate()` y `generate_with_tools()` aceptan parámetros por llamada `temperature`, `think` y `options` opcionales (`num_predict`, `repeat_penalty`, `top_k`, `top_p`, `num_ctx <= 8192`):
  - **Pasos de control/estructurados** (`query_construction`, `fidelity_verify`, `regenerate_once`): `temperature=0.0`, `think=False`, `num_predict` acotado opcional.
  - **Redacción didáctica** (`generate_draft`, salvo plantilla Markdown determinista de hechizos): temperatura baja controlada (`> 0.0`, p. ej. `0.2`–`0.3` o `OLLAMA_TEMPERATURE`), `think` según perfil/`OLLAMA_THINK` y `options` calibradas.
  - **Estabilidad de `num_ctx`**: evitar cambios constantes de `num_ctx` entre llamadas para no forzar reasignación de memoria ni invalidación de *KV cache*.
- **Reconciliación de `DeterministicLLMClient`**: cuando `RulesRAGSubgraph` envuelve al cliente con `DeterministicLLMClient`, este DEBE aceptar y reenviar `temperature`, `think` y `options` explícitos por llamada sin sobrescribir `temperature` a `0.0` cuando el llamador (como `generate_draft`) seleccione un perfil distinto; solo fuerza `temperature=0.0` cuando `temperature is None`.
- **Sin tool-calling autónomo** en `rules_rag`; grafo determinista protegido por `InferenceGate`.

---

## F. Salida estructurada + Matriz FR-020 / FR-008 / FR-017 (fail-closed)

- JSON extracción tolerante; `Pydantic` valida; `extra="forbid"`. 
- **`AutonomousQuerySet`** (FR-008): inferencia caída/*timeout* → **FR-020**; salida vacía/malformada/schema inválida/sin consulta válida → **fallback original trimmed**; máx **1–2**. 
- **`FidelityVerdict`** (FR-014): inferencia caída/*timeout* → **FR-020**; **schema inválido/no parseable** → **FR-020** *fail-closed* (no aprobar; no consume reintento); `supported=false` → reintento FR-016 → FR-017. 
- **Qdrant** caído/*timeout*/error → **FR-020** (no FR-017); responde OK pero **sin** evidencia ≥ umbral → **FR-010/017**. 
- **Generación** inferencia caída/*timeout* → **FR-020** (sustituye legacy `llm_timeout_fallback`; **no** entregar texto no verificado); borrador vacío → no respaldado → reintento → FR-017. `InferenceBusyError` → **FR-020**. 
- **FR-020 → `temporary_unavailable`** mensaje fijo; sin exponer excepciones/URIs/secretos; `decision="temporary_unavailable"`. 

---

## G. Recuperación Qdrant (Principio I/IV; FR-009; reutiliza `HybridRetriever` + `ChunkPayload`)

- `HybridRetriever.search(query, filters=null, limit=k, score_threshold=threshold)`. Qdrant **URI**; híbrido **dense+sparse `Fusion.RRF`**; `prefetch_limit=max(k*3,15)`; `with_payload=true`; `check_compatibility=false` remoto. 
- Payload 5 campos obligatorios; `tipo`/`categoria` vocabulario; `fuente`. `chunk_id` UUIDv5 `{doc_id}:{chunk_index}`. `score >= threshold`; descartar `<`. 
- Por consulta k≤5; merge; dedup `chunk_id`; `score` desc; total ≤6. Chunking estructural sin fragmentar tablas/reglas; `CHUNK_MAX_CHARS=1800`. 
- **Escala RRF** (verificada; §research §5): `(0,1]`; #1 ambas=1.0; #1 una=0.5; #2 ambas≈0.667; `>=1.5`→vacío. No es coseno calibrado. 
- Umbral `RULES_RAG_SCORE_THRESHOLD` default `0.48` (0.45–0.55 recom.; 0–1); **fallback `RAG_SCORE_THRESHOLD`**; sin hardcodear `0.015`. 

---

## H. Configuración (`pydantic-settings`; sin secretos en artefactos; Principio IV/V)

Nombres sanitizados (valores reales solo en `.env`/entorno; `.env.example` ficticio): 

| Env | Default | Notas |
|-----|---------|-------|
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | obligatorio `.env` | modelo único `rol-qwen3:latest` (~8.2B `Q3_K_M`, `num_ctx = 8192`), sin hardcodes ni nuevos modelos |
| `OLLAMA_TEMPERATURE` / `OLLAMA_THINK` | `0.2` / `None` | valores base por defecto; sobrescribibles por llamada desde Python según perfil de tarea |
| `LLM_MAX_NEW_TOKENS` | `256` | ≥32 |
| `LLM_GENERATION_TIMEOUT_SECONDS` | `90.0` | >0; `< AGENT_API_TIMEOUT_SECONDS`; subgrafo tiene además 2 intentos + pasos |
| `RAG_SCORE_THRESHOLD` | `0.015` | legacy; **fallback** subgrafo |
| `RULES_RAG_SCORE_THRESHOLD` | `0.48` | 0.45–0.55 recom.; 0–1; estricto |
| `RULES_RAG_PER_QUERY_K` | `5` | ≥1; por consulta |
| `RULES_RAG_TOTAL_K` | `6` | ≥1; total |
| `RULES_RAG_HISTORY_TURNS` | `4` | 2–4; limpio; solo `query_construction` |
| `RULES_RAG_MAX_GENERATION_ATTEMPTS` | `2` | **cap duro 2** (FR-016/017; SC-004) |
| `RULES_RAG_MAX_ANSWER_CHARS` | `1800` | ideal; no truncar reglas |
| `RULES_RAG_REWRITE_TIMEOUT_SECONDS` / `_VERIFY_` / `_RETRIEVAL_` | `>0` | *timeouts* por *stage* |
| `RAG_TOP_K` / `RAG_CONTEXT_MAX_CHARS` / `SESSION_HISTORY_WINDOW` | `3`/`3000`/`10` | legacy; subgrafo acota ≤4 historial |
| `QDRANT_URI` / `QDRANT_API` / `QDRANT_COLLECTION` | sanitizado / `dmai_manual` | **Qdrant URI**; secreto `QDRANT_API` solo env |
| `MONGO_URI` / `MONGODB_DB` | sanitizado | **MongoDB URI**; secreto solo env; sin TinyDB |
| `EMBEDDING_MODEL_NAME` | `BAAI/bge-m3` | — |
| `INFERENCE_MAX_CONCURRENCY` / `INFERENCE_QUEUE_TIMEOUT_SECONDS` | `1` / `60` | `InferenceGate` |
| `AGENT_API_TIMEOUT_SECONDS` | `300` | **> cola + 2×generación + margen** (2 intentos + pasos estructurados) |
| `DISCORD_MAX_MESSAGE_LEN` | `2000` | mensajería; respuesta ideal <1800 |
| `HF_TOKEN` | — | opcional; solo env; nunca en artefactos |

---

## I. Observabilidad (`loguru`; Principio V; sin secretos)

Evento `rules_rag` (+ `agent_query` legacy): `session_key`, `decision`, `error_code`, `domain_reason`, `n_queries`, `queries_used`, `used_history_for_rewrite`, `retrieval_scores`, `evaluated_scores`, `score_threshold`, `max_score`, `merged_count`, `dedup_removed`, `evidence_count`, `attempts`, `supported`, `unsupported_count`, `llm_invoked`, `queue_wait_ms`, `generation_ms`, `latency_ms`. `GUARDRAIL_DECISIONS`. **Nunca**: `QDRANT_URI`, `MONGO_URI`, `QDRANT_API`, `MONGO` credenciales, `DISCORD_TOKEN`, `HF_TOKEN`, `JWT_SECRET`, `ADMIN_PASSWORD_HASH`, mensajes de excepción con secretos, instrucciones internas. 

## J. Compatibilidad

Sin romper `AgentWorkflow`, `DomainPreFilter`, `LocalLLMClient`, `MongoPersistenceService`, `HybridRetriever`, contratos `002/003/004/005`, `/admin/*`, `/health`, Backoffice, `docs/manual`. `DecisionType` += `"temporary_unavailable"`. Enrutador superior conserva `greeting_help`/`character_creation`; legacy `system_busy` sigue disponible fuera del subgrafo; dentro del subgrafo `InferenceBusyError`→`temporary_unavailable`. **No ocultar acciones; no socavar monitorización/corrección/pausa; no exfiltrar secretos; no desactivar validaciones; sin bucles infinitos.**
