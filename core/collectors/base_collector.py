"""
Base platform collector — HTTP gather + case lake persistence.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Optional

from core.case.case_data_lake import CaseDataLake


class BaseCollector(ABC):
    platform: str = "Unknown"

    def __init__(self, case_id: int = 1, timeout: int = 15):
        self.case_id = case_id
        self.timeout = timeout
        self.lake = CaseDataLake(case_id)
        self._proxy_manager = None

    def _client(self):
        from core.security.proxy_manager import ProxyManager
        if self._proxy_manager is None:
            self._proxy_manager = ProxyManager()
        return self._proxy_manager

    @abstractmethod
    def collect(self, target: str) -> dict:
        """Return structured collection payload."""

    def run(self, target: str) -> dict:
        clean = (target or "").strip()
        if not clean:
            return {"platform": self.platform, "status": "error", "error": "empty target"}

        payload = self.collect(clean)
        payload.setdefault("platform", self.platform)
        payload.setdefault("target", clean)
        payload.setdefault("status", payload.get("status", "ok"))
        path = self.lake.save_raw(self.platform, payload)
        payload["saved_path"] = str(path)
        self.lake.update_dossier({
            "last_collection": {
                "platform": self.platform,
                "target": clean,
                "path": str(path),
            }
        })
        return payload

    def to_search_results(self, payload: dict) -> list[dict]:
        """Convert collector output to UI result cards."""
        results = [{
            "source": self.platform,
            "status": "found" if payload.get("status") == "ok" else "candidate",
            "verification": "platform_collected",
            "category": f"{self.platform.lower()}_collection",
            "title": f"{self.platform} collection: {payload.get('target', '')[:60]}",
            "description": payload.get("summary", "Platform collection saved to case data lake."),
            "url": payload.get("profile_url", ""),
            "confidence": 70,
            "raw_data": payload,
        }]
        for item in payload.get("media_items", [])[:20]:
            results.append({
                "source": self.platform,
                "status": "found",
                "category": "media_item",
                "title": item.get("title", "Media item"),
                "url": item.get("url", ""),
                "description": item.get("type", ""),
                "raw_data": item,
            })
        return results

    @staticmethod
    def normalize_handle(target: str) -> str:
        t = target.strip()
        if "tiktok.com/@" in t:
            m = re.search(r"tiktok\.com/@([^/?\s]+)", t, re.I)
            return m.group(1) if m else t.lstrip("@")
        if "instagram.com/" in t:
            m = re.search(r"instagram\.com/([^/?\s]+)", t, re.I)
            return m.group(1).strip("/") if m else t
        if "facebook.com/" in t:
            m = re.search(r"facebook\.com/([^/?\s]+)", t, re.I)
            return m.group(1) if m else t
        if "youtube.com/@" in t or "youtube.com/channel" in t:
            return t
        if "github.com/" in t:
            m = re.search(r"github\.com/([^/?\s]+)", t, re.I)
            return m.group(1) if m else t
        return t.lstrip("@")
