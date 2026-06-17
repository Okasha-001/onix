"""
ONIX — Geocoder
Convert location strings to coordinates
"""


class Geocoder:
    def __init__(self):
        self._cache = {}

    def geocode(self, location: str) -> dict | None:
        if location in self._cache:
            return self._cache[location]
        try:
            import geocoder
            g = geocoder.osm(location)
            if g.ok:
                result = {"lat": g.lat, "lng": g.lng, "address": g.address}
                self._cache[location] = result
                return result
        except Exception:
            pass
        return None

    def batch_geocode(self, locations: list[str]) -> list[dict]:
        results = []
        for loc in locations:
            r = self.geocode(loc)
            if r:
                r["name"] = loc
                results.append(r)
        return results
