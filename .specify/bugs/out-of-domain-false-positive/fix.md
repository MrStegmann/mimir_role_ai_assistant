# Bug Fix: Relajar rama fail-closed `out_of_domain_general` para delegar al `evidence_gate` de Qdrant

- **Slug**: out-of-domain-false-positive
- **Fixed**: 2026-12-19T23:04:19+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Se relajó la rama de rechazo por defecto (`out_of_domain_general`) en `RulesDomainFilter.classify` para que las consultas no vacías que no coincidan con patrones explícitos de exclusión (inyección de prompt, configuración interna, sistemas externos o temas fuera de dominio) se acepten y deleguen al `evidence_gate` de Qdrant, eliminando los falsos positivos por vocabulario faltante en `DOMAIN_TOPIC_HINTS`.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/rules_rag/domain_filter.py` | modified | Reemplazada la llamada `self._reject("out_of_domain_general", ...)` por `DomainDecision(accepted=True, reason_code="accepted_rules_query", ...)` delegando al `evidence_gate` de Qdrant. Se conservan `DOMAIN_TOPIC_HINTS` y `CONVERSATIONAL_DEPENDENCY_PATTERNS` para compatibilidad con `query_rewriting.py` y `schemas.py`. |
| `agent/tests/unit/test_rules_rag_domain_filter.py` | modified | Añadida la consulta exacta del reporte y una variante de combate a `test_accepts_rules_and_lore_queries`; actualizado `test_rejects_generic_queries_without_manual_rules_or_lore_hints` → `test_delegates_generic_queries_without_explicit_block_to_evidence_gate`. |

## Diff Highlights (optional)

```python
# agent/src/dmai_agent/graph/rules_rag/domain_filter.py
            # Delegate queries without explicit out-of-domain signals to Qdrant's
            # evidence_gate so valid rules/lore terms missing from DOMAIN_TOPIC_HINTS
            # are not rejected as false positives.
            return DomainDecision(
                accepted=True,
                reason_code="accepted_rules_query",
                rationale=(
                    "La consulta no coincide con patrones de exclusión explícitos; "
                    "se delega al evidence_gate de Qdrant."
                ),
                rejected_terms=[],
            )
```

## Tests Added or Updated

- `agent/tests/unit/test_rules_rag_domain_filter.py::test_accepts_rules_and_lore_queries` — añade la consulta exacta del bug («Menciona al menos dos acciones que disparan un Ataque de Oportunidad gratuito contra un combatiente adyacente, y explica cómo evitarlo al retirarse») y una variante de combate/retirada sin la palabra literal «regla» o «combate».
- `agent/tests/unit/test_rules_rag_domain_filter.py::test_delegates_generic_queries_without_explicit_block_to_evidence_gate` — verifica que las consultas genéricas sin bloqueos explícitos ahora se delegan (`accepted is True`, `reason_code == "accepted_rules_query"`, `rejected_terms == []`).

## Local Verification

- Commands run: `uv run pytest tests/unit/test_rules_rag_domain_filter.py -q` (en `agent/`) → `32 passed, 17 warnings in 0.44s`.
- Commands run: `uv run pytest tests/unit -k "rules_rag" -q` (en `agent/`) → `123 passed, 144 deselected, 17 warnings in 1.91s`.
- Manual checks: no se modificó `schemas.py` ni los patrones de seguridad/sistemas externos/temas fuera de dominio; `DOMAIN_TOPIC_HINTS` sigue exportado para `query_rewriting.py` y `schemas.py`.

## Deviations from Assessment

- El assessment proponía como opción preferida ampliar `DOMAIN_TOPIC_HINTS` manteniendo el rechazo `out_of_domain_general`, y listaba como alternativa relajar la rama fail-closed para delegar al `evidence_gate` de Qdrant. Por decisión explícita del usuario al invocar `/speckit-bug-fix`, se aplicó la alternativa fail-open hacia el `evidence_gate`.
- Se mantuvo `out_of_domain_general` dentro del `Literal` `RulesDomainReason` en `agent/src/dmai_agent/graph/rules_rag/schemas.py` para evitar cambios innecesarios de esquema.

## Follow-ups

- Validar con Qdrant real (especialmente dado el `score_threshold: 0.015` observado en el trace) que el `evidence_gate` descarte adecuadamente consultas genéricas como «Cuéntame un chiste.» o «¿Qué hora es?» y ajustar el umbral si fuese necesario.
- Actualizar si procede la documentación de contrato/spec de FR-002/US2 para reflejar la delegación al `evidence_gate` en lugar del rechazo `out_of_domain_general`.
- Ejecutar `/speckit-bug-test slug=out-of-domain-false-positive` para verificar el comportamiento end-to-end.
