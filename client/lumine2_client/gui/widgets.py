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


class InputVisualizer(QWidget):
    """Keyboard and mouse drawing with the current model action highlighted."""

    _ROWS = (
        (("Esc", 1.2), ("1", 1.0), ("2", 1.0), ("3", 1.0), ("4", 1.0),
         ("Q", 1.0), ("W", 1.0), ("E", 1.0), ("R", 1.0)),
        (("Tab", 1.2), ("A", 1.0), ("S", 1.0), ("D", 1.0), ("F", 1.0),
         ("G", 1.0), ("H", 1.0), ("M", 1.0)),
        (("Shift", 1.5), ("Z", 1.0), ("X", 1.0), ("C", 1.0), ("V", 1.0),
         ("B", 1.0), ("N", 1.0), ("Space", 2.8)),
        (("Ctrl", 1.3), ("Alt", 1.1), ("↑", 1.0), ("←", 1.0), ("↓", 1.0), ("→", 1.0)),
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._details = ActionDetails()
        self.setMinimumHeight(140)
        self.setMaximumHeight(170)
        self.setMinimumWidth(360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_action(self, details: ActionDetails | None) -> None:
        self._details = details or ActionDetails()
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width()
        height = self.height()
        keyboard_width = max(280.0, width * 0.70)
        self._draw_keyboard(painter, QRectF(2, 18, keyboard_width - 8, height - 24))
        self._draw_mouse(painter, QRectF(keyboard_width + 8, 18, width - keyboard_width - 10,
                                         height - 24))
        painter.setPen(QColor("#667c91"))
        painter.setFont(QFont("Microsoft YaHei UI", 8))
        painter.drawText(QRectF(2, 0, keyboard_width, 16), Qt.AlignmentFlag.AlignLeft,
                         "键盘")
        painter.drawText(QRectF(keyboard_width + 8, 0, width - keyboard_width, 16),
                         Qt.AlignmentFlag.AlignLeft, "鼠标")

    def _draw_keyboard(self, painter: QPainter, area: QRectF) -> None:
        if area.width() <= 0 or area.height() <= 0:
            return
        rows = self._ROWS
        gap = 3.0
        max_units = max(sum(unit for _, unit in row) for row in rows)
        key_height = min(25.0, (area.height() - gap * (len(rows) - 1)) / len(rows))
        rows_height = key_height * len(rows) + gap * (len(rows) - 1)
        top = area.top() + max(0.0, (area.height() - rows_height) / 2)
        pressed = {key.upper() for key in self._details.keys}
        for row_index, row in enumerate(rows):
            units = sum(unit for _, unit in row)
            available = area.width() - gap * (len(row) - 1)
            unit_width = available / max_units if max_units else 0
            row_width = unit_width * units + gap * (len(row) - 1)
            x = area.left() + max(0.0, (area.width() - row_width) / 2)
            y = top + row_index * (key_height + gap)
            for label, unit in row:
                key_width = unit_width * unit
                rect = QRectF(x, y, key_width, key_height)
                active = label.upper() in pressed
                painter.setPen(QPen(QColor("#6b8cff") if active else QColor("#26394b"), 1.2))
                painter.setBrush(QColor("#6b8cff") if active else QColor("#111e2a"))
                painter.drawRoundedRect(rect, 4, 4)
                painter.setPen(QColor("#08101c") if active else QColor("#9db5cc"))
                font_size = 8 if len(label) <= 2 else 7
                painter.setFont(QFont("Segoe UI", font_size,
                                      QFont.Weight.Bold if active else QFont.Weight.Normal))
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
                x += key_width + gap

    def _draw_mouse(self, painter: QPainter, area: QRectF) -> None:
        body_width = min(66.0, area.width() - 4)
        body_height = min(104.0, area.height() - 10)
        if body_width <= 0 or body_height <= 0:
            return
        x = area.left() + (area.width() - body_width) / 2
        y = area.top() + 2
        body = QRectF(x, y, body_width, body_height)
        painter.setPen(QPen(QColor("#2a4054"), 1.4))
        painter.setBrush(QColor("#0f1a24"))
        painter.drawRoundedRect(body, body_width / 2, body_width / 2)

        buttons = self._details.buttons
        top_height = body_height * 0.46
        left = QRectF(x + 2, y + 2, body_width / 2 - 3, top_height)
        right = QRectF(x + body_width / 2 + 1, y + 2, body_width / 2 - 3, top_height)
        painter.setPen(QPen(QColor("#26394b"), 1))
        painter.setBrush(QColor("#6b8cff") if "LMB" in buttons else QColor("#172534"))
        painter.drawRoundedRect(left, 7, 7)
        painter.setBrush(QColor("#6b8cff") if "RMB" in buttons else QColor("#172534"))
        painter.drawRoundedRect(right, 7, 7)
        wheel = QRectF(x + body_width / 2 - 3.5, y + body_height * 0.22, 7, 18)
        painter.setBrush(QColor("#f6c177") if "MB" in buttons else QColor("#0b141d"))
        painter.drawRoundedRect(wheel, 3, 3)
        painter.setPen(QColor("#08101c") if "LMB" in buttons else QColor("#8195aa"))
        painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        painter.drawText(left, Qt.AlignmentFlag.AlignCenter, "L")
        painter.setPen(QColor("#08101c") if "RMB" in buttons else QColor("#8195aa"))
        painter.drawText(right, Qt.AlignmentFlag.AlignCenter, "R")

        dx, dy, wheel_value = self._details.dx, self._details.dy, self._details.wheel
        if dx or dy:
            center = QPointF(area.right() - 8, area.top() + 18)
            length = 14.0
            end = QPointF(center.x() + max(-length, min(length, dx / 8)),
                          center.y() + max(-length, min(length, dy / 8)))
            painter.setPen(QPen(QColor("#58d5c0"), 2))
            painter.drawLine(center, end)
            painter.drawEllipse(end, 2.2, 2.2)
            painter.setPen(QColor("#58d5c0"))
            painter.setFont(QFont("Segoe UI", 7))
            painter.drawText(QRectF(area.left(), area.bottom() - 16, area.width(), 14),
                             Qt.AlignmentFlag.AlignCenter, f"{dx:+d},{dy:+d}")
        if wheel_value:
            painter.setPen(QColor("#f6c177"))
            painter.setFont(QFont("Segoe UI", 7))
            painter.drawText(QRectF(area.left(), area.bottom() - 28, area.width(), 12),
                             Qt.AlignmentFlag.AlignCenter, f"滚轮 {wheel_value:+d}")
