# Bug Assessment: Cross-Turn Context Contamination & Missing Standalone Query Rewriter

- **Slug**: stateless-rag-isolation
- **Created**: 2026-12-02T18:50:06+01:00
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

Acceptance Criteria (AC) provided for fixing cross-turn contamination and session isolation:

- **AC-1 (Standalone Query Rewriter)**:
  - **AC-1.1**: Query rewriter receives only the last 2–4 clean messages (user text and assistant final response) from the active session, strictly excluding any Qdrant chunks or retrieved context from previous turns.
  - **AC-1.2**: On a context-dependent follow-up question (e.g., *"¿y cómo se recupera?"*), the rewriter produces a standalone query including the subject from the prior turn.
  - **AC-1.3**: On an explicit topic switch between consecutive turns (e.g., *Karma* -> *Cordura*), the rewriter produces a query focused exclusively on the new topic, discarding prior turn concepts.
- **AC-2 (Stateless Generation & Strict Qdrant Retrieval)**:
  - **AC-2.1**: Vector search in Qdrant Cloud uses exclusively the rewritten query of the current turn.
  - **AC-2.2**: The message payload sent to Ollama for final answer generation is completely stateless with respect to chat history: it contains only the strict `system` prompt, freshly retrieved Qdrant chunks for the current turn, and the rewritten user query.
  - **AC-2.3**: Execution logs of the final prompt sent to the LLM contain no references or fragments from topics consulted in previous turns.
- **AC-3 (Session Isolation)**:
  - **AC-3.1**: In-memory storage or checkpointer for recent messages is indexed in isolation by unique session identifier (`user_id` + `channel_id` or `thread_id`), with no shared global state across users or DMs.
- **AC-4 (End-to-End Validation)**:
  - **AC-4.1**: In a single DM, asking about *Karma* followed immediately by *Cordura* results in the bot explaining only *Cordura* rules backed by Qdrant, without mixing *Karma* mechanics, terms, or hallucinations.

## Symptom

When a user asks about one manual topic (e.g., *Karma*) and immediately follows up in the same session with a new topic (e.g., *Cordura*), the final prompt sent to Ollama still includes `[HISTORIAL RECIENTE DE LA SESIÓN]` containing the full prior turns (up to 20 messages). This contaminates generation with prior-turn rules and terminology. Conversely, short context-dependent follow-ups (e.g., *"¿y cómo se recupera?"*) are sent verbatim to Qdrant without query rewriting, causing poor or empty retrieval.

## Reproduction

1. Open an active session (e.g., a Discord DM or Backoffice `/admin/sessions/{session_id}/chat`).
2. Send a rules query about *Karma* (Turn 1). `AgentWorkflow` retrieves *Karma* chunks, generates the response, and persists both user query and full assistant response to `character_sessions.recent_messages` (`MongoPersistenceService.save_turn`).
3. Immediately send a query about *Cordura* (Turn 2).
4. Observed: `_node_validate_and_route` loads up to `session_history_window * 2` messages (default 20), and `build_user_context_prompt` injects `[HISTORIAL RECIENTE DE LA SESIÓN]` (including the full *Karma* answer from Turn 1) into the `user_prompt` sent to Ollama, while `ANTI_CONTAMINATION_SYSTEM_PROMPT` explicitly authorizes reading `[HISTORIAL RECIENTE DE LA SESIÓN]`.
5. Observed (follow-up case): Sending *"¿y cómo se recupera?"* after Turn 1 passes the raw string directly to `self.retriever.search(query=query)` in `_node_retrieve_from_qdrant` without rewriting it into a standalone query.
6. Note for Discord Bot: If `RAG_CONTEXT_API_URL` is not configured (not present in `.env.example` or `docker-compose.yml`), `DMAIDiscordBot._dispatch_authorized_query` bypasses `api-agent` and Qdrant completely and sends up to `session_history_window` raw messages directly to `OllamaClient.chat`.

## Suspected Code Paths

