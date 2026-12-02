"""Unit tests for UserRateLimiter with injectable clock (T016)."""

from __future__ import annotations

import pytest

from dmai_discord.config import DiscordBotSettings
from dmai_discord.rate_limiter import UserRateLimiter


class FakeClock:
    def __init__(self, initial: float = 100.0) -> None:
        self.now = initial

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_rate_limiter_rejects_within_interval_with_ceil_remaining_and_does_not_update_last_accepted() -> None:
    """Second query within cooldown returns allowed=False with ceil(remaining) and does not reset last_accepted."""
    clock = FakeClock(100.0)
    limiter = UserRateLimiter(cooldown_seconds=5.0, clock=clock)

    first = limiter.check_and_register(user_id=101)
    assert first.allowed is True
    assert first.retry_after_seconds == 0

    # Advance 1.2s -> remaining 3.8s -> ceil is 4s
    clock.advance(1.2)
    second = limiter.check_and_register(user_id=101)
    assert second.allowed is False
    assert second.retry_after_seconds == 4

    # Advance another 2.5s (total 3.7s since first accepted, NOT since rejected second) -> remaining 1.3s -> ceil is 2s
    clock.advance(2.5)
    third = limiter.check_and_register(user_id=101)
    assert third.allowed is False
    assert third.retry_after_seconds == 2

    # Advance another 1.3s (total 5.0s since first accepted) -> allowed!
    clock.advance(1.3)
    fourth = limiter.check_and_register(user_id=101)
    assert fourth.allowed is True
    assert fourth.retry_after_seconds == 0


def test_rate_limiter_independent_per_user_and_lazy_pruning() -> None:
    """One user in cooldown does not affect other users, and expired entries are lazily pruned."""
    clock = FakeClock(50.0)
    limiter = UserRateLimiter(cooldown_seconds=5.0, clock=clock)

    assert limiter.check_and_register(user_id=1).allowed is True
    clock.advance(1.0)
    assert limiter.check_and_register(user_id=1).allowed is False

    # User 2 is unaffected
    res_user2 = limiter.check_and_register(user_id=2)
    assert res_user2.allowed is True

    # Advance past user 1's cooldown and register user 3 -> user 1 pruned
    clock.advance(5.0)
    assert limiter.check_and_register(user_id=3).allowed is True
    assert 1 not in limiter._entries


@pytest.mark.parametrize("cooldown", [0.0, -1.0, -10.5])
def test_rate_limiter_disabled_when_cooldown_non_positive(cooldown: float) -> None:
    """When cooldown_seconds <= 0, all consecutive calls are immediately allowed."""
    clock = FakeClock(10.0)
    limiter = UserRateLimiter(cooldown_seconds=cooldown, clock=clock)

    for _ in range(5):
        res = limiter.check_and_register(user_id=999)
        assert res.allowed is True
        assert res.retry_after_seconds == 0


def test_discord_bot_settings_cooldown_defaults_when_invalid_or_missing() -> None:
    """Invalid or empty USER_COOLDOWN_SECONDS falls back to 5.0; <=0 is preserved to disable."""
    base_env = {
        "DISCORD_TOKEN": "token",
        "GUILD_ID": 1,
        "PLAYER_ROLE_ID": 2,
        "SPECIALIZED_CHANNEL_ID": 3,
        "OLLAMA_BASE_URL": "http://ollama.test:11434",
        "OLLAMA_MODEL": "test-ollama-model",
        "OLLAMA_TIMEOUT_SECONDS": 120.0,
        "MONGO_URI": "mongodb://mongo.test:27017",
        "MONGODB_DB": "dmai_test",
        "DISCORD_MAX_MESSAGE_LEN": 2000,
    }

    s_default = DiscordBotSettings(_env_file=None, **base_env)
    assert s_default.USER_COOLDOWN_SECONDS == 5.0

    s_invalid = DiscordBotSettings(
        _env_file=None,
        **{**base_env, "USER_COOLDOWN_SECONDS": "not-a-number"},
    )
    assert s_invalid.USER_COOLDOWN_SECONDS == 5.0

    s_zero = DiscordBotSettings(
        _env_file=None,
        **{**base_env, "USER_COOLDOWN_SECONDS": "0"},
    )
    assert s_zero.USER_COOLDOWN_SECONDS == 0.0
