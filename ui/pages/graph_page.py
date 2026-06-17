from __future__ import annotations

import html
import os
import re
import tempfile
import logging

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QCheckBox, QSplitter, QFrame, QDialog, QFormLayout,
    QLineEdit, QComboBox, QDialogButtonBox, QScrollArea,
    QListWidget, QListWidgetItem,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QColor, QPainter
from ui.styles.colors import Colors

from core.intelligence.graph_centrality_profiler import GraphCentralityProfiler
from core.intelligence.predictive_link_analyzer import PredictiveLinkAnalyzer

logger = logging.getLogger(__name__)

try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    HAS_WEBENGINE = True
except ImportError:
    HAS_WEBENGINE = False


ZONE_STYLES = {
    "social":   ("Social",    "#3b82f6"),
    "geo":      ("Geo",       "#22c55e"),
    "security": ("Security",  "#ef4444"),
    "local":    ("Local Data","#f59e0b"),
    "image":    ("Images",    "#a855f7"),
    "web":      ("Web",       "#06b6d4"),
    "other":    ("Other",     "#94a3b8"),
}


class _GraphJobWorker(QThread):
    """Runs a one-hop entity expansion or a bounded autopilot off the UI thread,
    so the graph can grow on demand without ever freezing the interface."""
    done = pyqtSignal(list)

    def __init__(self, search_type: str, query: str, autopilot: bool = False):
        super().__init__()
        self._type = search_type
        self._query = query
        self._autopilot = autopilot

    def run(self):
        rows = []
        try:
            if self._autopilot:
                from core.intelligence.investigation_engine import run_autopilot
                rows = run_autopilot(self._type, self._query, max_hops=1, max_pivots=5).results
            else:
                from core.intelligence.investigation_engine import expand_entity
                rows = expand_entity(self._type, self._query)
        except Exception as exc:
            logger.debug("graph_job_failed err=%s", exc)
        self.done.emit(rows or [])


class _ColorDot(QWidget):
    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        self._color = color
        self.setFixedSize(12, 12)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(self._color))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(0, 0, 12, 12)


