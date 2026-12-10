"""Dark visual system for the desktop panel."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication


ACCENT = "#6b8cff"
ACCENT_SOFT = "#8ea7ff"
TEAL = "#58d5c0"
SUCCESS = "#4ade80"
WARNING = "#f6c177"
DANGER = "#ff6b7a"
TEXT = "#dce7f2"
MUTED = "#8195aa"
BG = "#080d13"
SIDEBAR = "#0b121a"
CARD = "#101a24"
BORDER = "#1d2b38"

APP_QSS = """
* {
    font-family: "Microsoft YaHei UI", "Segoe UI", "Noto Sans CJK SC";
    font-size: 13px;
    color: #dce7f2;
    outline: none;
}
QMainWindow, QWidget#Root { background: #080d13; }
QWidget#Page { background: transparent; }
QScrollArea#PerformanceScroll { background: transparent; border: none; }
QScrollArea#PerformanceScroll > QWidget > QWidget { background: transparent; }

QFrame#Sidebar {
    background: #0b121a;
    border-right: 1px solid #1a2835;
}
QLabel#BrandMark {
    background: #16323a;
    color: #3ad6b0;
    border: 1px solid #2aa88c;
    border-radius: 12px;
    font-size: 18px;
    font-weight: 800;
}
QLabel#BrandName { font-size: 18px; font-weight: 700; letter-spacing: 1px; }
QLabel#BrandSub { color: #70849a; font-size: 10px; letter-spacing: 2px; }
QLabel#SidebarSection { color: #5f7388; font-size: 10px; font-weight: 700; letter-spacing: 1px; }

QPushButton#Nav {
    text-align: left;
    padding: 10px 14px;
    border: 1px solid transparent;
    border-radius: 9px;
    background: transparent;
    color: #8ea2b7;
    font-size: 13px;
}
QPushButton#Nav:hover { background: #111d29; color: #dce7f2; }
QPushButton#Nav:checked {
    background: #162538;
    color: #f0f5fb;
    border: 1px solid #263d56;
}

QLabel#PageTitle { font-size: 25px; font-weight: 700; }
QLabel#PageSub { color: #7f93a8; font-size: 12px; }
QLabel#Muted { color: #8195aa; }
QLabel#Tiny { color: #6b8095; font-size: 11px; }
QLabel#SectionTitle { font-size: 15px; font-weight: 700; }
QLabel#CardTitle { color: #91a6bb; font-size: 12px; font-weight: 600; }
QLabel#CardIcon { color: #6b8cff; font-size: 18px; }
QLabel#CardValue { font-size: 24px; font-weight: 700; }
QLabel#CardDetail { color: #8195aa; font-size: 11px; }

QFrame#Card {
    background: #101a24;
    border: 1px solid #1d2b38;
    border-radius: 14px;
}
QFrame#Card:hover { border: 1px solid #2a4054; }
QFrame#SoftCard {
    background: #0d1721;
    border: 1px solid #1a2836;
    border-radius: 10px;
}
QFrame#Divider { background: #1d2b38; max-height: 1px; min-height: 1px; border: none; }

QLabel#Badge {
    border-radius: 9px;
    padding: 3px 9px;
    font-size: 10px;
    font-weight: 700;
}
QLabel#Badge[tone="info"] { background: #18283a; color: #9db5cc; }
QLabel#Badge[tone="success"] { background: #123326; color: #6ee7a8; }
QLabel#CardValue { font-size: 24px; font-weight: 700; }
QLabel#MetricValue { font-size: 30px; font-weight: 700; }
QLabel#MetricCaption { color: #7f93a8; font-size: 11px; }
QLabel#TinyNote { color: #667c91; font-size: 10px; }

QProgressBar#MetricBar {
    background: #0b141d;
    border: 1px solid #1a2836;
    border-radius: 4px;
    min-height: 8px;
    max-height: 8px;
}
QProgressBar#MetricBar::chunk { background: #6b8cff; border-radius: 3px; }
QProgressBar#MetricBar[tone="memory"]::chunk { background: #58d5c0; }
QProgressBar#MetricBar[tone="gpu"]::chunk { background: #f6c177; }
QProgressBar#MetricBar[tone="danger"]::chunk { background: #ff6b7a; }
QLabel#Badge[tone="warning"] { background: #332813; color: #f6c177; }
QLabel#Badge[tone="danger"] { background: #351820; color: #ff8b97; }
QLabel#Badge[tone="accent"] { background: #1b2a52; color: #a8bbff; }

