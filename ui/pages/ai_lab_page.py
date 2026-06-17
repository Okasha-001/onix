"""
ONIX — AI Lab Page
==================

The home of ONIX's *real* AI: an honest gallery of the genuinely-trained models
(kind == "ml" in the analyzer census) plus a live workbench to run the new
Session-7 capabilities from the GUI:

  * Semantic Search   — embedding similarity over pasted text or collected findings
  * RAG Q&A           — collect findings for a target, ask questions, get cited answers
  * Face Match        — two images → same-person verdict (ArcFace, local)
  * Authorship & Dedup — writing-style match + near-duplicate clusters

Every model run happens on a background QThread; nothing blocks the UI. Models
that need a one-time download (or an optional dependency) say so honestly on
their card instead of pretending to work.
"""
from __future__ import annotations

import importlib.util

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QScrollArea, QSizePolicy, QTabWidget, QTextEdit,
    QVBoxLayout, QWidget,
)

from ui.styles.colors import Colors

_FAMILIES = (
    ("Semantic Intelligence", ("semantic_search", "semantic_dedup", "authorship_match",
                               "semantic_entity_resolution", "rag_qa")),
    ("Neural Language", ("transformer_ner", "zero_shot_threat", "spacy_ner",
                         "sentiment", "comment_sentiment", "camel_arabic_nlp")),
    ("Vision & Faces", ("face_match", "face_profile", "clip_image_tags")),
    ("Speech", ("whisper_transcribe",)),
    ("Trained on Real Data (yours)", ("url_risk_ml", "bot_handle_ml",
                                      "disposable_domain_ml", "spam_text_ml")),
)


# --------------------------------------------------------------------------- #
# Background workers
# --------------------------------------------------------------------------- #
class _ModelWorker(QThread):
    """Run one analyzer (or a callable) off the UI thread."""
    done = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            out = self._fn()
            self.done.emit(out if isinstance(out, dict) else {"result": out})
        except Exception as exc:  # surface, never crash the UI
            self.failed.emit(str(exc))


class _CollectWorker(QThread):
    """Collect live findings for a target via the fast keyless aggregator."""
    done = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, stype: str, query: str, parent=None):
        super().__init__(parent)
        self._stype, self._query = stype, query

    def run(self):
        try:
            from core.collectors.free_source_aggregator import FreeSourceAggregator
            self.done.emit(FreeSourceAggregator().collect(self._stype, self._query, limit=10) or [])
        except Exception as exc:
            self.failed.emit(str(exc))


# --------------------------------------------------------------------------- #
# Readiness probing (honest per-model status, no heavy imports)
# --------------------------------------------------------------------------- #
def _readiness(model: dict) -> tuple[str, str]:
    """(state, detail) where state ∈ ready / download / install."""
    mid = model["id"]
    if not model["available"]:
        return "install", "pip install " + " ".join(model["requires"])
    try:
        if mid in ("semantic_search", "semantic_dedup", "authorship_match",
                   "semantic_entity_resolution", "rag_qa"):
            from core.ai import semantic_engine as se
            return ("ready", se.MODEL_NAME) if se.is_cached() else ("download", se.MODEL_NAME)
        if mid in ("transformer_ner", "zero_shot_threat"):
            import core.ai.analyzers.transformer_analyzers as ta
            name = ta.NER_MODEL if mid == "transformer_ner" else ta.ZEROSHOT_MODEL
            return ("ready", name) if ta._hf_cached(name) else ("download", name)
        if mid in ("face_match", "face_profile"):
            import core.ai.analyzers.face_analyzers as fa
            return ("ready", fa.MODEL_PACK) if fa._is_cached() else ("download", fa.MODEL_PACK)
        if mid == "clip_image_tags":
            from core.ai.analyzers.heavy_analyzers import CLIPImageTagger
            return ("ready", "clip-ViT-B-32") if CLIPImageTagger._is_cached() else ("download", "clip-ViT-B-32")
        if mid == "spacy_ner":
            if importlib.util.find_spec("en_core_web_sm"):
                return "ready", "en_core_web_sm"
            return "download", "python -m spacy download en_core_web_sm"
        if mid in ("url_risk_ml", "bot_handle_ml", "disposable_domain_ml",
                   "spam_text_ml"):
            # read only the meta JSON — joblib.load here would drag sklearn
            # into app startup (this probe used to cost ~4s on its own)
            import json
            import os
            if mid == "url_risk_ml":
                from core.ai.training.url_risk_trainer import meta_path
                mf = meta_path()
            else:
                from core.ai.training.common import artifact_paths
                mf = artifact_paths(mid.removesuffix("_ml"))[1]
            cmd = {"url_risk_ml": "url-risk", "bot_handle_ml": "bot-handle",
                   "disposable_domain_ml": "disposable-domain",
                   "spam_text_ml": "spam-text"}[mid]
            if os.path.isfile(mf):
                with open(mf, encoding="utf-8") as fh:
                    meta = json.load(fh)
                mm = meta.get("metrics", {})
                return "ready", f"trained {meta.get('trained_at', '')[:10]} · acc {mm.get('accuracy')}"
            return "download", f"train it: python -m core.cli train {cmd}"
    except Exception:
        pass
    return "ready", model["task"]


