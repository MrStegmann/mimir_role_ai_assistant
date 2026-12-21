"""Discord bot client with /asistente private threads, DM/thread guards, isolated history, Ollama client, queue, and splitter."""

from __future__ import annotations

from typing import Any, Literal

import discord
from discord.ext import commands
from loguru import logger

from dmai_discord.agent_client import AgentClient, AgentClientError, AgentEmptyResponseError
from dmai_discord.auth import check_player_authorization
from dmai_discord.config import DiscordBotSettings
from dmai_discord.formatter import format_for_discord
from dmai_discord.history_store import SessionHistoryStore
from dmai_discord.rate_limiter import UserRateLimiter
from dmai_discord.session_queue import SessionQueueManager
from dmai_discord.splitter import split_discord_message
from dmai_discord.thread_store import ThreadSessionStore

RATE_LIMIT_NOTICE_TEMPLATE = "⏳ Espera {n} s antes de enviar otra consulta."
DM_ACCESS_DENIED_MESSAGE = "Acceso denegado. No tienes permisos para usar este asistente."
THREAD_ACCESS_DENIED_MESSAGE = (
    "⛔ No tienes permisos activos para consultar al asistente en este hilo."
)
SLASH_WRONG_CHANNEL_MESSAGE = (
    "⛔ Este comando solo puede utilizarse en el canal habilitado para el asistente."
)
SLASH_UNAUTHORIZED_MESSAGE = "⛔ Acceso denegado. No tienes permisos para iniciar una sesión con el asistente."
THREAD_WELCOME_TEMPLATE = (
    "¡Hola {mention}! Bienvenido a tu sesión privada con el asistente de rol **DMAI**.\n"
    "Aquí puedes consultar reglas del manual o crear y gestionar tu ficha de personaje paso a paso. "
    "¿En qué puedo ayudarte hoy?"
)
EMPTY_CUTOFF_FALLBACK_MESSAGE = (
    "⚠️ No pude generar una respuesta para esta consulta en este momento. "
    "Por favor, reformúlala o inténtalo de nuevo."
)


def create_discord_intents() -> discord.Intents:
    """Create Discord Intents with default plus privileged members and message_content intents enabled."""
    intents = discord.Intents.default()
    intents.members = True
    intents.message_content = True
    return intents


