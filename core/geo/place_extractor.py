"""
Lightweight place extraction for Nota -> Map workflows.
"""
from __future__ import annotations

import json
import re
from pathlib import Path


class PlaceExtractor:
    """Extract known/famous places from text using the local landmark catalog."""

    def __init__(self, catalog_path: str | None = None):
        self.catalog_path = Path(catalog_path or "datasets/landmarks_famous_places.json")
        self._places = self._load_places()

    def extract_from_text(self, text: str) -> list[dict]:
        haystack = (text or "").lower()
        results: list[dict] = []
        for place in self._places:
            names = [place.get("name", ""), *place.get("aliases", [])]
            if any(name and re.search(rf"\b{re.escape(name.lower())}\b", haystack) for name in names):
                results.append({
                    "source": "Place Extractor",
                    "status": "found",
                    "category": "location",
                    "title": place["name"],
                    "description": place.get("description", ""),
                    "latitude": place["lat"],
                    "longitude": place["lon"],
                    "country": place.get("country", ""),
                    "extra": place,
                })
        if not results:
            return [{
                "source": "Place Extractor",
                "status": "not_found",
                "category": "location",
                "title": "No known place detected",
                "description": "No local landmark catalog match was found in the provided text.",
            }]
        return results

    def _load_places(self) -> list[dict]:
        if not self.catalog_path.exists():
            return []
        try:
            data = json.loads(self.catalog_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else data.get("places", [])
        except Exception:
            return []
