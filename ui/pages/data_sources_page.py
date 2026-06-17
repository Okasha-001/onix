"""
Data sources catalog.

Shows public OSINT sources and locally authorized datasets. Stolen or leaked
personal datasets are intentionally not cataloged as usable sources.
"""
from __future__ import annotations

import json
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView, QTabWidget,
    QComboBox, QPushButton,
)
from PyQt6.QtCore import Qt, QThread, QObject, pyqtSignal
from PyQt6.QtGui import QFont, QColor
from ui.styles.colors import Colors


class _CatalogDownloadWorker(QObject):
    """Downloads one open dataset off the UI thread."""
    finished = pyqtSignal(dict)

    def __init__(self, dataset_id: str):
        super().__init__()
        self._id = dataset_id

    def run(self):
        try:
            from core.datasets.open_data_catalog import OpenDataCatalog
            result = OpenDataCatalog().download(self._id)
        except Exception as exc:
            result = {"status": "error", "title": str(exc)}
        self.finished.emit(result)


PUBLIC_SOURCES = {
    "Egypt Public Sources": [
        {"name": "Egypt Government Open Data", "type": "Government open data", "coverage": "Egypt", "access": "Web", "notes": "Public datasets and official portals"},
        {"name": "OpenStreetMap / Overpass", "type": "Geospatial", "coverage": "Global/Egypt", "access": "API", "notes": "Public places, amenities, roads, boundaries"},
        {"name": "OpenSanctions", "type": "Sanctions/PEP", "coverage": "Global", "access": "Web/API", "notes": "Compliance-oriented public records"},
        {"name": "GDELT", "type": "News/Event index", "coverage": "Global", "access": "API", "notes": "Public news metadata and event extraction"},
        {"name": "Wikipedia / Wikidata", "type": "Knowledge graph", "coverage": "Global", "access": "API", "notes": "Public entities, places, organizations"},
    ],
    "Account And Web Sources": [
        {"name": "GitHub API", "type": "Developer profiles", "coverage": "Global", "access": "API", "notes": "Public accounts and repositories"},
        {"name": "Gravatar", "type": "Public profile", "coverage": "Global", "access": "API", "notes": "Public profile metadata when present"},
        {"name": "DuckDuckGo HTML", "type": "Search", "coverage": "Global", "access": "Web", "notes": "Public web search results"},
        {"name": "Wikipedia API", "type": "Knowledge", "coverage": "Global", "access": "API", "notes": "Public article lookup"},
        {"name": "Archive.org", "type": "Archive", "coverage": "Global", "access": "API", "notes": "Public archived pages and media"},
    ],
    "Email Evidence Sources": [
        {"name": "Authorized Local Datasets", "type": "Exact email match", "coverage": "Case/local", "access": "CSV/JSON/TXT", "notes": "Requires manifest authorization and provenance"},
        {"name": "Gravatar Hash", "type": "Exact email hash", "coverage": "Global", "access": "API/Web", "notes": "MD5 hash lookup for public Gravatar profile"},
        {"name": "GitHub Public Email", "type": "Exact public email", "coverage": "Global", "access": "API/Web", "notes": "Only when users expose email publicly"},
        {"name": "Git Commit Metadata", "type": "Exact public email", "coverage": "Global", "access": "Web/API", "notes": "Public commits can expose author email"},
        {"name": "Search Engine Exact Quote", "type": "Exact public mention", "coverage": "Global", "access": "Web", "notes": "Manual review; not an account proof by itself"},
        {"name": "Internet Archive", "type": "Historical exact mention", "coverage": "Global", "access": "Web/API", "notes": "Archived public pages mentioning the email"},
    ],
    "Username Lead Sources": [
        {"name": "TikTok", "type": "Username only", "coverage": "Global", "access": "Web", "notes": "Cannot infer login email; requires positive profile markers"},
        {"name": "Instagram", "type": "Username only", "coverage": "Global", "access": "Web", "notes": "Cannot infer login email; candidate only"},
        {"name": "X / Twitter", "type": "Username only", "coverage": "Global", "access": "Web", "notes": "Cannot infer login email; candidate only"},
        {"name": "Facebook", "type": "Username/page only", "coverage": "Global", "access": "Web", "notes": "Cannot infer login email; candidate only"},
        {"name": "LinkedIn", "type": "Public profile only", "coverage": "Global", "access": "Web", "notes": "Cannot infer login email; candidate only"},
        {"name": "YouTube", "type": "Handle/channel only", "coverage": "Global", "access": "Web", "notes": "Cannot infer login email; candidate only"},
        {"name": "Telegram", "type": "Public username/channel", "coverage": "Global", "access": "Web", "notes": "Cannot infer private phone/email"},
        {"name": "Reddit", "type": "Username API", "coverage": "Global", "access": "API", "notes": "Confirms username existence only"},
        {"name": "GitLab / Bitbucket / npm / PyPI", "type": "Developer usernames", "coverage": "Global", "access": "API/Web", "notes": "Confirms username existence only"},
        {"name": "Keybase / Linktree / About.me", "type": "Identity/link hubs", "coverage": "Global", "access": "Web/API", "notes": "Useful for self-declared cross-links"},
    ],
    "Security Metadata": [
        {"name": "HaveIBeenPwned", "type": "Breach metadata", "coverage": "Global", "access": "API key", "notes": "Authorized breach exposure metadata"},
        {"name": "EmailRep", "type": "Email reputation", "coverage": "Global", "access": "API", "notes": "Reputation and risk metadata"},
        {"name": "DNS / MX / SPF / DMARC", "type": "Infrastructure", "coverage": "Global", "access": "Local DNS", "notes": "Domain mail and security posture"},
        {"name": "WHOIS / RDAP", "type": "Domain metadata", "coverage": "Global", "access": "Web/API", "notes": "Registration and ownership metadata when public"},
    ],
}


class DataSourcesPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        header = QHBoxLayout()
        title = QLabel("Data Sources Catalog")
        title.setFont(QFont("Segoe UI", 20, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};")
        header.addWidget(title)
        header.addStretch()
        badge = QLabel("Authorized sources only")
        badge.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        badge.setStyleSheet(f"color:{Colors.SUCCESS}; background:rgba(34,197,94,.1); padding:6px 14px; border-radius:6px; border:1px solid rgba(34,197,94,.3);")
        header.addWidget(badge)
        layout.addLayout(header)

        stats_frame = QFrame()
        stats_frame.setStyleSheet(f"QFrame{{background:{Colors.BG_SURFACE}; border:1px solid {Colors.BORDER_DEFAULT}; border-radius:8px; padding:16px;}}")
        stats_layout = QHBoxLayout(stats_frame)
        local = self._load_local_sources()
        live = self._load_live_sources()
        stats = [
            ("Live free sources", str(len(live)), Colors.ACCENT_CYAN),
            ("Breach sources", str(len(self._load_breach_sources())), Colors.ACCENT_PURPLE),
            ("Authorized local", str(len(local)), Colors.SUCCESS),
            ("Open datasets", str(len(self._load_catalog())), Colors.WARNING),
        ]
        for label, value, color in stats:
            w = QLabel(f"<b style='color:{color}; font-size:20px'>{value}</b><br><span style='color:{Colors.TEXT_SECONDARY}'>{label}</span>")
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
            stats_layout.addWidget(w)
        layout.addWidget(stats_frame)

        # Open-data download control — pull a legal open dataset on demand.
        catalog = self._load_catalog()
        if catalog:
            dl_row = QHBoxLayout()
            dl_label = QLabel("Download open dataset:")
            dl_label.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};")
            dl_row.addWidget(dl_label)
            self._download_combo = QComboBox()
            for c in catalog:
                mark = " [downloaded]" if c["downloaded"] == "Yes" else ""
                self._download_combo.addItem(f"{c['name']}{mark}", c["id"])
            dl_row.addWidget(self._download_combo, 1)
            self._download_btn = QPushButton("Download")
            self._download_btn.setStyleSheet(
                f"background:{Colors.ACCENT}; color:{Colors.BG_DARK}; font-weight:bold;"
                "padding:6px 16px; border-radius:6px;")
            self._download_btn.clicked.connect(self._on_download)
            dl_row.addWidget(self._download_btn)
            self._download_status = QLabel("")
            self._download_status.setStyleSheet(f"color:{Colors.TEXT_MUTED};")
            dl_row.addWidget(self._download_status, 1)
            layout.addLayout(dl_row)

        tabs = QTabWidget()
        tabs.setStyleSheet(f"""
            QTabWidget::pane {{ background:{Colors.BG_SURFACE}; border:1px solid {Colors.BORDER_DEFAULT}; border-radius:8px; }}
            QTabBar::tab {{ background:{Colors.BG_DARK}; color:{Colors.TEXT_SECONDARY}; border:1px solid {Colors.BORDER_DEFAULT}; padding:8px 16px; margin-right:2px; }}
            QTabBar::tab:selected {{ background:{Colors.BG_SURFACE}; color:{Colors.ACCENT_CYAN}; border-bottom:2px solid {Colors.ACCENT_CYAN}; }}
        """)
        # Live tabs first — these reflect what is actually wired right now.
        tabs.addTab(self._build_table(live, ["search_type", "source", "access", "cost"]), "Live Free Sources")
        tabs.addTab(self._build_table(self._load_breach_sources(), ["source", "kind", "cost"]), "Breach / Leak Sources")
        tabs.addTab(self._build_table(self._load_catalog(), ["id", "name", "category", "license", "downloaded"]), "Open Data Catalog")
        for category, sources in PUBLIC_SOURCES.items():
            tabs.addTab(self._build_table(sources, ["name", "type", "coverage", "access", "notes"]), category)
        tabs.addTab(self._build_table(local, ["file", "name", "category", "license", "authorized"]), "Local Manifest")
        tabs.addTab(self._build_table(self._load_integrations(), ["name", "categories", "status", "install"]), "OSINT Tools")
        layout.addWidget(tabs, 1)

    def _on_download(self):
        dataset_id = self._download_combo.currentData()
        if not dataset_id:
            return
        self._download_btn.setEnabled(False)
        self._download_status.setText(f"Downloading {dataset_id}…")
        self._dl_thread = QThread()
        self._dl_worker = _CatalogDownloadWorker(dataset_id)
        self._dl_worker.moveToThread(self._dl_thread)
        self._dl_thread.started.connect(self._dl_worker.run)
        self._dl_worker.finished.connect(self._on_download_done)
        self._dl_worker.finished.connect(self._dl_thread.quit)
        self._dl_worker.finished.connect(self._dl_worker.deleteLater)
        self._dl_thread.finished.connect(self._dl_thread.deleteLater)
        self._dl_thread.start()

    def _on_download_done(self, result: dict):
        self._download_btn.setEnabled(True)
        ok = result.get("status") == "found"
        self._download_status.setText(("OK: " if ok else "Error: ") + str(result.get("title", "")))
        if ok:
            idx = self._download_combo.currentIndex()
            txt = self._download_combo.itemText(idx)
            if "[downloaded]" not in txt:
                self._download_combo.setItemText(idx, txt + " [downloaded]")

    def _load_live_sources(self) -> list[dict]:
        """Every free keyless source actually wired into the aggregator now."""
        try:
            from core.collectors.free_source_aggregator import FreeSourceAggregator
            rows = []
            for search_type, sources in FreeSourceAggregator.list_sources().items():
                for s in sources:
                    rows.append({"search_type": search_type, "source": s,
                                 "access": "keyless API/web", "cost": "free"})
            return rows
        except Exception:
            return []

    def _load_breach_sources(self) -> list[dict]:
        """Free/keyless breach & leak detection sources wired into the search."""
        try:
            from core.capabilities import build_capability_map
            names = build_capability_map()["layers"]["collection"]["breach_sources"]
            return [{"source": n, "kind": "breach/leak", "cost": "free"} for n in names]
        except Exception:
            return []

    def _load_catalog(self) -> list[dict]:
        """Legal open datasets the operator can download on demand."""
        try:
            from core.datasets.open_data_catalog import OpenDataCatalog
            return [{"id": c["id"], "name": c["name"], "category": c["category"],
                     "license": c["license"], "downloaded": "Yes" if c["downloaded"] else "No"}
                    for c in OpenDataCatalog().list_sources()]
        except Exception:
            return []

    def _load_integrations(self) -> list[dict]:
        """Live status of the bundled open-source tool integrations."""
        try:
            from core.integrations import status
            rows = []
            for s in status():
                rows.append({
                    "name": s["name"],
                    "categories": ", ".join(s["categories"]),
                    "status": "Active" if s["available"] else "Not installed",
                    "install": "" if s["available"] else f"pip install {s['pip']}",
                })
            return rows
        except Exception:
            return []

    def _load_local_sources(self):
        manifest_path = Path("datasets") / "sources_manifest.json"
        if not manifest_path.exists():
            return []
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            return []
        datasets = data.get("datasets", data) if isinstance(data, dict) else {}
        rows = []
        for filename, meta in datasets.items():
            if not isinstance(meta, dict):
                continue
            rows.append({
                "file": filename,
                "name": meta.get("name", filename),
                "category": meta.get("category", "local_dataset"),
                "license": meta.get("license", "unspecified"),
                "authorized": "Yes" if meta.get("authorized") else "No",
            })
        return rows

    def _build_table(self, rows: list[dict], keys: list[str]) -> QTableWidget:
        table = QTableWidget()
        table.setRowCount(len(rows))
        table.setColumnCount(len(keys))
        table.setHorizontalHeaderLabels([k.replace("_", " ").title() for k in keys])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.verticalHeader().setVisible(False)
        table.setAlternatingRowColors(True)
        table.setStyleSheet(f"""
            QTableWidget {{ background:{Colors.BG_DARK}; color:{Colors.TEXT_PRIMARY}; border:none; gridline-color:{Colors.BORDER_DEFAULT}; }}
            QTableWidget::item {{ padding:8px; border-bottom:1px solid {Colors.BORDER_DEFAULT}; }}
            QTableWidget::item:alternate {{ background:{Colors.BG_SECONDARY}; }}
            QHeaderView::section {{ background:{Colors.BG_ELEVATED}; color:{Colors.TEXT_SECONDARY}; border:none; border-bottom:1px solid {Colors.BORDER_DEFAULT}; padding:8px; font-weight:bold; }}
        """)
        for row_idx, row in enumerate(rows):
            for col_idx, key in enumerate(keys):
                value = str(row.get(key, ""))
                item = QTableWidgetItem(value)
                item.setFont(QFont("Segoe UI", 10))
                if key == "authorized":
                    item.setForeground(QColor(Colors.SUCCESS if value == "Yes" else Colors.WARNING))
                elif key == "status":
                    item.setForeground(QColor(Colors.SUCCESS if value == "Active" else Colors.TEXT_MUTED))
                table.setItem(row_idx, col_idx, item)
        return table
