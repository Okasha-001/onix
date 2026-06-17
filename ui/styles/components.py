"""Shared UI design-kit for ONIX pages — ported from the Open Design aesthetic.

These are the reusable building blocks every page should compose from so the
whole app reads as one polished product instead of 20 bespoke screens:

    PageHeader        — title + subtitle + right-aligned action slot + hairline
    Card              — elevated panel with optional header / action / hairline
    Badge             — semantic pill (accent/success/info/warning/danger/…)
    StatTile          — metric tile with an icon chip + value + caption
    EmptyState        — centred "nothing here yet" placeholder (vector icon)
    ErrorState        — centred error placeholder + optional Retry button
    LoadingState      — centred indeterminate arc spinner + message
    SegmentedControl  — exclusive view/option toggle (emits ``changed``)
    hline()           — 1px separator

The empty / error / loading trio share one visual vocabulary so every page
reports state the same way instead of each rolling its own label.

Everything pulls colour from ``Colors`` so it re-skins with the theme.
"""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QVBoxLayout, QWidget,
)

from ui.styles.colors import Colors
from ui.styles.layout import RADIUS_LG, RADIUS_MD, RADIUS_SM


class Icon(QWidget):
    """Crisp, minimal line icon drawn with QPainter (no emoji, no bitmaps).

    One consistent 1.7px rounded stroke for the whole app. Pass a ``name`` from
    the set drawn below; unknown names render a neutral dot. Scales to any size.
    """

    _NAMES = (
        "search", "list", "nodes", "document", "user", "globe", "mail",
        "phone", "database", "clock", "shield", "eye", "image", "robot",
        "layers", "map_pin", "bolt", "gear", "grid",
    )

    def __init__(self, name: str, color: str, size: int = 18,
                 stroke: float = 1.7, parent=None):
        super().__init__(parent)
        self._name = name
        self._color = color
        self._stroke = stroke
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def set_color(self, color: str):
        self._color = color
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(self._color), self._stroke)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        w = float(self.width())
        h = float(self.height())
        fn = getattr(self, f"_d_{self._name}", None)
        if fn:
            fn(p, w, h)
        else:
            r = w * 0.12
            p.drawEllipse(QRectF(w * 0.5 - r, h * 0.5 - r, 2 * r, 2 * r))
        p.end()

    # — icon vocabulary (coordinates are fractions of the box) ————————————
    def _d_search(self, p, w, h):
        r = w * 0.26
        cx, cy = w * 0.42, h * 0.42
        p.drawEllipse(QRectF(cx - r, cy - r, 2 * r, 2 * r))
        p.drawLine(QPointF(cx + r * 0.75, cy + r * 0.75), QPointF(w * 0.82, h * 0.82))

    def _d_list(self, p, w, h):
        for i in range(3):
            y = h * (0.30 + 0.20 * i)
            p.drawEllipse(QRectF(w * 0.18 - 1.4, y - 1.4, 2.8, 2.8))
            p.drawLine(QPointF(w * 0.34, y), QPointF(w * 0.82, y))

    def _d_nodes(self, p, w, h):
        nodes = [(0.5, 0.5), (0.5, 0.20), (0.22, 0.76), (0.78, 0.76)]
        cx, cy = w * 0.5, h * 0.5
        for fx, fy in nodes[1:]:
            p.drawLine(QPointF(cx, cy), QPointF(w * fx, h * fy))
        for fx, fy in nodes:
            r = w * 0.085
            p.drawEllipse(QRectF(w * fx - r, h * fy - r, 2 * r, 2 * r))

    def _d_document(self, p, w, h):
        x0, y0, x1, y1 = w * 0.27, h * 0.16, w * 0.73, h * 0.84
        p.drawRoundedRect(QRectF(x0, y0, x1 - x0, y1 - y0), 2.5, 2.5)
        for i in range(3):
            yy = h * (0.40 + 0.15 * i)
            p.drawLine(QPointF(x0 + w * 0.10, yy), QPointF(x1 - w * 0.10, yy))

    def _d_user(self, p, w, h):
        r = w * 0.155
        p.drawEllipse(QRectF(w * 0.5 - r, h * 0.28 - r, 2 * r, 2 * r))
        p.drawArc(QRectF(w * 0.26, h * 0.52, w * 0.48, h * 0.46), 0, 180 * 16)

    def _d_globe(self, p, w, h):
        r = w * 0.31
        cx, cy = w * 0.5, h * 0.5
        p.drawEllipse(QRectF(cx - r, cy - r, 2 * r, 2 * r))
        p.drawEllipse(QRectF(cx - r * 0.45, cy - r, r * 0.9, 2 * r))
        p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))

    def _d_mail(self, p, w, h):
        x0, y0, x1, y1 = w * 0.20, h * 0.29, w * 0.80, h * 0.71
        p.drawRoundedRect(QRectF(x0, y0, x1 - x0, y1 - y0), 2.5, 2.5)
        mid = QPointF((x0 + x1) / 2, h * 0.54)
        p.drawLine(QPointF(x0, y0), mid)
        p.drawLine(QPointF(x1, y0), mid)

    def _d_phone(self, p, w, h):
        x0, y0, x1, y1 = w * 0.34, h * 0.16, w * 0.66, h * 0.84
        p.drawRoundedRect(QRectF(x0, y0, x1 - x0, y1 - y0), 3.5, 3.5)
        p.drawLine(QPointF(w * 0.44, h * 0.74), QPointF(w * 0.56, h * 0.74))

    def _d_database(self, p, w, h):
        x0, x1 = w * 0.24, w * 0.76
        ry = h * 0.085
        top, bot = h * 0.26, h * 0.74
        mid = (top + bot) / 2
        p.drawEllipse(QRectF(x0, top - ry, x1 - x0, 2 * ry))
        p.drawLine(QPointF(x0, top), QPointF(x0, bot))
        p.drawLine(QPointF(x1, top), QPointF(x1, bot))
        p.drawArc(QRectF(x0, bot - ry, x1 - x0, 2 * ry), 0, -180 * 16)
        p.drawArc(QRectF(x0, mid - ry, x1 - x0, 2 * ry), 0, -180 * 16)

    def _d_clock(self, p, w, h):
        r = w * 0.32
        cx, cy = w * 0.5, h * 0.5
        p.drawEllipse(QRectF(cx - r, cy - r, 2 * r, 2 * r))
        p.drawLine(QPointF(cx, cy), QPointF(cx, cy - r * 0.55))
        p.drawLine(QPointF(cx, cy), QPointF(cx + r * 0.45, cy))

    def _d_shield(self, p, w, h):
        path = QPainterPath()
        path.moveTo(w * 0.5, h * 0.16)
        path.lineTo(w * 0.78, h * 0.28)
        path.lineTo(w * 0.78, h * 0.55)
        path.cubicTo(w * 0.78, h * 0.74, w * 0.5, h * 0.86, w * 0.5, h * 0.86)
        path.cubicTo(w * 0.5, h * 0.86, w * 0.22, h * 0.74, w * 0.22, h * 0.55)
        path.lineTo(w * 0.22, h * 0.28)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(w * 0.40, h * 0.50), QPointF(w * 0.47, h * 0.58))
        p.drawLine(QPointF(w * 0.47, h * 0.58), QPointF(w * 0.62, h * 0.42))

    def _d_eye(self, p, w, h):
        path = QPainterPath()
        path.moveTo(w * 0.16, h * 0.5)
        path.quadTo(w * 0.5, h * 0.18, w * 0.84, h * 0.5)
        path.quadTo(w * 0.5, h * 0.82, w * 0.16, h * 0.5)
        p.drawPath(path)
        r = w * 0.12
        p.drawEllipse(QRectF(w * 0.5 - r, h * 0.5 - r, 2 * r, 2 * r))

    def _d_image(self, p, w, h):
        x0, y0, x1, y1 = w * 0.18, h * 0.22, w * 0.82, h * 0.78
        p.drawRoundedRect(QRectF(x0, y0, x1 - x0, y1 - y0), 3, 3)
        rr = w * 0.07
        p.drawEllipse(QRectF(w * 0.32 - rr, h * 0.38 - rr, 2 * rr, 2 * rr))
        p.drawPolyline([QPointF(x0, y1), QPointF(w * 0.42, h * 0.54),
                        QPointF(w * 0.56, h * 0.64), QPointF(x1, h * 0.40)])

    def _d_robot(self, p, w, h):
        x0, y0, x1, y1 = w * 0.24, h * 0.32, w * 0.76, h * 0.76
        p.drawRoundedRect(QRectF(x0, y0, x1 - x0, y1 - y0), 4, 4)
        p.drawLine(QPointF(w * 0.5, h * 0.20), QPointF(w * 0.5, h * 0.32))
        p.drawEllipse(QRectF(w * 0.5 - 1.6, h * 0.16 - 1.6, 3.2, 3.2))
        rr = w * 0.05
        p.drawEllipse(QRectF(w * 0.39 - rr, h * 0.50 - rr, 2 * rr, 2 * rr))
        p.drawEllipse(QRectF(w * 0.61 - rr, h * 0.50 - rr, 2 * rr, 2 * rr))

    def _d_layers(self, p, w, h):
        cx = w * 0.5
        p.drawPolygon([QPointF(cx, h * 0.20), QPointF(w * 0.80, h * 0.38),
                       QPointF(cx, h * 0.56), QPointF(w * 0.20, h * 0.38)])
        p.drawPolyline([QPointF(w * 0.20, h * 0.54), QPointF(cx, h * 0.72),
                        QPointF(w * 0.80, h * 0.54)])

    def _d_map_pin(self, p, w, h):
        path = QPainterPath()
        path.moveTo(w * 0.5, h * 0.84)
        path.cubicTo(w * 0.5, h * 0.84, w * 0.74, h * 0.56, w * 0.74, h * 0.40)
        path.cubicTo(w * 0.74, h * 0.24, w * 0.5, h * 0.16, w * 0.5, h * 0.16)
        path.cubicTo(w * 0.5, h * 0.16, w * 0.26, h * 0.24, w * 0.26, h * 0.40)
        path.cubicTo(w * 0.26, h * 0.56, w * 0.5, h * 0.84, w * 0.5, h * 0.84)
        p.drawPath(path)
        r = w * 0.09
        p.drawEllipse(QRectF(w * 0.5 - r, h * 0.40 - r, 2 * r, 2 * r))

    def _d_bolt(self, p, w, h):
        p.drawPolyline([QPointF(w * 0.56, h * 0.16), QPointF(w * 0.34, h * 0.54),
                        QPointF(w * 0.50, h * 0.54), QPointF(w * 0.44, h * 0.84),
                        QPointF(w * 0.66, h * 0.46), QPointF(w * 0.50, h * 0.46),
                        QPointF(w * 0.56, h * 0.16)])

    def _d_gear(self, p, w, h):
        import math
        cx, cy = w * 0.5, h * 0.5
        rin, rout = w * 0.15, w * 0.30
        for deg in range(0, 360, 45):
            a = math.radians(deg)
            p.drawLine(QPointF(cx + rin * math.cos(a), cy + rin * math.sin(a)),
                       QPointF(cx + rout * math.cos(a), cy + rout * math.sin(a)))
        p.drawEllipse(QRectF(cx - rin, cy - rin, 2 * rin, 2 * rin))

    def _d_grid(self, p, w, h):
        x0, y0, x1, y1 = w * 0.20, h * 0.20, w * 0.80, h * 0.80
        p.drawRoundedRect(QRectF(x0, y0, x1 - x0, y1 - y0), 2.5, 2.5)
        p.drawLine(QPointF((x0 + x1) / 2, y0), QPointF((x0 + x1) / 2, y1))
        p.drawLine(QPointF(x0, (y0 + y1) / 2), QPointF(x1, (y0 + y1) / 2))


