"""Polite collection helpers for public, keyless ONIX collectors.

This package intentionally focuses on rate limits, retries, and transparent
headers. It does not try to bypass login walls, CAPTCHAs, or platform access
controls; callers must return an honest gated/not_found result instead.
"""
from __future__ import annotations

from core.opsec.behavior import (
    FallbackChain,
    FallbackTier,
    HumanPacer,
    SessionPool,
    human_delay,
)
from core.opsec.identity import IdentityRotator
from core.opsec.throttler import IntelligentThrottler

__all__ = [
    "IdentityRotator", "IntelligentThrottler",
    "HumanPacer", "SessionPool", "FallbackChain", "FallbackTier", "human_delay",
]
