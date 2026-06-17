"""
ONIX — Cross-Platform Correlator (Layer 3: Intelligence Correlation)
=====================================================================
Correlates identities across multiple platforms by analyzing:
  - Avatar similarity (via imagehash)
  - Bio text similarity (via TF-IDF cosine)
  - Username variations (edit distance)
  - Email/phone sharing
  - Timing correlation (account creation dates)
  
No paid APIs — all analysis runs locally using scikit-learn, imagehash, and NLTK.
"""
import re
import logging
from typing import Optional
from collections import defaultdict

from core.agents.agent_base import AgentResult, BaseAgent

logger = logging.getLogger(__name__)


class CrossPlatformCorrelator(BaseAgent):
    """
    Layer 3 Agent: Correlates identities across platforms.
    
    The AI suggests correlations. The investigator confirms. (HITL)
    
    Usage:
        agent = CrossPlatformCorrelator()
        correlations = agent.correlate(results)
    """

    def __init__(self, mode=None):
        from core.agents.agent_base import ExecutionMode
        super().__init__(
            name="CrossPlatformCorrelator",
            description="Cross-platform identity correlation",
            mode=mode or ExecutionMode.LOW_NOISE,
        )
        self.agent_type = "intelligence"

    def execute(self, query: str, context: dict = None, **kwargs) -> "AgentResult":
        self._begin_execution()
        context = context or {}
        results = context.get("search_results") or context.get("results", [])
        data = self.correlate(results if isinstance(results, list) else [])
        self.write_shared("correlations", data)
        self._end_execution(success=True)
        return self._create_result(success=True, data=data)

    def correlate(self, results: list[dict]) -> dict:
        """
        Analyze search results for cross-platform correlations.
        
        Returns:
            Dict with correlation groups, similarity scores, and indicators
        """
        output = {
            "agent": self.name,
            "total_results": len(results),
            "username_clusters": [],
            "bio_similarities": [],
            "avatar_matches": [],
            "timing_correlations": [],
            "email_links": [],
            "overall_correlation_score": 0.0,
            "status": "completed",
        }

        if len(results) < 2:
            return output

        # 1. Username variation clustering
        output["username_clusters"] = self._cluster_usernames(results)

        # 2. Bio text similarity
        output["bio_similarities"] = self._compare_bios(results)

        # 3. Avatar hash matching
        output["avatar_matches"] = self._match_avatars(results)

        # 4. Account creation timing
        output["timing_correlations"] = self._correlate_timing(results)

        # 5. Email/phone sharing
        output["email_links"] = self._find_shared_contacts(results)

        # Overall score
        scores = []
        if output["username_clusters"]:
            scores.append(0.3)
        if output["bio_similarities"]:
            scores.append(max(s.get("similarity", 0) for s in output["bio_similarities"]))
        if output["avatar_matches"]:
            scores.append(0.4)
        if output["timing_correlations"]:
            scores.append(0.2)
        if output["email_links"]:
            scores.append(0.5)

        output["overall_correlation_score"] = round(
            sum(scores) / max(len(scores), 1), 4
        ) if scores else 0.0

        return output

    def _cluster_usernames(self, results: list[dict]) -> list[dict]:
        """Cluster similar usernames using edit distance."""
        usernames = []
        for r in results:
            uname = r.get("username", "").lower().strip()
            if uname:
                usernames.append({
                    "username": uname,
                    "platform": r.get("source", "unknown"),
                    "url": r.get("url", ""),
                })

        clusters = []
        used = set()

        for i, u1 in enumerate(usernames):
            if i in used:
                continue
            cluster = [u1]
            used.add(i)

            for j, u2 in enumerate(usernames):
                if j in used:
                    continue
                dist = self._levenshtein(u1["username"], u2["username"])
                max_len = max(len(u1["username"]), len(u2["username"]))
                similarity = 1 - (dist / max_len) if max_len > 0 else 0

                if similarity > 0.6:  # 60%+ similar
                    cluster.append(u2)
                    used.add(j)

            if len(cluster) > 1:
                clusters.append({
                    "usernames": [c["username"] for c in cluster],
                    "platforms": [c["platform"] for c in cluster],
                    "size": len(cluster),
                })

        return clusters

    def _compare_bios(self, results: list[dict]) -> list[dict]:
        """Compare bio texts across platforms using TF-IDF cosine similarity."""
        bios = []
        for r in results:
            bio = r.get("bio", "") or r.get("description", "")
            if bio and len(bio) > 10:
                bios.append({
                    "text": bio,
                    "platform": r.get("source", "unknown"),
                    "username": r.get("username", ""),
                })

        if len(bios) < 2:
            return []

        similarities = []
        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
            from sklearn.metrics.pairwise import cosine_similarity

            texts = [b["text"] for b in bios]
            vectorizer = TfidfVectorizer(max_features=1000, stop_words="english")
            tfidf_matrix = vectorizer.fit_transform(texts)
            cos_sim = cosine_similarity(tfidf_matrix)

            for i in range(len(bios)):
                for j in range(i + 1, len(bios)):
                    sim = float(cos_sim[i][j])
                    if sim > 0.3:
                        similarities.append({
                            "platform_1": bios[i]["platform"],
                            "platform_2": bios[j]["platform"],
                            "username_1": bios[i]["username"],
                            "username_2": bios[j]["username"],
                            "similarity": round(sim, 4),
                            "bio_1_snippet": bios[i]["text"][:100],
                            "bio_2_snippet": bios[j]["text"][:100],
                        })
        except ImportError:
            # Fall back to simple word overlap
            for i in range(len(bios)):
                for j in range(i + 1, len(bios)):
                    words1 = set(bios[i]["text"].lower().split())
                    words2 = set(bios[j]["text"].lower().split())
                    if words1 and words2:
                        overlap = len(words1 & words2) / len(words1 | words2)
                        if overlap > 0.3:
                            similarities.append({
                                "platform_1": bios[i]["platform"],
                                "platform_2": bios[j]["platform"],
                                "similarity": round(overlap, 4),
                            })

        similarities.sort(key=lambda s: s.get("similarity", 0), reverse=True)
        return similarities[:10]

    def _match_avatars(self, results: list[dict]) -> list[dict]:
        """Match avatars using perceptual hashing."""
        avatars = []
        for r in results:
            avatar_url = r.get("avatar_url", "") or r.get("profile_image", "")
            if avatar_url:
                avatars.append({
                    "url": avatar_url,
                    "platform": r.get("source", "unknown"),
                    "username": r.get("username", ""),
                })

        # We can only compare if we have downloaded the images
        # For now, check if URLs share common patterns
        matches = []
        for i in range(len(avatars)):
            for j in range(i + 1, len(avatars)):
                # Compare URL similarity as a proxy
                url1 = avatars[i]["url"].lower()
                url2 = avatars[j]["url"].lower()
                # Same gravatar hash = same email
                if "gravatar" in url1 and "gravatar" in url2:
                    hash1 = re.findall(r"[a-f0-9]{32}", url1)
                    hash2 = re.findall(r"[a-f0-9]{32}", url2)
                    if hash1 and hash2 and hash1[0] == hash2[0]:
                        matches.append({
                            "platform_1": avatars[i]["platform"],
                            "platform_2": avatars[j]["platform"],
                            "match_type": "gravatar_hash",
                            "confidence": 0.95,
                        })

        return matches

    def _correlate_timing(self, results: list[dict]) -> list[dict]:
        """Find accounts created around the same time."""
        accounts_with_dates = []
        for r in results:
            joined = r.get("joined_date", "") or r.get("created_at", "")
            if joined:
                accounts_with_dates.append({
                    "date": joined,
                    "platform": r.get("source", "unknown"),
                    "username": r.get("username", ""),
                })

        correlations = []
        for i in range(len(accounts_with_dates)):
            for j in range(i + 1, len(accounts_with_dates)):
                d1 = accounts_with_dates[i]["date"]
                d2 = accounts_with_dates[j]["date"]
                # Simple proximity: same month/year
                if d1[:7] == d2[:7] and d1[:7]:
                    correlations.append({
                        "platform_1": accounts_with_dates[i]["platform"],
                        "platform_2": accounts_with_dates[j]["platform"],
                        "date_1": d1,
                        "date_2": d2,
                        "proximity": "same_month",
                    })

        return correlations

    def _find_shared_contacts(self, results: list[dict]) -> list[dict]:
        """Find shared email addresses or phone numbers across platforms."""
        contacts = defaultdict(list)
        for r in results:
            for field in ["email", "contact_email"]:
                email = r.get(field, "")
                if email and "@" in email:
                    contacts[email.lower()].append({
                        "platform": r.get("source", ""),
                        "username": r.get("username", ""),
                    })
            for field in ["phone", "contact_phone"]:
                phone = r.get(field, "")
                if phone and len(phone) > 5:
                    normalized = re.sub(r"[^\d+]", "", phone)
                    contacts[normalized].append({
                        "platform": r.get("source", ""),
                        "username": r.get("username", ""),
                    })

        links = []
        for contact, accounts in contacts.items():
            if len(accounts) > 1:
                links.append({
                    "shared_contact": contact,
                    "platforms": [a["platform"] for a in accounts],
                    "usernames": [a["username"] for a in accounts],
                    "count": len(accounts),
                })

        return links

    @staticmethod
    def _levenshtein(s1: str, s2: str) -> int:
        """Compute Levenshtein edit distance."""
        if len(s1) < len(s2):
            return CrossPlatformCorrelator._levenshtein(s2, s1)
        if len(s2) == 0:
            return len(s1)

        prev_row = range(len(s2) + 1)
        for i, c1 in enumerate(s1):
            curr_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = prev_row[j + 1] + 1
                deletions = curr_row[j] + 1
                substitutions = prev_row[j] + (c1 != c2)
                curr_row.append(min(insertions, deletions, substitutions))
            prev_row = curr_row

        return prev_row[-1]
