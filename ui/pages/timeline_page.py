"""ONIX — Timeline Page: chronological intelligence events with filters."""
import html as html_lib
from datetime import datetime
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,
    QFrame, QPushButton, QComboBox,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPainter, QColor, QPen
from ui.styles.colors import Colors

CAT_COLORS = {
    "social":   "#3B82F6", "security": "#EF4444", "web":     "#06B6D4",
    "local":    "#F59E0B", "geo":      "#22C55E", "image":   "#A855F7",
    "network":  "#06B6D4", "breach":   "#F97316", "other":   "#94A3B8",
}
CAT_ICONS = {
    "social": "👤", "security": "🔐", "web": "🌐", "local": "📂",
    "geo": "📍", "image": "🖼", "network": "🌐", "breach": "⚠", "other": "📋",
}
VERIFIED_SET = {"verified", "platform_verified", "local_authorized", "identity_resolution"}


def _cat_color(cat: str) -> str:
    return CAT_COLORS.get((cat or "other").lower(), "#94A3B8")


def _parse_date(result: dict) -> datetime | None:
    for key in ("date", "timestamp", "created_at", "published_at"):
        v = result.get(key)
        if not v:
            continue
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(str(v)[:19], fmt)
            except ValueError:
                continue
    return None


def _period_label(dt: datetime | None) -> str:
    if not dt:
        return "Unknown Date"
    now = datetime.now()
    delta = (now.date() - dt.date()).days
    if delta == 0:
        return "Today"
    if delta == 1:
        return "Yesterday"
    if delta < 7:
        return "This Week"
    if delta < 30:
        return "This Month"
    return dt.strftime("%B %Y")


