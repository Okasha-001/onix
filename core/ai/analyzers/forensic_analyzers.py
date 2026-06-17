"""
Forensic / leak-triage models (pure, offline, desktop).

A batch of fast, dependency-free analyzers that are invaluable when triaging
leaked dumps, pastes, configs and scraped text: detect payment data, secrets,
tokens, hashes, encoded blobs, IDs and coordinates, and derive handles/lookalike
domains. All regex/algorithmic — no network, no keys.
"""
from __future__ import annotations

import base64
import json
import re

from core.ai.analyzers import BaseAnalyzer
from core.ai.analyzers.text_analyzers import _text


def _luhn_ok(number: str) -> bool:
    digits = [int(c) for c in number if c.isdigit()]
    if len(digits) < 12:
        return False
    checksum = 0
    parity = len(digits) % 2
    for i, d in enumerate(digits):
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        checksum += d
    return checksum % 10 == 0


class CreditCardDetector(BaseAnalyzer):
    id = "credit_cards"
    task = "pii"
    name_en = "Credit Card Detector (Luhn)"
    name_ar = "كاشف بطاقات الائتمان"
    category = "pii"

    _RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")

    def analyze(self, payload) -> dict:
        text = _text(payload)
        valid = []
        for m in self._RE.findall(text):
            digits = re.sub(r"[ -]", "", m)
            if 13 <= len(digits) <= 19 and _luhn_ok(digits):
                valid.append(digits[:6] + "…" + digits[-4:])
        return self._result(
            f"{len(valid)} Luhn-valid card number(s)",
            ", ".join(valid[:8]) or "No valid card numbers found.",
            {"masked_cards": valid, "count": len(valid)},
            status="found" if valid else "not_found",
        )


class IBANValidator(BaseAnalyzer):
    id = "iban"
    task = "pii"
    name_en = "IBAN Detector / Validator"
    name_ar = "مدقّق IBAN"
    category = "pii"

    # IBANs are usually written in groups of four separated by spaces. Match the
    # grouped form (CC + 2 check digits, then 4-char groups + a 1-3 char tail) so
    # spaced IBANs are caught, without letting a space bleed into the next word.
    _RE = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,8}(?: ?[A-Z0-9]{1,3})?\b")

    def analyze(self, payload) -> dict:
        text = _text(payload).upper()
        valid = []
        for cand in self._RE.findall(text):
            compact = cand.replace(" ", "")
            if self._mod97(compact) and compact not in valid:
                valid.append(compact)
        return self._result(
            f"{len(valid)} valid IBAN(s)",
            ", ".join(valid[:6]) or "No valid IBANs found.",
            {"ibans": valid},
            status="found" if valid else "not_found",
        )

    @staticmethod
    def _mod97(iban: str) -> bool:
        rearranged = iban[4:] + iban[:4]
        digits = "".join(str(int(c, 36)) if c.isalpha() else c for c in rearranged)
        try:
            return int(digits) % 97 == 1
        except ValueError:
            return False


class JWTDecoder(BaseAnalyzer):
    id = "jwt_decode"
    task = "secrets"
    name_en = "JWT Decoder"
    name_ar = "فاكّ JWT"
    category = "secrets"

    _RE = re.compile(r"\beyJ[A-Za-z0-9_\-]+\.eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]*")

    def analyze(self, payload) -> dict:
        text = _text(payload)
        tokens = self._RE.findall(text)
        decoded = []
        for tok in tokens[:5]:
            parts = tok.split(".")
            try:
                header = self._b64json(parts[0])
                body = self._b64json(parts[1])
                decoded.append({"header": header, "payload": body,
                                "interesting": {k: body.get(k) for k in
                                                ("iss", "sub", "email", "name", "exp", "aud")
                                                if k in body}})
            except Exception:
                continue
        return self._result(
            f"Decoded {len(decoded)} JWT(s)",
            "; ".join(str(d["interesting"]) for d in decoded) or "No JWTs decoded.",
            {"tokens": decoded},
            status="found" if decoded else "not_found",
        )

    @staticmethod
    def _b64json(seg: str) -> dict:
        pad = "=" * (-len(seg) % 4)
        return json.loads(base64.urlsafe_b64decode(seg + pad))


