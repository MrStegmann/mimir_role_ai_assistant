"""Shared pytest fixtures and test doubles for Discord bot unit and integration tests."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest


class FakeRole:
    """Lightweight double for discord.Role."""

    def __init__(self, role_id: int, name: str = "Jugador") -> None:
        self.id = role_id
        self.name = name


class FakeMember:
    """Lightweight double for discord.Member / discord.User."""

    def __init__(
        self,
        user_id: int,
        role_ids: list[int] | None = None,
        bot: bool = False,
        display_name: str | None = None,
    ) -> None:
        self.id = user_id
        self.bot = bot
        self.display_name = display_name or f"Player_{user_id}"
        self.name = self.display_name
        self.mention = f"<@{user_id}>"
        self.roles = [FakeRole(rid) for rid in (role_ids or [])]


class FakeTypingContext:
    """Async context manager tracking whether typing() was entered and active during calls."""

    def __init__(self) -> None:
        self.entered_count = 0
        self.exited_count = 0
        self.active = False

    async def __aenter__(self) -> FakeTypingContext:
        self.entered_count += 1
        self.active = True
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        self.active = False
        self.exited_count += 1
        return False


class FakeDMChannel:
    """Double for discord.DMChannel."""

    def __init__(self, channel_id: int = 999001) -> None:
        self.id = channel_id
        self.sent_messages: list[str] = []
        self.typing_ctx = FakeTypingContext()

    def typing(self) -> FakeTypingContext:
        return self.typing_ctx

    async def send(self, content: str) -> MagicMock:
        self.sent_messages.append(content)
        msg = MagicMock()
        msg.content = content
        return msg


class FakeThread:
    """Double for discord.Thread."""

    def __init__(
        self,
        thread_id: int,
        parent_id: int,
        name: str = "asistente-test",
        invitable: bool = False,
    ) -> None:
        self.id = thread_id
        self.parent_id = parent_id
        self.name = name
        self.invitable = invitable
        self.mention = f"<#{thread_id}>"
        self.added_users: list[Any] = []
        self.sent_messages: list[str] = []
        self.typing_ctx = FakeTypingContext()

    def typing(self) -> FakeTypingContext:
        return self.typing_ctx

    async def add_user(self, user: Any) -> None:
        self.added_users.append(user)

    async def send(self, content: str) -> MagicMock:
        self.sent_messages.append(content)
        msg = MagicMock()
        msg.content = content
        return msg


class FakeTextChannel:
    """Double for discord.TextChannel supporting create_thread."""

    def __init__(self, channel_id: int, guild_id: int, next_thread_id: int = 555001) -> None:
        self.id = channel_id
        self.guild_id = guild_id
        self._next_thread_id = next_thread_id
        self.created_threads: list[FakeThread] = []
        self.last_create_kwargs: dict[str, Any] = {}

    async def create_thread(self, **kwargs: Any) -> FakeThread:
        self.last_create_kwargs = dict(kwargs)
        thread = FakeThread(
            thread_id=self._next_thread_id,
            parent_id=self.id,
            name=kwargs.get("name", "asistente"),
            invitable=kwargs.get("invitable", False),
        )
        self._next_thread_id += 1
        self.created_threads.append(thread)
        return thread


class FakeGuild:
    """Double for discord.Guild supporting get_member and fetch_member."""

    def __init__(self, guild_id: int) -> None:
        self.id = guild_id
        self.cached_members: dict[int, FakeMember] = {}
        self.api_members: dict[int, FakeMember] = {}
        self.fetch_error: Exception | None = None
        self.fetch_calls: list[int] = []

    def get_member(self, user_id: int) -> FakeMember | None:
        return self.cached_members.get(user_id)

    async def fetch_member(self, user_id: int) -> FakeMember:
        self.fetch_calls.append(user_id)
        if self.fetch_error is not None:
            raise self.fetch_error
        member = self.api_members.get(user_id)
        if member is None:
            response = MagicMock()
            response.status = 404
            response.reason = "Not Found"
            raise discord.NotFound(response, "Member not found")
        return member


class FakeInMemoryCollection:
    """In-memory async MongoDB collection double mimicking Motor collection operations."""

    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []
        self.indexes: list[dict[str, Any]] = []
        self.fail_with: Exception | None = None

    async def create_index(self, keys: list[tuple[str, int]], **kwargs: Any) -> str:
        if self.fail_with is not None:
            raise self.fail_with
        name = kwargs.get("name", "_".join(k for k, _ in keys))
        self.indexes.append({"keys": keys, "name": name, **kwargs})
        return str(name)

    async def update_one(
        self,
        filter_spec: dict[str, Any],
        update_spec: dict[str, Any],
        upsert: bool = False,
    ) -> MagicMock:
        if self.fail_with is not None:
            raise self.fail_with
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in filter_spec.items()):
                if "$set" in update_spec:
                    doc.update(update_spec["$set"])
                result = MagicMock()
                result.matched_count = 1
                result.modified_count = 1
                return result
        if upsert:
            new_doc = dict(filter_spec)
            if "$set" in update_spec:
                new_doc.update(update_spec["$set"])
            if "$setOnInsert" in update_spec:
                for k, v in update_spec["$setOnInsert"].items():
                    new_doc.setdefault(k, v)
            self.docs.append(new_doc)
        result = MagicMock()
        result.matched_count = 0
        result.modified_count = 1 if upsert else 0
        return result

    async def insert_one(self, document: dict[str, Any]) -> MagicMock:
        if self.fail_with is not None:
            raise self.fail_with
        self.docs.append(dict(document))
        result = MagicMock()
        result.inserted_id = document.get("thread_id", len(self.docs))
        return result

    async def find_one(self, filter_spec: dict[str, Any]) -> dict[str, Any] | None:
        if self.fail_with is not None:
            raise self.fail_with
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in filter_spec.items()):
                return dict(doc)
        return None


@pytest.fixture()
def test_env_vars() -> dict[str, Any]:
    """Return canonical test configuration values for DiscordBotSettings."""
    return {
        "DISCORD_TOKEN": "test-discord-bot-token-secret",
        "GUILD_ID": 111111111111111111,
        "PLAYER_ROLE_ID": 222222222222222222,
        "SPECIALIZED_CHANNEL_ID": 333333333333333333,
        "AGENT_API_URL": "http://api-agent:8000",
        "AGENT_API_TIMEOUT_SECONDS": 30.0,
        "MONGO_URI": "mongodb://localhost:27017",
        "MONGODB_DB": "dmai_characters_test",
        "DISCORD_MAX_MESSAGE_LEN": 2000,
    }


@pytest.fixture()
def fake_guild(test_env_vars: dict[str, Any]) -> FakeGuild:
    """Return a FakeGuild initialized with the test GUILD_ID."""
    return FakeGuild(guild_id=test_env_vars["GUILD_ID"])


@pytest.fixture()
def fake_mongo_collection() -> FakeInMemoryCollection:
    """Return an isolated in-memory MongoDB collection double."""
    return FakeInMemoryCollection()
