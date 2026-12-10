"""Small reusable widgets for the Lumine2 desktop panel."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)
from lumine2_client.gui.controller import ActionDetails

class Badge(QLabel):
    def __init__(self, text: str = "", tone: str = "info", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("Badge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.set_tone(tone)

    def set_tone(self, tone: str) -> None:
        self.setProperty("tone", tone)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def set_status(self, text: str, tone: str) -> None:
        self.setText(text)
        self.set_tone(tone)


class NavButton(QPushButton):
    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("Nav")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(40)


class Divider(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Divider")
        self.setFrameShape(QFrame.Shape.NoFrame)


class SectionCard(QFrame):
    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(10)
        header = QHBoxLayout()
        header.setSpacing(8)
        title_label = QLabel(title)
        title_label.setObjectName("SectionTitle")
        header.addWidget(title_label)
        if subtitle:
            subtitle_label = QLabel(subtitle)
            subtitle_label.setObjectName("Tiny")
            header.addWidget(subtitle_label)
        header.addStretch(1)
        self.header = header
        outer.addLayout(header)
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        outer.addLayout(self.body, 1)

    def add_widget(self, widget: QWidget) -> QWidget:
        self.body.addWidget(widget)
        return widget

    def add_layout(self, layout) -> None:
        self.body.addLayout(layout)


class InfoRow(QWidget):
    def __init__(self, label: str, value: str = "—", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.label = QLabel(label)
        self.label.setObjectName("Muted")
        self.value = QLabel(value)
        self.value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.label)
        layout.addStretch(1)
        layout.addWidget(self.value)

    def set_value(self, value: str) -> None:
        self.value.setText(value or "—")


class StatusCard(QFrame):
    def __init__(self, title: str, icon: str = "●", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumHeight(148)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(7)
        icon_label = QLabel(icon)
        icon_label.setObjectName("CardIcon")
        top.addWidget(icon_label)
        title_label = QLabel(title)
        title_label.setObjectName("CardTitle")
        top.addWidget(title_label)
        top.addStretch(1)
        self.badge = Badge("—", "info")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        top.addWidget(self.badge)
        layout.addLayout(top)
        self.value = QLabel("—")
        self.value.setObjectName("CardValue")
        layout.addWidget(self.value)
        self.detail = QLabel("")
        self.detail.setObjectName("CardDetail")
        self.detail.setWordWrap(True)
        self.detail.setMinimumHeight(28)
        layout.addWidget(self.detail)
        layout.addStretch(1)
        self.info = QVBoxLayout()
        self.info.setSpacing(2)
        layout.addLayout(self.info)

    def set_state(self, value: str, detail: str = "", tone: str = "info",
                  badge: str | None = None) -> None:
        self.value.setText(value)
        self.detail.setText(detail)
        self.badge.set_status(badge or value, tone)

    def add_info(self, label: str, value: str = "—") -> InfoRow:
        row = InfoRow(label, value)
        self.info.addWidget(row)
        return row


def muted(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Muted")
    return label


def tiny(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Tiny")
    return label


def field_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Muted")
    return label


class Sparkline(QWidget):
    """Compact 0..100 history graph without a QtCharts dependency."""

    def __init__(self, color: str = "#6b8cff", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self._values: list[float] = []
        self.setMinimumHeight(42)
        self.setMaximumHeight(54)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def set_values(self, values) -> None:
        self._values = [max(0.0, min(100.0, float(value))) for value in values][-60:]
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1.0, 2.0, -1.0, -2.0)
        painter.setPen(QPen(QColor("#1d2b38"), 1, Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(rect.left(), rect.center().y()),
                         QPointF(rect.right(), rect.center().y()))
        if len(self._values) < 2 or rect.width() <= 0 or rect.height() <= 0:
            return
        points = []
        for index, value in enumerate(self._values):
            x = rect.left() + rect.width() * index / (len(self._values) - 1)
            y = rect.bottom() - rect.height() * value / 100.0
            points.append(QPointF(x, y))
        path = QPainterPath(points[0])
        for point in points[1:]:
            path.lineTo(point)
        fill = QPainterPath(path)
        fill.lineTo(rect.right(), rect.bottom())
        fill.lineTo(rect.left(), rect.bottom())
        fill.closeSubpath()
        painter.fillPath(fill, QColor(self._color.red(), self._color.green(),
                                      self._color.blue(), 34))
        painter.setPen(QPen(self._color, 2.0, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)


class CoreBars(QWidget):
    """Per-logical-core load bars, similar to Task Manager's CPU view."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._values: list[float] = []
        self.setMinimumHeight(28)
        self.setMaximumHeight(38)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_values(self, values) -> None:
        self._values = [max(0.0, min(100.0, float(value))) for value in values]
        self.update()

    def paintEvent(self, _event) -> None:
        if not self._values:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gap = 2.0
        width = (self.width() - gap * (len(self._values) - 1)) / len(self._values)
        if width <= 0:
            return
        for index, value in enumerate(self._values):
            x = index * (width + gap)
            height = max(2.0, self.height() * value / 100.0)
            y = self.height() - height
            if value >= 85:
                colour = QColor("#ff6b7a")
            elif value >= 60:
                colour = QColor("#f6c177")
            else:
                colour = QColor("#6b8cff")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#172534"))
            painter.drawRoundedRect(QRectF(x, 0, width, self.height()), 2, 2)
            painter.setBrush(colour)
            painter.drawRoundedRect(QRectF(x, y, width, height), 2, 2)