def icon_chip(name: str, color: str, box: int = 30, icon_size: int = 16,
              bg: str | None = None, border: str | None = None) -> QFrame:
    """A tinted rounded square holding a centred line :class:`Icon`."""
    chip = QFrame()
    chip.setObjectName("IconChip")
    chip.setFixedSize(box, box)
    chip.setStyleSheet(
        f"QFrame#IconChip {{ background:{bg or Colors.BG_SURFACE};"
        f" border:1px solid {border or Colors.BORDER_DEFAULT};"
        f" border-radius:{RADIUS_MD}px; }}"
    )
    lay = QHBoxLayout(chip)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(Icon(name, color, size=icon_size), 0, Qt.AlignmentFlag.AlignCenter)
    return chip


# Semantic tone → (text, background, border). One source of truth for pills,
# badges and accent chips so every status reads consistently across pages.
TONES: dict[str, tuple[str, str, str]] = {
    "accent":  (Colors.ACCENT,            Colors.ACCENT_SUBTLE, Colors.ACCENT_BORDER),
    "success": (Colors.SUCCESS_TEXT,      Colors.SUCCESS_BG,    Colors.SUCCESS),
    "info":    (Colors.INFO_TEXT,         Colors.INFO_BG,       Colors.INFO),
    "warning": (Colors.WARNING_TEXT,      Colors.WARNING_BG,    Colors.WARNING),
    "danger":  (Colors.DANGER_TEXT,       Colors.DANGER_BG,     Colors.DANGER),
    "violet":  (Colors.ACCENT_PURPLE_LIGHT, Colors.TRUTH_BG,    Colors.ACCENT_PURPLE),
    "neutral": (Colors.TEXT_SECONDARY,    Colors.BG_SURFACE,    Colors.BORDER_DEFAULT),
}


