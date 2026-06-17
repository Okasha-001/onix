"""
ONIX — Search Orchestrator (layered, headless)
==============================================

The single, UI-independent "brain" of a search. It makes the architecture's
layers explicit and composable, so the same logic powers the desktop worker,
pipelines, tests and any future CLI — instead of the logic living tangled
inside the Qt thread.

Layers
------
  1. COLLECTION   — run the right engine for the type + free keyless sources +
                    authorized local datasets.
  2. PROCESSING   — clean, normalize and de-duplicate.
  3. SCORING      — per-result confidence with cross-source corroboration.
  4. CORRELATION  — pivot the found identifiers (bounded depth) and emit an
                    auto intelligence summary.

``run_on(raw, ...)`` runs layers 2-4 over already-collected results (pure, no
I/O — ideal for tests). ``run(...)`` does collection first. ``collect`` can be
injected for offline testing.
"""
from __future__ import annotations

import logging
from typing import Callable

logger = logging.getLogger(__name__)

LAYERS = ("collection", "processing", "scoring", "correlation")


class SearchOrchestrator:
    def __init__(self, api_keys: dict | None = None, collector: Callable | None = None):
        self.api_keys = api_keys or {}
        self._collector = collector  # optional injection: (search_type, query) -> list[dict]

    # ------------------------------------------------------------------ #
    # Full run (collection + layers 2-4)
    # ------------------------------------------------------------------ #
    def run(self, search_type: str, query: str, *, max_depth: int = 1) -> dict:
        query = (query or "").strip()
        if not query:
            return {"results": [], "summary": [], "layer_counts": {}}

        raw = self._collect(search_type, query)
        outcome = self.run_on(raw, query, search_type)

        # Layer 4 (depth): pivot found identifiers outward, bounded.
        if max_depth >= 1:
            outcome = self._pivot(outcome, query, search_type, max_depth)
        return outcome

    def run_on(self, raw: list[dict], query: str, search_type: str) -> dict:
        """Layers 2-4 over already-collected results (no I/O)."""
        processed = self._process(raw)                       # Layer 2
        scored = self._score(processed, query, search_type)  # Layer 3
        summary = self._correlate(scored, query, search_type)   # Layer 4 (digest)
        graph = self._graph(scored, query, search_type)         # Layer 4 (link analysis)
        return {
            "results": scored,
            "summary": summary,
            "graph": graph,
            "layer_counts": {
                "collection": len(raw),
                "processing": len(processed),
                "scoring": len(scored),
                "correlation": len(summary),
                "graph_entities": graph.get("stats", {}).get("entities", 0),
            },
        }

    # ------------------------------------------------------------------ #
    # Layer 1 — collection
    # ------------------------------------------------------------------ #
    def _collect(self, search_type: str, query: str) -> list[dict]:
        if self._collector:
            try:
                return list(self._collector(search_type, query) or [])
            except Exception as exc:
                logger.warning("injected_collector_failed error=%s", exc)
                return []
        out: list[dict] = []
        out += self._run_primary_engine(search_type, query)
        out += self._run_free_sources(search_type, query)
        out += self._run_local_datasets(search_type, query)
        return out

    def _run_primary_engine(self, search_type: str, query: str) -> list[dict]:
        try:
            return list(self._engine_dispatch(search_type, query) or [])
        except Exception as exc:
            logger.warning("primary_engine_failed type=%s error=%s", search_type, exc)
            return []

    def _engine_dispatch(self, search_type: str, query: str) -> list[dict]:
        ak = self.api_keys
        if search_type == "email":
            from core.engine.email_enricher import EmailEnricher
            return EmailEnricher().analyze(query, api_keys=ak)
        if search_type == "username":
            from core.engine.username_checker import UsernameChecker
            return UsernameChecker(timeout=8, max_concurrent=15).check_all(query)
        if search_type == "person":
            from core.engine.person_search import PersonSearchEngine
            return PersonSearchEngine(api_keys=ak).search(query)
        if search_type == "domain":
            from core.engine.domain_engine import DomainEngine
            return DomainEngine(api_keys=ak).analyze(query)
        if search_type == "keyword":
            from core.engine.keyword_engine import KeywordEngine
            return KeywordEngine(api_keys=ak).search(query)
        if search_type == "ip":
            from core.engine.ip_engine import IPEngine
            return IPEngine(api_keys=ak).analyze(query)
        if search_type == "phone":
            from core.engine.phone_engine import PhoneEngine
            return PhoneEngine(api_keys=ak).analyze(query)
        if search_type == "hash":
            from core.engine.hash_analyzer import HashAnalyzer
            return HashAnalyzer().analyze(query, api_keys=ak)
        if search_type == "crypto":
            from core.engine.crypto_analyzer import CryptoAnalyzer
            return CryptoAnalyzer().analyze(query, api_keys=ak)
        if search_type == "breach":
            from core.engine.breach_checker import BreachChecker
            id_type = "email" if "@" in query else "username"
            return BreachChecker().check(query, id_type=id_type, api_keys=ak)
        if search_type == "url":
            from core.engine.web_scraper import WebScraper
            return WebScraper().scrape_url(query)
        return []

    def _run_free_sources(self, search_type: str, query: str) -> list[dict]:
        try:
            from core.collectors.free_source_aggregator import FreeSourceAggregator
            return FreeSourceAggregator().collect(search_type, query)
        except Exception as exc:
            logger.debug("free_sources_failed error=%s", exc)
            return []

    def _run_local_datasets(self, search_type: str, query: str) -> list[dict]:
        try:
            from core.engine.local_dataset_engine import LocalDatasetEngine
            return LocalDatasetEngine().search_all(query, search_type=search_type)
        except Exception as exc:
            logger.debug("local_datasets_failed error=%s", exc)
            return []

    # ------------------------------------------------------------------ #
    # Layer 2 — processing
    # ------------------------------------------------------------------ #
    @staticmethod
    def _process(raw: list[dict]) -> list[dict]:
        try:
            from core.engine.data_cleaner import DataCleaner
            return DataCleaner().clean_results([r for r in raw if isinstance(r, dict)])
        except Exception:
            return [r for r in raw if isinstance(r, dict)]

    # ------------------------------------------------------------------ #
    # Layer 3 — scoring (one scorer => corroboration accumulates)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _score(results: list[dict], query: str, search_type: str) -> list[dict]:
        try:
            from core.ai.confidence_scorer import ConfidenceScorer
            scorer = ConfidenceScorer()
            return [scorer.score_result(r, query, search_type) for r in results]
        except Exception:
            return results

    # ------------------------------------------------------------------ #
    # Layer 4 — correlation / summary + bounded pivot
    # ------------------------------------------------------------------ #
    @staticmethod
    def _correlate(results: list[dict], query: str | None = None,
                   search_type: str | None = None) -> list[dict]:
        try:
            from core.intelligence.findings_summarizer import summarize_findings
            return summarize_findings(results, query, search_type)
        except Exception:
            return []

    @staticmethod
    def _graph(results: list[dict], query: str | None = None,
               search_type: str | None = None) -> dict:
        """Layer 4 link analysis — typed entity graph over the result set."""
        try:
            from core.intelligence.entity_graph import build_entity_graph
            return build_entity_graph(query, search_type, results)
        except Exception:
            return {}

    def _pivot(self, outcome: dict, query: str, search_type: str, max_depth: int) -> dict:
        try:
            from core.engine.pivot_engine import PivotEngine
        except Exception:
            return outcome
        engine = PivotEngine(query, max_depth=max_depth)
        jobs = []
        for r in outcome["results"]:
            jobs += engine.harvest(r, 0)
        for job in jobs:
            praw = self._collect(job.search_type, job.query)
            for r in self.run_on(praw, job.query, job.search_type)["results"]:
                if isinstance(r, dict):
                    r.setdefault("category", "pivot_lead")
                    r["pivot_from"] = f"{job.origin_type}={job.origin_value}"
                    r["pivot_depth"] = job.depth
                    outcome["results"].append(r)
        # Re-summarize + rebuild the link graph over the expanded result set.
        outcome["summary"] = self._correlate(outcome["results"], query, search_type)
        outcome["graph"] = self._graph(outcome["results"], query, search_type)
        outcome["layer_counts"]["scoring"] = len(outcome["results"])
        outcome["layer_counts"]["graph_entities"] = outcome["graph"].get("stats", {}).get("entities", 0)
        return outcome
