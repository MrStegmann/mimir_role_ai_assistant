"""Integration tests for /set-channel, /set-rol, unconfigured deterministic response, single-channel mode, and disabled legacy commands."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from dmai_discord.bot import (
    CHANNEL_ACCESS_DENIED_MESSAGE,
    COMMAND_DISABLED_MESSAGE,
    CONFIG_REQUIRED_MESSAGE,
    DM_ACCESS_DENIED_MESSAGE,
    SLASH_ADMIN_REQUIRED_MESSAGE,
    SLASH_SERVER_ONLY_MESSAGE,
    DMAIDiscordBot,
)
from dmai_discord.config import DiscordBotSettings
from dmai_discord.config_store import BotConfigStore
from dmai_discord.history_store import SessionHistoryStore
from dmai_discord.thread_store import ThreadSessionStore
from tests.conftest import (
    FakeDMChannel,
    FakeGuild,
    FakeInMemoryCollection,
    FakeMember,
    FakeRole,
    FakeTextChannel,
    FakeThread,
)


def _make_admin(user_id: int, role_ids: list[int] | None = None) -> FakeMember:
    member = FakeMember(user_id=user_id, role_ids=role_ids)
    perms = MagicMock()
    perms.administrator = True
    member.guild_permissions = perms
    return member


def _make_non_admin(user_id: int, role_ids: list[int] | None = None) -> FakeMember:
    member = FakeMember(user_id=user_id, role_ids=role_ids)
    perms = MagicMock()
    perms.administrator = False
    member.guild_permissions = perms
    return member


def _make_interaction(
    user: FakeMember,
    guild: FakeGuild,
    channel: FakeTextChannel,
) -> MagicMock:
    interaction = MagicMock()
    interaction.user = user
    interaction.guild = guild
    interaction.guild_id = guild.id
    interaction.channel = channel
    interaction.channel_id = channel.id
    interaction.response = MagicMock()
    interaction.response.is_done = MagicMock(return_value=False)
    interaction.response.send_message = AsyncMock()
    return interaction


def _make_bot(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
    fake_config_collection: FakeInMemoryCollection,
    guilds: list[FakeGuild] | None = None,
) -> tuple[DMAIDiscordBot, MagicMock]:
    env_vars = {
        k: v
        for k, v in test_env_vars.items()
        if k not in ("GUILD_ID", "PLAYER_ROLE_ID", "SPECIALIZED_CHANNEL_ID")
    }
    env_vars["USER_COOLDOWN_SECONDS"] = 0.0
    settings = DiscordBotSettings(_env_file=None, **env_vars)

    agent_client = MagicMock()
    resp = MagicMock()
    resp.response = "Respuesta de Mimir"
    agent_client.query = AsyncMock(return_value=resp)

    bot = DMAIDiscordBot(
        settings=settings,
        agent_client=agent_client,
        config_store=BotConfigStore(collection=fake_config_collection),
        thread_store=ThreadSessionStore(collection=fake_mongo_collection),
        history_store=SessionHistoryStore(
            collection=fake_history_collection,
            window_size=settings.session_history_window,
        ),
    )
    guild_list = guilds if guilds is not None else [fake_guild]
    guild_map = {g.id: g for g in guild_list}
    bot.get_guild = MagicMock(side_effect=lambda gid: guild_map.get(gid))  # type: ignore[method-assign]
    bot._get_guilds = MagicMock(return_value=guild_list)  # type: ignore[method-assign]
    return bot, agent_client


def test_settings_do_not_require_guild_channel_or_role_env(test_env_vars: dict[str, Any]) -> None:
    """DiscordBotSettings loads cleanly without GUILD_ID, PLAYER_ROLE_ID, or SPECIALIZED_CHANNEL_ID."""
    env = {
        k: v
        for k, v in test_env_vars.items()
        if k not in ("GUILD_ID", "PLAYER_ROLE_ID", "SPECIALIZED_CHANNEL_ID")
    }
    settings = DiscordBotSettings(_env_file=None, **env)
    assert settings.guild_id is None
    assert settings.player_role_id is None
    assert settings.specialized_channel_id is None


def test_settings_accept_empty_guild_id_env(test_env_vars: dict[str, Any]) -> None:
    """Empty GUILD_ID string parses cleanly as None."""
    env = {
        **test_env_vars,
        "GUILD_ID": "",
    }
    settings = DiscordBotSettings(_env_file=None, **env)
    assert settings.guild_id is None


@pytest.mark.asyncio
async def test_unconfigured_bot_blocks_dm_and_returns_deterministic_message(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
    fake_config_collection: FakeInMemoryCollection,
) -> None:
    """Without initial config, DMs NEVER hit the LLM and return CONFIG_REQUIRED_MESSAGE."""
    bot, agent_client = _make_bot(
        test_env_vars,
        fake_guild,
        fake_mongo_collection,
        fake_history_collection,
        fake_config_collection,
    )
    dm = FakeDMChannel()
    msg = MagicMock()
    msg.author = _make_non_admin(1001)
    msg.channel = dm
    msg.content = "Hola Mimir"

    await bot.on_message(msg)

    assert dm.sent_messages == [CONFIG_REQUIRED_MESSAGE]
    agent_client.query.assert_not_awaited()


@pytest.mark.asyncio
async def test_unconfigured_bot_with_only_channel_blocks_channel_and_dm(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
    fake_config_collection: FakeInMemoryCollection,
) -> None:
    """Setting only /set-channel (without /set-rol) still blocks all LLM calls."""
    bot, agent_client = _make_bot(
        test_env_vars,
        fake_guild,
        fake_mongo_collection,
        fake_history_collection,
        fake_config_collection,
    )
    admin = _make_admin(9001)
    channel = FakeTextChannel(channel_id=444001, guild_id=fake_guild.id)
    interaction = _make_interaction(admin, fake_guild, channel)

    # Omit channel argument -> defaults to current channel
    await bot.handle_set_channel_command(interaction, channel=None)
    cfg = await bot.config_store.get_config(fake_guild.id)
    assert cfg is not None
    assert cfg.channel_id == 444001
    assert cfg.is_configured is False

    msg = MagicMock()
    msg.author = _make_non_admin(1001)
    msg.guild = fake_guild
    msg.channel = channel
    msg.content = "¿Cómo funciona la iniciativa?"
    await bot.on_message(msg)

    assert channel.sent_messages == [CONFIG_REQUIRED_MESSAGE]
    agent_client.query.assert_not_awaited()

    dm = FakeDMChannel()
    dm_msg = MagicMock()
    dm_msg.author = _make_non_admin(1001)
    dm_msg.channel = dm
    dm_msg.content = "Hola por MD"
    await bot.on_message(dm_msg)

    assert dm.sent_messages == [CONFIG_REQUIRED_MESSAGE]
    agent_client.query.assert_not_awaited()


@pytest.mark.asyncio
async def test_set_channel_and_set_rol_require_admin(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
    fake_config_collection: FakeInMemoryCollection,
) -> None:
    """Non-admin members cannot modify channel or role configuration."""
    bot, _ = _make_bot(
        test_env_vars,
        fake_guild,
        fake_mongo_collection,
        fake_history_collection,
        fake_config_collection,
    )
    user = _make_non_admin(2001)
    channel = FakeTextChannel(channel_id=444002, guild_id=fake_guild.id)
    interaction = _make_interaction(user, fake_guild, channel)

    await bot.handle_set_channel_command(interaction, channel=channel)
    interaction.response.send_message.assert_awaited_with(
        SLASH_ADMIN_REQUIRED_MESSAGE, ephemeral=True
    )
    assert await bot.config_store.get_config(fake_guild.id) is None

    interaction2 = _make_interaction(user, fake_guild, channel)
    await bot.handle_set_rol_command(interaction2, rol=FakeRole(555001))
    interaction2.response.send_message.assert_awaited_with(
        SLASH_ADMIN_REQUIRED_MESSAGE, ephemeral=True
    )
    assert await bot.config_store.get_config(fake_guild.id) is None


@pytest.mark.asyncio
async def test_configured_bot_allows_only_selected_channel_and_role_plus_dm(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
    fake_config_collection: FakeInMemoryCollection,
) -> None:
    """Once configured with /set-channel and /set-rol, bot responds only in that channel and DMs for authorized role."""
    bot, agent_client = _make_bot(
        test_env_vars,
        fake_guild,
        fake_mongo_collection,
        fake_history_collection,
        fake_config_collection,
    )
    admin = _make_admin(9001)
    allowed_channel = FakeTextChannel(channel_id=444100, guild_id=fake_guild.id)
    other_channel = FakeTextChannel(channel_id=444200, guild_id=fake_guild.id)
    allowed_role = FakeRole(555100, name="Aventurero")

    # Test passing explicit channel and role mentions / objects
    await bot.handle_set_channel_command(
        _make_interaction(admin, fake_guild, other_channel),
        channel=f"<#{allowed_channel.id}>",
    )
    await bot.handle_set_rol_command(
        _make_interaction(admin, fake_guild, other_channel),
        rol=f"<@&{allowed_role.id}>",
    )

    authorized_player = _make_non_admin(1001, role_ids=[allowed_role.id])
    unauthorized_player = _make_non_admin(1002, role_ids=[999999])
    fake_guild.cached_members[1001] = authorized_player
    fake_guild.cached_members[1002] = unauthorized_player
    fake_guild.api_members[1002] = unauthorized_player

    # 1. Message in other channel -> silently ignored
    other_msg = MagicMock()
    other_msg.author = authorized_player
    other_msg.guild = fake_guild
    other_msg.channel = other_channel
    other_msg.content = "Pregunta en otro canal"
    await bot.on_message(other_msg)
    assert other_channel.sent_messages == []
    agent_client.query.assert_not_awaited()

    # 2. Message in allowed channel without role -> denied
    denied_msg = MagicMock()
    denied_msg.author = unauthorized_player
    denied_msg.guild = fake_guild
    denied_msg.channel = allowed_channel
    denied_msg.content = "Pregunta sin rol"
    await bot.on_message(denied_msg)
    assert allowed_channel.sent_messages == [CHANNEL_ACCESS_DENIED_MESSAGE]
    agent_client.query.assert_not_awaited()

    # 3. Message in allowed channel with role -> answered via api-agent
    ok_msg = MagicMock()
    ok_msg.author = authorized_player
    ok_msg.guild = fake_guild
    ok_msg.channel = allowed_channel
    ok_msg.content = "¿Cómo funciona el combate?"
    await bot.on_message(ok_msg)
    assert agent_client.query.await_count == 1
    assert agent_client.query.await_args.kwargs["session_key"] == (
        f"discord:thread:{allowed_channel.id}:{authorized_player.id}"
    )
    assert allowed_channel.sent_messages[-1] == "Respuesta de Mimir"

    # 4. DM without role -> denied
    dm_denied = FakeDMChannel(channel_id=999002)
    dm_denied_msg = MagicMock()
    dm_denied_msg.author = unauthorized_player
    dm_denied_msg.channel = dm_denied
    dm_denied_msg.content = "Hola sin rol"
    await bot.on_message(dm_denied_msg)
    assert dm_denied.sent_messages == [DM_ACCESS_DENIED_MESSAGE]
    assert agent_client.query.await_count == 1

    # 5. DM with role -> answered via api-agent
    dm_ok = FakeDMChannel(channel_id=999003)
    dm_ok_msg = MagicMock()
    dm_ok_msg.author = authorized_player
    dm_ok_msg.channel = dm_ok
    dm_ok_msg.content = "Hola con rol"
    await bot.on_message(dm_ok_msg)
    assert agent_client.query.await_count == 2
    assert agent_client.query.await_args.kwargs["session_key"] == (
        f"discord:dm:{authorized_player.id}"
    )
    assert dm_ok.sent_messages == ["Respuesta de Mimir"]

    # 6. Private thread message -> ignored (threads disabled)
    thread = FakeThread(thread_id=777001, parent_id=allowed_channel.id)
    thread_msg = MagicMock()
    thread_msg.author = authorized_player
    thread_msg.guild = fake_guild
    thread_msg.channel = thread
    thread_msg.content = "Mensaje en hilo"
    await bot.on_message(thread_msg)
    assert thread.sent_messages == []
    assert agent_client.query.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "handler_name",
    [
        "handle_asistente_command",
        "handle_ficha_command",
        "handle_campana_command",
        "handle_notas_command",
    ],
)
async def test_legacy_commands_are_disabled_with_deterministic_message(
    handler_name: str,
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
    fake_config_collection: FakeInMemoryCollection,
) -> None:
    """All extra commands return COMMAND_DISABLED_MESSAGE ephemerally and create no threads."""
    bot, agent_client = _make_bot(
        test_env_vars,
        fake_guild,
        fake_mongo_collection,
        fake_history_collection,
        fake_config_collection,
    )
    player = _make_non_admin(1001)
    channel = FakeTextChannel(channel_id=444300, guild_id=fake_guild.id)
    interaction = _make_interaction(player, fake_guild, channel)

    handler = getattr(bot, handler_name)
    await handler(interaction)

    interaction.response.send_message.assert_awaited_once_with(
        COMMAND_DISABLED_MESSAGE, ephemeral=True
    )
    assert channel.created_threads == []
    agent_client.query.assert_not_awaited()


@pytest.mark.asyncio
async def test_setup_hook_syncs_commands_globally(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
    fake_config_collection: FakeInMemoryCollection,
) -> None:
    """setup_hook syncs application commands globally instead of restricting to a single GUILD_ID."""
    bot, _ = _make_bot(
        test_env_vars,
        fake_guild,
        fake_mongo_collection,
        fake_history_collection,
        fake_config_collection,
    )
    bot.tree.sync = AsyncMock(return_value=["set-channel", "set-rol"])  # type: ignore[method-assign]
    bot.tree.copy_global_to = MagicMock()  # type: ignore[method-assign]

    await bot.setup_hook()

    bot.tree.copy_global_to.assert_not_called()
    bot.tree.sync.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_config_commands_reject_invocation_outside_guild(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
    fake_config_collection: FakeInMemoryCollection,
) -> None:
    """/set-channel and /set-rol return SLASH_SERVER_ONLY_MESSAGE when invoked without a guild_id."""
    bot, _ = _make_bot(
        test_env_vars,
        fake_guild,
        fake_mongo_collection,
        fake_history_collection,
        fake_config_collection,
    )
    admin = _make_admin(9001)
    dm = FakeDMChannel()

    interaction1 = MagicMock()
    interaction1.user = admin
    interaction1.guild = None
    interaction1.guild_id = None
    interaction1.channel = dm
    interaction1.channel_id = dm.id
    interaction1.response = MagicMock()
    interaction1.response.send_message = AsyncMock()

    await bot.handle_set_channel_command(interaction1, channel=None)
    interaction1.response.send_message.assert_awaited_once_with(
        SLASH_SERVER_ONLY_MESSAGE, ephemeral=True
    )

    interaction2 = MagicMock()
    interaction2.user = admin
    interaction2.guild = None
    interaction2.guild_id = None
    interaction2.channel = dm
    interaction2.channel_id = dm.id
    interaction2.response = MagicMock()
    interaction2.response.send_message = AsyncMock()

    await bot.handle_set_rol_command(interaction2, rol=FakeRole(555001))
    interaction2.response.send_message.assert_awaited_once_with(
        SLASH_SERVER_ONLY_MESSAGE, ephemeral=True
    )


@pytest.mark.asyncio
async def test_multi_guild_independent_config_and_dm_authorization(
    test_env_vars: dict[str, Any],
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
    fake_config_collection: FakeInMemoryCollection,
) -> None:
    """Bot operates independently in multiple invited guilds with separate configs and authorizes DMs across any configured guild."""
    guild_a = FakeGuild(guild_id=100000000000000001)
    guild_b = FakeGuild(guild_id=200000000000000002)
    bot, agent_client = _make_bot(
        test_env_vars,
        guild_a,
        fake_mongo_collection,
        fake_history_collection,
        fake_config_collection,
        guilds=[guild_a, guild_b],
    )

    admin_a = _make_admin(9001)
    admin_b = _make_admin(9002)
    channel_a = FakeTextChannel(channel_id=111001, guild_id=guild_a.id)
    channel_b = FakeTextChannel(channel_id=222001, guild_id=guild_b.id)
    role_a = FakeRole(111900, name="RolA")
    role_b = FakeRole(222900, name="RolB")

    # Configure both guilds independently
    await bot.handle_set_channel_command(_make_interaction(admin_a, guild_a, channel_a), channel=channel_a)
    await bot.handle_set_rol_command(_make_interaction(admin_a, guild_a, channel_a), rol=role_a)
    await bot.handle_set_channel_command(_make_interaction(admin_b, guild_b, channel_b), channel=channel_b)
    await bot.handle_set_rol_command(_make_interaction(admin_b, guild_b, channel_b), rol=role_b)

    player_b_only = _make_non_admin(5001, role_ids=[role_b.id])
    guild_b.cached_members[5001] = player_b_only

    # Message in Guild B's configured channel works independently of Guild A
    msg_b = MagicMock()
    msg_b.author = player_b_only
    msg_b.guild = guild_b
    msg_b.channel = channel_b
    msg_b.content = "Pregunta desde servidor B"
    await bot.on_message(msg_b)
    assert agent_client.query.await_count == 1
    assert channel_b.sent_messages == ["Respuesta de Mimir"]

    # Message in Guild A from a user who only has Guild B's role is denied
    msg_a_denied = MagicMock()
    msg_a_denied.author = player_b_only
    msg_a_denied.guild = guild_a
    msg_a_denied.channel = channel_a
    msg_a_denied.content = "Pregunta en servidor A sin rol A"
    await bot.on_message(msg_a_denied)
    assert agent_client.query.await_count == 1
    assert channel_a.sent_messages == [CHANNEL_ACCESS_DENIED_MESSAGE]

    # DM from user who has the required role in Guild B (but not Guild A) is authorized
    dm = FakeDMChannel(channel_id=999501)
    dm_msg = MagicMock()
    dm_msg.author = player_b_only
    dm_msg.channel = dm
    dm_msg.content = "Consulta por MD"
    await bot.on_message(dm_msg)
    assert agent_client.query.await_count == 2
    assert dm.sent_messages == ["Respuesta de Mimir"]
