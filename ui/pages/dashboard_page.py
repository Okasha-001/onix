"""
ONIX — Dashboard Page
Overview with GitHub-style activity graph, stats, quick actions, and recent sessions.
"""
import sys
import platform as plat
import math
from datetime import datetime, timedelta
from collections import defaultdict

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGridLayout,
    QScrollArea, QFrame, QPushButton, QSizePolicy,
)
from PyQt6.QtCore import Qt, pyqtSignal, QRect, QPoint, QTimer
from PyQt6.QtGui import (
    QFont, QPainter, QColor, QPen, QBrush, QPainterPath, QLinearGradient,
)

from ui.styles.colors import Colors
from ui.styles.layout import apply_scroll_content_layout, RADIUS_MD, RADIUS_LG, SPACE_3
from ui.styles.components import (
    Badge, Card, EmptyState, Icon, PageHeader, SegmentedControl, icon_chip,
)
from ui.widgets.stat_card import StatCard


class _QuickActionTile(QFrame):
    """Clickable action tile: tinted icon chip + title + one-line description."""

    clicked = pyqtSignal(str)

    def __init__(self, label: str, description: str, icon: str,
                 action_id: str, accent: str, parent=None):
        super().__init__(parent)
        self._action_id = action_id
        self.setObjectName("QuickTile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            f"QFrame#QuickTile {{ background:{Colors.BG_SECONDARY};"
            f" border:1px solid {Colors.BORDER_DEFAULT}; border-radius:{RADIUS_LG}px; }}"
            f"QFrame#QuickTile:hover {{ border-color:{accent}; background:{Colors.BG_SURFACE}; }}"
        )
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 12, 14, 12)
        row.setSpacing(12)

        row.addWidget(icon_chip(icon, accent, box=34, icon_size=18))

        col = QVBoxLayout()
        col.setSpacing(2)
        t = QLabel(label)
        t.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
        t.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent; border:none;")
        col.addWidget(t)
        d = QLabel(description)
        d.setFont(QFont("Segoe UI", 10))
        d.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent; border:none;")
        col.addWidget(d)
        row.addLayout(col, 1)

        arrow = QLabel("")
        arrow.setFont(QFont("Segoe UI", 13))
        arrow.setStyleSheet(f"color:{Colors.TEXT_DISABLED}; background:transparent; border:none;")
        row.addWidget(arrow)

    def mousePressEvent(self, event):
        self.clicked.emit(self._action_id)
        super().mousePressEvent(event)


class _ActivityGraph(QWidget):
    """GitHub contribution-style activity heatmap with 52 weeks."""

    cell_clicked = pyqtSignal(str, int)  # date, count

    def __init__(self, parent=None):
        super().__init__(parent)
        self._data: dict[str, int] = {}
        self._cell_size = 12
        self._gap = 3
        self._hover_date = None
        self.setMinimumHeight(110)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(110)

    def set_data(self, data: dict[str, int]):
        self._data = data
        self.update()

    def _color_for_count(self, count: int) -> QColor:
        if count == 0:
            return QColor(Colors.BG_SURFACE)
        elif count == 1:
            return QColor(Colors.ACCENT_BORDER)
        elif count <= 3:
            return QColor(Colors.ACCENT).darker(110)
        elif count <= 6:
            return QColor(Colors.ACCENT)
        else:
            return QColor(Colors.SUCCESS_TEXT)

    def _get_cells(self):
        today = datetime.now().date()
        # Start from 52 weeks ago, beginning of that week
        start = today - timedelta(days=today.weekday() + 52 * 7)
        cells = []
        d = start
        while d <= today:
            cells.append(d)
            d += timedelta(days=1)
        return cells

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        cs = self._cell_size
        gap = self._gap
        step = cs + gap
        margin_left = 28
        margin_top = 22

        # Month labels
        cells = self._get_cells()
        p.setFont(QFont("Segoe UI", 9))
        p.setPen(QColor(Colors.TEXT_DISABLED))
        prev_month = None
        for i, d in enumerate(cells):
            week = i // 7
            if d.month != prev_month:
                x = margin_left + week * step
                p.drawText(x, margin_top - 6, d.strftime("%b"))
                prev_month = d.month

        # Day labels
        days = ["M", "", "W", "", "F", "", ""]
        for i, day_lbl in enumerate(days):
            if day_lbl:
                y = margin_top + i * step + cs
                p.drawText(4, y, day_lbl)

        # Draw cells
        for i, d in enumerate(cells):
            week = i // 7
            dow = i % 7
            x = margin_left + week * step
            y = margin_top + dow * step
            count = self._data.get(d.isoformat(), 0)
            color = self._color_for_count(count)

            if self._hover_date == d.isoformat():
                p.setPen(QPen(QColor(Colors.TEXT_PRIMARY), 1.5))
            else:
                p.setPen(Qt.PenStyle.NoPen)

            p.setBrush(QBrush(color))
            p.drawRoundedRect(x, y, cs, cs, 2, 2)

        p.end()

    def mouseMoveEvent(self, event):
        cs = self._cell_size
        gap = self._gap
        step = cs + gap
        margin_left = 28
        margin_top = 22

        cells = self._get_cells()
        pos = event.pos()
        for i, d in enumerate(cells):
            week = i // 7
            dow = i % 7
            x = margin_left + week * step
            y = margin_top + dow * step
            if QRect(x, y, cs, cs).contains(pos):
                count = self._data.get(d.isoformat(), 0)
                self._hover_date = d.isoformat()
                self.setToolTip(f"{d.strftime('%B %d, %Y')}: {count} searches")
                self.update()
                return
        self._hover_date = None
        self.update()

    def mousePressEvent(self, event):
        if self._hover_date:
            count = self._data.get(self._hover_date, 0)
            self.cell_clicked.emit(self._hover_date, count)


