# Bug Assessment: Falso positivo `out_of_domain_general` en preguntas de reglas de combate

- **Slug**: out-of-domain-false-positive
- **Created**: 2026-12-19
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: medium

## Report (verbatim or summarized)

El LLM respondió adecuadamente 10 de 11 preguntas realizadas (la restante se descarta como fallo esporádico). Se detecta un falso positivo donde `rules_rag` clasifica como `OUT_OF_DOMAIN` una pregunta válida sobre las reglas de *El Gran Libro de las Cosas*:

- **Pregunta realizada**: «Menciona al menos dos acciones que disparan un Ataque de Oportunidad gratuito contra un combatiente adyacente, y explica cómo evitarlo al retirarse»
- **Respuesta**: `Solo puedo responder consultas sobre las reglas y el lore de El Gran Libro de las Cosas.`
- **Trace**: `rules_rag` (`subgraph.py:546`), `decision: "out_of_domain_cutoff"`, `domain_reason: "out_of_domain_general"`, `n_queries: 0`, `llm_invoked: false`, `latency_ms: 1.86`, `score_threshold: 0.015`.
- **Sugerencia del usuario**: Reducir las restricciones out-of-domain para evitar falsos positivos.

## Symptom

Una pregunta legítima sobre mecánicas de combate de *El Gran Libro de las Cosas* (Ataque de Oportunidad y retirada) es rechazada de forma inmediata (`1.86 ms`, sin invocar el LLM ni consultar Qdrant) con `out_of_domain_cutoff` (`domain_reason="out_of_domain_general"`) y el mensaje fijo de fuera de dominio, en lugar de pasar a la fase de reescritura/recuperación RAG y responderse con evidencia del manual.

## Reproduction

1. Enviar a `RulesDomainFilter.classify(...)` o al subgrafo `RulesRAGSubgraph.ainvoke(...)` la consulta:
   `Menciona al menos dos acciones que disparan un Ataque de Oportunidad gratuito contra un combatiente adyacente, y explica cómo evitarlo al retirarse`
2. El filtro normaliza la cadena y comprueba que no coincide con `PROMPT_INJECTION_PATTERNS`, `INTERNAL_CONFIG_PATTERNS`, `EXTERNAL_SYSTEM_PATTERNS` ni `OUT_OF_DOMAIN_TOPIC_PATTERNS`.
3. A continuación evalúa `DOMAIN_TOPIC_HINTS[0].search(norm)`. Ninguna palabra exacta de la lista (`combate`, `regla`, `hechizo`, etc.) aparece en la consulta (`ataque`, `oportunidad`, `combatiente`, `adyacente`, `retirarse`, `acciones` no están incluidas).
4. Al no haber historial (o no coincidir con `CONVERSATIONAL_DEPENDENCY_PATTERNS`), devuelve `DomainDecision(accepted=False, reason_code="out_of_domain_general")`, y `subgraph.py` corta el flujo devolviendo `OUT_OF_DOMAIN_MESSAGE`.

## Suspected Code Paths

- `agent/src/dmai_agent/graph/rules_rag/domain_filter.py:35-44` — `DOMAIN_TOPIC_HINTS` es una lista cerrada (allowlist) de ~40 palabras exactas con `\b...\b` que omite vocabulario básico de combate y reglas del manual (p. ej. `ataque`, `ataques`, `oportunidad`, `combatiente`, `adyacente`, `retirarse`, `retirada`, `accion`, `acciones`, `reaccion`, `movimiento`, `defensa`, `esquiva`, `parada`, `cobertura`, etc.).
- `agent/src/dmai_agent/graph/rules_rag/domain_filter.py:110-131` — Rama de rechazo por defecto: cualquier consulta que no contenga una palabra exacta de `DOMAIN_TOPIC_HINTS` (ni dependencia conversacional con historial) se rechaza como `out_of_domain_general` antes de llegar a Qdrant.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:149-172` — `_node_domain_filter` transforma cualquier rechazo de `RulesDomainFilter` en `decision="out_of_domain_cutoff"` con `OUT_OF_DOMAIN_MESSAGE`, cortando la ejecución hacia `END`.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:515-546` — Registro del evento `rules_rag` que emite el trace observado (`domain_reason="out_of_domain_general"`, `n_queries=0`, `llm_invoked=false`).
- `agent/tests/unit/test_rules_rag_domain_filter.py:97-112` — Test existente `test_rejects_generic_queries_without_manual_rules_or_lore_hints` que fija el contrato actual de rechazo para consultas genéricas (`¿Qué hora es?`, `Cuéntame un chiste.`, etc.).

## Root Cause Hypothesis