class SecretKeyFinder(BaseAnalyzer):
    id = "secret_finder"
    task = "secrets"
    name_en = "Secret / API Key Finder"
    name_ar = "كاشف المفاتيح والأسرار"
    category = "secrets"

    _PATTERNS = {
        "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        "google_api_key": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
        "slack_token": re.compile(r"\bxox[baprs]-[0-9A-Za-z\-]{10,48}\b"),
        "github_token": re.compile(r"\bgh[pousr]_[0-9A-Za-z]{36,}\b"),
        "stripe_key": re.compile(r"\b[sp]k_live_[0-9a-zA-Z]{24,}\b"),
        "private_key_block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----"),
        "jwt": re.compile(r"\beyJ[A-Za-z0-9_\-]+\.eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"),
    }

    def analyze(self, payload) -> dict:
        text = _text(payload)
        found = {}
        for kind, pat in self._PATTERNS.items():
            hits = sorted(set(pat.findall(text)))
            if hits:
                found[kind] = [self._mask(h) for h in hits]
        total = sum(len(v) for v in found.values())
        return self._result(
            f"{total} secret(s) detected" if total else "No secrets detected",
            " | ".join(f"{k}: {len(v)}" for k, v in found.items()) or
            "No API keys / tokens / private keys found.",
            {"secrets": found, "count": total},
            status="found" if total else "not_found",
        )

    @staticmethod
    def _mask(s: str) -> str:
        return s if len(s) <= 12 else s[:6] + "…" + s[-4:]


class HashTypeIdentifier(BaseAnalyzer):
    id = "hash_type"
    task = "forensic"
    name_en = "Hash Type Identifier"
    name_ar = "محدّد نوع الهاش"
    category = "forensic"

    _BY_LEN = {32: ["MD5", "NTLM", "MD4"], 40: ["SHA-1"], 56: ["SHA-224"],
               64: ["SHA-256", "SHA3-256"], 96: ["SHA-384"], 128: ["SHA-512", "SHA3-512"]}

    def analyze(self, payload) -> dict:
        h = _text(payload).strip()
        if h.startswith("$2a$") or h.startswith("$2b$") or h.startswith("$2y$"):
            cand = ["bcrypt"]
        elif h.startswith("$argon2"):
            cand = ["Argon2"]
        elif h.startswith("$6$"):
            cand = ["sha512crypt"]
        elif h.startswith("$1$"):
            cand = ["md5crypt"]
        elif re.fullmatch(r"[0-9a-fA-F]+", h):
            cand = self._BY_LEN.get(len(h), [])
        else:
            cand = []
        if not cand:
            return self._result("Unknown hash type", f"Could not identify '{h[:24]}…'.",
                                {"candidates": []}, status="not_found")
        return self._result(f"Likely: {', '.join(cand)}",
                            f"Length {len(h)} | candidates: {', '.join(cand)}",
                            {"candidates": cand, "length": len(h)})


class Base64Decoder(BaseAnalyzer):
    id = "base64_decode"
    task = "forensic"
    name_en = "Base64 Blob Decoder"
    name_ar = "فاكّ Base64"
    category = "forensic"

    _RE = re.compile(r"\b[A-Za-z0-9+/]{16,}={0,2}\b")

    def analyze(self, payload) -> dict:
        text = _text(payload)
        decoded = []
        for blob in self._RE.findall(text)[:20]:
            if len(blob) % 4 != 0:
                continue
            try:
                raw = base64.b64decode(blob, validate=True)
                s = raw.decode("utf-8", errors="strict")
            except Exception:
                continue
            printable = sum(1 for c in s if c.isprintable() or c.isspace())
            if s and printable / len(s) > 0.85 and any(c.isalnum() for c in s):
                decoded.append({"encoded": blob[:24] + ("…" if len(blob) > 24 else ""),
                                "decoded": s[:160]})
        return self._result(
            f"Decoded {len(decoded)} base64 blob(s)",
            "; ".join(d["decoded"] for d in decoded[:4]) or "No printable base64 found.",
            {"decoded": decoded},
            status="found" if decoded else "not_found",
        )


