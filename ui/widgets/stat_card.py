"""Statistics card widget — open-design metric tile.

Tinted icon chip + label on top, big value below, optional caption, and a
hover that lifts the border to the accent. The constructor signature is kept
backward compatible with every existing caller.
"""
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QSizePolicy
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont

from ui.styles.colors import Colors
from ui.styles.components import icon_chip
from ui.styles.layout import RADIUS_LG, RADIUS_MD


class StatCard(QFrame):
    """Metric card with an icon chip, title, value, and optional subtitle."""

    def __init__(self, title: str, value: str, subtitle: str = "",
                 icon: str = "📊", trend: str = "", trend_positive: bool = True,
                 accent_color: str = None, parent=None):
        super().__init__(parent)
        self._title = title
        self._value = value
        self._subtitle = subtitle
        self._icon = icon
        self._accent = accent_color or Colors.ACCENT

        self.setObjectName("StatCard")
        self.setMinimumHeight(104)
        self.setMinimumWidth(150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            f"QFrame#StatCard {{ background:{Colors.BG_SECONDARY};"
            f" border:1px solid {Colors.BORDER_DEFAULT}; border-radius:{RADIUS_LG}px; }}"
            f"QFrame#StatCard:hover {{ border-color:{self._accent}; }}"
        )
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(10)
        # Crisp line-icon chip tinted with the accent.
        top.addWidget(icon_chip(self._icon, self._accent, box=30, icon_size=16))

        title_label = QLabel(self._title)
        title_label.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        title_label.setStyleSheet(f"color:{Colors.TEXT_SECONDARY}; background:transparent;")
        title_label.setWordWrap(True)
        top.addWidget(title_label, 1)
        layout.addLayout(top)

        value_label = QLabel(self._value)
        value_label.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
        value_label.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
        layout.addWidget(value_label)
        self._value_label = value_label

        sub_label = QLabel(self._subtitle)
        sub_label.setFont(QFont("Segoe UI", 10))
        sub_label.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent;")
        sub_label.setVisible(bool(self._subtitle))
        layout.addWidget(sub_label)
        self._sub_label = sub_label

    def update_value(self, value: str, subtitle: str = None):
        self._value_label.setText(value)
        if subtitle is not None and hasattr(self, "_sub_label"):
            self._sub_label.setText(subtitle)
            self._sub_label.setVisible(bool(subtitle))
