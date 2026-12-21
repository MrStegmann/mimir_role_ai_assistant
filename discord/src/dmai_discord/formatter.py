"""Deterministic Discord formatter: strips LaTeX, converts GFM tables to lists, and clamps list nesting."""

from __future__ import annotations

import re

TABLE_SEP_RE = re.compile(r"^\s*\|[\s:\-|]+\|\s*$")
LIST_ITEM_RE = re.compile(r"^([ \t]*)([-*•]|\d+\.)(\s+.*)$")
INLINE_CODE_RE = re.compile(r"(`[^`]+`)")
BLOCK_MATH_RE = re.compile(r"\$\$(.+?)\$\$", re.DOTALL)
INLINE_MATH_RE = re.compile(r"(?<!\\)\$([^$\n]+?)(?<!\\)\$(?!\d)")

_MAX_LIST_DEPTH = 3  # 1-based: levels 1, 2, 3 -> 0, 2, 4 spaces

_LATEX_TEXT_CMD_RE = re.compile(
    r"\\(?:text|mathrm|mathbf|mathit|textrm|operatorname)\s*\{([^{}]*)\}"
)
_LATEX_FRAC_RE = re.compile(r"\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}")

_LATEX_SYMBOLS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\\times(?![A-Za-z])"), "×"),
    (re.compile(r"\\div(?![A-Za-z])"), "÷"),
    (re.compile(r"\\leq(?![A-Za-z])"), "≤"),
    (re.compile(r"\\le(?![A-Za-z])"), "≤"),
    (re.compile(r"\\geq(?![A-Za-z])"), "≥"),
    (re.compile(r"\\ge(?![A-Za-z])"), "≥"),
    (re.compile(r"\\neq(?![A-Za-z])"), "≠"),
    (re.compile(r"\\ne(?![A-Za-z])"), "≠"),
    (re.compile(r"\\pm(?![A-Za-z])"), "±"),
    (re.compile(r"\\cdot(?![A-Za-z])"), "·"),
    (re.compile(r"\\approx(?![A-Za-z])"), "≈"),
    (re.compile(r"\\infty(?![A-Za-z])"), "∞"),
    (re.compile(r"\\rightarrow(?![A-Za-z])"), "→"),
    (re.compile(r"\\to(?![A-Za-z])"), "→"),
    (re.compile(r"\\%"), "%"),
    (re.compile(r"\\\$"), "$"),
    (re.compile(r"\\\{"), "{"),
    (re.compile(r"\\\}"), "}"),
)

_MATH_OP_RE = re.compile(r"[=+\-*^<>×÷≤≥≠±·]")
_BARE_NUMBER_RE = re.compile(r"^\d+(?:[.,]\d+)?$")


def _is_table_row(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("|") and stripped.endswith("|") and len(stripped) >= 3


def _is_table_separator(line: str) -> bool:
    stripped = line.strip()
    return bool(TABLE_SEP_RE.match(stripped)) and "-" in stripped


def _split_table_cells(row: str) -> list[str]:
    """Split a GFM table row into unescaped, stripped cell strings."""
    stripped = row.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]
    parts = re.split(r"(?<!\\)\|", stripped)
    return [part.replace(r"\|", "|").strip() for part in parts]


def _render_table_as_list(header_line: str, data_lines: list[str]) -> list[str]:
    """Convert a GFM table (header + separator + data rows) into Discord-readable list lines."""
    headers = _split_table_cells(header_line)
    rows = [_split_table_cells(line) for line in data_lines]
    if not headers or not rows:
        return [header_line, *data_lines]

    if len(rows) == 1:
        row = rows[0]
        output: list[str] = []
        col_count = max(len(headers), len(row))
        for idx in range(col_count):
            header = headers[idx] if idx < len(headers) else f"Columna {idx + 1}"
            value = row[idx] if idx < len(row) else ""
            if not header and not value:
                continue
            label = header or f"Columna {idx + 1}"
            rendered_value = value if value else "—"
            output.append(f"- **{label}:** {rendered_value}")
        return output

    output = []
    for row in rows:
        title = row[0] if row else ""
        title_text = title if title else "—"
        output.append(f"- **{title_text}**")
        details: list[str] = []
        for idx in range(1, max(len(headers), len(row))):
            header = headers[idx] if idx < len(headers) else f"Columna {idx + 1}"
            value = row[idx] if idx < len(row) else ""
            if not value:
                continue
            if header:
                details.append(f"**{header}:** {value}")
            else:
                details.append(value)
        if details:
            output.append("  - " + " · ".join(details))
    return output


def _normalize_latex_inner(expr: str) -> str:
    """Convert a LaTeX math expression body into clean plain text."""
    text = expr
    # Unwrap nested \text{...}, \mathrm{...}, \mathbf{...}, etc.
    for _ in range(4):
        updated = _LATEX_TEXT_CMD_RE.sub(r"\1", text)
        if updated == text:
            break
        text = updated

    for _ in range(4):
        updated = _LATEX_FRAC_RE.sub(r"\1/\2", text)
        if updated == text:
            break
        text = updated

    for pattern, replacement in _LATEX_SYMBOLS:
        text = pattern.sub(replacement, text)

    text = re.sub(r"\s+", " ", text).strip()
    return text


