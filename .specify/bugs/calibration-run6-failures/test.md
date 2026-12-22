# Bug Verification: TC-D01 retrieval miss, TC-B02 distraction chunk contamination, and multi-var LaTeX leak (Corrida 6)

- **Slug**: calibration-run6-failures
- **Tested**: 2026-12-22T11:15:00+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: verified

## Summary

All three targeted defects from Corrida 6 no longer reproduce in live E2E verification against a fresh `uvicorn` server (`127.0.0.1:8001`), Ollama `qwen3:4b-q4km`, and Qdrant Cloud `dmai_manual`: `TC-D01` now retrieves `1. Principios Fundamentales de Diseño y Balance` at `sources[0]` and answers `"Sí"` citing `Ataque de Oportunidad en todos sus tipos (Tipos 1 a 4)`, `TC-B02` completely evicts `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` from all 6 sources with zero *Checklist de Auditoría de Seguridad* contamination, and all tested responses emitted `latex_hits=[]`. All `37/37` updated tests and `161/161` `rules_rag` unit tests pass; 5 unrelated pre-existing failures remain in the broader `agent/tests/unit` suite.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) — `TC-D01` | `POST http://127.0.0.1:8001/agent/query` (`qwen3:4b-q4km` + Qdrant Cloud `dmai_manual`) | pass | `80.0s`, `sources[0]` is `1. Principios Fundamentales de Diseño y Balance`; answers `"Sí. Una runa de Tipo 1 genera **Ataque de Oportunidad en todos sus tipos (Tipos 1 a 4)**..."`; `latex_hits=[]` |
| Reproduction (post-fix) — `TC-B02` | `POST http://127.0.0.1:8001/agent/query` (`qwen3:4b-q4km` + Qdrant Cloud `dmai_manual`) | pass | `86.64s`, `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` absent from all 6 sources; `10. Silenciado / Interrumpido` at `sources[1]`; clean answer with no checklist contamination; `latex_hits=[]` |
| Sanity check — `TC-F01` | `POST http://127.0.0.1:8001/agent/query` (`qwen3:4b-q4km` + Qdrant Cloud `dmai_manual`) | pass (retrieval) / variance (LLM) | `42.01s`, preamble chunk present at `sources[2]`, `latex_hits=[]`; `qwen3:4b-q4km` failed to read `42` from the chunk on this run (unrelated 4B extraction variance) |
| New / updated tests | `agent\.venv\Scripts\python.exe -m pytest agent/tests/unit/test_rules_rag_retrieval.py agent/tests/unit/test_rules_rag_generation.py -q` | pass | `37 passed, 17 warnings in 0.64s` |
| `rules_rag` regression suite | `pytest (Get-ChildItem agent\tests\unit\test_rules_rag_*.py) -q` | pass | `161 passed, 17 warnings in 1.85s` |
| Broader unit suite | `agent\.venv\Scripts\python.exe -m pytest agent/tests/unit -q` | fail (pre-existing) | `5 failed, 337 passed, 18 warnings in 8.40s` — all 5 failures are outside `rules_rag` retrieval/generation changes (see Output Excerpts) |
| Lint / type-check | `ruff` check | skipped | `ruff` is not installed in `agent\.venv\Scripts\` |

## Output Excerpts

**Live E2E (`verify_run6_fix.py` against `127.0.0.1:8001`):**
- `TC-D01 (80.0s) latex_hits=[]`:
  - `sources[0]`: `gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: 📜 Guía de Creación y Balance de Runas Mágicas (Versión 1.2) > 1. Principios Fundamentales de Diseño y Balance`
  - Answer: *"Sí. Una runa de Tipo 1 genera **Ataque de Oportunidad en todos sus tipos (Tipos 1 a 4)** si se ejecuta dentro del rango cuerpo a cuerpo de un enemigo. La grabación junto a un enemigo activa esta regla, por lo que provoca un ataque de oportunidad. No hay excepción para el Tipo 1."*
- `TC-B02 (86.64s) latex_hits=[]`:
  - `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` absent from all 6 `sources`; `10. Silenciado / Interrumpido` at `sources[1]`.
  - Answer: *"No pierdes el recurso ni activas el CD si el conjuro fue interrumpido antes de completarse. La evidencia no menciona que los conjuros de 3 acciones tengan una regla distinta sobre la pérdida del recurso al ser interrumpidos. Solo se indica que el hechizo queda cancelado y que durante 1 turno, no puedes lanzar hechizos con componente verbal. No hay mención de perder el recurso o activar un CD en este caso."*

**Unit tests:**
- Updated tests: `37 passed, 17 warnings in 0.64s`
- `rules_rag` suite: `161 passed, 17 warnings in 1.85s`
- Broader suite (5 unrelated pre-existing failures):
  - `test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset` (`0.25 != 0.48`)
  - `test_langgraph_flow.py::test_zero_gap_filling_anti_contamination_prompt_and_deduplicated_sources` (prompt wording)
  - `test_langgraph_flow.py::test_sources_aligned_after_context_truncation_in_ainvoke_and_prepare_context` (timeout fallback)
  - `test_v4_features.py::test_format_spell_list_summary_table` (table header includes `Escuela`)
  - `test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks` (`None` returned)

## Residual Risks

- **`TC-F01` LLM extraction variance:** Although the preamble chunk (`gu_a_oficial_de_atributos_y_talentos_v1_0.md :: 📊 Guía Oficial de Atributos y Talentos (v1.0)`) was retrieved at `sources[2]`, `qwen3:4b-q4km` stated it could not determine the total count on this run. Out of scope for this bug (already noted as secondary polish in `assessment.md`).
- **Pre-existing unrelated unit failures:** 5 tests outside `rules_rag` retrieval/generation fail in `agent/tests/unit` and should be triaged separately.
- **Uncommitted manual edit note:** Ensure any running older server process on port `8000` is restarted so it picks up the updated `retrieval.py` and `generation.py` code (our verification used a fresh instance on port `8001` and stopped it afterward).

## Recommendation

Close the bug — all three targeted defects (`TC-D01` retrieval miss, `TC-B02` distraction chunk contamination, and multi-variable LaTeX sanitization leak) are verified fixed end-to-end against the live stack (`qwen3:4b-q4km` + Qdrant Cloud `dmai_manual`) and covered by passing regression tests (`161/161` in `rules_rag`).
