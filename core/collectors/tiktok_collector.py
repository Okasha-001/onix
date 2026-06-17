"""TikTok public profile collector."""
from __future__ import annotations

import json
import re

from core.collectors.base_collector import BaseCollector


class TikTokCollector(BaseCollector):
    platform = "TikTok"

    def collect(self, target: str) -> dict:
        handle = self.normalize_handle(target)
        if "http" in handle.lower():
            profile_url = handle if handle.startswith("http") else f"https://www.tiktok.com/@{handle}"
            m = re.search(r"@([^/?\s]+)", profile_url)
            handle = m.group(1) if m else handle
        else:
            profile_url = f"https://www.tiktok.com/@{handle}"

        pm = self._client()
        html = ""
        try:
            with pm.get_client(timeout=self.timeout) as client:
                resp = client.get(profile_url, headers=pm.get_headers())
                if resp.status_code == 200:
                    html = resp.text
        except Exception as exc:
            return {"status": "error", "error": str(exc), "profile_url": profile_url}

        profile = self._parse_profile(html, handle)
        discovery = []
        try:
            from core.engine.platform_discovery import PlatformDiscoveryEngine
            discovery = PlatformDiscoveryEngine(
                proxy_manager=pm, timeout=self.timeout
            ).discover(handle, platforms=("TikTok",), max_per_platform=6)
        except Exception:
            pass

        return {
            "status": "ok" if profile.get("unique_id") else "partial",
            "profile_url": profile_url,
            "profile": profile,
            "discovery_candidates": discovery,
            "media_items": profile.get("video_hints", []),
            "summary": (
                f"@{profile.get('unique_id', handle)} — "
                f"{profile.get('follower_count', '?')} followers"
            ),
        }

    def _parse_profile(self, html: str, handle: str) -> dict:
        out = {"unique_id": handle, "nickname": "", "bio": "", "follower_count": None, "video_hints": []}
        for pattern in (
            r'<script[^>]*id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>',
            r'<script[^>]*id="SIGI_STATE"[^>]*>(.*?)</script>',
        ):
            m = re.search(pattern, html, re.DOTALL | re.I)
            if not m:
                continue
            try:
                blob = json.loads(m.group(1))
                self._walk(blob, out)
            except json.JSONDecodeError:
                pass
        if not out.get("nickname"):
            m = re.search(r'"nickname"\s*:\s*"([^"]+)"', html)
            if m:
                out["nickname"] = m.group(1)
        if out.get("follower_count") is None:
            m = re.search(r'"followerCount"\s*:\s*(\d+)', html)
            if m:
                out["follower_count"] = int(m.group(1))
        return out

    def _walk(self, node, out: dict):
        if isinstance(node, dict):
            if node.get("uniqueId") and not out.get("unique_id_set"):
                out["unique_id"] = node.get("uniqueId")
                out["unique_id_set"] = True
            if node.get("nickname"):
                out["nickname"] = node.get("nickname")
            if node.get("signature"):
                out["bio"] = node.get("signature")
            if node.get("followerCount") is not None:
                out["follower_count"] = node.get("followerCount")
            desc = node.get("desc") or node.get("title")
            if desc and len(out["video_hints"]) < 15:
                out["video_hints"].append({
                    "type": "video_caption_hint",
                    "title": str(desc)[:120],
                    "url": "",
                })
            for v in node.values():
                self._walk(v, out)
        elif isinstance(node, list):
            for item in node:
                self._walk(item, out)