class _FilterChip(QPushButton):
    def __init__(self, label: str, parent=None):
        super().__init__(label, parent)
        self.setCheckable(True)
        self.setChecked(True)
        self.setFixedHeight(28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(QFont("Segoe UI", 11))
        self._update_style()
        self.toggled.connect(lambda _: self._update_style())

    def _update_style(self):
        if self.isChecked():
            self.setStyleSheet(f"background:{Colors.ACCENT};color:white;border:none;border-radius:14px;padding:0 12px;")
        else:
            self.setStyleSheet(f"background:transparent;color:{Colors.TEXT_MUTED};border:1px solid {Colors.BORDER_DEFAULT};border-radius:14px;padding:0 12px;")


class _TimelineDot(QWidget):
    def __init__(self, color: str, verified: bool, parent=None):
        super().__init__(parent)
        self._color = color
        self._verified = verified
        self.setFixedSize(16, 16)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._verified:
            p.setBrush(QColor(self._color))
            p.setPen(Qt.PenStyle.NoPen)
        else:
            p.setBrush(QColor(self._color + "44"))
            p.setPen(QPen(QColor(self._color), 2))
        p.drawEllipse(2, 2, 12, 12)


class _EventCard(QFrame):
    send_to_nota = pyqtSignal(dict)

    def __init__(self, result: dict, accent: str, parent=None):
        super().__init__(parent)
        self._result = result
        self._accent = accent
        self._expanded = False
        self._body_widget = None
        self._arrow = None
        self._setup_ui()
        self.setStyleSheet(f"""
            QFrame {{
                background:{Colors.BG_SECONDARY};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-left:3px solid {accent};
                border-radius:8px;
            }}
            QFrame:hover {{
                background:{Colors.BG_ELEVATED};
                border-color:{Colors.BORDER_DEFAULT};
                border-left-color:{accent};
            }}
        """)

    def _setup_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(0)

        is_verified = self._result.get("verification") in VERIFIED_SET
        src = self._result.get("source", "Unknown")
        title_text = self._result.get("title") or src
        cat = (self._result.get("category") or "other").lower()
        icon = CAT_ICONS.get(cat, "·")

        # ── Header row — always visible, click to expand ─────────────────────
        header_w = QWidget()
        header_w.setStyleSheet("background:transparent;")
        header_w.setCursor(Qt.CursorShape.PointingHandCursor)
        hlay = QHBoxLayout(header_w)
        hlay.setContentsMargins(0, 0, 0, 0)
        hlay.setSpacing(8)

        badge = QLabel("" if is_verified else icon)
        badge.setFont(QFont("Segoe UI", 11))
        badge.setStyleSheet(f"color:{self._accent};background:transparent;min-width:20px;")
        hlay.addWidget(badge)

        title_lbl = QLabel(html_lib.escape(title_text[:72]))
        title_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        hlay.addWidget(title_lbl, 1)

        conf = self._result.get("confidence")
        if conf is not None:
            c_lbl = QLabel(f"{conf}%")
            c_lbl.setFont(QFont("Segoe UI", 9))
            c_lbl.setStyleSheet(
                f"background:{self._accent}22;color:{self._accent};"
                f"border:1px solid {self._accent}44;border-radius:4px;padding:1px 6px;"
            )
            hlay.addWidget(c_lbl)

        dt = _parse_date(self._result)
        if dt:
            t_lbl = QLabel(dt.strftime("%H:%M · %d %b %Y"))
            t_lbl.setFont(QFont("Segoe UI", 9))
            t_lbl.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
            hlay.addWidget(t_lbl)

        self._arrow = QLabel("▶")
        self._arrow.setFont(QFont("Segoe UI", 8))
        self._arrow.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;padding:0 2px;")
        hlay.addWidget(self._arrow)

        header_w.mousePressEvent = lambda _e: self._toggle()
        lay.addWidget(header_w)

        # ── Expandable body ───────────────────────────────────────────────────
        self._body_widget = QWidget()
        self._body_widget.setStyleSheet("background:transparent;")
        body_lay = QVBoxLayout(self._body_widget)
        body_lay.setContentsMargins(28, 6, 0, 4)
        body_lay.setSpacing(4)

        src_lbl = QLabel(
            f"Source: <span style='color:{self._accent};'>{html_lib.escape(src)}</span>"
        )
        src_lbl.setTextFormat(Qt.TextFormat.RichText)
        src_lbl.setFont(QFont("Segoe UI", 10))
        src_lbl.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};background:transparent;")
        body_lay.addWidget(src_lbl)

        desc = self._result.get("description", "")
        if desc and desc != title_text:
            d_lbl = QLabel(html_lib.escape(desc[:320]))
            d_lbl.setFont(QFont("Segoe UI", 10))
            d_lbl.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};background:transparent;")
            d_lbl.setWordWrap(True)
            body_lay.addWidget(d_lbl)

        url = self._result.get("url", "")
        if url:
            url_row = QHBoxLayout()
            u_lbl = QLabel(html_lib.escape(url[:90]))
            u_lbl.setFont(QFont("Segoe UI", 9))
            u_lbl.setStyleSheet(f"color:{Colors.ACCENT};background:transparent;")
            url_row.addWidget(u_lbl, 1)

            nota_btn = QPushButton("Nota")
            nota_btn.setFixedHeight(22)
            nota_btn.setStyleSheet(
                f"background:transparent;color:{Colors.TEXT_MUTED};"
                f"border:1px solid {Colors.BORDER_SUBTLE};border-radius:4px;"
                f"padding:0 8px;font-size:10px;"
            )
            nota_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            nota_btn.clicked.connect(lambda: self.send_to_nota.emit(self._result))
            url_row.addWidget(nota_btn)

            url_w = QWidget()
            url_w.setStyleSheet("background:transparent;")
            url_w.setLayout(url_row)
            body_lay.addWidget(url_w)

        self._body_widget.hide()
        lay.addWidget(self._body_widget)

    def _toggle(self):
        self._expanded = not self._expanded
        self._body_widget.setVisible(self._expanded)
        self._arrow.setText("▼" if self._expanded else "▶")


class _PeriodHeader(QWidget):
    def __init__(self, label: str, count: int, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 16, 0, 6)
        lay.setSpacing(10)

        lbl = QLabel(label)
        lbl.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        lbl.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        lay.addWidget(lbl)

        cnt = QLabel(f"{count}")
        cnt.setFont(QFont("Segoe UI", 10))
        cnt.setStyleSheet(
            f"background:{Colors.BG_ELEVATED};color:{Colors.TEXT_MUTED};"
            f"border:1px solid {Colors.BORDER_SUBTLE};border-radius:10px;padding:1px 8px;"
        )
        lay.addWidget(cnt)
        lay.addStretch()


