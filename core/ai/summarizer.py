"""
ONIX — Summarizer (Upgraded)
TextRank-based extractive summarization + executive summary + threat assessment
"""
import re
from collections import Counter


class Summarizer:
    """Advanced extractive summarization with TextRank-inspired algorithm."""

    def summarize(self, text: str, max_sentences: int = 5) -> str:
        """TextRank-based extractive summarization."""
        if not text or len(text.strip()) < 50:
            return text.strip() if text else ""
        sentences = self._split_sentences(text)
        if len(sentences) <= max_sentences:
            return " ".join(sentences)
        # Score sentences
        scores = self._score_sentences(sentences)
        # Select top sentences maintaining original order
        ranked = sorted(range(len(sentences)), key=lambda i: scores[i], reverse=True)
        selected = sorted(ranked[:max_sentences])
        return " ".join(sentences[i] for i in selected)

    def executive_summary(self, text: str, results: list[dict] = None,
                          entities: list[dict] = None) -> str:
        """Generate a concise executive summary."""
        parts = []
        if results:
            found = [r for r in results if r.get("status") == "found"]
            not_found = [r for r in results if r.get("status") == "not_found"]
            parts.append(f"OSINT scan returned {len(found)} positive result(s) across {len(results)} checked source(s).")
            # Top sources
            sources = [r.get("source", "") for r in found[:5]]
            if sources:
                parts.append(f"Key findings on: {', '.join(sources)}.")
        if entities:
            # Group by category
            cats = Counter(e.get("category") for e in entities)
            cat_summary = ", ".join(f"{c} ({n})" for c, n in cats.most_common(5))
            parts.append(f"Entities identified: {cat_summary}.")
            # People
            people = [e["text"] for e in entities if e.get("category") == "person"]
            if people:
                parts.append(f"People mentioned: {', '.join(people[:5])}.")
            # Locations
            locations = [e["text"] for e in entities if e.get("category") == "location"]
            if locations:
                parts.append(f"Locations associated: {', '.join(locations[:5])}.")
        if text:
            key_summary = self.summarize(text, max_sentences=2)
            if key_summary:
                parts.append(key_summary)
        return " ".join(parts)

    def threat_summary(self, analysis: dict) -> str:
        """Generate a threat-focused summary."""
        parts = []
        sentiment = analysis.get("sentiment", {})
        threat = sentiment.get("threat_level", {})
        level = threat.get("level", "info")
        parts.append(f"Threat Level: {level.upper()}")
        keywords = threat.get("keywords_found", 0)
        if keywords:
            parts.append(f"({keywords} threat indicators detected)")
            details = threat.get("details", {})
            for severity, kws in details.items():
                if kws:
                    parts.append(f"{severity}: {', '.join(kws[:3])}")
        sentiment_data = sentiment.get("sentiment", {})
        label = sentiment_data.get("label", "neutral")
        compound = sentiment_data.get("compound", 0)
        parts.append(f"Sentiment: {label} ({compound:+.2f})")
        toxicity = sentiment.get("toxicity", {})
        if toxicity.get("is_toxic"):
            parts.append(f"⚠️ Toxic content detected (score: {toxicity.get('score', 0):.2f})")
        return " | ".join(parts)

    def bullet_findings(self, results: list[dict], max_items: int = 10) -> list[str]:
        """Generate bullet-point key findings."""
        findings = []
        found = [r for r in results if r.get("status") == "found"]
        for r in found[:max_items]:
            source = r.get("source", "Unknown")
            title = r.get("title", "")
            findings.append(f"• [{source}] {title}")
        return findings

    def _split_sentences(self, text: str) -> list[str]:
        """Split text into sentences."""
        # Simple sentence splitter
        sentences = re.split(r'(?<=[.!?])\s+', text.strip())
        # Filter very short sentences
        return [s.strip() for s in sentences if len(s.strip()) > 15]

    def _score_sentences(self, sentences: list[str]) -> list[float]:
        """Score sentences using TextRank-inspired algorithm."""
        n = len(sentences)
        if n == 0:
            return []
        # Build word frequency
        all_words = []
        for s in sentences:
            words = re.findall(r'\w+', s.lower())
            all_words.extend(words)
        word_freq = Counter(all_words)
        # Remove stop words (basic)
        stop_words = {"the", "a", "an", "is", "are", "was", "were", "be", "been",
                      "in", "on", "at", "to", "for", "of", "and", "or", "but",
                      "it", "its", "this", "that", "from", "with", "by", "as",
                      "not", "no", "do", "does", "did", "have", "has", "had",
                      "will", "would", "could", "should", "may", "might", "can",
                      "if", "then", "than", "so", "up", "out", "about", "into"}
        for sw in stop_words:
            word_freq.pop(sw, None)
        # Score each sentence
        scores = []
        for i, s in enumerate(sentences):
            words = re.findall(r'\w+', s.lower())
            if not words:
                scores.append(0)
                continue
            # Word importance score
            word_score = sum(word_freq.get(w, 0) for w in words) / len(words)
            # Position bonus (first and last sentences are important)
            position_bonus = 0
            if i == 0:
                position_bonus = 2.0
            elif i == n - 1:
                position_bonus = 1.0
            elif i <= 2:
                position_bonus = 1.5
            # Length bonus (prefer medium-length sentences)
            length = len(words)
            length_bonus = 1.0 if 10 <= length <= 30 else 0.5
            # Named entity bonus
            has_caps = sum(1 for w in s.split() if w[0].isupper()) if s else 0
            entity_bonus = min(2.0, has_caps * 0.3)
            total = word_score + position_bonus + length_bonus + entity_bonus
            scores.append(total)
        return scores
