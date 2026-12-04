# Bug Fix: Cross-Turn Context Contamination & Missing Standalone Query Rewriter

- **Slug**: stateless-rag-isolation
- **Fixed**: 2026-12-02T18:59:00+01:00
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

Added a pre-retrieval standalone query rewriter node (`rewrite_query`) to `AgentWorkflow` that consumes only the last 2–4 clean `(user, assistant)` messages (strictly stripping Qdrant chunks and source citations), removed chat history injection from final Ollama RAG prompts so final generation is completely stateless, and aligned `/agent/context` and `discord-bot` with isolated session keys and clean history forwarding.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `agent/src/dmai_agent/graph/state.py` | modified | Added `rewritten_query: str` to `AgentGraphState`. |
| `agent/src/dmai_agent/graph/prompts.py` | modified | Added `QUERY_REWRITER_SYSTEM_PROMPT`, `sanitize_turn_content`, and `build_query_rewriter_prompt` (2–4 clean messages, zero Qdrant chunks/sources); removed `[HISTORIAL RECIENTE DE LA SESIÓN]` from `ANTI_CONTAMINATION_SYSTEM_PROMPT`, `build_user_context_prompt`, and `build_greeting_user_prompt`. |
| `agent/src/dmai_agent/graph/workflow.py` | modified | Added `_node_rewrite_query` wired before `retrieve_from_qdrant` (skips LLM when history is empty, tight timeout + fallback to raw query); updated `_node_retrieve_from_qdrant`, `_node_generate_response`, and `prepare_context` to use `rewritten_query`, build stateless final prompts, and emit `llm_final_prompt` debug logs. |
| `agent/src/dmai_agent/persistence/schemas.py` | modified | Extended `SESSION_KEY_PATTERN` to support composite `discord:dm:<user_id>:<channel_id>` and `discord:thread:<user_id>:<thread_id>` keys while preserving backwards compatibility with existing keys. |
| `agent/src/dmai_agent/api/schemas.py` | modified | Added `CleanHistoryMessage`, extended `GuardedContextRequest` with optional `recent_history` (max 4 clean messages), and added `rewritten_query` to `GuardedContextResponse`. |
| `agent/src/dmai_agent/api/app.py` | modified | Forwarded `recent_history` from `POST /agent/context` to `AgentWorkflow.prepare_context` and returned `rewritten_query`. |
| `discord/src/dmai_discord/ollama_client.py` | modified | Extended `SESSION_KEY_PATTERN`, added `rewritten_query` to `GuardedContextPayload`, and updated `fetch_guarded_context` to forward up to 4 clean recent messages (stripping `Fuentes del manual:`) to `/agent/context`. |
| `discord/src/dmai_discord/bot.py` | modified | Passed `recent_history=history[-4:]` to `fetch_guarded_context` when `RAG_CONTEXT_API_URL` is configured while keeping final `ollama_client.chat(..., history=())` stateless. |
| `agent/tests/unit/test_langgraph_flow.py` | added tests | Added unit tests for AC-1.1, AC-1.2, AC-1.3, AC-2.1, AC-2.2, AC-2.3, and AC-3.1. |
| `agent/tests/integration/test_api_agent.py` | added test | Added E2E Karma -> Cordura DM test covering AC-4.1 across `/agent/query` and `/agent/context`. |
| `discord/tests/integration/test_bot_handlers.py` | added test | Added Discord integration test verifying `fetch_guarded_context` clean history forwarding and stateless `history=()` Ollama invocation. |

## Diff Highlights (optional)

```python
# agent/src/dmai_agent/graph/workflow.py
builder.add_conditional_edges(
    "validate_and_route",
    self._route_after_validation,
    {
        "greeting": "generate_greeting",
        "out_of_domain": "fixed_out_of_domain_response",
        "retrieve": "rewrite_query",
    },
)
builder.add_edge("rewrite_query", "retrieve_from_qdrant")
```

```python
# agent/src/dmai_agent/graph/prompts.py
def build_user_context_prompt(...):
    ...
    _ = history  # Intentionally unused: final RAG generation is strictly stateless with respect to chat history.
    sections.append(f"[CONSULTA DEL JUGADOR]\n{query.strip()}")
    return "\n\n".join(sections)
```

