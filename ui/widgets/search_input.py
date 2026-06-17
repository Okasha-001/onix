"""
ONIX search input widget.

The input exposes safe OSINT modes and keeps local dataset search tied to
authorized sources declared in datasets/sources_manifest.json.
"""
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLineEdit,
    QPushButton, QComboBox
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont

from ui.styles.colors import Colors


SEARCH_TYPES = [
    {"id": "auto", "label": "Auto Detect", "icon": "AI", "placeholder": "Type anything — email, username, phone, domain, IP, crypto wallet… ONIX detects what it is"},
    {"id": "username", "label": "Username", "icon": "@", "placeholder": "Enter a username to check public platforms..."},
    {"id": "person", "label": "Person (Name)", "icon": "🧑", "placeholder": "Enter a full name (English or Arabic) to find accounts..."},
    {"id": "email", "label": "Email", "icon": "EM", "placeholder": "Enter an email for domain, breach metadata, and candidate public handles..."},
    {"id": "phone", "label": "Phone", "icon": "PH", "placeholder": "Enter a phone number for validation, carrier, and region metadata..."},
    {"id": "keyword", "label": "Keyword", "icon": "KW", "placeholder": "Enter a keyword, name, organization, or phrase..."},
    {"id": "local", "label": "Local Data", "icon": "DB", "placeholder": "Search authorized local datasets and case exports..."},
    {"id": "domain", "label": "Domain", "icon": "DM", "placeholder": "Enter a domain, for example example.com..."},
    {"id": "ip", "label": "IP Address", "icon": "IP", "placeholder": "Enter an IP address for geo and reputation checks..."},
    {"id": "url", "label": "URL", "icon": "URL", "placeholder": "Enter a full URL to analyze..."},
    {"id": "hash", "label": "Hash", "icon": "#", "placeholder": "Enter an MD5, SHA1, SHA256 hash, or text to hash..."},
    {"id": "crypto", "label": "Crypto", "icon": "BTC", "placeholder": "Enter a Bitcoin or Ethereum address..."},
    {"id": "breach", "label": "Breach", "icon": "BR", "placeholder": "Enter an email or username to check authorized breach metadata APIs..."},
]


