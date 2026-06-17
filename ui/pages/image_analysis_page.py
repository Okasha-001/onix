"""
Image evidence analysis page.

Provides deep digital forensics capabilities:
1. Deep EXIF & Metadata Analyzer (Camera, Software used, Decoded GPS dec coords)
2. Image Modification & Error Level Analysis (ELA Heatmap with side-by-side viewer)
3. Video Keyframe Shot-Boundary Ingestor & Scene transitions grid
4. JPEG Binary Hex Marker Auditor & Steganography trailing payload scanner
5. Document (PDF/DOCX) Forensic Tree & White-on-White / Zero-Font Hidden Text Detector
6. Acoustic Voiceprint Spectrum Analyzer (PCM WAV)
7. OCR Text extraction and basic phash image fingerprinting
"""
from __future__ import annotations

import os
import hashlib
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QFileDialog, QProgressBar, QScrollArea, QSplitter,
    QTabWidget, QTableWidget, QTableWidgetItem, QHeaderView,
    QSlider, QAbstractItemView
)
from PyQt6.QtCore import Qt, QObject, pyqtSignal
from PyQt6.QtGui import QFont, QPixmap

from ui.styles.colors import Colors
from core.utils.url_validator import safe_open_url
from core.media.exif_analyzer import ExifAnalyzer
from core.media.ela_analyzer import ELAAnalyzer

# New local forensic imports
from core.media.video_shot_detector import VideoShotDetector
from core.media.prnu_analyzer import PRNUAnalyzer
from core.media.audio_tamper_detector import AudioTamperDetector
from core.forensic.jpeg_hex_checker import JPEGHexChecker
from core.forensic.document_scanner import DocumentForensicScanner
from core.forensic.hidden_text_detector import HiddenTextDetector
from core.forensic.exif_thumbnail_carver import EXIFThumbnailCarver
from core.forensic.binary_header_reader import BinaryHeaderReader
from core.forensic.sqlite_wal_carver import SQLiteWALCarver
from core.forensic.typography_forensics import TypographyForensics
from core.forensic.office_metadata_stripper import OfficeDocumentStripper
from core.forensic.archive_inspector import ArchiveInspector
from core.media.voiceprint_analyzer import VoiceprintAnalyzer


