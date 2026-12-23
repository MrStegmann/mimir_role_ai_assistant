# Bug Verification: Error aritmético, autocontradicción y rechazo innecesario en ejemplos de daño masivo (`rules_rag`)

- **Slug**: rules-rag-numeric-contradiction
- **Tested**: 2026-12-22T23:43:22+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

Las pruebas unitarias y de integración de `rules_rag` pasan (incluido el nuevo test de regresión que verifica el rechazo de una comparación invertida `7 > 5` y autocontradicción en `verify_fidelity`, y la inyección de las nuevas directrices en `generate_draft`). Sin embargo, la reproducción real end-to-end contra Ollama/Qdrant con la consulta `"ponme un ejemplo de daño masivo"` no pudo ejecutarse porque ambos servicios locales estaban inactivos; además, apareció un fallo no relacionado en `test_rules_rag_score_threshold_stays_048_when_unset` (`0.25 != 0.48`).

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) | Consulta `"ponme un ejemplo de daño masivo"` contra `RulesRAGSubgraph` con Ollama (`127.0.0.1:11434`) y Qdrant (`127.0.0.1:6333`) | skipped | Ambos servicios locales devolvieron timeout al comprobar disponibilidad (`OLLAMA=DOWN`, `QDRANT=DOWN`). |
| New / updated tests | `uv run --directory agent pytest tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_generation.py -v` | pass | `26 passed, 17 warnings in 0.46s`. |
| Regression suite (unit) | `uv run --directory agent pytest tests/unit -k rules_rag -v` | fail | `169 passed, 1 failed` (`test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset`, fallo en `effective_rules_rag_score_threshold == 0.48`, ajeno al diff de este fix). |
| Regression suite (integration) | `uv run --directory agent pytest tests/integration/test_rules_rag_subgraph_integration.py -v` | pass | `8 passed, 18 warnings in 0.64s`. |
| Lint / type-check | `ruff` / `mypy` | not-run | Ninguna de las dos herramientas está instalada en el entorno (`ruff: None mypy: None`). |

## Output Excerpts

- New / updated tests:
  `26 passed, 17 warnings in 0.46s`
- Unit regression suite (`-k rules_rag`):
  `FAILED tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset`
  `AssertionError: assert 0.25 == 0.48`
  `1 failed, 169 passed, 213 deselected, 17 warnings in 2.56s`
- Integration regression suite:
  `8 passed, 18 warnings in 0.64s`
- Service availability check:
  `OLLAMA=DOWN (La operación sobrepasó el tiempo de espera.)`
  `QDRANT=DOWN (La operación sobrepasó el tiempo de espera.)`
- Lint / type-check availability:
  `ruff: None mypy: None`

## Residual Risks

- La eficacia real del endurecimiento de `prompts.py` (`rules_rag_v3`) y de la ampliación de `checks` (`max_length=8`, `_FIDELITY_NUM_PREDICT=1024`) **no** ha sido verificada todavía contra el modelo local de Ollama con `docs/manual/gu_a_oficial_de_heridas_y_sanaci_n_v1_0.md` indexado en Qdrant.
- El fix no incluye un validador determinista en Python para desigualdades ni activa `think=True`; modelos locales pequeños con `think=False` podrían seguir cometiendo errores de comparación numérica o autocontradicción.
- Aumentar `_FIDELITY_NUM_PREDICT` de `768` a `1024` y `checks` de `5` a `8` no ha sido medido en latencia real frente a `verify_timeout_seconds`.
- `tests/unit/test_harness_security.py::test_rules_rag_score_threshold_stays_048_when_unset` falla actualmente por desajuste en `effective_rules_rag_score_threshold` (`0.25` vs `0.48`), fuera del alcance de `prompts.py` y `fidelity.py`.

## Recommendation

Mantener abierto (**partial**) hasta levantar Ollama y Qdrant y ejecutar la reproducción real con `"ponme un ejemplo de daño masivo"`, confirmando en la respuesta y en el log de `rules_rag` que no hay rechazo innecesario, que `10 - 3 = 7 > 5` deriva en Herida Leve sin autocontradicción, que el auditor rechaza borradores con desigualdades invertidas y que la latencia respeta el timeout. Revisar por separado el fallo preexistente de `test_rules_rag_score_threshold_stays_048_when_unset`.