class DMAIDiscordBot(commands.Bot):
    """DMAI Discord Bot integrating security guards, private thread persistence, isolated history, Ollama, queue, and splitter."""

    def __init__(
        self,
        settings: DiscordBotSettings,
        thread_store: ThreadSessionStore,
        history_store: SessionHistoryStore,
        agent_client: AgentClient | None = None,
        ollama_client: Any | None = None,
        session_queue: SessionQueueManager | None = None,
        rate_limiter: UserRateLimiter | None = None,
        mongo_client: Any | None = None,
    ) -> None:
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=create_discord_intents(),
            help_command=None,
        )
        self.settings = settings
        self.agent_client = agent_client
        self.ollama_client = ollama_client
        self.thread_store = thread_store
        self.history_store = history_store
        self.session_queue = session_queue or SessionQueueManager()
        self.rate_limiter = rate_limiter or UserRateLimiter(
            cooldown_seconds=settings.user_cooldown_seconds
        )
        self._mongo_client = mongo_client
        self._register_slash_commands()

    def _register_slash_commands(self) -> None:
        """Register /asistente, /ficha, /campana, and /notas on the bot CommandTree."""

        @self.tree.command(
            name="asistente",
            description="Inicia una sesión privada con el asistente de rol",
        )
        async def asistente_command(interaction: discord.Interaction) -> None:
            await self.handle_asistente_command(interaction)

        @self.tree.command(
            name="ficha",
            description="Abre un hilo privado exclusivo para crear o gestionar tu ficha de personaje",
        )
        async def ficha_command(interaction: discord.Interaction) -> None:
            await self.handle_ficha_command(interaction)

        @self.tree.command(
            name="campana",
            description="Abre un hilo privado exclusivo para crear o gestionar tu campaña",
        )
        async def campana_command(interaction: discord.Interaction) -> None:
            await self.handle_campana_command(interaction)

        @self.tree.command(
            name="notas",
            description="Abre un hilo privado exclusivo para guardar y consultar tus notas de partida",
        )
        async def notas_command(interaction: discord.Interaction) -> None:
            await self.handle_notas_command(interaction)

    async def setup_hook(self) -> None:
        """Initialize MongoDB thread/history indexes and sync application commands to GUILD_ID."""
        await self.thread_store.ensure_indexes()
        await self.history_store.ensure_indexes()
        guild_obj = discord.Object(id=self.settings.guild_id)
        self.tree.copy_global_to(guild=guild_obj)
        await self.tree.sync(guild=guild_obj)
        logger.info(
            f"Comandos slash sincronizados con el servidor GUILD_ID={self.settings.guild_id}"
        )

    async def on_ready(self) -> None:
        """Log bot readiness when connected to Discord gateway."""
        user_tag = f"{self.user} (ID: {self.user.id})" if self.user else "desconocido"
        logger.info(f"Bot DMAI conectado en Discord como {user_tag}")

    def close_resources(self) -> None:
        """Close shared or store-owned MongoDB clients cleanly."""
        self.thread_store.close()
        self.history_store.close()
        if self._mongo_client is not None:
            try:
                self._mongo_client.close()
            except Exception:
                pass

    def _resolve_authorized_guild(self) -> Any | None:
        """Return the configured Guild object from cache."""
        return self.get_guild(self.settings.guild_id)

    async def _create_exclusive_private_thread(
        self,
        interaction: Any,
        *,
        purpose: Literal["assistant", "character", "campaign", "notes"],
        prefix: str,
        welcome_text: str,
    ) -> None:
        """Validate guild, SPECIALIZED_CHANNEL_ID, and PLAYER_ROLE_ID, then create an exclusive private thread."""
        if interaction.guild_id != self.settings.guild_id:
            await interaction.response.send_message(SLASH_UNAUTHORIZED_MESSAGE, ephemeral=True)
            return

        if interaction.channel_id != self.settings.specialized_channel_id:
            await interaction.response.send_message(SLASH_WRONG_CHANNEL_MESSAGE, ephemeral=True)
            return

        guild = interaction.guild or self._resolve_authorized_guild()
        auth_result = await check_player_authorization(
            guild=guild,
            user_id=interaction.user.id,
            player_role_id=self.settings.player_role_id,
        )
        if not auth_result.authorized:
            logger.info(f"Rechazo de /{prefix} para user_id={interaction.user.id}: {auth_result.reason}")
            await interaction.response.send_message(SLASH_UNAUTHORIZED_MESSAGE, ephemeral=True)
            return

        channel = interaction.channel
        if channel is None or not hasattr(channel, "create_thread"):
            await interaction.response.send_message(
                "⚠️ No se pudo crear el hilo privado en este canal.",
                ephemeral=True,
            )
            return

        display_name = getattr(interaction.user, "display_name", None) or getattr(
            interaction.user, "name", str(interaction.user.id)
        )
        thread_name = f"{prefix}-{display_name}"[:100]

        try:
            thread = await channel.create_thread(
                name=thread_name,
                type=discord.ChannelType.private_thread,
                invitable=False,
                auto_archive_duration=1440,
            )
            await thread.add_user(interaction.user)
            await self.thread_store.register_thread(
                thread_id=thread.id,
                owner_user_id=interaction.user.id,
                guild_id=self.settings.guild_id,
                channel_id=self.settings.specialized_channel_id,
                thread_purpose=purpose,
            )
            await thread.send(welcome_text)

            thread_mention = getattr(thread, "mention", f"<#{thread.id}>")
            await interaction.response.send_message(
                f"✅ Tu sesión privada exclusiva está lista en {thread_mention}.",
                ephemeral=True,
            )
            logger.info(
                f"Hilo privado creado ({purpose}) thread_id={thread.id} para owner_user_id={interaction.user.id}"
            )
        except Exception as exc:
            logger.error(
                f"Error creando hilo privado en /{prefix} para user_id={interaction.user.id}: {exc}"
            )
            if not interaction.response.is_done():
                await interaction.response.send_message(
                    "⚠️ Ocurrió un error al crear tu hilo privado. Por favor, inténtalo de nuevo.",
                    ephemeral=True,
                )

    async def handle_asistente_command(self, interaction: Any) -> None:
        """Handle /asistente execution in SPECIALIZED_CHANNEL_ID."""
        mention = getattr(interaction.user, "mention", f"<@{interaction.user.id}>")
        await self._create_exclusive_private_thread(
            interaction,
            purpose="assistant",
            prefix="asistente",
            welcome_text=THREAD_WELCOME_TEMPLATE.format(mention=mention),
        )

    async def handle_ficha_command(self, interaction: Any) -> None:
        """Handle /ficha execution in SPECIALIZED_CHANNEL_ID for guided node-based character creation."""
        mention = getattr(interaction.user, "mention", f"<@{interaction.user.id}>")
        await self._create_exclusive_private_thread(
            interaction,
            purpose="character",
            prefix="ficha",
            welcome_text=(
                f"¡Hola {mention}! Este es tu hilo privado exclusivo para crear o gestionar tu **ficha de personaje**.\n"
                "Dime qué raza, atributos, profesión o hechizos quieres definir y te guiaré paso a paso."
            ),
        )

    async def handle_campana_command(self, interaction: Any) -> None:
        """Handle /campana execution in SPECIALIZED_CHANNEL_ID for campaign management."""
        mention = getattr(interaction.user, "mention", f"<@{interaction.user.id}>")
        await self._create_exclusive_private_thread(
            interaction,
            purpose="campaign",
            prefix="campana",
            welcome_text=(
                f"¡Hola {mention}! Este es tu hilo privado exclusivo para gestionar tus **campañas**.\n"
                "Puedes crear, consultar o actualizar tus campañas aquí."
            ),
        )

    async def handle_notas_command(self, interaction: Any) -> None:
        """Handle /notas execution in SPECIALIZED_CHANNEL_ID for saved notes."""
        mention = getattr(interaction.user, "mention", f"<@{interaction.user.id}>")
        await self._create_exclusive_private_thread(
            interaction,
            purpose="notes",
            prefix="notas",
            welcome_text=(
                f"¡Hola {mention}! Este es tu hilo privado exclusivo para guardar y consultar **notas e información de partida**."
            ),
        )

    async def on_message(self, message: Any) -> None:
        """Route incoming messages from authorized DMs or registered private threads in SPECIALIZED_CHANNEL_ID."""
        if getattr(message.author, "bot", False):
            return

        content = (getattr(message, "content", "") or "").strip()
        channel = message.channel

        if self._is_dm_channel(channel):
            await self._handle_dm_message(message, content)
            return

        if self._is_thread_channel(channel):
            await self._handle_thread_message(message, content)
            return

        channel_id = getattr(channel, "id", None)
        channel_type = getattr(channel, "type", type(channel).__name__)
        user_id = getattr(message.author, "id", None)
        logger.info(
            f"Mensaje ignorado en canal no soportado "
            f"(channel_id={channel_id}, channel_type={channel_type}, "
            f"user_id={user_id}, content_len={len(content)}, "
            f"reason=unsupported_channel_type)"
        )

    @staticmethod
    def _is_dm_channel(channel: Any) -> bool:
        """Return True if channel is a Discord DMChannel (or duck-typed DM test double)."""
        if isinstance(channel, discord.DMChannel):
            return True
        channel_type = getattr(channel, "type", None)
        if channel_type == discord.ChannelType.private:
            return True
        return channel.__class__.__name__ == "FakeDMChannel"

    @staticmethod
    def _is_thread_channel(channel: Any) -> bool:
        """Return True if channel is a Discord Thread (or duck-typed Thread test double)."""
        if isinstance(channel, discord.Thread):
            return True
        channel_type = getattr(channel, "type", None)
        if channel_type in (
            discord.ChannelType.private_thread,
            discord.ChannelType.public_thread,
            discord.ChannelType.news_thread,
        ):
            return True
        return hasattr(channel, "parent_id")

    async def _handle_dm_message(self, message: Any, content: str) -> None:
        """Enforce DM security guard locally and dispatch authorized player DMs."""
        channel_id = getattr(message.channel, "id", None)
        if not content:
            logger.warning(
                f"DM ignorado con contenido vacío "
                f"(channel_id={channel_id}, user_id={message.author.id}, "
                f"content_len=0, reason=empty_content). "
                f"Verifica que Message Content Intent esté habilitado en Discord Developer Portal."
            )
            return

        guild = self._resolve_authorized_guild()
        auth_result = await check_player_authorization(
            guild=guild,
            user_id=message.author.id,
            player_role_id=self.settings.player_role_id,
        )
        if not auth_result.authorized:
            logger.info(
                f"DM rechazado por autorización "
                f"(channel_id={channel_id}, user_id={message.author.id}, "
                f"reason={auth_result.reason})"
            )
            await message.channel.send(DM_ACCESS_DENIED_MESSAGE)
            return

        session_key = f"discord:dm:{message.author.id}"
        await self._dispatch_authorized_query(
            channel=message.channel,
            session_key=session_key,
            query_text=content,
            user_id=message.author.id,
        )

    async def _handle_thread_message(self, message: Any, content: str) -> None:
        """Enforce private thread ownership and active role before dispatching to local Ollama."""
        channel = message.channel
        thread_id = getattr(channel, "id", None)
        parent_id = getattr(channel, "parent_id", None)
        if parent_id != self.settings.specialized_channel_id:
            logger.info(
                f"Mensaje ignorado en hilo fuera del canal especializado "
                f"(thread_id={thread_id}, parent_id={parent_id}, "
                f"expected_parent_id={self.settings.specialized_channel_id}, "
                f"user_id={message.author.id}, content_len={len(content)}, "
                f"reason=parent_id_mismatch)"
            )
            return

        thread_session = await self.thread_store.get_by_thread_id(channel.id)
        if thread_session is None:
            # Unregistered thread in the specialized channel: ignore silently in Discord
            logger.info(
                f"Mensaje ignorado en hilo no registrado "
                f"(thread_id={thread_id}, parent_id={parent_id}, "
                f"user_id={message.author.id}, content_len={len(content)}, "
                f"reason=unregistered_thread)"
            )
            return

        if message.author.id != thread_session.owner_user_id:
            # Non-owner (including moderators/other users): ignore silently without calling Ollama
            logger.info(
                f"Mensaje ignorado de usuario no propietario en hilo privado "
                f"(thread_id={thread_id}, user_id={message.author.id}, "
                f"owner_user_id={thread_session.owner_user_id}, "
                f"content_len={len(content)}, reason=non_owner)"
            )
            return

        if not content:
            logger.warning(
                f"Mensaje en hilo ignorado con contenido vacío "
                f"(thread_id={thread_id}, user_id={message.author.id}, "
                f"content_len=0, reason=empty_content). "
                f"Verifica que Message Content Intent esté habilitado en Discord Developer Portal."
            )
            return

        guild = getattr(message, "guild", None) or self._resolve_authorized_guild()
        auth_result = await check_player_authorization(
            guild=guild,
            user_id=message.author.id,
            player_role_id=self.settings.player_role_id,
        )
        if not auth_result.authorized:
            logger.info(
                f"Mensaje en hilo rechazado por autorización "
                f"(thread_id={thread_id}, user_id={message.author.id}, "
                f"reason={auth_result.reason})"
            )
            await channel.send(THREAD_ACCESS_DENIED_MESSAGE)
            return

        await self.thread_store.touch_activity(channel.id)
        await self._dispatch_authorized_query(
            channel=channel,
            session_key=thread_session.session_key,
            query_text=content,
            user_id=message.author.id,
        )

    async def _dispatch_authorized_query(
        self,
        channel: Any,
        session_key: str,
        query_text: str,
        user_id: int | None = None,
    ) -> None:
        """Check rate limit, serialize per session_key, load isolated history, call Ollama under typing(), persist exchange, and split response."""
        if user_id is not None and self.rate_limiter is not None:
            rl_result = self.rate_limiter.check_and_register(user_id)
            if not rl_result.allowed:
                logger.info(
                    f"Consulta limitada por cooldown "
                    f"(session_key={session_key}, user_id={user_id}, "
                    f"retry_after={rl_result.retry_after_seconds}s, reason=rate_limited)"
                )
                await channel.send(
                    RATE_LIMIT_NOTICE_TEMPLATE.format(n=rl_result.retry_after_seconds)
                )
                return

        async with self.session_queue.session_lock(session_key):
            try:
                async with channel.typing():
                    logger.info(
                        f"Despachando consulta autorizada a api-agent "
                        f"(session_key={session_key}, user_id={user_id}, content_len={len(query_text)})"
                    )
                    if self.agent_client is not None:
                        agent_response = await self.agent_client.query(
                            session_key=session_key,
                            query=query_text,
                            user_id=str(user_id),
                        )
                        response_text = agent_response.response.strip()
                    elif self.ollama_client is not None:
                        history = await self.history_store.get_recent_messages(
                            session_key=session_key,
                            limit=self.settings.session_history_window,
                        )
                        ollama_response = await self.ollama_client.chat(
                            session_key=session_key,
                            user_message=query_text,
                            history=history,
                        )
                        response_text = (ollama_response.message.content or "").strip()
                    else:
                        raise AgentEmptyResponseError("No hay cliente api-agent configurado.")
            except AgentClientError as exc:
                logger.warning(
                    f"Error de cliente api-agent manejado "
                    f"(session_key={session_key}, reason={exc.reason}, status_code={exc.status_code}, detail={exc})"
                )
                await channel.send(exc.user_message)
                return
            except Exception as exc:
                if hasattr(exc, "user_message"):
                    await channel.send(getattr(exc, "user_message"))
                    return
                logger.exception(
                    f"Error inesperado procesando consulta en sesión {session_key}: {exc}"
                )
                await channel.send(
                    "⚠️ Ocurrió un error inesperado al procesar tu consulta. Por favor, inténtalo de nuevo."
                )
                return

            if "Fuentes del manual:" in response_text:
                response_text = response_text.split("Fuentes del manual:", 1)[0].rstrip()
            response_text = format_for_discord(response_text).strip()
            if not response_text:
                logger.warning(
                    f"Respuesta vacía tras consulta a api-agent "
                    f"(session_key={session_key}, reason=empty_response)"
                )
                await channel.send(AgentEmptyResponseError().user_message)
                return

            try:
                await self.history_store.append_exchange(
                    session_key=session_key,
                    user_content=query_text,
                    assistant_content=response_text,
                )
            except Exception as exc:
                logger.exception(
                    f"Error inesperado persistiendo historial en sesión {session_key} "
                    f"(reason=history_append_failed): {exc}"
                )

            chunks = split_discord_message(
                response_text,
                max_len=self.settings.discord_max_message_len,
            )
            for chunk in chunks:
                await channel.send(chunk)
            logger.info(
                f"Respuesta enviada en Discord "
                f"(session_key={session_key}, response_len={len(response_text)}, "
                f"chunks={len(chunks)})"
            )