class SearchInput(QWidget):
    """Advanced multi-mode search input widget."""

    search_submitted = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(12)

        search_container = QWidget()
        search_container.setObjectName("SearchInputPanel")
        search_container.setStyleSheet(f"""
            #SearchInputPanel {{
                background: {Colors.BG_SECONDARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 12px;
            }}
        """)
        container_layout = QHBoxLayout(search_container)
        container_layout.setContentsMargins(6, 6, 6, 6)
        container_layout.setSpacing(8)

        self._type_combo = QComboBox()
        for stype in SEARCH_TYPES:
            icon = stype["icon"] if str(stype["icon"]).isascii() else stype["label"][:2].upper()
            self._type_combo.addItem(f"{icon}  {stype['label']}", stype["id"])
        self._type_combo.setMinimumWidth(130)
        self._type_combo.setMaximumWidth(200)
        self._type_combo.setFixedHeight(40)
        self._type_combo.currentIndexChanged.connect(self._on_type_changed)
        self._type_combo.setStyleSheet(f"""
            QComboBox {{
                background: {Colors.BG_SURFACE};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px;
                padding: 4px 12px;
                color: {Colors.TEXT_PRIMARY};
                font-size: 12px;
                font-weight: 600;
            }}
            QComboBox:hover {{ border-color: {Colors.ACCENT_CYAN}; }}
            QComboBox::drop-down {{ border: none; width: 24px; }}
            QComboBox::down-arrow {{
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-top: 5px solid {Colors.TEXT_SECONDARY};
                margin-right: 8px;
            }}
            QComboBox QAbstractItemView {{
                background: {Colors.BG_SURFACE};
                border: 1px solid {Colors.BORDER_LIGHT};
                border-radius: 8px;
                selection-background-color: rgba(6, 182, 212, 38);
                selection-color: {Colors.ACCENT_CYAN};
                padding: 4px;
                outline: none;
            }}
        """)
        container_layout.addWidget(self._type_combo)

        self._input = QLineEdit()
        self._input.setPlaceholderText(SEARCH_TYPES[0]["placeholder"])
        self._input.setFixedHeight(40)
        self._input.setFont(QFont("Segoe UI", 13))
        self._input.setStyleSheet(f"""
            QLineEdit {{
                background: transparent;
                border: none;
                color: {Colors.TEXT_PRIMARY};
                padding: 0 12px;
                font-size: 14px;
            }}
        """)
        self._input.returnPressed.connect(self._on_search)
        self._input.textChanged.connect(self._update_detect_hint)
        container_layout.addWidget(self._input, 1)

        self._search_btn = QPushButton("Search")
        self._search_btn.setFixedHeight(40)
        self._search_btn.setMinimumWidth(88)
        self._search_btn.setMaximumWidth(110)
        self._search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._search_btn.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        self._search_btn.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {Colors.ACCENT_CYAN_DARK}, stop:1 {Colors.ACCENT_PURPLE_DARK});
                color: white;
                border: none;
                border-radius: 8px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {Colors.ACCENT_CYAN}, stop:1 {Colors.ACCENT_PURPLE});
            }}
        """)
        self._search_btn.clicked.connect(self._on_search)
        container_layout.addWidget(self._search_btn)

        self._adv_btn = QPushButton("Filters")
        self._adv_btn.setToolTip("Advanced options")
        self._adv_btn.setFixedHeight(40)
        self._adv_btn.setMinimumWidth(68)
        self._adv_btn.setMaximumWidth(88)
        self._adv_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._adv_btn.setStyleSheet(f"""
            QPushButton {{
                background: {Colors.BG_SURFACE};
                color: {Colors.TEXT_PRIMARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton:hover {{ border-color: {Colors.ACCENT_CYAN}; }}
            QPushButton:pressed {{ background: {Colors.BG_ELEVATED}; }}
        """)
        self._adv_btn.clicked.connect(self._toggle_advanced)
        container_layout.addWidget(self._adv_btn)

        main_layout.addWidget(search_container)

        # Live "what did ONIX understand?" hint for Auto-Detect mode
        from PyQt6.QtWidgets import QLabel
        self._detect_hint = QLabel("")
        self._detect_hint.setStyleSheet(
            f"color: {Colors.TEXT_MUTED}; font-size: 11px; padding-left: 8px;")
        self._detect_hint.setVisible(False)
        main_layout.addWidget(self._detect_hint)

        from ui.widgets.advanced_filters import AdvancedFilters
        self._adv_filters = AdvancedFilters()
        main_layout.addWidget(self._adv_filters)

    def _toggle_advanced(self):
        self._adv_filters.setVisible(not self._adv_filters.isVisible())

    def _on_type_changed(self, index):
        if 0 <= index < len(SEARCH_TYPES):
            self._input.setPlaceholderText(SEARCH_TYPES[index]["placeholder"])
        self._update_detect_hint()

    def _resolve_type(self, query: str) -> str:
        """Map Auto-Detect to a concrete search type for the given query."""
        stype = self._type_combo.currentData()
        if stype != "auto":
            return stype
        from core.intelligence.query_classifier import detect_query_type
        return detect_query_type(query)["type"]

    def _update_detect_hint(self):
        if self._type_combo.currentData() != "auto":
            self._detect_hint.setVisible(False)
            return
        query = self._input.text().strip()
        if not query:
            self._detect_hint.setVisible(False)
            return
        from core.intelligence.query_classifier import detect_query_type
        det = detect_query_type(query)
        self._detect_hint.setText(
            f"Detected: {det['type'].upper()}  ({det['reason']})")
        self._detect_hint.setVisible(True)

    def _on_search(self):
        query = self._input.text().strip()
        if query:
            self.search_submitted.emit(self._resolve_type(query), query)

    def get_query(self) -> tuple[str, str]:
        query = self._input.text().strip()
        return (self._resolve_type(query) if query else self._type_combo.currentData(),
                query)

    def get_filters(self) -> dict:
        return self._adv_filters.get_filters()

    def clear(self):
        self._input.clear()

    def set_enabled(self, enabled: bool):
        self._input.setEnabled(enabled)
        self._search_btn.setEnabled(enabled)
        self._type_combo.setEnabled(enabled)
        self._adv_btn.setEnabled(enabled)
