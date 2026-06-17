"""
ONIX — Profile Builder
Build comprehensive identity profiles from aggregated OSINT data:
  Identity consolidation, age estimation, interest/skill extraction, risk scoring
"""
import json
import re
from collections import Counter
from datetime import datetime


class ProfileBuilder:
    """Build unified profile from all collected data."""

    def build(self, query: str, results: list[dict], analysis: dict = None,
              patterns: dict = None, breaches: list = None) -> dict:
        """Build a comprehensive profile from all sources."""
        found_results = [r for r in results if r.get("status") == "found"]
        profile = {
            "query": query,
            "display_name": self._extract_name(found_results),
            "real_name": self._extract_real_name(found_results),
            "avatar_url": self._best_avatar(found_results),
            "bio": self._best_bio(found_results),
            "location": self._best_location(found_results),
            "country": self._best_country(found_results),
            "email": self._extract_email(found_results),
            "phone": self._extract_phone(found_results),
            "website": self._extract_website(found_results),
            "estimated_age": self._estimate_age(found_results),
            "languages": self._extract_languages(found_results),
            "interests": self._extract_interests(found_results, analysis),
            "skills": self._extract_skills(found_results),
            "risk_score": self._calculate_risk(found_results, breaches),
            "footprint_score": self._calculate_footprint(found_results),
            "threat_level": self._determine_threat(found_results, analysis, breaches),
            "total_accounts": len(found_results),
            "total_followers": self._total_followers(found_results),
            "sentiment_score": analysis.get("sentiment", {}).get("sentiment", {}).get("compound", 0) if analysis else 0,
            "summary": self._generate_summary(query, found_results, analysis, breaches),
            "accounts": self._extract_accounts(found_results),
            "breaches": breaches or [],
            "patterns": patterns or {},
        }
        return profile

    def _extract_name(self, results: list) -> str:
        names = Counter()
        for r in results:
            extra = r.get("extra", {})
            name = extra.get("display_name", "")
            if name and len(name) > 1:
                names[name] += 1
        return names.most_common(1)[0][0] if names else ""

    def _extract_real_name(self, results: list) -> str:
        for r in results:
            extra = r.get("extra", {})
            name = extra.get("display_name", "")
            if name and " " in name and not name.startswith("@"):
                return name
        return ""

    def _best_avatar(self, results: list) -> str:
        priority = ["GitHub Profile", "Reddit Profile", "Steam Profile",
                     "Gravatar", "Chess.com Profile", "Dev.to Profile"]
        for src in priority:
            for r in results:
                if r.get("source") == src:
                    url = r.get("extra", {}).get("avatar_url", "")
                    if url:
                        return url
        for r in results:
            url = r.get("extra", {}).get("avatar_url", "")
            if url:
                return url
        return ""

    def _best_bio(self, results: list) -> str:
        bios = []
        for r in results:
            bio = r.get("extra", {}).get("bio", "")
            if bio and len(bio) > 10:
                bios.append((len(bio), bio, r.get("source", "")))
        bios.sort(key=lambda x: x[0], reverse=True)
        return bios[0][1] if bios else ""

    def _best_location(self, results: list) -> str:
        locs = Counter()
        for r in results:
            loc = r.get("extra", {}).get("location", "")
            if loc and len(loc) > 1:
                locs[loc] += 1
        return locs.most_common(1)[0][0] if locs else ""

    def _best_country(self, results: list) -> str:
        countries = Counter()
        for r in results:
            c = r.get("extra", {}).get("country", r.get("country", ""))
            if c and len(c) > 1:
                countries[c] += 1
        return countries.most_common(1)[0][0] if countries else ""

    def _extract_email(self, results: list) -> str:
        for r in results:
            email = r.get("extra", {}).get("email", "")
            if email and "@" in email:
                return email
        return ""

    def _extract_phone(self, results: list) -> str:
        for r in results:
            phone = r.get("extra", {}).get("phone", "")
            if phone:
                return phone
        return ""

    def _extract_website(self, results: list) -> str:
        for r in results:
            extra = r.get("extra", {})
            for key in ["blog", "website", "url"]:
                val = extra.get(key, "")
                if val and val.startswith("http"):
                    return val
        return ""

    def _estimate_age(self, results: list) -> int:
        # Try to estimate age from account creation dates
        now = datetime.now()
        oldest_account_year = now.year
        for r in results:
            joined = r.get("extra", {}).get("joined_date", "")
            if joined and len(joined) >= 4:
                try:
                    year = int(joined[:4])
                    if 1990 <= year <= now.year:
                        oldest_account_year = min(oldest_account_year, year)
                except ValueError:
                    pass
        # If oldest account is from 2005 and they were ~15 then, estimate age
        if oldest_account_year < now.year:
            estimated_age_at_creation = 16
            age = (now.year - oldest_account_year) + estimated_age_at_creation
            if 13 <= age <= 100:
                return age
        return None

    def _extract_languages(self, results: list) -> list:
        langs = set()
        for r in results:
            extra = r.get("extra", {})
            # From GitHub repos
            if extra.get("languages"):
                if isinstance(extra["languages"], list):
                    langs.update(extra["languages"])
        return list(langs)[:10]

    def _extract_interests(self, results: list, analysis: dict = None) -> list:
        interests = Counter()
        for r in results:
            source = r.get("source", "").lower()
            if "chess" in source or "lichess" in source:
                interests["Chess"] += 2
            if "steam" in source:
                interests["Gaming"] += 2
            if "github" in source or "gitlab" in source:
                interests["Programming"] += 2
            if "dev.to" in source:
                interests["Tech Blog"] += 1
            if "reddit" in source:
                interests["Reddit Community"] += 1
            if "hackernews" in source or "hacker news" in source:
                interests["Tech/Startups"] += 1
            if "pypi" in source:
                interests["Python Development"] += 1
            if "npm" in source:
                interests["JavaScript Development"] += 1
            if "docker" in source:
                interests["DevOps/Containers"] += 1
        # keywords from analysis
        if analysis:
            for kw in analysis.get("keywords", []):
                if isinstance(kw, str):
                    interests[kw.title()] += 1
                elif isinstance(kw, dict):
                    interests[kw.get("keyword", "").title()] += 1
        return [k for k, _ in interests.most_common(15)]

    def _extract_skills(self, results: list) -> list:
        skills = set()
        for r in results:
            extra = r.get("extra", {})
            if extra.get("public_repos", 0) > 5:
                skills.add("Software Development")
            if extra.get("karma", 0) > 1000:
                skills.add("Community Contributor")
            if extra.get("followers", 0) > 100:
                skills.add("Social Influence")
        return list(skills)[:10]

    def _calculate_risk(self, results: list, breaches: list = None) -> float:
        """Calculate risk score 0-100."""
        score = 0
        # Base: more accounts = more exposure
        found_count = len(results)
        score += min(30, found_count * 2)
        # Breach factor
        if breaches:
            score += min(30, len(breaches) * 5)
        # VOIP phone
        for r in results:
            if r.get("extra", {}).get("is_voip"):
                score += 10
            if r.get("extra", {}).get("is_disposable"):
                score += 15
        return min(100, round(score))

    def _calculate_footprint(self, results: list) -> float:
        """Calculate digital footprint score 0-100."""
        score = 0
        found = len(results)
        score += min(40, found * 3)
        # Has bio
        has_bio = any(r.get("extra", {}).get("bio") for r in results)
        if has_bio:
            score += 10
        # Has avatar
        has_avatar = any(r.get("extra", {}).get("avatar_url") for r in results)
        if has_avatar:
            score += 10
        # Has followers
        total_followers = sum(r.get("extra", {}).get("followers", 0) for r in results)
        if total_followers > 100:
            score += 15
        elif total_followers > 10:
            score += 10
        # Has location
        has_location = any(r.get("extra", {}).get("location") for r in results)
        if has_location:
            score += 10
        # Has website
        has_website = any(r.get("extra", {}).get("blog") or r.get("extra", {}).get("website") for r in results)
        if has_website:
            score += 10
        return min(100, round(score))

    def _determine_threat(self, results: list, analysis: dict = None, breaches: list = None) -> str:
        risk = self._calculate_risk(results, breaches)
        if risk >= 80:
            return "critical"
        elif risk >= 60:
            return "high"
        elif risk >= 40:
            return "medium"
        elif risk >= 20:
            return "low"
        return "info"

    def _total_followers(self, results: list) -> int:
        return sum(r.get("extra", {}).get("followers", 0) for r in results)

    def _generate_summary(self, query: str, results: list, analysis: dict = None,
                          breaches: list = None) -> str:
        found_count = len(results)
        platforms = set(r.get("source", "").replace(" Profile", "") for r in results if r.get("status") == "found")
        name = self._extract_name(results) or query
        loc = self._best_location(results)
        parts = [f"Profile for '{name}': Found on {found_count} platform(s)"]
        if platforms:
            parts.append(f"Active on: {', '.join(list(platforms)[:8])}")
        if loc:
            parts.append(f"Location: {loc}")
        followers = self._total_followers(results)
        if followers:
            parts.append(f"Total followers: {followers:,}")
        if breaches:
            parts.append(f"⚠️ Found in {len(breaches)} data breach(es)")
        return ". ".join(parts) + "."

    def _extract_accounts(self, results: list) -> list:
        accounts = []
        for r in results:
            extra = r.get("extra", {})
            accounts.append({
                "platform": r.get("source", "").replace(" Profile", ""),
                "username": extra.get("username", r.get("source", "")),
                "url": r.get("url", ""),
                "display_name": extra.get("display_name"),
                "bio": extra.get("bio", "")[:150] if extra.get("bio") else None,
                "avatar_url": extra.get("avatar_url"),
                "location": extra.get("location"),
                "followers": extra.get("followers"),
                "following": extra.get("following"),
                "joined_date": extra.get("joined_date"),
                "verified": extra.get("verified", False),
                "category": extra.get("category"),
            })
        return accounts
