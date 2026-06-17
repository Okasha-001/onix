"""Facebook public page/profile collector."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from core.collectors.base_collector import BaseCollector


class FacebookCollector(BaseCollector):
    platform = "Facebook"

    def collect(self, target: str) -> dict:
        slug = self.normalize_handle(target)
        if slug.startswith("http"):
            profile_url = slug
            m = re.search(r"facebook\.com/([^/?\s]+)", slug, re.I)
            slug = m.group(1) if m else slug
        else:
            profile_url = f"https://www.facebook.com/{slug}"

        pm = self._client()
        try:
            with pm.get_client(timeout=self.timeout) as client:
                resp = client.get(profile_url, headers=pm.get_headers())
                html = resp.text if resp.status_code == 200 else ""
        except Exception as exc:
            return {"status": "error", "error": str(exc), "profile_url": profile_url}

        soup = BeautifulSoup(html, "lxml") if html else None
        title = soup.title.string.strip() if soup and soup.title and soup.title.string else slug
        og_desc = ""
        if soup:
            meta = soup.find("meta", property="og:description")
            if meta:
                og_desc = meta.get("content", "")

        posts = []
        for match in re.findall(r'"(?:message|text)"\s*:\s*"([^"]{10,200})"', html)[:10]:
            posts.append({"type": "post_snippet", "title": match[:200], "url": profile_url})

        return {
            "status": "ok" if html else "partial",
            "profile_url": profile_url,
            "profile": {"slug": slug, "title": title, "og_description": og_desc},
            "media_items": posts,
            "summary": f"Facebook {slug}: {title[:80]}",
        }
