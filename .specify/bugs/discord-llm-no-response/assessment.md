# Bug Assessment: TypeError comparing offset-naive and offset-aware datetimes in SessionHistoryStore blocks Discord replies

- **Slug**: discord-llm-no-response
- **Created**: 2026-12-02T18:19:00+01:00
- **Source**: pasted text
- **Verdict**: valid
- **Severity**: high

## Report (verbatim or summarized)

> ```text
> 2026-12-02 18:16:34 | ERROR    | discord.client:on_error - Ignoring exception in on_message
> ...
>   File "C:\Users\pjste\Documents\GitHub\dm_ai_assistant\discord\src\dmai_discord\bot.py", line 212, in on_message
>     await self._handle_dm_message(message, content)
>   File "C:\Users\pjste\Documents\GitHub\dm_ai_assistant\discord\src\dmai_discord\bot.py", line 281, in _handle_dm_message
>     await self._dispatch_authorized_query(
>   File "C:\Users\pjste\Documents\GitHub\dm_ai_assistant\discord\src\dmai_discord\bot.py", line 471, in _dispatch_authorized_query
>     await self.history_store.append_exchange(
>   File "C:\Users\pjste\Documents\GitHub\dm_ai_assistant\discord\src\dmai_discord\history_store.py", line 196, in append_exchange
>     user_ts = now if (prev_ts is None or now > prev_ts) else prev_ts + timedelta(microseconds=1)
>       prev_ts = datetime.datetime(2026, 12, 2, 14, 14, 39, 821000)
>       now     = datetime.datetime(2026, 12, 2, 17, 16, 34, 389515, tzinfo=datetime.timezone.utc)
>
> TypeError: can't compare offset-naive and offset-aware datetimes
> ```

## Symptom

When an authorized user sends a DM (or thread message) in a session that already has persisted history in MongoDB, Ollama generates a response, but `SessionHistoryStore.append_exchange()` raises `TypeError: can't compare offset-naive and offset-aware datetimes` before `channel.send()` is called. As a result, `discord.py` catches and logs the unhandled exception in `on_message`, and the user receives no reply in Discord.

## Reproduction

1. Run the Discord bot connected to a real MongoDB instance (`AsyncIOMotorClient` with default settings).
2. Send an authorized DM (or `/asistente` thread message) so that at least one exchange is persisted in the `discord_session_history` collection.
3. Restart the bot (so the in-memory `_cache` / `_last_ts` is empty and must hydrate from MongoDB on the next turn).
4. Send another authorized message in the same DM or thread (e.g. `"Explicame como funciona la cordura en un usuario de sombras"`).
5. Observe that `get_recent_messages()` loads prior `created_at` values from MongoDB as offset-naive `datetime` objects, and `append_exchange()` crashes at `history_store.py:196` comparing `now` (offset-aware UTC) with `prev_ts` (offset-naive), preventing the Discord reply from being sent.

## Suspected Code Paths

- `discord/src/dmai_discord/history_store.py:89-93` (`SessionHistoryStore.__init__`) — Instantiates `AsyncIOMotorClient` without `tz_aware=True`, so PyMongo/Motor decodes BSON `Date` fields as offset-naive UTC `datetime` objects by default.
- `discord/src/dmai_discord/history_store.py:35-38, 152-162` (`SessionMessageRecord`, `SessionHistoryStore.get_recent_messages`) — `SessionMessageRecord.created_at` does not normalize naive `datetime` values to UTC (`timezone.utc`). When `get_recent_messages()` hydrates records from MongoDB, `self._last_ts[cleaned_key]` and `self._cache[cleaned_key]` store offset-naive `datetime` instances.
- `discord/src/dmai_discord/history_store.py:190-197` (`SessionHistoryStore.append_exchange`) — Computes `now = datetime.now(timezone.utc)` (offset-aware) and compares `now > prev_ts` (and `cached[-1].created_at > prev_ts`), raising `TypeError: can't compare offset-naive and offset-aware datetimes` whenever `prev_ts` came from MongoDB.
- `discord/src/dmai_discord/bot.py:471-482` (`DMAIDiscordBot._dispatch_authorized_query`) — Calls `await self.history_store.append_exchange(...)` outside the `try/except` block and before `await channel.send(chunk)`. Any unexpected exception in history persistence aborts `on_message` and drops the already-generated LLM response instead of delivering it to Discord.
- `discord/src/dmai_discord/thread_store.py:66-70` (`ThreadSessionStore.__init__`) — Also constructs `AsyncIOMotorClient` without `tz_aware=True` (latent inconsistency for `created_at` / `last_activity_at` if compared against `datetime.now(timezone.utc)`).

