"""
ONIX — Live Watchlist
=====================

Paste a profile/channel link → ONIX watches it LIVE for new posts and fires
an in-app alarm the moment something appears. Powered by
``core.intelligence.social_watch`` — keyless platforms with genuinely public
feeds (Bluesky, Mastodon, Telegram channels, YouTube, Hacker News, Lemmy,
Reddit, any RSS). Facebook/Instagram/X/TikTok links get the honest
login-wall explanation, never fake data.

The page auto-checks every few minutes (configurable) on a background
worker; new posts land in the Alerts feed, beep, and light up the row.
"""
from __future__ import annotations

import webbrowser
from datetime import datetime

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QTabWidget,
    QVBoxLayout, QWidget,
)
from PyQt6.QtGui import QColor, QFont

from ui.styles.colors import Colors


class _CheckWorker(QThread):
    """Check every watch off the UI thread; emits the alerts found."""
    done = pyqtSignal(list)

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self._store = store

    def run(self):
        try:
            self.done.emit(self._store.check_all())
        except Exception:
            self.done.emit([])


class _AddWorker(QThread):
    """Adding a watch fetches its baseline — keep that off the UI thread."""
    done = pyqtSignal(dict)

    def __init__(self, store, link: str, parent=None):
        super().__init__(parent)
        self._store, self._link = store, link

    def run(self):
        try:
            self.done.emit(self._store.add(self._link))
        except Exception as exc:
            self.done.emit({"error": str(exc)})


