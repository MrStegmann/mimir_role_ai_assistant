---

description: "Task list for Desambiguación Interactiva de Consultas (Reglas vs. Hechizos y Habilidades)"
---

# Tasks: Desambiguación Interactiva de Consultas (Reglas vs. Hechizos y Habilidades)

**Input**: Design documents from `/specs/008-intent-disambiguation-hitl/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/disambiguation-contract.md`, `quickstart.md`

**Tests**: Included because `plan.md`, `spec.md` (SC-001 to SC-005), and `quickstart.md` explicitly define unit and integration test suites (`test_disambiguation.py`, `test_disambiguation_flow.py`) and constitution principle V requires automated `pytest`/`pytest-asyncio` verification.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3, US4)
- Include exact file paths in descriptions

## Path Conventions

- Backend service (`api-agent`): `agent/src/dmai_agent/...`
- Tests: `agent/tests/unit/...` and `agent/tests/integration/...`
- No changes required in `discord/` or `backoffice/`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Verify baseline test runner and project structure before implementing feature modules.

- [X] T001 Verify `uv` environment and baseline regression tests pass from `agent/` (`tests/unit/test_langgraph_flow.py`, `tests/unit/test_mongo_store.py`, `tests/unit/test_rules_rag_subgraph.py`) without introducing new `.env` variables or dependencies per `specs/008-intent-disambiguation-hitl/plan.md`.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Typed contracts, graph state extensions, and MongoDB persistence hooks required before any user story can execute.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T002 [P] Add `DisambiguationCategory`, `DisambiguationOption`, `PendingDisambiguation` (with `ConfigDict(extra="forbid")` and validators enforcing `data-model.md` constraints for `DisambiguationOption.option_id`, `DisambiguationOption.category`, `DisambiguationOption.label`, `DisambiguationOption.target_ref`, `DisambiguationOption.collection_name`, `DisambiguationOption.source_hint`, `PendingDisambiguation.original_query`, `PendingDisambiguation.search_term`, `PendingDisambiguation.options`, `PendingDisambiguation.additional_matches_count`, `PendingDisambiguation.retry_count`, and `PendingDisambiguation.created_at`), and optional field `CharacterSession.pending_disambiguation` in `agent/src/dmai_agent/persistence/schemas.py`.
- [X] T003 [P] Extend `DecisionType` with `"disambiguation_requested"` and `"disambiguation_cancelled"` and add optional fields `pending_disambiguation`, `disambiguation_source_mode`, and `disambiguation_selected_options` to `AgentGraphState` in `agent/src/dmai_agent/graph/state.py`.
- [X] T004 Extend `MongoPersistenceService` in `agent/src/dmai_agent/persistence/mongo_store.py` to add `get_pending_disambiguation(session_key)` and support an `_UNSET`-defaulted `pending_disambiguation` parameter in `save_turn()` (clearing it on reset inside `archive_and_reset_character()`), keeping `load_session_context()`'s existing 4-tuple return signature intact and strictly scoped by `session_key` for `data-model.md` `CharacterSession.pending_disambiguation`.
- [X] T005 Create `agent/src/dmai_agent/graph/disambiguation.py` defining the `DisambiguationResolution` Pydantic v2 model (citing `data-model.md` `DisambiguationResolution.action`, `DisambiguationResolution.selected_option`, `DisambiguationResolution.rules_query`, `DisambiguationResolution.spell_options`, and `DisambiguationResolution.reason`) and the internal function signatures specified in `specs/008-intent-disambiguation-hitl/contracts/disambiguation-contract.md`.

**Checkpoint**: Foundation ready — typed schemas, graph state, and isolated session persistence are in place; user story implementation can begin.

---

## Phase 3: User Story 1 - Interrupción ante Ambigüedad entre Reglas y Hechizos/Habilidades (Priority: P1) 🎯 MVP

**Goal**: Detect simultaneous cross-source matches (manual rules in Qdrant + spells/abilities in MongoDB CSV), persist `PendingDisambiguation` isolated by `session_key`, and interrupt the flow with a concise Spanish free-text clarification question naming up to 5 concrete options without leaking stats or effects.

**Independent Test**: Send an ambiguous query such as `"explícame el karma"` when matches exist in both Qdrant rules chunks and MongoDB CSV spells; verify `decision == "disambiguation_requested"`, `sources == []`, `llm_invoked == False`, no leaked numbers/effects, and `pending_disambiguation` stored in `character_sessions`.

### Implementation for User Story 1

