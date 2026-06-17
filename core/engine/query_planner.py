"""
Query planning and lightweight entity resolution helpers.

The planner turns one user query into transparent, auditable search variants.
It does not claim that two identifiers belong to the same person; it only
creates candidates with evidence labels and confidence hints.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Iterable


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?\d[\d\s().-]{6,}\d$")
DOMAIN_RE = re.compile(r"^(?:https?://)?(?:www\.)?([a-z0-9-]+\.)+[a-z]{2,}(?:/.*)?$", re.I)
IP_RE = re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$")


@dataclass(frozen=True)
class QueryVariant:
    value: str
    kind: str
    reason: str
    confidence: float = 0.5


@dataclass
class QueryPlan:
    original: str
    primary_type: str
    normalized: str
    variants: list[QueryVariant] = field(default_factory=list)

    def values(self) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for value in [self.normalized, *(v.value for v in self.variants)]:
            key = value.casefold()
            if value and key not in seen:
                seen.add(key)
                out.append(value)
        return out


class QueryPlanner:
    """Create safe, explainable variants for OSINT searches."""

    def plan(self, query: str, search_type: str | None = None) -> QueryPlan:
        original = (query or "").strip()
        primary = self._detect_type(original, search_type)
        normalized = self._normalize(original, primary)
        variants = self._variants(normalized, primary)
        return QueryPlan(
            original=original,
            primary_type=primary,
            normalized=normalized,
            variants=variants,
        )

    def _detect_type(self, query: str, explicit: str | None) -> str:
        if explicit and explicit not in {"keyword", "local"}:
            return explicit
        if EMAIL_RE.match(query):
            return "email"
        if PHONE_RE.match(query):
            return "phone"
        if IP_RE.match(query):
            return "ip"
        if DOMAIN_RE.match(query):
            return "domain"
        if " " in query.strip():
            return "person"
        return explicit or "username"

    def _normalize(self, query: str, kind: str) -> str:
        value = query.strip()
        if kind == "email":
            return value.lower()
        if kind == "username":
            return value.lstrip("@").strip().lower()
        if kind == "phone":
            return self._normalize_phone(value)
        if kind == "domain":
            lowered = value.lower()
            lowered = re.sub(r"^https?://", "", lowered)
            lowered = lowered[4:] if lowered.startswith("www.") else lowered
            return lowered.split("/", 1)[0]
        return re.sub(r"\s+", " ", value)

    def _variants(self, normalized: str, kind: str) -> list[QueryVariant]:
        if not normalized:
            return []
        if kind == "email":
            return self._email_variants(normalized)
        if kind == "phone":
            return self._phone_variants(normalized)
        if kind == "person":
            return self._person_variants(normalized)
        if kind == "username":
            return self._username_variants(normalized)
        return []

    def _email_variants(self, email: str) -> list[QueryVariant]:
        local, _, domain = email.partition("@")
        variants = [
            QueryVariant(local, "username", "Email local-part candidate", 0.55),
            QueryVariant(domain, "domain", "Email domain", 0.7),
        ]
        tokens = [t for t in re.split(r"[._+\-\d]+", local) if len(t) >= 3]
        if len(tokens) >= 2:
            variants.append(QueryVariant(" ".join(t.title() for t in tokens[:3]), "person", "Name-like email tokens", 0.35))
        for token in tokens:
            variants.append(QueryVariant(token, "keyword", "Email token", 0.25))
        return variants

    def _phone_variants(self, phone: str) -> list[QueryVariant]:
        digits = re.sub(r"\D", "", phone)
        variants = [QueryVariant(digits, "phone", "Digits-only phone form", 0.85)]
        if digits.startswith("20") and len(digits) >= 12:
            variants.append(QueryVariant("0" + digits[2:], "phone", "Egypt national phone form", 0.75))
            variants.append(QueryVariant("+" + digits, "phone", "E.164 phone form", 0.9))
        elif digits.startswith("01") and len(digits) == 11:
            variants.append(QueryVariant("+20" + digits[1:], "phone", "Egypt E.164 phone form", 0.9))
        return variants

    def _person_variants(self, name: str) -> list[QueryVariant]:
        compact = re.sub(r"\s+", " ", name).strip()
        parts = [p for p in compact.split(" ") if p]
        variants = [QueryVariant(compact, "person", "Exact display name", 0.8)]
        if len(parts) >= 2:
            variants.append(QueryVariant(".".join(parts[:2]).lower(), "username", "firstname.lastname username candidate", 0.35))
            variants.append(QueryVariant("_".join(parts[:2]).lower(), "username", "firstname_lastname username candidate", 0.35))
            variants.append(QueryVariant((parts[0][0] + parts[1]).lower(), "username", "first initial + surname candidate", 0.25))
        return variants

    def _username_variants(self, username: str) -> list[QueryVariant]:
        variants = [QueryVariant(username, "username", "Exact username", 0.8)]
        tokens = [t for t in re.split(r"[._\-]+", username) if len(t) >= 3]
        if len(tokens) >= 2:
            variants.append(QueryVariant(" ".join(t.title() for t in tokens[:3]), "person", "Name-like username tokens", 0.35))
        return variants

    def _normalize_phone(self, phone: str) -> str:
        cleaned = re.sub(r"[^\d+]", "", phone)
        if cleaned.startswith("00"):
            cleaned = "+" + cleaned[2:]
        return cleaned


def best_text_match(query_values: Iterable[str], record_text: str) -> tuple[bool, float, str]:
    """Return a simple match decision, confidence, and matching value."""
    text = (record_text or "").casefold()
    best_value = ""
    best_score = 0.0
    for value in query_values:
        candidate = (value or "").strip()
        if not candidate:
            continue
        needle = candidate.casefold()
        if needle in text:
            score = min(1.0, 0.55 + (len(needle) / max(len(text), 1)))
            if score > best_score:
                best_score = score
                best_value = candidate
    return best_score > 0, round(best_score, 3), best_value
