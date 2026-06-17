"""
ONIX — Geospatial & Temporal Intelligence Models
================================================

A pure (no-network) model family that extracts *where* and *when* a subject is
active from a search's results: places and coordinates mentioned, which countries
they tie back to, how those cluster into a likely base, a chronological travel
timeline, and — the standout — a **timezone inference** from the subject's
activity hours (people are quiet while they sleep, so the low-activity window
reveals their local time).

Payload: ``{"results": [...], "target": ...}`` (a bare list or string also work).
Reuses the keyless landmark catalog via ``core.geo.place_extractor.PlaceExtractor``.
"""
from __future__ import annotations

import datetime as _dt
import re
from collections import Counter, defaultdict

from core.ai.analyzers import BaseAnalyzer

# Country common-names (lowercased) — real reference data for affiliation matching.
_COUNTRIES = {
    "afghanistan", "albania", "algeria", "andorra", "angola", "argentina", "armenia",
    "australia", "austria", "azerbaijan", "bahamas", "bahrain", "bangladesh", "barbados",
    "belarus", "belgium", "belize", "benin", "bhutan", "bolivia", "bosnia", "botswana",
    "brazil", "brunei", "bulgaria", "burkina faso", "burundi", "cambodia", "cameroon",
    "canada", "chad", "chile", "china", "colombia", "comoros", "congo", "costa rica",
    "croatia", "cuba", "cyprus", "czechia", "czech republic", "denmark", "djibouti",
    "dominica", "dominican republic", "ecuador", "egypt", "el salvador", "estonia",
    "eswatini", "ethiopia", "fiji", "finland", "france", "gabon", "gambia", "georgia",
    "germany", "ghana", "greece", "grenada", "guatemala", "guinea", "guyana", "haiti",
    "honduras", "hungary", "iceland", "india", "indonesia", "iran", "iraq", "ireland",
    "israel", "italy", "jamaica", "japan", "jordan", "kazakhstan", "kenya", "kiribati",
    "kosovo", "kuwait", "kyrgyzstan", "laos", "latvia", "lebanon", "lesotho", "liberia",
    "libya", "liechtenstein", "lithuania", "luxembourg", "madagascar", "malawi", "malaysia",
    "maldives", "mali", "malta", "mauritania", "mauritius", "mexico", "moldova", "monaco",
    "mongolia", "montenegro", "morocco", "mozambique", "myanmar", "namibia", "nepal",
    "netherlands", "new zealand", "nicaragua", "niger", "nigeria", "north korea", "norway",
    "oman", "pakistan", "palestine", "panama", "paraguay", "peru", "philippines", "poland",
    "portugal", "qatar", "romania", "russia", "rwanda", "samoa", "saudi arabia", "senegal",
    "serbia", "seychelles", "sierra leone", "singapore", "slovakia", "slovenia", "somalia",
    "south africa", "south korea", "south sudan", "spain", "sri lanka", "sudan", "suriname",
    "sweden", "switzerland", "syria", "taiwan", "tajikistan", "tanzania", "thailand", "togo",
    "tonga", "tunisia", "turkey", "turkmenistan", "uganda", "ukraine", "united arab emirates",
    "uae", "united kingdom", "uk", "united states", "usa", "uruguay", "uzbekistan", "vanuatu",
    "venezuela", "vietnam", "yemen", "zambia", "zimbabwe",
}

# Major cities -> (country, rough UTC offset hours). Keyless reference for
# affiliation + a sanity anchor for timezone inference.
_CITY_COUNTRY = {
    "cairo": ("egypt", 2), "alexandria": ("egypt", 2), "giza": ("egypt", 2),
    "london": ("united kingdom", 0), "manchester": ("united kingdom", 0),
    "paris": ("france", 1), "berlin": ("germany", 1), "madrid": ("spain", 1),
    "rome": ("italy", 1), "amsterdam": ("netherlands", 1), "brussels": ("belgium", 1),
    "moscow": ("russia", 3), "istanbul": ("turkey", 3), "dubai": ("uae", 4),
    "riyadh": ("saudi arabia", 3), "doha": ("qatar", 3), "tehran": ("iran", 3),
    "karachi": ("pakistan", 5), "mumbai": ("india", 5), "delhi": ("india", 5),
    "bangkok": ("thailand", 7), "jakarta": ("indonesia", 7), "singapore": ("singapore", 8),
    "beijing": ("china", 8), "shanghai": ("china", 8), "hong kong": ("china", 8),
    "tokyo": ("japan", 9), "seoul": ("south korea", 9), "sydney": ("australia", 11),
    "new york": ("usa", -5), "washington": ("usa", -5), "toronto": ("canada", -5),
    "chicago": ("usa", -6), "denver": ("usa", -7), "los angeles": ("usa", -8),
    "san francisco": ("usa", -8), "sao paulo": ("brazil", -3), "mexico city": ("mexico", -6),
    "lagos": ("nigeria", 1), "nairobi": ("kenya", 3), "johannesburg": ("south africa", 2),
    "casablanca": ("morocco", 1), "tunis": ("tunisia", 1), "amman": ("jordan", 3),
    "beirut": ("lebanon", 2), "baghdad": ("iraq", 3),
}

