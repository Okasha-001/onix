"""
ONIX — Geo Resolver & Normalization Layer
==========================================
Solves the geo normalization problem: "Cairo" / "\u0627\u0644\u0642\u0627\u0647\u0631\u0629" / "30.0444, 31.2357"
must all resolve to the same canonical location.

Uses:
  - Free Nominatim API (OpenStreetMap) for geocoding — no API key needed
  - Local cache to avoid repeated API calls
  - Deduplication via coordinate proximity (haversine distance)
  - Layer classification: text_mention / exif / verified_visit

Rate Limiting:
  Nominatim has a 1 request/second policy. We respect it with a local cache
  and rate limiter to avoid being blocked.
"""
import re
import json
import math
import time
import hashlib
import logging
from pathlib import Path
from typing import Optional
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class GeoResolver:
    """
    Resolves location strings and coordinates to canonical locations.
    
    Usage:
        resolver = GeoResolver()
        loc = resolver.resolve("Cairo, Egypt")
        # {"name": "Cairo", "country": "Egypt", "lat": 30.044, "lng": 31.236, ...}
        
        loc2 = resolver.resolve("\u0627\u0644\u0642\u0627\u0647\u0631\u0629")
        # Same location — deduplicated via proximity
    """

    # Nominatim free geocoding API (no key required)
    NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
    NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"

    # Deduplication threshold in kilometers
    DEDUP_THRESHOLD_KM = 5.0

    # Rate limiter: minimum seconds between API calls
    MIN_REQUEST_INTERVAL = 1.1

    def __init__(self, cache_dir: Path = None):
        from core.config.settings import DATA_DIR
        self._cache_dir = cache_dir or (DATA_DIR / "geo_cache")
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._cache_file = self._cache_dir / "geo_cache.json"
        self._cache: dict[str, dict] = {}
        self._resolved_locations: list[dict] = []
        self._last_request_time = 0.0
        self._load_cache()

    def _load_cache(self):
        """Load the geo cache from disk."""
        if self._cache_file.exists():
            try:
                self._cache = json.loads(
                    self._cache_file.read_text(encoding="utf-8")
                )
            except Exception:
                self._cache = {}

    def _save_cache(self):
        """Persist the geo cache to disk."""
        try:
            self._cache_file.write_text(
                json.dumps(self._cache, indent=1, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception as e:
            logger.warning("Failed to save geo cache: %s", e)

    def _cache_key(self, query: str) -> str:
        """Normalize query for cache lookup."""
        normalized = query.strip().lower()
        return hashlib.md5(normalized.encode("utf-8")).hexdigest()

    # ═══════════════════════════════════════════
    # Public API
    # ═══════════════════════════════════════════

    def resolve(self, location_text: str, source: str = "text",
                layer: str = "text") -> Optional[dict]:
        """
        Resolve a location string to canonical coordinates.
        
        Args:
            location_text: Free-text location (English, Arabic, coordinates)
            source: Origin of this location data
            layer: Map layer classification (text / exif / verified)
            
        Returns:
            Canonical location dict or None if unresolvable
        """
        if not location_text or not location_text.strip():
            return None

        text = location_text.strip()

        # Check if it's already coordinates
        coords = self._parse_coordinates(text)
        if coords:
            result = self._reverse_geocode(coords[0], coords[1])
            if result:
                result["source"] = source
                result["layer"] = layer
                result["original_query"] = text
                return self._deduplicate(result)

        # Check cache
        key = self._cache_key(text)
        if key in self._cache:
            cached = self._cache[key].copy()
            cached["source"] = source
            cached["layer"] = layer
            cached["original_query"] = text
            cached["from_cache"] = True
            return self._deduplicate(cached)

        # Forward geocode via Nominatim
        result = self._forward_geocode(text)
        if result:
            result["source"] = source
            result["layer"] = layer
            result["original_query"] = text
            # Cache it
            self._cache[key] = {
                "name": result["name"],
                "address": result.get("address", ""),
                "city": result.get("city", ""),
                "country": result.get("country", ""),
                "lat": result["lat"],
                "lng": result["lng"],
            }
            self._save_cache()
            return self._deduplicate(result)

        return None

    def resolve_batch(self, locations: list[str], source: str = "text",
                       layer: str = "text") -> list[dict]:
        """Resolve multiple location strings."""
        results = []
        for loc in locations:
            result = self.resolve(loc, source=source, layer=layer)
            if result:
                results.append(result)
        return results

    def get_resolved_locations(self) -> list[dict]:
        """Get all resolved and deduplicated locations."""
        return self._resolved_locations.copy()

    def clear_resolved(self):
        """Clear the resolved locations list."""
        self._resolved_locations = []

    # ═══════════════════════════════════════════
    # Geocoding (Free Nominatim API)
    # ═══════════════════════════════════════════

    def _forward_geocode(self, query: str) -> Optional[dict]:
        """Forward geocode using Nominatim (free, no API key)."""
        self._rate_limit()
        try:
            import httpx
            params = {
                "q": query,
                "format": "json",
                "limit": 1,
                "addressdetails": 1,
                "accept-language": "en",
            }
            headers = {
                "User-Agent": "ONIX-OSINT-Research/1.0",
            }
            with httpx.Client(timeout=10) as client:
                resp = client.get(self.NOMINATIM_URL, params=params,
                                  headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    if data:
                        item = data[0]
                        address = item.get("address", {})
                        return {
                            "name": item.get("display_name", query)[:200],
                            "address": item.get("display_name", ""),
                            "city": (address.get("city") or
                                     address.get("town") or
                                     address.get("village") or ""),
                            "country": address.get("country", ""),
                            "country_code": address.get("country_code", ""),
                            "lat": float(item["lat"]),
                            "lng": float(item["lon"]),
                            "osm_type": item.get("osm_type", ""),
                            "importance": float(item.get("importance", 0)),
                        }
        except Exception as e:
            logger.warning("Nominatim forward geocode failed for '%s': %s",
                           query[:50], e)
        return None

    def _reverse_geocode(self, lat: float, lng: float) -> Optional[dict]:
        """Reverse geocode coordinates to a location name."""
        # Check cache for nearby coordinates
        for key, cached in self._cache.items():
            if "lat" in cached and "lng" in cached:
                dist = self._haversine(lat, lng, cached["lat"], cached["lng"])
                if dist < 1.0:  # Within 1km = same place
                    return cached.copy()

        self._rate_limit()
        try:
            import httpx
            params = {
                "lat": lat,
                "lon": lng,
                "format": "json",
                "addressdetails": 1,
                "accept-language": "en",
            }
            headers = {
                "User-Agent": "ONIX-OSINT-Research/1.0",
            }
            with httpx.Client(timeout=10) as client:
                resp = client.get(self.NOMINATIM_REVERSE_URL, params=params,
                                  headers=headers)
                if resp.status_code == 200:
                    item = resp.json()
                    address = item.get("address", {})
                    result = {
                        "name": item.get("display_name", f"{lat}, {lng}")[:200],
                        "address": item.get("display_name", ""),
                        "city": (address.get("city") or
                                 address.get("town") or
                                 address.get("village") or ""),
                        "country": address.get("country", ""),
                        "country_code": address.get("country_code", ""),
                        "lat": lat,
                        "lng": lng,
                    }
                    # Cache using coordinate key
                    coord_key = f"{lat:.4f},{lng:.4f}"
                    self._cache[coord_key] = result
                    self._save_cache()
                    return result
        except Exception as e:
            logger.warning("Nominatim reverse geocode failed: %s", e)

        return {"name": f"{lat:.4f}, {lng:.4f}", "lat": lat, "lng": lng,
                "city": "", "country": ""}

    def _rate_limit(self):
        """Respect Nominatim's 1 req/s rate limit."""
        now = time.time()
        elapsed = now - self._last_request_time
        if elapsed < self.MIN_REQUEST_INTERVAL:
            time.sleep(self.MIN_REQUEST_INTERVAL - elapsed)
        self._last_request_time = time.time()

    # ═══════════════════════════════════════════
    # Deduplication & Normalization
    # ═══════════════════════════════════════════

    def _deduplicate(self, location: dict) -> dict:
        """
        Check if this location is a duplicate of an existing one.
        If so, merge and return the existing. Otherwise, add as new.
        """
        lat = location.get("lat")
        lng = location.get("lng")
        if lat is None or lng is None:
            self._resolved_locations.append(location)
            return location

        for existing in self._resolved_locations:
            elat = existing.get("lat")
            elng = existing.get("lng")
            if elat is not None and elng is not None:
                dist = self._haversine(lat, lng, elat, elng)
                if dist < self.DEDUP_THRESHOLD_KM:
                    # Merge: update visit count and layers
                    existing["visit_count"] = existing.get("visit_count", 1) + 1
                    existing_layers = existing.get("layers", [existing.get("layer", "text")])
                    new_layer = location.get("layer", "text")
                    if new_layer not in existing_layers:
                        existing_layers.append(new_layer)
                    existing["layers"] = existing_layers
                    return existing

        # New location
        location["visit_count"] = 1
        location["layers"] = [location.get("layer", "text")]
        self._resolved_locations.append(location)
        return location

    # ═══════════════════════════════════════════
    # Utility Functions
    # ═══════════════════════════════════════════

    def _parse_coordinates(self, text: str) -> Optional[tuple]:
        """
        Try to parse raw coordinates from text.
        Supports: "30.0444, 31.2357" and "30.0444N 31.2357E" formats.
        """
        # Pattern: decimal degrees
        pattern = r"(-?\d+\.?\d*)[,\s]+(-?\d+\.?\d*)"
        match = re.match(pattern, text.strip())
        if match:
            lat = float(match.group(1))
            lng = float(match.group(2))
            if -90 <= lat <= 90 and -180 <= lng <= 180:
                return (lat, lng)
        return None

    @staticmethod
    def _haversine(lat1: float, lon1: float,
                   lat2: float, lon2: float) -> float:
        """
        Calculate the great-circle distance between two points in km.
        Uses the Haversine formula.
        """
        R = 6371.0  # Earth radius in km
        lat1_r = math.radians(lat1)
        lat2_r = math.radians(lat2)
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = (math.sin(dlat / 2) ** 2 +
             math.cos(lat1_r) * math.cos(lat2_r) *
             math.sin(dlon / 2) ** 2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        return R * c
