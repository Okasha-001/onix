"""
Confidence calculator with weighted factors and clamping.
"""
from __future__ import annotations


class ConfidenceCalculator:
    def calculate(self, factors: list[tuple[float, float]], penalties: list[float] | None = None) -> float:
        total = 0.0
        for weight, score in factors:
            total += float(weight) * float(score)
        for penalty in penalties or []:
            total -= float(penalty)
        return max(0.0, min(1.0, total))
