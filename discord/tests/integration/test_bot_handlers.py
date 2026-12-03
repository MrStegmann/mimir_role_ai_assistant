"""Integration tests for DMAIDiscordBot handlers: DM guard (US1), /asistente & threads + isolated history (US2), direct Ollama (US3), typing & error recovery (US4), and multi-chunk delivery (US5)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import discord
from loguru import logger
import pytest

from dmai_discord.bot import (
    DM_ACCESS_DENIED_MESSAGE,
    EMPTY_CUTOFF_FALLBACK_MESSAGE,
    RATE_LIMIT_NOTICE_TEMPLATE,
    SLASH_UNAUTHORIZED_MESSAGE,
    SLASH_WRONG_CHANNEL_MESSAGE,
    THREAD_ACCESS_DENIED_MESSAGE,
    DMAIDiscordBot,
)
from dmai_discord.config import DiscordBotSettings
from dmai_discord.history_store import SessionHistoryStore
from dmai_discord.ollama_client import (
    GuardedContextPayload,
    OllamaChatMessage,
    OllamaChatResponse,
    OllamaClient,
    OllamaConnectionError,
    OllamaEmptyResponseError,
    OllamaModelNotFoundError,
    OllamaRateLimitError,
    OllamaResponseMessage,
    OllamaServiceError,
    OllamaTimeoutError,
)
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
    fake_history_collection: FakeInMemoryCollection | None = None,
    ollama_client: Any | None = None,
    rate_limiter: UserRateLimiter | None = None,
) -> DMAIDiscordBot:
    env_vars = {"USER_COOLDOWN_SECONDS": 0.0, **test_env_vars}
    settings = DiscordBotSettings(_env_file=None, **env_vars)
    thread_store = ThreadSessionStore(collection=fake_mongo_collection)
    history_store = SessionHistoryStore(
        collection=fake_history_collection or FakeInMemoryCollection(),
        window_size=settings.session_history_window,
    )
    if ollama_client is None:
        ollama_client = MagicMock(spec=OllamaClient)
        ollama_client.chat = AsyncMock(
            side_effect=lambda session_key, user_message, history=(): OllamaChatResponse(
                model=settings.ollama_model,
                message=OllamaResponseMessage(
                    role="assistant",
                    content=f"Respuesta para [{session_key}]: {user_message}",
                ),
                done=True,
            )
        )
    bot = DMAIDiscordBot(
        settings=settings,
        ollama_client=ollama_client,
        thread_store=thread_store,
        history_store=history_store,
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


async def test_us1_dm_rejects_non_guild_user_without_calling_ollama(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """A DM from a user outside GUILD_ID is rejected locally with generic message and zero Ollama calls."""
    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection, fake_history_collection)
    dm_channel = FakeDMChannel()
    outsider = FakeMember(user_id=9001, role_ids=[])

    message = MagicMock()
    message.author = outsider
    message.channel = dm_channel
    message.content = "¿Cuáles son las reglas de combate?"

    await bot.on_message(message)

    assert dm_channel.sent_messages == [DM_ACCESS_DENIED_MESSAGE]
    bot.ollama_client.chat.assert_not_awaited()
    assert fake_history_collection.docs == []


async def test_us1_dm_rejects_guild_member_without_player_role_without_calling_ollama(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """A DM from a guild member lacking PLAYER_ROLE_ID is rejected locally without contacting Ollama."""
    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection, fake_history_collection)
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
    bot.ollama_client.chat.assert_not_awaited()
    assert fake_history_collection.docs == []


async def test_us1_dm_routes_authorized_player_with_persistent_dm_session_key(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """An authorized player's DM is routed to Ollama with session_key = discord:dm:<user_id> and persisted to history."""
    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection, fake_history_collection)
    player_role_id = test_env_vars["PLAYER_ROLE_ID"]
    player = FakeMember(user_id=1001, role_ids=[player_role_id])
    fake_guild.cached_members[1001] = player
    dm_channel = FakeDMChannel()

    message = MagicMock()
    message.author = player
    message.channel = dm_channel
    message.content = "¿Cómo se calcula la iniciativa?"

    await bot.on_message(message)

    bot.ollama_client.chat.assert_awaited_once_with(
        session_key="discord:dm:1001",
        user_message="¿Cómo se calcula la iniciativa?",
        history=[],
    )
    assert dm_channel.sent_messages == [
        "Respuesta para [discord:dm:1001]: ¿Cómo se calcula la iniciativa?"
    ]
    assert len(fake_history_collection.docs) == 2
    assert fake_history_collection.docs[0]["role"] == "user"
    assert fake_history_collection.docs[1]["role"] == "assistant"


