"""Unit tests verifying strict environment-only Ollama configuration (zero hardcoded defaults) per FR-002."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from dmai_agent.config import Settings


def _base_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QDRANT_URI", "http://localhost:6333")
    monkeypatch.setenv("MONGO_URI", "mongodb://localhost:27017")
    monkeypatch.setenv("MONGODB_AGENT_DB", "dmai_test")
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.delenv("OLLAMA_TIMEOUT_SECONDS", raising=False)
    monkeypatch.delenv("OLLAMA_TEMPERATURE", raising=False)


def test_settings_fails_when_ollama_base_url_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    _base_env(monkeypatch)
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.1:8b")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_fails_when_ollama_model_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    _base_env(monkeypatch)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_fails_when_ollama_values_empty_or_whitespace(monkeypatch: pytest.MonkeyPatch) -> None:
    _base_env(monkeypatch)
    monkeypatch.setenv("OLLAMA_BASE_URL", "   ")
    monkeypatch.setenv("OLLAMA_MODEL", "   ")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_fails_when_ollama_base_url_malformed(monkeypatch: pytest.MonkeyPatch) -> None:
    _base_env(monkeypatch)
    monkeypatch.setenv("OLLAMA_BASE_URL", "ftp://localhost:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.1:8b")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_loads_valid_ollama_env_and_normalizes_trailing_slash(monkeypatch: pytest.MonkeyPatch) -> None:
    _base_env(monkeypatch)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434/")
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.1:8b")
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "45.0")
    monkeypatch.setenv("OLLAMA_TEMPERATURE", "0.1")

    cfg = Settings(_env_file=None)
    assert cfg.ollama_base_url == "http://localhost:11434"
    assert cfg.OLLAMA_BASE_URL == "http://localhost:11434"
    assert cfg.ollama_model == "llama3.1:8b"
    assert cfg.OLLAMA_MODEL == "llama3.1:8b"
    assert cfg.llm_model_id == "llama3.1:8b"
    assert cfg.ollama_timeout_seconds == 45.0
    assert cfg.ollama_temperature == 0.1
    assert cfg.ollama_think is None


def test_settings_parses_ollama_think_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    _base_env(monkeypatch)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:8b")
    monkeypatch.setenv("OLLAMA_THINK", "false")

    cfg = Settings(_env_file=None)
    assert cfg.ollama_think is False
    assert cfg.OLLAMA_THINK is False

    monkeypatch.setenv("OLLAMA_THINK", "   ")
    cfg_empty = Settings(_env_file=None)
    assert cfg_empty.ollama_think is None
