"""ONIX — Analytics Page: high-level statistics and visual breakdowns."""
import json
import html as html_lib
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QGridLayout,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QPainter, QColor, QPen, QBrush
from ui.styles.colors import Colors

try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    HAS_WEBENGINE = True
except ImportError:
    HAS_WEBENGINE = False

VERIFIED_SET = {"verified", "platform_verified", "local_authorized", "identity_resolution"}


def _bar_svg(data: dict[str, int], color: str = "#06b6d4", height: int = 180) -> str:
    """Minimal horizontal bar chart as inline SVG."""
    if not data:
        return '<p style="color:#64748b;font-size:12px;">No data</p>'
    max_val = max(data.values()) or 1
    bar_h = 18
    gap = 8
    label_w = 130
    chart_w = 340
    total_h = (bar_h + gap) * len(data) + 20
    rows = ""
    for i, (label, val) in enumerate(sorted(data.items(), key=lambda x: -x[1])[:12]):
        y = i * (bar_h + gap) + 10
        bar_w = int((val / max_val) * (chart_w - label_w - 50))
        safe_label = html_lib.escape(str(label)[:20])
        rows += f'''
        <text x="{label_w - 4}" y="{y + bar_h - 4}" text-anchor="end" fill="#94a3b8" font-size="11">{safe_label}</text>
        <rect x="{label_w}" y="{y}" width="{bar_w}" height="{bar_h}" rx="3" fill="{color}88"/>
        <text x="{label_w + bar_w + 5}" y="{y + bar_h - 4}" fill="{color}" font-size="11">{val}</text>
        '''
    return f'<svg width="100%" height="{total_h}" viewBox="0 0 {chart_w} {total_h}">{rows}</svg>'


def _donut_svg(segments: list[tuple[str, int, str]], size: int = 120) -> str:
    """Minimal donut chart as inline SVG."""
    total = sum(v for _, v, _ in segments) or 1
    cx = cy = size / 2
    r_outer = size / 2 - 4
    r_inner = r_outer * 0.55
    angle = -90.0
    paths = ""
    import math
    for label, val, color in segments:
        sweep = (val / total) * 360
        if sweep <= 0:
            continue
        a1 = math.radians(angle)
        a2 = math.radians(angle + sweep)
        x1o = cx + r_outer * math.cos(a1)
        y1o = cy + r_outer * math.sin(a1)
        x2o = cx + r_outer * math.cos(a2)
        y2o = cy + r_outer * math.sin(a2)
        x1i = cx + r_inner * math.cos(a2)
        y1i = cy + r_inner * math.sin(a2)
        x2i = cx + r_inner * math.cos(a1)
        y2i = cy + r_inner * math.sin(a1)
        large = 1 if sweep > 180 else 0
        d = f"M {x1o:.1f} {y1o:.1f} A {r_outer:.1f} {r_outer:.1f} 0 {large} 1 {x2o:.1f} {y2o:.1f} L {x1i:.1f} {y1i:.1f} A {r_inner:.1f} {r_inner:.1f} 0 {large} 0 {x2i:.1f} {y2i:.1f} Z"
        paths += f'<path d="{d}" fill="{color}" stroke="#0f172a" stroke-width="1.5"/>'
        angle += sweep
    return f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}">{paths}</svg>'


class _StatCard(QFrame):
    def __init__(self, label: str, value: str = "0", color: str = "#06B6D4",
                 icon: str = "", subtitle: str = "", parent=None):
        super().__init__(parent)
        self._value_label = None
        self._sub_label = None
        self.setObjectName("StatCard")
        self.setStyleSheet(f"#StatCard{{background:{Colors.BG_SECONDARY};border:1px solid {Colors.BORDER_DEFAULT};border-radius:10px;}}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(4)

        top = QHBoxLayout()
        if icon:
            ic = QLabel(icon)
            ic.setFont(QFont("Segoe UI", 18))
            ic.setStyleSheet(f"background:{color}22;color:{color};border-radius:8px;padding:4px 8px;")
            ic.setFixedSize(44, 36)
            ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            top.addWidget(ic)
        top.addStretch()
        lay.addLayout(top)

        self._value_label = QLabel(value)
        self._value_label.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
        self._value_label.setStyleSheet(f"color:{color};background:transparent;")
        lay.addWidget(self._value_label)

        name_lbl = QLabel(label)
        name_lbl.setFont(QFont("Segoe UI", 11))
        name_lbl.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};background:transparent;")
        lay.addWidget(name_lbl)

        if subtitle:
            self._sub_label = QLabel(subtitle)
            self._sub_label.setFont(QFont("Segoe UI", 10))
            self._sub_label.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
            lay.addWidget(self._sub_label)

    def set_value(self, value: str):
        if self._value_label:
            self._value_label.setText(value)

    def set_subtitle(self, text: str):
        if self._sub_label:
            self._sub_label.setText(text)


