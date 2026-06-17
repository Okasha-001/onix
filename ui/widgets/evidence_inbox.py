"""
ONIX — Nota Panel (Evidence & Notes Workspace)
Redesigned as a colorful notebook with sessions, search, and manual entries.
"""
import json
import uuid
from datetime import datetime
from pathlib import Path
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QFrame, QLineEdit, QTextEdit, QSizePolicy,
    QDialog, QListWidget, QListWidgetItem, QComboBox, QColorDialog,
    QMenu, QApplication,
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QPoint
from PyQt6.QtGui import QFont, QColor, QCursor, QPainter, QBrush

from ui.styles.colors import Colors
from ui.styles.layout import EVIDENCE_PANEL_MAX, EVIDENCE_PANEL_MIN, EVIDENCE_PANEL_DEFAULT


# Cool semantic tints (bg, accent) — each pairs a dark fill with its matching
# accent so the card left-bar and swatch read as one hue. Tuned to the
# cool-slate + blue console palette so notes never clash with the chrome.
NOTE_COLORS = [
    ("#11233F", "#3B82F6"),  # Blue (brand — used for collected evidence)
    ("#0B2417", "#3FB950"),  # Green (default manual note)
    ("#08263A", "#38BDF8"),  # Sky
    ("#241C06", "#E3B341"),  # Amber
    ("#2A0E0E", "#F85149"),  # Red
    ("#15123A", "#A78BFA"),  # Violet
    ("#0A2A2A", "#2DD4BF"),  # Teal
    ("#1B232E", "#9AA7B8"),  # Neutral (cool grey)
]


class _ComposerEdit(QTextEdit):
    """Multi-line note composer. Enter submits, Shift+Enter inserts a newline."""

    submit_requested = pyqtSignal()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                super().keyPressEvent(event)
            else:
                self.submit_requested.emit()
            return
        super().keyPressEvent(event)


