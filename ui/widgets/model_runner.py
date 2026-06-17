"""
ONIX — Model Runner Dialog ("افتح الموديل واملاه ويشتغل")
=========================================================

Opens ANY analyzer model as its own small app: the form is generated from the
model's declared InputSpec (``core/ai/analyzers/model_inputs.py``) — a file
picker for image models, two fields for compare models, a JSON area for
results-family models, a username field for the live interaction family — and
the run happens on a background QThread so heavy real-AI models (CLIP, faces,
transformers) never freeze the UI.

The dialog is honest end-to-end: it shows the model's true kind (real AI vs
heuristic vs extractor vs graph vs aggregator), its requirement note in Arabic
and English, and the raw result exactly as the model returned it.
"""
from __future__ import annotations

import json
from typing import Any

from PyQt6.QtCore import Qt, QThread, QTimer, QElapsedTimer, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
    QPushButton, QTextEdit, QVBoxLayout, QWidget,
)

from ui.styles.colors import Colors

# honest kind → badge label + color
KIND_BADGES: dict[str, tuple[str, str]] = {
    "ml":         ("REAL AI", Colors.SUCCESS_TEXT),
    "extractor":  ("EXTRACTOR", Colors.INFO_TEXT),
    "heuristic":  ("HEURISTIC", Colors.WARNING_TEXT),
    "graph":      ("GRAPH ALGO", Colors.ACCENT),
    "aggregator": ("SUMMARY", Colors.TEXT_MUTED),
    "agent":      ("AGENT", Colors.INFO_TEXT),   # multi-step pipeline, not a model
}


class FnWorker(QThread):
    """Run any callable off the UI thread (audit, training, batch runs…)."""
    done = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            self.done.emit(self._fn())
        except Exception as exc:
            self.failed.emit(str(exc))


class ModelRunWorker(QThread):
    """Runs one analyzer off the UI thread."""
    done = pyqtSignal(dict)

    def __init__(self, model_id: str, payload: Any, parent=None):
        super().__init__(parent)
        self._model_id = model_id
        self._payload = payload

    def run(self):
        try:
            from core.ai.analyzers import AnalyzerRegistry
            result = AnalyzerRegistry.run(self._model_id, self._payload)
            self.done.emit(result if isinstance(result, dict) else
                           {"status": "error", "title": "Model returned no result"})
        except Exception as exc:  # registry catches; double safety for the UI
            self.done.emit({"status": "error", "title": "Model crashed",
                            "description": str(exc)})


