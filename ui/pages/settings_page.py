"""ONIX — Settings Page: Configuration, API management, security."""
import json
from pathlib import Path
from cryptography.fernet import Fernet
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QCheckBox, QComboBox, QScrollArea, QSpinBox,
    QMessageBox, QFrame, QDialog, QFormLayout, QDialogButtonBox,
    QListWidget, QListWidgetItem, QTabWidget,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from ui.styles.colors import Colors
from core.config.settings import SETTINGS_FILE

# Encryption key for stored API keys
_API_KEYS_FILE = Path("data/api_keys.enc")
_KEY_FILE = Path("data/.enc_key")


def _get_fernet() -> Fernet:
    """Get or create an encryption key for API keys storage."""
    try:
        if _KEY_FILE.exists():
            return Fernet(_KEY_FILE.read_bytes())
        key = Fernet.generate_key()
        _KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        _KEY_FILE.write_bytes(key)
        try:
            from core.security.hardening import restrict_file_permissions
            restrict_file_permissions(_KEY_FILE)
        except Exception:
            pass
        return Fernet(key)
    except Exception:
        return Fernet(Fernet.generate_key())


def _load_api_keys() -> list[dict]:
    try:
        if _API_KEYS_FILE.exists():
            f = _get_fernet()
            data = f.decrypt(_API_KEYS_FILE.read_bytes())
            return json.loads(data.decode())
    except Exception:
        pass
    return []


def _save_api_keys(keys: list[dict]):
    try:
        _API_KEYS_FILE.parent.mkdir(parents=True, exist_ok=True)
        f = _get_fernet()
        data = json.dumps(keys, ensure_ascii=False).encode()
        _API_KEYS_FILE.write_bytes(f.encrypt(data))
    except Exception:
        pass


