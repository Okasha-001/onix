"""
ONIX — Truth & Media Verification Page
Deepfake analysis, C2PA provenance, and media authenticity dashboard.
"""
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QTextEdit, QProgressBar,
    QFileDialog, QGridLayout
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QColor, QPainter, QPen
from ui.styles.colors import Colors


class TrustScoreGauge(QWidget):
    """Visual gauge showing trust score (0-100)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._score = 0
        self._verdict = "UNKNOWN"
        self.setFixedSize(180, 180)

    def set_score(self, score: int, verdict: str):
        self._score = score
        self._verdict = verdict
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cx, cy = w // 2, h // 2
        radius = min(w, h) // 2 - 15

        # Background arc
        painter.setPen(QPen(QColor(Colors.BORDER_DEFAULT), 8))
        painter.drawArc(cx - radius, cy - radius, radius * 2, radius * 2, 225 * 16, -270 * 16)

        # Score arc
        if self._score >= 70:
            color = QColor(Colors.SUCCESS)
        elif self._score >= 40:
            color = QColor(Colors.WARNING)
        else:
            color = QColor(Colors.ERROR)

        painter.setPen(QPen(color, 8))
        span = int(-270 * (self._score / 100) * 16)
        painter.drawArc(cx - radius, cy - radius, radius * 2, radius * 2, 225 * 16, span)

        # Score text
        painter.setPen(QColor(Colors.TEXT_PRIMARY))
        painter.setFont(QFont("Segoe UI", 28, QFont.Weight.Bold))
        painter.drawText(cx - 30, cy + 5, f"{self._score}")

        # Label
        painter.setFont(QFont("Segoe UI", 9))
        painter.setPen(QColor(Colors.TEXT_MUTED))
        painter.drawText(cx - 25, cy + 25, "Trust Score")

        painter.end()


class TruthPage(QWidget):
    """
    Media Truth & Provenance Verification Page.
    Provides deepfake detection, C2PA verification, and media analysis.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ─── Header topbar ─────────────────────────────────────────────────
        topbar = QWidget()
        topbar.setFixedHeight(52)
        topbar.setStyleSheet(f"background:{Colors.BG_SECONDARY};border-bottom:1px solid {Colors.BORDER_SUBTLE};")
        tlay = QHBoxLayout(topbar)
        tlay.setContentsMargins(20, 0, 20, 0)
        tlay.setSpacing(12)

        title = QLabel("Truth Engine")
        title.setFont(QFont("Segoe UI", 17, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        tlay.addWidget(title)

        c2pa_badge = QLabel("C2PA Ready")
        c2pa_badge.setFont(QFont("Segoe UI", 10))
        c2pa_badge.setStyleSheet(f"color:#8B5CF6;background:#8B5CF622;border:1px solid #8B5CF655;border-radius:6px;padding:4px 12px;")
        tlay.addWidget(c2pa_badge)
        tlay.addStretch()

        # URL input + Analyze button
        from PyQt6.QtWidgets import QLineEdit as _LEdit
        self._url_input = _LEdit()
        self._url_input.setFixedHeight(34)
        self._url_input.setPlaceholderText("Paste media URL to analyze…")
        self._url_input.setStyleSheet(f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;color:{Colors.TEXT_PRIMARY};padding:0 10px;font-size:11px;")
        tlay.addWidget(self._url_input, 1)

        url_btn = QPushButton("Analyze URL")
        url_btn.setFixedHeight(34)
        url_btn.setFont(QFont("Segoe UI", 11))
        url_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        url_btn.setStyleSheet(f"background:{Colors.ACCENT};color:white;border:none;border-radius:6px;padding:0 14px;")
        url_btn.clicked.connect(self._analyze_url)
        tlay.addWidget(url_btn)
        layout.addWidget(topbar)

        content_area = QWidget()
        content_area.setStyleSheet(f"background:{Colors.BG_PRIMARY};")
        content_lay = QVBoxLayout(content_area)
        content_lay.setContentsMargins(24, 16, 24, 16)
        content_lay.setSpacing(16)

        # ─── Upload & Analysis Area ──────────────
        upload_row = QHBoxLayout()

        # Drop zone
        drop_frame = QFrame()
        drop_frame.setFixedHeight(140)
        drop_frame.setStyleSheet(f"""
            QFrame {{
                background: {Colors.BG_SURFACE};
                border: 2px dashed {Colors.BORDER_LIGHT};
                border-radius: 12px;
            }}
            QFrame:hover {{
                border-color: {Colors.ACCENT_CYAN};
                background: rgba(6, 182, 212, 13);
            }}
        """)
        drop_layout = QVBoxLayout(drop_frame)
        drop_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        drop_icon = QLabel("")
        drop_icon.setFont(QFont("Segoe UI", 36))
        drop_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_icon.setStyleSheet("background: transparent;")
        drop_layout.addWidget(drop_icon)

        drop_text = QLabel("Drop media file here or click to browse")
        drop_text.setFont(QFont("Segoe UI", 12))
        drop_text.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; background: transparent;")
        drop_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_layout.addWidget(drop_text)

        drop_sub = QLabel("Supports: JPEG, PNG, WebP, GIF, MP4, MOV")
        drop_sub.setFont(QFont("Segoe UI", 10))
        drop_sub.setStyleSheet(f"color: {Colors.TEXT_MUTED}; background: transparent;")
        drop_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_layout.addWidget(drop_sub)

        # Make the frame clickable
        drop_frame.mousePressEvent = lambda e: self._browse_file()

        upload_row.addWidget(drop_frame, 3)

        # Trust Score Gauge
        self._gauge = TrustScoreGauge()
        upload_row.addWidget(self._gauge, 1)

        content_lay.addLayout(upload_row)

        # ─── Analysis Buttons ────────────────────
        btn_row = QHBoxLayout()
        buttons = [
            ("🔍 Full Analysis", Colors.ACCENT_CYAN),
            ("🖼️ Deepfake Check", Colors.ACCENT_PURPLE),
            ("📋 C2PA Verify", Colors.SUCCESS),
            ("🔬 ELA Analysis", Colors.WARNING),
        ]

        self._analyze_btn = None
        self._analysis_buttons = []
        for text, color in buttons:
            btn = QPushButton(text)
            btn.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
            btn.setFixedHeight(40)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: rgba({','.join(str(int(color.lstrip('#')[i:i+2], 16)) for i in (0, 2, 4))}, 0.15);
                    color: {color};
                    border: 1px solid rgba({','.join(str(int(color.lstrip('#')[i:i+2], 16)) for i in (0, 2, 4))}, 0.3);
                    border-radius: 8px;
                    font-weight: 600;
                    padding: 0 16px;
                }}
                QPushButton:hover {{
                    background: rgba({','.join(str(int(color.lstrip('#')[i:i+2], 16)) for i in (0, 2, 4))}, 0.25);
                }}
            """)
            if "Deepfake" in text:
                btn.clicked.connect(self._browse_deepfake)
            else:
                btn.clicked.connect(self._browse_file)
            btn_row.addWidget(btn)
            self._analysis_buttons.append(btn)
            if not self._analyze_btn:
                self._analyze_btn = btn

        content_lay.addLayout(btn_row)

        # ─── Results Grid ────────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"""
            QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{
                background: {Colors.BG_DARK}; width: 8px; border-radius: 4px;
            }}
            QScrollBar::handle:vertical {{
                background: {Colors.BORDER_LIGHT}; border-radius: 4px; min-height: 20px;
            }}
        """)

        results_widget = QWidget()
        results_grid = QGridLayout(results_widget)
        results_grid.setSpacing(12)

        # Analysis cards
        cards = [
            ("📝 Metadata Analysis", "metadata_card", "EXIF, camera make, GPS, timestamps"),
            ("🔐 C2PA Provenance", "c2pa_card", "Content Credentials & authenticity chain"),
            ("🤖 AI Detection", "ai_card", "AI generation probability & artifacts"),
            ("🔬 Manipulation Check", "manipulation_card", "Error Level Analysis & tampering"),
            ("📊 File Structure", "structure_card", "Binary analysis & anomaly detection"),
            ("🔗 Provenance Chain", "provenance_card", "Origin, editing history, modifications"),
        ]

        self._result_cards = {}
        for i, (card_title, card_id, card_desc) in enumerate(cards):
            card = QFrame()
            card.setStyleSheet(f"""
                QFrame {{
                    background: {Colors.BG_SURFACE};
                    border: 1px solid {Colors.BORDER_DEFAULT};
                    border-radius: 10px;
                    padding: 14px;
                }}
            """)
            card_layout = QVBoxLayout(card)
            card_layout.setSpacing(8)

            ct = QLabel(card_title)
            ct.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
            ct.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent;")
            card_layout.addWidget(ct)

            cd = QLabel(card_desc)
            cd.setFont(QFont("Segoe UI", 10))
            cd.setStyleSheet(f"color: {Colors.TEXT_MUTED}; background: transparent;")
            cd.setWordWrap(True)
            card_layout.addWidget(cd)

            content_label = QLabel("Waiting for analysis...")
            content_label.setFont(QFont("Cascadia Code", 9))
            content_label.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; background: transparent;")
            content_label.setWordWrap(True)
            content_label.setMinimumHeight(60)
            card_layout.addWidget(content_label)

            self._result_cards[card_id] = content_label
            results_grid.addWidget(card, i // 2, i % 2)

        scroll.setWidget(results_widget)
        content_lay.addWidget(scroll, 1)

        layout.addWidget(content_area, 1)

    def _analyze_url(self):
        url = self._url_input.text().strip()
        if not url:
            return
        try:
            from core.security.ssrf_guard import is_safe_url
            ok, why = is_safe_url(url)
            if not ok:
                self._update_card("metadata_card", f"URL blocked (SSRF guard): {why}")
                return
            import tempfile
            import httpx
            r = httpx.get(url, timeout=20, follow_redirects=True,
                          headers={"User-Agent": "ONIX-OSINT/2.0"})
            r.raise_for_status()
            tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
            tmp.write(r.content)
            tmp.close()
            self._analyze_file(tmp.name)
        except Exception as e:
            self._update_card("metadata_card", f"URL download error: {e}")

    def _browse_file(self):
        """Open file browser for media selection."""
        filepath, _ = QFileDialog.getOpenFileName(
            self, "Select Media File", "",
            "Images (*.jpg *.jpeg *.png *.webp *.gif *.bmp *.heic *.avif);;Videos (*.mp4 *.mov *.avi *.mkv);;All Files (*)"
        )
        if filepath:
            self._analyze_file(filepath)

    def _browse_deepfake(self):
        # Multiple images in one go — each gets its own verdict line.
        paths, _ = QFileDialog.getOpenFileNames(
            self, "AI-Image Check (pick one or several)", "",
            "Images (*.jpg *.jpeg *.png *.webp);;All Files (*)"
        )
        if not paths:
            return
        self._reset_cards()
        if len(paths) == 1:
            self._run_deepfake(paths[0])
            return
        summaries = []
        last = None
        for p in paths:
            last = self._run_deepfake(p, quiet=True)
            if last:
                summaries.append(
                    f"{Path(p).name}: {last.get('verdict', '?')} "
                    f"({100 - int(last.get('trust_score', 0))}% AI)")
        if last:
            self._show_deepfake(last)
        if summaries:
            self._update_card("provenance_card",
                              "Batch verdicts:\n" + "\n".join(summaries))

    def _reset_cards(self):
        """New analysis = clean slate (the old page kept showing the previous
        link's verdict under new input)."""
        for card in ("metadata_card", "c2pa_card", "ai_card",
                     "manipulation_card", "structure_card", "provenance_card"):
            self._update_card(card, "—")
        try:
            self._gauge.set_score(0, "ANALYZING…")
        except Exception:
            pass

    def _run_deepfake(self, filepath: str, quiet: bool = False) -> dict | None:
        try:
            from core.intelligence.deepfake_detector import DeepfakeDetector
            if not quiet:
                self._reset_cards()
            result = DeepfakeDetector().analyze_image(filepath)
            if not quiet:
                self._show_deepfake(result)
            return result
        except Exception as exc:
            self._update_card("ai_card", f"Deepfake error: {exc}")
            return None

    def _show_deepfake(self, result: dict):
        score = int(result.get("trust_score", 0))
        verdict = result.get("verdict", "UNKNOWN")
        self._gauge.set_score(score, verdict)
        prov = result.get("ai_provenance") or {}
        lines = [f"Verdict: {verdict}",
                 f"AI probability: {result.get('deepfake_probability', 0)}%  ·  "
                 f"Trust: {score}%",
                 f"Engine: {prov.get('inference_source', '?')} "
                 f"({prov.get('model_name', '')})"]
        reasons = result.get("reasons") or []
        if reasons:
            lines.append("")
            lines.append("WHY — evidence behind the number:")
            lines += [f"  • {r}" for r in reasons[:8]]
        self._update_card("ai_card", "\n".join(lines))
        checks = []
        for name, check in (result.get("checks") or {}).items():
            if isinstance(check, dict) and check.get("score") is not None:
                checks.append(f"{name}: {check['score']:.0f}")
        if checks:
            self._update_card("manipulation_card",
                              "Forensic checks (0=clean, 100=suspect):\n"
                              + "\n".join(checks))

    def _analyze_file(self, filepath: str):
        """Run truth engine analysis on the selected file."""
        try:
            self._reset_cards()
            from core.intelligence.truth_engine import TruthEngine
            engine = TruthEngine()
            result = engine.verify_media(filepath)

            # Update gauge
            self._gauge.set_score(result.get("trust_score", 0), result.get("verdict", ""))

            # Update analysis cards
            checks = result.get("checks", {})

            meta = checks.get("metadata", {})
            self._update_card("metadata_card", self._format_metadata(meta))

            c2pa = checks.get("c2pa", {})
            self._update_card("c2pa_card", self._format_c2pa(c2pa))

            ai = checks.get("ai_detection", {})
            self._update_card("ai_card", self._format_ai(ai))

            manip = checks.get("manipulation", {})
            self._update_card("manipulation_card", self._format_manipulation(manip))

            structure = checks.get("file_structure", {})
            self._update_card("structure_card", self._format_structure(structure))

            provenance = result.get("provenance", {})
            self._update_card("provenance_card", self._format_provenance(provenance))

        except Exception as e:
            self._update_card("metadata_card", f"Error: {str(e)}")

    def _update_card(self, card_id: str, text: str):
        if card_id in self._result_cards:
            self._result_cards[card_id].setText(text)

    def _format_metadata(self, meta: dict) -> str:
        lines = []
        if meta.get("has_exif"):
            lines.append("✓ EXIF data present")
        else:
            lines.append("✗ No EXIF data")
        if meta.get("camera_make"):
            lines.append(f"Camera: {meta['camera_make']} {meta.get('camera_model', '')}")
        if meta.get("software"):
            lines.append(f"Software: {meta['software']}")
        if meta.get("datetime_original"):
            lines.append(f"Date: {meta['datetime_original']}")
        if meta.get("gps_data"):
            lines.append("📍 GPS data present")
        if meta.get("ai_signatures_found"):
            lines.append(f"⚠ AI signatures: {', '.join(meta['ai_signatures_found'])}")
        return "\n".join(lines) if lines else "No metadata found"

    def _format_c2pa(self, c2pa: dict) -> str:
        if c2pa.get("c2pa_present"):
            return "✓ C2PA Content Credentials detected\nAuthenticity chain verified"
        return "✗ No C2PA credentials found\nContent origin unverified"

    def _format_ai(self, ai: dict) -> str:
        prob = ai.get("ai_probability", 0)
        lines = [f"AI Probability: {prob:.1f}%"]
        for ind in ai.get("indicators", []):
            lines.append(f"• {ind}")
        return "\n".join(lines) if lines else "No AI indicators found"

    def _format_manipulation(self, manip: dict) -> str:
        prob = manip.get("manipulation_probability", 0)
        lines = [f"Manipulation Probability: {prob:.1f}%"]
        if manip.get("ela_performed"):
            stats = manip.get("ela_stats", {})
            lines.append(f"ELA: avg={stats.get('avg_error', 0):.1f}, std={stats.get('std_error', 0):.1f}")
        for ind in manip.get("indicators", []):
            lines.append(f"• {ind}")
        return "\n".join(lines)

    def _format_structure(self, structure: dict) -> str:
        lines = [f"Type: {structure.get('file_type', 'Unknown')}"]
        if structure.get("valid_structure"):
            lines.append("✓ Valid file structure")
        for a in structure.get("anomalies", []):
            lines.append(f"⚠ {a}")
        return "\n".join(lines)

    def _format_provenance(self, prov: dict) -> str:
        lines = [f"Origin: {prov.get('origin', 'Unknown')}"]
        if prov.get("capture_device"):
            lines.append(f"Device: {prov['capture_device']}")
        if prov.get("creation_date"):
            lines.append(f"Created: {prov['creation_date']}")
        if prov.get("editing_software"):
            lines.append(f"Edited in: {', '.join(prov['editing_software'])}")
        if prov.get("modifications_detected"):
            lines.append("⚠ Modifications detected")
        return "\n".join(lines)
