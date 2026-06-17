"""
ONIX — Deep Search Worker (Background Thread)

Drives the Profile page "Launch Deep Investigation Search". Unlike the single
identifier Search page, this takes a full structured target dossier and fans the
real OSINT engines out across every identifier it contains:

  * names (EN/AR) -> PersonSearchEngine (Google/DDG/social/username gen + Arabic
    transliteration variants)
  * emails / phones / usernames / domains -> SearchEngine (which also runs the
    local authorized datasets for every query)
  * social handles -> resolved to usernames and checked across platforms
  * a reference image -> ImageAnalyzer (metadata, pHash, OCR, reverse/face search)

Results stream out live via ``result_found`` so the dossier fills as the search
runs. Cancellation is cooperative (Commandment 7) so the Stop button is real.
"""

import logging
import re
import threading

from PyQt6.QtCore import QObject, QThread, pyqtSignal, pyqtSlot

from core.config.runtime_settings import normalize_search_filters

logger = logging.getLogger(__name__)


_HANDLE_PATH_NOISE = {"in", "people", "profile.php", "pub", "u"}


def _clean_handle(value: str) -> str:
    """Reduce a social URL or @handle down to a bare username.

    facebook.com/john.doe -> john.doe   (a dotted username is preserved)
    linkedin.com/in/someone -> someone
    https://t.me/user?x=1 -> user
    @nasa -> nasa
    """
    value = (value or "").strip()
    if not value:
        return ""
    value = re.sub(r"^https?://", "", value, flags=re.IGNORECASE)
    value = re.sub(r"^www\.", "", value, flags=re.IGNORECASE)
    if "/" in value:
        # Everything after the domain is the profile path.
        path = value.split("/", 1)[1]
        segments = [s for s in path.split("/") if s and s.lower() not in _HANDLE_PATH_NOISE]
        value = segments[-1] if segments else path
    value = value.split("?")[0].split("#")[0]
    return value.strip().strip("@/")


