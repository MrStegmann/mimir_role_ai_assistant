"""Isolated on-demand conversation history search tool for ~8k context management."""

from __future__ import annotations

import re

from dmai_agent.persistence.mongo_store import MongoPersistenceService
from dmai_agent.persistence.schemas import HistorySearchResult

_HISTORY_REFERENCE_HINT_RE = re.compile(
    r"\b(antes|anteriormente|dijimos|mencionamos|mencionaste|te\s+dije|hablamos|"
    r"acuerdas|recordar|recuerdas|hace\s+un\s+rato|en\s+este\s+hilo|arriba)\b",
    re.IGNORECASE,
)


def should_search_history(query: str) -> bool:
    """Return True when the player explicitly refers to earlier conversation turns."""
    return bool(_HISTORY_REFERENCE_HINT_RE.search((query or "").strip()))


class HistorySearchTool:
    """Searches persisted conversation turns strictly within a single session_key."""

    def __init__(self, persistence: MongoPersistenceService) -> None:
        self.persistence = persistence

    async def search(
        self,
        *,
        session_key: str,
        query: str,
        limit: int = 5,
    ) -> HistorySearchResult:
        """Execute an isolated search over the caller's session_key history."""
        return await self.persistence.search_session_history(
            session_key=session_key,
            query=query,
            limit=limit,
        )


__all__ = ["HistorySearchTool", "should_search_history"]
