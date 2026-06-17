"""ONIX — Results Page: Professional card-based results view with advanced filters and analysis."""
import json
from html import escape

from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QComboBox, QPushButton, QSplitter, QTextBrowser, QVBoxLayout, QWidget,
    QScrollArea, QTabWidget, QProgressBar, QSizePolicy, QDialog,
    QDialogButtonBox, QCheckBox, QFormLayout, QGroupBox, QRadioButton,
    QButtonGroup, QMenu,
)
from PyQt6.QtGui import QFont, QColor, QPainter, QPen, QBrush

from ui.styles.colors import Colors
from ui.styles.layout import apply_page_layout, configure_horizontal_splitter
from core.utils.url_validator import safe_open_url


STATUS_ICONS = {
    "found": "✔",
    "candidate": "◈",
    "not_found": "✗",
    "error": "!",
    "unknown": "?",
}

STATUS_COLORS = {
    "found": Colors.SUCCESS_TEXT,
    "candidate": Colors.WARNING_TEXT,
    "not_found": Colors.DANGER_TEXT,
    "error": Colors.DANGER_TEXT,
    "unknown": Colors.TEXT_MUTED,
}

VERIFIED_SET = {"verified", "local_authorized", "platform_verified", "identity_resolution"}

CATEGORY_COLORS = {
    "social": Colors.ACCENT,
    "email": Colors.INFO_TEXT,
    "domain": Colors.WARNING_TEXT,
    "phone": Colors.SUCCESS_TEXT,
    "person": Colors.ACCENT,
    "breach": Colors.DANGER_TEXT,
    "image": "#A855F7",
    "geo": "#22C55E",
    "default": Colors.TEXT_SECONDARY,
}


class _FilterChip(QPushButton):
    def __init__(self, label: str, filter_id: str, color: str, parent=None):
        super().__init__(label, parent)
        self.filter_id = filter_id
        self._color = color
        self._active = False
        self.setCheckable(True)
        self.setFixedHeight(26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh()

    def set_active(self, active: bool):
        self._active = active
        self.setChecked(active)
        self._refresh()

    def _refresh(self):
        if self._active:
            self.setStyleSheet(f"""
                QPushButton {{
                    background:{self._color}22;
                    color:{self._color};
                    border:1px solid {self._color};
                    border-radius:13px;
                    padding:0 10px;
                    font-size:11px;
                    font-weight:600;
                }}
            """)
        else:
            self.setStyleSheet(f"""
                QPushButton {{
                    background:{Colors.BG_SURFACE};
                    color:{Colors.TEXT_SECONDARY};
                    border:1px solid {Colors.BORDER_SUBTLE};
                    border-radius:13px;
                    padding:0 10px;
                    font-size:11px;
                }}
                QPushButton:hover {{
                    background:{Colors.BG_ELEVATED};
                    color:{Colors.TEXT_PRIMARY};
                }}
            """)


class _ResultCard(QFrame):
    """Professional card for a single result."""

    selected = pyqtSignal(int)
    pin_requested = pyqtSignal(int)

    def __init__(self, idx: int, result: dict, parent=None):
        super().__init__(parent)
        self._idx = idx
        self._result = result
        self._selected = False
        self.setObjectName("ResultCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._setup_ui()
        self._update_style()

    def _setup_ui(self):
        status = self._result.get("status", "unknown")
        source = self._result.get("source", "Unknown")
        title = self._result.get("title", source)
        conf = self._result.get("normalized_confidence") or self._result.get("confidence") or 0
        verification = self._result.get("verification", "")
        category = (self._result.get("category") or "default").lower()
        verified = verification in VERIFIED_SET

        icon = STATUS_ICONS.get(status, "?")
        status_color = STATUS_COLORS.get(status, Colors.TEXT_MUTED)
        cat_color = CATEGORY_COLORS.get(category.split("_")[0], CATEGORY_COLORS["default"])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(5)

        # Top row: status + source + category
        top = QHBoxLayout()
        top.setSpacing(6)

        status_lbl = QLabel(icon)
        status_lbl.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        status_lbl.setFixedWidth(14)
        status_lbl.setStyleSheet(f"color:{status_color}; background:transparent;")
        top.addWidget(status_lbl)

        src_lbl = QLabel(source[:16])
        src_lbl.setFont(QFont("Segoe UI", 9))
        src_lbl.setStyleSheet(f"""
            color:{cat_color};
            background:{cat_color}15;
            border:1px solid {cat_color}40;
            border-radius:3px;
            padding:1px 5px;
        """)
        top.addWidget(src_lbl)

        top.addStretch()

        if verified:
            v_lbl = QLabel("")
            v_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            v_lbl.setStyleSheet(f"color:{Colors.SUCCESS_TEXT}; background:transparent;")
            top.addWidget(v_lbl)

        if conf:
            cf_lbl = QLabel(f"{int(float(conf))}%")
            cf_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Medium))
            cf_lbl.setStyleSheet(f"color:{Colors.ACCENT}; background:transparent;")
            top.addWidget(cf_lbl)

        layout.addLayout(top)

        # Title
        title_lbl = QLabel(title[:60])
        title_lbl.setFont(QFont("Segoe UI", 12))
        title_lbl.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
        title_lbl.setWordWrap(False)
        layout.addWidget(title_lbl)

        # Description snippet
        desc = self._result.get("description", "")
        if desc:
            desc_lbl = QLabel(desc[:80])
            desc_lbl.setFont(QFont("Segoe UI", 10))
            desc_lbl.setStyleSheet(f"color:{Colors.TEXT_SECONDARY}; background:transparent;")
            desc_lbl.setWordWrap(False)
            layout.addWidget(desc_lbl)

    def _update_style(self):
        if self._selected:
            self.setStyleSheet(f"""
                QFrame#ResultCard {{
                    background:{Colors.ACCENT_SUBTLE};
                    border:1px solid {Colors.ACCENT_BORDER};
                    border-left:3px solid {Colors.ACCENT};
                    border-radius:6px;
                }}
            """)
        else:
            self.setStyleSheet(f"""
                QFrame#ResultCard {{
                    background:{Colors.BG_SECONDARY};
                    border:1px solid {Colors.BORDER_SUBTLE};
                    border-left:3px solid transparent;
                    border-radius:6px;
                }}
                QFrame#ResultCard:hover {{
                    background:{Colors.BG_SURFACE};
                    border-color:{Colors.BORDER_DEFAULT};
                }}
            """)

    def set_selected(self, sel: bool):
        self._selected = sel
        self._update_style()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self._idx)
        elif event.button() == Qt.MouseButton.RightButton:
            menu = QMenu(self)
            menu.setStyleSheet(f"""
                QMenu {{
                    background:{Colors.BG_ELEVATED};
                    border:1px solid {Colors.BORDER_DEFAULT};
                    border-radius:6px;
                    color:{Colors.TEXT_PRIMARY};
                    padding:4px;
                }}
                QMenu::item {{
                    padding:6px 18px;
                    border-radius:4px;
                }}
                QMenu::item:selected {{
                    background:{Colors.ACCENT_SUBTLE};
                    color:{Colors.ACCENT};
                }}
            """)
            pin_action = menu.addAction("📌 Send to Nota")
            action = menu.exec(event.globalPosition().toPoint())
            if action == pin_action:
                self.pin_requested.emit(self._idx)
        super().mousePressEvent(event)


