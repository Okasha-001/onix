"""
ONIX — Sentiment Analyzer
Multi-method sentiment analysis: VADER, TextBlob, threat assessment, emotion detection
"""


class SentimentAnalyzer:
    """Sentiment and threat level analysis."""

    THREAT_KEYWORDS = {
        "critical": ["attack", "exploit", "hack", "breach", "malware", "ransomware",
                     "zero-day", "0day", "vulnerability", "compromised", "backdoor"],
        "high": ["threat", "suspicious", "phishing", "scam", "fraud", "leaked",
                 "stolen", "unauthorized", "injection", "escalation", "shell"],
        "medium": ["risk", "warning", "alert", "concern", "issue", "problem",
                   "expired", "deprecated", "insecure", "weak"],
        "low": ["monitor", "review", "check", "audit", "investigate",
                "verify", "update", "patch", "fix"],
    }

    EMOTION_LEXICONS = {
        "anger": ["angry", "furious", "rage", "hate", "hostile", "aggressive", "mad"],
        "fear": ["afraid", "scared", "terrified", "panic", "threat", "danger", "alarm"],
        "joy": ["happy", "joy", "excited", "great", "wonderful", "love", "amazing"],
        "sadness": ["sad", "depressed", "grief", "sorrow", "lonely", "miserable"],
        "surprise": ["surprise", "shocked", "unexpected", "amazed", "astonished"],
    }

    def analyze(self, text: str) -> dict:
        """Run full sentiment analysis pipeline."""
        if not text or not text.strip():
            return self._empty_result()
        text = text.strip()
        result = {
            "sentiment": self._vader_sentiment(text),
            "polarity": self._textblob_sentiment(text),
            "threat_level": self._threat_assessment(text),
            "emotions": self._emotion_detection(text),
            "toxicity": self._toxicity_check(text),
            "language": self._detect_language(text),
        }
        return result

    def _vader_sentiment(self, text: str) -> dict:
        """VADER sentiment analysis — optimized for social media text."""
        try:
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
            analyzer = SentimentIntensityAnalyzer()
            scores = analyzer.polarity_scores(text)
            compound = scores["compound"]
            if compound >= 0.05:
                label = "positive"
            elif compound <= -0.05:
                label = "negative"
            else:
                label = "neutral"
            return {
                "compound": compound, "positive": scores["pos"],
                "negative": scores["neg"], "neutral": scores["neu"],
                "label": label,
            }
        except ImportError:
            return self._simple_sentiment(text)

    def _simple_sentiment(self, text: str) -> dict:
        """Fallback simple sentiment without external libraries."""
        positive_words = {"good", "great", "excellent", "amazing", "love", "wonderful",
                          "fantastic", "best", "happy", "perfect", "awesome", "beautiful"}
        negative_words = {"bad", "terrible", "horrible", "hate", "worst", "ugly", "awful",
                          "poor", "disgusting", "evil", "dangerous", "toxic", "scam"}
        words = set(text.lower().split())
        pos_count = len(words & positive_words)
        neg_count = len(words & negative_words)
        total = pos_count + neg_count
        if total == 0:
            compound = 0
            label = "neutral"
        else:
            compound = (pos_count - neg_count) / total
            label = "positive" if compound > 0 else ("negative" if compound < 0 else "neutral")
        return {"compound": compound, "positive": pos_count, "negative": neg_count,
                "neutral": 0, "label": label}

    def _textblob_sentiment(self, text: str) -> dict:
        """TextBlob polarity and subjectivity."""
        try:
            from textblob import TextBlob
            blob = TextBlob(text)
            return {
                "polarity": blob.sentiment.polarity,  # -1 to 1
                "subjectivity": blob.sentiment.subjectivity,  # 0 to 1
            }
        except ImportError:
            # Fallback
            return {"polarity": 0, "subjectivity": 0.5}

    def _threat_assessment(self, text: str) -> dict:
        """Assess threat level from text content."""
        text_lower = text.lower()
        found_threats = {"critical": [], "high": [], "medium": [], "low": []}
        for level, keywords in self.THREAT_KEYWORDS.items():
            for kw in keywords:
                if kw in text_lower:
                    found_threats[level].append(kw)
        if found_threats["critical"]:
            level = "critical"
            score = 0.9
        elif found_threats["high"]:
            level = "high"
            score = 0.7
        elif found_threats["medium"]:
            level = "medium"
            score = 0.5
        elif found_threats["low"]:
            level = "low"
            score = 0.3
        else:
            level = "info"
            score = 0.1
        total_found = sum(len(v) for v in found_threats.values())
        return {
            "level": level, "score": score,
            "keywords_found": total_found,
            "details": {k: v for k, v in found_threats.items() if v},
        }

    def _emotion_detection(self, text: str) -> dict:
        """Detect emotions in text."""
        text_lower = text.lower()
        words = set(text_lower.split())
        emotions = {}
        for emotion, lexicon in self.EMOTION_LEXICONS.items():
            matches = words & set(lexicon)
            if matches:
                emotions[emotion] = len(matches)
        if emotions:
            dominant = max(emotions, key=emotions.get)
        else:
            dominant = "neutral"
        return {"emotions": emotions, "dominant": dominant}

    def _toxicity_check(self, text: str) -> dict:
        """Basic toxicity detection."""
        toxic_patterns = [
            "kill", "die", "murder", "bomb", "shoot", "stab", "attack",
            "idiot", "stupid", "dumb", "shut up", "loser",
        ]
        text_lower = text.lower()
        found = [p for p in toxic_patterns if p in text_lower]
        is_toxic = len(found) > 0
        score = min(1.0, len(found) * 0.2)
        return {"is_toxic": is_toxic, "score": score, "triggers": found[:5]}

    def _detect_language(self, text: str) -> dict:
        """Offline language detection using langdetect (no external API calls)."""
        try:
            from langdetect import detect, detect_langs
            lang = detect(text[:500])
            # Get confidence from probabilities
            probs = detect_langs(text[:500])
            confidence = probs[0].prob if probs else 0.5
            return {"language": lang, "confidence": round(confidence, 2)}
        except ImportError:
            # Fallback: simple character-range heuristic (fully offline)
            sample = text[:500]
            arabic = sum(1 for c in sample if '\u0600' <= c <= '\u06FF')
            cjk = sum(1 for c in sample if '\u4e00' <= c <= '\u9fff')
            cyrillic = sum(1 for c in sample if '\u0400' <= c <= '\u04FF')
            latin = sum(1 for c in sample if 'a' <= c.lower() <= 'z')
            counts = {"ar": arabic, "zh": cjk, "ru": cyrillic, "en": latin}
            best = max(counts, key=counts.get)
            total = sum(counts.values()) or 1
            return {"language": best, "confidence": round(counts[best] / total, 2)}
        except Exception:
            return {"language": "unknown", "confidence": 0}

    def _empty_result(self) -> dict:
        return {
            "sentiment": {"compound": 0, "label": "neutral"},
            "polarity": {"polarity": 0, "subjectivity": 0},
            "threat_level": {"level": "info", "score": 0},
            "emotions": {"dominant": "neutral"},
            "toxicity": {"is_toxic": False, "score": 0},
            "language": {"language": "unknown", "confidence": 0},
        }
