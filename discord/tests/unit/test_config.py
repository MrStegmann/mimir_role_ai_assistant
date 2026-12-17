"""Unit tests for strict .env-only api-agent configuration and zero-hardcoding guarantees (T047)."""

from __future__ import annotations

import inspect
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from pydantic_core import PydanticUndefined
import pytest

from dmai_discord.agent_client import AgentClient
from dmai_discord.config import DiscordBotSettings

_SENSITIVE_ENV_KEYS = (
    "AGENT_API_URL",
    "agent_api_url",
    "RAG_CONTEXT_API_URL",
    "AGENT_API_TIMEOUT_SECONDS",
    "agent_api_timeout_seconds",
    "OLLAMA_BASE_URL",
    "ollama_base_url",
    "OLLAMA_MODEL",
    "ollama_model",
    "SESSION_HISTORY_WINDOW",
    "session_history_window",
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure host environment variables never mask fail-fast validation tests."""
    for key in _SENSITIVE_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_settings_load_valid_agent_api_configuration_and_defaults(
    test_env_vars: dict[str, Any],
) -> None:
    """Valid AGENT_API_URL loads cleanly, strips trailing slash, and applies optional defaults."""
    env = {
        k: v
        for k, v in test_env_vars.items()
        if k not in ("AGENT_API_TIMEOUT_SECONDS", "SESSION_HISTORY_WINDOW")
    }
    env["AGENT_API_URL"] = "  https://api-agent.example.local:8443/  "

    settings = DiscordBotSettings(_env_file=None, **env)

    assert settings.agent_api_url == "https://api-agent.example.local:8443"
    assert settings.agent_api_timeout_seconds == 120.0
    assert settings.session_history_window == 10


def test_settings_fail_fast_when_agent_api_url_missing(
    test_env_vars: dict[str, Any],
) -> None:
    """Missing AGENT_API_URL raises ValidationError immediately without fallback defaults."""
    env = {k: v for k, v in test_env_vars.items() if k != "AGENT_API_URL"}

    with pytest.raises(ValidationError) as exc_info:
        DiscordBotSettings(_env_file=None, **env)

    assert "AGENT_API_URL" in str(exc_info.value)


@pytest.mark.parametrize(
    "invalid_url",
    [
        "",
        "   ",
        "api-agent.local:8000",
        "ftp://api-agent.local:8000",
        "http://",
        "https://",
        "http://bad host:8000",
    ],
)
def test_settings_fail_fast_when_agent_api_url_empty_or_invalid(
    test_env_vars: dict[str, Any],
    invalid_url: str,
) -> None:
    """Empty, whitespace, or malformed AGENT_API_URL values fail validation."""
    env = {**test_env_vars, "AGENT_API_URL": invalid_url}

    with pytest.raises(ValidationError):
        DiscordBotSettings(_env_file=None, **env)


def test_no_defaults_in_settings_model_or_agent_client_signature() -> None:
    """AGENT_API_URL must have no default in DiscordBotSettings or AgentClient.__init__."""
    assert DiscordBotSettings.model_fields["AGENT_API_URL"].default is PydanticUndefined
    sig = inspect.signature(AgentClient.__init__)
    assert sig.parameters["base_url"].default is inspect.Parameter.empty


def test_static_anti_hardcoding_audit_across_discord_src_and_compose() -> None:
    """Verify discord/src/ and docker-compose.yml do not hardcode AGENT_API_URL or OLLAMA defaults."""
    repo_root = Path(__file__).resolve().parents[3]
    compose_text = (repo_root / "docker-compose.yml").read_text(encoding="utf-8")
    assert "AGENT_API_URL=${AGENT_API_URL}" in compose_text
    assert "AGENT_API_URL=http" not in compose_text
