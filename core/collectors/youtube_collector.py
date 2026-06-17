"""YouTube public channel collector."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from core.collectors.base_collector import BaseCollector


class YouTubeCollector(BaseCollector):
    platform = "YouTube"

    def collect(self, target: str) -> dict:
        handle = target.strip()
        if not handle.startswith("http"):
            handle = f"https://www.youtube.com/@{handle.lstrip('@')}"
        profile_url = handle

        pm = self._client()
        try:
            with pm.get_client(timeout=self.timeout) as client:
                resp = client.get(profile_url, headers=pm.get_headers())
                html = resp.text if resp.status_code == 200 else ""
        except Exception as exc:
            return {"status": "error", "error": str(exc), "profile_url": profile_url}

        soup = BeautifulSoup(html, "lxml") if html else None
        title = ""
        if soup and soup.title and soup.title.string:
            title = soup.title.string.replace("- YouTube", "").strip()

        videos = []
        for vid in re.findall(r'"videoId"\s*:\s*"([a-zA-Z0-9_-]{11})"', html)[:12]:
            videos.append({
                "type": "video",
                "title": vid,
                "url": f"https://www.youtube.com/watch?v={vid}",
            })

        return {
            "status": "ok" if title else "partial",
            "profile_url": profile_url,
            "profile": {"title": title},
            "media_items": videos,
            "summary": f"YouTube channel: {title or profile_url}",
        }
