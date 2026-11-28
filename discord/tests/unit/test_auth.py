"""Unit tests for check_player_authorization and AuthorizationResult (User Story 1)."""

from __future__ import annotations

from unittest.mock import MagicMock

import discord
import pytest

from dmai_discord.auth import AuthorizationResult, check_player_authorization
from tests.conftest import FakeGuild, FakeMember

PLAYER_ROLE_ID = 222222222222222222
OTHER_ROLE_ID = 999999999999999999


async def test_auth_cache_hit_authorized(fake_guild: FakeGuild) -> None:
    """Member in guild cache with PLAYER_ROLE_ID is authorized without calling fetch_member."""
    fake_guild.cached_members[1001] = FakeMember(user_id=1001, role_ids=[PLAYER_ROLE_ID])

    result = await check_player_authorization(
        guild=fake_guild,
        user_id=1001,
        player_role_id=PLAYER_ROLE_ID,
    )

    assert result == AuthorizationResult(authorized=True, reason="ok")
    assert fake_guild.fetch_calls == []


async def test_auth_fetch_member_fallback_authorized(fake_guild: FakeGuild) -> None:
    """When member is missing from cache, fetch_member is called and authorizes member with PLAYER_ROLE_ID."""
    fake_guild.api_members[1002] = FakeMember(user_id=1002, role_ids=[OTHER_ROLE_ID, PLAYER_ROLE_ID])

    result = await check_player_authorization(
        guild=fake_guild,
        user_id=1002,
        player_role_id=PLAYER_ROLE_ID,
    )

    assert result == AuthorizationResult(authorized=True, reason="ok")
    assert fake_guild.fetch_calls == [1002]


async def test_auth_stale_cache_refreshes_via_fetch_member(fake_guild: FakeGuild) -> None:
    """When cached member lacks role, fallback to fetch_member catches newly granted role."""
    fake_guild.cached_members[1003] = FakeMember(user_id=1003, role_ids=[OTHER_ROLE_ID])
    fake_guild.api_members[1003] = FakeMember(user_id=1003, role_ids=[OTHER_ROLE_ID, PLAYER_ROLE_ID])

    result = await check_player_authorization(
        guild=fake_guild,
        user_id=1003,
        player_role_id=PLAYER_ROLE_ID,
    )

    assert result == AuthorizationResult(authorized=True, reason="ok")
    assert fake_guild.fetch_calls == [1003]


async def test_auth_not_in_guild(fake_guild: FakeGuild) -> None:
    """User not in guild cache and raising discord.NotFound on fetch_member returns not_in_guild."""
    result = await check_player_authorization(
        guild=fake_guild,
        user_id=4040,
        player_role_id=PLAYER_ROLE_ID,
    )

    assert result == AuthorizationResult(authorized=False, reason="not_in_guild")
    assert fake_guild.fetch_calls == [4040]


async def test_auth_missing_role(fake_guild: FakeGuild) -> None:
    """Guild member without PLAYER_ROLE_ID in both cache and fetch_member returns missing_role."""
    fake_guild.cached_members[1004] = FakeMember(user_id=1004, role_ids=[OTHER_ROLE_ID])
    fake_guild.api_members[1004] = FakeMember(user_id=1004, role_ids=[OTHER_ROLE_ID])

    result = await check_player_authorization(
        guild=fake_guild,
        user_id=1004,
        player_role_id=PLAYER_ROLE_ID,
    )

    assert result == AuthorizationResult(authorized=False, reason="missing_role")
    assert fake_guild.fetch_calls == [1004]


async def test_auth_guild_unavailable() -> None:
    """When guild object is None, returns guild_unavailable immediately."""
    result = await check_player_authorization(
        guild=None,
        user_id=1001,
        player_role_id=PLAYER_ROLE_ID,
    )

    assert result == AuthorizationResult(authorized=False, reason="guild_unavailable")


async def test_auth_api_error_on_fetch_member(fake_guild: FakeGuild) -> None:
    """When fetch_member raises discord.HTTPException and member is not cached, returns api_error."""
    response = MagicMock()
    response.status = 503
    response.reason = "Service Unavailable"
    fake_guild.fetch_error = discord.HTTPException(response, "Discord API outage")

    result = await check_player_authorization(
        guild=fake_guild,
        user_id=5005,
        player_role_id=PLAYER_ROLE_ID,
    )

    assert result == AuthorizationResult(authorized=False, reason="api_error")
