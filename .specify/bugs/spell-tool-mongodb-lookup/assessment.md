# Bug Assessment: Hechizos fragmentados en múltiples colecciones MongoDB y fallo de invocación de tool por el LLM

- **Slug**: spell-tool-mongodb-lookup
- **Created**: 2026-12-17
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

> Cuando se hace una pregunta sobre un hechizo, el LLM responde usando el template para hechizos pero no responde con los datos de los hechizos. El LLM no usa la tool de obtener los hechizos buscandolos en MongoDB.
> Revisa como accede el LLM a la tool y a los datos de los hechizos en MongoDB. Revisa como se almacenan los hechizos en MongoDB.
> Todos los hechizos deberían estar en la misma colección para que el llm no tenga que inferir en qué tipo de hechizo se está buscando y saber en que coleccion lo tiene que encontrar

## Symptom

Al consultar por un hechizo en el flujo de reglas, la respuesta devuelta sigue la plantilla de ficha de hechizo pero sin los datos reales del hechizo (campos vacíos o `"No especificado en el manual"`), porque `MongoCsvTool` no recupera la fila correspondiente desde MongoDB y el flujo continúa únicamente con fragmentos narrativos de Qdrant (o sin datos estructurados).

## Reproduction

1. Ingestar el directorio `docs/manual/` mediante `ingest_manual_directory` / `ingest_csv_directory` o `/admin/documents` (`POST`), lo que crea 9 colecciones separadas en MongoDB para los CSV de hechizos (`arcane_spells`, `elemental_spells`, `grimorio_de_hechizos_de_elune`, `hechizos_de_chi`, `hechizos_de_elune`, `hechizos_de_nigromancia`, `holy_light_spells`, `nature_spells`, `shadow_spells`).
2. Realizar una pregunta sobre un hechizo concreto (especialmente de una escuela distinta a arcano, o cuando el modelo no emite `tool_calls` nativos en `/api/chat`).
3. Observar que `MongoCsvTool.resolve_query_with_llm` devuelve `[]` (ya sea porque el LLM no invoca `query_csv_collection`, porque infiere una colección equivocada, o porque supera el timeout), y el grafo responde con la plantilla de hechizo sin los datos reales del CSV en MongoDB.

## Suspected Code Paths

- `agent/src/dmai_agent/persistence/csv_catalog_store.py:121-126,180-288` (`derive_csv_collection_name`, `CsvCatalogStore.import_csv_text`) — Crea **una colección MongoDB distinta por cada archivo CSV** (`normalize_doc_id(filename)`), fragmentando los hechizos de `docs/manual/` en 9 colecciones distintas (`arcane_spells`, `elemental_spells`, `grimorio_de_hechizos_de_elune`, `hechizos_de_chi`, `hechizos_de_elune`, `hechizos_de_nigromancia`, `holy_light_spells`, `nature_spells`, `shadow_spells`). Además `import_csv_text` hace `delete_many({})` sobre toda la colección en cada importación.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:29-48,159-212,269-280,313-358,404-506` (`CSV_TOOL_PLANNER_SYSTEM_PROMPT`, `get_tool_definitions`, `MongoCsvTool.execute`, `MongoCsvTool.resolve_query_with_llm`) —
  - El LLM de generación final (`generate_draft`) **no** tiene acceso directo a la tool; la tool se invoca en un paso previo (`resolve_query_with_llm`) dentro de recuperación.
  - `build_catalog_summary_text()` expone las ~17 colecciones CSV por separado y los prompts ejemplifican `arcane_spells`, obligando al LLM a adivinar en qué colección buscar cada hechizo. Si elige una colección equivocada, `query_collection` y su fallback por tokens (`csv_mongo_tool.py:337-358`) solo buscan dentro de esa colección.
  - Si `collection="*"` se usa sin `search_text` (p. ej. para listar/filtrar hechizos), `execute()` devuelve error (`csv_mongo_tool.py:269-280`).
  - En `resolve_query_with_llm` (`csv_mongo_tool.py:462-485`), si `call_llm_generate_with_tools` devuelve texto plano sin `tool_calls` (sin lanzar excepción), `OllamaLLMClient.generate_with_tools` (`ollama_client.py:360-366`) retorna ese texto y `resolve_query_with_llm` devuelve `collected_evidence` (`[]`) **sin ejecutar** el fallback JSON (`csv_mongo_tool.py:486-504`) ni ningún fallback determinista en MongoDB.
- `agent/src/dmai_agent/llm/ollama_client.py:252-368` (`OllamaLLMClient.generate_with_tools`) — Cuando el modelo responde con `content` pero `tool_calls` vacío, retorna el texto normalmente sin señalizar que no se invocó ninguna herramienta.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:197-227,254-269` (`_node_retrieve_merge`, `_node_generate_draft`) y `agent/src/dmai_agent/graph/workflow.py:374-385,630-643` — Dependen de `csv_tool.resolve_query_with_llm`; si devuelve `[]`, solo pasan chunks de Qdrant a `try_format_spell_response` / `generate_draft`.
- `agent/src/dmai_agent/graph/spell_formatter.py:133-148` (`is_structured_csv_spell`) — Además de `mongodb_csv_`, acepta chunks que tengan `".csv ::" in fuente.lower()` y `Nombre`/`Tipo`, lo que puede disparar la plantilla con valores `"No especificado en el manual"` si existen chunks residuales de CSV en Qdrant.
- `agent/src/dmai_agent/rag/metadata.py:17-25,56-72` (`DOC_TIPO_MAP`, `DOC_CATEGORIA_MAP`) — Faltan entradas explícitas para `elemental_spells`, `holy_light_spells` y `nature_spells`.

