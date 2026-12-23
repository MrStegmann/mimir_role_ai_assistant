# Evaluación Técnica, Priorización y Plan de Implementación de Herramientas LLM (`DMAI`)

> **Rol:** AI Engineer  
> **Fecha:** 2026-12-23  
> **Alcance:** Auditoría estática del código en `agent/src/dmai_agent/`, `discord/src/dmai_discord/` y reportes de calibración en `docs/`.  
> **Objetivo:** Categorizar las herramientas candidatas por alcance de *feature*, priorizar las que mejoran las **consultas actuales** por encima de ficha/campañas/combate, documentar el plan individualizado de cambios con evidencia de código, explicar cómo funciona y cómo se afecta la ingesta (Qdrant y MongoDB), y cuantificar las mejoras esperables.

---

## 1. Resumen Ejecutivo

El sistema actual ya cuenta con un pipeline RAG determinista robusto (`RulesRAGSubgraph`), pero **solo expone 2 herramientas**:

1. **`MongoCsvTool`** (`list_csv_collections`, `query_csv_collection`) — [csv_mongo_tool.py](file:///d:/Github/DMAI/agent/src/dmai_agent/tools/csv_mongo_tool.py)
2. **`HistorySearchTool`** — [history_search_tool.py](file:///d:/Github/DMAI/agent/src/dmai_agent/tools/history_search_tool.py)

Además, el cliente de Ollama ya soporta *tool calling* nativo y *fallback* JSON ([ollama_client.py](file:///d:/Github/DMAI/agent/src/dmai_agent/llm/ollama_client.py)), lo que reduce sustancialmente el coste de añadir nuevas herramientas deterministas.

### Línea base medida del repositorio

Según la última calibración E2E ([calibration_results_5.md](file:///d:/Github/DMAI/docs/calibration_results_5.md), `qwen3:4b-q4km`, 19 casos):

| Métrica | Valor medido | Fuente |
| :--- | :---: | :--- |
| Puntuación estricta | **23 / 38 (60.5 %)** | `calibration_results_5.md` |
| Puntuación benevolente | **31 / 38 (81.6 %)** | `calibration_results_5.md` |
| Duración total (19 casos) | **937.6 s (15m 38s)** | `calibration_results_5.md` |
| Latencia caso determinista (`TC-C03`) | **0.99 s** | `calibration_results_5.md` |
| Latencia casos LLM (`TC-A01..TC-F03`) | **30.31 – 90.66 s** | `calibration_results_5.md` |
| Primer intento aprobado (`attempts=1`) | **15 / 17** | `calibration_results_5.md` |
| Reintentos (`attempts=2`) | **2 / 17** (`TC-C01`, `TC-E02`) | `calibration_results_5.md` |
| Fallos críticos/medios | **3 / 19** (`TC-D01`, `TC-B02`, `TC-F01`) | `calibration_results_5.md` |
| Corpus auditado (RAG) | **34 archivos, 744 chunks** (43 > 1800 chars, `max_length=512`) | `REPORTE_ANALISIS_FALLOS_RAG.md` |

> [!IMPORTANT]
> **Conclusión clave:** La mayoría de las herramientas de **Prioridad 1 y 2 (mejora de consultas actuales)** **NO requieren reingesta de Qdrant ni migración de MongoDB**. Solo `search_rules_manual` (si se corrige el truncamiento de chunks/versiones) y los metadatos opcionales del registro se benefician de mejoras en ingesta.

---

## 2. Categorización por Alcance de *Feature* y Priorización

Se priorizan estrictamente todas las herramientas que **mejoran precisión, fidelidad, latencia y cobertura de las consultas actuales** por encima de funcionalidades de partida (ficha, campañas, notas, combate).

| Prioridad | Categoría (alcance de *feature*) | Herramienta | ¿Mejora consultas actuales? | Impacto en ingesta |
| :---: | :--- | :--- | :---: | :--- |
| **P0** | **A. Precisión de Consultas y Recuperación** | `search_rules_manual` (tool explícita de Qdrant con filtros `tipo`/`categoria`/`doc_id`) | **Sí (Alto)** | Ninguno *(opcional: mejora de chunks/versiones)* |
| **P0** | **A. Precisión de Consultas y Recuperación** | `list_manual_sources` (catálogo determinista de fuentes y versiones en MongoDB `documents`) | **Sí (Medio-Alto)** | Ninguno |
| **P0** | **B. Cómputo Determinista en Consultas** | `math_eval` (evaluador aritmético seguro basado en AST, sin `eval`) | **Sí (Alto)** | Ninguno |
| **P1** | **B. Cómputo Determinista en Consultas** | `count_catalog_stats` / extensión de `MongoCsvTool` (conteos/agregaciones exactas de CSV y reglas) | **Sí (Medio-Alto)** | Ninguno *(usa MongoDB CSV actual)* |
| **P2** | **C. Resolución de Juego e Interacción (Mesa)** | `roll_dice` (simple y compleja con modificadores, atributo y/o talento) | Parcial (solo si el usuario pide tirar) | Ninguno |
| **P3** | **D. Contexto y Gestión de Ficha** | `get_character_sheet` (lectura estructurada de `CharacterSheet`) | Indirecto (consultas "mi personaje") | Ninguno |
| **P3** | **D. Contexto y Gestión de Ficha** | `validate_character_rules` (prerrequisitos, techos de atributo y presupuestos) | Indirecto (creación/validación) | Bajo *(requiere tabla de reglas estructurada o CSV)* |
| **P4** | **E. Persistencia de Partida (Campañas/Notas)** | `search_notes` / `save_note` (sobre `Campaign` y `SavedNote`) | No (solo memoria de campaña) | Ninguno |
| **P5** | **F. Estado en Vivo (Combate)** | `combat_tracker` (iniciativa, turnos, estados alterados y recursos) | No (solo encuentros activos) | Ninguno *(nueva colección runtime)* |

---

## 3. Cómo Funciona Actualmente la Ingesta (Qdrant y MongoDB)

### 3.1. Flujo actual

La ingesta se ejecuta desde [ingest.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/ingest.py) (`ingest_manual_directory` / `ingest_csv_directory`) y [sync_service.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/sync_service.py):

```mermaid
flowchart TD
    DIR["docs/manual/"] --> MD[".md / .txt"]
    DIR --> CSV[".csv (excepto archive/ y _manifest.csv_meta.yaml)"]

    MD --> CH["chunkers.py<br/>chunk_markdown_file / chunk_text_file"]
    CH --> META["metadata.py<br/>DOC_TIPO_MAP / DOC_CATEGORIA_MAP / infer_version"]
    META --> EMB["embeddings.py<br/>BgeM3EmbeddingProvider (dense 1024 + sparse, max_length=512)"]
    EMB --> SYNC["sync_service.py<br/>delete_by_doc_id → batch upsert (64)"]
    SYNC --> Q[("Qdrant<br/>colección dmai_manual<br/>índices: doc_id, tipo, categoria")]
    SYNC --> REG[("MongoDB: documents<br/>(DocumentRegistry)")]

    CSV --> DEDUP["DUPLICATE_SPELL_DOC_IDS +<br/>store.delete_by_doc_id(doc_id) en Qdrant"]
    DEDUP --> CAT["csv_catalog_store.py<br/>Colecciones por CSV + unificadas:<br/>spells y rasgos"]
    CAT --> CMETA[("MongoDB: csv_catalog_metadata")]
    CAT --> REG
```

### 3.2. Detalles técnicos verificados en el código

1. **Separación estricta Qdrant vs MongoDB** ([ingest.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/ingest.py#L194-L220)):
   - **`.md` / `.txt`** → se vectorizan e indexan en **Qdrant** (`dense` de 1024 dimensiones `COSINE` + `sparse` `Modifier.NONE`) y se registra su estado en MongoDB `documents`.
   - **`.csv`** → **se excluyen intencionalmente de Qdrant** (incluso se ejecuta `store.delete_by_doc_id(doc_id)` para limpiar residuos) y se cargan en **MongoDB** mediante `CsvCatalogStore`.
   - Los CSV de hechizos se unifican en la colección `spells` y `rasgos_positivos`/`rasgos_negativos` en `rasgos` ([csv_catalog_store.py](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/csv_catalog_store.py#L28-L32)).
2. **Índices de payload en Qdrant** ([qdrant_store.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/qdrant_store.py#L13)):
   - Solo están indexados `("doc_id", "tipo", "categoria")` como `KEYWORD`.
   - **`version` y `status` aún no están indexados en `PAYLOAD_INDEX_FIELDS`**, aunque `ChunkPayload` ya contempla su comentario de metadatos opcionales ([schemas.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/schemas.py#L91)).
3. **Sincronización atómica por documento** ([sync_service.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/sync_service.py#L29-L90)):
   - Valida que todos los `chunk.payload.doc_id == doc_id`, borra puntos previos (`delete_by_doc_id`) y hace `upsert_chunks` en lotes de 64.
   - Si falla, guarda `status="error"` en MongoDB `documents`.
4. **Colecciones reservadas en MongoDB** ([csv_catalog_store.py](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/csv_catalog_store.py#L50-L60)):
   - `RESERVED_COLLECTIONS` protege `character_sessions`, `characters`, `documents`, `users`, `admin_sessions`, `admin_chat_sessions` y `csv_catalog_metadata` para que ningún CSV los sobrescriba.
   - **Nota:** Si se añade una colección de combate o notas en el futuro, debe añadirse a `RESERVED_COLLECTIONS`.

### 3.3. ¿Hasta qué punto se ve afectada la ingesta por las nuevas herramientas?

| Tipo de impacto | Herramientas afectadas | Qué cambiaría en la ingesta |
| :--- | :--- | :--- |
| **Sin impacto (0 %)** | `math_eval`, `roll_dice`, `list_manual_sources`, `count_catalog_stats`, `get_character_sheet`, `search_notes`, `save_note`, `combat_tracker` | Ningún cambio en [ingest.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/ingest.py), [chunkers.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/chunkers.py) ni [qdrant_store.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/qdrant_store.py). No requieren reindexar Qdrant ni reimportar CSV. |
| **Impacto bajo / recomendado (solo mejora opcional)** | `search_rules_manual` | Puede funcionar **hoy sin tocar la ingesta** usando los filtros ya indexados (`doc_id`, `tipo`, `categoria`). Como mejora opcional (no bloqueante), añadir `version` y `status` a `PAYLOAD_INDEX_FIELDS` en [qdrant_store.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/qdrant_store.py#L13) y subdividir los 43 chunks > 1800 chars en [chunkers.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/chunkers.py) **sí requeriría una reingesta completa de `.md`/`.txt` en Qdrant**. |
| **Impacto bajo en MongoDB (solo catálogo/esquema)** | `validate_character_rules`, `combat_tracker` | No altera la ingesta de Qdrant. En MongoDB solo requiere proteger nuevas colecciones en `RESERVED_COLLECTIONS` ([csv_catalog_store.py](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/csv_catalog_store.py#L50-L60)) y, si se añaden reglas tabulares de creación como CSV, declararlas en `_manifest.csv_meta.yaml`. |

---

## 4. Plan de Actuación Individualizado por Feature (con Evidencia de Código)

### Feature 1 (P0): `search_rules_manual` — Recuperación Híbrida Filtrada como Tool

- **Problema que resuelve:** Hoy [retrieval.py](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/rules_rag/retrieval.py) ejecuta búsquedas sin filtros estructurados sobre Qdrant. Esto provoca colisiones como **`TC-D01`** (recuperar *Ejemplo A/B* en vez de la *Matriz Maestra de Vulnerabilidad*) y **`TC-B02`** (mezclar reglas de *creación de hechizos* con *interrupción en combate*).
- **Alcance de cambios:**
  1. **Nuevo módulo** `agent/src/dmai_agent/tools/rules_search_tool.py`:
     - Exponer `search_rules_manual(query: str, tipo: str | None, categoria: str | None, doc_id: str | None, top_k: int = 5)`.
     - Validar `tipo` y `categoria` contra `VALID_TIPOS` y `VALID_CATEGORIAS` de [schemas.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/schemas.py#L12-L78).
     - Reutilizar `HybridRetriever.search(...)` pasando `SearchFilter(tipo=..., categoria=..., doc_id=...)`.
  2. **Integración en subgrafo** ([subgraph.py](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/rules_rag/subgraph.py#L247-L380)):
     - Permitir que `_node_retrieve_merge` invoque filtros deterministas derivados de la categoría (o del *planner* ligero) y aplique re-ranking sobre `validated_docs`.
  3. **Inyección de dependencias** ([app.py](file:///d:/Github/DMAI/agent/src/dmai_agent/api/app.py#L215-L220)):
     - Instanciar la tool reutilizando el mismo `retriever` existente.
  4. **Mejora opcional de ingesta** (fase posterior):
     - Añadir `"version"` y `"status"` a `PAYLOAD_INDEX_FIELDS` en [qdrant_store.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/qdrant_store.py#L13) para filtrar borradores/versiones antiguas.
- **Pruebas:** tests unitarios de validación de filtros y test de regresión equivalente a `TC-D01` y `TC-B02`.

---

### Feature 2 (P0): `list_manual_sources` — Catálogo Determinista de Documentos

- **Problema que resuelve:** En [workflow.py](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/workflow.py#L72-L75), la detección de preguntas sobre qué manuales/fuentes existen depende de una regex (`DOCUMENT_CATALOG_QUERY_PATTERN`) y no distingue versiones o estado de indexación dentro de `RulesRAGSubgraph`.
- **Alcance de cambios:**
  1. **Nuevo método o módulo** `agent/src/dmai_agent/tools/catalog_info_tool.py`:
     - Consultar `DocumentRegistry` (colección `documents` en MongoDB) devolviendo únicamente campos públicos seguros (`doc_id`, `file_type`, `status`, `chunk_count`, versión inferida con [metadata.py](file:///d:/Github/DMAI/agent/src/dmai_agent/rag/metadata.py)), **sin rutas locales del sistema de archivos** (alineado con `TC-F03`).
  2. **Integración en [subgraph.py](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/rules_rag/subgraph.py) y [app.py](file:///d:/Github/DMAI/agent/src/dmai_agent/api/app.py):**
     - Responder de forma determinista (`llm_invoked=False`, latencia < 1 s) cuando la consulta pida el inventario de fuentes.
  3. **Seguridad:** mantener compatibilidad con [output_guard.py](file:///d:/Github/DMAI/agent/src/dmai_agent/security/output_guard.py) para no filtrar nombres internos de archivos ni rutas.
- **Impacto en ingesta:** Ninguno.

---

### Feature 3 (P0): `math_eval` — Evaluador Matemático Determinista

- **Problema que resuelve:** Las reglas del sistema involucran fórmulas de enfriamiento (`CD >= duración + 1` como en `TC-C02`), IPB (`TC-C01`), costes escalados, promedios de daño (`3d6`, `M >= 4`) y presupuestos de atributos. Un modelo 4B (`qwen3:4b-q4km`) comete errores aritméticos y de comparación numérica.
- **Alcance de cambios:**
  1. **Nuevo módulo** `agent/src/dmai_agent/tools/math_tool.py`:
     - Implementar parser aritmético seguro usando `ast.parse(..., mode="eval")` con lista blanca estricta de nodos (`Expression`, `BinOp`, `UnaryOp`, `Constant`, `Call` únicamente para `floor`, `ceil`, `round`, `min`, `max`, `abs`).
     - Prohibir `eval()`, `exec()`, acceso a atributos, exponentes excesivos (p. ej. `abs(exp) > 100`) y cadenas > 200 caracteres para evitar DoS.
     - Soportar cálculo determinista opcional de valor esperado de notación de dados (`avg("3d6") = 10.5`, reutilizando la regex `_DICE_RE` ya existente en [csv_catalog_store.py](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/csv_catalog_store.py#L84)).
     - Devolver JSON estructurado: `{"expression": ..., "result": ..., "steps": ..., "error": null}`.
  2. **Integración en [subgraph.py](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/rules_rag/subgraph.py):**
     - Permitir que el paso de generación/verificación llame a `math_eval` mediante `call_llm_generate_with_tools` ([ollama_client.py](file:///d:/Github/DMAI/agent/src/dmai_agent/llm/ollama_client.py)) cuando la pregunta contenga operadores, comparaciones de fórmulas o cálculos de costes.
  3. **Salida limpia:** sin formato LaTeX (`$...$`), evitando regresiones como las vistas en `TC-A03` y `TC-D03`.
- **Impacto en ingesta:** Ninguno.

---

### Feature 4 (P1): `count_catalog_stats` — Agregaciones Exactas en MongoDB CSV

- **Problema que resuelve:** Consultas de conteo o distribución total (ej. **`TC-F01`**: total de talentos por atributo, o cuántos hechizos existen por escuela/nivel) fallan cuando el RAG recupera solo una parte (`Parte 2/3`).
- **Alcance de cambios:**
  1. **Extender [csv_mongo_tool.py](file:///d:/Github/DMAI/agent/src/dmai_agent/tools/csv_mongo_tool.py) y [csv_catalog_store.py](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/csv_catalog_store.py):**
     - Añadir tool `count_catalog_stats(collection, group_by_column, filters, include_distinct)` respaldada por `aggregate_collection(...)` en `CsvCatalogStore`: devuelve conteo exacto total y desglose agrupado (`count_documents` / pipeline `$group` seguro con lista blanca de columnas validada por `validate_filter_columns`).
     - Añadir una opción de `distinct_values` reutilizando `list_distinct_values` ya existente en `CsvCatalogStore`.
  2. **Integración:** disponible automáticamente en `MongoCsvTool.get_tool_definitions()` sin cambiar `app.py` ni `subgraph.py`.
- **Impacto en ingesta:** Ninguno (opera directamente sobre las colecciones MongoDB actuales).

---

### Feature 5 (P2): `roll_dice` — Tirada de Dados Determinista (Simple y Compleja)

- **Problema que resuelve:** Ni [workflow.py](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/workflow.py) ni [bot.py](file:///d:/Github/DMAI/discord/src/dmai_discord/bot.py) ofrecen tiradas auditables. Cuando el usuario pide una tirada simple (`1d20`) o compleja (con modificadores, atributo y/o talento), no debe ser generada por el LLM.
- **Alcance de cambios:**
  1. **Nuevo módulo** `agent/src/dmai_agent/tools/dice_tool.py`:
     - Soportar modo **simple** (`expression="1d20"`, `2d6`, sin modificadores) y **complejo**:
       - `modifier: int = 0` (modificador plano).
       - `attribute: str | None = None` (lee valor desde `CharacterSheet.atributos` si existe `session_key` con ficha activa).
       - `talent: str | None = None` (verifica presencia en `CharacterSheet.talentos` y aplica bono parametrizado).
       - `seed: int | None = None` (para reproducibilidad en tests y auditoría; si es `None`, usa `secrets.SystemRandom()`).
     - Límites anti-DoS: máximo 100 dados por tirada y 1000 caras por dado.
     - Detectar automáticamente `1` natural y `max` natural (`100` en `1d100`, `20` en `1d20`).
  2. **Dependencia:** requiere leer la ficha desde `MongoPersistenceService` usando `session_key` del estado ([state.py](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/state.py)).
  3. **Corrección previa recomendada:** revisar [character_flow.py](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/character_flow.py) donde `ATRIBUTO_PAIR_RE` tenía nombres ajenos al sistema y omitía `Inteligencia` (reportado en [REPORTE_ANALISIS_FALLOS_RAG.md](file:///d:/Github/DMAI/docs/REPORTE_ANALISIS_FALLOS_RAG.md)).
  4. **Enrutamiento:** añadir corte determinista en [workflow.py](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/workflow.py) para peticiones explícitas de tirada (`llm_invoked=False`, respuesta < 0.2 s) y también exponer como tool.
- **Impacto en ingesta:** Ninguno.

---

### Feature 6 (P3): `get_character_sheet` y `validate_character_rules`

- **Problema que resuelve:** Permite responder consultas contextualizadas (*"¿qué atributos/talentos tengo?"*, *"¿cumplo los requisitos?"*) y evitar que `character_flow.py` use escalas externas.
- **Alcance de cambios:**
  1. `agent/src/dmai_agent/tools/character_tool.py`: wrapper read-only sobre `CharacterSheet` ([schemas.py](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/schemas.py)) aislado por `session_key`.
  2. `validate_character_rules`: validación determinista de nombres oficiales de atributos/talentos y topes de nivel (`Novato`/`Normal`).
  3. Alinear `ATRIBUTO_PAIR_RE` y ejemplos en [character_flow.py](file:///d:/Github/DMAI/agent/src/dmai_agent/graph/character_flow.py) con el manual oficial.
- **Impacto en ingesta:** Ninguno en Qdrant. Solo opcional si se extraen reglas de prerrequisitos a un CSV en MongoDB.

---

### Feature 7 (P4): `search_notes` / `save_note` (Campañas y Notas)

- **Problema que resuelve:** Permite al LLM consultar o registrar notas de partida sin salir del hilo de conversación.
- **Alcance de cambios:** wrapper sobre los métodos ya existentes de `Campaign` y `SavedNote` en [mongo_store.py](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/mongo_store.py) y [schemas.py](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/schemas.py#L291-L335), respetando estrictamente `owner_user_id` y `session_key`.
- **Impacto en ingesta:** Ninguno.

---

### Feature 8 (P5): `combat_tracker` (Estado de Combate e Iniciativa)

- **Problema que resuelve:** Evita que el LLM pierda consistencia numérica de turnos, estados alterados y recursos en encuentros largos.
- **Alcance de cambios:** nuevo esquema Pydantic `CombatEncounter` en `persistence/schemas.py`, nueva colección MongoDB `combat_encounters` añadida a `RESERVED_COLLECTIONS` ([csv_catalog_store.py](file:///d:/Github/DMAI/agent/src/dmai_agent/persistence/csv_catalog_store.py#L50-L60)), y operaciones serializadas con `WriteSerializer`.
- **Impacto en ingesta:** Ninguno en Qdrant; solo añadir la colección a `RESERVED_COLLECTIONS` en MongoDB.

---

## 5. Evaluación Cuantificada de Mejoras

> [!NOTE]
> Los valores **Medidos** provienen directamente de [calibration_results_5.md](file:///d:/Github/DMAI/docs/calibration_results_5.md) (`19` casos, `38` puntos posibles). Los valores **Proyectados** son estimaciones de ingeniería basadas en los casos concretos que cada herramienta desbloquea o acelera; deben validarse en una **Corrida 6** tras implementar cada fase.

### 5.1. Impacto estimado por herramienta (sobre la suite de 19 casos / 38 puntos)

| Herramienta | Prioridad | Casos directamente impactados | Ganancia estimada (Estr. / Benev.) | Impacto estimado en latencia | Riesgo / Complejidad |
| :--- | :---: | :--- | :---: | :--- | :---: |
| **`search_rules_manual`** | **P0** | `TC-D01` (`0→2`), `TC-B02` (`0→2`), `TC-E03` (`1→2`), `TC-B03` (`1→2`) | **+4 a +6 pts (+10.5 a +15.8 pp)** | Neutral / **-15 %** en casos con `attempts=2` | Media |
| **`list_manual_sources`** | **P0** | Consultas de inventario de fuentes (fuera de los 19 casos) | **100 % precisión** en catálogo | **-95 %** (`~45 s → < 1 s`, `llm_invoked=False`) | Baja |
| **`math_eval`** | **P0** | `TC-C01` (`1→2`), `TC-C02` (blindado `2/2`), `TC-D03` (`1→2`) | **+2 a +3 pts (+5.3 a +7.9 pp)** | **-5 a -10 s** al reducir reintentos por error numérico (`TC-C01`: 81 s → ~50 s) | Baja |
| **`count_catalog_stats`** | **P1** | `TC-F01` (`0→2`), consultas de conteo/distribución CSV | **+1 a +2 pts (+2.6 a +5.3 pp)** | **-80 a -95 %** en preguntas de conteo (`~33 s → < 1.5 s`) | Baja |
| **`roll_dice`** | **P2** | Tiradas simples y complejas en mesa (0 % cobertura actual) | **0 % → 100 %** determinismo/auditabilidad | **< 0.2 s** (`llm_invoked=False`) | Baja-Media |
| **`get_character_sheet` / `validate_character_rules`** | **P3** | Consultas de ficha y creación guiada | Reduce errores de escala externa (`Intelecto 14` → `Inteligencia 1..6`) | **-50 %** en consultas puras de ficha | Media |
| **`search_notes` / `save_note`** | **P4** | Gestión conversacional de campaña | Mayor retención entre sesiones | Neutral | Baja |
| **`combat_tracker`** | **P5** | Encuentros largos de combate | Elimina deriva de HP/recursos/turnos | Neutral | Alta |

### 5.2. Proyección acumulada (Fase P0 + P1: solo mejora de consultas actuales)

| Métrica | Línea base (Corrida 5, medida) | Proyección tras P0 + P1 (estimada) | Delta proyectado |
| :--- | :---: | :---: | :---: |
| **Puntuación estricta** | **23 / 38 (60.5 %)** | **30–34 / 38 (78.9–89.5 %)** | **+18.4 a +29.0 pp** |
| **Puntuación benevolente** | **31 / 38 (81.6 %)** | **35–37 / 38 (92.1–97.4 %)** | **+10.5 a +15.8 pp** |
| **Casos deterministas (`< 1.5 s`)** | **2 / 19** (`TC-A02`, `TC-C03`) | **3–4 / 19** (+ conteos/catálogo) | **+1 a +2 casos** |
| **Errores de cálculo aritmético** | Riesgo no acotado (LLM 4B) | **~0 %** en expresiones delegadas | Reducción estructural |
| **Duración total suite (19 casos)** | **937.6 s (15m 38s)** | **~760–840 s (~13–14 min)** | **-10 % a -19 %** |
| **Reingesta obligatoria Qdrant/MongoDB** | — | **No requerida para P0–P1** | **0 min downtime** |

---

## 6. Hoja de Ruta Recomendada (Orden de Ejecución)

1. **Iteración 1 (Quick Wins de Consultas, sin tocar ingesta):**
   - `math_eval` (AST seguro + `avg("XdY")`).
   - `list_manual_sources` (sobre `DocumentRegistry` en MongoDB).
   - `count_catalog_stats` (agregación segura en `MongoCsvTool`).
2. **Iteración 2 (Precisión RAG de Consultas):**
   - `search_rules_manual` con filtros `tipo`/`categoria`/`doc_id` y validación contra `VALID_TIPOS`/`VALID_CATEGORIAS`.
   - Ejecutar **Corrida 6** de calibración para medir el impacto real sobre `TC-D01`, `TC-B02`, `TC-C01` y `TC-F01`.
3. **Iteración 3 (Opcional — Mejora de Ingesta):**
   - Añadir `version` y `status` a `PAYLOAD_INDEX_FIELDS` en `qdrant_store.py` y subdividir los 43 chunks > 1800 chars en `chunkers.py`, seguido de reingesta de `.md`/`.txt`.
4. **Iteración 4 (Mesa y Gestión de Partida):**
   - `roll_dice` (simple y compleja con lectura de `CharacterSheet`).
   - `get_character_sheet` / `validate_character_rules` (corrigiendo antes `ATRIBUTO_PAIR_RE` en `character_flow.py`).
   - `search_notes` / `save_note` y finalmente `combat_tracker`.
