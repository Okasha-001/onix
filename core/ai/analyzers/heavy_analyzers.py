"""
Heavy, optional, free/OSS models with graceful degradation.

These need a one-time model download but require NO API key and run fully
locally. To avoid the classic "froze on first use while downloading 1GB"
problem, each one refuses to auto-download: it only runs if the model is
already cached, otherwise it returns a clear "needs one-time download" result.
Nothing here freezes the app and nothing fabricates output.
"""
from __future__ import annotations

import os

from core.ai.analyzers import BaseAnalyzer

# Generic OSINT-relevant concepts for zero-shot image tagging.
_CLIP_LABELS = [
    "a person", "a group of people", "a crowd", "a selfie", "a child",
    "an outdoor scene", "an indoor scene", "a street", "a building", "a beach",
    "a car", "a weapon", "a military uniform", "a flag", "a document or text",
    "a screenshot", "food", "a landscape", "a logo", "a protest",
]

_clip_model = None


def _image_path(payload) -> str:
    if isinstance(payload, str):
        return payload
    if isinstance(payload, dict):
        return str(payload.get("image_path") or payload.get("path") or "")
    return ""


def _media_path(payload) -> str:
    if isinstance(payload, str):
        return payload
    if isinstance(payload, dict):
        return str(payload.get("audio_path") or payload.get("video_path")
                   or payload.get("path") or "")
    return ""


class CLIPImageTagger(BaseAnalyzer):
    id = "clip_image_tags"
    task = "image_content"
    name_en = "CLIP Image Content Tagger"
    name_ar = "وصف محتوى الصورة CLIP"
    requires = ("sentence_transformers", "PIL")
    category = "image"

    def analyze(self, payload) -> dict:
        global _clip_model
        path = _image_path(payload)
        if not path:
            return self._result("No image path", "Provide an image file path.", status="unknown")

        # Bulletproof: if the model is not already cached, never import torch or
        # attempt a load — return needs-download instantly. This is what keeps
        # the app from freezing on a multi-hundred-MB first-use download.
        if _clip_model is None and not self._is_cached():
            return self._needs_download("clip-ViT-B-32")

        from PIL import Image
        from sentence_transformers import SentenceTransformer, util

        if _clip_model is None:
            prev = (os.environ.get("HF_HUB_OFFLINE"), os.environ.get("TRANSFORMERS_OFFLINE"))
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["TRANSFORMERS_OFFLINE"] = "1"
            try:
                _clip_model = SentenceTransformer("clip-ViT-B-32")
            except Exception:
                return self._needs_download("clip-ViT-B-32")
            finally:
                self._restore(prev)

        img_emb = _clip_model.encode(Image.open(path))
        txt_emb = _clip_model.encode(_CLIP_LABELS)
        sims = util.cos_sim(img_emb, txt_emb)[0]
        ranked = sorted(
            ({"label": l, "score": round(float(s), 3)} for l, s in zip(_CLIP_LABELS, sims)),
            key=lambda d: d["score"], reverse=True,
        )[:8]
        top = ", ".join(f"{r['label']} ({r['score']})" for r in ranked[:4])
        return self._result("Image content: " + top, "Zero-shot CLIP tags (local).",
                            {"tags": ranked})

    @staticmethod
    def _is_cached() -> bool:
        """True only if the CLIP weights are already on disk (no download)."""
        home = os.path.expanduser("~")
        hf = os.environ.get("HF_HOME") or os.path.join(home, ".cache", "huggingface")
        st = os.environ.get("SENTENCE_TRANSFORMERS_HOME") or os.path.join(
            home, ".cache", "torch", "sentence_transformers"
        )
        candidates = [
            os.path.join(hf, "hub", "models--sentence-transformers--clip-ViT-B-32"),
            os.path.join(st, "sentence-transformers_clip-ViT-B-32"),
            os.path.join(st, "clip-ViT-B-32"),
        ]
        return any(os.path.isdir(p) for p in candidates)

    @staticmethod
    def _restore(prev):
        for key, val in zip(("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"), prev):
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val

    def _needs_download(self, model_name: str) -> dict:
        return self._result(
            f"{self.name_en}: one-time model download needed",
            f"Free/OSS model '{model_name}' is not cached yet. Pre-download it once "
            "(no API key) to enable offline image tagging.",
            {"available": True, "cached": False, "model": model_name},
            status="unknown",
        )


class WhisperTranscriber(BaseAnalyzer):
    id = "whisper_transcribe"
    task = "speech_to_text"
    name_en = "Whisper Audio/Video Transcriber"
    name_ar = "تفريغ الصوت والفيديو Whisper"
    requires = ("whisper",)
    category = "media"

    def analyze(self, payload) -> dict:
        import whisper

        path = _media_path(payload)
        if not path:
            return self._result("No media path", "Provide an audio/video file path.", status="unknown")

        name = "base"
        cache = os.path.join(os.path.expanduser("~"), ".cache", "whisper")
        if not os.path.exists(os.path.join(cache, f"{name}.pt")):
            return self._result(
                f"{self.name_en}: one-time model download needed",
                f"Whisper '{name}' model is not cached. Pre-download once to enable offline "
                "Arabic/English transcription (free, no key).",
                {"available": True, "cached": False, "model": name},
                status="unknown",
            )
        model = whisper.load_model(name)
        res = model.transcribe(path)
        text = (res.get("text") or "").strip()
        return self._result(
            f"Transcribed ({res.get('language', '?')})",
            text[:280] + ("…" if len(text) > 280 else ""),
            {"language": res.get("language"), "text": text,
             "segments": len(res.get("segments", []))},
        )


class CamelArabicNLP(BaseAnalyzer):
    id = "camel_arabic_nlp"
    task = "arabic_nlp"
    name_en = "CAMeL Arabic NLP"
    name_ar = "تحليل عربي CAMeL"
    requires = ("camel_tools",)

    def analyze(self, payload) -> dict:
        from core.ai.analyzers.text_analyzers import _text

        text = _text(payload)
        if not text.strip():
            return self._result("No text", "Provide Arabic text.", status="unknown")
        try:
            from camel_tools.dialectid import DialectIdentifier

            did = DialectIdentifier.pretrained()
            pred = did.predict([text])[0]
            top = getattr(pred, "top", None) or (pred[0] if pred else "unknown")
            return self._result(f"CAMeL dialect: {top}", "CAMeL Tools dialect identification.",
                                {"dialect": str(top)})
        except Exception:
            return self._result(
                f"{self.name_en}: one-time data download needed",
                "CAMeL Tools is installed but its data is not downloaded. Run "
                "`camel_data -i defaults` once (free) to enable Arabic NLP.",
                {"available": True, "data": False}, status="unknown",
            )


ANALYZERS = [
    CLIPImageTagger,
    WhisperTranscriber,
    CamelArabicNLP,
]
