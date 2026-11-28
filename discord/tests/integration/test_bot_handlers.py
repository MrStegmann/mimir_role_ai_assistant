"""Integration tests for DMAIDiscordBot handlers: DM guard (US1), /asistente & threads (US2), typing & error recovery (US3), and multi-chunk delivery (US4)."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from dmai_discord.agent_client import (
    AgentClient,
    AgentQueryResponse,
    AgentRateLimitError,
    AgentServiceError,
    AgentTimeoutError,
)
from dmai_discord.bot import (
    DM_ACCESS_DENIED_MESSAGE,
    RATE_LIMIT_NOTICE_TEMPLATE,
    SLASH_UNAUTHORIZED_MESSAGE,
    SLASH_WRONG_CHANNEL_MESSAGE,
    THREAD_ACCESS_DENIED_MESSAGE,
    DMAIDiscordBot,
)
from dmai_discord.config import DiscordBotSettings
from dmai_discord.rate_limiter import UserRateLimiter
from dmai_discord.thread_store import ThreadSessionStore
from tests.conftest import (
    FakeDMChannel,
    FakeGuild,
    FakeInMemoryCollection,
    FakeMember,
    FakeTextChannel,
    FakeThread,
)


def _make_bot(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    agent_client: Any | None = None,
    rate_limiter: UserRateLimiter | None = None,
) -> DMAIDiscordBot:
    env_vars = {"USER_COOLDOWN_SECONDS": 0.0, **test_env_vars}
    settings = DiscordBotSettings(**env_vars)
    thread_store = ThreadSessionStore(collection=fake_mongo_collection)
    if agent_client is None:
        agent_client = MagicMock(spec=AgentClient)
        agent_client.query = AsyncMock(
            side_effect=lambda session_key, query_text: AgentQueryResponse(
                session_key=session_key,
                response=f"Respuesta para [{session_key}]: {query_text}",
            )
        )
    bot = DMAIDiscordBot(
        settings=settings,
        agent_client=agent_client,
        thread_store=thread_store,
        rate_limiter=rate_limiter,
    )
    bot.get_guild = MagicMock(return_value=fake_guild)  # type: ignore[method-assign]
    return bot


def _make_interaction(
    user: FakeMember,
    guild: FakeGuild,
    channel: FakeTextChannel,
    guild_id: int | None = None,
    channel_id: int | None = None,
) -> MagicMock:
    interaction = MagicMock()
    interaction.user = user
    interaction.guild = guild
    interaction.guild_id = guild_id if guild_id is not None else guild.id
    interaction.channel = channel
    interaction.channel_id = channel_id if channel_id is not None else channel.id
    interaction.response = MagicMock()
    interaction.response.is_done = MagicMock(return_value=False)
    interaction.response.send_message = AsyncMock()
    return interaction


# =====================================================================
# User Story 1: DM Security Guard
# =====================================================================


async def test_us1_dm_rejects_non_guild_user_without_calling_agent(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
) -> None:
    """A DM from a user outside GUILD_ID is rejected locally with generic message and zero AgentClient calls."""
    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection)
    dm_channel = FakeDMChannel()
    outsider = FakeMember(user_id=9001, role_ids=[])

    message = MagicMock()
    message.author = outsider
    message.channel = dm_channel
    message.content = "¿Cuáles son las reglas de combate?"

    await bot.on_message(message)

    assert dm_channel.sent_messages == [DM_ACCESS_DENIED_MESSAGE]
    bot.agent_client.query.assert_not_awaited()


async def test_us1_dm_rejects_guild_member_without_player_role_without_calling_agent(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
) -> None:
    """A DM from a guild member lacking PLAYER_ROLE_ID is rejected locally without contacting api-agent."""
    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection)
    unroled_member = FakeMember(user_id=9002, role_ids=[999999])
    fake_guild.cached_members[9002] = unroled_member
    fake_guild.api_members[9002] = unroled_member
    dm_channel = FakeDMChannel()

    message = MagicMock()
    message.author = unroled_member
    message.channel = dm_channel
    message.content = "Quiero crear un personaje"

    await bot.on_message(message)

    assert dm_channel.sent_messages == [DM_ACCESS_DENIED_MESSAGE]
    bot.agent_client.query.assert_not_awaited()


async def test_us1_dm_routes_authorized_player_with_persistent_dm_session_key(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
) -> None:
    """An authorized player's DM is routed to api-agent with session_key = discord:dm:<user_id>."""
    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection)
    player_role_id = test_env_vars["PLAYER_ROLE_ID"]
    player = FakeMember(user_id=1001, role_ids=[player_role_id])
    fake_guild.cached_members[1001] = player
    dm_channel = FakeDMChannel()

    message = MagicMock()
    message.author = player
    message.channel = dm_channel
    message.content = "¿Cómo se calcula la iniciativa?"

    await bot.on_message(message)

    bot.agent_client.query.assert_awaited_once_with(
        session_key="discord:dm:1001",
        query_text="¿Cómo se calcula la iniciativa?",
    )
    assert dm_channel.sent_messages == [
        "Respuesta para [discord:dm:1001]: ¿Cómo se calcula la iniciativa?"
    ]


