"""
ONIX — Landmark / scene recognition analyzer (CLIP zero-shot)
=============================================================

``landmark_recognizer`` — a photo → what kind of place it is + which famous
landmark it shows (strong on Egyptian/Arab landmarks) + that landmark's real
city/country/coordinates, i.e. a geolocation pivot from an image.

Real AI (kind ``ml``): local CLIP ViT-B-32, cache-gated. A placeholder/missing
path returns clear guidance and never touches the network or fabricates a match.
"""
from __future__ import annotations

from typing import Any

from core.ai.analyzers import BaseAnalyzer

_PLACEHOLDERS = {"", "test", "example", "demo", "sample"}


class LandmarkRecognizer(BaseAnalyzer):
    id = "landmark_recognizer"
    task = "image"
    name_en = "Landmark & Scene Recognizer (CLIP)"
    name_ar = "تمييز المعالم والمكان من الصورة"
    category = "media"
    kind = "ml"
    requires = ("sentence_transformers", "PIL")

    def analyze(self, payload: Any) -> dict:
        path = payload.get("value") if isinstance(payload, dict) else payload
        path = str(path or "").strip()
        if path.lower() in _PLACEHOLDERS:
            return self._result(
                "Landmark recognizer",
                "Pick a real photo (a landmark / street / building). CLIP matches it "
                "against a curated catalog of Egyptian, Arab and world landmarks and "
                "returns the place + its coordinates.",
                {"available": True}, status="unknown")

        from core.intelligence.landmark_recognizer import recognize
        res = recognize(path)
        if not res.get("ok"):
            if res.get("error") == "no_image":
                return self._result("Landmark recognizer",
                                    "File not found — pick a real image path.",
                                    res, status="unknown")
            return self._result(
                f"{self.name_en}: one-time model download needed",
                res.get("hint", "Free CLIP ViT-B-32 not cached yet."),
                res, status="unknown")

        scene = res["scene"]
        lm = res.get("landmark")
        if lm:
            title = (f"{lm['name']} — {lm['city']}, {lm['country']} "
                     f"({int(lm['confidence'] * 100)}% CLIP)")
            desc = (f"Scene type: {scene['type']}. Likely landmark: {lm['name']} "
                    f"({lm['type']}). Coordinates {lm['lat']}, {lm['lon']} → {lm['maps']}")
        else:
            title = f"Scene: {scene['type']} — no specific landmark above threshold"
            desc = ("No catalogued landmark matched confidently (honest negative — "
                    "not every photo is a famous place). Top guesses in raw_data.")
        return self._result(title, desc, res, status="found")


ANALYZERS = [LandmarkRecognizer]
