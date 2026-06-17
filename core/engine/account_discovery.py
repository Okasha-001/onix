"""
Email-to-account discovery helpers.

Most consumer platforms do not expose the login email behind an account. This
module keeps that boundary explicit: exact email evidence can be marked found,
while username guesses derived from an email are investigation leads only.
"""
from __future__ import annotations

import hashlib
import urllib.parse
from dataclasses import dataclass

from core.engine.query_planner import QueryPlanner


@dataclass(frozen=True)
class ManualSource:
    name: str
    category: str
    url_template: str
    note: str


MANUAL_EMAIL_DISCOVERY_SOURCES = [
    ManualSource(
        "Google Exact Email",
        "public_web",
        "https://www.google.com/search?q=%22{email_q}%22",
        "Exact public web mentions of the email address.",
    ),
    ManualSource(
        "DuckDuckGo Exact Email",
        "public_web",
        "https://duckduckgo.com/?q=%22{email_q}%22",
        "Exact public web mentions of the email address.",
    ),
    ManualSource(
        "GitHub Code Search",
        "developer",
        "https://github.com/search?q=%22{email_q}%22&type=code",
        "Public code or commit references that mention the email.",
    ),
    ManualSource(
        "GitHub Users Search",
        "developer",
        "https://github.com/search?q={email_q}&type=users",
        "Public GitHub users exposing the email in searchable profile metadata.",
    ),
    ManualSource(
        "Gravatar Hash",
        "profile",
        "https://www.gravatar.com/{email_md5}",
        "Profile lookup by MD5 hash of the normalized email.",
    ),
    ManualSource(
        "Internet Archive",
        "archive",
        "https://web.archive.org/web/*/{email_q}",
        "Historical public pages that may have mentioned the email.",
    ),
    ManualSource(
        "TikTok User Search",
        "social_manual_review",
        "https://www.tiktok.com/search/user?q={local_q}",
        "Search public usernames only. TikTok login email is private and cannot be inferred.",
    ),
    ManualSource(
        "Instagram Web Search",
        "social_manual_review",
        "https://www.google.com/search?q=site%3Ainstagram.com+%22{local_q}%22",
        "Public username/display-name search. Not evidence of email ownership.",
    ),
    ManualSource(
        "X / Twitter Web Search",
        "social_manual_review",
        "https://www.google.com/search?q=site%3Ax.com+%22{local_q}%22",
        "Public username/display-name search. Not evidence of email ownership.",
    ),
    ManualSource(
        "LinkedIn Web Search",
        "social_manual_review",
        "https://www.google.com/search?q=site%3Alinkedin.com%2Fin+%22{local_q}%22",
        "Public profile search. Not evidence of email ownership.",
    ),
    ManualSource(
        "Facebook Web Search",
        "social_manual_review",
        "https://www.google.com/search?q=site%3Afacebook.com+%22{local_q}%22",
        "Public profile/page search. Not evidence of email ownership.",
    ),
    ManualSource(
        "Reddit User Search",
        "community_manual_review",
        "https://www.reddit.com/search/?q={local_q}&type=people",
        "Public username search. Not evidence of email ownership.",
    ),
    ManualSource(
        "YouTube Handle Search",
        "video_manual_review",
        "https://www.youtube.com/results?search_query={local_q}",
        "Public channel/handle search. Not evidence of email ownership.",
    ),
    ManualSource(
        "Telegram Public Search",
        "messaging_manual_review",
        "https://www.google.com/search?q=site%3At.me+%22{local_q}%22",
        "Public Telegram usernames/channels only. Private account email is not exposed.",
    ),
]


class EmailAccountDiscovery:
    """Build explainable account-discovery leads from an email address."""

    def __init__(self):
        self._planner = QueryPlanner()

    def plan(self, email: str) -> list[dict]:
        email = (email or "").strip().lower()
        local, _, domain = email.partition("@")
        if not local or not domain:
            return []

        email_q = urllib.parse.quote(email)
        local_q = urllib.parse.quote(local)
        email_md5 = hashlib.md5(email.encode("utf-8")).hexdigest()

        results = [{
            "source": "Email Account Discovery Model",
            "url": "",
            "status": "unknown",
            "title": "Email login does not reveal social usernames",
            "description": (
                "The email can verify exact public mentions, Gravatar, breach metadata, "
                "or authorized local records. Social usernames derived from the email are leads only."
            ),
            "verification": "model_boundary",
            "category": "correlation_policy",
            "confidence": 0,
            "raw_data": {
                "email": email,
                "local_part": local,
                "domain": domain,
                "rule": "Do not mark a social account as found for an email unless the source exposes exact email evidence.",
            },
        }]

        for source in MANUAL_EMAIL_DISCOVERY_SOURCES:
            url = source.url_template.format(email_q=email_q, local_q=local_q, email_md5=email_md5)
            results.append({
                "source": source.name,
                "url": url,
                "status": "unknown",
                "title": f"Manual review: {source.name}",
                "description": source.note,
                "verification": "manual_review",
                "category": source.category,
                "confidence": 0,
                "evidence": [{
                    "type": "manual_review_link",
                    "query": email if "Email" in source.name or "Gravatar" in source.name else local,
                    "relationship": "exact_email" if "Email" in source.name or "Gravatar" in source.name else "username_candidate",
                }],
            })

        return results

    def username_candidates(self, email: str) -> list[str]:
        plan = self._planner.plan(email, "email")
        candidates = []
        for variant in plan.variants:
            if variant.kind == "username" and len(variant.value) >= 3:
                candidates.append(variant.value)
        return list(dict.fromkeys(candidates))[:3]
