"""ONIX — Top Bar Widget with internal search, system indicators, and notes toggle."""
import math
from collections import deque

import psutil
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QSizePolicy, QVBoxLayout, QListWidget, QListWidgetItem,
    QDialog, QFrame, QAbstractItemView,
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QThread, pyqtSignal as Signal
from PyQt6.QtGui import QFont, QFontMetrics, QPainter, QColor, QPen, QBrush

from ui.styles.colors import Colors
from ui.styles.layout import RADIUS_MD, RADIUS_SM


class _SystemMonitorThread(QThread):
    stats_updated = Signal(float, float, float, float)  # cpu, ram, net_mb, disk

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True
        self._net_last = psutil.net_io_counters()

    def run(self):
        while self._running:
            try:
                cpu = psutil.cpu_percent(interval=1)
                ram = psutil.virtual_memory().percent
                net_now = psutil.net_io_counters()
                sent = (net_now.bytes_sent - self._net_last.bytes_sent) / 1024 / 1024
                recv = (net_now.bytes_recv - self._net_last.bytes_recv) / 1024 / 1024
                net_mb = round(sent + recv, 2)
                self._net_last = net_now
                disk = psutil.disk_usage("/").percent if not __import__("sys").platform.startswith("win") else psutil.disk_usage("C:\\").percent
                self.stats_updated.emit(cpu, ram, net_mb, disk)
            except Exception:
                pass

    def stop(self):
        self._running = False


class _HistoryPopup(QWidget):
    """Hover popup: a live usage-history sparkline for one system indicator."""

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.ToolTip
                         | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(280, 120)
        self._label = ""
        self._color = Colors.ACCENT
        self._series: list[float] = []
        self._current_text = ""
        self._threshold = 80.0

    def show_for(self, label: str, color: str, series: list[float],
                 current_text: str, threshold: float, global_pos):
        self._label, self._color = label, color
        self._series = list(series)
        self._current_text = current_text
        self._threshold = threshold
        self.move(global_pos)
        self.show()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # card
        p.setPen(QPen(QColor(Colors.BORDER_DEFAULT), 1))
        p.setBrush(QBrush(QColor(Colors.BG_ELEVATED)))
        p.drawRoundedRect(1, 1, self.width() - 2, self.height() - 2, 8, 8)
        # title
        p.setPen(QColor(Colors.TEXT_PRIMARY))
        p.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        p.drawText(12, 20, f"{self._label} — {self._current_text}")
        p.setPen(QColor(Colors.TEXT_MUTED))
        p.setFont(QFont("Segoe UI", 8))
        p.drawText(12, 34, f"last {len(self._series)}s · alert at "
                           f"{self._threshold:.0f}% (click the dot to change)")
        # chart area
        cx0, cy0, cw, ch = 12, 42, self.width() - 24, self.height() - 54
        p.setPen(QPen(QColor(Colors.BORDER_SUBTLE), 1))
        p.setBrush(QBrush(QColor(Colors.BG_BASE)))
        p.drawRect(cx0, cy0, cw, ch)
        # threshold line
        ty = cy0 + ch - int(min(self._threshold, 100.0) / 100.0 * ch)
        p.setPen(QPen(QColor("#FF4444"), 1, Qt.PenStyle.DashLine))
        p.drawLine(cx0, ty, cx0 + cw, ty)
        # sparkline
        if len(self._series) >= 2:
            p.setPen(QPen(QColor(self._color), 2))
            n = len(self._series)
            pts = []
            for i, v in enumerate(self._series):
                x = cx0 + int(i / (n - 1) * cw)
                y = cy0 + ch - int(min(max(v, 0.0), 100.0) / 100.0 * ch)
                pts.append((x, y))
            for a, b in zip(pts, pts[1:]):
                p.drawLine(a[0], a[1], b[0], b[1])
        p.end()


