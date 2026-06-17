"""
ONIX — Advanced Filters Widget
Collapsible advanced filters panel under the search input
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox,
    QComboBox, QSlider, QSpinBox, QLineEdit, QPushButton, QGroupBox, QGridLayout, QFrame
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont

from ui.styles.colors import Colors

class AdvancedFilters(QWidget):
    """Collapsible advanced filters widget."""
    
    filters_changed = pyqtSignal(dict)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setVisible(False)  # Hidden by default
        self._setup_ui()
        
    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(16)
        
        # Frame background
        self.setStyleSheet(f"""
            AdvancedFilters {{
                background: {Colors.BG_SECONDARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 12px;
            }}
            QGroupBox {{
                font-weight: bold;
                border: 1px solid {Colors.BORDER_LIGHT};
                border-radius: 6px;
                margin-top: 10px;
                padding-top: 15px;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 5px;
                color: {Colors.TEXT_PRIMARY};
            }}
            QLabel {{ color: {Colors.TEXT_SECONDARY}; }}
            QCheckBox {{ color: {Colors.TEXT_PRIMARY}; }}
        """)
        
        # --- Top Row: Categories & Toggles ---
        top_layout = QHBoxLayout()
        top_layout.setSpacing(16)
        
        # Categories group
        cat_group = QGroupBox("Categories")
        cat_layout = QGridLayout(cat_group)
        self._cats = {
            "social": QCheckBox("Social Media"),
            "dev": QCheckBox("Developer"),
            "gaming": QCheckBox("Gaming"),
            "music": QCheckBox("Music & Audio"),
            "finance": QCheckBox("Finance/Crypto"),
            "forums": QCheckBox("Forums")
        }
        for cb in self._cats.values():
            cb.setChecked(True)
            cb.stateChanged.connect(self._emit_filters)
            
        cat_layout.addWidget(self._cats["social"], 0, 0)
        cat_layout.addWidget(self._cats["dev"], 0, 1)
        cat_layout.addWidget(self._cats["gaming"], 1, 0)
        cat_layout.addWidget(self._cats["music"], 1, 1)
        cat_layout.addWidget(self._cats["finance"], 2, 0)
        cat_layout.addWidget(self._cats["forums"], 2, 1)
        
        top_layout.addWidget(cat_group, 2)
        
        # Options Group
        opt_group = QGroupBox("Analysis Options")
        opt_layout = QVBoxLayout(opt_group)
        
        self._chk_deep = QCheckBox("Deep Public Enrichment")
        self._chk_deep.setChecked(False)
        self._chk_deep.stateChanged.connect(self._emit_filters)
        
        self._chk_breach = QCheckBox("Breach Metadata Check")
        self._chk_breach.setChecked(True)
        self._chk_breach.stateChanged.connect(self._emit_filters)
        
        self._chk_proxy = QCheckBox("Use Proxy Chains / Tor (OPSEC)")
        self._chk_proxy.stateChanged.connect(self._emit_filters)
        
        opt_layout.addWidget(self._chk_deep)
        opt_layout.addWidget(self._chk_breach)
        opt_layout.addWidget(self._chk_proxy)
        opt_layout.addStretch()
        
        top_layout.addWidget(opt_group, 2)
        main_layout.addLayout(top_layout)
        
        # --- Middle Row: Sliders & Combos ---
        mid_layout = QHBoxLayout()
        mid_layout.setSpacing(16)
        
        # Region
        region_layout = QVBoxLayout()
        region_layout.addWidget(QLabel("Target Region:"))
        self._region_combo = QComboBox()
        self._region_combo.addItems(["Global", "North America", "Europe", "Middle East", "Asia", "South America"])
        self._region_combo.currentIndexChanged.connect(self._emit_filters)
        self._region_combo.setStyleSheet(f"background: {Colors.BG_SURFACE}; color: {Colors.TEXT_PRIMARY}; border: 1px solid {Colors.BORDER_LIGHT}; padding: 4px;")
        region_layout.addWidget(self._region_combo)
        mid_layout.addLayout(region_layout)
        
        # Max Results
        max_res_layout = QVBoxLayout()
        max_res_layout.addWidget(QLabel("Max Results (per source):"))
        self._max_spin = QSpinBox()
        self._max_spin.setRange(1, 500)
        self._max_spin.setValue(50)
        self._max_spin.valueChanged.connect(self._emit_filters)
        self._max_spin.setStyleSheet(f"background: {Colors.BG_SURFACE}; color: {Colors.TEXT_PRIMARY}; border: 1px solid {Colors.BORDER_LIGHT}; padding: 4px;")
        max_res_layout.addWidget(self._max_spin)
        mid_layout.addLayout(max_res_layout)
        
        # Timeout Slider
        timeout_layout = QVBoxLayout()
        self._timeout_lbl = QLabel("Timeout: 10s")
        timeout_layout.addWidget(self._timeout_lbl)
        self._timeout_slider = QSlider(Qt.Orientation.Horizontal)
        self._timeout_slider.setRange(2, 30)
        self._timeout_slider.setValue(10)
        self._timeout_slider.valueChanged.connect(self._on_timeout_changed)
        timeout_layout.addWidget(self._timeout_slider)
        mid_layout.addLayout(timeout_layout)
        
        # Confidence
        conf_layout = QVBoxLayout()
        conf_layout.addWidget(QLabel("Min Confidence:"))
        self._conf_combo = QComboBox()
        self._conf_combo.addItems(["Low (Include more)", "Medium", "High (Strict)"])
        self._conf_combo.setCurrentIndex(1)
        self._conf_combo.currentIndexChanged.connect(self._emit_filters)
        self._conf_combo.setStyleSheet(f"background: {Colors.BG_SURFACE}; color: {Colors.TEXT_PRIMARY}; border: 1px solid {Colors.BORDER_LIGHT}; padding: 4px;")
        conf_layout.addWidget(self._conf_combo)
        mid_layout.addLayout(conf_layout)
        
        main_layout.addLayout(mid_layout)
        
        # --- Bottom Row: Patterns & Presets ---
        bottom_layout = QHBoxLayout()
        bottom_layout.addWidget(QLabel("Include/Exclude Pattern (Regex):"))
        
        self._pattern_input = QLineEdit()
        self._pattern_input.setPlaceholderText("e.g. ^(?!.*github).* (Exclude GitHub)")
        self._pattern_input.setStyleSheet(f"background: {Colors.BG_SURFACE}; border: 1px solid {Colors.BORDER_LIGHT}; color: {Colors.TEXT_PRIMARY}; padding: 4px;")
        self._pattern_input.textChanged.connect(self._emit_filters)
        bottom_layout.addWidget(self._pattern_input, 1)
        
        self._save_preset_btn = QPushButton("Save Preset")
        self._save_preset_btn.setStyleSheet(f"""
            QPushButton {{
                background: {Colors.BG_SURFACE};
                color: {Colors.ACCENT_CYAN};
                border: 1px solid {Colors.ACCENT_CYAN};
                border-radius: 4px;
                padding: 4px 12px;
            }}
            QPushButton:hover {{
                background: rgba(6, 182, 212, 26);
            }}
        """)
        self._save_preset_btn.clicked.connect(self._save_preset)
        bottom_layout.addWidget(self._save_preset_btn)
        
        main_layout.addLayout(bottom_layout)
        
    def _on_timeout_changed(self, val):
        self._timeout_lbl.setText(f"Timeout: {val}s")
        self._emit_filters()
        
    def _emit_filters(self):
        cats = [k for k, cb in self._cats.items() if cb.isChecked()]
        filters = {
            "categories": cats,
            "deep_scrape": self._chk_deep.isChecked(),
            "breach_check": self._chk_breach.isChecked(),
            "use_proxy": self._chk_proxy.isChecked(),
            "use_tor": self._chk_proxy.isChecked(),
            "region": self._region_combo.currentText(),
            "max_results": self._max_spin.value(),
            "timeout": self._timeout_slider.value(),
            "confidence": self._conf_combo.currentText().split()[0].lower(),
            "pattern": self._pattern_input.text()
        }
        self.filters_changed.emit(filters)
        
    def get_filters(self) -> dict:
        self._emit_filters() # To populate the current state
        cats = [k for k, cb in self._cats.items() if cb.isChecked()]
        return {
            "categories": cats,
            "deep_scrape": self._chk_deep.isChecked(),
            "breach_check": self._chk_breach.isChecked(),
            "use_proxy": self._chk_proxy.isChecked(),
            "use_tor": self._chk_proxy.isChecked(),
            "region": self._region_combo.currentText(),
            "max_results": self._max_spin.value(),
            "timeout": self._timeout_slider.value(),
            "confidence": self._conf_combo.currentText().split()[0].lower(),
            "pattern": self._pattern_input.text()
        }

    def _save_preset(self):
        try:
            from core.db.repository import Repository
            Repository().save_preset("Advanced Filters", self.get_filters())
            self._save_preset_btn.setText("Saved")
        except Exception:
            self._save_preset_btn.setText("Save Failed")
