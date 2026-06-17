"""
ONIX — Semantic Engine (real local text embeddings, cache-gated)
================================================================

A genuinely-AI foundation: sentence-transformer embeddings (``all-MiniLM-L6-v2``,
free / keyless / offline after a one-time download) used for semantic search,
near-duplicate detection, authorship linking and entity resolution.

Cache-gated like the CLIP tagger: it NEVER auto-downloads inline (which would
freeze the app on first use). If the model is not already on disk, callers get a
clear "needs one-time download" signal and the tool keeps working without it.
"""
from __future__ import annotations

import importlib.util
import os
from functools import lru_cache

import numpy as np

MODEL_NAME = "all-MiniLM-L6-v2"
_model = None


def lib_installed() -> bool:
    return importlib.util.find_spec("sentence_transformers") is not None


def is_cached() -> bool:
    """True only if the embedding weights are already on disk (no download)."""
    home = os.path.expanduser("~")
    hf = os.environ.get("HF_HOME") or os.path.join(home, ".cache", "huggingface")
    st = os.environ.get("SENTENCE_TRANSFORMERS_HOME") or os.path.join(
        home, ".cache", "torch", "sentence_transformers"
    )
    candidates = [
        os.path.join(hf, "hub", f"models--sentence-transformers--{MODEL_NAME}"),
        os.path.join(st, f"sentence-transformers_{MODEL_NAME}"),
        os.path.join(st, MODEL_NAME),
    ]
    return any(os.path.isdir(p) for p in candidates)


def available() -> bool:
    """Usable right now (library installed AND model cached — no download)."""
    return lib_installed() and is_cached()


def _get_model():
    global _model
    if _model is None:
        prev = (os.environ.get("HF_HUB_OFFLINE"), os.environ.get("TRANSFORMERS_OFFLINE"))
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        try:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer(MODEL_NAME)
        finally:
            for key, val in zip(("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"), prev):
                if val is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = val
    return _model


def encode(texts: list[str]) -> np.ndarray:
    """L2-normalized embeddings (so cosine similarity == dot product)."""
    model = _get_model()
    embs = model.encode(list(texts), convert_to_numpy=True, normalize_embeddings=True)
    return np.atleast_2d(embs)


def cosine_matrix(embs: np.ndarray) -> np.ndarray:
    """Pairwise cosine similarity for already-normalized embeddings."""
    return embs @ embs.T


def nearest(query: str, corpus: list[str], top_k: int = 5) -> list[dict]:
    """Top-k semantically closest corpus items to ``query``."""
    if not corpus:
        return []
    q = encode([query])[0]
    mat = encode(corpus)
    sims = mat @ q
    order = np.argsort(sims)[::-1][:top_k]
    return [{"text": corpus[i], "score": round(float(sims[i]), 4), "index": int(i)}
            for i in order]


def cluster(texts: list[str], threshold: float = 0.80) -> list[list[int]]:
    """Group texts whose pairwise cosine >= ``threshold`` (union-find).

    Returns a list of index-groups. Singletons are included so every input
    maps to exactly one group.
    """
    n = len(texts)
    if n == 0:
        return []
    if n == 1:
        return [[0]]
    embs = encode(texts)
    sims = cosine_matrix(embs)
    parent = list(range(n))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for i in range(n):
        for j in range(i + 1, n):
            if sims[i, j] >= threshold:
                parent[find(i)] = find(j)

    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())


def mean_cross_similarity(group_a: list[str], group_b: list[str]) -> float:
    """Average cosine between every text in A and every text in B (0..1)."""
    if not group_a or not group_b:
        return 0.0
    ea, eb = encode(group_a), encode(group_b)
    return float(np.clip((ea @ eb.T).mean(), -1.0, 1.0))


@lru_cache(maxsize=1)
def status() -> tuple[bool, bool]:
    """(library_installed, model_cached) — for honest UI/CLI reporting."""
    return (lib_installed(), is_cached())
