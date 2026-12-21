# Bug Fix: Fallos de fidelidad, secuestro de formateador determinista y recuperación en batería AC (E1/E2)

- **Slug**: rules-rag-ac-failures
- **Fixed**: 2026-12-21T13:53:40+01:00
- **Assessment**: ./assessment.md
- **Status**: partial

## Summary

Se eliminó el secuestro del formateador determinista de hechizos en consultas analíticas/de reglas (`TC-A01`, `TC-B02`, `TC-B04`), se hizo que `MongoCsvTool` respete el retorno explícito `NO_CSV_NEEDED` del planner nativo sin lanzar fallbacks y se bloqueó el fallback JSON no anclado sobre `spells` en preguntas de reglas. También se reservó cuota para chunks de Qdrant al fusionar evidencia analítica, se reforzaron los prompts de generación y fidelidad contra extrapolaciones (`TC-B03`) y se añadieron campos de observabilidad (`sources`, `qdrant_chunks_used`, `csv_rows_used`, `csv_planner_status`) al log `rules_rag`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/spell_formatter.py` | modified | Ampliado `_ANALYTICAL_QUERY_RE` para cubrir `si solo tengo`, `antes de completarlo`, `me golpean`, `interrump\w*`, `pierdo el recurso`, `activo el cd`, `entra en cd`, `enfriamiento`, `coste exacto`, `fase defensiva`, `defensa`, `canaliz\w*`, `saco \d+ natural` y `en la tirada`. |
| `agent/src/dmai_agent/tools/csv_mongo_tool.py` | modified | Quitado `cataclismo` de `_RANKING_HINT_RE`; respetado `NO_CSV_NEEDED` explícito del planner nativo en `resolve_query_with_status` omitiendo fallbacks JSON y determinista; bloqueado fallback JSON sobre `spells` sin `search_text` en consultas analíticas sin intención de listado; protegido el fallback determinista frente a consultas analíticas; registrado `self.last_planner_status`. |
| `agent/src/dmai_agent/graph/rules_rag/state.py` | modified | Añadidos campos opcionales `qdrant_chunks_used`, `csv_rows_used` y `csv_planner_status` a `RulesRAGState`. |
| `agent/src/dmai_agent/graph/rules_rag/subgraph.py` | modified | Reservada cuota de Qdrant (al menos 2 o `total_k // 2` chunks) en `_node_retrieve_merge` cuando `analytical_query` es verdadero y Qdrant devolvió fragmentos; añadidos `sources`, `qdrant_chunks_used`, `csv_rows_used` y `csv_planner_status` al evento de log `rules_rag`. |
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Reforzados `GENERATION_SYSTEM_PROMPT` y `FIDELITY_SYSTEM_PROMPT` para prohibir/rechazar extrapolaciones de submecánicas no mencionadas por el jugador (p. ej., formas druídicas o habilidades de terreno ante evidencia tangencial). |
| `agent/tests/unit/test_spell_formatter.py` | added test | Añadido test para `is_analytical_or_rules_query` sobre `TC-A01`, `TC-A03`, `TC-B02`, `TC-B03`, `TC-B04` y preservación de consultas legítimas de hechizos. |
| `agent/tests/unit/test_csv_mongo_tool.py` | added test | Añadidos tests para `_RANKING_HINT_RE`, respeto de `NO_CSV_NEEDED`, bloqueo de fallback JSON no anclado en `spells` y preservación de Qdrant/LLM en `TC-B02` y `TC-B04`. |

## Diff Highlights (optional)

```python
# agent/src/dmai_agent/tools/csv_mongo_tool.py
if re.search(r"\bNO_CSV_NEEDED\b", native_response or "", re.IGNORECASE):
    self.last_planner_status = "no_csv_needed"
    return [], None
```

```python
# agent/src/dmai_agent/graph/rules_rag/subgraph.py
elif analytical_query and qdrant_tail:
    reserved_qdrant = qdrant_tail[: min(len(qdrant_tail), max(2, self.total_k // 2))]
    remaining_slots = max(0, self.total_k - len(reserved_qdrant))
    candidate_items = list(csv_items)[:remaining_slots] + reserved_qdrant
    merged_cap = self.total_k
```

