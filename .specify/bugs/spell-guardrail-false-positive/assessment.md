# Bug Assessment: False-positive `unregistered_magic_type` guardrail on specific spells and "escuela arcana"

- **Slug**: spell-guardrail-false-positive
- **Created**: 2026-12-25
- **Source**: pasted text + telemetry exports (`telemetria-e9a05239-f64b-48-20261225-092044.json`, `telemetria-e9a05239-f64b-48-20261225-092048.md`, `telemetria-f02b37b4-e809-44-20261225-091835.json`, `telemetria-f02b37b4-e809-44-20261225-091901.md`)
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

> **Contexto**: Un usuario pregunta sobre un hechizo en concreto (`bola de fuego`) y el LLM resuelve con la activación del Guardrail y rechaza la petición con la respuesta `Ese tipo de magia no está registrada.` a pesar de que ese hechizo SI existe. Esto ocurre también con la búsqueda de hechizos arcanos en varias ocaciones.

Telemetry interactions attached:

1. **Interaction `e9a05239-f64b-483c-b137-dbad6e4d187b`** (`2026-12-24T23:40:45.063000Z`, `source: discord`, `latency_ms: 952.15`)
   - Query: `Busca el hechizo de bola de fuego`
   - Response: `Ese tipo de magia no está registrada.`
   - `intent: rules_query`, `decision: no_data_cutoff`, `llm_invoked: false`, `retrieved_count: 0`, `guardrail_triggered: true`, `guardrail_layer: null`, `guardrail_reason: null`
2. **Interaction `f02b37b4-e809-44cc-b2ff-f27f3f5d615b`** (`2026-12-24T23:54:02.101000Z`, `source: discord`, `latency_ms: 889.31`)
   - Query: `Listame 5 hechizos de la escuela arcana que sean de 1 ranura de hechizo`
   - Response: `Ese tipo de magia no está registrada.`
   - `intent: rules_query`, `decision: no_data_cutoff`, `llm_invoked: false`, `retrieved_count: 0`, `guardrail_triggered: true`, `guardrail_layer: null`, `guardrail_reason: null`

## Symptom

When a user asks for a specific spell by name using `"hechizo de <nombre>"` (e.g., `"Busca el hechizo de bola de fuego"`) or lists spells using the phrasing `"hechizos de la escuela <escuela>"` (e.g., `"Listame 5 hechizos de la escuela arcana que sean de 1 ranura de hechizo"`), the pipeline short-circuits before invoking the LLM or querying MongoDB and returns the fail-closed guardrail message `"Ese tipo de magia no está registrada."` (`decision: no_data_cutoff`, `retrieved_count: 0`, `llm_invoked: false`). The expected behavior is to look up `"bola de fuego"` in the `spells` collection and to resolve `"escuela arcana"` to the registered arcane school (`Magia Arcana` / `arcano`) in MongoDB.

## Reproduction

1. With a populated MongoDB `spells` collection (containing spells such as `Bola de fuego` and an arcane school), send the query `"Busca el hechizo de bola de fuego"` to `MongoCsvTool.resolve_query_with_status()` or the `RulesRAGSubgraph`.
   - Observed: `resolve_requested_magic_school()` matches `"hechizo de bola de"` via `_SPELLS_DE_PHRASE_RE`, trims trailing `"de"` leaving `"bola"`, fails to match it against registered schools or `_NON_SCHOOL_DESCRIPTORS`, and returns `("unregistered", None)`. The subgraph immediately responds `"Ese tipo de magia no está registrada."`.
2. Send the query `"Listame 5 hechizos de la escuela arcana que sean de 1 ranura de hechizo"` to `MongoCsvTool.resolve_query_with_status()` or the `RulesRAGSubgraph`.
   - Observed: `resolve_requested_magic_school()` matches `"hechizos de la escuela arcana"` via `_SPELLS_DE_PHRASE_RE`, captures `"escuela arcana"`, leaves `first_word = "escuela"` (which is neither skipped nor stripped), fails to match `"escuela arcana"` or `"escuela"` against `school_lookup` / `_MAGIC_SCHOOL_ALIASES`, and returns `("unregistered", None)`. The subgraph immediately responds `"Ese tipo de magia no está registrada."`.
3. Confirm in live MongoDB: `[NEEDS CLARIFICATION: exact distinct values of escuela/Escuela/Tipo in the production spells collection when interaction f02b37b4 ran; note docs/manual/arcane_spells.csv already uses 1-word slug escuela=arcano]`.

## Suspected Code Paths

