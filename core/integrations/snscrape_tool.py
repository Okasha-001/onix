"""snscrape — keyless social media scraping (mentions/posts). Free.

Used to surface recent public posts/mentions for a name or handle. Network
sources change often, so each backend is tried independently and failures are
swallowed — we return whatever we could collect.
"""
from __future__ import annotations

from core.integrations.base import Integration

_MAX_ITEMS = 8


class SnscrapeTool(Integration):
    name = "snscrape (social mentions)"
    pip_name = "snscrape"
    module_name = "snscrape"
    categories = {"person", "username", "keyword"}

    def run(self, query: str) -> list[dict]:
        q = query.strip()
        if not q:
            return []
        results = []
        results += self._reddit(q)
        results += self._mastodon(q)
        if not results:
            results.append(self._result(
                f"No recent public posts found for '{q}'", status="not_found", confidence=0))
        return results

    def _reddit(self, q: str) -> list[dict]:
        try:
            import snscrape.modules.reddit as snreddit
            out = []
            for i, item in enumerate(snreddit.RedditSearchScraper(q).get_items()):
                if i >= _MAX_ITEMS:
                    break
                url = getattr(item, "url", "") or ""
                body = (getattr(item, "title", None) or getattr(item, "body", "") or "")[:120]
                out.append(self._result(
                    f"Reddit: {body or url}", url=url,
                    description="Public Reddit post/comment mention",
                    verification="snscrape_reddit", confidence=55))
            return out
        except Exception:
            return []

    def _mastodon(self, q: str) -> list[dict]:
        try:
            import snscrape.modules.mastodon as snmast
            out = []
            for i, item in enumerate(snmast.MastodonProfileScraper(q.lstrip("@")).get_items()):
                if i >= _MAX_ITEMS:
                    break
                out.append(self._result(
                    f"Mastodon: {getattr(item, 'content', '')[:120]}",
                    url=getattr(item, "url", ""),
                    description="Public Mastodon post", verification="snscrape_mastodon",
                    confidence=55))
            return out
        except Exception:
            return []
