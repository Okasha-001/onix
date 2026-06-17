"""
ONIX — AI-Image Detector (real open detector + forensic reasons)
================================================================

"الصورة دي AI ولا حقيقية — وليه؟" answered honestly:

* **Real trained detector** (optional, free): an open Hugging Face
  image-classification model fine-tuned specifically for AI-vs-real
  (default ``Organika/sdxl-detector``; override with ``ONIX_AIIMG_MODEL``).
  Cache-gated like every heavy ONIX model — one-time free download, never
  silently pulled.
* **Forensic heuristic battery** (always available, PIL+numpy): each check
  contributes to the score AND produces a human-readable reason —
  missing camera EXIF, diffusion-native dimensions, abnormal high-frequency
  energy, unnaturally uniform texture, hyper-saturation. The reasons are the
  evidence the analyst shows ("ليه النسبة دي").

Honesty rules: heuristic-only verdicts are capped (never "certain"), the
engine used is always declared, and this module REPLACES the old
EfficientNet-ImageNet trick that scored obvious AI images as normal
(an ImageNet classifier knows nothing about deepfakes).
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

AIIMG_MODEL = os.environ.get("ONIX_AIIMG_MODEL", "Organika/sdxl-detector")

# diffusion models render at multiples of 64 (512/768/1024 families)
_DIFFUSION_SIZES = {512, 576, 640, 704, 768, 832, 896, 960, 1024,
                    1152, 1216, 1280, 1344, 1408, 1472, 1536}

_pipeline = None


def _hf_cached(name: str) -> bool:
    try:
        from core.ai.analyzers.transformer_analyzers import _hf_cached as hc
        return hc(name)
    except Exception:
        try:
            from huggingface_hub import try_to_load_from_cache
            return try_to_load_from_cache(name, "config.json") is not None
        except Exception:
            return False


def model_status() -> dict:
    """{installed, cached, model} — for honest UI badges."""
    try:
        import transformers  # noqa: F401
        installed = True
    except Exception:
        installed = False
    return {"installed": installed,
            "cached": installed and _hf_cached(AIIMG_MODEL),
            "model": AIIMG_MODEL}


def _get_pipeline():
    global _pipeline
    if _pipeline is None:
        from transformers import pipeline
        _pipeline = pipeline("image-classification", model=AIIMG_MODEL)
    return _pipeline


# ── forensic heuristics (each returns (weight_0_1, reason or "")) ───────────
def _check_exif(img) -> tuple[float, str]:
    try:
        exif = img.getexif()
        make = exif.get(271)   # Make
        model = exif.get(272)  # Model
        if not exif or (not make and not model):
            return 0.20, ("No camera metadata (Make/Model EXIF) — typical of "
                          "AI generations and screenshots")
    except Exception:
        pass
    return 0.0, ""


def _check_dimensions(img) -> tuple[float, str]:
    w, h = img.size
    if w in _DIFFUSION_SIZES and h in _DIFFUSION_SIZES:
        return 0.22, (f"Dimensions {w}×{h} are diffusion-native "
                      "(multiples of 64 used by Stable Diffusion/Midjourney)")
    if w % 64 == 0 and h % 64 == 0 and max(w, h) >= 512:
        return 0.10, f"Dimensions {w}×{h} are exact multiples of 64"
    return 0.0, ""


def _check_frequency(img) -> tuple[float, str]:
    try:
        import numpy as np
        g = np.asarray(img.convert("L").resize((256, 256)), dtype=np.float32)
        spec = np.abs(np.fft.fftshift(np.fft.fft2(g)))
        c = 128
        yy, xx = np.ogrid[:256, :256]
        r = np.sqrt((yy - c) ** 2 + (xx - c) ** 2)
        hi = spec[r > 80].mean()
        lo = spec[r <= 20].mean() or 1.0
        ratio = float(hi / lo)
        if ratio < 0.0008:
            return 0.18, ("Very low high-frequency energy — over-smooth "
                          "rendering without sensor noise")
    except Exception:
        pass
    return 0.0, ""


def _check_texture_uniformity(img) -> tuple[float, str]:
    try:
        import numpy as np
        g = np.asarray(img.convert("L").resize((256, 256)), dtype=np.float32)
        # local variance over 32px tiles; generated images are evenly detailed
        tiles = g.reshape(8, 32, 8, 32).swapaxes(1, 2).reshape(64, 32, 32)
        variances = tiles.var(axis=(1, 2))
        spread = float(variances.std() / (variances.mean() + 1e-6))
        if spread < 0.45:
            return 0.15, ("Texture detail is unnaturally even across the whole "
                          "frame (real photos mix sharp and flat regions)")
    except Exception:
        pass
    return 0.0, ""


def _check_saturation(img) -> tuple[float, str]:
    try:
        import numpy as np
        hsv = np.asarray(img.convert("HSV").resize((128, 128)), dtype=np.float32)
        sat = float(hsv[..., 1].mean()) / 255.0
        if sat > 0.62:
            return 0.10, "Hyper-saturated palette typical of generated artwork"
    except Exception:
        pass
    return 0.0, ""


def detect(filepath: str | Path) -> dict:
    """Full honest verdict: model (if cached) + forensic reasons."""
    filepath = Path(filepath)
    out = {"file": str(filepath), "engine": "heuristic",
           "model": AIIMG_MODEL, "model_probability": None,
           "probability_ai": 0.0, "verdict": "UNKNOWN", "reasons": []}
    if not filepath.is_file():
        out["verdict"] = "FILE_NOT_FOUND"
        return out

    try:
        from PIL import Image
        img = Image.open(filepath)
        img.load()
    except Exception as exc:
        out["verdict"] = "UNREADABLE"
        out["reasons"].append(f"Image unreadable: {exc}")
        return out

    # forensic battery (always)
    heur = 0.0
    for check in (_check_exif, _check_dimensions, _check_frequency,
                  _check_texture_uniformity, _check_saturation):
        w, reason = check(img)
        if w:
            heur += w
            out["reasons"].append(reason)
    heur = min(heur, 0.9)

    # the real trained detector (cache-gated, never silently downloaded)
    status = model_status()
    model_p = None
    if status["installed"] and status["cached"]:
        try:
            preds = _get_pipeline()(str(filepath))
            for p in preds or []:
                label = str(p.get("label", "")).lower()
                if any(k in label for k in ("artificial", "ai", "fake",
                                            "generated")):
                    model_p = float(p["score"])
                    break
                if any(k in label for k in ("human", "real", "authentic")):
                    model_p = 1.0 - float(p["score"])
                    break
            if model_p is not None:
                out["engine"] = "trained_model+forensics"
                out["model_probability"] = round(model_p, 4)
                out["reasons"].insert(
                    0, f"Trained detector ({AIIMG_MODEL.split('/')[-1]}) "
                       f"scores this {model_p:.0%} AI-generated")
        except Exception as exc:
            logger.debug("aiimg_model_failed err=%s", exc)
    elif status["installed"] and not status["cached"]:
        out["reasons"].append(
            "Forensic heuristics only — download the free detector model once "
            f"for higher accuracy ({AIIMG_MODEL})")

    if model_p is not None:
        prob = 0.70 * model_p + 0.30 * heur
    else:
        prob = min(heur, 0.85)        # heuristics alone never claim certainty

    out["probability_ai"] = round(prob, 3)
    out["verdict"] = ("LIKELY_AI_GENERATED" if prob >= 0.70
                      else "SUSPICIOUS" if prob >= 0.45
                      else "UNCERTAIN" if prob >= 0.30
                      else "LIKELY_AUTHENTIC")
    if not out["reasons"]:
        out["reasons"].append("No generation artifacts found: camera metadata "
                              "present, natural texture/frequency profile")
    return out
