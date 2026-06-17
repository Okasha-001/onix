"""
ONIX — Truth & Provenance Engine
Verifies the authenticity of media evidence through:
  - C2PA Content Credentials verification
  - EXIF/metadata deep analysis
  - AI-generation artifact detection
  - Provenance chain reconstruction
"""
import hashlib
import json
import struct
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


class TruthEngine:
    """
    Verifies media authenticity and reconstructs content provenance.
    Works without external APIs — uses local heuristic analysis.
    """

    # Known AI generation signatures in metadata
    AI_GENERATOR_SIGNATURES = [
        "stable diffusion", "midjourney", "dall-e", "dalle",
        "openai", "stability.ai", "runway", "pika", "sora",
        "adobe firefly", "bing image creator", "leonardo.ai",
        "comfyui", "automatic1111", "invoke ai", "fooocus",
    ]

    # Known camera manufacturers (indicates real photo)
    REAL_CAMERA_MAKERS = [
        "canon", "nikon", "sony", "fujifilm", "olympus", "panasonic",
        "leica", "hasselblad", "pentax", "samsung", "apple", "google",
        "huawei", "xiaomi", "oppo", "oneplus", "motorola", "lg",
    ]

    def __init__(self):
        self._pil_available = False
        try:
            from PIL import Image
            self._pil_available = True
        except ImportError:
            pass

    def verify_media(self, filepath: str | Path) -> dict:
        """
        Comprehensive media verification.
        Returns a trust score and detailed provenance analysis.
        """
        filepath = Path(filepath)
        if not filepath.exists():
            return {"error": f"File not found: {filepath}", "trust_score": 0}

        result = {
            "filepath": str(filepath),
            "filename": filepath.name,
            "file_size": filepath.stat().st_size,
            "file_hash_sha256": self._hash_file(filepath),
            "analysis_time": datetime.now(timezone.utc).isoformat(),
            "checks": {},
            "trust_score": 0,
            "verdict": "UNKNOWN",
        }

        # Run all verification checks
        checks = {}
        checks["metadata"] = self._analyze_metadata(filepath)
        checks["c2pa"] = self._check_c2pa(filepath)
        checks["file_structure"] = self._analyze_file_structure(filepath)
        checks["ai_detection"] = self._detect_ai_artifacts(filepath)
        checks["manipulation"] = self._detect_manipulation(filepath)

        result["checks"] = checks

        # Calculate trust score (0-100)
        score = self._calculate_trust_score(checks)
        result["trust_score"] = score
        result["verdict"] = self._get_verdict(score)
        result["provenance"] = self._reconstruct_provenance(checks)

        return result

    def _hash_file(self, filepath: Path) -> str:
        sha256 = hashlib.sha256()
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

    def _analyze_metadata(self, filepath: Path) -> dict:
        """Extract and analyze EXIF/metadata for authenticity clues."""
        result = {
            "has_exif": False,
            "camera_make": None,
            "camera_model": None,
            "software": None,
            "gps_data": None,
            "datetime_original": None,
            "ai_signatures_found": [],
            "suspicious_fields": [],
            "authenticity_indicators": [],
        }

        if not self._pil_available:
            result["note"] = "Pillow not available — limited metadata analysis"
            return result

        try:
            from PIL import Image
            from PIL.ExifTags import TAGS, GPSTAGS

            img = Image.open(filepath)
            exif_data = img._getexif()

            if exif_data:
                result["has_exif"] = True
                decoded = {}
                for tag_id, value in exif_data.items():
                    tag = TAGS.get(tag_id, tag_id)
                    try:
                        decoded[tag] = str(value) if not isinstance(value, (int, float)) else value
                    except Exception:
                        decoded[tag] = repr(value)

                result["camera_make"] = decoded.get("Make", None)
                result["camera_model"] = decoded.get("Model", None)
                result["software"] = decoded.get("Software", None)
                result["datetime_original"] = decoded.get("DateTimeOriginal", None)

                # Check for AI generator signatures
                all_meta_text = " ".join(str(v).lower() for v in decoded.values())
                for sig in self.AI_GENERATOR_SIGNATURES:
                    if sig in all_meta_text:
                        result["ai_signatures_found"].append(sig)

                # Check camera authenticity
                make_lower = (result["camera_make"] or "").lower()
                if any(m in make_lower for m in self.REAL_CAMERA_MAKERS):
                    result["authenticity_indicators"].append(
                        f"Real camera manufacturer detected: {result['camera_make']}"
                    )

                # Check for suspicious metadata patterns
                if result["software"]:
                    sw_lower = result["software"].lower()
                    if any(s in sw_lower for s in ["photoshop", "gimp", "lightroom", "affinity"]):
                        result["suspicious_fields"].append(
                            f"Editing software detected: {result['software']}"
                        )

                # GPS data
                gps_info = exif_data.get(34853)
                if gps_info:
                    result["gps_data"] = {"present": True, "raw_tags": len(gps_info)}
                    result["authenticity_indicators"].append("GPS data present — supports real capture")
            else:
                result["suspicious_fields"].append("No EXIF data — may have been stripped or AI-generated")

            # Image properties
            result["image_size"] = f"{img.width}x{img.height}"
            result["image_mode"] = img.mode
            result["format"] = img.format

        except Exception as e:
            result["error"] = str(e)

        return result

    def _check_c2pa(self, filepath: Path) -> dict:
        """
        Check for C2PA Content Credentials (Content Authenticity Initiative).
        C2PA embeds provenance data in the file to prove origin.
        """
        result = {
            "c2pa_present": False,
            "content_credentials": None,
            "manifest_found": False,
        }

        try:
            with open(filepath, "rb") as f:
                data = f.read()

            # Look for C2PA manifest markers
            # C2PA uses JUMBF (JPEG Universal Metadata Box Format)
            c2pa_markers = [
                b"c2pa",
                b"c2pa.actions",
                b"c2pa.claim",
                b"c2pa.signature",
                b"contentauth",
                b"Content Credentials",
            ]

            for marker in c2pa_markers:
                if marker in data:
                    result["c2pa_present"] = True
                    result["manifest_found"] = True
                    break

            # Look for XMP provenance metadata
            xmp_start = data.find(b"<x:xmpmeta")
            if xmp_start != -1:
                xmp_end = data.find(b"</x:xmpmeta>", xmp_start)
                if xmp_end != -1:
                    xmp_data = data[xmp_start:xmp_end + 12].decode("utf-8", errors="ignore")
                    if "stEvt:action" in xmp_data or "photoshop:History" in xmp_data:
                        result["content_credentials"] = {
                            "xmp_history_present": True,
                            "note": "XMP edit history found — can trace modifications",
                        }

        except Exception as e:
            result["error"] = str(e)

        return result

    def _analyze_file_structure(self, filepath: Path) -> dict:
        """Analyze the binary file structure for anomalies."""
        result = {
            "file_type": None,
            "valid_structure": False,
            "anomalies": [],
        }

        try:
            with open(filepath, "rb") as f:
                header = f.read(32)

            # Check file signatures
            if header[:2] == b'\xff\xd8':
                result["file_type"] = "JPEG"
                result["valid_structure"] = True
            elif header[:8] == b'\x89PNG\r\n\x1a\n':
                result["file_type"] = "PNG"
                result["valid_structure"] = True
            elif header[:4] == b'RIFF' and header[8:12] == b'WEBP':
                result["file_type"] = "WebP"
                result["valid_structure"] = True
            elif header[:4] in (b'GIF8', b'GIF9'):
                result["file_type"] = "GIF"
                result["valid_structure"] = True
            elif header[4:12] == b'ftypheic' or header[4:12] == b'ftypavif':
                result["file_type"] = "HEIF/AVIF"
                result["valid_structure"] = True
            elif header[4:8] == b'ftyp':
                result["file_type"] = "MP4/Video"
                result["valid_structure"] = True
            else:
                result["anomalies"].append("Unrecognized file format")

            # Check for embedded files (steganography indicator)
            with open(filepath, "rb") as f:
                data = f.read()
                # Multiple JPEG markers might indicate appended data
                jpeg_markers = [i for i in range(len(data) - 1) if data[i:i+2] == b'\xff\xd8']
                if len(jpeg_markers) > 1:
                    result["anomalies"].append(
                        f"Multiple JPEG start markers found ({len(jpeg_markers)}) — possible data appended"
                    )

        except Exception as e:
            result["error"] = str(e)

        return result

    def _detect_ai_artifacts(self, filepath: Path) -> dict:
        """Detect common AI-generation artifacts in images."""
        result = {
            "ai_probability": 0.0,
            "indicators": [],
            "analysis_method": "heuristic",
        }

        if not self._pil_available:
            result["note"] = "Pillow not available — limited AI detection"
            return result

        try:
            from PIL import Image
            import math

            img = Image.open(filepath).convert("RGB")
            width, height = img.size
            pixels = list(img.getdata())

            indicators = []
            score = 0.0

            # Check 1: Perfectly square or common AI dimensions
            ai_dims = [(512, 512), (768, 768), (1024, 1024), (1024, 768),
                       (768, 1024), (1024, 576), (576, 1024), (2048, 2048)]
            if (width, height) in ai_dims:
                indicators.append(f"Common AI generation resolution: {width}x{height}")
                score += 15

            # Check 2: Analyze color distribution uniformity
            r_vals = [p[0] for p in pixels[:10000]]
            g_vals = [p[1] for p in pixels[:10000]]
            b_vals = [p[2] for p in pixels[:10000]]

            def calc_std(vals):
                mean = sum(vals) / len(vals)
                return math.sqrt(sum((v - mean) ** 2 for v in vals) / len(vals))

            r_std, g_std, b_std = calc_std(r_vals), calc_std(g_vals), calc_std(b_vals)
            avg_std = (r_std + g_std + b_std) / 3

            if avg_std < 20:
                indicators.append("Very low color variance — unusual for natural photos")
                score += 10

            # Check 3: Check for repeating patterns (tiling artifacts)
            sample_rows = min(10, height)
            for y in range(0, sample_rows):
                row_start = y * width
                row = pixels[row_start:row_start + min(width, 100)]
                if len(row) > 20:
                    unique_colors = len(set(row))
                    if unique_colors < len(row) * 0.1:
                        indicators.append("Highly repetitive pixel patterns detected")
                        score += 10
                        break

            # Check 4: Metadata absence (AI images often lack EXIF)
            exif = img._getexif()
            if exif is None:
                indicators.append("No EXIF metadata — common in AI-generated images")
                score += 15

            # Check 5: Perfect pixel-level consistency
            # AI images often have smoother gradients than real photos
            gradient_samples = []
            for i in range(0, min(len(pixels) - 1, 5000)):
                diff = sum(abs(pixels[i][c] - pixels[i+1][c]) for c in range(3))
                gradient_samples.append(diff)

            if gradient_samples:
                avg_gradient = sum(gradient_samples) / len(gradient_samples)
                if avg_gradient < 5:
                    indicators.append("Unusually smooth gradients — AI generation indicator")
                    score += 15

            result["ai_probability"] = min(100, score)
            result["indicators"] = indicators

        except Exception as e:
            result["error"] = str(e)

        return result

    def _detect_manipulation(self, filepath: Path) -> dict:
        """Detect image manipulation using Error Level Analysis (ELA)."""
        result = {
            "manipulation_probability": 0.0,
            "indicators": [],
            "ela_performed": False,
        }

        if not self._pil_available:
            result["note"] = "Pillow not available — ELA not performed"
            return result

        try:
            from PIL import Image, ImageChops
            import io
            import math

            img = Image.open(filepath).convert("RGB")

            # Error Level Analysis: Re-save at known quality and compare
            buffer = io.BytesIO()
            img.save(buffer, "JPEG", quality=95)
            buffer.seek(0)
            resaved = Image.open(buffer).convert("RGB")

            # Calculate pixel-level differences
            diff = ImageChops.difference(img, resaved)
            diff_pixels = list(diff.getdata())

            # Analyze error levels
            error_levels = [sum(p) for p in diff_pixels[:50000]]
            if error_levels:
                avg_error = sum(error_levels) / len(error_levels)
                max_error = max(error_levels)

                # High variance in error levels can indicate manipulation
                mean_err = sum(error_levels) / len(error_levels)
                variance = sum((e - mean_err) ** 2 for e in error_levels) / len(error_levels)
                std_err = math.sqrt(variance)

                if std_err > 30:
                    result["indicators"].append(
                        "High error level variance — possible localized editing"
                    )
                    result["manipulation_probability"] = min(80, std_err)
                elif std_err > 15:
                    result["indicators"].append(
                        "Moderate error level variance — review recommended"
                    )
                    result["manipulation_probability"] = min(50, std_err * 2)
                else:
                    result["indicators"].append("Error levels consistent — no manipulation detected")
                    result["manipulation_probability"] = max(0, std_err)

                result["ela_performed"] = True
                result["ela_stats"] = {
                    "avg_error": round(avg_error, 2),
                    "max_error": max_error,
                    "std_error": round(std_err, 2),
                }

        except Exception as e:
            result["error"] = str(e)

        return result

    def _calculate_trust_score(self, checks: dict) -> int:
        """Calculate overall trust score (0-100, higher = more trustworthy)."""
        score = 50  # Start at neutral

        meta = checks.get("metadata", {})
        if meta.get("has_exif"):
            score += 10
        if meta.get("camera_make"):
            score += 10
        if meta.get("gps_data"):
            score += 10
        if meta.get("datetime_original"):
            score += 5
        if meta.get("ai_signatures_found"):
            score -= 30
        if meta.get("suspicious_fields"):
            score -= 5 * len(meta["suspicious_fields"])

        c2pa = checks.get("c2pa", {})
        if c2pa.get("c2pa_present"):
            score += 15

        structure = checks.get("file_structure", {})
        if structure.get("valid_structure"):
            score += 5
        score -= 5 * len(structure.get("anomalies", []))

        ai = checks.get("ai_detection", {})
        ai_prob = ai.get("ai_probability", 0)
        score -= int(ai_prob * 0.3)

        manip = checks.get("manipulation", {})
        manip_prob = manip.get("manipulation_probability", 0)
        score -= int(manip_prob * 0.2)

        return max(0, min(100, score))

    def _get_verdict(self, score: int) -> str:
        if score >= 80:
            return "AUTHENTIC — High confidence in media authenticity"
        elif score >= 60:
            return "LIKELY_AUTHENTIC — Some indicators support authenticity"
        elif score >= 40:
            return "UNCERTAIN — Insufficient data for determination"
        elif score >= 20:
            return "SUSPICIOUS — Multiple manipulation indicators detected"
        else:
            return "LIKELY_FABRICATED — Strong indicators of AI generation or manipulation"

    def _reconstruct_provenance(self, checks: dict) -> dict:
        """Reconstruct the provenance chain of the media."""
        provenance = {
            "origin": "Unknown",
            "capture_device": None,
            "editing_software": [],
            "creation_date": None,
            "location": None,
            "modifications_detected": False,
        }

        meta = checks.get("metadata", {})
        if meta.get("camera_make") and meta.get("camera_model"):
            provenance["origin"] = "Camera Capture"
            provenance["capture_device"] = f"{meta['camera_make']} {meta['camera_model']}"
        elif meta.get("ai_signatures_found"):
            provenance["origin"] = "AI Generated"

        if meta.get("software"):
            provenance["editing_software"].append(meta["software"])

        if meta.get("datetime_original"):
            provenance["creation_date"] = meta["datetime_original"]

        if meta.get("gps_data"):
            provenance["location"] = "GPS coordinates available"

        manip = checks.get("manipulation", {})
        if manip.get("manipulation_probability", 0) > 30:
            provenance["modifications_detected"] = True

        return provenance