class _SystemDot(QWidget):
    """Ring indicator for one system metric (CPU/RAM/NET/DISK):
    a letter identifies it, hover shows the usage-history diagram,
    click sets the alert threshold."""

    alert_threshold_changed = pyqtSignal(float)

    HISTORY_SECONDS = 120

    def __init__(self, label: str, letter: str, color: str, parent=None):
        super().__init__(parent)
        self._label = label
        self._letter = letter
        self._color = color
        self._value = 0.0
        self._display = "0%"
        self._threshold = 80.0
        self._history: deque[float] = deque(maxlen=self.HISTORY_SECONDS)
        self._popup: _HistoryPopup | None = None
        self._blink_state = False
        self._alert_timer = QTimer(self)
        self._alert_timer.timeout.connect(self._blink)
        self.setFixedSize(30, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{label}: 0%\nHover: usage history · Click: set alert threshold")
        self._blink_speed = 500

    def set_value(self, val: float, display: str = ""):
        self._value = val
        self._display = display or f"{val:.1f}%"
        self._history.append(val)
        self.setToolTip(f"{self._label}: {self._display}\n"
                        f"Alert threshold: {self._threshold:.0f}% (click to change)")
        if val >= self._threshold:
            if not self._alert_timer.isActive():
                self._alert_timer.start(self._blink_speed)
        else:
            self._alert_timer.stop()
            self._blink_state = False
        if self._popup and self._popup.isVisible():
            self._show_popup()
        self.update()

    def set_threshold(self, threshold: float, speed: int = 500):
        self._threshold = threshold
        self._blink_speed = speed

    # hover → history diagram; click → threshold setting
    def enterEvent(self, event):
        self._show_popup()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if self._popup:
            self._popup.hide()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        from PyQt6.QtWidgets import QInputDialog
        if self._popup:
            self._popup.hide()
        value, ok = QInputDialog.getDouble(
            self, f"{self._label} alert", f"Blink the {self._label} indicator when "
            f"usage exceeds (%):", self._threshold, 10.0, 100.0, 0)
        if ok:
            self._threshold = value
            self.alert_threshold_changed.emit(value)
        super().mousePressEvent(event)

    def _show_popup(self):
        if self._popup is None:
            self._popup = _HistoryPopup(self)
        pos = self.mapToGlobal(self.rect().bottomLeft())
        pos.setY(pos.y() + 6)
        pos.setX(pos.x() - 20)
        self._popup.show_for(self._label, self._color, list(self._history),
                             self._display, self._threshold, pos)

    def _blink(self):
        self._blink_state = not self._blink_state
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy, r = 15, 15, 9

        # Background ring
        p.setPen(QPen(QColor(Colors.BORDER_SUBTLE), 1.5))
        p.setBrush(QBrush(QColor(Colors.BG_SURFACE)))
        p.drawEllipse(cx - r, cy - r, r * 2, r * 2)

        # Fill arc based on value
        fill_pct = min(self._value / 100.0, 1.0)
        span = int(fill_pct * 360 * 16)
        color = QColor(self._color)
        if self._value >= self._threshold and self._blink_state:
            color = QColor("#FF4444")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(color))
        p.drawPie(cx - r + 2, cy - r + 2, (r - 2) * 2, (r - 2) * 2, 90 * 16, -span)

        # Identifying letter (so you always know which dot is which)
        p.setPen(QColor(Colors.TEXT_PRIMARY))
        p.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._letter)
        p.end()


