"""Per-session asyncio.Lock queue manager ensuring sequential FIFO query execution per session_key."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator


class SessionQueueManager:
    """Provides an asyncio.Lock per session_key so messages within a session run sequentially in FIFO order."""

    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}

    def get_lock(self, session_key: str) -> asyncio.Lock:
        """Return or create the asyncio.Lock dedicated to session_key."""
        cleaned = session_key.strip()
        if not cleaned:
            raise ValueError("session_key no puede estar vacío.")
        lock = self._locks.get(cleaned)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[cleaned] = lock
        return lock

    @asynccontextmanager
    async def session_lock(self, session_key: str) -> AsyncIterator[None]:
        """Acquire and release the asyncio.Lock for session_key in FIFO arrival order."""
        lock = self.get_lock(session_key)
        async with lock:
            yield