class _NoteCard(QFrame):
    """A single note card with color, text, tags, and delete actions."""

    pin_toggled = pyqtSignal(str)
    delete_requested = pyqtSignal(str)
    send_to_nota = pyqtSignal(str)
    color_change_requested = pyqtSignal(str, tuple)

    def __init__(self, note_data: dict, parent=None):
        super().__init__(parent)
        self._data = note_data
        self._setup_ui()

    def _setup_ui(self):
        # Robust to BOTH schemas: manual notes (text/color/source/timestamp) and
        # DB evidence cards (title/description/source_platform/created_at/is_pinned).
        uid = self._data.get("uuid", "")
        is_target = self._data.get("is_target", False)
        text = (self._data.get("text") or self._data.get("title")
                or self._data.get("description") or "")
        # the Target Dossier accumulates findings — show it in full; normal notes
        # stay compact.
        if not is_target and len(text) > 220:
            text = text[:217] + "…"
        color = self._data.get("color")
        if not (isinstance(color, (list, tuple)) and len(color) == 2):
            color = NOTE_COLORS[1]
        color_bg, color_accent = color
        tags = self._data.get("tags", []) or []
        if isinstance(tags, str):  # DB stores tags as a JSON string
            try:
                tags = json.loads(tags)
            except Exception:
                tags = [t for t in tags.split(",") if t]
        if not isinstance(tags, list):
            tags = []
        ts = self._data.get("timestamp") or self._data.get("created_at") or ""
        pinned = self._data.get("pinned", self._data.get("is_pinned", False))
        source = self._data.get("source") or self._data.get("source_platform") or ""

        self.setObjectName("NoteCard")
        # The chosen color actually paints the note: tinted background + accent
        # bar (the old style ignored color_bg, so every note looked identical
        # apart from a 3px sliver — "اللون موحد" bug).
        self.setStyleSheet(f"""
            QFrame#NoteCard {{
                background: {color_bg};
                border: 1px solid {color_accent}55;
                border-left: 4px solid {color_accent};
                border-radius: 8px;
            }}
            QFrame#NoteCard:hover {{
                border-color: {color_accent};
                border-left-color: {color_accent};
            }}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(5)

        # Top row: source tag + pin + delete
        top = QHBoxLayout()
        if source:
            src_lbl = QLabel(source[:20])
            src_lbl.setStyleSheet(f"color:{color_accent}; font-size:10px; background:transparent; border:none;")
            top.addWidget(src_lbl)
        top.addStretch()

        # Visible pin toggle (was buried in the right-click menu only)
        pin_btn = QPushButton("📌")
        pin_btn.setFixedSize(20, 20)
        pin_btn.setToolTip("Unpin this note" if pinned else "Pin this note to the top")
        pin_btn.setStyleSheet(
            f"background:transparent; border:none; font-size:11px;"
            + ("" if pinned else "color:transparent; "
               f"text-shadow:none;"))
        if not pinned:  # dimmed pin for unpinned notes
            pin_btn.setText("📍")
            pin_btn.setStyleSheet("background:transparent; border:none; font-size:11px; opacity:0.3;")
        pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        pin_btn.clicked.connect(lambda: self.pin_toggled.emit(uid))
        top.addWidget(pin_btn)

        del_btn = QPushButton("×")
        del_btn.setFixedSize(18, 18)
        del_btn.setToolTip("Delete this note")
        del_btn.setStyleSheet(f"background:transparent; color:{Colors.TEXT_MUTED}; border:none; font-size:14px; font-weight:bold;")
        del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.clicked.connect(lambda: self.delete_requested.emit(uid))
        top.addWidget(del_btn)
        layout.addLayout(top)

        # Text
        text_lbl = QLabel(text)
        text_lbl.setWordWrap(True)
        text_lbl.setFont(QFont("Segoe UI", 12))
        text_lbl.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent; border:none;")
        layout.addWidget(text_lbl)

        # Tags
        if tags:
            tags_row = QHBoxLayout()
            tags_row.setSpacing(4)
            for tag in tags[:4]:
                t = QLabel(f"#{tag}")
                t.setStyleSheet(f"color:{color_accent}88; font-size:10px; background:transparent; border:none;")
                tags_row.addWidget(t)
            tags_row.addStretch()
            layout.addLayout(tags_row)

        # Timestamp
        if ts:
            ts_lbl = QLabel(ts[:16])
            ts_lbl.setStyleSheet(f"color:{Colors.TEXT_DISABLED}; font-size:10px; background:transparent; border:none;")
            layout.addWidget(ts_lbl)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet(f"""
            QMenu {{
                background: {Colors.BG_ELEVATED};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 6px;
                color: {Colors.TEXT_PRIMARY};
                font-size: 12px;
            }}
            QMenu::item:selected {{ background: {Colors.BG_SURFACE}; }}
            QMenu::item {{ padding: 6px 16px; }}
        """)
        uid = self._data.get("uuid", "")
        menu.addAction("📋 Copy text", lambda: QApplication.clipboard().setText(self._data.get("text", "")))
        menu.addAction("📌 Toggle Pin", lambda: self.pin_toggled.emit(uid))
        color_menu = menu.addMenu("🎨 Change color")
        names = ["Blue", "Green", "Sky", "Amber", "Red", "Violet", "Teal", "Grey"]
        for (bg, accent), name in zip(NOTE_COLORS, names):
            act = color_menu.addAction(f"● {name}")
            act.triggered.connect(
                lambda checked=False, c=(bg, accent): self.color_change_requested.emit(uid, c))
        menu.addAction("🗑 Delete", lambda: self.delete_requested.emit(uid))
        menu.exec(event.globalPos())


class _SessionsDialog(QDialog):
    """Dialog to browse and open previous note sessions."""

    session_selected = pyqtSignal(str)  # session_id

    def __init__(self, sessions: list, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Note Sessions")
        self.setMinimumSize(360, 420)
        self.setStyleSheet(f"""
            QDialog {{
                background: {Colors.BG_PRIMARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px;
            }}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        title = QLabel("Previous Sessions")
        title.setFont(QFont("Segoe UI", 14, QFont.Weight.Medium))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
        layout.addWidget(title)

        self._list = QListWidget()
        self._list.setStyleSheet(f"""
            QListWidget {{
                background: {Colors.BG_SECONDARY};
                border: 1px solid {Colors.BORDER_SUBTLE};
                border-radius: 6px;
                color: {Colors.TEXT_PRIMARY};
                font-size: 13px;
            }}
            QListWidget::item {{
                padding: 10px 12px;
                border-bottom: 1px solid {Colors.BORDER_SUBTLE};
            }}
            QListWidget::item:selected, QListWidget::item:hover {{
                background: {Colors.BG_SURFACE};
                color: {Colors.ACCENT};
            }}
        """)
        for s in sessions:
            text = f"{s.get('date', '')}  —  {s.get('count', 0)} notes  —  {s.get('name', 'Session')}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, s.get("id", ""))
            self._list.addItem(item)
        self._list.itemDoubleClicked.connect(self._on_open)
        layout.addWidget(self._list)

        btn_row = QHBoxLayout()
        open_btn = QPushButton("Open Session")
        open_btn.setFixedHeight(36)
        open_btn.setStyleSheet(f"""
            QPushButton {{
                background: {Colors.ACCENT};
                color: white;
                border: none;
                border-radius: 6px;
                font-size: 13px;
            }}
            QPushButton:hover {{ background: {Colors.ACCENT_CYAN_LIGHT}; }}
        """)
        open_btn.clicked.connect(lambda: self._on_open(self._list.currentItem()))
        btn_row.addWidget(open_btn)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setFixedHeight(36)
        cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background: {Colors.BG_SURFACE};
                color: {Colors.TEXT_SECONDARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 6px;
                font-size: 13px;
            }}
        """)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)
        layout.addLayout(btn_row)

    def _on_open(self, item: QListWidgetItem):
        if item:
            self.session_selected.emit(item.data(Qt.ItemDataRole.UserRole))
            self.accept()


class EvidenceInbox(QWidget):
    """
    Nota — colorful notebook panel for notes and evidence.
    Supports sessions, colors, search, and manual entries.
    """

    evidence_pinned = pyqtSignal(str)
    evidence_routed = pyqtSignal(str, str)
    evidence_marked = pyqtSignal(str, str)
    evidence_selected = pyqtSignal(str)
    safe_preview_requested = pyqtSignal(str)
    manual_note_created = pyqtSignal(dict)
    visibility_changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cards_data: list[dict] = []
        self._case_id = None
        self._current_session_id = self._new_session_id()
        self._sessions: list[dict] = []
        self._current_notes_list: list[dict] = []
        self._selected_color = NOTE_COLORS[1]
        self._target_name = ""
        self._filter_text = ""
        self._is_visible = True
        self._panel_width = EVIDENCE_PANEL_DEFAULT

        self.setObjectName("EvidenceInbox")
        self.setMinimumWidth(EVIDENCE_PANEL_MIN)
        self.setMaximumWidth(EVIDENCE_PANEL_MAX)
        self.resize(self._panel_width, self.height())
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        self.setStyleSheet(f"""
            #EvidenceInbox {{
                background: {Colors.BG_BASE};
                border-left: 1px solid {Colors.BORDER_DEFAULT};
            }}
        """)
        self._load_sessions()
        self._restore_last_session_with_notes()
        self._setup_ui()
        self._session_label.setText(self._session_name(self._current_session_id))
        self._set_cards(self._cards_data)

    # ═══════════════════════════════════════════
    # Setup
    # ═══════════════════════════════════════════

    def _setup_ui(self):
        self._main_layout = QVBoxLayout(self)
        self._main_layout.setContentsMargins(0, 0, 0, 0)
        self._main_layout.setSpacing(0)

        self._build_header()
        self._build_search_bar()
        self._build_input_area()
        self._build_cards_area()

    def _build_header(self):
        header = QWidget()
        header.setFixedHeight(70)
        header.setStyleSheet(f"""
            background:{Colors.BG_PRIMARY};
            border-bottom:1px solid {Colors.BORDER_DEFAULT};
        """)
        hl = QVBoxLayout(header)
        hl.setContentsMargins(14, 10, 12, 8)
        hl.setSpacing(6)

        # Row 1: title + count ........ New / Sessions
        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel("Nota")
        title.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
        top.addWidget(title)

        self._count_label = QLabel("0")
        self._count_label.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        self._count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._count_label.setMinimumWidth(22)
        self._count_label.setStyleSheet(f"""
            background:{Colors.ACCENT_SUBTLE}; color:{Colors.ACCENT};
            border:1px solid {Colors.ACCENT_BORDER};
            border-radius: 9px; padding: 1px 6px;
        """)
        top.addWidget(self._count_label)
        top.addStretch()

        new_btn = QPushButton("＋ New")
        new_btn.setText("+ New")
        new_btn.setFixedHeight(28)
        new_btn.setToolTip("Start a clean note session")
        new_btn.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        new_btn.setStyleSheet(self._pill_btn_style(accent=True))
        new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_btn.clicked.connect(self._new_session)
        top.addWidget(new_btn)

        hist_btn = QPushButton("Sessions")
        hist_btn.setFixedHeight(28)
        hist_btn.setToolTip("Open previous note sessions")
        hist_btn.setFont(QFont("Segoe UI", 10))
        hist_btn.setStyleSheet(self._pill_btn_style())
        hist_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        hist_btn.clicked.connect(self._open_sessions_dialog)
        top.addWidget(hist_btn)
        hl.addLayout(top)

        # Row 2: active-session strip.
        strip = QHBoxLayout()
        strip.setSpacing(6)
        dot = QLabel("●")
        dot.setStyleSheet(f"color:{Colors.SUCCESS_TEXT}; background:transparent; font-size:9px;")
        strip.addWidget(dot)
        self._session_label = QLabel("Session 1")
        self._session_label.setFont(QFont("Segoe UI", 10))
        self._session_label.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent;")
        strip.addWidget(self._session_label)
        strip.addStretch()
        hl.addLayout(strip)

        self._main_layout.addWidget(header)

    def _build_search_bar(self):
        bar = QWidget()
        bar.setFixedHeight(38)
        bar.setStyleSheet(f"background:{Colors.BG_PRIMARY}; border-bottom:1px solid {Colors.BORDER_DEFAULT};")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(10, 4, 10, 4)
        bl.setSpacing(6)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Filter this session...")
        self._search_input.setFixedHeight(26)
        self._search_input.setStyleSheet(f"""
            QLineEdit {{
                background:{Colors.BG_SURFACE};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:5px;
                padding:0 10px;
                color:{Colors.TEXT_PRIMARY};
                font-size:12px;
            }}
            QLineEdit:focus {{ border-color:{Colors.BORDER_FOCUS}; }}
        """)
        self._search_input.textChanged.connect(self._on_search)
        bl.addWidget(self._search_input)

        self._main_layout.addWidget(bar)

    def _build_input_area(self):
        """A proper note composer: multi-line text, colour pills, add button."""
        inp_area = QWidget()
        inp_area.setStyleSheet(f"background:{Colors.BG_PRIMARY}; border-bottom:1px solid {Colors.BORDER_DEFAULT};")
        il = QVBoxLayout(inp_area)
        il.setContentsMargins(12, 10, 12, 12)
        il.setSpacing(8)

        # Composer card (elevated, focus ring) holding the text area.
        composer = QFrame()
        composer.setObjectName("Composer")
        composer.setStyleSheet(f"""
            QFrame#Composer {{
                background:{Colors.BG_ELEVATED};
                border:1px solid {Colors.BORDER_DEFAULT};
                border-radius:8px;
            }}
        """)
        cl = QVBoxLayout(composer)
        cl.setContentsMargins(4, 4, 4, 4)
        cl.setSpacing(0)

        self._note_input = _ComposerEdit()
        self._note_input.setPlaceholderText("Write a note…  (Enter to add · Shift+Enter for a new line)")
        self._note_input.setFixedHeight(64)
        self._note_input.setStyleSheet(f"""
            QTextEdit {{
                background:transparent;
                border:none;
                color:{Colors.TEXT_PRIMARY};
                font-size:12px;
                padding:6px 8px;
            }}
        """)
        self._note_input.submit_requested.connect(self._submit_note)
        cl.addWidget(self._note_input)
        il.addWidget(composer)

        # Bottom row: colour pills (left) + Add (right)
        row = QHBoxLayout()
        row.setSpacing(6)
        self._color_dot = QLabel("●")
        self._color_dot.setFont(QFont("Segoe UI", 13))
        self._color_dot.setStyleSheet(f"color:{self._selected_color[1]}; background:transparent;")
        row.addWidget(self._color_dot)

        for bg, accent in NOTE_COLORS:
            swatch = QPushButton()
            swatch.setFixedSize(16, 16)
            swatch.setToolTip(accent)
            swatch.setStyleSheet(f"""
                QPushButton {{ background:{accent}; border:2px solid transparent; border-radius:8px; }}
                QPushButton:hover {{ border-color:{Colors.TEXT_PRIMARY}; }}
            """)
            swatch.setCursor(Qt.CursorShape.PointingHandCursor)
            swatch.clicked.connect(lambda checked, c=(bg, accent): self._set_color(c))
            row.addWidget(swatch)

        # Custom color via the full picker
        custom = QPushButton("+")
        custom.setFixedSize(16, 16)
        custom.setToolTip("Pick any custom color")
        custom.setStyleSheet(f"""
            QPushButton {{ background:transparent; color:{Colors.TEXT_MUTED};
                border:1px dashed {Colors.BORDER_DEFAULT}; border-radius:8px;
                font-size:11px; font-weight:bold; padding:0; }}
            QPushButton:hover {{ color:{Colors.TEXT_PRIMARY}; border-color:{Colors.TEXT_PRIMARY}; }}
        """)
        custom.setCursor(Qt.CursorShape.PointingHandCursor)
        custom.clicked.connect(self._pick_custom_color)
        row.addWidget(custom)

        row.addStretch()

        # 🎯 Target Dossier — a special pinned card that auto-collects every
        # confirmed identifier/finding for the case so nothing is forgotten.
        target_btn = QPushButton("🎯 Target")
        target_btn.setFixedHeight(28)
        target_btn.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        target_btn.setToolTip("Set the investigation target — a pinned dossier "
                              "note that auto-collects everything found")
        target_btn.setStyleSheet(
            f"QPushButton {{ background:transparent; color:{Colors.DANGER_TEXT};"
            f" border:1px solid {Colors.DANGER_TEXT}66; border-radius:6px;"
            f" padding:4px 10px; }}"
            f"QPushButton:hover {{ background:{Colors.DANGER_TEXT}1A;"
            f" border-color:{Colors.DANGER_TEXT}; }}")
        target_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        target_btn.clicked.connect(self._prompt_set_target)
        row.addWidget(target_btn)

        add_btn = QPushButton("Add note")
        add_btn.setFixedHeight(28)
        add_btn.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        add_btn.setStyleSheet(self._pill_btn_style(accent=True))
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.clicked.connect(self._submit_note)
        row.addWidget(add_btn)

        il.addLayout(row)
        self._main_layout.addWidget(inp_area)

    def _build_cards_area(self):
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(f"""
            QScrollArea {{ background:{Colors.BG_SECONDARY}; border:none; }}
            QScrollBar:vertical {{
                background:{Colors.BG_SECONDARY}; width:5px; border:none;
            }}
            QScrollBar::handle:vertical {{
                background:{Colors.BORDER_DEFAULT}; border-radius:2px; min-height:20px;
            }}
        """)
        self._cards_container = QWidget()
        self._cards_container.setStyleSheet(f"background:{Colors.BG_BASE};")
        self._cards_layout = QVBoxLayout(self._cards_container)
        self._cards_layout.setContentsMargins(8, 8, 8, 8)
        self._cards_layout.setSpacing(6)
        self._cards_layout.addStretch()
        self._scroll.setWidget(self._cards_container)
        self._main_layout.addWidget(self._scroll, 1)

    # ═══════════════════════════════════════════
    # Public API
    # ═══════════════════════════════════════════

    def current_session_id(self) -> str:
        return self._current_session_id

    def set_case(self, case_id: int):
        self._case_id = case_id
        self.refresh()

    def refresh(self):
        if not self._case_id:
            return
        try:
            from core.db.repository import Repository
            repo = Repository()
            raw_cards = repo.get_evidence_cards(case_id=self._case_id)
            # Nota is a CURATED workspace: only pinned evidence + the analyst's own
            # manual notes — not every auto-stored search result (which floods it).
            pinned = [self._normalize_card(c) for c in raw_cards if c.get("is_pinned")]
            session_pinned = [
                c for c in pinned
                if self._card_session_id(c) == self._current_session_id
            ]
            legacy_pinned = [c for c in pinned if not self._card_session_id(c)]

            if legacy_pinned and not self._has_sessions_with_notes() and not self._cards_data:
                for card in legacy_pinned:
                    card["session_id"] = self._current_session_id
                self._set_cards(legacy_pinned)
                self._persist_current_session(name="Recovered notes")
                self._session_label.setText(self._session_name(self._current_session_id))
                return

            local_cards = [
                self._normalize_card(c) for c in self._cards_data
                if self._card_session_id(c) == self._current_session_id
            ]
            merged = self._merge_cards(session_pinned, local_cards)
            if not merged:
                merged = self._session_notes(self._current_session_id)
            self._set_cards(merged)
            self._persist_current_session()
        except Exception:
            self._count_label.setText("!")

    def add_evidence_card(self, card_data: dict):
        """Add evidence from search results to the Nota."""
        note = {
            "uuid": card_data.get("uuid", str(uuid.uuid4())),
            "text": card_data.get("title", card_data.get("description", "Evidence")),
            "color": NOTE_COLORS[0],
            "tags": ["evidence"],
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "source": card_data.get("source", ""),
            "pinned": card_data.get("is_pinned", False),
            "session_id": self._current_session_id,
            "_raw": card_data,
        }
        self._set_cards([note] + self._cards_data)
        self._persist_current_session()

    def toggle_visibility(self):
        self._is_visible = not self._is_visible
        self.setVisible(self._is_visible)
        self.visibility_changed.emit(self._is_visible)

    def expanded_width(self) -> int:
        return self._panel_width

    def set_panel_width(self, width: int):
        """Remember the width the analyst dragged the panel to."""
        self._panel_width = max(EVIDENCE_PANEL_MIN, min(int(width), EVIDENCE_PANEL_MAX))

    # ═══════════════════════════════════════════
    # Sessions
    # ═══════════════════════════════════════════

    def _new_session_id(self) -> str:
        return datetime.now().strftime("%Y%m%d_%H%M%S_%f")

    def _new_session(self):
        """Start a clean session and keep the previous notes in history."""
        self._persist_current_session()
        self._current_session_id = self._new_session_id()
        self._note_input.clear()
        self._search_input.clear()
        self._filter_text = ""
        self._session_label.setText(f"Session {len(self._sessions) + 1}")
        self._set_cards([])

    def _open_sessions_dialog(self):
        if not self._sessions:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(self, "Sessions", "No previous sessions found.")
            return
        dlg = _SessionsDialog(self._sessions, self)
        dlg.session_selected.connect(self._load_session)
        dlg.exec()

    def _load_session(self, session_id: str):
        """Load notes from a previous session."""
        self._persist_current_session()
        self._current_session_id = session_id
        self._note_input.clear()
        self._search_input.clear()
        self._filter_text = ""
        self._session_label.setText(self._session_name(session_id))
        self._set_cards(self._session_notes(session_id))

    def _load_sessions(self):
        try:
            sessions_file = Path("data/nota_sessions.json")
            if sessions_file.exists():
                loaded = json.loads(sessions_file.read_text(encoding="utf-8"))
                self._sessions = loaded if isinstance(loaded, list) else []
                for session in self._sessions:
                    if not isinstance(session.get("notes"), list):
                        session["notes"] = []
        except Exception:
            self._sessions = []

    def _save_sessions(self):
        try:
            sessions_file = Path("data/nota_sessions.json")
            sessions_file.parent.mkdir(parents=True, exist_ok=True)
            sessions_file.write_text(
                json.dumps(self._sessions[:50], ensure_ascii=False, indent=2, default=str),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _restore_last_session_with_notes(self):
        for session in self._sessions:
            if session.get("notes"):
                self._current_session_id = session.get("id") or self._current_session_id
                self._cards_data = self._session_notes(self._current_session_id)
                self._current_notes_list = list(self._cards_data)
                return

    def _has_sessions_with_notes(self) -> bool:
        return any(bool(s.get("notes")) for s in self._sessions)

    def _session_name(self, session_id: str) -> str:
        session = next((s for s in self._sessions if s.get("id") == session_id), None)
        if session:
            return session.get("name") or session_id[:8]
        return f"Session {len(self._sessions) + 1}"

    def _session_notes(self, session_id: str) -> list[dict]:
        session = next((s for s in self._sessions if s.get("id") == session_id), None)
        if not session:
            return []
        return [self._normalize_card(c) for c in (session.get("notes") or [])]

    def _persist_current_session(self, name: str | None = None):
        existing = next((s for s in self._sessions if s.get("id") == self._current_session_id), None)
        if not self._cards_data and not existing:
            return
        notes = [self._snapshot_card(c) for c in self._cards_data]
        if existing:
            existing.update({
                "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "count": len(notes),
                "name": name or existing.get("name") or self._session_name(self._current_session_id),
                "notes": notes,
            })
        else:
            self._sessions.insert(0, {
                "id": self._current_session_id,
                "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "count": len(notes),
                "name": name or f"Session {len(self._sessions) + 1}",
                "notes": notes,
            })
        self._save_sessions()

    def _set_cards(self, cards: list[dict]):
        self._cards_data = [self._normalize_card(c) for c in cards]
        self._current_notes_list = list(self._cards_data)
        self._render_cards()
        self._count_label.setText(str(len(self._cards_data)))

    def _merge_cards(self, primary: list[dict], secondary: list[dict]) -> list[dict]:
        merged: list[dict] = []
        seen_uuids = set()
        seen_client_uuids = set()

        # Index the in-memory (local) cards so a DB card can inherit the user's
        # chosen colour/tags. The DB round-trip drops the colour tuple, so the
        # pinned DB copy would otherwise revert a coloured note to the default
        # ("بعت النوتة مش بيتغير اللون" bug) since it shadows the local copy.
        local_by_id: dict[str, dict] = {}
        for c in secondary:
            n = self._normalize_card(c)
            if n.get("uuid"):
                local_by_id[n["uuid"]] = n

        for card in primary:
            normalized = self._normalize_card(card)
            uid = normalized.get("uuid")
            client_uid = normalized.get("_client_uuid")
            twin = local_by_id.get(client_uid) or local_by_id.get(uid)
            if twin and isinstance(twin.get("color"), (list, tuple)):
                normalized["color"] = tuple(twin["color"])
                if twin.get("tags"):
                    normalized["tags"] = twin["tags"]
            if uid:
                seen_uuids.add(uid)
            if client_uid:
                seen_client_uuids.add(client_uid)
            merged.append(normalized)

        for card in secondary:
            normalized = self._normalize_card(card)
            uid = normalized.get("uuid")
            if uid in seen_uuids or uid in seen_client_uuids:
                continue
            if uid:
                seen_uuids.add(uid)
            merged.append(normalized)
        return merged

    def _normalize_card(self, card: dict) -> dict:
        if not isinstance(card, dict):
            return {}
        normalized = dict(card)
        raw = normalized.get("raw_data") or normalized.get("_raw") or {}
        if not isinstance(raw, dict):
            raw = {}
        tags = normalized.get("tags") or []
        if isinstance(tags, str):
            try:
                tags = json.loads(tags)
            except Exception:
                tags = [t.strip() for t in tags.split(",") if t.strip()]
        if not isinstance(tags, list):
            tags = []

        session_id = (
            normalized.get("session_id")
            or raw.get("nota_session_id")
            or raw.get("session_id")
        )
        for tag in tags:
            if isinstance(tag, str) and tag.startswith("nota_session:"):
                session_id = tag.split(":", 1)[1]
                break

        text = (
            normalized.get("text")
            or normalized.get("description")
            or normalized.get("title")
            or raw.get("note")
            or raw.get("description")
            or raw.get("title")
            or "Evidence"
        )
        color = normalized.get("color") or raw.get("color")
        if not (isinstance(color, (list, tuple)) and len(color) == 2):
            color = NOTE_COLORS[0] if normalized.get("is_pinned") else NOTE_COLORS[1]

        normalized.update({
            "uuid": normalized.get("uuid") or str(uuid.uuid4()),
            "text": str(text),
            "color": tuple(color),
            "tags": tags,
            "timestamp": normalized.get("timestamp") or normalized.get("created_at") or "",
            "source": normalized.get("source") or normalized.get("source_platform") or raw.get("source") or "",
            "pinned": normalized.get("pinned", normalized.get("is_pinned", False)),
            "session_id": session_id or "",
            "_client_uuid": normalized.get("_client_uuid") or raw.get("client_uuid"),
        })
        return normalized

    def _snapshot_card(self, card: dict) -> dict:
        normalized = self._normalize_card(card)
        keep = {
            "uuid", "text", "title", "description", "color", "tags", "timestamp",
            "source", "source_platform", "pinned", "is_pinned", "session_id",
            "raw_data", "_raw", "_client_uuid", "evidence_type", "created_at",
            "is_target", "_target_body",
        }
        return {k: v for k, v in normalized.items() if k in keep}

    def _card_session_id(self, card: dict) -> str:
        return (card or {}).get("session_id") or ""

    # ═══════════════════════════════════════════
    # Note Entry
    # ═══════════════════════════════════════════

    def _set_color(self, color_pair: tuple):
        self._selected_color = color_pair
        self._color_dot.setStyleSheet(f"color:{color_pair[1]}; background:transparent;")

    def _pick_custom_color(self):
        """Full color picker; the dark card tint is derived from the accent."""
        chosen = QColorDialog.getColor(QColor(self._selected_color[1]), self,
                                       "Note color")
        if not chosen.isValid():
            return
        accent = chosen.name()
        bg = QColor(accent).darker(420).name()   # deep tint of the same hue
        self._set_color((bg, accent))

    def _submit_note(self):
        text = self._note_input.toPlainText().strip()
        if not text:
            return
        note = {
            "uuid": str(uuid.uuid4()),
            "text": text,
            "color": self._selected_color,
            "tags": [],
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "source": "manual",
            "pinned": False,
            "session_id": self._current_session_id,
        }
        self._set_cards([note] + self._cards_data)
        self._persist_current_session()
        self._note_input.clear()
        self.manual_note_created.emit(note)

    def _submit_manual_note(self):
        self._submit_note()

    # ── Target Dossier ───────────────────────────────────────────────────
    TARGET_COLOR = ("#3A1116", "#EF4444")  # red accent — the case target

    def _prompt_set_target(self):
        from PyQt6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(
            self, "Target Dossier",
            "Investigation target (name / username / email / phone):",
            text=self._target_name)
        if ok and name.strip():
            self.set_target(name.strip())

    def _target_card(self) -> dict | None:
        for c in self._cards_data:
            if c.get("is_target") and self._card_session_id(c) == self._current_session_id:
                return c
        return None

    def set_target(self, name: str):
        """Create/activate the pinned Target Dossier card for this session."""
        name = (name or "").strip()
        if not name:
            return
        self._target_name = name
        card = self._target_card()
        if card is None:
            card = {
                "uuid": str(uuid.uuid4()),
                "is_target": True,
                "_target_body": "",
                "color": list(self.TARGET_COLOR),
                "tags": ["target"],
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "source": "🎯 TARGET",
                "pinned": True,
                "session_id": self._current_session_id,
            }
            card["text"] = self._render_target_text(card)
            self._set_cards([card] + self._cards_data)
        else:
            card["text"] = self._render_target_text(card)
            self._render_cards()
        self._persist_current_session()

    def add_to_target(self, line: str, source: str = ""):
        """Append a confirmed finding to the active Target Dossier. No-op if no
        target is set, so it never floods Nota uninvited. Deduplicated."""
        line = (line or "").strip()
        if not line or not self._target_name:
            return
        card = self._target_card()
        if card is None:
            return
        entry = line + (f"  · {source}" if source else "")
        body = card.get("_target_body", "") or ""
        if line in body:  # already captured
            return
        card["_target_body"] = (body + ("\n" if body else "") + "• " + entry)
        card["text"] = self._render_target_text(card)
        self._persist_current_session()
        self._render_cards()

    def _render_target_text(self, card: dict) -> str:
        body = card.get("_target_body", "") or "(findings will collect here automatically)"
        return f"🎯 TARGET — {self._target_name}\n{body}"

    # ═══════════════════════════════════════════
    # Search & Filter
    # ═══════════════════════════════════════════

    def _on_search(self, text: str):
        self._filter_text = text.lower()
        self._render_cards()

    # ═══════════════════════════════════════════
    # Rendering
    # ═══════════════════════════════════════════

    def _render_cards(self):
        while self._cards_layout.count() > 1:
            item = self._cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        shown = 0
        ordered = sorted(self._cards_data,
                         key=lambda c: not c.get("pinned", False))  # pinned first
        for card in ordered:
            text = card.get("text", card.get("title", ""))
            if self._filter_text and self._filter_text not in text.lower():
                continue
            widget = _NoteCard(card)
            widget.delete_requested.connect(self._delete_note)
            widget.pin_toggled.connect(self._toggle_pin)
            widget.color_change_requested.connect(self._change_note_color)
            self._cards_layout.insertWidget(self._cards_layout.count() - 1, widget)
            shown += 1

        if shown == 0:
            empty = QLabel("No notes in this session.\nAdd a note or open Sessions.")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(f"""
                color:{Colors.TEXT_DISABLED};
                font-size:12px;
                background:{Colors.BG_SECONDARY};
                border:1px dashed {Colors.BORDER_DEFAULT};
                border-radius:8px;
                padding:18px;
            """)
            self._cards_layout.insertWidget(0, empty)

    def _delete_note(self, uid: str):
        self._cards_data = [c for c in self._cards_data if c.get("uuid") != uid]
        self._set_cards(self._cards_data)
        self._persist_current_session()

    def _toggle_pin(self, uid: str):
        for card in self._cards_data:
            if card.get("uuid") == uid:
                card["pinned"] = not card.get("pinned", False)
                break
        self._render_cards()
        self._persist_current_session()
        self.evidence_pinned.emit(uid)

    def _change_note_color(self, uid: str, color_pair: tuple):
        """Re-color an existing note (right-click → Change color)."""
        for card in self._cards_data:
            if card.get("uuid") == uid:
                card["color"] = tuple(color_pair)
                break
        self._render_cards()
        self._persist_current_session()

    # ═══════════════════════════════════════════
    # Helper
    # ═══════════════════════════════════════════

    def _pill_btn_style(self, accent: bool = False) -> str:
        if accent:
            return f"""
                QPushButton {{
                    background:{Colors.ACCENT_SUBTLE}; color:{Colors.ACCENT};
                    border:1px solid {Colors.ACCENT_BORDER}; border-radius:8px; padding:0 12px;
                }}
                QPushButton:hover {{ background:{Colors.BG_ELEVATED}; color:{Colors.ACCENT_CYAN_LIGHT}; }}
            """
        return f"""
            QPushButton {{
                background:transparent; color:{Colors.TEXT_SECONDARY};
                border:1px solid {Colors.BORDER_DEFAULT}; border-radius:8px; padding:0 12px;
            }}
            QPushButton:hover {{ background:{Colors.BG_SURFACE}; color:{Colors.TEXT_PRIMARY}; border-color:{Colors.ACCENT_BORDER}; }}
        """

    def _icon_btn_style(self) -> str:
        return f"""
            QPushButton {{
                background:{Colors.BG_SURFACE};
                color:{Colors.TEXT_SECONDARY};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:5px;
                font-size:13px;
            }}
            QPushButton:hover {{
                background:{Colors.BG_ELEVATED};
                color:{Colors.ACCENT};
                border-color:{Colors.ACCENT_BORDER};
            }}
        """

    def _on_filter(self, *args):
        self._render_cards()

    def _on_evidence_pinned_external(self, uuid_val: str):
        self.evidence_pinned.emit(uuid_val)

    def _on_evidence_routed_external(self, uuid_val: str, target: str):
        self.evidence_routed.emit(uuid_val, target)
