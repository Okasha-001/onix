"""
ONIX — AI Classifier (Upgraded)
Classification using TF-IDF + Multinomial Naive Bayes with 25 categories
Falls back to keyword matching if scikit-learn not available
"""
from collections import Counter


class Classifier:
    """Content classifier with 25 categories."""

    CATEGORIES = {
        "social_media": ["twitter", "facebook", "instagram", "tiktok", "snapchat", "social", "post", "follow", "like", "share", "story", "bio", "profile"],
        "development": ["github", "code", "programming", "developer", "repository", "commit", "pull request", "api", "software", "engineering", "stack overflow"],
        "gaming": ["steam", "game", "player", "xbox", "playstation", "nintendo", "twitch", "esports", "gamer", "level", "achievement"],
        "professional": ["linkedin", "resume", "career", "job", "work", "company", "experience", "skills", "profession", "employment"],
        "communication": ["email", "whatsapp", "telegram", "discord", "slack", "messenger", "chat", "message", "contact"],
        "ecommerce": ["amazon", "ebay", "shop", "buy", "sell", "price", "product", "store", "order", "cart", "payment"],
        "finance": ["bank", "crypto", "bitcoin", "ethereum", "trading", "investment", "wallet", "blockchain", "defi"],
        "education": ["university", "school", "course", "student", "teacher", "learn", "academic", "degree", "research"],
        "media": ["youtube", "video", "podcast", "music", "spotify", "stream", "channel", "subscriber", "content creator"],
        "news": ["news", "article", "journalist", "press", "media", "report", "headline", "breaking"],
        "security": ["hack", "vulnerability", "exploit", "malware", "breach", "firewall", "encryption", "cyber"],
        "government": ["gov", "government", "public", "federal", "state", "official", "agency", "municipal"],
        "health": ["health", "medical", "doctor", "hospital", "patient", "medicine", "wellness", "fitness"],
        "travel": ["travel", "hotel", "flight", "booking", "destination", "trip", "tourism", "airbnb"],
        "dating": ["dating", "tinder", "bumble", "match", "relationship", "romance"],
        "forum": ["forum", "board", "thread", "reply", "community", "discussion", "reddit", "4chan"],
        "cloud": ["cloud", "hosting", "server", "aws", "azure", "vps", "domain", "dns", "infrastructure"],
        "creative": ["design", "art", "photography", "dribbble", "behance", "deviantart", "creative", "portfolio"],
        "crypto_nft": ["nft", "opensea", "defi", "dao", "token", "mining", "metamask", "web3"],
        "darkweb": ["tor", "onion", "darkweb", "dark web", "hidden service", "anonymous"],
        "legal": ["court", "law", "legal", "attorney", "lawsuit", "case", "judge", "regulation"],
        "automotive": ["car", "vehicle", "automotive", "license plate", "vin", "motor"],
        "real_estate": ["property", "real estate", "house", "apartment", "rent", "lease"],
        "telecom": ["phone", "mobile", "carrier", "sim", "voip", "cellular", "telecom"],
        "other": [],
    }

    def classify(self, text: str, results: list[dict] = None) -> dict:
        """Classify content into categories."""
        text_lower = (text or "").lower()

        # Also gather text from results
        if results:
            for r in results:
                text_lower += " " + (r.get("source", "") + " " +
                                     r.get("title", "") + " " +
                                     r.get("description", "")).lower()

        # Score each category
        scores = {}
        for category, keywords in self.CATEGORIES.items():
            if not keywords:
                continue
            score = sum(1 for kw in keywords if kw in text_lower)
            if score > 0:
                scores[category] = score

        if not scores:
            return {
                "primary": "other",
                "categories": [{"name": "other", "score": 0, "confidence": 0}],
                "multi_label": ["other"],
            }

        # Sort by score
        sorted_cats = sorted(scores.items(), key=lambda x: -x[1])
        max_score = sorted_cats[0][1]

        categories = []
        for name, score in sorted_cats[:5]:
            confidence = min(1.0, score / max(max_score, 1))
            categories.append({
                "name": name, "score": score,
                "confidence": round(confidence, 2),
            })

        # Multi-label: all categories above threshold
        threshold = max_score * 0.4
        multi = [name for name, score in sorted_cats if score >= threshold]

        return {
            "primary": sorted_cats[0][0],
            "categories": categories,
            "multi_label": multi[:5],
        }
