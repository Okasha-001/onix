"""
ONIX — Dataset Viewer Page
Browse, open, and search local datasets directly from the UI.
Shows dataset metadata, record count, and lets you view actual records.
"""
import csv
import json
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableWidget,
    QTableWidgetItem, QPushButton, QComboBox, QLineEdit,
    QScrollArea, QFrame, QHeaderView, QAbstractItemView
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QColor

from ui.styles.colors import Colors


DATASET_DIR = Path("datasets")
MANIFEST_FILE = DATASET_DIR / "sources_manifest.json"


class DatasetViewerPage(QWidget):
    """Browse and inspect local OSINT datasets."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_data = []
        self._current_headers = []
        self._setup_ui()
        self._load_datasets_list()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        # ─── Header ────────────────────────────────
        header = QLabel("Dataset Viewer")
        header.setFont(QFont("Segoe UI", 22, QFont.Weight.Bold))
        header.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent;")
        layout.addWidget(header)

        desc = QLabel("Browse and inspect local OSINT datasets. Select a dataset to view its contents.")
        desc.setFont(QFont("Segoe UI", 12))
        desc.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; background: transparent;")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        # ─── Controls ──────────────────────────────
        controls = QHBoxLayout()
        controls.setSpacing(10)

        self._dataset_combo = QComboBox()
        self._dataset_combo.setFixedHeight(40)
        self._dataset_combo.setMinimumWidth(300)
        self._dataset_combo.setStyleSheet(f"""
            QComboBox {{
                background: {Colors.BG_SURFACE};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px;
                padding: 4px 12px;
                color: {Colors.TEXT_PRIMARY};
                font-size: 13px;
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
                selection-background-color: rgba(6, 182, 212, 38);
                selection-color: {Colors.ACCENT_CYAN};
                padding: 4px;
            }}
        """)
        self._dataset_combo.currentIndexChanged.connect(self._on_dataset_selected)
        controls.addWidget(self._dataset_combo)

        self._load_btn = QPushButton("Load Dataset")
        self._load_btn.setFixedHeight(40)
        self._load_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._load_btn.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        self._load_btn.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {Colors.ACCENT_CYAN_DARK}, stop:1 {Colors.ACCENT_PURPLE_DARK});
                color: white; border: none; border-radius: 8px;
                font-weight: 700; padding: 0 20px;
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {Colors.ACCENT_CYAN}, stop:1 {Colors.ACCENT_PURPLE});
            }}
        """)
        self._load_btn.clicked.connect(self._load_selected_dataset)
        controls.addWidget(self._load_btn)

        self._health_btn = QPushButton("Health Scan")
        self._health_btn.setFixedHeight(40)
        self._health_btn.clicked.connect(self._run_health_scan)
        controls.addWidget(self._health_btn)

        self._index_btn = QPushButton("Index All")
        self._index_btn.setFixedHeight(40)
        self._index_btn.clicked.connect(self._run_index_all)
        controls.addWidget(self._index_btn)

        # Search within dataset
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Filter rows...")
        self._search_input.setFixedHeight(40)
        self._search_input.setFont(QFont("Segoe UI", 12))
        self._search_input.setStyleSheet(f"""
            QLineEdit {{
                background: {Colors.BG_SURFACE};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px; padding: 0 12px;
                color: {Colors.TEXT_PRIMARY};
            }}
            QLineEdit:focus {{ border-color: {Colors.ACCENT_CYAN}; }}
        """)
        self._search_input.textChanged.connect(self._filter_table)
        controls.addWidget(self._search_input, 1)

        controls.addStretch()
        layout.addLayout(controls)

        # ─── Dataset Info Bar ──────────────────────
        self._info_bar = QLabel("")
        self._info_bar.setFont(QFont("Segoe UI", 11))
        self._info_bar.setStyleSheet(f"""
            color: {Colors.TEXT_SECONDARY}; background: {Colors.BG_SURFACE};
            border: 1px solid {Colors.BORDER_DEFAULT}; border-radius: 8px;
            padding: 8px 16px;
        """)
        self._info_bar.hide()
        layout.addWidget(self._info_bar)

        # ─── Data Table ────────────────────────────
        self._table = QTableWidget()
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self._table.verticalHeader().setDefaultSectionSize(32)
        self._table.setStyleSheet(f"""
            QTableWidget {{
                background: {Colors.BG_SECONDARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px;
                gridline-color: {Colors.BORDER_DEFAULT};
                color: {Colors.TEXT_PRIMARY};
                font-size: 12px;
            }}
            QTableWidget::item {{
                padding: 4px 8px;
                border-bottom: 1px solid {Colors.BORDER_DEFAULT};
            }}
            QTableWidget::item:selected {{
                background: rgba(6, 182, 212, 38);
                color: {Colors.ACCENT_CYAN};
            }}
            QHeaderView::section {{
                background: {Colors.BG_ELEVATED};
                color: {Colors.TEXT_PRIMARY};
                font-weight: 700;
                font-size: 12px;
                padding: 6px 8px;
                border: none;
                border-bottom: 2px solid {Colors.ACCENT_CYAN};
            }}
            QTableWidget QTableCornerButton::section {{
                background: {Colors.BG_ELEVATED};
                border: none;
            }}
        """)
        layout.addWidget(self._table, 1)

        # ─── Empty State ───────────────────────────
        self._empty_label = QLabel("Select a dataset above and click 'Load Dataset' to view its contents.")
        self._empty_label.setFont(QFont("Segoe UI", 14))
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setStyleSheet(f"color: {Colors.TEXT_MUTED}; background: transparent; padding: 60px;")
        layout.addWidget(self._empty_label)

    def _load_datasets_list(self):
        """Populate the combo box with available datasets."""
        self._dataset_combo.clear()
        manifest = self._load_manifest()

        if not DATASET_DIR.exists():
            return

        for p in sorted(DATASET_DIR.iterdir()):
            if p.is_file() and p.suffix.lower() in {".csv", ".json", ".jsonl"}:
                if p.name == "sources_manifest.json":
                    continue
                meta = manifest.get(p.name, {})
                display_name = meta.get("name", p.name)
                category = meta.get("category", "unknown")
                authorized = "✅" if (meta.get("authorized") or p.name.startswith("insta_") or p.name.startswith("fb_")) else "⛔"
                size_kb = p.stat().st_size / 1024
                label = f"{authorized} {display_name} ({size_kb:.0f} KB)"
                self._dataset_combo.addItem(label, p.name)

    def _load_manifest(self) -> dict:
        if not MANIFEST_FILE.exists():
            return {}
        try:
            with open(MANIFEST_FILE, encoding="utf-8") as f:
                data = json.load(f)
            return data.get("datasets", data)
        except Exception:
            return {}

    def _on_dataset_selected(self, index):
        self._load_btn.setEnabled(index >= 0 and bool(self._dataset_combo.currentData()))

    def _load_selected_dataset(self):
        """Load and display the selected dataset."""
        filename = self._dataset_combo.currentData()
        if not filename:
            return

        filepath = DATASET_DIR / filename
        if not filepath.exists():
            return

        manifest = self._load_manifest()
        meta = manifest.get(filename, {})

        try:
            if filepath.suffix.lower() == ".csv":
                self._load_csv(filepath)
            elif filepath.suffix.lower() in (".json", ".jsonl"):
                self._load_json(filepath)
            else:
                return

            # Update info bar
            self._info_bar.setText(
                f"{meta.get('name', filename)}  •  "
                f"{len(self._current_data):,} records  •  "
                f"{len(self._current_headers)} columns  •  "
                f"Category: {meta.get('category', 'N/A')}  •  "
                f"Source: {meta.get('provenance', 'N/A')}"
            )
            self._info_bar.show()
            self._empty_label.hide()
            self._populate_table()

        except Exception as e:
            self._info_bar.setText(f"Error loading {filename}: {str(e)[:100]}")
            self._info_bar.show()

    def _load_csv(self, filepath: Path):
        """Load a CSV file."""
        self._current_data = []
        self._current_headers = []
        with open(filepath, encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f)
            self._current_headers = reader.fieldnames or []
            for row in reader:
                self._current_data.append(row)

    def _load_json(self, filepath: Path):
        """Load a JSON file."""
        self._current_data = []
        self._current_headers = []
        with open(filepath, encoding="utf-8", errors="replace") as f:
            data = json.load(f)

        if isinstance(data, list) and data:
            # Array of objects
            if isinstance(data[0], dict):
                all_keys = set()
                for item in data:
                    all_keys.update(item.keys())
                self._current_headers = sorted(all_keys)
                self._current_data = [{k: str(item.get(k, "")) for k in self._current_headers} for item in data]
            else:
                self._current_headers = ["value"]
                self._current_data = [{"value": str(item)} for item in data]
        elif isinstance(data, dict):
            self._current_headers = list(data.keys())
            self._current_data = [data]

    def _populate_table(self):
        """Fill the table with loaded data."""
        self._table.clear()
        if not self._current_headers or not self._current_data:
            return

        # Show max 5000 rows for performance
        display_data = self._current_data[:5000]

        self._table.setColumnCount(len(self._current_headers))
        self._table.setRowCount(len(display_data))
        self._table.setHorizontalHeaderLabels(self._current_headers)

        for row_idx, record in enumerate(display_data):
            for col_idx, header in enumerate(self._current_headers):
                value = str(record.get(header, ""))
                item = QTableWidgetItem(value)
                self._table.setItem(row_idx, col_idx, item)

        # Auto-resize columns
        self._table.resizeColumnsToContents()

    def _filter_table(self, text: str):
        """Filter visible rows based on search text."""
        text = text.strip().lower()
        for row in range(self._table.rowCount()):
            if not text:
                self._table.setRowHidden(row, False)
                continue
            visible = False
            for col in range(self._table.columnCount()):
                item = self._table.item(row, col)
                if item and text in item.text().lower():
                    visible = True
                    break
            self._table.setRowHidden(row, not visible)

    def _run_health_scan(self):
        from core.datasets.dataset_health import DatasetHealth
        report = DatasetHealth().scan()
        lines = [
            f"Manifest entries: {report['total_manifest']}",
            f"Present on disk: {report['present']}",
            f"Missing files: {report['missing']}",
        ]
        if report.get("orphan_files"):
            lines.append(f"Orphan files (not in manifest): {', '.join(report['orphan_files'][:8])}")
        for row in report.get("datasets", [])[:15]:
            status = "OK" if row["exists"] else "MISSING"
            lines.append(
                f"[{status}] {row['filename']} — ~{row['row_estimate']} rows — {row.get('name', '')}"
            )
        self._info_bar.setText(" | ".join(lines[:3]))
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.information(self, "Dataset Health", "\n".join(lines))

    def _run_index_all(self):
        from core.datasets.dataset_indexer import DatasetIndexer
        stats = DatasetIndexer().index_all()
        total = sum(stats.values())
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.information(
            self,
            "Dataset Index",
            f"Indexed {len(stats)} datasets, {total} total rows.\n" + "\n".join(
                f"{k}: {v}" for k, v in list(stats.items())[:12]
            ),
        )
        self._info_bar.setText(f"SQLite index updated — {total} rows indexed")
