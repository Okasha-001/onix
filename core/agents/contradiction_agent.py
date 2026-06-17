"""
ONIX — Contradiction Detection Agent
Compares information across platforms to detect inconsistencies and deception.
"""
import math
import re
from datetime import datetime
from collections import defaultdict
from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class ContradictionAgent(BaseAgent):
    """
    Detects contradictions and inconsistencies across platforms:
    - Location mismatches (says London on LinkedIn, photos in Dubai)
    - Timeline impossibilities
    - Name/identity contradictions
    - Bio inconsistencies
    - Employment history conflicts
    """

    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            name="ContradictionAgent",
            description="Cross-platform contradiction and deception detection",
            mode=mode,
        )

    def get_capabilities(self) -> list[str]:
        return [
            "Location contradiction detection",
            "Identity inconsistency analysis",
            "Timeline impossibility detection",
            "Bio contradiction analysis",
            "Deception probability scoring",
        ]

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        context = context or {}
        data = {}
        findings = []
        leads = []
        errors = []

        try:
            search_results = context.get("search_results", [])
            found = [r for r in search_results if r.get("status") == "found"]

            # Run all contradiction checks
            location_check = self._check_location_contradictions(found)
            name_check = self._check_name_contradictions(found)
            bio_check = self._check_bio_contradictions(found)
            timeline_check = self._check_timeline_contradictions(found)

            all_contradictions = []
            all_contradictions.extend(location_check)
            all_contradictions.extend(name_check)
            all_contradictions.extend(bio_check)
            all_contradictions.extend(timeline_check)

            # Calculate deception score
            deception_score = self._calculate_deception_score(all_contradictions)

            data = {
                "contradictions": all_contradictions,
                "total_contradictions": len(all_contradictions),
                "deception_score": deception_score,
                "breakdown": {
                    "location": len(location_check),
                    "name": len(name_check),
                    "bio": len(bio_check),
                    "timeline": len(timeline_check),
                },
            }

            # Store in shared memory for other agents
            self.write_shared("contradictions", all_contradictions)

            if all_contradictions:
                findings.append({
                    "type": "contradictions_detected",
                    "source": self.name,
                    "severity": "HIGH" if deception_score > 60 else "MEDIUM",
                    "summary": f"Detected {len(all_contradictions)} contradictions across platforms (deception score: {deception_score}%)",
                    "data": data,
                })

            for c in all_contradictions:
                if c.get("severity") == "HIGH":
                    findings.append({
                        "type": "high_severity_contradiction",
                        "source": self.name,
                        "severity": "HIGH",
                        "summary": c["description"],
                        "data": c,
                    })

        except Exception as e:
            errors.append(str(e))

        self._end_execution(success=len(errors) == 0)
        return self._create_result(
            success=len(errors) == 0,
            data=data, findings=findings,
            leads=leads, errors=errors,
        )

    def _check_location_contradictions(self, results: list[dict]) -> list[dict]:
        """Detect location mismatches across platforms."""
        contradictions = []
        observations = []

        for r in results:
            extra = r.get("extra", {})
            loc = extra.get("location")
            if loc and loc.strip():
                observations.append({
                    "source": r.get("source", "Unknown"),
                    "location": loc.strip(),
                    "coordinates": self._extract_coordinates(r),
                    "timestamp": self._parse_timestamp(
                        extra.get("timestamp")
                        or extra.get("created_at")
                        or extra.get("observed_at")
                        or r.get("timestamp")
                        or r.get("created_at")
                    ),
                })

        for i in range(len(observations)):
            for j in range(i + 1, len(observations)):
                event = self._geospatial_contradiction(observations[i], observations[j])
                if event:
                    contradictions.append(event)

        locations = {item["source"]: item["location"].lower() for item in observations}

        if len(set(locations.values())) > 1:
            # Group platforms by location
            loc_groups = defaultdict(list)
            for platform, loc in locations.items():
                loc_groups[loc].append(platform)

            if len(loc_groups) >= 2:
                locs_list = list(loc_groups.items())
                for i in range(len(locs_list)):
                    for j in range(i + 1, len(locs_list)):
                        loc1, platforms1 = locs_list[i]
                        loc2, platforms2 = locs_list[j]
                        # Check if locations are genuinely different
                        if not self._locations_compatible(loc1, loc2):
                            contradictions.append({
                                "type": "location_mismatch",
                                "severity": "HIGH",
                                "description": (
                                    f"Location contradiction: '{loc1}' on {', '.join(platforms1)} "
                                    f"vs '{loc2}' on {', '.join(platforms2)}"
                                ),
                                "evidence": {
                                    "location_a": {"value": loc1, "platforms": platforms1},
                                    "location_b": {"value": loc2, "platforms": platforms2},
                                },
                                "implication": "Target may be using deceptive location info or has relocated",
                            })

        return contradictions

    def _extract_coordinates(self, result: dict) -> tuple[float, float] | None:
        extra = result.get("extra", {})
        candidates = [
            extra.get("coordinates"),
            extra.get("coords"),
            result.get("coordinates"),
            result.get("coords"),
        ]
        lat = extra.get("lat", result.get("lat"))
        lon = extra.get("lon", extra.get("lng", result.get("lon", result.get("lng"))))
        if lat is not None and lon is not None:
            candidates.append((lat, lon))
        for value in candidates:
            try:
                if isinstance(value, dict):
                    lat = value.get("lat") or value.get("latitude")
                    lon = value.get("lon") or value.get("lng") or value.get("longitude")
                    if lat is not None and lon is not None:
                        return (float(lat), float(lon))
                if isinstance(value, (list, tuple)) and len(value) >= 2:
                    return (float(value[0]), float(value[1]))
            except (TypeError, ValueError):
                continue
        return None

    def _parse_timestamp(self, value) -> datetime | None:
        if isinstance(value, datetime):
            return value
        if not value:
            return None
        try:
            return datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except ValueError:
            return None

    def _geospatial_contradiction(self, first: dict, second: dict) -> dict | None:
        coords1, coords2 = first.get("coordinates"), second.get("coordinates")
        ts1, ts2 = first.get("timestamp"), second.get("timestamp")
        if not coords1 or not coords2 or not ts1 or not ts2:
            return None
        distance_km = self._haversine_km(coords1, coords2)
        delta_hours = abs((ts2 - ts1).total_seconds()) / 3600
        if ts1 == ts2 and distance_km > 0.25:
            return self._location_event("simultaneous_presence", first, second, distance_km, None)
        if delta_hours > 0:
            velocity = distance_km / delta_hours
            if velocity > 45:
                return self._location_event("impossible_velocity", first, second, distance_km, velocity)
        return None

    def _location_event(self, event_type: str, first: dict, second: dict,
                        distance_km: float, velocity_kmh: float | None) -> dict:
        description = "Simultaneous presence at distinct coordinates"
        if event_type == "impossible_velocity":
            description = f"Impossible travel velocity detected: {velocity_kmh:.2f} km/h"
        return {
            "type": event_type,
            "severity": "HIGH",
            "description": description,
            "evidence": {
                "first": first,
                "second": second,
                "distance_km": round(distance_km, 3),
                "velocity_kmh": round(velocity_kmh, 3) if velocity_kmh is not None else None,
            },
            "implication": "Temporal-geospatial evidence conflicts with physically plausible movement",
        }

    def _haversine_km(self, first: tuple[float, float], second: tuple[float, float]) -> float:
        lat1, lon1 = map(math.radians, first)
        lat2, lon2 = map(math.radians, second)
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        return 6371.0 * (2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))

    def _locations_compatible(self, loc1: str, loc2: str) -> bool:
        """Check if two location strings could refer to the same area."""
        # Normalize
        l1, l2 = loc1.lower().strip(), loc2.lower().strip()
        if l1 == l2:
            return True
        # Check if one contains the other (e.g., "London" and "London, UK")
        if l1 in l2 or l2 in l1:
            return True
        # Check common abbreviations
        abbrevs = {"ny": "new york", "la": "los angeles", "sf": "san francisco",
                    "dc": "washington", "uk": "united kingdom", "us": "united states"}
        for abbr, full in abbrevs.items():
            l1 = l1.replace(abbr, full)
            l2 = l2.replace(abbr, full)
        if l1 == l2 or l1 in l2 or l2 in l1:
            return True
        return False

    def _check_name_contradictions(self, results: list[dict]) -> list[dict]:
        """Detect name/identity inconsistencies."""
        contradictions = []
        names = {}

        for r in results:
            name = r.get("extra", {}).get("display_name")
            if name and name.strip():
                source = r.get("source", "Unknown")
                names[source] = name.strip()

        name_groups = defaultdict(list)
        for platform, name in names.items():
            normalized = name.lower().replace(".", " ").replace("_", " ")
            name_groups[normalized].append((platform, name))

        if len(name_groups) < 2:
            return contradictions

        if len(name_groups) >= 2:
            group_list = [(k, v) for k, v in name_groups.items()]
            # Find significantly different names
            for i in range(len(group_list)):
                for j in range(i + 1, len(group_list)):
                    norm1, entries1 = group_list[i]
                    norm2, entries2 = group_list[j]
                    # Check if names share any common tokens
                    tokens1 = set(re.findall(r"\w+", norm1.lower()))
                    tokens2 = set(re.findall(r"\w+", norm2.lower()))
                    overlap = len(tokens1 & tokens2) / max(len(tokens1 | tokens2), 1)
                    if overlap < 0.3:
                        contradictions.append({
                            "type": "name_mismatch",
                            "severity": "MEDIUM",
                            "description": (
                                f"Name variation: '{entries1[0][1]}' on {entries1[0][0]} "
                                f"vs '{entries2[0][1]}' on {entries2[0][0]}"
                            ),
                            "evidence": {
                                "name_a": {"value": entries1[0][1], "platforms": [e[0] for e in entries1]},
                                "name_b": {"value": entries2[0][1], "platforms": [e[0] for e in entries2]},
                            },
                            "implication": "Possible identity compartmentalization or different persons",
                        })

        return contradictions[:5]

    def _check_bio_contradictions(self, results: list[dict]) -> list[dict]:
        """Detect contradictions in bio descriptions."""
        contradictions = []
        bios = {}

        for r in results:
            bio = r.get("extra", {}).get("bio")
            if bio and len(bio.strip()) > 10:
                source = r.get("source", "Unknown")
                bios[source] = bio.strip()

        # Look for contradictory claims
        job_titles = {}
        for platform, bio in bios.items():
            bio_lower = bio.lower()
            # Extract job-like tokens
            job_keywords = ["developer", "designer", "engineer", "student", "teacher",
                          "artist", "photographer", "writer", "consultant", "founder",
                          "ceo", "cto", "manager", "director"]
            found_titles = [kw for kw in job_keywords if kw in bio_lower]
            if found_titles:
                job_titles[platform] = found_titles

        # Check for conflicting job titles
        if len(job_titles) >= 2:
            all_titles = set()
            for titles in job_titles.values():
                all_titles.update(titles)
            # Some combinations are contradictory
            contradictory_pairs = [
                ("student", "ceo"), ("student", "director"), ("student", "founder"),
            ]
            for t1, t2 in contradictory_pairs:
                if t1 in all_titles and t2 in all_titles:
                    p1 = [p for p, t in job_titles.items() if t1 in t]
                    p2 = [p for p, t in job_titles.items() if t2 in t]
                    if p1 and p2 and set(p1) != set(p2):
                        contradictions.append({
                            "type": "bio_contradiction",
                            "severity": "LOW",
                            "description": f"Contradictory roles: '{t1}' on {p1[0]} vs '{t2}' on {p2[0]}",
                            "implication": "May indicate outdated profiles or identity manipulation",
                        })

        return contradictions

    def _check_timeline_contradictions(self, results: list[dict]) -> list[dict]:
        """Detect timeline impossibilities."""
        contradictions = []
        join_dates = {}

        for r in results:
            joined = r.get("extra", {}).get("joined_date", "")
            if joined and len(joined) >= 4:
                try:
                    year = int(joined[:4])
                    if 2000 <= year <= 2030:
                        source = r.get("source", "Unknown")
                        join_dates[source] = year
                except (ValueError, IndexError):
                    pass

        # Check for suspicious patterns
        if join_dates:
            earliest = min(join_dates.values())
            latest = max(join_dates.values())

            # Many accounts created in the same year could indicate bulk registration
            year_counter = defaultdict(list)
            for platform, year in join_dates.items():
                year_counter[year].append(platform)

            for year, platforms in year_counter.items():
                if len(platforms) > 5:
                    contradictions.append({
                        "type": "bulk_registration",
                        "severity": "MEDIUM",
                        "description": f"{len(platforms)} accounts created in {year}: {', '.join(platforms[:5])}...",
                        "implication": "Possible coordinated account creation — sock puppet indicator",
                    })

        return contradictions

    def _calculate_deception_score(self, contradictions: list[dict]) -> int:
        """Calculate an overall deception probability score (0-100)."""
        if not contradictions:
            return 0

        score = 0
        for c in contradictions:
            severity = c.get("severity", "LOW")
            if severity == "HIGH":
                score += 25
            elif severity == "MEDIUM":
                score += 15
            else:
                score += 5

        return min(100, score)
