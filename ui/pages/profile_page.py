"""
ONIX — Profile Page (Target Intelligence Dossier)
Comprehensive target data entry with expandable fields, image upload, and deep search.
"""
import json
from pathlib import Path
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextEdit, QFrame, QScrollArea, QFileDialog, QProgressBar,
    QLineEdit, QGridLayout, QTabWidget, QSizePolicy, QFormLayout,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPixmap
from ui.styles.colors import Colors
from ui.styles.layout import apply_page_layout


class _ExpandableFieldList(QWidget):
    """A list of text fields that can grow with a + button."""

    def __init__(self, placeholder: str, label: str = "", parent=None):
        super().__init__(parent)
        self._placeholder = placeholder
        self._fields: list[QLineEdit] = []
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(4)
        self._add_field()

        add_btn = QPushButton(f"+ Add {label}")
        add_btn.setFixedHeight(24)
        add_btn.setFont(QFont("Segoe UI", 10))
        add_btn.setStyleSheet(f"""
            QPushButton {{
                background:transparent;
                color:{Colors.ACCENT};
                border:none;
                text-align:left;
                font-size:11px;
            }}
            QPushButton:hover {{ color:{Colors.SUCCESS_TEXT}; }}
        """)
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.clicked.connect(self._add_field)
        self._layout.addWidget(add_btn)

    def _add_field(self):
        row = QHBoxLayout()
        row.setSpacing(4)
        inp = QLineEdit()
        inp.setPlaceholderText(self._placeholder)
        inp.setFixedHeight(28)
        inp.setStyleSheet(self._input_style())
        row.addWidget(inp, 1)
        if self._fields:
            rm_btn = QPushButton("×")
            rm_btn.setFixedSize(22, 22)
            rm_btn.setFont(QFont("Segoe UI", 12))
            rm_btn.setStyleSheet(f"background:transparent; color:{Colors.TEXT_MUTED}; border:none;")
            rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            rm_btn.clicked.connect(lambda: self._remove_field(inp, row_widget))
            row.addWidget(rm_btn)
        row_widget = QWidget()
        row_widget.setLayout(row)
        row_widget.setStyleSheet("background:transparent;")
        self._layout.insertWidget(len(self._fields), row_widget)
        self._fields.append(inp)

    def _remove_field(self, inp: QLineEdit, row_widget: QWidget):
        if inp in self._fields:
            self._fields.remove(inp)
        row_widget.deleteLater()

    def get_values(self) -> list[str]:
        return [f.text().strip() for f in self._fields if f.text().strip()]

    def _input_style(self) -> str:
        return f"""
            QLineEdit {{
                background:{Colors.BG_SURFACE};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:5px;
                padding:0 8px;
                color:{Colors.TEXT_PRIMARY};
                font-size:12px;
            }}
            QLineEdit:focus {{ border-color:{Colors.BORDER_FOCUS}; }}
        """


class _FormSection(QFrame):
    """A styled section with a title and form fields."""
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            QFrame {{
                background:{Colors.BG_SECONDARY};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:8px;
            }}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)
        title_lbl = QLabel(title.upper())
        title_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        title_lbl.setStyleSheet(f"color:{Colors.TEXT_DISABLED}; background:transparent; letter-spacing:0.08em;")
        layout.addWidget(title_lbl)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:{Colors.BORDER_SUBTLE}; border:none;")
        layout.addWidget(line)
        self._content_layout = layout

    def add_row(self, label: str, widget: QWidget):
        row = QHBoxLayout()
        lbl = QLabel(label)
        lbl.setFont(QFont("Segoe UI", 12))
        lbl.setFixedWidth(130)
        lbl.setStyleSheet(f"color:{Colors.TEXT_SECONDARY}; background:transparent;")
        row.addWidget(lbl)
        row.addWidget(widget, 1)
        self._content_layout.addLayout(row)

    def add_widget(self, widget: QWidget):
        self._content_layout.addWidget(widget)


def _input(placeholder: str) -> QLineEdit:
    inp = QLineEdit()
    inp.setPlaceholderText(placeholder)
    inp.setFixedHeight(30)
    inp.setStyleSheet(f"""
        QLineEdit {{
            background:{Colors.BG_SURFACE};
            border:1px solid {Colors.BORDER_SUBTLE};
            border-radius:6px;
            padding:0 10px;
            color:{Colors.TEXT_PRIMARY};
            font-size:12px;
        }}
        QLineEdit:focus {{ border-color:{Colors.BORDER_FOCUS}; }}
    """)
    return inp