# =====================================================================
# User Story 2: /asistente Private Threads, Ownership & History Isolation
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

    interaction.response.send_message.assert_awaited_once()
    _, kwargs = interaction.response.send_message.await_args
    assert kwargs["ephemeral"] is True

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
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """Registered private thread routes owner queries, ignores other users/unregistered threads, and blocks revoked roles."""
    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection, fake_history_collection)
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
    bot.ollama_client.chat.assert_not_awaited()
    assert fake_history_collection.docs == []

    # 2. Unregistered thread inside SPECIALIZED_CHANNEL_ID -> silently ignored
    unregistered_thread = FakeThread(thread_id=699999, parent_id=specialized_id)
    msg_unregistered = MagicMock()
    msg_unregistered.author = owner
    msg_unregistered.channel = unregistered_thread
    msg_unregistered.guild = fake_guild
    msg_unregistered.content = "Mensaje en hilo no creado por el bot"
    await bot.on_message(msg_unregistered)

    assert unregistered_thread.sent_messages == []
    bot.ollama_client.chat.assert_not_awaited()

    # 3. Authorized owner message inside registered thread -> routed with discord:thread:600001
    msg_owner = MagicMock()
    msg_owner.author = owner
    msg_owner.channel = registered_thread
    msg_owner.guild = fake_guild
    msg_owner.content = "Quiero elegir la raza Elfo de la Noche"
    await bot.on_message(msg_owner)

    bot.ollama_client.chat.assert_awaited_once_with(
        session_key="discord:thread:600001",
        user_message="Quiero elegir la raza Elfo de la Noche",
        history=[],
    )
    assert len(registered_thread.sent_messages) == 1

    # 4. Owner loses PLAYER_ROLE_ID mid-session -> blocked without calling Ollama
    revoked_owner = FakeMember(user_id=3001, role_ids=[])
    fake_guild.cached_members[3001] = revoked_owner
    fake_guild.api_members[3001] = revoked_owner
    bot.ollama_client.chat.reset_mock()

    msg_revoked = MagicMock()
    msg_revoked.author = revoked_owner
    msg_revoked.channel = registered_thread
    msg_revoked.guild = fake_guild
    msg_revoked.content = "¿Puedo seguir creando mi personaje?"
    await bot.on_message(msg_revoked)

    bot.ollama_client.chat.assert_not_awaited()
    assert registered_thread.sent_messages[-1] == THREAD_ACCESS_DENIED_MESSAGE


