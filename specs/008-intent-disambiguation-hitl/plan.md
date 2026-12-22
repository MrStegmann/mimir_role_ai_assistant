# Implementation Plan: Desambiguación Interactiva de Consultas (Reglas vs. Hechizos y Habilidades)

**Branch**: `008-intent-disambiguation-hitl` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/008-intent-disambiguation-hitl/spec.md`

## Summary

Implementar un mecanismo determinista *human-in-the-loop* (HITL) en `api-agent` (`AgentWorkflow`) que detecte ambigüedad **entre fuentes** (coincidencias simultáneas en reglas/mecánicas del manual en Qdrant y en hechizos/habilidades del catálogo CSV en MongoDB), interrumpa el flujo antes de generar una respuesta para formular una pregunta clara de texto libre (máximo 5 opciones concretas, sin filtrar detalles adelantados), persista el estado pendiente de forma aislada por `session_key` dentro de `character_sessions` en MongoDB, y resuelva deterministamente la respuesta del usuario en el siguiente turno enrutando la búsqueda exclusivamente hacia la fuente elegida (o ambas separadas, cancelación, reintento único o nueva consulta).

## Technical Context

**Language/Version**: Python 3.11+ (`agent/` gestionado con `uv`).  
**Primary Dependencies**: FastAPI, LangGraph, Pydantic v2, `motor`/`pymongo`, `qdrant-client`, `httpx`, `loguru`.  
**Storage**: MongoDB vía `MONGO_URI` (colección existente `character_sessions` con campo opcional `pending_disambiguation` y colecciones CSV existentes) y Qdrant vía `QDRANT_URI` (búsqueda híbrida existente).  
**Testing**: `pytest` + `pytest-asyncio` (pruebas unitarias puras e integración del flujo completo con dobles en memoria).  
**Target Platform**: Servicio backend Docker/Linux (`api-agent`), consumido uniformemente por `discord-bot` y Backoffice web.  
**Project Type**: Backend RAG / orquestador LangGraph (`agent/`).  
**Performance Goals**: Detección y formateo determinista de pregunta sin llamadas LLM adicionales; sondeo paralelo de Qdrant + MongoDB CSV; flujo completo resuelto en exactamente 2 turnos de usuario en el caso feliz (SC-005).  
**Constraints**:
- Cero variables de entorno nuevas obligatorias y cero hardcoding (Constitución IV).
- Cero estadísticas/efectos adelantados en la pregunta de aclaración (FR-004, SC-005).
- Máximo 5 opciones concretas (1 de reglas + hasta 4 de hechizos/habilidades) (FR-003).
- Máximo 1 reintento ante respuestas vagas antes de descartar el estado pendiente (FR-010).
- Respuestas únicamente por texto libre, uniformes en Discord y Backoffice.
- Aislamiento estricto por `session_key` (SC-004).  
**Scale/Scope**: Un nuevo módulo `disambiguation.py`, extensiones mínimas retrocompatibles en `persistence/schemas.py`, `persistence/mongo_store.py`, `graph/state.py` y `graph/workflow.py`, más suite de pruebas unitarias e integración. Sin cambios requeridos en `discord/` ni `backoffice/`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio Constitucional | Estado Pre-Diseño | Estado Post-Diseño | Evidencia |
|--------------------------|-------------------|--------------------|-----------|
| I. Flujo unificado en `api-agent`, RAG obligatorio y fidelidad | PASS | PASS | Detección, pausa y resolución viven exclusivamente en `AgentWorkflow` (`api-agent`), usando Qdrant y MongoDB CSV reales antes de responder. |
| II. Rol único de jugador y aislamiento de accesos | PASS | PASS | El estado pendiente se indexa estrictamente por `session_key` (`uq_session_key`) en `character_sessions`. |
| III. Backoffice ligero y auth persistida | PASS | PASS | Sin cambios invasivos en Backoffice; el chat existente consume `POST /admin/sessions/{id}/chat` y muestra el texto libre. |
| IV. Ollama local sin hardcoding, contexto ~8k y persistencia por URI | PASS | PASS | No se añade TinyDB ni archivos JSON ni defaults hardcodeados; reutiliza MongoDB y Qdrant por URI y ahorra tokens LLM al resolver la aclaración deterministamente. |
| V. Contratos tipados, confidencialidad y calidad verificable | PASS | PASS | Nuevos modelos Pydantic v2 con `extra="forbid"`, artefactos sin secretos ni IDs reales, y pruebas `pytest`/`pytest-asyncio` especificadas en `quickstart.md`. |

## Project Structure

### Documentation (this feature)

```text
specs/008-intent-disambiguation-hitl/
├── spec.md                              # Feature specification (with clarifications)
├── plan.md                              # This file (/speckit-plan output)
├── research.md                          # Phase 0 architectural & design decisions
├── data-model.md                        # Phase 1 entities, state machine & invariants
├── quickstart.md                        # Phase 1 validation guide
└── contracts/
    └── disambiguation-contract.md       # Phase 1 HTTP & internal module contracts
```

### Source Code (repository root)

```text
agent/
├── src/dmai_agent/
│   ├── graph/
│   │   ├── disambiguation.py            # NEW: pure detection, prompt formatting & reply resolution
│   │   ├── state.py                     # MODIFY: add disambiguation DecisionTypes & optional state keys
│   │   └── workflow.py                  # MODIFY: integrate pending check, cross-source probe & routed execution
│   └── persistence/
│       ├── schemas.py                   # MODIFY: add DisambiguationOption, PendingDisambiguation, CharacterSession field
│       └── mongo_store.py               # MODIFY: persist/load/clear pending_disambiguation isolated by session_key
└── tests/
    ├── unit/
    │   └── test_disambiguation.py       # NEW: unit tests for term extraction, explicit cues, options cap (5), formatting & reply parsing
    └── integration/
        └── test_disambiguation_flow.py  # NEW: multi-turn HITL tests (rules, spell, both, cancel, retry limit, new topic, session isolation, source failure)
```

**Structure Decision**: Extensión focalizada dentro del paquete existente `agent/src/dmai_agent/`, manteniendo intacta la separación entre lógica pura (`graph/disambiguation.py`), orquestación LangGraph (`graph/workflow.py`) y persistencia MongoDB (`persistence/`). No se crean nuevos servicios ni se modifican `discord/` o `backoffice/`.

## Complexity Tracking

No hay violaciones de la constitución que justifiquen complejidad adicional.
