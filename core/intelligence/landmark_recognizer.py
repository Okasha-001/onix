"""
ONIX — Landmark & Scene Recognizer (CLIP zero-shot)
===================================================

Image → *what it is* (scene type) **and** *which famous landmark* it shows, with
the landmark's real city/country/coordinates — turning a photo into a
geolocation pivot. Strong on **Egyptian and Arab** landmarks (the catalog below)
plus major world ones.

Real AI: local CLIP ViT-B-32 zero-shot (the same free model used elsewhere). No
training needed — CLIP matches the image against descriptive text prompts. The
landmark catalog is a curated reference dataset (name/type/city/country/coords),
not fabricated output: a match only fires above a confidence threshold, and the
geo it returns is the *catalogued* location of the recognised landmark.
"""
from __future__ import annotations

# Curated landmark dataset — (name, type, city, country, lat, lon, clip_prompt).
# Egypt + the Arab world first (the tool's focus), then global anchors.
LANDMARKS: list[dict] = [
    # ── Egypt ──
    {"name": "Pyramids of Giza", "type": "pyramid", "city": "Giza", "country": "Egypt",
     "lat": 29.9792, "lon": 31.1342, "prompt": "the Great Pyramids of Giza in Egypt"},
    {"name": "Great Sphinx of Giza", "type": "monument", "city": "Giza", "country": "Egypt",
     "lat": 29.9753, "lon": 31.1376, "prompt": "the Great Sphinx of Giza"},
    {"name": "Cairo Tower", "type": "tower", "city": "Cairo", "country": "Egypt",
     "lat": 30.0459, "lon": 31.2243, "prompt": "the Cairo Tower in Egypt"},
    {"name": "Muhammad Ali Mosque (Citadel)", "type": "mosque", "city": "Cairo", "country": "Egypt",
     "lat": 30.0287, "lon": 31.2599, "prompt": "the Muhammad Ali Mosque at the Cairo Citadel"},
    {"name": "Khan el-Khalili", "type": "market", "city": "Cairo", "country": "Egypt",
     "lat": 30.0477, "lon": 31.2622, "prompt": "the Khan el-Khalili bazaar in old Cairo"},
    {"name": "Karnak Temple", "type": "temple", "city": "Luxor", "country": "Egypt",
     "lat": 25.7188, "lon": 32.6573, "prompt": "the Karnak Temple columns in Luxor"},
    {"name": "Abu Simbel", "type": "temple", "city": "Aswan", "country": "Egypt",
     "lat": 22.3372, "lon": 31.6258, "prompt": "the Abu Simbel temples with giant statues"},
    {"name": "Bibliotheca Alexandrina", "type": "building", "city": "Alexandria", "country": "Egypt",
     "lat": 31.2089, "lon": 29.9092, "prompt": "the Bibliotheca Alexandrina library"},
    {"name": "Citadel of Qaitbay", "type": "fortress", "city": "Alexandria", "country": "Egypt",
     "lat": 31.2139, "lon": 29.8853, "prompt": "the Citadel of Qaitbay on the Alexandria seafront"},
    # ── Arab world ──
    {"name": "Kaaba (Masjid al-Haram)", "type": "mosque", "city": "Mecca", "country": "Saudi Arabia",
     "lat": 21.4225, "lon": 39.8262, "prompt": "the Kaaba in the Grand Mosque of Mecca"},
    {"name": "Al-Masjid an-Nabawi", "type": "mosque", "city": "Medina", "country": "Saudi Arabia",
     "lat": 24.4672, "lon": 39.6111, "prompt": "the Prophet's Mosque in Medina with the green dome"},
    {"name": "Kingdom Centre", "type": "skyscraper", "city": "Riyadh", "country": "Saudi Arabia",
     "lat": 24.7114, "lon": 46.6745, "prompt": "the Kingdom Centre tower in Riyadh"},
    {"name": "Burj Khalifa", "type": "skyscraper", "city": "Dubai", "country": "UAE",
     "lat": 25.1972, "lon": 55.2744, "prompt": "the Burj Khalifa, the tallest skyscraper, in Dubai"},
    {"name": "Burj Al Arab", "type": "skyscraper", "city": "Dubai", "country": "UAE",
     "lat": 25.1412, "lon": 55.1853, "prompt": "the sail-shaped Burj Al Arab hotel in Dubai"},
    {"name": "Sheikh Zayed Grand Mosque", "type": "mosque", "city": "Abu Dhabi", "country": "UAE",
     "lat": 24.4128, "lon": 54.4748, "prompt": "the white Sheikh Zayed Grand Mosque in Abu Dhabi"},
    {"name": "Petra", "type": "ruins", "city": "Ma'an", "country": "Jordan",
     "lat": 30.3285, "lon": 35.4444, "prompt": "the rock-cut Treasury at Petra in Jordan"},
    {"name": "Dome of the Rock", "type": "mosque", "city": "Jerusalem", "country": "Palestine",
     "lat": 31.7781, "lon": 35.2354, "prompt": "the golden Dome of the Rock in Jerusalem"},
    {"name": "Hassan II Mosque", "type": "mosque", "city": "Casablanca", "country": "Morocco",
     "lat": 33.6086, "lon": -7.6326, "prompt": "the Hassan II Mosque by the sea in Casablanca"},
    {"name": "Carthage Ruins", "type": "ruins", "city": "Tunis", "country": "Tunisia",
     "lat": 36.8525, "lon": 10.3233, "prompt": "the ancient Roman ruins of Carthage in Tunisia"},
    # ── World anchors (so non-Arab photos still resolve, not forced) ──
    {"name": "Eiffel Tower", "type": "tower", "city": "Paris", "country": "France",
     "lat": 48.8584, "lon": 2.2945, "prompt": "the Eiffel Tower in Paris"},
    {"name": "Colosseum", "type": "ruins", "city": "Rome", "country": "Italy",
     "lat": 41.8902, "lon": 12.4922, "prompt": "the Roman Colosseum"},
    {"name": "Big Ben", "type": "tower", "city": "London", "country": "UK",
     "lat": 51.5007, "lon": -0.1246, "prompt": "Big Ben and the Houses of Parliament in London"},
    {"name": "Statue of Liberty", "type": "monument", "city": "New York", "country": "USA",
     "lat": 40.6892, "lon": -74.0445, "prompt": "the Statue of Liberty"},
    {"name": "Taj Mahal", "type": "monument", "city": "Agra", "country": "India",
     "lat": 27.1751, "lon": 78.0421, "prompt": "the white marble Taj Mahal"},
    {"name": "Hagia Sophia", "type": "mosque", "city": "Istanbul", "country": "Turkey",
     "lat": 41.0086, "lon": 28.9802, "prompt": "the Hagia Sophia in Istanbul"},
    {"name": "Sydney Opera House", "type": "building", "city": "Sydney", "country": "Australia",
     "lat": -33.8568, "lon": 151.2153, "prompt": "the Sydney Opera House"},
]

