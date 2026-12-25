"""Unit tests for Discord Bot MongoDB domain separation configuration (User Story 5 - T031)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from dmai_discord.config import DiscordBotSettings


def _base_discord_env() -> dict[str, str]:
    return {
        "DISCORD_TOKEN": "fake-token-value",
        "AGENT_API_URL": "http://localhost:8000",
        "MONGO_URI": "mongodb://localhost:27017",
        "DISCORD_MAX_MESSAGE_LEN": "2000",
    }


def test_discord_db_default_is_dmai_discord(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MONGODB_DISCORD_DB", raising=False)
    monkeypatch.delenv("MONGODB_AGENT_DB", raising=False)
    settings = DiscordBotSettings(_env_file=None, **_base_discord_env())
    assert settings.MONGODB_DISCORD_DB == "dmai_discord"
    assert settings.mongodb_discord_db == "dmai_discord"
    assert settings.MONGODB_AGENT_DB is None


def test_discord_db_strips_whitespace() -> None:
    env = _base_discord_env()
    env["MONGODB_DISCORD_DB"] = "  dmai_discord_custom  "
    env["MONGODB_AGENT_DB"] = "  dmai_agent_custom  "
    settings = DiscordBotSettings(_env_file=None, **env)
    assert settings.MONGODB_DISCORD_DB == "dmai_discord_custom"
    assert settings.MONGODB_AGENT_DB == "dmai_agent_custom"


@pytest.mark.parametrize("bad_value", ["", "   "])
def test_discord_db_rejects_empty(bad_value: str) -> None:
    env = _base_discord_env()
    env["MONGODB_DISCORD_DB"] = bad_value
    with pytest.raises(ValidationError):
        DiscordBotSettings(_env_file=None, **env)


@pytest.mark.parametrize(
    ("discord_db", "agent_db"),
    [
        ("dmai_discord", "dmai_discord"),
        ("dmai_shared", "DMAI_SHARED"),
        ("  dmai_db  ", "dmai_db"),
    ],
)
def test_discord_db_anti_collision_rejects_same_db(discord_db: str, agent_db: str) -> None:
    env = _base_discord_env()
    env["MONGODB_DISCORD_DB"] = discord_db
    env["MONGODB_AGENT_DB"] = agent_db
    with pytest.raises(ValidationError, match="MONGODB_DISCORD_DB y MONGODB_AGENT_DB"):
        DiscordBotSettings(_env_file=None, **env)
