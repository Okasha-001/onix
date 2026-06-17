"""
Online weight optimizer for scoring strategies.
"""
from __future__ import annotations

import json
from pathlib import Path


class LearningFeedback:
    def __init__(self, path: Path | None = None):
        if path is None:
            from core.config.settings import DATA_DIR

            path = DATA_DIR / "learning" / "strategy_weights.json"
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._weights = self._load()

    def update(self, strategy: str, prediction: float, outcome: float, learning_rate: float = 0.1) -> float:
        old_weight = float(self._weights.get(strategy, 0.5))
        new_weight = old_weight + learning_rate * (float(outcome) - float(prediction))
        clipped = max(0.05, min(1.0, new_weight))
        self._weights[strategy] = round(clipped, 4)
        self._save()
        return self._weights[strategy]

    def get_weight(self, strategy: str, default: float = 0.5) -> float:
        return float(self._weights.get(strategy, default))

    def all_weights(self) -> dict[str, float]:
        return dict(self._weights)

    def _load(self) -> dict[str, float]:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save(self) -> None:
        self.path.write_text(json.dumps(self._weights, indent=2), encoding="utf-8")
