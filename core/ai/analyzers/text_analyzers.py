"""Light, dependency-free text analyzers."""
from __future__ import annotations

import re
from collections import Counter

from core.ai.analyzers import BaseAnalyzer

_EMOJI_RE = re.compile(
    "[" "\U0001F300-\U0001FAFF" "\U00002600-\U000027BF" "\U0001F1E6-\U0001F1FF"
    "\U00002190-\U000021FF" "\U00002B00-\U00002BFF" "]"
)
_HASHTAG_RE = re.compile(r"#\w+", re.UNICODE)
_MENTION_RE = re.compile(r"@\w+")
_URL_RE = re.compile(r"https?://[^\s]+")

# Dialect marker lexicons (small, indicative — not a classifier).
_DIALECT_MARKERS = {
    "Egyptian": ["ازيك", "عايز", "عاوز", "كده", "اوي", "بتاع", "مش", "فين", "ايه", "ازاي", "دلوقتي", "خالص"],
    "Gulf": ["شلونك", "وايد", "شفيك", "ابغى", "زين", "چذي", "هسه", "بعد"],
    "Levantine": ["هلق", "كتير", "شو", "هيك", "منيح", "لسا", "كرمال", "بدي"],
    "Maghrebi": ["بزاف", "واش", "دابا", "خويا", "بصح", "كيفاش"],
}


class ArabicDialectAnalyzer(BaseAnalyzer):
    id = "arabic_dialect"
    task = "arabic_dialect"
    name_en = "Arabic Dialect Detector"
    name_ar = "كاشف اللهجة العربية"

    def analyze(self, payload) -> dict:
        text = _text(payload)
        scores = {d: sum(text.count(m) for m in markers) for d, markers in _DIALECT_MARKERS.items()}
        best = max(scores, key=scores.get) if any(scores.values()) else "MSA / Unknown"
        return self._result(
            f"Dialect: {best}",
            f"Marker hits: " + ", ".join(f"{k}={v}" for k, v in scores.items() if v),
            {"dialect": best, "scores": scores},
        )


class EmojiToneAnalyzer(BaseAnalyzer):
    id = "emoji_tone"
    task = "tone"
    name_en = "Emoji & Tone Analyzer"
    name_ar = "محلل الإيموجي والنبرة"

    def analyze(self, payload) -> dict:
        text = _text(payload)
        emojis = _EMOJI_RE.findall(text)
        exclaim = text.count("!") + text.count("؟") + text.count("?")
        caps_words = sum(1 for w in text.split() if len(w) > 2 and w.isupper())
        tone = "neutral"
        if len(emojis) >= 3 or exclaim >= 3:
            tone = "expressive"
        if caps_words >= 3:
            tone = "intense"
        return self._result(
            f"Tone: {tone} ({len(emojis)} emojis)",
            f"Emojis: {len(emojis)} | Exclamations: {exclaim} | SHOUTING words: {caps_words}",
            {"tone": tone, "emoji_count": len(emojis), "exclamations": exclaim,
             "caps_words": caps_words, "emojis": Counter(emojis).most_common(10)},
        )


class HashtagMentionAnalyzer(BaseAnalyzer):
    id = "hashtag_mention"
    task = "entities"
    name_en = "Hashtag / Mention / URL Extractor"
    name_ar = "مستخرج الهاشتاج والمنشن والروابط"

    def analyze(self, payload) -> dict:
        text = _text(payload)
        tags = _HASHTAG_RE.findall(text)
        mentions = _MENTION_RE.findall(text)
        urls = _URL_RE.findall(text)
        return self._result(
            f"{len(tags)} hashtags, {len(mentions)} mentions, {len(urls)} links",
            "Top hashtags: " + ", ".join(t for t, _ in Counter(tags).most_common(8)),
            {"hashtags": tags, "mentions": mentions, "urls": urls,
             "top_hashtags": Counter(tags).most_common(10),
             "top_mentions": Counter(mentions).most_common(10)},
        )


class LanguageDetector(BaseAnalyzer):
    id = "language_detect"
    task = "language"
    name_en = "Script / Language Detector"
    name_ar = "كاشف اللغة"

    def analyze(self, payload) -> dict:
        text = _text(payload)
        arabic = len(re.findall(r"[؀-ۿ]", text))
        latin = len(re.findall(r"[A-Za-z]", text))
        total = arabic + latin
        if not total:
            lang = "unknown"
        elif arabic > latin:
            lang = "Arabic"
        elif latin > arabic * 3:
            lang = "Latin/English"
        else:
            lang = "Mixed (Arabic+Latin)"
        return self._result(
            f"Language: {lang}",
            f"Arabic chars: {arabic} | Latin chars: {latin}",
            {"language": lang, "arabic_chars": arabic, "latin_chars": latin},
        )


class TopicKeywordAnalyzer(BaseAnalyzer):
    id = "topic_keywords"
    task = "topics"
    name_en = "Topic / Keyword Extractor"
    name_ar = "مستخرج المواضيع والكلمات"

    def analyze(self, payload) -> dict:
        text = _text(payload)
        words = re.findall(r"[\w؀-ۿ]{4,}", text.lower())
        stop = {"this", "that", "with", "from", "have", "your", "about", "what",
                "كده", "اللي", "علي", "علشان", "يعني", "كان", "هذا", "هذه"}
        freq = Counter(w for w in words if w not in stop)
        top = freq.most_common(12)
        return self._result(
            "Top keywords: " + ", ".join(w for w, _ in top[:6]),
            f"{len(freq)} distinct content words",
            {"keywords": top},
        )


class ContactInfoMiner(BaseAnalyzer):
    id = "contact_miner"
    task = "entities"
    name_en = "Contact Info Miner"
    name_ar = "مستخرج بيانات التواصل"
    category = "pii"

    def analyze(self, payload) -> dict:
        from core.intelligence.pii_regex_miner import PIIRegExMiner

        items = PIIRegExMiner().mine_text(_text(payload))
        by_type: dict[str, list[str]] = {}
        for it in items:
            by_type.setdefault(it["type"], []).append(it["value"])
        return self._result(
            f"Found {len(items)} contact identifiers",
            " | ".join(f"{k}: {len(v)}" for k, v in by_type.items()) or "none",
            {"identifiers": by_type},
        )


def _text(payload) -> str:
    if isinstance(payload, str):
        return payload
    if isinstance(payload, dict):
        for k in ("text", "content", "description", "body", "value"):
            if payload.get(k):
                return str(payload[k])
        return " ".join(str(v) for v in payload.values())
    if isinstance(payload, (list, tuple)):
        return " ".join(_text(p) for p in payload)
    return str(payload or "")


ANALYZERS = [
    ArabicDialectAnalyzer,
    EmojiToneAnalyzer,
    HashtagMentionAnalyzer,
    LanguageDetector,
    TopicKeywordAnalyzer,
    ContactInfoMiner,
]
