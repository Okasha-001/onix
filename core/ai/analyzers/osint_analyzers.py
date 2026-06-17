"""More OSINT analyzer models: authorship, identity, crypto, URL, sentiment."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from core.ai.analyzers import BaseAnalyzer
from core.ai.analyzers.text_analyzers import _text

_WORD_RE = re.compile(r"[\w؀-ۿ']+", re.UNICODE)
_SENT_RE = re.compile(r"[.!?؟\n]+")
_FUNCTION_WORDS = {
    "the", "a", "an", "and", "or", "but", "of", "to", "in", "on", "for", "with",
    "is", "are", "was", "were", "i", "you", "he", "she", "it", "we", "they",
    "في", "من", "على", "الى", "إلى", "عن", "مع", "هو", "هي", "انا", "أنا", "و", "ان", "أن",
}


class StylometryAnalyzer(BaseAnalyzer):
    id = "stylometry"
    task = "authorship"
    name_en = "Stylometry (writing style)"
    name_ar = "تحليل أسلوب الكتابة"

    def analyze(self, payload) -> dict:
        text = _text(payload)
        words = _WORD_RE.findall(text)
        sentences = [s for s in _SENT_RE.split(text) if s.strip()]
        if not words:
            return self._result("No text", "Provide text to profile.", status="unknown")
        lower = [w.lower() for w in words]
        avg_word = round(sum(len(w) for w in words) / len(words), 2)
        avg_sent = round(len(words) / max(1, len(sentences)), 2)
        lexical_div = round(len(set(lower)) / len(words), 3)
        func_ratio = round(sum(1 for w in lower if w in _FUNCTION_WORDS) / len(words), 3)
        punct = round(sum(text.count(c) for c in ",;:—-\"'()") / max(1, len(text)), 4)
        return self._result(
            f"Style: avg word {avg_word}, avg sentence {avg_sent} words",
            f"Lexical diversity {lexical_div} | function-word ratio {func_ratio}",
            {"avg_word_len": avg_word, "avg_sentence_len": avg_sent,
             "lexical_diversity": lexical_div, "function_word_ratio": func_ratio,
             "punctuation_density": punct, "word_count": len(words),
             "sentence_count": len(sentences)},
        )


class UsernameProfiler(BaseAnalyzer):
    id = "username_profile"
    task = "identity"
    name_en = "Username Profiler"
    name_ar = "تحليل اسم المستخدم"

    def analyze(self, payload) -> dict:
        u = (_text(payload) or "").strip().lstrip("@")
        if not u:
            return self._result("No username", "Provide a username.", status="unknown")
        year = re.search(r"(19\d{2}|20\d{2})", u)
        seps = [c for c in "._-" if c in u]
        tokens = [t for t in re.split(r"[._\-0-9]+", u) if t]
        leet = bool(re.search(r"[0-9]", u)) and any(c.isalpha() for c in u)
        numeric_suffix = re.search(r"(\d+)$", u)
        return self._result(
            f"Username '{u}': {len(tokens)} word-token(s)"
            + (f", year {year.group()}" if year else ""),
            f"Separators: {''.join(seps) or 'none'} | tokens: {', '.join(tokens) or 'none'}",
            {"length": len(u), "tokens": tokens, "separators": seps,
             "embedded_year": year.group() if year else None,
             "numeric_suffix": numeric_suffix.group(1) if numeric_suffix else None,
             "alphanumeric_mix": leet},
        )


class CryptoAddressDetector(BaseAnalyzer):
    id = "crypto_addresses"
    task = "entities"
    name_en = "Crypto Address Detector"
    name_ar = "كاشف عناوين العملات"
    category = "pii"

    _BTC = re.compile(r"\b(bc1[a-z0-9]{20,60}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b")
    _ETH = re.compile(r"\b0x[a-fA-F0-9]{40}\b")
    _TRX = re.compile(r"\bT[1-9A-HJ-NP-Za-km-z]{33}\b")

    def analyze(self, payload) -> dict:
        text = _text(payload)
        btc = sorted(set(self._BTC.findall(text)))
        eth = sorted(set(self._ETH.findall(text)))
        trx = sorted(set(self._TRX.findall(text)))
        total = len(btc) + len(eth) + len(trx)
        return self._result(
            f"Found {total} crypto address(es)",
            f"BTC: {len(btc)} | ETH: {len(eth)} | TRON: {len(trx)}",
            {"bitcoin": btc, "ethereum": eth, "tron": trx},
            status="found" if total else "not_found",
        )


class URLReputationHeuristic(BaseAnalyzer):
    id = "url_reputation"
    task = "url_risk"
    name_en = "URL Reputation Heuristic"
    name_ar = "تقييم خطورة الرابط"

    _RISKY_TLDS = {"zip", "mov", "tk", "ml", "ga", "cf", "gq", "xyz", "top", "click", "work"}

    def analyze(self, payload) -> dict:
        url = _text(payload).strip()
        parsed = urlparse(url if "://" in url else f"http://{url}")
        host = parsed.hostname or ""
        flags = []
        if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host):
            flags.append("IP address as host")
        if host.startswith("xn--") or ".xn--" in host:
            flags.append("punycode (possible homograph)")
        if host.count(".") >= 4:
            flags.append("many subdomains")
        if "@" in (parsed.netloc or ""):
            flags.append("embedded credentials")
        if host.count("-") >= 3:
            flags.append("many hyphens")
        tld = host.rsplit(".", 1)[-1].lower() if "." in host else ""
        if tld in self._RISKY_TLDS:
            flags.append(f"risky TLD .{tld}")
        if parsed.scheme == "http":
            flags.append("no TLS (http)")
        if len(url) > 120:
            flags.append("very long URL")
        risk = "high" if len(flags) >= 3 else ("medium" if flags else "low")
        return self._result(
            f"URL risk: {risk} ({len(flags)} flag(s))",
            "; ".join(flags) or "No obvious risk signals.",
            {"risk": risk, "flags": flags, "host": host},
        )


class GeneralSentimentAnalyzer(BaseAnalyzer):
    id = "sentiment"
    task = "sentiment"
    name_en = "General Sentiment (VADER)"
    name_ar = "تحليل المشاعر العام"
    requires = ("vaderSentiment",)

    def analyze(self, payload) -> dict:
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

        text = _text(payload)
        if not text.strip():
            return self._result("No text", "Provide text.", status="unknown")
        score = SentimentIntensityAnalyzer().polarity_scores(text)
        c = score["compound"]
        label = "positive" if c >= 0.05 else ("negative" if c <= -0.05 else "neutral")
        return self._result(f"Sentiment: {label} ({c:+.2f})",
                            f"pos {score['pos']} / neu {score['neu']} / neg {score['neg']}",
                            {"label": label, **score})


class PerceptualImageHasher(BaseAnalyzer):
    id = "image_phash"
    task = "image_fingerprint"
    name_en = "Perceptual Image Hash"
    name_ar = "بصمة الصورة الإدراكية"
    requires = ("imagehash", "PIL")
    category = "image"

    def analyze(self, payload) -> dict:
        import imagehash
        from PIL import Image

        path = payload.get("image_path") if isinstance(payload, dict) else str(payload)
        if not path:
            return self._result("No image path", "Provide an image path.", status="unknown")
        img = Image.open(path)
        ph = str(imagehash.phash(img))
        ah = str(imagehash.average_hash(img))
        dh = str(imagehash.dhash(img))
        return self._result(
            f"phash: {ph}",
            "Perceptual hashes for near-duplicate / reverse matching.",
            {"phash": ph, "average_hash": ah, "dhash": dh},
        )


class SpacyNERAnalyzer(BaseAnalyzer):
    id = "spacy_ner"
    task = "nlp_entities"
    name_en = "spaCy Named Entities"
    name_ar = "استخراج الكيانات spaCy"
    requires = ("spacy",)

    _nlp = None

    def analyze(self, payload) -> dict:
        import spacy

        text = _text(payload)
        if not text.strip():
            return self._result("No text", "Provide text.", status="unknown")
        if SpacyNERAnalyzer._nlp is None:
            try:
                SpacyNERAnalyzer._nlp = spacy.load("en_core_web_sm")
            except Exception:
                return self._result(
                    "spaCy model not installed",
                    "Run `python -m spacy download en_core_web_sm` (free) to enable NER.",
                    {"available": True, "model": False}, status="unknown",
                )
        doc = SpacyNERAnalyzer._nlp(text[:5000])
        ents: dict[str, list[str]] = {}
        for e in doc.ents:
            ents.setdefault(e.label_, [])
            if e.text not in ents[e.label_]:
                ents[e.label_].append(e.text)
        total = sum(len(v) for v in ents.values())
        return self._result(
            f"Extracted {total} named entit(ies)",
            " | ".join(f"{k}: {len(v)}" for k, v in ents.items()) or "none",
            {"entities": ents},
        )


ANALYZERS = [
    StylometryAnalyzer,
    UsernameProfiler,
    CryptoAddressDetector,
    URLReputationHeuristic,
    GeneralSentimentAnalyzer,
    PerceptualImageHasher,
    SpacyNERAnalyzer,
]
