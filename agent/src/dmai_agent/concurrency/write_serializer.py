"""Process-wide write serializer built on asyncio.Lock for MongoDB persistence mutations."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator


class WriteSerializer:
    """Serializes concurrent persistence write operations within the api-agent process."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()

    @asynccontextmanager
    async def write(self) -> AsyncIterator[None]:
        """Acquire exclusive write lock for the duration of a persistence mutation."""
        async with self._lock:
            yield
