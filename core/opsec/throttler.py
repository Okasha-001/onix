"""Rate limiting and retry backoff for public collectors."""
from __future__ import annotations

import asyncio
import random
import time
from collections import deque
from dataclasses import dataclass


_LIMITS = {
    "facebook": {"rpm": 5, "burst": 4, "cooldown": 60},
    "instagram": {"rpm": 8, "burst": 5, "cooldown": 45},
    "tiktok": {"rpm": 6, "burst": 4, "cooldown": 60},
    "twitter": {"rpm": 8, "burst": 5, "cooldown": 45},
    "x": {"rpm": 8, "burst": 5, "cooldown": 45},
    "default": {"rpm": 20, "burst": 8, "cooldown": 20},
}


@dataclass(frozen=True)
class ThrottleState:
    platform: str
    rpm: int
    burst: int
    cooldown: int
    recent_429: int
    queued: int


class IntelligentThrottler:
    """Conservative per-instance throttle.

    It is intentionally polite rather than evasive: when a site says slow down
    (HTTP 429), ONIX cools off. No CAPTCHA bypass, no stealth automation.
    """

    def __init__(self, platform: str = "default", jitter: tuple[float, float] = (0.05, 0.25)):
        limits = _LIMITS.get((platform or "default").lower(), _LIMITS["default"])
        self.platform = (platform or "default").lower()
        self.rpm = int(limits["rpm"])
        self.burst = int(limits["burst"])
        self.cooldown = int(limits["cooldown"])
        self.jitter = jitter
        self._timestamps: deque[float] = deque()
        self.recent_429_count = 0

    def state(self) -> ThrottleState:
        self._prune(time.monotonic())
        return ThrottleState(
            platform=self.platform,
            rpm=self.rpm,
            burst=self.burst,
            cooldown=self.cooldown,
            recent_429=self.recent_429_count,
            queued=len(self._timestamps),
        )

    def wait(self) -> None:
        delay = self.delay_needed()
        if delay > 0:
            time.sleep(delay)
        self._timestamps.append(time.monotonic())

    async def async_wait(self) -> None:
        delay = self.delay_needed()
        if delay > 0:
            await asyncio.sleep(delay)
        self._timestamps.append(time.monotonic())

    def delay_needed(self) -> float:
        now = time.monotonic()
        self._prune(now)
        delay = random.uniform(*self.jitter)
        if self.recent_429_count >= 3:
            delay += min(self.cooldown * (2 ** (self.recent_429_count - 3)), self.cooldown * 4)
        if len(self._timestamps) >= self.burst:
            delay += max(0.0, 60.0 - (now - self._timestamps[0]))
        return delay

    def record_response(self, status_code: int | None) -> None:
        if status_code == 429:
            self.recent_429_count += 1
        elif status_code and 200 <= int(status_code) < 400:
            self.recent_429_count = max(0, self.recent_429_count - 1)

    def backoff(self) -> None:
        self.recent_429_count += 1
        time.sleep(min(self.cooldown * self.recent_429_count, self.cooldown * 4))

    async def async_backoff(self) -> None:
        self.recent_429_count += 1
        await asyncio.sleep(min(self.cooldown * self.recent_429_count, self.cooldown * 4))

    def _prune(self, now: float) -> None:
        while self._timestamps and now - self._timestamps[0] > 60.0:
            self._timestamps.popleft()