_TS_KEYS = ("date", "created_at", "created", "timestamp", "time", "published",
            "last_seen", "when", "registration", "date_joined", "joined")
_COORD = re.compile(r"(?<![\d.])([-+]?\d{1,2}\.\d{3,}),\s*([-+]?\d{1,3}\.\d{3,})(?![\d.])")
_YEAR = re.compile(r"\b(19[7-9]\d|20[0-4]\d)\b")


# --------------------------------------------------------------------------- #
# shared helpers
# --------------------------------------------------------------------------- #
def _results(payload):
    if isinstance(payload, dict):
        r = payload.get("results")
        if isinstance(r, list):
            return r
        return [payload]
    if isinstance(payload, list):
        return payload
    return [{"description": str(payload or "")}]


def _blob(results) -> str:
    parts = []
    for r in results:
        if isinstance(r, dict):
            parts += [str(r.get(k, "")) for k in ("title", "description", "value", "url")]
            rd = r.get("raw_data")
            if isinstance(rd, dict):
                parts += [str(v) for v in rd.values()]
    return " ".join(parts)


def _parse_dt(value):
    s = str(value or "").strip().replace("Z", "+00:00")
    if not s:
        return None, False
    has_time = ":" in s
    for cut in (None, 19, 10):
        try:
            dt = _dt.datetime.fromisoformat(s if cut is None else s[:cut])
            # Normalize to naive UTC so aware and naive stamps sort together.
            if dt.tzinfo is not None:
                dt = dt.astimezone(_dt.timezone.utc).replace(tzinfo=None)
            return dt, has_time
        except Exception:
            continue
    return None, False


def _timestamps(results):
    """(datetime, has_time_of_day) for each dated result."""
    out = []
    for r in results:
        if not isinstance(r, dict):
            continue
        rd = r.get("raw_data") or {}
        for k in _TS_KEYS:
            v = r.get(k) or (rd.get(k) if isinstance(rd, dict) else None)
            if v:
                dt, has_time = _parse_dt(v)
                if dt:
                    out.append((dt, has_time))
                    break
    return out


def _places(results):
    """Reuse the keyless landmark catalog to detect known places in the text."""
    try:
        from core.geo.place_extractor import PlaceExtractor
        found = PlaceExtractor().extract_from_text(_blob(results))
        return [p for p in found if p.get("status") == "found"]
    except Exception:
        return []


def _country_hits(blob: str):
    low = blob.lower()
    counts: Counter = Counter()
    for c in _COUNTRIES:
        if re.search(rf"\b{re.escape(c)}\b", low):
            counts[c] += low.count(c)
    for city, (country, _) in _CITY_COUNTRY.items():
        if re.search(rf"\b{re.escape(city)}\b", low):
            counts[country] += low.count(city)
    return counts


# --------------------------------------------------------------------------- #
# models
# --------------------------------------------------------------------------- #
class LocationMentions(BaseAnalyzer):
    id = "location_mentions"
    task = "geo"
    name_en = "Location Mentions"
    name_ar = "الأماكن المذكورة"
    category = "geo"

    def analyze(self, payload) -> dict:
        results = _results(payload)
        places = _places(results)
        coords = [{"lat": float(a), "lon": float(b)} for a, b in _COORD.findall(_blob(results))]
        if not places and not coords:
            return self._result("No locations detected", "No known place or coordinate in the results.",
                                {"places": [], "coordinates": []}, status="not_found")
        names = ", ".join(sorted({p["title"] for p in places})[:8])
        return self._result(
            f"{len(places)} place(s), {len(coords)} coordinate(s) detected",
            f"Places: {names}" if names else f"{len(coords)} coordinate pair(s).",
            {"places": [{"name": p["title"], "lat": p.get("latitude"), "lon": p.get("longitude"),
                         "country": p.get("country", "")} for p in places][:30],
             "coordinates": coords[:30]},
        )