- [X] T006 [P] [US1] Implement `extract_search_term()` (stripping conversational Spanish prefixes/punctuation) and `build_disambiguation_options()` (enforcing 1 `rules` option + up to 4 `spell_ability` options and computing `additional_matches_count` per `data-model.md` `DisambiguationOption.option_id`, `DisambiguationOption.category`, `DisambiguationOption.label`, `DisambiguationOption.target_ref`, `PendingDisambiguation.options`, and `PendingDisambiguation.additional_matches_count`) in `agent/src/dmai_agent/graph/disambiguation.py`.
- [X] T007 [US1] Implement `format_disambiguation_question()` in `agent/src/dmai_agent/graph/disambiguation.py` (conversational Spanish, no emojis, direct phrasing for 2 options, numbered list for 3–5 options with brief note when `additional_matches_count > 0`, and zero leaked stats/effects per FR-003 and FR-004).
- [X] T008 [US1] Implement parallel cross-source ambiguity probe helper `_probe_disambiguation_sources()` in `agent/src/dmai_agent/graph/workflow.py` running Qdrant search filtered by `score >= score_threshold` (excluding CSV-origin chunks such as `.csv ::` or `mongodb_csv_`) and `self.csv_tool` / MongoDB CSV search concurrently via `asyncio.gather(..., return_exceptions=True)`, reporting probe failures cleanly instead of masking exceptions.
- [X] T009 [US1] Wire cross-source ambiguity detection and interruption into both `ainvoke()` and `prepare_context()` in `agent/src/dmai_agent/graph/workflow.py` to persist `PendingDisambiguation` via `MongoPersistenceService`, emit structured `loguru` event (`event="disambiguation"`, `phase="detected"`, `option_count`, `additional_matches_count`, `retry_count=0`), and return `decision="disambiguation_requested"`, `sources=[]`, `llm_invoked=False` (and `allow_llm=False`, `cutoff_message=<question>` in `prepare_context()`).

### Tests for User Story 1

- [X] T010 [P] [US1] Add unit tests for `extract_search_term()`, `build_disambiguation_options()` (2 options, cap at 5 with `additional_matches_count`), and `format_disambiguation_question()` (no emojis, no leaked stats/numbers) in `agent/tests/unit/test_disambiguation.py`.

**Checkpoint**: User Story 1 is independently functional and testable — ambiguous cross-source queries interrupt cleanly with persisted state and zero leaked content.

---

## Phase 4: User Story 2 - Resolución Determinista de la Intención tras la Aclaración (Priority: P1)

**Goal**: Interpret the user's free-text reply on the next turn, clear `pending_disambiguation`, and execute a deterministic search exclusively against the chosen source (manual rules in Qdrant, spell/ability in MongoDB CSV, or both separately) without re-triggering disambiguation.

**Independent Test**: Starting from a pending disambiguation for `"explícame el karma"`, run independent turn-2 tests with `"Sobre la mecánica"` (Qdrant-only), `"El hechizo"` (CSV-only with `try_format_spell_response()`), and `"ambas"` (both sections separated), plus turn-3 verifying no stale state remains.

### Implementation for User Story 2

- [X] T011 [P] [US2] Implement `resolve_disambiguation_reply()` in `agent/src/dmai_agent/graph/disambiguation.py` with accent/case-insensitive Spanish matching for ordinals (`"la primera"`, `"el 2"`), exact/partial option labels, category keywords (`"reglas"`, `"mecánica"`, `"manual"` vs. `"hechizo"`, `"habilidad"`), and `"ambas"`/`"ambos"`/`"las dos"`, returning `DisambiguationResolution` per `data-model.md` `DisambiguationResolution.action`, `DisambiguationResolution.selected_option`, `DisambiguationResolution.rules_query`, `DisambiguationResolution.spell_options`, and `DisambiguationResolution.reason`.
- [X] T012 [US2] Add routed single-source and dual-section execution helpers in `agent/src/dmai_agent/graph/workflow.py`: rules-only path (Qdrant excluding CSV chunks, no CSV lookup), spell-only path (MongoDB CSV lookup for selected `target_ref` formatted via `try_format_spell_response()`), and both-sources path separated under `### Reglas y mecánicas del manual` and `### Hechizo / habilidad` per `contracts/disambiguation-contract.md`.
- [X] T013 [US2] Integrate pending disambiguation check **before** `DomainPreFilter` and standard routing in both `ainvoke()` and `prepare_context()` in `agent/src/dmai_agent/graph/workflow.py`, clearing `pending_disambiguation=None` in `character_sessions` upon resolution, emitting structured `loguru` event (`event="disambiguation"`, `phase="resolved"`, `resolution_action`), and dispatching `select_rules`, `select_spell`, or `select_both` without re-running disambiguation.

