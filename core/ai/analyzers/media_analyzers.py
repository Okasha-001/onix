"""Image analyzers: EXIF/GPS metadata and face presence (no cloud, no key)."""
from __future__ import annotations

from core.ai.analyzers import BaseAnalyzer


def _image_path(payload) -> str:
    if isinstance(payload, str):
        return payload
    if isinstance(payload, dict):
        return str(payload.get("image_path") or payload.get("path") or payload.get("url") or "")
    return ""


class ImageExifAnalyzer(BaseAnalyzer):
    id = "image_exif"
    task = "image_metadata"
    name_en = "Image EXIF / GPS Analyzer"
    name_ar = "محلل بيانات الصورة وموقعها"
    requires = ("PIL",)
    category = "image"

    def analyze(self, payload) -> dict:
        from PIL import Image, ExifTags

        path = _image_path(payload)
        if not path:
            return self._result("No image path", "Provide an image file path.", status="unknown")
        img = Image.open(path)
        raw = getattr(img, "_getexif", lambda: None)() or {}
        tagged = {ExifTags.TAGS.get(k, k): v for k, v in raw.items()}

        gps = tagged.get("GPSInfo")
        coords = self._gps_to_decimal(gps) if gps else None
        interesting = {
            k: str(tagged.get(k)) for k in ("Make", "Model", "DateTimeOriginal", "Software")
            if tagged.get(k)
        }
        desc = " | ".join(f"{k}: {v}" for k, v in interesting.items()) or "No camera EXIF found"
        if coords:
            desc = f"GPS: {coords[0]:.5f}, {coords[1]:.5f} | " + desc
        return self._result(
            "GPS location found in image" if coords else "Image metadata read",
            desc,
            {"gps": coords, "camera": interesting, "has_exif": bool(raw),
             "size": list(img.size)},
        )

    @staticmethod
    def _gps_to_decimal(gps: dict):
        from PIL.ExifTags import GPSTAGS

        try:
            g = {GPSTAGS.get(k, k): v for k, v in gps.items()}

            def conv(dms, ref):
                d = float(dms[0]); m = float(dms[1]); s = float(dms[2])
                val = d + m / 60.0 + s / 3600.0
                return -val if ref in ("S", "W") else val

            lat = conv(g["GPSLatitude"], g.get("GPSLatitudeRef", "N"))
            lon = conv(g["GPSLongitude"], g.get("GPSLongitudeRef", "E"))
            return [round(lat, 6), round(lon, 6)]
        except Exception:
            return None


class FaceCountAnalyzer(BaseAnalyzer):
    id = "face_count"
    task = "image_faces"
    name_en = "Face Presence Detector"
    name_ar = "كاشف وجود الوجوه"
    requires = ("cv2",)
    category = "image"

    def analyze(self, payload) -> dict:
        import cv2

        path = _image_path(payload)
        if not path:
            return self._result("No image path", "Provide an image file path.", status="unknown")
        img = cv2.imread(path)
        if img is None:
            return self._result("Could not read image", f"Path not a readable image: {path}",
                                status="unknown")
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        cascade = cv2.CascadeClassifier(cascade_path)
        if cascade.empty():
            return self._result("Face cascade unavailable",
                                "OpenCV haar cascade not found in this build.", status="unknown")
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
        n = len(faces)
        return self._result(
            f"{n} face(s) detected",
            "Counts faces only — no identification is performed.",
            {"face_count": n, "boxes": [[int(x), int(y), int(w), int(h)] for (x, y, w, h) in faces]},
        )


ANALYZERS = [
    ImageExifAnalyzer,
    FaceCountAnalyzer,
]
