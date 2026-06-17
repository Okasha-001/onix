"""
ONIX — Media Intelligence Models (MK-2 Tier 2)
==============================================

Two genuinely-working, free/keyless media models:

* ``image_content_analyzer_pro`` — CLIP zero-shot content understanding. Real
  ML (the same local CLIP ViT-B-32 already used by ``clip_image_tags``), but
  with a richer OSINT taxonomy that buckets results into scene / objects
  (cars, people) / brand guesses with honest cosine-similarity confidences. It
  is cache-gated exactly like CLIP: if the model is not already downloaded it
  returns a clear "needs one-time download" result and never freezes or
  fabricates. Object detection with bounding boxes (YOLOv8) is noted as an
  optional upgrade — we do NOT pretend to do it without the model.

* ``location_intelligence_extractor`` — real EXIF GPS → decimal coordinates,
  plus camera make/model and capture time. Pure parsing (exifread / Pillow); no
  network. Honest "no GPS in this image" when the photo carries none.
"""
from __future__ import annotations

import os

from core.ai.analyzers import BaseAnalyzer

# ── richer CLIP taxonomy, grouped for structured output ───────────────────────
_SCENES = [
    "an outdoor street scene", "an indoor scene", "a beach", "a restaurant or cafe",
    "an office workplace", "inside a home", "a natural landscape", "a city skyline",
    "a gym or sports venue", "a wedding or party", "a classroom", "a vehicle interior",
]
_OBJECTS = [
    "a photo containing a car", "a photo containing several cars",
    "a photo containing one person", "a photo containing a group of people",
    "a selfie", "a photo containing a child", "a photo of food",
    "a photo containing a weapon", "a document or screenshot",
    "a photo containing a pet animal", "a photo containing a bicycle or motorcycle",
]
_CAR_BRANDS = [
    "a Mercedes-Benz car", "a BMW car", "a Toyota car", "a Hyundai car",
    "a Kia car", "a Nissan car", "a Chevrolet car", "an Audi car",
    "a Jeep car", "a Volkswagen car",
]
_BRANDS = [
    "the Nike logo", "the Apple logo", "the Adidas logo", "a Rolex watch",
    "the Starbucks logo", "the Mercedes-Benz logo",
]
_ALL = _SCENES + _OBJECTS + _CAR_BRANDS + _BRANDS

_OBJECT_THRESHOLD = 0.24      # CLIP cos-sim is small; tuned for ViT-B-32 prompts
_BRAND_THRESHOLD = 0.26

_clip = None


def _image_path(payload) -> str:
    if isinstance(payload, str):
        return payload
    if isinstance(payload, dict):
        return str(payload.get("image_path") or payload.get("path")
                   or payload.get("a") or payload.get("url") or "")
    return ""