_STATE_STYLE = {
    "ready": (Colors.SUCCESS_TEXT, Colors.SUCCESS_BG, "READY"),
    "download": (Colors.WARNING_TEXT, Colors.WARNING_BG, "NEEDS DOWNLOAD"),
    "install": (Colors.TEXT_MUTED, Colors.BG_SURFACE, "OPTIONAL DEP"),
}


# --------------------------------------------------------------------------- #
# Small styled building blocks
# --------------------------------------------------------------------------- #
def _chip(text: str, fg: str, bg: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"color: {fg}; background: {bg}; border: 1px solid {Colors.BORDER_SUBTLE};"
        "border-radius: 10px; padding: 3px 12px; font-size: 11px; font-weight: 600;")
    return lbl


def _primary_btn(text: str) -> QPushButton:
    btn = QPushButton(text)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setStyleSheet(f"""
        QPushButton {{ background: {Colors.GRADIENT_BUTTON}; color: white; border: none;
                       border-radius: 8px; padding: 9px 22px; font-weight: 700; }}
        QPushButton:hover {{ background: {Colors.GRADIENT_BUTTON_HOVER}; }}
        QPushButton:disabled {{ background: {Colors.BG_SURFACE}; color: {Colors.TEXT_DISABLED}; }}
    """)
    return btn


def _ghost_btn(text: str) -> QPushButton:
    btn = QPushButton(text)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setStyleSheet(f"""
        QPushButton {{ background: transparent; color: {Colors.TEXT_SECONDARY};
                       border: 1px solid {Colors.BORDER_DEFAULT}; border-radius: 8px;
                       padding: 8px 18px; font-weight: 600; }}
        QPushButton:hover {{ color: {Colors.TEXT_PRIMARY}; border-color: {Colors.ACCENT};
                             background: {Colors.ACCENT_SUBTLE}; }}
    """)
    return btn


def _input_css() -> str:
    return (f"background: {Colors.BG_SURFACE}; color: {Colors.TEXT_PRIMARY};"
            f"border: 1px solid {Colors.BORDER_DEFAULT}; border-radius: 8px;"
            "padding: 8px 12px; font-size: 13px;")


def _output_area() -> QTextEdit:
    out = QTextEdit()
    out.setReadOnly(True)
    out.setStyleSheet(
        f"background: {Colors.BG_BASE}; color: {Colors.TEXT_PRIMARY};"
        f"border: 1px solid {Colors.BORDER_SUBTLE}; border-radius: 10px;"
        "padding: 10px; font-family: Consolas, monospace; font-size: 12px;")
    return out


