"""
ONIX — Loading Spinner Widget
Animated orbital loading indicator
"""
from PyQt6.QtWidgets import QWidget
from PyQt6.QtCore import Qt, QTimer, QRectF
from PyQt6.QtGui import QPainter, QColor, QPen, QConicalGradient

from ui.styles.colors import Colors


class LoadingSpinner(QWidget):
    """Animated circular loading spinner with gradient arc."""

    def __init__(self, size: int = 40, parent=None):
        super().__init__(parent)
        self._size = size
        self._angle = 0
        self._spinning = False

        self.setFixedSize(size, size)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._rotate)

    def start(self):
        if not self._spinning:
            self._spinning = True
            self._timer.start(16)  # ~60fps
            self.show()

    def stop(self):
        self._spinning = False
        self._timer.stop()
        self.hide()

    def _rotate(self):
        self._angle = (self._angle + 5) % 360
        self.update()

    def paintEvent(self, event):
        if not self._spinning:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self._size / 2, self._size / 2)
        painter.rotate(self._angle)

        # Draw gradient arc
        pen = QPen()
        pen.setWidth(3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)

        rect = QRectF(-self._size / 2 + 4, -self._size / 2 + 4,
                       self._size - 8, self._size - 8)

        # Gradient effect via multiple arcs
        for i in range(12):
            alpha = int(255 * (i / 12))
            color = QColor(Colors.ACCENT_CYAN)
            color.setAlpha(alpha)
            pen.setColor(color)
            painter.setPen(pen)
            start_angle = i * 30 * 16
            span = 25 * 16
            painter.drawArc(rect, start_angle, span)

        painter.end()


class PulseLoader(QWidget):
    """Three-dot pulse loading animation."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._step = 0
        self._active = False
        self.setFixedSize(60, 24)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._pulse)

    def start(self):
        self._active = True
        self._timer.start(200)
        self.show()

    def stop(self):
        self._active = False
        self._timer.stop()
        self.hide()

    def _pulse(self):
        self._step = (self._step + 1) % 4
        self.update()

    def paintEvent(self, event):
        if not self._active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        for i in range(3):
            is_active = (i == self._step % 3)
            color = QColor(Colors.ACCENT_CYAN if is_active else Colors.BORDER_LIGHT)
            size = 10 if is_active else 7
            painter.setBrush(color)
            painter.setPen(Qt.PenStyle.NoPen)
            x = 10 + i * 20 - size // 2
            y = 12 - size // 2
            painter.drawEllipse(x, y, size, size)

        painter.end()