class ModelRunnerDialog(QDialog):
    """A per-model run-form generated from the model's InputSpec."""

    def __init__(self, model: dict, parent=None):
        """``model``: one entry of ``AnalyzerRegistry.list_models()``."""
        super().__init__(parent)
        from core.ai.analyzers.model_inputs import input_spec_for
        self._model = model
        self._spec = input_spec_for(model["id"])
        self._worker: ModelRunWorker | None = None
        self._inputs: dict[str, QWidget] = {}
        self.setWindowTitle(f"Run Model — {model.get('name') or model['id']}")
        self.setMinimumSize(660, 560)
        self.setStyleSheet(f"background:{Colors.BG_PRIMARY}; color:{Colors.TEXT_PRIMARY};")
        self._setup_ui()

    # ── UI ──────────────────────────────────────────────────────────────
    def _setup_ui(self):
        m, spec = self._model, self._spec
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        # header: name + honest kind badge + availability
        header = QHBoxLayout()
        title = QLabel(m.get("name") or m["id"])
        title.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        header.addWidget(title)
        if m.get("name_ar"):
            ar = QLabel(m["name_ar"])
            ar.setFont(QFont("Segoe UI", 11))
            ar.setStyleSheet(f"color:{Colors.TEXT_MUTED};")
            header.addWidget(ar)
        header.addStretch()
        badge_text, badge_color = KIND_BADGES.get(
            m.get("kind", ""), (str(m.get("kind", "?")).upper(), Colors.TEXT_MUTED))
        badge = QLabel(badge_text)
        badge.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        badge.setStyleSheet(f"color:{badge_color}; background:{badge_color}18;"
                            f"border:1px solid {badge_color}66; border-radius:5px;"
                            f"padding:2px 8px;")
        header.addWidget(badge)
        layout.addLayout(header)

        # task line + requirement note (bilingual)
        task = QLabel(f"task: {m.get('task', 'analysis')}"
                      + (f" · needs: {', '.join(m.get('requires') or [])}"
                         if m.get("requires") else " · fully local"))
        task.setFont(QFont("Segoe UI", 10))
        task.setStyleSheet(f"color:{Colors.TEXT_MUTED};")
        layout.addWidget(task)
        notes = " — ".join(n for n in (spec.note, spec.note_ar) if n)
        if not m.get("available"):
            notes = ("⚠ Optional dependency missing — the run will explain what "
                     "to install (free). " + notes)
        if spec.network:
            notes = "🌐 May query live sources. " + notes
        if notes:
            note_lbl = QLabel(notes)
            note_lbl.setWordWrap(True)
            note_lbl.setFont(QFont("Segoe UI", 10))
            note_lbl.setStyleSheet(
                f"color:{Colors.INFO_TEXT}; background:{Colors.INFO_BG};"
                f"border:1px solid {Colors.INFO}; border-radius:6px; padding:6px 8px;")
            layout.addWidget(note_lbl)

        # the generated input form
        form_box = QWidget()
        form = QVBoxLayout(form_box)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(6)
        self._build_form(form)
        layout.addWidget(form_box)

        # run controls
        btn_row = QHBoxLayout()
        example_btn = QPushButton("Use example")
        example_btn.setStyleSheet(self._ghost_btn())
        example_btn.clicked.connect(self._fill_example)
        btn_row.addWidget(example_btn)
        btn_row.addStretch()
        self._status_lbl = QLabel("")
        self._status_lbl.setFont(QFont("Segoe UI", 10))
        self._status_lbl.setStyleSheet(f"color:{Colors.TEXT_MUTED};")
        btn_row.addWidget(self._status_lbl)
        self._run_btn = QPushButton("▶ Run model")
        self._run_btn.setFixedHeight(32)
        self._run_btn.setStyleSheet(
            f"QPushButton {{ background:{Colors.ACCENT}; color:white; border:none;"
            f" border-radius:6px; padding:0 18px; }}"
            f"QPushButton:disabled {{ background:{Colors.BG_ELEVATED};"
            f" color:{Colors.TEXT_DISABLED}; }}")
        self._run_btn.clicked.connect(self._run)
        btn_row.addWidget(self._run_btn)
        layout.addLayout(btn_row)

        # indeterminate progress bar (shown only while a run is in flight)
        self._progress = QProgressBar()
        self._progress.setFixedHeight(4)
        self._progress.setTextVisible(False)
        self._progress.setRange(0, 0)   # busy/indeterminate
        self._progress.hide()
        self._progress.setStyleSheet(
            f"QProgressBar {{ background:{Colors.BG_ELEVATED}; border:none;"
            f" border-radius:2px; }}"
            f"QProgressBar::chunk {{ background:{Colors.ACCENT}; border-radius:2px; }}")
        layout.addWidget(self._progress)

        # result pane
        self._result = QTextEdit()
        self._result.setReadOnly(True)
        self._result.setPlaceholderText("Result will appear here…")
        self._result.setStyleSheet(
            f"QTextEdit {{ background:{Colors.BG_BASE}; border:1px solid "
            f"{Colors.BORDER_DEFAULT}; border-radius:6px; color:{Colors.TEXT_SECONDARY};"
            f" font-family:Consolas,'Cascadia Code',monospace; font-size:11px;"
            f" padding:8px; }}")
        layout.addWidget(self._result, 1)

    # ── form generation per input kind ──────────────────────────────────
    def _build_form(self, form: QVBoxLayout):
        kind = self._spec.kind
        ph = self._spec.placeholder
        if kind == "line":
            self._inputs["value"] = self._line(form, ph)
        elif kind in ("text", "lines"):
            self._inputs["value"] = self._area(form, ph, height=110)
        elif kind == "two_texts":
            self._inputs["a"] = self._area(form, "Text A…", height=80)
            self._inputs["b"] = self._area(form, "Text B…", height=80)
        elif kind == "image":
            self._inputs["value"] = self._file(form, ph, images=True)
        elif kind == "two_images":
            self._inputs["a"] = self._file(form, "First image…", images=True)
            self._inputs["b"] = self._file(form, "Second image…", images=True)
        elif kind == "audio":
            self._inputs["value"] = self._file(form, ph, images=False)
        elif kind == "results":
            self._inputs["value"] = self._area(
                form, "Paste investigation results JSON — or click 'Use example'…",
                height=150)
        elif kind == "bundle":
            self._inputs["username"] = self._line(
                form, "Username (live collect) — e.g. a HN / Mastodon / Bluesky handle")
            self._inputs["json"] = self._area(
                form, "…or paste a collected interaction bundle JSON (used if filled)",
                height=110)
        elif kind == "qa":
            self._inputs["question"] = self._line(form, "Your question…")
            self._inputs["json"] = self._area(
                form, "Findings JSON to answer from (click 'Use example')…", height=120)
        elif kind == "search":
            self._inputs["query"] = self._line(form, "Search query…")
            self._inputs["corpus"] = self._area(
                form, "Texts to search in (one per line)…", height=110)
        else:  # safe fallback
            self._inputs["value"] = self._area(form, ph, height=110)

    def _line(self, form: QVBoxLayout, ph: str) -> QLineEdit:
        w = QLineEdit()
        w.setPlaceholderText(ph)
        w.setFixedHeight(32)
        w.setStyleSheet(
            f"QLineEdit {{ background:{Colors.BG_SURFACE}; border:1px solid "
            f"{Colors.BORDER_DEFAULT}; border-radius:6px; color:{Colors.TEXT_PRIMARY};"
            f" padding:0 10px; font-size:12px; }}"
            f"QLineEdit:focus {{ border-color:{Colors.BORDER_FOCUS}; }}")
        form.addWidget(w)
        return w

    def _area(self, form: QVBoxLayout, ph: str, height: int) -> QTextEdit:
        w = QTextEdit()
        w.setPlaceholderText(ph)
        w.setFixedHeight(height)
        w.setStyleSheet(
            f"QTextEdit {{ background:{Colors.BG_SURFACE}; border:1px solid "
            f"{Colors.BORDER_DEFAULT}; border-radius:6px; color:{Colors.TEXT_PRIMARY};"
            f" padding:6px; font-size:12px; }}")
        form.addWidget(w)
        return w

    def _file(self, form: QVBoxLayout, ph: str, images: bool) -> QLineEdit:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        path = self._line_for_row(ph)
        browse = QPushButton("Browse…")
        browse.setStyleSheet(self._ghost_btn())
        flt = ("Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)" if images
               else "Audio/Video (*.mp3 *.wav *.m4a *.ogg *.mp4 *.mkv)")

        def pick():
            p, _ = QFileDialog.getOpenFileName(self, "Choose file", "", flt)
            if p:
                path.setText(p)
        browse.clicked.connect(pick)
        row.addWidget(path, 1)
        row.addWidget(browse)
        wrap = QWidget()
        wrap.setLayout(row)
        form.addWidget(wrap)
        return path

    def _line_for_row(self, ph: str) -> QLineEdit:
        w = QLineEdit()
        w.setPlaceholderText(ph)
        w.setFixedHeight(32)
        w.setStyleSheet(
            f"QLineEdit {{ background:{Colors.BG_SURFACE}; border:1px solid "
            f"{Colors.BORDER_DEFAULT}; border-radius:6px; color:{Colors.TEXT_PRIMARY};"
            f" padding:0 10px; font-size:12px; }}")
        return w

    def _ghost_btn(self) -> str:
        return (f"QPushButton {{ background:transparent; color:{Colors.TEXT_MUTED};"
                f" border:1px solid {Colors.BORDER_DEFAULT}; border-radius:6px;"
                f" padding:5px 12px; }}"
                f"QPushButton:hover {{ color:{Colors.TEXT_PRIMARY}; }}")

    # ── example prefill ─────────────────────────────────────────────────
    def _fill_example(self):
        ex = self._spec.example
        kind = self._spec.kind
        if kind in ("line",) and isinstance(ex, str):
            self._inputs["value"].setText(ex)
        elif kind in ("text",) and isinstance(ex, str):
            self._inputs["value"].setPlainText(ex)
        elif kind == "lines" and isinstance(ex, list):
            self._inputs["value"].setPlainText("\n".join(str(x) for x in ex))
        elif kind == "two_texts" and isinstance(ex, dict):
            self._inputs["a"].setPlainText(str(ex.get("a", "")))
            self._inputs["b"].setPlainText(str(ex.get("b", "")))
        elif kind == "results":
            self._inputs["value"].setPlainText(json.dumps(ex, indent=2, ensure_ascii=False))
        elif kind == "bundle":
            self._inputs["json"].setPlainText(json.dumps(ex, indent=2, ensure_ascii=False))
        elif kind == "qa" and isinstance(ex, dict):
            self._inputs["question"].setText(str(ex.get("question", "")))
            self._inputs["json"].setPlainText(
                json.dumps(ex.get("results", []), indent=2, ensure_ascii=False))
        elif kind == "search" and isinstance(ex, dict):
            self._inputs["query"].setText(str(ex.get("query", "")))
            self._inputs["corpus"].setPlainText(
                "\n".join(str(t) for t in ex.get("corpus", [])))
        elif kind in ("image", "two_images", "audio"):
            self._status_lbl.setText("Pick a real file for media models.")

    # ── payload construction ────────────────────────────────────────────
    def collect_payload(self) -> tuple[Any, str]:
        """Build the analyzer payload from the form. Returns (payload, error)."""
        kind = self._spec.kind
        try:
            if kind == "line":
                v = self._inputs["value"].text().strip()
                return (v, "" if v else "Type a value first.")
            if kind == "text":
                v = self._inputs["value"].toPlainText().strip()
                return (v, "" if v else "Type some text first.")
            if kind == "lines":
                lines = [l.strip() for l in
                         self._inputs["value"].toPlainText().splitlines() if l.strip()]
                return (lines, "" if lines else "Add at least one line.")
            if kind == "two_texts":
                a = self._inputs["a"].toPlainText().strip()
                b = self._inputs["b"].toPlainText().strip()
                return ({"a": a, "b": b}, "" if a and b else "Fill both texts.")
            if kind in ("image", "audio"):
                v = self._inputs["value"].text().strip()
                return (v, "" if v else "Choose a file first.")
            if kind == "two_images":
                a = self._inputs["a"].text().strip()
                b = self._inputs["b"].text().strip()
                return ({"a": a, "b": b}, "" if a and b else "Choose both files.")
            if kind == "results":
                raw = self._inputs["value"].toPlainText().strip()
                if not raw:
                    return (None, "Paste results JSON or click 'Use example'.")
                return (json.loads(raw), "")
            if kind == "bundle":
                raw = self._inputs["json"].toPlainText().strip()
                if raw:
                    return (json.loads(raw), "")
                u = self._inputs["username"].text().strip()
                return (u, "" if u else "Type a username or paste a bundle JSON.")
            if kind == "qa":
                q = self._inputs["question"].text().strip()
                if not q:
                    return (None, "Type a question.")
                raw = self._inputs["json"].toPlainText().strip()
                results = json.loads(raw) if raw else []
                return ({"question": q, "results": results}, "")
            if kind == "search":
                q = self._inputs["query"].text().strip()
                corpus = [l.strip() for l in
                          self._inputs["corpus"].toPlainText().splitlines() if l.strip()]
                if not q:
                    return (None, "Type a query.")
                return ({"query": q, "corpus": corpus}, "")
            v = self._inputs["value"].toPlainText().strip()
            return (v, "" if v else "Provide input first.")
        except json.JSONDecodeError as exc:
            return (None, f"Invalid JSON: {exc}")

    # ── status helper ───────────────────────────────────────────────────
    def _set_status(self, text: str, tone: str = "muted"):
        color = {"muted": Colors.TEXT_MUTED, "working": Colors.WARNING_TEXT,
                 "ok": Colors.SUCCESS_TEXT, "danger": Colors.DANGER_TEXT}.get(
                     tone, Colors.TEXT_MUTED)
        self._status_lbl.setStyleSheet(f"color:{color};")
        self._status_lbl.setText(text)

    # ── run ─────────────────────────────────────────────────────────────
    def _run(self):
        payload, err = self.collect_payload()
        if err:
            # Prominent, blocking validation state — the model does NOT run until
            # its inputs are valid (Phase 4: error state, not a quiet grey hint).
            self._set_status(f"⚠ {err}", "danger")
            self._result.setPlainText(f"⚠  This model needs valid input first.\n\n{err}")
            return

        self._last_payload = payload
        self._run_btn.setEnabled(False)
        self._run_btn.setText("▶ Running…")
        self._progress.show()
        # live elapsed-time progress so heavy real-AI models show they're alive
        self._elapsed = QElapsedTimer()
        self._elapsed.start()
        if not hasattr(self, "_tick_timer"):
            self._tick_timer = QTimer(self)
            self._tick_timer.timeout.connect(self._tick_running)
        self._tick_timer.start(100)
        self._tick_running()

        self._worker = ModelRunWorker(self._model["id"], payload, self)
        self._worker.done.connect(self._on_done)
        self._worker.start()

    def _tick_running(self):
        secs = self._elapsed.elapsed() / 1000.0 if hasattr(self, "_elapsed") else 0
        self._set_status(f"⏳ Running… {secs:0.1f}s", "working")

    def _retry(self):
        """Re-run the last valid payload (Phase 4: retry on failure)."""
        if getattr(self, "_last_payload", None) is not None:
            self._run_payload(self._last_payload)
        else:
            self._run()

    def _run_payload(self, payload):
        self._run_btn.setEnabled(False)
        self._run_btn.setText("▶ Running…")
        self._progress.show()
        self._elapsed = QElapsedTimer()
        self._elapsed.start()
        if not hasattr(self, "_tick_timer"):
            self._tick_timer = QTimer(self)
            self._tick_timer.timeout.connect(self._tick_running)
        self._tick_timer.start(100)
        self._tick_running()
        self._worker = ModelRunWorker(self._model["id"], payload, self)
        self._worker.done.connect(self._on_done)
        self._worker.start()

    def _on_done(self, result: dict):
        if hasattr(self, "_tick_timer"):
            self._tick_timer.stop()
        self._progress.hide()
        secs = self._elapsed.elapsed() / 1000.0 if hasattr(self, "_elapsed") else 0
        self._run_btn.setEnabled(True)
        status = str(result.get("status", ""))
        icon = {"found": "✅", "error": "❌", "unknown": "ℹ️",
                "not_found": "➖"}.get(status, "•")

        if status == "error":
            # Failure state + a real Retry affordance.
            self._set_status(f"❌ failed ({secs:0.1f}s) — press Retry", "danger")
            self._run_btn.setText("↻ Retry")
            try:
                self._run_btn.clicked.disconnect()
            except Exception:
                pass
            self._run_btn.clicked.connect(self._retry)
        else:
            self._set_status(f"{icon} {status} · {secs:0.1f}s", "ok")
            self._run_btn.setText("▶ Run model")
            try:
                self._run_btn.clicked.disconnect()
            except Exception:
                pass
            self._run_btn.clicked.connect(self._run)

        pretty = [
            f"{icon} {result.get('title', '')}",
            "",
            str(result.get("description", "")),
        ]
        raw = result.get("raw_data")
        if raw:
            pretty += ["", "— raw_data " + "—" * 30,
                       json.dumps(raw, indent=2, ensure_ascii=False, default=str)]
        self._result.setPlainText("\n".join(pretty))

    def closeEvent(self, event):
        if hasattr(self, "_tick_timer"):
            self._tick_timer.stop()
        if self._worker and self._worker.isRunning():
            self._worker.wait(100)
        super().closeEvent(event)
