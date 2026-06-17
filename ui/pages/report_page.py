"""ONIX — Reports Page: aggregate all page data and export professional reports."""
import json
from datetime import datetime
from pathlib import Path
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QComboBox, QTextEdit, QScrollArea, QFrame,
    QCheckBox, QFileDialog, QApplication, QSplitter,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from ui.styles.colors import Colors
from core import branding
from core.reports import document_registry

try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    HAS_WEBENGINE = True
except ImportError:
    HAS_WEBENGINE = False

_REPORT_SECTIONS = [
    ("cover",      "Cover Page",           True),
    ("profile",    "Target Profile",       True),
    ("results",    "Search Results",       True),
    ("timeline",   "Timeline Events",      True),
    ("correlation","Intelligence Correlation", True),
    ("graph",      "Graph Statistics",     True),
    ("analytics",  "Analytics Summary",    True),
    ("forensic",   "Forensic Audit Trail", False),
    ("cases",      "Cases & Sessions",     False),
    ("nota",       "Notes (Nota)",         False),
]


class ReportPage(QWidget):
    generate_requested = pyqtSignal(str, str)
    export_requested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._data: dict = {}
        self._section_checks: dict[str, QCheckBox] = {}
        self._current_code: str = ""
        self._source_label: str = ""
        self._setup_ui()

    def set_source_label(self, label: str):
        """Tag the report with the page it was generated from (quick report)."""
        self._source_label = label or ""

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Topbar ──────────────────────────────────────────────────────────
        topbar = QWidget()
        topbar.setFixedHeight(56)
        topbar.setStyleSheet(f"background:{Colors.BG_SECONDARY};border-bottom:1px solid {Colors.BORDER_SUBTLE};")
        tlay = QHBoxLayout(topbar)
        tlay.setContentsMargins(20, 0, 20, 0)
        tlay.setSpacing(12)

        title = QLabel("Reports")
        title.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        tlay.addWidget(title)

        self._status_label = QLabel("")
        self._status_label.setFont(QFont("Segoe UI", 11))
        self._status_label.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
        tlay.addWidget(self._status_label)
        tlay.addStretch()

        self._report_title_input = QLineEdit("ONIX Intelligence Report")
        self._report_title_input.setFixedWidth(260)
        self._report_title_input.setFixedHeight(32)
        self._report_title_input.setStyleSheet(f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;color:{Colors.TEXT_PRIMARY};padding:0 10px;font-size:12px;")
        tlay.addWidget(self._report_title_input)

        self._format_combo = QComboBox()
        self._format_combo.addItems(["HTML", "PDF", "JSON", "TXT", "Markdown"])
        self._format_combo.setFixedHeight(32)
        self._format_combo.setStyleSheet(f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;color:{Colors.TEXT_PRIMARY};padding:0 8px;font-size:12px;")
        tlay.addWidget(self._format_combo)

        preview_btn = QPushButton("Preview")
        preview_btn.setFixedHeight(34)
        preview_btn.setFont(QFont("Segoe UI", 11))
        preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        preview_btn.setStyleSheet(f"background:{Colors.BG_ELEVATED};color:{Colors.TEXT_SECONDARY};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;padding:0 14px;")
        preview_btn.clicked.connect(self._generate_preview)
        tlay.addWidget(preview_btn)

        gen_btn = QPushButton("Export")
        gen_btn.setFixedHeight(34)
        gen_btn.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        gen_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        gen_btn.setStyleSheet(f"background:{Colors.ACCENT};color:white;border:none;border-radius:6px;padding:0 18px;")
        gen_btn.clicked.connect(self._export_report)
        tlay.addWidget(gen_btn)

        copy_btn = QPushButton("Copy")
        copy_btn.setFixedHeight(34)
        copy_btn.setFont(QFont("Segoe UI", 11))
        copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_btn.setStyleSheet(f"background:transparent;color:{Colors.TEXT_MUTED};border:1px solid {Colors.BORDER_SUBTLE};border-radius:6px;padding:0 12px;")
        copy_btn.clicked.connect(self._copy_preview)
        tlay.addWidget(copy_btn)

        # Verification: enter a code to retrieve + authenticate a registered report.
        sep_v = QFrame()
        sep_v.setFixedWidth(1)
        sep_v.setFixedHeight(28)
        sep_v.setStyleSheet(f"background:{Colors.BORDER_DEFAULT};")
        tlay.addWidget(sep_v)

        self._verify_input = QLineEdit()
        self._verify_input.setPlaceholderText("ONX-XXXX-XXXX")
        self._verify_input.setFixedWidth(150)
        self._verify_input.setFixedHeight(32)
        self._verify_input.setStyleSheet(f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;color:{Colors.TEXT_PRIMARY};padding:0 10px;font-size:12px;font-family:Consolas,monospace;")
        self._verify_input.returnPressed.connect(self._verify_code)
        tlay.addWidget(self._verify_input)

        verify_btn = QPushButton("Verify Code")
        verify_btn.setFixedHeight(34)
        verify_btn.setFont(QFont("Segoe UI", 11))
        verify_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        verify_btn.setStyleSheet(f"background:transparent;color:{branding.BRAND_CYAN};border:1px solid {branding.BRAND_CYAN}66;border-radius:6px;padding:0 12px;")
        verify_btn.clicked.connect(self._verify_code)
        tlay.addWidget(verify_btn)

        cross_btn = QPushButton("Cross-Report")
        cross_btn.setFixedHeight(34)
        cross_btn.setFont(QFont("Segoe UI", 11))
        cross_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cross_btn.setObjectName("secondary")
        cross_btn.setToolTip("Aggregate and correlate all registered reports")
        cross_btn.clicked.connect(self._show_cross_report)
        tlay.addWidget(cross_btn)
        outer.addWidget(topbar)

        # ── Main split ───────────────────────────────────────────────────────
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setStyleSheet("QSplitter::handle{background:transparent;}")

        # Left: section selector
        left = QWidget()
        left.setFixedWidth(220)
        left.setStyleSheet(f"background:{Colors.BG_SECONDARY};border-right:1px solid {Colors.BORDER_SUBTLE};")
        llay = QVBoxLayout(left)
        llay.setContentsMargins(16, 16, 16, 16)
        llay.setSpacing(10)

        sec_title = QLabel("Include Sections")
        sec_title.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        sec_title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        llay.addWidget(sec_title)

        for key, label, default in _REPORT_SECTIONS:
            cb = QCheckBox(label)
            cb.setChecked(default)
            cb.setFont(QFont("Segoe UI", 11))
            cb.setStyleSheet(f"""
                QCheckBox {{
                    color:{Colors.TEXT_SECONDARY};
                    background:transparent;
                    spacing:8px;
                }}
                QCheckBox::indicator {{
                    width:14px;height:14px;
                    border:1px solid {Colors.BORDER_DEFAULT};
                    border-radius:3px;
                    background:{Colors.BG_SURFACE};
                }}
                QCheckBox::indicator:checked {{
                    background:{Colors.ACCENT};
                    border-color:{Colors.ACCENT};
                }}
            """)
            self._section_checks[key] = cb
            llay.addWidget(cb)

        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background:{Colors.BORDER_SUBTLE};")
        llay.addWidget(sep)

        # Analyst info
        analyst_title = QLabel("Analyst")
        analyst_title.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        analyst_title.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
        llay.addWidget(analyst_title)

        self._analyst_name = QLineEdit()
        self._analyst_name.setPlaceholderText("Analyst name")
        self._analyst_name.setFixedHeight(28)
        self._analyst_name.setStyleSheet(f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};border-radius:5px;color:{Colors.TEXT_PRIMARY};padding:0 8px;font-size:11px;")
        llay.addWidget(self._analyst_name)

        self._device_id_input = QLineEdit()
        self._device_id_input.setPlaceholderText("Device ID (printed on the PDF)")
        self._device_id_input.setFixedHeight(28)
        self._device_id_input.setStyleSheet(f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};border-radius:5px;color:{Colors.TEXT_PRIMARY};padding:0 8px;font-size:11px;")
        llay.addWidget(self._device_id_input)

        self._classification = QComboBox()
        self._classification.addItems(["UNCLASSIFIED", "RESTRICTED", "CONFIDENTIAL", "SECRET"])
        self._classification.setFixedHeight(28)
        self._classification.setStyleSheet(f"background:{Colors.BG_SURFACE};border:1px solid {Colors.BORDER_DEFAULT};border-radius:5px;color:{Colors.TEXT_PRIMARY};font-size:11px;")
        llay.addWidget(self._classification)

        llay.addStretch()

        # Data source summary
        self._data_summary = QLabel("No data loaded")
        self._data_summary.setFont(QFont("Segoe UI", 10))
        self._data_summary.setWordWrap(True)
        self._data_summary.setStyleSheet(f"color:{Colors.TEXT_MUTED};background:transparent;")
        llay.addWidget(self._data_summary)

        split.addWidget(left)

        # Right: preview
        right = QWidget()
        right.setStyleSheet(f"background:{Colors.BG_PRIMARY};")
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(0, 0, 0, 0)

        if HAS_WEBENGINE:
            self._web_preview = QWebEngineView()
            self._web_preview.setStyleSheet("background:transparent;")
            self._preview_text = None
            rlay.addWidget(self._web_preview, 1)
        else:
            self._web_preview = None
            self._preview_text = QTextEdit()
            self._preview_text.setReadOnly(True)
            self._preview_text.setFont(QFont("Consolas", 11))
            self._preview_text.setPlaceholderText("Click 'Preview' to generate the report preview…")
            self._preview_text.setStyleSheet(f"background:{Colors.BG_SECONDARY};border:none;color:{Colors.TEXT_PRIMARY};padding:20px;")
            rlay.addWidget(self._preview_text, 1)

        split.addWidget(right)
        split.setSizes([220, 9999])
        outer.addWidget(split, 1)

    def ingest_data(self, data: dict):
        """Called by MainWindow to supply all page data for report generation."""
        self._data = data
        parts = []
        if data.get("target"):
            parts.append(f"Target: {data['target']}")
        if data.get("results"):
            parts.append(f"{len(data['results'])} results")
        if data.get("timeline"):
            parts.append(f"{len(data['timeline'])} events")
        self._data_summary.setText("\n".join(parts) or "No data loaded")

    def _active_sections(self) -> list[str]:
        return [k for k, cb in self._section_checks.items() if cb.isChecked()]

    def _build_html(self, code: str | None = None, registered: bool = False) -> str:
        report_title = self._report_title_input.text() or f"{branding.BRAND_FULL_NAME} Report"
        analyst = self._analyst_name.text() or "Unknown"
        classification = self._classification.currentText()
        ts = datetime.now().strftime("%Y-%m-%d %H:%M UTC")
        target = self._data.get("target", "—")
        results: list[dict] = self._data.get("results", [])
        sections = self._active_sections()
        code = code or "— (assigned on export)"
        logo = branding.logo_data_uri(size=64, with_wordmark=True)

        verified = [r for r in results if r.get("verification") in {"verified", "platform_verified"}]

        def esc(v) -> str:
            return (str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))

        def section_html(key: str) -> str:
            if key not in sections:
                return ""
            if key == "cover":
                return f"""
                <section class="cover">
                  <h1>{esc(report_title)}</h1>
                  <p class="subtitle">{branding.BRAND_TAGLINE}</p>
                  <table class="meta">
                    <tr><td>Target</td><td>{esc(target)}</td></tr>
                    {f'<tr><td>Scope</td><td>{esc(self._source_label)}</td></tr>' if self._source_label else ''}
                    <tr><td>Generated</td><td>{ts}</td></tr>
                    <tr><td>Analyst</td><td>{esc(analyst)}</td></tr>
                    <tr><td>Total Results</td><td>{len(results)}</td></tr>
                    <tr><td>Verified</td><td>{len(verified)}</td></tr>
                  </table>
                </section>"""
            if key == "profile":
                p = self._data.get("profile", {})
                if not p:
                    return '<h2>Target Profile</h2><p class="empty">No profile data available.</p>'
                rows = "".join(f"<tr><td>{esc(k)}</td><td>{esc(v)}</td></tr>" for k, v in p.items() if v)
                return f"<h2>Target Profile</h2><table class='data'>{rows}</table>"
            if key == "results":
                if not results:
                    return '<h2>Search Results</h2><p class="empty">No results.</p>'
                rows = "".join(
                    f"<tr><td>{esc(r.get('source',''))}</td>"
                    f"<td><a href='{esc(r.get('url',''))}'>{esc(r.get('title','')[:80])}</a></td>"
                    f"<td>{esc(r.get('verification',''))}</td>"
                    f"<td>{esc(r.get('confidence',''))}%</td></tr>"
                    for r in results[:200]
                )
                return f"""<h2>Search Results ({len(results)})</h2>
                <table class='data'>
                  <thead><tr><th>Source</th><th>Title / URL</th><th>Verification</th><th>Confidence</th></tr></thead>
                  <tbody>{rows}</tbody>
                </table>"""
            if key == "timeline":
                timeline = self._data.get("timeline", results)
                found = [r for r in timeline if r.get("status") in ("found", "candidate")]
                rows = "".join(
                    f"<tr><td>{esc(r.get('date','—'))}</td><td>{esc(r.get('source',''))}</td><td>{esc(r.get('title','')[:60])}</td></tr>"
                    for r in found[:100]
                )
                return f"<h2>Timeline Events ({len(found)})</h2><table class='data'><thead><tr><th>Date</th><th>Source</th><th>Event</th></tr></thead><tbody>{rows}</tbody></table>"
            if key == "correlation":
                corr = self._data.get("correlation") or {}
                if not corr or not corr.get("headline"):
                    return ('<h2>Intelligence Correlation</h2>'
                            '<p class="empty">Run Analysis on the results to fuse and correlate them.</p>')
                confirmed = corr.get("confirmed_identifiers", [])
                leads = corr.get("next_leads", [])
                conf_rows = "".join(
                    f"<tr><td>{esc(c.get('type',''))}</td><td>{esc(c.get('value',''))}</td>"
                    f"<td>{esc(c.get('sources',''))} sources</td></tr>" for c in confirmed)
                leads_html = "".join(f"<li>{esc(str(l))}</li>" for l in leads) or "<li class='empty'>None.</li>"
                conf_table = (f"<table class='data'><thead><tr><th>Type</th><th>Identifier</th>"
                              f"<th>Confirmation</th></tr></thead><tbody>{conf_rows}</tbody></table>"
                              if confirmed else "<p class='empty'>No cross-confirmed identifiers.</p>")
                return (f"<h2>Intelligence Correlation</h2>"
                        f"<p><b>{esc(corr.get('headline',''))}</b></p>"
                        f"<p>Identity-link confidence: <b>{esc(corr.get('confidence',0))}/100</b> · "
                        f"resolved entities: {esc(corr.get('resolved_entities',0))} · "
                        f"sources: {esc(corr.get('source_count',0))}</p>"
                        f"<h2>Cross-Confirmed Identifiers</h2>{conf_table}"
                        f"<h2>Suggested Next Leads</h2><ul>{leads_html}</ul>")
            if key == "analytics":
                cats: dict[str, int] = {}
                for r in results:
                    c = r.get("category", "other")
                    cats[c] = cats.get(c, 0) + 1
                rows = "".join(f"<tr><td>{esc(c)}</td><td>{n}</td></tr>" for c, n in sorted(cats.items(), key=lambda x: -x[1]))
                return f"<h2>Analytics Summary</h2><table class='data'><thead><tr><th>Category</th><th>Count</th></tr></thead><tbody>{rows}</tbody></table>"
            if key == "nota":
                notes = self._data.get("notes", [])
                if not notes:
                    return '<h2>Notes</h2><p class="empty">No notes.</p>'
                items = "".join(f"<li>{esc(n.get('text',''))}</li>" for n in notes[:50])
                return f"<h2>Notes ({len(notes)})</h2><ul>{items}</ul>"
            return f"<h2>{esc(key.title())}</h2><p class='empty'>Section included.</p>"

        body = "".join(section_html(k) for k, _, _ in _REPORT_SECTIONS)
        verify_note = ("This document is registered. Open ONIX → Reports → Verify Code "
                       "and enter the code below to retrieve and authenticate it.") if registered else \
                      "A verification code is issued when this report is exported."

        return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
        <title>{esc(report_title)}</title>
        <style>
          :root {{ --teal:{branding.BRAND_TEAL}; --cyan:{branding.BRAND_CYAN}; --violet:{branding.BRAND_VIOLET}; --ink:#0B1F3A; }}
          * {{ box-sizing:border-box; }}
          body {{ background:#EEF2F7; color:#1B2B3F; font-family:'Segoe UI',Arial,sans-serif; margin:0; padding:32px; -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
          .page {{ max-width:900px; margin:0 auto; background:#ffffff; border-radius:14px; box-shadow:0 10px 40px rgba(11,31,58,.12); overflow:hidden; }}
          .brandbar {{ height:6px; background:linear-gradient(90deg,var(--teal),var(--cyan) 55%,var(--violet)); }}
          header.head {{ display:flex; align-items:center; justify-content:space-between; padding:22px 36px; border-bottom:1px solid #E4E9F0; }}
          header.head img {{ height:56px; }}
          .class-badge {{ font-size:11px; font-weight:700; letter-spacing:.12em; padding:7px 16px; border-radius:6px; }}
          .class-badge.unclassified {{ background:#E6F7F0; color:#0E8F63; border:1px solid #B7E6D2; }}
          .class-badge.restricted {{ background:#F1ECFC; color:#6D43C7; border:1px solid #D8C9F4; }}
          .class-badge.confidential {{ background:#FEF3E2; color:#B5740A; border:1px solid #F6DBA8; }}
          .class-badge.secret {{ background:#FCE9E9; color:#C0392B; border:1px solid #F3C4C0; }}
          .content {{ padding:8px 40px 36px; }}
          .cover {{ text-align:center; padding:30px 0 10px; }}
          h1 {{ color:var(--ink); font-size:28px; margin:6px 0; }}
          .subtitle {{ color:#7A8AA0; font-size:13px; letter-spacing:.06em; margin:0 0 14px; }}
          h2 {{ color:var(--ink); font-size:18px; margin-top:30px; padding-bottom:6px; position:relative; }}
          h2::after {{ content:""; position:absolute; left:0; bottom:0; width:64px; height:3px; border-radius:3px; background:linear-gradient(90deg,var(--teal),var(--violet)); }}
          table.meta {{ margin:14px auto; border-collapse:collapse; }}
          table.meta td {{ padding:6px 22px; font-size:13px; color:#56657C; }}
          table.meta td:first-child {{ color:var(--ink); font-weight:600; text-align:right; }}
          table.data {{ width:100%; border-collapse:collapse; font-size:12.5px; margin-top:12px; }}
          table.data th {{ background:#F4F7FB; color:#46566E; padding:9px 10px; text-align:left; border-bottom:2px solid #E4E9F0; }}
          table.data td {{ padding:8px 10px; border-bottom:1px solid #EDF1F6; vertical-align:top; }}
          table.data tr:nth-child(even) td {{ background:#FAFBFD; }}
          table.data a {{ color:#1F7FB8; text-decoration:none; }}
          .empty {{ color:#9AA7B8; font-style:italic; }}
          ul {{ color:#3A4A60; font-size:13px; }}
          .seal {{ margin:34px 0 4px; border:1.5px solid #DCE3EC; border-radius:12px; padding:18px 22px; display:flex; align-items:center; gap:22px; background:#FAFBFD; }}
          .seal .mark {{ flex:0 0 auto; }}
          .seal .code {{ font-family:'Consolas','Cascadia Code',monospace; font-size:26px; font-weight:700; letter-spacing:.08em;
                         background:linear-gradient(90deg,var(--teal),var(--cyan),var(--violet)); -webkit-background-clip:text; background-clip:text; color:transparent; }}
          .seal small {{ color:#7A8AA0; }}
          footer {{ text-align:center; color:#8B98AC; font-size:11px; padding:16px; border-top:1px solid #E4E9F0; }}
          @media print {{ body {{ background:#fff; padding:0; }} .page {{ box-shadow:none; border-radius:0; max-width:none; }} }}
        </style></head>
        <body>
          <div class="page">
            <div class="brandbar"></div>
            <header class="head">
              <img src="{logo}" alt="{branding.BRAND_NAME}"/>
              <span class="class-badge {classification.lower()}">{classification}</span>
            </header>
            <div class="content">
              {body}
              <div class="seal">
                <div class="mark"><img src="{branding.logo_data_uri(size=58)}" alt="seal" height="58"/></div>
                <div>
                  <div class="code">{esc(code)}</div>
                  <small>Document verification code · {ts}<br>{verify_note}</small>
                </div>
              </div>
            </div>
            <footer>{branding.BRAND_COPYRIGHT} · Generated by {branding.BRAND_FULL_NAME}</footer>
          </div>
        </body></html>"""

    def _generate_preview(self):
        html = self._build_html()
        if self._web_preview:
            self._web_preview.setHtml(html)
        elif self._preview_text:
            self._preview_text.setPlainText(html)
        self._status_label.setText("Preview ready")
        self._status_label.setStyleSheet(f"color:{Colors.SUCCESS};background:transparent;")

    def _copy_preview(self):
        html = self._build_html()
        QApplication.clipboard().setText(html)
        self._status_label.setText("Copied to clipboard")
        self._status_label.setStyleSheet(f"color:{Colors.SUCCESS};background:transparent;")

    def _export_report(self):
        fmt = self._format_combo.currentText().lower()
        ext_map = {"html": "*.html", "pdf": "*.pdf", "json": "*.json", "txt": "*.txt", "markdown": "*.md"}
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Report",
            f"ONIX_Report_{datetime.now().strftime('%Y%m%d_%H%M')}.{fmt}",
            f"{fmt.upper()} Files ({ext_map.get(fmt, '*.*')})"
        )
        if not path:
            return
        try:
            # Every export is registered under a fresh verification code so it can
            # be retrieved and authenticity-checked later from the Verify box.
            code = document_registry.generate_code()
            self._current_code = code
            html = self._build_html(code=code, registered=True)
            document_registry.register_report(code, html, {
                "title": self._report_title_input.text(),
                "target": self._data.get("target", ""),
                "analyst": self._analyst_name.text(),
                "classification": self._classification.currentText(),
            })

            if fmt == "html":
                Path(path).write_text(html, encoding="utf-8")
            elif fmt == "json":
                payload = dict(self._data)
                payload["verification_code"] = code
                Path(path).write_text(json.dumps(payload, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
            elif fmt in ("txt", "markdown"):
                Path(path).write_text(self._build_text() + f"\n\nVerification code: {code}\n", encoding="utf-8")
            elif fmt == "pdf":
                self._export_pdf(path, code)

            self._show_code(code, Path(path).name)
        except Exception as e:
            self._status_label.setText(f"Export error: {e}")
            self._status_label.setStyleSheet(f"color:{Colors.DANGER_TEXT if hasattr(Colors,'DANGER_TEXT') else '#EF4444'};background:transparent;")

    def _show_code(self, code: str, filename: str):
        self._status_label.setText(f"Exported {filename} · code {code}")
        self._status_label.setStyleSheet(f"color:{Colors.SUCCESS};background:transparent;")
        self._verify_input.setText(code)
        from PyQt6.QtWidgets import QMessageBox
        box = QMessageBox(self)
        box.setWindowTitle("Report Verification Code")
        box.setText(
            f"Report exported and registered.\n\nVerification code:\n\n    {code}\n\n"
            "Enter this code in the Verify box to retrieve and authenticate the report."
        )
        box.setStyleSheet(f"QMessageBox{{background:{Colors.BG_SECONDARY};}} QLabel{{color:{Colors.TEXT_PRIMARY};}}")
        box.exec()

    def _show_cross_report(self):
        """Aggregate every registered report and correlate them (targets, classes)."""
        from collections import Counter
        reports = document_registry.list_reports()
        if not reports:
            self.set_preview_html(self._wrap_html(
                "<h2>Cross-Report Analysis</h2><p class='empty'>No reports registered yet. "
                "Export a report first to build the registry.</p>"))
            self._status_label.setText("No registered reports")
            return

        targets = Counter(r.get("target", "").strip() for r in reports if r.get("target", "").strip())
        classes = Counter(r.get("classification", "UNCLASSIFIED") for r in reports)

        def esc(v):
            return str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

        rows = "".join(
            f"<tr><td><code>{esc(r['code'])}</code></td><td>{esc(r.get('title',''))}</td>"
            f"<td>{esc(r.get('target',''))}</td><td>{esc(r.get('classification',''))}</td>"
            f"<td>{esc(r.get('created',''))}</td></tr>"
            for r in reports[:200]
        )
        shared = [(t, n) for t, n in targets.most_common() if n > 1]
        shared_html = ("".join(f"<li><b>{esc(t)}</b> — appears in {n} reports</li>" for t, n in shared)
                       or "<li class='empty'>No target appears in more than one report.</li>")
        class_html = "".join(f"<li>{esc(c)}: {n}</li>" for c, n in classes.most_common())

        html = f"""
        <h2>Cross-Report Analysis</h2>
        <p>Aggregating <b>{len(reports)}</b> registered report(s).</p>
        <h2>Correlated Targets</h2><ul>{shared_html}</ul>
        <h2>By Classification</h2><ul>{class_html}</ul>
        <h2>All Reports</h2>
        <table class='data'><thead><tr><th>Code</th><th>Title</th><th>Target</th>
        <th>Class</th><th>Created</th></tr></thead><tbody>{rows}</tbody></table>"""
        self.set_preview_html(self._wrap_html(html))
        self._status_label.setText(f"Cross-report analysis — {len(reports)} reports, {len(shared)} shared target(s)")
        self._status_label.setStyleSheet(f"color:{Colors.SUCCESS};background:transparent;")

    def _wrap_html(self, body: str) -> str:
        """Wrap a fragment in the branded light document shell (for analysis views)."""
        logo = branding.logo_data_uri(size=56, with_wordmark=True)
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
          body{{background:#EEF2F7;color:#1B2B3F;font-family:'Segoe UI',Arial,sans-serif;margin:0;padding:28px;}}
          .page{{max-width:900px;margin:0 auto;background:#fff;border-radius:14px;overflow:hidden;box-shadow:0 10px 40px rgba(11,31,58,.12);}}
          .brandbar{{height:6px;background:linear-gradient(90deg,{branding.BRAND_TEAL},{branding.BRAND_CYAN} 55%,{branding.BRAND_VIOLET});}}
          .content{{padding:20px 36px 32px;}}
          header{{padding:18px 36px 0;}} header img{{height:46px;}}
          h2{{color:#0B1F3A;font-size:18px;margin-top:24px;border-bottom:2px solid #E4E9F0;padding-bottom:6px;}}
          ul{{color:#3A4A60;font-size:13px;}} code{{color:#1F7FB8;}}
          table.data{{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:10px;}}
          table.data th{{background:#F4F7FB;color:#46566E;padding:9px;text-align:left;border-bottom:2px solid #E4E9F0;}}
          table.data td{{padding:8px 9px;border-bottom:1px solid #EDF1F6;}}
          .empty{{color:#9AA7B8;font-style:italic;}}
        </style></head><body><div class="page"><div class="brandbar"></div>
        <header><img src="{logo}"/></header><div class="content">{body}</div></div></body></html>"""

    def _verify_code(self):
        code = self._verify_input.text().strip()
        if not code:
            return
        result = document_registry.verify_code(code)
        if not result["found"]:
            self._status_label.setText(f"Code {code} not found")
            self._status_label.setStyleSheet(f"color:{Colors.WARNING_TEXT};background:transparent;")
            return
        # Re-display the exact registered document and report its integrity.
        if result["html"]:
            self.set_preview_html(result["html"])
        meta = result["meta"]
        if result["integrity_ok"]:
            self._status_label.setText(f"Verified · {meta.get('title','')} · {meta.get('created','')}")
            self._status_label.setStyleSheet(f"color:{Colors.SUCCESS};background:transparent;")
        else:
            self._status_label.setText("Code valid but the stored file was modified — integrity check FAILED")
            self._status_label.setStyleSheet(f"color:{Colors.DANGER_TEXT};background:transparent;")

    def _build_text(self) -> str:
        title = self._report_title_input.text()
        analyst = self._analyst_name.text() or "Unknown"
        ts = datetime.now().strftime("%Y-%m-%d %H:%M")
        lines = [f"{'='*60}", f"  {title}", f"  {ts} — Analyst: {analyst}", f"{'='*60}\n"]
        results = self._data.get("results", [])
        if "results" in self._active_sections():
            lines.append(f"RESULTS ({len(results)})\n" + "-"*40)
            for r in results[:200]:
                lines.append(f"  [{r.get('source','')}] {r.get('title','')[:80]}")
                if r.get("url"):
                    lines.append(f"    URL: {r['url']}")
            lines.append("")
        return "\n".join(lines)

    def _export_pdf(self, path: str, code: str = ""):
        """Professional multi-page PDF via the branded fpdf2 builder (cover +
        brief + drawn statistics + findings by category + authentication page
        with analyst/device/verification-code and the circular seal)."""
        from core.reports import report_builder
        data = dict(self._data)
        data["verification_code"] = code
        data["device_id"] = self._device_id_input.text().strip() \
            if hasattr(self, "_device_id_input") else ""
        written = report_builder.build_pdf(
            data, path,
            title=self._report_title_input.text() or None,
            analyst=self._analyst_name.text().strip() or "Unknown",
            classification=self._classification.currentText(),
            narrative=str(data.get("narrative") or ""),
        )
        if not written:   # fpdf2 missing — graceful text fallback
            Path(path).write_text(
                self._build_text()
                + (f"\n\nVerification code: {code}\n" if code else ""),
                encoding="utf-8")

    def set_preview(self, text: str):
        if self._preview_text:
            self._preview_text.setPlainText(text)
        elif self._web_preview:
            self._web_preview.setHtml(f"<pre style='background:#0f172a;color:#cbd5e1;padding:20px;font-size:12px;'>{text}</pre>")
        self._status_label.setText("Report generated")
        self._status_label.setStyleSheet(f"color:{Colors.SUCCESS};background:transparent;")

    def set_preview_html(self, html: str):
        if self._web_preview:
            self._web_preview.setHtml(html)
        elif self._preview_text:
            self._preview_text.setHtml(html)
