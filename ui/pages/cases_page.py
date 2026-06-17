"""ONIX — Cases Page: browse, create, and restore previous investigations."""
import json
from datetime import datetime
from pathlib import Path
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QComboBox, QTextEdit, QScrollArea, QFrame,
    QDialog, QFormLayout, QDialogButtonBox, QSplitter, QMessageBox,
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QFont, QPainter, QColor
from ui.styles.colors import Colors

_CASES_FILE = Path("data/cases.json")

PRIORITY_COLORS = {
    "P1": "#EF4444", "P2": "#F59E0B", "P3": "#06B6D4", "P4": "#6B7280"
}
STATUS_COLORS = {
    "Open": "#10B981", "In Progress": "#3B82F6",
    "Closed": "#6B7280", "Archived": "#4B5563",
}


def _load_cases() -> list[dict]:
    try:
        if _CASES_FILE.exists():
            return json.loads(_CASES_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []


def _save_cases(cases: list[dict]):
    try:
        _CASES_FILE.parent.mkdir(parents=True, exist_ok=True)
        _CASES_FILE.write_text(json.dumps(cases, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


class _AddCaseDialog(QDialog):
    def __init__(self, existing: dict = None, parent=None):
        super().__init__(parent)
        self._existing = existing or {}
        self.setWindowTitle("Edit Case" if existing else "New Case")
        self.setMinimumWidth(460)
        self.setStyleSheet(f"background:{Colors.BG_PRIMARY}; color:{Colors.TEXT_PRIMARY};")
        self._setup_ui()

    def _setup_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)

        form = QFormLayout()
        form.setSpacing(10)

        self._title = QLineEdit(self._existing.get("title", ""))
        self._title.setPlaceholderText("e.g. Operation Phoenix, OSINT — Ahmed Khalil")
        self._title.setStyleSheet(self._inp())
        form.addRow("Case Title*:", self._title)

        self._target = QLineEdit(self._existing.get("target", ""))
        self._target.setPlaceholderText("Primary search target (name, email, username…)")
        self._target.setStyleSheet(self._inp())
        form.addRow("Target:", self._target)

        self._priority = QComboBox()
        self._priority.addItems(["P1 — Critical", "P2 — High", "P3 — Normal", "P4 — Low"])
        self._priority.setStyleSheet(self._inp())
        cur = self._existing.get("priority", "P3")
        for i in range(self._priority.count()):
            if self._priority.itemText(i).startswith(cur):
                self._priority.setCurrentIndex(i)
                break
        form.addRow("Priority:", self._priority)

        self._status = QComboBox()
        self._status.addItems(["Open", "In Progress", "Closed", "Archived"])
        self._status.setStyleSheet(self._inp())
        cur_status = self._existing.get("status", "Open")
        idx = self._status.findText(cur_status)
        if idx >= 0:
            self._status.setCurrentIndex(idx)
        form.addRow("Status:", self._status)

        self._tags = QLineEdit(", ".join(self._existing.get("tags", [])))
        self._tags.setPlaceholderText("Comma-separated tags: identity, fraud, social-media…")
        self._tags.setStyleSheet(self._inp())
        form.addRow("Tags:", self._tags)

        self._desc = QTextEdit(self._existing.get("description", ""))
        self._desc.setFixedHeight(90)
        self._desc.setPlaceholderText("Investigation objective and context…")
        self._desc.setStyleSheet(f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;color:{Colors.TEXT_PRIMARY};padding:8px;")
        form.addRow("Notes:", self._desc)
        lay.addLayout(form)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.button(QDialogButtonBox.StandardButton.Ok).setText("Save Case")
        btns.button(QDialogButtonBox.StandardButton.Ok).setStyleSheet(f"background:{Colors.ACCENT};color:white;border:none;border-radius:6px;padding:6px 18px;")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

    def get_data(self) -> dict:
        priority_full = self._priority.currentText()
        priority = priority_full.split(" —")[0].strip()
        tags = [t.strip() for t in self._tags.text().split(",") if t.strip()]
        return {
            "title": self._title.text().strip(),
            "target": self._target.text().strip(),
            "priority": priority,
            "status": self._status.currentText(),
            "tags": tags,
            "description": self._desc.toPlainText().strip(),
        }

    def _inp(self) -> str:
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


class _PriorityBadge(QLabel):
    def __init__(self, priority: str, parent=None):
        super().__init__(priority, parent)
        color = PRIORITY_COLORS.get(priority, "#6B7280")
        self.setStyleSheet(f"background:{color}22;color:{color};border:1px solid {color}55;border-radius:4px;padding:2px 7px;font-size:10px;font-weight:600;")
        self.setFixedHeight(20)


class _StatusBadge(QLabel):
    def __init__(self, status: str, parent=None):
        super().__init__(status, parent)
        color = STATUS_COLORS.get(status, "#6B7280")
        self.setStyleSheet(f"background:{color}22;color:{color};border:1px solid {color}55;border-radius:4px;padding:2px 7px;font-size:10px;font-weight:600;")
        self.setFixedHeight(20)


class _CaseRow(QFrame):
    clicked = pyqtSignal(dict)

    def __init__(self, case: dict, parent=None):
        super().__init__(parent)
        self._case = case
        self._selected = False
        self.setFixedHeight(80)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._setup_ui()
        self._apply_style()

    def _setup_ui(self):
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(12)

        left = QVBoxLayout()
        left.setSpacing(4)
        left.setContentsMargins(0, 0, 0, 0)

        title = QLabel(self._case.get("title", "Untitled Case"))
        title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        left.addWidget(title)

        target = self._case.get("target", "")
        meta_text = f"Target: {target}" if target else self._case.get("description", "")[:60]
        if meta_text:
            meta = QLabel(meta_text)
            meta.setFont(QFont("Segoe UI", 10))
            meta.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
            left.addWidget(meta)

        date = QLabel(f"Created {self._case.get('created_at', '—')[:10]}")
        date.setFont(QFont("Segoe UI", 10))
        date.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
        left.addWidget(date)
        lay.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(4)
        right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        right.addWidget(_PriorityBadge(self._case.get("priority", "P3")), alignment=Qt.AlignmentFlag.AlignRight)
        right.addWidget(_StatusBadge(self._case.get("status", "Open")), alignment=Qt.AlignmentFlag.AlignRight)
        lay.addLayout(right)

    def _apply_style(self):
        if self._selected:
            self.setStyleSheet(f"QFrame{{background:{Colors.ACCENT_SUBTLE};border-left:3px solid {Colors.ACCENT};border-radius:8px;}} QFrame:hover{{background:{Colors.ACCENT_SUBTLE};}}")
        else:
            self.setStyleSheet(f"QFrame{{background:{Colors.BG_SECONDARY};border:1px solid {Colors.BORDER_SUBTLE};border-radius:8px;}} QFrame:hover{{background:{Colors.BG_ELEVATED};border-color:{Colors.BORDER_DEFAULT};}}")

    def set_selected(self, sel: bool):
        self._selected = sel
        self._apply_style()

    def mousePressEvent(self, event):
        self.clicked.emit(self._case)
        super().mousePressEvent(event)


class CasesPage(QWidget):
    case_open_requested = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cases: list[dict] = _load_cases()
        self._filtered: list[dict] = list(self._cases)
        self._selected_case: dict | None = None
        self._row_widgets: list[_CaseRow] = []
        self._setup_ui()
        self._refresh_list()

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Topbar ──────────────────────────────────────────────────────────
        topbar = QWidget()
        topbar.setFixedHeight(60)
        topbar.setStyleSheet(f"background:{Colors.BG_SECONDARY};border-bottom:1px solid {Colors.BORDER_SUBTLE};")
        tlay = QHBoxLayout(topbar)
        tlay.setContentsMargins(20, 0, 20, 0)
        tlay.setSpacing(12)

        ttitle = QLabel("Cases")
        ttitle.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        ttitle.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        tlay.addWidget(ttitle)

        self._count_label = QLabel("")
        self._count_label.setFont(QFont("Segoe UI", 11))
        self._count_label.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
        tlay.addWidget(self._count_label)

        tlay.addStretch()

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search cases…")
        self._search_input.setFixedWidth(220)
        self._search_input.setFixedHeight(32)
        self._search_input.setStyleSheet(f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};border-radius:16px;color:{Colors.TEXT_PRIMARY};padding:0 14px;font-size:12px;")
        self._search_input.textChanged.connect(self._apply_filter)
        tlay.addWidget(self._search_input)

        self._status_filter = QComboBox()
        self._status_filter.addItems(["All Status", "Open", "In Progress", "Closed", "Archived"])
        self._status_filter.setFixedHeight(32)
        self._status_filter.setStyleSheet(f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;color:{Colors.TEXT_PRIMARY};padding:0 8px;font-size:12px;")
        self._status_filter.currentTextChanged.connect(self._apply_filter)
        tlay.addWidget(self._status_filter)

        new_btn = QPushButton("+ New Case")
        new_btn.setFixedHeight(34)
        new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_btn.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        new_btn.setStyleSheet(f"background:{Colors.ACCENT};color:white;border:none;border-radius:6px;padding:0 16px;")
        new_btn.clicked.connect(self._new_case)
        tlay.addWidget(new_btn)
        outer.addWidget(topbar)

        # ── Split panel ─────────────────────────────────────────────────────
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setStyleSheet("QSplitter::handle{background:transparent;}")

        # Left: case list
        list_panel = QWidget()
        list_panel.setStyleSheet(f"background:{Colors.BG_PRIMARY};")
        list_panel.setMinimumWidth(280)
        llay = QVBoxLayout(list_panel)
        llay.setContentsMargins(0, 0, 0, 0)
        llay.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{border:none;background:transparent;}")
        self._list_content = QWidget()
        self._list_content.setStyleSheet("background:transparent;")
        self._list_layout = QVBoxLayout(self._list_content)
        self._list_layout.setContentsMargins(12, 12, 12, 12)
        self._list_layout.setSpacing(8)
        self._list_layout.addStretch()
        scroll.setWidget(self._list_content)
        llay.addWidget(scroll)
        split.addWidget(list_panel)

        # Right: detail panel
        self._detail_panel = QWidget()
        self._detail_panel.setStyleSheet(f"background:{Colors.BG_PRIMARY};border-left:1px solid {Colors.BORDER_SUBTLE};")
        self._detail_panel.setMinimumWidth(360)
        self._dlay = QVBoxLayout(self._detail_panel)
        self._dlay.setContentsMargins(28, 28, 28, 28)
        self._dlay.setSpacing(16)
        self._build_empty_detail()
        split.addWidget(self._detail_panel)

        split.setSizes([340, 660])
        outer.addWidget(split, 1)

    def _build_empty_detail(self):
        self._clear_detail()
        placeholder = QLabel("Select a case to view details")
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        placeholder.setFont(QFont("Segoe UI", 14))
        placeholder.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
        self._dlay.addStretch()
        self._dlay.addWidget(placeholder)
        self._dlay.addStretch()

    def _clear_detail(self):
        while self._dlay.count():
            item = self._dlay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _build_detail(self, case: dict):
        self._clear_detail()

        # Title
        title = QLabel(case.get("title", ""))
        title.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        title.setWordWrap(True)
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        self._dlay.addWidget(title)

        # Badges row
        badges_row = QHBoxLayout()
        badges_row.addWidget(_PriorityBadge(case.get("priority", "P3")))
        badges_row.addWidget(_StatusBadge(case.get("status", "Open")))
        badges_row.addStretch()
        self._dlay.addLayout(badges_row)

        # Meta info
        meta_frame = QFrame()
        meta_frame.setStyleSheet(f"background:{Colors.BG_SECONDARY};border:1px solid {Colors.BORDER_SUBTLE};border-radius:8px;")
        mlay = QVBoxLayout(meta_frame)
        mlay.setContentsMargins(14, 12, 14, 12)
        mlay.setSpacing(8)

        def _meta_row(label, value, color=None):
            row = QHBoxLayout()
            lbl = QLabel(label)
            lbl.setFont(QFont("Segoe UI", 11))
            lbl.setFixedWidth(100)
            lbl.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
            val = QLabel(str(value) if value else "—")
            val.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
            val.setWordWrap(True)
            val.setStyleSheet(f"color:{color or Colors.TEXT_PRIMARY};background:transparent;")
            row.addWidget(lbl)
            row.addWidget(val, 1)
            return row

        mlay.addLayout(_meta_row("Target:", case.get("target", "")))
        mlay.addLayout(_meta_row("Created:", case.get("created_at", "")[:16]))
        mlay.addLayout(_meta_row("Modified:", case.get("modified_at", "")[:16]))
        tags = ", ".join(case.get("tags", [])) or "—"
        mlay.addLayout(_meta_row("Tags:", tags, Colors.ACCENT))
        self._dlay.addWidget(meta_frame)

        # Description
        if case.get("description"):
            desc_title = QLabel("Notes")
            desc_title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
            desc_title.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};background:transparent;")
            self._dlay.addWidget(desc_title)

            desc = QLabel(case["description"])
            desc.setWordWrap(True)
            desc.setFont(QFont("Segoe UI", 12))
            desc.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:{Colors.BG_SECONDARY};border:1px solid {Colors.BORDER_SUBTLE};border-radius:6px;padding:10px;")
            self._dlay.addWidget(desc)

        self._dlay.addStretch()

        # Action buttons
        btn_frame = QFrame()
        btn_frame.setStyleSheet("background:transparent;")
        btn_lay = QVBoxLayout(btn_frame)
        btn_lay.setContentsMargins(0, 0, 0, 0)
        btn_lay.setSpacing(8)

        open_btn = QPushButton("Open Investigation")
        open_btn.setFixedHeight(42)
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        open_btn.setStyleSheet(f"background:{Colors.ACCENT};color:white;border:none;border-radius:8px;")
        open_btn.clicked.connect(lambda: self._open_case(case))
        btn_lay.addWidget(open_btn)

        edit_row = QHBoxLayout()
        edit_row.setSpacing(8)
        edit_btn = QPushButton("Edit")
        edit_btn.setFixedHeight(34)
        edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_btn.setStyleSheet(f"background:{Colors.BG_ELEVATED};color:{Colors.TEXT_SECONDARY};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;padding:0 16px;font-size:12px;")
        edit_btn.clicked.connect(lambda: self._edit_case(case))
        edit_row.addWidget(edit_btn)

        del_btn = QPushButton("Delete")
        del_btn.setFixedHeight(34)
        del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.setStyleSheet(f"background:{Colors.DANGER_BG};color:{Colors.DANGER_TEXT};border:1px solid {Colors.DANGER};border-radius:6px;padding:0 16px;font-size:12px;")
        del_btn.clicked.connect(lambda: self._delete_case(case))
        edit_row.addWidget(del_btn)
        edit_row.addStretch()
        btn_lay.addLayout(edit_row)
        self._dlay.addWidget(btn_frame)

    def _refresh_list(self):
        for w in self._row_widgets:
            w.deleteLater()
        self._row_widgets.clear()

        while self._list_layout.count() > 1:
            item = self._list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not self._filtered:
            empty = QLabel("No cases match filter")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;padding:30px;")
            self._list_layout.insertWidget(0, empty)
            self._row_widgets.append(empty)
        else:
            for case in self._filtered:
                row = _CaseRow(case)
                row.clicked.connect(self._on_case_clicked)
                if self._selected_case and case.get("id") == self._selected_case.get("id"):
                    row.set_selected(True)
                self._list_layout.insertWidget(self._list_layout.count() - 1, row)
                self._row_widgets.append(row)

        total = len(self._cases)
        shown = len(self._filtered)
        self._count_label.setText(f"{shown}/{total} cases" if shown != total else f"{total} cases")

    def _apply_filter(self):
        query = self._search_input.text().lower()
        status = self._status_filter.currentText()
        self._filtered = []
        for c in self._cases:
            if status != "All Status" and c.get("status", "Open") != status:
                continue
            if query:
                text = f"{c.get('title','')} {c.get('target','')} {c.get('description','')} {' '.join(c.get('tags',[]))}".lower()
                if query not in text:
                    continue
            self._filtered.append(c)
        self._refresh_list()

    def _on_case_clicked(self, case: dict):
        self._selected_case = case
        for row in self._row_widgets:
            if isinstance(row, _CaseRow):
                row.set_selected(row._case.get("id") == case.get("id"))
        self._build_detail(case)

    def _new_case(self):
        dlg = _AddCaseDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            data = dlg.get_data()
            if not data["title"]:
                QMessageBox.warning(self, "Validation", "Case title is required.")
                return
            new_id = max((c.get("id", 0) for c in self._cases), default=0) + 1
            case = {
                "id": new_id,
                "title": data["title"],
                "target": data["target"],
                "priority": data["priority"],
                "status": data["status"],
                "tags": data["tags"],
                "description": data["description"],
                "created_at": _now_str(),
                "modified_at": _now_str(),
                "sessions": [],
            }
            self._cases.insert(0, case)
            _save_cases(self._cases)
            self._apply_filter()
            self._on_case_clicked(case)

    def _edit_case(self, case: dict):
        dlg = _AddCaseDialog(existing=case, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            data = dlg.get_data()
            if not data["title"]:
                return
            case.update(data)
            case["modified_at"] = _now_str()
            _save_cases(self._cases)
            self._apply_filter()
            self._build_detail(case)

    def _delete_case(self, case: dict):
        reply = QMessageBox.question(
            self, "Delete Case",
            f"Permanently delete case '{case.get('title')}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._cases = [c for c in self._cases if c.get("id") != case.get("id")]
            _save_cases(self._cases)
            self._selected_case = None
            self._apply_filter()
            self._build_empty_detail()

    def _open_case(self, case: dict):
        """Emit signal so MainWindow can navigate to Search with the target pre-filled."""
        target = case.get("target", "")
        if not target:
            QMessageBox.information(self, "No Target", "This case has no target set. Edit the case to add one first.")
            return
        case["modified_at"] = _now_str()
        _save_cases(self._cases)
        self.case_open_requested.emit(case)

    def add_session_to_case(self, case_id: int, session_data: dict):
        """Called by MainWindow when a search completes to log it under a case."""
        for c in self._cases:
            if c.get("id") == case_id:
                c.setdefault("sessions", []).append(session_data)
                c["modified_at"] = _now_str()
                _save_cases(self._cases)
                return
