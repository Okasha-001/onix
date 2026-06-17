"""
Command palette (Ctrl+K) — quick navigation and actions (Phase 5).
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout,
)

from ui.styles.colors import Colors


class CommandPalette(QDialog):
    command_selected = pyqtSignal(str, str)  # action_id, label

    def __init__(self, commands: list[dict], parent=None):
        super().__init__(parent)
        self._commands = commands
        self.setWindowTitle("Command Palette")
        self.setModal(True)
        self.setMinimumWidth(520)
        self.setStyleSheet(f"background:{Colors.BG_SURFACE};color:{Colors.TEXT_PRIMARY};")
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)

        hint = QLabel("Type to filter — Enter to run")
        hint.setStyleSheet(f"color:{Colors.TEXT_MUTED};")
        layout.addWidget(hint)

        self._input = QLineEdit()
        self._input.setPlaceholderText("Go to page, start search…")
        self._input.setFont(QFont("Segoe UI", 12))
        self._input.textChanged.connect(self._filter)
        self._input.returnPressed.connect(self._activate_current)
        layout.addWidget(self._input)

        self._list = QListWidget()
        self._list.itemDoubleClicked.connect(lambda _: self._activate_current())
        layout.addWidget(self._list, 1)

        self._populate("")
        self._input.setFocus()

    def _populate(self, query: str):
        self._list.clear()
        q = query.strip().lower()
        for cmd in self._commands:
            haystack = f"{cmd.get('label','')} {cmd.get('keywords','')}".lower()
            if q and q not in haystack:
                continue
            item = QListWidgetItem(cmd.get("label", cmd.get("id", "")))
            item.setData(Qt.ItemDataRole.UserRole, cmd)
            self._list.addItem(item)
        if self._list.count() and self._list.currentRow() < 0:
            self._list.setCurrentRow(0)

    def _filter(self, text: str):
        self._populate(text)

    def _activate_current(self):
        item = self._list.currentItem()
        if not item:
            return
        cmd = item.data(Qt.ItemDataRole.UserRole) or {}
        self.command_selected.emit(cmd.get("id", ""), cmd.get("label", ""))
        self.accept()


def install_command_palette(window, commands: list[dict], on_command):
    palette_holder = {"dlg": None}

    def _open():
        dlg = CommandPalette(commands, window)
        palette_holder["dlg"] = dlg
        dlg.command_selected.connect(on_command)
        dlg.show()

    shortcut = QShortcut(QKeySequence("Ctrl+K"), window)
    shortcut.activated.connect(_open)
    return shortcut
