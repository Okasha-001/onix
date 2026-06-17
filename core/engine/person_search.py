"""
ONIX — Person Search Engine
Full name → identity resolution pipeline.
Searches for a person by their real name across:
  - Google/DuckDuckGo exact name search
  - Social media site-specific searches
  - Username generation from name
  - Username checker on generated candidates
  - Local dataset name search
  - Arabic name transliteration
"""
import re
import urllib.parse


# ═══════════════════════════════════════════════════
# Arabic Name Transliteration Database
# ═══════════════════════════════════════════════════
ARABIC_NAMES = {
    "محمد": ["Mohamed", "Mohammed", "Muhammad", "Mohamad", "Mohammad"],
    "أحمد": ["Ahmed", "Ahmad", "Ahmd"],
    "علي": ["Ali", "Aly", "Alli"],
    "حسن": ["Hassan", "Hasan", "Hasn"],
    "حسين": ["Hussein", "Hussain", "Hosein"],
    "عمر": ["Omar", "Omer", "Omr"],
    "مصطفى": ["Mostafa", "Mustafa", "Moustafa"],
    "إبراهيم": ["Ibrahim", "Ebrahim", "Abraham"],
    "يوسف": ["Youssef", "Yousef", "Joseph", "Yusuf", "Yosef"],
    "خالد": ["Khaled", "Khalid", "Khald"],
    "عبدالله": ["Abdullah", "Abdallah", "Abdalla"],
    "عبدالرحمن": ["Abdelrahman", "Abdulrahman", "Abd El Rahman"],
    "كريم": ["Karim", "Kareem", "Karem"],
    "طارق": ["Tarek", "Tariq", "Tareq"],
    "سمير": ["Samir", "Sameer"],
    "نادر": ["Nader", "Nadr"],
    "هشام": ["Hesham", "Hisham", "Hicham"],
    "وليد": ["Walid", "Waleed", "Waled"],
    "ياسر": ["Yasser", "Yaser", "Yasir"],
    "عمرو": ["Amr", "Amro", "Amru"],
    "رامي": ["Ramy", "Rami"],
    "سارة": ["Sara", "Sarah", "Saraa"],
    "فاطمة": ["Fatma", "Fatima", "Fatema"],
    "نور": ["Nour", "Noor", "Nur"],
    "مريم": ["Mariam", "Maryam", "Meriam"],
    "هبة": ["Heba", "Hiba"],
    "ياسمين": ["Yasmin", "Yasmeen", "Jasmine"],
    "دينا": ["Dina", "Deena"],
    "منى": ["Mona", "Muna"],
    "ليلى": ["Layla", "Leila", "Laila", "Lyla"],
    "آية": ["Aya", "Ayaa"],
    "ريم": ["Reem", "Rim", "Riem"],
    "حنان": ["Hanan", "Hanaan"],
    "سلمى": ["Salma", "Selma"],
    "عائشة": ["Aisha", "Aysha", "Aesha"],
    "زينب": ["Zeinab", "Zainab", "Zaynab"],
    "مصر": ["Masr", "Egypt", "Misr"],
    "القاهرة": ["Cairo", "Al Qahera"],
    "الإسكندرية": ["Alexandria", "Alex", "Iskandariya"],
}


