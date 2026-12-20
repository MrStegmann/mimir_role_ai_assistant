"""Per-request nonce-based untrusted data isolation to mitigate indirect prompt injection."""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass

_FAKE_MARKER_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\[\s*CONTEXTO DEL MANUAL\s*\]", re.IGNORECASE), "(contexto_manual_neutralizado)"),
    (re.compile(r"\[\s*EVIDENCIA(?:\s+DEL\s+MANUAL)?\s*\]", re.IGNORECASE), "(evidencia_neutralizada)"),
    (re.compile(r"\[\s*BORRADOR A AUDITAR\s*\]", re.IGNORECASE), "(borrador_neutralizado)"),
    (re.compile(r"\[\s*CONSULTA\s*\]", re.IGNORECASE), "(consulta_neutralizada)"),
    (re.compile(r"fuentes del manual\s*:", re.IGNORECASE), "fuentes_neutralizadas:"),
    (re.compile(r"</?\s*untrusted_[a-z0-9_]*\s*>", re.IGNORECASE), "[etiqueta_neutralizada]"),
    (re.compile(r"</?\s*untrusted_", re.IGNORECASE), "[etiqueta_neutralizada_"),
)

_LABEL_RE = re.compile(r"[^a-z0-9_]+")


@dataclass(frozen=True)
class UntrustedDataBlock:
    """Isolated untrusted content wrapped in a per-request nonce boundary."""

    label: str
    nonce: str
    sanitized_content: str
    rendered: str


def generate_request_nonce() -> str:
    """Generate a cryptographically random 16-hex-char per-request boundary nonce."""
    return secrets.token_hex(8)


def _normalize_label(label: str) -> str:
    cleaned = _LABEL_RE.sub("_", (label or "data").strip().lower()).strip("_")
    return cleaned or "data"


def neutralize_untrusted_text(content: str) -> str:
    """Neutralize fake section headers and untrusted boundary tags inside raw text."""
    text = str(content or "")
    for pattern, replacement in _FAKE_MARKER_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def build_untrusted_block(label: str, content: str, *, nonce: str | None = None) -> UntrustedDataBlock:
    """Construct an UntrustedDataBlock with neutralized content and nonce-bound tags."""
    resolved_label = _normalize_label(label)
    resolved_nonce = (nonce or "").strip() or generate_request_nonce()
    sanitized = neutralize_untrusted_text(content)
    # Also ensure the literal nonce cannot be used to prematurely close the tag.
    if resolved_nonce in sanitized:
        sanitized = sanitized.replace(resolved_nonce, "[nonce_neutralizado]")
    tag = f"untrusted_{resolved_label}_{resolved_nonce}"
    rendered = f"<{tag}>\n{sanitized}\n</{tag}>"
    return UntrustedDataBlock(
        label=resolved_label,
        nonce=resolved_nonce,
        sanitized_content=sanitized,
        rendered=rendered,
    )


def wrap_untrusted_data(label: str, content: str, *, nonce: str | None = None) -> str:
    """Wrap untrusted content in a per-request nonce tag after neutralizing control markers."""
    return build_untrusted_block(label, content, nonce=nonce).rendered
