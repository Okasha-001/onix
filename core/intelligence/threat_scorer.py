"""
ONIX — Threat Scoring Engine
Calculates risk, confidence, activity, and correlation scores per entity.
Uses local heuristics — NO external APIs required.
"""
import re
import hashlib
from datetime import datetime, timezone
from typing import Any


class ThreatScorer:
    """Entity-level threat and risk assessment engine."""

    # Risk multipliers for different evidence types
    RISK_WEIGHTS = {
        "breach_found": 25,
        "dark_web_mention": 30,
        "leaked_credential": 35,
        "exposed_ip": 15,
        "social_inconsistency": 10,
        "multiple_identities": 20,
        "fake_identity_signal": 25,
        "disposable_email": 15,
        "vpn_detected": 5,
        "tor_usage": 20,
        "crypto_wallet": 10,
        "high_platform_count": 5,
        "deep_web_presence": 20,
        "compromised_password": 40,
    }

    # Confidence boosters based on verification method
    CONFIDENCE_WEIGHTS = {
        "verified": 1.0,
        "platform_verified": 0.95,
        "local_authorized": 0.90,
        "identity_resolution": 0.85,
        "candidate_only": 0.30,
        "manual_review": 0.50,
        "unverified": 0.20,
    }

    def score_entity(self, entity_data: dict, search_results: list = None) -> dict:
        """
        Score a single entity across all dimensions.

        Returns:
            {
                "risk_score": 0-100,
                "confidence_score": 0-100,
                "activity_score": 0-100,
                "correlation_score": 0-100,
                "priority": "critical|high|medium|low|info",
                "risk_factors": [...],
                "summary": "...",
            }
        """
        results = search_results or []
        risk = self._calculate_risk(entity_data, results)
        confidence = self._calculate_confidence(results)
        activity = self._calculate_activity(results)
        correlation = self._calculate_correlation(entity_data, results)

        # Weighted composite score
        composite = (risk * 0.35 + confidence * 0.25 +
                     activity * 0.20 + correlation * 0.20)

        priority = self._priority_from_score(composite)

        return {
            "risk_score": round(risk, 1),
            "confidence_score": round(confidence, 1),
            "activity_score": round(activity, 1),
            "correlation_score": round(correlation, 1),
            "composite_score": round(composite, 1),
            "priority": priority,
            "risk_factors": self._identify_risk_factors(entity_data, results),
            "summary": self._generate_summary(entity_data, risk, confidence, priority),
            "scored_at": datetime.now(timezone.utc).isoformat(),
        }

    def score_results(self, query: str, results: list) -> dict:
        """Score an entire result set from a search."""
        if not results:
            return {"risk_score": 0, "confidence_score": 0,
                    "activity_score": 0, "priority": "info",
                    "entities_found": 0, "summary": "No results to score."}

        entity_data = {"query": query, "type": self._detect_type(query)}
        return self.score_entity(entity_data, results)

    def _calculate_risk(self, entity: dict, results: list) -> float:
        """Calculate risk score from evidence signals."""
        score = 0.0
        factors_found = set()

        for r in results:
            source = (r.get("source") or "").lower()
            title = (r.get("title") or "").lower()
            desc = (r.get("description") or "").lower()
            combined = f"{source} {title} {desc}"
            status = r.get("status", "")

            if status != "found":
                continue

            # Breach/leak signals
            if any(w in combined for w in ["breach", "leak", "pwned", "compromised"]):
                score += self.RISK_WEIGHTS["breach_found"]
                factors_found.add("breach_found")

            if any(w in combined for w in ["password", "credential", "hash"]):
                score += self.RISK_WEIGHTS["leaked_credential"]
                factors_found.add("leaked_credential")

            # Dark web / deep web
            if any(w in combined for w in ["dark web", "onion", "tor", "darknet"]):
                score += self.RISK_WEIGHTS["dark_web_mention"]
                factors_found.add("dark_web_mention")

            # Disposable email
            if any(w in combined for w in ["disposable", "temporary", "temp email"]):
                score += self.RISK_WEIGHTS["disposable_email"]
                factors_found.add("disposable_email")

            # Crypto
            if any(w in combined for w in ["wallet", "bitcoin", "ethereum", "crypto"]):
                score += self.RISK_WEIGHTS["crypto_wallet"]
                factors_found.add("crypto_wallet")

        # High platform count = larger footprint = more risk
        found_count = sum(1 for r in results if r.get("status") == "found")
        if found_count > 15:
            score += self.RISK_WEIGHTS["high_platform_count"]

        return min(100.0, score)

    def _calculate_confidence(self, results: list) -> float:
        """How confident are we in the data quality?"""
        if not results:
            return 0.0

        total_weight = 0.0
        count = 0
        for r in results:
            verification = r.get("verification", "unverified")
            weight = self.CONFIDENCE_WEIGHTS.get(verification, 0.2)
            if r.get("status") == "found":
                total_weight += weight
                count += 1

        if count == 0:
            return 0.0
        return min(100.0, (total_weight / count) * 100)

    def _calculate_activity(self, results: list) -> float:
        """Activity score based on how many platforms the entity is active on."""
        found = [r for r in results if r.get("status") == "found"]
        if not found:
            return 0.0

        # Diverse sources = higher activity
        unique_sources = set(r.get("source", "") for r in found)
        source_score = min(100.0, len(unique_sources) * 5)

        # Recent timestamps boost
        time_bonus = 0
        for r in found:
            rt = r.get("response_time", "")
            if isinstance(rt, str) and rt.endswith("s"):
                try:
                    secs = float(rt.rstrip("s"))
                    if secs < 2.0:
                        time_bonus += 2  # Fast response = live platform
                except ValueError:
                    pass

        return min(100.0, source_score + time_bonus)

    def _calculate_correlation(self, entity: dict, results: list) -> float:
        """How well do results cross-reference each other?"""
        found = [r for r in results if r.get("status") == "found"]
        if len(found) < 2:
            return 0.0

        # Check for cross-references between results
        correlation_hits = 0
        texts = []
        for r in found:
            text = f"{r.get('title', '')} {r.get('description', '')}"
            texts.append(text.lower())

        query = (entity.get("query") or "").lower()
        for i, t1 in enumerate(texts):
            for j, t2 in enumerate(texts):
                if i >= j:
                    continue
                # Check if results mention each other's sources
                shared_words = set(t1.split()) & set(t2.split())
                significant = {w for w in shared_words if len(w) > 4 and w != query}
                if len(significant) >= 2:
                    correlation_hits += 1

        max_pairs = len(found) * (len(found) - 1) / 2
        if max_pairs == 0:
            return 0.0
        return min(100.0, (correlation_hits / max_pairs) * 100)

    def _identify_risk_factors(self, entity: dict, results: list) -> list:
        """Return list of identified risk factors."""
        factors = []
        for r in results:
            if r.get("status") != "found":
                continue
            combined = f"{r.get('source', '')} {r.get('title', '')}".lower()
            if "breach" in combined:
                factors.append({"factor": "Data Breach Exposure", "severity": "high",
                                "source": r.get("source", "")})
            if "leak" in combined:
                factors.append({"factor": "Data Leak Match", "severity": "high",
                                "source": r.get("source", "")})
            if "disposable" in combined:
                factors.append({"factor": "Disposable Email", "severity": "medium",
                                "source": r.get("source", "")})
        return factors[:20]

    def _priority_from_score(self, score: float) -> str:
        if score >= 80:
            return "critical"
        if score >= 60:
            return "high"
        if score >= 40:
            return "medium"
        if score >= 20:
            return "low"
        return "info"

    def _generate_summary(self, entity: dict, risk: float, confidence: float,
                          priority: str) -> str:
        query = entity.get("query", "Unknown")
        etype = entity.get("type", "entity")
        return (
            f"Entity '{query}' ({etype}) — Risk: {risk:.0f}/100, "
            f"Confidence: {confidence:.0f}/100, Priority: {priority.upper()}"
        )

    def _detect_type(self, query: str) -> str:
        if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", query):
            return "email"
        if re.match(r"^\+?\d[\d\s().-]{6,}\d$", query):
            return "phone"
        if re.match(r"^(?:\d{1,3}\.){3}\d{1,3}$", query):
            return "ip"
        if re.match(r"^(?:https?://)?(?:www\.)?([a-z0-9-]+\.)+[a-z]{2,}", query, re.I):
            return "domain"
        if " " in query:
            return "person"
        return "username"
