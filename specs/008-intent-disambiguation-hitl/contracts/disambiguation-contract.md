# Interface Contracts: Desambiguación Interactiva de Consultas

**Feature**: `008-intent-disambiguation-hitl`  
**Date**: 2026-12-22

## 1. HTTP Contracts (`api-agent`)

No se añaden endpoints nuevos. Los endpoints existentes `POST /agent/query`, `POST /agent/context` y `POST /admin/sessions/{session_id}/chat` se reutilizan de forma uniforme para Discord y Backoffice.

### 1.1 `POST /agent/query` — Pausa por ambigüedad

**Request** (sin cambios):
```json
{
  "session_key": "discord:thread:12345",
  "query": "explícame el karma"
}
```

**Response (`decision: "disambiguation_requested"`)**:
```json
{
  "session_key": "discord:thread:12345",
  "response": "¿Qué buscas exactamente? ¿La mecánica de Karma de los usuarios de Chi o el hechizo Toque de Karma?",
  "intent": "rules_query",
  "decision": "disambiguation_requested",
  "sources": [],
  "max_score": null,
  "llm_invoked": false,
  "persistence_available": true,
  "character_sheet": null,
  "next_suggested_step": null
}
```

Invariantes:
- `sources` DEBE estar vacío (`[]`) en el turno de aclaración.
- `llm_invoked` DEBE ser `false` (detección y pregunta deterministas).
- `response` NO DEBE incluir estadísticas, cifras, efectos ni extractos del manual.

### 1.2 `POST /agent/query` — Resolución de aclaración (siguiente turno)

**Caso A — Reglas/mecánicas**:
```json
{
  "session_key": "discord:thread:12345",
  "query": "Sobre la mecánica"
}
```
- Ejecuta búsqueda **exclusivamente** en Qdrant (excluyendo CSV).
- Limpia `pending_disambiguation` en `character_sessions`.
- Responde con `decision: "llm_generated"` (o `"no_data_cutoff"` / `"temporary_unavailable"` según resultado de Qdrant).

**Caso B — Hechizo/habilidad**:
```json
{
  "session_key": "discord:thread:12345",
  "query": "El hechizo"
}
```
- Ejecuta búsqueda **exclusivamente** en la colección CSV de MongoDB para `target_ref` seleccionado.
- Formatea con `try_format_spell_response()` cuando corresponda a un hechizo.
- Limpia `pending_disambiguation` en `character_sessions`.

**Caso C — Ambas fuentes**:
```json
{
  "session_key": "discord:thread:12345",
  "query": "ambas"
}
```
- Ejecuta búsqueda en Qdrant (sin CSV) y búsqueda CSV por separado.
- Limpia `pending_disambiguation`.
- Devuelve ambas respuestas claramente separadas bajo encabezados distintos:
  - `### Reglas y mecánicas del manual`
  - `### Hechizo / habilidad`

**Caso D — Cancelación o reintento agotado**:
```json
{
  "session_key": "discord:thread:12345",
  "query": "cancelar"
}
```
- Limpia `pending_disambiguation`.
- Responde con `decision: "disambiguation_cancelled"`, `llm_invoked: false`, `sources: []`.

**Caso E — Respuesta ambigua (primer intento)**:
```json
{
  "session_key": "discord:thread:12345",
  "query": "no sé, tú dime"
}
```
- Incrementa `retry_count` de `0` a `1`.
- Responde con `decision: "disambiguation_requested"`, `llm_invoked: false`, `sources: []`, volviendo a listar brevemente las mismas opciones.

**Caso F — Indisponibilidad de fuente durante detección**:
- Si Qdrant o MongoDB CSV falla durante la sonda de ambigüedad:
- Responde con `decision: "temporary_unavailable"`, `llm_invoked: false`, `sources: []`.

### 1.3 `POST /agent/context` — Modo dual

Comparte la misma evaluación de `pending_disambiguation` y detección de ambigüedad:
- Si se solicita aclaración o cancelación: `allow_llm: false`, `decision: "disambiguation_requested"` (o `"disambiguation_cancelled"`), `cutoff_message: "<pregunta o mensaje de cancelación>"`, `sources: []`.

## 2. Internal Module Contract (`agent/src/dmai_agent/graph/disambiguation.py`)

Funciones puras y testeables de forma aislada:

- `extract_search_term(query: str) -> str`
  - Limpia saludos/fórmulas de petición (*"explícame el"*, *"qué es"*, *"háblame de"*, signos de puntuación) preservando el concepto buscado.
- `detect_explicit_source(query: str) -> Literal["rules", "spells", None]`
  - Retorna `"rules"` si el usuario ya acotó explícitamente a reglas/mecánica/manual; `"spells"` si ya acotó a hechizo/habilidad/conjuro; `None` si no hay restricción explícita.
- `build_disambiguation_options(rules_docs: list[SearchResult], spell_rows: list[tuple[dict[str, Any], dict[str, Any]]], search_term: str, max_total: int = 5) -> tuple[list[DisambiguationOption], int]`
  - Construye hasta 5 opciones (1 de `"rules"` + hasta 4 de `"spell_ability"`) y retorna `(options, additional_matches_count)`.
- `format_disambiguation_question(options: list[DisambiguationOption], additional_matches_count: int = 0) -> str`
  - Genera la pregunta natural en español, sin emojis ni detalles adelantados.
- `format_disambiguation_retry(options: list[DisambiguationOption]) -> str`
  - Genera el recordatorio breve tras un primer intento vago.
- `resolve_disambiguation_reply(reply: str, pending: PendingDisambiguation) -> DisambiguationResolution`
  - Resuelve en español acento-insensible: `cancel`, `select_both`, `select_rules`, `select_spell`, `ambiguous_reply` o `new_query`.

## 3. Structured Logging Fields (`loguru`)

Cada evento relevante debe emitirse sin contenido sensible ni credenciales:
- `event="disambiguation"`
- `session_key` (formato estándar)
- `phase`: `"detected" | "resolved" | "retry" | "cancelled" | "expired" | "new_query_override" | "probe_unavailable"`
- `option_count`: `int`
- `additional_matches_count`: `int`
- `resolution_action`: `str | None`
- `retry_count`: `int`
