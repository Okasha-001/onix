"""
ONIX — Confidence Matrix (4-Factor Scientific Scoring)
======================================================
Computes a single confidence score (0.0 - 1.0) for any entity
based on four independent factors:

  1. Source Reliability   — How trustworthy is the originating platform?
  2. Cross-Confirmation   — How many independent sources confirm this data?
  3. Timestamp Freshness  — How recent is the information? (Exponential decay)
  4. Manual Verification  — Has a human investigator verified this?

The AI does NOT decide. The AI suggests, classifies, summarizes, and
connects. The investigator makes the final call. (Human-In-The-Loop)
"""
import math
from datetime import datetime, timezone
from dataclasses import dataclass, field
from typing import Optional


# ═══════════════════════════════════════════════════════════════
# Platform Reliability Weights (Precomputed)
# Higher = more reliable for OSINT data
# ═══════════════════════════════════════════════════════════════

PLATFORM_RELIABILITY = {
    # APIs with verified data
    "github": 0.95,
    "gitlab": 0.90,
    "bitbucket": 0.85,
    "stackoverflow": 0.90,
    "hackernews": 0.85,
    "reddit": 0.70,
    "chess.com": 0.90,
    "lichess": 0.90,
    "codewars": 0.85,
    "docker hub": 0.85,

    # Social platforms (content-verified)
    "instagram": 0.60,
    "twitter/x": 0.60,
    "tiktok": 0.55,
    "facebook": 0.55,
    "linkedin": 0.75,
    "youtube": 0.70,
    "twitch": 0.70,
    "telegram": 0.50,
    "vk": 0.50,
    "mastodon": 0.65,

    # Creative platforms
    "dribbble": 0.80,
    "behance": 0.80,
    "deviantart": 0.70,
    "artstation": 0.80,
    "soundcloud": 0.65,
    "flickr": 0.70,
    "unsplash": 0.75,

    # Community platforms
    "medium": 0.65,
    "dev.to": 0.80,
    "hashnode": 0.75,
    "quora": 0.55,
    "pinterest": 0.60,
    "steam": 0.70,

    # OSINT sources
    "haveibeenpwned": 0.95,
    "intelligence x": 0.85,
    "archive.org": 0.90,
    "wayback machine": 0.90,
    "duckduckgo": 0.60,
    "wikipedia": 0.85,
    "whois": 0.90,

    # Local datasets
    "local_dataset": 0.80,
    "authorized_dataset": 0.85,

    # Derived / inferred
    "identity_resolution": 0.40,
    "candidate_profile": 0.30,
    "account_discovery": 0.35,
    "behavioral_analysis": 0.50,

    # Fallback
    "unknown": 0.30,
}


@dataclass
class ConfidenceFactors:
    """The four factors that compose a confidence score."""
    source_reliability: float = 0.5   # 0.0 - 1.0
    cross_confirmation: float = 0.0   # 0.0 - 1.0
    timestamp_freshness: float = 1.0  # 0.0 - 1.0
    manual_verification: float = 0.0  # 0.0 - 1.0


