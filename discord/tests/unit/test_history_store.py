"""Unit tests for SessionMessageRecord and SessionHistoryStore (T037)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from pydantic import ValidationError
from pymongo import ASCENDING
from pymongo.errors import PyMongoError
import pytest

from dmai_discord.history_store import SessionHistoryStore, SessionMessageRecord
from tests.conftest import FakeInMemoryCollection


def test_session_message_record_validation() -> None:
    """SessionMessageRecord validates scope, guild_id coherence, session_key pattern, role, content, and forbids extras."""
    rec = SessionMessageRecord(
        scope="guild",
        guild_id=111111111,
        session_key="discord:thread:1001",
        role="user",
        content="  Hola asistente  ",
    )
    assert rec.scope == "guild"
    assert rec.guild_id == 111111111
    assert rec.session_key == "discord:thread:1001"
    assert rec.content == "Hola asistente"

    dm_rec = SessionMessageRecord(
        scope="dm",
        guild_id=None,
        session_key="discord:dm:2002",
        role="assistant",
        content="Respuesta válida",
    )
    assert dm_rec.scope == "dm"
    assert dm_rec.guild_id is None
    assert dm_rec.session_key == "discord:dm:2002"

    # guild scope requires guild_id > 0 and discord:thread:* session_key
    with pytest.raises(ValidationError):
        SessionMessageRecord(scope="guild", guild_id=None, session_key="discord:thread:1", role="user", content="Hola")
    with pytest.raises(ValidationError):
        SessionMessageRecord(scope="guild", guild_id=0, session_key="discord:thread:1", role="user", content="Hola")
    with pytest.raises(ValidationError):
        SessionMessageRecord(scope="guild", guild_id=123, session_key="discord:dm:1", role="user", content="Hola")

    # dm scope requires guild_id=None and discord:dm:* session_key
    with pytest.raises(ValidationError):
        SessionMessageRecord(scope="dm", guild_id=123, session_key="discord:dm:1", role="user", content="Hola")
    with pytest.raises(ValidationError):
        SessionMessageRecord(scope="dm", guild_id=None, session_key="discord:thread:1", role="user", content="Hola")

    with pytest.raises(ValidationError):
        SessionMessageRecord(scope="dm", session_key="invalid:key", role="user", content="Hola")

    with pytest.raises(ValidationError):
        SessionMessageRecord(scope="dm", session_key="discord:dm:1", role="system", content="Hola")  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        SessionMessageRecord(scope="dm", session_key="discord:dm:1", role="user", content="   ")

    with pytest.raises(ValidationError):
        SessionMessageRecord(
            scope="dm",
            session_key="discord:dm:1",
            role="user",
            content="Hola",
            extra_field="nope",  # type: ignore[call-arg]
        )


async def test_history_store_ensure_indexes_and_error_handling(
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """ensure_indexes creates idx_discord_history_scope_guild_session_created and degrades gracefully on PyMongoError."""
    store = SessionHistoryStore(collection=fake_history_collection, window_size=10)
    ok = await store.ensure_indexes()

    assert ok is True
    assert len(fake_history_collection.indexes) == 1
    idx = fake_history_collection.indexes[0]
    assert idx["name"] == "idx_discord_history_scope_guild_session_created"
    assert idx["keys"] == [
        ("scope", ASCENDING),
        ("guild_id", ASCENDING),
        ("session_key", ASCENDING),
        ("created_at", ASCENDING),
    ]

    fake_history_collection.fail_with = PyMongoError("Simulated index error")
    assert await store.ensure_indexes() is False


async def test_history_store_cross_session_isolation(
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """Turns stored in separate thread and DM sessions never leak into one another."""
    store = SessionHistoryStore(collection=fake_history_collection, window_size=10)

    await store.append_exchange(
        session_key="discord:thread:101",
        scope="guild",
        guild_id=1001,
        user_content="Mi personaje es un guerrero enano.",
        assistant_content="Anotado: guerrero enano.",
    )
    await store.append_exchange(
        session_key="discord:thread:202",
        scope="guild",
        guild_id=2002,
        user_content="Mi personaje es una maga élfica.",
        assistant_content="Anotado: maga élfica.",
    )
    await store.append_exchange(
        session_key="discord:dm:900",
        scope="dm",
        guild_id=None,
        user_content="Consulta privada por DM.",
        assistant_content="Respuesta privada por DM.",
    )

    # Verify via fresh store (simulating restart / MongoDB read)
    fresh_store = SessionHistoryStore(collection=fake_history_collection, window_size=10)
    h_thread_1 = await fresh_store.get_recent_messages("discord:thread:101", scope="guild", guild_id=1001)
    h_thread_1_wrong_guild = await fresh_store.get_recent_messages("discord:thread:101", scope="guild", guild_id=2002)
    h_thread_2 = await fresh_store.get_recent_messages("discord:thread:202", scope="guild", guild_id=2002)
    h_dm = await fresh_store.get_recent_messages("discord:dm:900", scope="dm", guild_id=None)
    h_empty = await fresh_store.get_recent_messages("discord:thread:303", scope="guild", guild_id=1001)

    assert h_thread_1_wrong_guild == []

    assert [(m.role, m.content) for m in h_thread_1] == [
        ("user", "Mi personaje es un guerrero enano."),
        ("assistant", "Anotado: guerrero enano."),
    ]
    assert [(m.role, m.content) for m in h_thread_2] == [
        ("user", "Mi personaje es una maga élfica."),
        ("assistant", "Anotado: maga élfica."),
    ]
    assert [(m.role, m.content) for m in h_dm] == [
        ("user", "Consulta privada por DM."),
        ("assistant", "Respuesta privada por DM."),
    ]
    assert h_empty == []


async def test_history_store_sliding_window_and_monotonic_timestamps(
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """Sliding window returns the last N messages in strict chronological order with monotonic timestamps."""
    store = SessionHistoryStore(collection=fake_history_collection, window_size=4)

    all_timestamps = []
    for i in range(1, 5):
        u_rec, a_rec = await store.append_exchange(
            session_key="discord:thread:500",
            scope="guild",
            guild_id=5000,
            user_content=f"Pregunta {i}",
            assistant_content=f"Respuesta {i}",
        )
        assert a_rec.created_at > u_rec.created_at
        all_timestamps.extend([u_rec.created_at, a_rec.created_at])

    # Strictly monotonic across all rapid consecutive exchanges
    assert all_timestamps == sorted(all_timestamps)
    assert len(set(all_timestamps)) == len(all_timestamps)

    # Fresh store reads from MongoDB and preserves chronological sliding window of 4 messages (turns 3 & 4)
    restarted_store = SessionHistoryStore(collection=fake_history_collection, window_size=4)
    recent = await restarted_store.get_recent_messages("discord:thread:500", scope="guild", guild_id=5000)
    assert [(m.role, m.content) for m in recent] == [
        ("user", "Pregunta 3"),
        ("assistant", "Respuesta 3"),
        ("user", "Pregunta 4"),
        ("assistant", "Respuesta 4"),
    ]


async def test_history_store_graceful_degradation_on_pymongo_error(
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """Transient PyMongoError on write or read falls back cleanly to in-memory cache without crashing."""
    store = SessionHistoryStore(collection=fake_history_collection, window_size=6)

    # Hydrate empty session first
    assert await store.get_recent_messages("discord:dm:777", scope="dm", guild_id=None) == []

    # Simulate MongoDB outage during write
    fake_history_collection.fail_with = PyMongoError("MongoDB unreachable")
    u_rec, a_rec = await store.append_exchange(
        session_key="discord:dm:777",
        scope="dm",
        guild_id=None,
        user_content="Turno durante caída de MongoDB",
        assistant_content="Respuesta mantenida en caché",
    )
    assert u_rec.content == "Turno durante caída de MongoDB"
    assert a_rec.content == "Respuesta mantenida en caché"
    assert fake_history_collection.docs == []

    # Read still serves from bounded in-memory cache
    cached_history = await store.get_recent_messages("discord:dm:777", scope="dm", guild_id=None)
    assert [(m.role, m.content) for m in cached_history] == [
        ("user", "Turno durante caída de MongoDB"),
        ("assistant", "Respuesta mantenida en caché"),
    ]

    # Cold store reading during outage degrades gracefully to empty list
    cold_store = SessionHistoryStore(collection=fake_history_collection, window_size=6)
    assert await cold_store.get_recent_messages("discord:dm:888", scope="dm", guild_id=None) == []


def test_session_message_record_normalizes_naive_and_offset_datetimes_to_utc() -> None:
    """SessionMessageRecord normalizes offset-naive datetimes as UTC and converts offset-aware datetimes to UTC."""
    naive_dt = datetime(2026, 12, 2, 14, 14, 39, 821000)
    naive_rec = SessionMessageRecord(
        scope="dm",
        guild_id=None,
        session_key="discord:dm:4242",
        role="user",
        content="Consulta con timestamp naive",
        created_at=naive_dt,
    )
    assert naive_rec.created_at.tzinfo == timezone.utc
    assert naive_rec.created_at == datetime(2026, 12, 2, 14, 14, 39, 821000, tzinfo=timezone.utc)

    plus_two = timezone(timedelta(hours=2))
    offset_dt = datetime(2026, 12, 2, 16, 14, 39, 821000, tzinfo=plus_two)
    offset_rec = SessionMessageRecord(
        scope="dm",
        guild_id=None,
        session_key="discord:dm:4242",
        role="assistant",
        content="Respuesta con offset +02:00",
        created_at=offset_dt,
    )
    assert offset_rec.created_at.tzinfo == timezone.utc
    assert offset_rec.created_at == datetime(2026, 12, 2, 14, 14, 39, 821000, tzinfo=timezone.utc)


async def test_history_store_hydrates_naive_mongodb_datetimes_and_appends_without_type_error(
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """Hydrating offset-naive datetimes from MongoDB followed by append_exchange succeeds with monotonic UTC timestamps."""
    session_key = "discord:dm:5150"
    prior_user_naive = datetime(2026, 12, 2, 14, 14, 39, 820000)
    prior_assistant_naive = datetime(2026, 12, 2, 14, 14, 39, 821000)
    fake_history_collection.docs.extend(
        [
            {
                "_id": 1,
                "scope": "dm",
                "guild_id": None,
                "session_key": session_key,
                "role": "user",
                "content": "Pregunta anterior",
                "created_at": prior_user_naive,
            },
            {
                "_id": 2,
                "scope": "dm",
                "guild_id": None,
                "session_key": session_key,
                "role": "assistant",
                "content": "Respuesta anterior",
                "created_at": prior_assistant_naive,
            },
        ]
    )

    # Fresh store simulates bot restart where cache/_last_ts must hydrate from MongoDB
    restarted_store = SessionHistoryStore(collection=fake_history_collection, window_size=10)
    hydrated = await restarted_store.get_recent_messages(session_key, scope="dm", guild_id=None)
    assert [(m.role, m.content) for m in hydrated] == [
        ("user", "Pregunta anterior"),
        ("assistant", "Respuesta anterior"),
    ]

    # Appending a new exchange must not raise TypeError comparing naive vs aware datetimes
    user_rec, assistant_rec = await restarted_store.append_exchange(
        session_key=session_key,
        scope="dm",
        guild_id=None,
        user_content="Explicame como funciona la cordura en un usuario de sombras",
        assistant_content="La cordura en un usuario de sombras...",
    )
    expected_prior_utc = prior_assistant_naive.replace(tzinfo=timezone.utc)
    assert user_rec.created_at.tzinfo == timezone.utc
    assert assistant_rec.created_at.tzinfo == timezone.utc
    assert user_rec.created_at > expected_prior_utc
    assert assistant_rec.created_at > user_rec.created_at

    # Verify ordering in memory
    all_recent = await restarted_store.get_recent_messages(session_key, scope="dm", guild_id=None)
    assert [(m.role, m.content) for m in all_recent] == [
        ("user", "Pregunta anterior"),
        ("assistant", "Respuesta anterior"),
        ("user", "Explicame como funciona la cordura en un usuario de sombras"),
        ("assistant", "La cordura en un usuario de sombras..."),
    ]