class VisionWorker(QObject):
    progress = pyqtSignal(int, str)
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, image_paths: list[str]):
        super().__init__()
        self.image_paths = image_paths

    def start(self):
        from core.dispatcher.task_dispatcher import TaskDispatcher, TaskPriority, TaskType
        TaskDispatcher.instance().submit(
            callable=self.run,
            task_type=TaskType.FORENSIC,
            priority=TaskPriority.HIGH,
            name="vision_forensics",
            retryable=False,
        )

    def run(self):
        try:
            from core.engine.image_analyzer import ImageAnalyzer
            analyzer = ImageAnalyzer()
            all_results = []
            total = max(1, len(self.image_paths))
            
            # Make sure temp directory for ELA heatmap exists
            ela_dir = Path("data/temp_ela")
            ela_dir.mkdir(parents=True, exist_ok=True)
            keyframe_dir = Path("data/temp_keyframes")
            keyframe_dir.mkdir(parents=True, exist_ok=True)

            for idx, image_path in enumerate(self.image_paths, start=1):
                ext = Path(image_path).suffix.lower()
                self.progress.emit(int((idx - 1) / total * 100) + 10, f"Analyzing {Path(image_path).name}")
                
                # Default empty structures
                base_results = []
                exif_results = {"status": "none"}
                ela_results = {"success": False, "heatmap_path": None}
                video_results = {"success": False, "keyframes": []}
                hex_results = {"status": "none"}
                doc_results = {"status": "none"}
                voice_results = {"status": "none"}
                binary_results = {"status": "none"}
                wal_results = []
                archive_results = []

                if ext in [".png", ".jpg", ".jpeg", ".bmp", ".webp"]:
                    self.progress.emit(int((idx - 1) / total * 100) + 20, "Extracting standard OCR & metadata")
                    base_results = analyzer.analyze(image_path, api_keys={}, enable_face_search=False)
                    
                    self.progress.emit(int((idx - 1) / total * 100) + 40, "Extracting deep EXIF tags")
                    exif_results = ExifAnalyzer.analyze(image_path)
                    
                    h = hashlib.md5(image_path.encode("utf-8")).hexdigest()[:10]
                    ela_path = str(ela_dir / f"{h}_ela.jpg")
                    self.progress.emit(int((idx - 1) / total * 100) + 60, "Generating ELA compression heatmap")
                    ela_success = ELAAnalyzer.analyze(image_path, ela_path, quality=95, scale=15.0)
                    ela_results = {"success": ela_success, "heatmap_path": ela_path if ela_success else None}
                    prnu_path = str(ela_dir / f"{h}_prnu.png")
                    ela_results["prnu"] = PRNUAnalyzer.isolate_noise(image_path, prnu_path)
                    
                    if ext in [".jpg", ".jpeg"]:
                        self.progress.emit(int((idx - 1) / total * 100) + 80, "Auditing binary JPEG markers")
                        hex_results = JPEGHexChecker.audit_jpeg(image_path)
                        thumb_path = str(ela_dir / f"{h}_embedded_thumb.jpg")
                        hex_results["exif_thumbnail"] = EXIFThumbnailCarver.carve_thumbnail(image_path, thumb_path)

                elif ext in [".mp4", ".avi", ".mkv"]:
                    self.progress.emit(int((idx - 1) / total * 100) + 50, "Running scene shot boundary detection")
                    keyframes = VideoShotDetector.detect_keyframes(image_path, output_dir=str(keyframe_dir))
                    video_results = {"success": len(keyframes) > 0, "keyframes": keyframes}

                elif ext in [".pdf", ".docx", ".xlsx"]:
                    self.progress.emit(int((idx - 1) / total * 100) + 40, "Extracting binary metadata tree")
                    doc_results = DocumentForensicScanner.scan_document(image_path)
                    
                    self.progress.emit(int((idx - 1) / total * 100) + 70, "Scanning for hidden/white text layers")
                    hidden_results = HiddenTextDetector.scan_for_hidden_text(image_path)
                    doc_results["hidden_text"] = hidden_results
                    doc_results["typography"] = TypographyForensics.audit_fonts(image_path, 2000)
                    if ext in [".docx", ".xlsx"]:
                        doc_results["office_revisions"] = OfficeDocumentStripper.carve_revisions(image_path)

                elif ext in [".wav"]:
                    self.progress.emit(int((idx - 1) / total * 100) + 60, "Profiling acoustic voice spectrum")
                    voice_results = VoiceprintAnalyzer.extract_voiceprint(image_path)
                    voice_results["tamper"] = AudioTamperDetector.audit_audio(image_path)

                elif ext in [".exe", ".dll", ".elf", ".bin"]:
                    self.progress.emit(int((idx - 1) / total * 100) + 50, "Reading executable binary headers")
                    binary_results = BinaryHeaderReader.audit_binary(image_path)

                elif ext in [".wal", ".journal"]:
                    self.progress.emit(int((idx - 1) / total * 100) + 50, "Carving SQLite journal records")
                    wal_results = SQLiteWALCarver.carve_journal(image_path)

                elif ext in [".zip"]:
                    self.progress.emit(int((idx - 1) / total * 100) + 50, "Inspecting archive central directory")
                    archive_results = ArchiveInspector.inspect_zip(image_path)

                # Ingest with cryptographic deduplication & semantic fusion into the database
                try:
                    from core.evidence.media_deduplicator import MediaDeduplicator
                    from core.db.repository import Repository
                    
                    evidence_type = "media"
                    if ext in [".mp4", ".avi", ".mkv"]:
                        evidence_type = "video"
                    elif ext in [".pdf", ".docx", ".xlsx"]:
                        evidence_type = "document"
                    elif ext in [".wav"]:
                        evidence_type = "audio"
                    elif ext in [".exe", ".dll", ".elf", ".bin"]:
                        evidence_type = "binary"
                    elif ext in [".wal", ".journal"]:
                        evidence_type = "database_journal"
                    elif ext in [".zip"]:
                        evidence_type = "archive"
                        
                    repo = Repository()
                    abs_path = str(Path(image_path).resolve().as_posix())
                    MediaDeduplicator.ingest_with_fusion(
                        case_id=1,
                        title=Path(image_path).name,
                        description=f"Ingested via OSINT Forensics Hub. Ext: {ext.upper()}",
                        evidence_type=evidence_type,
                        source_platform="Local Upload",
                        source_url=f"file:///{abs_path}",
                        filepath=image_path,
                        db_repo=repo
                    )
                except Exception as ex_ing:
                    print(f"Deduplication Ingestion failed for {image_path}: {ex_ing}")

                all_results.append({
                    "path": image_path,
                    "ext": ext,
                    "results": base_results,
                    "exif": exif_results,
                    "ela": ela_results,
                    "video": video_results,
                    "hex": hex_results,
                    "doc": doc_results,
                    "voice": voice_results,
                    "binary": binary_results,
                    "wal": wal_results,
                    "archive": archive_results
                })
                
            self.progress.emit(100, "Analysis complete")
            self.finished.emit(all_results)
        except Exception as e:
            self.error.emit(str(e))


class ImageAnalysisPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.files_to_analyze: list[str] = []
        self._setup_ui()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        header = QHBoxLayout()
        title = QLabel("OSINT & Forensics Analysis Hub")
        title.setStyleSheet(f"font-family:'Segoe UI'; font-size:24px; font-weight:bold; color:{Colors.TEXT_PRIMARY};")
        header.addWidget(title)
        header.addStretch()

        self.upload_btn = QPushButton("Upload Media & Docs")
        self.upload_btn.setStyleSheet(self._button_style(accent=True))
        self.upload_btn.clicked.connect(self._upload_images)
        header.addWidget(self.upload_btn)
        main_layout.addLayout(header)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setStyleSheet(f"QSplitter::handle {{ background-color: {Colors.BORDER_DEFAULT}; }}")

        left_col = QFrame()
        left_layout = QVBoxLayout(left_col)
        left_layout.setContentsMargins(0, 0, 10, 0)

        self.preview_frame = QFrame()
        self.preview_frame.setStyleSheet(f"background-color:{Colors.BG_SECONDARY}; border:2px dashed {Colors.BORDER_DEFAULT}; border-radius:8px;")
        self.preview_frame.setMinimumHeight(300)
        preview_layout = QVBoxLayout(self.preview_frame)
        self.img_label = QLabel("Upload forensics files\n(Images, Videos, PDFs, WAV, Archives, Binaries)")
        self.img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img_label.setStyleSheet(f"color:{Colors.TEXT_SECONDARY}; font-size:16px;")
        preview_layout.addWidget(self.img_label)
        left_layout.addWidget(self.preview_frame)

        self.file_label = QLabel("")
        self.file_label.setWordWrap(True)
        self.file_label.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};")
        left_layout.addWidget(self.file_label)

        self.analyze_btn = QPushButton("Analyze Evidence")
        self.analyze_btn.setStyleSheet(self._button_style(accent=True))
        self.analyze_btn.clicked.connect(self._start_analysis)
        self.analyze_btn.setEnabled(False)
        left_layout.addWidget(self.analyze_btn)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setStyleSheet(f"QProgressBar {{ background-color: {Colors.BG_SECONDARY}; border: 1px solid {Colors.BORDER_DEFAULT}; border-radius: 4px; text-align: center; color: white; }} QProgressBar::chunk {{ background-color: {Colors.ACCENT_CYAN}; }}")
        self.progress_bar.hide()
        left_layout.addWidget(self.progress_bar)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet(f"color:{Colors.ACCENT_CYAN}; font-weight:bold;")
        self.status_label.hide()
        left_layout.addWidget(self.status_label)
        left_layout.addStretch()
        self.splitter.addWidget(left_col)

        # RIGHT COLUMN: Premium Forensics Hub with QTabWidget
        self.right_col = QFrame()
        self.right_col.setStyleSheet(f"background-color:{Colors.BG_SURFACE}; border-radius:8px; border:1px solid {Colors.BORDER_DEFAULT};")
        right_layout = QVBoxLayout(self.right_col)
        
        title_header = QLabel("<b>Forensics Hub & Image Integrity Report</b>")
        title_header.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; font-size:14px; font-weight:bold; margin-bottom:5px;")
        right_layout.addWidget(title_header)

        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(f"""
            QTabWidget::panel {{ border: 1px solid {Colors.BORDER_DEFAULT}; background-color: {Colors.BG_PRIMARY}; border-radius: 4px; }}
            QTabBar::tab {{ background: {Colors.BG_SECONDARY}; color: {Colors.TEXT_SECONDARY}; border: 1px solid {Colors.BORDER_DEFAULT}; padding: 8px 16px; border-top-left-radius: 4px; border-top-right-radius: 4px; }}
            QTabBar::tab:selected {{ background: {Colors.BG_PRIMARY}; color: {Colors.ACCENT_CYAN}; border-bottom-color: {Colors.BG_PRIMARY}; font-weight: bold; }}
        """)

        # Tab 1: OCR & General
        self.ocr_scroll = QScrollArea()
        self.ocr_scroll.setWidgetResizable(True)
        self.ocr_scroll.setStyleSheet("border:none; background:transparent;")
        self.ocr_container = QWidget()
        self.ocr_layout = QVBoxLayout(self.ocr_container)
        self.ocr_layout.addWidget(QLabel("Upload and analyze an image to view OCR and general data."))
        self.ocr_layout.addStretch()
        self.ocr_scroll.setWidget(self.ocr_container)
        self.tabs.addTab(self.ocr_scroll, "General & OCR")

        # Tab 2: Deep EXIF
        self.exif_widget = QWidget()
        exif_layout = QVBoxLayout(self.exif_widget)
        exif_layout.setContentsMargins(10, 10, 10, 10)
        
        self.exif_status_label = QLabel("No deep EXIF data extracted yet.")
        self.exif_status_label.setStyleSheet(f"color: {Colors.TEXT_SECONDARY};")
        exif_layout.addWidget(self.exif_status_label)

        self.exif_table = QTableWidget()
        self.exif_table.setColumnCount(2)
        self.exif_table.setHorizontalHeaderLabels(["Metadata Tag", "Extracted Value"])
        self.exif_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.exif_table.setStyleSheet(f"""
            QTableWidget {{ background-color: {Colors.BG_PRIMARY}; gridline-color: {Colors.BORDER_DEFAULT}; color: {Colors.TEXT_PRIMARY}; border-radius: 4px; }}
            QHeaderView::section {{ background-color: {Colors.BG_SECONDARY}; color: {Colors.TEXT_PRIMARY}; padding: 6px; border: 1px solid {Colors.BORDER_DEFAULT}; }}
        """)
        self.exif_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.exif_table.hide()
        exif_layout.addWidget(self.exif_table)
        
        self.gps_pin_btn = QPushButton("Pin GPS Coordinates to Case")
        self.gps_pin_btn.setStyleSheet(f"QPushButton {{ background-color: {Colors.SUCCESS}; color: white; padding: 10px; border-radius: 6px; font-weight: bold; border: none; }} QPushButton:hover {{ background-color: #10b981cc; }}")
        self.gps_pin_btn.clicked.connect(self._pin_gps_evidence)
        self.gps_pin_btn.hide()
        exif_layout.addWidget(self.gps_pin_btn)
        self.tabs.addTab(self.exif_widget, "Deep EXIF Extractor")

        # Tab 3: ELA Image Integrity
        self.ela_widget = QWidget()
        ela_layout = QVBoxLayout(self.ela_widget)
        
        self.ela_status = QLabel("Upload and analyze an image to view Error Level Analysis heatmap.")
        self.ela_status.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};")
        self.ela_status.setWordWrap(True)
        ela_layout.addWidget(self.ela_status)

        self.ela_image_layout = QHBoxLayout()
        self.ela_orig_view = QLabel()
        self.ela_orig_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ela_orig_view.setStyleSheet(f"border: 1px solid {Colors.BORDER_DEFAULT}; background-color: {Colors.BG_PRIMARY}; border-radius: 4px; padding: 4px;")
        
        self.ela_heatmap_view = QLabel()
        self.ela_heatmap_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ela_heatmap_view.setStyleSheet(f"border: 1px solid {Colors.BORDER_DEFAULT}; background-color: {Colors.BG_PRIMARY}; border-radius: 4px; padding: 4px;")
        
        self.ela_image_layout.addWidget(self.ela_orig_view, 1)
        self.ela_image_layout.addWidget(self.ela_heatmap_view, 1)
        ela_layout.addLayout(self.ela_image_layout)

        self.ela_expl = QLabel("")
        self.ela_expl.setWordWrap(True)
        self.ela_expl.setStyleSheet(f"color:{Colors.TEXT_SECONDARY}; font-size:11px; margin-top:5px;")
        ela_layout.addWidget(self.ela_expl)
        self.tabs.addTab(self.ela_widget, "ELA Fraud Map")

        # Tab 4: Video Keyframes (Shot Detection)
        self.video_widget = QWidget()
        video_layout = QVBoxLayout(self.video_widget)
        self.video_status = QLabel("Analyze a video file (.mp4, .avi, .mkv) to extract scene keyframes automatically.")
        self.video_status.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};")
        video_layout.addWidget(self.video_status)
        self.video_scroll = QScrollArea()
        self.video_scroll.setWidgetResizable(True)
        self.video_scroll_container = QWidget()
        self.video_grid_layout = QHBoxLayout(self.video_scroll_container)
        self.video_grid_layout.setSpacing(10)
        self.video_scroll.setWidget(self.video_scroll_container)
        self.video_scroll.hide()
        video_layout.addWidget(self.video_scroll, 1)
        self.tabs.addTab(self.video_widget, "Video Keyframes")

        # Tab 5: JPEG Hex Auditor (Steganography Check)
        self.hex_widget = QWidget()
        hex_layout = QVBoxLayout(self.hex_widget)
        self.hex_status = QLabel("Audit a JPEG binary file (.jpg, .jpeg) for steganography or trailing code bytes.")
        self.hex_status.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};")
        hex_layout.addWidget(self.hex_status)
        self.hex_table = QTableWidget()
        self.hex_table.setColumnCount(2)
        self.hex_table.setHorizontalHeaderLabels(["Marker / Binary Field", "Forensic Data Findings"])
        self.hex_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.hex_table.setStyleSheet(self.exif_table.styleSheet())
        self.hex_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.hex_table.hide()
        hex_layout.addWidget(self.hex_table, 1)
        self.tabs.addTab(self.hex_widget, "JPEG Hex Auditor")

        # Tab 6: Document Forensic Tree
        self.doc_widget = QWidget()
        doc_layout = QVBoxLayout(self.doc_widget)
        self.doc_status = QLabel("Audit a PDF or Office document structure for metadata, computer user directory paths, and hidden text layers.")
        self.doc_status.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};")
        doc_layout.addWidget(self.doc_status)
        self.doc_table = QTableWidget()
        self.doc_table.setColumnCount(2)
        self.doc_table.setHorizontalHeaderLabels(["Document Forensic Node", "Extracted Payload / Audit Value"])
        self.doc_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.doc_table.setStyleSheet(self.exif_table.styleSheet())
        self.doc_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.doc_table.hide()
        doc_layout.addWidget(self.doc_table, 1)
        self.tabs.addTab(self.doc_widget, "Document Forensic Tree")

        # Tab 7: Acoustic Voiceprint
        self.voice_widget = QWidget()
        voice_layout = QVBoxLayout(self.voice_widget)
        self.voice_status = QLabel("Extract and profile raw PCM WAV acoustic properties and pitch signatures.")
        self.voice_status.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};")
        voice_layout.addWidget(self.voice_status)
        self.voice_table = QTableWidget()
        self.voice_table.setColumnCount(2)
        self.voice_table.setHorizontalHeaderLabels(["Acoustic Forensic Feature", "Extracted Measurement Value"])
        self.voice_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.voice_table.setStyleSheet(self.exif_table.styleSheet())
        self.voice_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.voice_table.hide()
        voice_layout.addWidget(self.voice_table, 1)
        self.tabs.addTab(self.voice_widget, "Acoustic Voiceprint")

        right_layout.addWidget(self.tabs, 1)
        self.splitter.addWidget(self.right_col)
        
        self.splitter.setSizes([420, 720])
        main_layout.addWidget(self.splitter, 1)

        self.current_gps_data = None

    def _button_style(self, accent=False):
        bg = Colors.ACCENT_CYAN if accent else Colors.BG_SURFACE
        border = "none" if accent else f"1px solid {Colors.BORDER_DEFAULT}"
        color = "white" if accent else Colors.TEXT_PRIMARY
        return f"QPushButton{{background:{bg}; color:{color}; border:{border}; padding:10px 16px; border-radius:6px; font-weight:bold;}}"

    def _upload_images(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Forensics Evidence",
            "",
            "All Forensics Files (*.png *.jpg *.jpeg *.bmp *.webp *.mp4 *.avi *.mkv *.wav *.pdf *.docx *.xlsx *.zip *.exe *.dll *.elf *.bin *.wal *.journal)"
        )
        if files:
            self.files_to_analyze = files[:5]
            ext = Path(self.files_to_analyze[0]).suffix.lower()
            if ext in [".png", ".jpg", ".jpeg", ".bmp", ".webp"]:
                pixmap = QPixmap(self.files_to_analyze[0])
                if not pixmap.isNull():
                    scaled = pixmap.scaled(320, 320, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    self.img_label.setPixmap(scaled)
            else:
                self.img_label.setText(f"File Type: {ext.upper()}\nReady to analyze.")
            self.file_label.setText("\n".join(Path(p).name for p in self.files_to_analyze))
            self.analyze_btn.setEnabled(True)
            self._clear_results()

    def _clear_results(self):
        # Clear Tab 1
        while self.ocr_layout.count():
            item = self.ocr_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.ocr_layout.addStretch()

        # Reset Tab 2
        self.exif_table.setRowCount(0)
        self.exif_table.hide()
        self.exif_status_label.show()
        self.exif_status_label.setText("Upload and analyze an image to view deep EXIF data.")
        self.gps_pin_btn.hide()
        self.current_gps_data = None

        # Reset Tab 3
        self.ela_status.show()
        self.ela_status.setText("Upload and analyze an image to view Error Level Analysis heatmap.")
        self.ela_orig_view.clear()
        self.ela_heatmap_view.clear()
        self.ela_expl.clear()

        # Reset Tab 4
        self.video_status.show()
        self.video_scroll.hide()

        # Reset Tab 5
        self.hex_status.show()
        self.hex_table.hide()

        # Reset Tab 6
        self.doc_status.show()
        self.doc_table.hide()

        # Reset Tab 7
        self.voice_status.show()
        self.voice_table.hide()

    def _start_analysis(self):
        if not self.files_to_analyze:
            return
        self.analyze_btn.setEnabled(False)
        self.progress_bar.show()
        self.status_label.show()
        self.progress_bar.setValue(0)
        self.worker = VisionWorker(self.files_to_analyze)
        self.worker.progress.connect(self._update_progress)
        self.worker.finished.connect(self._on_analysis_finished)
        self.worker.error.connect(self._on_error)
        self.worker.start()

    def _update_progress(self, val, msg):
        self.progress_bar.setValue(val)
        self.status_label.setText(msg)

    def _on_analysis_finished(self, batches):
        self.progress_bar.hide()
        self.status_label.setText("Analysis complete")
        self.analyze_btn.setEnabled(True)
        self._clear_results()
        
        if batches:
            primary = batches[0]
            ext = primary.get("ext", "").lower()
            if ext in [".png", ".jpg", ".jpeg", ".bmp", ".webp"]:
                self._render_ocr_and_general(primary["path"], primary["results"])
                self._render_exif_metadata(primary["exif"])
                self._render_ela_heatmap(primary["path"], primary["ela"])
                if ext in [".jpg", ".jpeg"]:
                    self._render_hex_audit(primary["hex"])
            elif ext in [".mp4", ".avi", ".mkv"]:
                self._render_video_keyframes(primary["video"])
            elif ext in [".pdf", ".docx", ".xlsx"]:
                self._render_doc_forensics(primary["doc"])
            elif ext in [".wav"]:
                self._render_voice_profile(primary["voice"])
            elif ext in [".exe", ".dll", ".elf", ".bin"]:
                self._render_doc_forensics({"status": "success", "metadata": {}, "binary_header": primary["binary"]})
            elif ext in [".wal", ".journal"]:
                self._render_doc_forensics({"status": "success", "metadata": {}, "wal_records": primary["wal"]})
            elif ext in [".zip"]:
                self._render_doc_forensics({"status": "success", "metadata": {}, "archive_records": primary["archive"]})

    def _render_ocr_and_general(self, image_path: str, results: list[dict]):
        if self.ocr_layout.count() > 0:
            self.ocr_layout.takeAt(self.ocr_layout.count() - 1)
            
        header = QLabel(f"File: {Path(image_path).name}")
        header.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        header.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; margin-top:8px; margin-bottom: 8px;")
        self.ocr_layout.addWidget(header)

        for result in results:
            if result.get("error"):
                self._add_ocr_card("File Error", result["error"], "", "error")
                continue
            title = result.get("title", "Result")
            desc = result.get("description", "")
            source = result.get("source", "")
            status = result.get("status", "unknown")
            url = result.get("url", "")
            self._add_ocr_card(f"{source}: {title}", desc, url, status)
            
        self.ocr_layout.addStretch()

    def _add_ocr_card(self, title: str, description: str, url: str, status: str):
        card = QFrame()
        card.setStyleSheet(f"background:{Colors.BG_SECONDARY}; border:1px solid {Colors.BORDER_DEFAULT}; border-radius:8px; padding:10px; margin-bottom: 5px;")
        layout = QVBoxLayout(card)
        title_label = QLabel(title)
        title_label.setWordWrap(True)
        title_label.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; font-weight:bold;")
        layout.addWidget(title_label)
        if description:
            desc = QLabel(description)
            desc.setWordWrap(True)
            desc.setStyleSheet(f"color:{Colors.TEXT_SECONDARY};")
            layout.addWidget(desc)
        if url:
            open_btn = QPushButton("Open Source")
            open_btn.setStyleSheet(self._button_style())
            open_btn.clicked.connect(lambda checked=False, u=url: safe_open_url(u))
            layout.addWidget(open_btn)
        self.ocr_layout.addWidget(card)

    def _render_exif_metadata(self, exif: dict):
        if exif.get("status") != "found":
            self.exif_status_label.setText("No EXIF metadata found in this image file.")
            self.exif_status_label.show()
            self.exif_table.hide()
            return

        self.exif_status_label.hide()
        self.exif_table.show()
        
        rows = []
        if exif.get("camera"):
            cam = exif["camera"]
            rows.append(("Camera Model", f"{cam.get('make', '')} {cam.get('model', '')}"))
            rows.append(("Camera Lens", cam.get("lens", "Unknown")))
        if exif.get("software"):
            rows.append(("Editing Software", exif["software"]))
        if exif.get("timestamp"):
            rows.append(("Capture DateTime", exif["timestamp"]))
        if exif.get("gps"):
            gps = exif["gps"]
            self.current_gps_data = gps
            rows.append(("GPS Coordinates", f"{gps['lat']:.6f}, {gps['lng']:.6f}"))
            if gps.get("altitude"):
                rows.append(("GPS Altitude", f"{gps['altitude']} meters"))
            self.gps_pin_btn.show()

        for k, v in exif.get("metadata", {}).items():
            if k not in ["Make", "Model", "Software", "DateTimeOriginal", "DateTime", "GPSInfo"]:
                rows.append((str(k), str(v)))

        self.exif_table.setRowCount(len(rows))
        for r_idx, (tag, val) in enumerate(rows):
            item_tag = QTableWidgetItem(tag)
            item_tag.setForeground(Qt.GlobalColor.white)
            item_val = QTableWidgetItem(val)
            item_val.setForeground(Qt.GlobalColor.cyan)
            
            self.exif_table.setItem(r_idx, 0, item_tag)
            self.exif_table.setItem(r_idx, 1, item_val)

    def _render_ela_heatmap(self, orig_path: str, ela_data: dict):
        if not ela_data.get("success") or not ela_data.get("heatmap_path"):
            self.ela_status.setText("Failed to generate ELA integrity heatmap.")
            self.ela_status.show()
            return

        self.ela_status.hide()

        # Original Preview
        orig_pixmap = QPixmap(orig_path)
        if not orig_pixmap.isNull():
            scaled_orig = orig_pixmap.scaled(320, 240, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.ela_orig_view.setPixmap(scaled_orig)

        # Heatmap Preview
        heatmap_pixmap = QPixmap(ela_data["heatmap_path"])
        if not heatmap_pixmap.isNull():
            scaled_heatmap = heatmap_pixmap.scaled(320, 240, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.ela_heatmap_view.setPixmap(scaled_heatmap)

        self.ela_expl.setText("<b>Error Level Analysis (ELA) Explanation:</b><br/>"
                              "The heatmap on the right displays pixel difference variations. "
                              "In an original, unedited photo, the entire image should show a uniform level "
                              "of error / noise. If certain regions (like text, logos, or figures) appear "
                              "significantly brighter, it indicates different JPEG compression histories, "
                              "strongly suggesting these areas were digitally altered or copy-pasted using Photoshop.")

    def _render_hex_audit(self, hex_data: dict):
        if hex_data.get("status") != "success":
            self.hex_status.setText("No JPEG hex data analyzed.")
            self.hex_status.show()
            self.hex_table.hide()
            return
        self.hex_status.hide()
        self.hex_table.show()
        
        rows = [
            ("Start of Image (SOI)", hex_data.get("soi_marker", "")),
            ("End of Image (EOI)", hex_data.get("eoi_marker", "")),
            ("Steganography Trailing Bytes Found", "Yes" if hex_data.get("has_trailing_payload") else "No"),
            ("Trailing Payload Size", f"{hex_data.get('trailing_payload_size_bytes', 0)} bytes"),
            ("Extracted Trailing Strings", ", ".join(hex_data.get("extracted_text_signatures", [])) or "None"),
            ("Embedded EXIF Thumbnail", "Yes" if hex_data.get("exif_thumbnail", {}).get("thumbnail_found") else "No"),
            ("Thumbnail Aspect Warning", "Yes" if hex_data.get("exif_thumbnail", {}).get("aspect_ratio_modified") else "No")
        ]
        
        self.hex_table.setRowCount(len(rows))
        for r_idx, (prop, val) in enumerate(rows):
            item_p = QTableWidgetItem(prop)
            item_p.setForeground(Qt.GlobalColor.white)
            item_v = QTableWidgetItem(val)
            item_v.setForeground(Qt.GlobalColor.yellow if "Yes" in val or int(hex_data.get('trailing_payload_size_bytes', 0)) > 0 and prop == "Trailing Payload Size" else Qt.GlobalColor.cyan)
            self.hex_table.setItem(r_idx, 0, item_p)
            self.hex_table.setItem(r_idx, 1, item_v)

    def _render_video_keyframes(self, video_data: dict):
        if not video_data.get("success") or not video_data.get("keyframes"):
            self.video_status.setText("No scene change keyframes extracted.")
            self.video_status.show()
            self.video_scroll.hide()
            return
        self.video_status.hide()
        self.video_scroll.show()
        
        # Clear previous grid layout items
        while self.video_grid_layout.count():
            item = self.video_grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
                
        for k_path in video_data["keyframes"]:
            frame_container = QFrame()
            frame_container.setStyleSheet(f"background:{Colors.BG_SECONDARY}; border:1px solid {Colors.BORDER_DEFAULT}; border-radius:4px; padding:4px;")
            frame_layout = QVBoxLayout(frame_container)
            
            lbl = QLabel()
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pix = QPixmap(k_path)
            if not pix.isNull():
                lbl.setPixmap(pix.scaled(160, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            frame_layout.addWidget(lbl)
            
            name_lbl = QLabel(Path(k_path).name)
            name_lbl.setStyleSheet(f"color:{Colors.TEXT_SECONDARY}; font-size:10px;")
            name_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            frame_layout.addWidget(name_lbl)
            
            # Button to route this keyframe to EXIF/ELA/OCR
            route_btn = QPushButton("Route Keyframe")
            route_btn.setStyleSheet("QPushButton{background:#0891b2; color:white; font-size:10px; border-radius:3px; padding:3px;}")
            route_btn.clicked.connect(lambda checked=False, p=k_path: self._route_keyframe_evidence(p))
            frame_layout.addWidget(route_btn)
            
            self.video_grid_layout.addWidget(frame_container)

    def _route_keyframe_evidence(self, keyframe_path: str):
        # Allow the investigator to reload this keyframe back into the analyzer as a first-class image card!
        self.files_to_analyze = [keyframe_path]
        pixmap = QPixmap(keyframe_path)
        if not pixmap.isNull():
            scaled = pixmap.scaled(320, 320, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.img_label.setPixmap(scaled)
        self.file_label.setText(Path(keyframe_path).name)
        self.analyze_btn.setEnabled(True)
        self._start_analysis()

    def _render_doc_forensics(self, doc_data: dict):
        if doc_data.get("status") != "success":
            self.doc_status.setText("Failed to parse document structure.")
            self.doc_status.show()
            self.doc_table.hide()
            return
        self.doc_status.hide()
        self.doc_table.show()
        
        metadata = doc_data.get("metadata", {})
        hidden = doc_data.get("hidden_text", {})
        typography = doc_data.get("typography", {})
        office = doc_data.get("office_revisions", {})
        binary = doc_data.get("binary_header", {})
        
        rows = [
            ("Author / Creator", metadata.get("author", "Unknown")),
            ("File Format Creator", metadata.get("creator", "Unknown")),
            ("File Size", f"{doc_data.get('size_bytes', 0)} bytes"),
            ("Creation Date", metadata.get("creation_date", "Unknown")),
            ("Modification Date", metadata.get("modification_date", "Unknown")),
            ("Embedded Computer User Paths", ", ".join(doc_data.get("local_paths", [])) or "None"),
            ("Zero-Font Sized Text Found", "Yes" if hidden.get("zero_font_strings") else "No"),
            ("White-on-White Invisible Text Found", "Yes" if hidden.get("white_text_strings") else "No"),
            ("Typography Forgery", "Yes" if typography.get("forgery_detected") else "No"),
            ("Embedded OLE Objects", ", ".join(office.get("ole_objects", [])) if office else "None"),
            ("Deleted Office Texts", ", ".join(office.get("deleted_texts", [])) if office else "None"),
        ]
        if binary:
            rows.extend([
                ("Binary Format", binary.get("format", "Unknown")),
                ("Binary Architecture", binary.get("architecture", "Unknown")),
                ("Compile Timestamp", binary.get("compile_date", "")),
            ])
        for idx, record in enumerate(doc_data.get("wal_records", []), start=1):
            rows.append((f"WAL Carved Record {idx}", record.get("raw_content", "")))
        for idx, record in enumerate(doc_data.get("archive_records", []), start=1):
            rows.append((f"Archive Entry {idx}", f"{record.get('filename')} ({record.get('file_size_bytes')} bytes)"))
        
        for val in doc_data.get("anomalies", []):
            rows.append(("Chrono Tamper Warning", val["msg"]))
            
        self.doc_table.setRowCount(len(rows))
        for r_idx, (prop, val) in enumerate(rows):
            item_p = QTableWidgetItem(prop)
            item_p.setForeground(Qt.GlobalColor.white)
            item_v = QTableWidgetItem(val)
            item_v.setForeground(Qt.GlobalColor.yellow if "Yes" in val or "Clock" in val or "Warning" in prop else Qt.GlobalColor.cyan)
            self.doc_table.setItem(r_idx, 0, item_p)
            self.doc_table.setItem(r_idx, 1, item_v)

    def _render_voice_profile(self, voice_data: dict):
        if voice_data.get("status") != "success":
            self.voice_status.setText("Failed to analyze voice frequency spectrum.")
            self.voice_status.show()
            self.voice_table.hide()
            return
        self.voice_status.hide()
        self.voice_table.show()
        
        features = voice_data.get("features", {})
        tamper = voice_data.get("tamper", {})
        
        rows = [
            ("Sample Rate", f"{features.get('frame_rate', 0)} Hz"),
            ("Audio Channels", f"{features.get('channels', 1)} (Mono)" if features.get('channels') == 1 else "Stereo"),
            ("Zero-Crossing Rate (ZCR)", f"{features.get('zcr_rate', 0.0) * 100:.2f}%"),
            ("Spectral Centroid Estimate", f"{features.get('spectral_centroid_est', 0.0):.2f} Hz"),
            ("Estimated Pitch", f"{features.get('estimated_pitch_hz', 0.0):.2f} Hz (Speech Pitch)"),
            ("Silence Ratio", f"{features.get('silence_ratio', 0.0) * 100:.2f}%"),
            ("Tamper Flag", "Yes" if tamper.get("tampered") else "No"),
            ("Splice Points", str(tamper.get("splice_points", [])))
        ]
        
        self.voice_table.setRowCount(len(rows))
        for r_idx, (prop, val) in enumerate(rows):
            item_p = QTableWidgetItem(prop)
            item_p.setForeground(Qt.GlobalColor.white)
            item_v = QTableWidgetItem(val)
            item_v.setForeground(Qt.GlobalColor.cyan)
            self.voice_table.setItem(r_idx, 0, item_p)
            self.voice_table.setItem(r_idx, 1, item_v)

    def _pin_gps_evidence(self):
        if not self.current_gps_data:
            return
        
        try:
            from core.evidence.evidence_manager import EvidenceManager
            mgr = EvidenceManager(case_id=1)
            card = mgr.ingest_search_result({
                "title": f"Forensic Photo GPS Extraction: {self.current_gps_data['lat']:.4f}, {self.current_gps_data['lng']:.4f}",
                "source": "Image Forensic GPS Extraction",
                "url": "",
                "latitude": self.current_gps_data["lat"],
                "longitude": self.current_gps_data["lng"],
                "status": "found",
                "category": "location",
                "description": f"Extracted from photo GPS tags. Coordinates: {self.current_gps_data['lat']:.6f}, {self.current_gps_data['lng']:.6f}"
            })
            mgr.pin_evidence(card["uuid"])
            mgr.mark_as_lead(card["uuid"])
            
            self.gps_pin_btn.setText("Coordinates Pinned successfully to Case!")
            self.gps_pin_btn.setEnabled(False)
            self.gps_pin_btn.setStyleSheet(f"QPushButton {{ background-color: {Colors.TEXT_MUTED}; color: white; padding: 10px; border-radius: 6px; font-weight: bold; border: none; }}")
        except Exception as e:
            self.gps_pin_btn.setText(f"Failed to Pin: {str(e)[:40]}")

    def _on_error(self, err_msg):
        self.progress_bar.hide()
        self.status_label.setText(f"Error: {err_msg}")
        self.analyze_btn.setEnabled(True)
