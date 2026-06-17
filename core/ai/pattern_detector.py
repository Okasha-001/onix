"""
ONIX — Pattern Detector
Cross-platform pattern detection: username similarity, writing style, timing, geographic consistency
"""
import re
from collections import Counter
from datetime import datetime


class PatternDetector:
    """Detect patterns and correlations across data."""

    def detect(self, results: list[dict], analysis: dict = None) -> dict:
        """Run all pattern detection on search results and analysis data."""
        return {
            "username_patterns": self._username_patterns(results),
            "platform_distribution": self._platform_distribution(results),
            "timing_patterns": self._timing_patterns(results),
            "geographic_consistency": self._geographic_consistency(results),
            "cross_platform_matches": self._cross_platform_matches(results),
            "account_age_analysis": self._account_age_analysis(results),
            "writing_patterns": self._writing_patterns(results),
            "anomalies": self._detect_anomalies(results),
        }

    def _username_patterns(self, results: list[dict]) -> dict:
        """Analyze username patterns across platforms."""
        usernames = set()
        for r in results:
            if r.get("status") == "found":
                url = r.get("url", "")
                source = r.get("source", "")
                # Extract username from URL
                parts = url.rstrip("/").split("/")
                if parts:
                    usernames.add(parts[-1].lower())
        if not usernames:
            return {"patterns": [], "similarity_score": 0}
        # Find common patterns
        patterns = []
        base_names = set()
        for u in usernames:
            # Strip common suffixes/prefixes
            clean = re.sub(r'[\d_\-\.]+$', '', u)
            clean = re.sub(r'^[\d_\-\.]+', '', clean)
            if clean and len(clean) > 2:
                base_names.add(clean)
        if base_names:
            most_common = Counter(base_names).most_common(3)
            patterns.append(f"Common base names: {', '.join(n for n, _ in most_common)}")
        # Check for number patterns
        numbers = set()
        for u in usernames:
            nums = re.findall(r'\d+', u)
            numbers.update(nums)
        if numbers:
            patterns.append(f"Common numbers: {', '.join(sorted(numbers)[:5])}")
        similarity = len(base_names) / len(usernames) if usernames else 0
        return {"patterns": patterns, "similarity_score": round(similarity, 2),
                "unique_usernames": len(usernames), "base_names": list(base_names)[:10]}

    def _platform_distribution(self, results: list[dict]) -> dict:
        """Analyze which types of platforms the user is on."""
        categories = Counter()
        for r in results:
            if r.get("status") == "found":
                cat = r.get("category", r.get("extra", {}).get("category", "other"))
                categories[cat or "other"] += 1
        total = sum(categories.values())
        distribution = {k: {"count": v, "percentage": round(v / total * 100, 1) if total else 0}
                       for k, v in categories.most_common(15)}
        dominant = categories.most_common(1)[0][0] if categories else "none"
        return {"distribution": distribution, "dominant_category": dominant, "total_found": total}

    def _timing_patterns(self, results: list[dict]) -> dict:
        """Analyze account creation dates for patterns."""
        dates = []
        for r in results:
            extra = r.get("extra", {})
            joined = extra.get("joined_date", "")
            if joined and len(joined) >= 4:
                try:
                    # Try various formats
                    for fmt in ["%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%B %d, %Y", "%Y"]:
                        try:
                            dt = datetime.strptime(joined[:len(fmt.replace("%", "X"))], fmt)
                            dates.append(dt)
                            break
                        except ValueError:
                            continue
                except Exception:
                    pass
        if not dates:
            return {"analysis": "No timing data available", "dates_found": 0}
        dates.sort()
        years = Counter(d.year for d in dates)
        earliest = dates[0].strftime("%Y-%m-%d")
        latest = dates[-1].strftime("%Y-%m-%d")
        span_days = (dates[-1] - dates[0]).days
        return {
            "earliest_account": earliest,
            "latest_account": latest,
            "span_days": span_days,
            "accounts_by_year": dict(years.most_common(10)),
            "dates_found": len(dates),
            "analysis": f"Account activity spans {span_days} days from {earliest} to {latest}",
        }

    def _geographic_consistency(self, results: list[dict]) -> dict:
        """Check if locations are consistent across platforms."""
        locations = []
        for r in results:
            extra = r.get("extra", {})
            loc = extra.get("location", "")
            country = extra.get("country", "")
            if loc:
                locations.append(loc.lower().strip())
            elif country:
                locations.append(country.lower().strip())
        if not locations:
            return {"consistent": None, "locations": [], "analysis": "No location data"}
        location_counts = Counter(locations)
        most_common = location_counts.most_common(3)
        is_consistent = len(location_counts) <= 3
        return {
            "consistent": is_consistent,
            "locations": [{"name": loc, "count": c} for loc, c in most_common],
            "unique_locations": len(location_counts),
            "analysis": f"{'Consistent' if is_consistent else 'Inconsistent'} — {len(location_counts)} unique locations across {len(locations)} profiles",
        }

    def _cross_platform_matches(self, results: list[dict]) -> dict:
        """Find cross-platform connections."""
        # Collect all extra data
        names = Counter()
        emails = set()
        bios = []
        for r in results:
            extra = r.get("extra", {})
            if extra.get("display_name"):
                names[extra["display_name"].lower()] += 1
            if extra.get("email"):
                emails.add(extra["email"].lower())
            if extra.get("bio"):
                bios.append(extra["bio"][:200])
            # Check linked accounts
            if extra.get("twitter"):
                names[extra["twitter"].lower()] += 1
            if extra.get("github"):
                names[extra["github"].lower()] += 1
        common_names = [n for n, c in names.most_common(5) if c > 1]
        return {
            "common_names": common_names,
            "linked_emails": list(emails)[:5],
            "cross_references": len(common_names),
            "bio_count": len(bios),
        }

    def _account_age_analysis(self, results: list[dict]) -> dict:
        """Analyze account ages."""
        ages = []
        now = datetime.now()
        for r in results:
            extra = r.get("extra", {})
            joined = extra.get("joined_date", "")
            if joined and len(joined) >= 10:
                try:
                    dt = datetime.strptime(joined[:10], "%Y-%m-%d")
                    age_days = (now - dt).days
                    ages.append({"platform": r.get("source", ""), "age_days": age_days,
                                 "age_years": round(age_days / 365.25, 1)})
                except Exception:
                    pass
        if not ages:
            return {"analysis": "No account age data", "accounts": []}
        avg_age = sum(a["age_days"] for a in ages) / len(ages)
        return {
            "accounts": sorted(ages, key=lambda x: x["age_days"], reverse=True)[:10],
            "average_age_days": round(avg_age),
            "average_age_years": round(avg_age / 365.25, 1),
            "oldest": max(ages, key=lambda x: x["age_days"]),
            "newest": min(ages, key=lambda x: x["age_days"]),
        }

    def _writing_patterns(self, results: list[dict]) -> dict:
        """Analyze writing style across bios."""
        bios = []
        for r in results:
            extra = r.get("extra", {})
            bio = extra.get("bio", "")
            if bio and len(bio) > 10:
                bios.append(bio)
        if not bios:
            return {"analysis": "No bio data available"}
        all_text = " ".join(bios)
        words = all_text.split()
        avg_word_len = sum(len(w) for w in words) / len(words) if words else 0
        uses_emoji = bool(re.search(r'[\U0001f600-\U0001f650]', all_text))
        uses_hashtags = "#" in all_text
        uses_urls = "http" in all_text.lower()
        return {
            "bio_count": len(bios),
            "avg_word_length": round(avg_word_len, 1),
            "uses_emoji": uses_emoji,
            "uses_hashtags": uses_hashtags,
            "uses_urls": uses_urls,
            "total_words": len(words),
        }

    def _detect_anomalies(self, results: list[dict]) -> list:
        """Flag anomalous findings."""
        anomalies = []
        found = [r for r in results if r.get("status") == "found"]
        # Check for inconsistencies
        locations = set()
        names = set()
        for r in found:
            extra = r.get("extra", {})
            if extra.get("location"):
                locations.add(extra["location"].lower())
            if extra.get("display_name"):
                names.add(extra["display_name"].lower())
        if len(locations) > 5:
            anomalies.append({
                "type": "geographic_inconsistency",
                "severity": "medium",
                "message": f"User appears in {len(locations)} different locations — may be using fake location info",
            })
        if len(names) > 3:
            anomalies.append({
                "type": "identity_inconsistency",
                "severity": "low",
                "message": f"User uses {len(names)} different display names across platforms",
            })
        # Check for high breach count
        breach_results = [r for r in found if "breach" in r.get("source", "").lower()]
        if len(breach_results) > 3:
            anomalies.append({
                "type": "high_breach_exposure",
                "severity": "high",
                "message": f"User found in {len(breach_results)} breach-related sources",
            })
        return anomalies
