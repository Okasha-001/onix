"""
ONIX — Query type auto-detection (beginner-friendly "just type anything")
=========================================================================

Pure, offline classifier that maps a raw query string to the right ONIX
search type (email / phone / ip / crypto / url / domain / username / person /
keyword) so users don't need to know OSINT taxonomy. Used by the Search page
("Auto" mode) and the CLI (``search auto <query>``).

Deterministic ordered rules — no network, no ML needed for this job, and the
result always explains *why* it picked the type.
"""
from __future__ import annotations

import ipaddress
import re

_EMAIL = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
_URL = re.compile(r"^https?://", re.I)
_PHONE = re.compile(r"^\+?[0-9][0-9 ()\-.]{5,18}[0-9]$")
_DOMAIN = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$", re.I)
_USERNAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{1,38}$")
_ARABIC = re.compile(r"[؀-ۿ]")

_CRYPTO_PATTERNS = (
    ("ETH/EVM address", re.compile(r"^0x[0-9a-fA-F]{40}$")),
    ("BTC bech32", re.compile(r"^bc1[02-9ac-hj-np-z]{8,87}$")),
    ("BTC/LTC base58", re.compile(r"^[13LM][1-9A-HJ-NP-Za-km-z]{25,34}$")),
    ("TRON address", re.compile(r"^T[1-9A-HJ-NP-Za-km-z]{33}$")),
    ("DOGE address", re.compile(r"^D[1-9A-HJ-NP-Za-km-z]{25,34}$")),
)


def detect_query_type(query: str) -> dict:
    """Classify a raw query → {"type", "confidence", "reason", "candidates"}.

    ``candidates`` lists other plausible types (best first) so a UI can offer
    a one-click override when the guess is wrong.
    """
    q = (query or "").strip()
    if not q:
        return {"type": "keyword", "confidence": 0.0,
                "reason": "empty query", "candidates": []}

    def out(t: str, conf: float, reason: str, cands: list[str] | None = None) -> dict:
        return {"type": t, "confidence": round(conf, 2), "reason": reason,
                "candidates": cands or []}

    if _EMAIL.fullmatch(q):
        return out("email", 0.99, "looks like an email address")

    if _URL.match(q):
        return out("url", 0.98, "starts with http(s)://", ["domain"])

    bare = q.replace(" ", "")
    try:
        ipaddress.ip_address(bare)
        return out("ip", 0.99, "valid IPv4/IPv6 address")
    except ValueError:
        pass

    for label, pat in _CRYPTO_PATTERNS:
        if pat.fullmatch(q):
            return out("crypto", 0.97, f"matches {label} format")

    digits = sum(c.isdigit() for c in q)
    if _PHONE.fullmatch(q) and digits >= 7:
        conf = 0.95 if q.startswith("+") else 0.8
        reason = "international phone format" if q.startswith("+") else \
                 "looks like a phone number (add +country-code to be sure)"
        return out("phone", conf, reason, [] if q.startswith("+") else ["username"])

    if " " not in q and _DOMAIN.fullmatch(q):
        return out("domain", 0.95, "domain-name format (label.tld)", ["username"])

    words = q.split()
    if len(words) >= 2 and all(_ARABIC.search(w) or w.replace("'", "").replace("-", "").isalpha()
                               for w in words) and len(words) <= 4:
        return out("person", 0.8, "multiple name-like words", ["keyword"])

    if " " not in q and _USERNAME.fullmatch(q):
        # short all-digit strings are ambiguous, not usernames
        if q.isdigit():
            return out("keyword", 0.4, "bare number — ambiguous", ["phone", "username"])
        return out("username", 0.85, "single handle-like token", ["domain", "keyword"])

    return out("keyword", 0.6, "free text — searching as keyword",
               ["person"] if len(words) >= 2 else [])
