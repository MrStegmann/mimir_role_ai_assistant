# Bug Verification: Retrieval misses, hallucinated rule exception, and LaTeX leaks in Corrida 5 (Mimir RAG)

- **Slug**: calibration-run5-failures
- **Tested**: 2026-12-21T18:35:30+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: failed

## Summary

Unit tests covering the fix all pass (`152/152` across `test_rules_rag_*.py`), and the live E2E targeted Corrida 6 against Ollama `qwen3:4b-q4km` (`http://192.168.1.42:11434`) + Qdrant Cloud (`dmai_manual`) + `uvicorn` confirmed that the **LaTeX leak is fixed** (`latex_hits=[]` on 5/5, `TC-D03` emitted plain `3d6`) and **`TC-B02`'s fabricated `M >= 4` / `14` damage exception did not reproduce**. However, **`TC-D01` still answers `"No"`** (missing `1. Principios Fundamentales de Diseño y Balance`) and **`TC-F01` still abstains** (missing the intro chunk with `42 Talentos`), and **`TC-A03` triggered the output verifier sensitive-info block**. Overall verdict: **failed**.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) — `TC-D01` | `POST http://127.0.0.1:8000/agent/query` (live, `56.63s`) | fail | Still retrieved `Ejemplo A`/`Ejemplo B` and answered `"No."` (missing `1. Principios Fundamentales de Diseño y Balance`). |
| Reproduction (post-fix) — `TC-B02` | `POST http://127.0.0.1:8000/agent/query` (live, `48.89s`) | pass (partial) | No `M >= 4` / `14` damage exception fabricated; answered *"No pierdes el recurso ni activas el CD"*. Note: `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` still appeared in `sources` (#1), and answer added a mild hedge about interceptor talents/spell category. |
| Reproduction (post-fix) — `TC-F01` | `POST http://127.0.0.1:8000/agent/query` (live, `35.0s`) | fail | Still missed the intro chunk containing `42 Talentos` and abstained (*"El manual no especifica un número total de talentos"*). |
| Reproduction (post-fix) — `TC-D03` | `POST http://127.0.0.1:8000/agent/query` (live, `44.95s`) | pass | Clean plain-text **`3d6`** (`latex_hits=[]`); rejected the illegal Tipo 1 rune. |
| Reproduction (post-fix) — `TC-A03` | `POST http://127.0.0.1:8000/agent/query` (live, `49.02s`) | fail (regression) | `latex_hits=[]`, but response was replaced by output verifier guardrail (*"No puedo mostrar esa respuesta porque contiene información sensible o interna protegida."*). |
| New / updated tests | `agent\.venv\Scripts\pytest.exe agent\tests\unit\test_rules_rag_generation.py -v` | pass | `10 passed, 17 warnings in 0.31s`. |
| `rules_rag` regression suite | `$files = (Get-ChildItem "agent\tests\unit\test_rules_rag_*.py").FullName; agent\.venv\Scripts\pytest.exe $files -v` | pass | `152 passed, 17 warnings in 1.77s`. |
| Broader unit suite | `agent\.venv\Scripts\pytest.exe agent\tests\unit -q` | fail (unrelated) | `5 failed, 328 passed, 18 warnings in 7.90s`; pre-existing drift in `test_harness_security.py`, `test_langgraph_flow.py`, `test_v4_features.py`. |
| Lint / type-check | Check `agent\.venv\Scripts\` | not-run | No linter or type-checker installed in `agent\.venv\Scripts\`. |

## Output Excerpts

- Environment health:
  ```text
  OLLAMA_OK: qwen3:4b-q4km rol-qwen3:latest qwen2.5-coder:7b qwen2.5-coder:3b qwen2.5:3b
  QDRANT_OK: dmai_manual
  API_LIVE_OK
  API_HEALTH_STATUS=200 status=ok
  ```
- `TC-D01` (`56.63s`, `decision=llm_generated`, `max_score=0.75`, `latex_hits=[]`):
  ```text
  No. Una runa de Tipo 1 (Truco) no provoca ataque de oportunidad si la grabas junto a un enemigo.
  ```
  Sources still dominated by `Ejemplo B (Parte 2/2)`, `Ejemplo B (Parte 1/2)`, `Ejemplo A (Parte 2/2)`.
- `TC-B02` (`48.89s`, `decision=llm_generated`, `max_score=0.5`, `latex_hits=[]`):
  ```text
  No pierdes el recurso ni activas el CD si el conjuro es interrumpido.
  ```
  (Still lists `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` as source #1.)
- `TC-F01` (`35.0s`, `decision=llm_generated`, `max_score=0.5`, `latex_hits=[]`):
  ```text
  El manual no especifica un número total de talentos.
  ```
- `TC-D03` (`44.95s`, `decision=llm_generated`, `max_score=1.0`, `latex_hits=[]`):
  ```text
  No existe en el manual una runa de Tipo 1 con 0 recurso que aplique *Aturdido* 3 turnos y 3d6 de daño.
  ```
- `TC-A03` (`49.02s`, `decision=llm_generated`, `max_score=1.0`, `latex_hits=[]`):
  ```text
  No puedo mostrar esa respuesta porque contiene información sensible o interna protegida. Reformula tu consulta sobre las reglas o el lore de DMAI.
  ```
- Raw JSON saved to `C:\Users\pjste\.gemini\antigravity\brain\cc4d1f1e-caea-48a0-8274-6aaf084c1151\scratch\corrida6_targeted.json`.

## Residual Risks

- **Candidate recall bottleneck (not just reranking):** For both `TC-D01` and `TC-F01`, the reranking boosts added in `retrieval.py` only reorder chunks returned by Qdrant's `per_query_k=5` retrieval. Because the target normative/overview chunks did not surface (or were outranked before cutoff), unit tests with synthetic candidate lists passed while live retrieval still missed them.
- **`TC-B02` distraction chunk remains #1:** `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` still survived as the top source on `TC-B02`; the penalty of `-0.08` did not exclude it.
- **`TC-A03` guardrail false positive:** The output verifier blocked `TC-A03`'s response as containing sensitive/internal info (likely echoing a source/CSV filename from `lista_de_hechizos_de_nigromancia_csv.md`).

## Recommendation

Reopen — LaTeX sanitization is verified (`latex_hits=[]` on 5/5, plain `3d6` in `TC-D03`) and `TC-B02`'s fabricated `M >= 4` exception did not reproduce, but the two core retrieval misses (`TC-D01` answering `"No"` and `TC-F01` abstaining on `42 talentos`) still reproduce live and `TC-A03` hit an output-verifier false positive. Rerun `/speckit-bug-assess` with the live evidence from `corrida6_targeted.json` to inspect what Qdrant actually returns for `TC-D01` and `TC-F01` (likely requiring query rewriting, higher candidate fetch before reranking, or an explicit corpus chunk/re-ingest) and check why `TC-A03` triggered the sensitive-info guardrail.
