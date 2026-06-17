"""
ONIX — Keyless Web Search
=========================

Real web results from search engines that need no API key and cost nothing:

  * DuckDuckGo (HTML endpoint)
  * Mojeek (independent index)
  * Bing (HTML)
  * Wikipedia (search API, English + Arabic)

Every engine is best-effort: if one is blocked or rate-limited it returns an
empty list and the others still answer. Results are normalized to the ONIX
result dict and deduplicated by URL.

This is the fetch layer the person search uses to return *data* instead of
"click this link" placeholders.
"""
from __future__ import annotations

import logging
import random
import time
import urllib.parse

import httpx
from bs4 import BeautifulSoup

try:
    from core.config.settings import USER_AGENTS, WIKIMEDIA_USER_AGENT
except Exception:  # pragma: no cover - settings always present in app
    USER_AGENTS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ]
    WIKIMEDIA_USER_AGENT = ("ONIX-OSINT/2.0 (open-source intelligence desktop tool; "
                            "+https://github.com/onix-osint) python-httpx")

logger = logging.getLogger(__name__)

_TIMEOUT = 10


def _ua() -> dict:
    return {"User-Agent": random.choice(USER_AGENTS)}


# Wikimedia rejects generic/browser UAs (HTTP 403); use the descriptive policy UA.
_WIKIMEDIA_UA = {"User-Agent": WIKIMEDIA_USER_AGENT}


class WebSearchEngine:
    """Aggregates keyless search engines into one normalized result list."""

    def search(self, query: str, max_per_engine: int = 5) -> list[dict]:
        """Run every engine and return deduplicated web results."""
        results: list[dict] = []
        for engine in (
            self._duckduckgo,
            self._mojeek,
            self._bing,
            self._wikipedia,
        ):
            try:
                results.extend(engine(query, max_per_engine))
            except Exception as exc:  # one engine failing must not stop the rest
                logger.debug("web_search_engine_failed engine=%s error=%s", engine.__name__, exc)
        return self._dedupe(results)

    def search_site(self, query: str, site: str, platform: str, limit: int = 5) -> list[dict]:
        """Find real profile/page URLs for a name on a specific site.

        Uses a ``site:`` operator on the engines that honour it. Returns the
        actual URLs discovered, tagged as social candidates (leads).
        """
        scoped = f'site:{site} "{query}"'
        hits: list[dict] = []
        for engine in (self._duckduckgo, self._mojeek, self._bing):
            try:
                hits.extend(engine(scoped, limit))
            except Exception as exc:
                logger.debug("web_search_site_failed engine=%s error=%s", engine.__name__, exc)
        out = []
        for h in self._dedupe(hits):
            if site.split(".")[0] not in (h.get("url") or "").lower():
                continue
            out.append({
                "source": f"{platform} (web)",
                "url": h.get("url", ""),
                "title": h.get("title") or f"{platform}: possible profile for {query}",
                "description": h.get("description", ""),
                "status": "found",
                "verification": "candidate_review",
                "category": "social_candidate",
                "platform": platform,
            })
        return out[:limit]

    # ------------------------------------------------------------------ #
    # Engines
    # ------------------------------------------------------------------ #
    def _duckduckgo(self, query: str, limit: int) -> list[dict]:
        url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(query)}"
        start = time.time()
        with httpx.Client(timeout=_TIMEOUT, follow_redirects=True) as client:
            resp = client.get(url, headers=_ua())
        if resp.status_code != 200:
            return []
        elapsed = round(time.time() - start, 2)
        soup = BeautifulSoup(resp.text, "lxml")
        results = []
        for elem in soup.select(".result")[:limit]:
            link_el = elem.select_one(".result__title a, .result__a")
            snip_el = elem.select_one(".result__snippet")
            if not link_el:
                continue
            href = link_el.get("href", "")
            if "uddg=" in href:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                href = qs.get("uddg", [href])[0]
            results.append(self._mk(
                "DuckDuckGo", href, link_el.get_text(strip=True),
                snip_el.get_text(strip=True) if snip_el else "", elapsed,
            ))
        return results

    def _mojeek(self, query: str, limit: int) -> list[dict]:
        url = f"https://www.mojeek.com/search?q={urllib.parse.quote(query)}"
        with httpx.Client(timeout=_TIMEOUT, follow_redirects=True) as client:
            resp = client.get(url, headers=_ua())
        if resp.status_code != 200:
            return []
        soup = BeautifulSoup(resp.text, "lxml")
        results = []
        for elem in soup.select("ul.results-standard li, li.r")[:limit]:
            link_el = elem.select_one("a.title") or elem.select_one("h2 a")
            snip_el = elem.select_one("p.s") or elem.select_one(".s")
            if not link_el:
                continue
            results.append(self._mk(
                "Mojeek", link_el.get("href", ""), link_el.get_text(strip=True),
                snip_el.get_text(strip=True) if snip_el else "",
            ))
        return results

    def _bing(self, query: str, limit: int) -> list[dict]:
        url = f"https://www.bing.com/search?q={urllib.parse.quote(query)}&setlang=en"
        with httpx.Client(timeout=_TIMEOUT, follow_redirects=True) as client:
            resp = client.get(url, headers=_ua())
        if resp.status_code != 200:
            return []
        soup = BeautifulSoup(resp.text, "lxml")
        results = []
        for elem in soup.select("li.b_algo")[:limit]:
            link_el = elem.select_one("h2 a")
            snip_el = elem.select_one(".b_caption p") or elem.select_one("p")
            if not link_el:
                continue
            results.append(self._mk(
                "Bing", link_el.get("href", ""), link_el.get_text(strip=True),
                snip_el.get_text(strip=True) if snip_el else "",
            ))
        return results

    def _wikipedia(self, query: str, limit: int) -> list[dict]:
        results = []
        for lang in ("en", "ar"):
            try:
                api = (
                    f"https://{lang}.wikipedia.org/w/api.php?action=query&list=search"
                    f"&srsearch={urllib.parse.quote(query)}&format=json&srlimit={limit}"
                )
                with httpx.Client(timeout=_TIMEOUT) as client:
                    resp = client.get(api, headers=_WIKIMEDIA_UA)
                if resp.status_code != 200:
                    continue
                for item in resp.json().get("query", {}).get("search", [])[:limit]:
                    title = item.get("title", "")
                    snippet = BeautifulSoup(item.get("snippet", ""), "lxml").get_text(strip=True)
                    page = urllib.parse.quote(title.replace(" ", "_"))
                    results.append(self._mk(
                        f"Wikipedia ({lang})",
                        f"https://{lang}.wikipedia.org/wiki/{page}",
                        title, snippet,
                    ))
            except Exception as exc:
                logger.debug("wikipedia_failed lang=%s error=%s", lang, exc)
        return results

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _mk(source: str, url: str, title: str, description: str, elapsed=None) -> dict:
        return {
            "source": source,
            "url": url,
            "title": title or url,
            "description": description,
            "status": "found",
            "verification": "discovery_search",
            "category": "web_result",
            "response_time": f"{elapsed}s" if elapsed is not None else "N/A",
        }

    @staticmethod
    def _dedupe(results: list[dict]) -> list[dict]:
        seen: set[str] = set()
        out = []
        for r in results:
            url = (r.get("url") or "").strip().lower().rstrip("/")
            key = url or (r.get("source", "") + r.get("title", "")).lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(r)
        return out
