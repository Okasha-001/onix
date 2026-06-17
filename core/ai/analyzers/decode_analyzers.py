"""Decoding / parsing utility models (pure, offline)."""
from __future__ import annotations

import base64
import binascii
import codecs
import ipaddress
import re
import urllib.parse

from core.ai.analyzers import BaseAnalyzer
from core.ai.analyzers.text_analyzers import _text


class UserAgentParser(BaseAnalyzer):
    id = "user_agent"
    task = "forensic"
    name_en = "User-Agent Parser"
    name_ar = "محلّل User-Agent"
    category = "forensic"

    _OS = [
        ("Windows 10/11", r"Windows NT 10\.0"), ("Windows 8.1", r"Windows NT 6\.3"),
        ("Windows 7", r"Windows NT 6\.1"), ("macOS", r"Mac OS X"),
        ("iOS", r"iPhone OS|iPad"), ("Android", r"Android"), ("Linux", r"Linux"),
    ]
    _BROWSER = [
        ("Edge", r"Edg/"), ("Opera", r"OPR/|Opera"), ("Chrome", r"Chrome/"),
        ("Firefox", r"Firefox/"), ("Safari", r"Safari/"),
    ]

    def analyze(self, payload) -> dict:
        ua = _text(payload)
        if "Mozilla" not in ua and "/" not in ua:
            return self._result("Not a User-Agent", "Provide a UA string.", status="unknown")
        os_name = next((n for n, p in self._OS if re.search(p, ua)), "Unknown")
        browser = next((n for n, p in self._BROWSER if re.search(p, ua)), "Unknown")
        mobile = bool(re.search(r"Mobile|Android|iPhone", ua))
        bot = bool(re.search(r"bot|crawl|spider|slurp", ua, re.I))
        return self._result(
            f"{browser} on {os_name}" + (" (mobile)" if mobile else "") + (" [bot]" if bot else ""),
            ua[:160],
            {"os": os_name, "browser": browser, "mobile": mobile, "bot": bot},
        )


class MultiDecoder(BaseAnalyzer):
    id = "multi_decode"
    task = "forensic"
    name_en = "Multi Decoder (magic)"
    name_ar = "فاكّ متعدّد"
    category = "forensic"

    def analyze(self, payload) -> dict:
        s = _text(payload).strip()
        if not s:
            return self._result("Nothing to decode", "Provide text.", status="unknown")
        out = []
        self._try(out, "url", lambda: urllib.parse.unquote(s) if "%" in s else None)
        self._try(out, "base64", lambda: self._b64(s))
        self._try(out, "hex", lambda: self._hex(s))
        self._try(out, "rot13", lambda: codecs.decode(s, "rot_13") if s.isascii() and any(c.isalpha() for c in s) else None)
        # keep only decodings that changed the input and are printable
        results = [d for d in out if d["decoded"] and d["decoded"] != s and self._printable(d["decoded"])]
        return self._result(
            f"{len(results)} decoding(s) produced readable output",
            "; ".join(f"{d['method']}: {d['decoded'][:80]}" for d in results) or "No clean decoding.",
            {"decodings": results},
            status="found" if results else "not_found",
        )

    @staticmethod
    def _try(out, method, fn):
        try:
            val = fn()
            if val:
                out.append({"method": method, "decoded": val})
        except Exception:
            pass

    @staticmethod
    def _b64(s):
        if len(s) % 4 or not re.fullmatch(r"[A-Za-z0-9+/=]+", s):
            return None
        return base64.b64decode(s).decode("utf-8", errors="strict")

    @staticmethod
    def _hex(s):
        h = s[2:] if s.lower().startswith("0x") else s
        if len(h) % 2 or not re.fullmatch(r"[0-9a-fA-F]+", h):
            return None
        return binascii.unhexlify(h).decode("utf-8", errors="strict")

    @staticmethod
    def _printable(s):
        return s and sum(1 for c in s if c.isprintable() or c.isspace()) / len(s) > 0.85


class DateExtractor(BaseAnalyzer):
    id = "date_extract"
    task = "temporal"
    name_en = "Date Extractor"
    name_ar = "مستخرج التواريخ"

    _PATTERNS = [
        re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
        re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b"),
        re.compile(r"\b\d{1,2}\.\d{1,2}\.\d{2,4}\b"),
        re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}\b"),
    ]

    def analyze(self, payload) -> dict:
        text = _text(payload)
        dates = []
        for pat in self._PATTERNS:
            dates.extend(pat.findall(text))
        dates = sorted(set(dates))
        return self._result(
            f"{len(dates)} date(s) found",
            ", ".join(dates[:10]) or "No dates found.",
            {"dates": dates},
            status="found" if dates else "not_found",
        )


class IPClassifier(BaseAnalyzer):
    id = "ip_classify"
    task = "network"
    name_en = "IP Classifier"
    name_ar = "مصنّف IP"
    category = "infrastructure"

    def analyze(self, payload) -> dict:
        ip_str = _text(payload).strip()
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            return self._result("Not an IP address", f"'{ip_str}' is not an IP.", status="unknown")
        flags = {
            "version": f"IPv{ip.version}", "private": ip.is_private,
            "global": ip.is_global, "loopback": ip.is_loopback,
            "link_local": ip.is_link_local, "multicast": ip.is_multicast,
            "reserved": ip.is_reserved,
        }
        kind = "private" if ip.is_private else ("loopback" if ip.is_loopback
               else ("reserved" if ip.is_reserved else "public"))
        return self._result(
            f"{ip_str}: {kind} IPv{ip.version}",
            " | ".join(f"{k}={v}" for k, v in flags.items()),
            {"reverse_pointer": ip.reverse_pointer, **flags},
        )


ANALYZERS = [
    UserAgentParser,
    MultiDecoder,
    DateExtractor,
    IPClassifier,
]
