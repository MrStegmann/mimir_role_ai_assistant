"""Unit tests for InferenceGate concurrency limit, FIFO ordering, queue timeout, and slot release (T006)."""

from __future__ import annotations

import asyncio

import pytest

from dmai_agent.concurrency.inference_gate import InferenceBusyError, InferenceGate


@pytest.mark.parametrize("limit", [1, 3])
async def test_inference_gate_enforces_max_concurrency_across_25_tasks(limit: int) -> None:
    """At least 20 simultaneous tasks never exceed max_concurrency and all complete."""
    gate = InferenceGate(max_concurrency=limit, queue_timeout_seconds=5.0)
    active = 0
    max_observed = 0
    completed = 0

    async def worker() -> int:
        nonlocal active, max_observed, completed
        async with gate.slot():
            active += 1
            if active > max_observed:
                max_observed = active
            await asyncio.sleep(0.01)
            active -= 1
            completed += 1
            return completed

    results = await asyncio.gather(*(worker() for _ in range(25)))

    assert len(results) == 25
    assert completed == 25
    assert max_observed == limit


async def test_inference_gate_preserves_fifo_order() -> None:
    """Waiters queued on InferenceGate(max_concurrency=1) acquire the slot in FIFO arrival order."""
    gate = InferenceGate(max_concurrency=1, queue_timeout_seconds=5.0)
    acquired_order: list[int] = []
    release_first = asyncio.Event()
    first_entered = asyncio.Event()

    async def first_holder() -> None:
        async with gate.slot():
            acquired_order.append(0)
            first_entered.set()
            await release_first.wait()

    async def waiter(idx: int) -> None:
        async with gate.slot():
            acquired_order.append(idx)

    holder_task = asyncio.create_task(first_holder())
    await first_entered.wait()

    waiter_tasks: list[asyncio.Task[None]] = []
    for idx in range(1, 7):
        task = asyncio.create_task(waiter(idx))
        waiter_tasks.append(task)
        await asyncio.sleep(0)

    release_first.set()
    await asyncio.gather(holder_task, *waiter_tasks)

    assert acquired_order == [0, 1, 2, 3, 4, 5, 6]


async def test_inference_gate_raises_inference_busy_error_on_queue_timeout() -> None:
    """When queue_timeout_seconds (0.05 s) expires while waiting, InferenceBusyError is raised and slot remains valid."""
    gate = InferenceGate(max_concurrency=1, queue_timeout_seconds=0.05)
    hold_event = asyncio.Event()
    entered_event = asyncio.Event()

    async def long_holder() -> None:
        async with gate.slot():
            entered_event.set()
            await hold_event.wait()

    holder_task = asyncio.create_task(long_holder())
    await entered_event.wait()

    with pytest.raises(InferenceBusyError) as exc_info:
        async with gate.slot():
            pytest.fail("Should not acquire slot when holder is blocking beyond timeout")

    assert exc_info.value.queue_timeout_seconds == pytest.approx(0.05)

    hold_event.set()
    await holder_task

    # Subsequent acquisition succeeds once holder releases
    acquired_after = False
    async with gate.slot():
        acquired_after = True
    assert acquired_after is True


async def test_inference_gate_releases_slot_on_exception_and_cancellation() -> None:
    """Slot is always released when the body raises an exception or the task is cancelled while holding the slot."""
    gate = InferenceGate(max_concurrency=1, queue_timeout_seconds=1.0)

    # 1. Exception inside slot
    with pytest.raises(RuntimeError, match="boom"):
        async with gate.slot():
            raise RuntimeError("boom")

    # 2. Cancellation while holding slot
    in_slot = asyncio.Event()

    async def cancellable_holder() -> None:
        async with gate.slot():
            in_slot.set()
            await asyncio.sleep(10.0)

    task = asyncio.create_task(cancellable_holder())
    await in_slot.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    # 3. Verify another coroutine can immediately acquire the slot
    ok = False
    async with gate.slot():
        ok = True
    assert ok is True
