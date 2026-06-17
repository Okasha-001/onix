"""Transparent HTTP identity headers used by public collectors."""
from __future__ import annotations

from itertools import cycle

try:
    from core.security.proxy_manager import USER_AGENTS
except Exception:  # pragma: no cover - import fallback
    USER_AGENTS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    ]


class IdentityRotator:
    """Small deterministic header pool.

    The name is kept for compatibility with the MK-2 blueprint, but the
    behaviour is deliberately modest: rotate common browser user agents, keep
    DNT enabled, and never forge cookies or authentication.
    """

    def __init__(self, user_agents: list[str] | None = None):
        uas = [ua for ua in (user_agents or USER_AGENTS) if ua]
        self._uas = cycle(uas or USER_AGENTS)

    def get_identity(self, platform: str = "") -> dict[str, str]:
        language = "en-US,en;q=0.8,ar;q=0.6" if platform.lower() in {
            "facebook", "instagram", "tiktok", "twitter", "x"
        } else "en-US,en;q=0.8"
        return {
            "User-Agent": next(self._uas),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": language,
            "DNT": "1",
            "Connection": "keep-alive",
        }
