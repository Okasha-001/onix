"""
Egypt-focused OSINT sources.
All sources are: public, legal, and verified accessible.
Activated automatically when:
- Query contains Arabic text
- Location context suggests Egypt
- User has "Egypt Focus" toggle ON (default)
"""

EGYPT_NEWS_SOURCES = [
    {"name": "اليوم السابع", "url": "https://www.youm7.com/Section/Search/22/{query}", "lang": "ar"},
    {"name": "مصراوي", "url": "https://www.masrawy.com/search?q={query}", "lang": "ar"},
    {"name": "المصري اليوم", "url": "https://www.almasryalyoum.com/search?q={query}", "lang": "ar"},
    {"name": "أخبار اليوم", "url": "https://akhbarelyom.com/search/{query}", "lang": "ar"},
    {"name": "الوطن", "url": "https://www.elwatannews.com/search/{query}", "lang": "ar"},
    {"name": "بوابة الأهرام", "url": "https://gate.ahram.org.eg/Search/1/{query}.aspx", "lang": "ar"},
    {"name": "دوت مصر", "url": "https://www.dotmsr.com/search?q={query}", "lang": "ar"},
]

EGYPT_OPEN_DATA_SOURCES = [
    {
        "name": "بوابة البيانات الحكومية المصرية",
        "url": "https://data.gov.eg",
        "type": "government_open_data",
        "description": "Official Egyptian government open data portal"
    },
    {
        "name": "OpenSanctions - Egypt",
        "url": "https://www.opensanctions.org/datasets/eg_sanctions/",
        "type": "sanctions_pep",
        "description": "Egyptian sanctions and politically exposed persons"
    },
    {
        "name": "Geonames Egypt",
        "url": "http://api.geonames.org/searchJSON?country=EG&q={query}&maxRows=20&username=demo",
        "type": "geo_places",
        "description": "Egyptian place names database"
    }
]

EGYPT_SOCIAL_SEARCH_URLS = {
    # These construct search URLs — user opens them in browser
    "Facebook People Search": "https://www.facebook.com/search/people/?q={query}",
    "LinkedIn Egypt": "https://www.linkedin.com/search/results/people/?keywords={query}&geoUrn=%5B%22106155005%22%5D",
    "Twitter Arabic Egypt": "https://x.com/search?q={query}+lang%3Aar&f=user",
    "YouTube Arabic": "https://www.youtube.com/results?search_query={query}&gl=EG&hl=ar",
    "TikTok": "https://www.tiktok.com/search?q={query}",
}

def detect_egypt_context(query: str) -> bool:
    """Detect if query is Egypt-related."""
    egypt_keywords = [
        "مصر", "egypt", "cairo", "القاهرة", "alexandria", "الإسكندرية",
        "giza", "الجيزة", "01", "+20",  # Egyptian phone prefixes
        ".eg",  # Egyptian domain
        "مصر", "القاهرة", "الجيزة", "الإسكندرية", "اسكندرية",
    ]
    query_lower = query.lower()
    return any(kw in query_lower for kw in egypt_keywords)

def normalize_arabic_location(location: str) -> dict:
    """Normalize Arabic location name to canonical form with coordinates."""
    from core.engine.geo_analyzer import EGYPT_GOVERNORATES
    
    # Direct match
    if location in EGYPT_GOVERNORATES:
        return EGYPT_GOVERNORATES[location]
    
    # Search by English name
    for ar_name, data in EGYPT_GOVERNORATES.items():
        if location.lower() == data["en"].lower():
            return {**data, "arabic": ar_name}
    
    # Fuzzy match for common variants
    aliases = {
        "كايرو": "القاهرة",
        "اسكندرية": "الإسكندرية",
        "gizeh": "الجيزة",
        "luxor": "الأقصر",
        "الأقصر": "الأقصر",
    }
    if location in aliases:
        return EGYPT_GOVERNORATES.get(aliases[location], {})
    
    return {}
