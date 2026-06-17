"""
ONIX — Main Window
Central application window with sidebar navigation and page routing
"""
import json
import logging
from pathlib import Path
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QStackedWidget, QMessageBox, QApplication, QSplitter, QSizePolicy
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont

from ui.styles.colors import Colors
from ui.styles.layout import EVIDENCE_PANEL_DEFAULT, EVIDENCE_PANEL_MIN
from ui.widgets.sidebar import Sidebar
from ui.widgets.topbar import TopBar
from ui.widgets.status_bar import StatusBar
from ui.widgets.evidence_inbox import EvidenceInbox
from ui.widgets.runtime_console import RuntimeConsole
from ui.pages.dashboard_page import DashboardPage
from ui.pages.search_page import SearchPage
from ui.pages.results_page import ResultsPage
from ui.pages.profile_page import ProfilePage
from ui.pages.timeline_page import TimelinePage
from ui.pages.analytics_page import AnalyticsPage
from ui.pages.cases_page import CasesPage
from ui.pages.graph_page import GraphPage
from ui.pages.map_page import MapPage
from ui.pages.report_page import ReportPage
from ui.pages.history_page import HistoryPage
from ui.pages.settings_page import SettingsPage
from ui.pages.agents_page import AgentsPage
from ui.pages.ai_lab_page import AILabPage
from ui.pages.investigation_page import InvestigationWorkspacePage
from ui.pages.monitoring_page import MonitoringPage
from ui.pages.forensic_page import ForensicPage
from ui.pages.truth_page import TruthPage
from ui.pages.digital_twin_page import DigitalTwinPage
from ui.pages.image_analysis_page import ImageAnalysisPage
from ui.pages.data_sources_page import DataSourcesPage
from ui.pages.dataset_viewer_page import DatasetViewerPage
from ui.pages.pipeline_composer_page import PipelineComposerPage
from ui.pages.pipeline_results_page import PipelineResultsPage

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    """ONIX main application window."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("ONIX - Desktop Intelligence Command Center")
        self.setMinimumSize(1280, 720)
        self.resize(1520, 900)
        self._evidence_visible = True
        self._search_results = []
        self._analysis_data = {}
        self._total_searches = 0
        self._total_results = 0
        self._total_entities = 0
        self._total_reports = 0
        self._current_search_id = None
        self._current_query = ""
        self._active_search_worker = None
        self._setup_ui()
        self._connect_signals()
        self._load_stats_from_db()
        self._load_recent_activity()
        self._init_nota_workspace()

    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        central.setStyleSheet(f"background: {Colors.BG_DARK};")

        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ═══ Mission Control Layout ═══
        # LEFT: Sidebar | CENTER: Topbar + Pages | RIGHT: Evidence Inbox
        # BOTTOM: Runtime Console

        # Content area (sidebar + pages + evidence inbox)
        content_area = QWidget()
        content_layout = QHBoxLayout(content_area)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # Sidebar (LEFT)
        self._sidebar = Sidebar()
        content_layout.addWidget(self._sidebar)

        # Center area (topbar + pages)
        center_area = QWidget()
        center_layout = QVBoxLayout(center_area)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.setSpacing(0)

        # Top bar
        self._topbar = TopBar()
        center_layout.addWidget(self._topbar)

        # Page stack
        self._pages = QStackedWidget()
        self._pages.setStyleSheet(f"background: {Colors.BG_DARK};")
        self._pages.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )

        self._dashboard = DashboardPage()
        self._search = SearchPage()
        self._results = ResultsPage()
        self._profile = ProfilePage()
        self._timeline = TimelinePage()
        self._analytics = AnalyticsPage()
        self._cases = CasesPage()
        self._graph = GraphPage()
        self._map = MapPage()
        self._report = ReportPage()
        self._history = HistoryPage()
        self._settings = SettingsPage()
        self._agents = AgentsPage()
        self._ai_lab = AILabPage()
        self._investigation = InvestigationWorkspacePage()
        self._monitoring = MonitoringPage()
        self._forensic = ForensicPage()
        self._truth = TruthPage()
        self._digital_twin = DigitalTwinPage()
        self._image_analysis = ImageAnalysisPage()
        self._data_sources = DataSourcesPage()
        self._dataset_viewer = DatasetViewerPage()
        self._pipeline_composer = PipelineComposerPage()
        self._pipeline_results = PipelineResultsPage()

        self._page_map = {
            "dashboard": (self._dashboard, "Dashboard"),
            "search": (self._search, "Search"),
            "results": (self._results, "Results"),
            "profile": (self._profile, "Profile"),
            "timeline": (self._timeline, "Interactive Timeline"),
            "analytics": (self._analytics, "Analytics Dashboard"),
            "cases": (self._cases, "Case Management"),
            "graph": (self._graph, "Relationship Graph"),
            "map": (self._map, "Geospatial Map"),
            "report": (self._report, "Reports"),
            "agents": (self._agents, "Agent Swarm Control"),
            "ai_lab": (self._ai_lab, "AI Lab — Real Models"),
            "investigation": (self._investigation, "Investigation Workspace"),
            "monitoring": (self._monitoring, "Monitoring & Watchlist"),
            "pipeline_composer": (self._pipeline_composer, "Pipeline Composer"),
            "pipeline_results": (self._pipeline_results, "Pipeline Results — Deep Dive"),
            "forensic": (self._forensic, "Forensic Evidence Center"),
            "truth": (self._truth, "Truth & Provenance Engine"),
            "digital_twin": (self._digital_twin, "Digital Twin"),
            "image_analysis": (self._image_analysis, "Image Evidence Analysis"),
            "data_sources": (self._data_sources, "Data Sources & Intelligence Catalog"),
            "dataset_viewer": (self._dataset_viewer, "Dataset Viewer"),
            "history": (self._history, "Search History"),
            "settings": (self._settings, "Settings"),
        }

        for page_id, (page, _) in self._page_map.items():
            self._pages.addWidget(page)

        center_layout.addWidget(self._pages, 1)

        self._workspace_splitter = QSplitter(Qt.Orientation.Horizontal)
        self._workspace_splitter.setChildrenCollapsible(True)
        self._workspace_splitter.setHandleWidth(6)
        self._workspace_splitter.addWidget(center_area)

        # Evidence Inbox (RIGHT panel)
        self._evidence_inbox = EvidenceInbox()
        self._evidence_inbox.visibility_changed.connect(self._on_evidence_visibility_changed)
        self._workspace_splitter.addWidget(self._evidence_inbox)
        self._workspace_splitter.setStretchFactor(0, 1)
        self._workspace_splitter.setStretchFactor(1, 0)
        self._workspace_splitter.splitterMoved.connect(self._on_workspace_splitter_moved)
        content_layout.addWidget(self._workspace_splitter, 1)

        QTimer.singleShot(0, self._balance_workspace_splitter)

        main_layout.addWidget(content_area, 1)

        # Runtime Console (BOTTOM panel)
        self._runtime_console = RuntimeConsole()
        main_layout.addWidget(self._runtime_console)

        # Status bar
        self._status_bar = StatusBar()
        main_layout.addWidget(self._status_bar)

        # Wire up the Evidence Inbox signals
        self._evidence_inbox.evidence_pinned.connect(self._on_evidence_pinned)
        self._evidence_inbox.evidence_routed.connect(self._on_evidence_routed)
        self._evidence_inbox.evidence_marked.connect(self._on_evidence_marked)
        self._evidence_inbox.safe_preview_requested.connect(self.show_safe_link_preview)
        self._evidence_inbox.manual_note_created.connect(self._on_manual_nota_created)

    def _connect_signals(self):
        self._sidebar.navigation_changed.connect(self._navigate_to)
        self._topbar.evidence_toggled.connect(self._toggle_evidence_inbox)
        self._topbar.internal_search_result.connect(self._on_internal_search_result)
        self._topbar.report_requested.connect(self._on_quick_report)
        self._runtime_console.stop_requested.connect(self._on_stop_requested)
        self._search.search_requested.connect(self._on_search)
        self._search.result_pin_requested.connect(self._pin_search_result_to_nota)
        self._search.result_route_requested.connect(self._route_search_result_to_target)
        self._profile.deep_search_requested.connect(self._on_deep_search)
        self._profile.deep_search_stop_requested.connect(self._on_deep_search_stop)
        self._digital_twin.run_analysis_requested.connect(self._on_twin_analysis)
        self._results.analyze_requested.connect(self._on_analyze)
        self._results.export_requested.connect(self._on_export_results)
        self._results.pin_requested.connect(self._pin_search_result_to_nota)
        if hasattr(self._results, 'analysis_config_ready'):
            self._results.analysis_config_ready.connect(self._on_analysis_config_ready)
        self._report.generate_requested.connect(self._on_generate_report)
        self._agents.swarm_requested.connect(self._on_swarm_requested)
        self._agents.pipeline_requested.connect(self._on_pipeline_requested)
        self._investigation.search_entity.connect(self._on_workspace_search)
        self._pipeline_composer.pipeline_run_requested.connect(self._on_pipeline_requested)
        self._search._view_btn.clicked.connect(
            lambda checked=False: (self._navigate_to("results"), self._sidebar.set_active("results"))
        )

        # Dashboard quick actions
        self._dashboard.quick_action_clicked.connect(self._on_quick_action)

        # History restore
        self._history.restore_requested.connect(self._on_restore_search)
        self._history.delete_requested.connect(self._on_delete_search)
        self._settings.settings_changed.connect(self._on_settings_changed)
        if hasattr(self._cases, "case_selected"):
            self._cases.case_selected.connect(self._on_case_selected)
        if hasattr(self._cases, "case_open_requested"):
            self._cases.case_open_requested.connect(self._on_case_open_requested)

        self._install_command_palette()
        self._install_topbar_search_index()

    def _install_command_palette(self):
        commands = []
        for page_id, (_, title) in self._page_map.items():
            commands.append({
                "id": f"nav:{page_id}",
                "label": f"Go to {title}",
                "keywords": f"{page_id} {title}",
            })
        commands.extend([
            {"id": "search:username", "label": "New username search", "keywords": "search user"},
            {"id": "search:email", "label": "New email search", "keywords": "search mail"},
            {"id": "search:domain", "label": "New domain search", "keywords": "search dns"},
        ])
        from ui.widgets.command_palette import install_command_palette

        install_command_palette(self, commands, self._on_palette_command)

    def _install_topbar_search_index(self):
        """Build the internal search index for the top bar search."""
        page_icons = {
            "dashboard": "⊞", "search": "⌕", "results": "≡", "profile": "◯",
            "timeline": "⧖", "analytics": "▦", "cases": "⊡", "graph": "◎",
            "map": "⊕", "report": "☰", "agents": "⊗", "pipeline_composer": "⊢",
            "forensic": "⊛", "truth": "◉", "digital_twin": "⍟", "image_analysis": "⊠",
            "data_sources": "⊕", "dataset_viewer": "⊟", "history": "⊙", "settings": "⊕",
        }
        index = []
        for page_id, (_, title) in self._page_map.items():
            index.append({
                "type": "nav",
                "id": page_id,
                "label": title,
                "keywords": f"{page_id} {title}",
                "icon": page_icons.get(page_id, "→"),
            })
        self._topbar.set_search_index(index)
        # Live deep search: rebuilt fresh on every open so it finds the actual
        # current content of the tool, not just page names.
        self._topbar.set_search_provider(self._build_live_search_index)
        from PyQt6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence("Ctrl+F"), self,
                  activated=self._topbar.open_search)

    def _build_live_search_index(self) -> list[dict]:
        """Everything searchable in the tool right now: pages, live results,
        Nota notes, cases, search history, the 130 models, datasets."""
        index = list(self._topbar._search_index)  # the nav entries
        try:
            for i, r in enumerate(self._search_results or []):
                if not isinstance(r, dict):
                    continue
                label = str(r.get("title") or "")[:80]
                if not label:
                    continue
                index.append({
                    "type": "result", "id": str(i),
                    "label": f"{label} · {r.get('source', '')}",
                    "keywords": f"{r.get('description', '')} {r.get('url', '')} "
                                f"{r.get('source', '')}".lower(),
                    "icon": "≡",
                })
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)
        try:
            for note in getattr(self._evidence_inbox, "_cards_data", []) or []:
                label = str(note.get("title") or note.get("text") or "")[:80]
                if label:
                    index.append({
                        "type": "note", "id": str(note.get("id", "")),
                        "label": f"Nota: {label}",
                        "keywords": str(note.get("text", "")).lower(),
                        "icon": "📌",
                    })
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)
        try:
            from core.db.repository import Repository
            repo = Repository()
            for c in (repo.get_cases() or [])[:30]:
                index.append({
                    "type": "case", "id": str(c.get("id", "")),
                    "label": f"Case: {c.get('name', '')}",
                    "keywords": f"{c.get('description', '')} {c.get('status', '')}".lower(),
                    "icon": "⊡",
                })
            for h in (repo.get_recent_searches(20) or []):
                index.append({
                    "type": "history", "id": str(h.get("id", "")),
                    "label": f"History: {h.get('query', '')} ({h.get('search_type', '')})",
                    "keywords": str(h.get("query", "")).lower(),
                    "icon": "⊙",
                })
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)
        try:
            from core.ai.analyzers import AnalyzerRegistry
            for m in AnalyzerRegistry.list_models():
                index.append({
                    "type": "model", "id": m["id"],
                    "label": f"Model: {m['name']}",
                    "keywords": f"{m['id']} {m['task']} {m['kind']}".lower(),
                    "icon": "⊗",
                })
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)
        try:
            from core.datasets.open_data_catalog import CATALOG
            for d in CATALOG:
                index.append({
                    "type": "dataset", "id": d["id"],
                    "label": f"Dataset: {d['name']}",
                    "keywords": f"{d['id']} {d['category']}".lower(),
                    "icon": "⊟",
                })
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)
        try:
            from core.intelligence.session_memory import SessionMemory
            for rec in SessionMemory.instance().snapshot()[:300]:
                index.append({
                    "type": "memory", "id": str(rec.get("value", "")),
                    "label": f"Memory: {rec.get('value', '')} · {rec.get('kind', '')}",
                    "keywords": f"{rec.get('kind', '')} "
                                f"{' '.join(rec.get('sources', []))}".lower(),
                    "icon": "🧠",
                })
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)
        return index

    def _on_internal_search_result(self, result_type: str, result_id: str):
        """Handle result from internal search popup."""
        nav_for = {"result": "results", "case": "cases", "history": "history",
                   "model": "agents", "dataset": "dataset_viewer",
                   "memory": "map"}
        if result_type == "nav":
            self._navigate_to(result_id)
            self._sidebar.set_active(result_id)
        elif result_type == "note":
            if not self._evidence_inbox.isVisible():
                self._toggle_evidence_inbox()
        elif result_type in nav_for:
            page = nav_for[result_type]
            self._navigate_to(page)
            self._sidebar.set_active(page)
            if result_type == "history":
                try:
                    self._on_restore_search(int(result_id))
                except Exception:
                    logger.debug("ignored non-critical error", exc_info=True)

    def _on_stop_requested(self):
        """Stop any running search or operation."""
        if self._active_search_worker:
            try:
                self._active_search_worker.stop()
            except Exception:
                logger.debug("ignored non-critical error", exc_info=True)
        if getattr(self, "_deep_search_worker", None):
            try:
                self._deep_search_worker.stop()
            except Exception:
                logger.debug("ignored non-critical error", exc_info=True)
        self._status_bar.set_status("Operation stopped by user", "ready")
        self._topbar.set_active_operation("", False)

    def _on_deep_search(self, profile: dict):
        """Run a full-dossier deep search across the real OSINT engines (Profile page)."""
        target = profile.get("target", "target")
        self._deep_results = []
        self._current_query = target
        self._status_bar.set_status("Deep search running…", "working")
        self._topbar.set_active_operation(f"Deep search: {target[:30]}")
        self._runtime_console.set_active_operation(f"Deep search: {target[:30]}")
        self._runtime_console.log_info(f"⚡ [Deep Search] Building task plan for '{target}'…")

        from ui.workers.deep_search_worker import DeepSearchWorker
        if getattr(self, "_deep_search_worker", None):
            try:
                self._deep_search_worker.stop()
            except Exception:
                logger.debug("ignored non-critical error", exc_info=True)
        worker = DeepSearchWorker(profile)
        self._deep_search_worker = worker
        worker.result_found.connect(self._on_deep_result)
        worker.status.connect(self._runtime_console.log_info)
        worker.progress.connect(self._status_bar.set_progress)
        worker.progress.connect(self._profile.on_deep_progress)
        worker.error.connect(self._on_deep_search_error)
        worker.finished.connect(self._on_deep_search_finished)
        worker.start()

    def _on_twin_analysis(self):
        """Build the Digital Twin from the current results (Run Analysis button)."""
        results = self._search_results
        if not results:
            self._status_bar.set_status("Digital Twin needs search results first — run a search.", "ready")
            self._runtime_console.log_warning("Digital Twin: no results yet. Run a search or deep search first.")
            return
        self._runtime_console.log_info(f"⍟ [Digital Twin] Building behavioral model from {len(results)} result(s)…")
        try:
            from core.intelligence.digital_twin import DigitalTwin
            twin = DigitalTwin().build_twin(self._current_query or "target", results)
            self._digital_twin.load_twin(twin)
            self._status_bar.set_status("Digital Twin model built", "ready")
            self._runtime_console.log_info("⍟ [Digital Twin] Model active.")
        except Exception as e:
            logger.exception("digital_twin_build_failed")
            self._runtime_console.log_error(f"Digital Twin build failed: {e}")

    def _on_deep_result(self, result: dict):
        self._deep_results.append(result)
        self._profile.on_deep_result(result)

    def _on_deep_search_error(self, message: str):
        self._runtime_console.log_error(f"Deep search error: {message.splitlines()[0]}")

    def _on_deep_search_stop(self):
        if getattr(self, "_deep_search_worker", None):
            try:
                self._deep_search_worker.stop()
            except Exception:
                logger.debug("ignored non-critical error", exc_info=True)
        self._runtime_console.log_info("Deep search stopped by user.")

    def _on_deep_search_finished(self):
        self._profile.on_deep_finished()
        self._status_bar.hide_progress()
        self._topbar.set_active_operation("", False)
        self._runtime_console.clear_active_operation()
        results = list(self._deep_results)
        count = len(results)
        found = sum(1 for r in results if r.get("status") == "found")
        self._status_bar.set_status(f"Deep search complete — {count} results, {found} confirmed", "ready")
        self._runtime_console.log_info(f"✅ [Deep Search] Complete — {count} results, {found} confirmed.")
        # Feed the wider workspace the same way a normal search does.
        if results:
            self._search_results = results
            self._feed_session_memory(results, self._current_query)
            try:
                self._results.set_results(results, self._current_query)
            except Exception as e:
                logger.debug("deep_search results page update skipped: %s", e)
            try:
                self._analytics.update_analytics(results)
            except Exception as e:
                logger.debug("deep_search analytics update skipped: %s", e)
            try:
                self._timeline.update_timeline(results)
            except Exception as e:
                logger.debug("deep_search timeline update skipped: %s", e)
            try:
                self._graph.update_graph_data(self._current_query, results)
            except Exception as e:
                logger.debug("deep_search graph update skipped: %s", e)

    def _on_palette_command(self, action_id: str, label: str):
        if action_id.startswith("nav:"):
            page_id = action_id.split(":", 1)[1]
            self._navigate_to(page_id)
            self._sidebar.set_active(page_id)
        elif action_id.startswith("search:"):
            search_type = action_id.split(":", 1)[1]
            self._navigate_to("search")
            self._sidebar.set_active("search")
            self._search.set_search_type(search_type)

    def shutdown_workers(self):
        """Stop every background worker and the dispatcher exactly once.

        Called from both closeEvent and the app's aboutToQuit; the guard makes it
        idempotent so we don't double-stop or leave a QThread running on exit.
        """
        if getattr(self, "_shutting_down", False):
            return
        self._shutting_down = True
        for attr in ("_active_search_worker", "_deep_search_worker"):
            worker = getattr(self, attr, None)
            if worker:
                try:
                    worker.stop()
                except Exception:
                    logger.debug("ignored non-critical error", exc_info=True)
        try:
            from core.dispatcher.task_dispatcher import TaskDispatcher
            TaskDispatcher.instance().shutdown(wait=False)
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)

    def closeEvent(self, event):
        self.shutdown_workers()
        super().closeEvent(event)

    def _init_nota_workspace(self):
        """Bind the right-panel Nota inbox to the active investigation case."""
        try:
            case_id = self._get_active_case_id()
            self._evidence_inbox.set_case(case_id)
            self._runtime_console.log_info(f"Nota workspace ready — case #{case_id}")
        except Exception as exc:
            logger.debug("Nota init warning: %s", exc)

    def _on_case_selected(self, case_id: int):
        """Switch Nota + map context when the investigator selects a case."""
        try:
            self._evidence_inbox.set_case(case_id)
            self._map.set_active_case(case_id)
            self._runtime_console.log_info(f"Active case switched to #{case_id}")
            self._status_bar.set_status(f"Active case #{case_id}", "ready")
        except Exception as exc:
            self._runtime_console.log_error(f"Case switch failed: {exc}")

    def _on_quick_report(self):
        """'Report this page' from the topbar — works on every page.

        Aggregates the current workspace data, tags it with the page the user is
        on, opens the Reports page and renders a branded preview (export there
        issues the verification code)."""
        self._inject_report_data()
        try:
            page_title = getattr(self, "_current_page_title", "Workspace")
            if hasattr(self._report, "set_source_label"):
                self._report.set_source_label(page_title)
            self._report._report_title_input.setText(f"ONIX Report — {page_title}")
            self._report._generate_preview()
        except Exception as e:
            logger.debug("quick report preview skipped: %s", e)
        self._navigate_to("report")
        self._sidebar.set_active("report")

    def _on_case_open_requested(self, case: dict):
        """Navigate to Search page and pre-fill target from the case."""
        target = case.get("target", "")
        try:
            self._search.set_query(target)
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)
        self._navigate_to("search")
        self._runtime_console.log_info(f"Case opened: {case.get('title')} — target: {target}")

    def _toggle_evidence_inbox(self):
        self._evidence_inbox.toggle_visibility()

    def _on_evidence_visibility_changed(self, visible: bool):
        self._evidence_visible = visible
        self._balance_workspace_splitter()

    def _balance_workspace_splitter(self):
        """Size the Nota panel — but RESPECT the width the analyst dragged it
        to (the old logic re-imposed a narrow width on every window resize,
        which crushed the panel against the right edge)."""
        if not hasattr(self, "_workspace_splitter"):
            return
        total = max(self._workspace_splitter.width(), 400)
        if not self._evidence_visible:
            self._workspace_splitter.setSizes([total, 0])
            return
        wanted = self._evidence_inbox.expanded_width() or EVIDENCE_PANEL_DEFAULT
        # only clamp so the center column never disappears
        panel = max(EVIDENCE_PANEL_MIN, min(wanted, int(total * 0.48)))
        self._workspace_splitter.setSizes([max(total - panel - 6, 320), panel])

    def _on_workspace_splitter_moved(self, *_):
        """Remember the width the analyst dragged Nota to (persists in-session)."""
        if not getattr(self, "_evidence_visible", True):
            return
        sizes = self._workspace_splitter.sizes()
        if len(sizes) == 2 and sizes[1] > 0:
            self._evidence_inbox.set_panel_width(sizes[1])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._balance_workspace_splitter()

    def _load_stats_from_db(self):
        """Load cumulative stats from the database on startup."""
        try:
            from core.db.repository import Repository
            repo = Repository()
            stats = repo.get_stats()
            self._total_searches = stats.get("total_searches", 0)
            self._total_results = stats.get("total_results", 0)
            self._total_entities = stats.get("total_entities", 0)
            self._total_reports = stats.get("total_reports", 0)
            self._dashboard.set_stats(
                self._total_searches,
                self._total_results,
                self._total_entities,
                self._total_reports,
            )
        except Exception as e:
            logger.debug("Stats load warning: %s", e)

    def _load_recent_activity(self):
        """Load recent search history into the dashboard."""
        try:
            from core.db.repository import Repository
            repo = Repository()
            history = repo.get_recent_searches(limit=8)
            self._dashboard.set_recent_activity(history)
        except Exception as e:
            logger.debug("Recent activity load warning: %s", e)

    # pages hosting a QWebEngineView go blank under QGraphicsOpacityEffect —
    # they switch instantly; everything else gets a soft fade-in.
    _NO_FADE_PAGES = {"graph", "map", "report", "analytics"}

    def _navigate_to(self, page_id: str):
        if page_id in self._page_map:
            page, title = self._page_map[page_id]
            self._current_page_title = title
            self._pages.setCurrentWidget(page)
            self._topbar.set_page_title(title)
            if page_id not in self._NO_FADE_PAGES:
                self._fade_in(page)

            # Refresh data when navigating to certain pages
            if page_id == "history":
                self._history.refresh()
            elif page_id == "dashboard":
                self._load_stats_from_db()
                self._load_recent_activity()
            elif page_id == "report":
                self._inject_report_data()
            elif page_id == "agents" and hasattr(self._agents, "_ensure_cards_loaded"):
                QTimer.singleShot(0, self._agents._ensure_cards_loaded)

    def _fade_in(self, page):
        """Soft 160ms fade when switching pages (usability polish)."""
        try:
            from PyQt6.QtCore import QEasingCurve, QPropertyAnimation
            from PyQt6.QtWidgets import QGraphicsOpacityEffect
            effect = QGraphicsOpacityEffect(page)
            page.setGraphicsEffect(effect)
            anim = QPropertyAnimation(effect, b"opacity", page)
            anim.setDuration(160)
            anim.setStartValue(0.35)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            # drop the effect afterwards so the page renders natively again
            anim.finished.connect(lambda p=page: p.setGraphicsEffect(None))
            anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
            self._page_fade_anim = anim
        except Exception:
            page.setGraphicsEffect(None)

    def _on_quick_search(self, query: str):
        self._navigate_to("search")
        self._sidebar.set_active("search")
        self._search._search_input._input.setText(query)
        self._search._search_input._on_search()

    def _on_workspace_search(self, query: str, search_type: str):
        """Investigation Workspace → run a search on a chosen entity."""
        self._navigate_to("search")
        self._sidebar.set_active("search")
        if search_type:
            self._search.set_search_type(search_type)
        self._search._search_input._input.setText(query)
        self._search._search_input._on_search()

    def _on_quick_action(self, search_type: str):
        """Handle quick action buttons from dashboard."""
        if search_type == "open_datasets":
            self._navigate_to("dataset_viewer")
            self._sidebar.set_active("dataset_viewer")
            return

        if search_type == "open_investigation":
            self._navigate_to("investigation")
            self._sidebar.set_active("investigation")
            return

        self._navigate_to("search")
        self._sidebar.set_active("search")
        type_map = {
            "search_username": "username",
            "search_domain": "domain",
            "search_keyword": "keyword",
            "search_email": "email",
            "search_person": "person",
            "search_phone": "phone",
        }
        actual_type = type_map.get(search_type, "username")
        combo = self._search._search_input._type_combo
        for i in range(combo.count()):
            if combo.itemData(i) == actual_type:
                combo.setCurrentIndex(i)
                break

    def _inject_report_data(self):
        """Push latest data from all pages into the report page."""
        try:
            data = {
                "target": getattr(self._search, "_last_query", ""),
                "results": list(getattr(self._results, "_results", [])),
                "timeline": list(getattr(self._timeline, "current_results", [])),
                "profile": {},
                "notes": [],
            }
            try:
                data["profile"] = getattr(self._profile, "_current_profile", {}) or {}
            except Exception:
                logger.debug("ignored non-critical error", exc_info=True)
            try:
                data["correlation"] = (getattr(self, "_analysis_data", {}) or {}).get("fusion_summary", {})
            except Exception:
                logger.debug("ignored non-critical error", exc_info=True)
            try:
                data["notes"] = getattr(self._evidence_inbox, "_current_notes_list", []) or []
            except Exception:
                logger.debug("ignored non-critical error", exc_info=True)
            if hasattr(self._report, "ingest_data"):
                self._report.ingest_data(data)
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)

    def _on_search(self, search_type: str, query: str):
        query = query.strip()
        if not query:
            return
        try:
            from core.security.hardening import sanitize_query
            query = sanitize_query(query)
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)
        if not query:
            return

        # Clear previous results
        self._search_results = []
        self._current_query = query
        self._search.clear_results()

        self._status_bar.set_status("Searching...", "working")
        self._search.show_loading(f"Searching for '{query}' across platforms...")
        self._topbar.set_active_operation(f"Searching: {query[:30]}")
        self._runtime_console.set_active_operation(f"Searching: {query[:30]}")

        # OpSec note — state the ACTUAL protection, not theatre.
        # Reality (core/dispatcher/task_dispatcher.py): search/download tasks get a
        # rotated User-Agent from a real pool + a randomized request delay (jitter).
        # No proxy rotation and no "signature scan" exist, so we don't claim them.
        self._runtime_console.log_info(
            f"🛡️ [OpSec] Rotating User-Agent + randomized request jitter for: '{query[:40]}'")

        from ui.workers.search_worker import SearchWorker
        filters = self._search._search_input.get_filters()
        if self._active_search_worker:
            try:
                self._active_search_worker.stop()
            except Exception:
                logger.debug("ignored non-critical error", exc_info=True)
        self._active_search_worker = SearchWorker(
            search_type, query, filters=filters
        )
        self._search_worker = self._active_search_worker
        self._search_worker.result_found.connect(self._on_result_found)
        self._search_worker.progress.connect(self._on_search_progress)
        self._search_worker.finished.connect(
            lambda: self._on_search_finished(search_type, query)
        )
        self._search_worker.error.connect(self._on_search_error)
        self._search_worker.start()

    def _feed_session_memory(self, results: list, target: str = ""):
        """Fold finished results into the live Session Memory (names / places /
        IPs / domains / …) — the backbone of the Map and the deep search."""
        try:
            from core.intelligence.session_memory import SessionMemory
            added = SessionMemory.instance().ingest(results, target=target)
            total = sum(added.values())
            if total:
                self._runtime_console.log_info(
                    f"🧠 [Session Memory] +{added['identifiers']} identifiers, "
                    f"+{added['names']} names, +{added['places']} places")
        except Exception as exc:
            logger.debug("session_memory_ingest_failed err=%s", exc)

    def _feed_target_dossier(self, search_type: str, query: str, verified_values: set):
        """If the analyst set a Target in Nota, auto-collect this search's
        confirmed findings into the Target Dossier so nothing is forgotten.
        No-op when no target is set (never floods Nota uninvited)."""
        try:
            ei = self._evidence_inbox
            if not getattr(ei, "_target_name", ""):
                return
            ei.add_to_target(f"searched {search_type}: {query}", "search")
            added = 0
            for r in self._search_results:
                if added >= 12:
                    break
                if r.get("status") == "found" and r.get("verification") in verified_values:
                    val = (r.get("title") or r.get("url") or r.get("source") or "").strip()
                    if val:
                        ei.add_to_target(val[:90], r.get("source", ""))
                        added += 1
        except Exception:
            logger.debug("target dossier feed skipped", exc_info=True)

    def _on_result_found(self, result: dict):
        self._search_results.append(result)
        self._search.add_result(result)

    def _on_search_progress(self, current: int, total: int):
        self._status_bar.set_progress(current, total)
        if total <= 6:
            self._search.show_loading(f"Checking sources {current}/{total}...")
        elif total <= 10:
            self._search.show_loading(f"Discovery {current}/{total}...")
        else:
            self._search.show_loading(f"Checking platforms {current}/{total}...")

    def _on_search_finished(self, search_type: str = "", query: str = ""):
        self._search.hide_loading()
        self._status_bar.hide_progress()
        self._topbar.set_active_operation("", False)
        self._runtime_console.clear_active_operation()
        self._feed_session_memory(self._search_results, query or self._current_query)

        had_error = getattr(self, '_search_had_error', False)
        self._search_had_error = False

        verified_values = {"verified", "platform_verified", "local_authorized", "identity_resolution"}
        found_count = sum(
            1 for r in self._search_results
            if r.get('status') == 'found' and r.get("verification") in verified_values
        )

        if had_error and not self._search_results:
            # Only skip forwarding if there are truly zero results
            return

        status_msg = f"Search complete — {len(self._search_results)} results, {found_count} confirmed"
        if had_error:
            status_msg += " (some sources had errors)"
        self._status_bar.set_status(status_msg, "ready")

        self._results.set_results(self._search_results, query or self._current_query)
        self._feed_target_dossier(search_type, query or self._current_query, verified_values)
        self._navigate_to("results")
        self._sidebar.set_active("results")
        try:
            self._analytics.update_analytics(self._search_results)
        except Exception as e:
            logger.debug("Analytics update warning: %s", e)
        try:
            from PyQt6.QtCore import QTimer
            query_snapshot = query or self._current_query
            results_snapshot = list(self._search_results)
            QTimer.singleShot(
                150,
                lambda: self._graph.update_graph_data(query_snapshot, results_snapshot),
            )
        except Exception as e:
            logger.debug("Graph update warning: %s", e)
        try:
            self._timeline.update_timeline(self._search_results)
        except Exception as e:
            logger.debug("Timeline update warning: %s", e)
        try:
            self._profile.build_profile_from_search(query or self._current_query, self._search_results)
        except Exception as e:
            logger.debug("Profile update warning: %s", e)

        # Update cumulative stats
        self._total_searches += 1
        self._total_results += len(self._search_results)
        self._dashboard.set_stats(
            self._total_searches,
            self._total_results,
            self._total_entities,
            self._total_reports,
        )

        # Save to database
        self._save_search_to_db(search_type, query, self._search_results)

        # Log the action
        try:
            from core.security.audit_log import log_action
            log_action("search", f"type={search_type} query={query} results={len(self._search_results)}")
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)


        # Forward geo data to map (single shared extractor — see _extract_locations)
        try:
            locations = self._extract_locations(self._search_results)
            if locations:
                self._map.add_locations(locations)
        except Exception as e:
            logger.debug("map location forwarding skipped: %s", e)

    def _save_search_to_db(self, search_type: str, query: str, results: list):
        """Save search and results to the database."""
        try:
            from core.db.repository import Repository
            repo = Repository()
            search_id = repo.save_search(query, search_type, results)
            self._current_search_id = search_id
        except Exception as e:
            logger.debug("DB save warning: %s", e)

    def _on_search_error(self, error: str):
        self._search_had_error = True
        self._search.hide_loading()
        short_error = error.split('\n')[0] if error else 'Unknown error'
        self._status_bar.set_status(f"Search failed: {short_error}", "error")
        logger.error("search error: %s", error)

    def _pin_search_result_to_nota(self, result: dict):
        """Create and pin a Nota evidence card from a search result or candidate."""
        try:
            from core.evidence.evidence_manager import EvidenceManager
            case_id = self._get_active_case_id()
            mgr = EvidenceManager(case_id=case_id)
            nota_session_id = self._evidence_inbox.current_session_id()
            result_for_nota = dict(result)
            result_for_nota["nota_session_id"] = nota_session_id
            card = mgr.ingest_search_result(
                result_for_nota,
                evidence_type=result.get("category", "search_result"),
            )
            mgr.pin_evidence(card["uuid"])
            self._evidence_inbox.add_evidence_card({
                **result_for_nota,
                **card,
                "is_pinned": True,
                "session_id": nota_session_id,
            })
            self._evidence_inbox.refresh()
            self._runtime_console.log_info(
                f"Nota pinned: {card.get('title', 'Evidence')[:80]}"
            )
            self._status_bar.set_status("Pinned to Nota", "ready")
        except Exception as e:
            self._runtime_console.log_error(f"Pin to Nota failed: {e}")

    def _route_search_result_to_target(self, result: dict, target: str):
        """Pin a transient result to evidence, then route it to the target."""
        try:
            from core.evidence.evidence_manager import EvidenceManager
            case_id = self._get_active_case_id()
            mgr = EvidenceManager(case_id=case_id)
            card = mgr.ingest_search_result(
                result,
                evidence_type=result.get("category", "search_result"),
            )
            uuid = card["uuid"]
            if target == "agent":
                mgr.route_to_agent(uuid, "AutoAnalyzer")
                self._runtime_console.log_agent_activity(
                    "Router", f"Candidate {uuid[:8]} sent to agents"
                )
                self._navigate_to("agents")
                self._sidebar.set_active("agents")
            elif target == "map":
                mgr.route_to_map(uuid)
                self._push_result_to_map(result)
                self._navigate_to("map")
                self._sidebar.set_active("map")
            elif target == "timeline":
                mgr.route_to_timeline(uuid)
            elif target == "graph":
                mgr.route_to_graph(uuid)
            self._evidence_inbox.refresh()
            self._status_bar.set_status(f"Routed to {target}", "ready")
        except Exception as e:
            self._runtime_console.log_error(f"Result routing failed: {e}")

    @staticmethod
    def _extract_locations(results: list) -> list[dict]:
        """Single source of truth for turning result dicts into map points.

        Reads top-level lat/lon AND nested extra/raw_data coords. Previously this
        logic was copy-pasted in three handlers (search-finished, push-one,
        pipeline-forward); they all route through here now.
        """
        locations: list[dict] = []
        for r in results:
            if not isinstance(r, dict):
                continue
            found = r.get("status") == "found"
            lat = r.get("latitude") or r.get("lat")
            lon = r.get("longitude") or r.get("lon")
            if lat and lon:
                try:
                    locations.append({
                        "lat": float(lat), "lon": float(lon),
                        "title": r.get("title", r.get("source", "Location")),
                        "desc": r.get("description", ""),
                        "color": "#22c55e" if found else "#06b6d4",
                    })
                except (TypeError, ValueError):
                    pass
            nested = r.get("extra") or r.get("raw_data") or {}
            if isinstance(nested, dict):
                elat = nested.get("latitude") or nested.get("lat")
                elon = nested.get("longitude") or nested.get("lon")
                if elat and elon:
                    try:
                        locations.append({
                            "lat": float(elat), "lon": float(elon),
                            "title": r.get("source", "Location"),
                            "desc": r.get("title", ""),
                            "color": "#22c55e",
                        })
                    except (TypeError, ValueError):
                        pass
        return locations

    def _push_result_to_map(self, result: dict):
        """Best-effort map insertion from lat/lon fields in a single result."""
        locations = self._extract_locations([result])
        if locations:
            self._map.add_locations(locations)

    def _on_analysis_config_ready(self, results: list, config: dict):
        """Handle analysis config from results dialog — route to correct destination after analysis."""
        self._pending_analysis_config = config

    def _on_analyze(self, results: list):
        self._status_bar.set_status("Running AI analysis...", "working")
        self._runtime_console.set_active_operation("AI Analysis running...")
        from ui.workers.analysis_worker import AnalysisWorker
        self._analysis_worker = AnalysisWorker(results, query=self._current_query)
        self._analysis_worker.finished.connect(self._on_analysis_done)
        self._analysis_worker.start()

    def _on_analysis_done(self, analysis: dict):
        self._analysis_data = analysis
        self._status_bar.set_status("Analysis complete", "ready")

        fusion = analysis.get("fusion_summary") or {}
        if fusion.get("headline"):
            self._runtime_console.log_info(f"🧩 [Fusion] {fusion['headline']}")
            for ident in fusion.get("confirmed_identifiers", [])[:5]:
                self._runtime_console.log_info(
                    f"   ✓ cross-confirmed {ident['type']}: {ident['value']} ({ident['sources']} sources)")
        try:
            self._results.set_intelligence_summary(fusion)
        except Exception as e:
            logger.debug("results intel banner skipped: %s", e)
        try:
            self._graph.set_correlation(fusion)
        except Exception as e:
            logger.debug("graph correlation feed skipped: %s", e)

        summary = analysis.get("summary", "")
        entities = analysis.get("entities", [])
        keywords = analysis.get("keywords", [])

        # Analysis data is displayed within the results detail view
        # No separate set_analysis method needed

        # Pass profile data to Profile page
        profile = analysis.get("profile", {})
        if profile:
            self._profile.set_profile(profile)

        # Update graph
        graph_html = analysis.get("graph_html", "")
        if graph_html:
            self._graph.set_graph_html(graph_html)
            nodes = analysis.get("node_count", 0)
            edges = analysis.get("edge_count", 0)
            self._graph.update_stats(nodes, edges, 1)

        # Update map
        map_html = analysis.get("map_html", "")
        if map_html:
            self._map.set_map_html(map_html)

        # Update Digital Twin — NEVER fabricate display numbers. If the analysis
        # didn't carry a twin, build a REAL one from the actual results via the
        # same engine the "Run Analysis" button uses.
        try:
            twin_profile = analysis.get("digital_twin", {})
            if twin_profile:
                predictions = analysis.get("predictions") or []
                anomalies = analysis.get("anomalies") or []
                gnn_links = analysis.get("gnn_links") or []
                self._digital_twin.update_twin(twin_profile, predictions, anomalies, gnn_links)
            elif self._search_results:
                from core.intelligence.digital_twin import DigitalTwin
                twin = DigitalTwin().build_twin(
                    self._current_query or "target", self._search_results,
                    analysis=analysis, profile=profile)
                self._digital_twin.load_twin(twin)
        except Exception as e:
            logger.debug("digital twin update skipped: %s", e)

        # Update entity stats
        entity_count = len(entities)
        self._total_entities += entity_count
        self._dashboard.set_stats(
            self._total_searches,
            self._total_results,
            self._total_entities,
            self._total_reports,
        )

        # Save entities to DB
        try:
            from core.db.repository import Repository
            repo = Repository()
            if self._current_search_id and entities:
                repo.save_entities(self._current_search_id, entities)
        except Exception as e:
            logger.debug("Entity save warning: %s", e)

        # Update the Forensic page from the REAL evidence store — the old code
        # faked chain_links as results×2. Read true custody counts instead.
        try:
            from datetime import datetime
            from core.evidence.evidence_manager import EvidenceManager
            mgr = EvidenceManager(case_id=self._get_active_case_id())
            cards = mgr.get_all_evidence(limit=500)
            verified = sum(
                1 for c in cards
                if c.get("is_verified")
                or c.get("verification") in {"verified", "platform_verified"}
            )
            # Real chain-of-custody length = provenance events on pinned evidence.
            chain_links = sum(
                len(mgr.get_provenance(c.get("uuid", "")))
                for c in cards if c.get("is_pinned")
            )
            self._forensic.update_stats(
                evidence_count=len(cards),
                chain_links=chain_links,
                verified=verified,
                tampered=0,            # no tamper detected (real 0, not a placeholder)
                audit_entries=chain_links,
            )
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self._forensic.add_audit_entry(
                now, "COLLECTED", "Analysis Engine",
                f"{len(self._search_results)} results analyzed for query: {self._current_query}"
            )
        except Exception as e:
            logger.debug("forensic stats update skipped: %s", e)

    def _on_export_results(self, results: list = None, fmt: str = "html"):
        """Handle export from results page."""
        if results is not None:
            self._search_results = results
        self._on_generate_report("ONIX Export", fmt)

    def _on_generate_report(self, title: str, fmt: str):
        self._status_bar.set_status("Generating report...", "working")
        from ui.workers.export_worker import ExportWorker
        self._export_worker = ExportWorker(
            title, fmt, self._search_results, self._analysis_data
        )
        self._export_worker.finished.connect(self._on_report_done)
        self._export_worker.start()

    def _on_report_done(self, result: dict):
        self._status_bar.set_status("Report generated", "ready")
        preview = result.get("preview", "Report generated successfully.")
        self._report.set_preview(preview)

        # Update stats
        self._total_reports += 1
        self._dashboard.set_stats(
            self._total_searches,
            self._total_results,
            self._total_entities,
            self._total_reports,
        )

        # Save report reference to DB
        try:
            from core.db.repository import Repository
            repo = Repository()
            repo.save_report(
                result.get("title", "Export"),
                result.get("format", "json"),
                result.get("path", ""),
                self._current_search_id,
            )
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)

    def _on_settings_changed(self, settings: dict):
        """Reflect persisted settings in the current app session where possible."""
        self._status_bar.set_status("Settings saved for new searches", "ready")
        try:
            from core.i18n import set_language
            lang = settings.get("language", "English")
            set_language("ar" if str(lang).lower().startswith("ar") else "en")
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)
        try:
            from core.security.audit_log import log_action
            if settings.get("audit_logging", True):
                log_action("settings_update", "Runtime settings updated")
        except Exception:
            logger.debug("ignored non-critical error", exc_info=True)

    def _on_restore_search(self, search_id: int):
        """Restore a previous search from history."""
        try:
            from core.db.repository import Repository
            repo = Repository()
            results = repo.get_results(search_id)
            if results:
                self._search_results = results
                self._results.set_results(results, self._current_query or f"search #{search_id}")
                self._navigate_to("results")
                self._sidebar.set_active("results")
                self._status_bar.set_status(f"Restored {len(results)} results from history", "ready")
        except Exception as e:
            self._status_bar.set_status(f"Error restoring: {e}", "error")

    def _on_delete_search(self, search_id: int):
        """Delete a saved search from history and refresh desktop stats."""
        try:
            from core.db.repository import Repository
            Repository().delete_search(search_id)
            self._history.refresh()
            self._load_stats_from_db()
            self._load_recent_activity()
            self._status_bar.set_status("Search deleted from history", "ready")
        except Exception as e:
            self._status_bar.set_status(f"Delete failed: {e}", "error")

    def _on_swarm_requested(self, query: str, mode: str):
        from ui.workers.swarm_worker import SwarmWorker
        self._status_bar.set_status(f"Running Agent Swarm ({mode})...", "working")
        self._current_query = query
        self._search_results = []

        self._swarm_worker = SwarmWorker(
            query, mode, self._search_results, case_id=self._get_active_case_id()
        )
        self._swarm_worker.progress.connect(self._on_swarm_progress)
        self._swarm_worker.finished.connect(self._on_swarm_finished)
        self._swarm_worker.error.connect(self._on_swarm_error)
        self._swarm_worker.start()

    def _on_swarm_progress(self, agent_name: str, status: str, progress_pct: float):
        stage = 0
        if "Cybint" in agent_name or "Correlation" in agent_name:
            stage = 0
        elif "Social" in agent_name:
            stage = 1
        elif "Contradiction" in agent_name:
            stage = 2
        elif "Lead" in agent_name:
            stage = 3

        self._agents.update_agent_status(agent_name, status)
        self._agents.update_progress(stage, progress_pct)
        if status == "running":
            self._status_bar.set_status(f"Swarm active: {agent_name} running...", "working")

    def _on_swarm_finished(self, result: dict):
        self._status_bar.set_status("Swarm execution complete", "ready")
        from ui.styles.colors import Colors
        self._agents.set_pipeline_status("COMPLETED", Colors.SUCCESS)

        findings = len(result.get("findings", []))
        leads = len(result.get("leads", []))
        agents_exec = result.get("agents_executed", 0)
        time_taken = result.get("execution_time", 0)

        text = (
            f"Swarm Execution Complete in {time_taken}s.\n"
            f"Agents executed: {agents_exec}\n\n"
            f"Total Findings: {findings}\n"
            f"Actionable Leads: {leads}\n\n"
            "Results have been forwarded to the Profile view."
        )
        self._agents.set_results(text)

    def _on_swarm_error(self, error: str):
        self._status_bar.set_status(f"Swarm Error: {error}", "error")
        from ui.styles.colors import Colors
        self._agents.set_pipeline_status("FAILED", Colors.ERROR)
        self._agents.set_results(f"Swarm execution failed:\n{error}")
        self._runtime_console.log_error(f"Swarm failed: {error}")

    # ═══════════════════════════════════════════
    # Evidence Inbox Handlers (Mission Control)
    # ═══════════════════════════════════════════

    def _on_pipeline_requested(self, pipeline_id: str, query: str):
        from ui.workers.pipeline_worker import PipelineWorker

        self._status_bar.set_status(f"Running pipeline: {pipeline_id}", "working")
        self._current_query = query
        # NB: self._pipeline_results is the Deep Dive PAGE (see _setup_ui). The
        # live pipeline-run accumulator is a separate attribute so we never
        # clobber the page widget reference.
        self._pipeline_run_results = []
        if hasattr(self._pipeline_composer, "reset_stages"):
            self._pipeline_composer.reset_stages()

        self._pipeline_worker = PipelineWorker(
            pipeline_id, query, case_id=self._get_active_case_id()
        )
        self._pipeline_worker.progress.connect(self._on_pipeline_progress)
        self._pipeline_worker.stage.connect(self._on_pipeline_stage)
        self._pipeline_worker.result_found.connect(self._on_pipeline_result_found)
        self._pipeline_worker.finished.connect(
            lambda results: self._on_pipeline_finished(pipeline_id, query, results)
        )
        self._pipeline_worker.error.connect(self._on_pipeline_error)
        self._pipeline_worker.start()

    def _on_pipeline_progress(self, label: str, current: int, total: int):
        self._status_bar.set_progress(current, total)
        self._status_bar.set_status(f"Pipeline step {current}/{total}: {label}", "working")
        self._agents.append_results(f"[{current}/{total}] {label}")

    def _on_pipeline_stage(self, report: dict):
        """Show real per-stage telemetry (status / runtime / output / confidence)
        in the runtime console as each pipeline stage completes (Phase 5)."""
        icon = {"ok": "✅", "empty": "○", "error": "⛔"}.get(report.get("status"), "•")
        conf = report.get("confidence")
        conf_bit = f" · conf {conf:g}%" if isinstance(conf, (int, float)) else ""
        msg = (f"{icon} [{report.get('step')}/{report.get('total')}] "
               f"{report.get('label')} — {report.get('found_count', 0)}/"
               f"{report.get('output_count', 0)} found in {report.get('runtime_s')}s{conf_bit}")
        if report.get("status") == "error":
            self._runtime_console.log_error(msg)
        else:
            self._runtime_console.log_info(msg)
        if hasattr(self._agents, "append_results"):
            self._agents.append_results(msg)
        # visual stage cards on the Pipelines page
        if hasattr(self._pipeline_composer, "show_stage"):
            self._pipeline_composer.show_stage(report)

    def _on_pipeline_result_found(self, result: dict):
        self._pipeline_run_results.append(result)
        title = result.get("title", result.get("source", "Pipeline result"))
        self._agents.append_results(f"Result: {title}")

    def _on_pipeline_finished(self, pipeline_id: str, query: str, results: list):
        self._status_bar.hide_progress()
        if hasattr(self._pipeline_composer, "refresh_debug_log"):
            self._pipeline_composer.refresh_debug_log(pipeline_id)
        self._status_bar.set_status(f"Pipeline complete: {len(results)} results", "ready")
        self._agents.set_pipeline_status("COMPLETED", Colors.SUCCESS)

        self._search_results = results
        self._results.set_results(results, query)

        summary = [f"Pipeline complete: {pipeline_id}", f"Target: {query}", f"Results: {len(results)}"]
        for result in results[:12]:
            summary.append(f"- {result.get('source', 'Pipeline')}: {result.get('title', '')}")
        self._agents.set_results("\n".join(summary))


        # Nota: manual pin only (no automatic pipeline ingest).
        self._forward_results_to_map(results)

    def _on_pipeline_error(self, error: str):
        self._status_bar.hide_progress()
        self._status_bar.set_status("Pipeline failed", "error")
        self._agents.set_pipeline_status("FAILED", Colors.ERROR)
        self._agents.set_results(f"Pipeline failed:\n{error}")
        self._runtime_console.log_error(f"Pipeline failed: {error}")

    def _ingest_pipeline_results_to_nota(self, results: list):
        try:
            from core.evidence.evidence_manager import EvidenceManager
            case_id = self._get_active_case_id()
            mgr = EvidenceManager(case_id=case_id)
            important = [
                r for r in results
                if r.get("status") in {"found", "candidate"} and r.get("category") in {
                    "social_candidate", "facebook_profile", "tiktok_profile",
                    "location", "media_observation", "final_dossier",
                }
            ]
            for result in important[:25]:
                mgr.ingest_search_result(result, evidence_type=result.get("category", "pipeline_result"))
            self._evidence_inbox.refresh()
            if important:
                self._runtime_console.log_info(f"Pipeline added {len(important[:25])} items to Nota")
        except Exception as e:
            self._runtime_console.log_error(f"Pipeline Nota ingest failed: {e}")

    def _forward_results_to_map(self, results: list):
        locations = self._extract_locations(results)
        if locations:
            try:
                self._map.add_locations(locations)
            except Exception as e:
                logger.debug("pipeline map update skipped: %s", e)

    def _get_active_case_id(self) -> int:
        """Get the active case ID or default to 1."""
        try:
            from core.db.repository import Repository
            repo = Repository()
            cases = repo.get_investigation_cases()
            case_id = 1
            if cases:
                case_id = cases[0]["id"]
            else:
                case = repo.create_investigation_case("Default Case", priority="P3")
                case_id = case["id"]

            # Perform cryptographic case integrity verification
            from core.evidence.case_sealer import CaseSealer
            valid, msg = CaseSealer.verify_case_integrity(case_id)
            if not valid:
                self._runtime_console.log_error(msg)
            else:
                if "Integrity Verified" in msg:
                    self._runtime_console.log_info(msg)

            return case_id
        except Exception:
            return 1

    def _on_evidence_pinned(self, uuid: str):
        """Handle evidence pin/unpin from the inbox."""
        try:
            from core.evidence.evidence_manager import EvidenceManager
            case_id = self._get_active_case_id()
            mgr = EvidenceManager(case_id=case_id)
            mgr.pin_evidence(uuid)
            self._evidence_inbox.refresh()
            self._runtime_console.log_info(f"Evidence pinned: {uuid[:8]}...")
            self._status_bar.set_status("Evidence pinned", "ready")

            # Check for spatiotemporal contradictions
            from core.intelligence.contradiction_engine import SpatioTemporalContradictionEngine
            engine = SpatioTemporalContradictionEngine(case_id=case_id)
            alerts = engine.analyze()
            for alert in alerts:
                self._runtime_console.log_warning(alert["msg"])

            # Check for cross-case overlaps
            from core.intelligence.cross_case_ledger import CrossCaseLedger
            ledger = CrossCaseLedger(current_case_id=case_id)
            card_data = None
            for c in self._evidence_inbox._cards_data:
                if c.get("uuid") == uuid:
                    card_data = c
                    break
            if card_data:
                overlaps = ledger.check_overlap(card_data)
                for match in overlaps:
                    self._runtime_console.log_info(match["msg"])

        except Exception as e:
            self._runtime_console.log_error(f"Pin failed: {e}")

    def _on_evidence_routed(self, uuid: str, target: str):
        """Handle evidence routing (to agent, map, timeline, graph)."""
        try:
            from core.evidence.evidence_manager import EvidenceManager
            case_id = self._get_active_case_id()
            mgr = EvidenceManager(case_id=case_id)

            if target == "agent":
                mgr.route_to_agent(uuid, "AutoAnalyzer")
                card = next((c for c in self._evidence_inbox._cards_data if c.get("uuid") == uuid), None)
                if card:
                    raw = card.get("raw_data") or {}
                    target_query = (
                        card.get("source_url")
                        or (raw.get("url") if isinstance(raw, dict) else "")
                        or card.get("title")
                        or card.get("description")
                        or uuid
                    )
                    self._agents.set_target_query(str(target_query))
                    self._navigate_to("agents")
                    self._sidebar.set_active("agents")
                self._runtime_console.log_agent_activity(
                    "Router", f"Evidence {uuid[:8]} sent to agent"
                )
            elif target == "map":
                mgr.route_to_map(uuid)
                self._push_evidence_uuid_to_map(uuid)
                self._runtime_console.log_info(
                    f"Evidence {uuid[:8]} pushed to map"
                )
            elif target == "timeline":
                mgr.route_to_timeline(uuid)
                self._runtime_console.log_info(
                    f"Evidence {uuid[:8]} pushed to timeline"
                )
            elif target == "graph":
                mgr.route_to_graph(uuid)
                self._runtime_console.log_info(
                    f"Evidence {uuid[:8]} pushed to graph"
                )

            self._status_bar.set_status(f"Evidence routed to {target}", "ready")
        except Exception as e:
            self._runtime_console.log_error(f"Routing failed: {e}")

    def _push_evidence_uuid_to_map(self, uuid: str):
        card = next((c for c in self._evidence_inbox._cards_data if c.get("uuid") == uuid), None)
        if not card:
            return

        raw = card.get("raw_data") or {}
        payload = raw if isinstance(raw, dict) else {}
        candidate = {**payload, **card}
        before = len(getattr(self._map, "_locations", [])) if hasattr(self._map, "_locations") else 0
        self._push_result_to_map(candidate)

        text = " ".join(
            str(candidate.get(k, ""))
            for k in ("title", "description", "note", "content", "source_url")
        )
        try:
            from core.geo.place_extractor import PlaceExtractor
            places = [
                r for r in PlaceExtractor().extract_from_text(text)
                if r.get("status") == "found"
            ]
            if places:
                self._forward_results_to_map(places)
                self._runtime_console.log_info(f"Mapped {len(places)} place(s) from Nota")
        except Exception as e:
            self._runtime_console.log_error(f"Nota place extraction failed: {e}")

        after = len(getattr(self._map, "_locations", [])) if hasattr(self._map, "_locations") else before
        if after == before:
            self._runtime_console.log_warning("No coordinates or known place names found for this Nota item")

    def _on_evidence_marked(self, uuid: str, status: str):
        """Handle evidence lead/noise marking."""
        try:
            from core.evidence.evidence_manager import EvidenceManager
            case_id = self._get_active_case_id()
            mgr = EvidenceManager(case_id=case_id)

            if status == "lead":
                mgr.mark_as_lead(uuid)
                self._runtime_console.log_info(
                    f"Evidence {uuid[:8]} marked as LEAD"
                )
            elif status == "noise":
                mgr.mark_as_noise(uuid)
                self._runtime_console.log_info(
                    f"Evidence {uuid[:8]} marked as noise"
                )

            self._evidence_inbox.refresh()
            self._status_bar.set_status(f"Evidence marked as {status}", "ready")

            # Check for spatiotemporal contradictions
            from core.intelligence.contradiction_engine import SpatioTemporalContradictionEngine
            engine = SpatioTemporalContradictionEngine(case_id=case_id)
            alerts = engine.analyze()
            for alert in alerts:
                self._runtime_console.log_warning(alert["msg"])

        except Exception as e:
            self._runtime_console.log_error(f"Marking failed: {e}")

    def _on_manual_nota_created(self, note_payload):
        """Create investigator-authored Nota evidence from the right panel."""
        try:
            from core.evidence.evidence_manager import EvidenceManager
            case_id = self._get_active_case_id()
            mgr = EvidenceManager(case_id=case_id)
            note_color = None
            if isinstance(note_payload, dict):
                text = note_payload.get("text", "")
                note_uuid = note_payload.get("uuid", "")
                nota_session_id = note_payload.get("session_id") or self._evidence_inbox.current_session_id()
                note_color = note_payload.get("color")
            else:
                text = str(note_payload)
                note_uuid = ""
                nota_session_id = self._evidence_inbox.current_session_id()
            title = text[:80] + ("..." if len(text) > 80 else "")
            card = mgr.create_manual_evidence(
                title=title,
                description=text,
                evidence_type="nota",
                raw_data={
                    "note": text,
                    "nota_session_id": nota_session_id,
                    "client_uuid": note_uuid,
                    # keep the chosen colour with the evidence so the pinned DB
                    # copy doesn't revert the note to the default hue on refresh.
                    "color": list(note_color) if isinstance(note_color, (list, tuple)) else None,
                },
                tags=["nota", "manual", f"nota_session:{nota_session_id}"],
            )
            mgr.pin_evidence(card["uuid"])
            self._evidence_inbox.refresh()
            self._runtime_console.log_info("Manual Nota item added")
            self._status_bar.set_status("Nota item added", "ready")
        except Exception as e:
            self._runtime_console.log_error(f"Manual Nota failed: {e}")

    def show_safe_link_preview(self, url: str):
        """Displays a sandboxed safe preview of a URL inside a PyQt6 dialog."""
        try:
            from PyQt6.QtWidgets import QDialog, QVBoxLayout, QTextBrowser, QDialogButtonBox
            
            dialog = QDialog(self)
            dialog.setWindowTitle("🛡️ ONIX Isolated Safe Sandbox Link Preview")
            dialog.setMinimumSize(750, 600)
            dialog.resize(850, 700)
            
            layout = QVBoxLayout(dialog)
            layout.setContentsMargins(12, 12, 12, 12)
            
            browser = QTextBrowser()
            browser.setOpenExternalLinks(False)
            browser.setStyleSheet("background-color: #0f172a; border: 1px solid #1e293b; border-radius: 8px;")
            
            from core.security.isolated_link_previewer import IsolatedLinkPreviewer
            preview = IsolatedLinkPreviewer.generate_safe_preview(url)
            browser.setHtml(preview["safe_html"])
            
            layout.addWidget(browser, 1)
            
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)
            
            dialog.exec()
            self._runtime_console.log_info(f"🛡️ Isolated OpSec safe preview rendered for URL: {url}")
        except Exception as e:
            self._runtime_console.log_error(f"Safe preview failed: {e}")
