# core/engine/geo_analyzer.py

EGYPT_GOVERNORATES = {
    "القاهرة": {"en": "Cairo", "lat": 30.0444, "lng": 31.2357, "zoom": 11},
    "الجيزة": {"en": "Giza", "lat": 30.0131, "lng": 31.2089, "zoom": 11},
    "الإسكندرية": {"en": "Alexandria", "lat": 31.2001, "lng": 29.9187, "zoom": 11},
    "الدقهلية": {"en": "Dakahlia", "lat": 31.1656, "lng": 31.4913, "zoom": 10},
    "الشرقية": {"en": "Sharkia", "lat": 30.7412, "lng": 31.7190, "zoom": 10},
    "البحيرة": {"en": "Beheira", "lat": 30.8480, "lng": 30.3436, "zoom": 10},
    "القليوبية": {"en": "Qalyubia", "lat": 30.3292, "lng": 31.2168, "zoom": 10},
    "المنيا": {"en": "Minya", "lat": 28.1099, "lng": 30.7503, "zoom": 9},
    "أسيوط": {"en": "Asyut", "lat": 27.1809, "lng": 31.1837, "zoom": 9},
    "سوهاج": {"en": "Sohag", "lat": 26.5569, "lng": 31.6948, "zoom": 9},
    "قنا": {"en": "Qena", "lat": 26.1551, "lng": 32.7160, "zoom": 9},
    "أسوان": {"en": "Aswan", "lat": 24.0889, "lng": 32.8998, "zoom": 9},
    "البحر الأحمر": {"en": "Red Sea", "lat": 26.9769, "lng": 34.0734, "zoom": 8},
    "السويس": {"en": "Suez", "lat": 29.9668, "lng": 32.5498, "zoom": 10},
    "الإسماعيلية": {"en": "Ismailia", "lat": 30.5965, "lng": 32.2715, "zoom": 10},
    "بورسعيد": {"en": "Port Said", "lat": 31.2565, "lng": 32.2841, "zoom": 10},
    "الفيوم": {"en": "Fayoum", "lat": 29.3084, "lng": 30.8428, "zoom": 9},
    "كفر الشيخ": {"en": "Kafr el-Sheikh", "lat": 31.1107, "lng": 30.9388, "zoom": 10},
    "المنصورة": {"en": "Mansoura", "lat": 31.0364, "lng": 31.3807, "zoom": 11},
    "دمياط": {"en": "Damietta", "lat": 31.4165, "lng": 31.8133, "zoom": 10},
}

EGYPT_GOVERNORATES.update({
    "القاهرة": {"en": "Cairo", "lat": 30.0444, "lng": 31.2357, "zoom": 11},
    "الجيزة": {"en": "Giza", "lat": 30.0131, "lng": 31.2089, "zoom": 11},
    "الإسكندرية": {"en": "Alexandria", "lat": 31.2001, "lng": 29.9187, "zoom": 11},
    "الدقهلية": {"en": "Dakahlia", "lat": 31.1656, "lng": 31.4913, "zoom": 10},
    "الشرقية": {"en": "Sharkia", "lat": 30.7412, "lng": 31.7190, "zoom": 10},
    "البحيرة": {"en": "Beheira", "lat": 30.8480, "lng": 30.3436, "zoom": 10},
    "القليوبية": {"en": "Qalyubia", "lat": 30.3292, "lng": 31.2168, "zoom": 10},
    "المنيا": {"en": "Minya", "lat": 28.1099, "lng": 30.7503, "zoom": 9},
    "أسيوط": {"en": "Asyut", "lat": 27.1809, "lng": 31.1837, "zoom": 9},
    "سوهاج": {"en": "Sohag", "lat": 26.5569, "lng": 31.6948, "zoom": 9},
    "قنا": {"en": "Qena", "lat": 26.1551, "lng": 32.7160, "zoom": 9},
    "أسوان": {"en": "Aswan", "lat": 24.0889, "lng": 32.8998, "zoom": 9},
    "الأقصر": {"en": "Luxor", "lat": 25.6872, "lng": 32.6396, "zoom": 10},
    "الغردقة": {"en": "Hurghada", "lat": 27.2579, "lng": 33.8116, "zoom": 10},
})