## Root Cause Hypothesis

1. **Almacenamiento fragmentado en MongoDB (Confianza: high)**: `CsvCatalogStore` almacena cada archivo CSV en su propia colección MongoDB (`derive_csv_collection_name`), dividiendo los hechizos en 9 colecciones distintas. Esto obliga al LLM planificador de `MongoCsvTool` a inferir la escuela/colección correcta antes de buscar; cualquier error de inferencia devuelve 0 filas porque la búsqueda y el fallback por tokens quedan restringidos a esa única colección.
2. **Acceso frágil y sin fallback efectivo a la tool en `MongoCsvTool` (Confianza: high)**: El LLM generador no llama tools directamente; `resolve_query_with_llm` ejecuta un paso previo con `generate_with_tools`. Cuando el modelo local responde con texto sin emitir `tool_calls` (o falla/agota timeout), `resolve_query_with_llm` retorna `[]` sin activar el fallback JSON ni una búsqueda determinista directa en MongoDB, dejando la respuesta en manos de chunks narrativos de Qdrant (o del formateador/plantilla sin datos de MongoDB).

## Proposed Remediation

**Preferred**:
1. **Unificar todos los hechizos en una sola colección MongoDB (p. ej. `hechizos` / `spells`)**:
   - En `CsvCatalogStore` (`agent/src/dmai_agent/persistence/csv_catalog_store.py`), mapear todos los CSV de hechizos (`infer_tipo(doc_id, row=...) == "hechizo"` o lista explícita de nombres de archivo/doc_id de hechizos) a una colección única (p. ej. `hechizos`).
   - Guardar `_doc_id`, `_source_file` y un campo normalizado de escuela/categoría (p. ej. `Escuela` o `Categoría` derivada de `infer_categoria(doc_id)`) en cada fila importada.
   - Cambiar `import_csv_text` y `delete_csv_collection` para reemplazar/eliminar únicamente las filas con `{"_doc_id": doc_id}` dentro de la colección compartida (en lugar de `delete_many({})` o `drop()` sobre toda la colección), manteniendo en `csv_catalog_metadata` la entrada consolidada (o entradas por fuente + vista consolidada) con la unión de columnas (`Maná`, `Espíritu`, `Utilidad`, etc.).
