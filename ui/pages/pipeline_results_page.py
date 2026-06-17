"""
ONIX — Pipeline Results Dashboard (MK-3)
========================================

The visual surface for the social deep-dive (``core.intelligence.deep_dive`` +
``core.reports.deep_dive_report``). Paste a target (and optionally add photos),
ONIX runs the keyless deep dive on a background thread, then renders the branded
HTML dashboard (stat cards + relationship-strength tree + media intelligence +
interaction patterns + timeline) inside a WebEngine view, with one-click export
to HTML / interactive graph / PDF.

Honest by design: it only displays what the models actually produced. No
WebEngine? It degrades to a readable text summary. A login-walled target or an
un-downloaded CLIP model surfaces as an on-screen note, never fabricated data.
"""
from __future__ import annotations

import os
import re
import tempfile
import webbrowser

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QFrame, QFileDialog, QScrollArea, QGridLayout, QTextBrowser,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont

from ui.styles.colors import Colors

try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    HAS_WEBENGINE = True
except Exception:  # pragma: no cover - WebEngine optional
    HAS_WEBENGINE = False


_CARD_DEFS = [
    ("people_scored", "People scored", "#3B82F6"),
    ("close_ties", "Close ties", "#16A34A"),
    ("comments", "Comments", "#8B5CF6"),
    ("interactions", "Interactions", "#38BDF8"),
    ("photos_analyzed", "Photos", "#F59E0B"),
    ("cars_detected", "Cars", "#EF4444"),
    ("locations", "Locations", "#0EA5E9"),
    ("people_in_photos", "People in photos", "#A855F7"),
]


class _DeepDiveWorker(QThread):
    """Runs the deep dive off the UI thread so the interface never freezes."""
    done = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, target: str, image_paths: list[str]):
        super().__init__()
        self._target = target
        self._images = image_paths

    def run(self):
        try:
            from core.intelligence.deep_dive import compose_deep_dive
            res = compose_deep_dive(self._target, image_paths=self._images)
            self.done.emit(res)
        except Exception as exc:  # pragma: no cover - defensive
            self.failed.emit(str(exc))


class PipelineResultsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._result: dict | None = None
        self._images: list[str] = []
        self._worker: _DeepDiveWorker | None = None
        self.setStyleSheet(f"background:{Colors.BG_PRIMARY};color:{Colors.TEXT_PRIMARY};")
        self._build()

    # ── layout ────────────────────────────────────────────────────────────
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # top bar: title + controls
        top = QFrame()
        top.setStyleSheet(f"background:{Colors.BG_SECONDARY};"
                          f"border-bottom:1px solid {Colors.BORDER_SUBTLE};")
        tl = QVBoxLayout(top)
        tl.setContentsMargins(20, 14, 20, 14)
        tl.setSpacing(10)

        title = QLabel("Pipeline Results — Social Deep Dive")
        title.setFont(QFont("Segoe UI", 17, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        tl.addWidget(title)

        sub = QLabel("Keyless interaction collection → relationship-strength tree → "
                     "media intelligence → branded report. Public data only.")
        sub.setFont(QFont("Segoe UI", 10))
        sub.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
        tl.addWidget(sub)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        self._target = QLineEdit()
        self._target.setPlaceholderText("Target handle (HN / Mastodon / Bluesky / Lemmy) …")
        self._target.setFixedHeight(34)
        self._target.setStyleSheet(
            f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};"
            f"border-radius:6px;color:{Colors.TEXT_PRIMARY};padding:0 10px;")
        self._target.returnPressed.connect(self._run)
        controls.addWidget(self._target, 1)

        self._photos_btn = self._btn("📸 Add photos", Colors.BG_ELEVATED,
                                     Colors.TEXT_SECONDARY, self._pick_photos)
        controls.addWidget(self._photos_btn)
        self._run_btn = self._btn("▶ Run deep dive", Colors.ACCENT, "white", self._run)
        controls.addWidget(self._run_btn)
        tl.addLayout(controls)

        # export row
        exp = QHBoxLayout()
        exp.setSpacing(8)
        self._photos_lbl = QLabel("")
        self._photos_lbl.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;font-size:11px;")
        exp.addWidget(self._photos_lbl)
        exp.addStretch(1)
        self._html_btn = self._btn("⬇ HTML", Colors.BG_ELEVATED, Colors.TEXT_SECONDARY,
                                   lambda: self._export("html"))
        self._graph_btn = self._btn("⬇ Graph", Colors.BG_ELEVATED, Colors.TEXT_SECONDARY,
                                    lambda: self._export("graph"))
        self._pdf_btn = self._btn("⬇ PDF", Colors.BG_ELEVATED, Colors.TEXT_SECONDARY,
                                  lambda: self._export("pdf"))
        for b in (self._html_btn, self._graph_btn, self._pdf_btn):
            b.setEnabled(False)
            exp.addWidget(b)
        tl.addLayout(exp)
        root.addWidget(top)

        # stat cards
        self._cards_wrap = QFrame()
        self._cards_wrap.setStyleSheet(f"background:{Colors.BG_PRIMARY};")
        self._cards = QGridLayout(self._cards_wrap)
        self._cards.setContentsMargins(20, 14, 20, 6)
        self._cards.setSpacing(10)
        self._card_labels: dict[str, QLabel] = {}
        for i, (key, label, color) in enumerate(_CARD_DEFS):
            card, num = self._stat_card(label, color)
            self._card_labels[key] = num
            self._cards.addWidget(card, i // 4, i % 4)
        root.addWidget(self._cards_wrap)

        # main view
        if HAS_WEBENGINE:
            self._view = QWebEngineView()
            self._view.setStyleSheet("background-color: transparent;")
            self._view.setHtml(self._placeholder_html())
            root.addWidget(self._view, 1)
        else:
            self._view = QTextBrowser()
            self._view.setOpenExternalLinks(True)
            self._view.setStyleSheet(
                f"background:{Colors.BG_PRIMARY};color:{Colors.TEXT_SECONDARY};"
                f"border:none;padding:20px;")
            self._view.setHtml("<p>Run a deep dive to see results. (Install "
                               "PyQt6-WebEngine for the full interactive dashboard.)</p>")
            root.addWidget(self._view, 1)

        self._status = QLabel("")
        self._status.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:{Colors.BG_SECONDARY};"
                                   f"padding:6px 20px;border-top:1px solid {Colors.BORDER_SUBTLE};")
        self._status.setVisible(False)
        root.addWidget(self._status)

    def _btn(self, text, bg, fg, slot) -> QPushButton:
        b = QPushButton(text)
        b.setFixedHeight(34)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFont(QFont("Segoe UI", 11))
        border = "none" if bg == Colors.ACCENT else f"1px solid {Colors.BORDER_DEFAULT}"
        b.setStyleSheet(f"background:{bg};color:{fg};border:{border};"
                        f"border-radius:6px;padding:0 14px;")
        b.clicked.connect(slot)
        return b

    def _stat_card(self, label, color):
        card = QFrame()
        card.setStyleSheet(
            f"background:{Colors.BG_SECONDARY};border:1px solid {Colors.BORDER_SUBTLE};"
            f"border-radius:10px;")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(2)
        num = QLabel("—")
        num.setFont(QFont("Segoe UI", 22, QFont.Weight.Bold))
        num.setStyleSheet(f"color:{color};background:transparent;")
        lbl = QLabel(label)
        lbl.setFont(QFont("Segoe UI", 9))
        lbl.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
        lay.addWidget(num)
        lay.addWidget(lbl)
        return card, num

    # ── actions ─────────────────────────────────────────────────────────────
    def _pick_photos(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Add photos for media intelligence", "",
            "Images (*.jpg *.jpeg *.png *.webp);;All files (*)")
        if files:
            self._images = list(files)
            self._photos_lbl.setText(f"{len(files)} photo(s) queued for media analysis")

    def _run(self):
        target = self._target.text().strip()
        if not target:
            self._set_status("Enter a target handle first.")
            return
        if self._worker and self._worker.isRunning():
            return
        self._run_btn.setEnabled(False)
        self._run_btn.setText("⏳ Running…")
        self._set_status(f"Collecting keyless interactions for {target} …")
        self._worker = _DeepDiveWorker(target, self._images)
        self._worker.done.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_done(self, result: dict):
        self._run_btn.setEnabled(True)
        self._run_btn.setText("▶ Run deep dive")
        self.show_result(result)

    def _on_failed(self, msg: str):
        self._run_btn.setEnabled(True)
        self._run_btn.setText("▶ Run deep dive")
        self._set_status(f"Deep dive failed: {msg}")

    def show_result(self, result: dict):
        """Render a deep-dive result (also callable from a finished pipeline)."""
        self._result = result or {}
        stats = self._result.get("stats") or {}
        for key, lbl in self._card_labels.items():
            lbl.setText(str(stats.get(key, 0)))
        from core.reports.deep_dive_report import build_deep_dive_html
        html_doc = build_deep_dive_html(self._result)
        if HAS_WEBENGINE:
            self._view.setHtml(html_doc)
        else:
            self._view.setHtml(html_doc)
        for b in (self._html_btn, self._graph_btn, self._pdf_btn):
            b.setEnabled(True)
        verdict = ("intelligence produced" if self._result.get("status") == "found"
                   else "no public engagement derived")
        self._set_status(f"Done — {verdict} · {self._result.get('duration_sec', 0)}s · "
                         f"{stats.get('people_scored', 0)} people scored.")

    def _export(self, kind: str):
        if not self._result:
            return
        from core.reports.deep_dive_report import write_deep_dive_pack
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(self._result.get("target") or "target"))[:40]
        base = os.path.join(tempfile.gettempdir(), f"onix_deep_dive_{safe}")
        paths = write_deep_dive_pack(self._result, base)
        path = paths.get(kind)
        if path and os.path.isfile(path):
            webbrowser.open(f"file:///{os.path.abspath(path).replace(os.sep, '/')}")
            self._set_status(f"Exported {kind.upper()}: {path}")
        else:
            self._set_status(f"{kind.upper()} export unavailable "
                             "(install fpdf2 for PDF / pyvis for graph).")

    def _set_status(self, text: str):
        self._status.setText(text)
        self._status.setVisible(bool(text))

    # ── static HTML ───────────────────────────────────────────────────────
    def _placeholder_html(self) -> str:
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
          body {{ background:{Colors.BG_PRIMARY}; color:{Colors.TEXT_MUTED};
                  font-family:'Segoe UI',Arial,sans-serif; display:flex;
                  align-items:center; justify-content:center; height:100vh; margin:0; }}
          .box {{ text-align:center; max-width:520px; }}
          h2 {{ color:{Colors.TEXT_SECONDARY}; font-weight:600; }}
        </style></head><body><div class="box">
          <h2>Social Deep Dive</h2>
          <p>Enter a target handle and press <b>Run deep dive</b>. ONIX collects
          public, keyless engagement, scores the relationship-strength tree, runs
          media intelligence on any photos you add, and renders the report here.</p>
        </div></body></html>"""
