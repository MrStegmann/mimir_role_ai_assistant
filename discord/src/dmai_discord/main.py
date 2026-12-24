"""Async entrypoint and lifecycle wiring for the DMAI Discord Bot service."""

from __future__ import annotations

import asyncio
import inspect
import logging
import re
import sys
from typing import Any
from urllib.parse import urlparse

from loguru import logger
from motor.motor_asyncio import AsyncIOMotorClient

from dmai_discord.agent_client import AgentClient
from dmai_discord.bot import DMAIDiscordBot
from dmai_discord.config import DiscordBotSettings, get_settings
from dmai_discord.config_store import BotConfigStore
from dmai_discord.history_store import SessionHistoryStore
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


_SENSITIVE_LOG_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://[^\s\"'<>@]+@[^\s\"'<>]+"), "[REDACTED_URI]"),
    (re.compile(r"(?:mongodb(?:\+srv)?|postgres(?:ql)?|redis|amqp)://[^\s\"'<>]+", re.IGNORECASE), "[REDACTED_MONGO_URI]"),
    (re.compile(r"\b(?:Authorization\s*:\s*Bearer|Bearer)\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE), "Bearer [REDACTED]"),
    (re.compile(r"\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}"), "[REDACTED_HASH]"),
    (re.compile(r"\b[MN][A-Za-z\d]{23,28}\.[A-Za-z\d_-]{6}\.[A-Za-z\d_-]{27,}\b"), "[REDACTED_TOKEN]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "[REDACTED_JWT]"),
    (re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"(?<!\d)(?:\+\d{1,3}[\s.\-]?)?(?:\(?\d{2,4}\)?[\s.\-])?\d{3,4}[\s.\-]\d{3,4}(?!\d)"), "[REDACTED_PHONE]"),
)
_SENSITIVE_EXTRA_KEYS = frozenset(
    {
        "query",
        "raw_query",
        "rewritten_query",
        "prompt",
        "system_prompt",
        "user_prompt",
        "token",
        "discord_token",
        "agent_service_token",
        "password",
        "password_hash",
        "secret",
        "api_key",
        "authorization",
    }
)


def sanitize_log_text(text: str) -> str:
    """Redact secrets, tokens, hashes, URIs, and PII from Discord bot log text."""
    sanitized = str(text or "")
    for pattern, replacement in _SENSITIVE_LOG_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


def sanitizing_filter(record: dict[str, Any]) -> bool:
    """Loguru filter stripping secrets, raw queries, prompts, and PII at all levels."""
    msg = record.get("message")
    if isinstance(msg, str):
        record["message"] = sanitize_log_text(msg)
    extra = record.get("extra")
    if isinstance(extra, dict):
        for key, val in list(extra.items()):
            if str(key).strip().lower() in _SENSITIVE_EXTRA_KEYS:
                extra[key] = "[REDACTED]"
            elif isinstance(val, str):
                extra[key] = sanitize_log_text(val)
    return True


def configure_logging() -> None:
    """Configure structured console logging via loguru and bridge stdlib discord loggers."""
    logger.remove()
    logger.add(
        sys.stderr,
        level="INFO",
        filter=sanitizing_filter,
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
    config_store = BotConfigStore(
        client=mongo_client,
        db_name=cfg.mongodb_db,
    )
    history_store = SessionHistoryStore(
        client=mongo_client,
        db_name=cfg.mongodb_db,
        window_size=cfg.session_history_window,
    )
    agent_client = AgentClient(
        base_url=cfg.agent_api_url,
        timeout_seconds=cfg.agent_api_timeout_seconds,
        service_token=cfg.agent_service_token.get_secret_value(),
    )
    session_queue = SessionQueueManager()
    return DMAIDiscordBot(
        settings=cfg,
        agent_client=agent_client,
        config_store=config_store,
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
        f"AGENT_API_URL={_sanitize_url_for_log(cfg.agent_api_url)}, "
        f"SESSION_HISTORY_WINDOW={cfg.session_history_window})..."
    )
    try:
        async with bot:
            await bot.start(cfg.discord_token.get_secret_value())
    finally:
        logger.info("Cerrando recursos de DMAI Discord Bot...")
        if bot.agent_client is not None:
            await bot.agent_client.aclose()
        bot.close_resources()


def main() -> None:
    """CLI entrypoint for `python -m dmai_discord.main`."""
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        logger.info("DMAI Discord Bot detenido por señal de interrupción.")


if __name__ == "__main__":
    main()
