"""
Search type handlers — modular dispatch for SearchRunnable (Phase 1).
"""
from __future__ import annotations

from ui.workers.search_handlers import email as email_handler


class SearchHandlerRegistry:
    def __init__(self, ctx):
        self.ctx = ctx

    def search_email(self):
        email_handler.run(self.ctx)

    def search_username(self):
        from core.engine.username_checker import UsernameChecker

        checker = UsernameChecker(
            use_tor=self.ctx._filters.get("use_tor", False),
            timeout=self.ctx._timeout,
            max_concurrent=int(self.ctx._filters.get("max_concurrent", 20) or 20),
            proxies=self.ctx._filters.get("proxies", []),
        )

        def _cb(res, current=0, total=0):
            self.ctx._emit_result(res)
            self.ctx._emit_progress(res, current, total)

        checker.check_all(self.ctx._query, callback=_cb)

        if self.ctx._filters.get("deep_scrape", False):
            try:
                from core.engine.profile_scraper import ProfileScraper

                for r in ProfileScraper().scrape(self.ctx._query, callback=self.ctx._emit_progress):
                    self.ctx._emit_result(r)
            except Exception:
                pass

    def search_person(self):
        from core.engine.person_search import PersonSearchEngine

        for r in PersonSearchEngine(api_keys=self.ctx._api_keys).search(
            self.ctx._query, callback=self.ctx._emit_progress
        ):
            self.ctx._emit_result(r)

    def search_domain(self):
        try:
            from core.engine.domain_engine import DomainEngine

            for r in DomainEngine(api_keys=self.ctx._api_keys).analyze(
                self.ctx._query, callback=self.ctx._emit_progress
            ):
                self.ctx._emit_result(r)
        except Exception as exc:
            self.ctx._emit_result({
                "source": "Domain Engine",
                "status": "error",
                "title": "Domain search error",
                "description": str(exc),
            })

    def search_keyword(self):
        try:
            from core.engine.keyword_engine import KeywordEngine

            for r in KeywordEngine(api_keys=self.ctx._api_keys).search(
                self.ctx._query, callback=self.ctx._emit_progress
            ):
                self.ctx._emit_result(r)
        except Exception as exc:
            self.ctx._emit_result({
                "source": "Keyword Engine",
                "status": "error",
                "title": "Keyword search error",
                "description": str(exc),
            })

    def search_ip(self):
        from core.engine.ip_engine import IPEngine

        for r in IPEngine(api_keys=self.ctx._api_keys).analyze(
            self.ctx._query, callback=self.ctx._emit_progress
        ):
            self.ctx._emit_result(r)

    def search_phone(self):
        from core.engine.phone_engine import PhoneEngine

        for r in PhoneEngine(api_keys=self.ctx._api_keys).analyze(
            self.ctx._query, callback=self.ctx._emit_progress
        ):
            self.ctx._emit_result(r)

    def search_hash(self):
        from core.engine.hash_analyzer import HashAnalyzer

        for r in HashAnalyzer().analyze(
            self.ctx._query, api_keys=self.ctx._api_keys, callback=self.ctx._emit_progress
        ):
            self.ctx._emit_result(r)

    def search_crypto(self):
        from core.engine.crypto_analyzer import CryptoAnalyzer

        for r in CryptoAnalyzer().analyze(
            self.ctx._query, api_keys=self.ctx._api_keys, callback=self.ctx._emit_progress
        ):
            self.ctx._emit_result(r)

    def search_breach(self):
        id_type = "email" if "@" in self.ctx._query else "username"
        self.ctx._run_breach_check(self.ctx._query, id_type)

    def search_local_data(self):
        from core.engine.local_dataset_engine import LocalDatasetEngine

        for r in LocalDatasetEngine().search_all(self.ctx._query, search_type=self.ctx._search_type):
            self.ctx._emit_result(r)

    def search_url(self):
        from core.engine.web_scraper import WebScraper

        self.ctx.progress.emit(1, 3)
        try:
            for r in WebScraper().scrape_url(self.ctx._query):
                self.ctx._emit_result(r)
        except Exception as exc:
            self.ctx._emit_result({
                "source": "URL Scraper",
                "status": "error",
                "title": "URL scrape failed",
                "description": str(exc),
            })

    def dispatch(self, search_type: str):
        if search_type in ("local", "leak"):
            self.search_local_data()
            return
        method = getattr(self, f"search_{search_type}", None)
        if method:
            method()
        else:
            self.search_username()
