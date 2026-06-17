"""
ONIX — Sidebar Navigation Widget
Collapsible sidebar with animated icon+label navigation
"""
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QScrollArea
from PyQt6.QtCore import Qt, pyqtSignal, QSize, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QFont, QPainter, QColor, QPen

from ui.styles.colors import Colors, NAV_SECTIONS, NAV_BOTTOM
from ui.styles.layout import RADIUS_MD, SIDEBAR_COLLAPSED, SIDEBAR_EXPANDED


class NavButton(QPushButton):
    """A single navigation button in the sidebar."""

    def __init__(self, item_id: str, label: str, icon_key: str, parent=None):
        super().__init__(parent)
        self.item_id = item_id
        self.label_text = label
        self.icon_key = icon_key
        self._active = False
        self._collapsed = False

        self.setFixedHeight(40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setCheckable(True)
        self.setText(label)
        self.setFont(QFont("Segoe UI", 13))
        self._update_style()

    def set_active(self, active: bool):
        self._active = active
        self.setChecked(active)
        self._update_style()

    def set_collapsed(self, collapsed: bool):
        self._collapsed = collapsed
        if collapsed:
            self.setText("")
            self.setToolTip(self.label_text)
        else:
            self.setText(self.label_text)
            self.setToolTip("")
        self._update_style()

    def _update_style(self):
        padding_left = "38px" if not self._collapsed else "0px"
        text_align = "left" if not self._collapsed else "center"
        font_size = "13px" if not self._collapsed else "0px"
        if self._active:
            self.setStyleSheet(f"""
                QPushButton {{
                    background: {Colors.ACCENT_SUBTLE};
                    color: {Colors.ACCENT};
                    border: none;
                    border-left: 2px solid {Colors.ACCENT};
                    border-radius: 0px {RADIUS_MD}px {RADIUS_MD}px 0px;
                    text-align: {text_align};
                    padding-left: {padding_left};
                    padding-right: 12px;
                    font-weight: 500;
                    font-size: {font_size};
                }}
            """)
        else:
            self.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    color: {Colors.TEXT_MUTED};
                    border: none;
                    border-left: 2px solid transparent;
                    border-radius: 0px {RADIUS_MD}px {RADIUS_MD}px 0px;
                    text-align: {text_align};
                    padding-left: {padding_left};
                    padding-right: 12px;
                    font-size: {font_size};
                }}
                QPushButton:hover {{
                    background: {Colors.BG_SURFACE};
                    color: {Colors.TEXT_SECONDARY};
                    border-left: 2px solid {Colors.BORDER_DEFAULT};
                }}
            """)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        icon_map = {
            "dashboard": self._draw_dashboard_icon,
            "search": self._draw_search_icon,
            "results": self._draw_results_icon,
            "profile": self._draw_profile_icon,
            "graph": self._draw_graph_icon,
            "map": self._draw_map_icon,
            "timeline": self._draw_timeline_icon,
            "analytics": self._draw_analytics_icon,
            "cases": self._draw_cases_icon,
            "monitoring": self._draw_monitoring_icon,
            "report": self._draw_report_icon,
            "agents": self._draw_agents_icon,
            "ai_lab": self._draw_ai_lab_icon,
            "investigation": self._draw_investigation_icon,
            "forensic": self._draw_forensic_icon,
            "truth": self._draw_truth_icon,
            "digital_twin": self._draw_digital_twin_icon,
            "dataset_viewer": self._draw_dataset_viewer_icon,
            "image_analysis": self._draw_image_analysis_icon,
            "history": self._draw_history_icon,
            "settings": self._draw_settings_icon,
            "pipeline": self._draw_pipeline_icon,
            "data_sources": self._draw_data_sources_icon,
        }

        color = QColor(Colors.ACCENT) if self._active else QColor(Colors.TEXT_SECONDARY)
        if self.underMouse() and not self._active:
            color = QColor(Colors.TEXT_PRIMARY)

        pen = QPen(color, 1.8)
        painter.setPen(pen)

        x_offset = self.width() // 2 if self._collapsed else 24
        y_offset = self.height() // 2

        draw_fn = icon_map.get(self.icon_key)
        if draw_fn:
            draw_fn(painter, x_offset, y_offset)
        painter.end()

    def _draw_dashboard_icon(self, p, x, y):
        p.drawRect(x - 7, y - 7, 6, 6)
        p.drawRect(x + 1, y - 7, 6, 6)
        p.drawRect(x - 7, y + 1, 6, 6)
        p.drawRect(x + 1, y + 1, 6, 6)

    def _draw_search_icon(self, p, x, y):
        p.drawEllipse(x - 6, y - 6, 10, 10)
        p.drawLine(x + 3, y + 3, x + 7, y + 7)

    def _draw_results_icon(self, p, x, y):
        for i in range(3):
            yy = y - 6 + i * 6
            p.drawLine(x - 5, yy, x + 7, yy)
            p.drawRect(x - 8, yy - 1, 2, 2)

    def _draw_graph_icon(self, p, x, y):
        p.drawEllipse(x - 3, y - 8, 6, 6)
        p.drawEllipse(x - 9, y + 2, 6, 6)
        p.drawEllipse(x + 3, y + 2, 6, 6)
        p.drawLine(x, y - 2, x - 6, y + 2)
        p.drawLine(x, y - 2, x + 6, y + 2)

    def _draw_profile_icon(self, p, x, y):
        p.drawEllipse(x - 4, y - 7, 8, 8)
        p.drawArc(x - 8, y + 2, 16, 12, 0, 180 * 16)

    def _draw_timeline_icon(self, p, x, y):
        p.drawLine(x, y - 8, x, y + 8)
        p.drawEllipse(x - 2, y - 5, 4, 4)
        p.drawEllipse(x - 2, y + 1, 4, 4)

    def _draw_analytics_icon(self, p, x, y):
        p.drawLine(x - 6, y + 8, x + 6, y + 8)
        p.drawRect(x - 5, y + 2, 3, 6)
        p.drawRect(x - 1, y - 2, 3, 10)
        p.drawRect(x + 3, y - 6, 3, 14)

    def _draw_cases_icon(self, p, x, y):
        p.drawRect(x - 6, y - 4, 12, 10)
        p.drawLine(x - 2, y - 6, x + 2, y - 6)
        p.drawLine(x - 2, y - 6, x - 2, y - 4)
        p.drawLine(x + 2, y - 6, x + 2, y - 4)

    def _draw_monitoring_icon(self, p, x, y):
        p.drawEllipse(x - 6, y - 6, 12, 12)
        p.drawLine(x, y, x, y - 3)
        p.drawLine(x, y, x + 3, y)

    def _draw_map_icon(self, p, x, y):
        p.drawEllipse(x - 4, y - 7, 8, 8)
        from PyQt6.QtCore import QPointF
        from PyQt6.QtGui import QPolygonF
        poly = QPolygonF([QPointF(x, y + 7), QPointF(x - 5, y - 1), QPointF(x + 5, y - 1)])
        p.drawPolygon(poly)

    def _draw_report_icon(self, p, x, y):
        p.drawRect(x - 6, y - 8, 12, 16)
        p.drawLine(x - 3, y - 4, x + 3, y - 4)
        p.drawLine(x - 3, y - 1, x + 3, y - 1)
        p.drawLine(x - 3, y + 2, x + 1, y + 2)

    def _draw_history_icon(self, p, x, y):
        p.drawEllipse(x - 7, y - 7, 14, 14)
        p.drawLine(x, y, x, y - 5)
        p.drawLine(x, y, x + 4, y + 1)

    def _draw_settings_icon(self, p, x, y):
        p.drawEllipse(x - 4, y - 4, 8, 8)
        for angle in range(0, 360, 45):
            import math
            rad = math.radians(angle)
            x1 = x + int(6 * math.cos(rad))
            y1 = y + int(6 * math.sin(rad))
            x2 = x + int(8 * math.cos(rad))
            y2 = y + int(8 * math.sin(rad))
            p.drawLine(x1, y1, x2, y2)

    def _draw_investigation_icon(self, p, x, y):
        """Crosshair-on-folder icon — active investigation workspace."""
        p.drawRect(x - 8, y - 5, 16, 11)
        p.drawLine(x - 8, y - 5, x - 4, y - 8)
        p.drawLine(x - 4, y - 8, x + 1, y - 8)
        p.drawLine(x + 1, y - 8, x + 1, y - 5)
        p.drawEllipse(x - 3, y - 2, 6, 6)
        p.drawLine(x + 2, y + 3, x + 5, y + 6)

    def _draw_ai_lab_icon(self, p, x, y):
        """Spark icon — four-point star with an orbit dot (real AI)."""
        p.drawLine(x, y - 8, x, y + 8)
        p.drawLine(x - 8, y, x + 8, y)
        p.drawLine(x - 4, y - 4, x + 4, y + 4)
        p.drawLine(x - 4, y + 4, x + 4, y - 4)
        p.drawEllipse(x + 5, y - 8, 3, 3)

    def _draw_agents_icon(self, p, x, y):
        """Swarm icon — three connected circles."""
        p.drawEllipse(x - 2, y - 8, 5, 5)
        p.drawEllipse(x - 8, y, 5, 5)
        p.drawEllipse(x + 3, y, 5, 5)
        p.drawEllipse(x - 2, y + 4, 5, 5)
        p.drawLine(x, y - 3, x - 5, y + 2)
        p.drawLine(x, y - 3, x + 5, y + 2)
        p.drawLine(x - 5, y + 2, x, y + 6)
        p.drawLine(x + 5, y + 2, x, y + 6)

    def _draw_forensic_icon(self, p, x, y):
        """Shield icon — forensic security."""
        from PyQt6.QtCore import QPointF
        from PyQt6.QtGui import QPolygonF
        poly = QPolygonF([
            QPointF(x, y - 8),
            QPointF(x + 7, y - 4),
            QPointF(x + 7, y + 2),
            QPointF(x, y + 8),
            QPointF(x - 7, y + 2),
            QPointF(x - 7, y - 4),
        ])
        p.drawPolygon(poly)
        p.drawLine(x - 3, y, x - 1, y + 3)
        p.drawLine(x - 1, y + 3, x + 3, y - 2)

    def _draw_truth_icon(self, p, x, y):
        """Eye icon — truth verification."""
        p.drawEllipse(x - 3, y - 3, 6, 6)
        from PyQt6.QtCore import QPointF
        from PyQt6.QtGui import QPainterPath
        path = QPainterPath()
        path.moveTo(x - 8, y)
        path.quadTo(x, y - 8, x + 8, y)
        path.quadTo(x, y + 8, x - 8, y)
        p.drawPath(path)

    def _draw_digital_twin_icon(self, p, x, y):
        """DNA/Helix icon — digital twin."""
        p.drawEllipse(x - 4, y - 6, 3, 3)
        p.drawEllipse(x + 1, y - 6, 3, 3)
        p.drawEllipse(x - 6, y, 3, 3)
        p.drawEllipse(x + 3, y, 3, 3)
        p.drawEllipse(x - 4, y + 6, 3, 3)
        p.drawEllipse(x + 1, y + 6, 3, 3)
        p.drawLine(x - 2, y - 4, x + 4, y)
        p.drawLine(x + 2, y - 4, x - 4, y)
        p.drawLine(x - 4, y + 2, x + 2, y + 6)
        p.drawLine(x + 4, y + 2, x - 2, y + 6)

    def _draw_dataset_viewer_icon(self, p, x, y):
        """Database / table icon — dataset viewer."""
        # Cylinder shape (database)
        p.drawEllipse(x - 7, y - 8, 14, 5)
        p.drawLine(x - 7, y - 5, x - 7, y + 5)
        p.drawLine(x + 7, y - 5, x + 7, y + 5)
        p.drawArc(x - 7, y + 3, 14, 5, 0, -180 * 16)
        # Middle line
        p.drawArc(x - 7, y - 2, 14, 5, 0, -180 * 16)

    def _draw_image_analysis_icon(self, p, x, y):
        """Camera icon — image intelligence."""
        p.drawRect(x - 7, y - 4, 14, 11)
        p.drawEllipse(x - 3, y - 1, 6, 6)
        p.drawRect(x - 3, y - 7, 6, 3)

    def _draw_pipeline_icon(self, p, x, y):
        """Pipeline icon — connected nodes."""
        p.drawEllipse(x - 8, y - 2, 4, 4)
        p.drawEllipse(x - 2, y - 6, 4, 4)
        p.drawEllipse(x + 4, y - 2, 4, 4)
        p.drawEllipse(x - 2, y + 2, 4, 4)
        p.drawLine(x - 4, y, x - 2, y - 4)
        p.drawLine(x + 2, y - 4, x + 4, y)
        p.drawLine(x - 4, y, x - 2, y + 4)
        p.drawLine(x + 4, y, x + 2, y + 4)

    def _draw_data_sources_icon(self, p, x, y):
        """Data sources icon — stacked cylinders."""
        p.drawEllipse(x - 7, y - 8, 14, 4)
        p.drawLine(x - 7, y - 6, x - 7, y - 2)
        p.drawLine(x + 7, y - 6, x + 7, y - 2)
        p.drawArc(x - 7, y - 4, 14, 4, 0, -180 * 16)
        p.drawEllipse(x - 7, y, 14, 4)
        p.drawLine(x - 7, y + 2, x - 7, y + 6)
        p.drawLine(x + 7, y + 2, x + 7, y + 6)
        p.drawArc(x - 7, y + 4, 14, 4, 0, -180 * 16)


class Sidebar(QWidget):
    """Collapsible navigation sidebar with icon and label items."""

    navigation_changed = pyqtSignal(str)

    EXPANDED_WIDTH = SIDEBAR_EXPANDED
    COLLAPSED_WIDTH = SIDEBAR_COLLAPSED

    def __init__(self, parent=None):
        super().__init__(parent)
        self._collapsed = False
        self._current_id = "dashboard"
        self._buttons: dict[str, NavButton] = {}

        self.setObjectName("Sidebar")
        self.setFixedWidth(self.EXPANDED_WIDTH)
        self.setStyleSheet(f"""
            #Sidebar {{
                background: {Colors.BG_PRIMARY};
                border-right: 1px solid {Colors.BORDER_SUBTLE};
            }}
        """)

        self._setup_ui()

    @staticmethod
    def _render_logo(size: int):
        """Render the ONIX brand emblem (SVG) into a crisp pixmap."""
        from PyQt6.QtGui import QPixmap, QPainter
        from PyQt6.QtCore import QByteArray, QRectF, Qt as _Qt
        try:
            from PyQt6.QtSvg import QSvgRenderer
            from core.branding import logo_svg
            pm = QPixmap(size, size)
            pm.fill(_Qt.GlobalColor.transparent)
            painter = QPainter(pm)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            QSvgRenderer(QByteArray(logo_svg(size=size).encode("utf-8"))).render(painter, QRectF(0, 0, size, size))
            painter.end()
            return pm
        except Exception:
            return QPixmap()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ─── Logo / Brand ───────────────────────────
        brand = QWidget()
        brand.setFixedHeight(64)
        brand.setStyleSheet(f"background: {Colors.BG_PRIMARY}; border-bottom: 1px solid {Colors.BORDER_SUBTLE};")
        brand_layout = QHBoxLayout(brand)
        brand_layout.setContentsMargins(16, 0, 16, 0)

        self._logo_label = QLabel()
        self._logo_label.setFixedSize(34, 34)
        self._logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._logo_label.setStyleSheet("background: transparent; border: none;")
        self._logo_label.setPixmap(self._render_logo(34))
        brand_layout.addWidget(self._logo_label)

        self._brand_text = QLabel("ONIX")
        self._brand_text.setFont(QFont("Segoe UI", 14, QFont.Weight.Medium))
        self._brand_text.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent;")
        brand_layout.addWidget(self._brand_text)
        brand_layout.addStretch()

        layout.addWidget(brand)

        # ─── Navigation Items Scroll Area ───────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setStyleSheet(f"""
            QScrollArea {{
                background: {Colors.BG_PRIMARY};
                border: none;
            }}
            QScrollBar:vertical {{
                background: {Colors.BG_PRIMARY};
                width: 4px;
            }}
            QScrollBar::handle:vertical {{
                background: {Colors.BORDER_LIGHT};
                border-radius: 2px;
                min-height: 20px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                background: transparent;
                height: 0px;
            }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: transparent;
            }}
        """)

        nav_widget = QWidget()
        nav_widget.setStyleSheet(f"background: {Colors.BG_PRIMARY};")
        nav_layout = QVBoxLayout(nav_widget)
        nav_layout.setContentsMargins(0, 10, 0, 10)
        nav_layout.setSpacing(6)

        for section in NAV_SECTIONS:
            if section.get("label"):
                section_label = QLabel(section["label"].upper())
                section_label.setProperty("sectionLabel", True)
                section_label.setStyleSheet(f"""
                    color: {Colors.TEXT_DISABLED};
                    font-size: 11px;
                    font-weight: 600;
                    padding: 12px 16px 4px 16px;
                    background: transparent;
                    border: none;
                """)
                nav_layout.addWidget(section_label)
            for item in section["items"]:
                btn = NavButton(item["id"], item["label"], item["icon"])
                btn.clicked.connect(lambda checked, iid=item["id"]: self._on_nav_click(iid))
                self._buttons[item["id"]] = btn
                nav_layout.addWidget(btn)

        nav_layout.addStretch(1)

        for item in NAV_BOTTOM:
            btn = NavButton(item["id"], item["label"], item["icon"])
            btn.clicked.connect(lambda checked, iid=item["id"]: self._on_nav_click(iid))
            self._buttons[item["id"]] = btn
            nav_layout.addWidget(btn)

        scroll.setWidget(nav_widget)

        layout.addWidget(scroll, 1)

        # Collapse toggle button
        self._toggle_btn = _SidebarToggleButton()
        self._toggle_btn.setFixedHeight(36)
        self._toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {Colors.TEXT_MUTED};
                border: none;
                border-top: 1px solid {Colors.BORDER_SUBTLE};
                border-radius: 0;
            }}
            QPushButton:hover {{
                background: {Colors.BG_SURFACE};
            }}
        """)
        self._toggle_btn.clicked.connect(self.toggle_collapse)
        layout.addWidget(self._toggle_btn)

        # Set initial active
        self._buttons["dashboard"].set_active(True)

    def _on_nav_click(self, item_id: str):
        if item_id == self._current_id:
            return
        # Deactivate previous
        if self._current_id in self._buttons:
            self._buttons[self._current_id].set_active(False)
        # Activate new
        self._current_id = item_id
        self._buttons[item_id].set_active(True)
        self.navigation_changed.emit(item_id)

    def toggle_collapse(self):
        self._collapsed = not self._collapsed
        target_width = self.COLLAPSED_WIDTH if self._collapsed else self.EXPANDED_WIDTH

        anim = QPropertyAnimation(self, b"minimumWidth")
        anim.setDuration(200)
        anim.setStartValue(self.width())
        anim.setEndValue(target_width)
        anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        anim.start()
        self._anim = anim  # prevent GC

        anim2 = QPropertyAnimation(self, b"maximumWidth")
        anim2.setDuration(200)
        anim2.setStartValue(self.width())
        anim2.setEndValue(target_width)
        anim2.setEasingCurve(QEasingCurve.Type.InOutCubic)
        anim2.start()
        self._anim2 = anim2

        for btn in self._buttons.values():
            btn.set_collapsed(self._collapsed)

        self._brand_text.setVisible(not self._collapsed)
        self._toggle_btn.set_collapsed(self._collapsed)

    def set_active(self, item_id: str):
        self._on_nav_click(item_id)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(Colors.BG_PRIMARY))
        painter.end()
        super().paintEvent(event)


class _SidebarToggleButton(QPushButton):
    def __init__(self, parent=None):
        super().__init__("", parent)
        self._collapsed = False

    def set_collapsed(self, collapsed: bool):
        self._collapsed = collapsed
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(Colors.TEXT_MUTED), 1.5))
        cy = self.height() // 2
        if self._collapsed:
            painter.drawLine(10, cy - 4, 14, cy)
            painter.drawLine(14, cy, 10, cy + 4)
        else:
            painter.drawLine(14, cy - 4, 10, cy)
            painter.drawLine(10, cy, 14, cy + 4)
        painter.end()
