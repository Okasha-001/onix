"""
ONIX — Investigation Workspace Page
The command center for investigations. Replaces the traditional dashboard
with an investigation-centric workspace.
"""
import json
from datetime import datetime
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextEdit, QLineEdit, QTableWidget, QTableWidgetItem,
    QSplitter, QFrame, QScrollArea, QTabWidget,
    QHeaderView, QAbstractItemView, QComboBox
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QFont, QColor

from ui.styles.colors import Colors
from ui.styles.layout import configure_horizontal_splitter


class InvestigationWorkspacePage(QWidget):
    """Investigation-centric workspace — entity board, timeline, AI assistant."""

    # Signals for main_window integration
    search_entity = pyqtSignal(str, str)   # (query, search_type)
    case_created = pyqtSignal(int)          # case_id

    def __init__(self, parent=None):
        super().__init__(parent)
        self._workspace = None
        self._threat_scorer = None
        self._ai_panel = None
        self._setup_ui()
        self._init_engines()

    def _init_engines(self):
        """Lazy-init backend engines."""
        try:
            from core.intelligence.investigation_workspace import InvestigationWorkspace
            self._workspace = InvestigationWorkspace()
        except Exception:
            pass
        try:
            from core.intelligence.threat_scorer import ThreatScorer
            self._threat_scorer = ThreatScorer()
        except Exception:
            pass

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ─── Top Command Bar ─────────────────────
        cmd_bar = QFrame()
        cmd_bar.setFixedHeight(60)
        cmd_bar.setStyleSheet(f"""
            QFrame {{
                background: {Colors.BG_ELEVATED};
                border-bottom: 1px solid {Colors.BORDER_DEFAULT};
            }}
        """)
        cmd_layout = QHBoxLayout(cmd_bar)
        cmd_layout.setContentsMargins(20, 0, 20, 0)

        title = QLabel("INVESTIGATION WORKSPACE")
        title.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {Colors.ACCENT_CYAN}; background: transparent;")
        cmd_layout.addWidget(title)

        cmd_layout.addStretch()

        # Case controls
        self._case_label = QLabel("No Active Case")
        self._case_label.setFont(QFont("Segoe UI", 11))
        self._case_label.setStyleSheet(f"color: {Colors.TEXT_MUTED}; background: transparent;")
        cmd_layout.addWidget(self._case_label)

        new_case_btn = QPushButton("New Case")
        new_case_btn.setFixedHeight(34)
        new_case_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_case_btn.setStyleSheet(self._btn_style(Colors.ACCENT_CYAN_DARK))
        new_case_btn.clicked.connect(self._on_new_case)
        cmd_layout.addWidget(new_case_btn)

        ai_btn = QPushButton("AI Analyze")
        ai_btn.setFixedHeight(34)
        ai_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ai_btn.setStyleSheet(self._btn_style(Colors.ACCENT_PURPLE_DARK))
        ai_btn.clicked.connect(self._on_ai_analyze)
        cmd_layout.addWidget(ai_btn)

        layout.addWidget(cmd_bar)

        # ─── Main Splitter ───────────────────────
        splitter = QSplitter(Qt.Orientation.Horizontal)
        configure_horizontal_splitter(splitter, left_ratio=0.42)

        # LEFT: Entity Board + Evidence
        left_panel = QTabWidget()
        left_panel.setStyleSheet(self._tab_style())

        # Entity Board Tab
        entity_tab = QWidget()
        entity_layout = QVBoxLayout(entity_tab)
        entity_layout.setContentsMargins(12, 12, 12, 12)
        entity_layout.setSpacing(8)

        entity_header = QHBoxLayout()
        entity_title = QLabel("Discovered Entities")
        entity_title.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        entity_title.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent;")
        entity_header.addWidget(entity_title)

        self._entity_count_label = QLabel("0 entities")
        self._entity_count_label.setFont(QFont("Segoe UI", 11))
        self._entity_count_label.setStyleSheet(f"color: {Colors.TEXT_MUTED}; background: transparent;")
        entity_header.addWidget(self._entity_count_label)
        entity_header.addStretch()
        entity_layout.addLayout(entity_header)

        self._entity_table = QTableWidget()
        self._entity_table.setColumnCount(5)
        self._entity_table.setHorizontalHeaderLabels(["Value", "Type", "Source", "Confidence", "Risk"])
        self._entity_table.horizontalHeader().setStretchLastSection(True)
        self._entity_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._entity_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._entity_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._entity_table.setAlternatingRowColors(True)
        self._entity_table.setStyleSheet(self._table_style())
        self._entity_table.doubleClicked.connect(self._on_entity_double_click)
        entity_layout.addWidget(self._entity_table)

        left_panel.addTab(entity_tab, "🎯 Entities")

        # Evidence Tab
        evidence_tab = QWidget()
        evidence_layout = QVBoxLayout(evidence_tab)
        evidence_layout.setContentsMargins(12, 12, 12, 12)

        self._evidence_table = QTableWidget()
        self._evidence_table.setColumnCount(4)
        self._evidence_table.setHorizontalHeaderLabels(["Title", "Type", "Source", "SHA256"])
        self._evidence_table.horizontalHeader().setStretchLastSection(True)
        self._evidence_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._evidence_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._evidence_table.setAlternatingRowColors(True)
        self._evidence_table.setStyleSheet(self._table_style())
        evidence_layout.addWidget(self._evidence_table)

        left_panel.addTab(evidence_tab, "🔒 Evidence")

        # Pivots Tab
        pivot_tab = QWidget()
        pivot_layout = QVBoxLayout(pivot_tab)
        pivot_layout.setContentsMargins(12, 12, 12, 12)

        self._pivot_table = QTableWidget()
        self._pivot_table.setColumnCount(3)
        self._pivot_table.setHorizontalHeaderLabels(["Action", "Query", "Reason"])
        self._pivot_table.horizontalHeader().setStretchLastSection(True)
        self._pivot_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._pivot_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._pivot_table.setStyleSheet(self._table_style())
        self._pivot_table.doubleClicked.connect(self._on_pivot_double_click)
        pivot_layout.addWidget(self._pivot_table)

        left_panel.addTab(pivot_tab, "🔀 Pivots")

        splitter.addWidget(left_panel)

        # RIGHT: Timeline + AI + Notes
        right_panel = QTabWidget()
        right_panel.setStyleSheet(self._tab_style())

        # Timeline Tab
        timeline_tab = QWidget()
        timeline_layout = QVBoxLayout(timeline_tab)
        timeline_layout.setContentsMargins(12, 12, 12, 12)

        self._timeline_view = QTextEdit()
        self._timeline_view.setReadOnly(True)
        self._timeline_view.setFont(QFont("Consolas", 11))
        self._timeline_view.setStyleSheet(f"""
            QTextEdit {{
                background: {Colors.BG_DARK};
                color: {Colors.TEXT_PRIMARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px;
                padding: 12px;
            }}
        """)
        timeline_layout.addWidget(self._timeline_view)

        right_panel.addTab(timeline_tab, "📅 Timeline")

        # AI Assistant Tab
        ai_tab = QWidget()
        ai_layout = QVBoxLayout(ai_tab)
        ai_layout.setContentsMargins(12, 12, 12, 12)

        self._ai_output = QTextEdit()
        self._ai_output.setReadOnly(True)
        self._ai_output.setFont(QFont("Segoe UI", 11))
        self._ai_output.setStyleSheet(f"""
            QTextEdit {{
                background: {Colors.BG_DARK};
                color: {Colors.TEXT_PRIMARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px;
                padding: 12px;
            }}
        """)
        self._ai_output.setPlaceholderText(
            "AI Analysis will appear here.\n\n"
            "Click '🧠 AI Analyze' to run local AI analysis on the current investigation.\n"
            "Requires Ollama running locally (ollama serve)."
        )
        ai_layout.addWidget(self._ai_output)

        # AI status
        self._ai_status = QLabel("AI: Checking...")
        self._ai_status.setFont(QFont("Segoe UI", 10))
        self._ai_status.setStyleSheet(f"color: {Colors.TEXT_MUTED}; background: transparent;")
        ai_layout.addWidget(self._ai_status)

        right_panel.addTab(ai_tab, "🧠 AI Assistant")

        # Notes Tab
        notes_tab = QWidget()
        notes_layout = QVBoxLayout(notes_tab)
        notes_layout.setContentsMargins(12, 12, 12, 12)

        self._notes_input = QTextEdit()
        self._notes_input.setFont(QFont("Segoe UI", 12))
        self._notes_input.setPlaceholderText("Write investigation notes here...")
        self._notes_input.setStyleSheet(f"""
            QTextEdit {{
                background: {Colors.BG_SURFACE};
                color: {Colors.TEXT_PRIMARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px;
                padding: 12px;
            }}
        """)
        notes_layout.addWidget(self._notes_input)

        save_note_btn = QPushButton("Save Note")
        save_note_btn.setFixedHeight(36)
        save_note_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_note_btn.setStyleSheet(self._btn_style(Colors.SUCCESS))
        save_note_btn.clicked.connect(self._on_save_note)
        notes_layout.addWidget(save_note_btn)

        right_panel.addTab(notes_tab, "📝 Notes")

        # Threat Score Tab
        threat_tab = QWidget()
        threat_layout = QVBoxLayout(threat_tab)
        threat_layout.setContentsMargins(12, 12, 12, 12)

        self._threat_output = QTextEdit()
        self._threat_output.setReadOnly(True)
        self._threat_output.setFont(QFont("Consolas", 11))
        self._threat_output.setStyleSheet(f"""
            QTextEdit {{
                background: {Colors.BG_DARK};
                color: {Colors.TEXT_PRIMARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 8px;
                padding: 12px;
            }}
        """)
        threat_layout.addWidget(self._threat_output)

        right_panel.addTab(threat_tab, "⚠️ Threat Score")

        splitter.addWidget(right_panel)

        layout.addWidget(splitter, 1)

    # ─── Public API ──────────────────────────────
    def ingest_search_results(self, query: str, search_type: str, results: list):
        """Feed search results into the investigation workspace."""
        if not self._workspace:
            return

        self._workspace.add_search_results_as_evidence(query, search_type, results)

        # Score threats
        if self._threat_scorer:
            score = self._threat_scorer.score_results(query, results)
            self._update_threat_display(score)

        self._refresh_ui()

    def _refresh_ui(self):
        """Update all UI panels from workspace state."""
        if not self._workspace:
            return

        state = self._workspace.get_workspace_state()

        # Update entities table
        entities = state.get("entities", [])
        self._entity_table.setRowCount(len(entities))
        for i, e in enumerate(entities):
            self._entity_table.setItem(i, 0, QTableWidgetItem(e.get("value", "")))
            self._entity_table.setItem(i, 1, QTableWidgetItem(e.get("type", "")))
            self._entity_table.setItem(i, 2, QTableWidgetItem(e.get("source", "")))
            conf = f"{e.get('confidence', 0):.0%}"
            self._entity_table.setItem(i, 3, QTableWidgetItem(conf))
            risk = str(e.get("risk_score", 0))
            self._entity_table.setItem(i, 4, QTableWidgetItem(risk))

        self._entity_count_label.setText(f"{len(entities)} entities")

        # Update evidence table
        evidence = state.get("evidence", [])
        self._evidence_table.setRowCount(len(evidence))
        for i, ev in enumerate(evidence):
            self._evidence_table.setItem(i, 0, QTableWidgetItem(ev.get("title", "")))
            self._evidence_table.setItem(i, 1, QTableWidgetItem(ev.get("type", "")))
            self._evidence_table.setItem(i, 2, QTableWidgetItem(ev.get("source", "")))
            sha = ev.get("sha256", "")[:16] + "..."
            self._evidence_table.setItem(i, 3, QTableWidgetItem(sha))

        # Update timeline
        timeline = state.get("timeline", [])
        timeline_html = "<br>".join(
            f"<span style='color:{Colors.ACCENT_CYAN}'>[{e['timestamp'][:19]}]</span> "
            f"<span style='color:{Colors.TEXT_SECONDARY}'>{e['type']}</span> — "
            f"{e['description']}"
            for e in timeline[-50:]
        )
        self._timeline_view.setHtml(timeline_html or "<i>No events yet</i>")

        # Update pivots
        pivots = state.get("pivots", [])
        self._pivot_table.setRowCount(len(pivots))
        for i, p in enumerate(pivots):
            self._pivot_table.setItem(i, 0, QTableWidgetItem(p.get("action", "")))
            self._pivot_table.setItem(i, 1, QTableWidgetItem(p.get("query", "")))
            self._pivot_table.setItem(i, 2, QTableWidgetItem(p.get("reason", "")))

    def _update_threat_display(self, score: dict):
        """Update threat score panel."""
        priority = score.get("priority", "info").upper()
        color_map = {
            "CRITICAL": Colors.ERROR,
            "HIGH": Colors.WARNING,
            "MEDIUM": "#eab308",
            "LOW": Colors.SUCCESS,
            "INFO": Colors.TEXT_MUTED,
        }
        color = color_map.get(priority, Colors.TEXT_MUTED)

        html = f"""
<h2 style='color:{color}'>Priority: {priority}</h2>
<table style='color:{Colors.TEXT_PRIMARY}; font-size:14px; width:100%'>
<tr><td>Risk Score:</td><td><b>{score.get('risk_score', 0)}/100</b></td></tr>
<tr><td>Confidence:</td><td><b>{score.get('confidence_score', 0)}/100</b></td></tr>
<tr><td>Activity:</td><td><b>{score.get('activity_score', 0)}/100</b></td></tr>
<tr><td>Correlation:</td><td><b>{score.get('correlation_score', 0)}/100</b></td></tr>
<tr><td>Composite:</td><td><b>{score.get('composite_score', 0)}/100</b></td></tr>
</table>
<br>
<h3 style='color:{Colors.TEXT_SECONDARY}'>Risk Factors:</h3>
"""
        for f in score.get("risk_factors", []):
            html += f"<p>⚠️ {f.get('factor', '')} — {f.get('severity', '')} ({f.get('source', '')})</p>"

        html += f"<br><p style='color:{Colors.TEXT_MUTED}'>{score.get('summary', '')}</p>"
        self._threat_output.setHtml(html)

    # ─── Event Handlers ──────────────────────────
    def _on_new_case(self):
        """Create a new investigation case."""
        if self._workspace:
            case_id = self._workspace.create_case(
                title=f"Investigation {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                description="Auto-created investigation workspace",
                priority="P2"
            )
            if case_id > 0:
                self._case_label.setText(f"Case #{case_id}")
                self._case_label.setStyleSheet(
                    f"color: {Colors.ACCENT_CYAN}; background: transparent; font-weight: bold;"
                )
                self.case_created.emit(case_id)
                self._refresh_ui()

    def _on_ai_analyze(self):
        """Run AI analysis on current workspace."""
        if not self._workspace:
            self._ai_output.setHtml(f"<p style='color:{Colors.ERROR}'>Workspace not initialized.</p>")
            return

        self._ai_output.setHtml(
            f"<p style='color:{Colors.ACCENT_CYAN}'>🧠 Running AI analysis...</p>"
            f"<p style='color:{Colors.TEXT_MUTED}'>Connecting to Ollama (localhost:11434)...</p>"
        )

        try:
            from core.ai.cognitive_engine import AIAssistantPanel
            panel = AIAssistantPanel()
            status = panel.check_status()

            if not status["available"]:
                self._ai_output.setHtml(
                    f"<h3 style='color:{Colors.WARNING}'>⚠️ Ollama Not Running</h3>"
                    f"<p style='color:{Colors.TEXT_SECONDARY}'>Start Ollama with: <code>ollama serve</code></p>"
                    f"<p style='color:{Colors.TEXT_MUTED}'>Then install a model: <code>ollama pull llama3</code></p>"
                    f"<br><p>The AI analysis requires a local Ollama instance. No API keys needed.</p>"
                )
                self._ai_status.setText("AI: Offline")
                return

            state = self._workspace.get_workspace_state()
            result = panel.analyze_sync(state)
            analysis = result.get("analysis", "No analysis generated.")

            self._ai_output.setHtml(
                f"<h3 style='color:{Colors.ACCENT_PURPLE}'>🧠 AI Intelligence Analysis</h3>"
                f"<p style='color:{Colors.TEXT_MUTED}'>Model: {result.get('model', '?')} | "
                f"Context: {result.get('context_size', 0)} items</p><hr>"
                f"<pre style='color:{Colors.TEXT_PRIMARY}; font-family:Segoe UI; "
                f"white-space: pre-wrap;'>{analysis}</pre>"
            )
            self._ai_status.setText(f"AI: {status['model']} ({len(status['models'])} models)")

        except Exception as e:
            self._ai_output.setHtml(
                f"<p style='color:{Colors.ERROR}'>AI Error: {str(e)[:300]}</p>"
            )

    def _on_save_note(self):
        """Save analyst note."""
        text = self._notes_input.toPlainText().strip()
        if text and self._workspace:
            self._workspace.add_analyst_note(text)
            self._notes_input.clear()
            self._refresh_ui()

    def _on_entity_double_click(self, index):
        """Double-click entity to search it."""
        row = index.row()
        value_item = self._entity_table.item(row, 0)
        type_item = self._entity_table.item(row, 1)
        if value_item and type_item:
            self.search_entity.emit(value_item.text(), type_item.text())

    def _on_pivot_double_click(self, index):
        """Double-click pivot to execute it."""
        row = index.row()
        query_item = self._pivot_table.item(row, 1)
        action_item = self._pivot_table.item(row, 0)
        if query_item and action_item:
            # Map pivot action to search type
            action_map = {
                "breach_check": "email",
                "social_discovery": "email",
                "platform_check": "username",
                "phone_lookup": "phone",
                "domain_analysis": "domain",
                "ip_analysis": "ip",
            }
            search_type = action_map.get(action_item.text(), "username")
            self.search_entity.emit(query_item.text(), search_type)

    # ─── Styles ──────────────────────────────────
    def _btn_style(self, bg_color: str) -> str:
        return f"""
            QPushButton {{
                background: {bg_color}; color: white;
                border: none; border-radius: 6px;
                font-weight: 700; font-size: 12px;
                padding: 0 16px;
            }}
            QPushButton:hover {{ background: {Colors.ACCENT_CYAN}; }}
        """

    def _tab_style(self) -> str:
        return f"""
            QTabWidget::pane {{
                border: 1px solid {Colors.BORDER_DEFAULT};
                background: {Colors.BG_PRIMARY};
            }}
            QTabBar::tab {{
                background: {Colors.BG_SURFACE};
                color: {Colors.TEXT_SECONDARY};
                padding: 8px 16px;
                border: none;
                font-weight: 600;
                font-size: 12px;
            }}
            QTabBar::tab:selected {{
                background: {Colors.BG_ELEVATED};
                color: {Colors.ACCENT_CYAN};
                border-bottom: 2px solid {Colors.ACCENT_CYAN};
            }}
        """

    def _table_style(self) -> str:
        return f"""
            QTableWidget {{
                background: {Colors.BG_SECONDARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 6px;
                gridline-color: {Colors.BORDER_DEFAULT};
                color: {Colors.TEXT_PRIMARY};
                font-size: 12px;
            }}
            QTableWidget::item {{ padding: 4px 8px; }}
            QTableWidget::item:selected {{
                background: rgba(6, 182, 212, 38);
                color: {Colors.ACCENT_CYAN};
            }}
            QHeaderView::section {{
                background: {Colors.BG_ELEVATED};
                color: {Colors.TEXT_PRIMARY};
                font-weight: 700; font-size: 11px;
                padding: 6px; border: none;
                border-bottom: 2px solid {Colors.ACCENT_CYAN};
            }}
        """
