"""
Confidence scoring for normalized ONIX results.
"""
from __future__ import annotations

from core.scoring.confidence_calculator import ConfidenceCalculator
from core.scoring.contradiction_detector import ContradictionDetector
from core.scoring.weight_optimizer import WeightOptimizer
from core.schema.unified_result import ConfidenceFactor, UnifiedResult


class ScoringRouter:
    SOURCE_TRUST = {
        "github": 0.85,
        "instagram": 0.65,
        "facebook": 0.60,
        "tiktok": 0.55,
        "youtube": 0.70,
    }

    def __init__(self):
        self._calculator = ConfidenceCalculator()
        self._contradictions = ContradictionDetector()
        self._optimizer = WeightOptimizer()

    def score(self, results: list[UnifiedResult]) -> list[UnifiedResult]:
        dynamic_weights = self._optimizer.get_weights()
        source_weight = dynamic_weights["source_trust"]
        candidate_weight = dynamic_weights["candidate_confidence"]
        for result in results:
            source_score = self.SOURCE_TRUST.get(result.source.lower(), 0.5)
            candidate_score = float(result.metadata.get("candidate_confidence", 0.5))
            contradiction_signals = self._contradictions.detect(result)
            penalties = [signal["penalty"] for signal in contradiction_signals]
            final_score = self._calculator.calculate(
                factors=[
                    (source_weight, source_score),
                    (candidate_weight, candidate_score),
                ],
                penalties=penalties,
            )
            factors = [
                ConfidenceFactor(factor="source_trust", weight=source_weight, score=source_score),
                ConfidenceFactor(factor="candidate_confidence", weight=candidate_weight, score=candidate_score),
            ]
            for signal in contradiction_signals:
                factors.append(
                    ConfidenceFactor(
                        factor=f"{signal['type']}_penalty",
                        weight=-1.0,
                        score=signal["penalty"],
                    )
                )
            result.with_confidence(final_score, factors)
        return results