def geocode_place(query: str, limit: int = 6) -> list[dict]:
    """Resolve a place name to coordinates via Nominatim (OpenStreetMap, free, no key).

    Returns a list of {name, lat, lon, type, kind} dicts. Used by the Map page so
    typing a place actually flies the map there.
    """
    query = (query or "").strip()
    if not query:
        return []
    # Fast path for Egyptian governorates (offline, instant).
    local = []
    q_low = query.lower()
    for ar, info in EGYPT_GOVERNORATES.items():
        if query == ar or q_low == info["en"].lower():
            local.append({"name": f"{info['en']} ({ar})", "lat": info["lat"],
                          "lon": info["lng"], "type": "governorate", "kind": "place"})
    if local:
        return local

    import httpx
    try:
        resp = httpx.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": query, "format": "json", "limit": limit, "addressdetails": 0},
            headers={"User-Agent": "ONIX-OSINT/2.0 (desktop)"},
            timeout=15,
        )
        if resp.status_code != 200:
            return []
        out = []
        for item in resp.json():
            out.append({
                "name": item.get("display_name", query)[:120],
                "lat": float(item["lat"]),
                "lon": float(item["lon"]),
                "type": item.get("type", "place"),
                "kind": "place",
            })
        return out
    except Exception:
        return []


def search_by_bbox(north: float, south: float, east: float, west: float,
                   query: str = "", category: str = "places") -> list:
    """
    Search for named entities within a geographic bounding box.
    Uses Overpass API (OpenStreetMap) — free, no key required.
    """
    import httpx
    from core.engine.orchestrator import ReconResult, ResultStatus
    results = []
    
    # Build Overpass QL query. Keep the categories public-place focused.
    bbox = f"{south},{west},{north},{east}"
    if category == "amenities":
        selector = '["amenity"]'
    else:
        selector = '["name"]'
    overpass_query = f"""
    [out:json][timeout:25];
    (
      node{selector}({bbox});
      way{selector}({bbox});
      relation{selector}({bbox});
    );
    out center tags 100;
    """
    
    try:
        response = httpx.post(
            "https://overpass-api.de/api/interpreter",
            data={"data": overpass_query},
            timeout=30
        )
        data = response.json()
        
        needle = (query or "").strip().lower()
        for element in data.get("elements", [])[:100]:  # limit to 100
            tags = element.get("tags", {})
            name = tags.get("name") or tags.get("name:ar") or tags.get("name:en", "")
            if not name:
                continue
            if needle and needle not in name.lower() and needle not in str(tags).lower():
                continue
            
            lat = element.get("lat") or (element.get("center", {}).get("lat"))
            lon = element.get("lon") or (element.get("center", {}).get("lon"))
            
            results.append(ReconResult(
                source="OpenStreetMap",
                status=ResultStatus.FOUND,
                title=name,
                description=f"Type: {tags.get('amenity') or tags.get('place') or element.get('type')}",
                url=f"https://www.openstreetmap.org/{element['type']}/{element['id']}",
                confidence=0.85,
                source_reliability=0.90,
                raw_data={"lat": lat, "lon": lon, "tags": tags}
            ))
    except httpx.TimeoutException:
        results.append(ReconResult(
            source="Overpass API",
            status=ResultStatus.ERROR,
            title="Search timed out — try a smaller area",
            confidence=0.0
        ))
    except Exception as e:
        results.append(ReconResult(
            source="Overpass API",
            status=ResultStatus.ERROR,
            title=f"Geo search error: {str(e)[:80]}",
            confidence=0.0
        ))
    
    return results
