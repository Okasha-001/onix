import os
from typing import Any, Dict
from PIL import Image, ImageFilter


class PRNUAnalyzer:
    @staticmethod
    def isolate_noise(filepath: str, output_path: str | None = None) -> Dict[str, Any]:
        if not filepath or not os.path.exists(filepath):
            return {"status": "error", "message": f"File not found: {filepath}"}
        try:
            with Image.open(filepath) as img:
                gray = img.convert("L")
                blurred = gray.filter(ImageFilter.GaussianBlur(radius=1.2))
                high_pass = ImageFilter.Kernel(
                    (3, 3),
                    [-1, -1, -1, -1, 8, -1, -1, -1, -1],
                    scale=1,
                    offset=128,
                )
                noise = blurred.filter(high_pass)
                hist = noise.histogram()
                total = sum(hist) or 1
                mean = sum(i * count for i, count in enumerate(hist)) / total
                variance = sum(((i - mean) ** 2) * count for i, count in enumerate(hist)) / total
                if output_path:
                    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
                    noise.save(output_path)
                return {
                    "status": "success",
                    "noise_output": output_path or "",
                    "mean_noise": round(mean, 4),
                    "variance": round(variance, 4),
                    "fingerprint_strength": round(min(100.0, variance / 32.0), 2),
                }
        except Exception as e:
            return {"status": "error", "message": str(e)}
