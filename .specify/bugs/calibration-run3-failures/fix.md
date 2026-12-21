# Bug Fix: Fallos de verificación de fidelidad, sobre-rechazo y recuperación en Corrida 3 / 3b (Mimir RAG)

- **Slug**: calibration-run3-failures
- **Fixed**: 2026-12-21
- **Assessment**: ./assessment.md
- **Status**: partial

## Summary

Se aplicaron las correcciones P0, P1 y P2 del análisis de Corrida 3 / 3b: (P0) se desacopló el esquema wire enviado al LLM (`_FidelityAuditOutput` solo con `violations` y `notes`) de `FidelityVerdict`, derivando `supported = len(violations) == 0` en Python y subiendo `_MIN_REPAIR_TIMEOUT_SECONDS` a `15.0` s; (P1) se añadió una vista previa sanitizada y acotada de `unsupported_claims` (`unsupported_claims_preview`) en el log estructurado `rules_rag` cuando `supported=False` y se acotó `FIDELITY_SYSTEM_PROMPT` a fallos factuales críticos; y (P2) se aplicó `_rerank_score` antes del corte `[:total_k]` en `retrieve_and_merge` (manteniendo el orden descendente de `score` en `EvidenceBundle`), se añadió equivalencia léxica `AdO` ↔ `ataque de oportunidad`, y se amplió `_split_compound_query` para dividir por `\?\s*¿` (`TC-E03`) y comparativas de versión (`TC-F02`). Los ítems P3 (conteo de talentos en `docs/AC_Calibration.md` y tablas Markdown en `spell_formatter.py`) quedan pendientes de decisión del usuario sobre las preguntas abiertas del assessment.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/rules_rag/fidelity.py` | modified | Nuevo esquema wire `_FidelityAuditOutput` (`violations` máx. 3, `notes`, sin `supported`), derivación determinista de `supported` en `_to_verdict`, prompt de reparación actualizado y `_MIN_REPAIR_TIMEOUT_SECONDS = 15.0`. |
| `agent/src/dmai_agent/graph/rules_rag/prompts.py` | modified | `FIDELITY_SYSTEM_PROMPT` alineado al esquema `violations` y acotado a fallos factuales críticos (excluyendo paráfrasis fieles, tono y omisiones secundarias). |
| `agent/src/dmai_agent/graph/rules_rag/subgraph.py` | modified | Nuevo helper `_sanitize_unsupported_claims_preview` y campo `unsupported_claims_preview` en el log estructurado `rules_rag` cuando `supported=False`. |
| `agent/src/dmai_agent/graph/rules_rag/retrieval.py` | modified | Expansión léxica `AdO` ↔ `ataque de oportunidad`, mayor peso a encabezados normativos (`matriz`, `vulnerabilidad`, `regla general`, etc.) y penalización a `ejemplo [a-z]`; reranking aplicado antes del corte `[:total_k]` en `retrieve_and_merge`, conservando el invariante descendente de `score` en `EvidenceBundle`. |
| `agent/src/dmai_agent/graph/rules_rag/query_rewriting.py` | modified | `_COMPOUND_CLAUSE_SPLIT_RE` ahora divide por `\?\s*¿` (`TC-E03`) y nuevo `_split_version_comparison_query` para comparativas de versión (`TC-F02`). |
| `agent/tests/unit/test_rules_rag_fidelity.py` | modified | Pruebas actualizadas al esquema `violations`, rechazo del campo legado `supported`, verificación de propiedades del JSON schema y `_MIN_REPAIR_TIMEOUT_SECONDS == 15.0`. |
| `agent/tests/unit/test_rules_rag_retrieval.py` | modified | Nuevo test de reranking normativo pre-corte (`Ejemplo B` vs `1.5 Matriz Maestra de Vulnerabilidad` con `AdO`). |
| `agent/tests/unit/test_rules_rag_query_rewriting.py` | modified | Nuevos tests para split `? ¿` (`TC-E03`) y comparativa de versiones (`TC-F02`). |
| `agent/tests/unit/test_rules_rag_subgraph.py` | modified | Mocks de auditor actualizados a `violations` y nuevo test para `unsupported_claims_preview` truncado y sanitizado en el log estructurado. |
| `agent/tests/integration/test_rules_rag_subgraph_integration.py` | modified | Mock de `RouteResponder` actualizado al esquema wire `violations`. |
| `agent/tests/unit/test_csv_mongo_tool.py` | modified | Mocks de auditor actualizados al esquema wire `violations`. |

## Diff Highlights (optional)

```python
class _FidelityAuditOutput(BaseModel):
    """Wire-only LLM schema for fidelity auditing; supported is derived in Python."""

    model_config = ConfigDict(extra="forbid")

    violations: list[UnsupportedClaim] = Field(default_factory=list, max_length=3)
    notes: str | None = None