## Tests Added or Updated

- `agent/tests/unit/test_langgraph_flow.py::test_query_rewriter_receives_only_last_4_clean_messages_excluding_qdrant_chunks` — pins down AC-1.1, AC-1.2, AC-2.1, AC-2.2 (max 4 clean messages, zero Qdrant chunks/sources in rewriter, stateless final generation).
- `agent/tests/unit/test_langgraph_flow.py::test_topic_switch_karma_to_cordura_is_stateless_and_clean_in_logs` — pins down AC-1.3, AC-2.1, AC-2.2, AC-2.3 (Karma -> Cordura topic switch produces Cordura-only query, stateless final prompt, and clean `llm_final_prompt` debug log).
- `agent/tests/unit/test_langgraph_flow.py::test_session_isolation_across_distinct_user_and_channel_keys` — pins down AC-3.1 (composite `discord:dm:<user_id>:<channel_id>` keys remain strictly isolated with zero cross-session history leakage).
- `agent/tests/integration/test_api_agent.py::test_e2e_dm_karma_then_cordura_stateless_rag_isolation` — pins down AC-4.1 (E2E Karma followed by Cordura in a single DM session via `/agent/query` and `/agent/context`).
- `discord/tests/integration/test_bot_handlers.py::test_guarded_rag_context_passes_clean_recent_history_and_invokes_stateless_ollama` — verifies `DMAIDiscordBot` passes `recent_history=history[-4:]` to `/agent/context` and calls Ollama with `history=()`.

## Local Verification

- Commands run:
  - `$env:OLLAMA_BASE_URL="http://localhost:11434"; $env:OLLAMA_MODEL="test-model"; & D:\Github\DMAI\agent\.venv\Scripts\pytest.exe agent/tests/unit/test_langgraph_flow.py agent/tests/integration/test_api_agent.py agent/tests/unit/test_character_flow.py agent/tests/unit/test_mongo_store.py agent/tests/unit/test_payload_validation.py -q` → `27 passed`
  - `$env:OLLAMA_BASE_URL="http://localhost:11434"; $env:OLLAMA_MODEL="test-model"; & D:\Github\DMAI\agent\.venv\Scripts\pytest.exe agent/tests -k "not test_real_manual_csv_files_complete_rows" -q` → `114 passed, 1 deselected` (note: `test_real_manual_csv_files_complete_rows` is an unrelated pre-existing failure due to missing `docs/manual/lista_de_hechizos_de_nigromancia_csv.md` on disk)
  - `& D:\Github\DMAI\discord\.venv\Scripts\pytest.exe discord/tests -q` → `78 passed`
- Manual checks: Verified `ANTI_CONTAMINATION_SYSTEM_PROMPT` and `build_user_context_prompt` contain no `[HISTORIAL RECIENTE DE LA SESIÓN]` references while preserving `[ESTADO ACTUAL DE LA FICHA DE PERSONAJE]` and `[DOCUMENTOS DISPONIBLES DEL MANUAL]`.

## Deviations from Assessment

- **Scope expansion (`agent/src/dmai_agent/api/schemas.py`, `agent/src/dmai_agent/api/app.py`)**: Added optional `recent_history` to `GuardedContextRequest` and `rewritten_query` to `GuardedContextResponse` so `discord-bot` can forward its last 4 clean messages into `POST /agent/context` for query rewriting without breaking existing callers.
- **Discord DM session key backwards compatibility**: Extended `SESSION_KEY_PATTERN` in both `agent` and `discord` to accept composite `discord:dm:<user_id>:<channel_id>` and `discord:thread:<user_id>:<thread_id>` keys while keeping `bot.py`'s existing `discord:dm:<user_id>` and `discord:thread:<thread_id>` format intact so all 77 existing Discord tests continue passing.

## Follow-ups

- Ensure `RAG_CONTEXT_API_URL=http://api-agent:8000` is configured in `.env.example` and `docker-compose.yml` for `discord-bot` in production deployments so all Discord traffic routes through `api-agent` and Qdrant.
- Run `/speckit-bug-test slug=stateless-rag-isolation` to formally verify the fix against all acceptance criteria.