class ImageContentAnalyzerPro(BaseAnalyzer):
    id = "image_content_analyzer_pro"
    task = "image_content"
    name_en = "Image Content Analyzer Pro (CLIP)"
    name_ar = "محلل محتوى الصور الاحترافي (CLIP)"
    requires = ("sentence_transformers", "PIL")
    category = "image"
    kind = "ml"

    def analyze(self, payload) -> dict:
        global _clip
        path = _image_path(payload)
        if not path or not os.path.isfile(path):
            return self._result("No image", "Provide a readable image file path.",
                                status="unknown")
        from core.ai.analyzers.heavy_analyzers import CLIPImageTagger
        if _clip is None and not CLIPImageTagger._is_cached():
            return self._result(
                f"{self.name_en}: one-time model download needed",
                "Free CLIP ViT-B-32 is not cached yet. Pre-download it once "
                "(no API key) to enable offline image-content analysis.",
                {"available": True, "cached": False, "model": "clip-ViT-B-32"},
                status="unknown")

        from PIL import Image
        from sentence_transformers import SentenceTransformer, util
        if _clip is None:
            prev = (os.environ.get("HF_HUB_OFFLINE"), os.environ.get("TRANSFORMERS_OFFLINE"))
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["TRANSFORMERS_OFFLINE"] = "1"
            try:
                _clip = SentenceTransformer("clip-ViT-B-32")
            except Exception:
                return self._result(
                    f"{self.name_en}: one-time model download needed",
                    "CLIP weights not available offline yet.",
                    {"available": True, "cached": False}, status="unknown")
            finally:
                for k, v in zip(("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"), prev):
                    os.environ[k] = v if v is not None else os.environ.pop(k, "")

        img_emb = _clip.encode(Image.open(path))
        txt_emb = _clip.encode(_ALL)
        sims = util.cos_sim(img_emb, txt_emb)[0]
        scored = {label: round(float(s), 3) for label, s in zip(_ALL, sims)}

        scene = max(_SCENES, key=lambda l: scored[l])
        objects = [
            {"class": _label_to_class(l), "label": l, "confidence": scored[l]}
            for l in _OBJECTS if scored[l] >= _OBJECT_THRESHOLD
        ]
        cars = sorted(
            ({"brand": l.replace("a ", "").replace(" car", ""), "confidence": scored[l]}
             for l in _CAR_BRANDS if scored[l] >= _BRAND_THRESHOLD),
            key=lambda d: d["confidence"], reverse=True)[:3]
        brands = sorted(
            ({"brand": l, "confidence": scored[l]}
             for l in _BRANDS if scored[l] >= _BRAND_THRESHOLD),
            key=lambda d: d["confidence"], reverse=True)[:4]

        data = {
            "scene": {"label": scene, "confidence": scored[scene]},
            "objects": sorted(objects, key=lambda d: d["confidence"], reverse=True),
            "car_brand_guesses": cars,
            "brand_guesses": brands,
            "method": "CLIP ViT-B-32 zero-shot (local); confidences are cosine "
                      "similarities, not a trained detector",
            "upgrade": "Install ultralytics (YOLOv8) for bounding-box object/car "
                       "detection; insightface for face identity.",
        }
        obj_txt = ", ".join(o["class"] for o in data["objects"][:4]) or "none above threshold"
        return self._result(
            f"Scene: {scene.replace('a ', '').replace('an ', '')} — objects: {obj_txt}",
            "Zero-shot CLIP content analysis (local, free).", data, status="found")


def _label_to_class(label: str) -> str:
    l = label.lower()
    if "group" in l:
        return "people_group"
    if "person" in l or "selfie" in l or "child" in l:
        return "person"
    if "several cars" in l:
        return "cars"
    if "car" in l:
        return "car"
    if "food" in l:
        return "food"
    if "weapon" in l:
        return "weapon"
    if "document" in l or "screenshot" in l:
        return "document"
    if "pet" in l or "animal" in l:
        return "animal"
    if "bicycle" in l or "motorcycle" in l:
        return "two_wheeler"
    return l


# ─────────────────────────────────────────────────────────────────────────────
#  Location intelligence — real EXIF GPS extraction (no network)
# ─────────────────────────────────────────────────────────────────────────────
def _ratio_to_float(value) -> float:
    try:
        return float(value.num) / float(value.den)   # exifread Ratio
    except AttributeError:
        try:
            return float(value[0]) / float(value[1])  # (num, den) tuple
        except Exception:
            return float(value)


def _dms_to_decimal(dms, ref) -> float | None:
    """Convert (deg, min, sec) + hemisphere ref to signed decimal degrees."""
    try:
        d, m, s = (_ratio_to_float(x) for x in dms)
    except Exception:
        return None
    dec = d + m / 60.0 + s / 3600.0
    if str(ref or "").upper() in ("S", "W"):
        dec = -dec
    return round(dec, 6)


