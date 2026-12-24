"""Unit tests for BotConfigStore and BotConfigRecord."""

from __future__ import annotations

import pytest

from dmai_discord.config_store import BotConfigRecord, BotConfigStore
from tests.conftest import FakeInMemoryCollection


def test_bot_config_record_is_configured_property() -> None:
    """is_configured is True only when both channel_id and role_id are set."""
    empty = BotConfigRecord(guild_id=111)
    assert empty.is_configured is False

    only_channel = BotConfigRecord(guild_id=111, channel_id=222)
    assert only_channel.is_configured is False

    only_role = BotConfigRecord(guild_id=111, role_id=333)
    assert only_role.is_configured is False

    complete = BotConfigRecord(guild_id=111, channel_id=222, role_id=333)
    assert complete.is_configured is True


@pytest.mark.asyncio
async def test_config_store_persists_channel_and_role_across_instances() -> None:
    """Channel and role saved in BotConfigStore survive reloading from MongoDB collection."""
    col = FakeInMemoryCollection()
    store = BotConfigStore(collection=col)

    assert await store.ensure_indexes() is True
    assert await store.get_config(100) is None

    rec1 = await store.set_channel(guild_id=100, channel_id=200, updated_by_user_id=999)
    assert rec1.channel_id == 200
    assert rec1.role_id is None
    assert rec1.is_configured is False

    rec2 = await store.set_role(guild_id=100, role_id=300, updated_by_user_id=999)
    assert rec2.channel_id == 200
    assert rec2.role_id == 300
    assert rec2.is_configured is True

    reloaded = BotConfigStore(collection=col)
    loaded = await reloaded.get_config(100)
    assert loaded is not None
    assert loaded.channel_id == 200
    assert loaded.role_id == 300
    assert loaded.is_configured is True
