"""Maigret — username presence across thousands of sites. Free, no API key.

This is the heavy hitter for username/person discovery. The full Maigret site
database is huge, so we cap the number of sites checked (most-popular first) and
enforce an overall timeout to keep the desktop responsive. Raise ONIX_MAIGRET_SITES
to scan deeper.
"""
from __future__ import annotations

import logging
import os

from core.integrations.base import Integration

logger = logging.getLogger(__name__)

_DEFAULT_SITES = int(os.environ.get("ONIX_MAIGRET_SITES", "350"))
_TIMEOUT = int(os.environ.get("ONIX_MAIGRET_TIMEOUT", "45"))


class MaigretTool(Integration):
    name = "Maigret"
    pip_name = "maigret"
    module_name = "maigret"
    categories = {"username", "person"}

    def run(self, query: str) -> list[dict]:
        import asyncio
        import maigret
        from maigret.sites import MaigretDatabase

        username = query.strip().lstrip("@")
        if not username or " " in username:
            # Person names with spaces aren't valid usernames; skip cleanly.
            return []

        db = MaigretDatabase().load_from_path(maigret.__path__[0] + "/resources/data.json")
        # Most popular sites first, capped for speed.
        sites = db.ranked_sites_dict(top=_DEFAULT_SITES)

        async def _run():
            return await maigret.search(
                username=username,
                site_dict=sites,
                logger=logger,
                timeout=6,
                max_connections=50,
                no_progressbar=True,
                id_type="username",
            )

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            data = loop.run_until_complete(asyncio.wait_for(_run(), timeout=_TIMEOUT))
        except asyncio.TimeoutError:
            data = {}
        finally:
            loop.close()

        results = []
        for site_name, info in (data or {}).items():
            status = info.get("status")
            claimed = bool(status and getattr(status, "is_found", lambda: False)())
            if not claimed:
                continue
            url = info.get("url_user") or ""
            results.append(self._result(
                f"{username} on {site_name}",
                url=url,
                description=f"Public profile found on {site_name}",
                verification="maigret_verified", confidence=85,
                extra={"platform": site_name},
            ))
        if not results:
            results.append(self._result(
                f"No profiles found for '{username}' (scanned {len(sites)} sites)",
                status="not_found", confidence=0))
        return results
