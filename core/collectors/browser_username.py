"""
ONIX — Browser-based username existence checker (optional, opt-in)
=================================================================

Some platforms (TikTok, Instagram, Twitch, X, …) are JavaScript single-page
apps: they serve byte-identical HTML for any handle and resolve the profile
client-side, so keyless HTTP existence checks (see ``_USERNAME_SITES`` in the
aggregator) cannot tell a real handle from a missing one. This module renders
the page with a headless Chromium (Playwright) and inspects the *rendered*
result — unlocking those platforms.

Design (follows ONIX rules):
  * OPTIONAL — degrades to empty when Playwright or its browser isn't installed,
    exactly like holehe/ignorant.
        pip install playwright && python -m playwright install chromium
  * OPT-IN — the aggregator only runs it when ONIX_BROWSER_SWEEP is enabled,
    because rendering a dozen pages takes seconds; the normal search stays fast.
  * REAL DATA — it loads the actual public profile pages; hits are "candidate"
    leads (verification=candidate_review), never asserted as confirmed.
  * BOUNDED — all pages render concurrently under one browser with per-page and
    overall timeouts, so it can't hang a search.

Detection rule per site (``detect`` tuple), evaluated on the rendered page:
  ("text_absent", marker)  -> exists if marker is NOT in the body text/title
  ("url_absent",  marker)  -> exists if the final URL does NOT contain marker
Each marker below was verified live (real handle vs. random handle).
"""
from __future__ import annotations

import asyncio
import logging
import os

logger = logging.getLogger(__name__)

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

# Verified live (real handle vs. random handle, rendered). (kind, marker).
_BROWSER_SITES: list[dict] = [
    {"name": "TikTok", "url": "https://www.tiktok.com/@{u}",
     "detect": ("text_absent", "couldn't find this account")},
    {"name": "Twitch", "url": "https://www.twitch.tv/{u}",
     "detect": ("text_absent", "content is unavailable")},
    {"name": "Facebook", "url": "https://www.facebook.com/{u}",
     "detect": ("text_absent", "isn't available")},
    # NOTE: Instagram and X were dropped — their bot/login walls render a page
    # without the not-found marker for *missing* handles too, causing false
    # positives. Reliable headless detection of those needs an authenticated
    # session (out of scope for keyless).
    {"name": "GameJolt", "url": "https://gamejolt.com/@{u}",
     "detect": ("text_absent", "page not found")},
]


def _module_available() -> bool:
    try:
        import importlib.util
        return importlib.util.find_spec("playwright") is not None
    except Exception:
        return False


class BrowserUsernameChecker:
    """Headless-browser username existence sweep over JS-SPA platforms."""

    _avail: bool | None = None

    def __init__(self, sites: list[dict] | None = None,
                 page_timeout_ms: int = 9000, total_timeout_s: float = 14.0):
        self.sites = sites if sites is not None else _BROWSER_SITES
        self.page_timeout_ms = page_timeout_ms
        self.total_timeout_s = total_timeout_s

    @classmethod
    def available(cls) -> bool:
        """True only if Playwright AND a usable Chromium are installed (cached)."""
        if cls._avail is not None:
            return cls._avail
        ok = False
        if _module_available():
            try:
                from playwright.sync_api import sync_playwright
                with sync_playwright() as p:
                    path = p.chromium.executable_path
                    ok = bool(path) and os.path.exists(path)
            except Exception:
                ok = False
        cls._avail = ok
        return ok

    @staticmethod
    def _decide(detect, u: str, text: str, title: str, final_url: str) -> bool:
        kind, marker = detect
        marker = marker.lower()
        if kind == "text_absent":
            return marker not in text and marker not in title
        if kind == "url_absent":
            return marker not in final_url
        if kind == "text_present_user":
            return (u in title) or (("@" + u) in text)
        return False

    async def _check_all(self, u: str) -> list[dict]:
        from playwright.async_api import async_playwright
        out: list[dict] = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            ctx = await browser.new_context(user_agent=_UA, locale="en-US")

            async def _one(site: dict):
                page = await ctx.new_page()
                try:
                    await page.goto(site["url"].format(u=u),
                                    wait_until="domcontentloaded", timeout=self.page_timeout_ms)
                    await page.wait_for_timeout(2600)  # let client-side JS fully resolve
                    final = (page.url or "").lower()
                    try:
                        text = (await page.inner_text("body"))[:20000].lower()
                    except Exception:
                        text = (await page.content() or "").lower()
                    title = ((await page.title()) or "").lower()
                    if self._decide(site["detect"], u.lower(), text, title, final):
                        return {
                            "source": site["name"],
                            "url": site["url"].format(u=u),
                            "title": f"{site['name']}: profile for '{u}'",
                            "description": (f"A public {site['name']} profile rendered for this "
                                            "username (headless-browser candidate — verify)."),
                            "status": "found", "verification": "candidate_review",
                            "category": "social_candidate",
                            "raw_data": {"site": site["name"], "username": u, "detection": "browser"},
                        }
                except Exception as exc:
                    logger.debug("browser_site_failed site=%s error=%s", site.get("name"), exc)
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass
                return None

            results = await asyncio.gather(*[_one(s) for s in self.sites], return_exceptions=True)
            try:
                await browser.close()
            except Exception:
                pass
        return [r for r in results if isinstance(r, dict)]

    def check(self, username: str) -> list[dict]:
        """Render every SPA site concurrently and return candidate hits.
        Safe + bounded: returns [] if unavailable or on any failure/timeout."""
        u = (username or "").strip().lstrip("@")
        if not u or not self.available():
            return []
        try:
            return asyncio.run(asyncio.wait_for(self._check_all(u), timeout=self.total_timeout_s))
        except Exception as exc:
            logger.debug("browser_check_failed error=%s", exc)
            return []
