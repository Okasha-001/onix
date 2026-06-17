"""
ONIX — Behavioral & Contextual Analyzer
=========================================
Replaces unscientific psychological profiling with professional
behavioral indicators based on observable data.

Analyzes:
  - Posting frequency and active hours
  - Language tone trends (using VADER sentiment)
  - Platform usage patterns
  - Content topic clustering
  - Activity timing patterns (day of week, time of day)
  
Does NOT:
  - Make medical diagnoses
  - Classify wealth/income
  - Assign personality types
  - Make unverifiable psychological claims

The AI suggests patterns. The investigator interprets. (Human-In-The-Loop)
"""
import re
import math
import logging
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Optional

from core.agents.agent_base import BaseAgent

logger = logging.getLogger(__name__)


class BehavioralAnalyzer(BaseAgent):
    """
    Analyzes behavioral patterns from collected OSINT data.
    Produces factual, observable indicators only.
    
    Usage:
        analyzer = BehavioralAnalyzer()
        report = analyzer.analyze(search_results)
    """

    def __init__(self):
        super().__init__(
            name="BehavioralAnalyzer",
            description="Behavioral pattern analysis (observable indicators only)",
        )
        self.agent_type = "intelligence"
        self._vader_available = False
        try:
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
            self._vader = SentimentIntensityAnalyzer()
            self._vader_available = True
        except ImportError:
            self._vader = None

    def execute(self, query: str, context: dict = None, **kwargs):
        """Execute behavioral analysis on results from context."""
        from core.agents.agent_base import AgentResult
        results = (context or {}).get("results", [])
        data = self.analyze(results)
        return AgentResult(agent_name=self.name, success=True, data=data)

    def analyze(self, results: list[dict], profile: dict = None) -> dict:
        """
        Analyze behavioral patterns from search results.
        
        Returns:
            Dict with behavioral indicators, NOT psychological diagnoses
        """
        output = {
            "agent": self.name,
            "analysis_type": "behavioral_contextual_indicators",
            "disclaimer": "These are observable behavioral patterns, not psychological assessments.",
            "platform_distribution": {},
            "posting_patterns": {},
            "language_analysis": {},
            "content_themes": [],
            "activity_timeline": {},
            "digital_footprint_score": 0.0,
            "behavioral_indicators": [],
            "status": "completed",
        }

        if not results:
            return output

        # 1. Platform Distribution
        output["platform_distribution"] = self._analyze_platform_distribution(results)

        # 2. Posting Patterns
        output["posting_patterns"] = self._analyze_posting_patterns(results)

        # 3. Language & Sentiment Analysis
        output["language_analysis"] = self._analyze_language(results)

        # 4. Content Themes
        output["content_themes"] = self._extract_themes(results)

        # 5. Activity Timeline
        output["activity_timeline"] = self._build_activity_timeline(results)

        # 6. Digital Footprint Score
        output["digital_footprint_score"] = self._compute_footprint_score(results)

        # 7. Observable Behavioral Indicators
        output["behavioral_indicators"] = self._extract_indicators(
            results, output
        )

        return output

    def _analyze_platform_distribution(self, results: list[dict]) -> dict:
        """Analyze which platforms the subject uses."""
        platforms = Counter()
        categories = defaultdict(list)

        for r in results:
            source = r.get("source", "unknown")
            status = r.get("status", "")
            if status in ("found", "claimed", "active"):
                platforms[source] += 1
                cat = r.get("category", "other")
                if source not in categories[cat]:
                    categories[cat].append(source)

        total = sum(platforms.values())
        return {
            "active_platforms": dict(platforms.most_common()),
            "total_active": total,
            "categories": dict(categories),
            "primary_platform": platforms.most_common(1)[0][0] if platforms else "none",
        }

    def _analyze_posting_patterns(self, results: list[dict]) -> dict:
        """Analyze timing patterns of online activity."""
        timestamps = []
        for r in results:
            for field in ["joined_date", "created_at", "last_active", "timestamp"]:
                ts = r.get(field, "")
                if ts:
                    timestamps.append(ts)

        if not timestamps:
            return {"note": "Insufficient timestamp data for pattern analysis"}

        # Parse hours of day (when available)
        hours = []
        days_of_week = []
        for ts in timestamps:
            try:
                for fmt in ["%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
                           "%Y-%m-%dT%H:%M:%S%z"]:
                    try:
                        dt = datetime.strptime(ts, fmt)
                        hours.append(dt.hour)
                        days_of_week.append(dt.strftime("%A"))
                        break
                    except ValueError:
                        continue
            except Exception:
                continue

        result = {
            "total_timestamps": len(timestamps),
        }

        if hours:
            hour_dist = Counter(hours)
            peak_hour = hour_dist.most_common(1)[0][0]
            result["peak_activity_hour"] = peak_hour
            result["hour_distribution"] = dict(sorted(hour_dist.items()))

            # Classify activity period
            if 6 <= peak_hour <= 12:
                result["activity_period"] = "morning"
            elif 12 < peak_hour <= 18:
                result["activity_period"] = "afternoon"
            elif 18 < peak_hour <= 23:
                result["activity_period"] = "evening"
            else:
                result["activity_period"] = "late_night"

        if days_of_week:
            day_dist = Counter(days_of_week)
            result["day_distribution"] = dict(day_dist.most_common())
            result["most_active_day"] = day_dist.most_common(1)[0][0]

        return result

    def _analyze_language(self, results: list[dict]) -> dict:
        """Analyze language patterns and sentiment trends."""
        texts = []
        for r in results:
            for field in ["bio", "description", "content", "title"]:
                text = r.get(field, "")
                if text and len(text) > 5:
                    texts.append(text)

        if not texts:
            return {"note": "No text content available for analysis"}

        result = {
            "total_texts": len(texts),
            "languages_detected": [],
        }

        # Detect languages (simple heuristic)
        arabic_count = sum(1 for t in texts if self._is_arabic(t))
        english_count = len(texts) - arabic_count
        if arabic_count > 0:
            result["languages_detected"].append("Arabic")
        if english_count > 0:
            result["languages_detected"].append("English")

        # Sentiment analysis via VADER
        if self._vader_available and texts:
            sentiments = []
            for text in texts[:50]:  # Limit
                if not self._is_arabic(text):  # VADER works best with English
                    score = self._vader.polarity_scores(text)
                    sentiments.append(score)

            if sentiments:
                avg_compound = sum(s["compound"] for s in sentiments) / len(sentiments)
                result["sentiment"] = {
                    "average_compound": round(avg_compound, 4),
                    "overall": (
                        "positive" if avg_compound > 0.05
                        else "negative" if avg_compound < -0.05
                        else "neutral"
                    ),
                    "positive_pct": round(
                        sum(1 for s in sentiments if s["compound"] > 0.05) / len(sentiments) * 100, 1
                    ),
                    "negative_pct": round(
                        sum(1 for s in sentiments if s["compound"] < -0.05) / len(sentiments) * 100, 1
                    ),
                    "neutral_pct": round(
                        sum(1 for s in sentiments if -0.05 <= s["compound"] <= 0.05) / len(sentiments) * 100, 1
                    ),
                    "sample_size": len(sentiments),
                }

        # Word frequency (top themes)
        all_words = " ".join(texts).lower()
        words = re.findall(r"\b[a-zA-Z]{4,}\b", all_words)
        stopwords = {"this", "that", "with", "from", "have", "been", "will",
                     "your", "they", "their", "about", "would", "there", "which",
                     "more", "some", "very", "just", "also", "like", "than"}
        filtered = [w for w in words if w not in stopwords]
        result["top_words"] = dict(Counter(filtered).most_common(20))

        return result

    def _extract_themes(self, results: list[dict]) -> list[str]:
        """Extract content themes from profile data."""
        themes = Counter()
        for r in results:
            category = r.get("category", "")
            if category:
                themes[category] += 1

            # Check bio for theme keywords
            bio = (r.get("bio", "") or r.get("description", "")).lower()
            theme_keywords = {
                "technology": ["developer", "programmer", "software", "tech", "code", "coding",
                              "engineer", "data", "cloud", "devops", "python", "javascript"],
                "creative": ["design", "art", "music", "photo", "video", "creative",
                            "artist", "filmmaker", "photographer"],
                "academic": ["student", "university", "research", "phd", "professor",
                            "academic", "scholar"],
                "business": ["entrepreneur", "startup", "business", "ceo", "founder",
                            "marketing", "sales"],
                "gaming": ["gamer", "gaming", "esports", "twitch", "stream"],
                "social_activism": ["activist", "rights", "justice", "climate",
                                   "community", "volunteer"],
            }
            for theme, keywords in theme_keywords.items():
                if any(kw in bio for kw in keywords):
                    themes[theme] += 1

        return [{"theme": t, "count": c} for t, c in themes.most_common(10)]

    def _build_activity_timeline(self, results: list[dict]) -> dict:
        """Build a timeline of digital activity."""
        events = []
        for r in results:
            joined = r.get("joined_date", "")
            source = r.get("source", "unknown")
            if joined:
                events.append({
                    "date": joined,
                    "platform": source,
                    "event": "account_created",
                })

        events.sort(key=lambda e: e.get("date", ""))
        return {
            "total_events": len(events),
            "first_activity": events[0] if events else None,
            "last_activity": events[-1] if events else None,
            "events": events[:50],  # Limit
        }

    def _compute_footprint_score(self, results: list[dict]) -> float:
        """
        Compute digital footprint score (0-100).
        Based on number of active accounts, content volume, and platform diversity.
        """
        active_count = sum(
            1 for r in results
            if r.get("status", "") in ("found", "claimed", "active")
        )
        unique_platforms = len(set(
            r.get("source", "") for r in results
            if r.get("status", "") in ("found", "claimed", "active")
        ))
        has_bio = sum(1 for r in results if r.get("bio"))
        has_followers = sum(
            1 for r in results
            if r.get("followers", 0) and int(r.get("followers", 0)) > 0
        )

        score = min(100, (
            active_count * 5 +
            unique_platforms * 8 +
            has_bio * 3 +
            has_followers * 4
        ))
        return round(score, 1)

    def _extract_indicators(self, results: list[dict],
                             analysis: dict) -> list[dict]:
        """
        Extract observable behavioral indicators.
        These are facts, not interpretations.
        """
        indicators = []

        # Platform diversity
        total_active = analysis.get("platform_distribution", {}).get("total_active", 0)
        if total_active > 10:
            indicators.append({
                "indicator": "High platform diversity",
                "detail": f"Active on {total_active} platforms",
                "category": "digital_presence",
                "significance": "high",
            })
        elif total_active > 5:
            indicators.append({
                "indicator": "Moderate platform presence",
                "detail": f"Active on {total_active} platforms",
                "category": "digital_presence",
                "significance": "medium",
            })

        # Activity timing
        patterns = analysis.get("posting_patterns", {})
        activity_period = patterns.get("activity_period", "")
        if activity_period == "late_night":
            indicators.append({
                "indicator": "Late-night activity pattern",
                "detail": f"Peak activity around hour {patterns.get('peak_activity_hour', '?')}",
                "category": "temporal_pattern",
                "significance": "medium",
            })

        # Sentiment trend
        sentiment = analysis.get("language_analysis", {}).get("sentiment", {})
        overall = sentiment.get("overall", "")
        if overall == "negative":
            indicators.append({
                "indicator": "Predominantly negative sentiment in public content",
                "detail": f"Negative: {sentiment.get('negative_pct', 0)}%",
                "category": "content_tone",
                "significance": "medium",
            })
        elif overall == "positive":
            indicators.append({
                "indicator": "Predominantly positive sentiment in public content",
                "detail": f"Positive: {sentiment.get('positive_pct', 0)}%",
                "category": "content_tone",
                "significance": "low",
            })

        # Footprint score
        footprint = analysis.get("digital_footprint_score", 0)
        if footprint > 70:
            indicators.append({
                "indicator": "Large digital footprint",
                "detail": f"Footprint score: {footprint}/100",
                "category": "digital_presence",
                "significance": "high",
            })

        return indicators

    @staticmethod
    def _is_arabic(text: str) -> bool:
        """Check if text contains Arabic characters."""
        arabic_pattern = re.compile(r"[\u0600-\u06FF]")
        return bool(arabic_pattern.search(text))
