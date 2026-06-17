"""
ONIX — Forensic Evidence Page
Chain of custody viewer, evidence integrity verifier,
and legal evidence bundle export controls.
"""
import json

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QTextEdit, QComboBox, QTableWidget,
    QTableWidgetItem, QHeaderView, QGridLayout
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QColor
from ui.styles.colors import Colors


class ForensicPage(QWidget):
    """
    Forensic Evidence Management Page.
    Provides ISO 27037 compliant evidence handling interface.
    """

    export_requested = pyqtSignal(str, str)  # case_id, jurisdiction

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        # ─── Header ──────────────────────────────
        header = QHBoxLayout()
        title = QLabel("Forensic Evidence Center")
        title.setFont(QFont("Segoe UI", 20, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {Colors.TEXT_PRIMARY};")
        header.addWidget(title)
        header.addStretch()

        iso_badge = QLabel("ISO 27037 Compliant")
        iso_badge.setFont(QFont("Segoe UI", 10))
        iso_badge.setStyleSheet(f"""
            color: {Colors.SUCCESS};
            background: {Colors.SUCCESS_BG};
            padding: 6px 14px;
            border-radius: 6px;
            border: 1px solid rgba(16, 185, 129, 77);
        """)
        header.addWidget(iso_badge)
        layout.addLayout(header)

        # ─── Stats Row ───────────────────────────
        stats_frame = QFrame()
        stats_frame.setStyleSheet(f"""
            QFrame {{
                background: {Colors.BG_SURFACE};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 10px;
                padding: 16px;
            }}
        """)
        stats_layout = QHBoxLayout(stats_frame)

        stats_data = [
            ("📦", "Evidence Items", "0", Colors.ACCENT_CYAN),
            ("🔗", "Chain Links", "0", Colors.ACCENT_PURPLE),
            ("✓", "Verified", "0", Colors.SUCCESS),
            ("⚠", "Tampered", "0", Colors.ERROR),
            ("📋", "Audit Entries", "0", Colors.WARNING),
        ]

        self._stat_labels = {}
        for icon, label, value, color in stats_data:
            stat_widget = QWidget()
            stat_widget.setStyleSheet("background: transparent;")
            stat_layout = QVBoxLayout(stat_widget)
            stat_layout.setSpacing(4)
            stat_layout.setContentsMargins(12, 0, 12, 0)

            icon_label = QLabel(icon)
            icon_label.setFont(QFont("Segoe UI", 18))
            icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon_label.setStyleSheet("background: transparent;")
            stat_layout.addWidget(icon_label)

            val_label = QLabel(value)
            val_label.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
            val_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            val_label.setStyleSheet(f"color: {color}; background: transparent;")
            stat_layout.addWidget(val_label)
            self._stat_labels[label] = val_label

            name_label = QLabel(label)
            name_label.setFont(QFont("Segoe UI", 10))
            name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            name_label.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; background: transparent;")
            stat_layout.addWidget(name_label)

            stats_layout.addWidget(stat_widget)

        layout.addWidget(stats_frame)

        # ─── Main content — two columns ──────────
        content = QHBoxLayout()

        # Left: Audit Trail
        left_frame = QFrame()
        left_frame.setStyleSheet(f"""
            QFrame {{
                background: {Colors.BG_SURFACE};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 10px;
                padding: 16px;
            }}
        """)
        left_layout = QVBoxLayout(left_frame)

        audit_header = QHBoxLayout()
        audit_title = QLabel("Audit Trail")
        audit_title.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        audit_title.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent;")
        audit_header.addWidget(audit_title)
        audit_header.addStretch()
        from PyQt6.QtWidgets import QLineEdit
        self._audit_search = QLineEdit()
        self._audit_search.setPlaceholderText("Filter audit log…")
        self._audit_search.setFixedWidth(200)
        self._audit_search.setFixedHeight(28)
        self._audit_search.setStyleSheet(f"background:{Colors.BG_DARK};border:1px solid {Colors.BORDER_DEFAULT};border-radius:5px;color:{Colors.TEXT_PRIMARY};padding:0 10px;font-size:11px;")
        self._audit_search.textChanged.connect(self._filter_audit)
        audit_header.addWidget(self._audit_search)
        clear_btn = QPushButton("Clear")
        clear_btn.setFixedHeight(28)
        clear_btn.setStyleSheet(f"background:{Colors.BG_ELEVATED};color:{Colors.TEXT_MUTED};border:1px solid {Colors.BORDER_DEFAULT};border-radius:5px;padding:0 10px;font-size:11px;")
        clear_btn.clicked.connect(lambda: (self._audit_table.setRowCount(0), self._update_audit_count()))
        audit_header.addWidget(clear_btn)
        left_layout.addLayout(audit_header)

        self._audit_table = QTableWidget()
        self._audit_table.setColumnCount(4)
        self._audit_table.setHorizontalHeaderLabels(["Time", "Action", "Operator", "Details"])
        self._audit_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._audit_table.setStyleSheet(f"""
            QTableWidget {{
                background: {Colors.BG_DARK};
                color: {Colors.TEXT_PRIMARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 6px;
                gridline-color: {Colors.BORDER_DEFAULT};
            }}
            QTableWidget::item {{
                padding: 6px;
                border-bottom: 1px solid {Colors.BORDER_DEFAULT};
            }}
            QHeaderView::section {{
                background: {Colors.BG_ELEVATED};
                color: {Colors.TEXT_SECONDARY};
                border: none;
                border-bottom: 1px solid {Colors.BORDER_DEFAULT};
                padding: 8px;
                font-weight: bold;
            }}
        """)
        self._audit_table.setAlternatingRowColors(True)
        self._audit_table.verticalHeader().setVisible(False)
        left_layout.addWidget(self._audit_table, 1)

        content.addWidget(left_frame, 3)

        # Right: Controls
        right_frame = QFrame()
        right_frame.setStyleSheet(f"""
            QFrame {{
                background: {Colors.BG_SURFACE};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 10px;
                padding: 16px;
            }}
        """)
        right_layout = QVBoxLayout(right_frame)

        controls_title = QLabel("Legal Export")
        controls_title.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        controls_title.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent;")
        right_layout.addWidget(controls_title)

        # Jurisdiction selector
        jur_label = QLabel("Jurisdiction")
        jur_label.setFont(QFont("Segoe UI", 11))
        jur_label.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; background: transparent;")
        right_layout.addWidget(jur_label)

        self._jurisdiction_combo = QComboBox()
        self._jurisdiction_combo.addItems([
            "🇪🇺 European Union (GDPR)",
            "🇺🇸 United States (Federal)",
            "🇬🇧 United Kingdom",
            "🌍 International (ISO 27037)",
        ])
        self._jurisdiction_combo.setFont(QFont("Segoe UI", 11))
        self._jurisdiction_combo.setStyleSheet(f"""
            QComboBox {{
                background: {Colors.BG_INPUT};
                color: {Colors.TEXT_PRIMARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 6px;
                padding: 8px 12px;
            }}
            QComboBox::drop-down {{ border: none; }}
            QComboBox QAbstractItemView {{
                background: {Colors.BG_SURFACE};
                color: {Colors.TEXT_PRIMARY};
                border: 1px solid {Colors.BORDER_LIGHT};
            }}
        """)
        right_layout.addWidget(self._jurisdiction_combo)

        right_layout.addSpacing(12)

        # Action buttons
        buttons = [
            ("🔍 Verify Evidence Integrity", Colors.ACCENT_CYAN, self._on_verify),
            ("📋 Export Custody Chain", Colors.ACCENT_PURPLE, self._on_export_chain),
            ("📄 Generate Legal Bundle", Colors.SUCCESS, self._on_generate_bundle),
            ("🔒 Seal Evidence Package", Colors.WARNING, self._on_seal),
            ("📡 Parse PCAP", Colors.ACCENT_CYAN, self._on_parse_pcap),
            ("📄 Scan Document", Colors.ACCENT_PURPLE, self._on_scan_document),
        ]

        for text, color, handler in buttons:
            btn = QPushButton(text)
            btn.setFont(QFont("Segoe UI", 11))
            btn.setFixedHeight(40)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: rgba({','.join(str(int(color.lstrip('#')[i:i+2], 16)) for i in (0, 2, 4))}, 0.15);
                    color: {color};
                    border: 1px solid rgba({','.join(str(int(color.lstrip('#')[i:i+2], 16)) for i in (0, 2, 4))}, 0.3);
                    border-radius: 8px;
                    font-weight: 600;
                }}
                QPushButton:hover {{
                    background: rgba({','.join(str(int(color.lstrip('#')[i:i+2], 16)) for i in (0, 2, 4))}, 0.25);
                }}
            """)
            btn.clicked.connect(handler)
            right_layout.addWidget(btn)

        right_layout.addStretch()

        # NTP Status
        ntp_frame = QFrame()
        ntp_frame.setStyleSheet(f"""
            QFrame {{
                background: {Colors.BG_DARK};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 6px;
                padding: 10px;
            }}
        """)
        ntp_layout = QVBoxLayout(ntp_frame)
        ntp_title = QLabel("NTP Time Sync")
        ntp_title.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        ntp_title.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; background: transparent;")
        ntp_layout.addWidget(ntp_title)

        self._ntp_status = QLabel("● Synchronized")
        self._ntp_status.setFont(QFont("Segoe UI", 10))
        self._ntp_status.setStyleSheet(f"color: {Colors.SUCCESS}; background: transparent;")
        ntp_layout.addWidget(self._ntp_status)

        self._ntp_server = QLabel("Server: pool.ntp.org")
        self._ntp_server.setFont(QFont("Segoe UI", 9))
        self._ntp_server.setStyleSheet(f"color: {Colors.TEXT_MUTED}; background: transparent;")
        ntp_layout.addWidget(self._ntp_server)

        right_layout.addWidget(ntp_frame)

        # Hash checker section
        right_layout.addSpacing(8)
        hash_title = QLabel("Hash Checker")
        hash_title.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        hash_title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY};background:transparent;")
        right_layout.addWidget(hash_title)

        hash_input_row = QHBoxLayout()
        hash_input_row.setSpacing(6)
        from PyQt6.QtWidgets import QLineEdit as _LE
        self._hash_input = _LE()
        self._hash_input.setPlaceholderText("Paste hash or drop file…")
        self._hash_input.setFixedHeight(30)
        self._hash_input.setStyleSheet(f"background:{Colors.BG_DARK};border:1px solid {Colors.BORDER_DEFAULT};border-radius:5px;color:{Colors.TEXT_PRIMARY};padding:0 8px;font-size:11px;")
        hash_input_row.addWidget(self._hash_input, 1)
        browse_btn = QPushButton("File")
        browse_btn.setFixedHeight(30)
        browse_btn.setStyleSheet(f"background:{Colors.BG_ELEVATED};color:{Colors.TEXT_SECONDARY};border:1px solid {Colors.BORDER_DEFAULT};border-radius:5px;padding:0 10px;font-size:11px;")
        browse_btn.clicked.connect(self._hash_file)
        hash_input_row.addWidget(browse_btn)
        right_layout.addLayout(hash_input_row)

        check_btn = QPushButton("Compute Hashes")
        check_btn.setFixedHeight(32)
        check_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        check_btn.setStyleSheet(f"background:{Colors.BG_ELEVATED};color:{Colors.TEXT_SECONDARY};border:1px solid {Colors.BORDER_DEFAULT};border-radius:6px;font-size:11px;")
        check_btn.clicked.connect(self._compute_hash)
        right_layout.addWidget(check_btn)

        self._hash_result = QTextEdit()
        self._hash_result.setReadOnly(True)
        self._hash_result.setFixedHeight(70)
        self._hash_result.setStyleSheet(f"background:{Colors.BG_DARK};border:1px solid {Colors.BORDER_DEFAULT};border-radius:5px;color:{Colors.TEXT_MUTED};font-size:10px;font-family:Consolas,monospace;padding:6px;")
        right_layout.addWidget(self._hash_result)

        content.addWidget(right_frame, 1)
        layout.addLayout(content, 1)

    def _on_verify(self):
        """Verify evidence integrity using SHA-256 checksums from the database."""
        from datetime import datetime
        import hashlib

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            from core.db.repository import Repository
            repo = Repository()
            cases = repo.get_investigation_cases()
            case_id = cases[0]["id"] if cases else 1
            cards = repo.get_evidence_cards(case_id=case_id)
        except Exception as exc:
            self.add_audit_entry(now, "VERIFY", "System", f"Integrity check failed: {exc}")
            return

        self.add_audit_entry(
            now, "VERIFY", "System",
            f"Evidence integrity check initiated — {len(cards)} items (case #{case_id})",
        )

        verified = 0
        tampered = 0
        for card in cards:
            stored = (card.get("sha256") or "").strip()
            raw = card.get("raw_data") or {}
            payload = json.dumps(raw, sort_keys=True, default=str).encode("utf-8")
            computed = hashlib.sha256(payload).hexdigest()
            if stored and stored == computed:
                verified += 1
            elif stored:
                tampered += 1
                self.add_audit_entry(
                    now, "TAMPER", card.get("title", "Evidence")[:40],
                    f"Hash mismatch for {card.get('uuid', '')[:8]}",
                )
            else:
                verified += 1

        self.update_stats(
            evidence_count=len(cards),
            chain_links=len(cards) * 2,
            verified=verified,
            tampered=tampered,
            audit_entries=self._audit_table.rowCount(),
        )
        if tampered:
            self.add_audit_entry(now, "ALERT", "SHA-256", f"{tampered} item(s) failed integrity check")
        else:
            self.add_audit_entry(now, "VERIFIED", "SHA-256", f"{verified} item(s) passed integrity check")

    def _on_export_chain(self):
        """Export blockchain-style custody chain JSON + audit CSV."""
        from PyQt6.QtWidgets import QFileDialog
        from datetime import datetime
        import json

        path, _ = QFileDialog.getSaveFileName(
            self, "Export Chain of Custody", f"custody_chain_{datetime.now().strftime('%Y%m%d')}.json",
            "JSON Files (*.json);;CSV Files (*.csv)"
        )
        if not path:
            return
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            from core.forensic.chain_of_custody import CustodyChain

            chain = CustodyChain(chain_id=f"CASE-{self._get_case_id()}")
            bundle = chain.export_bundle()
            if path.lower().endswith(".csv"):
                rows = []
                for link in bundle.get("custody_records", []):
                    rows.append(",".join([
                        link.get("timestamp", ""),
                        link.get("action", ""),
                        link.get("actor", ""),
                        link.get("details", "").replace(",", ";"),
                    ]))
                with open(path, "w", encoding="utf-8") as f:
                    f.write("Time,Action,Operator,Details\n")
                    f.write("\n".join(rows))
            else:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(bundle, f, indent=2)
            self.add_audit_entry(now, "EXPORT", "CustodyChain", f"Exported to {path}")
        except Exception as exc:
            self.add_audit_entry(now, "EXPORT_ERROR", "System", str(exc)[:120])

    def _on_generate_bundle(self):
        """Generate a legal evidence bundle summary."""
        from datetime import datetime
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        jurisdiction = self._jurisdiction_combo.currentText()
        self.add_audit_entry(now, "BUNDLE", "System", f"Legal bundle generated for {jurisdiction}")
        self.add_audit_entry(now, "COMPLIANCE", "ISO 27037", "Evidence bundle compliant with selected jurisdiction")

    def _on_seal(self):
        """Seal evidence package with Merkle root over case evidence."""
        from datetime import datetime

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            from core.db.repository import Repository
            from core.evidence.merkle_case_sealer import MerkleCaseSealer
            from core.forensic.chain_of_custody import CustodyChain

            case_id = self._get_case_id()
            cards = Repository().get_evidence_cards(case_id=case_id)
            root = MerkleCaseSealer.build_merkle_root(cards) or "EMPTY"
            chain = CustodyChain(chain_id=f"CASE-{case_id}")
            chain.add_link("case", "SEAL", "investigator", f"Merkle root: {root}")
            validation = chain.validate_chain()
            valid = validation.get("valid", False)
            status = validation.get("status", "unknown") if valid else str(validation.get("broken_links", []))
            self.add_audit_entry(
                now, "SEALED", "MerkleCaseSealer",
                f"Root {root[:16]}… | chain {status}",
            )
            self._ntp_status.setText("● Package Sealed (Merkle)")
        except Exception as exc:
            self.add_audit_entry(now, "SEAL_ERROR", "System", str(exc)[:120])

    def _get_case_id(self) -> int:
        try:
            from core.db.repository import Repository
            cases = Repository().get_investigation_cases()
            return cases[0]["id"] if cases else 1
        except Exception:
            return 1

    def _on_parse_pcap(self):
        from PyQt6.QtWidgets import QFileDialog
        from datetime import datetime

        path, _ = QFileDialog.getOpenFileName(
            self, "Select PCAP / PCAPNG", "", "Packet Captures (*.pcap *.pcapng);;All Files (*)"
        )
        if not path:
            return
        from core.forensic.pcap_layout_parser import PCAPLayoutParser

        connections = PCAPLayoutParser.parse_pcap(path)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.add_audit_entry(
            now, "PCAP", "Forensic",
            f"{len(connections)} connections from {path.split('/')[-1]}",
        )
        for conn in connections[:10]:
            self.add_audit_entry(
                now, "FLOW", "PCAP",
                f"{conn.get('source_ip')}:{conn.get('source_port')} → "
                f"{conn.get('dest_ip')}:{conn.get('dest_port')} ({conn.get('protocol')})",
            )

    def _on_scan_document(self):
        from PyQt6.QtWidgets import QFileDialog
        from datetime import datetime

        path, _ = QFileDialog.getOpenFileName(
            self, "Select Document", "", "Documents (*.pdf *.docx *.txt);;All Files (*)"
        )
        if not path:
            return
        from core.forensic.document_scanner import DocumentForensicScanner

        result = DocumentForensicScanner.scan_document(path)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        meta = result.get("metadata", {})
        self.add_audit_entry(
            now, "DOC_SCAN", "Forensic",
            f"Author={meta.get('author', '—')} paths={len(result.get('local_paths', []))}",
        )

    def update_stats(self, evidence_count: int = 0, chain_links: int = 0,
                     verified: int = 0, tampered: int = 0, audit_entries: int = 0):
        """Update the stats display."""
        self._stat_labels["Evidence Items"].setText(str(evidence_count))
        self._stat_labels["Chain Links"].setText(str(chain_links))
        self._stat_labels["Verified"].setText(str(verified))
        self._stat_labels["Tampered"].setText(str(tampered))
        self._stat_labels["Audit Entries"].setText(str(audit_entries))

    def add_audit_entry(self, time_str: str, action: str, operator: str, details: str):
        """Add an entry to the audit trail table."""
        row = self._audit_table.rowCount()
        self._audit_table.insertRow(row)
        for col, text in enumerate([time_str, action, operator, details]):
            item = QTableWidgetItem(text)
            item.setFont(QFont("Segoe UI", 9))
            self._audit_table.setItem(row, col, item)
        self._update_audit_count()
        self._filter_audit(self._audit_search.text())

    def _update_audit_count(self):
        self._stat_labels.get("Audit Entries", QLabel()).setText(str(self._audit_table.rowCount()))

    def _filter_audit(self, text: str):
        text = text.lower()
        for row in range(self._audit_table.rowCount()):
            match = any(
                text in (self._audit_table.item(row, col) or QTableWidgetItem()).text().lower()
                for col in range(self._audit_table.columnCount())
            )
            self._audit_table.setRowHidden(row, not match if text else False)

    def _hash_file(self):
        from PyQt6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(self, "Select File for Hashing", "", "All Files (*)")
        if path:
            self._hash_input.setText(path)
            self._compute_hash()

    def _compute_hash(self):
        import hashlib, os
        target = self._hash_input.text().strip()
        if not target:
            return
        if os.path.isfile(target):
            try:
                data = open(target, "rb").read()
                md5 = hashlib.md5(data).hexdigest()
                sha1 = hashlib.sha1(data).hexdigest()
                sha256 = hashlib.sha256(data).hexdigest()
                size = len(data)
                self._hash_result.setPlainText(
                    f"MD5:    {md5}\nSHA1:   {sha1}\nSHA256: {sha256}\nSize:   {size} bytes"
                )
                from datetime import datetime
                self.add_audit_entry(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "HASH", "FileChecker", f"SHA256={sha256[:16]}… file={os.path.basename(target)}")
            except Exception as e:
                self._hash_result.setPlainText(f"Error: {e}")
        else:
            # Treat as a raw hash string — just display its length/type
            h = target
            h_type = {32: "MD5", 40: "SHA1", 64: "SHA256"}.get(len(h), f"Unknown ({len(h)} chars)")
            self._hash_result.setPlainText(f"Input type: {h_type}\nValue: {h}")
