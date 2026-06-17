"""Post/text NLP profiler — local spaCy + VADER + Arabic dialect."""
from __future__ import annotations

import re


class PostNlpProfiler:
    def analyze_text(self, text: str) -> dict:
        clean = (text or "").strip()
        if not clean:
            return {"status": "error", "error": "empty text"}

        out = {"status": "ok", "entities": [], "keywords": [], "sentiment": {}, "dialect": {}}

        try:
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
            out["sentiment"] = SentimentIntensityAnalyzer().polarity_scores(clean)
        except Exception:
            pass

        if re.search(r"[\u0600-\u06FF]", clean):
            try:
                from core.intelligence.arabic_dialect_profiler import ArabicDialectProfiler
                out["dialect"] = ArabicDialectProfiler().profile_text(clean)
            except Exception:
                pass

        try:
            import spacy
            nlp = spacy.load("en_core_web_sm")
            doc = nlp(clean[:100000])
            out["entities"] = [
                {"text": ent.text, "label": ent.label_}
                for ent in doc.ents[:30]
            ]
            out["keywords"] = [
                chunk.text for chunk in doc.noun_chunks
            ][:20]
        except Exception:
            words = [w for w in re.findall(r"\w+", clean.lower()) if len(w) > 3]
            freq = {}
            for w in words:
                freq[w] = freq.get(w, 0) + 1
            out["keywords"] = [k for k, _ in sorted(freq.items(), key=lambda x: -x[1])[:15]]

        return out

    def analyze_posts(self, posts: list[str]) -> dict:
        combined = "\n".join(p for p in posts if p)
        base = self.analyze_text(combined)
        base["post_count"] = len(posts)
        return base
