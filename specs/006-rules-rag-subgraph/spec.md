# Feature Specification: Subgrafo `rules_rag` (Fusionada en `002-rag-agent-guardrails`)

**Feature Branch**: `006-rules-rag-subgraph`

**Created**: 2026-12-04

**Updated**: 2026-12-24

**Status**: Merged into [`002-rag-agent-guardrails`](../002-rag-agent-guardrails/spec.md)

> [!IMPORTANT]
> Esta especificación ha sido **unificada** en [`specs/002-rag-agent-guardrails/spec.md`](../002-rag-agent-guardrails/spec.md) durante la auditoría y reconciliación del 2026-12-24 para eliminar duplicidad y contradicciones entre el agente RAG principal y el subgrafo `rules_rag`.

## Qué contiene ahora `002-rag-agent-guardrails`

- Topología exacta de `rules_rag` (`domain_filter` → `query_construction` → `retrieve_merge` → `evidence_gate` → `generate_draft` → `fidelity_verify` → `regenerate_once` → `respond_verified` / `respond_insufficient`).
- Perfiles de inferencia Ollama por nodo (`temperature`, `think`, `num_predict`, `max_tool_rounds`, `format=json_schema`).
- Defaults reales de código (`config.py` `0.25` vs `subgraph.py` `0.48`, timeouts y `context_max_chars`).
- Mensajes deterministas oficiales (`OUT_OF_DOMAIN_MESSAGE`, `INSUFFICIENT_EVIDENCE_MESSAGE`, `TEMPORARY_UNAVAILABLE_MESSAGE`, `UNREGISTERED_MAGIC_TYPE_MESSAGE`).
- Formato determinista de hechizos (`spell_formatter.py`), auditoría de fidelidad con reparación JSON y consistencia aritmética (`M+AC+N=IPB`, `a+b+c=d`).

Los artefactos históricos de esta carpeta (`plan.md`, `tasks.md`, `data-model.md`, `research.md`, `contracts/`) se conservan únicamente como referencia histórica y para no romper enlaces desde `.specify/bugs/`.