class _ChartCard(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("ChartCard")
        self.setStyleSheet(f"#ChartCard{{background:{Colors.BG_SECONDARY};border:1px solid {Colors.BORDER_DEFAULT};border-radius:10px;}}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        t = QLabel(title)
        t.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        t.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        lay.addWidget(t)
        self._body = QVBoxLayout()
        self._body.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(self._body)
        self._body_widget: QWidget | None = None

    def set_body_html(self, html_content: str):
        if self._body_widget:
            self._body_widget.deleteLater()
        self._body_widget = QLabel()
        self._body_widget.setTextFormat(Qt.TextFormat.RichText)
        self._body_widget.setText(html_content)
        self._body_widget.setStyleSheet(f"background:transparent;color:{Colors.TEXT_PRIMARY};")
        self._body_widget.setWordWrap(True)
        self._body.addWidget(self._body_widget)


class AnalyticsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_results: list[dict] = []
        self._setup_ui()

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Topbar
        topbar = QWidget()
        topbar.setFixedHeight(52)
        topbar.setStyleSheet(f"background:{Colors.BG_SECONDARY};border-bottom:1px solid {Colors.BORDER_SUBTLE};")
        tlay = QHBoxLayout(topbar)
        tlay.setContentsMargins(20, 0, 20, 0)
        tlay.setSpacing(12)

        ttitle = QLabel("Analytics")
        ttitle.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        ttitle.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        tlay.addWidget(ttitle)
        tlay.addStretch()

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setFixedHeight(32)
        refresh_btn.setFont(QFont("Segoe UI", 11))
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.setStyleSheet(f"background:{Colors.ACCENT};color:white;border:none;border-radius:6px;padding:0 16px;")
        refresh_btn.clicked.connect(self.render_dashboard)
        tlay.addWidget(refresh_btn)
        outer.addWidget(topbar)

        # Scrollable content
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{border:none;background:transparent;}")

        content = QWidget()
        content.setStyleSheet(f"background:{Colors.BG_PRIMARY};")
        self._main_layout = QVBoxLayout(content)
        self._main_layout.setContentsMargins(20, 20, 20, 20)
        self._main_layout.setSpacing(16)

        # Top stat cards — 8 cards in 2 rows
        self._stat_cards: dict[str, _StatCard] = {}
        stat_defs = [
            ("total_searches", "Total Searches", "#06B6D4", "🔍"),
            ("total_results", "Total Results",   "#8B5CF6", "📊"),
            ("verified_count", "Verified",       "#10B981", "✅"),
            ("unverified_count", "Unverified",   "#F59E0B", "⚠"),
            ("not_found_count", "Not Found",     "#6B7280", "✗"),
            ("source_count", "Sources Used",     "#3B82F6", "🌐"),
            ("avg_confidence", "Avg Confidence", "#A78BFA", "%"),
            ("risk_score", "Risk Score",         "#EF4444", "⚡"),
        ]
        grid1 = QGridLayout()
        grid1.setSpacing(12)
        for i, (key, label, color, icon) in enumerate(stat_defs):
            card = _StatCard(label, "—", color, icon)
            self._stat_cards[key] = card
            grid1.addWidget(card, i // 4, i % 4)
        self._main_layout.addLayout(grid1)

        # Charts row 1
        row1 = QHBoxLayout()
        row1.setSpacing(14)
        self._status_chart = _ChartCard("Result Status")
        row1.addWidget(self._status_chart, 1)
        self._cat_chart = _ChartCard("Category Breakdown")
        row1.addWidget(self._cat_chart, 1)
        self._conf_chart = _ChartCard("Confidence Distribution")
        row1.addWidget(self._conf_chart, 1)
        self._main_layout.addLayout(row1)

        # Charts row 2
        self._source_chart = _ChartCard("Top Sources")
        self._main_layout.addWidget(self._source_chart)

        # Platform breakdown
        self._platform_chart = _ChartCard("Platform Distribution")
        self._main_layout.addWidget(self._platform_chart)

        self._main_layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        self.render_dashboard()

    def update_analytics(self, results: list):
        self.current_results = results
        self.render_dashboard()

    def render_dashboard(self):
        results = self.current_results

        # Pull DB stats
        db_stats: dict = {}
        try:
            from core.db.repository import Repository
            repo = Repository()
            db_stats = repo.get_stats()
        except Exception:
            pass

        # Compute from current results
        verified = [r for r in results if r.get("verification") in VERIFIED_SET]
        unverified = [r for r in results if r.get("status") == "found" and r.get("verification") not in VERIFIED_SET]
        not_found = [r for r in results if r.get("status") not in ("found", "candidate")]
        sources: dict[str, int] = {}
        categories: dict[str, int] = {}
        platforms: dict[str, int] = {}
        confidences = []

        for r in results:
            src = (r.get("source") or "Unknown").strip()
            sources[src] = sources.get(src, 0) + 1
            cat = (r.get("category") or "other").lower()
            categories[cat] = categories.get(cat, 0) + 1
            c = r.get("confidence")
            if c is not None:
                try:
                    confidences.append(float(c))
                except Exception:
                    pass
            url = (r.get("url") or "").lower()
            for plat in ("facebook", "instagram", "twitter", "tiktok", "linkedin", "telegram", "youtube", "github"):
                if plat in url or plat in src.lower():
                    platforms[plat.capitalize()] = platforms.get(plat.capitalize(), 0) + 1

        avg_conf = round(sum(confidences) / len(confidences), 1) if confidences else 0
        risk = min(100, int(len(verified) * 2 + len(unverified) * 0.5 + (100 - avg_conf) * 0.2))

        # Update stat cards
        self._stat_cards["total_searches"].set_value(str(db_stats.get("total_searches", len(results))))
        self._stat_cards["total_results"].set_value(str(len(results)))
        self._stat_cards["verified_count"].set_value(str(len(verified)))
        self._stat_cards["unverified_count"].set_value(str(len(unverified)))
        self._stat_cards["not_found_count"].set_value(str(len(not_found)))
        self._stat_cards["source_count"].set_value(str(len(sources)))
        self._stat_cards["avg_confidence"].set_value(f"{avg_conf}%")
        self._stat_cards["risk_score"].set_value(str(risk))

        # Status donut
        status_segments = [
            ("Verified", len(verified), "#10B981"),
            ("Unverified", len(unverified), "#F59E0B"),
            ("Not Found", len(not_found), "#6B7280"),
        ]
        total_s = sum(v for _, v, _ in status_segments) or 1
        donut_html = _donut_svg(status_segments)
        legend_html = "".join(
            f'<div style="display:flex;align-items:center;gap:6px;margin:3px 0;">'
            f'<span style="width:10px;height:10px;background:{c};border-radius:50%;display:inline-block;"></span>'
            f'<span style="font-size:11px;color:#94a3b8;">{label}: <b style="color:#e2e8f0;">{val}</b> ({val*100//total_s}%)</span>'
            f'</div>'
            for label, val, c in status_segments
        )
        self._status_chart.set_body_html(
            f'<div style="display:flex;align-items:center;gap:16px;">'
            f'{donut_html}<div>{"".join(legend_html.split("</div>"))}</div></div>'
            if False else
            f'<div style="display:flex;gap:12px;">'
            f'<div>{donut_html}</div>'
            f'<div style="display:flex;flex-direction:column;justify-content:center;">{"".join(f"""<div style="color:#94a3b8;font-size:11px;margin:2px 0;"><span style="color:{c};">■</span> {l}: <b style="color:#e2e8f0;">{v}</b></div>""" for l,v,c in status_segments)}</div>'
            f'</div>'
        )

        # Category breakdown
        cat_html = _bar_svg(categories, "#8B5CF6")
        self._cat_chart.set_body_html(cat_html)

        # Confidence distribution: buckets 0-20, 21-40, 41-60, 61-80, 81-100
        buckets = {"0-20": 0, "21-40": 0, "41-60": 0, "61-80": 0, "81-100": 0}
        for c in confidences:
            if c <= 20:
                buckets["0-20"] += 1
            elif c <= 40:
                buckets["21-40"] += 1
            elif c <= 60:
                buckets["41-60"] += 1
            elif c <= 80:
                buckets["61-80"] += 1
            else:
                buckets["81-100"] += 1
        self._conf_chart.set_body_html(_bar_svg(buckets, "#06B6D4"))

        # Top sources
        self._source_chart.set_body_html(_bar_svg(sources, "#3B82F6"))

        # Platform distribution
        self._platform_chart.set_body_html(
            _bar_svg(platforms, "#F59E0B") if platforms
            else '<p style="color:#64748b;font-size:12px;">No platform data in current results.</p>'
        )
