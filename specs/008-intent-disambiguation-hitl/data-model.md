# Data Model: Desambiguación Interactiva de Consultas

**Feature**: `008-intent-disambiguation-hitl`  
**Date**: 2026-12-22

## 1. Entities & Pydantic v2 Contracts

Los nuevos modelos residirán en `agent/src/dmai_agent/persistence/schemas.py` (para persistencia en MongoDB `character_sessions`) y los tipos de decisión en `agent/src/dmai_agent/graph/disambiguation.py` y `agent/src/dmai_agent/graph/state.py`.

### 1.1 `DisambiguationCategory`

```python
DisambiguationCategory = Literal["rules", "spell_ability"]
```

- `"rules"`: Contenido narrativo, reglas, mecánicas o lore del manual indexado en **Qdrant** (excluyendo fragmentos CSV).
- `"spell_ability"`: Entrada estructurada de hechizo, habilidad, rasgo o aptitud almacenada en las colecciones CSV de **MongoDB** (p. ej., `spells`).

### 1.2 `DisambiguationOption`

Representa una alternativa concreta presentada al usuario durante la interrupción.

| Field | Type | Required | Constraints / Notes |
|-------|------|----------|---------------------|
| `option_id` | `int` | Yes | Posición 1-based (`1..5`) dentro de la pregunta presentada al usuario. |
| `category` | `DisambiguationCategory` | Yes | `"rules"` o `"spell_ability"`. |
| `label` | `str` | Yes | Etiqueta legible en español natural, sin cifras ni efectos adelantados (`min_length=1, max_length=160`). |
| `target_ref` | `str` | Yes | Término o nombre exacto para ejecutar la búsqueda determinista (`min_length=1, max_length=200`). |
| `collection_name` | `str \| None` | No | Nombre de la colección CSV de MongoDB (solo para `category="spell_ability"`). |
| `source_hint` | `str \| None` | No | Referencia interna de origen opcional (nunca expuesta como ruta de archivo al usuario). |

**Validation rules**:
- `ConfigDict(extra="forbid")`.
- `1 <= option_id <= 5`.
- `label` y `target_ref` no vacíos tras `strip()`.

### 1.3 `PendingDisambiguation`

Estado temporal aislado por `session_key` que representa una consulta interrumpida en espera de aclaración del usuario.

| Field | Type | Required | Constraints / Notes |
|-------|------|----------|---------------------|
| `original_query` | `str` | Yes | Consulta original tal como la envió el usuario (`min_length=1, max_length=4000`). |
| `search_term` | `str` | Yes | Término nuclear extraído que disparó la detección (`min_length=1, max_length=200`). |
| `options` | `list[DisambiguationOption]` | Yes | Mínimo 2, máximo 5 opciones concretas (1 de `"rules"` + hasta 4 de `"spell_ability"`). |
| `additional_matches_count` | `int` | No | Cantidad de coincidencias adicionales omitidas por el límite de 5 (`default=0, ge=0`). |
| `retry_count` | `int` | No | Reintentos de aclaración realizados (`default=0, ge=0, le=1`). |
| `created_at` | `datetime` | No | Marca UTC de creación (por defecto `datetime.now(timezone.utc)`). |

**Validation rules**:
- `ConfigDict(extra="forbid")`.
- `len(options)` debe estar entre 2 y 5 inclusive.
- Debe existir al menos una opción con `category == "rules"` y al menos una con `category == "spell_ability"`.
- Los `option_id` deben ser únicos y secuenciales (`1..len(options)`).

### 1.4 `DisambiguationResolution`

Resultado determinista interno tras evaluar la respuesta del usuario frente a un `PendingDisambiguation`.

| Field | Type | Required | Constraints / Notes |
|-------|------|----------|---------------------|
| `action` | `Literal["select_rules", "select_spell", "select_both", "cancel", "ambiguous_reply", "new_query"]` | Yes | Ruta exacta que debe tomar el orquestador. |
| `selected_option` | `DisambiguationOption \| None` | No | Opción concreta elegida en `select_rules` o `select_spell`. |
| `rules_query` | `str \| None` | No | Consulta a ejecutar en Qdrant para `select_rules` o `select_both`. |
| `spell_options` | `list[DisambiguationOption]` | No | Opciones CSV a consultar en `select_spell` o `select_both`. |
| `reason` | `str` | No | Código de trazabilidad para logs estructurados (sin datos sensibles). |