def mouse_vector(dx: float, dy: float, radius: float, full_scale: float = 120.0) -> tuple[float, float]:
    """Offset of the drag dot for a mouse delta, clamped to ``radius`` pixels."""
    if not dx and not dy:
        return 0.0, 0.0
    scale = radius / max(1.0, full_scale)
    offset_x, offset_y = dx * scale, dy * scale
    length = (offset_x ** 2 + offset_y ** 2) ** 0.5
    if length > radius:
        factor = radius / length
        offset_x, offset_y = offset_x * factor, offset_y * factor
    return offset_x, offset_y


KEY_ALIASES = {
    "SPACE": "Space", " ": "Space", "ESC": "Esc", "ESCAPE": "Esc",
    "CONTROL": "Ctrl", "CTRL": "Ctrl", "SHIFT": "Shift", "ALT": "Alt",
    "UP": "↑", "DOWN": "↓", "LEFT": "←", "RIGHT": "→",
    "RETURN": "Enter", "ENTER": "Enter", "BACKSPACE": "Backspace",
}


class InputVisualizer(QWidget):
    """Full keyboard plus a mouse pad with a drag-vector circle."""

    # (label, width in key units); rows are left aligned against the widest row.
    KEYBOARD_ROWS = (
        (("Esc", 1.3), ("F1", 1.0), ("F2", 1.0), ("F3", 1.0), ("F4", 1.0),
         ("F5", 1.0), ("F6", 1.0), ("F7", 1.0), ("F8", 1.0), ("F9", 1.0),
         ("F10", 1.0), ("F11", 1.0), ("F12", 1.0), ("PrtSc", 1.2),
         ("Del", 1.0)),
        (("`", 1.0), ("1", 1.0), ("2", 1.0), ("3", 1.0), ("4", 1.0), ("5", 1.0),
         ("6", 1.0), ("7", 1.0), ("8", 1.0), ("9", 1.0), ("0", 1.0), ("-", 1.0),
         ("=", 1.0), ("Backspace", 2.2)),
        (("Tab", 1.6), ("Q", 1.0), ("W", 1.0), ("E", 1.0), ("R", 1.0), ("T", 1.0),
         ("Y", 1.0), ("U", 1.0), ("I", 1.0), ("O", 1.0), ("P", 1.0), ("[", 1.0),
         ("]", 1.0), ("\\", 1.4)),
        (("Caps", 1.9), ("A", 1.0), ("S", 1.0), ("D", 1.0), ("F", 1.0), ("G", 1.0),
         ("H", 1.0), ("J", 1.0), ("K", 1.0), ("L", 1.0), (";", 1.0), ("'", 1.0),
         ("Enter", 2.2)),
        (("Shift", 2.4), ("Z", 1.0), ("X", 1.0), ("C", 1.0), ("V", 1.0), ("B", 1.0),
         ("N", 1.0), ("M", 1.0), (",", 1.0), (".", 1.0), ("/", 1.0),
         ("Shift", 2.7)),
        (("Ctrl", 1.4), ("Win", 1.2), ("Alt", 1.2), ("Space", 6.4), ("Alt", 1.2),
         ("Win", 1.2), ("Menu", 1.2), ("Ctrl", 1.4)),
    )
    NAV_ROWS = (
        (("Ins", 1.0), ("Home", 1.0), ("PgUp", 1.0)),
        (("Del", 1.0), ("End", 1.0), ("PgDn", 1.0)),
        (("", 1.0), ("↑", 1.0), ("", 1.0)),
        (("←", 1.0), ("↓", 1.0), ("→", 1.0)),
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._details = ActionDetails()
        self.setMinimumHeight(190)
        self.setMaximumHeight(235)
        self.setMinimumWidth(420)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_action(self, details: ActionDetails | None) -> None:
        self._details = details or ActionDetails()
        self.update()

    # -- geometry helpers -------------------------------------------------

    @staticmethod
    def pressed_labels(keys) -> set[str]:
        labels = set()
        for key in keys:
            name = str(key).strip().upper()
            labels.add(KEY_ALIASES.get(name, name).upper())
        return labels

    # -- painting ---------------------------------------------------------

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, height = self.width(), self.height()
        keyboard_width = max(360.0, width * 0.76)
        self._draw_keyboard(painter, QRectF(2, 18, keyboard_width - 8, height - 24))
        self._draw_mouse(painter, QRectF(keyboard_width + 6, 18, width - keyboard_width - 10,
                                         height - 24))
        painter.setPen(QColor("#667c91"))
        painter.setFont(QFont("Microsoft YaHei UI", 8))
        painter.drawText(QRectF(2, 0, keyboard_width, 16), Qt.AlignmentFlag.AlignLeft, "键盘")
        painter.drawText(QRectF(keyboard_width + 6, 0, width - keyboard_width, 16),
                         Qt.AlignmentFlag.AlignLeft, "鼠标")

    @classmethod
    def key_rects(cls, area: QRectF) -> list[tuple[str, QRectF]]:
        """Every key rectangle for the given drawing area (also used by tests)."""
        if area.width() <= 0 or area.height() <= 0:
            return []
        rows = cls.KEYBOARD_ROWS
        gap = 2.0
        main_units = max(sum(unit for _, unit in row) for row in rows)
        nav_units = max(sum(unit for _, unit in row) for row in cls.NAV_ROWS) + 0.6
        total_units = main_units + nav_units
        unit_width = area.width() / max(1.0, total_units)
        key_height = min(22.0, (area.height() - gap * (len(rows) - 1)) / len(rows))
        rects: list[tuple[str, QRectF]] = []
        for row_index, row in enumerate(rows):
            y = area.top() + row_index * (key_height + gap)
            x = area.left()
            for label, unit in row:
                rects.append((label, QRectF(x, y, unit_width * unit - gap, key_height)))
                x += unit_width * unit
        nav_left = area.left() + unit_width * (main_units + 0.6)
        nav_unit = min(unit_width * 1.05, (area.width() - unit_width * (main_units + 0.6)) / 3.0)
        for row_index, row in enumerate(cls.NAV_ROWS):
            y = area.top() + (row_index + 2) * (key_height + gap)
            for column, (label, _unit) in enumerate(row):
                if not label:
                    continue
                rects.append((label, QRectF(nav_left + column * nav_unit, y,
                                            nav_unit - gap, key_height)))
        return rects

    def _draw_keyboard(self, painter: QPainter, area: QRectF) -> None:
        pressed = self.pressed_labels(self._details.keys)
        for label, rect in self.key_rects(area):
            self._draw_key(painter, rect, label, label.upper() in pressed)

    def _draw_key(self, painter: QPainter, rect: QRectF, label: str, active: bool) -> None:
        painter.setPen(QPen(QColor("#6b8cff") if active else QColor("#26394b"), 1.0))
        painter.setBrush(QColor("#6b8cff") if active else QColor("#111e2a"))
        painter.drawRoundedRect(rect, 3.5, 3.5)
        painter.setPen(QColor("#08101c") if active else QColor("#9db5cc"))
        size = 6.5 if len(label) <= 2 else 6.0
        painter.setFont(QFont("Segoe UI", size, QFont.Weight.Bold if active
                              else QFont.Weight.Normal))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)

    def _draw_mouse(self, painter: QPainter, area: QRectF) -> None:
        radius = min(area.width(), area.height() - 26) / 2 - 6
        if radius < 20:
            return
        center = QPointF(area.center().x(), area.top() + 12 + radius)
        painter.setPen(QPen(QColor("#2a4054"), 1.4))
        painter.setBrush(QColor("#0f1a24"))
        painter.drawEllipse(center, radius, radius)
        painter.setPen(QPen(QColor("#1d2f40"), 1.0, Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(center.x() - radius, center.y()),
                         QPointF(center.x() + radius, center.y()))
        painter.drawLine(QPointF(center.x(), center.y() - radius),
                         QPointF(center.x(), center.y() + radius))

        dx, dy = self._details.dx, self._details.dy
        offset_x, offset_y = mouse_vector(dx, dy, radius)
        dot = QPointF(center.x() + offset_x, center.y() + offset_y)
        if offset_x or offset_y:
            painter.setPen(QPen(QColor("#58d5c0"), 2.0))
            painter.drawLine(center, dot)
            painter.setBrush(QColor("#58d5c0"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(dot, 4.5, 4.5)
        else:
            painter.setBrush(QColor("#33506a"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(center, 3.0, 3.0)

        buttons = self._details.buttons
        labels = (("LMB", "左"), ("RMB", "右"), ("MB", "中"))
        chip_width = min(42.0, (area.width() - 8) / 3)
        chip_y = center.y() + radius + 4
        for index, (name, text) in enumerate(labels):
            active = name in buttons
            rect = QRectF(area.left() + 2 + index * (chip_width + 2), chip_y, chip_width, 14)
            painter.setPen(QPen(QColor("#6b8cff") if active else QColor("#26394b"), 1.0))
            painter.setBrush(QColor("#6b8cff") if active else QColor("#111e2a"))
            painter.drawRoundedRect(rect, 3, 3)
            painter.setPen(QColor("#08101c") if active else QColor("#8195aa"))
            painter.setFont(QFont("Microsoft YaHei UI", 7,
                                  QFont.Weight.Bold if active else QFont.Weight.Normal))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)

        painter.setPen(QColor("#58d5c0") if (dx or dy) else QColor("#667c91"))
        painter.setFont(QFont("Segoe UI", 7))
        painter.drawText(QRectF(area.left(), chip_y + 16, area.width(), 12),
                         Qt.AlignmentFlag.AlignCenter, f"dx {dx:+d}  dy {dy:+d}")
        if self._details.wheel:
            painter.setPen(QColor("#f6c177"))
            painter.drawText(QRectF(area.left(), chip_y + 28, area.width(), 12),
                             Qt.AlignmentFlag.AlignCenter, f"滚轮 {self._details.wheel:+d}")
