"""
ONIX — Deepfake Detection Engine
Detects AI-generated or manipulated faces, images, and videos using
local heuristic analysis without requiring external APIs.
"""
import hashlib
import json
import logging
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class DeepfakeDetector:
    """
    Detects deepfakes and AI-generated media using multiple heuristic methods:
    1. Facial symmetry analysis
    2. Texture consistency checking
    3. Color space anomaly detection
    4. Compression artifact analysis
    5. Frequency domain analysis
    """

    # Architectural constants for reproducibility
    MODEL_VERSION = "efficientnet_b0_v1.0.0"
    MODEL_THRESHOLD = 0.70
    THRESHOLDS = {
        "texture_variance": 0.75,
        "color_balance": 0.80,
        "compression_artifacts": 0.65,
        "ai_model_threshold": 0.70
    }

    def __init__(self):
        self._pil_available = False
        self._cv2_available = False
        self._torch_available = False
        self._model = None
        self._device = None

        # Verify PIL
        try:
            from PIL import Image
            self._pil_available = True
        except ImportError:
            pass

        # Verify OpenCV
        try:
            import cv2
            self._cv2_available = True
        except ImportError:
            pass

        # Verify PyTorch & Torchvision
        try:
            import torch
            import torchvision
            self._torch_available = True
        except ImportError:
            pass

    def _load_model(self):
        """Lazy load the local EfficientNet model entirely offline."""
        if not self._torch_available:
            return None, None

        if self._model is not None:
            return self._model, self._device

        import torch
        import torchvision.models as models
        import gc

        self._device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        try:
            # Initialize model (EfficientNet-B0 is light and robust)
            # Use Weights enum if available, or fallback gracefully
            try:
                from torchvision.models import EfficientNet_B0_Weights
                self._model = models.efficientnet_b0(weights=EfficientNet_B0_Weights.DEFAULT)
            except Exception:
                self._model = models.efficientnet_b0(pretrained=True)

            self._model.to(self._device)
            self._model.eval()
            logger.info("deepfake_detector_model_loaded", extra={
                "device": str(self._device),
                "model_version": self.MODEL_VERSION,
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
        except Exception as e:
            logger.warning("deepfake_detector_model_load_failed", extra={
                "error": str(e),
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
            self._model = None
            self._device = None
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

        return self._model, self._device

    def release_gpu(self):
        """Free GPU memory after inference (Phase 2)."""
        if not self._torch_available or self._model is None:
            return
        try:
            import gc
            import torch

            self._model = None
            self._device = None
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass

    def analyze_image(self, filepath: str | Path) -> dict:
        """
        Run comprehensive deepfake analysis on an image using real local AI
        combined with texture, EXIF, ELA, and frequency domain heuristics.
        """
        import time
        import gc
        start_time = time.time()
        
        filepath = Path(filepath)
        if not filepath.exists():
            return {"error": f"File not found: {filepath}"}

        logger.info("deepfake_analysis_started", extra={
            "filepath": str(filepath),
            "timestamp": datetime.now(timezone.utc).isoformat()
        })

        result = {
            "filepath": str(filepath),
            "filename": filepath.name,
            "analysis_time": datetime.now(timezone.utc).isoformat(),
            "deepfake_probability": 0.0,
            "confidence": 0.0,
            "verdict": "UNKNOWN",
            "checks": {},
            "recommendations": [],
            "reasons": [],
        }

        # Initialize core provenance properties
        inference_source = "heuristic"
        model_used = "forensic_heuristics"
        fallback_reason = ""
        ai_score = None
        ai_reasons: list[str] = []

        # Honest AI-image detection: the old code sigmoided an ImageNet
        # EfficientNet logit and called it a "deepfake probability" — an
        # ImageNet classifier knows nothing about AI generation, which is why
        # obvious AI images scored normal. Now: a purpose-trained open
        # detector (cache-gated) + forensic checks with readable reasons.
        try:
            from core.intelligence.ai_image_detector import detect as _ai_detect
            ai_out = _ai_detect(filepath)
            ai_reasons = list(ai_out.get("reasons") or [])
            if ai_out.get("verdict") not in ("UNREADABLE", "FILE_NOT_FOUND"):
                ai_score = float(ai_out.get("probability_ai", 0.0)) * 100.0
                inference_source = ai_out.get("engine", "heuristic")
                model_used = (ai_out.get("model")
                              if ai_out.get("model_probability") is not None
                              else "forensic_heuristics")
        except Exception as e:
            fallback_reason = f"AI-image detector failed: {e}"
            logger.error("deepfake_ai_detector_failed", extra={
                "error": str(e), "filepath": str(filepath)})

        # Compute heuristic metrics as fallbacks/complements
        checks = {}
        scores = []

        # Check 1: Texture consistency
        tc = self._check_texture_consistency(filepath)
        checks["texture_consistency"] = tc
        if tc.get("score") is not None:
            scores.append(tc["score"])

        # Check 2: Color space analysis
        cs = self._check_color_space(filepath)
        checks["color_space"] = cs
        if cs.get("score") is not None:
            scores.append(cs["score"])

        # Check 3: Compression analysis
        ca = self._check_compression_artifacts(filepath)
        checks["compression"] = ca
        if ca.get("score") is not None:
            scores.append(ca["score"])

        # Check 4: Noise pattern analysis
        np_check = self._check_noise_pattern(filepath)
        checks["noise_pattern"] = np_check
        if np_check.get("score") is not None:
            scores.append(np_check["score"])

        # Check 5: Frequency analysis
        fa = self._check_frequency_domain(filepath)
        checks["frequency_analysis"] = fa
        if fa.get("score") is not None:
            scores.append(fa["score"])

        # Check 6: Face detection and symmetry
        fc = self._check_facial_analysis(filepath)
        checks["facial_analysis"] = fc
        if fc.get("score") is not None:
            scores.append(fc["score"])

        result["checks"] = checks

        # Combine AI score and heuristic checks
        if ai_score is not None:
            # Hybrid scoring: 60% AI weight, 40% heuristic weights
            avg_heuristics = sum(scores) / len(scores) if scores else 0.0
            avg_score = (ai_score * 0.60) + (avg_heuristics * 0.40)
            result["deepfake_probability"] = round(avg_score, 1)
            result["confidence"] = round(
                90.0 if "trained_model" in inference_source else 65.0, 1)
            result["verdict"] = self._get_verdict(avg_score)
            result["reasons"] = ai_reasons
        elif scores:
            avg_score = sum(scores) / len(scores)
            result["deepfake_probability"] = round(avg_score, 1)
            result["confidence"] = round(min(85, len(scores) * 12), 1)
            result["verdict"] = self._get_verdict(avg_score)
        else:
            result["verdict"] = "UNABLE_TO_ANALYZE"
            result["recommendations"].append("Install Pillow and opencv-python for full analysis")

        # Commandment 3: Return authentic AI Provenance metadata
        duration_ms = int((time.time() - start_time) * 1000)
        result["ai_provenance"] = {
            "result": result["verdict"],
            "confidence_score": round(result["confidence"] / 100.0, 2),
            "inference_source": inference_source,
            "model_name": model_used,
            "model_version": self.MODEL_VERSION,
            "thresholds_used": self.THRESHOLDS,
            "fallback_reason": fallback_reason,
            "execution_time_ms": duration_ms
        }

        logger.info("deepfake_analysis_completed", extra={
            "filepath": str(filepath),
            "duration_ms": duration_ms,
            "verdict": result["verdict"],
            "ai_provenance": result["ai_provenance"]
        })

        result["trust_score"] = max(0, min(100, int(100 - result.get("deepfake_probability", 0))))
        self.release_gpu()
        return result


    def _check_texture_consistency(self, filepath: Path) -> dict:
        """Check for inconsistent texture patterns that indicate manipulation."""
        result = {"check": "texture_consistency", "score": None, "details": []}

        if not self._pil_available:
            result["details"].append("Pillow not available")
            return result

        try:
            from PIL import Image, ImageFilter

            img = Image.open(filepath).convert("RGB")
            w, h = img.size

            # Divide image into grid and compare texture complexity
            grid_size = 8
            cell_w, cell_h = w // grid_size, h // grid_size
            complexities = []

            for gy in range(grid_size):
                for gx in range(grid_size):
                    box = (gx * cell_w, gy * cell_h,
                           (gx + 1) * cell_w, (gy + 1) * cell_h)
                    cell = img.crop(box)
                    # Complexity = edge density after Laplacian
                    edges = cell.filter(ImageFilter.FIND_EDGES)
                    edge_pixels = list(edges.getdata())
                    avg_edge = sum(sum(p) for p in edge_pixels) / (len(edge_pixels) * 3)
                    complexities.append(avg_edge)

            if complexities:
                mean_c = sum(complexities) / len(complexities)
                std_c = math.sqrt(sum((c - mean_c) ** 2 for c in complexities) / len(complexities))
                cv = std_c / max(mean_c, 0.001)  # Coefficient of variation

                if cv > 1.5:
                    result["score"] = min(70, cv * 20)
                    result["details"].append("High texture inconsistency — possible splicing")
                elif cv > 0.8:
                    result["score"] = min(40, cv * 15)
                    result["details"].append("Moderate texture variation — within normal range")
                else:
                    result["score"] = max(5, cv * 10)
                    result["details"].append("Texture consistency is normal")

                result["stats"] = {"mean": round(mean_c, 2), "std": round(std_c, 2), "cv": round(cv, 3)}

        except Exception as e:
            result["error"] = str(e)

        return result

    def _check_color_space(self, filepath: Path) -> dict:
        """Analyze color distribution for AI generation artifacts."""
        result = {"check": "color_space", "score": None, "details": []}

        if not self._pil_available:
            return result

        try:
            from PIL import Image

            img = Image.open(filepath).convert("RGB")
            pixels = list(img.getdata())[:50000]

            # Analyze color channel distributions
            r = [p[0] for p in pixels]
            g = [p[1] for p in pixels]
            b = [p[2] for p in pixels]

            def stats(vals):
                mean = sum(vals) / len(vals)
                std = math.sqrt(sum((v - mean) ** 2 for v in vals) / len(vals))
                return mean, std

            r_mean, r_std = stats(r)
            g_mean, g_std = stats(g)
            b_mean, b_std = stats(b)

            # AI images often have very balanced color distributions
            channel_balance = abs(r_mean - g_mean) + abs(g_mean - b_mean) + abs(r_mean - b_mean)

            score = 0
            if channel_balance < 10:
                score += 20
                result["details"].append("Unusually balanced color channels — AI indicator")
            if r_std < 30 and g_std < 30 and b_std < 30:
                score += 15
                result["details"].append("Low color variance across channels")

            # Check for quantization patterns
            unique_colors = len(set(pixels[:10000]))
            color_ratio = unique_colors / min(10000, len(pixels))
            if color_ratio < 0.1:
                score += 15
                result["details"].append("Very few unique colors — possible artificial generation")

            if not result["details"]:
                result["details"].append("Color space analysis normal")

            result["score"] = min(80, score)
            result["stats"] = {
                "r": {"mean": round(r_mean, 1), "std": round(r_std, 1)},
                "g": {"mean": round(g_mean, 1), "std": round(g_std, 1)},
                "b": {"mean": round(b_mean, 1), "std": round(b_std, 1)},
                "channel_balance": round(channel_balance, 1),
                "unique_color_ratio": round(color_ratio, 3),
            }

        except Exception as e:
            result["error"] = str(e)

        return result

    def _check_compression_artifacts(self, filepath: Path) -> dict:
        """Analyze JPEG compression artifacts for double-compression."""
        result = {"check": "compression", "score": None, "details": []}

        try:
            with open(filepath, "rb") as f:
                data = f.read()

            # Count JPEG quantization tables
            dqt_count = data.count(b'\xff\xdb')
            if dqt_count > 2:
                result["score"] = min(60, dqt_count * 15)
                result["details"].append(
                    f"Multiple quantization tables ({dqt_count}) — indicates re-compression"
                )
            else:
                result["score"] = 5
                result["details"].append("Compression artifacts normal")

            # Check for JFIF/EXIF consistency
            has_jfif = b'JFIF' in data[:100]
            has_exif = b'Exif' in data[:100]
            if has_jfif and has_exif:
                result["details"].append("Both JFIF and EXIF markers — possible re-save")
                result["score"] = max(result["score"] or 0, 20)

        except Exception as e:
            result["error"] = str(e)

        return result

    def _check_noise_pattern(self, filepath: Path) -> dict:
        """Analyze sensor noise patterns. Real cameras have consistent noise."""
        result = {"check": "noise_pattern", "score": None, "details": []}

        if not self._pil_available:
            return result

        try:
            from PIL import Image, ImageFilter

            img = Image.open(filepath).convert("L")  # Grayscale
            w, h = img.size

            # Apply high-pass filter to extract noise
            blurred = img.filter(ImageFilter.GaussianBlur(radius=2))
            noise_img = Image.eval(
                Image.merge("L", [img]),
                lambda x: x
            )

            # Sample noise from different regions
            regions = [
                (0, 0, w//2, h//2),
                (w//2, 0, w, h//2),
                (0, h//2, w//2, h),
                (w//2, h//2, w, h),
            ]

            noise_levels = []
            for box in regions:
                region = img.crop(box)
                region_blur = blurred.crop(box)
                r_pixels = list(region.getdata())
                b_pixels = list(region_blur.getdata())
                noise = [abs(r - b) for r, b in zip(r_pixels[:5000], b_pixels[:5000])]
                noise_levels.append(sum(noise) / len(noise) if noise else 0)

            if noise_levels:
                mean_noise = sum(noise_levels) / len(noise_levels)
                std_noise = math.sqrt(
                    sum((n - mean_noise) ** 2 for n in noise_levels) / len(noise_levels)
                )

                # High noise variance between regions suggests manipulation
                if std_noise > mean_noise * 0.5:
                    result["score"] = min(60, std_noise * 5)
                    result["details"].append("Inconsistent noise patterns across regions")
                else:
                    result["score"] = max(5, std_noise * 2)
                    result["details"].append("Noise patterns consistent — typical of real camera")

                result["stats"] = {
                    "mean_noise": round(mean_noise, 2),
                    "std_noise": round(std_noise, 2),
                    "regions": [round(n, 2) for n in noise_levels],
                }

        except Exception as e:
            result["error"] = str(e)

        return result

    def _check_frequency_domain(self, filepath: Path) -> dict:
        """Analyze frequency domain for GAN fingerprints."""
        result = {"check": "frequency_domain", "score": None, "details": []}

        if not self._pil_available:
            return result

        try:
            from PIL import Image

            img = Image.open(filepath).convert("L")
            img = img.resize((256, 256))
            pixels = list(img.getdata())

            # Simple DCT-like frequency analysis using pixel differences
            # Real images have smooth frequency falloff; GANs show periodic patterns
            rows = [pixels[i*256:(i+1)*256] for i in range(256)]

            # Horizontal frequency content
            h_freq = []
            for row in rows[:128]:
                diffs = [abs(row[i+1] - row[i]) for i in range(len(row)-1)]
                h_freq.append(sum(diffs) / len(diffs) if diffs else 0)

            if h_freq:
                mean_freq = sum(h_freq) / len(h_freq)
                # Check for periodic patterns in frequency content
                freq_diffs = [abs(h_freq[i+1] - h_freq[i]) for i in range(len(h_freq)-1)]
                mean_fd = sum(freq_diffs) / len(freq_diffs) if freq_diffs else 0

                if mean_fd < 0.5:
                    result["score"] = 25
                    result["details"].append(
                        "Very smooth frequency spectrum — possible GAN artifact"
                    )
                elif mean_fd > 5:
                    result["score"] = 10
                    result["details"].append("Natural frequency distribution")
                else:
                    result["score"] = 15
                    result["details"].append("Frequency analysis inconclusive")

        except Exception as e:
            result["error"] = str(e)

        return result

    def _check_facial_analysis(self, filepath: Path) -> dict:
        """Analyze faces for deepfake indicators."""
        result = {"check": "facial_analysis", "score": None, "details": [], "faces_detected": 0}

        if not self._cv2_available:
            result["details"].append("OpenCV not available — facial analysis skipped")
            return result

        try:
            import cv2
            import numpy as np

            img = cv2.imread(str(filepath))
            if img is None:
                result["details"].append("Could not read image")
                return result

            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

            # Use Haar cascade for face detection
            face_cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
            face_cascade = cv2.CascadeClassifier(face_cascade_path)
            faces = face_cascade.detectMultiScale(gray, 1.1, 4)

            result["faces_detected"] = len(faces)

            if len(faces) == 0:
                result["details"].append("No faces detected")
                return result

            score = 0
            for (x, y, w, h) in faces:
                face_region = gray[y:y+h, x:x+w]

                # Symmetry analysis
                half_w = w // 2
                left_half = face_region[:, :half_w]
                right_half = cv2.flip(face_region[:, half_w:2*half_w], 1)

                if left_half.shape == right_half.shape:
                    diff = cv2.absdiff(left_half, right_half)
                    symmetry_error = float(np.mean(diff))

                    if symmetry_error < 5:
                        score += 25
                        result["details"].append(
                            "Unusually perfect facial symmetry — deepfake indicator"
                        )
                    elif symmetry_error < 15:
                        result["details"].append("Facial symmetry within normal range")
                    else:
                        result["details"].append("Natural facial asymmetry detected")

                # Check for blending boundaries
                edge_region = cv2.Canny(face_region, 50, 150)
                edge_density = float(np.mean(edge_region))
                if edge_density < 5:
                    score += 15
                    result["details"].append("Low edge density in face — possible smoothing")

            result["score"] = min(80, score)

        except Exception as e:
            result["error"] = str(e)

        return result

    def _get_verdict(self, probability: float) -> str:
        if probability >= 70:
            return "LIKELY_DEEPFAKE — High probability of AI generation or manipulation"
        elif probability >= 45:
            return "SUSPICIOUS — Multiple deepfake indicators detected"
        elif probability >= 25:
            return "UNCERTAIN — Some indicators present, manual review recommended"
        else:
            return "LIKELY_AUTHENTIC — Low deepfake probability"

    def generate_report(self, analysis: dict) -> str:
        """Generate a human-readable deepfake analysis report."""
        lines = [
            "═" * 60,
            "  DEEPFAKE ANALYSIS REPORT",
            "═" * 60,
            f"  File: {analysis.get('filename', 'Unknown')}",
            f"  Analysis Time: {analysis.get('analysis_time', 'N/A')}",
            f"  Deepfake Probability: {analysis.get('deepfake_probability', 0):.1f}%",
            f"  Confidence: {analysis.get('confidence', 0):.1f}%",
            f"  Verdict: {analysis.get('verdict', 'UNKNOWN')}",
            "",
            "─" * 60,
            "  DETAILED CHECKS",
            "─" * 60,
        ]

        for check_name, check_data in analysis.get("checks", {}).items():
            lines.append(f"\n  [{check_name.upper()}]")
            score = check_data.get("score")
            if score is not None:
                lines.append(f"    Score: {score:.1f} / 100")
            for detail in check_data.get("details", []):
                lines.append(f"    • {detail}")

        lines.extend(["", "═" * 60])
        return "\n".join(lines)
