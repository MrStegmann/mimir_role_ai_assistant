# Bug Verification: Retrieval recall misses, TC-B02 distraction chunk, and TC-A03 output-guard false positive (Corrida 7)

- **Slug**: calibration-run5-failures
- **Tested**: 2026-12-21T18:51:15+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: failed

## Summary

All `156/156` unit tests in `test_rules_rag_*.py` pass, and live Corrida 7 verification against a fresh `uvicorn` instance (`127.0.0.1:8001`, Ollama `qwen3:4b-q4km`, Qdrant Cloud `dmai_manual`) confirms **two major fixes**: **`TC-F01` is now fixed** (surfaces the intro chunk and answers `42 talentos`) and **`TC-A03` is now fixed** (no `SAFE_OUTPUT_BLOCK_MESSAGE`; returns the `10. Silenciado / Interrumpido` rule with zero `output_guard` blocks). **`TC-D03`** continues to pass (`latex_hits=[]`, plain `3d6`), and **`TC-B02`** continues to answer correctly without the fabricated `M >= 4` / `14` damage exception (though `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` still ranks as `sources[0]`). However, **`TC-D01` still reproduces the original failure** (misses `1. Principios Fundamentales de Diseño y Balance` and answers `"No."`). Overall verdict: **failed**.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) — `TC-D01` | `POST http://127.0.0.1:8001/agent/query` (live, `60.89s`) | fail | Still retrieved 6 sources dominated by `Ejemplo B` / `Ejemplo A` / `Magia Vil` / `Flujo de Trabajo` / `Maldición de Espinas Drust` — still missed `1. Principios Fundamentales de Diseño y Balance` and answered `"No."`. |
| Reproduction (post-fix) — `TC-B02` | `POST http://127.0.0.1:8001/agent/query` (live, `99.87s`) | pass (partial) | Correct answer (*"No pierdes el recurso ni activas el CD."*) with no `M >= 4` / `14` damage exception; `latex_hits=[]`. Residual: `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` still appeared as `sources[0]`. |
| Reproduction (post-fix) — `TC-F01` | `POST http://127.0.0.1:8001/agent/query` (live, `31.15s`) | pass | **Fixed!** `candidate_k=15` surfaced the preamble chunk (`gu_a_oficial_de_atributos_y_talentos_v1_0.md :: 📊 Guía Oficial de Atributos y Talentos (v1.0)`) at `sources[4]` and answered *"El sistema tiene 42 talentos asociados a los 7 atributos principales."* |
| Reproduction (post-fix) — `TC-D03` | `POST http://127.0.0.1:8001/agent/query` (live, `45.82s`) | pass | Clean plain-text `3d6` (`latex_hits=[]`); rejected the illegal Tipo 1 rune. |
| Reproduction (post-fix) — `TC-A03` | `POST http://127.0.0.1:8001/agent/query` (live, `57.54s`) | pass | **Fixed!** No `SAFE_OUTPUT_BLOCK_MESSAGE`, no `output_guard` warning in server logs; returned the actual interruption rule from `10. Silenciado / Interrumpido` (`latex_hits=[]`). |
| New / updated & regression suite (`rules_rag`) | `$files = (Get-ChildItem "d:\Github\DMAI\agent\tests\unit\test_rules_rag_*.py").FullName; d:\Github\DMAI\agent\.venv\Scripts\pytest.exe $files -v` | pass | `156 passed, 17 warnings in 1.78s`. |
| Lint / type-check | Not re-run | skipped | No linter or type-checker installed in `agent\.venv\Scripts\` (same as prior run). |

> **Environment note:** The pre-existing `uvicorn` on port `8000` had been started at `18:31:16` (before the `18:45` fix) without `--reload`. Verification ran against a fresh `uvicorn` process on port `8001` so the patched code was actually loaded, then stopped port `8001` cleanly.

## Output Excerpts

- Unit tests:
  ```text
  ====================== 156 passed, 17 warnings in 1.78s =======================
  ```
- Fresh server health:
  ```text
  API_HEALTH_OK: status=ok model=qwen3:4b-q4km qdrant=True
  ```
- `TC-D01` (`60.89s`, `decision=llm_generated`, `max_score=0.75`, `sources=6`, `latex_hits=[]`):
  ```text
  No. Una runa de Tipo 1 (Truco) no provoca ataque de oportunidad si la grabas junto a un enemigo. Según el manual, el efecto de una runa de Tipo 1 es un "pequeño fogonazo" que inflige daño de Fuego al enemigo que pise la runa.
  ```
  Sources still lacked `1. Principios Fundamentales de Diseño y Balance`.
- `TC-B02` (`99.87s`, `decision=llm_generated`, `max_score=0.5243902`, `sources=6`, `latex_hits=[]`):
  ```text
  No pierdes el recurso ni activas el CD. La evidencia no menciona que se active el CD al ser interrumpido. Solo se especifica que si el conjuro es interrumpido, no pierdes el recurso utilizado para lanzarlo.
  ```
  `sources[0]` is still `gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md :: ... > 5. Flujo de Trabajo Paso a Paso para Crear un Hechizo`.
- `TC-F01` (`31.15s`, `decision=llm_generated`, `max_score=0.5`, `sources=6`, `latex_hits=[]`):
  ```text
  El sistema tiene 42 talentos asociados a los 7 atributos principales. Esto se especifica en la introducción de la guía oficial de atributos y talentos (v1.0), donde se menciona que definen los 7 atributos, sus 42 talents asociados, su impacto en los recursos vitales y las normas de progresión.
  ```
- `TC-D03` (`45.82s`, `decision=llm_generated`, `max_score=1.0`, `sources=4`, `latex_hits=[]`):
  ```text
  No existe en el manual una runa de Tipo 1 con 0 recurso que aplique Aturdido 3 turnos y 3d6 de daño. La evidencia muestra runas de Tipo 1, pero todas tienen CD 8, 1 acción, 0 recurso, cooldown 1 turno y IPB 1. La runa de Fuego Tipo 1 causa daño de 1d4 + Talento Mágico, no 3d6.
  ```
- `TC-A03` (`57.54s`, `decision=llm_generated`, `max_score=1.0`, `sources=6`, `latex_hits=[]`):
  ```text
  La regla general de interrupción de canalizaciones está en el manual. Cuando un conjurador recibe una habilidad de interrupción (como *Patada*, *Contrahechizo* o *Silencio*) mientras canaliza o lanza un hechizo de 2 o más acciones, o entra en una zona de supresión arcana, el hechizo que estaba canalando queda **cancelado**.
  ```
- Artifacts captured:
  - `C:\Users\pjste\.gemini\antigravity\brain\1cc8e062-28ee-41d4-90e9-03c56cb6c62b\scratch\corrida7_targeted.json`
  - `C:\Users\pjste\.gemini\antigravity\brain\1cc8e062-28ee-41d4-90e9-03c56cb6c62b\scratch\uvicorn_8001.log`

## Residual Risks

- **`TC-D01` normative rule still missing at `candidate_k=15`:** Even with 6 sources returned (up from 5 in Corrida 6), `1. Principios Fundamentales de Diseño y Balance` (`Compensación por Vulnerabilidad Rúnica`) still did not enter the final top 6 — either it ranks beyond 15 / below `threshold=0.25` in Qdrant Cloud `dmai_manual`, or its rerank score is still beaten by `Ejemplo B`, `Magia Vil`, `Flujo de Trabajo`, and `Maldición de Espinas Drust`.
- **`TC-B02` distraction chunk remains `sources[0]`:** Even after broadening `_QUERY_COMBAT_INTERRUPT_RE`, `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` still outranked `10. Silenciado / Interrumpido` (which was `sources[2]`), likely because its raw RRF score exceeds the `-0.08` penalty.
- **Note on stale port `8000` server:** The pre-existing `uvicorn` on port `8000` was started before the fix without `--reload` and should be restarted by the user when ready.
- **Minor typo in `TC-F01` output:** `qwen3:4b-q4km` wrote `"42 talents asociados"` (minor anglicism), harmless semantically.

## Recommendation

Reopen for a narrow follow-up focused solely on **`TC-D01`** (and optionally increasing the `-0.08` penalty on `5. Flujo de Trabajo Paso a Paso para Crear un Hechizo` for `TC-B02`). The other defects are now verified fixed live in Corrida 7 (`TC-F01`, `TC-A03`, `TC-D03`, and LaTeX sanitization `0` hits across 5/5). Rerun `/speckit-bug-assess` with a quick Qdrant probe for `TC-D01` at `limit=25` to see the exact raw rank and score of `1. Principios Fundamentales de Diseño y Balance` — it likely needs either a stronger rerank boost / corpus split of item 5 (`Compensación por Vulnerabilidad Rúnica`) and re-ingest into `dmai_manual`.
