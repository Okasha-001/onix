################################################################################
# FILE: ui/workers/search_worker.py  (FIXED VERSION)
################################################################################
"""
ONIX — Search Worker (Background Thread) — FIXED & UPGRADED
"""

import asyncio
import logging
import re
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout

from PyQt6.QtCore import QObject, QThread, pyqtSignal, pyqtSlot
from core.security.proxy_manager import ProxyManager
from core.config.runtime_settings import normalize_search_filters
from core.engine.master_execution_runtime import MasterExecutionRuntime
from core.engine.pivot_engine import PivotEngine
from ui.workers.search_handlers import SearchHandlerRegistry

logger = logging.getLogger(__name__)


class SearchRunnable(QObject):
    result_found = pyqtSignal(dict)
    progress = pyqtSignal(int, int)
    finished = pyqtSignal()
    error = pyqtSignal(str)

    def __init__(self, search_type: str, query: str, filters: dict = None):
        super().__init__()
        self._search_type = search_type
        self._query = query.strip()
        self._filters = normalize_search_filters(filters)
        self._api_keys = self._filters.get("api_keys", {})
        self._timeout = int(self._filters.get("timeout", 15))
        self._source_counts: dict[str, int] = {}
        self._case_id = int(self._filters.get("case_id") or 1)
        self._cancel_event = threading.Event()  # Commandment 7 — Cancellation
        self._master_runtime = MasterExecutionRuntime(
            query=self._query,
            case_id=self._case_id,
        )
        self.proxy_manager = ProxyManager(
            use_tor=bool(self._filters.get("use_tor", False)),
            proxies=self._filters.get("proxies", []),
        )
        self._handlers = SearchHandlerRegistry(self)

        # Pivoting — follow new identifiers found in results outward to a
        # bounded depth. On by default; tunable via filters.
        self._pivot_enabled = bool(self._filters.get("pivot", True))
        self._pivot_queue: list = []
        self._current_depth = 0
        self._pivot_engine = PivotEngine(
            origin_query=self._query,
            max_depth=int(self._filters.get("pivot_depth", 2) or 2),
            max_pivots=int(self._filters.get("pivot_max", 12) or 12),
        )

        # One scorer for the whole search so cross-source corroboration
        # accumulates across results.
        from core.ai.confidence_scorer import ConfidenceScorer
        self._scorer = ConfidenceScorer()

        # Persistent cross-search entity reputation (offline, flushed at end).
        try:
            from core.intelligence.entity_reputation import EntityReputation
            self._reputation = EntityReputation()
        except Exception:
            self._reputation = None

        # Bounded buffer of found results for the end-of-search auto summary.
        self._found_buffer: list[dict] = []

    def cancel(self):
        """Signal this runnable to stop at the next safe checkpoint."""
        self._cancel_event.set()
        logger.info("search_runnable_cancel_requested query=%s type=%s", self._query, self._search_type)

    @pyqtSlot()
    def run(self):
        import traceback
        logger.info(
            "search_runnable_started query=%s type=%s",
            self._query,
            self._search_type,
        )
        try:
            if self._cancel_event.is_set():
                return

            self._emit_social_candidates()

            handler = lambda: self._handlers.dispatch(self._search_type)

            if self._cancel_event.is_set():
                logger.info("search_runnable_cancelled_before_local_datasets query=%s", self._query)
                return

            if self._search_type not in ("local", "leak"):
                self._search_authorized_local_datasets()

            if self._cancel_event.is_set():
                logger.info("search_runnable_cancelled_before_handler query=%s", self._query)
                return

            handler()

            if self._cancel_event.is_set():
                return

            # Free, keyless collectors (CT logs, DNS, Wayback, Reddit, Mastodon,
            # GitHub, HackerTarget, ...). Best-effort; pivots can chase findings.
            self._run_free_sources()

            if self._cancel_event.is_set():
                return

            # External OSINT tool integrations (Maigret / Ignorant / phone / snscrape).
            # Optional + free: only installed tools run; the rest are skipped.
            try:
                from core.integrations.registry import run_integrations
                run_integrations(self._search_type, self._query, emit=self._emit_result)
            except Exception as e:
                logger.warning("integrations_skipped query=%s error=%s", self._query, e)

            if self._cancel_event.is_set():
                return

            # Pivot phase — chase identifiers surfaced by the primary results.
            self._run_pivots()

        except Exception as e:
            self.error.emit(f"{str(e)}\n{traceback.format_exc()}")
        finally:
            if self._reputation is not None:
                try:
                    self._reputation.flush()
                except Exception:
                    pass
            try:
                from core.intelligence.findings_summarizer import summarize_findings
                for digest in summarize_findings(self._found_buffer, self._query, self._search_type):
                    self.result_found.emit(digest)
            except Exception as e:
                logger.debug("auto_summary_skipped error=%s", e)
            self._emit_master_summary()
            self.finished.emit()
            logger.info("search_runnable_finished query=%s type=%s", self._query, self._search_type)

    def _emit_progress(self, result, current, total):
        if current and total:
            self.progress.emit(int(current), int(total))

    def _emit_result(self, result: dict):
        if not isinstance(result, dict):
            return
        result = self._master_runtime.process_live_result(result)
        try:
            from core.engine.result_verifier import ResultVerifier

            result = ResultVerifier().process_result(result)
            result = self._scorer.score_result(result, self._query, self._search_type)
        except Exception:
            pass

        # Harvest pivot leads from confirmed data — even if the result itself
        # is later filtered out by the confidence gate, a real identifier in it
        # is still worth chasing.
        if (
            self._pivot_enabled
            and result.get("status") == "found"
            and result.get("category") != "execution_summary"
        ):
            try:
                self._pivot_queue.extend(self._pivot_engine.harvest(result, self._current_depth))
            except Exception as e:
                logger.debug("pivot_harvest_skipped error=%s", e)

        # Cross-search reputation: record this sighting and annotate the result.
        if self._reputation is not None and result.get("status") == "found" \
                and result.get("category") != "execution_summary":
            try:
                value = str(result.get("value") or self._query)
                etype = str(result.get("type") or self._search_type)
                self._reputation.observe(
                    value, etype,
                    source=result.get("source", "Unknown"),
                    verified=result.get("verification") in (
                        "verified", "local_authorized", "platform_verified", "identity_resolution"
                    ),
                    persist=False,
                )
                self._reputation.annotate(result, value, etype)
            except Exception as e:
                logger.debug("reputation_skipped error=%s", e)

        if (
            result.get("status") == "found"
            and result.get("category") not in ("execution_summary", "auto_summary")
            and len(self._found_buffer) < 1000
        ):
            self._found_buffer.append(result)

        if self._should_emit_result(result):
            self.result_found.emit(result)

    def _should_emit_result(self, result: dict) -> bool:
        if result.get("category") == "execution_summary":
            return bool(self._filters.get("show_execution_summary", False))
        source = result.get("source", "Unknown")
        max_results = int(self._filters.get("max_results", 50) or 50)
        self._source_counts[source] = self._source_counts.get(source, 0) + 1
        if self._source_counts[source] > max_results:
            return False

        pattern = (self._filters.get("pattern") or "").strip()
        if pattern:
            haystack = " ".join(str(result.get(k, "")) for k in ("source", "title", "description", "url"))
            try:
                if not re.search(pattern, haystack, re.IGNORECASE):
                    return False
            except re.error:
                result["filter_warning"] = f"Invalid regex ignored: {pattern}"

        if result.get("status") == "candidate" or result.get("verification") in {
            "candidate_review",
            "discovery_search",
        }:
            return True

        if result.get("status") == "found":
            thresholds = {"low": 0, "medium": 35, "high": 70}
            threshold = thresholds.get(str(self._filters.get("confidence", "medium")).lower(), 35)
            confidence = float(result.get("confidence") or 0)
            if confidence < threshold:
                return False

        return True

    def _emit_master_summary(self):
        try:
            summary = self._master_runtime.finalize()
        except Exception as e:
            summary = {"error": str(e)}
        self.result_found.emit(
            {
                "source": "Master Execution Runtime",
                "status": "found",
                "verification": "pipeline_summary",
                "category": "execution_summary",
                "title": "Master execution summary",
                "description": (
                    f"Clusters: {summary.get('clusters', 0)} | "
                    f"Resolved: {summary.get('resolved_clusters', 0)} | "
                    f"Evidence: {summary.get('evidence_items', 0)} | "
                    f"Cross-case hits: {summary.get('cross_case_hits', 0)}"
                ),
                "confidence": 90,
                "raw_data": summary,
            }
        )

    def _emit_social_candidates(self):
        if self._search_type not in ("username", "person", "keyword"):
            return
        try:
            from core.engine.candidate_builder import SocialCandidateBuilder

            for result in SocialCandidateBuilder.build(self._query):
                self._emit_result(result)
        except Exception as e:
            logger.warning("candidate_builder_skipped error=%s", e)

        try:
            from core.engine.platform_discovery import PlatformDiscoveryEngine

            discovery = PlatformDiscoveryEngine(
                proxy_manager=self.proxy_manager,
                timeout=min(self._timeout, 8),
            )

            def _discovery_progress(current: int, total: int):
                self.progress.emit(current, total)

            with ThreadPoolExecutor(max_workers=1) as ex:
                future = ex.submit(
                    discovery.discover_with_callback,
                    self._query,
                    self._emit_result,
                    None,
                    int(self._filters.get("discovery_limit", 6) or 6),
                    _discovery_progress,
                )
                try:
                    future.result(timeout=25)
                except FuturesTimeout:
                    logger.warning("platform_discovery_timeout query=%s timeout_s=25", self._query)
        except Exception as e:
            logger.warning("platform_discovery_skipped error=%s", e)

    def _search_authorized_local_datasets(self):
        try:
            from core.engine.local_dataset_engine import LocalDatasetEngine

            self._emit_progress("Local Datasets", 1, 10)
            for result in LocalDatasetEngine().search_all(self._query, search_type=self._search_type):
                self._emit_result(result)
        except Exception as e:
            logger.error("local_datasets_error query=%s error=%s", self._query, e)

    def _run_free_sources(self):
        """Activate the free keyless collectors for this search type."""
        try:
            from core.collectors.free_source_aggregator import FreeSourceAggregator

            for result in FreeSourceAggregator().collect(self._search_type, self._query):
                if self._cancel_event.is_set():
                    return
                self._emit_result(result)
        except Exception as e:
            logger.warning("free_sources_skipped query=%s error=%s", self._query, e)

    def _run_pivots(self):
        """Process the pivot queue (BFS), chasing identifiers outward.

        The queue grows as deeper results surface more identifiers; the
        PivotEngine caps total jobs, so this terminates. Cancellation-aware.
        """
        if not self._pivot_enabled:
            return
        processed = 0
        while self._pivot_queue and not self._cancel_event.is_set():
            job = self._pivot_queue.pop(0)
            self._current_depth = job.depth
            logger.info(
                "pivot_search type=%s query=%s depth=%s origin=%s",
                job.search_type, job.query, job.depth, job.origin_type,
            )
            self._run_pivot_search(job)
            processed += 1
            if processed >= self._pivot_engine.max_pivots:
                break
        self._current_depth = 0

    def _run_pivot_search(self, job):
        """Run a single pivot search and emit its results tagged with origin."""
        note = (
            f"Pivoted from {job.origin_type} '{job.origin_value}' discovered "
            f"in the investigation (depth {job.depth}) — lead, verify before concluding."
        )

        def _tag_emit(res, current=0, total=0):
            if not isinstance(res, dict):
                return
            res["pivot_from"] = f"{job.origin_type}={job.origin_value}"
            res["pivot_depth"] = job.depth
            res.setdefault("category", "pivot_lead")
            existing = res.get("description")
            res["description"] = f"{existing} — {note}" if existing else note
            self._emit_result(res)

        st = job.search_type
        try:
            if st == "email":
                from core.engine.email_enricher import EmailEnricher
                for r in EmailEnricher().analyze(job.query, api_keys=self._api_keys):
                    _tag_emit(r)
            elif st == "phone":
                from core.engine.phone_engine import PhoneEngine
                for r in PhoneEngine(api_keys=self._api_keys).analyze(job.query):
                    _tag_emit(r)
            elif st == "domain":
                from core.engine.domain_engine import DomainEngine
                for r in DomainEngine(api_keys=self._api_keys).analyze(job.query):
                    _tag_emit(r)
            elif st == "ip":
                from core.engine.ip_engine import IPEngine
                for r in IPEngine(api_keys=self._api_keys).analyze(job.query):
                    _tag_emit(r)
            elif st == "username":
                from core.engine.username_checker import UsernameChecker
                checker = UsernameChecker(
                    use_tor=bool(self._filters.get("use_tor", False)),
                    timeout=min(self._timeout, 8),
                    max_concurrent=int(self._filters.get("max_concurrent", 20) or 20),
                    proxies=self._filters.get("proxies", []),
                )
                checker.check_all(
                    job.query,
                    callback=lambda res, current=0, total=0: (
                        _tag_emit(res)
                        if isinstance(res, dict) and res.get("status") == "found"
                        else None
                    ),
                )
        except Exception as e:
            logger.warning(
                "pivot_search_failed type=%s query=%s error=%s", st, job.query, e
            )

    def _check_username_candidates(self, username_part: str, searched_email: str):
        try:
            from core.engine.username_checker import UsernameChecker

            checker = UsernameChecker(
                use_tor=bool(self._filters.get("use_tor", False)),
                timeout=self._timeout,
                max_concurrent=int(self._filters.get("max_concurrent", 20) or 20),
                proxies=self._filters.get("proxies", []),
            )

            def _cb(res, current=0, total=0):
                if res and res.get("status") == "found":
                    original_source = res.get("source", "")
                    res["source"] = f"Candidate Profile: {original_source}"
                    res["status"] = "unknown"
                    res["title"] = f"Candidate profile exists: {username_part} on {original_source}"
                    res["description"] = (
                        "The public username appears to exist, but no public evidence links it "
                        "to the searched email. Review manually before drawing any conclusion."
                    )
                    res["category"] = "candidate_profile"
                    res["verification"] = "candidate_only"
                    res.setdefault("raw_data", {})
                    res["raw_data"].update(
                        {
                            "candidate_username": username_part,
                            "searched_email": searched_email,
                            "relationship": "username derived from email local-part; unconfirmed",
                        }
                    )
                    self._emit_result(res)
                self._emit_progress(res, current, total)

            checker.check_all(username_part, callback=_cb)
        except Exception as e:
            logger.warning("username_candidates_skipped error=%s", e)

    def _run_breach_check(self, identifier: str, id_type: str) -> list:
        try:
            from core.engine.breach_checker import BreachChecker

            results = BreachChecker().check(identifier, id_type=id_type, api_keys=self._api_keys, callback=self._emit_progress)
            for r in results:
                self._emit_result(r)
            return results
        except Exception as e:
            result = {
                "source": "Breach Check",
                "url": "",
                "status": "error",
                "title": "Breach check error",
                "error": str(e),
                "response_time": "error",
            }
            self._emit_result(result)
            return [result]


class SearchWorker(QObject):
    result_found = pyqtSignal(dict)
    progress = pyqtSignal(int, int)
    finished = pyqtSignal()
    error = pyqtSignal(str)

    def __init__(self, search_type: str, query: str, parent=None, filters: dict = None):
        super().__init__(parent)
        self._search_type = search_type
        self._query = query
        self._filters = filters
        self._thread = None
        self._runnable = None

    def start(self):
        if self._thread and self._thread.isRunning():
            return

        self._thread = QThread()
        self._runnable = SearchRunnable(self._search_type, self._query, self._filters)
        self._runnable.moveToThread(self._thread)

        self._thread.started.connect(self._runnable.run)
        self._runnable.result_found.connect(self.result_found)
        self._runnable.progress.connect(self.progress)
        self._runnable.error.connect(self.error)
        self._runnable.finished.connect(self.finished)

        self._runnable.finished.connect(self._thread.quit)
        self._runnable.finished.connect(self._runnable.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)

        self._thread.start()

    def stop(self):
        if self._runnable:
            self._runnable.cancel()  # Commandment 7 — signal cooperative cancellation
        if self._thread and self._thread.isRunning():
            self._thread.requestInterruption()
            self._thread.quit()
            self._thread.wait(3000)