class _AnalysisDialog(QDialog):
    """Dialog to configure and start analysis."""

    def __init__(self, result_count: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configure Analysis")
        self.setMinimumWidth(460)
        self.setStyleSheet(f"""
            QDialog {{
                background:{Colors.BG_PRIMARY};
                color:{Colors.TEXT_PRIMARY};
            }}
            QLabel {{
                background:transparent;
            }}
            QGroupBox {{
                background:{Colors.BG_SURFACE};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:8px;
                padding:12px;
                margin-top:8px;
                color:{Colors.TEXT_SECONDARY};
                font-size:11px;
            }}
            QGroupBox::title {{
                subcontrol-origin:margin;
                left:10px;
                color:{Colors.ACCENT};
                font-size:12px;
                font-weight:600;
            }}
        """)
        self._report_type = "professional"
        self._report_format = "pdf"
        self._destination = "results"
        self._scope = "all"
        self._setup_ui(result_count)

    def _setup_ui(self, count: int):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        # Header
        hdr = QLabel(f"AI Analysis — {count} results")
        hdr.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        hdr.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};")
        layout.addWidget(hdr)

        sub = QLabel("Configure analysis scope, output destination, and report format.")
        sub.setFont(QFont("Segoe UI", 11))
        sub.setStyleSheet(f"color:{Colors.TEXT_MUTED};")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        # Scope
        scope_group = QGroupBox("Analysis Scope")
        scope_layout = QVBoxLayout(scope_group)
        scope_layout.setSpacing(6)
        self._scope_all = QRadioButton(f"All results ({count})")
        self._scope_all.setChecked(True)
        self._scope_found = QRadioButton("Found & Verified only")
        self._scope_candidates = QRadioButton("Candidates only")
        for rb in (self._scope_all, self._scope_found, self._scope_candidates):
            rb.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
            scope_layout.addWidget(rb)
        layout.addWidget(scope_group)

        # Destination
        dest_group = QGroupBox("Results Destination")
        dest_layout = QVBoxLayout(dest_group)
        dest_layout.setSpacing(6)
        self._dest_profile = QRadioButton("Profile Page (build target profile)")
        self._dest_profile.setChecked(True)
        self._dest_graph = QRadioButton("Relationship Graph")
        self._dest_report = QRadioButton("Generate Report directly")
        self._dest_nota = QRadioButton("Send to Nota (notes)")
        for rb in (self._dest_profile, self._dest_graph, self._dest_report, self._dest_nota):
            rb.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
            dest_layout.addWidget(rb)
        layout.addWidget(dest_group)

        # Report format (visible when dest_report selected)
        fmt_group = QGroupBox("Report Format")
        fmt_layout = QHBoxLayout(fmt_group)
        fmt_layout.setSpacing(8)
        self._fmt_pdf = QRadioButton("PDF")
        self._fmt_word = QRadioButton("Word (.docx)")
        self._fmt_md = QRadioButton("Markdown")
        self._fmt_html = QRadioButton("HTML")
        self._fmt_html.setChecked(True)
        for rb in (self._fmt_pdf, self._fmt_word, self._fmt_md, self._fmt_html):
            rb.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
            fmt_layout.addWidget(rb)

        self._report_style_formal = QCheckBox("Formal (B&W, text-only)")
        self._report_style_formal.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
        fmt_layout.addWidget(self._report_style_formal)
        layout.addWidget(fmt_group)

        # Buttons
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("▶ Run Analysis")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setStyleSheet(f"""
            QPushButton {{
                background:{Colors.ACCENT};
                color:white;
                border:none;
                border-radius:6px;
                padding:6px 18px;
                font-weight:600;
            }}
            QPushButton:hover {{ background:{Colors.SUCCESS_TEXT}; }}
        """)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setStyleSheet(f"""
            QPushButton {{
                background:{Colors.BG_SURFACE};
                color:{Colors.TEXT_SECONDARY};
                border:1px solid {Colors.BORDER_DEFAULT};
                border-radius:6px;
                padding:6px 18px;
            }}
        """)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_config(self) -> dict:
        if self._scope_found.isChecked():
            scope = "found"
        elif self._scope_candidates.isChecked():
            scope = "candidates"
        else:
            scope = "all"

        if self._dest_graph.isChecked():
            destination = "graph"
        elif self._dest_report.isChecked():
            destination = "report"
        elif self._dest_nota.isChecked():
            destination = "nota"
        else:
            destination = "profile"

        if self._fmt_pdf.isChecked():
            fmt = "pdf"
        elif self._fmt_word.isChecked():
            fmt = "docx"
        elif self._fmt_md.isChecked():
            fmt = "markdown"
        else:
            fmt = "html"

        return {
            "scope": scope,
            "destination": destination,
            "format": fmt,
            "formal": self._report_style_formal.isChecked(),
        }