class _ModelCard(QFrame):
    def __init__(self, model: dict, parent=None, on_train=None):
        super().__init__(parent)
        self._model = model
        state, detail = _readiness(model)
        fg, bg, label = _STATE_STYLE[state]
        self.setStyleSheet(f"""
            QFrame {{ background: {Colors.BG_SECONDARY}; border: 1px solid {Colors.BORDER_SUBTLE};
                      border-radius: 12px; }}
            QFrame:hover {{ border-color: {Colors.ACCENT_BORDER}; background: {Colors.BG_SURFACE}; }}
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(6)

        top = QHBoxLayout()
        name = QLabel(model["name"] or model["id"])
        name.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; font-size: 13px; font-weight: 700; border: none;")
        name.setWordWrap(True)
        top.addWidget(name, 1)
        pill = QLabel(label)
        pill.setStyleSheet(f"color: {fg}; background: {bg}; border: none; border-radius: 8px;"
                           "padding: 2px 8px; font-size: 9px; font-weight: 700;")
        top.addWidget(pill, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)

        self._sub = QLabel(f"{model['id']}  ·  {detail}")
        self._sub.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 10px; border: none;")
        self._sub.setWordWrap(True)
        lay.addWidget(self._sub)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        # Every model is runnable straight from its card — opens the generated
        # input form (the dedicated AI page lets you SEE and RUN the real models).
        run_btn = QPushButton("▶ Run")
        run_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        run_btn.setStyleSheet(
            f"QPushButton {{ background: {Colors.ACCENT}; color: white; border: none;"
            " border-radius: 6px; padding: 4px 14px; font-size: 11px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: #4F8FF7; }}")
        run_btn.clicked.connect(self._open_runner)
        btn_row.addWidget(run_btn)

        # In-app training: an untrained local model gets a one-click Train
        # button (datasets auto-download; runs on a background thread).
        self._train_btn = None
        try:
            from core.ai.training.runner import KEY_FOR_ANALYZER
            trainable = model["id"] in KEY_FOR_ANALYZER
        except Exception:
            trainable = False
        if on_train and trainable and state == "download":
            self._train_btn = QPushButton("Train now (in-app)")
            self._train_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._train_btn.setStyleSheet(
                f"QPushButton {{ background: {Colors.ACCENT_SUBTLE}; color: {Colors.ACCENT};"
                f" border: 1px solid {Colors.ACCENT_BORDER}; border-radius: 6px;"
                " padding: 4px 10px; font-size: 11px; font-weight: 600; }"
                f"QPushButton:disabled {{ color: {Colors.TEXT_DISABLED}; }}")
            self._train_btn.clicked.connect(lambda: on_train(model["id"], self))
            btn_row.addWidget(self._train_btn)
        btn_row.addStretch()
        lay.addLayout(btn_row)

    def _open_runner(self):
        from ui.widgets.model_runner import ModelRunnerDialog
        ModelRunnerDialog(self._model, self).exec()

    def set_progress(self, text: str):
        self._sub.setText(text)
        if self._train_btn:
            self._train_btn.setEnabled(False)
            self._train_btn.setText("Training…")


# --------------------------------------------------------------------------- #
# The page
# --------------------------------------------------------------------------- #
class AILabPage(QWidget):
    """Real-AI gallery + live workbench (semantic / RAG / faces)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._workers: list[QThread] = []
        self._findings: list[dict] = []
        self._face_a = ""
        self._face_b = ""
        self._gallery_built = False
        self._setup_ui()

    def showEvent(self, event):
        # The census + model gallery import every analyzer module and read
        # artifact metadata — built on first VISIT, not at app startup
        # (constructing this page eagerly used to cost ~4s of launch time).
        super().showEvent(event)
        if not self._gallery_built:
            self._gallery_built = True
            QTimer.singleShot(0, self._populate_dynamic)

    # ---------------------------------------------------------------- UI --- #
    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_header())

        body = QScrollArea()
        body.setWidgetResizable(True)
        body.setStyleSheet(f"background: {Colors.BG_BASE}; border: none;")
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(28, 22, 28, 28)
        lay.setSpacing(20)

        self._gallery_holder = QWidget()
        holder_lay = QVBoxLayout(self._gallery_holder)
        holder_lay.setContentsMargins(0, 0, 0, 0)
        placeholder = QLabel("Loading the model gallery…")
        placeholder.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 12px;")
        holder_lay.addWidget(placeholder)
        lay.addWidget(self._gallery_holder)
        lay.addWidget(self._build_workbench(), 1)
        body.setWidget(inner)
        root.addWidget(body, 1)

    def _populate_dynamic(self):
        """Census chips + model cards (deferred to first show; also called to
        refresh the gallery after an in-app training run)."""
        if not getattr(self, "_chips_added", False):
            self._chips_added = True
            try:
                from core.ai.analyzers import AnalyzerRegistry
                c = AnalyzerRegistry.census()
                self._chips_layout.addWidget(
                    _chip(f"{c['real_ai']} REAL AI", Colors.SUCCESS_TEXT, Colors.SUCCESS_BG))
                for kind in ("heuristic", "extractor", "graph", "aggregator"):
                    self._chips_layout.addWidget(
                        _chip(f"{c['by_kind'][kind]} {kind}", Colors.TEXT_SECONDARY,
                              Colors.BG_SURFACE))
            except Exception:
                pass
        lay = self._gallery_holder.layout()
        while lay.count():
            item = lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        lay.addWidget(self._build_gallery())

    def _train_model(self, analyzer_id: str, card: "_ModelCard"):
        """One-click in-app training: datasets auto-download + real training on
        a background thread; the gallery refreshes with the new metrics."""
        card.set_progress(f"{analyzer_id} · training on real open data — "
                          "downloading datasets…")

        def job():
            from core.ai.training.runner import KEY_FOR_ANALYZER, train_model
            return train_model(KEY_FOR_ANALYZER[analyzer_id], log=lambda m: None)

        worker = _ModelWorker(job, self)
        worker.done.connect(lambda meta: self._populate_dynamic())
        worker.failed.connect(
            lambda e: card.set_progress(f"{analyzer_id} · training failed: {e[:90]}"))
        self._track(worker)

    def _build_header(self) -> QWidget:
        header = QWidget()
        header.setStyleSheet(
            f"background: {Colors.BG_PRIMARY}; border-bottom: 1px solid {Colors.BORDER_SUBTLE};")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(28, 18, 28, 18)

        col = QVBoxLayout()
        title = QLabel("AI Lab")
        title.setFont(QFont("Segoe UI", 20, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {Colors.TEXT_PRIMARY};")
        col.addWidget(title)
        sub = QLabel("The genuinely-trained models — honest census, run live, fully local")
        sub.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; font-size: 12px;")
        col.addWidget(sub)
        hl.addLayout(col)
        hl.addStretch()
        # census chips are added lazily by _populate_dynamic on first show
        self._chips_layout = hl
        return header

    def _build_gallery(self) -> QWidget:
        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)

        try:
            from core.ai.analyzers import AnalyzerRegistry
            by_id = {m["id"]: m for m in AnalyzerRegistry.list_models() if m["kind"] == "ml"}
        except Exception:
            by_id = {}

        shown: set[str] = set()
        for family, ids in _FAMILIES:
            models = [by_id[i] for i in ids if i in by_id]
            shown.update(m["id"] for m in models)
            if not models:
                continue
            head = QLabel(family.upper())
            head.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 10px; font-weight: 700;"
                               "letter-spacing: 1.5px;")
            v.addWidget(head)
            grid = QGridLayout()
            grid.setSpacing(10)
            for i, m in enumerate(models):
                grid.addWidget(_ModelCard(m, on_train=self._train_model), i // 3, i % 3)
            for cidx in range(3):
                grid.setColumnStretch(cidx, 1)
            v.addLayout(grid)

        # honesty guard: any future ml model not yet in a family still shows up
        leftovers = [m for mid, m in sorted(by_id.items()) if mid not in shown]
        if leftovers:
            head = QLabel("OTHER REAL AI")
            head.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 10px; font-weight: 700;"
                               "letter-spacing: 1.5px;")
            v.addWidget(head)
            grid = QGridLayout()
            grid.setSpacing(10)
            for i, m in enumerate(leftovers):
                grid.addWidget(_ModelCard(m, on_train=self._train_model), i // 3, i % 3)
            v.addLayout(grid)
        return wrap

    # ----------------------------------------------------------- workbench --- #
    def _build_workbench(self) -> QWidget:
        tabs = QTabWidget()
        tabs.setStyleSheet(f"""
            QTabWidget::pane {{ border: 1px solid {Colors.BORDER_SUBTLE};
                                background: {Colors.BG_SECONDARY}; border-radius: 12px; }}
            QTabBar::tab {{ background: transparent; color: {Colors.TEXT_SECONDARY};
                            padding: 10px 22px; border: none; font-weight: 600;
                            border-bottom: 2px solid transparent; }}
            QTabBar::tab:selected {{ color: {Colors.ACCENT};
                                     border-bottom: 2px solid {Colors.ACCENT}; }}
            QTabBar::tab:hover:!selected {{ color: {Colors.TEXT_PRIMARY}; }}
        """)
        tabs.addTab(self._tab_rag(), "RAG Q&A")
        tabs.addTab(self._tab_semantic(), "Semantic Search")
        tabs.addTab(self._tab_face(), "Face Match")
        tabs.addTab(self._tab_author(), "Authorship && Dedup")
        tabs.addTab(self._tab_closeness(), "Closeness Tree")
        return tabs

    # --- tab: RAG ---------------------------------------------------------- #
    def _tab_rag(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(10)

        row = QHBoxLayout()
        self._rag_type = QComboBox()
        self._rag_type.addItems(["email", "username", "person", "domain", "ip", "phone", "crypto", "keyword"])
        self._rag_type.setStyleSheet(_input_css())
        row.addWidget(self._rag_type)
        self._rag_query = QLineEdit()
        self._rag_query.setPlaceholderText("target to investigate (e.g. a username or email)")
        self._rag_query.setStyleSheet(_input_css())
        row.addWidget(self._rag_query, 1)
        self._rag_collect_btn = _ghost_btn("Collect findings")
        self._rag_collect_btn.clicked.connect(self._rag_collect)
        row.addWidget(self._rag_collect_btn)
        lay.addLayout(row)

        self._rag_status = QLabel("No findings loaded — collect a target first (live keyless sources).")
        self._rag_status.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 11px;")
        lay.addWidget(self._rag_status)

        row2 = QHBoxLayout()
        self._rag_question = QLineEdit()
        self._rag_question.setPlaceholderText("ask anything about the collected findings…")
        self._rag_question.setStyleSheet(_input_css())
        self._rag_question.returnPressed.connect(self._rag_ask)
        row2.addWidget(self._rag_question, 1)
        self._rag_ask_btn = _primary_btn("Ask")
        self._rag_ask_btn.clicked.connect(self._rag_ask)
        row2.addWidget(self._rag_ask_btn)
        lay.addLayout(row2)

        self._rag_out = _output_area()
        lay.addWidget(self._rag_out, 1)
        return w

    def _rag_collect(self):
        query = self._rag_query.text().strip()
        if not query:
            self._rag_status.setText("Enter a target first.")
            return
        self._rag_collect_btn.setEnabled(False)
        self._rag_status.setText(f"Collecting live findings for {query} …")
        worker = _CollectWorker(self._rag_type.currentText(), query, self)
        worker.done.connect(self._rag_collected)
        worker.failed.connect(lambda e: (self._rag_status.setText(f"Collection failed: {e}"),
                                         self._rag_collect_btn.setEnabled(True)))
        self._track(worker)

    def _rag_collected(self, results: list):
        self._findings = results
        found = sum(1 for r in results if isinstance(r, dict) and r.get("status") == "found")
        self._rag_status.setText(
            f"Loaded {len(results)} result(s) ({found} confirmed) — ready for questions "
            "(also feeds Semantic Search).")
        self._rag_collect_btn.setEnabled(True)

    def _rag_ask(self):
        question = self._rag_question.text().strip()
        if not question:
            return
        if not self._findings:
            self._rag_out.setPlainText("Collect findings first — RAG answers are grounded in real data.")
            return
        self._rag_ask_btn.setEnabled(False)
        self._rag_out.setPlainText("Retrieving evidence + generating …")
        findings = list(self._findings)
        target = self._rag_query.text().strip()

        def job():
            from core.intelligence.rag_engine import answer
            return answer(question, findings, target=target or None)

        worker = _ModelWorker(job, self)
        worker.done.connect(self._rag_answered)
        worker.failed.connect(lambda e: (self._rag_out.setPlainText(f"RAG failed: {e}"),
                                         self._rag_ask_btn.setEnabled(True)))
        self._track(worker)

    def _rag_answered(self, out: dict):
        lines = [f"[engine: {out.get('engine')} | retrieval: {out.get('retrieval')}]", "",
                 out.get("text", "")]
        cites = out.get("citations") or []
        if cites:
            lines += ["", "─" * 40, "EVIDENCE:"]
            for c in cites:
                lines.append(f"  [{c['n']}] {c['source']}  (score {c['score']})")
                lines.append(f"      {c['excerpt']}")
        self._rag_out.setPlainText("\n".join(lines))
        self._rag_ask_btn.setEnabled(True)

    # --- tab: semantic search ---------------------------------------------- #
    def _tab_semantic(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(10)

        row = QHBoxLayout()
        self._sem_query = QLineEdit()
        self._sem_query.setPlaceholderText("semantic query — meaning, not keywords")
        self._sem_query.setStyleSheet(_input_css())
        self._sem_query.returnPressed.connect(self._sem_run)
        row.addWidget(self._sem_query, 1)
        btn = _primary_btn("Search")
        btn.clicked.connect(self._sem_run)
        self._sem_btn = btn
        row.addWidget(btn)
        lay.addLayout(row)

        hint = QLabel("Corpus: one item per line — or leave empty to search the findings "
                      "collected in the RAG tab.")
        hint.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 11px;")
        lay.addWidget(hint)

        self._sem_corpus = QTextEdit()
        self._sem_corpus.setPlaceholderText("paste texts here, one per line…")
        self._sem_corpus.setStyleSheet(_input_css())
        self._sem_corpus.setMaximumHeight(140)
        lay.addWidget(self._sem_corpus)

        self._sem_out = _output_area()
        lay.addWidget(self._sem_out, 1)
        return w

    def _sem_run(self):
        query = self._sem_query.text().strip()
        if not query:
            return
        corpus = [ln.strip() for ln in self._sem_corpus.toPlainText().splitlines() if ln.strip()]
        if not corpus and self._findings:
            corpus = [" — ".join(filter(None, (str(r.get("title", "")), str(r.get("description", "")))))
                      for r in self._findings if isinstance(r, dict) and r.get("status") == "found"]
        if not corpus:
            self._sem_out.setPlainText("Provide a corpus (paste lines) or collect findings in the RAG tab.")
            return
        self._sem_btn.setEnabled(False)
        self._sem_out.setPlainText("Embedding + ranking …")

        def job():
            from core.ai.analyzers import AnalyzerRegistry
            return AnalyzerRegistry.run("semantic_search",
                                        {"query": query, "corpus": corpus, "top_k": 8})

        worker = _ModelWorker(job, self)
        worker.done.connect(self._sem_done)
        worker.failed.connect(lambda e: (self._sem_out.setPlainText(f"Failed: {e}"),
                                         self._sem_btn.setEnabled(True)))
        self._track(worker)

    def _sem_done(self, out: dict):
        data = out.get("raw_data") or {}
        hits = data.get("results") or []
        if not hits:
            self._sem_out.setPlainText(out.get("title", "No matches."))
        else:
            lines = [f"Top matches ({data.get('corpus_size', 0)} item corpus):", ""]
            for h in hits:
                lines.append(f"  {h['score']:.3f}  {h['text'][:160]}")
            self._sem_out.setPlainText("\n".join(lines))
        self._sem_btn.setEnabled(True)

    # --- tab: closeness tree ------------------------------------------------- #
    def _tab_closeness(self) -> QWidget:
        """Paste a post/profile link → who engaged → closeness % tree + report.

        Works keylessly on Bluesky (comments + full likers list + reposters),
        Hacker News, Mastodon and Lemmy. Facebook/Instagram links get an honest
        explanation (login-walled) instead of fake data. Optional deep mode
        face-checks the top engagers' avatars against a target photo.
        """
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(10)

        row = QHBoxLayout()
        self._close_link = QLineEdit()
        self._close_link.setPlaceholderText(
            "paste a post or profile link — Bluesky / Hacker News / Mastodon / "
            "Lemmy (or a bare handle)")
        self._close_link.setStyleSheet(_input_css())
        self._close_link.returnPressed.connect(self._closeness_run)
        row.addWidget(self._close_link, 1)
        self._close_btn = _primary_btn("Build tree")
        self._close_btn.clicked.connect(self._closeness_run)
        row.addWidget(self._close_btn)
        lay.addLayout(row)

        row2 = QHBoxLayout()
        photo_btn = _ghost_btn("Deep mode: pick target photo (optional)")
        photo_btn.clicked.connect(self._closeness_pick_photo)
        row2.addWidget(photo_btn)
        self._close_photo_lbl = QLabel("no photo — engagement signals only")
        self._close_photo_lbl.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 11px;")
        row2.addWidget(self._close_photo_lbl, 1)
        self._close_report_btn = _ghost_btn("Open report")
        self._close_report_btn.setEnabled(False)
        self._close_report_btn.clicked.connect(lambda: self._closeness_open("report"))
        row2.addWidget(self._close_report_btn)
        self._close_graph_btn = _ghost_btn("Open graph")
        self._close_graph_btn.setEnabled(False)
        self._close_graph_btn.clicked.connect(lambda: self._closeness_open("graph"))
        row2.addWidget(self._close_graph_btn)
        lay.addLayout(row2)

        note = QLabel("Closeness = relative engagement strength (comments weigh most, "
                      "then reposts, then likes; deep replies and mutual ties boost). "
                      "Reciprocity is verified live on the top engagers' own activity.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 11px;")
        lay.addWidget(note)

        self._close_out = _output_area()
        lay.addWidget(self._close_out, 1)
        self._close_photo = ""
        self._close_paths = {}
        return w

    def _closeness_pick_photo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Target photo", "",
                                              "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if path:
            self._close_photo = path
            self._close_photo_lbl.setText(path.split("/")[-1].split("\\")[-1]
                                          + " — avatars of top engagers will be face-checked")

    def _closeness_run(self):
        link = self._close_link.text().strip()
        if not link:
            return
        self._close_btn.setEnabled(False)
        self._close_report_btn.setEnabled(False)
        self._close_graph_btn.setEnabled(False)
        self._close_out.setPlainText("Collecting engagement (commenters / likers / "
                                     "reposters) …")
        photo = self._close_photo

        def job():
            import re as _re
            from pathlib import Path
            from core.collectors.post_engagement import collect_post_engagement
            from core.intelligence.engagement_tree import (
                build_engagement_tree, enrich_reciprocity, tree_from_bundle)

            data = collect_post_engagement(link)
            platform = data.get("platform")
            if platform in ("walled", "unknown"):
                return {"tree": None, "notes": data.get("notes") or []}
            if platform == "profile":
                from core.collectors.social_interactions import gather_interactions
                sources = [data["source"]] if data.get("source") else None
                tree = tree_from_bundle(
                    gather_interactions(data.get("handle", ""), sources=sources))
            else:
                recip = enrich_reciprocity(data, top_n=6) if data.get("engagers") else {}
                tree = build_engagement_tree(data, recip)
            if photo:
                from core.intelligence.face_sweep import face_sweep
                tree = face_sweep(tree, photo, max_peers=8)

            safe = _re.sub(r"[^A-Za-z0-9_.-]+", "_",
                           str(tree.get("target") or "target"))[:40]
            out_dir = Path.home() / ".onix" / "closeness"
            out_dir.mkdir(parents=True, exist_ok=True)
            from core.reports.closeness_report import (
                write_closeness_html, closeness_graph)
            report = write_closeness_html(tree, out_dir / f"{safe}.html")
            from core.reports.graph_html import write_graph_html
            nodes, edges = closeness_graph(tree)
            graph = write_graph_html(nodes, edges, str(out_dir / f"{safe}_graph.html"),
                                     title=f"Closeness — @{tree.get('target')}")
            return {"tree": tree, "report": report, "graph": graph, "notes": []}

        worker = _ModelWorker(job, self)
        worker.done.connect(self._closeness_done)
        worker.failed.connect(lambda e: (self._close_out.setPlainText(f"Failed: {e}"),
                                         self._close_btn.setEnabled(True)))
        self._track(worker)

    def _closeness_done(self, out: dict):
        self._close_btn.setEnabled(True)
        tree = out.get("tree")
        if not tree:
            self._close_out.setPlainText("\n".join(out.get("notes") or ["No data."]))
            return
        counts = tree.get("counts") or {}
        lines = [f"Closeness tree for @{tree.get('target')} — "
                 f"{counts.get('engagers', 0)} people, {counts.get('events', 0)} "
                 f"interactions, {counts.get('reciprocal', 0)} mutual tie(s)", ""]
        for n in tree.get("notes") or []:
            lines.append(f"note: {n}")
        for p in (tree.get("peers") or [])[:25]:
            bar = "█" * int(p["pct"] / 5)
            marks = ("⇄" if p.get("reciprocal") else " ")
            face = p.get("face") or {}
            if face.get("same_person"):
                marks += " FACE✓"
            sig = p.get("signals") or {}
            lines.append(f"{p['pct']:>6.1f}%  {p['handle']:<28} {bar:<20} "
                         f"{p['level']:<10} 💬{sig.get('comments', 0)} "
                         f"❤️{sig.get('likes', 0)} 🔁{sig.get('reposts', 0)} {marks}")
        self._close_out.setPlainText("\n".join(lines))
        self._close_paths = {"report": out.get("report"), "graph": out.get("graph")}
        self._close_report_btn.setEnabled(bool(out.get("report")))
        self._close_graph_btn.setEnabled(bool(out.get("graph")))

    def _closeness_open(self, which: str):
        path = (self._close_paths or {}).get(which)
        if path:
            import webbrowser
            webbrowser.open(path)

    # --- tab: face match ----------------------------------------------------- #
    def _tab_face(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(10)

        row = QHBoxLayout()
        btn_a = _ghost_btn("Pick image A")
        btn_a.clicked.connect(lambda: self._pick_face("a"))
        row.addWidget(btn_a)
        self._face_a_lbl = QLabel("no image")
        self._face_a_lbl.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 11px;")
        row.addWidget(self._face_a_lbl, 1)
        btn_b = _ghost_btn("Pick image B")
        btn_b.clicked.connect(lambda: self._pick_face("b"))
        row.addWidget(btn_b)
        self._face_b_lbl = QLabel("no image")
        self._face_b_lbl.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 11px;")
        row.addWidget(self._face_b_lbl, 1)
        self._face_btn = _primary_btn("Compare faces")
        self._face_btn.clicked.connect(self._face_run)
        row.addWidget(self._face_btn)
        lay.addLayout(row)

        note = QLabel("Fully local ArcFace embeddings (optional insightface). Compares two "
                      "operator-supplied images — ONIX bundles no face databases.")
        note.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 11px;")
        note.setWordWrap(True)
        lay.addWidget(note)

        self._face_out = _output_area()
        lay.addWidget(self._face_out, 1)
        return w

    def _pick_face(self, which: str):
        path, _ = QFileDialog.getOpenFileName(self, "Choose image", "",
                                              "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        if which == "a":
            self._face_a = path
            self._face_a_lbl.setText(path.split("/")[-1].split("\\")[-1])
        else:
            self._face_b = path
            self._face_b_lbl.setText(path.split("/")[-1].split("\\")[-1])

    def _face_run(self):
        if not self._face_a or not self._face_b:
            self._face_out.setPlainText("Pick two images first.")
            return
        self._face_btn.setEnabled(False)
        self._face_out.setPlainText("Detecting + embedding faces …")
        a, b = self._face_a, self._face_b

        def job():
            from core.ai.analyzers import AnalyzerRegistry
            return AnalyzerRegistry.run("face_match", {"a": a, "b": b})

        worker = _ModelWorker(job, self)
        worker.done.connect(lambda out: (self._face_out.setPlainText(
            out.get("title", "") + "\n\n" + (out.get("description") or "")),
            self._face_btn.setEnabled(True)))
        worker.failed.connect(lambda e: (self._face_out.setPlainText(f"Failed: {e}"),
                                         self._face_btn.setEnabled(True)))
        self._track(worker)

    # --- tab: authorship & dedup -------------------------------------------- #
    def _tab_author(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(10)

        row = QHBoxLayout()
        self._auth_a = QTextEdit()
        self._auth_a.setPlaceholderText("texts by account A (one per line)…")
        self._auth_a.setStyleSheet(_input_css())
        row.addWidget(self._auth_a)
        self._auth_b = QTextEdit()
        self._auth_b.setPlaceholderText("texts by account B (one per line)…")
        self._auth_b.setStyleSheet(_input_css())
        row.addWidget(self._auth_b)
        lay.addLayout(row, 1)

        btns = QHBoxLayout()
        self._auth_btn = _primary_btn("Compare authorship")
        self._auth_btn.clicked.connect(self._auth_run)
        btns.addWidget(self._auth_btn)
        self._dedup_btn = _ghost_btn("Find near-duplicates (A box)")
        self._dedup_btn.clicked.connect(self._dedup_run)
        btns.addWidget(self._dedup_btn)
        btns.addStretch()
        lay.addLayout(btns)

        self._auth_out = _output_area()
        self._auth_out.setMaximumHeight(170)
        lay.addWidget(self._auth_out)
        return w

    def _auth_run(self):
        a = [l.strip() for l in self._auth_a.toPlainText().splitlines() if l.strip()]
        b = [l.strip() for l in self._auth_b.toPlainText().splitlines() if l.strip()]
        if not a or not b:
            self._auth_out.setPlainText("Paste texts in both boxes.")
            return
        self._auth_btn.setEnabled(False)
        self._auth_out.setPlainText("Comparing writing style …")

        def job():
            from core.ai.analyzers import AnalyzerRegistry
            return AnalyzerRegistry.run("authorship_match", {"a": a, "b": b})

        worker = _ModelWorker(job, self)
        worker.done.connect(lambda out: (self._auth_out.setPlainText(out.get("title", "")),
                                         self._auth_btn.setEnabled(True)))
        worker.failed.connect(lambda e: (self._auth_out.setPlainText(f"Failed: {e}"),
                                         self._auth_btn.setEnabled(True)))
        self._track(worker)

    def _dedup_run(self):
        texts = [l.strip() for l in self._auth_a.toPlainText().splitlines() if l.strip()]
        if len(texts) < 2:
            self._auth_out.setPlainText("Paste 2+ lines in the A box.")
            return
        self._dedup_btn.setEnabled(False)
        self._auth_out.setPlainText("Clustering …")

        def job():
            from core.ai.analyzers import AnalyzerRegistry
            return AnalyzerRegistry.run("semantic_dedup", {"texts": texts})

        worker = _ModelWorker(job, self)

        def done(out: dict):
            data = out.get("raw_data") or {}
            lines = [out.get("title", "")]
            for i, cl in enumerate(data.get("clusters") or [], 1):
                lines.append(f"  cluster {i}: " + " | ".join(t[:60] for t in cl[:4]))
            self._auth_out.setPlainText("\n".join(lines))
            self._dedup_btn.setEnabled(True)

        worker.done.connect(done)
        worker.failed.connect(lambda e: (self._auth_out.setPlainText(f"Failed: {e}"),
                                         self._dedup_btn.setEnabled(True)))
        self._track(worker)

    # ------------------------------------------------------------- plumbing --- #
    def _track(self, worker: QThread):
        """Keep a reference while running; drop it when finished."""
        self._workers.append(worker)
        worker.finished.connect(lambda: self._workers.remove(worker)
                                if worker in self._workers else None)
        worker.start()

