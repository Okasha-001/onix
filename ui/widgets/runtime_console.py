"""ONIX — Runtime Console with active operation indicator and stop button."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextEdit, QSizePolicy, QDialog, QFrame,
)
from PyQt6.QtCore import (Qt, QEasingCurve, QTimer, QVariantAnimation,
                          pyqtSignal)
from PyQt6.QtGui import QFont, QTextCursor, QColor

from ui.styles.colors import Colors


CONSOLE_COLLAPSED_HEIGHT = 32
CONSOLE_EXPANDED_HEIGHT = 300
CONSOLE_MAX_HEIGHT = 520


class RuntimeConsole(QWidget):
    """Bottom runtime panel — collapsed by default, shows live operation status."""

    stop_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._expanded = False
        self._log_buffer: list[str] = []
        self._active_op: str = ""
        self._is_running = False
        self.setFixedHeight(CONSOLE_COLLAPSED_HEIGHT)
        self._setup_ui()
        self._log_area.setVisible(False)

        self._scroll_timer = QTimer(self)
        self._scroll_timer.timeout.connect(self._auto_scroll)
        self._scroll_timer.start(400)

        # Blink timer for active operation dot
        self._blink_timer = QTimer(self)
        self._blink_timer.timeout.connect(self._blink_dot)
        self._blink_state = True

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ─── Collapsed bar (clicking anywhere on it expands the console) ──
        self._bar = QWidget()
        self._bar.setFixedHeight(CONSOLE_COLLAPSED_HEIGHT)
        self._bar.setStyleSheet(
            f"background: {Colors.BG_PRIMARY}; border-top: 1px solid {Colors.BORDER_SUBTLE};"
        )
        self._bar.setCursor(Qt.CursorShape.PointingHandCursor)
        self._bar.mousePressEvent = lambda e: self.toggle_expand()
        bar_layout = QHBoxLayout(self._bar)
        bar_layout.setContentsMargins(14, 0, 10, 0)
        bar_layout.setSpacing(8)

        # "Console" label
        self._console_label = QLabel("CONSOLE")
        self._console_label.setFont(QFont("Segoe UI", 10, QFont.Weight.Medium))
        self._console_label.setStyleSheet(f"color: {Colors.TEXT_DISABLED}; background: transparent; letter-spacing: 1px;")
        bar_layout.addWidget(self._console_label)

        # Separator
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setFixedHeight(16)
        sep.setStyleSheet(f"color: {Colors.BORDER_SUBTLE};")
        bar_layout.addWidget(sep)

        # Active operation dot + label
        self._op_dot = QLabel("●")
        self._op_dot.setFont(QFont("Segoe UI", 10))
        self._op_dot.setStyleSheet(f"color: {Colors.TEXT_DISABLED}; background: transparent;")
        self._op_dot.setFixedWidth(14)
        bar_layout.addWidget(self._op_dot)

        self._latest_log = QLabel("Ready")
        self._latest_log.setFont(QFont("Segoe UI", 11))
        self._latest_log.setStyleSheet(f"color: {Colors.TEXT_MUTED}; background: transparent;")
        self._latest_log.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        bar_layout.addWidget(self._latest_log, 1)

        # Active operation percentage
        self._progress_label = QLabel("")
        self._progress_label.setFont(QFont("Segoe UI", 11, QFont.Weight.Medium))
        self._progress_label.setStyleSheet(f"color: {Colors.ACCENT}; background: transparent;")
        self._progress_label.setVisible(False)
        bar_layout.addWidget(self._progress_label)

        # Stop button
        self._stop_btn = QPushButton("■ Stop")
        self._stop_btn.setFixedSize(62, 22)
        self._stop_btn.setFont(QFont("Segoe UI", 10))
        self._stop_btn.setStyleSheet(f"""
            QPushButton {{
                background: {Colors.DANGER_BG};
                color: {Colors.DANGER_TEXT};
                border: 1px solid {Colors.DANGER};
                border-radius: 4px;
                font-size: 10px;
            }}
            QPushButton:hover {{
                background: {Colors.DANGER};
                color: white;
            }}
        """)
        self._stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._stop_btn.setVisible(False)
        self._stop_btn.clicked.connect(self._on_stop)
        bar_layout.addWidget(self._stop_btn)

        # Clear button — visible, never clipped
        self._clear_btn = QPushButton("🗑 Clear")
        self._clear_btn.setFixedHeight(22)
        self._clear_btn.setMinimumWidth(58)
        self._clear_btn.setFont(QFont("Segoe UI", 9))
        self._clear_btn.setStyleSheet(f"""
            QPushButton {{
                background: {Colors.BG_ELEVATED};
                color: {Colors.TEXT_SECONDARY};
                border: 1px solid {Colors.BORDER_DEFAULT};
                border-radius: 4px;
                padding: 0 8px;
            }}
            QPushButton:hover {{ color: {Colors.TEXT_PRIMARY};
                                 border-color: {Colors.ACCENT}; }}
        """)
        self._clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_btn.clicked.connect(self._clear_log)
        bar_layout.addWidget(self._clear_btn)

        # Maximize button — full terminal mode
        self._max_btn = QPushButton("⛶")
        self._max_btn.setFixedSize(26, 22)
        self._max_btn.setToolTip("Terminal mode — maximize the console")
        self._max_btn.setStyleSheet(
            f"background: transparent; color: {Colors.TEXT_MUTED}; border: 1px solid "
            f"{Colors.BORDER_SUBTLE}; border-radius: 4px; font-size: 12px;"
        )
        self._max_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._max_btn.clicked.connect(self.toggle_maximize)
        bar_layout.addWidget(self._max_btn)

        # Expand button
        self._toggle_btn = QPushButton("▲")
        self._toggle_btn.setFixedSize(26, 22)
        self._toggle_btn.setToolTip("Expand / collapse the console")
        self._toggle_btn.setStyleSheet(
            f"background: transparent; color: {Colors.TEXT_DISABLED}; border: none; font-size: 11px;"
        )
        self._toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_btn.clicked.connect(self.toggle_expand)
        bar_layout.addWidget(self._toggle_btn)

        layout.addWidget(self._bar)

        # ─── Expanded log area ───────────────────────────────────────
        self._log_area = QTextEdit()
        self._log_area.setReadOnly(True)
        self._log_area.setStyleSheet(f"""
            QTextEdit {{
                background: {Colors.BG_BASE};
                color: {Colors.TEXT_SECONDARY};
                border: none;
                border-top: 1px solid {Colors.BORDER_SUBTLE};
                font-family: "Cascadia Code", "Consolas", monospace;
                font-size: 11px;
                padding: 8px 16px;
                selection-background-color: {Colors.ACCENT_SUBTLE};
            }}
        """)
        layout.addWidget(self._log_area, 1)

        self._log_message("ONIX Runtime Console initialized", "system")

    # ═══════════════════════════════════════════════════
    # Public API
    # ═══════════════════════════════════════════════════

    def set_active_operation(self, name: str, progress_pct: float = -1):
        """Show an active operation in the console bar."""
        self._active_op = name
        self._is_running = True
        self._op_dot.setStyleSheet(f"color: {Colors.ACCENT}; background: transparent;")
        self._stop_btn.setVisible(True)
        if progress_pct >= 0:
            self._progress_label.setText(f"{progress_pct:.0f}%")
            self._progress_label.setVisible(True)
        if not self._blink_timer.isActive():
            self._blink_timer.start(600)

    def clear_active_operation(self):
        """Clear active operation indicator."""
        self._active_op = ""
        self._is_running = False
        self._op_dot.setStyleSheet(f"color: {Colors.TEXT_DISABLED}; background: transparent;")
        self._stop_btn.setVisible(False)
        self._progress_label.setVisible(False)
        self._blink_timer.stop()
        self._blink_state = True
        self._op_dot.setText("●")

    def update_progress(self, pct: float):
        """Update progress percentage in console bar."""
        if self._is_running:
            self._progress_label.setText(f"{pct:.0f}%")
            self._progress_label.setVisible(True)

    def log_agent_activity(self, agent_name: str, message: str):
        self._log_message(f"[{agent_name}] {message}", "agent")

    def log_task_update(self, task_name: str, status: str):
        color_map = {
            "queued": Colors.TEXT_MUTED,
            "running": Colors.ACCENT,
            "completed": Colors.SUCCESS,
            "failed": Colors.DANGER,
            "cancelled": Colors.WARNING,
        }
        color = color_map.get(status, Colors.TEXT_MUTED)
        self._log_message(f"[Task] {task_name}: {status}", "task", color=color)

    def log_warning(self, message: str):
        self._log_message(f"[WARN] {message}", "warning")

    def log_error(self, message: str):
        self._log_message(f"[ERROR] {message}", "error")

    def log_info(self, message: str):
        self._log_message(message, "info")

    def update_stats(self, stats: dict):
        active = stats.get("active_tasks", 0)
        if active > 0:
            self.set_active_operation(f"{active} tasks running")
        else:
            self.clear_active_operation()

    # ═══════════════════════════════════════════════════
    # Internal
    # ═══════════════════════════════════════════════════

    def _on_stop(self):
        self.stop_requested.emit()
        self.log_warning("Stop requested by user")
        self.clear_active_operation()

    def _blink_dot(self):
        self._blink_state = not self._blink_state
        color = Colors.ACCENT if self._blink_state else Colors.TEXT_DISABLED
        self._op_dot.setStyleSheet(f"color: {color}; background: transparent;")

    def _log_message(self, message: str, msg_type: str = "info", color: str = None):
        from datetime import datetime
        timestamp = datetime.now().strftime("%H:%M:%S")

        if color is None:
            color_map = {
                "system": Colors.TEXT_MUTED,
                "agent": Colors.ACCENT,
                "task": Colors.INFO_TEXT,
                "warning": Colors.WARNING_TEXT,
                "error": Colors.DANGER_TEXT,
                "info": Colors.TEXT_MUTED,
            }
            color = color_map.get(msg_type, Colors.TEXT_MUTED)

        html = (
            f'<span style="color:{Colors.TEXT_DISABLED}">{timestamp}</span> '
            f'<span style="color:{color}">{message}</span>'
        )
        short = message[:140]
        self._latest_log.setText(short)
        self._log_buffer.append(message)
        self._log_area.append(html)

    def _auto_scroll(self):
        cursor = self._log_area.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self._log_area.setTextCursor(cursor)

    def _clear_log(self):
        self._log_buffer.clear()
        self._latest_log.setText("Ready")
        self._log_area.clear()
        self._log_message("Console cleared", "system")

    def _animate_height(self, target: int, hide_log_at_end: bool = False):
        """Smooth terminal-style grow/shrink instead of a hard jump."""
        anim = QVariantAnimation(self)
        anim.setDuration(180)
        anim.setStartValue(self.height())
        anim.setEndValue(int(target))
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(lambda v: self.setFixedHeight(int(v)))
        if hide_log_at_end:
            anim.finished.connect(lambda: self._log_area.setVisible(False))
        anim.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)
        self._height_anim = anim

    def toggle_expand(self):
        if self._expanded:
            self._maximized = False
            self._toggle_btn.setText("▲")
            self._expanded = False
            self._animate_height(CONSOLE_COLLAPSED_HEIGHT, hide_log_at_end=True)
        else:
            self._log_area.setVisible(True)
            self._toggle_btn.setText("▼")
            self._expanded = True
            self._animate_height(CONSOLE_EXPANDED_HEIGHT)

    def toggle_maximize(self):
        """Full terminal mode: the console takes most of the window height."""
        if getattr(self, "_maximized", False):
            self._maximized = False
            if self._expanded:
                self._animate_height(CONSOLE_EXPANDED_HEIGHT)
            else:
                self._animate_height(CONSOLE_COLLAPSED_HEIGHT,
                                     hide_log_at_end=True)
            return
        parent = self.window()
        height = max(CONSOLE_MAX_HEIGHT,
                     int(parent.height() * 0.55) if parent else CONSOLE_MAX_HEIGHT)
        self._maximized = True
        self._expanded = True
        self._toggle_btn.setText("▼")
        self._log_area.setVisible(True)
        self._animate_height(height)
