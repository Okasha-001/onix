"""
ONIX — Social Media Intelligence Agent
Cross-platform account discovery, semantic linking, and profile correlation.
"""
import re
import time
from collections import Counter, defaultdict
from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class SocialMediaAgent(BaseAgent):
    """
    Social media intelligence gathering:
    - Cross-platform profile correlation
    - Semantic link discovery between accounts
    - Social network mapping
    - Influence scoring
    - Content theme analysis
    """

    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            name="SocialMediaAgent",
            description="Social Media Intelligence — cross-platform discovery and correlation",
            mode=mode,
        )

    def get_capabilities(self) -> list[str]:
        return [
            "Cross-platform profile correlation",
            "Social network mapping",
            "Influence and reach scoring",
            "Content theme extraction",
            "Bio similarity detection",
            "Avatar fingerprinting",
        ]

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        context = context or {}
        findings = []
        leads = []
        errors = []
        data = {}

        try:
            search_results = context.get("search_results", [])
            found = [r for r in search_results if r.get("status") == "found"]

            # 1. Cross-platform correlation
            correlation = self._correlate_profiles(found)
            data["correlation"] = correlation
            if correlation.get("high_confidence_matches"):
                findings.append({
                    "type": "identity_confirmed",
                    "source": self.name,
                    "severity": "HIGH",
                    "summary": f"High confidence identity match across {len(correlation['high_confidence_matches'])} platform pairs",
                    "data": correlation["high_confidence_matches"],
                })

            # 2. Social network analysis
            network = self._analyze_social_network(found)
            data["network"] = network
            if network.get("total_followers", 0) > 0:
                findings.append({
                    "type": "social_influence",
                    "source": self.name,
                    "summary": f"Total social reach: {network['total_followers']:,} followers across {network['platforms_with_followers']} platforms",
                    "data": network,
                })

            # 3. Bio analysis — find linked accounts mentioned in bios
            bio_links = self._extract_bio_links(found)
            data["bio_links"] = bio_links
            for link in bio_links:
                leads.append({
                    "type": link["type"],
                    "query": link["value"],
                    "reason": f"Found in bio on {link['source']}",
                    "priority": "high",
                    "suggested_by": self.name,
                })

            # 4. Content theme analysis
            themes = self._analyze_content_themes(found)
            data["themes"] = themes

            # 5. Avatar analysis
            avatar_analysis = self._analyze_avatars(found)
            data["avatars"] = avatar_analysis
            if avatar_analysis.get("shared_avatars"):
                findings.append({
                    "type": "shared_avatar",
                    "source": self.name,
                    "summary": f"Same avatar used on {len(avatar_analysis['shared_avatars'])} groups of platforms",
                    "data": avatar_analysis["shared_avatars"],
                })

        except Exception as e:
            errors.append(f"SocialMediaAgent error: {str(e)}")

        self._end_execution(success=len(errors) == 0)
        return self._create_result(
            success=len(errors) == 0,
            data=data, findings=findings,
            leads=leads, errors=errors,
        )

    def _correlate_profiles(self, results: list[dict]) -> dict:
        """Find profiles that likely belong to the same person."""
        matches = {"high_confidence": [], "medium_confidence": [], "low_confidence": []}
        high_confidence_matches = []

        for i, r1 in enumerate(results):
            for j, r2 in enumerate(results):
                if j <= i:
                    continue
                score = self._similarity_score(r1, r2)
                match = {
                    "platform_a": r1.get("source", ""),
                    "platform_b": r2.get("source", ""),
                    "score": score,
                    "matching_fields": self._get_matching_fields(r1, r2),
                }
                if score >= 0.7:
                    matches["high_confidence"].append(match)
                    high_confidence_matches.append(match)
                elif score >= 0.4:
                    matches["medium_confidence"].append(match)
                else:
                    matches["low_confidence"].append(match)

        return {
            "total_pairs_analyzed": len(results) * (len(results) - 1) // 2,
            "high_confidence_matches": high_confidence_matches[:10],
            "matches": matches,
        }

    def _similarity_score(self, r1: dict, r2: dict) -> float:
        """Calculate similarity between two profile results."""
        score = 0.0
        e1 = r1.get("extra", {})
        e2 = r2.get("extra", {})

        # Name comparison
        n1 = (e1.get("display_name") or "").lower().strip()
        n2 = (e2.get("display_name") or "").lower().strip()
        if n1 and n2 and n1 == n2:
            score += 0.35

        # Location comparison
        l1 = (e1.get("location") or "").lower().strip()
        l2 = (e2.get("location") or "").lower().strip()
        if l1 and l2 and l1 == l2:
            score += 0.25

        # Bio similarity (simple word overlap)
        b1 = set((e1.get("bio") or "").lower().split())
        b2 = set((e2.get("bio") or "").lower().split())
        if b1 and b2:
            overlap = len(b1 & b2) / max(len(b1 | b2), 1)
            score += overlap * 0.2

        # Avatar URL similarity
        a1 = e1.get("avatar_url", "")
        a2 = e2.get("avatar_url", "")
        if a1 and a2 and a1 == a2:
            score += 0.2

        return min(1.0, score)

    def _get_matching_fields(self, r1: dict, r2: dict) -> list[str]:
        matching = []
        e1 = r1.get("extra", {})
        e2 = r2.get("extra", {})
        if e1.get("display_name") and e1["display_name"] == e2.get("display_name"):
            matching.append("display_name")
        if e1.get("location") and e1["location"] == e2.get("location"):
            matching.append("location")
        if e1.get("email") and e1["email"] == e2.get("email"):
            matching.append("email")
        if e1.get("avatar_url") and e1["avatar_url"] == e2.get("avatar_url"):
            matching.append("avatar")
        return matching

    def _analyze_social_network(self, results: list[dict]) -> dict:
        """Analyze the target's social network metrics."""
        total_followers = 0
        total_following = 0
        platforms_with_followers = 0
        platform_breakdown = []

        for r in results:
            extra = r.get("extra", {})
            followers = extra.get("followers", 0) or 0
            following = extra.get("following", 0) or 0
            if followers > 0:
                platforms_with_followers += 1
                total_followers += followers
                total_following += following
                platform_breakdown.append({
                    "platform": r.get("source", ""),
                    "followers": followers,
                    "following": following,
                    "ratio": round(followers / max(following, 1), 2),
                })

        platform_breakdown.sort(key=lambda x: x["followers"], reverse=True)
        return {
            "total_followers": total_followers,
            "total_following": total_following,
            "platforms_with_followers": platforms_with_followers,
            "influence_ratio": round(total_followers / max(total_following, 1), 2),
            "top_platforms": platform_breakdown[:10],
        }

    def _extract_bio_links(self, results: list[dict]) -> list[dict]:
        """Extract linked accounts and URLs from bios."""
        links = []
        for r in results:
            extra = r.get("extra", {})
            bio = extra.get("bio", "") or ""
            source = r.get("source", "")

            # Extract URLs
            urls = re.findall(r'https?://[^\s<>"\']+', bio)
            for url in urls:
                links.append({"type": "url", "value": url, "source": source})

            # Extract @mentions
            mentions = re.findall(r'@([a-zA-Z0-9_]{2,30})', bio)
            for mention in mentions:
                links.append({"type": "username", "value": mention, "source": source})

            # Extract emails
            emails = re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', bio)
            for email in emails:
                links.append({"type": "email", "value": email, "source": source})

            # Check linked accounts in extra data
            if extra.get("twitter"):
                links.append({"type": "username", "value": extra["twitter"], "source": source})
            if extra.get("github"):
                links.append({"type": "username", "value": extra["github"], "source": source})

        # Deduplicate
        seen = set()
        unique = []
        for link in links:
            key = f"{link['type']}:{link['value']}"
            if key not in seen:
                seen.add(key)
                unique.append(link)
        return unique

    def _analyze_content_themes(self, results: list[dict]) -> dict:
        """Analyze recurring themes across profiles."""
        all_text = []
        for r in results:
            extra = r.get("extra", {})
            if extra.get("bio"):
                all_text.append(extra["bio"])
            desc = r.get("description", "")
            if desc:
                all_text.append(desc)

        combined = " ".join(all_text).lower()
        # Simple theme detection
        theme_keywords = {
            "technology": ["developer", "engineer", "code", "programming", "software", "tech", "ai", "data"],
            "creative": ["artist", "designer", "creative", "photography", "art", "music", "film"],
            "business": ["entrepreneur", "founder", "ceo", "business", "startup", "investor"],
            "gaming": ["gamer", "gaming", "streamer", "esports", "twitch", "game"],
            "education": ["student", "teacher", "professor", "university", "research", "phd"],
            "security": ["security", "hacker", "infosec", "cybersecurity", "pentester", "ctf"],
        }

        detected_themes = {}
        for theme, keywords in theme_keywords.items():
            count = sum(1 for kw in keywords if kw in combined)
            if count > 0:
                detected_themes[theme] = count

        sorted_themes = sorted(detected_themes.items(), key=lambda x: -x[1])
        return {
            "primary_theme": sorted_themes[0][0] if sorted_themes else "general",
            "all_themes": dict(sorted_themes),
        }

    def _analyze_avatars(self, results: list[dict]) -> dict:
        """Analyze avatar usage patterns across platforms."""
        avatar_groups = defaultdict(list)
        for r in results:
            avatar = r.get("extra", {}).get("avatar_url", "")
            if avatar:
                # Group by avatar URL (same avatar = same URL usually)
                avatar_groups[avatar].append(r.get("source", ""))

        shared = {url: platforms for url, platforms in avatar_groups.items() if len(platforms) > 1}
        return {
            "unique_avatars": len(avatar_groups),
            "shared_avatars": [{"platforms": p, "count": len(p)} for p in shared.values()],
            "total_with_avatar": sum(len(p) for p in avatar_groups.values()),
        }