# General scene/type prompts (what kind of place is it) — answered even when no
# specific landmark matches.
SCENE_TYPES: list[tuple[str, str]] = [
    ("mosque", "a photo of a mosque with minarets"),
    ("church", "a photo of a church or cathedral"),
    ("temple", "a photo of an ancient temple"),
    ("pyramid", "a photo of a pyramid"),
    ("skyscraper", "a photo of a modern skyscraper city skyline"),
    ("desert", "a photo of a desert landscape with sand dunes"),
    ("beach", "a photo of a beach and sea"),
    ("street", "a photo of a busy city street"),
    ("market", "a photo of an outdoor market or bazaar (souk)"),
    ("palace", "a photo of a palace"),
    ("museum", "a photo of a museum interior"),
    ("stadium", "a photo of a sports stadium"),
    ("monument", "a photo of a statue or monument"),
    ("mountains", "a photo of mountains"),
    ("indoor room", "a photo of an indoor room"),
]

_LANDMARK_THRESHOLD = 0.26   # CLIP ViT-B-32 cosine; tuned to avoid false matches


def recognize(image_path: str) -> dict:
    """Classify an image to (scene type, best-matching famous landmark + geo).
    Returns a dict with ``available``/``cached`` flags when CLIP isn't ready."""
    import os
    if not image_path or not os.path.isfile(image_path):
        return {"ok": False, "error": "no_image", "available": True}

    from core.ai import clip_loader
    if not clip_loader.is_cached():
        return {"ok": False, "cached": False, "available": True,
                "hint": "Free CLIP ViT-B-32 not downloaded yet (one-time)."}
    model = clip_loader.load()
    if model is None:
        return {"ok": False, "cached": False, "available": True,
                "hint": "CLIP weights unavailable offline."}

    from PIL import Image
    from sentence_transformers import util

    img = model.encode(Image.open(image_path))
    lm_prompts = [lm["prompt"] for lm in LANDMARKS]
    sc_labels = [s[0] for s in SCENE_TYPES]
    sc_prompts = [s[1] for s in SCENE_TYPES]

    lm_sims = util.cos_sim(img, model.encode(lm_prompts))[0]
    sc_sims = util.cos_sim(img, model.encode(sc_prompts))[0]

    # best scene type
    sc_idx = int(max(range(len(sc_labels)), key=lambda i: float(sc_sims[i])))
    scene = {"type": sc_labels[sc_idx], "confidence": round(float(sc_sims[sc_idx]), 3)}

    # best landmark (only if confident enough)
    lm_idx = int(max(range(len(LANDMARKS)), key=lambda i: float(lm_sims[i])))
    lm_conf = round(float(lm_sims[lm_idx]), 3)
    landmark = None
    if lm_conf >= _LANDMARK_THRESHOLD:
        lm = LANDMARKS[lm_idx]
        landmark = {**{k: lm[k] for k in ("name", "type", "city", "country", "lat", "lon")},
                    "confidence": lm_conf,
                    "maps": f"https://www.google.com/maps?q={lm['lat']},{lm['lon']}"}

    # a short ranked shortlist for transparency
    ranked = sorted(
        ({"name": LANDMARKS[i]["name"], "confidence": round(float(lm_sims[i]), 3)}
         for i in range(len(LANDMARKS))),
        key=lambda d: d["confidence"], reverse=True)[:5]

    return {"ok": True, "scene": scene, "landmark": landmark, "shortlist": ranked,
            "method": "CLIP ViT-B-32 zero-shot (local); confidence = cosine similarity"}