- `agent/src/dmai_agent/tools/csv_mongo_tool.py:194-205` — `_SPELLS_DE_PHRASE_RE` matches both singular `hechizo de` and plural `hechizos de`, does not strip an optional `escuela (de ...)` filler noun, and captures up to two tokens indiscriminately.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:293-358` — `resolve_requested_magic_school()` rule 2 aggressively returns `("unregistered", None)` for any non-matching alphabetic word (`len >= 3`) after `hechizo(s) de`, even when the query is a singular spell-name lookup (`"hechizo de bola de fuego"`) or includes `"escuela"` before the actual school name (`"hechizos de la escuela arcana"`).
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:1106-1119` — `resolve_query_with_status()` runs `resolve_requested_magic_school()` as an eager pre-check *before* any LLM planning or MongoDB entity lookup, turning every false positive into an immediate `unregistered_magic_type` cutoff.
- `agent/src/dmai_agent/graph/rules_rag/subgraph.py:367-380` — maps `csv_status == "unregistered_magic_type"` directly to `decision="no_data_cutoff"` and `UNREGISTERED_MAGIC_TYPE_MESSAGE` (`"Ese tipo de magia no está registrada."`), with `llm_invoked: False` and `sources: []`.
- `agent/src/dmai_agent/graph/rules_rag/messages.py:19` — defines `UNREGISTERED_MAGIC_TYPE_MESSAGE = "Ese tipo de magia no está registrada."`.
- `agent/src/dmai_agent/tools/csv_mongo_tool.py:144-154,222-225` — `_MAGIC_SCHOOL_ALIASES` currently canonicalizes arcane/vil to `"magia arcana"` / `"magia vil"` instead of the single-word canonical convention (`"arcano"`, `"vil"`), relying on `_MAGIC_SCHOOL_SLUG_ALIASES` as a fallback.
- `agent/src/dmai_agent/graph/spell_formatter.py:57-60` — maps `"arcano": "Magia Arcana"` and `"vil": "Magia Vil"` (inconsistent with the user's confirmed 1-word school naming convention).
- `agent/src/dmai_agent/persistence/csv_catalog_store.py:37,45` — maps `"magia_arcana": "Magia Arcana"` and `"magia_vil": "Magia Vil"`.
- `agent/tests/unit/test_csv_mongo_tool.py:585-646` — existing unit test `test_resolve_query_magia_vil_top_list_and_unregistered_magic_type` locks in fail-closed behavior for `"magia de sangre"`, `"hechizos de cronomancia"`, and `"hechizos arcanos"` (when unregistered).

## Root Cause Hypothesis

Confidence: **high**.

`resolve_requested_magic_school()` in `agent/src/dmai_agent/tools/csv_mongo_tool.py` uses an overly broad regex (`_SPELLS_DE_PHRASE_RE`) combined with an unconditional fail-closed branch (`return "unregistered", None`) whenever rule 2 captures a word not in `_NON_SCHOOL_DESCRIPTORS` or `registered_schools`. This causes two distinct false positives:

1. **Specific spell lookup misinterpreted as a magic school**: Because `_SPELLS_DE_PHRASE_RE` matches singular `hechizo de <X>` and `resolve_query_with_status()` executes it before any spell-name lookup or LLM planning, `"Busca el hechizo de bola de fuego"` extracts `"bola"`, fails to recognize it as a school, and rejects the query instead of searching `Nombre` for `"bola de fuego"`. (The same bug affects any spell whose name starts with a non-descriptor word, e.g., `"hechizo de rayo de escarcha"`, `"hechizo de muro de piedra"`.)
2. **Literal filler noun `"escuela"` breaks school alias matching**: In `"Listame 5 hechizos de la escuela arcana que sean de 1 ranura de hechizo"`, `_SPELLS_DE_PHRASE_RE` captures `"escuela arcana"`, and rule 2 tests `"escuela arcana"` and `"escuela"` rather than stripping `"escuela (de)"` to test `"arcana"`. Consequently, a registered arcane school is falsely classified as unregistered.

As a minor secondary observability gap, when `subgraph.py:367-380` triggers the `unregistered_magic_type` cutoff, the exported telemetry records `guardrail_triggered: true` with `guardrail_layer: null` and `guardrail_reason: null`, making it harder to diagnose from reports alone without inspecting the code.

## Proposed Remediation

**Preferred**: Tighten `resolve_requested_magic_school()` (and its regex/pre-check contract) in `agent/src/dmai_agent/tools/csv_mongo_tool.py` without weakening true fail-closed school detection:

1. Allow `_SPELLS_DE_PHRASE_RE` to strip an optional `escuela (de (la|los|las)?)?` prefix (and normalize similarly in rule 2) so `"hechizos de la escuela arcana"` resolves to candidate `"arcana"` → `_MAGIC_SCHOOL_ALIASES["arcana"]` → `"arcano"` (canonical 1-word **lowercase** label, matching `docs/manual/arcane_spells.csv` and the full confirmed list: `arcano`, `sombra`, `nigromancia`, `naturaleza`, `vil`, `elemental`, `luz`, `elune`, `chi`).
2. Align canonical school mapping in `csv_mongo_tool.py`, `spell_formatter.py`, and `csv_catalog_store.py` so every school uses its 1-word **lowercase** canonical label (e.g., `"arcano"`, `"vil"`, `"sombra"`, `"nigromancia"`, `"naturaleza"`, `"elemental"`, `"luz"`, `"elune"`, `"chi"`), keeping natural-language multi-word phrases and capitalized/plural variants (`"Magia Arcana"`, `"magia vil"`, `"Luz Sagrada"`, `"Sombras"`, etc.) mapped as lookup aliases.
3. Avoid returning `("unregistered", None)` from rule 2 for **singular** `"hechizo/conjuro/sortilegio/spell de <nombre>"` lookups when the phrase is not explicitly `"magia <X>"` or `"escuela <X>"` and does not match a known school alias/registered value. Instead, let singular specific-spell lookups fall through to normal LLM tool planning / `Nombre` lookup (so `"Busca el hechizo de bola de fuego"` queries MongoDB for `"bola de fuego"`).
4. Keep rule 1 (`magia <X>`), explicit `"escuela <X>"`, plural `"hechizos de <unknown_school>"` (e.g., `"hechizos de cronomancia"`), and rule 3 (`hechizos <known_school_alias>`) failing closed with `("unregistered", None)` when the school is absent from live MongoDB.
5. Optionally check in `resolve_query_with_status()` whether a query explicitly looks up a spell by name or only defer fail-closed rejection of ambiguous rule-2 matches when a literal `Nombre` lookup in `spells` finds no matching spell.

**Alternatives**:
- **Move `resolve_requested_magic_school()` after deterministic `Nombre` lookup**: Checking MongoDB `Nombre` before rejecting a candidate would prevent false positives on *all* spell names regardless of singular/plural phrasing (e.g., `"dame el hechizo de bola de fuego"` or even `"hechizos de bola de fuego"`), at the cost of one fast indexed MongoDB lookup when an unregistered-looking phrase appears. This pairs well with the `"escuela"` normalization fix above.
- **Add `bola` to `_NON_SCHOOL_DESCRIPTORS`**: Rejected — fragile whack-a-mole that breaks for every other spell name (`muro`, `descarga`, `toque`, `bendicion`, `maldicion`, etc.) and does not fix `"escuela arcana"`.

**Files likely to change**:
- `agent/src/dmai_agent/tools/csv_mongo_tool.py`
- `agent/src/dmai_agent/graph/spell_formatter.py`
- `agent/src/dmai_agent/persistence/csv_catalog_store.py`
- `agent/tests/unit/test_csv_mongo_tool.py`
- (Optional, observability) `agent/src/dmai_agent/graph/rules_rag/subgraph.py` to emit a structured `harness_guardrail` event or populate `guardrail_layer`/`guardrail_reason` on `unregistered_magic_type` cutoffs.

**Tests to add or update**:
- Unit test verifying `"Busca el hechizo de bola de fuego"` does NOT return `unregistered_magic_type` and successfully retrieves `Bola de fuego` from `spells`.
- Unit test verifying `"Listame 5 hechizos de la escuela arcana que sean de 1 ranura de hechizo"` resolves `"escuela arcana"` to the registered arcane school (`Magia Arcana` / `arcano`) when present in MongoDB.
- Unit test verifying `"Listame 5 hechizos de la escuela cronomancia"` still returns `unregistered_magic_type` when `cronomancia` is not registered.
- Preserve existing assertions in `test_resolve_query_magia_vil_top_list_and_unregistered_magic_type` (`"magia de sangre"`, `"hechizos de cronomancia"`, and `"hechizos arcanos"` when arcane is absent from the test DB).

## Risks & Considerations

- **Fail-closed regression risk**: Loosening `_SPELLS_DE_PHRASE_RE` too broadly could let unregistered magic types (e.g., `"hechizos de cronomancia"`, `"hechizos de magia de sangre"`) slip through to the LLM and produce wrong-school results. The existing unit tests must continue to pass verbatim.
- **Plural/singular edge cases**: Users may still ask about a specific spell using a plural noun in its name (e.g., `"Busca el hechizo de flechas arcanas"` or `"hechizos de bola de fuego"`). Combining the singular rule fix with a quick `Nombre` lookup check (or explicitly matching `escuela`) reduces this risk.
- **Telemetry observability**: Adding `guardrail_layer`/`guardrail_reason` on `unregistered_magic_type` cutoffs would make future triage immediate, though it should be kept strictly minimal and consistent with existing `telemetry_pipeline.py` conventions.

## Open Questions

- Confirmed by user (2026-12-25): all magic schools must use the 1-word canonical convention in **lowercase**: `arcano`, `sombra`, `nigromancia`, `naturaleza`, `vil`, `elemental`, `luz`, `elune`, `chi` (normalizing `"Magia Arcana"` → `"arcano"`, `"Magia Vil"` → `"vil"`, etc., and keeping natural-language multi-word/capitalized phrases as lookup aliases). No open questions remain.