# =====================================================================
# User Story 2: /asistente Private Threads & Ownership Isolation
# =====================================================================


async def test_us2_asistente_creates_private_thread_and_persists_session(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
) -> None:
    """Authorized player in SPECIALIZED_CHANNEL_ID creates an invitable=False private thread persisted in MongoDB."""
    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection)
    player = FakeMember(
        user_id=2001,
        role_ids=[test_env_vars["PLAYER_ROLE_ID"]],
        display_name="Aragorn",
    )
    fake_guild.cached_members[2001] = player
    specialized_channel = FakeTextChannel(
        channel_id=test_env_vars["SPECIALIZED_CHANNEL_ID"],
        guild_id=test_env_vars["GUILD_ID"],
        next_thread_id=777001,
    )
    interaction = _make_interaction(player, fake_guild, specialized_channel)

    await bot.handle_asistente_command(interaction)

    assert len(specialized_channel.created_threads) == 1
    created_thread = specialized_channel.created_threads[0]
    assert specialized_channel.last_create_kwargs["type"] == discord.ChannelType.private_thread
    assert specialized_channel.last_create_kwargs["invitable"] is False
    assert specialized_channel.last_create_kwargs["auto_archive_duration"] == 1440
    assert created_thread.added_users == [player]
    assert len(created_thread.sent_messages) == 1
    assert "Bienvenido a tu sesión privada" in created_thread.sent_messages[0]

    # Ephemeral confirmation sent to user
    interaction.response.send_message.assert_awaited_once()
    _, kwargs = interaction.response.send_message.await_args
    assert kwargs["ephemeral"] is True

    # Persisted in MongoDB discord_threads
    stored = await bot.thread_store.get_by_thread_id(777001)
    assert stored is not None
    assert stored.owner_user_id == 2001
    assert stored.session_key == "discord:thread:777001"


async def test_us2_asistente_rejects_wrong_channel_or_missing_role(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
) -> None:
    """Executing /asistente in another channel or without PLAYER_ROLE_ID is rejected ephemerally without creating a thread."""
    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection)
    player = FakeMember(user_id=2001, role_ids=[test_env_vars["PLAYER_ROLE_ID"]])
    fake_guild.cached_members[2001] = player
    wrong_channel = FakeTextChannel(
        channel_id=888888888888888888,
        guild_id=test_env_vars["GUILD_ID"],
    )
    wrong_chan_interaction = _make_interaction(player, fake_guild, wrong_channel)

    await bot.handle_asistente_command(wrong_chan_interaction)

    assert wrong_channel.created_threads == []
    wrong_chan_interaction.response.send_message.assert_awaited_once_with(
        SLASH_WRONG_CHANNEL_MESSAGE,
        ephemeral=True,
    )

    # Now test in specialized channel but without PLAYER_ROLE_ID
    unroled = FakeMember(user_id=2002, role_ids=[])
    fake_guild.cached_members[2002] = unroled
    fake_guild.api_members[2002] = unroled
    specialized_channel = FakeTextChannel(
        channel_id=test_env_vars["SPECIALIZED_CHANNEL_ID"],
        guild_id=test_env_vars["GUILD_ID"],
    )
    unroled_interaction = _make_interaction(unroled, fake_guild, specialized_channel)

    await bot.handle_asistente_command(unroled_interaction)

    assert specialized_channel.created_threads == []
    unroled_interaction.response.send_message.assert_awaited_once_with(
        SLASH_UNAUTHORIZED_MESSAGE,
        ephemeral=True,
    )


