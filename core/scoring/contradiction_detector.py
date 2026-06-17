"""
Contradiction detector for normalized result metadata.
"""
from __future__ import annotations

from core.schema.unified_result import UnifiedResult


class ContradictionDetector:
    def detect(self, result: UnifiedResult) -> list[dict]:
        contradictions: list[dict] = []
        metadata = result.metadata
        if metadata.get("contradiction") is True:
            contradictions.append({"type": "explicit_flag", "severity": "high", "penalty": 0.2})
        if metadata.get("impossible_travel") is True:
            contradictions.append({"type": "impossible_travel", "severity": "high", "penalty": 0.25})
        if metadata.get("conflict_claims") is True:
            contradictions.append({"type": "conflicting_claims", "severity": "medium", "penalty": 0.15})
        return contradictions