class DeepSearchRunnable(QObject):
    """Runs the multi-identifier deep search on a worker thread."""

    result_found = pyqtSignal(dict)
    progress = pyqtSignal(int, int)          # current task, total tasks
    status = pyqtSignal(str)                  # human readable console line
    finished = pyqtSignal()
    error = pyqtSignal(str)

    def __init__(self, profile: dict):
        super().__init__()
        self._profile = profile or {}
        self._filters = normalize_search_filters({})
        self._api_keys = self._filters.get("api_keys", {})
        self._cancel_event = threading.Event()
        self._seen: set[tuple] = set()

    def cancel(self):
        self._cancel_event.set()
        logger.info("deep_search_cancel_requested target=%s", self._profile.get("target"))

    # ─────────────────────────────────────────────────────────────
    # Task planning
    # ─────────────────────────────────────────────────────────────
    def _build_tasks(self) -> list[tuple]:
        """Return a list of (label, kind, query) tasks from the dossier."""
        p = self._profile
        tasks: list[tuple] = []
        seen_q: set[tuple] = set()

        def add(label: str, kind: str, query: str):
            query = (query or "").strip()
            if not query:
                return
            key = (kind, query.lower())
            if key in seen_q:
                return
            seen_q.add(key)
            tasks.append((label, kind, query))

        for name in (p.get("name_en"), p.get("name_ar")):
            add("Name", "person", name)
        for email in p.get("emails", []):
            add("Email", "email", email)
            add("Breach", "breach", email)
        for phone in p.get("phones", []):
            add("Phone", "phone", phone)
        for username in p.get("usernames", []):
            add("Username", "username", _clean_handle(username))
        for key in ("facebook", "instagram", "twitter", "tiktok", "telegram", "linkedin"):
            handle = _clean_handle(p.get(key, ""))
            if handle:
                add(f"Social ({key})", "username", handle)
        for domain in p.get("domains", []):
            add("Domain", "domain", domain)
        # Free-text identifiers fall back to local dataset + keyword search.
        for label, value in (
            ("National ID", p.get("national_id")),
            ("Employer", p.get("employer")),
            ("Education", p.get("education")),
            ("Vehicle", p.get("vehicle")),
        ):
            add(label, "keyword", value)
        for addr in p.get("addresses", []):
            add("Address", "keyword", addr)
        return tasks

    # ─────────────────────────────────────────────────────────────
    # Execution
    # ─────────────────────────────────────────────────────────────
    @pyqtSlot()
    def run(self):
        import traceback
        try:
            tasks = self._build_tasks()
            image_path = self._profile.get("reference_image")
            total = len(tasks) + (1 if image_path else 0)
            if total == 0:
                self.status.emit("No identifiers to search.")
                return

            self.status.emit(f"Deep search planned: {total} task(s) across real OSINT engines.")
            done = 0

            for label, kind, query in tasks:
                if self._cancel_event.is_set():
                    self.status.emit("Deep search cancelled.")
                    return
                self.status.emit(f"[{label}] searching '{query}' ({kind})…")
                for result in self._run_task(kind, query):
                    if self._cancel_event.is_set():
                        return
                    result.setdefault("deep_search_label", label)
                    if self._is_new(result):
                        self.result_found.emit(result)
                done += 1
                self.progress.emit(done, total)

            if image_path and not self._cancel_event.is_set():
                self.status.emit(f"[Image] analysing reference image…")
                for result in self._run_image(image_path):
                    if self._is_new(result):
                        self.result_found.emit(result)
                done += 1
                self.progress.emit(done, total)

        except Exception as e:
            self.error.emit(f"{e}\n{traceback.format_exc()}")
        finally:
            self.finished.emit()
            logger.info("deep_search_finished target=%s", self._profile.get("target"))

    def _run_task(self, kind: str, query: str) -> list[dict]:
        results: list[dict] = []
        try:
            if kind == "person":
                from core.engine.person_search import PersonSearchEngine
                results = PersonSearchEngine(api_keys=self._api_keys).search(query) or []
            else:
                from core.engine.search_engine import SearchEngine
                results = SearchEngine().search(
                    kind, query, api_keys=self._api_keys, filters=self._filters
                ) or []
        except Exception as e:
            logger.warning("deep_search_task_failed kind=%s query=%s error=%s", kind, query, e)
            results = [{
                "source": f"{kind.title()} Search", "status": "error",
                "title": f"Error searching {query}", "error": str(e),
            }]
        # Deepen names/emails/phones/usernames with the external OSINT tools.
        try:
            from core.integrations.registry import run_integrations
            results.extend(run_integrations(kind, query))
        except Exception as e:
            logger.warning("deep_search_integrations_skipped kind=%s error=%s", kind, e)
        return results

    def _run_image(self, image_path: str) -> list[dict]:
        results: list[dict] = []
        try:
            from core.engine.image_analyzer import ImageAnalyzer
            results = ImageAnalyzer().analyze(
                image_path, self._api_keys, enable_face_search=True
            ) or []
        except Exception as e:
            logger.warning("deep_search_image_failed path=%s error=%s", image_path, e)
            results = [{"source": "Image Analysis", "status": "error",
                        "title": "Image analysis error", "error": str(e)}]
        # EXIF/GPS via the integration layer (exifread).
        try:
            from core.integrations.registry import run_integrations
            results.extend(run_integrations("image", image_path))
        except Exception as e:
            logger.warning("deep_search_image_integrations_skipped error=%s", e)
        return results

    def _is_new(self, result: dict) -> bool:
        if not isinstance(result, dict):
            return False
        key = (result.get("source", ""), result.get("url", ""), result.get("title", ""))
        if key in self._seen:
            return False
        self._seen.add(key)
        return True


class DeepSearchWorker(QObject):
    """UI-facing wrapper that owns the worker thread (mirrors SearchWorker)."""

    result_found = pyqtSignal(dict)
    progress = pyqtSignal(int, int)
    status = pyqtSignal(str)
    finished = pyqtSignal()
    error = pyqtSignal(str)

    def __init__(self, profile: dict, parent=None):
        super().__init__(parent)
        self._profile = profile
        self._thread = None
        self._runnable = None

    def start(self):
        if self._thread and self._thread.isRunning():
            return
        self._thread = QThread()
        self._runnable = DeepSearchRunnable(self._profile)
        self._runnable.moveToThread(self._thread)

        self._thread.started.connect(self._runnable.run)
        self._runnable.result_found.connect(self.result_found)
        self._runnable.progress.connect(self.progress)
        self._runnable.status.connect(self.status)
        self._runnable.error.connect(self.error)
        self._runnable.finished.connect(self.finished)

        self._runnable.finished.connect(self._thread.quit)
        self._runnable.finished.connect(self._runnable.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)

        self._thread.start()

    def stop(self):
        if self._runnable:
            self._runnable.cancel()
        if self._thread and self._thread.isRunning():
            self._thread.requestInterruption()
            self._thread.quit()
            self._thread.wait(3000)