class _AddConnectionDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add Manual Connection")
        self.setMinimumWidth(380)
        self.setStyleSheet(f"background:{Colors.BG_PRIMARY};color:{Colors.TEXT_PRIMARY};")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(12)
        form = QFormLayout()
        form.setSpacing(10)
        self._from = QLineEdit()
        self._from.setPlaceholderText("Node label A")
        self._from.setStyleSheet(f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;color:{Colors.TEXT_PRIMARY};padding:6px 10px;")
        form.addRow("From:", self._from)
        self._to = QLineEdit()
        self._to.setPlaceholderText("Node label B")
        self._to.setStyleSheet(f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;color:{Colors.TEXT_PRIMARY};padding:6px 10px;")
        form.addRow("To:", self._to)
        self._rel = QLineEdit()
        self._rel.setPlaceholderText("Relationship label (optional)")
        self._rel.setStyleSheet(f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;color:{Colors.TEXT_PRIMARY};padding:6px 10px;")
        form.addRow("Relation:", self._rel)
        lay.addLayout(form)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.button(QDialogButtonBox.StandardButton.Ok).setText("Add")
        btns.button(QDialogButtonBox.StandardButton.Ok).setStyleSheet(f"background:{Colors.ACCENT};color:white;border:none;border-radius:6px;padding:6px 16px;")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

    def get_data(self):
        return self._from.text().strip(), self._to.text().strip(), self._rel.text().strip()


# pyvis emits height:100% containers but never sizes <body>, so the canvas
# collapses to a strip at the top and the rest of the page stays white.
# Injecting this makes the graph truly full-bleed inside the WebEngine view.
_FULLBLEED_CSS = """
<style>
  html, body { height:100%; width:100%; margin:0; padding:0;
               background:#0f172a; overflow:hidden; }
  .card, .card-body { height:100% !important; width:100% !important;
               background:#0f172a !important; border:none !important;
               margin:0 !important; padding:0 !important; border-radius:0 !important; }
  #mynetwork { height:100vh !important; width:100vw !important;
               border:none !important; background:#0f172a !important; }
  h1, center { display:none; }
</style>
"""


def _fullbleed(html_doc: str) -> str:
    """Make a pyvis page fill the whole web view (dark, no white gutters)."""
    low = html_doc.lower()
    idx = low.find("</head>")
    if idx >= 0:
        return html_doc[:idx] + _FULLBLEED_CSS + html_doc[idx:]
    return _FULLBLEED_CSS + html_doc


class GraphPage(QWidget):
    MAX_RESULTS = 80
    MAX_LEAF_PER_ZONE = 12
    PREDICTIVE_NODE_LIMIT = 30

    def __init__(self, parent=None):
        super().__init__(parent)
        self.target = "Target"
        self.current_results: list[dict] = []
        self._render_token = 0
        self._pro_mode = True
        self._intel_mode = False
        self._manual_connections: list[tuple[str, str, str]] = []
        self._zone_filters: dict[str, bool] = {z: True for z in ZONE_STYLES}
        self._setup_ui()

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Topbar ──────────────────────────────────────────────────────────
        topbar = QWidget()
        topbar.setFixedHeight(52)
        topbar.setStyleSheet(f"background:{Colors.BG_SECONDARY};border-bottom:1px solid {Colors.BORDER_SUBTLE};")
        tlay = QHBoxLayout(topbar)
        tlay.setContentsMargins(16, 0, 16, 0)
        tlay.setSpacing(10)

        title = QLabel("Intelligence Graph")
        title.setFont(QFont("Segoe UI", 17, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        tlay.addWidget(title)

        self.stats_label = QLabel("")
        self.stats_label.setFont(QFont("Segoe UI", 11))
        self.stats_label.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
        tlay.addWidget(self.stats_label)
        tlay.addStretch()

        # Mode toggle
        self._lite_btn = QPushButton("Lite")
        self._lite_btn.setCheckable(True)
        self._lite_btn.setFixedHeight(30)
        self._lite_btn.setFont(QFont("Segoe UI", 11))
        self._lite_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._lite_btn.toggled.connect(self._on_mode_toggle)

        self._pro_btn = QPushButton("Pro")
        self._pro_btn.setCheckable(True)
        self._pro_btn.setChecked(True)
        self._pro_btn.setFixedHeight(30)
        self._pro_btn.setFont(QFont("Segoe UI", 11))
        self._pro_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pro_btn.toggled.connect(lambda v: v and self._switch_mode(True))

        # Intelligence mode — renders the real entity link-graph (typed entities,
        # corroboration, co-occurrence) instead of the source-zone tree.
        self._intel_btn = QPushButton("Intel")
        self._intel_btn.setCheckable(True)
        self._intel_btn.setFixedHeight(30)
        self._intel_btn.setFont(QFont("Segoe UI", 11))
        self._intel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._intel_btn.toggled.connect(self._on_intel_toggle)

        # Persistent Knowledge Graph — everything ONIX has learned across ALL
        # cases (was CLI-only `kg` until now).
        self._kg_btn = QPushButton("KG")
        self._kg_btn.setCheckable(True)
        self._kg_btn.setFixedHeight(30)
        self._kg_btn.setFont(QFont("Segoe UI", 11))
        self._kg_btn.setToolTip("Persistent Knowledge Graph — entities and "
                                "relationships accumulated across every "
                                "investigation (entity-resolved)")
        self._kg_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._kg_btn.toggled.connect(self._on_kg_toggle)

        for btn in (self._lite_btn, self._pro_btn, self._intel_btn, self._kg_btn):
            btn.setStyleSheet(self._mode_style(btn.isChecked()))
        tlay.addWidget(QLabel("Mode:").also(lambda l: l.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;font-size:11px;")) if False else self._make_mode_label())
        tlay.addWidget(self._lite_btn)
        tlay.addWidget(self._pro_btn)
        tlay.addWidget(self._intel_btn)
        tlay.addWidget(self._kg_btn)

        # Grow-the-investigation controls (run off the UI thread).
        self._expand_input = QLineEdit()
        self._expand_input.setPlaceholderText("entity to expand…")
        self._expand_input.setFixedWidth(150)
        self._expand_input.setFixedHeight(30)
        self._expand_input.setStyleSheet(
            f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};"
            f"border-radius:6px;color:{Colors.TEXT_PRIMARY};padding:0 10px;")
        self._expand_input.returnPressed.connect(self._on_expand)
        tlay.addWidget(self._expand_input)

        expand_btn = QPushButton("Expand")
        expand_btn.setFixedHeight(30)
        expand_btn.setFont(QFont("Segoe UI", 11))
        expand_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        expand_btn.setStyleSheet(
            f"background:{Colors.BG_ELEVATED};color:{Colors.TEXT_SECONDARY};"
            f"border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;padding:0 12px;")
        expand_btn.clicked.connect(self._on_expand)
        tlay.addWidget(expand_btn)

        autopilot_btn = QPushButton("Autopilot")
        autopilot_btn.setFixedHeight(30)
        autopilot_btn.setFont(QFont("Segoe UI", 11))
        autopilot_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        autopilot_btn.setStyleSheet(
            f"background:{Colors.ACCENT};color:white;border:none;border-radius:6px;padding:0 12px;")
        autopilot_btn.clicked.connect(self._on_autopilot)
        tlay.addWidget(autopilot_btn)

        add_conn_btn = QPushButton("+ Connection")
        add_conn_btn.setFixedHeight(30)
        add_conn_btn.setFont(QFont("Segoe UI", 11))
        add_conn_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_conn_btn.setStyleSheet(f"background:{Colors.BG_ELEVATED};color:{Colors.TEXT_SECONDARY};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;padding:0 12px;")
        add_conn_btn.clicked.connect(self._add_connection)
        tlay.addWidget(add_conn_btn)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setFixedHeight(30)
        refresh_btn.setFont(QFont("Segoe UI", 11))
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.setStyleSheet(f"background:{Colors.ACCENT};color:white;border:none;border-radius:6px;padding:0 14px;")
        refresh_btn.clicked.connect(self.render_graph)
        tlay.addWidget(refresh_btn)
        outer.addWidget(topbar)

        # ── Main split ───────────────────────────────────────────────────────
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setStyleSheet("QSplitter::handle{background:transparent;}")

        # Graph view
        graph_widget = QWidget()
        graph_widget.setStyleSheet("background:transparent;")
        glay = QVBoxLayout(graph_widget)
        glay.setContentsMargins(0, 0, 0, 0)

        if HAS_WEBENGINE:
            self.web_view = QWebEngineView()
            self.web_view.setStyleSheet("background-color: transparent;")
            glay.addWidget(self.web_view, 1)
        else:
            self.web_view = None
            err = QLabel("PyQt6-WebEngine is required to view the graph.")
            err.setStyleSheet(f"color:{Colors.WARNING};font-size:15px;")
            err.setAlignment(Qt.AlignmentFlag.AlignCenter)
            glay.addWidget(err, 1)
        split.addWidget(graph_widget)

        # Right control panel
        ctrl_scroll = QScrollArea()
        ctrl_scroll.setWidgetResizable(True)
        ctrl_scroll.setFixedWidth(200)
        ctrl_scroll.setStyleSheet(f"QScrollArea{{border:none;border-left:1px solid {Colors.BORDER_SUBTLE};background:{Colors.BG_SECONDARY};}}")

        ctrl = QWidget()
        ctrl.setStyleSheet(f"background:{Colors.BG_SECONDARY};")
        clay = QVBoxLayout(ctrl)
        clay.setContentsMargins(14, 16, 14, 16)
        clay.setSpacing(14)

        # Symbol guide table
        guide = QFrame()
        guide.setStyleSheet(
            f"QFrame{{background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};"
            f"border-radius:6px;}}"
        )
        g_lay = QVBoxLayout(guide)
        g_lay.setContentsMargins(8, 8, 8, 8)
        g_lay.setSpacing(4)

        g_title = QLabel("Symbol Guide")
        g_title.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        g_title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        g_lay.addWidget(g_title)

        _sym_defs = [
            ("⬤", "#06b6d4", "Target"),
            ("⬤", "#8b5cf6", "Zone Hub"),
            ("⬤", "#f43f5e", "Core Influencer"),
            ("⬤", "#94a3b8", "Data Point"),
            ("- -", "#818cf8", "Predicted Link"),
            ("───", "#f59e0b", "Manual Link"),
        ]
        for sym, col, lbl_text in _sym_defs:
            sym_row = QHBoxLayout()
            sym_row.setSpacing(6)
            s = QLabel(sym)
            s.setFont(QFont("Segoe UI", 10))
            s.setStyleSheet(f"color:{col};background:transparent;min-width:22px;")
            sym_row.addWidget(s)
            n = QLabel(lbl_text)
            n.setFont(QFont("Segoe UI", 10))
            n.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};background:transparent;")
            sym_row.addWidget(n, 1)
            g_lay.addLayout(sym_row)

        clay.addWidget(guide)

        sep_guide = QFrame()
        sep_guide.setFixedHeight(1)
        sep_guide.setStyleSheet(f"background:{Colors.BORDER_SUBTLE};")
        clay.addWidget(sep_guide)

        # Zone legend / filters
        leg_title = QLabel("Legend")
        leg_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        leg_title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        clay.addWidget(leg_title)

        self._zone_checkboxes: dict[str, QCheckBox] = {}
        for zone_key, (zone_label, zone_color) in ZONE_STYLES.items():
            row = QHBoxLayout()
            row.setSpacing(6)
            dot = _ColorDot(zone_color)
            row.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
            cb = QCheckBox(zone_label)
            cb.setChecked(True)
            cb.setFont(QFont("Segoe UI", 11))
            cb.setStyleSheet(f"""
                QCheckBox {{
                    color:{Colors.TEXT_SECONDARY};
                    background:transparent;
                    spacing:6px;
                }}
                QCheckBox::indicator {{
                    width:14px;height:14px;
                    border:1px solid {Colors.BORDER_DEFAULT};
                    border-radius:3px;
                    background:{Colors.BG_SURFACE};
                }}
                QCheckBox::indicator:checked {{
                    background:{zone_color};
                    border-color:{zone_color};
                }}
            """)
            cb.toggled.connect(lambda v, z=zone_key: self._toggle_zone(z, v))
            self._zone_checkboxes[zone_key] = cb
            row.addWidget(cb, 1)
            clay.addLayout(row)

        # Separator
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background:{Colors.BORDER_SUBTLE};")
        clay.addWidget(sep)

        # Manual connections list
        conn_title = QLabel("Connections")
        conn_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        conn_title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        clay.addWidget(conn_title)

        self._conn_list_widget = QWidget()
        self._conn_list_widget.setStyleSheet("background:transparent;")
        self._conn_list_lay = QVBoxLayout(self._conn_list_widget)
        self._conn_list_lay.setContentsMargins(0, 0, 0, 0)
        self._conn_list_lay.setSpacing(4)
        clay.addWidget(self._conn_list_widget)

        # ── Node Intelligence panel (Phase 7): searchable entity list with
        #    risk/confidence; select one and pivot (reuses the Expand engine) ──
        sep_ni = QFrame(); sep_ni.setFixedHeight(1)
        sep_ni.setStyleSheet(f"background:{Colors.BORDER_SUBTLE};")
        clay.addWidget(sep_ni)
        ni_title = QLabel("Node Intelligence")
        ni_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        ni_title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        clay.addWidget(ni_title)
        ni_hint = QLabel("Intel mode · click an entity then Pivot")
        ni_hint.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;font-size:10px;")
        clay.addWidget(ni_hint)
        self._node_search = QLineEdit()
        self._node_search.setPlaceholderText("filter entities…")
        self._node_search.setFixedHeight(28)
        self._node_search.setStyleSheet(
            f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};"
            f"border-radius:5px;color:{Colors.TEXT_PRIMARY};padding:0 8px;font-size:11px;")
        self._node_search.textChanged.connect(self._filter_node_panel)
        clay.addWidget(self._node_search)
        self._node_list = QListWidget()
        self._node_list.setFixedHeight(180)
        self._node_list.setStyleSheet(
            f"QListWidget{{background:{Colors.BG_BASE};border:1px solid "
            f"{Colors.BORDER_SUBTLE};border-radius:6px;color:{Colors.TEXT_SECONDARY};"
            "font-size:11px;}")
        self._node_list.itemClicked.connect(self._on_node_selected)
        clay.addWidget(self._node_list)
        self._node_detail = QLabel("—")
        self._node_detail.setWordWrap(True)
        self._node_detail.setStyleSheet(
            f"color:{Colors.TEXT_MUTED};background:transparent;font-size:10px;")
        clay.addWidget(self._node_detail)
        self._pivot_btn = QPushButton("Pivot on selected")
        self._pivot_btn.setFixedHeight(28)
        self._pivot_btn.setStyleSheet(
            f"QPushButton{{background:{Colors.ACCENT};color:white;border:none;"
            f"border-radius:5px;font-size:11px;font-weight:600;}}"
            f"QPushButton:disabled{{background:{Colors.BG_ELEVATED};color:{Colors.TEXT_DISABLED};}}")
        self._pivot_btn.setEnabled(False)
        self._pivot_btn.clicked.connect(self._pivot_selected)
        clay.addWidget(self._pivot_btn)
        self._node_panel_data: list[dict] = []

        clay.addStretch()

        # Predictive edges note
        pred_note = QLabel("— — Predictive link")
        pred_note.setFont(QFont("Segoe UI", 10))
        pred_note.setStyleSheet(f"color:#818cf8;background:transparent;")
        clay.addWidget(pred_note)

        ctrl_scroll.setWidget(ctrl)
        split.addWidget(ctrl_scroll)
        split.setSizes([9999, 200])

        outer.addWidget(split, 1)
        self.render_graph()

    def _make_mode_label(self):
        lbl = QLabel("Mode:")
        lbl.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;font-size:11px;")
        return lbl

    def _mode_style(self, active: bool) -> str:
        if active:
            return f"background:{Colors.ACCENT};color:white;border:none;border-radius:6px;padding:0 12px;"
        return f"background:transparent;color:{Colors.TEXT_MUTED};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;padding:0 12px;"

    def _on_mode_toggle(self, v: bool):
        if v:
            self._switch_mode(False)

    def _switch_mode(self, pro: bool):
        self._pro_mode = pro
        self._lite_btn.setChecked(not pro)
        self._pro_btn.setChecked(pro)
        self._lite_btn.setStyleSheet(self._mode_style(not pro))
        self._pro_btn.setStyleSheet(self._mode_style(pro))
        self.render_graph()

    def _toggle_zone(self, zone: str, visible: bool):
        self._zone_filters[zone] = visible
        self.render_graph()

    def _add_connection(self):
        dlg = _AddConnectionDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            frm, to, rel = dlg.get_data()
            if frm and to:
                self._manual_connections.append((frm, to, rel))
                self._refresh_conn_list()
                self.render_graph()

    def _refresh_conn_list(self):
        while self._conn_list_lay.count():
            item = self._conn_list_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for i, (frm, to, rel) in enumerate(self._manual_connections):
            row = QHBoxLayout()
            txt = QLabel(f"{frm} → {to}" + (f"\n{rel}" if rel else ""))
            txt.setFont(QFont("Segoe UI", 9))
            txt.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};background:transparent;")
            row.addWidget(txt, 1)
            del_btn = QPushButton("×")
            del_btn.setFixedSize(18, 18)
            del_btn.setStyleSheet(f"background:transparent;color:{Colors.DANGER_TEXT};border:none;font-size:12px;")
            del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            idx = i
            del_btn.clicked.connect(lambda _, j=idx: self._remove_connection(j))
            row.addWidget(del_btn)
            w = QWidget()
            w.setStyleSheet("background:transparent;")
            w.setLayout(row)
            self._conn_list_lay.addWidget(w)

    def _remove_connection(self, idx: int):
        if 0 <= idx < len(self._manual_connections):
            self._manual_connections.pop(idx)
            self._refresh_conn_list()
            self.render_graph()

    def update_graph_data(self, target: str, results: list):
        self.target = target or "Target"
        self.current_results = results or []
        self.render_graph()

    def set_correlation(self, fusion: dict):
        """Feed the graph with cross-confirmed entities from the fusion layer.

        Each cross-confirmed identifier becomes a high-confidence node linked to
        the target, so the graph reflects the *correlated* picture, not just raw
        hits. Re-runnable: prior fusion nodes are replaced, not duplicated.
        """
        if not fusion:
            return
        cat_map = {"name": "person", "email": "email", "username": "social",
                   "phone": "phone", "image (pHash)": "image"}
        # Drop any previously injected fusion nodes.
        self.current_results = [r for r in self.current_results
                                if r.get("verification") != "cross_confirmed"]
        for ident in fusion.get("confirmed_identifiers", []):
            self.current_results.append({
                "source": f"Confirmed ({ident.get('sources', 0)}×)",
                "title": f"{ident.get('type', '')}: {ident.get('value', '')}",
                "status": "found",
                "confidence": min(99, int(ident.get("sources", 1)) * 30 + 40),
                "category": cat_map.get(ident.get("type", ""), "person"),
                "verification": "cross_confirmed",
            })
        self.render_graph()

    def set_graph_html(self, html_content: str):
        if HAS_WEBENGINE:
            self.web_view.setHtml(html_content)

    def update_stats(self, nodes: int, edges: int, components: int):
        self.stats_label.setText(f"{nodes} nodes | {edges} edges | {components} groups")

    def render_graph(self):
        if not HAS_WEBENGINE or self.web_view is None:
            return

        self._render_token += 1
        token = self._render_token

        if getattr(self, "_kg_mode", False):
            self._render_kg(token)          # persistent KG needs no search
            return

        if not self.current_results:
            self.web_view.setHtml(self._empty_html())
            self.update_stats(0, 0, 0)
            return

        if self._intel_mode:
            self._render_intel(token)
            return

        if not self._pro_mode:
            self._render_lite(token)
            return

        try:
            import networkx as nx
            from pyvis.network import Network

            usable = [
                r for r in self.current_results
                if r.get("status") in {"found", "unknown", "unverified", "candidate"}
                and r.get("category") != "execution_summary"
                and self._zone_filters.get(self._zone_for(r), True)
            ]
            usable = sorted(
                usable,
                key=lambda r: float(r.get("confidence") or r.get("normalized_confidence") or 0),
                reverse=True,
            )[: self.MAX_RESULTS]
            simplified = len(usable) > 40

            G = nx.Graph()
            target_id = "target"
            G.add_node(target_id, label=self.target)

            zone_nodes: dict[str, bool] = {}
            zone_counts: dict[str, int] = {}
            for idx, result in enumerate(usable):
                zone = self._zone_for(result)
                zone_id = f"zone:{zone}"
                zone_counts[zone_id] = zone_counts.get(zone_id, 0) + 1
                if zone_id not in zone_nodes:
                    G.add_node(zone_id, label=ZONE_STYLES[zone][0])
                    G.add_edge(target_id, zone_id)
                    zone_nodes[zone_id] = True

                if simplified and zone_counts[zone_id] > self.MAX_LEAF_PER_ZONE:
                    continue

                source = result.get("source") or "Unknown"
                title = result.get("title") or source
                result_id = f"result:{idx}"
                G.add_node(result_id, label=f"{source}\n{self._short(title, 18)}")
                G.add_edge(zone_id, result_id)

            predictions = []
            influencer_map = {}
            if G.number_of_nodes() <= self.PREDICTIVE_NODE_LIMIT:
                profiler = GraphCentralityProfiler(G)
                rankings = profiler.profile_influencers()
                influencer_map = {item["node"]: item for item in rankings}
                link_analyzer = PredictiveLinkAnalyzer(G)
                predictions = link_analyzer.predict_links(threshold=0.35)

            net = Network(height="100%", width="100%", bgcolor="#0f172a", font_color="white", directed=False)

            for node in G.nodes():
                label = G.nodes[node].get("label", str(node))
                color = "#94a3b8"
                size = 14
                
                if node == "target":
                    color = "#06b6d4"
                    size = 34
                elif node.startswith("zone:"):
                    zone_key = node.split(":")[1]
                    color = ZONE_STYLES.get(zone_key, ("Other", "#94a3b8"))[1]
                    size = 24
                else:
                    # Inherit color from zone parent
                    neighbors = list(G.neighbors(node))
                    for n in neighbors:
                        if n.startswith("zone:"):
                            zone_key = n.split(":")[1]
                            color = ZONE_STYLES.get(zone_key, ("Other", "#94a3b8"))[1]
                            break
                    size = 16

                # Apply centrality indicators
                node_inf = influencer_map.get(node)
                title_tooltip = label
                if node_inf:
                    title_tooltip = (
                        f"Entity: {label}\n"
                        f"Network Rank: #{node_inf['rank']} | Influence: {node_inf['influence_pct']}%\n"
                        f"Degree Centrality: {node_inf['degree_centrality']:.3f}\n"
                        f"Betweenness Centrality: {node_inf['betweenness_centrality']:.3f}"
                    )
                    # Glow Core Influencers red
                    if node_inf.get("is_core_influencer") and node != "target":
                        color = "#f43f5e"
                        size = size * 1.5
                        title_tooltip += "\n🔥 CORE INFLUENCER / NETWORK NODE"

                net.add_node(node, label=label, title=html.escape(title_tooltip), color=color, size=size, shape="dot")

            # 6. Add static edges
            for u, v in G.edges():
                net.add_edge(u, v, color="#334155")

            # 7. Add predictive relationships as dashed purple edges
            for pred in predictions:
                net.add_edge(
                    pred["node_a"],
                    pred["node_b"],
                    color="#818cf8",
                    width=2,
                    dashes=True,
                    title=html.escape(
                        f"PREDICTIVE RELATIONSHIP ({pred['confidence_pct']}% Confidence)\n"
                        f"Topological Closeness: {pred['jaccard_score']:.2f}\n"
                        f"Reason: {pred['reason']}"
                    )
                )

            # 8. Manual connections
            for frm, to, rel in self._manual_connections:
                for node_id in (frm, to):
                    if node_id not in [G.nodes[n].get("label") for n in G.nodes()]:
                        net.add_node(node_id, label=node_id, color="#f59e0b", size=18, shape="dot")
                net.add_edge(frm, to, color="#f59e0b", width=2, dashes=False,
                             title=html.escape(rel or f"{frm} → {to}"))

            net.set_options("""
            var options = {
              "nodes": { "font": { "size": 12, "face": "Segoe UI" } },
              "edges": { "smooth": false },
              "physics": {
                "enabled": true,
                "solver": "barnesHut",
                "barnesHut": {
                  "gravitationalConstant": -12000,
                  "centralGravity": 0.25,
                  "springLength": 120,
                  "springConstant": 0.04,
                  "damping": 0.55,
                  "avoidOverlap": 0.2
                },
                "stabilization": { "enabled": true, "iterations": 80, "updateInterval": 25 },
                "maxVelocity": 20,
                "minVelocity": 0.4
              },
              "interaction": { "hover": true, "tooltipDelay": 120, "hideEdgesOnDrag": true }
            }
            """)

            temp_path = os.path.join(tempfile.gettempdir(), "onix_relationship_graph.html")
            net.save_graph(temp_path)
            if token != self._render_token:
                return
            with open(temp_path, "r", encoding="utf-8") as f:
                self.web_view.setHtml(_fullbleed(f.read()))
            trimmed = len(self.current_results) - len(usable)
            suffix = f" | trimmed {trimmed}" if trimmed > 0 else ""
            if simplified:
                suffix += " | simplified view"
            self.update_stats(
                G.number_of_nodes(),
                G.number_of_edges() + len(predictions),
                len(zone_nodes),
            )
            self.stats_label.setText(self.stats_label.text() + suffix)

        except Exception as e:
            logger.exception("Graph rendering failed: %s", e)
            self.web_view.setHtml(self._error_html(str(e)))

    def _on_intel_toggle(self, on: bool):
        self._intel_mode = on
        self._intel_btn.setStyleSheet(self._mode_style(on))
        self.render_graph()

    def _on_kg_toggle(self, on: bool):
        self._kg_mode = on
        self._kg_btn.setStyleSheet(self._mode_style(on))
        self.render_graph()

    def _render_kg(self, token: int):
        """Render the persistent cross-case Knowledge Graph (~/.onix)."""
        try:
            from pyvis.network import Network

            from core.intelligence.knowledge_graph import KnowledgeGraph
            kg = KnowledgeGraph()
            view = kg.to_view(max_nodes=250)
            if not view["nodes"]:
                self.web_view.setHtml(self._empty_html())
                self.stats_label.setText(
                    "Knowledge Graph is empty — run an autopilot/batch or "
                    "`kg ingest` and it fills up across cases.")
                return

            net = Network(height="100%", width="100%", bgcolor="#0f172a",
                          font_color="white", directed=False)
            for n in view["nodes"]:
                net.add_node(n["id"], label=n["label"],
                             title=html.escape(str(n.get("title", ""))),
                             color=n.get("color", "#94a3b8"),
                             size=n.get("size", 14), shape="dot")
            for e in view["edges"]:
                net.add_edge(e["from"], e["to"], color="#334155",
                             value=e.get("weight", 1))
            net.set_options("""
            var options = {
              "nodes": { "font": { "size": 12, "face": "Segoe UI" } },
              "edges": { "smooth": false, "color": { "opacity": 0.5 } },
              "physics": { "solver": "barnesHut",
                "barnesHut": { "gravitationalConstant": -14000,
                               "centralGravity": 0.3, "springLength": 130,
                               "springConstant": 0.04, "damping": 0.6,
                               "avoidOverlap": 0.3 },
                "stabilization": { "enabled": true, "iterations": 90 } },
              "interaction": { "hover": true, "tooltipDelay": 120 }
            }
            """)
            temp_path = os.path.join(tempfile.gettempdir(), "onix_kg_graph.html")
            net.save_graph(temp_path)
            if token != self._render_token:
                return
            with open(temp_path, "r", encoding="utf-8") as f:
                self.web_view.setHtml(_fullbleed(f.read()))
            st = kg.stats()
            self.update_stats(st.get("entities", 0), st.get("relationships", 0),
                              st.get("communities", 0))
            self.stats_label.setText(
                self.stats_label.text()
                + f" | persistent memory across {len(st.get('cases', []))} case(s)")
        except Exception as e:
            logger.exception("KG rendering failed: %s", e)
            self.web_view.setHtml(self._error_html(str(e)))

    def _guess_type(self, q: str) -> str:
        q = (q or "").strip()
        if "@" in q and "." in q.split("@")[-1]:
            return "email"
        if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", q):
            return "ip"
        if re.match(r"^(bc1[a-z0-9]{20,}|0x[0-9a-fA-F]{40}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})$", q):
            return "crypto"
        if "." in q and " " not in q:
            return "domain"
        if " " in q:
            return "person"
        return "username"

    def _on_expand(self):
        q = self._expand_input.text().strip()
        if q:
            self._start_graph_job(self._guess_type(q), q, autopilot=False)

    # ── Node Intelligence panel (Phase 7) ──────────────────────────────────
    _RISK_COLOR = {"high": "#f43f5e", "elevated": "#f59e0b", "low": "#64748b"}

    def _populate_node_panel(self, nodes: list[dict]):
        """Fill the entity list with risk/confidence from build_graph_view."""
        if not hasattr(self, "_node_list"):
            return
        # most-connected / corroborated first, target on top
        self._node_panel_data = sorted(
            nodes, key=lambda n: (not n.get("is_target"),
                                  -n.get("confidence", 0), -n.get("source_count", 0)))
        self._render_node_list(self._node_search.text() if hasattr(self, "_node_search") else "")

    def _render_node_list(self, needle: str = ""):
        self._node_list.clear()
        needle = (needle or "").strip().lower()
        for n in self._node_panel_data:
            label = n.get("label", "")
            if needle and needle not in label.lower():
                continue
            risk = n.get("risk", "low")
            star = "★ " if n.get("is_target") else ""
            item = QListWidgetItem(
                f"{star}{label}\n   {n.get('type','?')} · risk {risk} · "
                f"conf {n.get('confidence',0)}% · {n.get('source_count',0)} src")
            item.setForeground(QColor(self._RISK_COLOR.get(risk, "#94a3b8")))
            item.setData(Qt.ItemDataRole.UserRole, label)
            self._node_list.addItem(item)

    def _filter_node_panel(self, text: str):
        if hasattr(self, "_node_panel_data"):
            self._render_node_list(text)

    def _on_node_selected(self, item):
        self._pivot_btn.setEnabled(True)
        label = item.data(Qt.ItemDataRole.UserRole) or ""
        n = next((x for x in self._node_panel_data if x.get("label") == label), {})
        ev = ", ".join(n.get("evidence", [])[:6])
        self._node_detail.setText(
            f"{label} — {n.get('type','?')} · risk {n.get('risk','?')} · "
            f"confidence {n.get('confidence',0)}%\nsources: {ev or '—'}")

    def _pivot_selected(self):
        """Click-to-pivot: expand the graph on the selected entity (reuses the
        Expand engine — expand_entity on a background thread)."""
        items = self._node_list.selectedItems()
        if not items:
            return
        entity = items[0].data(Qt.ItemDataRole.UserRole) or ""
        if entity:
            self._expand_input.setText(entity)
            self._on_expand()

    def _on_autopilot(self):
        q = self._expand_input.text().strip() or (self.target if self.target != "Target" else "")
        if q:
            self._start_graph_job(self._guess_type(q), q, autopilot=True)

    def _start_graph_job(self, search_type: str, query: str, autopilot: bool):
        if getattr(self, "_graph_worker", None) is not None and self._graph_worker.isRunning():
            return
        self.stats_label.setText(("Autopilot: " if autopilot else "Expanding: ") + f"{query} …")
        self._graph_worker = _GraphJobWorker(search_type, query, autopilot)
        self._graph_worker.done.connect(self._on_graph_job_done)
        self._graph_worker.start()

    def _on_graph_job_done(self, rows: list):
        if rows:
            seen = {(r.get("source"), r.get("title")) for r in self.current_results
                    if isinstance(r, dict)}
            for r in rows:
                if isinstance(r, dict) and (r.get("source"), r.get("title")) not in seen:
                    self.current_results.append(r)
            if not self._intel_mode:
                self._intel_mode = True
                self._intel_btn.setChecked(True)
                self._intel_btn.setStyleSheet(self._mode_style(True))
        self.render_graph()

    def _render_intel(self, token: int):
        """Render the real entity link-graph (typed entities + corroboration +
        co-occurrence) via pyvis — the headless ``graph_view`` made visual."""
        if not HAS_WEBENGINE or self.web_view is None:
            return
        try:
            from pyvis.network import Network

            from core.intelligence.graph_view import build_graph_view
            view = build_graph_view(self.target, None, self.current_results)
            self._populate_node_panel(view["nodes"])
            if not view["nodes"]:
                self.web_view.setHtml(self._empty_html())
                self.update_stats(0, 0, 0)
                return

            net = Network(height="100%", width="100%", bgcolor="#0f172a",
                          font_color="white", directed=False)
            for n in view["nodes"]:
                net.add_node(n["id"], label=n["label"], title=html.escape(n["title"]),
                             color=n["color"], size=n["size"], shape="dot",
                             borderWidth=3 if n["corroborated"] else 1)
            for e in view["edges"]:
                net.add_edge(e["from"], e["to"], color="#334155", value=e.get("weight", 1))
            net.set_options("""
            var options = {
              "nodes": { "font": { "size": 12, "face": "Segoe UI" } },
              "edges": { "smooth": false, "color": { "opacity": 0.5 } },
              "physics": { "solver": "barnesHut",
                "barnesHut": { "gravitationalConstant": -14000, "centralGravity": 0.3,
                               "springLength": 130, "springConstant": 0.04, "damping": 0.6,
                               "avoidOverlap": 0.3 },
                "stabilization": { "enabled": true, "iterations": 90 } },
              "interaction": { "hover": true, "tooltipDelay": 120 }
            }
            """)
            temp_path = os.path.join(tempfile.gettempdir(), "onix_intel_graph.html")
            net.save_graph(temp_path)
            if token != self._render_token:
                return
            with open(temp_path, "r", encoding="utf-8") as f:
                self.web_view.setHtml(_fullbleed(f.read()))
            st = view["stats"]
            self.update_stats(st.get("entities", 0), st.get("relationships", 0),
                              st.get("clusters", 0))
            top = ", ".join(p["entity"] for p in view["pivot_priorities"][:4])
            if top:
                self.stats_label.setText(self.stats_label.text() + f" | pivots: {top}")
        except Exception as e:
            logger.exception("Intel graph rendering failed: %s", e)
            self.web_view.setHtml(self._error_html(str(e)))

    def _render_lite(self, token: int):
        """Render a static SVG-style HTML graph without pyvis (lite mode)."""
        usable = [
            r for r in self.current_results
            if r.get("status") in {"found", "candidate"}
            and self._zone_filters.get(self._zone_for(r), True)
        ][:40]
        zones: dict[str, list[dict]] = {}
        for r in usable:
            z = self._zone_for(r)
            zones.setdefault(z, []).append(r)

        rows_html = ""
        for zone, results in zones.items():
            color = ZONE_STYLES.get(zone, ("Other", "#94a3b8"))[1]
            label = ZONE_STYLES.get(zone, ("Other", "#94a3b8"))[0]
            items = "".join(
                f'<div style="background:#1e293b;border-left:3px solid {color};border-radius:4px;padding:6px 10px;margin:3px 0;font-size:11px;">'
                f'{html.escape(r.get("source","?"))} — {html.escape((r.get("title") or "")[:40])}'
                f'</div>'
                for r in results[:8]
            )
            rows_html += f"""
            <div style="margin-bottom:16px;">
              <div style="color:{color};font-weight:bold;font-size:13px;margin-bottom:4px;">{label} ({len(results)})</div>
              {items}
            </div>"""

        self.web_view.setHtml(f"""
        <html><body style="background:#0f172a;color:#cbd5e1;font-family:Segoe UI;padding:20px;">
        <h3 style="color:#06b6d4;margin-bottom:16px;">{html.escape(self.target)} — Lite View</h3>
        {rows_html or '<p style="color:#64748b;">No results to display.</p>'}
        </body></html>
        """)
        self.update_stats(len(usable), 0, len(zones))

    def _zone_for(self, result: dict) -> str:
        source = (result.get("source") or "").lower()
        category = (result.get("category") or "").lower()
        if "local" in source or "local" in category:
            return "local"
        if any(key in source for key in ["openstreetmap", "geo", "location", "map"]):
            return "geo"
        if any(key in source for key in ["hibp", "breach", "dns", "spf", "dmarc", "whois", "virustotal"]):
            return "security"
        if any(key in source for key in ["image", "tineye", "lens", "yandex"]):
            return "image"
        if any(key in source for key in ["facebook", "instagram", "twitter", "x/", "linkedin", "github", "reddit", "tiktok", "telegram"]):
            return "social"
        if result.get("url"):
            return "web"
        return "other"

    def _short(self, text: str, max_len: int) -> str:
        return text if len(text) <= max_len else text[: max_len - 1] + "..."

    def _empty_html(self):
        return f"""
        <html><body style="background:{Colors.BG_DARK}; color:{Colors.TEXT_SECONDARY}; display:flex; align-items:center; justify-content:center; height:100vh; font-family:Segoe UI;">
        <h2>No graph data yet. Run a search first.</h2>
        </body></html>
        """

    def _error_html(self, message: str):
        safe = html.escape(message)
        return f"""
        <html><body style="background:{Colors.BG_DARK}; color:{Colors.ERROR}; font-family:Segoe UI; padding:24px;">
        <h2>Graph render error</h2><p>{safe}</p>
        </body></html>
        """
