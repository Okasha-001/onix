"""
ONIX social candidate builder.

Builds investigator-reviewable account candidates before deeper automation runs.
The goal is to avoid silently choosing one profile when a name can map to many
TikTok, Facebook, Instagram, YouTube, or LinkedIn accounts.
"""
from __future__ import annotations

import re
import urllib.parse


class SocialCandidateBuilder:
    """Create candidate profile/search cards from a raw query."""

    PLATFORMS = (
        {
            "source": "TikTok",
            "url": "https://www.tiktok.com/@{slug}",
            "search_url": "https://www.tiktok.com/search/user?q={encoded}",
        },
        {
            "source": "Facebook",
            "url": "https://www.facebook.com/{slug}",
            "search_url": "https://www.facebook.com/search/people/?q={encoded}",
        },
        {
            "source": "Instagram",
            "url": "https://www.instagram.com/{slug}/",
            "search_url": "https://www.instagram.com/explore/search/keyword/?q={encoded}",
        },
        {
            "source": "YouTube",
            "url": "https://www.youtube.com/@{slug}",
            "search_url": "https://www.youtube.com/results?search_query={encoded}",
        },
        {
            "source": "LinkedIn",
            "url": "https://www.linkedin.com/search/results/people/?keywords={encoded}",
            "search_url": "https://www.linkedin.com/search/results/people/?keywords={encoded}",
        },
    )

    @classmethod
    def build(cls, query: str, max_per_platform: int = 3) -> list[dict]:
        clean = (query or "").strip()
        if not clean:
            return []

        encoded = urllib.parse.quote_plus(clean)
        slugs = cls._candidate_slugs(clean)[:max_per_platform]
        cards: list[dict] = []

        for platform in cls.PLATFORMS:
            for slug in slugs:
                url = platform["url"].format(slug=slug, encoded=encoded)
                cards.append({
                    "source": platform["source"],
                    "status": "candidate",
                    "verification": "candidate_review",
                    "category": "social_candidate",
                    "title": f"Candidate {platform['source']} account: {slug}",
                    "description": (
                        "Investigator review required. Pin the matching account "
                        "to Nota before sending it to agents or pipelines."
                    ),
                    "url": url,
                    "confidence": 35,
                    "raw_data": {
                        "query": clean,
                        "candidate_slug": slug,
                        "platform": platform["source"],
                        "search_url": platform["search_url"].format(
                            slug=slug, encoded=encoded
                        ),
                        "review_required": True,
                    },
                })
        return cards

    @staticmethod
    def _candidate_slugs(query: str) -> list[str]:
        tokens = [
            t.lower()
            for t in re.split(r"[^A-Za-z0-9_\u0600-\u06ff]+", query)
            if t.strip()
        ]
        compact = "".join(tokens)
        dotted = ".".join(tokens)
        underscored = "_".join(tokens)
        variants = [query.strip().lstrip("@").lower(), compact, underscored, dotted]

        normalized: list[str] = []
        for value in variants:
            slug = re.sub(r"[^A-Za-z0-9_.\u0600-\u06ff]", "", value)
            if slug and slug not in normalized:
                normalized.append(slug)
        return normalized or [query.strip().lstrip("@").lower()]
