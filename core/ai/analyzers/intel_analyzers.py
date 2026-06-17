"""Intelligence models: geospatial clustering, timeline patterns, correlation."""
from __future__ import annotations

import math
import re
from collections import Counter
from datetime import datetime, timezone

from core.ai.analyzers import BaseAnalyzer


def _haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def _coords(payload) -> list[tuple[float, float]]:
    items = payload.get("points") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return []
    out = []
    for it in items:
        if isinstance(it, (list, tuple)) and len(it) >= 2:
            lat, lon = it[0], it[1]
        elif isinstance(it, dict):
            lat = it.get("lat") or it.get("latitude")
            lon = it.get("lon") or it.get("lng") or it.get("longitude")
        else:
            continue
        try:
            out.append((float(lat), float(lon)))
        except (TypeError, ValueError):
            continue
    return out


class GeoClusterAnalyzer(BaseAnalyzer):
    id = "geo_cluster"
    task = "geo"
    name_en = "Geo Hotspot Clusterer"
    name_ar = "تجميع البؤر الجغرافية"
    category = "geo"

    def analyze(self, payload) -> dict:
        radius = float(payload.get("radius_km", 1.0)) if isinstance(payload, dict) else 1.0
        pts = _coords(payload)
        if not pts:
            return self._result("No coordinates", "Provide a list of lat/lon points.",
                                status="unknown")
        clusters: list[list[tuple[float, float]]] = []
        for p in pts:
            placed = False
            for c in clusters:
                if _haversine_km(p, c[0]) <= radius:
                    c.append(p)
                    placed = True
                    break
            if not placed:
                clusters.append([p])
        summary = []
        for c in sorted(clusters, key=len, reverse=True):
            clat = round(sum(x[0] for x in c) / len(c), 6)
            clon = round(sum(x[1] for x in c) / len(c), 6)
            summary.append({"centroid": [clat, clon], "count": len(c)})
        top = summary[0]
        return self._result(
            f"{len(clusters)} hotspot(s); top at {top['centroid']} ({top['count']} pts)",
            f"{len(pts)} points clustered within {radius} km",
            {"clusters": summary, "point_count": len(pts), "radius_km": radius},
        )


class TimelinePatternAnalyzer(BaseAnalyzer):
    id = "timeline_pattern"
    task = "temporal"
    name_en = "Timeline Pattern Analyzer"
    name_ar = "تحليل النمط الزمني"

    def analyze(self, payload) -> dict:
        raw = payload.get("timestamps") if isinstance(payload, dict) else payload
        if not isinstance(raw, list):
            return self._result("No timestamps", "Provide a list of timestamps.", status="unknown")
        times = sorted(t for t in (self._parse(self._coerce(x)) for x in raw) if t)
        if len(times) < 2:
            return self._result("Not enough timestamps", "Need at least two.",
                                {"count": len(times)}, status="unknown")
        gaps = [(times[i + 1] - times[i]).total_seconds() for i in range(len(times) - 1)]
        longest_gap_days = round(max(gaps) / 86400, 2)
        span_days = round((times[-1] - times[0]).total_seconds() / 86400, 2)
        by_day = Counter(t.date().isoformat() for t in times)
        mean = sum(by_day.values()) / len(by_day)
        bursts = [d for d, n in by_day.items() if n >= max(3, mean * 2)]
        return self._result(
            f"Active {span_days}d | longest dormancy {longest_gap_days}d | {len(bursts)} burst day(s)",
            f"First: {times[0].date()} | Last: {times[-1].date()} | {len(times)} events",
            {"span_days": span_days, "longest_gap_days": longest_gap_days,
             "first": times[0].isoformat(), "last": times[-1].isoformat(),
             "burst_days": bursts, "events": len(times)},
        )

    @staticmethod
    def _parse(value):
        if value is None or value == "":
            return None
        try:
            if isinstance(value, (int, float)):
                return datetime.fromtimestamp(float(value), tz=timezone.utc)
            return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except Exception:
            return None

    @staticmethod
    def _coerce(value):
        """Pull a date-like value out of a dict so lists of result/event dicts
        (the shape that actually flows through ONIX) work, not just raw lists."""
        if isinstance(value, dict):
            for key in ("timestamp", "date", "created_at", "published_at",
                        "created", "datetime", "time"):
                if value.get(key):
                    return value[key]
            return None
        return value


class CorrelationLinker(BaseAnalyzer):
    id = "correlation_linker"
    task = "relationships"
    name_en = "Correlation Linker"
    name_ar = "رابط الارتباطات"

    _EMAIL = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
    _HANDLE = re.compile(r"@([A-Za-z0-9_]{3,30})")

    def analyze(self, payload) -> dict:
        results = payload.get("results") if isinstance(payload, dict) else payload
        if not isinstance(results, list) or not results:
            return self._result("No results to correlate", "Provide a list of result dicts.",
                                status="unknown")
        # identifier -> set of distinct sources asserting it
        index: dict[str, set[str]] = {}
        for r in results:
            if not isinstance(r, dict):
                continue
            source = str(r.get("source", "Unknown"))
            text = " ".join(str(r.get(k, "")) for k in ("title", "description", "value", "url"))
            ids = set(m.lower() for m in self._EMAIL.findall(text))
            ids |= set(f"@{h.lower()}" for h in self._HANDLE.findall(text))
            for ident in ids:
                index.setdefault(ident, set()).add(source)
        shared = {k: sorted(v) for k, v in index.items() if len(v) >= 2}
        ranked = sorted(shared.items(), key=lambda kv: len(kv[1]), reverse=True)
        links = [{"identifier": k, "sources": v, "source_count": len(v)} for k, v in ranked[:20]]
        return self._result(
            f"{len(links)} identifier(s) shared across multiple sources",
            "Top: " + (", ".join(l["identifier"] for l in links[:5]) or "none"),
            {"links": links, "total_identifiers": len(index)},
            status="found" if links else "not_found",
        )


ANALYZERS = [
    GeoClusterAnalyzer,
    TimelinePatternAnalyzer,
    CorrelationLinker,
]