## Root Cause Hypothesis

PyMongo/Motor decodes BSON dates as offset-naive UTC `datetime` objects unless `tz_aware=True` is configured on the client. `SessionHistoryStore` writes timezone-aware UTC datetimes (`datetime.now(timezone.utc)`), but when hydrating an existing session from MongoDB via `get_recent_messages()`, MongoDB returns offset-naive `datetime` objects and `SessionMessageRecord` does not normalize them to `timezone.utc`. On the subsequent `append_exchange()` call, comparing `now` (offset-aware UTC) with `prev_ts` (offset-naive) raises `TypeError`. Because `bot.py:471` invokes `append_exchange()` outside error handling and prior to `channel.send()`, the LLM response is completely lost and never sent to Discord. Unit tests did not catch this because `FakeInMemoryCollection` preserves Python `datetime` objects in memory without BSON round-tripping. Confidence: high.

## Proposed Remediation

**Preferred**:
1. Add a UTC normalization validator on `SessionMessageRecord.created_at` (and a small helper `_ensure_utc(dt: datetime) -> datetime` in `history_store.py`) so that any naive `datetime` (e.g. decoded from MongoDB or injected in tests) is treated as UTC (`dt.replace(tzinfo=timezone.utc)`) and any aware `datetime` is converted via `dt.astimezone(timezone.utc)`. Apply `_ensure_utc` defensively to `prev_ts` and `cached[-1].created_at` comparisons in `get_recent_messages()` and `append_exchange()`.
2. Pass `tz_aware=True, tzinfo=timezone.utc` when creating `AsyncIOMotorClient` in `SessionHistoryStore.__init__` (and consistently in `ThreadSessionStore.__init__` as well as normalizing `ThreadSessionRecord` timestamps if needed).
3. In `DMAIDiscordBot._dispatch_authorized_query` (`discord/src/dmai_discord/bot.py`), guard `append_exchange()` (both at line 416 and line 471) with a `try/except Exception` that logs the failure without blocking delivery of the already-generated response to Discord (or send the Discord response even if persistence fails).

**Alternatives**:
- Only pass `tz_aware=True` to `AsyncIOMotorClient`: simpler, but fragile if a caller injects an external `client` or `collection` without `tz_aware=True` (such as a shared Motor client or a test fake simulating raw PyMongo documents). Combining `tz_aware=True` with model/store-level UTC normalization is safer.

**Files likely to change**:
- `discord/src/dmai_discord/history_store.py`
- `discord/src/dmai_discord/thread_store.py`
- `discord/src/dmai_discord/bot.py`
- `discord/tests/unit/test_history_store.py`
- `discord/tests/integration/test_bot_handlers.py`

**Tests to add or update**:
- Unit test in `discord/tests/unit/test_history_store.py` seeding `FakeInMemoryCollection` with offset-naive `created_at` datetimes (simulating real PyMongo/Motor BSON decoding), calling `get_recent_messages()` on a fresh store, and then calling `append_exchange()` to assert no `TypeError`, strict monotonic UTC-aware timestamps, and proper ordering.
- Unit test verifying `SessionMessageRecord` normalizes naive `created_at` to `timezone.utc`.
- Integration test in `discord/tests/integration/test_bot_handlers.py` verifying that an unexpected exception in `history_store.append_exchange()` is logged and does not prevent the LLM response from being sent to Discord.

## Risks & Considerations

- **MongoDB BSON millisecond precision**: MongoDB stores BSON `Date` values with millisecond precision (truncating microseconds). Normalizing to UTC fixes the `TypeError`, and monotonic bumping (`prev_ts + timedelta(microseconds=1)`) remains safe in memory, though sub-millisecond ties in MongoDB still rely on `_id` as the secondary sort key (already present at `history_store.py:147`).
- **Existing MongoDB documents**: No data migration is needed; existing BSON dates in MongoDB are already UTC timestamps and will decode cleanly once normalized on read / with `tz_aware=True`.
- **Behavioral contract on history write failure**: Catching unexpected exceptions around `append_exchange()` in `bot.py` ensures the user still receives the LLM reply while logging the error for operators, matching the graceful degradation already intended for `PyMongoError`.

## Open Questions

- None — root cause is directly confirmed by the traceback and source inspection.
