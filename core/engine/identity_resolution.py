"""
Evidence-based identity resolution.

The resolver intentionally avoids account-recovery abuse, private endpoints,
anti-scraping bypass, or leaked-record ingestion. It correlates only data that
the app already collected from public sources, authorized local datasets, or
licensed API responses.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

from core.engine.account_discovery import EmailAccountDiscovery
from core.engine.query_planner import QueryPlanner


EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
HANDLE_RE = re.compile(r"(?<![\w.])@([a-zA-Z0-9_.-]{3,32})")


@dataclass(frozen=True)
class EvidenceRule:
    kind: str
    weight: float
    label: str


EVIDENCE_RULES = {
    "exact_email_local": EvidenceRule("exact_email_local", 45, "Exact email in authorized local data"),
    "exact_email_public": EvidenceRule("exact_email_public", 35, "Exact public email evidence"),
    "email_hash_profile": EvidenceRule("email_hash_profile", 30, "Email hash profile evidence"),
    "breach_metadata": EvidenceRule("breach_metadata", 20, "Authorized breach metadata"),
    "public_profile": EvidenceRule("public_profile", 18, "Public profile metadata"),
    "selector_alias": EvidenceRule("selector_alias", 12, "Reusable selector/alias"),
    "manual_review": EvidenceRule("manual_review", 4, "Manual review source"),
    "candidate_only": EvidenceRule("candidate_only", 0, "Candidate only, not identity proof"),
}


class IdentityResolutionEngine:
    """Build a transparent identity-resolution report from collected results."""

    def __init__(self):
        self._planner = QueryPlanner()
        self._discovery = EmailAccountDiscovery()

    def resolve(self, email: str, results: list[dict] | None = None) -> dict[str, Any]:
        email = (email or "").strip().lower()
        results = list(results or [])
        plan = self._planner.plan(email, "email")
        selectors = self._selectors(email, results)
        evidence = self._evidence(email, results)
        identifiers = self._identifiers(results)
        names = self._names(results)
        locations = self._locations(results)
        links = self._links(results)

        score = self._score(evidence)
        confidence_band = self._band(score)
        exact_evidence = any(e["kind"] in {"exact_email_local", "exact_email_public", "email_hash_profile"} for e in evidence)

        return {
            "target": email,
            "primary_type": plan.primary_type,
            "confidence": score,
            "confidence_band": confidence_band,
            "is_confirmed_identity": bool(exact_evidence and score >= 60),
            "summary": self._summary(score, exact_evidence, selectors),
            "model_rules": [
                "Email login identifiers are private on most social platforms.",
                "A username derived from an email local-part is a selector, not proof.",
                "Social accounts are confirmed only when a public/authorized source exposes direct evidence.",
                "Account-recovery prompts and private endpoints are not used by this engine.",
            ],
            "stages": {
                "confirmation": self._stage_confirmation(evidence),
                "selector_generation": selectors,
                "public_identifier_resolution": identifiers,
                "enrichment": {
                    "names": names,
                    "locations": locations,
                    "links": links,
                },
            },
            "evidence": evidence,
            "next_steps": self._next_steps(email, selectors, exact_evidence),
        }

    def as_result(self, email: str, results: list[dict] | None = None) -> dict[str, Any]:
        report = self.resolve(email, results)
        confirmed = report["is_confirmed_identity"]
        return {
            "source": "Identity Resolution Engine",
            "url": "",
            "status": "found" if confirmed else "unknown",
            "title": (
                f"Identity resolution: {report['confidence_band']} confidence"
                if confirmed else
                "Identity resolution: no confirmed social-account link"
            ),
            "description": report["summary"],
            "verification": "identity_resolution",
            "category": "identity_resolution",
            "confidence": report["confidence"],
            "raw_data": report,
            "evidence": report["evidence"],
        }

    def _selectors(self, email: str, results: list[dict]) -> list[dict[str, Any]]:
        local = email.split("@", 1)[0] if "@" in email else email
        selectors: dict[str, dict[str, Any]] = {}

        def add(value: str, selector_type: str, reason: str, confidence: float):
            value = (value or "").strip().strip("@")
            if not value or len(value) < 3:
                return
            key = value.casefold()
            current = selectors.get(key)
            item = {
                "value": value,
                "type": selector_type,
                "reason": reason,
                "confidence": confidence,
            }
            if not current or current["confidence"] < confidence:
                selectors[key] = item

        add(local, "username_candidate", "Email local-part", 0.35)
        for candidate in self._discovery.username_candidates(email):
            add(candidate, "username_candidate", "Query planner email variant", 0.35)

        tokens = [t for t in re.split(r"[._+\-\d]+", local) if len(t) >= 3]
        for token in tokens:
            add(token, "keyword", "Email local-part token", 0.2)

        for result in results:
            for value in self._extract_aliases(result):
                add(value, "alias", f"Observed in {result.get('source', 'source')}", 0.55)

        return sorted(selectors.values(), key=lambda x: x["confidence"], reverse=True)[:25]

    def _evidence(self, email: str, results: list[dict]) -> list[dict[str, Any]]:
        evidence: list[dict[str, Any]] = []
        for result in results:
            source = result.get("source", "Unknown")
            verification = result.get("verification", "")
            status = result.get("status", "")
            raw = result.get("raw_data", {}) if isinstance(result.get("raw_data"), dict) else {}
            text = self._record_text(result)

            if status == "found" and verification == "local_authorized" and email in text.lower():
                evidence.append(self._evidence_item("exact_email_local", source, result, {"dataset": raw.get("dataset"), "row": raw.get("row")}))
                continue

            if status == "found" and email in text.lower():
                evidence.append(self._evidence_item("exact_email_public", source, result))
                continue

            if source.lower().startswith("gravatar") and status == "found":
                evidence.append(self._evidence_item("email_hash_profile", source, result))
                continue

            if "breach" in source.lower() and status == "found":
                evidence.append(self._evidence_item("breach_metadata", source, result))
                continue

            if verification == "candidate_only":
                evidence.append(self._evidence_item("candidate_only", source, result))
            elif verification == "manual_review":
                evidence.append(self._evidence_item("manual_review", source, result))
            elif status == "found" and verification in {"platform_verified", "verified"}:
                evidence.append(self._evidence_item("public_profile", source, result))

        return evidence[:50]

    def _evidence_item(self, kind: str, source: str, result: dict, extra: dict | None = None) -> dict[str, Any]:
        rule = EVIDENCE_RULES[kind]
        item = {
            "kind": kind,
            "label": rule.label,
            "source": source,
            "weight": rule.weight,
            "title": result.get("title", ""),
            "url": result.get("url", ""),
            "verification": result.get("verification", ""),
        }
        if extra:
            item.update(extra)
        return item

    def _score(self, evidence: list[dict[str, Any]]) -> int:
        if not evidence:
            return 0
        positive = [e for e in evidence if e.get("kind") != "candidate_only"]
        total = 0.0
        for item in positive:
            total += float(item.get("weight", 0))
        exact_bonus = 15 if any(e["kind"].startswith("exact_email") for e in positive) else 0
        diversity_bonus = min(15, len({e.get("source") for e in positive}) * 3)
        return int(min(100, round(total + exact_bonus + diversity_bonus)))

    def _band(self, score: int) -> str:
        if score >= 80:
            return "high"
        if score >= 55:
            return "medium"
        if score >= 25:
            return "low"
        return "unconfirmed"

    def _summary(self, score: int, exact_evidence: bool, selectors: list[dict]) -> str:
        if exact_evidence:
            return (
                f"Resolved with direct email evidence. Confidence score: {score}/100. "
                f"Generated {len(selectors)} selectors for careful follow-up."
            )
        return (
            f"No direct public or authorized evidence links this email to a social account. "
            f"Generated {len(selectors)} selectors for manual review without marking them as confirmed."
        )

    def _stage_confirmation(self, evidence: list[dict[str, Any]]) -> dict[str, Any]:
        counts = Counter(e["kind"] for e in evidence)
        return {
            "direct_email_hits": counts.get("exact_email_local", 0) + counts.get("exact_email_public", 0),
            "email_hash_profiles": counts.get("email_hash_profile", 0),
            "breach_metadata_hits": counts.get("breach_metadata", 0),
            "candidate_only_hits": counts.get("candidate_only", 0),
            "manual_review_links": counts.get("manual_review", 0),
        }

    def _identifiers(self, results: list[dict]) -> list[dict[str, str]]:
        identifiers = []
        id_keys = {
            "author_id", "authorId", "user_id", "userid", "userID",
            "profile_id", "profileId", "gaia_id", "gaiaId", "id",
        }
        for result in results:
            raw = result.get("raw_data", {}) if isinstance(result.get("raw_data"), dict) else {}
            extra = result.get("extra", {}) if isinstance(result.get("extra"), dict) else {}
            for container in (raw, extra):
                for key, value in container.items():
                    if key in id_keys and value:
                        identifiers.append({
                            "source": result.get("source", ""),
                            "key": key,
                            "value": str(value),
                            "verification": result.get("verification", ""),
                        })
        return identifiers[:20]

    def _names(self, results: list[dict]) -> list[dict[str, Any]]:
        names = Counter()
        for result in results:
            for value in self._extract_name_values(result):
                names[value] += 1
        return [{"value": value, "count": count} for value, count in names.most_common(10)]

    def _locations(self, results: list[dict]) -> list[dict[str, Any]]:
        locations = Counter()
        for result in results:
            extra = result.get("extra", {}) if isinstance(result.get("extra"), dict) else {}
            raw = result.get("raw_data", {}) if isinstance(result.get("raw_data"), dict) else {}
            record = raw.get("record", {}) if isinstance(raw.get("record"), dict) else {}
            for key in ("location", "city", "governorate", "country"):
                value = extra.get(key) or record.get(key)
                if value:
                    locations[str(value)] += 1
        return [{"value": value, "count": count} for value, count in locations.most_common(10)]

    def _links(self, results: list[dict]) -> list[dict[str, str]]:
        links = []
        for result in results:
            url = result.get("url")
            if url and result.get("verification") not in {"candidate_only"}:
                links.append({"source": result.get("source", ""), "url": url})
        return links[:20]

    def _next_steps(self, email: str, selectors: list[dict], exact_evidence: bool) -> list[dict[str, str]]:
        steps = [
            {
                "action": "Exact public email review",
                "query": email,
                "reason": "Look for pages that explicitly publish the email.",
            },
            {
                "action": "Authorized dataset import",
                "query": "datasets/sources_manifest.json",
                "reason": "Add licensed datasets with provenance for exact matching.",
            },
        ]
        for selector in selectors[:5]:
            steps.append({
                "action": "Username selector review",
                "query": selector["value"],
                "reason": "Search as a lead only; do not treat as proof of email ownership.",
            })
        if not exact_evidence:
            steps.append({
                "action": "Collect direct evidence before attribution",
                "query": email,
                "reason": "A social username match is not enough to attribute account ownership.",
            })
        return steps

    def _extract_aliases(self, result: dict) -> list[str]:
        values = []
        extra = result.get("extra", {}) if isinstance(result.get("extra"), dict) else {}
        raw = result.get("raw_data", {}) if isinstance(result.get("raw_data"), dict) else {}
        record = raw.get("record", {}) if isinstance(raw.get("record"), dict) else {}
        for container in (extra, record):
            for key in ("username", "user", "handle", "alias", "screen_name", "login", "nickname"):
                value = container.get(key)
                if isinstance(value, str):
                    values.append(value)
        text = " ".join(str(result.get(k, "")) for k in ("title", "description"))
        values.extend(HANDLE_RE.findall(text))
        return values

    def _extract_name_values(self, result: dict) -> list[str]:
        values = []
        extra = result.get("extra", {}) if isinstance(result.get("extra"), dict) else {}
        raw = result.get("raw_data", {}) if isinstance(result.get("raw_data"), dict) else {}
        record = raw.get("record", {}) if isinstance(raw.get("record"), dict) else {}
        for container in (extra, record):
            for key in ("display_name", "full_name", "name", "real_name", "Caller_Name"):
                value = container.get(key)
                if isinstance(value, str) and value.strip():
                    values.append(value.strip())
        return values

    def _record_text(self, result: dict) -> str:
        parts = [
            str(result.get("title", "")),
            str(result.get("description", "")),
            str(result.get("extra", "")),
            str(result.get("raw_data", "")),
        ]
        return " ".join(parts)
