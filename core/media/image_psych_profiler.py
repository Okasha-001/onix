"""Local image behavioral observation profiler (no paid API)."""
from __future__ import annotations

from pathlib import Path


class ImagePsychProfiler:
    def analyze(self, image_path: str) -> dict:
        path = Path(image_path)
        if not path.exists():
            return {"status": "error", "error": "file not found"}

        observations = []
        reasons = []

        try:
            from core.ai.safe_visual_observer import SafeVisualObserver
            card = SafeVisualObserver().observe(str(path))
            if isinstance(card, dict):
                observations.append(card.get("description") or card.get("title", ""))
                reasons.append("Safe visual observer scan completed.")
        except Exception as exc:
            reasons.append(f"Visual observer: {exc}")

        try:
            import fer
            detector = fer.FER(mtcnn=False)
            detected = detector.detect_emotions(str(path))
            if detected and detected[0].get("emotions"):
                top = max(detected[0]["emotions"].items(), key=lambda x: x[1])
                observations.append(
                    f"Dominant facial expression cue: {top[0]} (score {top[1]:.2f})"
                )
                reasons.append("FER local model analyzed facial expression distribution.")
        except ImportError:
            reasons.append("Install optional package: pip install fer")
        except Exception as exc:
            reasons.append(f"FER: {exc}")

        try:
            from core.media.exif_analyzer import ExifAnalyzer
            exif = ExifAnalyzer().analyze(str(path))
            if exif:
                observations.append(f"EXIF metadata present ({len(exif)} fields).")
                reasons.append("Camera/software metadata extracted locally.")
        except Exception:
            pass

        return {
            "status": "ok",
            "image_path": str(path),
            "observations": observations,
            "reasoning": reasons,
            "disclaimer": "Behavioral cues only — not medical or legal diagnosis.",
        }