async def test_us2_thread_on_message_isolation_and_role_revocation(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
) -> None:
    """Registered private thread routes owner queries, ignores other users/unregistered threads, and blocks revoked roles."""
    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection)
    role_id = test_env_vars["PLAYER_ROLE_ID"]
    specialized_id = test_env_vars["SPECIALIZED_CHANNEL_ID"]

    owner = FakeMember(user_id=3001, role_ids=[role_id])
    intruder_moderator = FakeMember(user_id=3002, role_ids=[role_id])
    fake_guild.cached_members[3001] = owner
    fake_guild.cached_members[3002] = intruder_moderator

    await bot.thread_store.register_thread(
        thread_id=600001,
        owner_user_id=3001,
        guild_id=test_env_vars["GUILD_ID"],
        channel_id=specialized_id,
    )
    registered_thread = FakeThread(thread_id=600001, parent_id=specialized_id)

    # 1. Non-owner message inside registered thread -> silently ignored
    msg_intruder = MagicMock()
    msg_intruder.author = intruder_moderator
    msg_intruder.channel = registered_thread
    msg_intruder.guild = fake_guild
    msg_intruder.content = "Soy moderador escribiendo en el hilo de otro jugador"
    await bot.on_message(msg_intruder)

    assert registered_thread.sent_messages == []
    bot.agent_client.query.assert_not_awaited()

    # 2. Unregistered thread inside SPECIALIZED_CHANNEL_ID -> silently ignored
    unregistered_thread = FakeThread(thread_id=699999, parent_id=specialized_id)
    msg_unregistered = MagicMock()
    msg_unregistered.author = owner
    msg_unregistered.channel = unregistered_thread
    msg_unregistered.guild = fake_guild
    msg_unregistered.content = "Mensaje en hilo no creado por el bot"
    await bot.on_message(msg_unregistered)

    assert unregistered_thread.sent_messages == []
    bot.agent_client.query.assert_not_awaited()

    # 3. Authorized owner message inside registered thread -> routed with discord:thread:600001
    msg_owner = MagicMock()
    msg_owner.author = owner
    msg_owner.channel = registered_thread
    msg_owner.guild = fake_guild
    msg_owner.content = "Quiero elegir la raza Elfo de la Noche"
    await bot.on_message(msg_owner)

    bot.agent_client.query.assert_awaited_once_with(
        session_key="discord:thread:600001",
        query_text="Quiero elegir la raza Elfo de la Noche",
    )
    assert len(registered_thread.sent_messages) == 1

    # 4. Owner loses PLAYER_ROLE_ID mid-session -> blocked without calling api-agent
    revoked_owner = FakeMember(user_id=3001, role_ids=[])
    fake_guild.cached_members[3001] = revoked_owner
    fake_guild.api_members[3001] = revoked_owner
    bot.agent_client.query.reset_mock()

    msg_revoked = MagicMock()
    msg_revoked.author = revoked_owner
    msg_revoked.channel = registered_thread
    msg_revoked.guild = fake_guild
    msg_revoked.content = "¿Puedo seguir creando mi personaje?"
    await bot.on_message(msg_revoked)

    bot.agent_client.query.assert_not_awaited()
    assert registered_thread.sent_messages[-1] == THREAD_ACCESS_DENIED_MESSAGE


# =====================================================================
# User Story 3 & 4: typing() indicator, Error Recovery & Long Response Splitting
# =====================================================================


async def test_us3_typing_context_and_session_recovery_after_errors(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
) -> None:
    """typing() is entered during inference, errors return friendly notices, and subsequent queries succeed in the same thread."""
    role_id = test_env_vars["PLAYER_ROLE_ID"]
    specialized_id = test_env_vars["SPECIALIZED_CHANNEL_ID"]
    owner = FakeMember(user_id=4001, role_ids=[role_id])
    fake_guild.cached_members[4001] = owner

    thread = FakeThread(thread_id=800001, parent_id=specialized_id)
    typing_was_active_during_call = False

    call_sequence = [
        AgentTimeoutError(),
        AgentRateLimitError(),
        AgentServiceError(status_code=503),
    ]

    async def fake_query(session_key: str, query_text: str) -> AgentQueryResponse:
        nonlocal typing_was_active_during_call
        typing_was_active_during_call = thread.typing_ctx.active
        if call_sequence:
            err = call_sequence.pop(0)
            raise err
        return AgentQueryResponse(
            session_key=session_key,
            response="Recuperación exitosa tras errores temporales.",
        )

    agent_client = MagicMock(spec=AgentClient)
    agent_client.query = AsyncMock(side_effect=fake_query)

    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection, agent_client=agent_client)
    await bot.thread_store.register_thread(
        thread_id=800001,
        owner_user_id=4001,
        guild_id=test_env_vars["GUILD_ID"],
        channel_id=specialized_id,
    )

    for attempt in range(4):
        msg = MagicMock()
        msg.author = owner
        msg.channel = thread
        msg.guild = fake_guild
        msg.content = f"Consulta intento {attempt + 1}"
        await bot.on_message(msg)

    assert typing_was_active_during_call is True
    assert thread.typing_ctx.entered_count == 4
    assert thread.typing_ctx.exited_count == 4
    assert len(thread.sent_messages) == 4
    assert "tiempo máximo de espera" in thread.sent_messages[0]
    assert "demasiadas consultas" in thread.sent_messages[1]
    assert "no está disponible temporalmente" in thread.sent_messages[2]
    assert thread.sent_messages[3] == "Recuperación exitosa tras errores temporales."


