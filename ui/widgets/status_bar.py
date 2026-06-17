"""
ONIX — Status Bar Widget
Bottom status bar with connection status, progress, and metadata
"""
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QProgressBar
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QPainter, QColor

from ui.styles.colors import Colors


class StatusBar(QWidget):
    """Bottom status bar showing app state, progress, and connection status."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(28)
        self._setup_ui()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(16)

        # Status indicator
        self._status_dot = QLabel("●")
        self._status_dot.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        self._status_dot.setText("ON")
        self._status_dot.setStyleSheet(f"color: {Colors.SUCCESS}; background: transparent;")
        layout.addWidget(self._status_dot)

        self._status_text = QLabel("Ready")
        self._status_text.setFont(QFont("Segoe UI", 10))
        self._status_text.setStyleSheet(f"color: {Colors.TEXT_MUTED}; background: transparent;")
        layout.addWidget(self._status_text)

        # Progress bar (hidden by default)
        self._progress = QProgressBar()
        self._progress.setFixedWidth(150)
        self._progress.setFixedHeight(6)
        self._progress.setTextVisible(False)
        self._progress.hide()
        layout.addWidget(self._progress)

        layout.addStretch()

        # Info labels
        self._info_label = QLabel("")
        self._info_label.setFont(QFont("Segoe UI", 10))
        self._info_label.setStyleSheet(f"color: {Colors.TEXT_MUTED}; background: transparent;")
        layout.addWidget(self._info_label)

        # Version
        version_label = QLabel("ONIX v2.0.0")
        version_label.setFont(QFont("Segoe UI", 10))
        version_label.setStyleSheet(f"color: {Colors.TEXT_DISABLED}; background: transparent;")
        layout.addWidget(version_label)

    def set_status(self, text: str, status: str = "ready"):
        self._status_text.setText(text)
        color_map = {
            "ready": Colors.SUCCESS,
            "working": Colors.WARNING,
            "error": Colors.ERROR,
            "info": Colors.INFO,
        }
        self._status_dot.setStyleSheet(
            f"color: {color_map.get(status, Colors.TEXT_MUTED)}; background: transparent;"
        )

    def set_progress(self, value: int, maximum: int = 100):
        self._progress.setMaximum(maximum)
        self._progress.setValue(value)
        self._progress.show()
        if value >= maximum:
            self._progress.hide()

    def set_info(self, text: str):
        self._info_label.setText(text)

    def hide_progress(self):
        self._progress.hide()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(Colors.BG_DARKEST))
        # Top border line
        painter.setPen(QColor(Colors.BORDER_DEFAULT))
        painter.drawLine(0, 0, self.width(), 0)
        painter.end()
