"""Unit tests for ThreadSessionRecord and ThreadSessionStore (User Story 2)."""

from __future__ import annotations

import asyncio
import pytest
from pydantic import ValidationError
from pymongo.errors import PyMongoError

from dmai_discord.thread_store import ThreadSessionRecord, ThreadSessionStore
from tests.conftest import FakeInMemoryCollection


def test_thread_session_record_validation() -> None:
    """ThreadSessionRecord enforces positive IDs and matching discord:thread:<thread_id> session_key."""
    record = ThreadSessionRecord(
        thread_id=987654321,
        owner_user_id=123456789,
        guild_id=111111111,
        channel_id=333333333,
        session_key="discord:thread:987654321",
    )
    assert record.session_key == "discord:thread:987654321"

    with pytest.raises(ValidationError):
        ThreadSessionRecord(
            thread_id=0,
            owner_user_id=123456789,
            guild_id=111111111,
            channel_id=333333333,
            session_key="discord:thread:0",
        )

    with pytest.raises(ValidationError):
        ThreadSessionRecord(
            thread_id=987654321,
            owner_user_id=123456789,
            guild_id=111111111,
            channel_id=333333333,
            session_key="discord:thread:999999999",
        )


async def test_thread_store_ensure_indexes(fake_mongo_collection: FakeInMemoryCollection) -> None:
    """ensure_indexes creates uq_thread_id (unique) and idx_guild_owner_threads composite index."""
    store = ThreadSessionStore(collection=fake_mongo_collection)
    ok = await store.ensure_indexes()

    assert ok is True
    index_names = {idx["name"]: idx for idx in fake_mongo_collection.indexes}
    assert "uq_thread_id" in index_names
    assert index_names["uq_thread_id"]["unique"] is True
    assert "idx_guild_owner_threads" in index_names
    assert index_names["idx_guild_owner_threads"]["keys"] == [("guild_id", 1), ("owner_user_id", 1)]


async def test_thread_store_register_get_and_cache_fallback(
    fake_mongo_collection: FakeInMemoryCollection,
) -> None:
    """register_thread persists to MongoDB and populates cache; cold store reads from MongoDB."""
    store = ThreadSessionStore(collection=fake_mongo_collection)
    created = await store.register_thread(
        thread_id=555001,
        owner_user_id=777001,
        guild_id=111111111,
        channel_id=333333333,
    )

    assert created.session_key == "discord:thread:555001"
    assert len(fake_mongo_collection.docs) == 1

    # In-memory cache hit works even if MongoDB is temporarily failing
    fake_mongo_collection.fail_with = PyMongoError("Simulated transient failure")
    cached_hit = await store.get_by_thread_id(555001)
    assert cached_hit is not None
    assert cached_hit.owner_user_id == 777001

    # Fresh store (simulating bot restart) loads from MongoDB on cache miss
    fake_mongo_collection.fail_with = None
    restarted_store = ThreadSessionStore(collection=fake_mongo_collection)
    loaded = await restarted_store.get_by_thread_id(555001)
    assert loaded is not None
    assert loaded.thread_id == 555001
    assert loaded.owner_user_id == 777001
    assert loaded.session_key == "discord:thread:555001"

    # Non-existent thread returns None
    assert await restarted_store.get_by_thread_id(999999) is None


async def test_thread_store_touch_activity(
    fake_mongo_collection: FakeInMemoryCollection,
) -> None:
    """touch_activity updates last_activity_at in both cache and MongoDB."""
    store = ThreadSessionStore(collection=fake_mongo_collection)
    created = await store.register_thread(
        thread_id=555002,
        owner_user_id=777002,
        guild_id=111111111,
        channel_id=333333333,
    )
    initial_ts = created.last_activity_at

    await asyncio.sleep(0.01)
    updated_ts = await store.touch_activity(555002)

    assert updated_ts is not None
    assert updated_ts >= initial_ts
    fetched = await store.get_by_thread_id(555002)
    assert fetched is not None
    assert fetched.last_activity_at == updated_ts
    assert fake_mongo_collection.docs[0]["last_activity_at"] == updated_ts
