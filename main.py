"""
ONIX desktop application entry point.
"""
import os
import sys

# Immediate terminal feedback — heavy Qt/WebEngine imports below take a few
# seconds on a cold start, so print first to show the launcher is working.
print("Starting ONIX… loading engine (first launch is slower) — please wait.", flush=True)

# Add project root to path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# QtWebEngine must be imported before QApplication is created.
try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: F401
    from PyQt6.QtWebEngineCore import QWebEngineSettings  # noqa: F401
    HAS_WEBENGINE = True
except ImportError:
    HAS_WEBENGINE = False

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QApplication, QSplashScreen


def create_splash_pixmap(platform_count: int = 203) -> QPixmap:
    """Create the desktop splash screen.

    Kept dependency-free (no engine imports) so the splash appears instantly;
    the real platform count is passed in once it has been loaded.
    """
    pixmap = QPixmap(620, 360)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    gradient = QLinearGradient(0, 0, 620, 360)
    gradient.setColorAt(0, QColor("#0D1117"))
    gradient.setColorAt(0.55, QColor("#10151D"))
    gradient.setColorAt(1, QColor("#1B232E"))
    painter.fillRect(0, 0, 620, 360, gradient)

    center = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter

    # Render the real ONIX emblem (brand logo) centred near the top.
    try:
        from PyQt6.QtSvg import QSvgRenderer
        from PyQt6.QtCore import QByteArray, QRectF
        from core.branding import logo_svg
        renderer = QSvgRenderer(QByteArray(logo_svg(size=120).encode("utf-8")))
        renderer.render(painter, QRectF(260, 26, 100, 100))
    except Exception:
        for i in range(5):
            color = QColor("#3B82F6")
            color.setAlpha(12 + i * 5)
            painter.setPen(QPen(color, 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(310 - 70 - i * 36, 90 - 70 - i * 36, 140 + i * 72, 140 + i * 72)

    painter.setPen(QColor("#3B82F6"))
    painter.setFont(QFont("Segoe UI", 42, QFont.Weight.Bold))
    painter.drawText(0, 132, 620, 60, center, "ONIX")

    painter.setPen(QColor("#60A5FA"))
    painter.setFont(QFont("Segoe UI", 14))
    painter.drawText(0, 198, 620, 24, center, "Open-Source Intelligence Platform")

    painter.setPen(QColor("#9AA7B8"))
    painter.setFont(QFont("Segoe UI", 10))
    painter.drawText(0, 226, 620, 20, center,
                     f"v2.0.0   ·   {platform_count} keyless sources   ·   144 analysis models   ·   8 entity types")

    accent_gradient = QLinearGradient(130, 300, 490, 300)
    accent_gradient.setColorAt(0, QColor("#3B82F6"))
    accent_gradient.setColorAt(0.5, QColor("#38BDF8"))
    accent_gradient.setColorAt(1, QColor("#8B5CF6"))
    painter.setPen(QPen(accent_gradient, 3))
    painter.drawLine(130, 300, 490, 300)

    painter.setPen(QColor("#6A7686"))
    painter.setFont(QFont("Segoe UI", 10))
    painter.drawText(0, 318, 620, 20, center, "Initializing...")

    painter.end()
    return pixmap


def load_stylesheet() -> str:
    """Load the desktop QSS stylesheet."""
    qss_path = os.path.join(os.path.dirname(__file__), "ui", "styles", "dark_theme.qss")
    try:
        with open(qss_path, "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return ""


def main():
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"

    try:
        from core.logging_config import configure_logging
        configure_logging()
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName("ONIX")
    app.setApplicationVersion("2.0.0")
    app.setOrganizationName("ONIX Desktop")
    app.setFont(QFont("Segoe UI", 11))

    stylesheet = load_stylesheet()
    if stylesheet:
        app.setStyleSheet(stylesheet)

    splash = QSplashScreen(create_splash_pixmap())
    splash.show()
    app.processEvents()

    splash.showMessage(
        "  Initializing database...",
        Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft,
        QColor("#6A7686"),
    )
    app.processEvents()

    try:
        from core.db.database import init_db
        init_db()
    except Exception as exc:
        print(f"Database init warning: {exc}")

    try:
        from pathlib import Path
        from core.security.hardening import apply_startup_hardening
        apply_startup_hardening(Path("data"))
    except Exception:
        pass

    splash.showMessage(
        "  Loading desktop shell...",
        Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft,
        QColor("#6A7686"),
    )
    app.processEvents()

    from ui.main_window import MainWindow
    window = MainWindow()

    splash.showMessage(
        "  Ready",
        Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft,
        QColor("#3B82F6"),
    )
    app.processEvents()

    app.aboutToQuit.connect(window.shutdown_workers)

    QTimer.singleShot(900, lambda: (splash.close(), window.showMaximized()))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