QPushButton#Primary {
    background: #6b8cff;
    color: #08101c;
    border: none;
    border-radius: 9px;
    padding: 10px 20px;
    font-weight: 700;
}
QPushButton#Primary:hover { background: #86a1ff; }
QPushButton#Primary:pressed { background: #5b78e0; }
QPushButton#Primary:disabled { background: #2a3547; color: #65758a; }

QPushButton#Danger {
    background: #3a1b25;
    color: #ff9aa5;
    border: 1px solid #5b2836;
    border-radius: 9px;
    padding: 9px 18px;
    font-weight: 600;
}
QPushButton#Danger:hover { background: #4a222e; }
QPushButton#Danger:disabled { background: #1a2029; color: #596779; border-color: #26313e; }

QPushButton#Ghost {
    background: #111e2a;
    color: #a9bdd0;
    border: 1px solid #253747;
    border-radius: 8px;
    padding: 8px 14px;
}
QPushButton#Ghost:hover { background: #172838; border-color: #35516a; color: #e5eef7; }
QPushButton#Ghost:disabled { color: #596779; border-color: #202c38; background: #0e161f; }

QPushButton#IconButton {
    background: transparent;
    color: #8ea2b7;
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 5px 8px;
}
QPushButton#IconButton:hover { background: #172534; color: #e5eef7; }

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: #0b141d;
    border: 1px solid #223444;
    border-radius: 8px;
    padding: 7px 9px;
    selection-background-color: #2d4a78;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus,
QSpinBox:focus, QDoubleSpinBox:focus { border: 1px solid #5d7ee8; }
QLineEdit:disabled, QTextEdit:disabled, QComboBox:disabled,
QSpinBox:disabled, QDoubleSpinBox:disabled { color: #5d6d80; background: #0a1118; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow {
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid #7f93a8;
    margin-right: 8px;
}
QComboBox QAbstractItemView {
    background: #0e1822;
    border: 1px solid #26394b;
    selection-background-color: #1b2a52;
    selection-color: #e8f0ff;
    padding: 4px;
}
QSpinBox::up-button, QDoubleSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button { width: 18px; border: none; }

QTextEdit#Console, QPlainTextEdit#Console {
    background: #070b10;
    border: 1px solid #1a2836;
    border-radius: 10px;
    color: #b9c9d8;
    font-family: "Cascadia Mono", "Consolas", "Microsoft YaHei UI";
    font-size: 12px;
    padding: 10px;
}
QTextEdit#Thought {
    background: #0b141d;
    border: 1px solid #1c2b39;
    border-radius: 8px;
    color: #b9c9d8;
    font-size: 12px;
    padding: 8px;
}

QTableWidget {
    background: #0b141d;
    border: 1px solid #1a2836;
    border-radius: 9px;
    gridline-color: #15222e;
    selection-background-color: #1b2a52;
    selection-color: #e8f0ff;
}
QHeaderView::section {
    background: #0d1822;
    color: #7f93a8;
    border: none;
    border-bottom: 1px solid #1d2b38;
    padding: 7px 8px;
    font-size: 10px;
    font-weight: 700;
}
QTableWidget::item { padding: 5px 6px; }

QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #26394b;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover { background: #35516a; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px;
}
QScrollBar::handle:horizontal { background: #26394b; border-radius: 4px; min-width: 28px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

QCheckBox { color: #a9bdd0; spacing: 7px; }
QCheckBox::indicator {
    width: 16px; height: 16px;
    border: 1px solid #35516a;
    border-radius: 4px;
    background: #0b141d;
}
QCheckBox::indicator:checked { background: #6b8cff; border-color: #6b8cff; }

QSplitter::handle { background: #15222e; width: 1px; }
QStatusBar { background: #0b121a; color: #7f93a8; border-top: 1px solid #1a2835; }
QToolTip {
    background: #162538;
    color: #dce7f2;
    border: 1px solid #2a4054;
    padding: 5px 8px;
}
QMessageBox, QDialog { background: #0d1721; }
QMessageBox QLabel { color: #dce7f2; }
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    font = QFont("Microsoft YaHei UI", 9)
    app.setFont(font)
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor("#0b141d"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#0e1822"))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor("#111e2a"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#2d4a78"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#162538"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    app.setPalette(palette)
    app.setStyleSheet(APP_QSS)