- `agent/src/dmai_agent/graph/workflow.py:135-190` (`_node_validate_and_route`) — Loads `window=self.session_history_window` (default `10`, i.e. 20 messages) from `MongoPersistenceService.load_session_context` and stores it in `state["history"]`.
- `agent/src/dmai_agent/graph/workflow.py:281-293` (`_node_retrieve_from_qdrant`) — Searches Qdrant using raw `state.get("query", "")`; no standalone query rewriter node exists before retrieval.
- `agent/src/dmai_agent/graph/workflow.py:500-508` (`_node_generate_response`) & `agent/src/dmai_agent/graph/workflow.py:740-748` (`prepare_context`) — Passes `history=history` into `build_user_context_prompt(...)` when building the final Ollama `user_prompt`.
- `agent/src/dmai_agent/graph/prompts.py:22` (`ANTI_CONTAMINATION_SYSTEM_PROMPT`) — Explicitly instructs the LLM to use `[HISTORIAL RECIENTE DE LA SESIÓN]` alongside `[CONTEXTO DEL MANUAL]`.
- `agent/src/dmai_agent/graph/prompts.py:96-158` (`build_user_context_prompt`) — Appends `[HISTORIAL RECIENTE DE LA SESIÓN]` (lines 150–155) to the final `user_prompt` and uses raw `query` (line 157).
- `agent/src/dmai_agent/persistence/mongo_store.py:138-169` (`load_session_context`) — Fetches up to `max(window * 2, 2)` turns from `character_sessions` scoped by `session_key`.
- `agent/src/dmai_agent/graph/state.py:23-56` (`AgentGraphState`) — Lacks a `rewritten_query` field.
- `discord/src/dmai_discord/bot.py:254,293,314-358` (`_handle_dm_message`, `_handle_thread_message`, `_dispatch_authorized_query`) — Uses `discord:dm:<user_id>` and `discord:thread:<thread_id>`. When `rag_context_api_url` is set, calls `/agent/context` (`prepare_context`, which does not save normal turns to `character_sessions`), and receives `guarded.user_prompt` containing `[HISTORIAL RECIENTE DE LA SESIÓN]`. When `rag_context_api_url` is unset, sends `history_store` messages directly to Ollama without Qdrant.

## Root Cause Hypothesis

The current `AgentWorkflow` mixes conversational memory directly into the final RAG generation prompt instead of isolating history to a pre-retrieval query-rewriting stage. Specifically: (1) there is no standalone query rewriter node between `validate_and_route` and `retrieve_from_qdrant`, so follow-up queries are not contextualized for Qdrant; and (2) `build_user_context_prompt` and `ANTI_CONTAMINATION_SYSTEM_PROMPT` inject and authorize up to 20 turns of `[HISTORIAL RECIENTE DE LA SESIÓN]` in the final Ollama `user_prompt`, leaking prior-turn topics (such as *Karma* rules) into new-topic generations (such as *Cordura*). Confidence: **high**.

## Proposed Remediation

**Preferred**:
1. **Add a Standalone Query Rewriter stage in `AgentWorkflow`**:
   - Add `rewritten_query: str` to `AgentGraphState` (`agent/src/dmai_agent/graph/state.py`).
   - Add a `rewrite_query` node (or pre-retrieval step in `prepare_context`) invoked for `rules_query` / `character_creation` turns.
   - Pass **only** the last 2–4 clean `(role, content)` messages (strip any Qdrant chunks/sources/metadata; note `ConversationTurn.content` in `character_sessions` stores the final assistant text, though `sources` or `[CONTEXTO DEL MANUAL]` must never be passed) plus the current `query` to a dedicated query-rewriting prompt on `llm_client.generate(...)` (with a fast fallback to raw `query` if `history` is empty or rewriting times out).
   - Instruct the rewriter to resolve anaphora/follow-ups using the prior subject (AC-1.2) and to discard prior subjects completely on explicit topic switches (AC-1.3).
2. **Enforce Stateless Final Generation**:
   - Update `_node_retrieve_from_qdrant` (`workflow.py`) to query `self.retriever.search(query=rewritten_query, ...)`.
   - Remove `history` injection from `build_user_context_prompt` (`prompts.py:150-155`) for final RAG generation, update line 157 to use `rewritten_query`, and remove `[HISTORIAL RECIENTE DE LA SESIÓN]` from `ANTI_CONTAMINATION_SYSTEM_PROMPT` (`prompts.py:22`).
   - Keep `build_greeting_user_prompt` (or limit it to last 2–4 clean messages) only for pure greetings if needed, or make it stateless as well.
   - Ensure debug/execution logging of the final LLM prompt (if enabled or in tests) verifies zero prior-turn references/chunks appear in the final payload.