class PersonSearchEngine:
    """Full name → identity resolution pipeline."""

    def __init__(self, api_keys: dict = None):
        self.api_keys = api_keys or {}

    def search(self, full_name: str, callback=None) -> list[dict]:
        """Search for a person by their real name."""
        full_name = full_name.strip()
        results = []
        steps = [
            ("Name Analysis", self._analyze_name),
            ("Web Search", self._web_name_search),
            ("Social Media Search", self._social_name_search),
            ("Username Generation", self._generate_and_check_usernames),
            ("Local Dataset Search", self._local_name_search),
        ]

        for i, (name, func) in enumerate(steps):
            if callback:
                callback(None, i + 1, len(steps))
            try:
                result = func(full_name)
                if result:
                    if isinstance(result, list):
                        results.extend(result)
                    else:
                        results.append(result)
            except Exception as e:
                results.append({
                    "source": name, "url": "", "status": "error",
                    "title": f"Error: {name}", "error": str(e),
                    "response_time": "error",
                })
        return results

    def _is_arabic(self, text: str) -> bool:
        """Check if text contains Arabic characters."""
        return bool(re.search(r'[\u0600-\u06FF]', text))

    def _analyze_name(self, name: str) -> dict:
        """Analyze the name structure."""
        parts = name.split()
        is_arabic = self._is_arabic(name)
        analysis = {
            "parts": len(parts),
            "is_arabic": is_arabic,
            "first_name": parts[0] if parts else "",
            "last_name": parts[-1] if len(parts) > 1 else "",
        }

        desc_parts = [f"Name parts: {len(parts)}"]
        if is_arabic:
            desc_parts.append("Language: Arabic")
            transliterations = self._get_transliterations(name)
            if transliterations:
                desc_parts.append(f"English variants: {', '.join(transliterations[:5])}")
        else:
            desc_parts.append("Language: English/Latin")

        return {
            "source": "Name Analysis", "url": "", "status": "found",
            "title": f"🔍 Searching for: {name}",
            "description": " | ".join(desc_parts),
            "response_time": "0.01s",
            "extra": analysis,
        }

    def _get_transliterations(self, arabic_name: str) -> list[str]:
        """Get all possible English transliterations for an Arabic name."""
        parts = arabic_name.split()
        if not parts:
            return []

        from core.utils.arabic_translit import ArabicTransliterator
        translit = ArabicTransliterator()

        # Get variants for each part: curated dictionary first (best-known
        # spellings), then rule-based romanization so any name is covered.
        all_variants = []
        for part in parts:
            part_clean = part.strip()
            variants = ARABIC_NAMES.get(part_clean, [])
            if not variants:
                for key, vals in ARABIC_NAMES.items():
                    if key in part_clean or part_clean in key:
                        variants = vals
                        break
            if not variants:
                variants = translit.variants(part_clean)
            if not variants:
                variants = [part_clean]
            all_variants.append(variants)

        # Generate combinations (limit to prevent explosion)
        results = []
        if len(all_variants) == 1:
            results = all_variants[0]
        elif len(all_variants) == 2:
            for first in all_variants[0][:4]:
                for last in all_variants[1][:4]:
                    results.append(f"{first} {last}")
        elif len(all_variants) >= 3:
            for first in all_variants[0][:3]:
                for last in all_variants[-1][:3]:
                    results.append(f"{first} {last}")
                    if len(all_variants) > 2:
                        for mid in all_variants[1][:2]:
                            results.append(f"{first} {mid} {last}")

        return results[:20]

    def _web_name_search(self, name: str) -> list[dict]:
        """Fetch real web results for the name across keyless engines.

        Also searches each English transliteration of an Arabic name so the
        person is found regardless of how their name was romanized online.
        """
        from core.engine.web_search import WebSearchEngine

        engine = WebSearchEngine()
        queries = [name]
        if self._is_arabic(name):
            queries.extend(self._get_transliterations(name)[:4])

        results: list[dict] = []
        seen_urls: set[str] = set()
        for q in queries:
            try:
                for r in engine.search(q, max_per_engine=5):
                    url = (r.get("url") or "").strip().lower().rstrip("/")
                    if url and url in seen_urls:
                        continue
                    if url:
                        seen_urls.add(url)
                    if q != name:
                        r["description"] = (
                            f"[variant: {q}] {r.get('description', '')}"
                        ).strip()
                    results.append(r)
            except Exception as e:
                results.append({
                    "source": "Web Search", "url": "", "status": "error",
                    "title": f"Web search failed for '{q}'", "description": str(e),
                    "response_time": "error",
                })
        return results

    def _social_name_search(self, name: str) -> list[dict]:
        """Find real profile URLs for the name on each social platform."""
        from core.engine.web_search import WebSearchEngine

        engine = WebSearchEngine()
        sites = [
            ("facebook.com", "Facebook"),
            ("linkedin.com/in", "LinkedIn"),
            ("instagram.com", "Instagram"),
            ("x.com", "Twitter/X"),
            ("t.me", "Telegram"),
            ("github.com", "GitHub"),
        ]

        results: list[dict] = []
        for site, platform in sites:
            try:
                hits = engine.search_site(name, site, platform, limit=3)
                results.extend(hits)
            except Exception as e:
                results.append({
                    "source": f"{platform} (web)", "url": "", "status": "error",
                    "title": f"{platform} search failed", "description": str(e),
                    "response_time": "error",
                })
        return results

    def _generate_and_check_usernames(self, name: str) -> list[dict]:
        """Generate username candidates from name and check top ones."""
        candidates = self._name_to_usernames(name)
        results = []

        # Report generated candidates
        results.append({
            "source": "Username Generator",
            "url": "", "status": "found",
            "title": f"Generated {len(candidates)} username candidates",
            "description": f"Candidates: {', '.join(candidates[:10])}",
            "response_time": "0.01s",
            "extra": {"candidates": candidates},
        })

        # Check top 3 candidates with username checker
        try:
            from core.engine.username_checker import UsernameChecker
            checker = UsernameChecker(timeout=8, max_concurrent=15)

            for candidate in candidates[:3]:
                found_platforms = []
                check_results = checker.check_all(candidate)
                for r in check_results:
                    if r.get("status") == "found":
                        found_platforms.append(r.get("source", ""))
                        r["source"] = f"Name→Username: {r.get('source', '')}"
                        r["title"] = f"[{candidate}] {r.get('title', '')}"
                        r["description"] = (
                            f"Username '{candidate}' generated from name '{name}'. "
                            f"This is a lead only — not proof this account belongs to the target."
                        )
                        r["verification"] = "candidate_only"
                        r["category"] = "name_derived_candidate"
                        results.append(r)

                if found_platforms:
                    results.append({
                        "source": "Username Candidate Summary",
                        "url": "", "status": "found",
                        "title": f"'{candidate}' found on {len(found_platforms)} platform(s)",
                        "description": f"Platforms: {', '.join(found_platforms[:10])}",
                        "response_time": "0.01s",
                    })
        except Exception as e:
            results.append({
                "source": "Username Checker", "url": "", "status": "error",
                "title": "Username check failed", "description": str(e),
                "response_time": "error",
            })

        return results

    def _name_to_usernames(self, name: str) -> list[str]:
        """Generate possible usernames from a full name."""
        # Handle Arabic names by transliterating first
        if self._is_arabic(name):
            transliterations = self._get_transliterations(name)
            candidates = []
            for variant in transliterations[:3]:
                candidates.extend(self._english_name_to_usernames(variant))
            return list(dict.fromkeys(candidates))[:15]

        return self._english_name_to_usernames(name)

    def _english_name_to_usernames(self, name: str) -> list[str]:
        """Generate usernames from an English name."""
        parts = name.lower().split()
        if not parts:
            return []

        candidates = []
        first = parts[0]
        last = parts[-1] if len(parts) > 1 else ""

        # Common patterns
        candidates.append(first + last)                    # johnsmith
        if last:
            candidates.append(f"{first}.{last}")           # john.smith
            candidates.append(f"{first}_{last}")           # john_smith
            candidates.append(f"{first}{last[0]}")         # johns
            candidates.append(f"{first[0]}{last}")         # jsmith
            candidates.append(f"{first}-{last}")           # john-smith
            candidates.append(f"{last}{first}")            # smithjohn
            candidates.append(f"{last}.{first}")           # smith.john
            candidates.append(f"{first}{last}1")           # johnsmith1
            candidates.append(f"{first}_{last}1")          # john_smith1
            candidates.append(f"{first[0]}.{last}")        # j.smith
            candidates.append(f"{first}{last}123")         # johnsmith123

        candidates.append(first)  # john

        # Middle name if exists
        if len(parts) > 2:
            middle = parts[1]
            candidates.append(f"{first}{middle[0]}{last}")  # jmsmith
            candidates.append(f"{first}.{middle}.{last}")   # john.m.smith

        # Remove duplicates, keep order
        return list(dict.fromkeys(c for c in candidates if len(c) >= 3))[:15]

    def _local_name_search(self, name: str) -> list[dict]:
        """Search local datasets for the name."""
        try:
            from core.engine.local_dataset_engine import LocalDatasetEngine
            engine = LocalDatasetEngine()
            return engine.search_all(name, search_type="person")
        except Exception:
            return []