## 2. Extensiones en modelos existentes

### 2.1 `CharacterSession` (`agent/src/dmai_agent/persistence/schemas.py`)

Se añade un único campo opcional retrocompatible:

| Field | Type | Default | Notes |
|-------|------|---------|-------|
| `pending_disambiguation` | `PendingDisambiguation \| None` | `None` | Persistido en `character_sessions` bajo el mismo índice único `uq_session_key`. |

No se requiere nueva colección MongoDB ni cambios en el índice único.

### 2.2 `AgentGraphState` y `DecisionType` (`agent/src/dmai_agent/graph/state.py`)

Nuevos valores de `DecisionType`:
- `"disambiguation_requested"` (pausa inicial o reintento de aclaración).
- `"disambiguation_cancelled"` (cancelación explícita o descarte tras reintento fallido).

Nuevos campos opcionales en `AgentGraphState`:
- `pending_disambiguation: PendingDisambiguation | None`
- `disambiguation_source_mode: Literal["rules_only", "spells_only", "both"] | None`
- `disambiguation_selected_options: list[DisambiguationOption]`

### 2.3 `MongoPersistenceService` (`agent/src/dmai_agent/persistence/mongo_store.py`)

- `load_session_context()` debe devolver/soportar `pending_disambiguation` (manteniendo compatibilidad mediante atributo o método dedicado `get_pending_disambiguation(session_key)` / `set_pending_disambiguation(session_key, pending)` o parámetro opcional con valor por defecto para no romper tests unitarios existentes que desempaquetan 4-tuplas).
  - **Diseño seguro**: mantener intacta la firma de retorno de 4-tupla de `load_session_context()` y añadir dos métodos limpios y aislados por `session_key`:
    - `async def get_pending_disambiguation(self, session_key: str) -> tuple[PendingDisambiguation | None, bool]`
    - `async def save_turn(..., pending_disambiguation: PendingDisambiguation | None = ...)` con un centinela `_UNSET` para no sobrescribir inadvertidamente el campo en llamadas antiguas, o actualizarlo explícitamente cuando se pase `None` o una instancia `PendingDisambiguation`.
- `archive_and_reset_character()` / reinicio de sesión: no afecta fichas ajenas; si se expira o reinicia la sesión, limpiar `pending_disambiguation`.

## 3. State Transition Diagram

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Pending_Retry0 : "Consulta ambigua (Qdrant + CSV)"
    Idle --> DirectResponse : "Consulta inequívoca / solo 1 fuente / sin datos / saludo / fuera de dominio"
    DirectResponse --> Idle

    Pending_Retry0 --> Idle : "select_rules | select_spell | select_both | cancel | new_query"
    Pending_Retry0 --> Pending_Retry1 : "ambiguous_reply (retry_count = 0 -> 1)"

    Pending_Retry1 --> Idle : "select_rules | select_spell | select_both | cancel | new_query"
    Pending_Retry1 --> Idle : "ambiguous_reply (reintento agotado, pedir reformular)"
```

## 4. Invariants

1. **Aislamiento**: Todo `PendingDisambiguation` está estrictamente ligado a una única `session_key` en `character_sessions`.
2. **Cero fugas**: Durante `disambiguation_requested`, la respuesta jamás contiene valores numéricos de coste, daño, duración, enfriamiento ni fragmentos textuales del manual.
3. **Limpieza garantizada**: Tras `select_rules`, `select_spell`, `select_both`, `cancel`, `new_query` o agotar `retry_count`, `pending_disambiguation` pasa a `None` antes de responder al turno siguiente.
4. **Límite de opciones**: `2 <= len(options) <= 5` (1 de reglas + 1..4 de hechizos/habilidades).
5. **No bucle infinito**: `retry_count` nunca supera `1`.