def _to_verdict(audit: _FidelityAuditOutput) -> FidelityVerdict:
    violations = list(audit.violations)
    return FidelityVerdict(
        supported=len(violations) == 0,
        unsupported_claims=violations,
        notes=audit.notes,
    )
```

```python
    reranked_pool = sorted(
        merged.values(),
        key=lambda item: _rerank_score(item, queries_used),
        reverse=True,
    )[:total_k]
    ordered = sorted(reranked_pool, key=lambda item: float(item.score), reverse=True)
```

## Tests Added or Updated

- `agent/tests/unit/test_rules_rag_fidelity.py::test_legacy_supported_field_is_rejected_by_wire_schema` — verifica que el esquema wire rechaza `supported` y obliga a usar `violations`.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_verify_fidelity_passes_json_schema_format_and_repairs_once` — comprueba que el `format` enviado al LLM expone `violations` y omite `supported`.
- `agent/tests/unit/test_rules_rag_fidelity.py::test_min_repair_timeout_threshold_is_raised` — fija `_MIN_REPAIR_TIMEOUT_SECONDS == 15.0`.
- `agent/tests/unit/test_rules_rag_retrieval.py::test_pre_cutoff_normative_reranking_prevents_example_from_evicting_rule` — verifica que la sección normativa con `AdO` sobrevive al corte `total_k=1` frente a un `Ejemplo B` con mayor score bruto.
- `agent/tests/unit/test_rules_rag_query_rewriting.py::test_compound_query_splits_on_question_boundary_tc_e03` — verifica la separación determinista de preguntas separadas por `? ¿`.
- `agent/tests/unit/test_rules_rag_query_rewriting.py::test_version_comparison_query_splits_deterministically_tc_f02` — verifica la descomposición en dos consultas (una por versión) para comparativas `v2.0` vs `v1.0`.
- `agent/tests/unit/test_rules_rag_subgraph.py::test_logs_truncated_unsupported_claims_preview_on_rejection` — verifica que `unsupported_claims_preview` colapsa saltos de línea/espacios y trunca `claim` a 200 caracteres (+ `…`).

## Local Verification

- Commands run: `.venv\Scripts\pytest.exe tests/unit/test_rules_rag_fidelity.py tests/unit/test_rules_rag_retrieval.py tests/unit/test_rules_rag_query_rewriting.py tests/unit/test_rules_rag_subgraph.py tests/unit/test_rules_rag_contracts.py tests/unit/test_csv_mongo_tool.py tests/integration/test_rules_rag_subgraph_integration.py -q` → `3 failed, 132 passed, 18 warnings in 2.60s`
- Todos los tests añadidos o actualizados para este fix pasaron.
- Los 3 fallos observados son preexistentes y ajenos al fix:
  - `tests/unit/test_rules_rag_subgraph.py::test_generation_and_fidelity_never_see_history` (busca `"dm-ai"` en `GENERATION_SYSTEM_PROMPT`, que usa `"Mímir"`).
  - `tests/integration/test_rules_rag_subgraph_integration.py::test_us4_single_retry_then_fr017_on_second_failure` (misma aserción `"dm-ai"`).
  - `tests/unit/test_csv_mongo_tool.py::test_ingest_csv_directory_imports_real_manual_csvs` (espera `'strength_skills'` cuando el CSV del manual es `'cat_logo_de_habilidades_de_fuerza'`).

## Deviations from Assessment

- `_FidelityAuditOutput` se definió como clase privada en `agent/src/dmai_agent/graph/rules_rag/fidelity.py` en lugar de modificar `agent/src/dmai_agent/graph/rules_rag/schemas.py`, porque el esquema wire es exclusivo del verificador LLM y así se evita exponer o alterar contratos públicos innecesariamente.
- **P3 omitido (por eso Status = `partial`):** no se modificaron `docs/AC_Calibration.md` (conteo de talentos `42` vs `39/33`) ni `agent/src/dmai_agent/graph/spell_formatter.py` (tablas Markdown vs listas clave-valor), ya que siguen pendientes de confirmación del usuario en las *Open Questions* del assessment.

## Follow-ups

- Ejecutar Corrida 4 (calibración E2E con `qwen3:4b-q4km`) y revisar `unsupported_claims_preview` en los logs de los casos `TC-B02`, `TC-B03`, `TC-C01`, `TC-D03` y `TC-F02`.
- Confirmar decisión sobre las 2 preguntas abiertas de P3 (`docs/AC_Calibration.md` conteo de talentos y formato de `spell_formatter.py` para Discord).
- Actualizar en un PR de mantenimiento separado las 3 aserciones preexistentes desfasadas (`"dm-ai"` → `"mímir"` y `'strength_skills'` → `'cat_logo_de_habilidades_de_fuerza'`).
