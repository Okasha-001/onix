"""Wayback Machine — historical snapshots of a domain/URL. Free, no API key."""
from __future__ import annotations

from core.integrations.base import Integration


class WaybackTool(Integration):
    name = "Wayback Machine"
    pip_name = "waybackpy"
    module_name = "waybackpy"
    categories = {"domain", "url"}

    def run(self, query: str) -> list[dict]:
        import waybackpy

        url = query.strip()
        if not url:
            return []
        if not url.startswith("http"):
            url = "http://" + url
        ua = "ONIX-OSINT/2.0"
        results = []
        try:
            cdx = waybackpy.WaybackMachineCDXServerAPI(url, ua)
            try:
                oldest = cdx.oldest()
                results.append(self._result(
                    f"First archived: {getattr(oldest, 'timestamp', '?')}",
                    url=getattr(oldest, "archive_url", ""),
                    description=f"Earliest Wayback snapshot of {url}",
                    verification="wayback", confidence=70))
            except Exception:
                pass
            try:
                newest = cdx.newest()
                results.append(self._result(
                    f"Last archived: {getattr(newest, 'timestamp', '?')}",
                    url=getattr(newest, "archive_url", ""),
                    description=f"Most recent Wayback snapshot of {url}",
                    verification="wayback", confidence=70))
            except Exception:
                pass
        except Exception:
            return []
        if not results:
            results.append(self._result(f"No Wayback snapshots for {url}", status="not_found", confidence=0))
        return results