class ProfilePage(QWidget):
    """Target intelligence dossier with expandable fields and deep search."""

    deep_search_requested = pyqtSignal(dict)
    deep_search_stop_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_profile: dict = {}
        self._deep_results: list[dict] = []
        self._deep_running = False
        self._setup_ui()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        apply_page_layout(main_layout)

        # Header
        header = QHBoxLayout()
        title = QLabel("Target Dossier")
        title.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};")
        header.addWidget(title)
        header.addStretch()
        export_btn = QPushButton("Export Dossier")
        export_btn.setFixedHeight(32)
        export_btn.setFont(QFont("Segoe UI", 12))
        export_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.ACCENT};
                color:white;
                border:none;
                border-radius:6px;
                padding:0 16px;
            }}
            QPushButton:hover {{ background:{Colors.SUCCESS_TEXT}; }}
        """)
        export_btn.clicked.connect(self._export_profile)
        header.addWidget(export_btn)
        main_layout.addLayout(header)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(f"""
            QTabWidget::pane {{
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:8px;
                background:{Colors.BG_SURFACE};
            }}
            QTabBar::tab {{
                background:{Colors.BG_SECONDARY};
                color:{Colors.TEXT_MUTED};
                padding:8px 18px;
                font-size:12px;
                border-radius:4px 4px 0 0;
            }}
            QTabBar::tab:selected {{
                background:{Colors.BG_SURFACE};
                color:{Colors.ACCENT};
                border-bottom:2px solid {Colors.ACCENT};
            }}
        """)
        self.tabs.addTab(self._build_entry_tab(), "Data Entry")
        self.tabs.addTab(self._build_dossier_tab(), "Intelligence Dossier")
        main_layout.addWidget(self.tabs, 1)

    def _build_entry_tab(self) -> QWidget:
        widget = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border:none; background:transparent; }")
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(12)

        # ── Identity ──────────────────────────────────
        id_section = _FormSection("Identity")
        self.inp_name_en = _input("e.g. Ahmed Ali Mohamed")
        id_section.add_row("Full Name (EN)", self.inp_name_en)
        self.inp_name_ar = _input("مثال: أحمد علي محمد")
        id_section.add_row("Full Name (AR)", self.inp_name_ar)
        self.inp_dob = _input("YYYY-MM-DD or approximate age")
        id_section.add_row("Date of Birth", self.inp_dob)
        self.inp_nationality = _input("e.g. Egyptian / مصري")
        id_section.add_row("Nationality", self.inp_nationality)
        self.inp_gender = _input("Male / Female / Unknown")
        id_section.add_row("Gender", self.inp_gender)
        self.inp_religion = _input("Optional")
        id_section.add_row("Religion", self.inp_religion)
        cl.addWidget(id_section)

        # ── Contact ───────────────────────────────────
        contact_section = _FormSection("Contact & Accounts")
        self._phones = _ExpandableFieldList("+201XXXXXXXXX", "Phone")
        contact_section.add_row("Phone Numbers", self._phones)
        self._emails = _ExpandableFieldList("target@email.com", "Email")
        contact_section.add_row("Email Addresses", self._emails)
        self._usernames = _ExpandableFieldList("username or @handle", "Username")
        contact_section.add_row("Usernames", self._usernames)
        cl.addWidget(contact_section)

        # ── Addresses ─────────────────────────────────
        addr_section = _FormSection("Addresses & Locations")
        self._addresses_en = _ExpandableFieldList("City, Country (English)", "Address EN")
        addr_section.add_row("Address (EN)", self._addresses_en)
        self._addresses_ar = _ExpandableFieldList("المدينة، الدولة", "Address AR")
        addr_section.add_row("Address (AR)", self._addresses_ar)
        self.inp_district = _input("District / Neighbourhood")
        addr_section.add_row("District", self.inp_district)
        cl.addWidget(addr_section)

        # ── Social Media ──────────────────────────────
        social_section = _FormSection("Social Media")
        self.inp_facebook = _input("facebook.com/username or profile ID")
        social_section.add_row("Facebook", self.inp_facebook)
        self.inp_instagram = _input("instagram.com/username")
        social_section.add_row("Instagram", self.inp_instagram)
        self.inp_twitter = _input("@handle")
        social_section.add_row("Twitter / X", self.inp_twitter)
        self.inp_tiktok = _input("@tiktok_username")
        social_section.add_row("TikTok", self.inp_tiktok)
        self.inp_telegram = _input("@telegram or phone")
        social_section.add_row("Telegram", self.inp_telegram)
        self.inp_linkedin = _input("linkedin.com/in/username")
        social_section.add_row("LinkedIn", self.inp_linkedin)
        cl.addWidget(social_section)

        # ── Additional ────────────────────────────────
        extra_section = _FormSection("Additional Identifiers")
        self.inp_national_id = _input("National ID / Passport Number")
        extra_section.add_row("ID Number", self.inp_national_id)
        self.inp_vehicle = _input("License plate / vehicle info")
        extra_section.add_row("Vehicle", self.inp_vehicle)
        self.inp_employer = _input("Company / Organization")
        extra_section.add_row("Employer", self.inp_employer)
        self.inp_education = _input("University / School")
        extra_section.add_row("Education", self.inp_education)
        self._domains = _ExpandableFieldList("example.com", "Domain")
        extra_section.add_row("Domains / Sites", self._domains)
        cl.addWidget(extra_section)

        # ── Image Upload ──────────────────────────────
        img_section = _FormSection("Reference Images")
        img_row = QHBoxLayout()
        self._image_label = QLabel("No image")
        self._image_label.setFixedSize(80, 80)
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_label.setStyleSheet(f"""
            background:{Colors.BG_SURFACE};
            border:2px dashed {Colors.BORDER_DEFAULT};
            border-radius:8px;
            color:{Colors.TEXT_MUTED};
            font-size:11px;
        """)
        img_row.addWidget(self._image_label)

        img_btns = QVBoxLayout()
        upload_btn = QPushButton("Upload Image")
        upload_btn.setFixedHeight(28)
        upload_btn.setFont(QFont("Segoe UI", 11))
        upload_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.BG_ELEVATED};
                color:{Colors.TEXT_SECONDARY};
                border:1px solid {Colors.BORDER_DEFAULT};
                border-radius:5px;
                padding:0 12px;
            }}
            QPushButton:hover {{ color:{Colors.TEXT_PRIMARY}; }}
        """)
        upload_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        upload_btn.clicked.connect(self._upload_image)
        img_btns.addWidget(upload_btn)
        img_hint = QLabel("Used for face matching across\nsearch results and evidence.")
        img_hint.setFont(QFont("Segoe UI", 10))
        img_hint.setStyleSheet(f"color:{Colors.TEXT_DISABLED}; background:transparent;")
        img_btns.addWidget(img_hint)
        img_btns.addStretch()
        img_row.addLayout(img_btns)
        img_row.addStretch()
        img_section.add_widget(QWidget())
        img_section._content_layout.addLayout(img_row)
        cl.addWidget(img_section)

        # ── Launch Deep Search ────────────────────────
        self._deep_search_btn = QPushButton("Launch Deep Investigation Search")
        self._deep_search_btn.setFixedHeight(44)
        self._deep_search_btn.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        self._deep_search_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.ACCENT};
                color:white;
                border:none;
                border-radius:8px;
            }}
            QPushButton:hover {{ background:{Colors.SUCCESS_TEXT}; }}
        """)
        self._deep_search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._deep_search_btn.clicked.connect(self._run_deep_search)
        cl.addWidget(self._deep_search_btn)

        self._search_progress = QProgressBar()
        self._search_progress.setRange(0, 100)
        self._search_progress.setValue(0)
        self._search_progress.setFixedHeight(6)
        self._search_progress.setVisible(False)
        self._search_progress.setStyleSheet(f"""
            QProgressBar {{ background:{Colors.BG_ELEVATED}; border:none; border-radius:3px; }}
            QProgressBar::chunk {{ background:{Colors.ACCENT}; border-radius:3px; }}
        """)
        cl.addWidget(self._search_progress)
        cl.addStretch()

        scroll.setWidget(content)
        wl = QVBoxLayout(widget)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.addWidget(scroll)
        return widget

    def _build_dossier_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Identity card
        id_card = QFrame()
        id_card.setStyleSheet(f"background:{Colors.BG_SECONDARY}; border:1px solid {Colors.BORDER_DEFAULT}; border-radius:10px;")
        ic_layout = QHBoxLayout(id_card)
        ic_layout.setContentsMargins(16, 14, 16, 14)
        ic_layout.setSpacing(16)

        self.avatar_label = QLabel("◯")
        self.avatar_label.setFixedSize(72, 72)
        self.avatar_label.setFont(QFont("Segoe UI", 28))
        self.avatar_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar_label.setStyleSheet(f"""
            background:{Colors.BG_SURFACE};
            border:2px solid {Colors.ACCENT_BORDER};
            border-radius:36px;
            color:{Colors.ACCENT};
        """)
        ic_layout.addWidget(self.avatar_label)

        info_col = QVBoxLayout()
        self.name_label = QLabel("Unknown Target")
        self.name_label.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        self.name_label.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
        info_col.addWidget(self.name_label)
        self.target_label = QLabel("No identifier set")
        self.target_label.setFont(QFont("Segoe UI", 12))
        self.target_label.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent;")
        info_col.addWidget(self.target_label)

        risk_row = QHBoxLayout()
        risk_lbl = QLabel("Risk:")
        risk_lbl.setFont(QFont("Segoe UI", 11))
        risk_lbl.setStyleSheet(f"color:{Colors.TEXT_SECONDARY}; background:transparent;")
        risk_row.addWidget(risk_lbl)
        self.risk_bar = QProgressBar()
        self.risk_bar.setRange(0, 100)
        self.risk_bar.setValue(0)
        self.risk_bar.setFixedHeight(8)
        self.risk_bar.setStyleSheet(f"""
            QProgressBar {{ border:none; border-radius:4px; background:{Colors.BG_ELEVATED}; }}
            QProgressBar::chunk {{ background:{Colors.ACCENT}; border-radius:4px; }}
        """)
        risk_row.addWidget(self.risk_bar, 1)
        info_col.addLayout(risk_row)
        ic_layout.addLayout(info_col)
        ic_layout.addStretch()
        layout.addWidget(id_card)

        # Timeline + notes
        content_row = QHBoxLayout()
        content_row.setSpacing(12)

        timeline_frame = QFrame()
        timeline_frame.setStyleSheet(f"background:{Colors.BG_SECONDARY}; border:1px solid {Colors.BORDER_SUBTLE}; border-radius:8px;")
        tl = QVBoxLayout(timeline_frame)
        tl.setContentsMargins(12, 10, 12, 10)
        tl.addWidget(QLabel("Activity Timeline"))
        self.timeline_text = QTextEdit()
        self.timeline_text.setReadOnly(True)
        self.timeline_text.setStyleSheet(f"""
            QTextEdit {{
                background:{Colors.BG_SURFACE};
                border:none;
                border-radius:6px;
                color:{Colors.TEXT_SECONDARY};
                font-size:12px;
                padding:8px;
            }}
        """)
        tl.addWidget(self.timeline_text, 1)
        content_row.addWidget(timeline_frame, 1)

        notes_frame = QFrame()
        notes_frame.setStyleSheet(f"background:{Colors.BG_SECONDARY}; border:1px solid {Colors.BORDER_SUBTLE}; border-radius:8px;")
        nl = QVBoxLayout(notes_frame)
        nl.setContentsMargins(12, 10, 12, 10)
        nl.addWidget(QLabel("Investigator Notes"))
        self.notes_edit = QTextEdit()
        self.notes_edit.setPlaceholderText("Compile your findings here...")
        self.notes_edit.setStyleSheet(f"""
            QTextEdit {{
                background:{Colors.BG_SURFACE};
                border:none;
                border-radius:6px;
                color:{Colors.TEXT_PRIMARY};
                font-size:12px;
                padding:8px;
            }}
        """)
        nl.addWidget(self.notes_edit, 1)
        save_btn = QPushButton("Save Notes")
        save_btn.setFixedHeight(28)
        save_btn.setStyleSheet(f"background:{Colors.ACCENT}; color:white; border:none; border-radius:5px; padding:0 12px; font-size:11px;")
        save_btn.clicked.connect(self._save_notes)
        nl.addWidget(save_btn)
        content_row.addWidget(notes_frame, 1)

        layout.addLayout(content_row, 1)
        return widget

    # ═══════════════════════════════════════════
    # Public API
    # ═══════════════════════════════════════════

    def build_profile_from_search(self, target: str, results: list):
        self.current_profile.setdefault("target", target)
        self.current_profile["results"] = results
        breaches = [r for r in results if "breach" in r.get("source", "").lower() and r.get("status") == "found"]
        risk = min(100, len(breaches) * 20 + sum(1 for r in results if r.get("status") == "found") * 2)
        self.risk_bar.setValue(risk)
        self.target_label.setText(f"Target: {target}")
        self.name_label.setText(target[:50])

        timeline = ""
        for r in results:
            if r.get("status") in ("found", "candidate"):
                timeline += f"• {r.get('source', '?')} — {r.get('title', '')}\n"
        self.timeline_text.setPlainText(timeline or "No events found.")

    def set_profile(self, profile: dict):
        self.current_profile = profile
        name = profile.get("name") or profile.get("target") or "Unknown"
        self.name_label.setText(name[:50])
        self.target_label.setText(f"Target: {profile.get('target', 'N/A')}")
        self.risk_bar.setValue(profile.get("risk_score", 0))

    # ═══════════════════════════════════════════
    # Internal
    # ═══════════════════════════════════════════

    def _upload_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select Image", "", "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if path:
            pix = QPixmap(path).scaled(76, 76, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self._image_label.setPixmap(pix)
            self._image_label.setText("")
            self.current_profile["reference_image"] = path

    def _run_deep_search(self):
        # A running search means the button acts as a Stop control.
        if self._deep_running:
            self.deep_search_stop_requested.emit()
            return

        name_en = self.inp_name_en.text().strip()
        name_ar = self.inp_name_ar.text().strip()
        phones = self._phones.get_values()
        emails = self._emails.get_values()
        usernames = self._usernames.get_values()
        addresses = self._addresses_en.get_values() + self._addresses_ar.get_values()

        if not any([name_en, name_ar, phones, emails, usernames]):
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Missing Data", "Please enter at least a name, email, username, or phone.")
            return

        target = name_en or name_ar or (emails[0] if emails else (phones[0] if phones else "Unknown"))
        self.current_profile = {
            "target": target,
            "name_en": name_en,
            "name_ar": name_ar,
            "phones": phones,
            "emails": emails,
            "usernames": usernames,
            "addresses": addresses,
            "domains": self._domains.get_values(),
            "dob": self.inp_dob.text().strip(),
            "nationality": self.inp_nationality.text().strip(),
            "national_id": self.inp_national_id.text().strip(),
            "employer": self.inp_employer.text().strip(),
            "education": self.inp_education.text().strip(),
            "vehicle": self.inp_vehicle.text().strip(),
            "facebook": self.inp_facebook.text().strip(),
            "instagram": self.inp_instagram.text().strip(),
            "twitter": self.inp_twitter.text().strip(),
            "tiktok": self.inp_tiktok.text().strip(),
            "telegram": self.inp_telegram.text().strip(),
            "linkedin": self.inp_linkedin.text().strip(),
            "reference_image": self.current_profile.get("reference_image"),
        }

        self._deep_results = []
        self._search_progress.setValue(0)
        self._search_progress.setVisible(True)
        self.name_label.setText(target[:50])
        self.target_label.setText("Deep search in progress…")
        self.timeline_text.setPlainText("Launching real OSINT engines…\n")
        self.tabs.setCurrentIndex(1)
        self.set_deep_running(True)
        self.deep_search_requested.emit(dict(self.current_profile))

    # ── Deep search streaming callbacks (driven by MainWindow) ──
    def set_deep_running(self, running: bool):
        self._deep_running = running
        if running:
            self._deep_search_btn.setText("■ Stop Deep Search")
        else:
            self._deep_search_btn.setText("Launch Deep Investigation Search")

    def on_deep_progress(self, current: int, total: int):
        if total > 0:
            self._search_progress.setValue(int(current / total * 100))

    def on_deep_result(self, result: dict):
        self._deep_results.append(result)
        status = result.get("status", "")
        if status in ("found", "candidate", "unknown"):
            label = result.get("deep_search_label", "")
            prefix = f"[{label}] " if label else ""
            self.timeline_text.append(
                f"• {prefix}{result.get('source', '?')} — {result.get('title', '')}"
            )

    def on_deep_finished(self):
        self.set_deep_running(False)
        self._search_progress.setValue(100)
        self.build_profile_from_search(self.current_profile.get("target", ""), self._deep_results)
        found = sum(1 for r in self._deep_results if r.get("status") == "found")
        self.target_label.setText(
            f"Target: {self.current_profile.get('target', 'N/A')} — "
            f"{len(self._deep_results)} results, {found} confirmed"
        )

    def _save_notes(self):
        self.current_profile["notes"] = self.notes_edit.toPlainText()

    def _export_profile(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save Dossier", "dossier.json", "JSON (*.json)")
        if path:
            try:
                Path(path).write_text(json.dumps(self.current_profile, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception as e:
                from PyQt6.QtWidgets import QMessageBox
                QMessageBox.warning(self, "Export Failed", str(e))