def _looks_like_inline_latex(inner: str) -> bool:
    """Return True if a $...$ match is likely LaTeX rather than currency prose."""
    if "\\" in inner:
        return True
    stripped = inner.strip()
    if not stripped:
        return False
    # Bare number like "$0$ Espíritu" (without padding spaces inside $)
    if inner == stripped and _BARE_NUMBER_RE.match(stripped):
        return True
    # Math expression with operator/comparison (avoid matching currency like "$10 o $20")
    if _MATH_OP_RE.search(stripped):
        return True
    return False


def _strip_latex_segment(segment: str) -> str:
    """Remove LaTeX delimiters and commands from a non-code text segment."""
    text = BLOCK_MATH_RE.sub(
        lambda m: _normalize_latex_inner(m.group(1)),
        segment,
    )

    def _replace_inline(match: re.Match[str]) -> str:
        inner = match.group(1)
        if not _looks_like_inline_latex(inner):
            return match.group(0)
        return _normalize_latex_inner(inner)

    return INLINE_MATH_RE.sub(_replace_inline, text)


def _strip_latex_in_line(line: str) -> str:
    """Strip LaTeX on a single line while preserving inline code spans."""
    if "$" not in line:
        return line
    parts = INLINE_CODE_RE.split(line)
    for idx in range(0, len(parts), 2):
        parts[idx] = _strip_latex_segment(parts[idx])
    return "".join(parts)


def _update_fence_state(line: str, in_fence: bool) -> bool:
    """Toggle fenced code block state when encountering a ``` delimiter line."""
    stripped = line.strip()
    if stripped.startswith("```") and stripped.count("```") % 2 == 1:
        return not in_fence
    return in_fence


def format_for_discord(text: str) -> str:
    """Normalize text for Discord: strip LaTeX, convert GFM tables to lists, and cap list depth at 3."""
    if not text:
        return text

    # Handle single- and multi-line $$...$$ blocks outside fenced code blocks first.
    lines = text.split("\n")
    processed_blocks: list[str] = []
    in_fence = False
    chunk: list[str] = []

    for line in lines:
        stripped = line.strip()
        is_fence_toggle = stripped.startswith("```") and stripped.count("```") % 2 == 1
        if is_fence_toggle:
            if not in_fence:
                if chunk:
                    joined = "\n".join(chunk)
                    joined = BLOCK_MATH_RE.sub(
                        lambda m: _normalize_latex_inner(m.group(1)),
                        joined,
                    )
                    processed_blocks.append(joined)
                    chunk = []
                in_fence = True
                processed_blocks.append(line)
            else:
                in_fence = False
                processed_blocks.append(line)
            continue

        if in_fence:
            processed_blocks.append(line)
        else:
            chunk.append(line)

    if chunk:
        joined = "\n".join(chunk)
        joined = BLOCK_MATH_RE.sub(
            lambda m: _normalize_latex_inner(m.group(1)),
            joined,
        )
        processed_blocks.append(joined)

    # Line-by-line pass: table conversion, inline LaTeX cleanup, and list depth clamping.
    normalized_lines = "\n".join(processed_blocks).split("\n")
    out: list[str] = []
    in_fence = False
    indent_stack: list[int] = []
    idx = 0

    while idx < len(normalized_lines):
        line = normalized_lines[idx]
        next_in_fence = _update_fence_state(line, in_fence)
        if next_in_fence != in_fence:
            indent_stack.clear()
            out.append(line)
            in_fence = next_in_fence
            idx += 1
            continue

        if in_fence:
            out.append(line)
            idx += 1
            continue

        # Detect and convert GFM table block.
        if (
            idx + 1 < len(normalized_lines)
            and _is_table_row(line)
            and _is_table_separator(normalized_lines[idx + 1])
        ):
            indent_stack.clear()
            header_line = _strip_latex_in_line(line)
            idx += 2
            data_lines: list[str] = []
            while idx < len(normalized_lines) and _is_table_row(normalized_lines[idx]):
                data_lines.append(_strip_latex_in_line(normalized_lines[idx]))
                idx += 1
            out.extend(_render_table_as_list(header_line, data_lines))
            continue

        cleaned_line = _strip_latex_in_line(line)

        list_match = LIST_ITEM_RE.match(cleaned_line)
        if list_match:
            raw_indent, marker, rest = list_match.groups()
            indent_width = len(raw_indent.expandtabs(2))
            if not indent_stack:
                indent_stack.append(indent_width)
            elif indent_width > indent_stack[-1]:
                indent_stack.append(indent_width)
            else:
                while len(indent_stack) > 1 and indent_width < indent_stack[-1]:
                    indent_stack.pop()
                if indent_width != indent_stack[-1]:
                    indent_stack[-1] = indent_width
            depth = min(len(indent_stack) - 1, _MAX_LIST_DEPTH - 1)
            out.append(f"{'  ' * depth}{marker}{rest}")
        else:
            if cleaned_line.strip() and not cleaned_line.startswith((" ", "\t")):
                indent_stack.clear()
            out.append(cleaned_line)

        idx += 1

    return "\n".join(out)