async def test_us2_ac4_same_player_two_threads_maintain_isolated_conversation_history(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """Two private threads owned by the same player (plus DM) send strictly isolated conversation histories to Ollama (US2/AC4, FR-008)."""
    captured_calls: list[tuple[str, str, list[tuple[str, str]]]] = []

    async def fake_chat(
        *,
        session_key: str,
        user_message: str,
        history: Sequence[OllamaChatMessage] = (),
    ) -> OllamaChatResponse:
        captured_calls.append(
            (session_key, user_message, [(m.role, m.content) for m in history])
        )
        return OllamaChatResponse(
            model=test_env_vars["OLLAMA_MODEL"],
            message=OllamaResponseMessage(
                role="assistant",
                content=f"OK ({session_key}): {user_message}",
            ),
            done=True,
        )

    ollama_client = MagicMock(spec=OllamaClient)
    ollama_client.chat = AsyncMock(side_effect=fake_chat)

    bot = _make_bot(
        test_env_vars,
        fake_guild,
        fake_mongo_collection,
        fake_history_collection,
        ollama_client=ollama_client,
    )
    role_id = test_env_vars["PLAYER_ROLE_ID"]
    specialized_id = test_env_vars["SPECIALIZED_CHANNEL_ID"]
    player = FakeMember(user_id=3500, role_ids=[role_id])
    fake_guild.cached_members[3500] = player

    await bot.thread_store.register_thread(
        thread_id=610001,
        owner_user_id=3500,
        guild_id=test_env_vars["GUILD_ID"],
        channel_id=specialized_id,
    )
    await bot.thread_store.register_thread(
        thread_id=610002,
        owner_user_id=3500,
        guild_id=test_env_vars["GUILD_ID"],
        channel_id=specialized_id,
    )

    thread_a = FakeThread(thread_id=610001, parent_id=specialized_id)
    thread_b = FakeThread(thread_id=610002, parent_id=specialized_id)
    dm_channel = FakeDMChannel()

    async def send(channel: Any, text: str) -> None:
        msg = MagicMock()
        msg.author = player
        msg.channel = channel
        msg.guild = fake_guild
        msg.content = text
        await bot.on_message(msg)

    # Turn 1 & Turn 2 in Thread A
    await send(thread_a, "Mi héroe en hilo A es un paladín.")
    await send(thread_a, "¿Qué arma le conviene?")

    # Turn 1 in Thread B (same player -> must NOT see Thread A history)
    await send(thread_b, "Mi héroe en hilo B es una pícara.")

    # Turn 1 in DM (same player -> must NOT see Thread A or Thread B history)
    await send(dm_channel, "Pregunta rápida en DM.")

    # Turn 3 in Thread A (must see only Thread A turns 1 & 2)
    await send(thread_a, "Resumen de mi paladín.")

    assert captured_calls[0] == (
        "discord:thread:610001",
        "Mi héroe en hilo A es un paladín.",
        [],
    )
    assert captured_calls[1] == (
        "discord:thread:610001",
        "¿Qué arma le conviene?",
        [
            ("user", "Mi héroe en hilo A es un paladín."),
            ("assistant", "OK (discord:thread:610001): Mi héroe en hilo A es un paladín."),
        ],
    )
    assert captured_calls[2] == (
        "discord:thread:610002",
        "Mi héroe en hilo B es una pícara.",
        [],
    )
    assert captured_calls[3] == (
        "discord:dm:3500",
        "Pregunta rápida en DM.",
        [],
    )
    assert captured_calls[4] == (
        "discord:thread:610001",
        "Resumen de mi paladín.",
        [
            ("user", "Mi héroe en hilo A es un paladín."),
            ("assistant", "OK (discord:thread:610001): Mi héroe en hilo A es un paladín."),
            ("user", "¿Qué arma le conviene?"),
            ("assistant", "OK (discord:thread:610001): ¿Qué arma le conviene?"),
        ],
    )


# =====================================================================
# User Story 4 & 5: typing(), Error Recovery without Corrupting History & Splitting
# =====================================================================


async def test_us4_typing_context_error_recovery_and_unchanged_history(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """typing() is entered during Ollama inference, errors leave history untouched, and subsequent queries recover cleanly."""
    role_id = test_env_vars["PLAYER_ROLE_ID"]
    specialized_id = test_env_vars["SPECIALIZED_CHANNEL_ID"]
    owner = FakeMember(user_id=4001, role_ids=[role_id])
    fake_guild.cached_members[4001] = owner

    thread = FakeThread(thread_id=800001, parent_id=specialized_id)
    typing_was_active_during_call = False

    call_sequence: list[Exception] = [
        OllamaTimeoutError(),
        OllamaModelNotFoundError(),
        OllamaConnectionError(),
        OllamaRateLimitError(),
        OllamaServiceError(status_code=503),
        OllamaEmptyResponseError(),
    ]

    async def fake_chat(
        *,
        session_key: str,
        user_message: str,
        history: Sequence[OllamaChatMessage] = (),
    ) -> OllamaChatResponse:
        nonlocal typing_was_active_during_call
        typing_was_active_during_call = thread.typing_ctx.active
        assert list(history) == []  # None of the failed attempts polluted history
        if call_sequence:
            raise call_sequence.pop(0)
        return OllamaChatResponse(
            model=test_env_vars["OLLAMA_MODEL"],
            message=OllamaResponseMessage(
                role="assistant",
                content="Recuperación exitosa tras errores temporales de Ollama.",
            ),
            done=True,
        )

    ollama_client = MagicMock(spec=OllamaClient)
    ollama_client.chat = AsyncMock(side_effect=fake_chat)

    bot = _make_bot(
        test_env_vars,
        fake_guild,
        fake_mongo_collection,
        fake_history_collection,
        ollama_client=ollama_client,
    )
    await bot.thread_store.register_thread(
        thread_id=800001,
        owner_user_id=4001,
        guild_id=test_env_vars["GUILD_ID"],
        channel_id=specialized_id,
    )

    for attempt in range(7):
        msg = MagicMock()
        msg.author = owner
        msg.channel = thread
        msg.guild = fake_guild
        msg.content = f"Consulta intento {attempt + 1}"
        await bot.on_message(msg)
        if attempt < 6:
            assert fake_history_collection.docs == []

    assert typing_was_active_during_call is True
    assert thread.typing_ctx.entered_count == 7
    assert thread.typing_ctx.exited_count == 7
    assert len(thread.sent_messages) == 7
    assert "tiempo máximo de espera" in thread.sent_messages[0]
    assert "modelo configurado" in thread.sent_messages[1]
    assert "no está disponible temporalmente" in thread.sent_messages[2]
    assert "demasiadas consultas" in thread.sent_messages[3]
    assert "error temporal" in thread.sent_messages[4]
    assert "respuesta vacía" in thread.sent_messages[5]
    assert thread.sent_messages[6] == "Recuperación exitosa tras errores temporales de Ollama."

    # Only the 7th successful exchange was persisted to MongoDB history
    assert len(fake_history_collection.docs) == 2
    assert fake_history_collection.docs[0]["content"] == "Consulta intento 7"
    assert (
        fake_history_collection.docs[1]["content"]
        == "Recuperación exitosa tras errores temporales de Ollama."
    )


async def test_us5_bot_splits_long_ollama_response_into_sequential_messages(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """Responses > 2000 chars with code blocks are delivered across sequential Discord messages <= 2000 chars."""
    long_response = (
        "Resumen de reglas de combate:\n\n```markdown\n"
        + "\n".join([f"- Regla número {i:03d}: tirada de ataque y defensa." for i in range(85)])
        + "\n```\n\nFin del capítulo."
    )
    assert len(long_response) > 4000

    ollama_client = MagicMock(spec=OllamaClient)
    ollama_client.chat = AsyncMock(
        return_value=OllamaChatResponse(
            model=test_env_vars["OLLAMA_MODEL"],
            message=OllamaResponseMessage(role="assistant", content=long_response),
            done=True,
        )
    )

    bot = _make_bot(
        test_env_vars,
        fake_guild,
        fake_mongo_collection,
        fake_history_collection,
        ollama_client=ollama_client,
    )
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
    assert len(fake_history_collection.docs) == 2


async def test_setup_hook_ensures_thread_and_history_indexes(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """setup_hook ensures indexes on both discord_threads and discord_session_history before syncing slash commands."""
    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection, fake_history_collection)
    bot.tree.copy_global_to = MagicMock()  # type: ignore[method-assign]
    bot.tree.sync = AsyncMock(return_value=[])  # type: ignore[method-assign]

    await bot.setup_hook()

    thread_index_names = {idx["name"] for idx in fake_mongo_collection.indexes}
    history_index_names = {idx["name"] for idx in fake_history_collection.indexes}
    assert {"uq_thread_id", "idx_owner_user_id"} <= thread_index_names
    assert "idx_discord_history_session_created" in history_index_names
    bot.tree.sync.assert_awaited_once()


# =====================================================================
# Per-User Rate Limiting across DM and Private Threads
# =====================================================================


async def test_rate_limit_applies_across_dm_and_private_thread_without_calling_ollama_including_admins(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """Same user rate limit applies across DM and private thread, makes zero Ollama calls on rejection, and applies equally to admins."""
    now = 1000.0
    limiter = UserRateLimiter(cooldown_seconds=5.0, clock=lambda: now)
    bot = _make_bot(
        test_env_vars,
        fake_guild,
        fake_mongo_collection,
        fake_history_collection,
        rate_limiter=limiter,
    )

    player_role_id = test_env_vars["PLAYER_ROLE_ID"]
    admin_role_id = 999999999
    specialized_id = test_env_vars["SPECIALIZED_CHANNEL_ID"]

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

    # 1. First query in DM is accepted and forwarded to Ollama
    msg_dm_1 = MagicMock()
    msg_dm_1.author = admin_player
    msg_dm_1.channel = dm_channel
    msg_dm_1.content = "Primera consulta en DM"
    await bot.on_message(msg_dm_1)
    assert bot.ollama_client.chat.await_count == 1

    # 2. 1.5s later, same user writes in their private thread -> rejected with 4s remaining, zero Ollama call
    now += 1.5
    msg_thread_2 = MagicMock()
    msg_thread_2.author = admin_player
    msg_thread_2.channel = private_thread
    msg_thread_2.guild = fake_guild
    msg_thread_2.content = "Segunda consulta seguida en hilo privado"
    await bot.on_message(msg_thread_2)

    assert bot.ollama_client.chat.await_count == 1
    assert private_thread.sent_messages == [RATE_LIMIT_NOTICE_TEMPLATE.format(n=4)]

    # 3. Another user querying at the exact same instant is not affected
    msg_other = MagicMock()
    msg_other.author = other_player
    msg_other.channel = other_dm
    msg_other.content = "Consulta de otro jugador"
    await bot.on_message(msg_other)
    assert bot.ollama_client.chat.await_count == 2

    # 4. After cooldown expires (total 5.5s since first accepted), admin_player can query again in thread
    now += 4.0
    msg_thread_3 = MagicMock()
    msg_thread_3.author = admin_player
    msg_thread_3.channel = private_thread
    msg_thread_3.guild = fake_guild
    msg_thread_3.content = "Tercera consulta tras esperar"
    await bot.on_message(msg_thread_3)
    assert bot.ollama_client.chat.await_count == 3


# =====================================================================
# Regression Tests: Guarded Context Empty Cutoff & Silent-Drop Diagnostics
# =====================================================================


@pytest.mark.parametrize("cutoff_message", [None, "", "   "])
async def test_guarded_context_empty_cutoff_message_sends_deterministic_fallback(
    cutoff_message: str | None,
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """allow_llm=False with empty/None cutoff_message logs a warning and sends a deterministic fallback instead of returning silently."""
    ollama_client = MagicMock(spec=OllamaClient)
    ollama_client.fetch_guarded_context = AsyncMock(
        return_value=GuardedContextPayload(
            session_key="discord:dm:8001",
            intent="rules_query",
            decision="no_data_cutoff",
            allow_llm=False,
            cutoff_message=cutoff_message,
        )
    )
    ollama_client.chat = AsyncMock()

    env_with_rag = {
        **test_env_vars,
        "RAG_CONTEXT_API_URL": "http://api-agent.test:8000",
    }
    bot = _make_bot(
        env_with_rag,
        fake_guild,
        fake_mongo_collection,
        fake_history_collection,
        ollama_client=ollama_client,
    )
    player = FakeMember(user_id=8001, role_ids=[test_env_vars["PLAYER_ROLE_ID"]])
    fake_guild.cached_members[8001] = player
    dm_channel = FakeDMChannel()

    msg = MagicMock()
    msg.author = player
    msg.channel = dm_channel
    msg.content = "¿Cuál es el daño de la espada rúnica?"

    log_records: list[str] = []
    sink_id = logger.add(lambda m: log_records.append(str(m)), level="WARNING")
    try:
        await bot.on_message(msg)
    finally:
        logger.remove(sink_id)

    ollama_client.fetch_guarded_context.assert_awaited_once()
    ollama_client.chat.assert_not_awaited()
    assert dm_channel.sent_messages == [EMPTY_CUTOFF_FALLBACK_MESSAGE]
    assert len(fake_history_collection.docs) == 2
    assert fake_history_collection.docs[1]["content"] == EMPTY_CUTOFF_FALLBACK_MESSAGE
    assert any("empty_cutoff_message" in entry and "discord:dm:8001" in entry for entry in log_records)


async def test_on_message_logs_structured_diagnostics_for_ignored_paths(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """on_message logs structured reason codes (without user text) for unsupported channels, empty DMs, parent_id mismatch, unregistered threads, and non-owners."""
    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection, fake_history_collection)
    role_id = test_env_vars["PLAYER_ROLE_ID"]
    specialized_id = test_env_vars["SPECIALIZED_CHANNEL_ID"]

    owner = FakeMember(user_id=8101, role_ids=[role_id])
    other = FakeMember(user_id=8102, role_ids=[role_id])
    fake_guild.cached_members[8101] = owner
    fake_guild.cached_members[8102] = other

    await bot.thread_store.register_thread(
        thread_id=820001,
        owner_user_id=8101,
        guild_id=test_env_vars["GUILD_ID"],
        channel_id=specialized_id,
    )

    secret_phrase = "CONTENIDO_CONFIDENCIAL_NO_LOGUEAR"
    log_records: list[str] = []
    sink_id = logger.add(lambda m: log_records.append(str(m)), level="INFO")
    try:
        # 1. Unsupported guild text channel
        text_channel = FakeTextChannel(channel_id=specialized_id, guild_id=test_env_vars["GUILD_ID"])
        msg_text = MagicMock()
        msg_text.author = owner
        msg_text.channel = text_channel
        msg_text.content = secret_phrase
        await bot.on_message(msg_text)

        # 2. Empty DM content (e.g. Message Content Intent disabled)
        dm_channel = FakeDMChannel(channel_id=990100)
        msg_empty_dm = MagicMock()
        msg_empty_dm.author = owner
        msg_empty_dm.channel = dm_channel
        msg_empty_dm.content = "   "
        await bot.on_message(msg_empty_dm)

        # 3. Thread under a different parent channel
        wrong_parent_thread = FakeThread(thread_id=820002, parent_id=999999999999999999)
        msg_wrong_parent = MagicMock()
        msg_wrong_parent.author = owner
        msg_wrong_parent.channel = wrong_parent_thread
        msg_wrong_parent.content = secret_phrase
        await bot.on_message(msg_wrong_parent)

        # 4. Unregistered thread under specialized channel
        unregistered_thread = FakeThread(thread_id=820003, parent_id=specialized_id)
        msg_unregistered = MagicMock()
        msg_unregistered.author = owner
        msg_unregistered.channel = unregistered_thread
        msg_unregistered.content = secret_phrase
        await bot.on_message(msg_unregistered)

        # 5. Non-owner in registered private thread
        registered_thread = FakeThread(thread_id=820001, parent_id=specialized_id)
        msg_non_owner = MagicMock()
        msg_non_owner.author = other
        msg_non_owner.channel = registered_thread
        msg_non_owner.content = secret_phrase
        await bot.on_message(msg_non_owner)
    finally:
        logger.remove(sink_id)

    combined_logs = "\n".join(log_records)
    assert "reason=unsupported_channel_type" in combined_logs
    assert "reason=empty_content" in combined_logs
    assert "Message Content Intent" in combined_logs
    assert "reason=parent_id_mismatch" in combined_logs
    assert "reason=unregistered_thread" in combined_logs
    assert "reason=non_owner" in combined_logs
    assert secret_phrase not in combined_logs
    bot.ollama_client.chat.assert_not_awaited()


async def test_history_append_exchange_unexpected_error_logs_and_still_sends_discord_reply(
    test_env_vars: dict[str, Any],
    fake_guild: FakeGuild,
    fake_mongo_collection: FakeInMemoryCollection,
    fake_history_collection: FakeInMemoryCollection,
) -> None:
    """An unexpected exception in history_store.append_exchange() is logged and never blocks delivering the LLM reply to Discord."""
    bot = _make_bot(test_env_vars, fake_guild, fake_mongo_collection, fake_history_collection)
    bot.history_store.append_exchange = AsyncMock(  # type: ignore[method-assign]
        side_effect=TypeError("can't compare offset-naive and offset-aware datetimes")
    )

    player = FakeMember(user_id=8301, role_ids=[test_env_vars["PLAYER_ROLE_ID"]])
    fake_guild.cached_members[8301] = player
    dm_channel = FakeDMChannel()

    msg = MagicMock()
    msg.author = player
    msg.channel = dm_channel
    msg.content = "Explicame como funciona la cordura en un usuario de sombras"

    log_records: list[str] = []
    sink_id = logger.add(lambda m: log_records.append(str(m)), level="ERROR")
    try:
        await bot.on_message(msg)
    finally:
        logger.remove(sink_id)

    bot.ollama_client.chat.assert_awaited_once()
    bot.history_store.append_exchange.assert_awaited_once()
    assert dm_channel.sent_messages == [
        "Respuesta para [discord:dm:8301]: Explicame como funciona la cordura en un usuario de sombras"
    ]
    assert any(
        "history_append_failed" in entry and "discord:dm:8301" in entry
        for entry in log_records
    )