def _gps_from_exifread(path: str) -> dict:
    import exifread
    with open(path, "rb") as fh:
        tags = exifread.process_file(fh, details=False)
    out: dict = {}
    lat = tags.get("GPS GPSLatitude")
    lat_ref = tags.get("GPS GPSLatitudeRef")
    lon = tags.get("GPS GPSLongitude")
    lon_ref = tags.get("GPS GPSLongitudeRef")
    if lat and lon:
        la = _dms_to_decimal(lat.values, str(lat_ref))
        lo = _dms_to_decimal(lon.values, str(lon_ref))
        if la is not None and lo is not None:
            out["lat"], out["lon"] = la, lo
    if tags.get("GPS GPSAltitude"):
        out["altitude_m"] = round(_ratio_to_float(tags["GPS GPSAltitude"].values[0]), 1)
    for key, dest in (("Image Make", "camera_make"), ("Image Model", "camera_model"),
                      ("EXIF DateTimeOriginal", "captured_at")):
        if tags.get(key):
            out[dest] = str(tags[key]).strip()
    return out


def _gps_from_exif_dict(exif: dict) -> dict:
    """Parse a pre-extracted EXIF dict (Pillow-style GPSInfo) — for offline tests."""
    out: dict = {}
    gps = exif.get("GPSInfo") or exif.get("gps") or {}
    # Pillow numeric GPS keys: 1=LatRef 2=Lat 3=LonRef 4=Lon 6=Alt
    lat = gps.get(2) or gps.get("GPSLatitude")
    lat_ref = gps.get(1) or gps.get("GPSLatitudeRef")
    lon = gps.get(4) or gps.get("GPSLongitude")
    lon_ref = gps.get(3) or gps.get("GPSLongitudeRef")
    if lat and lon:
        la, lo = _dms_to_decimal(lat, lat_ref), _dms_to_decimal(lon, lon_ref)
        if la is not None and lo is not None:
            out["lat"], out["lon"] = la, lo
    for key, dest in (("Make", "camera_make"), ("Model", "camera_model"),
                      ("DateTimeOriginal", "captured_at")):
        if exif.get(key):
            out[dest] = str(exif[key]).strip()
    return out


class LocationIntelligenceExtractor(BaseAnalyzer):
    id = "location_intelligence_extractor"
    task = "media_geo"
    name_en = "Location Intelligence Extractor (EXIF GPS)"
    name_ar = "مستخرج موقع الصورة (GPS من EXIF)"
    requires = ("exifread",)
    category = "image"

    def analyze(self, payload) -> dict:
        data: dict = {}
        if isinstance(payload, dict) and isinstance(payload.get("exif"), dict):
            data = _gps_from_exif_dict(payload["exif"])
        else:
            path = _image_path(payload)
            if not path or not os.path.isfile(path):
                return self._result("No image", "Provide a readable image file path "
                                    "or an {'exif': {...}} payload.", status="unknown")
            try:
                data = _gps_from_exifread(path)
            except Exception as exc:
                return self._result("EXIF read failed", str(exc)[:160], status="error")

        if "lat" in data and "lon" in data:
            data["maps_url"] = f"https://www.openstreetmap.org/?mlat={data['lat']}&mlon={data['lon']}#map=16/{data['lat']}/{data['lon']}"
            data["has_gps"] = True
            cam = data.get("camera_model") or data.get("camera_make") or "unknown camera"
            return self._result(
                f"GPS: {data['lat']}, {data['lon']}",
                f"Coordinates from EXIF ({cam}). Open the OSM link or feed the Geo "
                "Board for reverse geocoding.",
                data, status="found")
        # no GPS but maybe camera/time metadata
        data["has_gps"] = False
        if data.get("camera_make") or data.get("captured_at"):
            return self._result(
                "No GPS, but camera/time metadata present",
                f"Camera: {data.get('camera_make','?')} {data.get('camera_model','')}; "
                f"captured: {data.get('captured_at','?')}.",
                data, status="found")
        return self._result(
            "No GPS in this image",
            "The photo carries no embedded GPS EXIF (common — many platforms strip it).",
            data, status="not_found")


ANALYZERS = [
    ImageContentAnalyzerPro,
    LocationIntelligenceExtractor,
]