class _CurveChart(QWidget):
    """Smooth curve chart for search activity trend."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._values: list[int] = []
        self._labels: list[str] = []
        self.setMinimumHeight(80)
        self.setFixedHeight(80)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_data(self, values: list[int], labels: list[str]):
        self._values = values
        self._labels = labels
        self.update()

    def paintEvent(self, event):
        if len(self._values) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        pad = 10
        max_v = max(self._values) or 1
        n = len(self._values)

        def px(i):
            return pad + i * (w - 2 * pad) / (n - 1)

        def py(v):
            return h - pad - (v / max_v) * (h - 2 * pad)

        # Gradient fill
        path = QPainterPath()
        path.moveTo(px(0), h)
        path.lineTo(px(0), py(self._values[0]))
        for i in range(1, n):
            cx = (px(i - 1) + px(i)) / 2
            path.cubicTo(cx, py(self._values[i - 1]), cx, py(self._values[i]), px(i), py(self._values[i]))
        path.lineTo(px(n - 1), h)
        path.closeSubpath()

        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0, QColor(Colors.ACCENT + "60"))
        grad.setColorAt(1, QColor(Colors.ACCENT + "08"))
        p.fillPath(path, grad)

        # Line
        line_path = QPainterPath()
        line_path.moveTo(px(0), py(self._values[0]))
        for i in range(1, n):
            cx = (px(i - 1) + px(i)) / 2
            line_path.cubicTo(cx, py(self._values[i - 1]), cx, py(self._values[i]), px(i), py(self._values[i]))

        p.setPen(QPen(QColor(Colors.ACCENT), 2.0))
        p.drawPath(line_path)

        # Dots
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(Colors.ACCENT)))
        for i in range(n):
            p.drawEllipse(int(px(i)) - 3, int(py(self._values[i])) - 3, 6, 6)

        p.end()


class DashboardPage(QWidget):
    """Dashboard with overview stats, activity graph, recent sessions, and quick actions."""

    quick_action_clicked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._recent_items = []
        self._activity_data: dict[str, int] = {}
        self._setup_ui()

    def _setup_ui(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        # Vertical dashboard — never scroll sideways (content reflows to width
        # even when the Nota panel narrows the centre column).
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        content = QWidget()
        layout = QVBoxLayout(content)
        apply_scroll_content_layout(layout)
        layout.setSpacing(20)

        # ─── Page header ────────────────────────────
        now = datetime.now().strftime("%A, %B %d %Y")
        header = PageHeader("Command Center", f"{now}  ·  Open-Source Intelligence Platform")
        header.add_action(Badge("ONLINE", "success", dot=True))
        layout.addWidget(header)

        # ─── Stats Grid ──────────────────────────────
        stats_grid = QGridLayout()
        stats_grid.setSpacing(12)
        for col in range(4):
            stats_grid.setColumnStretch(col, 1)

        self._stat_searches = StatCard(
            "Searches", "0", "Total queries",
            icon="search", accent_color=Colors.ACCENT,
        )
        self._stat_results = StatCard(
            "Results", "0", "Across all sources",
            icon="list", accent_color=Colors.INFO_TEXT,
        )
        self._stat_entities = StatCard(
            "Entities", "0", "People, places, orgs",
            icon="nodes", accent_color=Colors.SUCCESS_TEXT,
        )
        self._stat_reports = StatCard(
            "Reports", "0", "Exports generated",
            icon="document", accent_color=Colors.WARNING_TEXT,
        )
        for col, card in enumerate([
            self._stat_searches, self._stat_results,
            self._stat_entities, self._stat_reports,
        ]):
            stats_grid.addWidget(card, 0, col)
        layout.addLayout(stats_grid)

        # ─── Activity Graph ──────────────────────────
        activity_section = self._create_section("Activity")
        graph_container = QWidget()
        graph_container.setStyleSheet("background:transparent;")
        gc_layout = QVBoxLayout(graph_container)
        gc_layout.setContentsMargins(0, 0, 0, 0)
        gc_layout.setSpacing(8)

        self._activity_graph = _ActivityGraph()
        self._activity_graph.cell_clicked.connect(self._on_activity_cell_clicked)
        gc_layout.addWidget(self._activity_graph)

        # Legend
        leg_row = QHBoxLayout()
        leg_row.addStretch()
        leg_row.addWidget(QLabel("Less"))
        for count in [0, 1, 3, 6, 10]:
            dot = QLabel("■")
            dot.setFont(QFont("Segoe UI", 12))
            color = self._activity_graph._color_for_count(count).name()
            dot.setStyleSheet(f"color:{color}; background:transparent;")
            leg_row.addWidget(dot)
        leg_row.addWidget(QLabel("More"))
        for w in [leg_row.itemAt(i).widget() for i in range(leg_row.count()) if leg_row.itemAt(i).widget()]:
            w.setStyleSheet(w.styleSheet() + f" color:{Colors.TEXT_MUTED}; font-size:11px;")
        gc_layout.addLayout(leg_row)

        activity_section.layout().addWidget(graph_container)
        layout.addWidget(activity_section)

        # ─── Search Trend Chart ──────────────────────
        trend_section = self._create_section("Search Trend (last 30 days)")
        self._curve_chart = _CurveChart()
        trend_section.layout().addWidget(self._curve_chart)
        layout.addWidget(trend_section)

        # ─── Quick Actions ───────────────────────────
        actions_section = self._create_section("Quick Actions")
        actions_layout = QGridLayout()
        actions_layout.setSpacing(10)
        for col in range(3):
            actions_layout.setColumnStretch(col, 1)

        quick_actions = [
            ("Username Lookup", "Find accounts by handle", "search", "search_username", Colors.ACCENT),
            ("Person Search", "Name → profiles & records", "user", "search_person", Colors.WARNING_TEXT),
            ("Domain Analysis", "DNS, subdomains, WHOIS", "globe", "search_domain", Colors.INFO_TEXT),
            ("Email Lookup", "Breaches & linked accounts", "mail", "search_email", Colors.SUCCESS_TEXT),
            ("Phone Lookup", "Carrier & linked accounts", "phone", "search_phone", Colors.ACCENT_PURPLE_LIGHT),
            ("Browse Datasets", "Search local datasets", "database", "open_datasets", Colors.TEXT_SECONDARY),
        ]
        for i, (label, desc, icon, action_id, color) in enumerate(quick_actions):
            tile = _QuickActionTile(label, desc, icon, action_id, color)
            tile.clicked.connect(self.quick_action_clicked.emit)
            actions_layout.addWidget(tile, i // 3, i % 3)

        actions_section.layout().addLayout(actions_layout)
        layout.addWidget(actions_section)

        # ─── Recent Sessions ─────────────────────────
        recent_section = self._create_section("Recent Sessions")
        self._activity_layout = QVBoxLayout()
        self._activity_layout.setSpacing(6)
        self._empty_activity = QLabel("No searches yet — start your first investigation.")
        self._empty_activity.setFont(QFont("Segoe UI", 12))
        self._empty_activity.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent; border:none;")
        self._empty_activity.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._activity_layout.addWidget(self._empty_activity)
        recent_section.layout().addLayout(self._activity_layout)
        layout.addWidget(recent_section)

        # ─── System Info ─────────────────────────────
        sys_section = self._create_section("System")
        sys_grid = QGridLayout()
        sys_grid.setSpacing(8)
        sys_items = [
            ("Platform", f"{plat.system()} {plat.release()}"),
            ("Python", f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"),
            ("NLP Engine", "spaCy"),
            ("Database", "SQLite"),
        ]
        for i, (k, v) in enumerate(sys_items):
            kl = QLabel(k)
            kl.setFont(QFont("Segoe UI", 11))
            kl.setStyleSheet(f"color:{Colors.TEXT_SECONDARY}; background:transparent; border:none;")
            vl = QLabel(v)
            vl.setFont(QFont("Segoe UI", 11, QFont.Weight.Medium))
            vl.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent; border:none;")
            sys_grid.addWidget(kl, i // 2, (i % 2) * 2)
            sys_grid.addWidget(vl, i // 2, (i % 2) * 2 + 1)
        sys_section.layout().addLayout(sys_grid)
        layout.addWidget(sys_section)

        layout.addStretch()
        scroll.setWidget(content)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        main_layout.addWidget(scroll, 1)

    # ═══════════════════════════════════════════
    # Public API
    # ═══════════════════════════════════════════

    def set_stats(self, searches=0, results=0, entities=0, reports=0):
        self._stat_searches.update_value(str(searches))
        self._stat_results.update_value(str(results))
        self._stat_entities.update_value(str(entities))
        self._stat_reports.update_value(str(reports))

    def update_stats(self, searches=None, results=None, entities=None, reports=None):
        if searches is not None:
            self._stat_searches.update_value(str(searches))
        if results is not None:
            self._stat_results.update_value(str(results))
        if entities is not None:
            self._stat_entities.update_value(str(entities))
        if reports is not None:
            self._stat_reports.update_value(str(reports))

    def set_recent_activity(self, history: list[dict]):
        """Populate recent sessions and activity graph from DB history."""
        while self._activity_layout.count() > 0:
            child = self._activity_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if not history:
            empty = QLabel("No searches yet — start your first investigation.")
            empty.setFont(QFont("Segoe UI", 12))
            empty.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent; border:none;")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._activity_layout.addWidget(empty)
            self._activity_graph.set_data({})
            return

        # Build activity heatmap data
        activity: dict[str, int] = defaultdict(int)
        trend_by_day: dict[str, int] = defaultdict(int)
        for entry in history:
            date_str = entry.get("date", "")
            try:
                d = datetime.strptime(date_str[:10], "%Y-%m-%d")
                activity[d.date().isoformat()] += 1
                if d >= datetime.now() - timedelta(days=30):
                    trend_by_day[d.strftime("%m/%d")] += 1
            except Exception:
                pass
        self._activity_graph.set_data(dict(activity))

        # Trend chart
        last30 = sorted(trend_by_day.items())[-30:]
        if last30:
            vals = [v for _, v in last30]
            labels = [k for k, _ in last30]
            self._curve_chart.set_data(vals, labels)

        # Recent session rows
        for entry in history[:8]:
            item = QWidget()
            item.setStyleSheet(f"""
                background:{Colors.BG_SURFACE};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:8px;
            """)
            il = QHBoxLayout(item)
            il.setContentsMargins(14, 10, 14, 10)
            il.setSpacing(12)

            type_icon = {
                "username": "search", "email": "mail", "phone": "phone",
                "domain": "globe", "person": "user",
            }.get(entry.get("search_type", ""), "list")
            il.addWidget(Icon(type_icon, Colors.ACCENT, size=16))

            q_lbl = QLabel(entry.get("query", "")[:50])
            q_lbl.setFont(QFont("Segoe UI", 13, QFont.Weight.Medium))
            q_lbl.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent; border:none;")
            il.addWidget(q_lbl, 1)

            count = QLabel(f"{entry.get('result_count', 0)} results")
            count.setFont(QFont("Segoe UI", 11))
            count.setStyleSheet(f"color:{Colors.ACCENT}; background:transparent; border:none;")
            il.addWidget(count)

            date_lbl = QLabel(entry.get("date", "")[:16])
            date_lbl.setFont(QFont("Segoe UI", 11))
            date_lbl.setStyleSheet(f"color:{Colors.TEXT_DISABLED}; background:transparent; border:none;")
            il.addWidget(date_lbl)

            self._activity_layout.addWidget(item)

    def _on_activity_cell_clicked(self, date: str, count: int):
        """Show what happened on a specific date from the activity graph."""
        from PyQt6.QtWidgets import QToolTip
        if count > 0:
            from PyQt6.QtGui import QCursor
            QToolTip.showText(
                QCursor.pos(),
                f"{date}: {count} searches",
                self,
            )

    # ═══════════════════════════════════════════
    # Helpers
    # ═══════════════════════════════════════════

    def _create_section(self, title: str) -> Card:
        """An elevated, titled panel from the shared kit.

        ``.layout()`` returns the card's outer QVBoxLayout, so existing callers
        can keep using ``section.layout().addWidget(...)`` / ``addLayout(...)``
        to drop content beneath the card header + hairline.
        """
        return Card(title=title, padding=18)
