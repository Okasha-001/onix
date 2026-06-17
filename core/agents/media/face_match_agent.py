"""
ONIX — Face Match Agent (Layer 2: Media Understanding)
=======================================================
Detects faces in images and computes perceptual hashes for matching.
Uses imagehash + Pillow — no paid APIs, everything runs locally.
"""
import logging
from pathlib import Path
from typing import Optional

from core.agents.agent_base import BaseAgent

logger = logging.getLogger(__name__)


class FaceMatchAgent(BaseAgent):
    """
    Layer 2 Agent: Detects faces and computes hashes for cross-image matching.
    Uses imagehash for perceptual similarity — not facial recognition.
    
    Usage:
        agent = FaceMatchAgent()
        result = agent.process(filepath="/path/to/image.png")
        similarity = agent.compare(hash1, hash2)
    """

    def __init__(self, mode=None):
        from core.agents.agent_base import ExecutionMode
        super().__init__(
            name="FaceMatchAgent",
            description="Perceptual face detection and hash matching",
            mode=mode or ExecutionMode.LOW_NOISE,
        )
        self.agent_type = "media"
        self._available = False
        try:
            import imagehash
            from PIL import Image
            self._available = True
        except ImportError:
            logger.warning("imagehash or Pillow not installed — face matching disabled")

    def execute(self, query: str, context: dict = None, **kwargs):
        """Execute face analysis on a file from context."""
        from core.agents.agent_base import AgentResult
        filepath = (context or {}).get("filepath", query)
        data = self.process(filepath=filepath)
        return AgentResult(agent_name=self.name, success=True, data=data)

    def process(self, filepath: str = "", **kwargs) -> dict:
        """
        Analyze an image for faces and compute perceptual hashes.
        
        Returns:
            Dict with face_count, perceptual_hashes, image metadata
        """
        result = {
            "agent": self.name,
            "filepath": filepath,
            "face_detected": False,
            "perceptual_hash": "",
            "average_hash": "",
            "dhash": "",
            "phash": "",
            "whash": "",
            "image_size": "",
            "status": "pending",
        }

        if not self._available:
            result["status"] = "error"
            result["error"] = "imagehash/Pillow not installed"
            return result

        path = Path(filepath)
        if not path.exists():
            result["status"] = "error"
            result["error"] = f"File not found: {filepath}"
            return result

        try:
            import imagehash
            from PIL import Image

            img = Image.open(path)
            result["image_size"] = f"{img.width}x{img.height}"

            # Compute multiple perceptual hashes
            result["average_hash"] = str(imagehash.average_hash(img))
            result["dhash"] = str(imagehash.dhash(img))
            result["phash"] = str(imagehash.phash(img))
            result["whash"] = str(imagehash.whash(img))
            result["perceptual_hash"] = result["phash"]  # Primary hash

            # Simple face region detection using color analysis
            # (Not using OpenCV cascades to avoid heavy deps)
            # This is a heuristic — checking for skin-tone regions
            img_rgb = img.convert("RGB")
            w, h = img_rgb.size
            skin_pixels = 0
            total_sampled = 0
            step = max(1, min(w, h) // 50)

            for y in range(0, h, step):
                for x in range(0, w, step):
                    r, g, b = img_rgb.getpixel((x, y))
                    total_sampled += 1
                    # Simple skin tone heuristic (works for diverse skin tones)
                    if (r > 60 and g > 40 and b > 20 and
                            r > g and r > b and
                            abs(r - g) > 10 and
                            r - b > 15):
                        skin_pixels += 1

            skin_ratio = skin_pixels / total_sampled if total_sampled > 0 else 0
            result["skin_ratio"] = round(skin_ratio, 4)
            result["face_detected"] = skin_ratio > 0.15  # Likely portrait

            result["status"] = "completed"
            logger.info("Face analysis: %s (skin=%.2f, face=%s)",
                        path.name, skin_ratio, result["face_detected"])

        except Exception as e:
            result["status"] = "error"
            result["error"] = str(e)

        return result

    def compare(self, hash1: str, hash2: str) -> dict:
        """
        Compare two perceptual hashes.
        Returns similarity score (0=identical, higher=different).
        """
        try:
            import imagehash
            h1 = imagehash.hex_to_hash(hash1)
            h2 = imagehash.hex_to_hash(hash2)
            distance = h1 - h2  # Hamming distance
            similarity = max(0, 100 - (distance * 100 / 64))
            return {
                "hash1": hash1,
                "hash2": hash2,
                "hamming_distance": distance,
                "similarity_pct": round(similarity, 2),
                "is_match": distance < 10,  # Threshold for "same image"
                "is_similar": distance < 20,
            }
        except Exception as e:
            return {"error": str(e)}

    def find_matches(self, target_hash: str, candidate_hashes: list[str],
                     threshold: int = 15) -> list[dict]:
        """
        Find all candidate images that match a target hash.
        threshold: maximum hamming distance to consider a match.
        """
        matches = []
        for i, candidate in enumerate(candidate_hashes):
            result = self.compare(target_hash, candidate)
            if not result.get("error") and result.get("hamming_distance", 999) <= threshold:
                result["candidate_index"] = i
                matches.append(result)
        matches.sort(key=lambda m: m.get("hamming_distance", 999))
        return matches
