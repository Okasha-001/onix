"""Shared, cache-gated CLIP (ViT-B-32) loader so every CLIP analyzer reuses one
in-process model instead of loading its own copy. Free / local / keyless."""
from __future__ import annotations

import os

_model = None


def is_cached() -> bool:
    """True if the free CLIP weights are already on disk (never downloads)."""
    try:
        from core.ai.analyzers.heavy_analyzers import CLIPImageTagger
        return CLIPImageTagger._is_cached()
    except Exception:
        return False


def load():
    """Return the shared SentenceTransformer CLIP model, or None if unavailable.
    Never triggers a network download (offline env is forced)."""
    global _model
    if _model is not None:
        return _model
    prev = (os.environ.get("HF_HUB_OFFLINE"), os.environ.get("TRANSFORMERS_OFFLINE"))
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    try:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer("clip-ViT-B-32")
    except Exception:
        _model = None
    finally:
        for k, v in zip(("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"), prev):
            if v is not None:
                os.environ[k] = v
            else:
                os.environ.pop(k, "")
    return _model