La causa raíz es una **allowlist demasiado estrecha y rígida** en `RulesDomainFilter` (`DOMAIN_TOPIC_HINTS`) combinada con una política fail-closed hacia `out_of_domain_general`. Aunque la consulta pregunta claramente por una regla de combate (*Ataque de Oportunidad*, *combatiente adyacente*, *retirarse*), el regex exige coincidencia exacta con `\bcombate\b` y no contempla variantes morfológicas (`combatiente`) ni términos habituales de reglas/combate (`ataque`, `oportunidad`, `retirada`, `acciones`, etc.). Confianza: **alta**.

## Proposed Remediation

**Preferred**: Ampliar `DOMAIN_TOPIC_HINTS` en `agent/src/dmai_agent/graph/rules_rag/domain_filter.py` para cubrir el vocabulario habitual de mecánicas, combate y lore del manual (incluyendo variantes/raíces donde tenga sentido, como `ataque(?:s)?`, `oportunidad`, `combatiente(?:s)?`, `adyacente(?:s)?`, `retirada`, `retirarse`, `accion(?:es)?`, `reaccion(?:es)?`, `movimiento`, `defensa`, `esquiva(?:r)?`, `parada`, `cobertura`, `iniciativa`, `bonificador(?:es)?`, `penalizador(?:es)?`, `critico(?:s)?`, `pifia(?:s)?`, `criatura(?:s)?`, `enemigo(?:s)?`, `aliado(?:s)?`, `sigilo`, `veneno`, etc.), manteniendo intactos los bloqueos de seguridad (`prompt_injection`, `internal_config_request`), sistemas externos (`out_of_domain_external_system`, `mixed_external_comparison`), temas explícitamente ajenos (`off_domain_topic`) y el rechazo de preguntas puramente genéricas (`out_of_domain_general`) que verifica la batería de tests existente.

**Alternatives**:
- *Relajar `out_of_domain_general` para que toda consulta sin match explícito en `OUT_OF_DOMAIN_TOPIC_PATTERNS` pase a Qdrant (fail-open hacia el evidence gate)*: elimina por completo los falsos positivos por vocabulario faltante, alineándose con `DomainPreFilter` en `prefilter.py` (que por defecto clasifica como `rules_query`), pero cambia el contrato de FR-002/US2 y obliga a actualizar `test_rejects_generic_queries_without_manual_rules_or_lore_hints` — además de incrementar latencia y carga en Qdrant/LLM para consultas triviales como «Cuéntame un chiste.» (y, con un `score_threshold` bajo como `0.015`, el evidence gate podría no frenar todas las consultas genéricas).
- *Añadir un clasificador de dominio ligero con LLM*: más flexible semánticamente, pero rompe la garantía de clasificación determinista sub-5ms sin invocar al LLM.

**Files likely to change**:
- `agent/src/dmai_agent/graph/rules_rag/domain_filter.py`
- `agent/tests/unit/test_rules_rag_domain_filter.py`

**Tests to add or update**:
- Añadir caso parametrizado con la consulta exacta del reporte («Menciona al menos dos acciones que disparan un Ataque de Oportunidad gratuito contra un combatiente adyacente, y explica cómo evitarlo al retirarse») y variantes de combate/acciones sin la palabra literal «regla» o «combate» verificando `accepted is True` y `reason_code == "accepted_rules_query"`.
- Mantener pasando todos los tests actuales de rechazo (`prompt_injection`, `internal_config_request`, `out_of_domain_external_system`, `mixed_external_comparison`, `off_domain_topic`, `out_of_domain_general`).

## Risks & Considerations

- **Falsos negativos futuros**: una allowlist ampliada reduce drásticamente el problema pero no es exhaustiva; si en el futuro aparecen términos propios del manual (nombres de PNJs, lugares, objetos o mecánicas específicas) que no estén en la lista, podrían seguir disparando `out_of_domain_general`.
- **Umbral de recuperación en el trace**: el log muestra `score_threshold: 0.015` (posiblemente RRF/híbrido). Si se optara por la alternativa fail-open hacia Qdrant, habría que verificar primero que el `evidence_gate` con `0.015` siga descartando consultas genéricas como «Cuéntame un chiste.».
- **Sin impacto en seguridad ni API**: ampliar `DOMAIN_TOPIC_HINTS` no debilita los filtros de inyección de prompt, configuración interna, sistemas externos ni temas explícitamente fuera de dominio, porque estos se evalúan antes.

## Open Questions

- [NEEDS CLARIFICATION: ¿Se prefiere la opción conservadora (ampliar `DOMAIN_TOPIC_HINTS` respetando FR-002 y `out_of_domain_general`) o pasar a una política más permisiva que delegue las consultas no bloqueadas explícitamente al `evidence_gate` de Qdrant (lo que requeriría ajustar el contrato/test de `out_of_domain_general`)?]
