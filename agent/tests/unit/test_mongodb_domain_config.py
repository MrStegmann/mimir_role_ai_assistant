"""Unit tests for Agent MongoDB domain separation configuration (User Story 5 - T030)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from dmai_agent.config import Settings


def _base_agent_env() -> dict[str, str]:
    return {
        "QDRANT_URI": "http://localhost:6333",
        "MONGO_URI": "mongodb://localhost:27017",
        "OLLAMA_BASE_URL": "http://localhost:11434",
        "OLLAMA_MODEL": "llama3",
        "AGENT_SERVICE_TOKEN": "a" * 32,
        "ADMIN_PASSWORD_HASH": "$2b$12$" + "x" * 53,
        "JWT_SECRET": "b" * 32,
    }


def test_agent_db_default_is_dmai_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MONGODB_AGENT_DB", raising=False)
    monkeypatch.delenv("MONGODB_DISCORD_DB", raising=False)
    settings = Settings(_env_file=None, **_base_agent_env())
    assert settings.mongodb_agent_db == "dmai_agent"
    assert settings.mongodb_discord_db is None


def test_agent_db_strips_whitespace() -> None:
    env = _base_agent_env()
    env["MONGODB_AGENT_DB"] = "  dmai_agent_custom  "
    env["MONGODB_DISCORD_DB"] = "  dmai_discord_custom  "
    settings = Settings(_env_file=None, **env)
    assert settings.mongodb_agent_db == "dmai_agent_custom"
    assert settings.mongodb_discord_db == "dmai_discord_custom"


@pytest.mark.parametrize("bad_value", ["", "   "])
def test_agent_db_rejects_empty(bad_value: str) -> None:
    env = _base_agent_env()
    env["MONGODB_AGENT_DB"] = bad_value
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **env)


@pytest.mark.parametrize(
    ("agent_db", "discord_db"),
    [
        ("dmai_agent", "dmai_agent"),
        ("dmai_shared", "DMAI_SHARED"),
        ("  dmai_db  ", "dmai_db"),
    ],
)
def test_agent_db_anti_collision_rejects_same_db(agent_db: str, discord_db: str) -> None:
    env = _base_agent_env()
    env["MONGODB_AGENT_DB"] = agent_db
    env["MONGODB_DISCORD_DB"] = discord_db
    with pytest.raises(ValidationError, match="MONGODB_AGENT_DB y MONGODB_DISCORD_DB"):
        Settings(_env_file=None, **env)