class ConfidenceMatrix:
    """
    Computes entity confidence using the 4-factor weighted model.
    
    Usage:
        matrix = ConfidenceMatrix()
        score = matrix.compute(
            source="github",
            confirmation_count=3,
            data_timestamp="2024-01-15T10:00:00Z",
            manually_verified=False,
        )
    """

    # Default weights (sum to 1.0)
    DEFAULT_WEIGHTS = {
        "source": 0.30,
        "cross": 0.30,
        "freshness": 0.25,
        "manual": 0.15,
    }

    # Freshness decay: half-life in days
    FRESHNESS_HALF_LIFE_DAYS = 180  # 6 months

    def __init__(self, weights: dict = None):
        self.weights = weights or self.DEFAULT_WEIGHTS.copy()
        # Normalize weights to sum to 1.0
        total = sum(self.weights.values())
        if total > 0:
            self.weights = {k: v / total for k, v in self.weights.items()}

    def compute(
        self,
        source: str = "unknown",
        confirmation_count: int = 1,
        data_timestamp: Optional[str] = None,
        manually_verified: bool = False,
        custom_source_reliability: Optional[float] = None,
    ) -> float:
        """
        Compute the final confidence score.
        
        Args:
            source: Platform name (matched against PLATFORM_RELIABILITY)
            confirmation_count: Number of independent sources confirming this
            data_timestamp: ISO-8601 timestamp of the data
            manually_verified: Whether an investigator confirmed this
            custom_source_reliability: Override platform reliability (0.0-1.0)
            
        Returns:
            float: Confidence score between 0.0 and 1.0
        """
        factors = self.compute_factors(
            source, confirmation_count, data_timestamp,
            manually_verified, custom_source_reliability,
        )
        return self.weighted_score(factors)

    def compute_factors(
        self,
        source: str = "unknown",
        confirmation_count: int = 1,
        data_timestamp: Optional[str] = None,
        manually_verified: bool = False,
        custom_source_reliability: Optional[float] = None,
    ) -> ConfidenceFactors:
        """Compute individual factors without the final weighted combination."""
        factors = ConfidenceFactors()

        # Factor 1: Source Reliability
        if custom_source_reliability is not None:
            factors.source_reliability = max(0.0, min(1.0, custom_source_reliability))
        else:
            source_key = source.lower().strip()
            factors.source_reliability = PLATFORM_RELIABILITY.get(
                source_key, PLATFORM_RELIABILITY["unknown"]
            )

        # Factor 2: Cross-Confirmation
        # Logarithmic scaling: 1 source = 0.2, 2 = 0.5, 3 = 0.7, 5+ = 0.9+
        if confirmation_count <= 0:
            factors.cross_confirmation = 0.0
        elif confirmation_count == 1:
            factors.cross_confirmation = 0.2
        else:
            factors.cross_confirmation = min(1.0, 0.2 + 0.3 * math.log2(confirmation_count))

        # Factor 3: Timestamp Freshness (Exponential Decay)
        if data_timestamp:
            factors.timestamp_freshness = self._compute_freshness(data_timestamp)
        else:
            factors.timestamp_freshness = 0.5  # Unknown age = 50% freshness

        # Factor 4: Manual Verification
        factors.manual_verification = 1.0 if manually_verified else 0.0

        return factors

    def weighted_score(self, factors: ConfidenceFactors) -> float:
        """Combine factors using configured weights."""
        score = (
            self.weights["source"] * factors.source_reliability
            + self.weights["cross"] * factors.cross_confirmation
            + self.weights["freshness"] * factors.timestamp_freshness
            + self.weights["manual"] * factors.manual_verification
        )
        return round(max(0.0, min(1.0, score)), 4)

    def _compute_freshness(self, timestamp_str: str) -> float:
        """
        Exponential decay based on data age.
        
        Freshness = 2^(-age_days / half_life)
        
        Examples:
          - 0 days old   -> 1.0
          - 90 days old  -> 0.71
          - 180 days old -> 0.5
          - 365 days old -> 0.25
          - 730 days old -> 0.063
        """
        try:
            if isinstance(timestamp_str, str):
                # Handle multiple ISO formats
                for fmt in [
                    "%Y-%m-%dT%H:%M:%S%z",
                    "%Y-%m-%dT%H:%M:%S.%f%z",
                    "%Y-%m-%dT%H:%M:%S",
                    "%Y-%m-%d %H:%M:%S",
                    "%Y-%m-%d",
                ]:
                    try:
                        dt = datetime.strptime(timestamp_str, fmt)
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=timezone.utc)
                        break
                    except ValueError:
                        continue
                else:
                    return 0.5  # Can't parse -> assume moderate
            else:
                return 0.5

            now = datetime.now(timezone.utc)
            age_days = max(0, (now - dt).total_seconds() / 86400)
            freshness = 2 ** (-age_days / self.FRESHNESS_HALF_LIFE_DAYS)
            return round(freshness, 4)

        except Exception:
            return 0.5

    @staticmethod
    def get_platform_reliability(source: str) -> float:
        """Get the reliability weight for a platform."""
        return PLATFORM_RELIABILITY.get(
            source.lower().strip(),
            PLATFORM_RELIABILITY["unknown"],
        )

    @staticmethod
    def describe_confidence(score: float) -> str:
        """Human-readable description of a confidence score."""
        if score >= 0.9:
            return "Very High — Multiple verified sources confirm this"
        elif score >= 0.7:
            return "High — Strong evidence supports this"
        elif score >= 0.5:
            return "Moderate — Some supporting evidence"
        elif score >= 0.3:
            return "Low — Limited evidence, needs verification"
        elif score >= 0.1:
            return "Very Low — Unconfirmed, single weak source"
        else:
            return "Negligible — No reliable evidence"

    @staticmethod
    def confidence_color(score: float) -> str:
        """CSS color for confidence visualization."""
        if score >= 0.8:
            return "#22c55e"   # Green
        elif score >= 0.6:
            return "#84cc16"   # Lime
        elif score >= 0.4:
            return "#eab308"   # Yellow
        elif score >= 0.2:
            return "#f97316"   # Orange
        else:
            return "#ef4444"   # Red
