# Bug Fix: Timeouts en inferencia, contaminación de hechizos y hardening de api-agent

- **Slug**: rag-timeout-spell-format
- **Fixed**: 2026-12-17
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Se aisló el formateo determinista de hechizos para que solo procese filas estructuradas de `MongoCsvTool` y no mezcle una coincidencia exacta de 1 hechizo con chunks de Qdrant. Además, se fijó `think=False` y `num_predict=1024` en `generate_draft`/`regenerate_once`, se alinearon los timeouts en `config.py` y `.env.example`, se reforzó `GENERATION_SYSTEM_PROMPT` y se restringió el puerto `8000` de `api-agent` a `127.0.0.1` en `docker-compose.yml`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/spell_formatter.py` | modified | Añadidos `is_spell_list_query` e `is_structured_csv_spell` para exigir origen CSV (`mongodb_csv_` o `.csv ::` con `Nombre` y `Tipo`), excluyendo chunks narrativos/tabulares de Qdrant en `try_format_spell_response`. |
| `agent/src/dmai_agent/graph/rules_rag/subgraph.py` | modified | En `_node_retrieve_merge`, cuando `csv_items` devuelve exactamente 1 hechizo (`tipo == "hechizo"`) y la consulta no es de listado, no se mezcla con `qdrant_tail`. |
| `agent/src/dmai_agent/graph/rules_rag/generation.py` | modified | En `generate_draft` y `regenerate_once`, fijados `think=False`, `num_predict=1024`, `repeat_penalty=1.08` y `timeout_seconds=120.0`. |
| `agent/src/dmai_agent/config.py` | modified | Ajustados defaults: `llm_generation_timeout_seconds=120.0`, `rules_rag_rewrite_timeout_seconds=20.0`, `rules_rag_verify_timeout_seconds=45.0`. |
| `.env.example` | modified | Actualizados los valores recomendados de `LLM_GENERATION_TIMEOUT_SECONDS=120`, `RULES_RAG_REWRITE_TIMEOUT_SECONDS=20.0` y `RULES_RAG_VERIFY_TIMEOUT_SECONDS=45.0`. |
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | Reforzada la regla 3 contra extrapolaciones mecánicas no explícitas y añadida la regla 7 para uso de tablas Markdown compactas en comparativas/escalas. |
| `docker-compose.yml` | modified | Restringido el mapeo de puerto de `api-agent` a `127.0.0.1:8000:8000` (el acceso desde `backoffice-web` usa `proxy_pass http://api-agent:8000/admin/` en `backoffice/nginx.conf`). |
| `agent/tests/unit/test_rules_rag_subgraph.py` | modified | Verificado `think=False` y `num_predict=1024` en `generate_draft`, y añadido `test_single_csv_spell_not_contaminated_by_qdrant_chunks`. |
| `agent/tests/unit/test_v4_features.py` | modified | Añadido `test_try_format_spell_response_ignores_qdrant_chunks`. |

## Diff Highlights

```python
# agent/src/dmai_agent/graph/rules_rag/subgraph.py (_node_retrieve_merge)
is_single_spell_csv = (
    len(csv_items) == 1
    and getattr(csv_items[0].payload, "tipo", None) == "hechizo"
    and not is_spell_list_query(csv_query)
)
if is_single_spell_csv:
    merged_items = list(csv_items)
    merged_cap = 1
```

```python
# agent/src/dmai_agent/graph/rules_rag/generation.py (generate_draft)
        temperature=0.25,
        think=False,
        options={"num_predict": 1024, "repeat_penalty": 1.08, "top_k": 40, "top_p": 0.9},
```

## Tests Added or Updated

- `agent/tests/unit/test_rules_rag_subgraph.py::test_subgraph_forces_deterministic_temperature_for_every_llm_step` — Comprueba que `generate_draft` envía `think=False` y `options["num_predict"] == 1024`.
- `agent/tests/unit/test_rules_rag_subgraph.py::test_single_csv_spell_not_contaminated_by_qdrant_chunks` — Verifica que 1 fila exacta de `csv_tool` para `Bola de fuego` no se contamina con chunks de Qdrant (`evidence_count == 1`, `llm_invoked is False`, plantilla de 1 hechizo).
- `agent/tests/unit/test_v4_features.py::test_try_format_spell_response_ignores_qdrant_chunks` — Verifica que chunks de Qdrant con `tipo == "hechizo"`, `|` y `:` no se formatean como hechizos CSV.

## Local Verification

- Commands run: `agent\.venv\Scripts\pytest.exe agent/tests/unit/test_rules_rag_subgraph.py agent/tests/unit/test_rules_rag_contracts.py agent/tests/unit/test_ollama_client.py agent/tests/unit/test_v4_features.py` → `62 passed, 17 warnings in 1.14s`.
- Manual checks: Verificado en `backoffice/nginx.conf` que `/admin/` hace `proxy_pass http://api-agent:8000/admin/` por red interna Docker, por lo que restringir `127.0.0.1:8000:8000` en `docker-compose.yml` no rompe `backoffice-web`.

## Deviations from Assessment

None. Se mantuvo `verify_fidelity` activo (respetando FR-014) aplicando el ajuste preferido de `think=False`, `num_predict=1024` y ampliación de timeouts en lugar de la alternativa de desactivar la verificación.

## Follow-ups

- Actualizar el `.env` de despliegue en servidor con `LLM_GENERATION_TIMEOUT_SECONDS=120`, `RULES_RAG_REWRITE_TIMEOUT_SECONDS=20.0` y `RULES_RAG_VERIFY_TIMEOUT_SECONDS=45.0` y reiniciar `api-agent`.
- Ejecutar `/speckit-bug-test slug=rag-timeout-spell-format` para validar la resolución.
