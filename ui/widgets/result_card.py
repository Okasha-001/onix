"""Result card widget with neutral, compact styling."""
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPainter, QColor, QPen, QCursor
from PyQt6.QtWidgets import QApplication

from ui.styles.colors import Colors
from ui.styles.layout import RADIUS_SM, RADIUS_LG
from core.utils.url_validator import safe_open_url

class ResultCard(QWidget):
    """Card displaying a single search result with rich data."""

    clicked = pyqtSignal(dict)
    open_url = pyqtSignal(str)
    pin_requested = pyqtSignal(dict)
    route_requested = pyqtSignal(dict, str)

    def __init__(self, data: dict = None, parent=None):
        super().__init__(parent)
        self._data = data or {}
        self._hovered = False
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setMinimumHeight(132)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        source = self._data.get("source", "Unknown")
        top_row.addWidget(self._make_badge(source, "info"))

        status = self._data.get("status", "found")
        status_style = "success" if status == "found" else "default"
        top_row.addWidget(self._make_badge(status, status_style))
        
        category = self._data.get("category", "")
        if category:
            top_row.addWidget(self._make_badge(category, "default"))

        breached = self._data.get("breach_found", False)
        if breached:
            top_row.addWidget(self._make_badge("breached", "danger"))

        top_row.addStretch()

        resp_time = self._data.get("response_time", "")
        if resp_time:
            top_row.addWidget(self._make_badge(resp_time, "default"))

        layout.addLayout(top_row)

        text_col = QVBoxLayout()
        text_col.setSpacing(4)

        title = self._data.get("title", self._data.get("url", "No Title"))
        title_label = QLabel(title)
        title_label.setFont(QFont("Segoe UI", 14, QFont.Weight.Medium))
        title_label.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent;")
        title_label.setWordWrap(True)
        text_col.addWidget(title_label)

        url = self._data.get("url", "")
        if url:
            url_label = QLabel(url)
            url_label.setFont(QFont("Segoe UI", 11))
            url_label.setStyleSheet(f"color: {Colors.ACCENT}; background: transparent;")
            url_label.setWordWrap(True)
            text_col.addWidget(url_label)

        desc = self._data.get("description", "")
        bio = self._data.get("bio", "")
        display_text = bio if bio else desc
        if display_text:
            desc_label = QLabel(display_text[:120] + ("..." if len(display_text) > 120 else ""))
            desc_label.setFont(QFont("Segoe UI", 13))
            desc_label.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; background: transparent;")
            desc_label.setWordWrap(True)
            text_col.addWidget(desc_label)
        layout.addLayout(text_col)

        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(16)

        followers = self._data.get("followers", None)
        following = self._data.get("following", None)
        if followers is not None:
            stats = QLabel(f"{followers:,} followers")
            if following is not None:
                stats.setText(stats.text() + f" | {following:,} following")
            stats.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; font-size: 11px;")
            bottom_row.addWidget(stats)

        age = self._data.get("account_age", "")
        if age:
            age_badge = QLabel(age)
            age_badge.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; font-size: 11px;")
            bottom_row.addWidget(age_badge)

        bottom_row.addStretch()

        pin_btn = self._make_action_btn("Pin", primary=True)
        pin_btn.setToolTip("Pin this candidate/result to the persistent Nota panel")
        pin_btn.clicked.connect(lambda _, d=self._data: self.pin_requested.emit(d))
        bottom_row.addWidget(pin_btn)

        agent_btn = self._make_action_btn("Agent")
        agent_btn.setToolTip("Send this item to the agent router")
        agent_btn.clicked.connect(lambda _, d=self._data: self.route_requested.emit(d, "agent"))
        bottom_row.addWidget(agent_btn)

        map_btn = self._make_action_btn("Map")
        map_btn.setToolTip("Send this item to geospatial analysis")
        map_btn.clicked.connect(lambda _, d=self._data: self.route_requested.emit(d, "map"))
        bottom_row.addWidget(map_btn)

        raw = self._data.get("raw_data") or {}
        search_url = raw.get("search_url") if isinstance(raw, dict) else ""
        if search_url and search_url != url:
            search_btn = self._make_action_btn("Search")
            search_btn.setToolTip("Open platform search results page")
            search_btn.clicked.connect(lambda _, u=search_url: safe_open_url(u))
            bottom_row.addWidget(search_btn)

        if url:
            copy_btn = self._make_action_btn("Copy URL")
            copy_btn.clicked.connect(lambda _, u=url: QApplication.clipboard().setText(u))
            bottom_row.addWidget(copy_btn)

            open_btn = self._make_action_btn("Open")
            open_btn.clicked.connect(lambda _, u=url: safe_open_url(u))
            bottom_row.addWidget(open_btn)

        layout.addLayout(bottom_row)

    def _make_badge(self, text: str, style: str = "default") -> QLabel:
        label = QLabel(text.upper())
        label.setFont(QFont("Segoe UI", 11, QFont.Weight.Medium))
        label.setFixedHeight(18)
        styles = {
            "default": f"color: {Colors.TEXT_MUTED}; background: {Colors.BG_SURFACE}; border: 1px solid {Colors.BORDER_SUBTLE};",
            "success": f"color: {Colors.SUCCESS_TEXT}; background: {Colors.SUCCESS_BG}; border: 1px solid {Colors.ACCENT_BORDER};",
            "warning": f"color: {Colors.WARNING_TEXT}; background: {Colors.WARNING_BG}; border: 1px solid {Colors.WARNING};",
            "danger": f"color: {Colors.DANGER_TEXT}; background: {Colors.DANGER_BG}; border: 1px solid {Colors.DANGER};",
            "info": f"color: {Colors.INFO_TEXT}; background: {Colors.INFO_BG}; border: 1px solid {Colors.INFO};",
        }
        label.setStyleSheet(f"border-radius: {RADIUS_SM}px; padding: 0 6px; {styles.get(style, styles['default'])}")
        return label

    def _make_action_btn(self, text: str, primary: bool = False) -> QPushButton:
        btn = QPushButton(text)
        btn.setFixedHeight(26)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if primary:
            btn.setStyleSheet(
                f"QPushButton {{ background: {Colors.ACCENT_SUBTLE}; color: {Colors.ACCENT}; border: 1px solid {Colors.ACCENT_BORDER}; border-radius: {RADIUS_SM}px; font-size: 11px; font-weight: 500; padding: 0 10px; }}"
                f"QPushButton:hover {{ background: {Colors.BG_ELEVATED}; }}"
            )
        else:
            btn.setStyleSheet(
                f"QPushButton {{ background: transparent; color: {Colors.TEXT_MUTED}; border: 1px solid {Colors.BORDER_SUBTLE}; border-radius: {RADIUS_SM}px; font-size: 11px; padding: 0 10px; }}"
                f"QPushButton:hover {{ color: {Colors.TEXT_SECONDARY}; border-color: {Colors.BORDER_DEFAULT}; background: {Colors.BG_SURFACE}; }}"
            )
        return btn

    def set_data(self, data: dict):
        self._data = data
        self._clear_layout(self.layout())
        self._setup_ui()

    def _clear_layout(self, layout):
        """Recursively clear all widgets and sub-layouts to prevent memory leaks."""
        if layout is None:
            return
        while layout.count():
            child = layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
            elif child.layout():
                self._clear_layout(child.layout())

    def enterEvent(self, event):
        self._hovered = True
        self.update()

    def leaveEvent(self, event):
        self._hovered = False
        self.update()

    def mousePressEvent(self, event):
        self.clicked.emit(self._data)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(1, 1, -1, -1)
        bg_color = QColor(Colors.BG_ELEVATED if self._hovered else Colors.BG_SECONDARY)
        painter.setBrush(bg_color)
        border_color = QColor(Colors.BORDER_DEFAULT if self._hovered else Colors.BORDER_SUBTLE)
        pen = QPen(border_color, 1)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, RADIUS_LG, RADIUS_LG)
        painter.end()
