"""
ONIX — Search Engine Orchestrator
Central dispatcher for all search types
"""
from core.engine.username_checker import UsernameChecker
from core.engine.web_scraper import WebScraper
from core.engine.domain_analyzer import DomainAnalyzer
from core.engine.data_cleaner import DataCleaner


class SearchEngine:
    def __init__(self):
        self._username_checker = UsernameChecker()
        self._web_scraper = WebScraper()
        self._domain_analyzer = DomainAnalyzer()
        self._cleaner = DataCleaner()

    def search(self, search_type: str, query: str, callback=None,
               api_keys: dict = None, filters: dict = None) -> list[dict]:
        api_keys = api_keys or {}
        filters = filters or {}

        if search_type == "username":
            checker = UsernameChecker(use_tor=bool(filters.get("use_tor", filters.get("use_proxy", False))))
            results = checker.check_all(query, callback)
        elif search_type == "domain":
            results = self._domain_analyzer.analyze(query)
        elif search_type == "url":
            results = [self._web_scraper.scrape(query)]
        elif search_type == "email":
            from core.engine.email_enricher import EmailEnricher
            results = EmailEnricher().analyze(query, api_keys=api_keys)
        elif search_type == "ip":
            from core.engine.ip_analyzer import IPAnalyzer
            results = IPAnalyzer().analyze(query, api_keys=api_keys)
        elif search_type == "phone":
            from core.engine.phone_analyzer import PhoneAnalyzer
            results = PhoneAnalyzer().analyze(query)
        elif search_type == "hash":
            from core.engine.hash_analyzer import HashAnalyzer
            results = HashAnalyzer().analyze(query, api_keys=api_keys)
        elif search_type == "crypto":
            from core.engine.crypto_analyzer import CryptoAnalyzer
            results = CryptoAnalyzer().analyze(query, api_keys=api_keys)
        elif search_type == "breach":
            from core.engine.breach_checker import BreachChecker
            id_type = "email" if "@" in query else "username"
            results = BreachChecker().check(query, id_type=id_type, api_keys=api_keys)
        elif search_type in ("local", "leak"):
            from core.engine.local_dataset_engine import LocalDatasetEngine
            results = LocalDatasetEngine().search_all(query, search_type=search_type)
        elif search_type == "keyword":
            results = [{"source": "Keyword", "url": "",
                        "status": "found", "title": f"Keyword: {query}"}]
        else:
            results = []

        if search_type not in ("local", "leak"):
            try:
                from core.engine.local_dataset_engine import LocalDatasetEngine
                local_results = LocalDatasetEngine().search_all(query, search_type=search_type)
                results = [*local_results, *results]
            except Exception:
                pass

        if search_type == "email":
            try:
                from core.engine.identity_resolution import IdentityResolutionEngine
                results.append(IdentityResolutionEngine().as_result(query, results))
            except Exception:
                pass

        return self._cleaner.clean_results(results)
