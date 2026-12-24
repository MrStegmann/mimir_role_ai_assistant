# Feature Specification: Agente Conversacional RAG, Subgrafo de Reglas/Lore, Guardrails y Creación Guiada de Personajes

**Feature Branch**: `002-rag-agent-guardrails` (unifica `002-rag-agent-guardrails` + `006-rules-rag-subgraph`)

**Created**: 2026-11-27

**Updated**: 2026-12-24

**Status**: Implemented (unified & reconciled with codebase)

**Merged Specs**:
- `002-rag-agent-guardrails` (agente conversacional, guardrails, Ollama, `character_flow`, formato de hechizos, endpoint `POST /agent/query` y legado `POST /agent/context`)
- `006-rules-rag-subgraph` (subgrafo `rules_rag`, filtro estricto de dominio, reescritura aislada, verificación de fidelidad con 1 reintento, mensajes deterministas)

## Clarifications & Audit Reconciliation (2026-12-24)

- **Flujo unificado en `api-agent`**: Todos los clientes (`discord-bot` y Backoffice) pasan por `api-agent` (`POST /agent/query` o `/admin/sessions/{id}/chat`) y su orquestación LangGraph. `POST /agent/context` se mantiene operativo como endpoint legado/modo dual.
- **Ollama como único motor LLM**: Configurado exclusivamente por entorno (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`, ambos obligatorios y *fail-closed* al arrancar). `OllamaLLMClient` aplica perfiles de inferencia por tarea (`temperature`, `think`, `options` dentro de `MAX_OLLAMA_NUM_CTX = 8192`). `DeterministicLLMClient` solo fuerza `temperature=0.0` cuando el llamador no la especifica.
- **Diferencia real de defaults entre `config.py` y `subgraph.py`** (documentada fielmente sin alterar código):
  - `rules_rag_score_threshold`: en `config.py` el valor efectivo por defecto cuando la variable está vacía es **`0.25`** (`effective_rules_rag_score_threshold`; nunca hereda `rag_score_threshold=0.015`); `.env.example` define `0.25`; el parámetro por defecto de `build_rules_rag_subgraph()` y `docker-compose.yml` es **`0.48`**.
  - `context_max_chars`: `config.py` default `3000`; `subgraph.py` default `6000`.
  - Timeouts de `rules_rag`: `config.py` defaults `rewrite=20.0s`, `verify=45.0s`, `retrieval=15.0s`, `generation=120.0s` (`llm_generation_timeout_seconds`); `subgraph.py` defaults `rewrite=8.0s`, `verify=20.0s`, `retrieval=15.0s`, `generation=90.0s`.
- **Cableado en `app.py`**: `AgentWorkflow` recibe `ollama_timeout_seconds` para generación, mientras que `build_rules_rag_subgraph` recibe `llm_generation_timeout_seconds`.
- **Brechas conocidas entre diseño y código actual** (no implementadas aún):
  - `session_summaries` existe en esquema/repositorio (`persistence/mongo_store.py`), pero **no** tiene nodo de auto-resumen ni endpoint HTTP, y `build_user_context_prompt` no inyecta `[RESUMEN DE SESIÓN]`.
  - `HistorySearchTool` se invoca en `workflow.py` cuando `should_search_history(query)` es `True`, pero `build_user_context_prompt` descarta el parámetro `history` (`_ = history`) para mantener la generación final sin historial; por ello la recuperación bajo demanda aún no afecta el prompt final.
  - `character_flow.py` no valida topes numéricos de atributos/talentos en código (solo los menciona en notas de consulta).
  - La persistencia de campañas, notas guardadas, resúmenes de sesión y búsqueda de historial se documenta en detalle en la nueva especificación [`010-campaigns-notes-persistence`](../010-campaigns-notes-persistence/spec.md).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Orquestación Unificada y Clasificación de Entrada (Priority: P1)

Como jugador en Discord o administrador en el Backoffice, quiero que cada mensaje enviado al agente sea evaluado en un orden determinista antes de invocar al LLM, para que saludos, rechazos fuera de dominio, confirmaciones pendientes, desambiguación HITL, creación de personaje y consultas de reglas sigan exactamente su ruta correspondiente.

**Acceptance Scenarios**:

1. **Given** una llamada a `AgentWorkflow.ainvoke()`, **When** entra el turno del usuario, **Then** evalúa en orden estricto:
   1. Desambiguación HITL pendiente (`persistence.get_pending_disambiguation`; ver [`008-intent-disambiguation-hitl`](../008-intent-disambiguation-hitl/spec.md)).
   2. Pre-filtro determinista (`DomainPreFilter.classify_with_flags`) y carga de `pending_reset_confirmation`.
   3. Sonda de ambigüedad cruzada entre Qdrant y catálogos CSV (cuando no hay reset pendiente y `intent_hint == "rules_query"`).
   4. Delegación al subgrafo `rules_rag` (si está configurado, sin reset pendiente y `intent_hint` no es `"greeting"` ni `"character_creation"`).
   5. Grafo principal LangGraph de respaldo (`validate_and_route` → `generate_greeting` | `fixed_out_of_domain_response` | `rewrite_query -> retrieve_from_qdrant -> evaluate_threshold -> [generate_response | fixed_no_data_response]`).
2. **Given** un saludo puro (`GREETING_EXACT_PATTERNS`), **When** pasa por `generate_greeting`, **Then** invoca Ollama con `GREETING_SYSTEM_PROMPT`, `think=False`, `num_predict=256`, `repeat_penalty=1.1`, sin requerir recuperación en Qdrant.
3. **Given** un intento de inyección de instrucciones, mención de otro sistema de rol (D&D, 5e, Pathfinder, WoW, CoC, VtM, WH40k, Cyberpunk 2077, Baldur's Gate) o tema ajeno (`OUT_OF_DOMAIN_TOPIC_PATTERNS`), **When** se evalúa en el pre-filtro o `RulesDomainFilter`, **Then** corta sin buscar ni generar texto y devuelve el mensaje determinista de fuera de dominio.

---

### User Story 2 - Subgrafo Dedicado de Reglas y Lore (`rules_rag`) con Auditoría de Fidelidad (Priority: P1)

Como jugador de *El Gran Libro de las Cosas*, quiero que mis consultas de reglas y lore pasen por un subgrafo dedicado que recupere evidencia estricta, genere una respuesta natural en español (o formato determinista de hechizos), audite su fidelidad frente a la evidencia con hasta 1 reintento controlado y rechace de forma segura cuando no haya respaldo suficiente.

**Acceptance Scenarios**:

1. **Given** una consulta enrutada a `rules_rag_subgraph`, **When** recorre los nodos (`START -> domain_filter -> [query_construction | END(cutoff|catalog)] -> retrieve_merge -> evidence_gate -> [generate_draft | END(cutoff)] -> fidelity_verify -> [respond_verified | regenerate_once | respond_insufficient]`), **Then**:
   - `domain_filter`: filtro regex determinista (`RulesDomainFilter`); si detecta solicitud de inventario documental hace cortocircuito determinista vía `catalog_info_tool.render_markdown()`.
   - `query_construction`: omite LLM si no hay referencia implícita al historial (usa `_split_compound_query`, máx. 2 consultas); solo llama a Ollama (`temperature=0.0`, `think=False`, `num_predict=256`) cuando `history_reference_required()` es `True`.
   - `retrieve_merge`: búsqueda híbrida en Qdrant (`candidate_k = max(per_query_k * 3, 15)` o `max(per_query_k * 5, 25)` en conteos de talentos) + reordenamiento normativo + fusión opcional con `csv_tool`. Si un filtro **inferido** devuelve 0 resultados, reintenta una única vez sin filtro (`broadened_fallback=True`); nunca relaja filtros explícitos.
   - `evidence_gate`: exige resultados no vacíos y todos con `score >= threshold`.
   - `generate_draft`: si coincide con `try_format_spell_response`, emite formato determinista saltando LLM y auditoría; si hay señal matemática (`has_math_signal`), usa Ollama con tool-calling `math_eval` (`temperature=0.1`, `think=False`, `num_predict=1024`, `max_tool_rounds=3`); en caso estándar usa `temperature=0.25`, `think=False`, `num_predict=1024`, `repeat_penalty=1.08`, `top_k=40`, `top_p=0.9`.
   - `fidelity_verify`: se omite si `deterministic_spell_formatted`. Comprueba deterministamente `tone_violation` (`verify_output`) y consistencia aritmética (`M+AC+N=IPB` y `a+b+c=d`), luego audita en JSON estructurado (`_FidelityAuditOutput`, máx. 8 comprobaciones, `temperature=0.0`, `think=False`, `num_predict=1536`, `format=json_schema`), con 1 reintento de reparación JSON si queda `>= 15.0s` de timeout; si persiste error de JSON falla cerrado (`invalid_structured_output`).
   - `regenerate_once`: ejecuta como máximo 1 reintento (`attempts < max_generation_attempts`, default `2`) con `temperature=0.0`, `think=False`, `num_predict=1024`.
   - `respond_verified` / `respond_insufficient`: aplica `verify_output`, deduplica fuentes y añade nota si hubo `broadened_fallback`.
2. **Given** un error temporal de Qdrant, MongoDB u Ollama o salida estructurada inválida tras reparación, **When** se aborta el subgrafo, **Then** devuelve `TEMPORARY_UNAVAILABLE_MESSAGE` diferenciado de `INSUFFICIENT_EVIDENCE_MESSAGE` y `OUT_OF_DOMAIN_MESSAGE`.

---

### User Story 3 - Formato Determinista de Hechizos y Prevención de Contaminación CSV (Priority: P1)

Como jugador que consulta uno o varios hechizos, quiero recibir fichas consistentes en Markdown determinista sin valores inventados, y que las consultas de mecánicas generales no se contaminen con filas arbitrarias de tablas CSV.

**Acceptance Scenarios**:

1. **Given** un único hechizo estructurado proveniente de MongoDB CSV (`tipo == "hechizo"`, `chunk_id.startswith("mongodb_csv_")`), **When** `try_format_spell_response` aplica `format_single_spell`, **Then** emite exactamente: `### {nombre}`, bloque `> **Tipo:** {tipo} · **Categoría:** {categoria} · **Utilidad:** {utilidad}`, tabla de 7 columnas (`Ranuras | Coste ({cost_label}) | Acciones | Ataque de Oportunidad | Canalizable | Duración | Enfriamiento`), `**Efecto Principal:**` en código inline y `**Descripción y Reglas:**`, escapando `|`, saltos de línea y backticks, y usando `"No especificado en el manual"` ante campos ausentes.
2. **Given** varios hechizos estructurados, **When** se aplica `format_spell_list`, **Then** genera una tabla resumida `| Hechizo | Escuela | Tipo | Categoría | Coste [| Utilidad] |` con invitación a pedir la ficha completa.
3. **Given** una consulta sobre una mecánica analítica o general (`is_analytical_or_rules_query`) o una entidad específica sin coincidencia literal en CSV, **When** se evalúa el planificador y el contexto, **Then** `try_format_spell_response` devuelve `None`, `MongoCsvTool` no retorna filas top-N arbitrarias y el presupuesto `context_max_chars` reserva ≥ 50% para fragmentos narrativos de Qdrant cuando coexisten ambas fuentes.

---

### User Story 4 - Creación Guiada de Personajes por Nodos y Persistencia en MongoDB (Priority: P2)

Como jugador, quiero crear, consultar y actualizar mi ficha de personaje por pasos ordenados (permitiendo actualizaciones directas en cualquier orden) con confirmación humana antes de archivar/reiniciar la ficha, persistiendo el estado en MongoDB (`character_sessions` y `characters`).

**Acceptance Scenarios**:

1. **Given** un turno clasificado como `character_creation` (o con `pending_reset_confirmation=True`), **When** `resolve_character_turn` procesa la entrada, **Then**:
   - Si responde confirmación (`RESET_CONFIRM_RE`), archiva la ficha activa y crea una nueva en blanco (`sheet_action`).
   - Si responde cancelación (`RESET_CANCEL_RE`), limpia `pending_reset_confirmation` y conserva la ficha (`sheet_action`).
   - Si solicita reiniciar teniendo progreso (`RESET_REQUEST_RE`), activa `pending_reset_confirmation=True` y pide confirmación.
   - Si solo consulta la ficha (`VIEW_ONLY_SHEET_RE`), devuelve `format_character_sheet_summary(sheet)`.
   - En otro caso, `apply_non_linear_updates` extrae por regex `name`, `raza_linaje`, `profesion`, los 7 atributos oficiales (`Fuerza`, `Destreza`, `Constitución`, `Inteligencia`, `Voluntad`, `Sabiduría`, `Carisma`), `talentos`, `rasgos_positivos`, `rasgos_negativos`, `hechizos` y `aptitudes_heroicas`, sugiriendo el siguiente nodo pendiente de `CHARACTER_NODE_ORDER` (`raza_linaje`, `atributos`, `talentos`, `rasgos_positivos`, `rasgos_negativos`, `profesion`, `hechizos`, `aptitudes_heroicas`).
2. **Given** que MongoDB no está disponible temporalmente, **When** falla lectura/escritura en `character_sessions` o `characters`, **Then** el agente degrada en modo sin estado con Qdrant+Ollama y añade `PERSISTENCE_UNAVAILABLE_SUFFIX`.

---

### User Story 5 - Integración Configurada con Ollama y Modo Dual `/agent/context` (Priority: P2)

Como operador, quiero que toda inferencia en Ollama sea configurable desde `.env` sin valores hardcodeados, con truncado seguro de longitud y compatibilidad para `POST /agent/context`.

**Acceptance Scenarios**:

1. **Given** que faltan `OLLAMA_BASE_URL` o `OLLAMA_MODEL` (o la URL no tiene esquema/netloc válido), **When** arranca `api-agent`, **Then** falla explícitamente (`fail-closed`).
2. **Given** una llamada a `OllamaLLMClient.generate()` o `generate_with_tools()`, **When** se construyen `options`, **Then** solo permite `num_predict`, `repeat_penalty`, `top_k`, `top_p` y `num_ctx` (`1..8192`). Si `done_reason == "length"`, recorta colas inconclusas y añade `TRUNCATION_NOTICE`.
3. **Given** una petición a `POST /agent/context` (modo dual/legado), **When** se procesa con `GuardedContextRequest`, **Then** ejecuta desambiguación pendiente, `validate_and_route`, catálogo determinista, sonda de desambiguación, saludo/fuera de dominio/recuperación/umbral/ficha y devuelve `GuardedContextResponse` con `cutoff_message` saneado por `verify_output`.

## Mensajes Deterministas Oficiales (`graph/rules_rag/messages.py` y `prefilter.py`)

- `OUT_OF_DOMAIN_MESSAGE`: `"Solo puedo responder consultas sobre las reglas y el lore de **El Gran Libro de las Cosas**."`
- `INSUFFICIENT_EVIDENCE_MESSAGE`: `"No he encontrado información suficiente y verificada en **El Gran Libro de las Cosas** para responder con seguridad a esa consulta."`
- `NO_DATA_MESSAGE` (grafo principal de respaldo): `"No tengo datos sobre esa consulta en el manual"`
- `TEMPORARY_UNAVAILABLE_MESSAGE`: `"El servicio no está disponible temporalmente. Por favor, inténtalo de nuevo más tarde."`
- `UNREGISTERED_MAGIC_TYPE_MESSAGE`: `"Ese tipo de magia no está registrada."`

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `api-agent` DEBE centralizar la orquestación LangGraph (enrutador superior, subgrafo `rules_rag`, `character_flow` y herramientas) para todos los clientes en `POST /agent/query` y `/admin/sessions/{id}/chat`, manteniendo `POST /agent/context` como endpoint legado/dual.
- **FR-002**: `OLLAMA_BASE_URL` y `OLLAMA_MODEL` DEBEN cargarse exclusivamente de `.env` con validación *fail-closed*; `OllamaLLMClient` DEBE soportar `temperature`, `think` y `options` permitidas (`num_predict`, `repeat_penalty`, `top_k`, `top_p`, `num_ctx <= 8192`), sin que `DeterministicLLMClient` anule una temperatura explícita del llamador.
- **FR-003**: Los saludos puros DEBEN responderse naturalmente vía Ollama sin requerir recuperación en Qdrant; las consultas fuera de dominio o inyecciones DEBEN rechazarse sin invocar recuperación ni generación.
- **FR-004**: El subgrafo `rules_rag` DEBE ejecutar `domain_filter` → `query_construction` (sin LLM si no hay referencia implícita) → `retrieve_merge` (Qdrant + fusión opcional CSV + 1 relajación solo de filtro inferido) → `evidence_gate` → `generate_draft` (determinista para hechizos, tool-calling `math_eval` ante señal matemática, conversacional `0.25` en caso estándar) → `fidelity_verify` (tono + consistencia aritmética + JSON estructurado con máx. 1 reparación) → `regenerate_once` (máx. 1 reintento a `0.0`).
- **FR-005**: Ante fallo de disponibilidad, timeout o salida estructurada inválida tras reparación, `rules_rag` DEBE devolver `TEMPORARY_UNAVAILABLE_MESSAGE` diferenciado de ausencia de evidencia y de fuera de dominio.
- **FR-006**: `spell_formatter.py` DEBE emitir la plantilla Markdown determinista de 7 columnas para un único hechizo CSV y tabla resumida para varios, con `"No especificado en el manual"` para campos ausentes y escapado de caracteres Markdown.
- **FR-007**: `character_flow.py` DEBE mantener una única ficha activa por `session_key` en MongoDB (`characters`), permitir actualizaciones no lineales en cualquier orden, sugerir el siguiente nodo de `CHARACTER_NODE_ORDER` y exigir confirmación humana (`pending_reset_confirmation`) antes de archivar/reiniciar.
- **FR-008**: Cuando MongoDB no esté disponible temporalmente, `AgentWorkflow` DEBE degradar sin estado respondiendo consultas de reglas con Qdrant+Ollama y avisando al usuario (`PERSISTENCE_UNAVAILABLE_SUFFIX`).
- **FR-009**: El ensamblado de contexto DEBE reservar ≥ 50% de `context_max_chars` para fragmentos narrativos de Qdrant cuando coexistan con resultados CSV.
- **FR-010**: La respuesta final de cualquier ruta DEBE atravesar `verify_output` (ver [`007-harness-security-hardening`](../007-harness-security-hardening/spec.md)).

### Key Entities

- **AgentState (`graph/state.py`)**: Estado unificado del enrutador superior (`intent`, `decision`, `retrieved_docs`, `valid_docs`, `evaluated_scores`, `max_score`, `sources`, `pending_reset_confirmation`, `pending_disambiguation`, métricas de latencia/timeout).
- **RulesRAGState (`graph/rules_rag/state.py`)**: Estado aislado del subgrafo de reglas y lore (`PROMPT_VERSION = "rules_rag_v5"`).
- **CharacterSession / CharacterSheet (`persistence/schemas.py`)**: Sesión de conversación (`character_sessions`) y ficha activa (`characters`, índice único parcial `(session_key, status="active")`).

## Success Criteria *(mandatory)*

- **SC-001**: 100% de saludos puros atendidos naturalmente vía Ollama sin exigir Qdrant.
- **SC-002**: 100% de consultas fuera de dominio e inyecciones cortadas con mensaje determinista sin generar texto.
- **SC-003**: Máximo 2 intentos de generación en `rules_rag` (1 inicial + 1 reintento determinista) ante fallo de fidelidad.
- **SC-004**: 100% de consultas de 1 hechizo CSV formateadas con la plantilla determinista de 7 columnas sin pasar por LLM.
- **SC-005**: 100% de fichas de personaje activas persistidas en MongoDB y protegidas por confirmación humana ante reinicio.

## Assumptions

- `rules_rag` opera sobre el corpus `.md`/`.txt` en Qdrant (`001-corpus-rag-qdrant`) y catálogos `.csv` en MongoDB (`CsvCatalogStore`).
- Las herramientas `search_rules_manual`, `list_manual_sources`, `math_eval` y `count_catalog_stats` se especifican en [`009-query-accuracy-tools`](../009-query-accuracy-tools/spec.md).
- La desambiguación interactiva HITL se especifica en [`008-intent-disambiguation-hitl`](../008-intent-disambiguation-hitl/spec.md).
- Campañas, notas guardadas, resúmenes de sesión y búsqueda de historial se especifican en [`010-campaigns-notes-persistence`](../010-campaigns-notes-persistence/spec.md).
