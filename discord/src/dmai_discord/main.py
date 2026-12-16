"""Async entrypoint and lifecycle wiring for the DMAI Discord Bot service."""

from __future__ import annotations

import asyncio
import inspect
import logging
import sys
from urllib.parse import urlparse

from loguru import logger
from motor.motor_asyncio import AsyncIOMotorClient

from dmai_discord.bot import DMAIDiscordBot
from dmai_discord.config import DiscordBotSettings, get_settings
from dmai_discord.history_store import SessionHistoryStore
from dmai_discord.ollama_client import OllamaClient
from dmai_discord.session_queue import SessionQueueManager
from dmai_discord.thread_store import ThreadSessionStore


class _InterceptHandler(logging.Handler):
    """Route Python stdlib logging records (such as discord.py) into loguru."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        frame, depth = inspect.currentframe(), 0
        while frame is not None and (depth == 0 or frame.f_code.co_filename == logging.__file__):
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(level, record.getMessage())


def _sanitize_url_for_log(url: str | None) -> str:
    """Return scheme://host[:port] without embedded credentials or paths for safe logging."""
    if not url:
        return "disabled"
    parsed = urlparse(url)
    host = parsed.hostname or ""
    port = f":{parsed.port}" if parsed.port else ""
    if parsed.scheme and host:
        return f"{parsed.scheme}://{host}{port}"
    return "configured"


def configure_logging() -> None:
    """Configure structured console logging via loguru and bridge stdlib discord loggers."""
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
    )

    intercept_handler = _InterceptHandler()
    for logger_name in ("discord", "discord.client", "discord.gateway", "discord.http"):
        stdlib_logger = logging.getLogger(logger_name)
        stdlib_logger.handlers = [intercept_handler]
        stdlib_logger.setLevel(logging.INFO)
        stdlib_logger.propagate = False


def build_bot(settings: DiscordBotSettings | None = None) -> DMAIDiscordBot:
    """Build a DMAIDiscordBot wired with shared Motor client, stores, OllamaClient, and SessionQueueManager."""
    cfg = settings or get_settings()
    mongo_client = AsyncIOMotorClient(
        cfg.mongo_uri,
        serverSelectionTimeoutMS=2000,
        connectTimeoutMS=2000,
    )
    thread_store = ThreadSessionStore(
        client=mongo_client,
        db_name=cfg.mongodb_db,
    )
    history_store = SessionHistoryStore(
        client=mongo_client,
        db_name=cfg.mongodb_db,
        window_size=cfg.session_history_window,
    )
    ollama_client = OllamaClient(
        base_url=cfg.ollama_base_url,
        model=cfg.ollama_model,
        timeout_seconds=cfg.ollama_timeout_seconds,
        think=cfg.ollama_think,
    )
    session_queue = SessionQueueManager()
    return DMAIDiscordBot(
        settings=cfg,
        ollama_client=ollama_client,
        thread_store=thread_store,
        history_store=history_store,
        session_queue=session_queue,
        mongo_client=mongo_client,
    )


async def run_bot(settings: DiscordBotSettings | None = None) -> None:
    """Run the Discord bot lifecycle and ensure clean shutdown of HTTP and MongoDB clients."""
    configure_logging()
    cfg = settings or get_settings()
    bot = build_bot(cfg)
    logger.info(
        f"Iniciando DMAI Discord Bot (GUILD_ID={cfg.guild_id}, "
        f"SPECIALIZED_CHANNEL_ID={cfg.specialized_channel_id}, "
        f"OLLAMA_BASE_URL={_sanitize_url_for_log(cfg.ollama_base_url)}, "
        f"OLLAMA_MODEL={cfg.ollama_model}, "
        f"OLLAMA_THINK={cfg.ollama_think}, "
        f"RAG_CONTEXT_API_URL={_sanitize_url_for_log(cfg.rag_context_api_url)}, "
        f"SESSION_HISTORY_WINDOW={cfg.session_history_window})..."
    )
    try:
        async with bot:
            await bot.start(cfg.discord_token.get_secret_value())
    finally:
        logger.info("Cerrando recursos de DMAI Discord Bot...")
        await bot.ollama_client.aclose()
        bot.close_resources()


def main() -> None:
    """CLI entrypoint for `python -m dmai_discord.main`."""
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        logger.info("DMAI Discord Bot detenido por señal de interrupción.")


if __name__ == "__main__":
    main()
