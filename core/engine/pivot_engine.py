"""
ONIX — Pivot Engine
===================

Turns a flat search into a depth search.

When a result contains a *new* identifier (an email, phone, domain, username
or IP that we have not searched yet), the pivot engine plans a follow-up
search for it. Those follow-up results can in turn reveal more identifiers,
so the engine walks outward from the original query up to a bounded depth.

Design goals:
  * Only pivot on confirmed data (``status == "found"``), never on the
    "click this link" leads — that keeps the graph honest and avoids noise.
  * Bounded: a maximum depth and a global cap on the number of pivot
    searches, so a single query can never explode into thousands of requests.
  * Deduplicated: every identifier (normalized) is searched at most once,
    including the original query itself.

The engine is pure planning logic with no I/O, which keeps it easy to test.
Execution lives in the search worker.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from core.intelligence.pii_regex_miner import PIIRegExMiner


# Identifier type -> the search_type the worker should dispatch for it.
_TYPE_TO_SEARCH = {
    "email": "email",
    "egyptian_phone": "phone",
    "phone": "phone",
    "ip_address": "ip",
    "username": "username",
    "domain": "domain",
}

# Hosts we never treat as a pivotable "domain" (they are platforms/engines,
# not a subject's own infrastructure) and whose paths we mine for usernames.
_PLATFORM_HOSTS = {
    "twitter.com": "Twitter",
    "x.com": "Twitter",
    "instagram.com": "Instagram",
    "facebook.com": "Facebook",
    "fb.com": "Facebook",
    "github.com": "GitHub",
    "t.me": "Telegram",
    "tiktok.com": "TikTok",
    "youtube.com": "YouTube",
    "linkedin.com": "LinkedIn",
    "reddit.com": "Reddit",
    "pinterest.com": "Pinterest",
    "snapchat.com": "Snapchat",
    "medium.com": "Medium",
}

# Generic hosts that are not a subject's infrastructure and carry no username
# in their first path segment — skip entirely for domain/username pivots.
_SKIP_HOSTS = {
    "google.com", "www.google.com", "bing.com", "duckduckgo.com",
    "html.duckduckgo.com", "mojeek.com", "yandex.com", "baidu.com",
    "wikipedia.org", "archive.org", "gravatar.com",
}

# First path segments on social hosts that are routes, not usernames.
_RESERVED_PATH = {
    "about", "home", "login", "signup", "search", "explore", "settings",
    "help", "p", "reel", "reels", "watch", "groups", "pages", "share",
    "story.php", "profile.php", "hashtag", "user", "users", "channel",
    "c", "playlist", "results", "feed", "in", "company", "posts", "status",
    "intent", "i", "messages", "notifications", "tv", "live",
}

_USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,30}$")
_URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)


@dataclass(frozen=True)
class PivotJob:
    """A planned follow-up search derived from a discovered identifier."""

    search_type: str
    query: str
    origin_type: str
    origin_value: str
    depth: int


@dataclass
class PivotEngine:
    """Plans bounded, deduplicated follow-up searches from found results."""

    origin_query: str
    max_depth: int = 2
    max_pivots: int = 12
    enabled_types: frozenset[str] = field(
        default_factory=lambda: frozenset({"email", "phone", "domain", "username", "ip"})
    )

    def __post_init__(self) -> None:
        self._miner = PIIRegExMiner()
        self._seen: set[str] = set()
        self._queued = 0
        # Never pivot back onto the original query.
        origin = self._normalize(self.origin_query)
        if origin:
            self._seen.add(origin)

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def harvest(self, result: dict, depth: int) -> list[PivotJob]:
        """Return new pivot jobs implied by a single result.

        ``depth`` is the depth of *this* result; produced jobs are at
        ``depth + 1``. Returns ``[]`` when the result is not confirmed data,
        when the depth/cap budget is exhausted, or when nothing new is found.
        """
        if not isinstance(result, dict):
            return []
        if result.get("status") != "found":
            return []
        next_depth = depth + 1
        if next_depth > self.max_depth:
            return []

        jobs: list[PivotJob] = []
        for id_type, value in self._extract(result):
            if self._queued >= self.max_pivots:
                break
            search_type = _TYPE_TO_SEARCH.get(id_type)
            if not search_type or search_type not in self.enabled_types:
                continue
            norm = self._normalize(value)
            if not norm or norm in self._seen:
                continue
            self._seen.add(norm)
            self._queued += 1
            jobs.append(
                PivotJob(
                    search_type=search_type,
                    query=value,
                    origin_type=id_type,
                    origin_value=value,
                    depth=next_depth,
                )
            )
        return jobs

    @property
    def queued(self) -> int:
        return self._queued

    @property
    def exhausted(self) -> bool:
        return self._queued >= self.max_pivots

    # ------------------------------------------------------------------ #
    # Extraction
    # ------------------------------------------------------------------ #
    def _extract(self, result: dict) -> list[tuple[str, str]]:
        """Pull (identifier_type, value) pairs out of a result dict."""
        found: list[tuple[str, str]] = []

        text = self._result_text(result)

        # Structured PII (email / egyptian_phone / ip_address) via the miner.
        for item in self._miner.mine_text(text):
            id_type = item.get("type")
            value = item.get("value")
            if id_type in _TYPE_TO_SEARCH and value:
                found.append((id_type, value))
                if id_type == "email" and "@" in value:
                    domain = value.split("@", 1)[1].lower()
                    if self._is_pivotable_domain(domain):
                        found.append(("domain", domain))

        # URLs -> usernames on social hosts + standalone domains.
        urls = list(self._result_urls(result, text))
        for url in urls:
            host, first_seg = self._url_parts(url)
            if not host:
                continue
            platform = self._platform_for(host)
            if platform and first_seg and first_seg.lower() not in _RESERVED_PATH:
                handle = first_seg.lstrip("@")
                if _USERNAME_RE.match(handle):
                    found.append(("username", handle))
            elif self._is_pivotable_domain(host):
                found.append(("domain", host))

        return found

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _result_text(result: dict) -> str:
        parts = [
            str(result.get("title", "")),
            str(result.get("description", "")),
            str(result.get("value", "")),
            str(result.get("snippet", "")),
        ]
        raw = result.get("raw_data")
        if isinstance(raw, dict):
            parts.extend(str(v) for v in raw.values())
        return " ".join(p for p in parts if p)

    @classmethod
    def _result_urls(cls, result: dict, text: str) -> set[str]:
        urls: set[str] = set()
        url = result.get("url")
        if isinstance(url, str) and url.startswith("http"):
            urls.add(url)
        urls.update(_URL_RE.findall(text))
        return urls

    @staticmethod
    def _url_parts(url: str) -> tuple[str, str]:
        try:
            parsed = urlparse(url)
        except ValueError:
            return "", ""
        host = (parsed.netloc or "").lower()
        if host.startswith("www."):
            host = host[4:]
        segments = [s for s in (parsed.path or "").split("/") if s]
        return host, (segments[0] if segments else "")

    @staticmethod
    def _platform_for(host: str) -> str:
        for known, label in _PLATFORM_HOSTS.items():
            if host == known or host.endswith("." + known):
                return label
        return ""

    @classmethod
    def _is_pivotable_domain(cls, host: str) -> bool:
        if not host or "." not in host:
            return False
        if host in _SKIP_HOSTS:
            return False
        # A platform host is mined for usernames, not pivoted as a domain.
        for known in _PLATFORM_HOSTS:
            if host == known or host.endswith("." + known):
                return False
        return True

    @staticmethod
    def _normalize(value: str) -> str:
        return (value or "").strip().lower()
