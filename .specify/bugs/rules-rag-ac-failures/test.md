# Bug Verification: Fallos de fidelidad, secuestro de formateador determinista y recuperación en batería AC (E1/E2)

- **Slug**: rules-rag-ac-failures
- **Tested**: 2026-12-21T14:36:30+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

Los 6 tests unitarios y de subgrafo añadidos para el fix pasan, confirmando que se bloquea el secuestro del formateador determinista en `TC-A01`, `TC-B02` y `TC-B04`, se respeta `NO_CSV_NEEDED` sin lanzar fallbacks y se preserva cuota de Qdrant para invocar al LLM. Sin embargo, el resultado es **partial** porque la reproducción en vivo contra `POST /agent/query` (Qdrant/Ollama/MongoDB) no pudo ejecutarse (servicio inaccesible en `localhost:8000`) y dos cambios del assessment (`retriever.py` para `TC-B03`/`TC-B04` y `domain_filter.py` para `TC-A02`) siguen abiertos.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | `Invoke-WebRequest -Uri "http://localhost:8000/health"` (previo a `POST /agent/query` para `TC-A01..A03`, `TC-B01..B04`) | not-run | Servicio no disponible en `localhost:8000` (timeout); no se pudo reproducir la batería AC end-to-end contra Qdrant/Ollama/MongoDB. |
| New / updated tests | `.venv\Scripts\pytest.exe tests/unit/test_spell_formatter.py tests/unit/test_csv_mongo_tool.py -k "ac_cases or cataclismo_alone or explicit_no_csv_needed or unanchored_spells_json_fallback or preserves_qdrant_and_invokes_llm" -v` | pass | `6 passed, 28 deselected` (0.43s). |
| Targeted regression suite | `.venv\Scripts\pytest.exe tests/unit/test_spell_formatter.py tests/unit/test_csv_mongo_tool.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_domain_filter.py -q` | fail (pre-existing) | `91 passed, 2 failed`: `test_ingest_csv_directory_imports_real_manual_csvs` espera `strength_skills` (CSV actual: `cat_logo_de_habilidades_de_fuerza.csv`) y `test_generation_and_fidelity_never_see_history` busca `"dm-ai"` (prompt actual: `"Mímir"`). Ambos ajenos al diff. |
| Broader unit suite | `.venv\Scripts\pytest.exe tests/unit/ -q --ignore=tests/unit/test_csv_mongo_tool.py --ignore=tests/unit/test_rules_rag_subgraph.py` | fail (pre-existing) | `251 passed, 4 failed`: desalineaciones previas en `test_langgraph_flow.py` (`"NUNCA rellenes vacíos"`, truncado/sources) y `test_v4_features.py` (encabezado de tabla y `"Explícame Bola de fuego"`). Ninguno causado por los archivos modificados en este fix. |
| Lint / type-check | `.venv\Scripts\ruff.exe --version`; `.venv\Scripts\mypy.exe --version` | not-run | Ni `ruff` ni `mypy` están instalados en `agent/.venv` ni configurados en `agent/pyproject.toml`. |
| Diff review | `git diff --stat` e inspección de los 5 archivos fuente modificados | pass | Cambios acotados a `spell_formatter.py`, `csv_mongo_tool.py`, `state.py`, `subgraph.py` y `prompts.py` sin efectos colaterales evidentes. |

## Output Excerpts

- **New / updated tests**:
  ```text
  tests/unit/test_spell_formatter.py::test_is_analytical_or_rules_query_matches_ac_cases_and_preserves_legitimate_spell_queries PASSED [ 16%]
  tests/unit/test_csv_mongo_tool.py::test_ranking_hint_re_does_not_match_cataclismo_alone PASSED [ 33%]
  tests/unit/test_csv_mongo_tool.py::test_resolve_query_with_status_respects_explicit_no_csv_needed_without_fallbacks PASSED [ 50%]
  tests/unit/test_csv_mongo_tool.py::test_resolve_query_with_status_blocks_unanchored_spells_json_fallback_on_rules_query PASSED [ 66%]
  tests/unit/test_csv_mongo_tool.py::test_rules_rag_subgraph_preserves_qdrant_and_invokes_llm_on_tc_b02_and_tc_b04[Lanzo un conjuro de 3 acciones...] PASSED [ 83%]
  tests/unit/test_csv_mongo_tool.py::test_rules_rag_subgraph_preserves_qdrant_and_invokes_llm_on_tc_b02_and_tc_b04[Uso un hechizo defensivo...] PASSED [100%]
  ================ 6 passed, 28 deselected, 17 warnings in 0.43s ================
  ```
- **Targeted regression suite**:
  ```text
  FAILED tests/unit/test_csv_mongo_tool.py::test_ingest_csv_directory_imports_real_manual_csvs
  FAILED tests/unit/test_rules_rag_subgraph.py::test_generation_and_fidelity_never_see_history
  2 failed, 91 passed, 17 warnings in 1.49s
  ```
- **Broader unit suite**:
  ```text
  FAILED tests/unit/test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources
  FAILED tests/unit/test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context
  FAILED tests/unit/test_v4_features.py::test_format_spell_list_summary_table
  FAILED tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
  4 failed, 251 passed, 18 warnings in 6.73s
  ```
- **Live endpoint check**:
  ```text
  UNREACHABLE: La operación sobrepasó el tiempo de espera.
  ```

## Residual Risks

- **Reproducción end-to-end pendiente**: con el agente apagado, no se validó el comportamiento real de `MongoCsvTool` + Qdrant + Ollama sobre `TC-A01..A03` y `TC-B01..B04`, ni los nuevos campos del evento `rules_rag` (`sources`, `qdrant_chunks_used`, `csv_rows_used`, `csv_planner_status`).
- **Recuperación RRF sin recalibrar (`TC-B03` / `TC-B04`)**: `agent/src/dmai_agent/rag/retriever.py` no fue modificado; el umbral `score_threshold=0.48` sobre RRF puede seguir devolviendo fragmentos tangenciales (`forma druídica`) o descartando contexto en rango 2 (`0.333`).
- **Política abierta en `TC-A02` y `TC-A03`**: `domain_filter.py` sigue aplicando cutoff total ante menciones de `D&D 5e`; falta confirmación de producto sobre si mantener el cutoff (ajustando el AC) o habilitar respuesta parcial.
- **Tests unitarios desactualizados**: 6 fallos preexistentes en `tests/unit/` dificultan usar la suite completa como gate verde de CI.

## Recommendation

Mantener el bug abierto (estado **partial**): levantar el servicio del agente junto con Qdrant, MongoDB y Ollama para reejecutar la batería AC `TC-A01..A03` y `TC-B01..B04` contra `POST /agent/query` revisando los nuevos campos de observabilidad de `rules_rag`. Resolver después las decisiones pendientes de `assessment.md` (`retriever.py` RRF vs. similitud coseno/reranker para `TC-B03`/`TC-B04` y política de `TC-A02`/`TC-A03`) antes de cerrar el bug.
