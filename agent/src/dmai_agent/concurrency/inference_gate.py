"""FIFO semaphore gate for bounding concurrent local LLM inferences with queue timeout."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator


class InferenceBusyError(TimeoutError):
    """Raised when a query waits in the inference queue longer than queue_timeout_seconds."""

    def __init__(self, queue_timeout_seconds: float) -> None:
        self.queue_timeout_seconds = queue_timeout_seconds
        super().__init__(
            f"La cola de inferencia superó el tiempo máximo de espera ({queue_timeout_seconds} s)."
        )


class InferenceGate:
    """Bounds concurrent LLM generation calls using a FIFO asyncio.Semaphore and queue timeout."""

    def __init__(
        self,
        max_concurrency: int = 1,
        queue_timeout_seconds: float = 60.0,
    ) -> None:
        if max_concurrency < 1:
            raise ValueError("max_concurrency debe ser >= 1.")
        if queue_timeout_seconds <= 0:
            raise ValueError("queue_timeout_seconds debe ser > 0.")
        self.max_concurrency = int(max_concurrency)
        self.queue_timeout_seconds = float(queue_timeout_seconds)
        self._semaphore = asyncio.Semaphore(self.max_concurrency)

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[None]:
        """Acquire a FIFO inference turn within queue_timeout_seconds or raise InferenceBusyError."""
        try:
            await asyncio.wait_for(
                self._semaphore.acquire(),
                timeout=self.queue_timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            raise InferenceBusyError(self.queue_timeout_seconds) from exc

        try:
            yield
        finally:
            self._semaphore.release()