class GeoCoordinates(BaseAnalyzer):
    id = "geo_coordinates"
    task = "geo"
    name_en = "Coordinates from Results"
    name_ar = "استخراج الإحداثيات من النتائج"
    category = "geo"

    def analyze(self, payload) -> dict:
        coords = []
        for a, b in _COORD.findall(_blob(_results(payload))):
            lat, lon = float(a), float(b)
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                coords.append({"lat": lat, "lon": lon,
                               "maps": f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=14/{lat}/{lon}"})
        if not coords:
            return self._result("No coordinates found", "No lat/long pairs in the results.",
                                {"coordinates": []}, status="not_found")
        return self._result(
            f"{len(coords)} coordinate pair(s) extracted",
            "; ".join(f"{c['lat']},{c['lon']}" for c in coords[:6]),
            {"coordinates": coords[:50]},
        )


class CountryAffiliation(BaseAnalyzer):
    id = "country_affiliation"
    task = "geo"
    name_en = "Country Affiliation"
    name_ar = "الانتماء الجغرافي للدول"
    category = "geo"

    def analyze(self, payload) -> dict:
        results = _results(payload)
        counts = _country_hits(_blob(results))
        for p in _places(results):
            if p.get("country"):
                counts[p["country"].lower()] += 1
        if not counts:
            return self._result("No country affiliation detected", "No country/city references found.",
                                {"countries": []}, status="not_found")
        ranked = counts.most_common(10)
        return self._result(
            f"Most-referenced: {ranked[0][0].title()} ({ranked[0][1]}×) of {len(counts)} country(ies)",
            ", ".join(f"{c.title()} ({n})" for c, n in ranked[:6]),
            {"countries": [{"country": c, "mentions": n} for c, n in ranked]},
        )


class GeoClusters(BaseAnalyzer):
    id = "geo_clusters"
    task = "geo"
    name_en = "Geographic Clusters"
    name_ar = "العناقيد الجغرافية"
    category = "geo"

    def analyze(self, payload) -> dict:
        results = _results(payload)
        by_country: dict[str, list] = defaultdict(list)
        for p in _places(results):
            by_country[(p.get("country") or "unknown").title()].append(p["title"])
        counts = _country_hits(_blob(results))
        for c, n in counts.items():
            by_country.setdefault(c.title(), [])
        clusters = sorted(({"region": c, "places": sorted(set(pl)), "weight": len(pl) + counts.get(c.lower(), 0)}
                           for c, pl in by_country.items()),
                          key=lambda x: x["weight"], reverse=True)
        clusters = [c for c in clusters if c["weight"] > 0]
        if not clusters:
            return self._result("No geographic clusters", "Not enough location signal to cluster.",
                                {"clusters": []}, status="not_found")
        base = clusters[0]["region"]
        return self._result(
            f"Likely base: {base} ({len(clusters)} region cluster(s))",
            "; ".join(f"{c['region']} (w{c['weight']})" for c in clusters[:5]),
            {"clusters": clusters[:15], "likely_base": base},
        )


class TimezoneInference(BaseAnalyzer):
    id = "timezone_inference"
    task = "temporal"
    name_en = "Timezone Inference"
    name_ar = "استنتاج المنطقة الزمنية"
    category = "geo"

    def analyze(self, payload) -> dict:
        ts = [dt for dt, has_time in _timestamps(_results(payload)) if has_time]
        if len(ts) < 4:
            return self._result("Not enough timed activity", "Need >=4 timestamps with a time-of-day.",
                                {"samples": len(ts)}, status="unknown")
        hours = Counter(t.astimezone(_dt.timezone.utc).hour for t in ts)
        # the 6-hour window with the least activity ~ the subject's sleep (local ~00:00-06:00)
        def window_sum(start):
            return sum(hours.get((start + i) % 24, 0) for i in range(6))
        quiet_start = min(range(24), key=window_sum)
        # centre of the sleep window maps to ~03:00 local -> derive UTC offset
        quiet_centre = (quiet_start + 3) % 24
        offset = (3 - quiet_centre) % 24
        if offset > 12:
            offset -= 24
        active = sorted(h for h in range(24) if hours.get(h, 0) >= max(hours.values()) * 0.4)
        confidence = min(100, len(ts) * 6 + (max(hours.values()) - min(window_sum(quiet_start) / 6, 1)) * 3)
        sign = "+" if offset >= 0 else "-"
        return self._result(
            f"Inferred timezone ~UTC{sign}{abs(offset)} (from {len(ts)} timed events)",
            f"Quietest window starts {quiet_start:02d}:00 UTC (likely local night); "
            f"peak activity hours UTC: {', '.join(f'{h:02d}' for h in active[:8])}.",
            {"utc_offset": offset, "quiet_window_utc": [quiet_start, (quiet_start + 6) % 24],
             "by_hour_utc": dict(sorted(hours.items())), "samples": len(ts),
             "confidence": int(confidence)},
        )


class TravelTimeline(BaseAnalyzer):
    id = "travel_timeline"
    task = "geo"
    name_en = "Travel Timeline"
    name_ar = "الخط الزمني للتنقّل"
    category = "geo"

    def analyze(self, payload) -> dict:
        results = _results(payload)
        events = []
        for r in results:
            if not isinstance(r, dict):
                continue
            text = " ".join(str(r.get(k, "")) for k in ("title", "description", "value"))
            place = ""
            low = text.lower()
            for city in _CITY_COUNTRY:
                if re.search(rf"\b{re.escape(city)}\b", low):
                    place = city.title()
                    break
            if not place:
                continue
            rd = r.get("raw_data") or {}
            when = ""
            for k in _TS_KEYS:
                v = r.get(k) or (rd.get(k) if isinstance(rd, dict) else None)
                if v:
                    when = str(v)[:10]
                    break
            if not when:
                m = _YEAR.search(text)
                when = m.group(0) if m else ""
            if when:
                events.append({"when": when, "place": place})
        events.sort(key=lambda e: e["when"])
        if len(events) < 2:
            return self._result("No travel pattern", "Need >=2 dated place mentions.",
                                {"timeline": events}, status="not_found")
        path = " -> ".join(f"{e['place']}({e['when'][:7]})" for e in events[:8])
        return self._result(
            f"{len(events)} dated location(s): {events[0]['place']} -> {events[-1]['place']}",
            path,
            {"timeline": events[:40]},
        )


class TemporalFootprint(BaseAnalyzer):
    id = "temporal_footprint"
    task = "temporal"
    name_en = "Temporal Footprint"
    name_ar = "البصمة الزمنية"
    category = "geo"

    def analyze(self, payload) -> dict:
        ts = [dt for dt, _ in _timestamps(_results(payload))]
        if not ts:
            return self._result("No dated activity", "No timestamps found in the results.",
                                {"events": 0}, status="unknown")
        ts.sort()
        span_days = max(1, (ts[-1] - ts[0]).days)
        by_weekday = Counter(t.strftime("%A") for t in ts)
        by_year = Counter(t.year for t in ts)
        peak_day = by_weekday.most_common(1)[0][0]
        return self._result(
            f"{len(ts)} dated event(s) over ~{span_days}d ({ts[0].date()} → {ts[-1].date()})",
            f"Most active weekday: {peak_day}; busiest year: {by_year.most_common(1)[0][0]}.",
            {"events": len(ts), "span_days": span_days, "by_weekday": dict(by_weekday),
             "by_year": {str(k): v for k, v in sorted(by_year.items())},
             "first": ts[0].isoformat(), "last": ts[-1].isoformat()},
        )


class GeoSummary(BaseAnalyzer):
    id = "geo_summary"
    task = "geo"
    name_en = "Geo-Temporal Summary"
    name_ar = "ملخّص جغرافي زمني"
    category = "geo"

    def analyze(self, payload) -> dict:
        results = _results(payload)
        places = _places(results)
        countries = _country_hits(_blob(results))
        coords = _COORD.findall(_blob(results))
        ts = _timestamps(results)
        top_country = countries.most_common(1)[0][0].title() if countries else "n/a"
        if not (places or countries or coords or ts):
            return self._result("No geo-temporal signal", "No location or time data in the results.",
                                {}, status="not_found")
        return self._result(
            f"Geo-temporal: {len(places)} place(s), {len(countries)} country(ies) "
            f"(top {top_country}), {len(coords)} coordinate(s), {len(ts)} dated event(s)",
            f"Likely focus: {top_country}." if countries else "Coordinates/time only.",
            {"places": len(places), "countries": dict(countries.most_common(8)),
             "coordinates": len(coords), "dated_events": len(ts)},
        )


ANALYZERS = [
    LocationMentions,
    GeoCoordinates,
    CountryAffiliation,
    GeoClusters,
    TimezoneInference,
    TravelTimeline,
    TemporalFootprint,
    GeoSummary,
]
