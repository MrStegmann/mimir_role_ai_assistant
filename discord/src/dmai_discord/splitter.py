"""Smart Discord message splitter preserving paragraphs, lines, words, and balanced ``` code fences."""

from __future__ import annotations

import re

FENCE_LINE_RE = re.compile(r"^(\s*```[^\n`]*)$")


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


def _choose_split_index(text: str, budget: int, currently_in_fence: bool = False) -> tuple[int, int]:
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

    # 2. Line break (\n)
    line_idx = window.rfind("\n")
    if line_idx > 0:
        return line_idx, line_idx + 1

    # 3. Word boundary (' ')
    space_idx = window.rfind(" ")
    if space_idx > 0:
        return space_idx, space_idx + 1

    # 4. Hard cut when a single unbroken token exceeds budget
    return budget, budget


def split_discord_message(text: str, max_len: int = 2000) -> list[str]:
    """Divide text into sequential chunks <= max_len, preserving paragraphs, lines, and ``` fences."""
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

    while remaining:
        prefix = f"{reopen_header}\n" if reopen_header is not None else ""
        available_without_close = max_len - len(prefix)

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
        )
        segment = remaining[:split_end]

        # Avoid slicing right in the middle of a "```" delimiter line header if possible
        new_fence_state = _update_fence_state(segment, reopen_header)

        if new_fence_state is not None:
            chunk = f"{prefix}{segment}{closing_suffix}"
        else:
            chunk = f"{prefix}{segment}"

        chunks.append(chunk)
        reopen_header = new_fence_state
        remaining = remaining[next_start:]

    return [c for c in chunks if c]