class MonitoringPage(QWidget):
    """Live Watchlist — link in, alarm out."""

    INTERVALS = [("every 2 min", 2), ("every 5 min", 5),
                 ("every 15 min", 15), ("every 60 min", 60),
                 ("manual only", 0)]

    def __init__(self, parent=None):
        super().__init__(parent)
        from core.intelligence.social_watch import WatchStore
        self._store = WatchStore()
        self._workers: list[QThread] = []
        self._alerts: list[dict] = []
        self._setup_ui()
        self._refresh_watches()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._check_all)
        self._apply_interval()

    # ── UI ──────────────────────────────────────────────────────────────
    def _setup_ui(self):
        main = QVBoxLayout(self)
        main.setContentsMargins(0, 0, 0, 0)

        header = QWidget()
        header.setStyleSheet(f"background:{Colors.BG_DARK};"
                             f"border-bottom:1px solid {Colors.BORDER_DEFAULT};")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(28, 16, 28, 16)
        title = QLabel("Live Watchlist")
        title.setFont(QFont("Segoe UI", 20, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};")
        hl.addWidget(title)
        self._status = QLabel("")
        self._status.setStyleSheet(f"color:{Colors.TEXT_MUTED};font-size:11px;")
        hl.addWidget(self._status, 1)

        self._link_input = QLineEdit()
        self._link_input.setPlaceholderText(
            "paste a profile/channel link — Bluesky · Mastodon · t.me/channel · "
            "YouTube · HN · Lemmy · Reddit · RSS")
        self._link_input.setFixedHeight(32)
        self._link_input.setMinimumWidth(340)
        self._link_input.setStyleSheet(
            f"background:{Colors.BG_SURFACE};border:1px solid "
            f"{Colors.BORDER_DEFAULT};border-radius:6px;"
            f"color:{Colors.TEXT_PRIMARY};padding:0 10px;")
        self._link_input.returnPressed.connect(self._add_watch)
        hl.addWidget(self._link_input, 2)

        add_btn = QPushButton("Watch")
        add_btn.setFixedHeight(32)
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.setStyleSheet(f"background:{Colors.ACCENT};color:white;border:none;"
                              "border-radius:6px;padding:0 16px;font-weight:600;")
        add_btn.clicked.connect(self._add_watch)
        hl.addWidget(add_btn)

        check_btn = QPushButton("Check now")
        check_btn.setFixedHeight(32)
        check_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        check_btn.setStyleSheet(f"background:{Colors.BG_ELEVATED};"
                                f"color:{Colors.TEXT_SECONDARY};border:1px solid "
                                f"{Colors.BORDER_DEFAULT};border-radius:6px;padding:0 12px;")
        check_btn.clicked.connect(self._check_all)
        hl.addWidget(check_btn)

        self._interval = QComboBox()
        for label, _m in self.INTERVALS:
            self._interval.addItem(label)
        self._interval.setCurrentIndex(1)          # every 5 min
        self._interval.setFixedHeight(32)
        self._interval.setStyleSheet(
            f"QComboBox{{background:{Colors.BG_SURFACE};color:{Colors.TEXT_SECONDARY};"
            f"border:1px solid {Colors.BORDER_SUBTLE};border-radius:6px;padding:0 8px;}}")
        self._interval.currentIndexChanged.connect(self._apply_interval)
        hl.addWidget(self._interval)
        main.addWidget(header)

        body = QVBoxLayout()
        body.setContentsMargins(24, 18, 24, 24)
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(f"""
            QTabWidget::pane {{ border:1px solid {Colors.BORDER_DEFAULT};
                background:{Colors.BG_SECONDARY}; border-radius:8px; }}
            QTabBar::tab {{ background:transparent; color:{Colors.TEXT_SECONDARY};
                padding:9px 20px; border:none; font-weight:600; }}
            QTabBar::tab:selected {{ color:{Colors.ACCENT};
                border-bottom:2px solid {Colors.ACCENT}; }}
        """)

        # alerts feed
        alerts_tab = QWidget()
        al = QVBoxLayout(alerts_tab)
        al.setContentsMargins(12, 12, 12, 12)
        self.table_alerts = QTableWidget(0, 5)
        self.table_alerts.setHorizontalHeaderLabels(
            ["Time", "Watch", "Platform", "New post", "Open"])
        self.table_alerts.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch)
        self.table_alerts.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents)
        self.table_alerts.horizontalHeader().setSectionResizeMode(
            4, QHeaderView.ResizeMode.ResizeToContents)
        self._style_table(self.table_alerts)
        self.table_alerts.cellDoubleClicked.connect(self._open_alert)
        al.addWidget(self.table_alerts, 1)
        self.tabs.addTab(alerts_tab, "🔔 Alerts")

        # watches
        watch_tab = QWidget()
        wl = QVBoxLayout(watch_tab)
        wl.setContentsMargins(12, 12, 12, 12)
        self.table_watches = QTableWidget(0, 5)
        self.table_watches.setHorizontalHeaderLabels(
            ["Platform", "Watch", "Added", "Last checked", ""])
        self.table_watches.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch)
        self.table_watches.horizontalHeader().setSectionResizeMode(
            4, QHeaderView.ResizeMode.ResizeToContents)
        self._style_table(self.table_watches)
        wl.addWidget(self.table_watches, 1)
        self.tabs.addTab(watch_tab, "👁 Watches")

        body.addWidget(self.tabs, 1)
        wrap = QWidget()
        wrap.setLayout(body)
        wrap.setStyleSheet(f"background:{Colors.BG_DARK};")
        main.addWidget(wrap, 1)

    def _style_table(self, table: QTableWidget):
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.verticalHeader().setVisible(False)
        table.setStyleSheet(f"""
            QTableWidget {{ background:transparent; border:none;
                color:{Colors.TEXT_PRIMARY}; gridline-color:{Colors.BORDER_SUBTLE}; }}
            QHeaderView::section {{ background:{Colors.BG_SURFACE};
                color:{Colors.TEXT_SECONDARY}; padding:6px; border:none;
                border-bottom:1px solid {Colors.BORDER_DEFAULT}; }}
        """)

    # ── actions ──────────────────────────────────────────────────────────
    def _apply_interval(self):
        minutes = self.INTERVALS[self._interval.currentIndex()][1]
        self._timer.stop()
        if minutes:
            self._timer.start(minutes * 60_000)
        self._status.setText(f"auto-check: {self.INTERVALS[self._interval.currentIndex()][0]}"
                             f" · {len(self._store.watches)} watch(es)")

    def _add_watch(self):
        link = self._link_input.text().strip()
        if not link:
            return
        self._status.setText("Adding watch (fetching baseline)…")
        worker = _AddWorker(self._store, link, self)
        worker.done.connect(self._on_added)
        self._workers.append(worker)
        worker.start()

    def _on_added(self, watch: dict):
        if watch.get("error"):
            QMessageBox.information(self, "Watchlist", watch["error"])
            self._status.setText("")
            return
        self._link_input.clear()
        self._refresh_watches()
        self._status.setText(f"Watching {watch.get('label')} "
                             f"({watch.get('platform')}) — baseline "
                             f"{len(watch.get('seen_ids') or [])} post(s); "
                             "alerts fire for anything NEW.")

    def _check_all(self):
        if not self._store.watches:
            self._status.setText("No watches yet — paste a link first.")
            return
        self._status.setText("Checking all watches…")
        worker = _CheckWorker(self._store, self)
        worker.done.connect(self._on_checked)
        self._workers.append(worker)
        worker.start()

    def _on_checked(self, alerts: list):
        ts = datetime.now().strftime("%H:%M:%S")
        new_count = 0
        for a in alerts:
            w = a["watch"]
            for p in a["posts"]:
                new_count += 1
                self._alerts.insert(0, {
                    "time": ts, "watch": w.get("label", ""),
                    "platform": w.get("platform", ""),
                    "text": p.get("text") or p.get("url", ""),
                    "url": p.get("url", ""),
                })
        self._render_alerts()
        self._refresh_watches()
        if new_count:
            QApplication.beep()                      # the alarm
            self._status.setText(f"{new_count} NEW post(s) detected at {ts}!")
            self.tabs.setCurrentIndex(0)
            win = self.window()
            if win and hasattr(win, "_runtime_console"):
                win._runtime_console.log_warning(
                    f"[Watchlist] {new_count} new post(s) — see the Alerts tab")
        else:
            self._status.setText(f"Checked {len(self._store.watches)} watch(es) "
                                 f"at {ts} — nothing new.")

    def _render_alerts(self):
        self.table_alerts.setRowCount(0)
        for a in self._alerts[:300]:
            row = self.table_alerts.rowCount()
            self.table_alerts.insertRow(row)
            for col, val in enumerate([a["time"], a["watch"], a["platform"],
                                       a["text"], "↗ open"]):
                item = QTableWidgetItem(str(val))
                if col == 3:
                    item.setForeground(QColor(Colors.ACCENT))
                self.table_alerts.setItem(row, col, item)

    def _open_alert(self, row: int, _col: int):
        if 0 <= row < len(self._alerts) and self._alerts[row].get("url"):
            webbrowser.open(self._alerts[row]["url"])

    def _refresh_watches(self):
        self.table_watches.setRowCount(0)
        for i, w in enumerate(self._store.watches):
            row = self.table_watches.rowCount()
            self.table_watches.insertRow(row)
            vals = [w.get("platform", ""), w.get("label", ""),
                    str(w.get("added", ""))[:16],
                    str(w.get("last_checked", ""))[:19]]
            for col, val in enumerate(vals):
                self.table_watches.setItem(row, col, QTableWidgetItem(str(val)))
            rm = QPushButton("")
            rm.setFixedSize(30, 24)
            rm.setStyleSheet(f"background:transparent;color:{Colors.TEXT_MUTED};"
                             "border:none;")
            rm.setCursor(Qt.CursorShape.PointingHandCursor)
            rm.clicked.connect(lambda _=False, idx=i: self._remove_watch(idx))
            self.table_watches.setCellWidget(row, 4, rm)
        self._status.setText(f"{len(self._store.watches)} watch(es)")

    def _remove_watch(self, index: int):
        self._store.remove(index)
        self._refresh_watches()

    # kept for main_window compatibility (old monitoring API)
    def set_data(self, alerts: list, monitors: list):
        pass

    def refresh(self):
        self._refresh_watches()
