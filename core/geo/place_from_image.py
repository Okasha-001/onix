"""Match image context to local landmark catalog (free, local JSON)."""
from __future__ import annotations

import json
from pathlib import Path


class PlaceFromImage:
    def __init__(self, catalog_path: str = "datasets/landmarks_famous_places.json"):
        self.catalog_path = Path(catalog_path)

    def analyze(self, text_context: str = "", exif_location: str = "") -> dict:
        haystack = f"{text_context} {exif_location}".lower()
        places = self._load()
        matches = []
        for place in places:
            names = [place.get("name", "")] + list(place.get("aliases", []))
            if any(n and n.lower() in haystack for n in names):
                matches.append(place)
        return {
            "status": "ok" if matches else "not_found",
            "matches": matches[:10],
            "count": len(matches),
        }

    def _load(self) -> list:
        if not self.catalog_path.exists():
            return []
        data = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("places", [])