class EgyptianIDDecoder(BaseAnalyzer):
    id = "egypt_national_id"
    task = "pii"
    name_en = "Egyptian National ID Decoder"
    name_ar = "فاكّ الرقم القومي المصري"
    category = "pii"

    _GOV = {"01": "Cairo", "02": "Alexandria", "03": "Port Said", "04": "Suez",
            "11": "Damietta", "12": "Dakahlia", "13": "Sharqia", "14": "Qalyubia",
            "15": "Kafr El Sheikh", "16": "Gharbia", "17": "Monufia", "18": "Beheira",
            "19": "Ismailia", "21": "Giza", "22": "Beni Suef", "23": "Fayoum",
            "24": "Minya", "25": "Asyut", "26": "Sohag", "27": "Qena", "28": "Aswan",
            "29": "Luxor", "31": "Red Sea", "32": "New Valley", "33": "Matrouh",
            "34": "North Sinai", "35": "South Sinai", "88": "Outside Egypt"}

    _RE = re.compile(r"\b([23]\d{13})\b")

    def analyze(self, payload) -> dict:
        text = _text(payload)
        out = []
        for val in sorted(set(self._RE.findall(text))):
            century = "19" if val[0] == "2" else "20"
            dob = f"{century}{val[1:3]}-{val[3:5]}-{val[5:7]}"
            gov = self._GOV.get(val[7:9], "Unknown")
            gender = "Male" if int(val[12]) % 2 else "Female"
            out.append({"id": val, "dob": dob, "governorate": gov, "gender": gender})
        if not out:
            return self._result("No Egyptian National ID found", "", {"ids": []},
                                status="not_found")
        first = out[0]
        return self._result(
            f"{len(out)} national ID(s) decoded",
            f"e.g. {first['id']}: born {first['dob']}, {first['gender']}, {first['governorate']}",
            {"ids": out},
        )


class CoordinateExtractor(BaseAnalyzer):
    id = "coordinates"
    task = "geo"
    name_en = "Coordinate Extractor"
    name_ar = "مستخرج الإحداثيات"
    category = "geo"

    _RE = re.compile(r"(-?\d{1,3}\.\d{3,}),\s*(-?\d{1,3}\.\d{3,})")

    def analyze(self, payload) -> dict:
        text = _text(payload)
        coords = []
        for lat, lon in self._RE.findall(text):
            la, lo = float(lat), float(lon)
            if -90 <= la <= 90 and -180 <= lo <= 180:
                coords.append([round(la, 6), round(lo, 6)])
        return self._result(
            f"{len(coords)} coordinate pair(s) found",
            "; ".join(f"{c[0]},{c[1]}" for c in coords[:6]) or "No coordinates found.",
            {"coordinates": coords},
            status="found" if coords else "not_found",
        )


class TyposquatGenerator(BaseAnalyzer):
    id = "typosquat"
    task = "infrastructure"
    name_en = "Typosquat Domain Generator"
    name_ar = "مولّد النطاقات المشابهة"
    category = "infrastructure"

    _HOMOGLYPH = {"o": "0", "l": "1", "i": "1", "e": "3", "a": "@", "s": "5"}
    _TLDS = ["com", "net", "org", "co", "io", "info"]

    def analyze(self, payload) -> dict:
        domain = _text(payload).strip().lower()
        if "." not in domain:
            return self._result("Not a domain", "Provide a domain name.", status="unknown")
        name, _, tld = domain.rpartition(".")
        variants = set()
        # omission + adjacent swap + duplication
        for i in range(len(name)):
            variants.add((name[:i] + name[i + 1:]) + "." + tld)
            variants.add((name[:i] + name[i] * 2 + name[i + 1:]) + "." + tld)
            if i + 1 < len(name):
                variants.add((name[:i] + name[i + 1] + name[i] + name[i + 2:]) + "." + tld)
        # homoglyph substitutions
        for ch, sub in self._HOMOGLYPH.items():
            if ch in name and sub.isalnum():
                variants.add(name.replace(ch, sub, 1) + "." + tld)
        # TLD swaps
        for t in self._TLDS:
            if t != tld:
                variants.add(name + "." + t)
        variants.discard(domain)
        out = sorted(v for v in variants if v and not v.startswith("."))
        return self._result(
            f"{len(out)} lookalike domain(s) generated",
            ", ".join(out[:10]),
            {"original": domain, "variants": out[:60]},
        )


class SocialHandleExpander(BaseAnalyzer):
    id = "handle_expand"
    task = "identity"
    name_en = "Social Handle Expander"
    name_ar = "موسّع حسابات السوشيال"
    category = "identity"

    _PLATFORMS = {
        "Twitter/X": "https://x.com/{}",
        "Instagram": "https://instagram.com/{}",
        "Facebook": "https://facebook.com/{}",
        "TikTok": "https://tiktok.com/@{}",
        "GitHub": "https://github.com/{}",
        "Telegram": "https://t.me/{}",
        "YouTube": "https://youtube.com/@{}",
        "Reddit": "https://reddit.com/user/{}",
    }

    def analyze(self, payload) -> dict:
        handle = _text(payload).strip().lstrip("@")
        if not handle:
            return self._result("No handle", "Provide a username/handle.", status="unknown")
        urls = {p: tmpl.format(handle) for p, tmpl in self._PLATFORMS.items()}
        return self._result(
            f"Candidate profile URLs for @{handle} on {len(urls)} platforms",
            "Leads to verify (existence not checked): " + ", ".join(urls.values()),
            {"handle": handle, "candidate_urls": urls},
        )


