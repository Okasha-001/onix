"""
ONIX — Agents & Models Page
Central AI/ML model registry with training, live status, and pipeline integration.
"""
from __future__ import annotations
import importlib
from dataclasses import dataclass, field
from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QScrollArea,
    QSizePolicy, QSplitter, QTabWidget, QTextEdit, QVBoxLayout, QWidget,
)
from ui.styles.colors import Colors


@dataclass
class ModelSpec:
    name: str
    category: str
    description: str
    module: str
    capabilities: tuple[str, ...]
    trainable: bool = False
    status: str = "idle"
    kind: str = ""      # honest taxonomy: ml/extractor/heuristic/graph/aggregator


MODELS: tuple[ModelSpec, ...] = (
    # ── Facebook ──────────────────────────────────────────
    ModelSpec("Facebook Profile Collector", "Facebook", "Collects public Facebook profile data, friends hints, and page activity into the case lake.",
              "core.agents.collectors.facebook_collector_agent", ("Profile", "Pages", "Activity"), trainable=False),
    ModelSpec("Facebook Post Analyzer", "Facebook", "Analyzes posts, reactions, shares, and mood/sentiment of Facebook activity.",
              "core.ai.sentiment_analyzer", ("Posts", "Reactions", "Mood"), trainable=True),
    ModelSpec("Facebook Engagement Tracker", "Facebook", "Monitors comments, replies, and reaction networks to find close-tie clusters.",
              "core.agents.social_media_agent", ("Comments", "Network", "Clusters"), trainable=False),

    # ── Instagram ─────────────────────────────────────────
    ModelSpec("Instagram Collector", "Instagram", "Collects public Instagram profile, posting frequency, hashtags, and engagement.",
              "core.agents.collectors.instagram_collector_agent", ("Profile", "Hashtags", "Engagement"), trainable=False),
    ModelSpec("Instagram Image Analyzer", "Instagram", "Extracts objects, scenes, and aesthetic/psychological cues from Instagram photos.",
              "core.agents.media.image_psych_agent", ("Images", "Objects", "Mood"), trainable=True),
    ModelSpec("Instagram Place Vision", "Instagram", "Infers locations and landmarks visible in posted images.",
              "core.agents.intelligence.place_vision_agent", ("Places", "Landmarks", "Geo"), trainable=True),

    # ── TikTok ────────────────────────────────────────────
    ModelSpec("TikTok Collector", "TikTok", "Collects public TikTok profile, posting rhythm, and content-type patterns.",
              "core.agents.collectors.tiktok_collector_agent", ("Rhythm", "Content", "Audio"), trainable=False),
    ModelSpec("TikTok Video Analyzer", "TikTok", "Segments TikTok videos into keyframes and extracts on-screen text and scenes.",
              "core.agents.media.video_segment_agent", ("Keyframes", "OCR", "Scenes"), trainable=True),

    # ── YouTube ───────────────────────────────────────────
    ModelSpec("YouTube Channel Intel", "YouTube", "Extracts channel metadata, upload cadence, and audience signals.",
              "core.agents.collectors.youtube_collector_agent", ("Metadata", "Cadence", "Audience"), trainable=False),
    ModelSpec("YouTube Transcript NLP", "YouTube", "Transcribes and runs NLP over video transcripts for topics and entities.",
              "core.agents.intelligence.post_nlp_agent", ("Transcripts", "Topics", "Entities"), trainable=True),

    # ── Telegram ──────────────────────────────────────────
    ModelSpec("Telegram Channel Profiler", "Telegram", "Profiles public Telegram channels: post cadence, themes, and sentiment.",
              "core.agents.intelligence.post_nlp_agent", ("Cadence", "Themes", "Sentiment"), trainable=True),
    ModelSpec("Telegram Media Triage", "Telegram", "Triages images/video shared in channels for objects, text, and places.",
              "core.agents.media.image_psych_agent", ("Images", "OCR", "Places"), trainable=True),

    # ── X / Twitter ───────────────────────────────────────
    ModelSpec("X Activity Profiler", "X / Twitter", "Profiles posting rhythm, hashtags, and engagement on X/Twitter.",
              "core.agents.social_media_agent", ("Rhythm", "Hashtags", "Engagement"), trainable=False),
    ModelSpec("X Sentiment & Topics", "X / Twitter", "Sentiment and topic modeling over a target's tweets/threads.",
              "core.ai.sentiment_analyzer", ("Sentiment", "Topics", "Stance"), trainable=True),

    # ── Identity ──────────────────────────────────────────
    ModelSpec("Face Match Engine", "Identity", "Local perceptual hashing and face correlation across image evidence.",
              "core.agents.media.face_match_agent", ("Face", "Image hash", "Similarity"), trainable=True),
    ModelSpec("Username Correlator", "Identity", "Finds alias reuse, variant patterns, and cross-platform username links.",
              "core.agents.username_correlation_agent", ("Aliases", "Patterns", "Cross-platform"), trainable=False),
    ModelSpec("Stylometry Engine", "Identity", "Matches writing style and punctuation fingerprints across text samples.",
              "core.agents.intelligence.stylometry_engine", ("Text", "Style", "Authorship"), trainable=True),
    ModelSpec("Platform Discovery", "Identity", "Discovers where a handle/name exists across many platforms.",
              "core.agents.intelligence.platform_discovery_agent", ("Discovery", "Handles", "Coverage"), trainable=False),
    ModelSpec("Digital Twin Builder", "Identity", "Aggregates signals into a behavioral digital twin profile.",
              "core.ai.digital_twin", ("Profile", "Behavior", "Risk"), trainable=False),

    # ── Text & NLP ────────────────────────────────────────
    ModelSpec("NER Engine", "Text & NLP", "Named-entity recognition for persons, orgs, and locations in text.",
              "core.ai.ner_engine", ("Persons", "Orgs", "Locations"), trainable=True),
    ModelSpec("Sentiment Analyzer", "Text & NLP", "Document and sentence-level sentiment with confidence.",
              "core.ai.sentiment_analyzer", ("Sentiment", "Emotion", "Polarity"), trainable=True),
    ModelSpec("Keyword Extractor", "Text & NLP", "Extracts salient keywords and phrases from any text corpus.",
              "core.ai.keyword_extractor", ("Keywords", "Phrases", "Topics"), trainable=False),
    ModelSpec("Post/Text Profiler", "Text & NLP", "Profiles writing for tone, intent, and recurring themes.",
              "core.agents.intelligence.post_nlp_agent", ("Tone", "Intent", "Themes"), trainable=True),

    # ── Media & Forensic ──────────────────────────────────
    ModelSpec("OCR Agent", "Media & Forensic", "Optical character recognition on image and document evidence.",
              "core.agents.media.ocr_agent", ("OCR", "Documents", "Text"), trainable=False),
    ModelSpec("Voiceprint Analyzer", "Media & Forensic", "Acoustic fingerprinting and speaker characteristics from audio.",
              "core.agents.media.voice_local_agent", ("Audio", "Speaker", "Fingerprint"), trainable=True),
    ModelSpec("Video Segmenter", "Media & Forensic", "Splits video into shots/keyframes and extracts on-screen content.",
              "core.agents.media.video_segment_agent", ("Keyframes", "Shots", "OCR"), trainable=True),

    # ── Geo & Behavior ────────────────────────────────────
    ModelSpec("Geo Extractor", "Geo & Behavior", "Extracts and resolves places and coordinates from text/results.",
              "core.agents.intelligence.geo_extract_agent", ("Places", "Coords", "Resolve"), trainable=False),
    ModelSpec("Behavioral Profiler", "Geo & Behavior", "Infers behavioral patterns and risk indicators from activity data.",
              "core.ai.behavioral_analyzer", ("Behavior", "Risk", "Patterns"), trainable=True),
    ModelSpec("Pattern Detector", "Geo & Behavior", "Detects recurring temporal/spatial patterns and anomalies.",
              "core.ai.pattern_detector", ("Patterns", "Anomalies", "Cycles"), trainable=True),

    # ── Intelligence ──────────────────────────────────────
    ModelSpec("Cybint Agent", "Intelligence", "Domain, DNS, SSL, WHOIS, and infrastructure intelligence gathering.",
              "core.agents.cybint_agent", ("DNS", "WHOIS", "SSL"), trainable=False),
    ModelSpec("Lead Generation Agent", "Intelligence", "Generates next-step investigation leads from discovered evidence.",
              "core.agents.lead_generation_agent", ("Leads", "Gaps", "Pivots"), trainable=False),
    ModelSpec("Cross-Platform Correlator", "Intelligence", "Links profiles across platforms using shared identifiers.",
              "core.agents.intelligence.cross_platform_correlator", ("Profiles", "Links", "Identity"), trainable=False),
    ModelSpec("Cross-Case Memory", "Intelligence", "Checks new findings against prior cases for overlaps.",
              "core.agents.intelligence.cross_case_agent", ("Overlap", "Memory", "Reuse"), trainable=False),
    ModelSpec("Contradiction Detector", "Intelligence", "Identifies timeline, geo, and identity inconsistencies.",
              "core.agents.contradiction_agent", ("Timeline", "Geo", "Identity"), trainable=False),
    ModelSpec("Egypt Intel Agent", "Intelligence", "Egypt-focused OSINT: carriers, ASN, local sources, and registries.",
              "core.agents.intelligence.egypt_intel_agent", ("Egypt", "Carriers", "Sources"), trainable=False),
    ModelSpec("Dataset Search Agent", "Intelligence", "Searches authorized local datasets for matching records.",
              "core.agents.intelligence.dataset_search_agent", ("Datasets", "Records", "Match"), trainable=False),
    ModelSpec("Risk Engine", "Intelligence", "Computes a prioritized risk/threat score from aggregated signals.",
              "core.ai.risk_engine", ("Risk", "Priority", "Score"), trainable=False),
)

