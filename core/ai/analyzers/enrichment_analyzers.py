"""Enrichment models: phone intelligence, email validity, text summary."""
from __future__ import annotations

import re

from core.ai.analyzers import BaseAnalyzer
from core.ai.analyzers.text_analyzers import _text

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@([A-Za-z0-9.\-]+\.[A-Za-z]{2,})$")
_SENT_SPLIT = re.compile(r"(?<=[.!?؟])\s+")


class PhoneNumberAnalyzer(BaseAnalyzer):
    id = "phone_intel"
    task = "phone"
    name_en = "Phone Number Intelligence"
    name_ar = "تحليل رقم الهاتف"
    requires = ("phonenumbers",)
    category = "contact"

    def analyze(self, payload) -> dict:
        import phonenumbers
        from phonenumbers import carrier, geocoder, timezone as pn_tz

        raw = _text(payload).strip()
        parsed = None
        for region in (None, "EG"):
            try:
                parsed = phonenumbers.parse(raw, region)
                break
            except Exception:
                continue
        if parsed is None:
            return self._result("Could not parse number", f"'{raw}' is not a phone number.",
                                status="unknown")
        valid = phonenumbers.is_valid_number(parsed)
        types = {0: "fixed line", 1: "mobile", 2: "fixed/mobile", 3: "toll free",
                 4: "premium", 5: "shared cost", 6: "VoIP", 7: "personal",
                 8: "pager", 9: "UAN", 10: "voicemail", 27: "emergency"}
        ntype = types.get(phonenumbers.number_type(parsed), "unknown")
        region = phonenumbers.region_code_for_number(parsed)
        return self._result(
            f"{'Valid' if valid else 'Invalid'} {ntype} number ({region})",
            f"Carrier: {carrier.name_for_number(parsed, 'en') or '?'} | "
            f"Location: {geocoder.description_for_number(parsed, 'en') or '?'} | "
            f"TZ: {', '.join(pn_tz.time_zones_for_number(parsed)) or '?'}",
            {"valid": valid, "type": ntype, "region": region,
             "carrier": carrier.name_for_number(parsed, "en"),
             "location": geocoder.description_for_number(parsed, "en"),
             "e164": phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164),
             "timezones": list(pn_tz.time_zones_for_number(parsed))},
        )


class EmailValidityAnalyzer(BaseAnalyzer):
    id = "email_validity"
    task = "email"
    name_en = "Email Validity & MX"
    name_ar = "صحة الإيميل و MX"
    category = "contact"

    def analyze(self, payload) -> dict:
        email = _text(payload).strip().lower()
        m = _EMAIL_RE.match(email)
        if not m:
            return self._result("Invalid email syntax", f"'{email}' is not a valid address.",
                                {"valid_syntax": False}, status="not_found")
        domain = m.group(1)
        mx: list[str] = []
        try:
            import dns.resolver

            for r in dns.resolver.resolve(domain, "MX", lifetime=6):
                mx.append(str(r.exchange).rstrip("."))
        except Exception:
            pass
        deliverable = bool(mx)
        disposable = self._is_disposable(domain)
        return self._result(
            f"Valid syntax | {'has MX' if deliverable else 'no MX found'}"
            + (" | disposable" if disposable else ""),
            f"Domain: {domain} | MX: {', '.join(mx[:5]) or 'none/unknown'}",
            {"valid_syntax": True, "domain": domain, "mx": mx,
             "deliverable": deliverable, "disposable": disposable},
            status="found",
        )

    @staticmethod
    def _is_disposable(domain: str) -> bool:
        try:
            from pathlib import Path
            for name in ("Disposable_Email_Domains_Live.txt", "Disposable_Email_Domains_Real.csv"):
                p = Path("datasets") / name
                if p.exists():
                    text = p.read_text(encoding="utf-8", errors="ignore").lower()
                    return domain in text
        except Exception:
            pass
        return False


class TextSummarizer(BaseAnalyzer):
    id = "summarize"
    task = "summary"
    name_en = "Extractive Text Summarizer"
    name_ar = "ملخّص النص"

    _STOP = {"the", "a", "an", "and", "or", "to", "of", "in", "is", "are", "was",
             "في", "من", "على", "و", "ان", "أن", "هذا", "هذه", "التي", "الذي"}

    def analyze(self, payload) -> dict:
        text = _text(payload).strip()
        sentences = [s.strip() for s in _SENT_SPLIT.split(text) if s.strip()]
        if len(sentences) <= 3:
            return self._result("Text too short to summarize", text[:200],
                                {"summary": sentences}, status="found" if sentences else "unknown")
        from collections import Counter

        words = re.findall(r"[\w؀-ۿ]+", text.lower())
        freq = Counter(w for w in words if w not in self._STOP and len(w) > 2)
        scored = []
        for i, s in enumerate(sentences):
            sw = re.findall(r"[\w؀-ۿ]+", s.lower())
            score = sum(freq.get(w, 0) for w in sw) / max(1, len(sw))
            scored.append((score, i, s))
        top = sorted(scored, reverse=True)[:3]
        summary = [s for _, _, s in sorted(top, key=lambda t: t[1])]
        return self._result(
            f"Summary ({len(summary)} sentence(s) from {len(sentences)})",
            " ".join(summary),
            {"summary": summary, "original_sentences": len(sentences)},
        )


ANALYZERS = [
    PhoneNumberAnalyzer,
    EmailValidityAnalyzer,
    TextSummarizer,
]