### Tests for User Story 2

- [X] T014 [P] [US2] Add unit tests for `resolve_disambiguation_reply()` covering rules keywords, spell keywords, option names, ordinals, colloquial/unaccented variations, and `select_both` in `agent/tests/unit/test_disambiguation.py`.
- [X] T015 [P] [US2] Add integration tests for the 2-turn HITL happy path (`"explícame el karma"` → rules-only, → spell-only, → both separated, and Turn 3 clean state) in `agent/tests/integration/test_disambiguation_flow.py`.

**Checkpoint**: User Stories 1 and 2 together deliver the complete end-to-end 2-turn HITL disambiguation cycle.

---

## Phase 5: User Story 3 - Ejecución Directa sin Interrupción en Consultas Inequívocas (Priority: P2)

**Goal**: Ensure unambiguous queries (explicit source, single-source matches even with multiple hits in that same source, zero matches, greetings, out-of-domain, or character creation) bypass disambiguation and respond directly.

**Independent Test**: Send `"muéstrame el hechizo Toque de Karma"`, `"¿cuáles son las reglas de iniciativa?"`, a query with multiple spells and zero rules, an unknown topic query, a greeting, and an out-of-domain query; verify none return `decision == "disambiguation_requested"`.

### Implementation for User Story 3

- [X] T016 [P] [US3] Implement `detect_explicit_source()` returning `"rules" | "spells" | None` in `agent/src/dmai_agent/graph/disambiguation.py` to detect queries explicitly scoped to rules/mechanics/manual or spells/abilities/conjuros.
- [X] T017 [US3] Guard the ambiguity probe in `agent/src/dmai_agent/graph/workflow.py` so disambiguation is skipped when `intent` is `greeting`, `out_of_domain`, or `character_creation`, when `detect_explicit_source()` is non-`None`, when only one source returns matches, or when neither source matches (`no_data_cutoff`).

### Tests for User Story 3

- [X] T018 [P] [US3] Add unit tests for `detect_explicit_source()` in `agent/tests/unit/test_disambiguation.py` and integration tests confirming explicit-source, single-source (including multiple spells with no rule match), zero-match (`no_data_cutoff`), greeting, and out-of-domain queries bypass disambiguation in `agent/tests/integration/test_disambiguation_flow.py`.

**Checkpoint**: All unambiguous queries flow directly with zero unnecessary interruptions.

---

## Phase 6: User Story 4 - Aislamiento de Sesión y Manejo de Respuestas Inesperadas (Priority: P2)

**Goal**: Guarantee strict `session_key` isolation and deterministic handling for cancellations, vague/ambiguous replies (max 1 retry), topic changes (`new_query`), and temporary probe failures.

**Independent Test**: Test concurrent pending state in Session A vs. clean Session B, cancellation (`"cancelar"`), vague reply retry limit (`"no sé, tú dime"` twice), new-topic override (`"¿cómo se calcula el daño por caída?"`), and probe exception returning `temporary_unavailable`.

### Implementation for User Story 4

- [X] T019 [P] [US4] Implement `format_disambiguation_retry()` and extend `resolve_disambiguation_reply()` in `agent/src/dmai_agent/graph/disambiguation.py` to classify `cancel`, `ambiguous_reply` (including generic affirmations, indecisive replies, or bare `"el hechizo"` when multiple `spell_ability` options exist), and `new_query` (topic change).
- [X] T020 [US4] Handle `cancel`, `ambiguous_reply` (single retry incrementing `PendingDisambiguation.retry_count` from `0` to `1` per `data-model.md`, then clearing and returning `decision="disambiguation_cancelled"` on the second failure), `new_query` (clearing pending state and executing full normal flow including disambiguation if the new query is ambiguous), session reset/archived-session cleanup (treating stale pending state as cleared without re-prompting), and probe failure (`decision="temporary_unavailable"`) in `agent/src/dmai_agent/graph/workflow.py`, emitting `loguru` phases `"retry"`, `"cancelled"`, `"expired"` (on reset/stale session cleanup), `"new_query_override"`, and `"probe_unavailable"`.

### Tests for User Story 4

- [X] T021 [P] [US4] Add integration tests for cross-session isolation (`session_key` A vs. B), cancellation, retry limit (`retry_count` 0 → 1 → cleared), new-topic override, session reset cleanup (`archive_and_reset_character()` clearing `pending_disambiguation`), and source probe unavailability (`temporary_unavailable`) in `agent/tests/integration/test_disambiguation_flow.py`.