class _SystemIndicatorBar(QWidget):
    """System resource indicator bar with 4 dots near the brand."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
        self._monitor = _SystemMonitorThread(self)
        self._monitor.stats_updated.connect(self._on_stats)
        self._monitor.start()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(3)

        self._cpu_dot = _SystemDot("CPU (processor)", "C", Colors.ACCENT)
        self._ram_dot = _SystemDot("RAM (memory)", "R", Colors.INFO_TEXT)
        self._net_dot = _SystemDot("Network (MB/s)", "N", Colors.SUCCESS_TEXT)
        self._disk_dot = _SystemDot("Disk (C:)", "D", Colors.WARNING_TEXT)

        for dot in (self._cpu_dot, self._ram_dot, self._net_dot, self._disk_dot):
            layout.addWidget(dot)

    def _on_stats(self, cpu: float, ram: float, net_mb: float, disk: float):
        self._cpu_dot.set_value(cpu)
        self._ram_dot.set_value(ram)
        # Normalize net: treat 10MB/s = 100%, but display the real rate
        net_pct = min(net_mb / 10.0 * 100, 100)
        self._net_dot.set_value(net_pct, display=f"{net_mb:.2f} MB/s")
        self._disk_dot.set_value(disk)

    def shutdown(self):
        self._monitor.stop()
        self._monitor.wait(1000)


class _InternalSearchPopup(QDialog):
    """Popup panel for searching within the app (files, pages, notes)."""

    result_selected = pyqtSignal(str, str)  # type, value

    def __init__(self, search_index: list, parent=None):
        super().__init__(parent, Qt.WindowType.Popup)
        self._index = search_index
        self.setMinimumWidth(400)
        self.setMaximumHeight(340)
        self.setStyleSheet(f"""
            QDialog {{
                background: {Colors.BG_ELEVATED};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px;
            }}
        """)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self._input = QLineEdit()
        self._input.setPlaceholderText("Search pages, notes, files...")
        self._input.setFixedHeight(36)
        self._input.setStyleSheet(f"""
            QLineEdit {{
                background: {Colors.BG_SURFACE};
                border: 1px solid {Colors.BORDER_FOCUS};
                border-radius: 6px;
                padding: 0 12px;
                color: {Colors.TEXT_PRIMARY};
                font-size: 13px;
            }}
        """)
        self._input.textChanged.connect(self._filter)
        layout.addWidget(self._input)

        self._list = QListWidget()
        self._list.setStyleSheet(f"""
            QListWidget {{
                background: transparent;
                border: none;
                color: {Colors.TEXT_PRIMARY};
                font-size: 13px;
            }}
            QListWidget::item {{
                padding: 8px 10px;
                border-radius: 4px;
            }}
            QListWidget::item:selected, QListWidget::item:hover {{
                background: {Colors.BG_SURFACE};
                color: {Colors.ACCENT};
            }}
        """)
        self._list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._list.itemActivated.connect(self._on_select)
        layout.addWidget(self._list)

        hint = QLabel("↑↓ navigate   Enter select   Esc close")
        hint.setStyleSheet(f"color: {Colors.TEXT_DISABLED}; font-size: 11px;")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)

        self._populate(self._index)

    def _populate(self, items: list):
        self._list.clear()
        for item in items[:30]:
            wi = QListWidgetItem(f"  {item.get('icon', '')}  {item.get('label', '')}")
            wi.setData(Qt.ItemDataRole.UserRole, item)
            self._list.addItem(wi)

    def _filter(self, text: str):
        q = text.lower()
        filtered = [i for i in self._index if q in i.get("label", "").lower() or q in i.get("keywords", "").lower()]
        self._populate(filtered)

    def _on_select(self, item: QListWidgetItem):
        data = item.data(Qt.ItemDataRole.UserRole)
        if data:
            self.result_selected.emit(data.get("type", "nav"), data.get("id", ""))
        self.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            items = self._list.selectedItems()
            if items:
                self._on_select(items[0])
            elif self._list.count() > 0:
                self._on_select(self._list.item(0))
        elif event.key() == Qt.Key.Key_Down:
            row = self._list.currentRow()
            self._list.setCurrentRow(min(row + 1, self._list.count() - 1))
        elif event.key() == Qt.Key.Key_Up:
            row = self._list.currentRow()
            self._list.setCurrentRow(max(row - 1, 0))
        else:
            super().keyPressEvent(event)


class TopBar(QWidget):
    """Top bar with internal search, page title, system indicators, and notes toggle."""

    search_submitted = pyqtSignal(str)
    evidence_toggled = pyqtSignal()
    internal_search_result = pyqtSignal(str, str)  # type, id
    report_requested = pyqtSignal()  # "Report this page" from any page

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TopBar")
        self.setFixedHeight(56)
        self._search_index: list[dict] = []
        self.setStyleSheet(f"""
            #TopBar {{
                background: {Colors.BG_PRIMARY};
                border-bottom: 1px solid {Colors.BORDER_SUBTLE};
            }}
        """)
        self._setup_ui()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 14, 0)
        layout.setSpacing(10)

        # System indicators (near brand area on left)
        self._sys_indicators = _SystemIndicatorBar()
        layout.addWidget(self._sys_indicators)

        # Active operation indicator
        self._active_op = QLabel("")
        self._active_op.setFont(QFont("Segoe UI", 11))
        self._active_op.setStyleSheet(f"color: {Colors.ACCENT}; background: transparent;")
        self._active_op.setVisible(False)
        layout.addWidget(self._active_op)

        # Page title
        self._page_title = QLabel("Dashboard")
        self._page_title.setFont(QFont("Segoe UI", 14, QFont.Weight.Medium))
        self._page_title.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent;")
        self._page_title.setMinimumWidth(80)
        self._page_title.setMaximumWidth(280)
        self._page_title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        layout.addWidget(self._page_title, 0)

        layout.addStretch(1)

        # Internal search
        self._search = QLineEdit()
        self._search.setPlaceholderText("Search in ONIX... (Ctrl+F)")
        self._search.setMinimumWidth(200)
        self._search.setMaximumWidth(320)
        self._search.setFixedHeight(32)
        self._search.setStyleSheet(f"""
            QLineEdit {{
                background: {Colors.BG_SURFACE};
                border: 1px solid {Colors.BORDER_SUBTLE};
                border-radius: {RADIUS_MD}px;
                padding: 0 12px 0 30px;
                color: {Colors.TEXT_PRIMARY};
                font-size: 13px;
            }}
            QLineEdit:hover {{ border-color: {Colors.BORDER_DEFAULT}; }}
            QLineEdit:focus {{ border-color: {Colors.BORDER_FOCUS}; }}
        """)
        self._search.returnPressed.connect(self._open_internal_search)
        self._search.mousePressEvent = lambda e: self._open_internal_search()
        layout.addWidget(self._search)

        # Status badges
        for text in ("LOCAL", "ONIX"):
            badge = QLabel(text)
            badge.setFont(QFont("Segoe UI", 11, QFont.Weight.Medium))
            badge.setStyleSheet(f"""
                color: {Colors.TEXT_MUTED};
                background: {Colors.BG_SURFACE};
                border: 1px solid {Colors.BORDER_SUBTLE};
                border-radius: {RADIUS_SM}px;
                padding: 3px 8px;
            """)
            layout.addWidget(badge)

        # "Report this page" — available from every page.
        self._report_btn = QPushButton("⎙  Report")
        self._report_btn.setToolTip("Generate a verifiable report from the current page")
        self._report_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._report_btn.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        self._report_btn.setStyleSheet(f"""
            QPushButton {{
                background: {Colors.ACCENT_SUBTLE};
                color: {Colors.ACCENT};
                border: 1px solid {Colors.ACCENT_BORDER};
                border-radius: 6px;
                padding: 4px 12px;
            }}
            QPushButton:hover {{ background: {Colors.BG_ELEVATED}; color: {Colors.SUCCESS_TEXT}; }}
        """)
        self._report_btn.clicked.connect(self.report_requested.emit)
        layout.addWidget(self._report_btn)

        # Notes toggle arrow button (right side)
        self._notes_btn = QPushButton("›")
        self._notes_btn.setFixedSize(28, 28)
        self._notes_btn.setToolTip("Toggle Notes Panel")
        self._notes_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._notes_btn.setFont(QFont("Segoe UI", 16))
        self._notes_btn.setStyleSheet(f"""
            QPushButton {{
                background: {Colors.BG_SURFACE};
                color: {Colors.TEXT_SECONDARY};
                border: 1px solid {Colors.BORDER_SUBTLE};
                border-radius: 6px;
                padding: 0;
            }}
            QPushButton:hover {{
                background: {Colors.BG_ELEVATED};
                color: {Colors.ACCENT};
                border-color: {Colors.ACCENT_BORDER};
            }}
        """)
        self._notes_btn.clicked.connect(self._on_notes_toggle)
        layout.addWidget(self._notes_btn)
        self._notes_open = True

    def _on_notes_toggle(self):
        self._notes_open = not self._notes_open
        self._notes_btn.setText("‹" if self._notes_open else "›")
        self.evidence_toggled.emit()

    def set_search_index(self, index: list[dict]):
        self._search_index = index

    def set_search_provider(self, provider):
        """A callable returning a FRESH index each time the search opens —
        this is what lets the topbar search find live content (results, notes,
        cases, history, models…), not just page names."""
        self._search_provider = provider

    def open_search(self):
        """Open the deep in-tool search (also bound to Ctrl+F)."""
        self._open_internal_search()

    def _open_internal_search(self):
        provider = getattr(self, "_search_provider", None)
        index = self._search_index
        if provider:
            try:
                index = provider() or index
            except Exception:
                pass
        popup = _InternalSearchPopup(index, self)
        popup.result_selected.connect(self.internal_search_result.emit)
        # Position below the search bar
        pos = self._search.mapToGlobal(self._search.rect().bottomLeft())
        popup.move(pos)
        popup._input.setFocus()
        popup.exec()
        self._search.clear()

    def set_page_title(self, title: str):
        self._page_title.setToolTip(title)
        metrics = QFontMetrics(self._page_title.font())
        available = max(self._page_title.maximumWidth() - 8, 80)
        self._page_title.setText(
            metrics.elidedText(title, Qt.TextElideMode.ElideRight, available)
        )

    def set_active_operation(self, text: str, active: bool = True):
        self._active_op.setText(f"⬤  {text}" if active else "")
        self._active_op.setVisible(active and bool(text))

    def shutdown(self):
        self._sys_indicators.shutdown()

    def paintEvent(self, event):
        from PyQt6.QtGui import QPainter, QColor
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(Colors.BG_PRIMARY))
        painter.end()
        super().paintEvent(event)