class ReadabilityAnalyzer(BaseAnalyzer):
    id = "readability"
    task = "authorship"
    name_en = "Readability (Flesch)"
    name_ar = "قابلية القراءة"

    def analyze(self, payload) -> dict:
        text = _text(payload)
        words = re.findall(r"[A-Za-z]+", text)
        sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
        if len(words) < 5 or not sentences:
            return self._result("Text too short", "Provide a longer English text.",
                                status="unknown")
        syllables = sum(self._syllables(w) for w in words)
        wps = len(words) / len(sentences)
        spw = syllables / len(words)
        score = round(206.835 - 1.015 * wps - 84.6 * spw, 1)
        level = ("very easy" if score >= 80 else "standard" if score >= 60
                 else "fairly difficult" if score >= 40 else "difficult")
        return self._result(
            f"Flesch reading ease: {score} ({level})",
            f"{len(words)} words, {len(sentences)} sentences, ~{wps:.1f} words/sentence",
            {"flesch": score, "level": level, "words": len(words),
             "sentences": len(sentences)},
        )

    @staticmethod
    def _syllables(word: str) -> int:
        word = word.lower()
        count = len(re.findall(r"[aeiouy]+", word))
        if word.endswith("e"):
            count -= 1
        return max(1, count)


class HomographDomainDetector(BaseAnalyzer):
    """Flags IDN-homograph / punycode domains used in phishing.

    Decodes punycode (xn--) labels and detects mixed-script hostnames — e.g. a
    Latin domain carrying a Cyrillic or Greek look-alike letter (аpple.com), a
    classic spoofing trick. Pure stdlib (unicodedata + the idna/punycode codecs).
    """
    id = "homograph_domain"
    task = "infrastructure"
    name_en = "IDN Homograph / Punycode Detector"
    name_ar = "كاشف الدومينات المخادعة (IDN/Punycode)"
    category = "infrastructure"

    _DOMAIN_RE = re.compile(r"(?:[\w¡-￿-]{1,63}\.)+[\w¡-￿-]{2,24}", re.UNICODE)

    def analyze(self, payload) -> dict:
        text = _text(payload)
        findings, seen = [], set()
        for host in self._DOMAIN_RE.findall(text):
            host = host.strip(".").lower()
            if host in seen or "." not in host:
                continue
            seen.add(host)
            info = self._inspect(host)
            if info:
                findings.append(info)
        if not findings:
            return self._result(
                "No IDN / homograph domains",
                "No punycode or non-ASCII (look-alike) domains found.",
                {"domains": []}, status="not_found",
            )
        high = [f for f in findings if f["risk"] == "high"]
        return self._result(
            f"{len(findings)} IDN domain(s), {len(high)} high-risk look-alike(s)",
            "; ".join(f"{f['domain']} -> {f['decoded']} [{f['risk']}]" for f in findings[:6]),
            {"domains": findings},
            status="found",
        )

    def _inspect(self, host: str):
        import codecs
        is_puny = "xn--" in host
        if not is_puny and host.isascii():
            return None  # ordinary ASCII domain — not this model's concern
        decoded = host
        if is_puny:
            try:
                decoded = host.encode("ascii").decode("idna")
            except Exception:
                try:
                    decoded = ".".join(
                        lbl[4:].encode("ascii").decode("punycode") if lbl.startswith("xn--") else lbl
                        for lbl in host.split(".")
                    )
                except Exception:
                    decoded = host
        scripts = self._scripts(decoded)
        latin_mixed = "LATIN" in scripts and bool(scripts & {"CYRILLIC", "GREEK", "CHEROKEE"})
        risk = "high" if latin_mixed else ("medium" if any(ord(c) > 127 for c in decoded) else "low")
        return {"domain": host, "decoded": decoded, "punycode": is_puny,
                "scripts": sorted(scripts), "risk": risk}

    @staticmethod
    def _scripts(s: str) -> set:
        import unicodedata
        out = set()
        for ch in s:
            if ch.isalpha():
                try:
                    out.add(unicodedata.name(ch).split(" ")[0])
                except ValueError:
                    continue
        return out


ANALYZERS = [
    CreditCardDetector,
    IBANValidator,
    JWTDecoder,
    SecretKeyFinder,
    HashTypeIdentifier,
    Base64Decoder,
    EgyptianIDDecoder,
    CoordinateExtractor,
    TyposquatGenerator,
    SocialHandleExpander,
    ReadabilityAnalyzer,
    HomographDomainDetector,
]
