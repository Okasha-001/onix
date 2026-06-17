from PyQt6.QtWidgets import QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QColor
from PyQt6.QtWidgets import QGraphicsDropShadowEffect
from ui.styles.colors import Colors
from core.utils.url_validator import safe_open_url

class ResultCard(QFrame):
    """
    Smart Result Card.
    Shows Verified, Unverified, Profile Exists, Not Found badges.
    """
    def __init__(self, result: dict, parent=None):
        super().__init__(parent)
        self.result = result
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        
        # Determine Status and Colors
        status = self.result.get('status', 'unknown')
        verification = self.result.get('verification', 'unverified')
        
        if status == 'found' and verification in {'verified', 'platform_verified', 'local_authorized', 'identity_resolution'}:
            badge_text = "✅ [VERIFIED] Data Found"
            border_color = Colors.SUCCESS
        elif verification == 'manual_review':
            badge_text = "[REVIEW] Manual Verification Needed"
            border_color = Colors.WARNING
        elif status == 'found' and verification == 'unverified':
            badge_text = "⚠️ [UNVERIFIED] Possible Match"
            border_color = Colors.WARNING
        elif status == 'found' and verification == 'dead_link':
            badge_text = "ℹ️ Profile Exists (Dead Link)"
            border_color = Colors.INFO
        elif status == 'unknown':
            badge_text = "🔍 [ACTION] Search Tool"
            border_color = Colors.ACCENT_CYAN
        else:
            badge_text = f"❌ [{status.upper()}] No Match"
            border_color = Colors.TEXT_SECONDARY
            
        self.setStyleSheet(f"QFrame {{ background-color: {Colors.BG_SURFACE}; border-left: 5px solid {border_color}; border-top: 1px solid {Colors.BORDER_DEFAULT}; border-right: 1px solid {Colors.BORDER_DEFAULT}; border-bottom: 1px solid {Colors.BORDER_DEFAULT}; border-radius: 8px; }}")
        
        # Add slight shadow
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(15)
        shadow.setXOffset(0)
        shadow.setYOffset(4)
        shadow.setColor(QColor(0, 0, 0, 80))
        self.setGraphicsEffect(shadow)
        
        # Header
        header = QHBoxLayout()
        badge_label = QLabel(badge_text)
        badge_label.setStyleSheet(f"color: {border_color}; font-weight: bold;")
        
        source_label = QLabel(f"— {self.result.get('source', 'Unknown Source')}")
        source_label.setStyleSheet(f"color: {Colors.TEXT_PRIMARY}; font-weight: bold;")
        
        header.addWidget(badge_label)
        header.addSpacing(10)
        header.addWidget(source_label)
        header.addStretch()
        
        # Link button if URL exists
        url = self.result.get('url', '')
        if url and verification != 'dead_link':
            link_btn = QPushButton("🔗 Open Link")
            link_btn.setStyleSheet(f"color: {Colors.ACCENT_CYAN}; background: transparent; border: none; text-decoration: underline;")
            link_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            link_btn.clicked.connect(lambda checked=False, u=url: safe_open_url(u))
            header.addWidget(link_btn)
            
        layout.addLayout(header)
        
        # Body
        body_layout = QVBoxLayout()
        title_label = QLabel(self.result.get('title', ''))
        title_label.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        
        desc_label = QLabel(self.result.get('description', ''))
        desc_label.setWordWrap(True)
        desc_label.setStyleSheet(f"color: {Colors.TEXT_SECONDARY};")
        
        body_layout.addWidget(title_label)
        body_layout.addSpacing(4)
        body_layout.addWidget(desc_label)
        
        # Raw Data (if any)
        raw_data = self.result.get('raw_data', {})
        if raw_data:
            raw_label = QLabel("📋 Raw Data: " + str(raw_data)[:200] + ("..." if len(str(raw_data)) > 200 else ""))
            raw_label.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 11px;")
            body_layout.addWidget(raw_label)
            
        layout.addLayout(body_layout)
