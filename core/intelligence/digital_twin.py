"""
ONIX — Digital Twin & Predictive OSINT Engine
Builds a behavioral model of investigation targets and predicts
future actions based on historical patterns.
"""
import json
import math
import re
from datetime import datetime, timezone, timedelta
from collections import Counter, defaultdict
from typing import Optional


class DigitalTwin:
    """
    Constructs a 'digital twin' — a behavioral model of the target
    based on all collected OSINT data. The twin can then be used to:
    1. Predict future online behavior
    2. Identify anomalies (possible identity changes)
    3. Estimate likelihood of specific actions
    4. Generate proactive alerts
    """

    # Activity pattern weights
    BEHAVIOR_CATEGORIES = {
        "posting_frequency": "How often the target posts/updates",
        "platform_diversity": "How many different platforms are used",
        "content_themes": "Recurring topics and interests",
        "temporal_patterns": "When the target is most active",
        "geographic_mobility": "How often locations change",
        "identity_consistency": "How consistent identity info is across platforms",
        "security_awareness": "Level of OPSEC/security practices",
        "social_connectivity": "Network size and engagement patterns",
    }

    def __init__(self):
        self._twin_data = {}

    def build_twin(self, query: str, results: list[dict],
                   analysis: dict = None, profile: dict = None) -> dict:
        """
        Build a comprehensive digital twin from investigation data.
        """
        analysis = analysis or {}
        profile = profile or {}
        found_results = [r for r in results if r.get("status") == "found"]

        twin = {
            "target_query": query,
            "build_time": datetime.now(timezone.utc).isoformat(),
            "twin_version": "1.0",

            # ── Identity Composite ──
            "identity": self._build_identity_composite(query, found_results, profile),

            # ── Platform Footprint ──
            "footprint": self._analyze_footprint(found_results),

            # ── Behavioral Profile ──
            "behavior": self._analyze_behavior(found_results, analysis),

            # ── Temporal Analysis ──
            "temporal": self._analyze_temporal_patterns(found_results),

            # ── Risk Assessment ──
            "risk": self._assess_risk(found_results, analysis, profile),

            # ── Predictions ──
            "predictions": self._generate_predictions(found_results, analysis, profile),

            # ── Anomalies ──
            "anomalies": self._detect_anomalies(found_results),

            # ── Relationship Map ──
            "relationships": self._map_relationships(found_results, analysis),
        }

        twin["twin_score"] = self._calculate_twin_completeness(twin)
        self._twin_data = twin
        return twin

    def _build_identity_composite(self, query: str, results: list[dict],
                                   profile: dict) -> dict:
        """Build a composite identity from all sources."""
        names = Counter()
        locations = Counter()
        bios = []
        avatars = []
        emails = set()
        websites = set()

        for r in results:
            extra = r.get("extra", {})
            if extra.get("display_name"):
                names[extra["display_name"]] += 1
            if extra.get("location"):
                locations[extra["location"]] += 1
            if extra.get("bio"):
                bios.append(extra["bio"])
            if extra.get("avatar_url"):
                avatars.append(extra["avatar_url"])
            if extra.get("email"):
                emails.add(extra["email"])
            if extra.get("blog") or extra.get("website"):
                websites.add(extra.get("blog") or extra.get("website"))

        return {
            "primary_query": query,
            "most_common_name": names.most_common(1)[0][0] if names else query,
            "name_variations": dict(names.most_common(10)),
            "primary_location": locations.most_common(1)[0][0] if locations else None,
            "location_history": dict(locations.most_common(10)),
            "bio_samples": bios[:5],
            "avatar_count": len(set(avatars)),
            "known_emails": list(emails),
            "known_websites": list(websites),
            "identity_consistency_score": self._calc_identity_consistency(names, locations),
        }

    def _calc_identity_consistency(self, names: Counter, locations: Counter) -> float:
        """Calculate how consistent the identity is across platforms."""
        if not names:
            return 0.0
        total = sum(names.values())
        top_name_ratio = names.most_common(1)[0][1] / total if total > 0 else 0
        loc_consistency = 0.0
        if locations:
            loc_total = sum(locations.values())
            loc_consistency = locations.most_common(1)[0][1] / loc_total
        return round((top_name_ratio * 0.6 + loc_consistency * 0.4) * 100, 1)

    def _analyze_footprint(self, results: list[dict]) -> dict:
        """Analyze the digital footprint across platforms."""
        categories = defaultdict(list)
        platforms = []

        platform_categories = {
            "social_media": ["Twitter", "Instagram", "Facebook", "TikTok", "Threads", "VK"],
            "development": ["GitHub", "GitLab", "Bitbucket", "StackOverflow", "Dev.to"],
            "gaming": ["Steam", "Twitch", "Xbox", "PlayStation", "Chess.com"],
            "professional": ["LinkedIn", "Fiverr", "Upwork", "Freelancer"],
            "creative": ["Dribbble", "Behance", "DeviantArt", "ArtStation"],
            "media": ["YouTube", "Vimeo", "SoundCloud", "Spotify"],
            "crypto": ["OpenSea", "Rarible", "ENS"],
            "messaging": ["Telegram", "Discord", "Signal"],
        }

        for r in results:
            source = r.get("source", "").replace(" Profile", "")
            platforms.append(source)
            for cat, members in platform_categories.items():
                if any(m.lower() in source.lower() for m in members):
                    categories[cat].append(source)
                    break
            else:
                categories["other"].append(source)

        return {
            "total_platforms_found": len(results),
            "platform_list": platforms,
            "category_breakdown": dict(categories),
            "primary_category": max(categories.items(), key=lambda x: len(x[1]))[0] if categories else "unknown",
            "footprint_breadth": len(categories),
            "footprint_score": min(100, len(results) * 2),
        }

    def _analyze_behavior(self, results: list[dict], analysis: dict) -> dict:
        """Analyze behavioral patterns from collected data."""
        follower_counts = []
        join_dates = []
        verified_count = 0

        for r in results:
            extra = r.get("extra", {})
            if extra.get("followers"):
                follower_counts.append(extra["followers"])
            if extra.get("joined_date"):
                join_dates.append(extra["joined_date"])
            if extra.get("verified"):
                verified_count += 1

        avg_followers = sum(follower_counts) / len(follower_counts) if follower_counts else 0

        # Analyze interests from AI analysis
        interests = analysis.get("interests", [])
        keywords = analysis.get("keywords", [])
        sentiment = analysis.get("sentiment", {})

        return {
            "social_influence": {
                "avg_followers": round(avg_followers),
                "total_followers": sum(follower_counts),
                "max_followers": max(follower_counts) if follower_counts else 0,
                "verified_accounts": verified_count,
            },
            "account_age": {
                "earliest_join": min(join_dates) if join_dates else None,
                "latest_join": max(join_dates) if join_dates else None,
                "accounts_with_dates": len(join_dates),
            },
            "content_analysis": {
                "interests": interests[:10],
                "top_keywords": keywords[:15] if isinstance(keywords, list) else [],
                "overall_sentiment": sentiment.get("overall", "neutral"),
            },
            "security_awareness": self._assess_security_awareness(results),
        }

    def _assess_security_awareness(self, results: list[dict]) -> dict:
        """Assess the target's security/privacy awareness."""
        indicators = {
            "low_opsec": [],
            "moderate_opsec": [],
            "high_opsec": [],
        }

        total_found = len([r for r in results if r.get("status") == "found"])
        total_checked = len(results)

        # More accounts found = lower OPSEC
        hit_rate = total_found / max(total_checked, 1)

        if hit_rate > 0.3:
            indicators["low_opsec"].append(f"High platform hit rate ({hit_rate:.0%})")
        elif hit_rate > 0.1:
            indicators["moderate_opsec"].append(f"Moderate platform hit rate ({hit_rate:.0%})")
        else:
            indicators["high_opsec"].append(f"Low platform hit rate ({hit_rate:.0%})")

        # Check for PII exposure
        for r in results:
            extra = r.get("extra", {})
            if extra.get("email"):
                indicators["low_opsec"].append("Email publicly visible")
            if extra.get("location"):
                indicators["low_opsec"].append("Location publicly visible")

        level = "LOW"
        if len(indicators["high_opsec"]) > len(indicators["low_opsec"]):
            level = "HIGH"
        elif len(indicators["moderate_opsec"]) >= len(indicators["low_opsec"]):
            level = "MODERATE"

        return {
            "level": level,
            "indicators": indicators,
            "hit_rate": round(hit_rate * 100, 1),
        }

    def _analyze_temporal_patterns(self, results: list[dict]) -> dict:
        """Analyze temporal activity patterns."""
        join_years = Counter()
        for r in results:
            extra = r.get("extra", {})
            joined = extra.get("joined_date", "")
            if joined and len(joined) >= 4:
                try:
                    year = int(joined[:4])
                    if 2000 <= year <= 2030:
                        join_years[year] += 1
                except (ValueError, IndexError):
                    pass

        peak_year = join_years.most_common(1)[0][0] if join_years else None

        return {
            "account_creation_timeline": dict(sorted(join_years.items())),
            "peak_registration_year": peak_year,
            "registration_span_years": (max(join_years.keys()) - min(join_years.keys())) if len(join_years) > 1 else 0,
            "pattern": self._detect_temporal_pattern(join_years),
        }

    def _detect_temporal_pattern(self, year_counts: Counter) -> str:
        if not year_counts:
            return "insufficient_data"
        years = sorted(year_counts.keys())
        if len(years) == 1:
            return "single_burst — all accounts created in one period"
        if years[-1] - years[0] <= 2:
            return "concentrated — accounts created within a short period"
        return "distributed — accounts created over multiple years"

    def _assess_risk(self, results: list[dict], analysis: dict,
                     profile: dict) -> dict:
        """Comprehensive risk assessment."""
        risk_factors = []
        risk_score = profile.get("risk_score", 0)

        # Footprint risk
        found_count = len([r for r in results if r.get("status") == "found"])
        if found_count > 30:
            risk_factors.append({"factor": "Large digital footprint", "weight": 10, "details": f"{found_count} confirmed accounts"})
            risk_score += 10
        elif found_count > 15:
            risk_factors.append({"factor": "Moderate digital footprint", "weight": 5, "details": f"{found_count} confirmed accounts"})
            risk_score += 5

        # Sentiment risk
        sentiment = analysis.get("sentiment", {})
        if sentiment.get("overall") == "negative":
            risk_factors.append({"factor": "Negative sentiment detected", "weight": 15})
            risk_score += 15

        # Security risks
        for r in results:
            extra = r.get("extra", {})
            if extra.get("email"):
                risk_factors.append({"factor": "Email exposed publicly", "weight": 10, "source": r.get("source")})
                risk_score += 10
                break

        return {
            "overall_score": min(100, risk_score),
            "level": self._risk_level(risk_score),
            "factors": risk_factors[:10],
        }

    def _risk_level(self, score: float) -> str:
        if score >= 80: return "CRITICAL"
        elif score >= 60: return "HIGH"
        elif score >= 40: return "MEDIUM"
        elif score >= 20: return "LOW"
        else: return "INFO"

    def _generate_predictions(self, results: list[dict], analysis: dict,
                               profile: dict) -> list[dict]:
        """Generate predictive intelligence about the target."""
        predictions = []
        found = [r for r in results if r.get("status") == "found"]

        # Prediction 1: Platform expansion
        found_platforms = set(r.get("source", "").replace(" Profile", "") for r in found)
        popular_missing = {"TikTok", "Twitter/X", "Instagram", "LinkedIn"} - found_platforms
        if popular_missing:
            predictions.append({
                "type": "platform_expansion",
                "prediction": f"Target may create accounts on: {', '.join(list(popular_missing)[:3])}",
                "confidence": 40,
                "timeframe": "6-12 months",
                "basis": "Common platform adoption patterns",
            })

        # Prediction 2: Identity change detection
        identity = self._build_identity_composite("", found, profile)
        if identity["identity_consistency_score"] < 60:
            predictions.append({
                "type": "identity_change",
                "prediction": "Target shows signs of maintaining multiple identities — possible identity shift incoming",
                "confidence": 55,
                "timeframe": "1-6 months",
                "basis": "Low identity consistency across platforms",
            })

        # Prediction 3: Activity level forecast
        follower_counts = [r.get("extra", {}).get("followers", 0) for r in found if r.get("extra", {}).get("followers")]
        if follower_counts and max(follower_counts) > 1000:
            predictions.append({
                "type": "influence_growth",
                "prediction": "Target's online influence is growing — expect increased public activity",
                "confidence": 50,
                "timeframe": "3-6 months",
                "basis": f"Current max followers: {max(follower_counts):,}",
            })

        # Prediction 4: Security concern
        security = self._assess_security_awareness(results)
        if security["level"] == "LOW":
            predictions.append({
                "type": "security_risk",
                "prediction": "Target has low security awareness — vulnerable to social engineering",
                "confidence": 65,
                "timeframe": "ongoing",
                "basis": f"Platform hit rate: {security['hit_rate']}%",
            })

        return predictions

    def _detect_anomalies(self, results: list[dict]) -> list[dict]:
        """Detect inconsistencies and contradictions in the target's data."""
        anomalies = []
        found = [r for r in results if r.get("status") == "found"]

        # Check location contradictions
        locations = {}
        for r in found:
            loc = r.get("extra", {}).get("location")
            if loc:
                locations[r.get("source", "")] = loc

        unique_locations = set(locations.values())
        if len(unique_locations) > 2:
            anomalies.append({
                "type": "location_contradiction",
                "severity": "MEDIUM",
                "description": f"Target claims {len(unique_locations)} different locations across platforms",
                "evidence": locations,
                "implication": "Possible deception, travel, or multiple operators",
            })

        # Check name contradictions
        names = {}
        for r in found:
            name = r.get("extra", {}).get("display_name")
            if name:
                names[r.get("source", "")] = name

        unique_names = set(n.lower().strip() for n in names.values())
        if len(unique_names) > 3:
            anomalies.append({
                "type": "identity_inconsistency",
                "severity": "HIGH",
                "description": f"Target uses {len(unique_names)} different display names",
                "evidence": names,
                "implication": "Possible sock puppet accounts or identity compartmentalization",
            })

        # Check for gaps in registration timeline
        join_dates = []
        for r in found:
            jd = r.get("extra", {}).get("joined_date", "")
            if jd and len(jd) >= 4:
                try:
                    join_dates.append(int(jd[:4]))
                except ValueError:
                    pass

        if join_dates:
            earliest, latest = min(join_dates), max(join_dates)
            years_covered = set(join_dates)
            expected_years = set(range(earliest, latest + 1))
            gaps = expected_years - years_covered
            if len(gaps) > 2:
                anomalies.append({
                    "type": "activity_gap",
                    "severity": "LOW",
                    "description": f"No account registrations detected in years: {sorted(gaps)}",
                    "implication": "Possible dormancy period or identity reset",
                })

        return anomalies

    def _map_relationships(self, results: list[dict], analysis: dict) -> dict:
        """Map relationships between the target's accounts."""
        connections = []
        found = [r for r in results if r.get("status") == "found"]

        for r in found:
            extra = r.get("extra", {})
            source = r.get("source", "")
            if extra.get("twitter"):
                connections.append({"from": source, "to": "Twitter/X", "type": "linked_account"})
            if extra.get("github"):
                connections.append({"from": source, "to": "GitHub", "type": "linked_account"})
            if extra.get("email"):
                connections.append({"from": source, "to": f"Email: {extra['email']}", "type": "email"})
            if extra.get("blog") or extra.get("website"):
                url = extra.get("blog") or extra.get("website")
                connections.append({"from": source, "to": url, "type": "website"})

        return {
            "cross_references": connections,
            "total_links": len(connections),
            "hub_platforms": self._find_hub_platforms(connections),
        }

    def _find_hub_platforms(self, connections: list[dict]) -> list[str]:
        """Find platforms that act as hubs (most connections)."""
        platform_counts = Counter()
        for c in connections:
            platform_counts[c["from"]] += 1
        return [p for p, _ in platform_counts.most_common(5)]

    def _calculate_twin_completeness(self, twin: dict) -> float:
        """Calculate how complete the digital twin model is."""
        score = 0
        max_score = 100

        identity = twin.get("identity", {})
        if identity.get("most_common_name"): score += 10
        if identity.get("primary_location"): score += 10
        if identity.get("known_emails"): score += 10
        if identity.get("bio_samples"): score += 5

        footprint = twin.get("footprint", {})
        found = footprint.get("total_platforms_found", 0)
        score += min(20, found * 2)

        behavior = twin.get("behavior", {})
        if behavior.get("social_influence", {}).get("total_followers", 0) > 0: score += 10
        if behavior.get("account_age", {}).get("earliest_join"): score += 5

        if twin.get("predictions"): score += 10
        if twin.get("anomalies"): score += 10
        if twin.get("relationships", {}).get("cross_references"): score += 10

        return min(100, round(score / max_score * 100, 1))

    def predict_behavior(self, timeframe_days: int = 30) -> list[dict]:
        """Get predictions based on the current twin model."""
        return self._twin_data.get("predictions", [])

    def get_anomalies(self) -> list[dict]:
        """Get detected anomalies from the current twin model."""
        return self._twin_data.get("anomalies", [])
