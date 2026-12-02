"""Unit tests for SessionMessageRecord and SessionHistoryStore (T037)."""

from __future__ import annotations

from pydantic import ValidationError
from pymongo import ASCENDING
from pymongo.errors import PyMongoError
import pytest

from dmai_discord.history_store import SessionHistoryStore, SessionMessageRecord
from tests.conftest import FakeInMemoryCollection


def test_session_message_record_validation() -> None:
    """SessionMessageRecord validates session_key pattern, role literal, non-empty content, and forbids extras."""
    rec = SessionMessageRecord(
        session_key="discord:thread:1001",
        role="user",
        content="  Hola asistente  ",
    )
    assert rec.session_key == "discord:thread:1001"
    assert rec.content == "Hola asistente"

    dm_rec = SessionMessageRecord(
        session_key="discord:dm:2002",
        role="assistant",
        content="Respuesta válida",
    )
    assert dm_rec.session_key == "discord:dm:2002"

    with pytest.raises(ValidationError):
        SessionMessageRecord(session_key="invalid:key", role="user", content="Hola")

    with pytest.raises(ValidationError):
        SessionMessageRecord(session_key="discord:dm:1", role="system", content="Hola")  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        SessionMessageRecord(session_key="discord:dm:1", role="user", content="   ")

    with pytest.raises(ValidationError):
        SessionMessageRecord(
            session_key="discord:dm:1",
            role="user",
            content="Hola",
            extra_field="nope",  # type: ignore[call-arg]
        )


async def test_history_store_ensure_indexes_and_error_handling(
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """ensure_indexes creates idx_discord_history_session_created and degrades gracefully on PyMongoError."""
    store = SessionHistoryStore(collection=fake_history_collection, window_size=10)
    ok = await store.ensure_indexes()

    assert ok is True
    assert len(fake_history_collection.indexes) == 1
    idx = fake_history_collection.indexes[0]
    assert idx["name"] == "idx_discord_history_session_created"
    assert idx["keys"] == [("session_key", ASCENDING), ("created_at", ASCENDING)]

    fake_history_collection.fail_with = PyMongoError("Simulated index error")
    assert await store.ensure_indexes() is False


async def test_history_store_cross_session_isolation(
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """Turns stored in separate thread and DM sessions never leak into one another."""
    store = SessionHistoryStore(collection=fake_history_collection, window_size=10)

    await store.append_exchange(
        session_key="discord:thread:101",
        user_content="Mi personaje es un guerrero enano.",
        assistant_content="Anotado: guerrero enano.",
    )
    await store.append_exchange(
        session_key="discord:thread:202",
        user_content="Mi personaje es una maga élfica.",
        assistant_content="Anotado: maga élfica.",
    )
    await store.append_exchange(
        session_key="discord:dm:900",
        user_content="Consulta privada por DM.",
        assistant_content="Respuesta privada por DM.",
    )

    # Verify via fresh store (simulating restart / MongoDB read)
    fresh_store = SessionHistoryStore(collection=fake_history_collection, window_size=10)
    h_thread_1 = await fresh_store.get_recent_messages("discord:thread:101")
    h_thread_2 = await fresh_store.get_recent_messages("discord:thread:202")
    h_dm = await fresh_store.get_recent_messages("discord:dm:900")
    h_empty = await fresh_store.get_recent_messages("discord:thread:303")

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
    recent = await restarted_store.get_recent_messages("discord:thread:500")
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
    assert await store.get_recent_messages("discord:dm:777") == []

    # Simulate MongoDB outage during write
    fake_history_collection.fail_with = PyMongoError("MongoDB unreachable")
    u_rec, a_rec = await store.append_exchange(
        session_key="discord:dm:777",
        user_content="Turno durante caída de MongoDB",
        assistant_content="Respuesta mantenida en caché",
    )
    assert u_rec.content == "Turno durante caída de MongoDB"
    assert a_rec.content == "Respuesta mantenida en caché"
    assert fake_history_collection.docs == []

    # Read still serves from bounded in-memory cache
    cached_history = await store.get_recent_messages("discord:dm:777")
    assert [(m.role, m.content) for m in cached_history] == [
        ("user", "Turno durante caída de MongoDB"),
        ("assistant", "Respuesta mantenida en caché"),
    ]

    # Cold store reading during outage degrades gracefully to empty list
    cold_store = SessionHistoryStore(collection=fake_history_collection, window_size=6)
    assert await cold_store.get_recent_messages("discord:dm:888") == []
