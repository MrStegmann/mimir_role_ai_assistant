# Bug Verification: Falso positivo `out_of_domain_general` en preguntas de reglas de combate

- **Slug**: out-of-domain-false-positive
- **Tested**: 2026-12-19T23:08:00+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

El síntoma original ya no se reproduce: la consulta reportada es aceptada por `RulesDomainFilter.classify` (`accepted=True`, `reason_code="accepted_rules_query"`) y atraviesa `RulesRAGSubgraph.ainvoke` sin disparar `out_of_domain_cutoff` (`decision="llm_generated"`, `llm_invoked=True`, `evidence_count=1`). Todas las pruebas unitarias e de integración de `rules_rag` pasan; se marca como `partial` porque (1) la validación contra Qdrant real (`score_threshold: 0.015`) para consultas genéricas bajo la nueva política fail-open no se ejecutó y (2) existe 1 fallo no relacionado en la suite unitaria completa (`test_v4_features.py`).

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix) — `RulesDomainFilter` | `uv run python -c "... RulesDomainFilter().classify(q, has_history=False) ..."` (en `agent/`) | pass | Consulta exacta del reporte devuelve `accepted=True`, `reason_code="accepted_rules_query"`, `rejected_terms=[]`. |
| Reproduction (post-fix) — `RulesRAGSubgraph` | `uv run python -c "... build_rules_rag_subgraph(...).ainvoke({'session_key': 'discord:thread:repro', 'query': q}) ..."` (en `agent/`, con retriever/LLM simulados) | pass | `decision="llm_generated"`, `llm_invoked=True`, `evidence_count=1` (no corta con `out_of_domain_cutoff`). |
| New / updated tests | `uv run pytest tests/unit/test_rules_rag_domain_filter.py -q` (en `agent/`) | pass | `32 passed, 17 warnings in 0.39s`. |
| Regression suite (`rules_rag` unit) | `uv run pytest tests/unit -k "rules_rag" -q` (en `agent/`) | pass | `123 passed, 144 deselected, 17 warnings in 1.95s`. |
| Regression suite (`rules_rag` integration) | `uv run pytest tests/integration/test_rules_rag_subgraph_integration.py -q` (en `agent/`) | pass | `8 passed, 18 warnings in 0.62s` (Qdrant en memoria). |
| Regression suite (full unit) | `uv run pytest tests/unit -q` (en `agent/`) | fail | `1 failed, 266 passed, 18 warnings in 7.53s`. Fallo en `tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks` (no relacionado con `domain_filter.py`). |
| Live Qdrant `evidence_gate` | End-to-end contra instancia Qdrant real | skipped | Requiere Qdrant real con corpus indexado; no se ejecutó en este entorno. |
| Lint / type-check | `uv run ruff --version` / `uv run mypy --version` (en `agent/`) | not-run | Ni `ruff` ni `mypy` están instalados ni configurados en `agent/pyproject.toml`. |

## Output Excerpts

Reproducción directa en `RulesDomainFilter`:
```text
{'accepted': True, 'reason_code': 'accepted_rules_query', 'rationale': 'La consulta no coincide con patrones de exclusión explícitos; se delega al evidence_gate de Qdrant.', 'rejected_terms': []}
```

Reproducción en `RulesRAGSubgraph` (retriever y LLM simulados):
```text
{'decision': 'llm_generated', 'domain_reason': None, 'llm_invoked': True, 'evidence_count': 1, 'response': 'Al retirarse sin destrabarse se provoca un Ataque de Oportunidad.'}
```

Tests actualizados (`test_rules_rag_domain_filter.py`):
```text
32 passed, 17 warnings in 0.39s
```

Suite de regresión `rules_rag`:
```text
123 passed, 144 deselected, 17 warnings in 1.95s
8 passed, 18 warnings in 0.62s
```

Suite unitaria completa (`tests/unit`):
```text
FAILED tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks
1 failed, 266 passed, 18 warnings in 7.53s
```

## Residual Risks

- **Umbral del `evidence_gate` en Qdrant real**: Al delegar al `evidence_gate` todas las consultas sin patrones de exclusión explícitos, preguntas triviales o genéricas (p. ej. «¿Qué hora es?», «Cuéntame un chiste.») ahora consumen una búsqueda en Qdrant. Con el `score_threshold: 0.015` observado en el trace original, no está verificado que el `evidence_gate` descarte de forma fiable esas consultas contra el corpus real.
- **Fallo preexistente/no relacionado en `tests/unit`**: `tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks` falla en `assert md is not None` (evalúa `try_format_spell_response`, ajeno a `domain_filter.py`). Conviene revisarlo por separado.
- **Sin análisis estático automatizado**: No hay `ruff` ni `mypy` configurados en `agent/pyproject.toml`.

## Recommendation

Mantener en espera de verificación rápida contra Qdrant real antes de cerrar definitivamente: el falso positivo de `out_of_domain_general` está resuelto tanto en `RulesDomainFilter` como en `RulesRAGSubgraph`, pero conviene confirmar en staging/entorno real que el `evidence_gate` con `score_threshold: 0.015` filtra adecuadamente consultas genéricas y revisar por separado el fallo no relacionado en `test_v4_features.py`.
