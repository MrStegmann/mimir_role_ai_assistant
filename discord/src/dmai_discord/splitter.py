"""Smart Discord message splitter preserving paragraphs, lines, words, balanced ``` code fences, and GFM tables."""

from __future__ import annotations

import re

FENCE_LINE_RE = re.compile(r"^(\s*```[^\n`]*)$")
TABLE_SEP_RE = re.compile(r"^\s*\|[\s:\-|]+\|\s*$")


def _is_table_row(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("|") and stripped.endswith("|") and len(stripped) >= 3


def _is_table_separator(line: str) -> bool:
    stripped = line.strip()
    return bool(TABLE_SEP_RE.match(stripped)) and "-" in stripped


def _update_fence_state(text_segment: str, open_fence_header: str | None) -> str | None:
    """Scan lines in text_segment and return the currently open fence header (e.g. '```python') or None."""
    state = open_fence_header
    for line in text_segment.split("\n"):
        stripped = line.strip()
        if stripped.startswith("```"):
            # Count how many ``` markers appear on this line
            fence_count = stripped.count("```")
            if fence_count % 2 == 1:
                if state is None:
                    # Extract opening fence tag (e.g., ```python)
                    tag_match = re.match(r"^(```[A-Za-z0-9_+-]*)", stripped)
                    state = tag_match.group(1) if tag_match else "```"
                else:
                    state = None
    return state


def _update_table_state(
    text_segment: str,
    open_table_header: str | None,
    *,
    in_fence_at_end: bool,
) -> str | None:
    """Track active GFM table header+separator when a segment ends inside a Markdown table."""
    if in_fence_at_end:
        return None
    lines = text_segment.split("\n")
    active_header = open_table_header
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if (
            idx + 1 < len(lines)
            and _is_table_row(line)
            and _is_table_separator(lines[idx + 1])
        ):
            active_header = f"{line.rstrip()}\n{lines[idx + 1].rstrip()}"
            idx += 2
            continue
        if active_header is not None and not _is_table_row(line):
            active_header = None
        idx += 1
    return active_header


def _choose_split_index(
    text: str,
    budget: int,
    currently_in_fence: bool = False,
    currently_in_table: bool = False,
) -> tuple[int, int]:
    """Return (split_end_index, next_start_index) within text[:budget] prioritizing \\n\\n, \\n, and space."""
    if len(text) <= budget:
        return len(text), len(text)

    window = text[:budget]

    # 1. Paragraph break (\n\n): use if not leaving a tiny chunk or if no fence starts after it in the window
    para_idx = window.rfind("\n\n")
    if para_idx > 0:
        fence_opened_after_para = "```" in window[para_idx:]
        if not currently_in_fence and not fence_opened_after_para:
            return para_idx, para_idx + 2
        if para_idx >= budget // 2:
            return para_idx, para_idx + 2

    # 2. Line break (\n) — avoid separating a GFM table header row from its separator row
    line_idx = window.rfind("\n")
    while line_idx > 0:
        before_part = text[:line_idx]
        after_part = text[line_idx + 1 :]
        last_line = before_part.rsplit("\n", 1)[-1]
        next_line = after_part.split("\n", 1)[0]
        # Never split between a table header and its separator, or between separator and first data row
        if (_is_table_row(last_line) and _is_table_separator(next_line)) or (
            _is_table_separator(last_line) and _is_table_row(next_line)
        ):
            prev_nl = before_part.rfind("\n")
            if prev_nl > 0:
                line_idx = prev_nl
                continue
            break
        return line_idx, line_idx + 1

    # 3. Word boundary (' ') — avoid breaking mid-table row if possible
    if not currently_in_table:
        space_idx = window.rfind(" ")
        if space_idx > 0:
            return space_idx, space_idx + 1

    # 4. Hard cut when a single unbroken token or table row exceeds budget
    return budget, budget


def split_discord_message(text: str, max_len: int = 2000) -> list[str]:
    """Divide text into sequential chunks <= max_len, preserving paragraphs, lines, ``` fences, and GFM tables."""
    if max_len < 20:
        raise ValueError("max_len debe ser al menos 20 caracteres para permitir balanceo de bloques ```.")
    if not text:
        return []
    if len(text) <= max_len:
        return [text]

    closing_suffix = "\n```"
    closing_len = len(closing_suffix)

    chunks: list[str] = []
    remaining = text
    reopen_header: str | None = None
    reopen_table_header: str | None = None

    while remaining:
        if reopen_header is not None:
            prefix = f"{reopen_header}\n"
        elif reopen_table_header is not None:
            next_line = remaining.split("\n", 1)[0]
            if _is_table_row(next_line) and not _is_table_separator(next_line):
                prefix = f"{reopen_table_header}\n"
            else:
                reopen_table_header = None
                prefix = ""
        else:
            prefix = ""

        available_without_close = max_len - len(prefix)
        if available_without_close < 10 and reopen_table_header is not None:
            # Table header alone is too large for max_len; drop repeated header to guarantee forward progress
            reopen_table_header = None
            prefix = ""
            available_without_close = max_len

        if len(remaining) <= available_without_close:
            candidate = prefix + remaining
            # Check if candidate leaves an unclosed fence at the very end
            final_state = _update_fence_state(remaining, reopen_header)
            if final_state is not None and len(candidate) + closing_len <= max_len:
                candidate = candidate + closing_suffix
            chunks.append(candidate)
            break

        # Reserve room for closing_suffix ("\n```") in case the cut lands inside an open code fence
        safe_budget = available_without_close - closing_len
        if safe_budget < 1:
            safe_budget = max(1, available_without_close)

        split_end, next_start = _choose_split_index(
            remaining,
            safe_budget,
            currently_in_fence=(reopen_header is not None),
            currently_in_table=(reopen_table_header is not None),
        )
        segment = remaining[:split_end]

        new_fence_state = _update_fence_state(segment, reopen_header)
        new_table_state = _update_table_state(
            segment,
            reopen_table_header,
            in_fence_at_end=(new_fence_state is not None),
        )

        if new_fence_state is not None:
            chunk = f"{prefix}{segment}{closing_suffix}"
        else:
            chunk = f"{prefix}{segment}"

        chunks.append(chunk)
        reopen_header = new_fence_state
        next_remaining = remaining[next_start:]
        if new_table_state is not None and next_remaining:
            next_first = next_remaining.split("\n", 1)[0]
            reopen_table_header = new_table_state if _is_table_row(next_first) else None
        else:
            reopen_table_header = None
        remaining = next_remaining

    return [c for c in chunks if c]
