"""Async entrypoint and lifecycle wiring for the DMAI Discord Bot service."""

from __future__ import annotations

import asyncio
import sys

from loguru import logger

from dmai_discord.agent_client import AgentClient
from dmai_discord.bot import DMAIDiscordBot
from dmai_discord.config import DiscordBotSettings, get_settings
from dmai_discord.session_queue import SessionQueueManager
from dmai_discord.thread_store import ThreadSessionStore


def configure_logging() -> None:
    """Configure structured console logging via loguru."""
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
    )


def build_bot(settings: DiscordBotSettings | None = None) -> DMAIDiscordBot:
    """Build a DMAIDiscordBot instance wired with ThreadSessionStore, AgentClient, and SessionQueueManager."""
    cfg = settings or get_settings()
    thread_store = ThreadSessionStore(
        uri=cfg.mongo_uri,
        db_name=cfg.mongodb_db,
    )
    agent_client = AgentClient(
        base_url=cfg.agent_api_url,
        timeout_seconds=cfg.agent_api_timeout_seconds,
    )
    session_queue = SessionQueueManager()
    return DMAIDiscordBot(
        settings=cfg,
        agent_client=agent_client,
        thread_store=thread_store,
        session_queue=session_queue,
    )


async def run_bot(settings: DiscordBotSettings | None = None) -> None:
    """Run the Discord bot lifecycle and ensure clean shutdown of HTTP and MongoDB clients."""
    configure_logging()
    cfg = settings or get_settings()
    bot = build_bot(cfg)
    logger.info(
        f"Iniciando DMAI Discord Bot (GUILD_ID={cfg.guild_id}, "
        f"SPECIALIZED_CHANNEL_ID={cfg.specialized_channel_id}, "
        f"AGENT_API_URL={cfg.agent_api_url})..."
    )
    try:
        async with bot:
            await bot.start(cfg.discord_token.get_secret_value())
    finally:
        logger.info("Cerrando recursos de DMAI Discord Bot...")
        await bot.agent_client.aclose()
        bot.thread_store.close()


def main() -> None:
    """CLI entrypoint for `python -m dmai_discord.main`."""
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        logger.info("DMAI Discord Bot detenido por señal de interrupción.")


if __name__ == "__main__":
    main()