async def test_us4_bot_splits_long_agent_response_into_sequential_messages(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
) -> None:
    """Responses > 2000 chars with code blocks are delivered across sequential Discord messages <= 2000 chars."""
    long_response = (
        "Resumen de reglas de combate:\n\n```markdown\n"
        + "\n".join([f"- Regla número {i:03d}: tirada de ataque y defensa." for i in range(85)])
        + "\n```\n\nFin del capítulo."
    )
    assert len(long_response) > 4000

    agent_client = MagicMock(spec=AgentClient)
    agent_client.query = AsyncMock(
        return_value=AgentQueryResponse(
            session_key="discord:dm:5001",
            response=long_response,
        )
    )

    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection, agent_client=agent_client)
    player = FakeMember(user_id=5001, role_ids=[test_env_vars["PLAYER_ROLE_ID"]])
    fake_guild.cached_members[5001] = player
    dm_channel = FakeDMChannel()

    msg = MagicMock()
    msg.author = player
    msg.channel = dm_channel
    msg.content = "Muéstrame todas las reglas de combate"
    await bot.on_message(msg)

    assert len(dm_channel.sent_messages) >= 3
    assert all(1 <= len(chunk) <= 2000 for chunk in dm_channel.sent_messages)


# =====================================================================
# Sprint 5 US2: Per-User Rate Limiting across DM and Private Threads
# =====================================================================


async def test_rate_limit_applies_across_dm_and_private_thread_without_calling_backend_including_admins(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
) -> None:
    """Same user rate limit applies across DM and private thread, makes zero backend calls on rejection, and applies equally to admins (T017)."""
    now = 1000.0
    limiter = UserRateLimiter(cooldown_seconds=5.0, clock=lambda: now)
    bot = _make_bot(
        test_env_vars,
        fake_guild,
        fake_mongo_collection,
        rate_limiter=limiter,
    )

    player_role_id = test_env_vars["PLAYER_ROLE_ID"]
    admin_role_id = 999999999
    specialized_id = test_env_vars["SPECIALIZED_CHANNEL_ID"]

    # Member with both player role and administrator role
    admin_player = FakeMember(user_id=7001, role_ids=[player_role_id, admin_role_id])
    other_player = FakeMember(user_id=7002, role_ids=[player_role_id])
    fake_guild.cached_members[7001] = admin_player
    fake_guild.cached_members[7002] = other_player

    await bot.thread_store.register_thread(
        thread_id=910001,
        owner_user_id=7001,
        guild_id=test_env_vars["GUILD_ID"],
        channel_id=specialized_id,
    )

    dm_channel = FakeDMChannel()
    private_thread = FakeThread(thread_id=910001, parent_id=specialized_id)
    other_dm = FakeDMChannel()

    # 1. First query in DM is accepted and forwarded to backend
    msg_dm_1 = MagicMock()
    msg_dm_1.author = admin_player
    msg_dm_1.channel = dm_channel
    msg_dm_1.content = "Primera consulta en DM"
    await bot.on_message(msg_dm_1)
    assert bot.agent_client.query.await_count == 1

    # 2. 1.5s later, same user writes in their private thread -> rejected with 4s remaining, no backend call
    now += 1.5
    msg_thread_2 = MagicMock()
    msg_thread_2.author = admin_player
    msg_thread_2.channel = private_thread
    msg_thread_2.guild = fake_guild
    msg_thread_2.content = "Segunda consulta seguida en hilo privado"
    await bot.on_message(msg_thread_2)

    assert bot.agent_client.query.await_count == 1
    assert private_thread.sent_messages == [RATE_LIMIT_NOTICE_TEMPLATE.format(n=4)]

    # 3. Another user querying at the exact same instant is not affected
    msg_other = MagicMock()
    msg_other.author = other_player
    msg_other.channel = other_dm
    msg_other.content = "Consulta de otro jugador"
    await bot.on_message(msg_other)
    assert bot.agent_client.query.await_count == 2

    # 4. After cooldown expires (total 5.5s since first accepted), admin_player can query again in thread
    now += 4.0
    msg_thread_3 = MagicMock()
    msg_thread_3.author = admin_player
    msg_thread_3.channel = private_thread
    msg_thread_3.guild = fake_guild
    msg_thread_3.content = "Tercera consulta tras esperar"
    await bot.on_message(msg_thread_3)
    assert bot.agent_client.query.await_count == 3
