"""
Pipeline Composer — investigator-controlled wiring.

Nothing runs automatically. Build steps, choose input source per step, save, then Run.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QColor
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
    QListWidget, QListWidgetItem, QPushButton, QMessageBox, QSpinBox,
    QCheckBox, QFrame, QTabWidget, QTextEdit, QFileDialog,
)

from ui.styles.colors import Colors

try:
    from core.i18n import tr
except Exception:
    def tr(key: str, **kw) -> str:
        return key


# Actions the investigator can wire (extends over time)
WIREABLE_ACTIONS: list[tuple[str, str]] = [
    ("build_social_candidates", "Social Candidates (slug hints)"),
    ("discover_platform_search", "Platform Search Discovery (TikTok/IG/FB)"),
    ("collect_tiktok", "Collect TikTok Profile → Case Lake"),
    ("collect_facebook", "Collect Facebook → Case Lake"),
    ("collect_instagram", "Collect Instagram → Case Lake"),
    ("collect_youtube", "Collect YouTube → Case Lake"),
    ("collect_github", "Collect GitHub → Case Lake"),
    ("dataset_index_search", "Indexed Dataset Search (SQLite)"),
    ("search_username", "Username Platform Check"),
    ("search_email", "Email Intelligence"),
    ("search_person", "Person Name Search"),
    ("search_phone", "Phone Intelligence"),
    ("search_domain", "Domain Intelligence"),
    ("search_datasets", "Authorized Local Datasets"),
    ("facebook_profile_triage", "Facebook Profile Triage"),
    ("tiktok_profile_triage", "TikTok Profile Triage"),
    ("media_safe_observations", "Safe Visual Observations (image path)"),
    ("image_psych_analyze", "Image Psych Profiler (local)"),
    ("post_nlp_analyze", "Post/Text NLP Profiler"),
    ("video_segment_analyze", "Video Segment Analyzer (local)"),
    ("egypt_phone_intel", "Egypt Phone Intelligence"),
    ("cross_case_check", "Cross-Case Memory Check"),
    ("extract_locations", "Extract Places → Map"),
    ("wikidata_entity", "Wikidata Entity Intel (PEP/accounts)"),
    ("sanctions_screen", "Sanctions / PEP Screening (local)"),
    ("breach_index_check", "Local Breach Index Check"),
    ("free_sources", "Free Keyless Sources Sweep"),
    ("deep_search", "Deep Layered Search (pivot + correlate)"),
    ("analyze_language", "Model: Language Detect"),
    ("analyze_arabic", "Model: Arabic Dialect"),
    ("analyze_tone", "Model: Emoji / Tone"),
    ("analyze_topics", "Model: Topic Keywords"),
    ("analyze_image_content", "Model: CLIP Image Content"),
    ("analyze_faces", "Model: Face Presence"),
    ("analyze_image_meta", "Model: Image EXIF / GPS"),
    ("transcribe_media", "Model: Whisper Transcribe"),
    ("analyze_stylometry", "Model: Stylometry"),
    ("analyze_username", "Model: Username Profiler"),
    ("analyze_crypto", "Model: Crypto Address Detector"),
    ("analyze_url", "Model: URL Reputation"),
    ("analyze_sentiment", "Model: Sentiment"),
    ("analyze_trackers", "Model: Tracking ID Extractor"),
    ("analyze_cidr", "Model: CIDR / IP Range Expander"),
    ("analyze_secrets", "Model: Secret / API Key Finder"),
    ("analyze_jwt", "Model: JWT Decoder"),
    ("analyze_hash_type", "Model: Hash Type Identifier"),
    ("analyze_base64", "Model: Base64 Decoder"),
    ("analyze_egypt_id", "Model: Egyptian National ID Decoder"),
    ("analyze_coordinates", "Model: Coordinate Extractor"),
    ("analyze_typosquat", "Model: Typosquat Generator"),
    ("analyze_handle", "Model: Social Handle Expander"),
    ("analyze_user_agent", "Model: User-Agent Parser"),
    ("analyze_decode", "Model: Multi Decoder"),
    ("analyze_dates", "Model: Date Extractor"),
    ("analyze_ip_class", "Model: IP Classifier"),
    ("analyze_egypt_phone", "Model: Egyptian Phone Analyzer"),
    ("analyze_breach_meta", "Model: Breach Metadata Lookup"),
    ("analyze_default_creds", "Model: Default Credentials Lookup"),
    ("analyze_password", "Model: Common Password Check"),
    ("build_dossier", "Build Full Dossier (HTML)"),
    ("score_threat", "Priority / Threat Score"),
    ("final_report_pack", "Final Report Pack"),
]

INPUT_MODES = [
    ("query", "input_manual"),
    ("previous", "input_previous"),
    ("nota", "input_nota"),
]


class PipelineComposerPage(QWidget):
    pipeline_run_requested = pyqtSignal(str, str)  # pipeline_id, query

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_id: str | None = None
        self._setup_ui()
        self._reload_saved_list()

    def _setup_ui(self):
        """Two clean tabs instead of one over-stuffed column:
        📦 Ready pipelines (pick → preview → run) · 🛠 Custom builder."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 20)
        layout.setSpacing(10)

        head = QHBoxLayout()
        title = QLabel("Pipelines")
        title.setFont(QFont("Segoe UI", 20, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};")
        head.addWidget(title)
        hint = QLabel(tr("no_auto_run"))
        hint.setStyleSheet(f"color:{Colors.TEXT_MUTED};font-size:11px;")
        head.addWidget(hint, 1)
        head.addStretch()
        layout.addLayout(head)

        # shared target — one prominent box used by both tabs
        target_row = QHBoxLayout()
        t_lbl = QLabel("Target:")
        t_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        t_lbl.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};")
        target_row.addWidget(t_lbl)
        self._query_input = QLineEdit()
        self._query_input.setPlaceholderText(
            "URL · @handle · email · phone · path to a video…")
        self._query_input.setFixedHeight(34)
        self._query_input.setStyleSheet(
            f"background:{Colors.BG_SURFACE};border:1px solid "
            f"{Colors.BORDER_DEFAULT};border-radius:6px;"
            f"color:{Colors.TEXT_PRIMARY};padding:0 12px;font-size:13px;")
        target_row.addWidget(self._query_input, 1)
        layout.addLayout(target_row)

        tabs = QTabWidget()
        tabs.setStyleSheet(f"""
            QTabWidget::pane {{ border:1px solid {Colors.BORDER_SUBTLE};
                background:{Colors.BG_SECONDARY}; border-radius:10px; }}
            QTabBar::tab {{ background:transparent; color:{Colors.TEXT_SECONDARY};
                padding:9px 22px; border:none; font-weight:600; }}
            QTabBar::tab:selected {{ color:{Colors.ACCENT};
                border-bottom:2px solid {Colors.ACCENT}; }}
        """)
        tabs.addTab(self._build_templates_tab(), "📦 Ready pipelines")
        tabs.addTab(self._build_builder_tab(), "🛠 Custom builder")
        layout.addWidget(tabs, 1)

    # ── tab 1: ready templates ─────────────────────────────────────────────
    def _build_templates_tab(self) -> QWidget:
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(14, 14, 14, 14)
        row.setSpacing(12)

        self._template_list = QListWidget()
        self._template_list.setStyleSheet(f"""
            QListWidget {{ background:{Colors.BG_BASE}; border:1px solid
                {Colors.BORDER_SUBTLE}; border-radius:8px;
                color:{Colors.TEXT_PRIMARY}; font-size:12px; }}
            QListWidget::item {{ padding:8px 10px;
                border-bottom:1px solid {Colors.BORDER_SUBTLE}; }}
            QListWidget::item:selected {{ background:{Colors.ACCENT_SUBTLE};
                color:{Colors.ACCENT}; }}
        """)
        try:
            from core.intelligence.pipeline_engine import PipelineExecutor
            for t in PipelineExecutor().list_templates():
                item = QListWidgetItem(f"{t['name']}   ·   {t['steps']} steps")
                item.setData(Qt.ItemDataRole.UserRole, t["id"])
                item.setToolTip(t.get("description", ""))
                self._template_list.addItem(item)
        except Exception:
            pass
        self._template_list.currentItemChanged.connect(self._on_template_selected)
        self._template_list.itemDoubleClicked.connect(lambda _i: self._run_template())
        row.addWidget(self._template_list, 1)

        right = QFrame()
        right.setStyleSheet(self._panel_style())
        rl = QVBoxLayout(right)
        rl.setContentsMargins(14, 12, 14, 12)
        rl.setSpacing(8)
        self._template_desc = QLabel("Pick a pipeline from the list — its plan "
                                     "appears here, then hit Run.")
        self._template_desc.setWordWrap(True)
        self._template_desc.setStyleSheet(
            f"color:{Colors.TEXT_SECONDARY};font-size:12px;")
        rl.addWidget(self._template_desc)
        self._template_steps = QTextEdit()
        self._template_steps.setReadOnly(True)
        self._template_steps.setPlaceholderText("Template steps preview…")
        self._template_steps.setStyleSheet(
            f"background:{Colors.BG_BASE};border:1px solid {Colors.BORDER_SUBTLE};"
            f"border-radius:8px;color:{Colors.TEXT_SECONDARY};"
            "font-family:Consolas,monospace;font-size:11px;padding:8px;")
        rl.addWidget(self._template_steps, 1)
        run_tpl_btn = QPushButton("▶ Run this pipeline on the target")
        run_tpl_btn.setFixedHeight(38)
        run_tpl_btn.setStyleSheet(
            f"background:{Colors.ACCENT};color:white;border:none;"
            "border-radius:8px;font-weight:700;font-size:13px;")
        run_tpl_btn.clicked.connect(self._run_template)
        rl.addWidget(run_tpl_btn)

        # live per-stage telemetry cards (Phase 5) — filled as the run streams
        stages_lbl = QLabel("Live stages")
        stages_lbl.setStyleSheet(f"color:{Colors.TEXT_MUTED};font-size:11px;"
                                 "font-weight:600;padding-top:6px;")
        rl.addWidget(stages_lbl)
        self._stage_list = QListWidget()
        self._stage_list.setMaximumHeight(170)
        self._stage_list.setStyleSheet(
            f"QListWidget {{ background:{Colors.BG_BASE};border:1px solid "
            f"{Colors.BORDER_SUBTLE};border-radius:8px;color:{Colors.TEXT_SECONDARY};"
            "font-size:11px;padding:4px; }")
        rl.addWidget(self._stage_list)

        row.addWidget(right, 1)
        return w

    # ── live stage telemetry (driven by main_window pipeline worker) ────────
    def reset_stages(self):
        if hasattr(self, "_stage_list"):
            self._stage_list.clear()

    def show_stage(self, report: dict):
        """Append a per-stage card: status icon, label, runtime, output, confidence."""
        if not hasattr(self, "_stage_list"):
            return
        status = report.get("status", "")
        icon = {"ok": "✅", "empty": "○", "error": "⛔"}.get(status, "•")
        color = {"ok": Colors.SUCCESS_TEXT, "empty": Colors.TEXT_MUTED,
                 "error": Colors.DANGER_TEXT}.get(status, Colors.TEXT_SECONDARY)
        conf = report.get("confidence")
        conf_bit = f" · conf {conf:g}%" if isinstance(conf, (int, float)) else ""
        text = (f"{icon}  {report.get('label', '')}\n"
                f"      {report.get('found_count', 0)}/{report.get('output_count', 0)} "
                f"found · {report.get('runtime_s', 0)}s{conf_bit}")
        item = QListWidgetItem(text)
        item.setForeground(QColor(color))
        self._stage_list.addItem(item)
        self._stage_list.scrollToBottom()

    # ── tab 2: custom builder ──────────────────────────────────────────────
    def _build_builder_tab(self) -> QWidget:
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(14, 14, 14, 14)
        row.setSpacing(12)

        left = QFrame()
        left.setStyleSheet(self._panel_style())
        left_layout = QVBoxLayout(left)
        left_layout.setSpacing(8)

        self._name_input = QLineEdit()
        self._name_input.setPlaceholderText("My investigation flow")
        left_layout.addWidget(self._labeled("Pipeline name", self._name_input))

        self._saved_combo = QComboBox()
        self._saved_combo.currentIndexChanged.connect(self._on_load_selected)
        left_layout.addWidget(self._labeled("Saved pipelines", self._saved_combo))

        self._action_combo = QComboBox()
        for action, label in WIREABLE_ACTIONS:
            self._action_combo.addItem(label, action)
        left_layout.addWidget(self._labeled("Step action", self._action_combo))

        self._input_combo = QComboBox()
        for mode, label_key in INPUT_MODES:
            self._input_combo.addItem(tr(label_key), mode)
        left_layout.addWidget(self._labeled("Step input", self._input_combo))

        seg_row = QHBoxLayout()
        self._seg_seconds = QSpinBox()
        self._seg_seconds.setRange(5, 600)
        self._seg_seconds.setValue(30)
        seg_row.addWidget(self._labeled("Segment seconds (video)", self._seg_seconds))
        self._use_shots = QCheckBox("Use shot boundaries")
        seg_row.addWidget(self._use_shots)
        left_layout.addLayout(seg_row)

        btn_row = QHBoxLayout()
        for text, slot in ((tr("add_step"), self._add_step),
                           (tr("remove_step"), self._remove_step),
                           ("↑", lambda: self._move_step(-1)),
                           ("↓", lambda: self._move_step(1))):
            b = QPushButton(text)
            b.clicked.connect(slot)
            btn_row.addWidget(b)
        left_layout.addLayout(btn_row)

        save_row = QHBoxLayout()
        save_btn = QPushButton(tr("save_pipeline"))
        save_btn.clicked.connect(self._save_pipeline)
        save_row.addWidget(save_btn)
        del_btn = QPushButton("Delete")
        del_btn.clicked.connect(self._delete_pipeline)
        save_row.addWidget(del_btn)
        yaml_btn = QPushButton("Import YAML")
        yaml_btn.clicked.connect(self._import_yaml)
        save_row.addWidget(yaml_btn)
        left_layout.addLayout(save_row)

        run_btn = QPushButton(tr("run_pipeline"))
        run_btn.setFixedHeight(40)
        run_btn.setStyleSheet(
            f"background:{Colors.ACCENT_CYAN};color:{Colors.BG_DARK};"
            "font-weight:bold;border-radius:8px;"
        )
        run_btn.clicked.connect(self._run_pipeline)
        left_layout.addWidget(run_btn)
        left_layout.addStretch()

        right = QFrame()
        right.setStyleSheet(self._panel_style())
        right_layout = QVBoxLayout(right)
        right_layout.addWidget(QLabel("Wired steps (execution order)"))
        self._steps_list = QListWidget()
        right_layout.addWidget(self._steps_list, 1)

        right_layout.addWidget(QLabel("Run debugger (last execution)"))
        self._debug_log = QTextEdit()
        self._debug_log.setReadOnly(True)
        self._debug_log.setMaximumHeight(140)
        self._debug_log.setPlaceholderText("Step traces appear here after Run…")
        right_layout.addWidget(self._debug_log)

        row.addWidget(left, 1)
        row.addWidget(right, 1)
        return w

    def _labeled(self, text: str, widget: QWidget) -> QWidget:
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        lbl = QLabel(text)
        lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        lbl.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};")
        v.addWidget(lbl)
        v.addWidget(widget)
        return box

    @staticmethod
    def _panel_style() -> str:
        return (
            f"QFrame{{background:{Colors.BG_SURFACE};"
            f"border:1px solid {Colors.BORDER_DEFAULT};border-radius:8px;}}"
        )

    def _add_step(self):
        action = self._action_combo.currentData()
        label = self._action_combo.currentText()
        input_mode = self._input_combo.currentData()
        step = {
            "action": action,
            "label": label,
            "input": input_mode,
        }
        if action == "video_segment_analyze":
            step["segment_seconds"] = self._seg_seconds.value()
            step["use_shot_boundaries"] = self._use_shots.isChecked()
        text = f"{len(self._steps_list) + 1}. [{input_mode}] {label}"
        self._steps_list.addItem(QListWidgetItem(text))
        item = self._steps_list.item(self._steps_list.count() - 1)
        item.setData(Qt.ItemDataRole.UserRole, step)

    def _remove_step(self):
        row = self._steps_list.currentRow()
        if row >= 0:
            self._steps_list.takeItem(row)

    def _move_step(self, delta: int):
        row = self._steps_list.currentRow()
        if row < 0:
            return
        new_row = row + delta
        if new_row < 0 or new_row >= self._steps_list.count():
            return
        item = self._steps_list.takeItem(row)
        self._steps_list.insertItem(new_row, item)
        self._steps_list.setCurrentRow(new_row)

    def _collect_steps(self) -> list[dict]:
        steps = []
        for i in range(self._steps_list.count()):
            item = self._steps_list.item(i)
            step = item.data(Qt.ItemDataRole.UserRole)
            if step:
                steps.append(dict(step))
        return steps

    def _save_pipeline(self):
        name = self._name_input.text().strip()
        steps = self._collect_steps()
        if not name:
            QMessageBox.warning(self, tr("save_pipeline"), "Enter a pipeline name.")
            return
        if not steps:
            QMessageBox.warning(self, tr("save_pipeline"), "Add at least one wired step.")
            return
        try:
            from core.pipeline.custom_pipeline_store import save_pipeline
            doc = save_pipeline(name, steps, pipeline_id=self._current_id)
            self._current_id = doc["id"]
            self._reload_saved_list()
            QMessageBox.information(self, tr("save_pipeline"), f"Saved as: {doc['id']}")
        except Exception as exc:
            QMessageBox.warning(self, tr("save_pipeline"), str(exc))

    def _delete_pipeline(self):
        if not self._current_id:
            return
        try:
            from core.pipeline.custom_pipeline_store import delete_pipeline
            delete_pipeline(self._current_id)
            self._current_id = None
            self._steps_list.clear()
            self._reload_saved_list()
        except Exception as exc:
            QMessageBox.warning(self, "Delete", str(exc))

    def _reload_saved_list(self):
        self._saved_combo.blockSignals(True)
        self._saved_combo.clear()
        self._saved_combo.addItem("— New pipeline —", "")
        try:
            from core.pipeline.custom_pipeline_store import list_pipelines
            for doc in list_pipelines():
                self._saved_combo.addItem(doc.get("name", doc["id"]), doc["id"])
        except Exception:
            pass
        self._saved_combo.blockSignals(False)

    def _on_load_selected(self):
        pid = self._saved_combo.currentData()
        if not pid:
            self._current_id = None
            self._steps_list.clear()
            return
        try:
            from core.pipeline.custom_pipeline_store import load_pipeline
            doc = load_pipeline(pid)
            if not doc:
                return
            self._current_id = pid
            self._name_input.setText(doc.get("name", pid))
            self._steps_list.clear()
            for step in doc.get("steps", []):
                text = f"[{step.get('input', 'query')}] {step.get('label', step.get('action'))}"
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, step)
                self._steps_list.addItem(item)
        except Exception:
            pass

    def _import_yaml(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import YAML Pipeline", "", "YAML (*.yaml *.yml);;All Files (*)"
        )
        if not path:
            return
        try:
            from core.pipeline.yaml_pipeline_loader import save_pipeline_as_json_from_yaml
            doc = save_pipeline_as_json_from_yaml(path)
            if not doc:
                QMessageBox.warning(self, "YAML", "Could not load pipeline.")
                return
            self._current_id = doc["id"]
            self._reload_saved_list()
            self._on_load_selected()
            QMessageBox.information(self, "YAML", f"Imported as {doc['id']}")
        except Exception as exc:
            QMessageBox.warning(self, "YAML", str(exc))

    def refresh_debug_log(self, pipeline_id: str):
        try:
            from core.pipeline.pipeline_debug_log import PipelineDebugLog
            entries = PipelineDebugLog.instance().get_run(pipeline_id)
            lines = [
                f"{e.step_index}. [{e.status}] {e.label} — {e.duration_ms}ms ({e.result_count} results)"
                for e in entries
            ]
            self._debug_log.setPlainText("\n".join(lines) or "No trace yet.")
        except Exception as exc:
            self._debug_log.setPlainText(str(exc))

    def _selected_template_id(self) -> str:
        item = self._template_list.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole)) if item else ""

    def _on_template_selected(self, *_args):
        tid = self._selected_template_id()
        if not tid:
            return
        item = self._template_list.currentItem()
        self._template_desc.setText(item.toolTip() or item.text())
        try:
            from core.intelligence.pipeline_engine import PIPELINES
            steps = PIPELINES.get(tid, {}).get("steps", [])
            lines = [f"{i + 1}. {s.get('label', s.get('action', '?'))}"
                     for i, s in enumerate(steps)]
            self._template_steps.setPlainText("\n".join(lines))
        except Exception:
            self._template_steps.setPlainText("")

    def _run_template(self):
        """Run one ready-made template standalone — no composing needed."""
        tid = self._selected_template_id()
        if not tid:
            QMessageBox.information(self, tr("run_pipeline"),
                                    "Choose a pipeline from the list first.")
            return
        query = self._query_input.text().strip()
        if not query:
            QMessageBox.information(self, tr("run_pipeline"),
                                    "Enter the target (URL / handle / email…) "
                                    "in the Target box first.")
            return
        self.pipeline_run_requested.emit(tid, query)

    def _run_pipeline(self):
        if not self._current_id:
            QMessageBox.warning(self, tr("run_pipeline"), "Save the pipeline first.")
            return
        query = self._query_input.text().strip()
        if not query and not any(
            self._steps_list.item(i).data(Qt.ItemDataRole.UserRole).get("input") == "nota"
            for i in range(self._steps_list.count())
            if self._steps_list.item(i)
        ):
            QMessageBox.warning(
                self, tr("run_pipeline"),
                "Enter a target or wire a step to use Pinned Nota input.",
            )
            return
        self.pipeline_run_requested.emit(self._current_id, query)
