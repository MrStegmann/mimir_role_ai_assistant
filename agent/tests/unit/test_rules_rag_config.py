"""Threshold fallback semantics for the rules_rag subgraph (T081; FR-009/§10)."""

from __future__ import annotations

import pytest

from dmai_agent.config import Settings


def _settings(monkeypatch: pytest.MonkeyPatch, **env: str) -> Settings:
    monkeypatch.setenv("QDRANT_URI", "http://localhost:6333")
    monkeypatch.setenv("MONGO_URI", "mongodb://localhost:27017")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "test-ollama-model")
    for key in (
        "RULES_RAG_SCORE_THRESHOLD",
        "RAG_SCORE_THRESHOLD",
        "rules_rag_score_threshold",
        "rag_score_threshold",
    ):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return Settings(_env_file=None)


def test_rules_threshold_undefined_falls_back_to_rag(monkeypatch: pytest.MonkeyPatch) -> None:
    """Under 007-harness-security-hardening FR-006, unset RULES_RAG_SCORE_THRESHOLD stays 0.48."""
    settings = _settings(monkeypatch, RAG_SCORE_THRESHOLD="0.02")

    assert settings.rules_rag_score_threshold is None
    assert settings.effective_rules_rag_score_threshold == pytest.approx(0.48)
    assert settings.RULES_RAG_SCORE_THRESHOLD == pytest.approx(0.48)


def test_empty_rules_threshold_falls_back_to_rag(monkeypatch: pytest.MonkeyPatch) -> None:
    """Under 007-harness-security-hardening FR-006, empty RULES_RAG_SCORE_THRESHOLD stays 0.48."""
    settings = _settings(monkeypatch, RULES_RAG_SCORE_THRESHOLD="   ", RAG_SCORE_THRESHOLD="0.03")

    assert settings.rules_rag_score_threshold is None
    assert settings.effective_rules_rag_score_threshold == pytest.approx(0.48)


def test_explicit_rules_threshold_wins_over_rag(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, RULES_RAG_SCORE_THRESHOLD="0.52", RAG_SCORE_THRESHOLD="0.02")

    assert settings.effective_rules_rag_score_threshold == pytest.approx(0.52)


def test_final_fallback_is_documented_default_when_rag_also_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(monkeypatch, RAG_SCORE_THRESHOLD="")

    assert settings.rag_score_threshold is None
    assert settings.effective_rules_rag_score_threshold == pytest.approx(0.48)


def test_neither_knob_set_uses_rules_default_not_legacy_rag_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(monkeypatch)

    assert settings.rules_rag_score_threshold is None
    assert settings.rag_score_threshold == pytest.approx(0.015)
    assert settings.effective_rules_rag_score_threshold == pytest.approx(0.48)


def test_explicit_rag_default_value_still_wins_when_rules_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Under 007-harness-security-hardening FR-006, legacy RAG_SCORE_THRESHOLD never lowers rules threshold."""
    settings = _settings(monkeypatch, RAG_SCORE_THRESHOLD="0.015")

    assert "rag_score_threshold" in settings.model_fields_set
    assert settings.effective_rules_rag_score_threshold == pytest.approx(0.48)
