"""
Public platform user-discovery (review-first).

Fetches platform search result pages and extracts multiple account candidates
so investigators can pin the correct profile in Nota instead of assuming one URL.
"""
from __future__ import annotations

import json
import re
import urllib.parse
from typing import Callable, Optional

from bs4 import BeautifulSoup


class PlatformDiscoveryEngine:
    """Discover multiple social accounts from public search pages."""

    PLATFORMS = ("TikTok", "Instagram", "Facebook")

    def __init__(self, proxy_manager=None, timeout: int = 8):
        self.proxy_manager = proxy_manager
        self.timeout = min(int(timeout or 8), 10)

    def discover(
        self,
        query: str,
        platforms: Optional[tuple[str, ...]] = None,
        max_per_platform: int = 8,
        egypt_first: bool = True,
    ) -> list[dict]:
        clean = (query or "").strip()
        if not clean:
            return []

        targets = list(platforms or self.PLATFORMS)
        if egypt_first:
            # Egypt-relevant discovery order: TikTok, Facebook, Instagram first globally+EG
            order = ["TikTok", "Facebook", "Instagram", "YouTube", "LinkedIn"]
            targets = [p for p in order if p in targets] + [p for p in targets if p not in order]
        results: list[dict] = []
        for platform in targets:
            if platform == "TikTok":
                results.extend(self._discover_tiktok(clean, max_per_platform))
            elif platform == "Instagram":
                results.extend(self._discover_instagram(clean, max_per_platform))
            elif platform == "Facebook":
                results.extend(self._discover_facebook(clean, max_per_platform))
        return results

    def discover_with_callback(
        self,
        query: str,
        emit: Callable[[dict], None],
        platforms: Optional[tuple[str, ...]] = None,
        max_per_platform: int = 8,
        progress: Callable[[int, int], None] | None = None,
    ) -> None:
        targets = list(platforms or self.PLATFORMS)
        total = len(targets)
        for idx, platform in enumerate(targets, start=1):
            if progress:
                progress(idx, total)
            if platform == "TikTok":
                cards = self._discover_tiktok(query, max_per_platform)
            elif platform == "Instagram":
                cards = self._discover_instagram(query, max_per_platform)
            elif platform == "Facebook":
                cards = self._discover_facebook(query, max_per_platform)
            else:
                cards = []
            for card in cards:
                emit(card)

    # ── TikTok ───────────────────────────────────────────────────

    def _discover_tiktok(self, query: str, limit: int) -> list[dict]:
        encoded = urllib.parse.quote_plus(query)
        search_url = f"https://www.tiktok.com/search/user?q={encoded}"
        html = self._fetch(search_url)
        if not html:
            return [self._search_fallback("TikTok", query, search_url)]

        users = self._parse_tiktok_users(html, limit)
        if not users:
            return [self._search_fallback("TikTok", query, search_url)]

        cards = []
        for user in users[:limit]:
            handle = user.get("unique_id") or user.get("username") or ""
            if not handle:
                continue
            profile_url = f"https://www.tiktok.com/@{handle}"
            cards.append({
                "source": "TikTok",
                "status": "candidate",
                "verification": "discovery_search",
                "category": "social_discovery",
                "title": f"TikTok: @{handle}",
                "description": self._tiktok_description(user),
                "url": profile_url,
                "confidence": 55,
                "raw_data": {
                    "query": query,
                    "platform": "TikTok",
                    "username": handle,
                    "nickname": user.get("nickname", ""),
                    "followers": user.get("follower_count"),
                    "verified": user.get("verified", False),
                    "search_url": search_url,
                    "discovery_method": "tiktok_search_user",
                    "review_required": True,
                },
            })
        return cards or [self._search_fallback("TikTok", query, search_url)]

    @staticmethod
    def _tiktok_description(user: dict) -> str:
        parts = []
        nick = user.get("nickname")
        if nick:
            parts.append(nick)
        followers = user.get("follower_count")
        if followers is not None:
            parts.append(f"{followers:,} followers")
        if user.get("verified"):
            parts.append("verified")
        return " · ".join(parts) or "Discovered from TikTok user search — pin to confirm."

    def _parse_tiktok_users(self, html: str, limit: int) -> list[dict]:
        users: list[dict] = []

        # Embedded hydration JSON (primary)
        for pattern in (
            r'<script[^>]*id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>',
            r'<script[^>]*id="SIGI_STATE"[^>]*>(.*?)</script>',
        ):
            match = re.search(pattern, html, re.DOTALL | re.IGNORECASE)
            if match:
                try:
                    blob = json.loads(match.group(1))
                    users.extend(self._walk_tiktok_json(blob, limit))
                except json.JSONDecodeError:
                    pass
            if users:
                break

        # Regex fallback for uniqueId in page source
        if not users:
            seen = set()
            for handle in re.findall(r'"uniqueId"\s*:\s*"([^"]+)"', html):
                key = handle.lower()
                if key in seen:
                    continue
                seen.add(key)
                users.append({"unique_id": handle})
                if len(users) >= limit:
                    break

        # De-duplicate by handle
        deduped: list[dict] = []
        seen_handles: set[str] = set()
        for user in users:
            handle = (user.get("unique_id") or user.get("username") or "").lower()
            if not handle or handle in seen_handles:
                continue
            seen_handles.add(handle)
            deduped.append(user)
        return deduped[:limit]

    def _walk_tiktok_json(self, node, limit: int) -> list[dict]:
        found: list[dict] = []

        def walk(obj):
            if len(found) >= limit:
                return
            if isinstance(obj, dict):
                if "uniqueId" in obj and ("nickname" in obj or "followerCount" in obj):
                    found.append({
                        "unique_id": obj.get("uniqueId"),
                        "nickname": obj.get("nickname", ""),
                        "follower_count": obj.get("followerCount"),
                        "verified": obj.get("verified", False),
                    })
                for value in obj.values():
                    walk(value)
            elif isinstance(obj, list):
                for item in obj:
                    walk(item)

        walk(node)
        return found

    # ── Instagram (search page link + handle hints) ──────────────

    def _discover_instagram(self, query: str, limit: int) -> list[dict]:
        encoded = urllib.parse.quote_plus(query)
        search_url = f"https://www.instagram.com/explore/search/keyword/?q={encoded}"
        html = self._fetch(search_url)
        handles: list[str] = []
        if html:
            for handle in re.findall(r'"username"\s*:\s*"([^"]+)"', html):
                if handle.lower() not in {h.lower() for h in handles}:
                    handles.append(handle)
                if len(handles) >= limit:
                    break

        if not handles:
            return [self._search_fallback("Instagram", query, search_url)]

        cards = []
        for handle in handles[:limit]:
            cards.append({
                "source": "Instagram",
                "status": "candidate",
                "verification": "discovery_search",
                "category": "social_discovery",
                "title": f"Instagram: @{handle}",
                "description": "Discovered from Instagram keyword search — pin to confirm.",
                "url": f"https://www.instagram.com/{handle}/",
                "confidence": 50,
                "raw_data": {
                    "query": query,
                    "platform": "Instagram",
                    "username": handle,
                    "search_url": search_url,
                    "discovery_method": "instagram_search_keyword",
                    "review_required": True,
                },
            })
        return cards

    # ── Facebook (search people page) ───────────────────────────

    def _discover_facebook(self, query: str, limit: int) -> list[dict]:
        encoded = urllib.parse.quote_plus(query)
        search_url = f"https://www.facebook.com/search/people/?q={encoded}"
        html = self._fetch(search_url)
        profiles: list[str] = []
        if html:
            for match in re.findall(r'href="(/[^"?]+)"[^>]*role="link"', html):
                if match.startswith("/") and "search" not in match and len(match) > 2:
                    slug = match.strip("/").split("/")[0]
                    if slug and slug not in profiles:
                        profiles.append(slug)
                if len(profiles) >= limit:
                    break

        if not profiles:
            return [self._search_fallback("Facebook", query, search_url)]

        cards = []
        for slug in profiles[:limit]:
            cards.append({
                "source": "Facebook",
                "status": "candidate",
                "verification": "discovery_search",
                "category": "social_discovery",
                "title": f"Facebook: {slug}",
                "description": "Discovered from Facebook people search — pin to confirm.",
                "url": f"https://www.facebook.com/{slug}",
                "confidence": 45,
                "raw_data": {
                    "query": query,
                    "platform": "Facebook",
                    "username": slug,
                    "search_url": search_url,
                    "discovery_method": "facebook_search_people",
                    "review_required": True,
                },
            })
        return cards

    # ── Shared helpers ───────────────────────────────────────────

    def _search_fallback(self, platform: str, query: str, search_url: str) -> dict:
        return {
            "source": platform,
            "status": "candidate",
            "verification": "discovery_search",
            "category": "social_discovery",
            "title": f"{platform} search: {query}",
            "description": (
                "Automated parsing returned no profiles. Open the platform search page "
                "and pin the correct account manually."
            ),
            "url": search_url,
            "confidence": 30,
            "raw_data": {
                "query": query,
                "platform": platform,
                "search_url": search_url,
                "discovery_method": "manual_review_required",
                "review_required": True,
            },
        }

    def _fetch(self, url: str) -> str:
        try:
            if self.proxy_manager:
                with self.proxy_manager.get_client(timeout=self.timeout) as client:
                    resp = client.get(url, headers=self.proxy_manager.get_headers())
                    if resp.status_code == 200:
                        return resp.text
            else:
                from core.security.opsec_guard import OpSecGuard
                guard = OpSecGuard()
                with guard.guarded_client(timeout=self.timeout) as client:
                    resp = client.get(url, headers=guard.get_headers())
                    if resp.status_code == 200:
                        return resp.text
        except Exception as exc:
            print(f"[PlatformDiscovery] fetch failed for {url}: {exc}")
        return ""
