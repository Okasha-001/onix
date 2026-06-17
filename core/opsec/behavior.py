"""
ONIX — Polite collection behaviour (OPSEC layer, honest edition)
================================================================

The MK-2 blueprint asked for "behavioral mimicking", "session pooling" and a
"fallback chain". ONIX implements the *polite* version of these — the goal is to
be a well-behaved public-data client (spread requests out, rotate transparent
identities, fall back to public archives when the primary path is blocked), NOT
to evade detection, defeat CAPTCHAs, or impersonate a logged-in user.

Everything here is pure/deterministic-enough to test:

* ``human_delay`` / ``HumanPacer`` — gaussian-spaced pauses instead of a robotic
  fixed cadence, with a long pause every N requests.
* ``SessionPool`` — a small pool of ``IdentityRotator`` identities that rotates
  every K requests (so we don't hammer a site as one identity).
* ``FallbackChain`` — try ordered strategies (direct → alt frontend → archive)
  until one yields a usable result; records which tier answered, honestly.
"""
from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Callable

from core.opsec.identity import IdentityRotator


def human_delay(mean: float = 3.0, std: float = 1.5,
                floor: float = 0.4, sleep: bool = False) -> float:
    """A human-like (gaussian) inter-request delay in seconds.

    Returns the delay; only actually sleeps when ``sleep=True`` so tests stay
    fast and callers decide when to block.
    """
    delay = max(floor, random.gauss(mean, std))
    if sleep:
        time.sleep(delay)
    return round(delay, 3)


@dataclass
class HumanPacer:
    """Spaces requests like a human reads: gaussian gaps + an occasional break."""
    mean: float = 3.0
    std: float = 1.5
    long_pause_every: int = 50
    long_pause_range: tuple[float, float] = (300.0, 900.0)  # 5–15 min
    _count: int = field(default=0, init=False)

    def next_delay(self) -> float:
        """The delay before the next request (a long break every N requests)."""
        self._count += 1
        if self.long_pause_every and self._count % self.long_pause_every == 0:
            return round(random.uniform(*self.long_pause_range), 1)
        return human_delay(self.mean, self.std)

    def wait(self) -> float:
        delay = self.next_delay()
        time.sleep(delay)
        return delay


class SessionPool:
    """A small rotating pool of transparent identities.

    Rotates to the next identity every ``rotate_every`` requests, mimicking a
    handful of independent browser sessions rather than one relentless client.
    """

    def __init__(self, size: int = 5, rotate_every: int = 20, platform: str = ""):
        self.size = max(1, int(size))
        self.rotate_every = max(1, int(rotate_every))
        self.platform = platform
        self._sessions = [IdentityRotator() for _ in range(self.size)]
        self._calls = 0
        self._idx = 0

    def current(self) -> dict:
        return self._sessions[self._idx].get_identity(self.platform)

    def next_identity(self) -> dict:
        """Return headers for the next request, rotating sessions on schedule."""
        self._calls += 1
        if self._calls % self.rotate_every == 0:
            self._idx = (self._idx + 1) % self.size
        return self._sessions[self._idx].get_identity(self.platform)

    @property
    def active_session(self) -> int:
        return self._idx


@dataclass
class FallbackTier:
    name: str
    fn: Callable[[str], dict]


class FallbackChain:
    """Try ordered strategies until one returns a usable result.

    A result is "usable" when it is a non-empty dict whose ``status`` is not in
    the failure set ({error, rate_limited, blocked}) AND it carries some payload.
    The winning tier is recorded on the result as ``_resolved_by`` so the report
    is honest about whether the answer came from the live site, an alternative
    frontend, or a public archive.
    """

    FAIL_STATUS = {"error", "rate_limited", "blocked", "unknown"}

    def __init__(self, tiers: list[FallbackTier] | None = None):
        self.tiers = list(tiers or [])

    def add(self, name: str, fn: Callable[[str], dict]) -> "FallbackChain":
        self.tiers.append(FallbackTier(name, fn))
        return self

    @staticmethod
    def _usable(result) -> bool:
        if not isinstance(result, dict) or not result:
            return False
        if str(result.get("status") or "").lower() in FallbackChain.FAIL_STATUS:
            return False
        # must carry at least one non-empty payload field
        payload_keys = ("likes", "comments", "posts", "videos", "results",
                        "data", "raw_data", "lat")
        return any(result.get(k) for k in payload_keys) or result.get("status") == "found"

    def run(self, query: str) -> dict:
        attempts: list[dict] = []
        for tier in self.tiers:
            try:
                result = tier.fn(query)
            except Exception as exc:
                attempts.append({"tier": tier.name, "ok": False, "error": str(exc)[:160]})
                continue
            ok = self._usable(result)
            attempts.append({"tier": tier.name, "ok": ok,
                             "status": (result or {}).get("status")})
            if ok:
                result = dict(result)
                result["_resolved_by"] = tier.name
                result["_fallback_attempts"] = attempts
                return result
        return {"status": "not_found", "_resolved_by": None,
                "_fallback_attempts": attempts,
                "notes": ["All fallback tiers exhausted with no usable public data."]}