class _ApiKeyDialog(QDialog):
    """Dialog to add or edit an API key entry."""

    def __init__(self, existing: dict = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add API Key" if not existing else "Edit API Key")
        self.setMinimumWidth(420)
        self.setStyleSheet(f"background:{Colors.BG_PRIMARY}; color:{Colors.TEXT_PRIMARY};")
        self._existing = existing or {}
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self._name_input = QLineEdit(self._existing.get("name", ""))
        self._name_input.setPlaceholderText("e.g. VirusTotal, Shodan, My Custom API")
        self._name_input.setStyleSheet(self._input_style())
        form.addRow("API Name:", self._name_input)

        self._key_input = QLineEdit(self._existing.get("key", ""))
        self._key_input.setPlaceholderText("Paste your API key here")
        self._key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._key_input.setStyleSheet(self._input_style())

        show_btn = QPushButton("")
        show_btn.setFixedSize(28, 28)
        show_btn.setCheckable(True)
        show_btn.setStyleSheet(f"background:transparent; color:{Colors.TEXT_MUTED}; border:none;")
        show_btn.toggled.connect(lambda v: self._key_input.setEchoMode(
            QLineEdit.EchoMode.Normal if v else QLineEdit.EchoMode.Password
        ))
        key_row = QHBoxLayout()
        key_row.addWidget(self._key_input)
        key_row.addWidget(show_btn)
        key_widget = QWidget()
        key_widget.setLayout(key_row)
        form.addRow("API Key:", key_widget)

        self._type_combo = QComboBox()
        self._type_combo.addItems([
            "Search Source", "AI / LLM Model", "Breach Database",
            "Threat Intelligence", "Geo / IP", "Social Media", "Custom",
        ])
        self._type_combo.setStyleSheet(self._input_style())
        if self._existing.get("type"):
            idx = self._type_combo.findText(self._existing["type"])
            if idx >= 0:
                self._type_combo.setCurrentIndex(idx)
        form.addRow("Type:", self._type_combo)

        self._notes_input = QLineEdit(self._existing.get("notes", ""))
        self._notes_input.setPlaceholderText("Optional description")
        self._notes_input.setStyleSheet(self._input_style())
        form.addRow("Notes:", self._notes_input)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Save")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setStyleSheet(f"background:{Colors.ACCENT}; color:white; border:none; border-radius:6px; padding:6px 16px;")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_data(self) -> dict:
        return {
            "name": self._name_input.text().strip(),
            "key": self._key_input.text().strip(),
            "type": self._type_combo.currentText(),
            "notes": self._notes_input.text().strip(),
        }

    def _input_style(self) -> str:
        return f"""
            QLineEdit, QComboBox {{
                background:{Colors.BG_SURFACE};
                border:1px solid {Colors.BORDER_DEFAULT};
                border-radius:6px;
                color:{Colors.TEXT_PRIMARY};
                padding:6px 10px;
                font-size:12px;
            }}
        """


class _ApiManagerWidget(QWidget):
    """API key manager with add/edit/delete and encrypted storage."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._api_keys: list[dict] = _load_api_keys()
        self._setup_ui()
        self._refresh_list()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        header = QHBoxLayout()
        desc = QLabel("Stored API keys are encrypted on disk. Auto-detected type on add.")
        desc.setFont(QFont("Segoe UI", 11))
        desc.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent;")
        header.addWidget(desc)
        header.addStretch()
        add_btn = QPushButton("+ Add API Key")
        add_btn.setFixedHeight(30)
        add_btn.setFont(QFont("Segoe UI", 11))
        add_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.ACCENT};
                color:white;
                border:none;
                border-radius:6px;
                padding:0 14px;
            }}
            QPushButton:hover {{ background:{Colors.SUCCESS_TEXT}; }}
        """)
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.clicked.connect(self._add_key)
        header.addWidget(add_btn)
        layout.addLayout(header)

        self._list = QListWidget()
        self._list.setStyleSheet(f"""
            QListWidget {{
                background:{Colors.BG_SECONDARY};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:6px;
                color:{Colors.TEXT_PRIMARY};
                font-size:12px;
            }}
            QListWidget::item {{
                padding:8px 12px;
                border-bottom:1px solid {Colors.BORDER_SUBTLE};
            }}
            QListWidget::item:selected {{ background:{Colors.ACCENT_SUBTLE}; }}
        """)
        layout.addWidget(self._list)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        edit_btn = QPushButton("Edit")
        edit_btn.setFixedHeight(28)
        edit_btn.setStyleSheet(f"background:{Colors.BG_ELEVATED}; color:{Colors.TEXT_SECONDARY}; border:1px solid {Colors.BORDER_DEFAULT}; border-radius:5px; padding:0 12px; font-size:11px;")
        edit_btn.clicked.connect(self._edit_key)
        btn_row.addWidget(edit_btn)
        del_btn = QPushButton("Delete")
        del_btn.setFixedHeight(28)
        del_btn.setStyleSheet(f"background:{Colors.DANGER_BG}; color:{Colors.DANGER_TEXT}; border:1px solid {Colors.DANGER}; border-radius:5px; padding:0 12px; font-size:11px;")
        del_btn.clicked.connect(self._delete_key)
        btn_row.addWidget(del_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

    def _refresh_list(self):
        self._list.clear()
        for entry in self._api_keys:
            masked = (entry.get("key", "")[:6] + "..." + entry.get("key", "")[-4:]) if len(entry.get("key", "")) > 10 else "***"
            text = f"  {entry.get('name', '?')}   [{entry.get('type', '?')}]   {masked}"
            if entry.get("notes"):
                text += f"   — {entry['notes']}"
            item = QListWidgetItem(text)
            self._list.addItem(item)

    def _add_key(self):
        dlg = _ApiKeyDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            data = dlg.get_data()
            if data["name"] and data["key"]:
                self._api_keys.append(data)
                _save_api_keys(self._api_keys)
                self._refresh_list()

    def _edit_key(self):
        row = self._list.currentRow()
        if row < 0 or row >= len(self._api_keys):
            return
        dlg = _ApiKeyDialog(existing=self._api_keys[row], parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            data = dlg.get_data()
            if data["name"] and data["key"]:
                self._api_keys[row] = data
                _save_api_keys(self._api_keys)
                self._refresh_list()

    def _delete_key(self):
        row = self._list.currentRow()
        if row < 0 or row >= len(self._api_keys):
            return
        name = self._api_keys[row].get("name", "this key")
        reply = QMessageBox.question(self, "Delete API Key", f"Delete '{name}'?",
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            self._api_keys.pop(row)
            _save_api_keys(self._api_keys)
            self._refresh_list()

    def get_api_key(self, name: str) -> str | None:
        for entry in self._api_keys:
            if entry.get("name", "").lower() == name.lower():
                return entry.get("key", "")
        return None


class SettingsPage(QWidget):
    settings_changed = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._widgets = {}
        self._setup_ui()
        self._load_settings()

    def _setup_ui(self):
        tabs = QTabWidget()
        tabs.setStyleSheet(f"""
            QTabWidget::pane {{
                border: none;
                background: transparent;
            }}
            QTabBar::tab {{
                background: {Colors.BG_SECONDARY};
                color: {Colors.TEXT_MUTED};
                border: 1px solid {Colors.BORDER_SUBTLE};
                border-bottom: none;
                border-radius: 6px 6px 0 0;
                padding: 8px 20px;
                font-size: 12px;
                font-family: Segoe UI;
                margin-right: 2px;
            }}
            QTabBar::tab:selected {{
                background: {Colors.BG_ELEVATED};
                color: {Colors.TEXT_PRIMARY};
                border-color: {Colors.BORDER_DEFAULT};
            }}
            QTabBar::tab:hover:!selected {{
                background: {Colors.BG_ELEVATED};
                color: {Colors.TEXT_SECONDARY};
            }}
        """)

        # ── Tab 1: General Settings ─────────────────────────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{border:none;background:transparent;}")

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(20)

        title = QLabel("Settings")
        title.setFont(QFont("Segoe UI", 22, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        layout.addWidget(title)

        # General
        self._widgets["theme"] = self._combo(["Dark (Default)", "Light", "System"])
        self._widgets["language"] = self._combo(["English", "Arabic"])
        self._widgets["session_timeout"] = self._spinbox(5, 120, 30)
        layout.addWidget(self._section("General", [
            self._setting_row("Application Theme", self._widgets["theme"]),
            self._setting_row("Language", self._widgets["language"]),
            self._setting_row("Session Timeout (min)", self._widgets["session_timeout"]),
        ]))

        # Search
        self._widgets["max_concurrent"] = self._spinbox(5, 100, 20)
        self._widgets["request_timeout"] = self._spinbox(3, 60, 10)
        self._widgets["respect_robots"] = self._checkbox(True)
        self._widgets["rate_limit_delay"] = self._spinbox(0, 500, 50)
        layout.addWidget(self._section("Search Engine", [
            self._setting_row("Max Concurrent Requests", self._widgets["max_concurrent"]),
            self._setting_row("Request Timeout (sec)", self._widgets["request_timeout"]),
            self._setting_row("Rate Limit Delay (ms)", self._widgets["rate_limit_delay"]),
            self._setting_row("Respect robots.txt", self._widgets["respect_robots"]),
        ]))

        # AI
        self._widgets["nlp_engine"] = self._combo(["spaCy (Offline)", "OpenAI API", "Ollama"])
        self._widgets["openai_key"] = self._lineedit("sk-...", password=True)
        self._widgets["github_key"] = self._lineedit("GitHub token (optional)", password=True)
        self._widgets["hibp_key"] = self._lineedit("HaveIBeenPwned API key", password=True)
        self._widgets["virustotal_key"] = self._lineedit("VirusTotal API key", password=True)
        self._widgets["abuseipdb_key"] = self._lineedit("AbuseIPDB API key", password=True)
        self._widgets["etherscan_key"] = self._lineedit("Etherscan API key", password=True)
        self._widgets["newsapi_key"] = self._lineedit("NewsAPI API key", password=True)
        self._widgets["intelx_key"] = self._lineedit("IntelX API key", password=True)
        self._widgets["shodan_key"] = self._lineedit("Shodan API key", password=True)
        self._widgets["numverify_key"] = self._lineedit("NumVerify API key", password=True)
        self._widgets["auto_analyze"] = self._checkbox(False)
        self._widgets["extract_entities"] = self._checkbox(True)
        self._widgets["extract_keywords"] = self._checkbox(True)
        self._widgets["classify_content"] = self._checkbox(True)
        layout.addWidget(self._section("AI & Analysis", [
            self._setting_row("NLP Engine", self._widgets["nlp_engine"]),
            self._setting_row("OpenAI API Key", self._widgets["openai_key"]),
            self._setting_row("GitHub Token", self._widgets["github_key"]),
            self._setting_row("HIBP API Key", self._widgets["hibp_key"]),
            self._setting_row("VirusTotal API Key", self._widgets["virustotal_key"]),
            self._setting_row("AbuseIPDB API Key", self._widgets["abuseipdb_key"]),
            self._setting_row("Etherscan API Key", self._widgets["etherscan_key"]),
            self._setting_row("NewsAPI Key", self._widgets["newsapi_key"]),
            self._setting_row("IntelX Key", self._widgets["intelx_key"]),
            self._setting_row("Shodan Key", self._widgets["shodan_key"]),
            self._setting_row("NumVerify Key", self._widgets["numverify_key"]),
            self._setting_row("Auto-analyze results", self._widgets["auto_analyze"]),
            self._setting_row("Extract Entities (NER)", self._widgets["extract_entities"]),
            self._setting_row("Extract Keywords", self._widgets["extract_keywords"]),
            self._setting_row("Classify Content", self._widgets["classify_content"]),
        ]))

        # Graph & Map
        self._widgets["graph_physics"] = self._checkbox(True)
        self._widgets["graph_gravity"] = self._spinbox(-20000, -1000, -8000)
        self._widgets["map_tile"] = self._combo(["CartoDB Dark", "OpenStreetMap", "Stamen Toner"])
        self._widgets["map_cluster"] = self._checkbox(True)
        layout.addWidget(self._section("Graph & Map", [
            self._setting_row("Graph Physics Enabled", self._widgets["graph_physics"]),
            self._setting_row("Graph Gravity", self._widgets["graph_gravity"]),
            self._setting_row("Map Tile Style", self._widgets["map_tile"]),
            self._setting_row("Cluster Map Markers", self._widgets["map_cluster"]),
        ]))

        # Reports
        self._widgets["default_format"] = self._combo(["PDF", "HTML", "JSON", "TXT"])
        self._widgets["include_graph"] = self._checkbox(True)
        self._widgets["include_map"] = self._checkbox(True)
        self._widgets["max_results_in_report"] = self._spinbox(10, 500, 100)
        layout.addWidget(self._section("Reports", [
            self._setting_row("Default Export Format", self._widgets["default_format"]),
            self._setting_row("Include Graph in Report", self._widgets["include_graph"]),
            self._setting_row("Include Map in Report", self._widgets["include_map"]),
            self._setting_row("Max Results in Report", self._widgets["max_results_in_report"]),
        ]))

        # OPSEC & Proxies
        self._widgets["use_tor"] = self._checkbox(False)
        self._widgets["rotate_ua"] = self._checkbox(True)
        self._widgets["proxy_list"] = self._lineedit("socks5://127.0.0.1:9050,http://proxy:8080")
        layout.addWidget(self._section("OPSEC & Network Routing", [
            self._setting_row("Route Traffic via Tor", self._widgets["use_tor"]),
            self._setting_row("Rotate User-Agents", self._widgets["rotate_ua"]),
            self._setting_row("Proxy List (comma separated)", self._widgets["proxy_list"]),
        ]))

        # Security
        self._widgets["require_password"] = self._checkbox(False)
        self._widgets["encrypt_db"] = self._checkbox(False)
        self._widgets["audit_logging"] = self._checkbox(True)
        self._widgets["auto_clear_history"] = self._checkbox(False)
        self._widgets["clear_days"] = self._spinbox(1, 365, 30)
        layout.addWidget(self._section("Local Security & Privacy", [
            self._setting_row("Require Password on Launch", self._widgets["require_password"]),
            self._setting_row("Encrypt Database", self._widgets["encrypt_db"]),
            self._setting_row("Audit Logging", self._widgets["audit_logging"]),
            self._setting_row("Auto-clear History", self._widgets["auto_clear_history"]),
            self._setting_row("Clear History After (days)", self._widgets["clear_days"]),
        ]))

        # Buttons row
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        save_btn = QPushButton("Save Settings")
        save_btn.setText("Save Settings")
        save_btn.setFixedHeight(44)
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        save_btn.clicked.connect(self._save_settings)
        btn_row.addWidget(save_btn)

        reset_btn = QPushButton("Reset to Defaults")
        reset_btn.setText("Reset to Defaults")
        reset_btn.setFixedHeight(44)
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        reset_btn.setObjectName("secondary")
        reset_btn.setStyleSheet(f"""
            QPushButton {{
                background: {Colors.BG_SURFACE};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px;
                color: {Colors.TEXT_PRIMARY};
                padding: 0 20px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                border-color: {Colors.WARNING};
                color: {Colors.WARNING};
            }}
        """)
        reset_btn.clicked.connect(self._reset_defaults)
        btn_row.addWidget(reset_btn)

        btn_row.addStretch()
        layout.addLayout(btn_row)

        # Status
        self._status_label = QLabel("")
        self._status_label.setFont(QFont("Segoe UI", 11))
        self._status_label.setStyleSheet(f"color: {Colors.SUCCESS}; background: transparent;")
        layout.addWidget(self._status_label)

        layout.addStretch()

        scroll.setWidget(content)
        tabs.addTab(scroll, "General Settings")

        # ── Tab 2: API Keys ─────────────────────────────────────────────────
        api_tab = QWidget()
        api_tab.setStyleSheet("background:transparent;")
        api_layout = QVBoxLayout(api_tab)
        api_layout.setContentsMargins(28, 24, 28, 24)
        api_layout.setSpacing(16)

        api_title = QLabel("API Keys")
        api_title.setFont(QFont("Segoe UI", 22, QFont.Weight.Bold))
        api_title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        api_layout.addWidget(api_title)

        api_section = QFrame()
        api_section.setObjectName("ApiSection")
        api_section.setStyleSheet(f"#ApiSection{{background:{Colors.BG_SECONDARY};border:1px solid {Colors.BORDER_DEFAULT};border-radius:10px;}}")
        api_sec_layout = QVBoxLayout(api_section)
        api_sec_layout.setContentsMargins(20, 16, 20, 16)
        api_sec_layout.setSpacing(12)

        sec_title = QLabel("Stored API Keys")
        sec_title.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        sec_title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;border:none;")
        api_sec_layout.addWidget(sec_title)

        self._api_manager = _ApiManagerWidget()
        api_sec_layout.addWidget(self._api_manager)
        api_layout.addWidget(api_section)
        api_layout.addStretch()
        tabs.addTab(api_tab, "API Keys")

        # ── Tab 3: Platform Toggles ─────────────────────────────────────────
        plat_tab = QWidget()
        plat_tab.setStyleSheet("background:transparent;")
        plat_layout = QVBoxLayout(plat_tab)
        plat_layout.setContentsMargins(28, 24, 28, 24)
        plat_layout.setSpacing(16)

        plat_title = QLabel("Social Media Platforms")
        plat_title.setFont(QFont("Segoe UI", 22, QFont.Weight.Bold))
        plat_title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        plat_layout.addWidget(plat_title)

        plat_desc = QLabel("Enable or disable platforms to include in searches. Disabled platforms are skipped entirely.")
        plat_desc.setFont(QFont("Segoe UI", 12))
        plat_desc.setWordWrap(True)
        plat_desc.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
        plat_layout.addWidget(plat_desc)

        self._platform_toggles: dict[str, QCheckBox] = {}
        PLATFORM_GROUPS = [
            ("Social Networks", [
                ("facebook", "Facebook", True),
                ("instagram", "Instagram", True),
                ("twitter", "Twitter / X", True),
                ("tiktok", "TikTok", True),
                ("linkedin", "LinkedIn", True),
                ("snapchat", "Snapchat", True),
                ("pinterest", "Pinterest", False),
                ("reddit", "Reddit", True),
            ]),
            ("Messaging & Communities", [
                ("telegram", "Telegram", True),
                ("whatsapp", "WhatsApp (Public)", True),
                ("discord", "Discord", False),
                ("signal", "Signal", False),
            ]),
            ("Video & Media", [
                ("youtube", "YouTube", True),
                ("twitch", "Twitch", False),
                ("vimeo", "Vimeo", False),
            ]),
            ("Professional & Technical", [
                ("github", "GitHub", True),
                ("stackoverflow", "Stack Overflow", False),
                ("medium", "Medium", False),
            ]),
            ("Other Sources", [
                ("pastebin", "Pastebin", True),
                ("darkweb_forums", "Dark Web Forums", False),
                ("onlyfans", "OnlyFans", False),
            ]),
        ]

        for group_name, platforms in PLATFORM_GROUPS:
            group_frame = QFrame()
            group_frame.setObjectName("PlatGroup")
            group_frame.setStyleSheet(f"#PlatGroup{{background:{Colors.BG_SECONDARY};border:1px solid {Colors.BORDER_DEFAULT};border-radius:10px;}}")
            glay = QVBoxLayout(group_frame)
            glay.setContentsMargins(20, 14, 20, 14)
            glay.setSpacing(8)

            g_title = QLabel(group_name)
            g_title.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
            g_title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;border:none;")
            glay.addWidget(g_title)

            grid_widget = QWidget()
            grid_widget.setStyleSheet("background:transparent;")
            grid = QHBoxLayout(grid_widget)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setSpacing(0)

            col_layouts = [QVBoxLayout() for _ in range(2)]
            for col in col_layouts:
                col.setSpacing(6)
            for i, (key, label, default) in enumerate(platforms):
                cb = QCheckBox(label)
                cb.setChecked(default)
                cb.setFont(QFont("Segoe UI", 12))
                cb.setStyleSheet(f"""
                    QCheckBox {{
                        color: {Colors.TEXT_SECONDARY};
                        background: transparent;
                        spacing: 8px;
                    }}
                    QCheckBox::indicator {{
                        width: 16px; height: 16px;
                        border: 1px solid {Colors.BORDER_DEFAULT};
                        border-radius: 3px;
                        background: {Colors.BG_SURFACE};
                    }}
                    QCheckBox::indicator:checked {{
                        background: {Colors.ACCENT};
                        border-color: {Colors.ACCENT};
                    }}
                """)
                self._platform_toggles[key] = cb
                self._widgets[f"platform_{key}"] = cb
                col_layouts[i % 2].addWidget(cb)

            for col in col_layouts:
                col.addStretch()
                w = QWidget()
                w.setStyleSheet("background:transparent;")
                w.setLayout(col)
                grid.addWidget(w)
            glay.addWidget(grid_widget)
            plat_layout.addWidget(group_frame)

        plat_layout.addStretch()
        tabs.addTab(plat_tab, "Platforms")

        main = QVBoxLayout(self)
        main.setContentsMargins(0, 0, 0, 0)
        main.addWidget(tabs, 1)

    def _section(self, title, rows):
        w = QWidget()
        w.setObjectName("SettingsSection")
        w.setStyleSheet(f"#SettingsSection{{background:{Colors.BG_SECONDARY};border:1px solid {Colors.BORDER_DEFAULT};border-radius:10px;}}")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)
        t = QLabel(title)
        t.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        t.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;border:none;")
        lay.addWidget(t)
        for r in rows:
            lay.addLayout(r)
        return w

    def _setting_row(self, label, widget):
        row = QHBoxLayout()
        l = QLabel(label)
        l.setFont(QFont("Segoe UI", 12))
        l.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};background:transparent;border:none;")
        l.setMinimumWidth(240)
        row.addWidget(l)
        row.addWidget(widget)
        row.addStretch()
        return row

    def _combo(self, items):
        c = QComboBox()
        c.addItems(items)
        c.setFixedWidth(200)
        return c

    def _spinbox(self, min_v, max_v, default):
        s = QSpinBox()
        s.setRange(min_v, max_v)
        s.setValue(default)
        s.setFixedWidth(120)
        return s

    def _checkbox(self, checked):
        c = QCheckBox()
        c.setChecked(checked)
        return c

    def _lineedit(self, placeholder, password=False):
        e = QLineEdit()
        e.setPlaceholderText(placeholder)
        e.setFixedWidth(300)
        if password:
            e.setEchoMode(QLineEdit.EchoMode.Password)
        return e

    def _get_settings_dict(self) -> dict:
        """Collect all current settings values into a dict."""
        settings = {}
        for key, widget in self._widgets.items():
            if isinstance(widget, QComboBox):
                settings[key] = widget.currentText()
            elif isinstance(widget, QSpinBox):
                settings[key] = widget.value()
            elif isinstance(widget, QCheckBox):
                settings[key] = widget.isChecked()
            elif isinstance(widget, QLineEdit):
                settings[key] = widget.text()
        return settings

    def _apply_settings_dict(self, settings: dict):
        """Apply settings values from a dict to the UI."""
        for key, value in settings.items():
            widget = self._widgets.get(key)
            if widget is None:
                continue
            if isinstance(widget, QComboBox):
                idx = widget.findText(str(value))
                if idx >= 0:
                    widget.setCurrentIndex(idx)
            elif isinstance(widget, QSpinBox):
                widget.setValue(int(value))
            elif isinstance(widget, QCheckBox):
                widget.setChecked(bool(value))
            elif isinstance(widget, QLineEdit):
                widget.setText(str(value))

    def _save_settings(self):
        """Save all settings to JSON file."""
        try:
            settings = self._get_settings_dict()
            SETTINGS_FILE.write_text(json.dumps(settings, indent=2), encoding="utf-8")
            
            try:
                from core.config.api_keys import api_key_manager
                api_key_manager.save("openai", settings.get("openai_key", ""))
                api_key_manager.save("github", settings.get("github_key", ""))
                api_key_manager.save("haveibeenpwned", settings.get("hibp_key", ""))
                api_key_manager.save("virustotal", settings.get("virustotal_key", ""))
                api_key_manager.save("abuseipdb", settings.get("abuseipdb_key", ""))
                api_key_manager.save("etherscan", settings.get("etherscan_key", ""))
                api_key_manager.save("newsapi", settings.get("newsapi_key", ""))
                api_key_manager.save("intelx", settings.get("intelx_key", ""))
                api_key_manager.save("shodan", settings.get("shodan_key", ""))
                api_key_manager.save("numverify", settings.get("numverify_key", ""))
            except Exception as e:
                print(f"Error saving to api_key_manager: {e}")
                
            self._status_label.setText("Settings saved successfully!")
            self._status_label.setStyleSheet(f"color: {Colors.SUCCESS}; background: transparent;")
            self.settings_changed.emit(settings)
        except Exception as e:
            self._status_label.setText(f"Error saving settings: {e}")
            self._status_label.setStyleSheet(f"color: {Colors.ERROR}; background: transparent;")

    def _load_settings(self):
        """Load settings from JSON file."""
        try:
            if SETTINGS_FILE.exists():
                data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                self._apply_settings_dict(data)
        except Exception as e:
            print(f"Settings load warning: {e}")

    def _reset_defaults(self):
        """Reset all settings to defaults."""
        defaults = {
            "theme": "Dark (Default)", "language": "English", "session_timeout": 30,
            "max_concurrent": 20, "request_timeout": 10, "respect_robots": True,
            "rate_limit_delay": 50,
            "nlp_engine": "spaCy (Offline)", "openai_key": "", "github_key": "",
            "hibp_key": "", "virustotal_key": "", "abuseipdb_key": "", "etherscan_key": "",
            "newsapi_key": "", "intelx_key": "", "shodan_key": "", "numverify_key": "",
            "auto_analyze": False,
            "extract_entities": True, "extract_keywords": True, "classify_content": True,
            "graph_physics": True, "graph_gravity": -8000,
            "map_tile": "CartoDB Dark", "map_cluster": True,
            "default_format": "PDF", "include_graph": True, "include_map": True,
            "max_results_in_report": 100,
            "use_tor": False, "rotate_ua": True, "proxy_list": "",
            "require_password": False, "encrypt_db": False, "audit_logging": True,
            "auto_clear_history": False, "clear_days": 30,
            "platform_facebook": True, "platform_instagram": True, "platform_twitter": True,
            "platform_tiktok": True, "platform_linkedin": True, "platform_snapchat": True,
            "platform_pinterest": False, "platform_reddit": True, "platform_telegram": True,
            "platform_whatsapp": True, "platform_discord": False, "platform_signal": False,
            "platform_youtube": True, "platform_twitch": False, "platform_vimeo": False,
            "platform_github": True, "platform_stackoverflow": False, "platform_medium": False,
            "platform_pastebin": True, "platform_darkweb_forums": False, "platform_onlyfans": False,
        }
        self._apply_settings_dict(defaults)
        self._status_label.setText("Settings reset to defaults (click Save to persist)")
        self._status_label.setStyleSheet(f"color: {Colors.WARNING}; background: transparent;")

    def get_settings(self) -> dict:
        """Get current settings."""
        return self._get_settings_dict()

    def get_api_key(self, name: str) -> str | None:
        """Retrieve an encrypted API key by name from the API manager."""
        return self._api_manager.get_api_key(name)