def tone(name: str) -> tuple[str, str, str]:
    """Resolve a tone name to (text, bg, border), defaulting to neutral."""
    return TONES.get(name, TONES["neutral"])


def hline(color: str | None = None) -> QFrame:
    """A 1px horizontal separator that matches the theme."""
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background:{color or Colors.BORDER_SUBTLE}; border:none;")
    return line


class Badge(QLabel):
    """Small rounded status pill, coloured by semantic tone."""

    def __init__(self, text: str, tone_name: str = "neutral", dot: bool = False, parent=None):
        super().__init__(parent)
        fg, bg, border = tone(tone_name)
        self.setText(f"●  {text}" if dot else text)
        self.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        self.setStyleSheet(
            f"color:{fg}; background:{bg}; border:1px solid {border};"
            f"border-radius:{RADIUS_SM}px; padding:3px 9px;"
        )

    def set_tone(self, text: str, tone_name: str, dot: bool = False):
        fg, bg, border = tone(tone_name)
        self.setText(f"●  {text}" if dot else text)
        self.setStyleSheet(
            f"color:{fg}; background:{bg}; border:1px solid {border};"
            f"border-radius:{RADIUS_SM}px; padding:3px 9px;"
        )


class PageHeader(QWidget):
    """Standard page title block: title + subtitle on the left, actions on the
    right, with a hairline underneath. Add controls with :meth:`add_action`."""

    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        row = QHBoxLayout()
        row.setSpacing(12)

        text_col = QVBoxLayout()
        text_col.setSpacing(3)
        self._title = QLabel(title)
        self._title.setFont(QFont("Segoe UI", 19, QFont.Weight.Bold))
        self._title.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
        text_col.addWidget(self._title)

        self._subtitle = QLabel(subtitle)
        self._subtitle.setFont(QFont("Segoe UI", 12))
        self._subtitle.setStyleSheet(f"color:{Colors.TEXT_SECONDARY}; background:transparent;")
        self._subtitle.setWordWrap(True)
        self._subtitle.setVisible(bool(subtitle))
        text_col.addWidget(self._subtitle)
        row.addLayout(text_col, 1)

        self._actions = QHBoxLayout()
        self._actions.setSpacing(8)
        self._actions.addStretch()
        row.addLayout(self._actions)

        outer.addLayout(row)
        outer.addWidget(hline())

    def add_action(self, widget: QWidget):
        """Add a control (button, badge, segmented toggle) to the right side."""
        self._actions.insertWidget(self._actions.count() - 1, widget)

    def set_title(self, title: str):
        self._title.setText(title)

    def set_subtitle(self, subtitle: str):
        self._subtitle.setText(subtitle)
        self._subtitle.setVisible(bool(subtitle))