**Checkpoint**: All 4 user stories are independently functional, isolated, and resilient to unexpected replies and source failures.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Final regression validation, contract verification, and clean-up across all stories.

- [X] T022 Run the targeted disambiguation tests and regression suite from `specs/008-intent-disambiguation-hitl/quickstart.md` (`uv run pytest tests/unit/test_disambiguation.py tests/integration/test_disambiguation_flow.py tests/unit/test_langgraph_flow.py tests/unit/test_mongo_store.py tests/unit/test_rules_rag_subgraph.py -v`) from `agent/` and resolve any failures.
- [X] T023 [P] Verify structured `loguru` events (`event="disambiguation"`), HTTP contract invariants (`sources=[]`, `llm_invoked=False`, `allow_llm=False` in `prepare_context()`), and absence of hardcoded secrets or URIs across modified files against `specs/008-intent-disambiguation-hitl/contracts/disambiguation-contract.md`.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately.
- **Foundational (Phase 2)**: Depends on Phase 1 — **blocks all user stories**.
- **User Story 1 (Phase 3 - P1)**: Depends on Phase 2.
- **User Story 2 (Phase 4 - P1)**: Depends on Phase 2 and integrates with US1's pause/persistence flow.
- **User Story 3 (Phase 5 - P2)**: Depends on Phase 2 and US1's probe hook in `workflow.py`.
- **User Story 4 (Phase 6 - P2)**: Depends on Phase 2 and US2's `resolve_disambiguation_reply()` / workflow pending handler.
- **Polish (Phase 7)**: Depends on Phases 3–6.

### Parallel Opportunities

- **Phase 2**: T002 (`schemas.py`) and T003 (`state.py`) can run in parallel; T004 (`mongo_store.py`) and T005 (`disambiguation.py`) follow T002.
- **Phase 3 (US1)**: T006 (`disambiguation.py` extraction/options) and T010 (`test_disambiguation.py`) can run in parallel with T008 (`workflow.py` probe) once signatures from T005 exist.
- **Phase 4 (US2)**: T011 (`disambiguation.py` resolver) and T014/T015 tests can be prepared in parallel before finalizing T013 wiring.
- **Phase 5 (US3)**: T016 (`detect_explicit_source()`) and T018 tests can run in parallel with T017 wiring.
- **Phase 6 (US4)**: T019 (`format_disambiguation_retry()` + edge reply rules) and T021 tests can run in parallel with T020 wiring.

---

## Parallel Example: User Story 1 & Foundation

```bash
# Phase 2 parallel schema + state updates:
Task: "T002 [P] Add DisambiguationOption, PendingDisambiguation, CharacterSession.pending_disambiguation in agent/src/dmai_agent/persistence/schemas.py"
Task: "T003 [P] Extend DecisionType and AgentGraphState in agent/src/dmai_agent/graph/state.py"

# Phase 3 (US1) parallel pure logic + unit tests:
Task: "T006 [P] [US1] Implement extract_search_term() and build_disambiguation_options() in agent/src/dmai_agent/graph/disambiguation.py"
Task: "T010 [P] [US1] Add unit tests for extraction, 5-option cap, and prompt formatting in agent/tests/unit/test_disambiguation.py"
```

---

## Implementation Strategy

### MVP First (User Stories 1 + 2)

1. Complete Phase 1 (Setup) and Phase 2 (Foundational).
2. Complete Phase 3 (US1: detect cross-source ambiguity, persist pending state, ask clean Spanish question).
3. Complete Phase 4 (US2: parse free-text reply, clear pending state, route deterministically to rules, spell, or both).
4. **STOP and VALIDATE**: Run `tests/unit/test_disambiguation.py` and `tests/integration/test_disambiguation_flow.py`.

### Incremental Delivery

1. Setup + Foundational → typed contracts & isolated MongoDB state ready.
2. Add US1 → safe interruption on cross-source ambiguity.
3. Add US2 → complete 2-turn deterministic resolution (**MVP**).
4. Add US3 → zero friction on unambiguous/single-source/out-of-domain queries.
5. Add US4 → full session isolation, retry limit, cancellation, topic switch, and probe failure handling.
6. Run Phase 7 regression & contract verification.

---

## Notes

- All tasks follow `- [ ] [TaskID] [P?] [Story?] Description with file path`.
- `data-model.md` is the canonical source for all constrained fields; every constrained field is explicitly cited in the implementing tasks.
- No changes are needed in `discord/` or `backoffice/` because both already treat `decision` as a generic string and support free-text chat turns.