MODEL_CATEGORIES = sorted(set(m.category for m in MODELS))


def _module_ok(module: str) -> bool:
    if not module:
        return False
    try:
        return importlib.util.find_spec(module) is not None
    except Exception:
        # ModuleNotFoundError when a parent package is missing.
        return False


class _StatusBadge(QLabel):
    def __init__(self, text: str, color: str, parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        self._set(text, color)

    def _set(self, text: str, color: str):
        self.setText(text)
        self.setStyleSheet(f"""
            color:{color};
            background:{color}18;
            border:1px solid {color}66;
            border-radius:5px;
            padding:2px 8px;
        """)

    def set_status(self, status: str):
        mapping = {
            "idle": (Colors.TEXT_MUTED, "IDLE"),
            "running": (Colors.ACCENT, "RUNNING"),
            "completed": (Colors.SUCCESS_TEXT, "DONE"),
            "failed": (Colors.DANGER_TEXT, "FAILED"),
            "training": (Colors.WARNING_TEXT, "TRAINING"),
            "ready": (Colors.SUCCESS_TEXT, "READY"),
            "missing": (Colors.DANGER_TEXT, "MISSING"),
        }
        color, label = mapping.get(status.lower(), (Colors.TEXT_MUTED, status.upper()))
        self._set(label, color)


class _ModelCard(QFrame):
    """Card for a single model in the registry."""

    run_clicked = pyqtSignal(str)
    train_clicked = pyqtSignal(str)
    edit_clicked = pyqtSignal(str)

    def __init__(self, spec: ModelSpec, parent=None, available=None,
                 always_runnable: bool = False):
        super().__init__(parent)
        self._spec = spec
        self._available = available if available is not None else _module_ok(spec.module)
        # Analyzer-registry models stay openable even when an optional free
        # dependency is missing — their runner dialog explains what to install.
        self._runnable = self._available or always_runnable
        self.setObjectName("ModelCard")
        self.setStyleSheet(f"""
            QFrame#ModelCard {{
                background:{Colors.BG_SURFACE};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:8px;
            }}
            QFrame#ModelCard:hover {{
                border-color:{Colors.BORDER_DEFAULT};
            }}
        """)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        # Header row
        header = QHBoxLayout()
        name_lbl = QLabel(self._spec.name)
        name_lbl.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        name_lbl.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
        header.addWidget(name_lbl)
        header.addStretch()

        # Honest kind badge (real AI vs heuristic vs extractor vs graph vs rollup)
        if self._spec.kind:
            from ui.widgets.model_runner import KIND_BADGES
            k_text, k_color = KIND_BADGES.get(
                self._spec.kind, (self._spec.kind.upper(), Colors.TEXT_MUTED))
            k_badge = QLabel(k_text)
            k_badge.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
            k_badge.setStyleSheet(f"color:{k_color}; background:{k_color}18; "
                                  f"border:1px solid {k_color}66; border-radius:4px; "
                                  f"padding:1px 6px;")
            header.addWidget(k_badge)

        # Trainable badge
        if self._spec.trainable:
            t_badge = QLabel("Trainable")
            t_badge.setFont(QFont("Segoe UI", 9))
            t_badge.setStyleSheet(f"color:{Colors.INFO_TEXT}; background:{Colors.INFO_BG}; border:1px solid {Colors.INFO}; border-radius:4px; padding:1px 6px;")
            header.addWidget(t_badge)

        self._status_badge = _StatusBadge("READY" if self._available else "MISSING",
                                          Colors.SUCCESS_TEXT if self._available else Colors.DANGER_TEXT)
        header.addWidget(self._status_badge)
        layout.addLayout(header)

        # Description
        desc_lbl = QLabel(self._spec.description)
        desc_lbl.setWordWrap(True)
        desc_lbl.setFont(QFont("Segoe UI", 11))
        desc_lbl.setStyleSheet(f"color:{Colors.TEXT_SECONDARY}; background:transparent;")
        layout.addWidget(desc_lbl)

        # Capabilities chips
        caps_row = QHBoxLayout()
        caps_row.setSpacing(4)
        for cap in self._spec.capabilities[:4]:
            chip = QLabel(cap)
            chip.setFont(QFont("Segoe UI", 9))
            chip.setStyleSheet(f"color:{Colors.ACCENT}; background:{Colors.ACCENT_SUBTLE}; border:1px solid {Colors.ACCENT_BORDER}; border-radius:4px; padding:1px 6px;")
            caps_row.addWidget(chip)
        caps_row.addStretch()
        layout.addLayout(caps_row)

        # Action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        run_btn = QPushButton("▶ Run")
        run_btn.setFixedHeight(26)
        run_btn.setFixedWidth(70)
        run_btn.setFont(QFont("Segoe UI", 10))
        run_btn.setEnabled(self._runnable)
        run_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.ACCENT if self._runnable else Colors.BG_ELEVATED};
                color:{'white' if self._runnable else Colors.TEXT_DISABLED};
                border:none;
                border-radius:5px;
            }}
            QPushButton:hover {{ background:{Colors.SUCCESS_TEXT}; }}
            QPushButton:disabled {{ background:{Colors.BG_ELEVATED}; }}
        """)
        run_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        run_btn.clicked.connect(lambda: self.run_clicked.emit(self._spec.name))
        btn_row.addWidget(run_btn)

        if self._spec.trainable:
            train_btn = QPushButton("Train")
            train_btn.setFixedHeight(26)
            train_btn.setFixedWidth(70)
            train_btn.setFont(QFont("Segoe UI", 10))
            train_btn.setStyleSheet(f"""
                QPushButton {{
                    background:{Colors.BG_ELEVATED};
                    color:{Colors.INFO_TEXT};
                    border:1px solid {Colors.INFO};
                    border-radius:5px;
                }}
                QPushButton:hover {{ background:{Colors.INFO_BG}; }}
            """)
            train_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            train_btn.clicked.connect(lambda: self.train_clicked.emit(self._spec.name))
            btn_row.addWidget(train_btn)

        edit_btn = QPushButton("Edit")
        edit_btn.setFixedHeight(26)
        edit_btn.setFixedWidth(60)
        edit_btn.setFont(QFont("Segoe UI", 10))
        edit_btn.setStyleSheet(f"""
            QPushButton {{
                background:transparent;
                color:{Colors.TEXT_MUTED};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:5px;
            }}
            QPushButton:hover {{ color:{Colors.TEXT_PRIMARY}; border-color:{Colors.BORDER_DEFAULT}; }}
        """)
        edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_btn.clicked.connect(lambda: self.edit_clicked.emit(self._spec.name))
        btn_row.addWidget(edit_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

    def update_status(self, status: str):
        self._status_badge.set_status(status)


class _TrainingDialog(QDialog):
    """Model training dialog with real simple and advanced training modes."""

    model_saved = pyqtSignal(str)

    def __init__(self, model_name: str, parent=None, prefill=None):
        super().__init__(parent)
        self.setWindowTitle(f"Train Model — {model_name}")
        self.setMinimumSize(640, 620)
        self.setStyleSheet(f"background:{Colors.BG_PRIMARY}; color:{Colors.TEXT_PRIMARY};")
        self._worker = None
        self._prefill = prefill
        self._setup_ui(model_name)
        if prefill:
            self._apply_prefill(prefill)

    def _setup_ui(self, model_name: str):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        title = QLabel(f"Configure Training: {model_name}")
        title.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};")
        layout.addWidget(title)

        # Mode tabs
        tabs = QTabWidget()
        tabs.setStyleSheet(f"""
            QTabWidget::pane {{ border:1px solid {Colors.BORDER_DEFAULT}; background:{Colors.BG_SECONDARY}; border-radius:6px; }}
            QTabBar::tab {{ background:{Colors.BG_SURFACE}; color:{Colors.TEXT_MUTED}; padding:8px 16px; font-size:12px; }}
            QTabBar::tab:selected {{ background:{Colors.BG_SECONDARY}; color:{Colors.ACCENT}; border-bottom:2px solid {Colors.ACCENT}; }}
        """)

        # Simple mode
        simple = QWidget()
        sl = QFormLayout(simple)
        sl.setContentsMargins(16, 16, 16, 16)
        sl.setSpacing(12)
        self._model_name_input = QLineEdit(model_name)
        self._model_name_input.setStyleSheet(self._input_style())
        sl.addRow("Model Name:", self._model_name_input)

        self._category_combo = QComboBox()
        self._category_combo.setEditable(True)
        self._category_combo.addItems([*MODEL_CATEGORIES, "Custom"])
        self._category_combo.setCurrentText("Custom")
        self._category_combo.setStyleSheet(self._input_style())
        sl.addRow("Category:", self._category_combo)

        self._simple_path = QLineEdit()
        self._simple_path.setPlaceholderText("Folder of local data (images, text…)")
        self._simple_path.setStyleSheet(self._input_style())
        _browse = QPushButton("Browse…")
        _browse.setStyleSheet(f"background:{Colors.BG_ELEVATED}; color:{Colors.TEXT_SECONDARY}; border:1px solid {Colors.BORDER_DEFAULT}; border-radius:5px; padding:4px 10px;")
        _browse.clicked.connect(self._browse_simple_path)
        _path_row = QHBoxLayout()
        _path_row.setContentsMargins(0, 0, 0, 0)
        _path_row.addWidget(self._simple_path, 1)
        _path_row.addWidget(_browse)
        _path_wrap = QWidget()
        _path_wrap.setLayout(_path_row)
        sl.addRow("Data Folder:", _path_wrap)

        self._data_type_combo = QComboBox()
        self._data_type_combo.addItems([
            "Images — Faces", "Images — Objects", "Images — Places",
            "Text — Arabic", "Text — English", "Audio — Speaker",
            "Video — Activity", "Document — OCR",
        ])
        self._data_type_combo.setStyleSheet(self._input_style())
        sl.addRow("Data Type:", self._data_type_combo)

        self._epochs_input = QLineEdit("10")
        self._epochs_input.setStyleSheet(self._input_style())
        sl.addRow("Epochs:", self._epochs_input)

        self._auto_scan = QPushButton("Auto-scan local data sources")
        self._auto_scan.setFixedHeight(32)
        self._auto_scan.setStyleSheet(f"background:{Colors.ACCENT_SUBTLE}; color:{Colors.ACCENT}; border:1px solid {Colors.ACCENT_BORDER}; border-radius:6px; padding:0 12px;")
        self._auto_scan.clicked.connect(self._autoscan_sources)
        sl.addRow("", self._auto_scan)
        tabs.addTab(simple, "Simple Mode")

        # Advanced mode
        advanced = QWidget()
        al = QVBoxLayout(advanced)
        al.setContentsMargins(16, 16, 16, 16)
        al.setSpacing(10)
        al.addWidget(QLabel("Model Name:"))
        self._adv_name = QLineEdit(model_name)
        self._adv_name.setStyleSheet(self._input_style())
        al.addWidget(self._adv_name)
        al.addWidget(QLabel("Dataset Path:"))
        self._adv_path = QLineEdit()
        self._adv_path.setPlaceholderText("C:\\data\\training_set\\")
        self._adv_path.setStyleSheet(self._input_style())
        al.addWidget(self._adv_path)
        al.addWidget(QLabel("Training Code:"))
        self._adv_code = QTextEdit()
        self._adv_code.setPlaceholderText("# Write your training code here\nimport torch\n...")
        self._adv_code.setStyleSheet(f"""
            QTextEdit {{
                background:{Colors.BG_BASE};
                border:1px solid {Colors.BORDER_DEFAULT};
                border-radius:6px;
                color:{Colors.TEXT_PRIMARY};
                font-family:Consolas,'Cascadia Code',monospace;
                font-size:12px;
                padding:8px;
            }}
        """)
        al.addWidget(self._adv_code, 1)
        tabs.addTab(advanced, "Advanced Mode")
        self._tabs = tabs
        layout.addWidget(tabs, 1)

        # Live training log
        self._log = QTextEdit()
        self._log.setReadOnly(True)
        self._log.setFixedHeight(150)
        self._log.setPlaceholderText("Training output will stream here…")
        self._log.setStyleSheet(f"""
            QTextEdit {{
                background:{Colors.BG_BASE};
                border:1px solid {Colors.BORDER_DEFAULT};
                border-radius:6px;
                color:{Colors.TEXT_SECONDARY};
                font-family:Consolas,'Cascadia Code',monospace;
                font-size:11px;
                padding:6px;
            }}
        """)
        layout.addWidget(self._log)

        # Progress
        self._progress = QProgressBar()
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress.setFixedHeight(8)
        self._progress.setVisible(False)
        self._progress.setStyleSheet(f"""
            QProgressBar {{ background:{Colors.BG_ELEVATED}; border:none; border-radius:4px; text-align:center; color:{Colors.TEXT_MUTED}; font-size:9px; }}
            QProgressBar::chunk {{ background:{Colors.ACCENT}; border-radius:4px; }}
        """)
        layout.addWidget(self._progress)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self._stop_btn = QPushButton("■ Stop")
        self._stop_btn.setEnabled(False)
        self._stop_btn.setStyleSheet(f"background:{Colors.BG_ELEVATED}; color:{Colors.DANGER_TEXT}; border:1px solid {Colors.DANGER_TEXT}66; border-radius:6px; padding:6px 16px;")
        self._stop_btn.clicked.connect(self._stop_training)
        btn_row.addWidget(self._stop_btn)
        self._close_btn = QPushButton("Close")
        self._close_btn.setStyleSheet(f"background:transparent; color:{Colors.TEXT_MUTED}; border:1px solid {Colors.BORDER_DEFAULT}; border-radius:6px; padding:6px 16px;")
        self._close_btn.clicked.connect(self.reject)
        btn_row.addWidget(self._close_btn)
        self._start_btn = QPushButton("▶ Start Training")
        self._start_btn.setStyleSheet(f"background:{Colors.ACCENT}; color:white; border:none; border-radius:6px; padding:6px 16px;")
        self._start_btn.clicked.connect(self._start_training)
        btn_row.addWidget(self._start_btn)
        layout.addLayout(btn_row)

    # ── Prefill (edit existing model) ─────────────────────────
    def _apply_prefill(self, m):
        get = (lambda k: getattr(m, k, "")) if not isinstance(m, dict) else (lambda k: m.get(k, ""))
        self._model_name_input.setText(get("name") or "")
        self._adv_name.setText(get("name") or "")
        if get("category"):
            self._category_combo.setCurrentText(get("category"))
        if get("data_path"):
            self._simple_path.setText(get("data_path"))
            self._adv_path.setText(get("data_path"))
        if get("data_type"):
            idx = self._data_type_combo.findText(get("data_type"))
            if idx >= 0:
                self._data_type_combo.setCurrentIndex(idx)
        if get("code"):
            self._adv_code.setPlainText(get("code"))
            self._tabs.setCurrentIndex(1)

    def _browse_simple_path(self):
        from PyQt6.QtWidgets import QFileDialog
        path = QFileDialog.getExistingDirectory(self, "Select Data Folder")
        if path:
            self._simple_path.setText(path)
            self._adv_path.setText(path)

    def _autoscan_sources(self):
        from pathlib import Path
        candidates = [Path.home() / "Pictures", Path.home() / "Downloads", Path("datasets")]
        for c in candidates:
            if c.exists():
                self._simple_path.setText(str(c))
                self._append_log(f"Auto-selected data folder: {c}")
                return
        self._append_log("No common data folders found — please Browse.")

    # ── Training execution ────────────────────────────────────
    def _build_config(self) -> dict | None:
        advanced = self._tabs.currentIndex() == 1
        if advanced:
            name = self._adv_name.text().strip()
            if not name:
                self._append_log("✗ Model name is required.")
                return None
            if not self._adv_code.toPlainText().strip():
                self._append_log("✗ Advanced mode needs training code.")
                return None
            return {
                "name": name,
                "category": self._category_combo.currentText().strip() or "Custom",
                "mode": "advanced",
                "data_path": self._adv_path.text().strip(),
                "code": self._adv_code.toPlainText(),
            }
        name = self._model_name_input.text().strip()
        if not name:
            self._append_log("✗ Model name is required.")
            return None
        if not self._simple_path.text().strip():
            self._append_log("✗ Please choose a data folder (or use Auto-scan).")
            return None
        return {
            "name": name,
            "category": self._category_combo.currentText().strip() or "Custom",
            "mode": "simple",
            "data_type": self._data_type_combo.currentText(),
            "data_path": self._simple_path.text().strip(),
        }

    def _start_training(self):
        config = self._build_config()
        if not config:
            return
        self._config = config
        self._progress.setVisible(True)
        self._progress.setValue(0)
        self._start_btn.setEnabled(False)
        self._stop_btn.setEnabled(True)
        self._append_log("─" * 40)

        from ui.workers.training_worker import TrainingWorker
        self._worker = TrainingWorker(config)
        self._worker.log.connect(self._append_log)
        self._worker.progress.connect(self._progress.setValue)
        self._worker.finished.connect(self._on_training_finished)
        self._worker.error.connect(lambda e: self._append_log(f"✗ {e.splitlines()[0]}"))
        self._worker.start()

    def _stop_training(self):
        if self._worker:
            self._append_log("Stopping…")
            self._worker.stop()
        self._stop_btn.setEnabled(False)

    def _on_training_finished(self, result: dict):
        self._start_btn.setEnabled(True)
        self._stop_btn.setEnabled(False)
        status = result.get("status", "idle")
        metrics = result.get("metrics") or {}
        if metrics:
            self._append_log("Metrics: " + ", ".join(f"{k}={v}" for k, v in metrics.items()))
        if status == "ready":
            self._append_log("✅ Model trained and saved.")
            self.model_saved.emit(self._config.get("name", ""))
        elif status == "failed":
            self._append_log("❌ Training failed — see log above.")

    def _append_log(self, text: str):
        self._log.append(text)
        sb = self._log.verticalScrollBar()
        sb.setValue(sb.maximum())

    def closeEvent(self, event):
        if self._worker:
            self._worker.stop()
        super().closeEvent(event)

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


class AgentsPage(QWidget):
    swarm_requested = pyqtSignal(str, str)
    pipeline_requested = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._model_cards: dict[str, _ModelCard] = {}
        self._cards_loaded = False
        self._cards_loading = False
        self._setup_ui()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        # ─── Header ────────────────────────────────────
        header = QHBoxLayout()
        title = QLabel("Models & Agents")
        title.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};")
        header.addWidget(title)
        header.addStretch()

        ready = sum(1 for m in MODELS if _module_ok(m.module))
        stat_lbl = QLabel(f"{ready}/{len(MODELS)} modules available")
        stat_lbl.setFont(QFont("Segoe UI", 11))
        stat_lbl.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent;")
        header.addWidget(stat_lbl)

        self._audit_btn = QPushButton("Audit all")
        self._audit_btn.setFixedHeight(32)
        self._audit_btn.setFont(QFont("Segoe UI", 12))
        self._audit_btn.setToolTip("Run every analyzer on its own example and "
                                   "report ok / gated / error — in-app, no CLI")
        self._audit_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.BG_ELEVATED};
                color:{Colors.INFO_TEXT};
                border:1px solid {Colors.INFO};
                border-radius:6px;
                padding:0 14px;
            }}
            QPushButton:hover {{ background:{Colors.INFO_BG}; }}
            QPushButton:disabled {{ color:{Colors.TEXT_DISABLED}; }}
        """)
        self._audit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._audit_btn.clicked.connect(self._run_audit)
        header.addWidget(self._audit_btn)

        add_btn = QPushButton("+ New Model")
        add_btn.setFixedHeight(32)
        add_btn.setFont(QFont("Segoe UI", 12))
        add_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.ACCENT};
                color:white;
                border:none;
                border-radius:6px;
                padding:0 16px;
            }}
            QPushButton:hover {{ background:{Colors.SUCCESS_TEXT}; }}
        """)
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.clicked.connect(self._new_model)
        header.addWidget(add_btn)
        root.addLayout(header)

        # ─── Search + category filter ──────────────────
        filters_row = QHBoxLayout()
        self._search = QLineEdit()
        self._search.setPlaceholderText("Search models...")
        self._search.setFixedHeight(30)
        self._search.setStyleSheet(f"""
            QLineEdit {{
                background:{Colors.BG_SURFACE};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:6px;
                padding:0 12px;
                color:{Colors.TEXT_PRIMARY};
                font-size:12px;
            }}
            QLineEdit:focus {{ border-color:{Colors.BORDER_FOCUS}; }}
        """)
        self._search.textChanged.connect(self._filter_models)
        filters_row.addWidget(self._search, 1)

        self._cat_combo = QComboBox()
        self._cat_combo.addItem("All Categories")
        for cat in MODEL_CATEGORIES:
            self._cat_combo.addItem(cat)
        self._cat_combo.setFixedHeight(30)
        self._cat_combo.setFixedWidth(160)
        self._cat_combo.setStyleSheet(f"""
            QComboBox {{
                background:{Colors.BG_SURFACE};
                color:{Colors.TEXT_SECONDARY};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:6px;
                padding:0 10px;
                font-size:12px;
            }}
        """)
        self._cat_combo.currentTextChanged.connect(self._filter_models)
        filters_row.addWidget(self._cat_combo)
        root.addLayout(filters_row)

        # ─── Main layout: cards + swarm control ────────
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        # Left: model cards scroll area
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setStyleSheet("QScrollArea { border:none; background:transparent; }")
        self._cards_widget = QWidget()
        self._cards_widget.setStyleSheet("background:transparent;")
        self._cards_layout = QVBoxLayout(self._cards_widget)
        self._cards_layout.setContentsMargins(0, 0, 8, 0)
        self._cards_layout.setSpacing(8)
        self._scroll.setWidget(self._cards_widget)
        splitter.addWidget(self._scroll)

        # Right: swarm control + runtime
        right = QWidget()
        right.setFixedWidth(320)
        right.setStyleSheet(f"background:{Colors.BG_SECONDARY}; border:1px solid {Colors.BORDER_SUBTLE}; border-radius:8px;")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(14, 14, 14, 14)
        rl.setSpacing(12)

        swarm_title = QLabel("Swarm Control")
        swarm_title.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        swarm_title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
        rl.addWidget(swarm_title)

        self._query_input = QLineEdit()
        self._query_input.setPlaceholderText("Target query...")
        self._query_input.setFixedHeight(32)
        self._query_input.setStyleSheet(f"""
            QLineEdit {{
                background:{Colors.BG_SURFACE};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:6px;
                padding:0 10px;
                color:{Colors.TEXT_PRIMARY};
                font-size:12px;
            }}
        """)
        rl.addWidget(self._query_input)

        self._mode_combo = QComboBox()
        self._mode_combo.addItems([
            "General Investigation", "Cyber Threat Intel",
            "Identity Verification", "Social Media Deep Dive",
            "Financial Fraud", "Missing Person",
        ])
        self._mode_combo.setFixedHeight(30)
        self._mode_combo.setStyleSheet(f"""
            QComboBox {{
                background:{Colors.BG_SURFACE};
                color:{Colors.TEXT_SECONDARY};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:6px;
                padding:0 8px;
                font-size:12px;
            }}
        """)
        rl.addWidget(self._mode_combo)

        self._launch_btn = QPushButton("▶ Launch Swarm")
        self._launch_btn.setFixedHeight(36)
        self._launch_btn.setFont(QFont("Segoe UI", 12, QFont.Weight.Medium))
        self._launch_btn.setStyleSheet(f"""
            QPushButton {{
                background:{Colors.ACCENT};
                color:white;
                border:none;
                border-radius:6px;
            }}
            QPushButton:hover {{ background:{Colors.SUCCESS_TEXT}; }}
        """)
        self._launch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._launch_btn.clicked.connect(self._on_launch)
        rl.addWidget(self._launch_btn)

        # Pipeline status
        self._pipeline_status_label = QLabel("Ready")
        self._pipeline_status_label.setFont(QFont("Segoe UI", 11))
        self._pipeline_status_label.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent;")
        rl.addWidget(self._pipeline_status_label)

        # Progress bars
        for i, stage in enumerate(("Cybint", "Social", "Contradiction", "Leads")):
            bar_row = QHBoxLayout()
            lbl = QLabel(stage)
            lbl.setFont(QFont("Segoe UI", 10))
            lbl.setFixedWidth(80)
            lbl.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent;")
            bar_row.addWidget(lbl)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(0)
            bar.setFixedHeight(5)
            bar.setStyleSheet(f"""
                QProgressBar {{ background:{Colors.BG_ELEVATED}; border:none; border-radius:2px; }}
                QProgressBar::chunk {{ background:{Colors.ACCENT}; border-radius:2px; }}
            """)
            bar_row.addWidget(bar)
            rl.addLayout(bar_row)
            if not hasattr(self, '_stage_bars'):
                self._stage_bars = []
            self._stage_bars.append(bar)

        # Runtime output
        self._results_area = QTextEdit()
        self._results_area.setReadOnly(True)
        self._results_area.setStyleSheet(f"""
            QTextEdit {{
                background:{Colors.BG_BASE};
                border:1px solid {Colors.BORDER_SUBTLE};
                border-radius:6px;
                color:{Colors.TEXT_SECONDARY};
                font-family:Consolas,monospace;
                font-size:11px;
                padding:8px;
            }}
        """)
        rl.addWidget(self._results_area, 1)

        splitter.addWidget(right)
        root.addWidget(splitter, 1)

        self._show_cards_placeholder("Open this page to load the model registry.")

    def _build_cards(self):
        self._cards_loading = True
        while self._cards_layout.count():
            item = self._cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._model_cards.clear()

        cat_filter = self._cat_combo.currentText() if hasattr(self, '_cat_combo') else "All Categories"
        q = self._search.text().lower() if hasattr(self, '_search') else ""

        # Group by category
        from collections import defaultdict
        categories: dict[str, list[ModelSpec]] = defaultdict(list)
        for m in MODELS:
            if cat_filter != "All Categories" and m.category != cat_filter:
                continue
            if q and q not in m.name.lower() and q not in m.description.lower():
                continue
            categories[m.category].append(m)

        for category in MODEL_CATEGORIES:
            if category not in categories:
                continue
            cat_lbl = QLabel(category.upper())
            cat_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
            cat_lbl.setStyleSheet(f"color:{Colors.TEXT_DISABLED}; background:transparent; letter-spacing:0.08em; padding:8px 0 4px 0;")
            self._cards_layout.addWidget(cat_lbl)

            for spec in categories[category]:
                # Honesty: these built-ins are multi-step agents, not models.
                spec.kind = spec.kind or "agent"
                card = _ModelCard(spec)
                card.run_clicked.connect(self._on_run_model)
                card.train_clicked.connect(self._on_train_model)
                card.edit_clicked.connect(self._on_edit_model)
                self._model_cards[spec.name] = card
                self._cards_layout.addWidget(card)

        self._build_user_cards(cat_filter, q)
        self._build_analyzer_cards(cat_filter, q)
        self._cards_layout.addStretch()
        self._cards_loaded = True
        self._cards_loading = False

    def _show_cards_placeholder(self, text: str):
        while self._cards_layout.count():
            item = self._cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        placeholder = QLabel(text)
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        placeholder.setFont(QFont("Segoe UI", 12))
        placeholder.setStyleSheet(f"""
            color:{Colors.TEXT_MUTED};
            background:{Colors.BG_SECONDARY};
            border:1px dashed {Colors.BORDER_DEFAULT};
            border-radius:8px;
            padding:24px;
        """)
        self._cards_layout.addWidget(placeholder)
        self._cards_layout.addStretch()

    def _ensure_cards_loaded(self):
        if self._cards_loading:
            return
        self._build_cards()

    def _build_analyzer_cards(self, cat_filter: str, q: str):
        """Render the live analyzer-model registry (core/ai/analyzers)."""
        try:
            from core.ai.analyzers import AnalyzerRegistry
            models = AnalyzerRegistry.list_models()
        except Exception:
            return
        shown = []
        for m in models:
            task = m.get("task", "analysis")
            if cat_filter != "All Categories" and cat_filter.lower() != task.lower():
                continue
            if q and q not in m["name"].lower() and q not in m["id"].lower():
                continue
            shown.append(m)
        if not shown:
            return

        header = QLabel(f"ANALYZER MODELS ({len(models)})")
        header.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        header.setStyleSheet(f"color:{Colors.INFO}; background:transparent; letter-spacing:0.08em; padding:8px 0 4px 0;")
        self._cards_layout.addWidget(header)

        from core.ai.analyzers.model_inputs import input_spec_for, INPUT_KINDS

        self._analyzer_by_name = getattr(self, "_analyzer_by_name", {})
        self._analyzer_meta = getattr(self, "_analyzer_meta", {})
        for m in shown:
            self._analyzer_by_name[m["name"]] = m["id"]
            self._analyzer_meta[m["name"]] = m
            requires = m.get("requires") or []
            ispec = input_spec_for(m["id"])
            in_label = INPUT_KINDS.get(ispec.kind, {}).get("en", ispec.kind)
            caps = (f"in: {in_label}",) + tuple(requires[:3])
            desc = (f"task: {m.get('task', 'analysis')}"
                    + (f" · needs: {', '.join(requires)}" if requires else " · fully local")
                    + (" · 🌐 live" if ispec.network else ""))
            spec = ModelSpec(m["name"], m.get("task", "analysis"), desc, "", caps,
                             trainable=False,
                             status="ready" if m.get("available") else "needs install",
                             kind=m.get("kind", ""))
            card = _ModelCard(spec, available=bool(m.get("available")),
                              always_runnable=True)
            card.run_clicked.connect(self._on_run_model)
            self._model_cards[m["name"]] = card
            self._cards_layout.addWidget(card)

    def _build_user_cards(self, cat_filter: str, q: str):
        """Render the investigator's own trained/created models from the store."""
        try:
            from core.ai.model_trainer import UserModelStore
            user_models = UserModelStore.list()
        except Exception:
            user_models = []
        if not user_models:
            return

        shown = []
        for um in user_models:
            category = um.category or "Custom"
            if cat_filter != "All Categories" and category != cat_filter:
                continue
            if q and q not in um.name.lower() and q not in (um.description or "").lower():
                continue
            shown.append(um)
        if not shown:
            return

        header = QLabel("MY MODELS")
        header.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        header.setStyleSheet(f"color:{Colors.ACCENT}; background:transparent; letter-spacing:0.08em; padding:8px 0 4px 0;")
        self._cards_layout.addWidget(header)

        for um in shown:
            caps = tuple(str(k) for k in (um.metrics or {}).keys())[:4] or (um.data_type or "Custom",)
            desc = um.description or (
                f"{um.mode.title()} model · {um.data_type or 'custom data'}"
                + (f" · {um.runtime_seconds}s" if um.runtime_seconds else "")
            )
            spec = ModelSpec(um.name, um.category or "Custom", desc, "", caps,
                             trainable=True, status=um.status)
            card = _ModelCard(spec, available=(um.status != "failed"))
            card.run_clicked.connect(self._on_run_model)
            card.train_clicked.connect(self._on_train_model)
            card.edit_clicked.connect(self._on_edit_model)
            card.update_status(um.status)
            self._model_cards[um.name] = card
            self._cards_layout.addWidget(card)

    def _filter_models(self):
        if not self._cards_loaded:
            self._ensure_cards_loaded()
            return
        self._build_cards()

    # ═══════════════════════════════════════════
    # Public API (used by MainWindow)
    # ═══════════════════════════════════════════

    def update_agent_status(self, agent_name: str, status: str):
        card = self._model_cards.get(agent_name)
        if card:
            card.update_status(status)

    def update_progress(self, stage: int, pct: float):
        if hasattr(self, '_stage_bars') and 0 <= stage < len(self._stage_bars):
            self._stage_bars[stage].setValue(int(pct))

    def set_pipeline_status(self, status: str, color: str = None):
        self._pipeline_status_label.setText(status)
        if color:
            self._pipeline_status_label.setStyleSheet(f"color:{color}; background:transparent;")

    def set_results(self, text: str):
        self._results_area.setPlainText(text)

    def append_results(self, text: str):
        self._results_area.append(text)

    def set_target_query(self, query: str):
        self._query_input.setText(query)

    # ═══════════════════════════════════════════
    # Internal
    # ═══════════════════════════════════════════

    def _on_launch(self):
        query = self._query_input.text().strip()
        if not query:
            return
        mode = self._mode_combo.currentText()
        self.swarm_requested.emit(query, mode)

    def _run_audit(self):
        """In-app model audit: every analyzer executed on its declared example
        on a background thread — the honest works/gated/error verdict without
        touching a terminal."""
        self._audit_btn.setEnabled(False)
        self.append_results("[audit] running all models on their own examples…")

        def job():
            from core.ai.analyzers.model_audit import (
                audit_models, summarize_audit, write_audit_markdown)
            rows = audit_models()
            return {"rows": rows, "summary": summarize_audit(rows),
                    "path": write_audit_markdown(rows)}

        from ui.widgets.model_runner import FnWorker
        self._audit_worker = FnWorker(job, self)
        self._audit_worker.done.connect(self._audit_done)
        self._audit_worker.failed.connect(
            lambda e: (self.append_results(f"[audit] failed: {e}"),
                       self._audit_btn.setEnabled(True)))
        self._audit_worker.start()

    def _audit_done(self, out: dict):
        self._audit_btn.setEnabled(True)
        s = out.get("summary") or {}
        verdicts = ", ".join(f"{k}: {v}" for k, v in
                             sorted((s.get("by_verdict") or {}).items()))
        self.append_results(f"[audit] {s.get('total', 0)} models — {verdicts}")
        for r in out.get("rows") or []:
            if r.get("verdict") in ("error", "weak"):
                self.append_results(f"  !! {r['verdict'].upper()} {r['id']} — {r['detail']}")
        for r in out.get("rows") or []:
            if r.get("verdict") == "gated":
                self.append_results(f"  🔒 {r['id']} — {r['detail'][:70]}")
        self.append_results(f"[audit] full report saved: {out.get('path')}")

    def _on_run_model(self, model_name: str):
        # Analyzer-registry models open their own runner dialog: the form is
        # generated from the model's InputSpec (file picker for images, two
        # fields for compares, JSON for results models…) and the run happens
        # on a background thread — heavy real-AI models included.
        meta = getattr(self, "_analyzer_meta", {}).get(model_name)
        if meta:
            from ui.widgets.model_runner import ModelRunnerDialog
            ModelRunnerDialog(meta, self).exec()
            return

        user_model = self._get_user_model(model_name)
        if user_model:
            metrics = ", ".join(f"{k}={v}" for k, v in (user_model.metrics or {}).items())
            self.append_results(
                f"[{model_name}] status={user_model.status} · {user_model.mode} · "
                f"artifact={user_model.artifact_path or 'n/a'}"
                + (f"\n  metrics: {metrics}" if metrics else "")
            )
            return
        query = self._query_input.text().strip() or "test"
        self.pipeline_requested.emit(model_name, query)
        self.append_results(f"[{model_name}] Run requested for: {query}")

    def _on_train_model(self, model_name: str):
        self._open_training_dialog(model_name, self._get_user_model(model_name))

    def _on_edit_model(self, model_name: str):
        prefill = self._get_user_model(model_name)
        if not prefill:
            # Built-in model: seed an editable advanced template under its name.
            prefill = {"name": model_name, "category": self._category_of(model_name)}
        self._open_training_dialog(model_name, prefill)

    def _new_model(self):
        self._open_training_dialog("New Model", None)

    def _open_training_dialog(self, model_name: str, prefill):
        dlg = _TrainingDialog(model_name, self, prefill=prefill)
        dlg.model_saved.connect(self._on_model_saved)
        dlg.exec()

    def _on_model_saved(self, name: str):
        self.append_results(f"[Models] '{name}' saved to your registry.")
        self._build_cards()

    def _get_user_model(self, name: str):
        try:
            from core.ai.model_trainer import UserModelStore
            return UserModelStore.get(name)
        except Exception:
            return None

    def _category_of(self, model_name: str) -> str:
        for m in MODELS:
            if m.name == model_name:
                return m.category
        return "Custom"