2. **Simplificar y blindar `MongoCsvTool` (`agent/src/dmai_agent/tools/csv_mongo_tool.py`)**:
   - Actualizar `CSV_TOOL_PLANNER_SYSTEM_PROMPT`, `CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT` y `get_tool_definitions()` para apuntar a la colección unificada de hechizos (`hechizos`) en lugar de `arcane_spells` o múltiples colecciones.
   - Permitir consultas con `collection="*"` o sobre `hechizos` usando `filters` / `sort_by` sin exigir `search_text`.
   - En `resolve_query_with_llm`: si `generate_with_tools` termina con `collected_evidence == []` (p. ej. el modelo no emitió `tool_calls`), ejecutar el fallback JSON (`CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT`); y si tras ambos pasos `collected_evidence` sigue vacío pero la consulta menciona hechizos o coincide con nombres en `hechizos`, ejecutar un **fallback determinista directo** contra `store.query_collection("hechizos", search_text=...)`.
3. **Endurecer `spell_formatter.py` y `metadata.py`**:
   - En `is_structured_csv_spell` (`spell_formatter.py:133-148`), exigir `chunk_id.startswith("mongodb_csv_")` para evitar que chunks de Qdrant activen la plantilla con `"No especificado en el manual"`.
   - Añadir `elemental_spells`, `holy_light_spells` y `nature_spells` a `DOC_TIPO_MAP` y `DOC_CATEGORIA_MAP` en `rag/metadata.py`.

**Alternatives** (optional):
- Mantener colecciones separadas por escuela y hacer que `MongoCsvTool` siempre busque en todas las colecciones `*_spells` cuando `collection` sea cualquiera de ellas — evita migración de colección en MongoDB, pero mantiene duplicación de esquema/metadatos y complica el prompt del LLM con 9 colecciones en lugar de 1.

**Files likely to change**:
- `agent/src/dmai_agent/persistence/csv_catalog_store.py`
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/src/dmai_agent/graph/spell_formatter.py`
- `agent/src/dmai_agent/rag/metadata.py`
- `agent/tests/unit/test_csv_mongo_tool.py`

**Tests to add or update**:
- `agent/tests/unit/test_csv_mongo_tool.py` — Verificar que múltiples CSVs de hechizos (p. ej. `arcane_spells.csv` y `shadow_spells.csv`) se almacenan en la misma colección MongoDB sin sobrescribirse entre sí, que reimportar o borrar uno solo afecta a sus filas (`_doc_id`), y que `resolve_query_with_llm` recupera el hechizo mediante fallback JSON o determinista incluso si el LLM no emite `tool_calls` nativos.
- Nuevo/actualizado test en `agent/tests/unit/test_spell_formatter.py` (o `test_rules_rag_subgraph.py`) — Verificar que chunks de Qdrant nunca activan `format_single_spell` / `format_spell_list` con `"No especificado en el manual"`.

## Risks & Considerations

- **Reingesta / migración en MongoDB**: Las colecciones antiguas (`arcane_spells`, `shadow_spells`, etc.) ya existentes en la base de datos `dmai_characters` deberán limpiarse o migrarse al reingestar los CSVs para no dejar entradas obsoletas en `csv_catalog_metadata`.
- **CSV duplicados de Elune**: En `docs/manual/` existen tanto `grimorio_de_hechizos_de_elune.csv` como `hechizos_de_elune.csv` con filas aparentemente idénticas (`Fuego Estelar Menor`); al unificarlos en una colección, conviene decidir si ambos deben permanecer o deduplicarse por nombre/escuela.
- **Diferencia de columnas entre escuelas**: Algunas escuelas usan `Maná` y otras `Espíritu`; `arcane_spells.csv` no incluye `Utilidad`. La colección unificada y `spell_formatter.py` ya toleran columnas opcionales, pero `csv_catalog_metadata` debe registrar la unión de columnas de todos los CSVs de hechizos.

## Open Questions

- [NEEDS CLARIFICATION: ¿Cuál es el nombre exacto preferido para la colección unificada de hechizos en MongoDB: `hechizos` o `spells`?]
- [NEEDS CLARIFICATION: En `docs/manual/`, ¿`grimorio_de_hechizos_de_elune.csv` y `hechizos_de_elune.csv` deben mantenerse ambos en la colección unificada o se debe eliminar/ignorar el duplicado?]
