"""
Adaptive scoring weights powered by learning feedback.
"""
from __future__ import annotations

from core.memory.learning_feedback import LearningFeedback


class WeightOptimizer:
    def __init__(self):
        self._feedback = LearningFeedback()

    def get_weights(self) -> dict[str, float]:
        source = self._feedback.get_weight("source_trust", 0.6)
        candidate = self._feedback.get_weight("candidate_confidence", 0.4)
        total = source + candidate
        if total <= 0:
            return {"source_trust": 0.6, "candidate_confidence": 0.4}
        return {
            "source_trust": source / total,
            "candidate_confidence": candidate / total,
        }

    def learn(self, prediction: float, outcome: float) -> dict[str, float]:
        self._feedback.update("source_trust", prediction, outcome, learning_rate=0.05)
        self._feedback.update("candidate_confidence", prediction, outcome, learning_rate=0.05)
        return self.get_weights()
