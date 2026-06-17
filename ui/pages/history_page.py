"""
ONIX — History Page
Past search sessions and saved results browser

Reference migration to the shared design-kit: header via PageHeader, empty
state via the EmptyState component (vector icon), no emoji in chrome.
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit, QMessageBox
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QColor
from ui.styles.colors import Colors
from ui.styles.components import PageHeader, EmptyState


class HistoryPage(QWidget):
    restore_requested = pyqtSignal(int)
    delete_requested = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._history_data = []
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        # ─── Header (shared PageHeader: title + subtitle + right actions) ───
        header = PageHeader("Search History",
                            "Browse, re-open, or delete past investigations")

        self._filter_input = QLineEdit()
        self._filter_input.setPlaceholderText("Filter history…")
        self._filter_input.setFixedWidth(250)
        self._filter_input.setFixedHeight(34)
        self._filter_input.setStyleSheet(f"""
            QLineEdit {{
                background: {Colors.BG_INPUT};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px;
                padding: 0 14px;
                color: {Colors.TEXT_PRIMARY};
                font-size: 13px;
            }}
            QLineEdit:focus {{ border-color: {Colors.ACCENT_CYAN}; }}
        """)
        self._filter_input.textChanged.connect(self._apply_filter)
        header.add_action(self._filter_input)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setObjectName("secondary")
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.setFixedHeight(34)
        refresh_btn.setStyleSheet(f"""
            QPushButton {{
                background: {Colors.BG_SURFACE};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px;
                color: {Colors.TEXT_PRIMARY};
                padding: 0 16px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                border-color: {Colors.ACCENT_CYAN};
                color: {Colors.ACCENT_CYAN};
            }}
        """)
        refresh_btn.clicked.connect(self.refresh)
        header.add_action(refresh_btn)

        layout.addWidget(header)

        # ─── Stats Row ─────────────────────────────
        self._stats_label = QLabel("No searches recorded yet")
        self._stats_label.setFont(QFont("Segoe UI", 12))
        self._stats_label.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; background: transparent;")
        layout.addWidget(self._stats_label)

        # ─── Table ─────────────────────────────────
        self._table = QTableWidget()
        self._table.setColumnCount(5)
        self._table.setHorizontalHeaderLabels(["Date", "Type", "Query", "Results", "Actions"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(0, 160)
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(1, 100)
        self._table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(3, 80)
        self._table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(4, 120)
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.verticalHeader().setVisible(False)
        self._table.setShowGrid(False)
        self._table.setRowCount(0)
        layout.addWidget(self._table, 1)

        # ─── Empty State (shared component, vector clock icon) ─────────────
        self._empty_state = EmptyState(
            "No search history yet",
            "Run some searches to build your history.",
            icon="clock",
        )
        self._empty_state.hide()
        layout.addWidget(self._empty_state)

    def refresh(self):
        """Load history from database."""
        try:
            from core.db.repository import Repository
            repo = Repository()
            history = repo.get_search_history(limit=100)
            self._history_data = history
            self._populate_table(history)
        except Exception as e:
            self._stats_label.setText(f"Error loading history: {e}")

    def _populate_table(self, history: list[dict]):
        if not history:
            self._table.hide()
            self._empty_state.show()
            self._stats_label.setText("No searches recorded yet")
            return

        self._table.show()
        self._empty_state.hide()
        self._table.setRowCount(len(history))
        self._stats_label.setText(f"Showing {len(history)} past searches")

        for i, entry in enumerate(history):
            # Date
            date_item = QTableWidgetItem(entry.get("date", ""))
            date_item.setForeground(QColor(Colors.TEXT_SECONDARY))
            self._table.setItem(i, 0, date_item)

            # Type (plain label — no emoji, consistent with the rest of the app)
            stype = entry.get("type", "")
            type_item = QTableWidgetItem(stype.capitalize())
            type_item.setForeground(QColor(Colors.ACCENT_CYAN))
            self._table.setItem(i, 1, type_item)

            # Query
            query_item = QTableWidgetItem(entry.get("query", ""))
            query_item.setForeground(QColor(Colors.TEXT_PRIMARY))
            self._table.setItem(i, 2, query_item)

            # Result count
            count_item = QTableWidgetItem(str(entry.get("result_count", 0)))
            count_item.setForeground(QColor(Colors.ACCENT_PURPLE))
            count_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self._table.setItem(i, 3, count_item)

            # Actions — Open / Delete
            actions_widget = QWidget()
            actions_layout = QHBoxLayout(actions_widget)
            actions_layout.setContentsMargins(4, 2, 4, 2)
            actions_layout.setSpacing(4)

            search_id = entry.get("id", 0)

            restore_btn = QPushButton("Open")
            restore_btn.setToolTip("Restore this search")
            restore_btn.setFixedSize(48, 28)
            restore_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            restore_btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    border: 1px solid {Colors.BORDER_DEFAULT};
                    border-radius: 6px;
                    color: {Colors.TEXT_PRIMARY};
                    font-size: 12px;
                    padding: 0;
                }}
                QPushButton:hover {{
                    background: rgba(6, 182, 212, 38);
                    border-color: {Colors.ACCENT_CYAN};
                }}
            """)
            restore_btn.clicked.connect(lambda checked, sid=search_id: self.restore_requested.emit(sid))
            actions_layout.addWidget(restore_btn)

            delete_btn = QPushButton("Del")
            delete_btn.setToolTip("Delete this saved search")
            delete_btn.setFixedSize(44, 28)
            delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            delete_btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    border: 1px solid {Colors.BORDER_DEFAULT};
                    border-radius: 6px;
                    color: {Colors.ERROR};
                    font-size: 11px;
                    padding: 0;
                }}
                QPushButton:hover {{
                    background: rgba(244, 63, 94, 38);
                    border-color: {Colors.ERROR};
                }}
            """)
            delete_btn.clicked.connect(lambda checked, sid=search_id: self._confirm_delete(sid))
            actions_layout.addWidget(delete_btn)

            self._table.setCellWidget(i, 4, actions_widget)

    def _confirm_delete(self, search_id: int):
        reply = QMessageBox.question(
            self,
            "Delete Search",
            "Delete this saved search and its result rows?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.delete_requested.emit(search_id)

    def _apply_filter(self, text: str):
        """Filter history by query text."""
        if not text:
            self._populate_table(self._history_data)
            return
        text_lower = text.lower()
        filtered = [
            h for h in self._history_data
            if text_lower in h.get("query", "").lower()
            or text_lower in h.get("type", "").lower()
        ]
        self._populate_table(filtered)

    def set_history(self, history: list[dict]):
        """Set history data directly (legacy support)."""
        self._history_data = history
        self._populate_table(history)
