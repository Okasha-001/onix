"""
ONIX — Search Page
Primary search interface with multi-mode input and live results preview
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,
    QPushButton, QFrame, QGridLayout
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPainter, QColor

from ui.styles.colors import Colors
from ui.widgets.search_input import SearchInput
from ui.widgets.loading_spinner import LoadingSpinner, PulseLoader
from ui.widgets.result_card import ResultCard


class SearchPage(QWidget):
    """Search page with multi-mode input, progress tracking, and live results."""

    search_requested = pyqtSignal(str, str)  # (type, query)
    result_pin_requested = pyqtSignal(dict)
    result_route_requested = pyqtSignal(dict, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._results = []
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        # ─── Header ────────────────────────────────
        header = QLabel("OSINT Search")
        header.setFont(QFont("Segoe UI", 16, QFont.Weight.DemiBold))
        header.setText("OSINT Search")
        header.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent;")
        layout.addWidget(header)

        desc = QLabel("Search public sources, authorized local datasets, and case evidence. Select a search type and enter your query.")
        desc.setFont(QFont("Segoe UI", 13))
        desc.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; background: transparent;")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        # ─── Search Input ──────────────────────────
        self._search_input = SearchInput()
        self._search_input.search_submitted.connect(self._on_search)
        layout.addWidget(self._search_input)

        # ─── Loading Indicator ─────────────────────
        loading_container = QHBoxLayout()
        loading_container.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._spinner = LoadingSpinner(size=32)
        self._spinner.hide()
        loading_container.addWidget(self._spinner)

        self._loading_label = QLabel("Searching across platforms...")
        self._loading_label.setFont(QFont("Segoe UI", 13))
        self._loading_label.setStyleSheet(f"color: {Colors.ACCENT}; background: transparent;")
        self._loading_label.hide()
        loading_container.addWidget(self._loading_label)

        layout.addLayout(loading_container)

        # ─── Results Area ──────────────────────────
        self._results_header = QHBoxLayout()
        self._results_count = QLabel("")
        self._results_count.setFont(QFont("Segoe UI", 13, QFont.Weight.DemiBold))
        self._results_count.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent;")
        self._results_header.addWidget(self._results_count)
        self._results_header.addStretch()

        # View Results button — shows when results exist
        self._view_btn = QPushButton("View All Results")
        self._view_btn.setObjectName("secondary")
        self._view_btn.setText("View All Results")
        self._view_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._view_btn.setFixedHeight(32)
        self._view_btn.setStyleSheet(f"""
            QPushButton {{
                background: {Colors.BG_SURFACE};
                border: 1px solid {Colors.BORDER_SUBTLE};
                border-radius: 8px;
                color: {Colors.TEXT_SECONDARY};
                padding: 0 14px;
                font-weight: 400;
                font-size: 13px;
            }}
            QPushButton:hover {{
                background: {Colors.BG_ELEVATED};
                border-color: {Colors.BORDER_DEFAULT};
                color: {Colors.TEXT_PRIMARY};
            }}
        """)
        self._view_btn.hide()
        self._results_header.addWidget(self._view_btn)

        layout.addLayout(self._results_header)

        # Scrollable results
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self._results_container = QWidget()
        self._results_layout = QVBoxLayout(self._results_container)
        self._results_layout.setContentsMargins(0, 0, 0, 0)
        self._results_layout.setSpacing(10)
        self._results_layout.addStretch()

        # Empty state
        self._empty_state = QWidget()
        empty_layout = QVBoxLayout(self._empty_state)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.setSpacing(12)

        empty_icon = QLabel("Search")
        empty_icon.setFont(QFont("Segoe UI", 14, QFont.Weight.Medium))
        empty_icon.setText("Search")
        empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_icon.setStyleSheet("background: transparent;")
        empty_layout.addWidget(empty_icon)

        empty_text = QLabel("Enter a query above to start searching")
        empty_text.setFont(QFont("Segoe UI", 13))
        empty_text.setStyleSheet(f"color: {Colors.TEXT_MUTED}; background: transparent;")
        empty_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(empty_text)

        empty_hint = QLabel("Supports usernames, person names, emails, phones, domains, IPs, keywords, and URLs")
        empty_hint.setFont(QFont("Segoe UI", 11))
        empty_hint.setStyleSheet(f"color: {Colors.TEXT_DISABLED}; background: transparent;")
        empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(empty_hint)

        self._results_layout.insertWidget(0, self._empty_state)

        self._scroll.setWidget(self._results_container)
        layout.addWidget(self._scroll, 1)

    def _on_search(self, search_type: str, query: str):
        # Clear previous results before new search
        self.clear_results()
        self.search_requested.emit(search_type, query)

    def set_search_type(self, search_type: str):
        """Select search mode from command palette or shortcuts."""
        for i in range(self._search_input._type_combo.count()):
            if self._search_input._type_combo.itemData(i) == search_type:
                self._search_input._type_combo.setCurrentIndex(i)
                break

    def show_loading(self, message: str = "Searching across platforms..."):
        self._spinner.start()
        self._loading_label.setText(message)
        self._loading_label.show()
        self._search_input.set_enabled(False)
        self._empty_state.hide()

    def hide_loading(self):
        self._spinner.stop()
        self._loading_label.hide()
        self._search_input.set_enabled(True)

    def clear_results(self):
        # Remove all widgets except the stretch at the end
        while self._results_layout.count() > 1:
            child = self._results_layout.takeAt(0)
            if child.widget() and child.widget() != self._empty_state:
                child.widget().deleteLater()
        self._results = []
        self._results_count.setText("")
        self._view_btn.hide()
        self._empty_state.show()
        # Re-insert empty state at position 0 if not there
        if self._empty_state.parent() != self._results_container:
            self._results_layout.insertWidget(0, self._empty_state)

    def add_result(self, data: dict):
        self._empty_state.hide()
        self._results.append(data)
        card = ResultCard(data)
        card.pin_requested.connect(self.result_pin_requested.emit)
        card.route_requested.connect(self.result_route_requested.emit)
        # Insert before stretch
        self._results_layout.insertWidget(self._results_layout.count() - 1, card)
        
        verified_values = {"verified", "platform_verified", "local_authorized", "identity_resolution"}
        found_count = sum(
            1 for r in self._results
            if r.get("status") == "found" and r.get("verification") in verified_values
        )
        self._results_count.setText(
            f"Found {len(self._results)} results  •  "
            f"{found_count} confirmed  •  "
            f"{len(self._results) - found_count} not found/error"
        )
        self._view_btn.show()

    def set_results(self, results: list[dict]):
        self.clear_results()
        for r in results:
            self.add_result(r)
        if not results:
            self._empty_state.show()