class Card(QFrame):
    """Elevated panel that pops off the app background. Optional header with a
    title, caption and a right-aligned action slot, plus a separating hairline.

    Add content via :meth:`body` (a QVBoxLayout) or the add_* helpers."""

    def __init__(self, title: str = "", caption: str = "", parent=None,
                 padding: int = 16):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setStyleSheet(
            f"QFrame#Card {{ background:{Colors.BG_SECONDARY};"
            f" border:1px solid {Colors.BORDER_DEFAULT}; border-radius:{RADIUS_LG}px; }}"
        )
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(padding, padding, padding, padding)
        self._outer.setSpacing(12)

        self._header_row = None
        if title:
            self._header_row = QHBoxLayout()
            self._header_row.setSpacing(10)
            col = QVBoxLayout()
            col.setSpacing(2)
            tl = QLabel(title)
            tl.setFont(QFont("Segoe UI", 13, QFont.Weight.DemiBold))
            tl.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
            col.addWidget(tl)
            self._title_label = tl
            if caption:
                cl = QLabel(caption)
                cl.setFont(QFont("Segoe UI", 11))
                cl.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent;")
                col.addWidget(cl)
            self._header_row.addLayout(col, 1)
            self._header_row.addStretch()
            self._outer.addLayout(self._header_row)
            self._outer.addWidget(hline())

        self._body = QVBoxLayout()
        self._body.setSpacing(10)
        self._outer.addLayout(self._body)

    def body(self) -> QVBoxLayout:
        return self._body

    def add_widget(self, widget: QWidget, stretch: int = 0):
        self._body.addWidget(widget, stretch)

    def add_layout(self, layout):
        self._body.addLayout(layout)

    def add_header_action(self, widget: QWidget):
        """Add a control to the right of the card header (no-op without header)."""
        if self._header_row is not None:
            self._header_row.insertWidget(self._header_row.count() - 1, widget)