## Tests Added or Updated

- `agent/tests/unit/test_spell_formatter.py::test_is_analytical_or_rules_query_matches_ac_cases_and_preserves_legitimate_spell_queries` — verifica que `TC-A01`, `TC-A03`, `TC-B02`, `TC-B03` y `TC-B04` se detectan como consultas analíticas/de reglas y que fichas/listados legítimos siguen devolviendo `False`.
- `agent/tests/unit/test_csv_mongo_tool.py::test_ranking_hint_re_does_not_match_cataclismo_alone` — verifica que `Cataclismo` por sí solo no activa ranking determinista en `TC-A01`.
- `agent/tests/unit/test_csv_mongo_tool.py::test_resolve_query_with_status_respects_explicit_no_csv_needed_without_fallbacks` — fija que `NO_CSV_NEEDED` corta sin llamar a fallback JSON ni determinista.
- `agent/tests/unit/test_csv_mongo_tool.py::test_resolve_query_with_status_blocks_unanchored_spells_json_fallback_on_rules_query` — verifica que un fallback JSON sobre `spells` sin `search_text` se bloquea en preguntas de reglas.
- `agent/tests/unit/test_csv_mongo_tool.py::test_rules_rag_subgraph_preserves_qdrant_and_invokes_llm_on_tc_b02_and_tc_b04` — fija que `RulesRAGSubgraph` conserva chunks de Qdrant, invoca el LLM (`llm_invoked == True`) y no devuelve tabla determinista de hechizos.

## Local Verification

- Commands run: `.venv\Scripts\pytest.exe tests/unit/test_spell_formatter.py tests/unit/test_csv_mongo_tool.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_domain_filter.py -q` → **91 passed, 2 failed** (los 2 fallos son preexistentes y ajenos al fix: `test_ingest_csv_directory_imports_real_manual_csvs` busca `strength_skills` cuando el CSV actual es `cat_logo_de_habilidades_de_fuerza.csv`, y `test_generation_and_fidelity_never_see_history` busca `"dm-ai"` en el system prompt actual `"Mímir"`). Todos los tests nuevos y los de regresión del área afectada pasaron.
- Manual checks: ninguno (requiere batería en vivo contra Qdrant/Ollama para validar `TC-B03` y `TC-B04` end-to-end).

## Deviations from Assessment

- **No se modificó `agent/src/dmai_agent/rag/retriever.py`**: cambiar el corte de scores RRF a similitud coseno/reranker afecta al contrato actual de `score_threshold` cubierto por los tests de integración (`test_hybrid_retriever.py`) y requiere recalibrar contra el índice Qdrant real. Se deja como pendiente (`Status: partial`) hasta validar el corpus Qdrant vivo.
- **No se modificó `agent/src/dmai_agent/graph/rules_rag/domain_filter.py` (`TC-A02`)**: el assessment marca como `[NEEDS CLARIFICATION]` si debe mantenerse el cutoff total de D&D 5e o habilitar respuesta parcial sobre el manual interno. No se inventó política de producto.

## Follow-ups

- Resolver con producto las dos preguntas abiertas del assessment: política para `TC-A02` (cutoff total vs. respuesta parcial) y alcance de `TC-A03` (solo CSV hipotético vs. manual completo).
- Verificar en Qdrant vivo cómo están indexados los fragmentos de movimiento forzado / pifia natural `0 m` (`TC-B03`) y hechizo defensivo / CD (`TC-B04`), y recalibrar `HybridRetriever` con similitud coseno/reranker si se confirma que RRF `0.48` los está descartando.
- Reejecutar la batería AC completa (E1/E2) contra `POST /agent/query` y revisar los nuevos campos de observabilidad `sources`, `qdrant_chunks_used`, `csv_rows_used` y `csv_planner_status`.
- Actualizar aparte los dos tests unitarios obsoletos detectados durante la ejecución (`strength_skills` y `"dm-ai"`).
