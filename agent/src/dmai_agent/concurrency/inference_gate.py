"""FIFO semaphore gate for bounding concurrent local LLM inferences with queue timeout."""

from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager
from contextvars import ContextVar, Token
from typing import AsyncIterator

_rules_rag_timing: ContextVar[dict[str, float] | None] = ContextVar(
    "rules_rag_inference_timing", default=None
)


def begin_inference_timing() -> tuple[dict[str, float], Token[dict[str, float] | None]]:
    """Start a per-invocation timing collector safe for concurrent sessions."""
    timing: dict[str, float] = {"queue_wait_ms": 0.0, "generation_ms": 0.0}
    return timing, _rules_rag_timing.set(timing)


def end_inference_timing(token: Token[dict[str, float] | None]) -> None:
    """Stop the current invocation's timing collector."""
    _rules_rag_timing.reset(token)


@asynccontextmanager
async def timed_inference_slot(gate: InferenceGate | None) -> AsyncIterator[None]:
    """Acquire an optional inference slot while measuring queue wait and inference time."""
    timing = _rules_rag_timing.get()
    if gate is None:
        started = time.perf_counter()
        try:
            yield
        finally:
            if timing is not None:
                timing["generation_ms"] += (time.perf_counter() - started) * 1000.0
        return

    queue_started = time.perf_counter()
    async with gate.slot():
        if timing is not None:
            timing["queue_wait_ms"] += (time.perf_counter() - queue_started) * 1000.0
        generation_started = time.perf_counter()
        try:
            yield
        finally:
            if timing is not None:
                timing["generation_ms"] += (time.perf_counter() - generation_started) * 1000.0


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
