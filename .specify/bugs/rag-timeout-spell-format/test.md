# Bug Verification: Timeouts en inferencia, contaminación de hechizos y hardening de api-agent

- **Slug**: rag-timeout-spell-format
- **Tested**: 2026-12-17T14:00:00+01:00
- **Assessment**: ./assessment.md
- **Fix**: ./fix.md
- **Result**: partial

## Summary

La contaminación de hechizos por chunks de Qdrant (F-02), el envío de `think=False` y `num_predict=1024` en generación (F-03), los nuevos defaults de timeout y la restricción de puerto `127.0.0.1:8000:8000` en `docker-compose.yml` (F-05) se validaron correctamente con 251 pruebas unitarias en verde. Sin embargo, la reproducción en vivo contra `rol-qwen3:latest` en el entorno de producción/Docker (F-01) no se ejecutó en esta sesión, por lo que el resultado queda en `partial` hasta validar la latencia real tras actualizar el `.env` del servidor.

## Checks Performed

| Check | Command / Action | Result | Notes |
|-------|------------------|--------|-------|
| Reproduction (post-fix: F-02 spell contamination) | `agent\.venv\Scripts\pytest.exe agent/tests/unit/test_rules_rag_subgraph.py agent/tests/unit/test_v4_features.py -v` | pass | `test_single_csv_spell_not_contaminated_by_qdrant_chunks` y `test_try_format_spell_response_ignores_qdrant_chunks` verifican el aislamiento de 1 hechizo CSV frente a chunks de Qdrant. |
| Reproduction (post-fix: F-01 live Ollama timeout) | Consulta en vivo a `api-agent` / `rol-qwen3:latest` | skipped | Requiere entorno Docker/Ollama en ejecución y actualización del `.env` de despliegue. |
| Reproduction (post-fix: F-05 port binding) | Inspección de `docker-compose.yml` (línea 40), `config.py` (líneas 201–215) y `.env.example` (líneas 25–38) | pass | `api-agent` ligado a `127.0.0.1:8000:8000`; timeouts configurados a `120` / `20.0` / `45.0`. |
| New / updated tests | `agent\.venv\Scripts\pytest.exe agent/tests/unit/test_rules_rag_subgraph.py agent/tests/unit/test_rules_rag_contracts.py agent/tests/unit/test_ollama_client.py agent/tests/unit/test_v4_features.py -v` | pass | 62 passed, 17 warnings in 1.00s. |
| Regression suite | `agent\.venv\Scripts\pytest.exe agent/tests/unit` | pass | 251 passed, 18 warnings in 6.34s. |
| Lint / type-check | Comprobación de `agent/pyproject.toml` y `agent/.venv/Scripts` | not-run | No hay linter ni type-checker (`ruff`, `mypy`, `flake8`) configurado ni instalado en el entorno virtual. |

## Output Excerpts

```text
agent\.venv\Scripts\pytest.exe agent/tests/unit/test_rules_rag_subgraph.py agent/tests/unit/test_rules_rag_contracts.py agent/tests/unit/test_ollama_client.py agent/tests/unit/test_v4_features.py -v
======================= 62 passed, 17 warnings in 1.00s =======================
```

```text
agent\.venv\Scripts\pytest.exe agent/tests/unit
====================== 251 passed, 18 warnings in 6.34s =======================
```

## Residual Risks

- La latencia real de `rol-qwen3:latest` en el servidor de producción (F-01) no fue medida tras el cambio a `think=False` y `num_predict=1024`; los timeouts ampliados (`120s` / `20s` / `45s`) y el `.env` de producción deben verificarse en el entorno desplegado.
- No se ejecutaron pruebas de integración contra Qdrant, MongoDB ni Ollama reales, ni análisis estático (`ruff`/`mypy`) al no estar configurados en el proyecto.

## Recommendation

Hold — las correcciones unitarias, de formateo de hechizos y de hardening de puertos están verificadas en local (`251 passed`), pero es necesario actualizar el `.env` del servidor con `LLM_GENERATION_TIMEOUT_SECONDS=120`, `RULES_RAG_REWRITE_TIMEOUT_SECONDS=20.0` y `RULES_RAG_VERIFY_TIMEOUT_SECONDS=45.0`, reiniciar `api-agent` y ejecutar una batería real contra `rol-qwen3:latest` antes de cerrar definitivamente el bug.
