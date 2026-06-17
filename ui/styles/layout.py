"""Shared layout constants and helpers for ONIX desktop pages."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLayout, QScrollArea, QSplitter, QVBoxLayout, QWidget

# 4px base spacing scale
SPACE_1 = 4
SPACE_2 = 8
SPACE_3 = 12
SPACE_4 = 16
SPACE_5 = 24
SPACE_6 = 32
SPACE_7 = 48

PAGE_MARGIN_H = 24
PAGE_MARGIN_V = 20
CARD_PADDING = 16

# Standard page chrome (inside QStackedWidget, below top bar)
PAGE_MARGINS = (PAGE_MARGIN_H, PAGE_MARGIN_V, PAGE_MARGIN_H, PAGE_MARGIN_V)
PAGE_SPACING = SPACE_4
SCROLL_PAGE_MARGINS = (PAGE_MARGIN_H, PAGE_MARGIN_V, PAGE_MARGIN_H, SPACE_5)

RADIUS_SM = 4
RADIUS_MD = 8
RADIUS_LG = 10
RADIUS_XL = 14

SPLITTER_HANDLE_WIDTH = 6
EVIDENCE_PANEL_DEFAULT = 384  # wider default so Nota reads as full cards, not a clipped strip
EVIDENCE_PANEL_MIN = 312
EVIDENCE_PANEL_MAX = 640   # the analyst can drag Nota to nearly half the window
RUNTIME_CONSOLE_EXPANDED = 180

SIDEBAR_EXPANDED = 220
SIDEBAR_COLLAPSED = 52


def apply_page_layout(layout: QVBoxLayout) -> None:
    """Standard margins/spacing for full-page layouts."""
    layout.setContentsMargins(*PAGE_MARGINS)
    layout.setSpacing(PAGE_SPACING)


def apply_scroll_content_layout(layout: QVBoxLayout) -> None:
    layout.setContentsMargins(*SCROLL_PAGE_MARGINS)
    layout.setSpacing(SPACE_4)


def fill_page(layout: QVBoxLayout, widget: QWidget, stretch: int = 1) -> None:
    """Add widget with stretch so content uses remaining viewport height."""
    layout.addWidget(widget, stretch)


def make_page_scroll(inner: QWidget) -> QScrollArea:
    """Wrap page content in a borderless scroll area."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QScrollArea.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
    scroll.setWidget(inner)
    return scroll


def configure_horizontal_splitter(
    splitter: QSplitter,
    *,
    left_ratio: float = 0.38,
    handle_width: int = SPLITTER_HANDLE_WIDTH,
) -> None:
    """Consistent splitter behavior across pages."""
    splitter.setChildrenCollapsible(False)
    splitter.setHandleWidth(handle_width)
    splitter.setStretchFactor(0, 1)
    splitter.setStretchFactor(1, 1)
    total = max(splitter.width(), 800)
    left = int(total * left_ratio)
    splitter.setSizes([left, max(total - left, 200)])