class StatTile(QFrame):
    """Metric tile: tinted icon chip, label, big value, optional caption.

    Hovers lift the border to the accent so the dashboard feels alive."""

    def __init__(self, label: str, value: str = "0", caption: str = "",
                 icon: str = "", tone_name: str = "accent", parent=None):
        super().__init__(parent)
        fg, bg, border = tone(tone_name)
        self._accent = fg
        self.setObjectName("StatTile")
        self.setMinimumHeight(96)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            f"QFrame#StatTile {{ background:{Colors.BG_SECONDARY};"
            f" border:1px solid {Colors.BORDER_DEFAULT}; border-radius:{RADIUS_LG}px; }}"
            f"QFrame#StatTile:hover {{ border-color:{fg}; }}"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(icon_chip(icon, fg, box=30, icon_size=16, bg=bg, border=border))
        lbl = QLabel(label)
        lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        lbl.setStyleSheet(f"color:{Colors.TEXT_SECONDARY}; background:transparent;")
        top.addWidget(lbl, 1)
        root.addLayout(top)

        self._value = QLabel(value)
        self._value.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
        self._value.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
        root.addWidget(self._value)

        self._caption = QLabel(caption)
        self._caption.setFont(QFont("Segoe UI", 10))
        self._caption.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent;")
        self._caption.setVisible(bool(caption))
        root.addWidget(self._caption)

    def update_value(self, value: str, caption: str | None = None):
        self._value.setText(str(value))
        if caption is not None:
            self._caption.setText(caption)
            self._caption.setVisible(bool(caption))


