"""Discord bot client with dynamic /set-channel and /set-rol configuration, single-channel & DM guards, disabled extra commands, isolated history, queue, and splitter."""

from __future__ import annotations

import re
from typing import Any, Literal

import discord
from discord import app_commands
from discord.ext import commands
from loguru import logger

from dmai_discord.agent_client import AgentClient, AgentClientError, AgentEmptyResponseError
from dmai_discord.auth import check_player_authorization
from dmai_discord.config import DiscordBotSettings
from dmai_discord.config_store import BotConfigStore
from dmai_discord.formatter import format_for_discord
from dmai_discord.history_store import SessionHistoryStore
from dmai_discord.rate_limiter import UserRateLimiter
from dmai_discord.session_queue import SessionQueueManager
from dmai_discord.splitter import split_discord_message
from dmai_discord.thread_store import ThreadSessionStore

CONFIG_REQUIRED_MESSAGE = (
    "Debes establecer las configuraciones iniciales antes de poder hablar con Mimir"
)
COMMAND_DISABLED_MESSAGE = "Este comando no está habilitado actualmente"
RATE_LIMIT_NOTICE_TEMPLATE = "⏳ Espera {n} s antes de enviar otra consulta."
DM_ACCESS_DENIED_MESSAGE = "Acceso denegado. No tienes permisos para usar este asistente."
CHANNEL_ACCESS_DENIED_MESSAGE = "Acceso denegado. No tienes permisos para usar este asistente."
SLASH_ADMIN_REQUIRED_MESSAGE = (
    "⛔ Solo los administradores del servidor pueden ejecutar este comando de configuración."
)
SLASH_UNAUTHORIZED_MESSAGE = (
    "⛔ Acceso denegado. No tienes permisos para ejecutar este comando en este servidor."
)
SLASH_SERVER_ONLY_MESSAGE = (
    "⛔ Este comando solo puede ejecutarse dentro de un servidor de Discord."
)
INVALID_CHANNEL_MESSAGE = (
    "⚠️ No se pudo determinar un canal válido. Selecciona un canal con `#` o ejecuta el comando dentro del canal deseado."
)
INVALID_ROLE_MESSAGE = (
    "⚠️ No se pudo determinar un rol válido. Selecciona un rol con `@`."
)
THREAD_ACCESS_DENIED_MESSAGE = (
    "⛔ No tienes permisos activos para consultar al asistente en este hilo."
)
SLASH_WRONG_CHANNEL_MESSAGE = (
    "⛔ Este comando solo puede utilizarse en el canal habilitado para el asistente."
)
THREAD_WELCOME_TEMPLATE = (
    "¡Hola {mention}! Bienvenido a tu sesión privada con el asistente de rol **DMAI**.\n"
    "Aquí puedes consultar reglas del manual o crear y gestionar tu ficha de personaje paso a paso. "
    "¿En qué puedo ayudarte hoy?"
)
EMPTY_CUTOFF_FALLBACK_MESSAGE = (
    "⚠️ No pude generar una respuesta para esta consulta en este momento. "
    "Por favor, reformúlala o inténtalo de nuevo."
)

_CHANNEL_MENTION_RE = re.compile(r"^<#(\d+)>$")
_ROLE_MENTION_RE = re.compile(r"^<@&(\d+)>$")


