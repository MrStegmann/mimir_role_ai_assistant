"""Unit tests for SessionQueueManager per-session FIFO serialization and cross-session concurrency (User Story 3)."""

from __future__ import annotations

import asyncio
import pytest

from dmai_discord.session_queue import SessionQueueManager


async def test_session_queue_serializes_same_session_fifo() -> None:
    """Tasks sharing the same session_key execute strictly one at a time in FIFO arrival order."""
    queue = SessionQueueManager()
    events: list[str] = []
    active_in_session = 0
    max_concurrent_in_session = 0

    async def worker(name: str, delay: float) -> None:
        nonlocal active_in_session, max_concurrent_in_session
        async with queue.session_lock("discord:thread:100"):
            events.append(f"start:{name}")
            active_in_session += 1
            max_concurrent_in_session = max(max_concurrent_in_session, active_in_session)
            await asyncio.sleep(delay)
            active_in_session -= 1
            events.append(f"end:{name}")

    t1 = asyncio.create_task(worker("msg1", 0.04))
    await asyncio.sleep(0.005)
    t2 = asyncio.create_task(worker("msg2", 0.02))
    await asyncio.sleep(0.005)
    t3 = asyncio.create_task(worker("msg3", 0.01))

    await asyncio.gather(t1, t2, t3)

    assert max_concurrent_in_session == 1
    assert events == [
        "start:msg1",
        "end:msg1",
        "start:msg2",
        "end:msg2",
        "start:msg3",
        "end:msg3",
    ]


async def test_session_queue_allows_parallel_execution_across_different_sessions() -> None:
    """Tasks with distinct session_keys run concurrently without blocking each other."""
    queue = SessionQueueManager()
    currently_running = 0
    max_parallel = 0
    barrier = asyncio.Event()

    async def session_task(session_key: str) -> None:
        nonlocal currently_running, max_parallel
        async with queue.session_lock(session_key):
            currently_running += 1
            max_parallel = max(max_parallel, currently_running)
            if currently_running >= 2:
                barrier.set()
            await asyncio.wait_for(barrier.wait(), timeout=1.0)
            currently_running -= 1

    await asyncio.gather(
        session_task("discord:thread:101"),
        session_task("discord:dm:202"),
    )

    assert max_parallel == 2


def test_session_queue_rejects_empty_session_key() -> None:
    """Empty session_key raises ValueError."""
    queue = SessionQueueManager()
    with pytest.raises(ValueError):
        queue.get_lock("   ")