class TimelinePage(QWidget):
    send_to_nota = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_results: list[dict] = []
        self._verified_only = False
        self._cat_chips: dict[str, _FilterChip] = {}
        self._setup_ui()

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Topbar ──────────────────────────────────────────────────────────
        topbar = QWidget()
        topbar.setFixedHeight(56)
        topbar.setStyleSheet(f"background:{Colors.BG_SECONDARY};border-bottom:1px solid {Colors.BORDER_SUBTLE};")
        tlay = QHBoxLayout(topbar)
        tlay.setContentsMargins(20, 0, 20, 0)
        tlay.setSpacing(12)

        ttitle = QLabel("Timeline")
        ttitle.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        ttitle.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        tlay.addWidget(ttitle)

        self._stats_label = QLabel("")
        self._stats_label.setFont(QFont("Segoe UI", 11))
        self._stats_label.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
        tlay.addWidget(self._stats_label)
        tlay.addStretch()

        sort_lbl = QLabel("Sort:")
        sort_lbl.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;font-size:11px;")
        tlay.addWidget(sort_lbl)

        self._sort_combo = QComboBox()
        self._sort_combo.addItems(["Newest First", "Oldest First", "By Category", "By Confidence"])
        self._sort_combo.setFixedHeight(30)
        self._sort_combo.setStyleSheet(
            f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};"
            f"border-radius:6px;color:{Colors.TEXT_PRIMARY};padding:0 8px;font-size:11px;"
        )
        self._sort_combo.currentTextChanged.connect(self._rebuild)
        tlay.addWidget(self._sort_combo)

        verified_btn = QPushButton("Verified Only")
        verified_btn.setCheckable(True)
        verified_btn.setFixedHeight(30)
        verified_btn.setFont(QFont("Segoe UI", 11))
        verified_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        verified_btn.setStyleSheet(
            f"background:transparent;color:{Colors.TEXT_MUTED};"
            f"border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;padding:0 12px;"
        )
        verified_btn.toggled.connect(lambda v: (
            verified_btn.setStyleSheet(
                f"background:{Colors.SUCCESS}22;color:{Colors.SUCCESS};"
                f"border:1px solid {Colors.SUCCESS}55;border-radius:6px;padding:0 12px;" if v
                else f"background:transparent;color:{Colors.TEXT_MUTED};"
                     f"border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;padding:0 12px;"
            ),
            setattr(self, "_verified_only", v),
            self._rebuild()
        ))
        tlay.addWidget(verified_btn)
        outer.addWidget(topbar)

        # ── Category filter bar ─────────────────────────────────────────────
        self._filter_bar = QWidget()
        self._filter_bar.setFixedHeight(44)
        self._filter_bar.setStyleSheet(
            f"background:{Colors.BG_PRIMARY};border-bottom:1px solid {Colors.BORDER_SUBTLE};"
        )
        self._filter_bar_layout = QHBoxLayout(self._filter_bar)
        self._filter_bar_layout.setContentsMargins(20, 0, 20, 0)
        self._filter_bar_layout.setSpacing(8)
        self._filter_bar.hide()
        outer.addWidget(self._filter_bar)

        # ── Timeline scroll ─────────────────────────────────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{border:none;background:transparent;}")

        self._content = QWidget()
        self._content.setStyleSheet("background:transparent;")
        self._content_lay = QVBoxLayout(self._content)
        self._content_lay.setContentsMargins(24, 16, 24, 24)
        self._content_lay.setSpacing(4)
        self._content_lay.setAlignment(Qt.AlignmentFlag.AlignTop)

        placeholder = QLabel("Run a search to populate the timeline.")
        placeholder.setFont(QFont("Segoe UI", 14))
        placeholder.setStyleSheet(f"color:{Colors.TEXT_MUTED};padding:60px;")
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._content_lay.addWidget(placeholder)

        scroll.setWidget(self._content)
        outer.addWidget(scroll, 1)

    def _clear_content(self):
        while self._content_lay.count():
            item = self._content_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _clear_filter_bar(self):
        while self._filter_bar_layout.count():
            item = self._filter_bar_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._cat_chips.clear()

    def update_timeline(self, results: list):
        self.current_results = results
        self._rebuild()

    def _rebuild(self):
        results = self.current_results
        found = [r for r in results if r.get("status") in ("found", "candidate") or r.get("url")]
        if not found:
            self._filter_bar.hide()
            self._clear_content()
            empty = QLabel("No results to display on timeline.")
            empty.setFont(QFont("Segoe UI", 14))
            empty.setStyleSheet(f"color:{Colors.TEXT_MUTED};padding:60px;")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._content_lay.addWidget(empty)
            self._stats_label.setText("")
            return

        cats = sorted({(r.get("category") or "other").lower() for r in found})
        if set(cats) != set(self._cat_chips.keys()):
            self._clear_filter_bar()
            all_chip = _FilterChip("All")
            all_chip.setChecked(True)
            all_chip.toggled.connect(
                lambda v: [c.setChecked(v) for c in self._cat_chips.values()] or self._rebuild()
            )
            self._filter_bar_layout.addWidget(all_chip)
            for cat in cats:
                chip = _FilterChip(f"{CAT_ICONS.get(cat, '·')} {cat.title()}")
                chip.toggled.connect(lambda _: self._rebuild())
                self._cat_chips[cat] = chip
                self._filter_bar_layout.addWidget(chip)
            self._filter_bar_layout.addStretch()
            self._filter_bar.show()

        active_cats = {cat for cat, chip in self._cat_chips.items() if chip.isChecked()}
        filtered = [r for r in found if (r.get("category") or "other").lower() in active_cats]
        if self._verified_only:
            filtered = [r for r in filtered if r.get("verification") in VERIFIED_SET]

        sort_mode = self._sort_combo.currentText()
        if sort_mode == "Newest First":
            filtered.sort(key=lambda r: _parse_date(r) or datetime.min, reverse=True)
        elif sort_mode == "Oldest First":
            filtered.sort(key=lambda r: _parse_date(r) or datetime.min)
        elif sort_mode == "By Category":
            filtered.sort(key=lambda r: (r.get("category") or "other").lower())
        elif sort_mode == "By Confidence":
            filtered.sort(key=lambda r: r.get("confidence") or 0, reverse=True)

        verified_count = sum(1 for r in filtered if r.get("verification") in VERIFIED_SET)
        self._stats_label.setText(f"{len(filtered)} events · {verified_count} verified")

        self._clear_content()
        if not filtered:
            empty = QLabel("No events match the current filters.")
            empty.setFont(QFont("Segoe UI", 14))
            empty.setStyleSheet(f"color:{Colors.TEXT_MUTED};padding:40px;")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._content_lay.addWidget(empty)
            return

        if sort_mode in ("Newest First", "Oldest First"):
            groups: dict[str, list[dict]] = {}
            for r in filtered:
                label = _period_label(_parse_date(r))
                groups.setdefault(label, []).append(r)

            period_order = ["Today", "Yesterday", "This Week", "This Month"]
            sorted_groups = [p for p in period_order if p in groups]
            sorted_groups += [k for k in groups if k not in period_order]

            for period in sorted_groups:
                grp = groups[period]
                self._content_lay.addWidget(_PeriodHeader(period, len(grp)))
                for r in grp:
                    self._add_event(r)

        elif sort_mode == "By Category":
            cat_groups: dict[str, list[dict]] = {}
            for r in filtered:
                cat = (r.get("category") or "other").lower()
                cat_groups.setdefault(cat, []).append(r)
            for cat, grp in sorted(cat_groups.items()):
                hdr = QLabel(f"{CAT_ICONS.get(cat, '·')}  {cat.upper()}")
                hdr.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
                hdr.setStyleSheet(
                    f"color:{_cat_color(cat)};background:transparent;padding:12px 0 6px 0;"
                )
                self._content_lay.addWidget(hdr)
                for r in grp:
                    self._add_event(r)
        else:
            for r in filtered:
                self._add_event(r)

        self._content_lay.addStretch()

    def _add_event(self, result: dict):
        cat = (result.get("category") or "other").lower()
        accent = _cat_color(cat)

        row = QHBoxLayout()
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(8)

        # Dot column
        dot_col = QWidget()
        dot_col.setFixedWidth(24)
        dot_col.setStyleSheet("background:transparent;")
        dc_lay = QVBoxLayout(dot_col)
        dc_lay.setContentsMargins(4, 8, 4, 0)
        dc_lay.setSpacing(0)
        dot = _TimelineDot(accent, result.get("verification") in VERIFIED_SET)
        dc_lay.addWidget(dot, 0, Qt.AlignmentFlag.AlignHCenter)
        dc_lay.addStretch()
        row.addWidget(dot_col, 0, Qt.AlignmentFlag.AlignTop)

        card = _EventCard(result, accent)
        card.send_to_nota.connect(self.send_to_nota)
        row.addWidget(card, 1)

        container = QWidget()
        container.setStyleSheet("background:transparent;")
        container.setLayout(row)
        self._content_lay.addWidget(container)

    def set_results(self, results: list):
        self.update_timeline(results)
