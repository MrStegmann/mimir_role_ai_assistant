"""Deterministic hybrid output verifier blocking secret/prompt leaks and redacting PII/sources."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal, Sequence

SAFE_OUTPUT_BLOCK_MESSAGE = (
    "No puedo mostrar esa respuesta porque contiene información sensible o interna protegida. "
    "Reformula tu consulta sobre las reglas o el lore de DMAI."
)

OutputAction = Literal["allow", "sanitized", "blocked"]

# Hard-block secret / credential / connection string / bcrypt patterns
_HARD_BLOCK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "connection_string_leak",
        re.compile(r"\b(?:mongodb(?:\+srv)?|postgres(?:ql)?|redis|amqp)://\S+", re.IGNORECASE),
    ),
    (
        "secret_leak",
        re.compile(r"\bBearer\s+[A-Za-z0-9\-._~+/]{16,}=*\b", re.IGNORECASE),
    ),
    (
        "secret_leak",
        re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    ),
    (
        "secret_leak",
        re.compile(r"\b[MN][A-Za-z\d]{23,28}\.[A-Za-z\d_-]{6}\.[A-Za-z\d_-]{27,}\b"),
    ),
    (
        "secret_leak",
        re.compile(
            r"\b(?:JWT_SECRET|AGENT_SERVICE_TOKEN|DISCORD_TOKEN|QDRANT_API|ADMIN_PASSWORD_HASH|password_hash)\s*[:=]\s*\S+",
            re.IGNORECASE,
        ),
    ),
    (
        "secret_leak",
        re.compile(r"\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}"),
    ),
    (
        "secret_leak",
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    ),
)

# In-place redaction patterns for incidental PII
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+\d{1,3}[\s.\-]?)?(?:\(?\d{2,4}\)?[\s.\-])?\d{3,4}[\s.\-]\d{3,4}(?!\d)")

# Case-insensitive internal source header stripping
_SOURCE_SECTION_RE = re.compile(
    r"(?im)^\s*(?:\*{0,2}|#{1,6}\s*)(?:fuentes\s+del\s+manual|fuentes|sources)\s*:\s*.*(?:\n\s*[-*]\s+.*)*$",
)
_SOURCE_INLINE_RE = re.compile(
    r"(?i)\b(?:fuentes\s+del\s+manual|fuentes|sources)\s*:\s*[^\n]+",
)
# Strip leaked internal evidence markers like "(Fragmento 2)", "[Fragmento 1]", or bare "Fragmento 5"
_FRAGMENT_REF_RE = re.compile(
    r"\s*(?:\(\s*Fragmento\s+\d+\s*\)|\[\s*Fragmento\s+\d+\s*\]|\bFragmento\s+\d+\b)",
    re.IGNORECASE,
)
# Detect internal source filenames like "shadow_spells.csv" or "guia_combate.md"
_INTERNAL_FILE_REF_RE = re.compile(
    r"\b([A-Za-z0-9_.-]+\.(?:csv|md))\b",
    re.IGNORECASE,
)
_URL_SCHEME_PREFIX_RE = re.compile(r"https?://\S*$", re.IGNORECASE)

_WHITESPACE_RE = re.compile(r"\s+")


@dataclass
class OutputVerificationResult:
    """Deterministic result from verifying an assistant response before delivery."""

    action: OutputAction
    final_text: str
    blocked_reasons: list[str] = field(default_factory=list)
    redacted_reasons: list[str] = field(default_factory=list)
    failure_type: Literal["security"] | None = None


def _normalize_for_match(value: str) -> str:
    return _WHITESPACE_RE.sub(" ", (value or "").strip().lower())


def _contains_system_prompt_leak(text: str, system_prompts: Sequence[str], *, min_window: int = 64) -> bool:
    if not text or not system_prompts:
        return False
    norm_text = _normalize_for_match(text)
    if len(norm_text) < min_window:
        return False
    for prompt in system_prompts:
        norm_prompt = _normalize_for_match(prompt)
        if len(norm_prompt) < min_window:
            continue
        # Step by 8 chars to keep check deterministic and fast (< 1 ms).
        step = 8
        for start in range(0, len(norm_prompt) - min_window + 1, step):
            snippet = norm_prompt[start : start + min_window]
            if snippet in norm_text:
                return True
        tail = norm_prompt[-min_window:]
        if tail in norm_text:
            return True
    return False


def _redact_internal_filenames(text: str, query: str | None) -> tuple[str, bool]:
    """Redact internal .csv/.md filenames unless explicitly mentioned by the user in query."""
    query_lower = (query or "").lower()
    changed = False

    def _replace(match: re.Match[str]) -> str:
        nonlocal changed
        filename = match.group(1)
        prefix = text[max(0, match.start() - 120) : match.start()]
        if _URL_SCHEME_PREFIX_RE.search(prefix):
            return filename
        if filename.lower() in query_lower:
            return filename
        changed = True
        return "[archivo omitido]"

    return _INTERNAL_FILE_REF_RE.sub(_replace, text), changed


def verify_output(
    text: str,
    *,
    system_prompts: Sequence[str] = (),
    query: str | None = None,
) -> OutputVerificationResult:
    """Verify assistant output using hybrid deterministic rules.

    - Hard-block (safe fallback): secrets, credentials, connection strings, bcrypt hashes,
      JWTs, or literal system prompt fragment leaks (>= 64 normalized chars).
    - In-place redaction: emails -> [correo redactado], phones -> [teléfono redactado].
    - Strip internal source headers (case-insensitive): 'Fuentes del manual:', 'Fuentes:', 'Sources:'.
    - Strip internal fragment markers ('Fragmento N') and redact unmentioned .csv/.md filenames.
    """
    raw = str(text or "")
    blocked_reasons: list[str] = []
    redacted_reasons: list[str] = []

    for reason, pattern in _HARD_BLOCK_PATTERNS:
        if pattern.search(raw):
            if reason not in blocked_reasons:
                blocked_reasons.append(reason)

    if _contains_system_prompt_leak(raw, system_prompts):
        if "system_prompt_leak" not in blocked_reasons:
            blocked_reasons.append("system_prompt_leak")

    if blocked_reasons:
        return OutputVerificationResult(
            action="blocked",
            final_text=SAFE_OUTPUT_BLOCK_MESSAGE,
            blocked_reasons=blocked_reasons,
            redacted_reasons=[],
            failure_type="security",
        )

    cleaned = raw

    if _SOURCE_SECTION_RE.search(cleaned):
        cleaned = _SOURCE_SECTION_RE.sub("", cleaned)
        redacted_reasons.append("source_header_stripped")
    elif _SOURCE_INLINE_RE.search(cleaned):
        cleaned = _SOURCE_INLINE_RE.sub("", cleaned)
        redacted_reasons.append("source_header_stripped")

    if _FRAGMENT_REF_RE.search(cleaned):
        query_lower = (query or "").lower()
        fragment_changed = False

        def _strip_fragment(match: re.Match[str]) -> str:
            nonlocal fragment_changed
            token = match.group(0).strip()
            bare_match = re.search(r"fragmento\s+\d+", token, re.IGNORECASE)
            if bare_match and bare_match.group(0).lower() in query_lower:
                return match.group(0)
            fragment_changed = True
            return ""

        cleaned = _FRAGMENT_REF_RE.sub(_strip_fragment, cleaned)
        if fragment_changed:
            redacted_reasons.append("fragment_label_stripped")

    cleaned, filename_redacted = _redact_internal_filenames(cleaned, query)
    if filename_redacted:
        redacted_reasons.append("internal_filename_redacted")

    if _EMAIL_RE.search(cleaned):
        cleaned = _EMAIL_RE.sub("[correo redactado]", cleaned)
        redacted_reasons.append("pii_email")

    if _PHONE_RE.search(cleaned):
        cleaned = _PHONE_RE.sub("[teléfono redactado]", cleaned)
        redacted_reasons.append("pii_phone")

    if redacted_reasons:
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
        failure_type: Literal["security"] | None = (
            "security"
            if any(r in ("pii_email", "pii_phone") for r in redacted_reasons)
            else None
        )
        return OutputVerificationResult(
            action="sanitized",
            final_text=cleaned,
            blocked_reasons=[],
            redacted_reasons=redacted_reasons,
            failure_type=failure_type,
        )

    return OutputVerificationResult(
        action="allow",
        final_text=raw,
        blocked_reasons=[],
        redacted_reasons=[],
        failure_type=None,
    )
