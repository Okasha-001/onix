"""
ONIX — AI Analyzer (Upgraded)
Full AI analysis pipeline integrating all modules:
  NER, Keywords, Classification, Summarization, Sentiment, Patterns, Correlation, Profile Building
"""
from core.ai.ner_engine import NEREngine
from core.ai.keyword_extractor import KeywordExtractor
from core.ai.classifier import Classifier
from core.ai.summarizer import Summarizer
from core.ai.sentiment_analyzer import SentimentAnalyzer
from core.ai.pattern_detector import PatternDetector
from core.ai.data_correlator import DataCorrelator
from core.ai.profile_builder import ProfileBuilder


class AIAnalyzer:
    """Full multi-stage AI analysis pipeline."""

    def __init__(self):
        self.ner = NEREngine()
        self.keywords = KeywordExtractor()
        self.classifier = Classifier()
        self.summarizer = Summarizer()
        self.sentiment = SentimentAnalyzer()
        self.patterns = PatternDetector()
        self.correlator = DataCorrelator()
        self.profile_builder = ProfileBuilder()

    def analyze(self, text: str, results: list[dict] = None,
                query: str = "", breaches: list = None) -> dict:
        """Run the full AI analysis pipeline."""
        results = results or []
        breaches = breaches or []

        # Aggregate text from results
        full_text = text or ""
        for r in results:
            full_text += "\n" + " ".join(filter(None, [
                r.get("title", ""), r.get("description", ""), r.get("content", ""),
            ]))

        # Stage 1: Entity extraction
        entities = self.ner.extract(full_text)
        people = self.ner.extract_people(entities)
        locations = self.ner.extract_locations(entities)
        organizations = self.ner.extract_organizations(entities)
        pii = self.ner.extract_pii(entities)

        # Stage 2: Keyword extraction
        kw_result = self.keywords.extract(full_text)

        # Stage 3: Classification
        classification = self.classifier.classify(full_text, results)

        # Stage 4: Summarization
        summary = self.summarizer.executive_summary(full_text, results, entities)
        bullet_points = self.summarizer.bullet_findings(results)

        # Stage 5: Sentiment & threat analysis
        sentiment_result = self.sentiment.analyze(full_text)

        # Stage 6: Pattern detection
        pattern_result = self.patterns.detect(results)

        # Stage 7: Data correlation
        correlation_result = self.correlator.correlate(results, entities)

        # Stage 8: Profile building
        profile = self.profile_builder.build(
            query=query, results=results,
            analysis={"keywords": kw_result},
            patterns=pattern_result,
            breaches=breaches,
        )

        # Stage 9: Threat assessment
        threat_summary = self.summarizer.threat_summary({
            "sentiment": sentiment_result,
        })

        # Compile final analysis
        return {
            # Core NLP
            "entities": entities,
            "people": people,
            "locations": [{"name": loc, "type": "extracted"} for loc in locations],
            "organizations": organizations,
            "pii_detected": pii,
            "keywords": kw_result,
            # Classification
            "classification": classification,
            # Summarization
            "summary": summary,
            "bullet_findings": bullet_points,
            # Sentiment & Threat
            "sentiment": sentiment_result,
            "threat_summary": threat_summary,
            # Patterns & Correlation
            "patterns": pattern_result,
            "correlation": correlation_result,
            # Profile
            "profile": profile,
            # Interests (extracted from patterns)
            "interests": profile.get("interests", []),
            # Stats
            "analysis_stats": {
                "entities_found": len(entities),
                "people_found": len(people),
                "locations_found": len(locations),
                "organizations_found": len(organizations),
                "pii_detected": len(pii),
                "keywords_extracted": len(kw_result) if isinstance(kw_result, list) else 0,
                "categories": len(classification.get("multi_label", [])),
                "correlation_score": correlation_result.get("identity_links", {}).get("score", 0),
                "risk_score": profile.get("risk_score", 0),
                "footprint_score": profile.get("footprint_score", 0),
            },
        }
