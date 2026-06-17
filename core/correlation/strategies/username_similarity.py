"""
Username similarity strategy.
"""
from __future__ import annotations

from core.intelligence.similarity_metrics import levenshtein


def username_similarity_score(left: str, right: str) -> float:
    a = (left or "").strip().lower()
    b = (right or "").strip().lower()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    distance = levenshtein(a, b)
    max_len = max(len(a), len(b))
    if max_len == 0:
        return 0.0
    return max(0.0, 1.0 - (distance / max_len))