3. **Ensure Session Isolation & Discord Alignment**:
   - Verify all session storage (`MongoPersistenceService`, `SessionHistoryStore`, and any optional LangGraph checkpointer if added) is keyed strictly by isolated `session_key` (`user_id` + `channel_id`/`thread_id` where applicable, e.g., `discord:dm:<user_id>:<channel_id>` or ensuring `discord:dm:<user_id>` / `discord:thread:<thread_id>` cannot collide across users/channels).
   - Align `discord-bot` (`bot.py`) so `/agent/context` or `/agent/query` is used consistently and `character_sessions` receives the clean user/assistant turns even in `/agent/context` mode (or route Discord through `/agent/query`).

**Alternatives**:
- *Heuristic-only topic-switch detector without LLM rewriting*: Faster, avoids an extra Ollama call per turn, but cannot reliably resolve natural-language follow-ups like *"¿y cómo se recupera?"* (fails AC-1.2).

**Files likely to change**:
- `agent/src/dmai_agent/graph/state.py`
- `agent/src/dmai_agent/graph/prompts.py`
- `agent/src/dmai_agent/graph/workflow.py`
- `agent/src/dmai_agent/persistence/mongo_store.py` (if windowing/clean message projection is added)
- `agent/src/dmai_agent/persistence/schemas.py` (if `session_key` format changes to include `user_id` + `channel_id`)
- `discord/src/dmai_discord/bot.py` & `discord/src/dmai_discord/ollama_client.py` (if Discord DM/thread session key or `/agent/context` turn persistence is updated)
- `agent/tests/unit/test_langgraph_flow.py`, `agent/tests/unit/test_payload_validation.py`, `agent/tests/integration/test_api_agent.py`

**Tests to add or update**:
- Unit test verifying the query rewriter receives at most the last 2–4 clean `(user, assistant)` messages and zero Qdrant chunks/sources (AC-1.1).
- Unit test verifying follow-up query rewriting (*"¿y cómo se recupera?"* after *Karma* -> query includes *Karma*) and topic-switch rewriting (*Karma* -> *Cordura* -> query contains only *Cordura*) (AC-1.2, AC-1.3).
- Unit test verifying `_node_retrieve_from_qdrant` receives `rewritten_query` and `_node_generate_response` sends a stateless payload to `llm_client.generate` with zero `[HISTORIAL RECIENTE DE LA SESIÓN]` or prior-turn text (AC-2.1, AC-2.2, AC-2.3).
- Unit/integration test verifying session isolation across distinct `user_id` + `channel_id`/`thread_id` keys (AC-3.1).
- End-to-end / integration test simulating *Karma* followed by *Cordura* in the same DM session and asserting zero *Karma* terms/chunks in the final prompt and response (AC-4.1).

## Risks & Considerations

- **Latency & Concurrency (`INFERENCE_MAX_CONCURRENCY=1`)**: Adding an LLM-based query rewriter introduces a second `OllamaLLMClient.generate` call per turn when `history` is non-empty. Under CPU-only Ollama (`INFERENCE_MAX_CONCURRENCY=1`), skipping the rewriter when `history` is empty (first turn) and using a tight timeout + fallback to raw `query` will be important to avoid hitting `LLM_GENERATION_TIMEOUT_SECONDS`.
- **Existing Tests**: Existing unit tests in `agent/tests/unit/test_langgraph_flow.py` or `test_character_flow.py` may assert `[HISTORIAL RECIENTE DE LA SESIÓN]` in `user_prompt` and will need updating.
- **Character Creation Turns**: `character_creation` turns rely on `character_sheet` state from MongoDB (`[ESTADO ACTUAL DE LA FICHA DE PERSONAJE]`), which is structured sheet state rather than chat history; ensure removing chat `history` from `build_user_context_prompt` preserves `character_sheet` context.

## Open Questions

- [NEEDS CLARIFICATION: Should `discord-bot` always route through `api-agent` (`/agent/query` or `/agent/context` with `RAG_CONTEXT_API_URL` required), or does `bot.py` also need a local standalone query rewriter when `RAG_CONTEXT_API_URL` is unset?]
- [NEEDS CLARIFICATION: Should `session_key` for Discord DMs and threads be updated to explicitly encode both `user_id` and `channel_id`/`thread_id` (e.g. `discord:dm:<user_id>:<channel_id>`), or is `discord:dm:<user_id>` + `discord:thread:<thread_id>` (with `owner_user_id` check) sufficient for AC-3.1?]
