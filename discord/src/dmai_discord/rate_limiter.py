"""In-memory per-user cooldown rate limiter for Discord bot messages (US2)."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class RateLimitResult:
    """Outcome of a per-user cooldown check."""

    allowed: bool
    retry_after_seconds: int = 0


class UserRateLimiter:
    """Tracks last_accepted timestamps per Discord user_id with lazy pruning of expired entries."""

    def __init__(
        self,
        cooldown_seconds: float = 5.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.cooldown_seconds = float(cooldown_seconds)
        self._clock = clock
        self._entries: dict[int, float] = {}

    def _prune_expired(self, now: float) -> None:
        if self.cooldown_seconds <= 0 or not self._entries:
            return
        cutoff = now - self.cooldown_seconds
        expired_ids = [uid for uid, ts in self._entries.items() if ts <= cutoff]
        for uid in expired_ids:
            del self._entries[uid]

    def check_and_register(self, user_id: int) -> RateLimitResult:
        """Atomically check whether user_id is in cooldown; update last_accepted only when allowed."""
        if self.cooldown_seconds <= 0:
            return RateLimitResult(allowed=True, retry_after_seconds=0)

        now = float(self._clock())
        last_accepted = self._entries.get(user_id)
        if last_accepted is not None:
            remaining = self.cooldown_seconds - (now - last_accepted)
            if remaining > 0:
                retry_seconds = max(1, int(math.ceil(remaining)))
                return RateLimitResult(allowed=False, retry_after_seconds=retry_seconds)

        self._prune_expired(now)
        self._entries[user_id] = now
        return RateLimitResult(allowed=True, retry_after_seconds=0)
