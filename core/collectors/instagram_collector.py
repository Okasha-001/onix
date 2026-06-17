"""Instagram public profile collector."""
from __future__ import annotations

import json
import re

from core.collectors.base_collector import BaseCollector


class InstagramCollector(BaseCollector):
    platform = "Instagram"

    def collect(self, target: str) -> dict:
        handle = self.normalize_handle(target)
        profile_url = handle if handle.startswith("http") else f"https://www.instagram.com/{handle}/"

        pm = self._client()
        try:
            with pm.get_client(timeout=self.timeout) as client:
                resp = client.get(profile_url, headers=pm.get_headers())
                html = resp.text if resp.status_code == 200 else ""
        except Exception as exc:
            return {"status": "error", "error": str(exc), "profile_url": profile_url}

        profile = {"username": handle, "full_name": "", "bio": "", "followers": None}
        m = re.search(r'"username"\s*:\s*"([^"]+)"', html)
        if m:
            profile["username"] = m.group(1)
        m = re.search(r'"full_name"\s*:\s*"([^"]*)"', html)
        if m:
            profile["full_name"] = m.group(1)
        m = re.search(r'"biography"\s*:\s*"([^"]*)"', html)
        if m:
            profile["bio"] = m.group(1)
        m = re.search(r'"edge_followed_by"\s*:\s*\{\s*"count"\s*:\s*(\d+)', html)
        if m:
            profile["followers"] = int(m.group(1))

        return {
            "status": "ok" if profile.get("bio") or profile.get("followers") else "partial",
            "profile_url": profile_url,
            "profile": profile,
            "summary": f"@{profile['username']} — {profile.get('followers', '?')} followers",
        }
