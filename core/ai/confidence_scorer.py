"""
ONIX — Confidence Scorer
========================

Scores how likely a result actually relates to the target.

Two layers:

1. Per-result base score — source reliability x verification state, with a
   small boost when the target appears verbatim in the title.

2. Cross-source corroboration (stateful) — the real defence against false
   positives. A *specific* identifier (an email or phone number that is not
   the target itself) carries weight only when more than one independent
   source agrees on it. Seen once -> capped as an uncorroborated lead. Seen
   by two -> mild boost. Seen by three or more -> strong boost.

Because corroboration needs memory across results, keep ONE scorer instance
for the lifetime of a search and feed every result through it.
"""
from typing import Any, Dict

from core.intelligence.pii_regex_miner import PIIRegExMiner


# Verification states we trust enough to exempt from the singleton cap.
_HIGH_TRUST = {
    "local_authorized",
    "identity_resolution",
    "platform_verified",
    "verified",
}

# An uncorroborated specific identifier is a lead, not a conclusion.
_UNCORROBORATED_CAP = 45.0


class ConfidenceScorer:
    """Scores result confidence with cross-source corroboration."""

    def __init__(self):
        # Base reliability of sources.
        self.source_weights = {
            "HaveIBeenPwned": 1.0,
            "LeakCheck": 0.95,
            "Dehashed": 0.95,
            "GitHub": 0.9,
            "Twitter": 0.85,
            "Facebook": 0.8,
            "Instagram": 0.8,
            "LinkedIn": 0.9,
            "Gravatar": 0.95,
            "OpenStreetMap": 1.0,
        }
        self._miner = PIIRegExMiner()
        # corroboration key -> set of distinct sources that asserted it
        self._value_sources: dict[str, set[str]] = {}

    def score_result(self, result: Dict[str, Any], target: str, target_type: str) -> Dict[str, Any]:
        """Add a 'confidence' score (0-100) to the result, in place."""
        if result.get("status") != "found":
            result["confidence"] = 0
            return result

        self._base_score(result, target, target_type)
        self._apply_corroboration(result, target)
        return result

    # ------------------------------------------------------------------ #
    # Layer 1 — base score
    # ------------------------------------------------------------------ #
    def _base_score(self, result: Dict[str, Any], target: str, target_type: str) -> None:
        existing = result.get("confidence")
        if isinstance(existing, (int, float)) and existing > 0:
            if result.get("verification") in (
                "local_authorized", "identity_resolution", "platform_verified", "verified"
            ):
                result["confidence"] = round(float(existing), 1)
                return

        base_weight = self.source_weights.get(result.get("source", ""), 0.5)
        score = base_weight * 100

        verification = result.get("verification", "unverified")
        if verification == "unverified":
            score *= 0.6
        elif verification == "dead_link":
            score *= 0.3
        elif verification == "manual_review":
            score = min(score * 0.45, 35)
        elif verification == "candidate_only":
            score = min(score * 0.25, 20)
        elif verification in _HIGH_TRUST:
            score = max(score, 75)

        title = result.get("title", "").lower()
        if target_type in ("username", "name", "email"):
            target_core = target.split("@")[0].lower() if "@" in target else target.lower()
            if target_core and target_core in title:
                score = min(100, score * 1.2)

        result["confidence"] = round(score, 1)

    # ------------------------------------------------------------------ #
    # Layer 2 — cross-source corroboration
    # ------------------------------------------------------------------ #
    def _apply_corroboration(self, result: Dict[str, Any], target: str) -> None:
        key = self._corroboration_key(result)
        if not key:
            return
        # Never damp the subject of the search itself.
        if key == self._norm(target):
            return

        source = result.get("source", "Unknown")
        sources = self._value_sources.setdefault(key, set())
        sources.add(source)
        n = len(sources)

        result["corroboration_count"] = n
        result["corroboration_sources"] = sorted(sources)

        confidence = float(result.get("confidence") or 0)
        if n <= 1:
            if result.get("verification") not in _HIGH_TRUST:
                confidence = min(confidence, _UNCORROBORATED_CAP)
                flags = result.setdefault("flags", [])
                if "uncorroborated" not in flags:
                    flags.append("uncorroborated")
        elif n == 2:
            confidence = min(100.0, confidence * 1.15)
        else:  # n >= 3
            confidence = min(100.0, confidence * 1.3)

        result["confidence"] = round(confidence, 1)

    def _corroboration_key(self, result: Dict[str, Any]) -> str:
        """A specific identifier carried by the result, or '' if none.

        Only specific identifiers (email/phone/national id) are corroborated;
        broad link/platform results are left to the base score.
        """
        text = " ".join(
            str(result.get(k, "")) for k in ("title", "description", "value")
        )
        # Priority: email > phone > national id (most to least linkable).
        best = {"email": None, "egyptian_phone": None, "egyptian_national_id": None}
        for item in self._miner.mine_text(text):
            t = item.get("type")
            if t in best and best[t] is None:
                best[t] = item.get("value")
        for t in ("email", "egyptian_phone", "egyptian_national_id"):
            if best[t]:
                return self._norm(best[t])
        return ""

    @staticmethod
    def _norm(value: str) -> str:
        return (value or "").strip().lower()
