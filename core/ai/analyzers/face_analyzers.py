"""
ONIX — Face intelligence analyzers (real neural face recognition, optional)
===========================================================================

Genuine deep-learning face analysis via **insightface** (free / OSS, ONNX
models, fully local — no API key, no cloud). Optional + graceful: if
``insightface``/``onnxruntime`` are not installed the analyzers report
"not installed" and the tool keeps working; if installed but the model pack
is not downloaded yet they return a clear "one-time download needed" result
(cache-gated like CLIP — never a silent multi-hundred-MB inline download).

Authorized-use note: face matching compares two operator-supplied images;
ONIX does not bundle or scrape face databases.
"""
from __future__ import annotations

import os
from typing import Any

from core.ai.analyzers import BaseAnalyzer

MODEL_PACK = os.environ.get("ONIX_FACE_MODEL", "buffalo_l")

# Cosine-similarity thresholds for ArcFace embeddings (buffalo_l).
SAME_PERSON = 0.50
POSSIBLE_MATCH = 0.35

_app = None


def _model_dir() -> str:
    root = os.environ.get("INSIGHTFACE_HOME") or os.path.join(
        os.path.expanduser("~"), ".insightface")
    return os.path.join(root, "models", MODEL_PACK)


def _is_cached() -> bool:
    """True only if the ONNX model pack is already on disk (no download)."""
    return os.path.isdir(_model_dir())


def _get_app():
    """Lazy CPU FaceAnalysis app (insightface)."""
    global _app
    if _app is None:
        from insightface.app import FaceAnalysis
        _app = FaceAnalysis(name=MODEL_PACK, providers=["CPUExecutionProvider"])
        _app.prepare(ctx_id=-1, det_size=(640, 640))
    return _app


def _image_path(payload: Any, *keys: str) -> str:
    if isinstance(payload, str):
        return payload
    if isinstance(payload, dict):
        for k in keys + ("image_path", "path"):
            v = payload.get(k)
            if isinstance(v, str) and v:
                return v
    return ""


def _read_image(path: str):
    import cv2
    img = cv2.imread(path)
    return img


class _FaceBase(BaseAnalyzer):
    kind = "ml"
    category = "image"
    requires = ("insightface", "onnxruntime", "cv2", "numpy")

    def _gate(self) -> dict | None:
        if not _is_cached():
            return self._result(
                f"{self.name_en}: one-time model download needed",
                f"Free/OSS face model pack '{MODEL_PACK}' is not downloaded yet "
                f"(expected at {_model_dir()}). Pre-download it once to enable "
                "fully-local face analysis.",
                {"available": True, "cached": False, "model": MODEL_PACK},
                status="unknown",
            )
        return None

    def _faces(self, path: str) -> list | None:
        img = _read_image(path)
        if img is None:
            return None
        return _get_app().get(img)


class FaceMatchAnalyzer(_FaceBase):
    id = "face_match"
    task = "image_faces"
    name_en = "Face Match (ArcFace)"
    name_ar = "مطابقة الوجوه"

    def analyze(self, payload) -> dict:
        gate = self._gate()
        if gate:
            return gate
        a = _image_path(payload.get("a") if isinstance(payload, dict) else None) or \
            _image_path(payload, "a", "image_a", "first")
        b = _image_path(payload.get("b") if isinstance(payload, dict) else None) or \
            _image_path(payload, "b", "image_b", "second")
        if not a or not b or a == b:
            return self._result(
                "Two image paths required",
                "Provide {'a': <image path>, 'b': <image path>} to compare faces.",
                status="unknown")

        import numpy as np
        faces_a, faces_b = self._faces(a), self._faces(b)
        if faces_a is None or faces_b is None:
            return self._result("Image unreadable", f"Could not read: {a if faces_a is None else b}",
                                status="unknown")
        if not faces_a or not faces_b:
            which = "first" if not faces_a else "second"
            return self._result(f"No face detected in {which} image",
                                "Face matching needs a detectable face in both images.",
                                {"faces_a": len(faces_a), "faces_b": len(faces_b)},
                                status="not_found")

        # largest face in each image
        big = lambda fs: max(fs, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        ea, eb = big(faces_a).normed_embedding, big(faces_b).normed_embedding
        sim = float(np.dot(ea, eb))
        verdict = ("same person" if sim >= SAME_PERSON
                   else "possible match" if sim >= POSSIBLE_MATCH else "different people")
        return self._result(
            f"Face match: {verdict} (similarity {sim:.2f})",
            "ArcFace embedding cosine similarity, fully local.",
            {"similarity": round(sim, 4), "verdict": verdict,
             "faces_in_a": len(faces_a), "faces_in_b": len(faces_b),
             "thresholds": {"same_person": SAME_PERSON, "possible": POSSIBLE_MATCH}},
        )


class FaceProfileAnalyzer(_FaceBase):
    id = "face_profile"
    task = "image_faces"
    name_en = "Face Profile (detect + attributes)"
    name_ar = "تحليل الوجوه في صورة"

    def analyze(self, payload) -> dict:
        gate = self._gate()
        if gate:
            return gate
        path = _image_path(payload)
        if not path:
            return self._result("No image path", "Provide an image file path.",
                                status="unknown")
        faces = self._faces(path)
        if faces is None:
            return self._result("Image unreadable", f"Could not read: {path}",
                                status="unknown")
        if not faces:
            return self._result("No faces detected", "Neural detector found no faces.",
                                {"faces": 0}, status="not_found")
        out = []
        for f in faces[:20]:
            sex = getattr(f, "sex", None) or ("M" if getattr(f, "gender", 1) == 1 else "F")
            out.append({
                "bbox": [round(float(x), 1) for x in f.bbox],
                "detection_score": round(float(f.det_score), 3),
                "age_estimate": int(getattr(f, "age", 0) or 0),
                "sex_estimate": str(sex),
            })
        desc = "; ".join(f"~{f['age_estimate']}y {f['sex_estimate']}" for f in out[:5])
        return self._result(
            f"{len(out)} face(s) detected — {desc}",
            "Neural face detection + age/sex estimates (local ONNX). Estimates are "
            "approximate investigative leads, not biometric facts.",
            {"faces": out, "count": len(out), "model": MODEL_PACK},
        )


ANALYZERS = [FaceMatchAnalyzer, FaceProfileAnalyzer]
