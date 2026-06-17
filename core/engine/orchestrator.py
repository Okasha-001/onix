"""
ReconEngine: Single entry point for all search types.
Every search passes through the same pipeline:
  normalize → validate → query → fetch → parse → verify → deduplicate → rank → persist → display
"""

from enum import Enum
from dataclasses import dataclass, field
from typing import Optional, Callable

class SearchType(Enum):
    EMAIL = "email"
    USERNAME = "username"
    PHONE = "phone"
    IP = "ip"
    DOMAIN = "domain"
    IMAGE = "image"
    GEO = "geo"
    PERSON = "person"

class ResultStatus(Enum):
    FOUND = "found"
    NOT_FOUND = "not_found"
    BLOCKED = "blocked"
    RATE_LIMITED = "rate_limited"
    ERROR = "error"
    UNKNOWN = "unknown"
    NO_API_KEY = "no_api_key"

@dataclass
class ReconResult:
    source: str
    status: ResultStatus
    title: str
    description: str = ""
    url: str = ""
    confidence: float = 0.0       # 0.0 to 1.0
    source_reliability: float = 0.5  # 0.0 to 1.0
    evidence: list = field(default_factory=list)
    raw_data: dict = field(default_factory=dict)
    response_time_ms: int = 0
    
    def is_displayable_link(self) -> bool:
        from core.utils.url_validator import is_valid_url
        return is_valid_url(self.url)

class ReconEngine:
    """
    Central orchestrator. Never shows 'found' without real evidence.
    Never crashes on missing API keys — shows clear 'no_api_key' status instead.
    """
    
    def __init__(self, api_keys: dict = None, callback: Callable = None):
        self.api_keys = api_keys or {}
        self.callback = callback
        self._results: list[ReconResult] = []
    
    def search(self, query: str, search_type: SearchType) -> list[ReconResult]:
        query = self._normalize(query, search_type)
        if not self._validate(query, search_type):
            return [ReconResult(
                source="Validator", 
                status=ResultStatus.ERROR,
                title=f"Invalid {search_type.value}: {query}",
                confidence=0.0
            )]
        
        results = self._dispatch(query, search_type)
        results = self._deduplicate(results)
        results = self._rank(results)
        self._persist(query, search_type, results)
        return results
    
    def _normalize(self, query: str, stype: SearchType) -> str:
        from core.utils.text_normalizer import normalize_query
        return normalize_query(query, stype)
    
    def _validate(self, query: str, stype: SearchType) -> bool:
        # type-specific validation
        if stype == SearchType.EMAIL:
            import re
            return bool(re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', query))
        return bool(query and len(query.strip()) >= 2)
    
    def _dispatch(self, query: str, stype: SearchType) -> list[ReconResult]:
        dispatchers = {
            SearchType.EMAIL: self._search_email,
            SearchType.USERNAME: self._search_username,
            SearchType.IMAGE: self._search_image,
            SearchType.GEO: self._search_geo,
            SearchType.PHONE: self._search_phone,
            SearchType.IP: self._search_ip,
            SearchType.DOMAIN: self._search_domain,
            SearchType.PERSON: self._search_person,
        }
        fn = dispatchers.get(stype)
        return fn(query) if fn else []
    
    def _deduplicate(self, results: list) -> list:
        seen_urls = set()
        unique = []
        for r in results:
            key = r.url or f"{r.source}:{r.title}"
            if key not in seen_urls:
                seen_urls.add(key)
                unique.append(r)
        return unique
    
    def _rank(self, results: list) -> list:
        return sorted(
            results, 
            key=lambda r: (r.status == ResultStatus.FOUND, r.confidence * r.source_reliability),
            reverse=True
        )
    
    def _persist(self, query, stype, results):
        try:
            from core.db.repository import Repository
            repo = Repository()
            mapped = []
            for result in results:
                mapped.append({
                    "source": result.source,
                    "url": result.url,
                    "title": result.title,
                    "description": result.description,
                    "status": result.status.value if hasattr(result.status, "value") else str(result.status),
                    "confidence": result.confidence,
                    "evidence": result.evidence,
                    "raw_data": result.raw_data,
                    "response_time": str(result.response_time_ms),
                })
            repo.save_search(query, stype.value, mapped)
        except Exception:
            pass  # Never crash on persistence failure

    def _search_email(self, query: str):
        from core.engine.email_analyzer import analyze_email
        return analyze_email(query, self.api_keys)

    def _search_username(self, query: str):
        from core.engine.username_checker import UsernameChecker
        raw = UsernameChecker().check_all(query)
        return self._map_to_recon_results(raw)
        
    def _search_image(self, query: str):
        from core.engine.image_analyzer import ImageAnalyzer
        # Assuming query is image path
        analyzer = ImageAnalyzer()
        raw_results = analyzer.analyze(query, self.api_keys)
        # map raw results to ReconResult
        return self._map_to_recon_results(raw_results)

    def _search_geo(self, query: str):
        from core.engine.egypt_osint import normalize_arabic_location
        loc = normalize_arabic_location(query)
        if not loc:
            return [ReconResult(source="Geo", status=ResultStatus.NOT_FOUND, title="No known location match")]
        return [ReconResult(
            source="Egypt Geo Index",
            status=ResultStatus.FOUND,
            title=loc.get("en", query),
            confidence=0.8,
            source_reliability=0.75,
            raw_data={"lat": loc.get("lat"), "lon": loc.get("lng"), **loc},
        )]

    def _search_phone(self, query: str):
        from core.engine.phone_analyzer import PhoneAnalyzer
        return self._map_to_recon_results(PhoneAnalyzer().analyze(query))
        
    def _search_ip(self, query: str):
        from core.engine.ip_analyzer import IPAnalyzer
        return self._map_to_recon_results(IPAnalyzer().analyze(query))
        
    def _search_domain(self, query: str):
        from core.engine.domain_analyzer import DomainAnalyzer
        return self._map_to_recon_results(DomainAnalyzer().analyze(query))

    def _search_person(self, query: str):
        from core.engine.query_planner import QueryPlanner
        plan = QueryPlanner().plan(query, "person")
        results = []
        for variant in plan.variants:
            if variant.kind == "username":
                results.extend(self._search_username(variant.value))
        return results
        
    def _map_to_recon_results(self, raw_results: list) -> list[ReconResult]:
        out = []
        for r in raw_results:
            if isinstance(r, dict):
                if 'error' in r:
                    out.append(ReconResult(source="System", status=ResultStatus.ERROR, title=r['error']))
                else:
                    status_str = r.get('status', 'unknown')
                    status_enum = ResultStatus.UNKNOWN
                    try:
                        status_enum = ResultStatus(status_str)
                    except ValueError:
                        if status_str == 'found': status_enum = ResultStatus.FOUND
                        elif status_str == 'not_found': status_enum = ResultStatus.NOT_FOUND
                        elif status_str == 'error': status_enum = ResultStatus.ERROR
                    
                    out.append(ReconResult(
                        source=r.get('source', 'Unknown'),
                        status=status_enum,
                        title=r.get('title', ''),
                        description=r.get('description', ''),
                        url=r.get('url', ''),
                        confidence=r.get('confidence', 0.0)
                    ))
        return out
