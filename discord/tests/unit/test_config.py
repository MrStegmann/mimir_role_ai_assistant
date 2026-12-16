"""Unit tests for strict .env-only Ollama configuration and zero-hardcoding guarantees (T035)."""

from __future__ import annotations

import inspect
from pathlib import Path
import re
from typing import Any

from pydantic import ValidationError
from pydantic_core import PydanticUndefined
import pytest

from dmai_discord.config import DiscordBotSettings
from dmai_discord.ollama_client import OllamaClient

_SENSITIVE_ENV_KEYS = (
    "OLLAMA_BASE_URL",
    "ollama_base_url",
    "OLLAMA_MODEL",
    "ollama_model",
    "OLLAMA_TIMEOUT_SECONDS",
    "ollama_timeout_seconds",
    "SESSION_HISTORY_WINDOW",
    "session_history_window",
    "AGENT_API_URL",
    "AGENT_API_TIMEOUT_SECONDS",
)


@pytest.fixture(autouse=True)
def _clean_ollama_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure host environment variables never mask fail-fast validation tests."""
    for key in _SENSITIVE_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_settings_load_valid_ollama_configuration_and_defaults(
    test_env_vars: dict[str, Any],
) -> None:
    """Valid OLLAMA_BASE_URL and OLLAMA_MODEL load cleanly, strip whitespace/trailing slash, and apply optional defaults."""
    env = {
        k: v
        for k, v in test_env_vars.items()
        if k not in ("OLLAMA_TIMEOUT_SECONDS", "SESSION_HISTORY_WINDOW")
    }
    env["OLLAMA_BASE_URL"] = "  https://ollama.example.local:8443/  "
    env["OLLAMA_MODEL"] = "  custom-roleplay-model:latest  "

    settings = DiscordBotSettings(_env_file=None, **env)

    assert settings.ollama_base_url == "https://ollama.example.local:8443"
    assert settings.ollama_model == "custom-roleplay-model:latest"
    assert settings.ollama_timeout_seconds == 120.0
    assert settings.session_history_window == 10


def test_settings_fail_fast_when_ollama_base_url_missing(
    test_env_vars: dict[str, Any],
) -> None:
    """Missing OLLAMA_BASE_URL raises ValidationError immediately without fallback defaults."""
    env = {k: v for k, v in test_env_vars.items() if k != "OLLAMA_BASE_URL"}

    with pytest.raises(ValidationError) as exc_info:
        DiscordBotSettings(_env_file=None, **env)

    assert "OLLAMA_BASE_URL" in str(exc_info.value)


@pytest.mark.parametrize(
    "invalid_url",
    [
        "",
        "   ",
        "ollama.local:11434",
        "ftp://ollama.local:11434",
        "http://",
        "https://",
        "http://bad host:11434",
    ],
)
def test_settings_fail_fast_when_ollama_base_url_empty_or_invalid(
    test_env_vars: dict[str, Any],
    invalid_url: str,
) -> None:
    """Empty, whitespace, or malformed OLLAMA_BASE_URL values fail validation."""
    env = {**test_env_vars, "OLLAMA_BASE_URL": invalid_url}

    with pytest.raises(ValidationError):
        DiscordBotSettings(_env_file=None, **env)


def test_settings_fail_fast_when_ollama_model_missing(
    test_env_vars: dict[str, Any],
) -> None:
    """Missing OLLAMA_MODEL raises ValidationError immediately without fallback defaults."""
    env = {k: v for k, v in test_env_vars.items() if k != "OLLAMA_MODEL"}

    with pytest.raises(ValidationError) as exc_info:
        DiscordBotSettings(_env_file=None, **env)

    assert "OLLAMA_MODEL" in str(exc_info.value)


@pytest.mark.parametrize("invalid_model", ["", "   ", "\t\n"])
def test_settings_fail_fast_when_ollama_model_empty(
    test_env_vars: dict[str, Any],
    invalid_model: str,
) -> None:
    """Empty or whitespace-only OLLAMA_MODEL fails validation."""
    env = {**test_env_vars, "OLLAMA_MODEL": invalid_model}

    with pytest.raises(ValidationError):
        DiscordBotSettings(_env_file=None, **env)


@pytest.mark.parametrize("bad_timeout", [0.0, -5.0])
def test_settings_reject_non_positive_ollama_timeout(
    test_env_vars: dict[str, Any],
    bad_timeout: float,
) -> None:
    """OLLAMA_TIMEOUT_SECONDS must be strictly positive."""
    env = {**test_env_vars, "OLLAMA_TIMEOUT_SECONDS": bad_timeout}

    with pytest.raises(ValidationError):
        DiscordBotSettings(_env_file=None, **env)


@pytest.mark.parametrize("bad_window", [0, -1, 101])
def test_settings_reject_out_of_range_session_history_window(
    test_env_vars: dict[str, Any],
    bad_window: int,
) -> None:
    """SESSION_HISTORY_WINDOW must be within 1..100."""
    env = {**test_env_vars, "SESSION_HISTORY_WINDOW": bad_window}

    with pytest.raises(ValidationError):
        DiscordBotSettings(_env_file=None, **env)


def test_no_defaults_in_settings_model_or_ollama_client_signature() -> None:
    """OLLAMA_BASE_URL and OLLAMA_MODEL must have zero defaults in both DiscordBotSettings and OllamaClient."""
    for field_name in ("OLLAMA_BASE_URL", "OLLAMA_MODEL"):
        field_info = DiscordBotSettings.model_fields[field_name]
        assert field_info.is_required() is True
        assert field_info.default is PydanticUndefined
        assert field_info.default_factory is None

    assert "AGENT_API_URL" not in DiscordBotSettings.model_fields
    assert "AGENT_API_TIMEOUT_SECONDS" not in DiscordBotSettings.model_fields

    sig = inspect.signature(OllamaClient.__init__)
    assert sig.parameters["base_url"].default is inspect.Parameter.empty
    assert sig.parameters["model"].default is inspect.Parameter.empty


def test_static_anti_hardcoding_audit_across_discord_src_and_compose() -> None:
    """Audit discord/src/, docker-compose.yml, and .env.example to guarantee zero hardcoded Ollama URLs/models or legacy api-agent wiring."""
    repo_root = Path(__file__).resolve().parents[3]
    src_root = repo_root / "discord" / "src"

    assert not (src_root / "dmai_discord" / "agent_client.py").exists()

    forbidden_src_patterns = [
        re.compile(r"11434"),
        re.compile(r"http://localhost", re.IGNORECASE),
        re.compile(r"http://127\.0\.0\.1", re.IGNORECASE),
        re.compile(r"host\.docker\.internal", re.IGNORECASE),
        re.compile(r"\bAGENT_API_URL\b"),
        re.compile(r"\bAGENT_API_TIMEOUT_SECONDS\b"),
        re.compile(r"\bagent_client\b"),
    ]

    py_files = sorted(src_root.rglob("*.py"))
    assert py_files, "Expected Python source files under discord/src/"
    for py_file in py_files:
        text = py_file.read_text(encoding="utf-8")
        for pattern in forbidden_src_patterns:
            assert not pattern.search(text), (
                f"Found forbidden hardcoded or legacy pattern {pattern.pattern!r} in {py_file}"
            )

    compose_text = (repo_root / "docker-compose.yml").read_text(encoding="utf-8")
    discord_section_match = re.search(
        r"(?ms)^  discord-bot:\n(.*?)(?=^  [a-zA-Z0-9_-]+:|\Z)",
        compose_text,
    )
    assert discord_section_match is not None, "discord-bot service missing in docker-compose.yml"
    discord_section = discord_section_match.group(1)

    assert "api-agent" not in discord_section
    assert "AGENT_API_URL" not in discord_section
    assert "depends_on" not in discord_section
    assert "env_file:" in discord_section
    assert "- .env" in discord_section
    assert "MONGO_URI=${MONGO_URI}" in discord_section
    assert "host.docker.internal:host-gateway" in discord_section
    assert not re.search(r"OLLAMA_BASE_URL\s*[:=].*:-", discord_section)
    assert not re.search(r"OLLAMA_MODEL\s*[:=].*:-", discord_section)
    assert "11434" not in discord_section

    env_example_lines = (repo_root / ".env.example").read_text(encoding="utf-8").splitlines()
    env_map = dict(
        line.split("=", 1)
        for line in env_example_lines
        if "=" in line and not line.lstrip().startswith("#")
    )
    assert "OLLAMA_BASE_URL" in env_map and env_map["OLLAMA_BASE_URL"].strip() == ""
    assert "OLLAMA_MODEL" in env_map and env_map["OLLAMA_MODEL"].strip() == ""
    assert float(env_map["OLLAMA_TIMEOUT_SECONDS"]) > 0
    assert 1 <= int(env_map["SESSION_HISTORY_WINDOW"]) <= 100
    assert "AGENT_API_URL" not in env_map
    assert "AGENT_API_TIMEOUT_SECONDS" not in env_map
    assert "OLLAMA_THINK" in env_map


def test_discord_settings_parses_ollama_think_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    """DiscordBotSettings parses OLLAMA_THINK=false and treats blank values as None."""
    monkeypatch.setenv("DISCORD_TOKEN", "test-token")
    monkeypatch.setenv("GUILD_ID", "123")
    monkeypatch.setenv("PLAYER_ROLE_ID", "456")
    monkeypatch.setenv("SPECIALIZED_CHANNEL_ID", "789")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.test:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:8b")
    monkeypatch.setenv("MONGO_URI", "mongodb://localhost:27017")
    monkeypatch.setenv("MONGODB_DB", "dmai_test")
    monkeypatch.setenv("DISCORD_MAX_MESSAGE_LEN", "2000")

    monkeypatch.setenv("OLLAMA_THINK", "false")
    cfg = DiscordBotSettings(_env_file=None)
    assert cfg.ollama_think is False

    monkeypatch.setenv("OLLAMA_THINK", "   ")
    cfg_blank = DiscordBotSettings(_env_file=None)
    assert cfg_blank.ollama_think is None