class ResultsPage(QWidget):
    """Professional card-based results view with advanced filters and analysis."""

    analyze_requested = pyqtSignal(list)
    export_requested = pyqtSignal(list, str)
    pin_requested = pyqtSignal(dict)
    analysis_config_ready = pyqtSignal(list, dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_results: list[dict] = []
        self._target = ""
        self._active_filter = "all"
        self._active_category = "all"
        self._search_text = ""
        self._sort_mode = "confidence"
        self._selected_idx: int | None = None
        self._paused = False
        self._card_widgets: list[_ResultCard] = []
        self._setup_ui()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        apply_page_layout(main_layout)

        # ─── Header ─────────────────────────────────────
        header = QHBoxLayout()
        header.setSpacing(8)

        self.title_label = QLabel("Results")
        self.title_label.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        self.title_label.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};")
        header.addWidget(self.title_label)

        self.summary_label = QLabel("No results")
        self.summary_label.setFont(QFont("Segoe UI", 11))
        self.summary_label.setStyleSheet(f"""
            color:{Colors.ACCENT};
            background:{Colors.ACCENT_SUBTLE};
            border:1px solid {Colors.ACCENT_BORDER};
            border-radius:6px;
            padding:3px 10px;
        """)
        header.addWidget(self.summary_label)
        header.addStretch()

        # Pause/Resume toggle
        self._pause_btn = QPushButton("Pause")
        self._pause_btn.setFixedHeight(30)
        self._pause_btn.setFont(QFont("Segoe UI", 11))
        self._pause_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.BG_SURFACE};
                color:{Colors.TEXT_SECONDARY};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:6px;
                padding:0 10px;
            }}
            QPushButton:hover {{ background:{Colors.BG_ELEVATED}; color:{Colors.WARNING_TEXT}; }}
        """)
        self._pause_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pause_btn.setVisible(False)
        self._pause_btn.clicked.connect(self._toggle_pause)
        header.addWidget(self._pause_btn)

        # Analyze button
        self.analyze_btn = QPushButton("Analyze")
        self.analyze_btn.setFixedHeight(30)
        self.analyze_btn.setFont(QFont("Segoe UI", 11))
        self.analyze_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.ACCENT_SUBTLE};
                color:{Colors.ACCENT};
                border:1px solid {Colors.ACCENT_BORDER};
                border-radius:6px;
                padding:0 14px;
            }}
            QPushButton:hover {{ background:{Colors.ACCENT}; color:white; }}
        """)
        self.analyze_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.analyze_btn.clicked.connect(self._open_analysis_dialog)
        header.addWidget(self.analyze_btn)

        # Export combo + button
        self._export_format = QComboBox()
        self._export_format.addItems(["HTML", "PDF", "DOCX", "JSON", "Markdown"])
        self._export_format.setFixedHeight(30)
        self._export_format.setFixedWidth(90)
        self._export_format.setStyleSheet(f"""
            QComboBox {{
                background:{Colors.BG_SURFACE};
                color:{Colors.TEXT_SECONDARY};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:6px;
                padding:0 8px;
                font-size:11px;
            }}
        """)
        header.addWidget(self._export_format)

        self.export_btn = QPushButton("Export")
        self.export_btn.setFixedHeight(30)
        self.export_btn.setFont(QFont("Segoe UI", 11))
        self.export_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.BG_SURFACE};
                color:{Colors.TEXT_SECONDARY};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:6px;
                padding:0 12px;
            }}
            QPushButton:hover {{ background:{Colors.BG_ELEVATED}; color:{Colors.TEXT_PRIMARY}; }}
        """)
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_btn.clicked.connect(self._request_export)
        header.addWidget(self.export_btn)

        main_layout.addLayout(header)
        self._set_actions_enabled(False)

        # ─── Intelligence Summary banner (fed by the fusion layer) ───
        self._intel_banner = QFrame()
        self._intel_banner.setVisible(False)
        self._intel_banner.setStyleSheet(
            f"QFrame{{background:{Colors.ACCENT_SUBTLE};border:1px solid {Colors.ACCENT_BORDER};"
            f"border-radius:8px;}}")
        _ib = QVBoxLayout(self._intel_banner)
        _ib.setContentsMargins(14, 10, 14, 10)
        _ib.setSpacing(4)
        _ith = QLabel("INTELLIGENCE SUMMARY")
        _ith.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        _ith.setStyleSheet(f"color:{Colors.ACCENT};background:transparent;letter-spacing:0.08em;")
        _ib.addWidget(_ith)
        self._intel_headline = QLabel()
        self._intel_headline.setWordWrap(True)
        self._intel_headline.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        self._intel_headline.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        _ib.addWidget(self._intel_headline)
        self._intel_detail = QLabel()
        self._intel_detail.setWordWrap(True)
        self._intel_detail.setFont(QFont("Segoe UI", 11))
        self._intel_detail.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};background:transparent;")
        _ib.addWidget(self._intel_detail)
        main_layout.addWidget(self._intel_banner)

        # ─── Filter chips + search row ───────────────────
        filters_row = QHBoxLayout()
        filters_row.setSpacing(5)

        self._filters = {
            "all": _FilterChip("All", "all", Colors.TEXT_SECONDARY),
            "verified": _FilterChip("✔ Verified", "verified", Colors.SUCCESS_TEXT),
            "found": _FilterChip("Found", "found", Colors.ACCENT),
            "candidate": _FilterChip("Candidates", "candidate", Colors.WARNING_TEXT),
            "not_found": _FilterChip("Not Found", "not_found", Colors.DANGER_TEXT),
        }
        self._filters["all"].set_active(True)
        for chip in self._filters.values():
            chip.clicked.connect(lambda checked, c=chip: self._on_filter_chip(c.filter_id))
            filters_row.addWidget(chip)

        filters_row.addSpacing(8)

        # Category filter
        self._cat_combo = QComboBox()
        self._cat_combo.addItem("All Categories", "all")
        for cat in ("social", "email", "domain", "phone", "person", "breach", "image", "geo"):
            self._cat_combo.addItem(cat.capitalize(), cat)
        self._cat_combo.setFixedHeight(26)
        self._cat_combo.setFixedWidth(120)
        self._cat_combo.setStyleSheet(f"""
            QComboBox {{
                background:{Colors.BG_SURFACE};
                color:{Colors.TEXT_SECONDARY};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:13px;
                padding:0 8px;
                font-size:11px;
            }}
        """)
        self._cat_combo.currentIndexChanged.connect(self._on_category_changed)
        filters_row.addWidget(self._cat_combo)

        filters_row.addStretch()

        # Sort
        self._sort_combo = QComboBox()
        self._sort_combo.addItems(["↓ Confidence", "A→Z Source", "Status"])
        self._sort_combo.setFixedHeight(26)
        self._sort_combo.setFixedWidth(120)
        self._sort_combo.setStyleSheet(f"""
            QComboBox {{
                background:{Colors.BG_SURFACE};
                color:{Colors.TEXT_SECONDARY};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:6px;
                padding:0 8px;
                font-size:11px;
            }}
        """)
        self._sort_combo.currentIndexChanged.connect(self._on_sort_changed)
        filters_row.addWidget(self._sort_combo)

        main_layout.addLayout(filters_row)

        # ─── Search box ───────────────────────────────────
        self._search_box = QLineEdit()
        self._search_box.setPlaceholderText("Search results by title, source, URL, or category...")
        self._search_box.setFixedHeight(30)
        self._search_box.setStyleSheet(f"""
            QLineEdit {{
                background:{Colors.BG_SURFACE};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:6px;
                padding:0 12px 0 30px;
                color:{Colors.TEXT_PRIMARY};
                font-size:12px;
            }}
            QLineEdit:focus {{ border-color:{Colors.BORDER_FOCUS}; }}
        """)
        self._search_box.textChanged.connect(self._on_search_text_changed)
        main_layout.addWidget(self._search_box)

        # ─── Progress bar (for analysis) ────────────────────
        self._analysis_progress = QProgressBar()
        self._analysis_progress.setRange(0, 100)
        self._analysis_progress.setValue(0)
        self._analysis_progress.setFixedHeight(4)
        self._analysis_progress.setVisible(False)
        self._analysis_progress.setStyleSheet(f"""
            QProgressBar {{
                background:{Colors.BG_ELEVATED};
                border:none;
                border-radius:2px;
            }}
            QProgressBar::chunk {{
                background:{Colors.ACCENT};
                border-radius:2px;
            }}
        """)
        main_layout.addWidget(self._analysis_progress)

        # ─── Main splitter: cards list | detail panel ────────
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        configure_horizontal_splitter(self.splitter, left_ratio=0.40)
        self.splitter.setHandleWidth(4)

        # LEFT: scrollable cards list
        left_panel = QWidget()
        left_panel.setStyleSheet(f"background:{Colors.BG_PRIMARY}; border:1px solid {Colors.BORDER_SUBTLE}; border-radius:8px;")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)

        # List header bar
        list_hdr = QWidget()
        list_hdr.setFixedHeight(30)
        list_hdr.setStyleSheet(f"background:{Colors.BG_SECONDARY}; border-bottom:1px solid {Colors.BORDER_SUBTLE}; border-radius:8px 8px 0 0;")
        lh_row = QHBoxLayout(list_hdr)
        lh_row.setContentsMargins(12, 0, 12, 0)
        self._list_count = QLabel("0 results")
        self._list_count.setFont(QFont("Segoe UI", 10))
        self._list_count.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent;")
        lh_row.addWidget(self._list_count)
        lh_row.addStretch()

        # Select all / clear
        self._select_all_btn = QPushButton("Select All")
        self._select_all_btn.setFixedHeight(20)
        self._select_all_btn.setFont(QFont("Segoe UI", 9))
        self._select_all_btn.setStyleSheet(f"background:transparent; color:{Colors.TEXT_MUTED}; border:none; font-size:10px;")
        self._select_all_btn.clicked.connect(self._select_all)
        lh_row.addWidget(self._select_all_btn)

        left_layout.addWidget(list_hdr)

        # Scroll area for cards
        self._cards_scroll = QScrollArea()
        self._cards_scroll.setWidgetResizable(True)
        self._cards_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._cards_scroll.setStyleSheet(f"""
            QScrollArea {{ border:none; background:{Colors.BG_PRIMARY}; }}
            QScrollBar:vertical {{
                background:{Colors.BG_PRIMARY};
                width:4px;
                border-radius:2px;
            }}
            QScrollBar::handle:vertical {{
                background:{Colors.BORDER_DEFAULT};
                border-radius:2px;
                min-height:20px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                background:transparent; height:0;
            }}
        """)

        self._cards_container = QWidget()
        self._cards_container.setStyleSheet("background:transparent;")
        self._cards_layout = QVBoxLayout(self._cards_container)
        self._cards_layout.setContentsMargins(6, 6, 6, 6)
        self._cards_layout.setSpacing(4)
        self._cards_layout.addStretch()

        self._cards_scroll.setWidget(self._cards_container)
        left_layout.addWidget(self._cards_scroll, 1)

        self.splitter.addWidget(left_panel)

        # RIGHT: detail + analysis tabs
        right_panel = QWidget()
        right_panel.setStyleSheet(f"background:{Colors.BG_SURFACE}; border:1px solid {Colors.BORDER_SUBTLE}; border-radius:8px;")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)

        self._tabs = QTabWidget()
        self._tabs.setStyleSheet(f"""
            QTabWidget::pane {{
                border:none;
                background:{Colors.BG_SURFACE};
            }}
            QTabBar::tab {{
                background:{Colors.BG_SECONDARY};
                color:{Colors.TEXT_MUTED};
                border:none;
                padding:8px 18px;
                font-size:12px;
            }}
            QTabBar::tab:selected {{
                background:{Colors.BG_SURFACE};
                color:{Colors.ACCENT};
                border-bottom:2px solid {Colors.ACCENT};
            }}
            QTabBar::tab:hover {{ color:{Colors.TEXT_PRIMARY}; }}
        """)

        # Detail tab
        detail_widget = QWidget()
        detail_widget.setStyleSheet("background:transparent;")
        detail_layout = QVBoxLayout(detail_widget)
        detail_layout.setContentsMargins(16, 14, 16, 14)
        detail_layout.setSpacing(8)

        # Source header
        self.detail_source = QLabel("Select a result to view details.")
        self.detail_source.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        self.detail_source.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
        detail_layout.addWidget(self.detail_source)

        # Status row
        status_row = QHBoxLayout()
        self.detail_status = QLabel("")
        self.detail_status.setFont(QFont("Segoe UI", 11))
        self.detail_status.setStyleSheet("background:transparent;")
        status_row.addWidget(self.detail_status)
        status_row.addStretch()

        # Quick pin button in detail header
        self._detail_pin_btn = QPushButton("Nota")
        self._detail_pin_btn.setFixedHeight(24)
        self._detail_pin_btn.setFont(QFont("Segoe UI", 10))
        self._detail_pin_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.ACCENT_SUBTLE};
                color:{Colors.ACCENT};
                border:1px solid {Colors.ACCENT_BORDER};
                border-radius:5px;
                padding:0 8px;
                font-size:10px;
            }}
            QPushButton:hover {{ background:{Colors.ACCENT}; color:white; }}
        """)
        self._detail_pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._detail_pin_btn.setVisible(False)
        self._detail_pin_btn.clicked.connect(self._emit_pin_for_selection)
        status_row.addWidget(self._detail_pin_btn)

        detail_layout.addLayout(status_row)

        # Confidence bar
        self._conf_bar = QProgressBar()
        self._conf_bar.setRange(0, 100)
        self._conf_bar.setFixedHeight(4)
        self._conf_bar.setVisible(False)
        self._conf_bar.setTextVisible(False)
        self._conf_bar.setStyleSheet(f"""
            QProgressBar {{
                background:{Colors.BG_ELEVATED};
                border:none;
                border-radius:2px;
            }}
            QProgressBar::chunk {{
                background:{Colors.ACCENT};
                border-radius:2px;
            }}
        """)
        detail_layout.addWidget(self._conf_bar)

        self.detail_browser = QTextBrowser()
        self.detail_browser.setOpenExternalLinks(False)
        self.detail_browser.setStyleSheet(f"""
            QTextBrowser {{
                background:{Colors.BG_SECONDARY};
                border:none;
                border-radius:6px;
                padding:12px;
                color:{Colors.TEXT_PRIMARY};
                font-size:12px;
                font-family: "Segoe UI", sans-serif;
                selection-background-color:{Colors.ACCENT_SUBTLE};
            }}
        """)
        detail_layout.addWidget(self.detail_browser, 1)

        # Action buttons row
        actions_row = QHBoxLayout()
        actions_row.setSpacing(8)

        self.pin_btn = QPushButton("Send to Nota")
        self.pin_btn.setFixedHeight(28)
        self.pin_btn.setFont(QFont("Segoe UI", 11))
        self.pin_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.ACCENT_SUBTLE};
                color:{Colors.ACCENT};
                border:1px solid {Colors.ACCENT_BORDER};
                border-radius:6px;
                padding:0 12px;
            }}
            QPushButton:hover {{ background:{Colors.ACCENT}; color:white; }}
        """)
        self.pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pin_btn.hide()
        self.pin_btn.clicked.connect(self._emit_pin_for_selection)
        actions_row.addWidget(self.pin_btn)

        self.action_btn = QPushButton("Open Source")
        self.action_btn.setFixedHeight(28)
        self.action_btn.setFont(QFont("Segoe UI", 11))
        self.action_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.BG_ELEVATED};
                color:{Colors.TEXT_SECONDARY};
                border:1px solid {Colors.BORDER_DEFAULT};
                border-radius:6px;
                padding:0 12px;
            }}
            QPushButton:hover {{ background:{Colors.BG_SURFACE}; color:{Colors.TEXT_PRIMARY}; }}
        """)
        self.action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_btn.hide()
        actions_row.addWidget(self.action_btn)
        actions_row.addStretch()

        detail_layout.addLayout(actions_row)
        self._tabs.addTab(detail_widget, "Detail")

        # Analysis tab
        analysis_widget = QWidget()
        analysis_widget.setStyleSheet("background:transparent;")
        analysis_layout = QVBoxLayout(analysis_widget)
        analysis_layout.setContentsMargins(16, 14, 16, 14)
        analysis_layout.setSpacing(10)

        ana_header = QHBoxLayout()
        ana_title = QLabel("AI Analysis")
        ana_title.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        ana_title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
        ana_header.addWidget(ana_title)
        ana_header.addStretch()

        self._run_analysis_btn = QPushButton("▶ Configure & Run")
        self._run_analysis_btn.setFixedHeight(28)
        self._run_analysis_btn.setFont(QFont("Segoe UI", 11))
        self._run_analysis_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.ACCENT};
                color:white;
                border:none;
                border-radius:6px;
                padding:0 14px;
            }}
            QPushButton:hover {{ background:{Colors.SUCCESS_TEXT}; }}
        """)
        self._run_analysis_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._run_analysis_btn.clicked.connect(self._open_analysis_dialog)
        ana_header.addWidget(self._run_analysis_btn)
        analysis_layout.addLayout(ana_header)

        self._analysis_status = QLabel("Click 'Configure & Run' to start AI analysis.")
        self._analysis_status.setFont(QFont("Segoe UI", 12))
        self._analysis_status.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent;")
        self._analysis_status.setWordWrap(True)
        analysis_layout.addWidget(self._analysis_status)

        self._analysis_browser = QTextBrowser()
        self._analysis_browser.setStyleSheet(f"""
            QTextBrowser {{
                background:{Colors.BG_SECONDARY};
                border:none;
                border-radius:6px;
                padding:12px;
                color:{Colors.TEXT_PRIMARY};
                font-size:12px;
                font-family: "Segoe UI", sans-serif;
            }}
        """)
        analysis_layout.addWidget(self._analysis_browser, 1)
        self._tabs.addTab(analysis_widget, "Analysis")

        right_layout.addWidget(self._tabs)
        self.splitter.addWidget(right_panel)
        main_layout.addWidget(self.splitter, 1)

    # ═══════════════════════════════════════════
    # Public API
    # ═══════════════════════════════════════════

    def set_results(self, results: list[dict], target: str = ""):
        self.update_results(target or self._target or "search", results)

    def set_intelligence_summary(self, fusion: dict):
        """Show the fusion/correlation result as a banner above the results."""
        if not fusion or not fusion.get("headline"):
            self._intel_banner.setVisible(False)
            return
        self._intel_headline.setText(fusion["headline"])
        confirmed = fusion.get("confirmed_identifiers", [])
        leads = fusion.get("next_leads", [])
        parts = []
        if confirmed:
            parts.append("Cross-confirmed: " + ", ".join(
                f"{c.get('value','')} ({c.get('sources','')}×)" for c in confirmed[:6]))
        if leads:
            parts.append(f"Next leads: {len(leads)}")
        self._intel_detail.setText("   ·   ".join(parts))
        self._intel_banner.setVisible(True)

    def update_results(self, target: str, results: list[dict]):
        self._target = target or "search"
        self.current_results = list(results or [])
        self.title_label.setText(f"Results — {self._target}")
        self._refresh_summary()
        self._set_actions_enabled(len(self.current_results) > 0)
        self._pause_btn.setVisible(len(self.current_results) > 0)
        self._selected_idx = None
        self._populate_cards()

    def set_analysis_result(self, analysis: dict):
        self._analysis_progress.setVisible(False)
        summary = analysis.get("summary", "")
        entities = analysis.get("entities", [])
        keywords = analysis.get("keywords", [])
        html = f"""
        <h3 style="color:{Colors.ACCENT};">Summary</h3>
        <p style="color:{Colors.TEXT_PRIMARY};">{escape(summary)}</p>
        <h3 style="color:{Colors.ACCENT};">Entities ({len(entities)})</h3>
        <p style="color:{Colors.TEXT_SECONDARY};">{', '.join(escape(str(e)) for e in entities[:20])}</p>
        <h3 style="color:{Colors.ACCENT};">Keywords</h3>
        <p style="color:{Colors.TEXT_SECONDARY};">{', '.join(escape(str(k)) for k in keywords[:20])}</p>
        """
        self._analysis_browser.setHtml(html)
        self._analysis_status.setText(f"Analysis complete — {len(entities)} entities, {len(keywords)} keywords.")
        self._tabs.setCurrentIndex(1)

    # ═══════════════════════════════════════════
    # Internal
    # ═══════════════════════════════════════════

    def _refresh_summary(self):
        total = len(self.current_results)
        found = sum(1 for r in self.current_results if r.get("status") == "found")
        verified = sum(1 for r in self.current_results if r.get("verification") in VERIFIED_SET)
        cands = sum(1 for r in self.current_results if r.get("status") == "candidate")
        self.summary_label.setText(
            f"Total: {total}  ·  Found: {found}  ·  Verified: {verified}  ·  Candidates: {cands}"
        )

    def _set_actions_enabled(self, enabled: bool):
        self.analyze_btn.setEnabled(enabled)
        self._export_format.setEnabled(enabled)
        self.export_btn.setEnabled(enabled)
        if hasattr(self, '_run_analysis_btn'):
            self._run_analysis_btn.setEnabled(enabled)

    def _open_analysis_dialog(self):
        if not self.current_results:
            return
        dlg = _AnalysisDialog(len(self.current_results), self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            config = dlg.get_config()
            scope = config["scope"]
            if scope == "found":
                results = [r for r in self.current_results if r.get("status") == "found"]
            elif scope == "candidates":
                results = [r for r in self.current_results if r.get("status") == "candidate"]
            else:
                results = self.current_results

            self._analysis_progress.setVisible(True)
            self._analysis_progress.setValue(15)
            self._analysis_status.setText("Running analysis...")
            self._tabs.setCurrentIndex(1)
            self.analysis_config_ready.emit(results, config)
            self.analyze_requested.emit(results)

    def _request_export(self):
        if self.current_results:
            self.export_requested.emit(
                self.current_results,
                self._export_format.currentText().lower(),
            )

    def _toggle_pause(self):
        self._paused = not self._paused
        self._pause_btn.setText("▶ Resume" if self._paused else "⏸ Pause")
        color = Colors.SUCCESS_TEXT if self._paused else Colors.TEXT_SECONDARY
        self._pause_btn.setStyleSheet(
            self._pause_btn.styleSheet().replace(Colors.TEXT_SECONDARY, color)
        )

    def _on_filter_chip(self, filter_id: str):
        self._active_filter = filter_id
        for fid, chip in self._filters.items():
            chip.set_active(fid == filter_id)
        self._populate_cards()

    def _on_category_changed(self, _):
        self._active_category = self._cat_combo.currentData() or "all"
        self._populate_cards()

    def _on_search_text_changed(self, text: str):
        self._search_text = (text or "").strip().lower()
        self._populate_cards()

    def _on_sort_changed(self, _):
        modes = ("confidence", "source", "status")
        self._sort_mode = modes[self._sort_combo.currentIndex()]
        self._populate_cards()

    def _select_all(self):
        pass

    def _filtered_results(self) -> list[tuple[int, dict]]:
        rows = [(i, r) for i, r in enumerate(self.current_results) if r.get("category") != "execution_summary"]

        if self._search_text:
            q = self._search_text
            rows = [(i, r) for i, r in rows if q in " ".join(
                str(r.get(k, "")) for k in ("source", "title", "description", "url", "category")
            ).lower()]

        if self._active_filter == "verified":
            rows = [(i, r) for i, r in rows if r.get("verification") in VERIFIED_SET]
        elif self._active_filter == "found":
            rows = [(i, r) for i, r in rows if r.get("status") == "found"]
        elif self._active_filter == "candidate":
            rows = [(i, r) for i, r in rows if r.get("status") == "candidate"]
        elif self._active_filter == "not_found":
            rows = [(i, r) for i, r in rows if r.get("status") not in ("found", "candidate")]

        if self._active_category and self._active_category != "all":
            rows = [(i, r) for i, r in rows
                    if (r.get("category") or "").lower().startswith(self._active_category)]

        sort_key = {
            "source": lambda pair: pair[1].get("source", ""),
            "status": lambda pair: pair[1].get("status", ""),
        }.get(self._sort_mode, lambda pair: -float(pair[1].get("normalized_confidence") or pair[1].get("confidence") or 0))

        rows.sort(key=sort_key)
        return rows

    def _populate_cards(self):
        # Clear existing cards
        for card in self._card_widgets:
            card.deleteLater()
        self._card_widgets.clear()

        # Remove stretch
        while self._cards_layout.count():
            item = self._cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        rows = self._filtered_results()
        self._list_count.setText(f"{len(rows)} results")

        for idx, result in rows:
            card = _ResultCard(idx, result)
            card.selected.connect(self._on_card_selected)
            card.pin_requested.connect(self._on_card_pin_requested)
            self._cards_layout.addWidget(card)
            self._card_widgets.append(card)

        self._cards_layout.addStretch()

        if self._card_widgets:
            self._on_card_selected(rows[0][0])
        else:
            self.detail_source.setText("No matching results.")
            self.detail_status.setText("")
            self.detail_browser.setHtml("")
            self.action_btn.hide()
            self.pin_btn.hide()
            self._detail_pin_btn.setVisible(False)
            self._conf_bar.setVisible(False)

    def _on_card_selected(self, idx: int):
        self._selected_idx = idx

        # Update card selection state
        for card in self._card_widgets:
            card.set_selected(card._idx == idx)

        if not (0 <= idx < len(self.current_results)):
            return

        result = self.current_results[idx]
        source = result.get("source", "Unknown")
        status = result.get("status", "unknown")
        verification = result.get("verification", "")
        url = result.get("url", "")
        conf = result.get("normalized_confidence") or result.get("confidence") or 0

        self.detail_source.setText(source)

        if status == "found" and verification in VERIFIED_SET:
            self.detail_status.setText("VERIFIED")
            self.detail_status.setStyleSheet(f"color:{Colors.SUCCESS_TEXT}; font-size:12px; font-weight:600; background:transparent;")
        elif status == "found":
            self.detail_status.setText("FOUND — Needs Review")
            self.detail_status.setStyleSheet(f"color:{Colors.WARNING_TEXT}; font-size:12px; background:transparent;")
        elif status == "candidate":
            self.detail_status.setText("CANDIDATE")
            self.detail_status.setStyleSheet(f"color:{Colors.WARNING_TEXT}; font-size:12px; background:transparent;")
        else:
            self.detail_status.setText(status.upper().replace("_", " "))
            self.detail_status.setStyleSheet(f"color:{Colors.DANGER_TEXT}; font-size:12px; background:transparent;")

        if conf:
            self._conf_bar.setValue(int(float(conf)))
            self._conf_bar.setVisible(True)
        else:
            self._conf_bar.setVisible(False)

        self.detail_browser.setHtml(self._result_to_html(result))
        self.pin_btn.show()
        self._detail_pin_btn.setVisible(True)

        if url:
            self.action_btn.show()
            try:
                self.action_btn.clicked.disconnect()
            except TypeError:
                pass
            self.action_btn.clicked.connect(lambda checked=False, u=url: safe_open_url(u))
        else:
            self.action_btn.hide()

    def _on_card_pin_requested(self, idx: int):
        if 0 <= idx < len(self.current_results):
            self.pin_requested.emit(self.current_results[idx])

    def _emit_pin_for_selection(self):
        if self._selected_idx is not None and 0 <= self._selected_idx < len(self.current_results):
            self.pin_requested.emit(self.current_results[self._selected_idx])

    def _result_to_html(self, result: dict) -> str:
        def row(k: str, v) -> str:
            if not v:
                return ""
            return f'<tr><td style="color:{Colors.TEXT_SECONDARY};padding:3px 8px 3px 0;white-space:nowrap;font-size:11px;">{escape(str(k))}</td><td style="color:{Colors.TEXT_PRIMARY};padding:3px 0;font-size:12px;">{escape(str(v))}</td></tr>'

        skip = {"raw_data", "extra", "source_reliability", "normalized_confidence"}
        rows_html = ""
        for k, v in result.items():
            if k in skip or not v or k.startswith("_"):
                continue
            if isinstance(v, (dict, list)):
                v = json.dumps(v, ensure_ascii=False)[:200]
            rows_html += row(k, v)

        raw = result.get("raw_data") or result.get("extra") or {}
        if isinstance(raw, dict):
            for k, v in list(raw.items())[:15]:
                if v:
                    rows_html += row(f"[raw] {k}", v)

        return f'<table style="width:100%;border-collapse:collapse;font-family:Segoe UI,sans-serif;">{rows_html}</table>'
