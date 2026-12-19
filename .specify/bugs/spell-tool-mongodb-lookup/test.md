# Bug Verification: Unificar hechizos en MongoDB (`spells`) y blindar invocación de `MongoCsvTool`

- **Slug**: spell-tool-mongodb-lookup
- **Tested**: 2026-12-17T15:50:00+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

Las pruebas unitarias y de integración automatizadas confirman que todos los CSV de hechizos de `docs/manual/` se unifican en la colección `spells` (con deduplicación de `grimorio_de_hechizos_de_elune.csv`), que `MongoCsvTool.resolve_query_with_llm` recupera datos reales mediante fallback JSON/determinista aunque el LLM no emita `tool_calls`, y que `spell_formatter` ignora chunks de Qdrant sin generar fichas vacías; no obstante, no se ejecutó una reproducción en vivo contra MongoDB (`dmai_characters`) y Ollama (`/api/chat`), por lo que el resultado se registra como `partial`.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix, automated) | `uv run --directory agent pytest tests/unit/test_csv_mongo_tool.py tests/unit/test_v4_features.py tests/unit/test_ingest_cli.py -v` | pass | 21 passed in 0.68s (ingesta real de `docs/manual/` con `FakeAsyncMongoClient`, escuelas múltiples en `spells`, fallback sin `tool_calls`, y bloqueo de plantilla en chunks Qdrant). |
| Reproduction (post-fix, live DB/LLM) | `POST /admin/documents` + `POST /api/chat` contra MongoDB y Ollama reales | skipped | Requiere servicios externos en ejecución (MongoDB y Ollama) y reingesta en la BD activa `dmai_characters`. |
| New / updated tests | `uv run --directory agent pytest tests/unit/test_csv_mongo_tool.py tests/unit/test_v4_features.py tests/unit/test_ingest_cli.py -v` | pass | 21 passed in 0.68s. |
| Regression suite (unit) | `uv run --directory agent pytest tests/unit -q` | pass | 253 passed, 18 warnings in 6.67s. |
| Regression suite (rules_rag integration) | `uv run --directory agent pytest tests/integration/test_rules_rag_subgraph_integration.py -v` | pass | 7 passed, 18 warnings in 0.59s (Qdrant en memoria + `FakeAsyncMongoClient` + `ScriptedLLMClient`). |
| Lint / type-check | `uv run --directory agent ruff --version` / `mypy --version` | not-run | Ni `ruff` ni `mypy` están instalados en el entorno `agent`. |

## Output Excerpts

```text
21 passed, 18 warnings in 0.68s
```

```text
253 passed, 18 warnings in 6.67s
```

```text
7 passed, 18 warnings in 0.59s
```

## Residual Risks

- La instancia real de MongoDB (`dmai_characters`) puede conservar colecciones antiguas por escuela (`arcane_spells`, `shadow_spells`, `grimorio_de_hechizos_de_elune`, etc.) hasta que se realice la limpieza y reingesta de `docs/manual/`.
- El comportamiento con el modelo real de Ollama en `/api/chat` (latencia, formato real de `tool_calls` o texto plano) no se ha ejercitado en vivo en esta validación; se validó únicamente con mocks (`SilentToolLLM`, `ScriptedLLMClient`).
- No hay linter (`ruff`) ni type-checker (`mypy`) configurado/instalado en `agent` para verificación estática adicional.

## Recommendation

Hold — all automated unit and in-memory integration checks pass, but live end-to-end verification against MongoDB (`dmai_characters`) and Ollama (`/api/chat`) after re-ingesting `docs/manual/` and dropping legacy per-school spell collections is still required before closing the bug.