def _extract_positive_id(value: Any, mention_pattern: re.Pattern[str]) -> int | None:
    """Resolve a Discord object (`.id`), int, numeric string, or `<#id>`/`<@&id>` mention into a positive int."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return None
        match = mention_pattern.match(cleaned)
        if match:
            parsed = int(match.group(1))
            return parsed if parsed > 0 else None
        if cleaned.isdigit():
            parsed = int(cleaned)
            return parsed if parsed > 0 else None
        return None
    obj_id = getattr(value, "id", None)
    if isinstance(obj_id, int) and not isinstance(obj_id, bool) and obj_id > 0:
        return obj_id
    return None


def _is_interaction_admin(interaction: Any) -> bool:
    """Return True if the invoking member has guild Administrator permission."""
    user = getattr(interaction, "user", None)
    perms = getattr(user, "guild_permissions", None)
    if perms is not None and getattr(perms, "administrator", False) is True:
        return True
    app_perms = getattr(interaction, "permissions", None)
    if app_perms is not None and getattr(app_perms, "administrator", False) is True:
        return True
    return False


def create_discord_intents() -> discord.Intents:
    """Create Discord Intents with default plus privileged members and message_content intents enabled."""
    intents = discord.Intents.default()
    intents.members = True
    intents.message_content = True
    return intents


class DMAIDiscordBot(commands.Bot):
    """DMAI Discord Bot with dynamic initial configuration, single-channel & DM guards, disabled extra commands, isolated history, queue, and splitter."""

    def __init__(
        self,
        settings: DiscordBotSettings,
        thread_store: ThreadSessionStore,
        history_store: SessionHistoryStore,
        config_store: BotConfigStore | None = None,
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
        self.config_store = config_store or BotConfigStore(
            client=mongo_client,
            db_name=settings.mongodb_discord_db if mongo_client is not None else "",
            collection=None if mongo_client is not None else thread_store.collection,
        )
        self.session_queue = session_queue or SessionQueueManager()
        self.rate_limiter = rate_limiter or UserRateLimiter(
            cooldown_seconds=settings.user_cooldown_seconds
        )
        self._mongo_client = mongo_client
        self._register_slash_commands()

    def _register_slash_commands(self) -> None:
        """Register /set-channel, /set-rol, and disabled stubs for legacy commands on the CommandTree."""

        @self.tree.command(
            name="set-channel",
            description="Establece el canal donde Mimir responderá siempre a los usuarios",
        )
        @app_commands.default_permissions(administrator=True)
        @app_commands.describe(
            channel="Canal de texto (usa # para seleccionarlo; si se omite, se usará el canal actual)"
        )
        async def set_channel_command(
            interaction: discord.Interaction,
            channel: discord.TextChannel | None = None,
        ) -> None:
            await self.handle_set_channel_command(interaction, channel=channel)

        @self.tree.command(
            name="set-rol",
            description="Establece el rol requerido para hablar con Mimir (servidor y MD)",
        )
        @app_commands.default_permissions(administrator=True)
        @app_commands.describe(
            rol="Rol requerido (usa @ para seleccionarlo directamente)"
        )
        async def set_rol_command(
            interaction: discord.Interaction,
            rol: discord.Role,
        ) -> None:
            await self.handle_set_rol_command(interaction, rol=rol)

        @self.tree.command(
            name="asistente",
            description="Comando deshabilitado actualmente",
        )
        async def asistente_command(interaction: discord.Interaction) -> None:
            await self.handle_asistente_command(interaction)

        @self.tree.command(
            name="ficha",
            description="Comando deshabilitado actualmente",
        )
        async def ficha_command(interaction: discord.Interaction) -> None:
            await self.handle_ficha_command(interaction)

        @self.tree.command(
            name="campana",
            description="Comando deshabilitado actualmente",
        )
        async def campana_command(interaction: discord.Interaction) -> None:
            await self.handle_campana_command(interaction)

        @self.tree.command(
            name="notas",
            description="Comando deshabilitado actualmente",
        )
        async def notas_command(interaction: discord.Interaction) -> None:
            await self.handle_notas_command(interaction)

    async def setup_hook(self) -> None:
        """Initialize MongoDB config/thread/history indexes and sync application commands globally."""
        await self.config_store.ensure_indexes()
        await self.thread_store.ensure_indexes()
        await self.history_store.ensure_indexes()
        synced = await self.tree.sync()
        logger.info(f"Comandos slash sincronizados globalmente ({len(synced)} comandos)")

    async def on_ready(self) -> None:
        """Log bot readiness when connected to Discord gateway."""
        user_tag = f"{self.user} (ID: {self.user.id})" if self.user else "desconocido"
        logger.info(
            f"Bot DMAI conectado en Discord como {user_tag} "
            f"(servidores={len(self._get_guilds())})"
        )

    def close_resources(self) -> None:
        """Close shared or store-owned MongoDB clients cleanly."""
        self.config_store.close()
        self.thread_store.close()
        self.history_store.close()
        if self._mongo_client is not None:
            try:
                self._mongo_client.close()
            except Exception:
                pass

    def _get_guilds(self) -> list[Any]:
        """Return all Discord guilds the bot is currently invited to."""
        return list(getattr(self, "guilds", None) or [])

    @staticmethod
    def _extract_interaction_guild_id(interaction: Any) -> int | None:
        """Resolve a positive guild ID from an interaction, or None if invoked outside a server."""
        raw_guild_id = getattr(interaction, "guild_id", None)
        if raw_guild_id is None:
            raw_guild_id = getattr(getattr(interaction, "guild", None), "id", None)
        return _extract_positive_id(raw_guild_id, _CHANNEL_MENTION_RE)

    async def _send_disabled_command_response(self, interaction: Any) -> None:
        """Respond deterministically that the invoked command is currently disabled."""
        await interaction.response.send_message(COMMAND_DISABLED_MESSAGE, ephemeral=True)

    async def handle_set_channel_command(
        self,
        interaction: Any,
        channel: Any | None = None,
    ) -> None:
        """Configure the single server channel where Mimir responds. Defaults to current channel if omitted."""
        guild_id = self._extract_interaction_guild_id(interaction)
        if guild_id is None:
            await interaction.response.send_message(SLASH_SERVER_ONLY_MESSAGE, ephemeral=True)
            return

        if not _is_interaction_admin(interaction):
            await interaction.response.send_message(SLASH_ADMIN_REQUIRED_MESSAGE, ephemeral=True)
            return

        target_channel_id = _extract_positive_id(channel, _CHANNEL_MENTION_RE)
        if channel is not None and target_channel_id is None:
            await interaction.response.send_message(INVALID_CHANNEL_MESSAGE, ephemeral=True)
            return

        if target_channel_id is None:
            fallback_id = getattr(interaction, "channel_id", None)
            if fallback_id is None:
                fallback_id = getattr(getattr(interaction, "channel", None), "id", None)
            target_channel_id = _extract_positive_id(fallback_id, _CHANNEL_MENTION_RE)

        if target_channel_id is None:
            await interaction.response.send_message(INVALID_CHANNEL_MESSAGE, ephemeral=True)
            return

        user_id = getattr(getattr(interaction, "user", None), "id", None)
        record = await self.config_store.set_channel(
            guild_id=guild_id,
            channel_id=target_channel_id,
            updated_by_user_id=user_id,
        )
        status_note = (
            "La configuración inicial está completa. Mimir ya está listo para responder."
            if record.is_configured
            else "Recuerda establecer también el rol requerido con `/set-rol` antes de hablar con Mimir."
        )
        await interaction.response.send_message(
            f"✅ Canal configurado en <#{target_channel_id}>.\n{status_note}",
            ephemeral=True,
        )
        logger.info(
            f"Canal configurado via /set-channel: guild_id={guild_id}, "
            f"channel_id={target_channel_id}, by_user_id={user_id}"
        )

    async def handle_set_rol_command(
        self,
        interaction: Any,
        rol: Any,
    ) -> None:
        """Configure the role required for users to talk to Mimir in both the server channel and DMs."""
        guild_id = self._extract_interaction_guild_id(interaction)
        if guild_id is None:
            await interaction.response.send_message(SLASH_SERVER_ONLY_MESSAGE, ephemeral=True)
            return

        if not _is_interaction_admin(interaction):
            await interaction.response.send_message(SLASH_ADMIN_REQUIRED_MESSAGE, ephemeral=True)
            return

        target_role_id = _extract_positive_id(rol, _ROLE_MENTION_RE)
        if target_role_id is None:
            await interaction.response.send_message(INVALID_ROLE_MESSAGE, ephemeral=True)
            return

        user_id = getattr(getattr(interaction, "user", None), "id", None)
        record = await self.config_store.set_role(
            guild_id=guild_id,
            role_id=target_role_id,
            updated_by_user_id=user_id,
        )
        status_note = (
            "La configuración inicial está completa. Mimir ya está listo para responder."
            if record.is_configured
            else "Recuerda establecer también el canal permitido con `/set-channel` antes de hablar con Mimir."
        )
        await interaction.response.send_message(
            f"✅ Rol configurado en <@&{target_role_id}>.\n{status_note}",
            ephemeral=True,
        )
        logger.info(
            f"Rol configurado via /set-rol: guild_id={guild_id}, "
            f"role_id={target_role_id}, by_user_id={user_id}"
        )

    async def handle_asistente_command(self, interaction: Any) -> None:
        """Disabled command stub returning deterministic message."""
        await self._send_disabled_command_response(interaction)

    async def handle_ficha_command(self, interaction: Any) -> None:
        """Disabled command stub returning deterministic message."""
        await self._send_disabled_command_response(interaction)

    async def handle_campana_command(self, interaction: Any) -> None:
        """Disabled command stub returning deterministic message."""
        await self._send_disabled_command_response(interaction)

    async def handle_notas_command(self, interaction: Any) -> None:
        """Disabled command stub returning deterministic message."""
        await self._send_disabled_command_response(interaction)

    def _is_bot_mentioned(self, message: Any) -> bool:
        """Return True if the bot user is explicitly mentioned in message."""
        if self.user is None:
            return False
        mentions = getattr(message, "mentions", None) or []
        bot_id = getattr(self.user, "id", None)
        return any(getattr(m, "id", None) == bot_id for m in mentions)

    async def on_message(self, message: Any) -> None:
        """Route incoming messages from authorized DMs or the single configured server channel."""
        if getattr(message.author, "bot", False):
            return

        content = (getattr(message, "content", "") or "").strip()
        channel = message.channel

        if self._is_dm_channel(channel):
            await self._handle_dm_message(message, content)
            return

        if self._is_thread_channel(channel):
            logger.info(
                f"Mensaje ignorado en hilo privado deshabilitado "
                f"(thread_id={getattr(channel, 'id', None)}, "
                f"user_id={getattr(message.author, 'id', None)}, "
                f"reason=threads_disabled)"
            )
            return

        await self._handle_guild_channel_message(message, content)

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
        """Enforce initial configuration and role guard on DMs before dispatching to api-agent."""
        channel_id = getattr(message.channel, "id", None)
        if not content:
            logger.warning(
                f"DM ignorado con contenido vacío "
                f"(channel_id={channel_id}, user_id={message.author.id}, "
                f"content_len=0, reason=empty_content). "
                f"Verifica que Message Content Intent esté habilitado en Discord Developer Portal."
            )
            return

        configured_guilds: list[tuple[Any, int]] = []
        for guild in self._get_guilds():
            guild_id = getattr(guild, "id", None)
            if not isinstance(guild_id, int) or isinstance(guild_id, bool) or guild_id <= 0:
                continue
            bot_config = await self.config_store.get_config(guild_id)
            if bot_config is not None and bot_config.is_configured and bot_config.role_id is not None:
                configured_guilds.append((guild, bot_config.role_id))

        if not configured_guilds:
            logger.info(
                f"DM bloqueado por falta de configuración inicial "
                f"(channel_id={channel_id}, user_id={message.author.id}, "
                f"reason=initial_config_missing)"
            )
            await message.channel.send(CONFIG_REQUIRED_MESSAGE)
            return

        authorized = False
        last_reason = "not_in_guild"
        for guild, role_id in configured_guilds:
            auth_result = await check_player_authorization(
                guild=guild,
                user_id=message.author.id,
                player_role_id=role_id,
            )
            if auth_result.authorized:
                authorized = True
                break
            last_reason = auth_result.reason

        if not authorized:
            logger.info(
                f"DM rechazado por autorización "
                f"(channel_id={channel_id}, user_id={message.author.id}, "
                f"reason={last_reason})"
            )
            await message.channel.send(DM_ACCESS_DENIED_MESSAGE)
            return

        session_key = f"discord:dm:{message.author.id}"
        await self._dispatch_authorized_query(
            channel=message.channel,
            session_key=session_key,
            query_text=content,
            user_id=message.author.id,
            scope="dm",
            guild_id=None,
        )

    async def _handle_guild_channel_message(self, message: Any, content: str) -> None:
        """Enforce single configured channel, initial config, and role guard for server messages."""
        channel = message.channel
        channel_id = getattr(channel, "id", None)
        guild_obj = getattr(message, "guild", None)
        guild_id = getattr(guild_obj, "id", None) or getattr(channel, "guild_id", None)
        if guild_id is None:
            return

        if not content:
            return

        bot_config = await self.config_store.get_config(guild_id)
        if bot_config is None or not bot_config.is_configured:
            # If the channel is already set (role missing) or the bot is mentioned, warn deterministically.
            if (bot_config is not None and bot_config.channel_id == channel_id) or self._is_bot_mentioned(message):
                logger.info(
                    f"Mensaje en servidor bloqueado por falta de configuración inicial "
                    f"(channel_id={channel_id}, user_id={message.author.id}, "
                    f"reason=initial_config_missing)"
                )
                await channel.send(CONFIG_REQUIRED_MESSAGE)
            return

        if channel_id != bot_config.channel_id:
            logger.info(
                f"Mensaje ignorado fuera del canal configurado "
                f"(channel_id={channel_id}, configured_channel_id={bot_config.channel_id}, "
                f"user_id={message.author.id}, reason=channel_mismatch)"
            )
            return

        assert bot_config.role_id is not None
        guild = guild_obj or self.get_guild(guild_id)
        auth_result = await check_player_authorization(
            guild=guild,
            user_id=message.author.id,
            player_role_id=bot_config.role_id,
        )
        if not auth_result.authorized:
            logger.info(
                f"Mensaje en canal rechazado por autorización "
                f"(channel_id={channel_id}, user_id={message.author.id}, "
                f"reason={auth_result.reason})"
            )
            await channel.send(CHANNEL_ACCESS_DENIED_MESSAGE)
            return

        session_key = f"discord:thread:{channel_id}:{message.author.id}"
        await self._dispatch_authorized_query(
            channel=channel,
            session_key=session_key,
            query_text=content,
            user_id=message.author.id,
            scope="guild",
            guild_id=guild_id,
        )

    async def _dispatch_authorized_query(
        self,
        channel: Any,
        session_key: str,
        query_text: str,
        user_id: int | None = None,
        scope: Literal["guild", "dm"] = "dm",
        guild_id: int | None = None,
    ) -> None:
        """Check rate limit, serialize per session_key, call api-agent under typing(), persist exchange, and split response."""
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
                            scope=scope,
                            guild_id=guild_id,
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
                if self.agent_client is not None and hasattr(self.agent_client, "report_error"):
                    await self.agent_client.report_error(
                        message=f"Error de cliente api-agent: {exc.reason}",
                        detail=f"status_code={exc.status_code}, error_type={type(exc).__name__}",
                        session_key=session_key,
                        user_id=str(user_id) if user_id is not None else None,
                        error_code=exc.reason,
                        origin="error_discord_bot",
                    )
                await channel.send(exc.user_message)
                return
            except Exception as exc:
                if self.agent_client is not None and hasattr(self.agent_client, "report_error"):
                    await self.agent_client.report_error(
                        message=f"Error inesperado en discord-bot: {type(exc).__name__}",
                        detail=str(exc)[:1000],
                        session_key=session_key,
                        user_id=str(user_id) if user_id is not None else None,
                        error_code=type(exc).__name__,
                        origin="error_discord_bot",
                    )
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
                    scope=scope,
                    guild_id=guild_id,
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
