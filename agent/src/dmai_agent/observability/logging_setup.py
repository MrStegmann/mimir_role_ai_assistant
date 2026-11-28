"""Loguru structured JSON logging setup with URI and credential sanitization filter (US4 - T027)."""

from __future__ import annotations

import re
import sys
from typing import Any

from loguru import logger

# Patterns for redacting sensitive URIs, credentials, and tokens in log messages and extra fields
_CREDENTIAL_URI_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://[^\s\"'<>@]+@[^\s\"'<>]+")
_MONGO_URI_RE = re.compile(r"mongodb(?:\+srv)?://[^\s\"'<>]+", re.IGNORECASE)
_BEARER_TOKEN_RE = re.compile(
    r"\b(?:Authorization\s*:\s*Bearer|Bearer)\s+[A-Za-z0-9._~+/=-]+",
    re.IGNORECASE,
)
_AUTH_HEADER_RE = re.compile(
    r"\bAuthorization\s*:\s*[^\s\"',;]+",
    re.IGNORECASE,
)


def sanitize_log_text(text: str) -> str:
    """Redact URIs containing credentials, mongodb(+srv):// URIs, and Bearer/Authorization tokens."""
    sanitized = _CREDENTIAL_URI_RE.sub("[REDACTED_URI]", text)
    sanitized = _MONGO_URI_RE.sub("[REDACTED_MONGO_URI]", sanitized)
    sanitized = _BEARER_TOKEN_RE.sub("Bearer [REDACTED]", sanitized)
    sanitized = _AUTH_HEADER_RE.sub("Authorization: [REDACTED]", sanitized)
    return sanitized


def _sanitize_value(value: Any) -> Any:
    if isinstance(value, str):
        return sanitize_log_text(value)
    if isinstance(value, dict):
        return {k: _sanitize_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_sanitize_value(item) for item in value)
    return value


def sanitizing_filter(record: dict[str, Any]) -> bool:
    """Loguru filter that redacts URIs and credentials from record['message'] and record['extra']."""
    msg = record.get("message")
    if isinstance(msg, str):
        record["message"] = sanitize_log_text(msg)
    extra = record.get("extra")
    if isinstance(extra, dict):
        for key, val in list(extra.items()):
            extra[key] = _sanitize_value(val)
    return True


def _wrap_sanitizing_sink(target_sink: Any) -> Any:
    """Ensure final serialized output passed to sink also passes through sanitize_log_text."""
    if hasattr(target_sink, "write"):
        def _stream_sink(message: Any) -> None:
            target_sink.write(sanitize_log_text(str(message)))
            if hasattr(target_sink, "flush"):
                target_sink.flush()

        return _stream_sink

    if callable(target_sink):
        def _callable_sink(message: Any) -> None:
            target_sink(sanitize_log_text(str(message)))

        return _callable_sink

    return target_sink


def configure_logging(
    level: str = "INFO",
    sink: Any | None = None,
    serialize: bool = True,
) -> int:
    """Configure loguru with structured JSON output, configurable LOG_LEVEL, and credential/URI redaction filter."""
    normalized_level = (level or "INFO").strip().upper()
    if normalized_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        normalized_level = "INFO"

    raw_sink = sink if sink is not None else sys.stderr
    wrapped_sink = _wrap_sanitizing_sink(raw_sink)
    logger.remove()
    return logger.add(
        wrapped_sink,
        level=normalized_level,
        serialize=serialize,
        filter=sanitizing_filter,
        backtrace=False,
        diagnose=False,
    )