def _state_glyph(icon: str, color: str, bg: str, border: str, box: int = 56):
    """Build the round chip at the top of a state widget.

    If ``icon`` is a known vector :class:`Icon` name it renders the crisp line
    icon (preferred — matches the rest of the app); otherwise it falls back to
    rendering ``icon`` as a centred glyph so legacy callers still work.
    """
    chip = QFrame()
    chip.setObjectName("StateGlyph")
    chip.setFixedSize(box, box)
    chip.setStyleSheet(
        f"QFrame#StateGlyph {{ background:{bg};"
        f" border:1px solid {border}; border-radius:{box // 2}px; }}"
    )
    lay = QHBoxLayout(chip)
    lay.setContentsMargins(0, 0, 0, 0)
    if icon in Icon._NAMES:
        lay.addWidget(Icon(icon, color, size=int(box * 0.46)),
                      0, Qt.AlignmentFlag.AlignCenter)
    else:
        glyph = QLabel(icon or "")
        glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        glyph.setFont(QFont("Segoe UI", int(box * 0.4)))
        glyph.setStyleSheet(f"color:{color}; background:transparent; border:none;")
        lay.addWidget(glyph)
    return chip


class EmptyState(QWidget):
    """Centred placeholder for empty content areas.

    ``icon`` accepts a vector :class:`Icon` name (preferred, e.g. ``"search"``,
    ``"map_pin"``, ``"database"``) or a fallback glyph string."""

    def __init__(self, title: str, hint: str = "", icon: str = "grid", parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(10)

        wrap = QHBoxLayout()
        wrap.addStretch()
        wrap.addWidget(_state_glyph(icon, Colors.TEXT_MUTED, Colors.BG_SURFACE,
                                    Colors.BORDER_DEFAULT))
        wrap.addStretch()
        layout.addLayout(wrap)

        t = QLabel(title)
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setFont(QFont("Segoe UI", 13, QFont.Weight.DemiBold))
        t.setStyleSheet(f"color:{Colors.TEXT_SECONDARY}; background:transparent;")
        layout.addWidget(t)

        if hint:
            h = QLabel(hint)
            h.setAlignment(Qt.AlignmentFlag.AlignCenter)
            h.setWordWrap(True)
            h.setFont(QFont("Segoe UI", 11))
            h.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent;")
            layout.addWidget(h)


class ErrorState(QWidget):
    """Centred error placeholder — danger-toned icon, message, optional Retry.

    Connect to :attr:`retry_requested` to wire a re-run button."""

    retry_requested = pyqtSignal()

    def __init__(self, title: str = "Something went wrong", hint: str = "",
                 retry: bool = True, parent=None):
        super().__init__(parent)
        fg, bg, border = tone("danger")
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(10)

        wrap = QHBoxLayout()
        wrap.addStretch()
        wrap.addWidget(_state_glyph("shield", fg, bg, border))
        wrap.addStretch()
        layout.addLayout(wrap)

        t = QLabel(title)
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setFont(QFont("Segoe UI", 13, QFont.Weight.DemiBold))
        t.setStyleSheet(f"color:{Colors.TEXT_PRIMARY}; background:transparent;")
        layout.addWidget(t)

        self._hint = QLabel(hint)
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hint.setWordWrap(True)
        self._hint.setFont(QFont("Segoe UI", 11))
        self._hint.setStyleSheet(f"color:{Colors.TEXT_MUTED}; background:transparent;")
        self._hint.setVisible(bool(hint))
        layout.addWidget(self._hint)

        if retry:
            btn_row = QHBoxLayout()
            btn_row.addStretch()
            btn = QPushButton("Retry")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
            btn.setStyleSheet(
                f"QPushButton {{ background:transparent; color:{fg};"
                f" border:1px solid {border}; border-radius:{RADIUS_MD}px;"
                f" padding:6px 18px; }}"
                f"QPushButton:hover {{ background:{bg}; }}")
            btn.clicked.connect(self.retry_requested.emit)
            btn_row.addWidget(btn)
            btn_row.addStretch()
            layout.addLayout(btn_row)

    def set_message(self, title: str, hint: str = ""):
        self._hint.setText(hint)
        self._hint.setVisible(bool(hint))


class LoadingState(QWidget):
    """Centred indeterminate loading state — a smooth line-style arc spinner
    (matches the app's monoline aesthetic) plus a message. Animation runs only
    while the widget is visible (cheap)."""

    def __init__(self, message: str = "Working…", parent=None):
        super().__init__(parent)
        from PyQt6.QtCore import QTimer
        self._angle = 0
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(12)

        self._spinner = _ArcSpinner()
        wrap = QHBoxLayout()
        wrap.addStretch()
        wrap.addWidget(self._spinner)
        wrap.addStretch()
        layout.addLayout(wrap)

        self._msg = QLabel(message)
        self._msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._msg.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
        self._msg.setStyleSheet(f"color:{Colors.TEXT_SECONDARY}; background:transparent;")
        layout.addWidget(self._msg)

    def set_message(self, message: str):
        self._msg.setText(message)

    def showEvent(self, event):
        super().showEvent(event)
        self._spinner.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._spinner.stop()


class _ArcSpinner(QWidget):
    """A 270° arc that rotates — minimal, theme-coloured, GPU-cheap."""

    def __init__(self, size: int = 40, parent=None):
        super().__init__(parent)
        from PyQt6.QtCore import QTimer
        self.setFixedSize(size, size)
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def start(self):
        if not self._timer.isActive():
            self._timer.start(28)

    def stop(self):
        self._timer.stop()

    def _tick(self):
        self._angle = (self._angle + 12) % 360
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # faint full ring
        track = QPen(QColor(Colors.BORDER_DEFAULT), 3.0)
        track.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(track)
        m = 5
        p.drawArc(m, m, self.width() - 2 * m, self.height() - 2 * m, 0, 360 * 16)
        # bright moving arc
        arc = QPen(QColor(Colors.ACCENT), 3.0)
        arc.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(arc)
        p.drawArc(m, m, self.width() - 2 * m, self.height() - 2 * m,
                  -self._angle * 16, 270 * 16)
        p.end()


class SegmentedControl(QWidget):
    """Exclusive toggle of options rendered as a single pill group. Useful for
    "more display options" — list/grid/compact, time ranges, filters, etc.

    ``options`` is a list of (value, label). Emits ``changed(value)``."""

    changed = pyqtSignal(str)

    def __init__(self, options: list[tuple[str, str]], active: str | None = None, parent=None):
        super().__init__(parent)
        self.setStyleSheet(
            f"background:{Colors.BG_SURFACE}; border:1px solid {Colors.BORDER_DEFAULT};"
            f"border-radius:{RADIUS_MD}px;"
        )
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(3)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}

        for value, label in options:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
            btn.setStyleSheet(self._btn_style())
            btn.clicked.connect(lambda _checked, v=value: self._on_pick(v))
            self._group.addButton(btn)
            self._buttons[value] = btn
            row.addWidget(btn)

        first = active or (options[0][0] if options else None)
        if first in self._buttons:
            self._buttons[first].setChecked(True)
        self._value = first

    def _btn_style(self) -> str:
        return f"""
            QPushButton {{
                background:transparent; color:{Colors.TEXT_SECONDARY};
                border:none; border-radius:{RADIUS_SM}px; padding:5px 14px;
            }}
            QPushButton:hover {{ color:{Colors.TEXT_PRIMARY}; }}
            QPushButton:checked {{ background:{Colors.BG_ELEVATED}; color:{Colors.ACCENT}; }}
        """

    def _on_pick(self, value: str):
        self._value = value
        self.changed.emit(value)

    def value(self) -> str | None:
        return self._value

    def set_value(self, value: str):
        if value in self._buttons:
            self._buttons[value].setChecked(True)
            self._value = value
