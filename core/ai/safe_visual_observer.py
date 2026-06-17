"""
Safe visual observation helper.

This intentionally avoids diagnosing illness, mental health, wealth, or other
sensitive traits from appearance. It produces bounded, evidence-style notes that
can be reviewed by an investigator.
"""
from __future__ import annotations

from pathlib import Path


class SafeVisualObserver:
    """Return safe, report-ready observations for an image/video path or URL."""

    def observe(self, media_ref: str) -> dict:
        ref = (media_ref or "").strip()
        suffix = Path(ref).suffix.lower()
        media_type = "video" if suffix in {".mp4", ".mov", ".avi", ".mkv"} else "image"
        return {
            "source": "Safe Visual Observer",
            "status": "found" if ref else "error",
            "category": "media_observation",
            "title": f"Safe {media_type} observation plan",
            "description": (
                "Use OCR, EXIF/metadata, keyframes, visible objects, scene context, "
                "and expression cues only. Do not infer medical condition, mental "
                "health, wealth, or identity from appearance alone."
            ),
            "url": ref if ref.startswith("http") else "",
            "extra": {
                "media_ref": ref,
                "media_type": media_type,
                "allowed_outputs": [
                    "visible scene/context",
                    "text detected by OCR",
                    "metadata and timestamps",
                    "possible emotion expression with low/medium confidence",
                    "landmark/place cues",
                ],
                "blocked_outputs": [
                    "medical diagnosis",
                    "mental health diagnosis",
                    "wealth/class judgement",
                    "protected trait inference",
                ],
            },
        }
