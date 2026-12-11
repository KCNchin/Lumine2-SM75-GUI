"""Pages shown inside the Lumine2 desktop shell."""
from __future__ import annotations

import html
import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Iterable

from PySide6.QtCore import Qt, QSignalBlocker, Signal
from PySide6.QtGui import QDesktopServices, QTextCursor
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame,
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QMessageBox, QSizePolicy, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTextEdit,
    QProgressBar, QVBoxLayout, QWidget, QHeaderView, QAbstractItemView,
)

from lumine2_client.gui.controller import (
    GameInfo, LogEvent, StepEvent, WindowInfo, build_launch, game_info,
    parse_action_details,
)
from lumine2_client.gui.settings import FRAME_SIZES, GuiSettings
from lumine2_client.gui import environment
from lumine2_client.gui import server_env
from lumine2_client.gui.environment import WslSpec
from lumine2_client.memory import MemorySettings, MemoryStore
from lumine2_client.paths import CLIENT_ROOT, CONFIG_PATH
from lumine2_client.gui.system_metrics import (
    GpuMetrics, ProcessMetric, SystemSnapshot, format_bytes, format_percent,
    format_temp, format_uptime,
)
from lumine2_client.gui.widgets import (
    Badge, CoreBars, Divider, InfoRow, InputVisualizer, SectionCard, Sparkline,
    StatusCard, field_label, muted, tiny,
)


def _combo(games: Iterable[GameInfo]) -> QComboBox:
    combo = QComboBox()
    for game in games:
        combo.addItem(game.title, game.name)
    return combo


class DashboardPage(QWidget):
    start_requested = Signal()
    open_control_requested = Signal()

    def __init__(self, games: list[GameInfo], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Page")
        self.games = games
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        cards = QHBoxLayout()
        cards.setSpacing(14)
        self.server_card = StatusCard("模型服务", "◉")
        self.client_card = StatusCard("Client", "▣")
        self.game_card = StatusCard("游戏窗口", "◈")
        cards.addWidget(self.server_card, 1)
        cards.addWidget(self.client_card, 1)
        cards.addWidget(self.game_card, 1)
        layout.addLayout(cards)

        self.server_arch = self.server_card.add_info("架构")
        self.server_tp = self.server_card.add_info("并行")
        self.server_kv = self.server_card.add_info("KV Cache")
        self.server_gpu = self.server_card.add_info("GPU")
        self.client_pid = self.client_card.add_info("PID")
        self.client_mode = self.client_card.add_info("权限")
        self.client_exec = self.client_card.add_info("日志")
        self.game_process = self.game_card.add_info("进程")
        self.game_title = self.game_card.add_info("标题")
        self.game_integrity = self.game_card.add_info("完整性")

        lower = QHBoxLayout()
        lower.setSpacing(14)
        quick = SectionCard("快速开始", "选择游戏并输入任务")
        self.game_combo = _combo(games)
        self.instruction = QTextEdit()
        self.instruction.setPlaceholderText("例如：向前走，探索周围环境")
        self.instruction.setFixedHeight(82)
        self.delay = QDoubleSpinBox()
        self.delay.setRange(0, 30)
        self.delay.setDecimals(1)
        self.delay.setSuffix(" 秒")
        self.start_btn = QPushButton("启动 Client")
        self.start_btn.setObjectName("Primary")
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.control_btn = QPushButton("详细配置")
        self.control_btn.setObjectName("Ghost")
        self.control_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        quick.add_widget(field_label("游戏"))
        quick.add_widget(self.game_combo)
        quick.add_widget(field_label("任务指令"))
        quick.add_widget(self.instruction)
        delay_row = QHBoxLayout()
        delay_row.addWidget(field_label("启动延迟"))
        delay_row.addWidget(self.delay)
        delay_row.addStretch(1)
        buttons = QHBoxLayout()
        buttons.addWidget(self.start_btn)
        buttons.addWidget(self.control_btn)
        buttons.addStretch(1)
        quick.add_layout(delay_row)
        quick.add_layout(buttons)
        lower.addWidget(quick, 3)

        recent = SectionCard("最近动作", "模型输出的实时摘要")
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["步骤", "状态", "动作"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumHeight(150)
        recent.add_widget(self.table)
        recent.add_widget(field_label("最近思考"))
        self.thought = QTextEdit()
        self.thought.setObjectName("Thought")
        self.thought.setReadOnly(True)
        self.thought.setFixedHeight(64)
        self.thought.setPlaceholderText("模型触发 reasoning 时显示在这里")
        recent.add_widget(self.thought)
        lower.addWidget(recent, 2)
        layout.addLayout(lower, 1)

        self.start_btn.clicked.connect(self.start_requested)
        self.control_btn.clicked.connect(self.open_control_requested)
        self.game_combo.currentIndexChanged.connect(self._game_changed)

    def _game_changed(self) -> None:
        info = game_info(self.games, self.game_combo.currentData() or "")
        if info and not self.instruction.toPlainText().strip():
            self.instruction.setPlainText(info.instruction)

    def sync_from_settings(self, settings: GuiSettings) -> None:
        blockers = [QSignalBlocker(self.game_combo), QSignalBlocker(self.instruction),
                    QSignalBlocker(self.delay)]
        index = self.game_combo.findData(settings.game)
        if index >= 0:
            self.game_combo.setCurrentIndex(index)
        self.instruction.setPlainText(settings.instruction)
        self.delay.setValue(settings.start_delay)
        del blockers

    def values(self) -> tuple[str, str, float]:
        return (self.game_combo.currentData() or "", self.instruction.toPlainText().strip(),
                float(self.delay.value()))

    def update_health(self, data: dict, latency: float) -> None:
        self.server_card.set_state(
            "在线", f"{latency:.0f} ms · {data.get('gpu', 'GPU 未知')}", "success", "在线")
        self.server_arch.set_value(str(data.get("arch_name") or "—"))
        self.server_tp.set_value(f"TP {data.get('tp_size', '—')}")
        self.server_kv.set_value(str(data.get("kv_backend") or "—"))
        self.server_gpu.set_value(str(data.get("gpu") or "—"))

    def set_health_error(self, message: str) -> None:
        self.server_card.set_state("离线", message[:100], "danger", "离线")
        for row in (self.server_arch, self.server_tp, self.server_kv, self.server_gpu):
            row.set_value("—")

    def update_client(self, running: bool, pid: int, state: str, execution: str = "") -> None:
        if running:
            self.client_card.set_state("运行中", f"PID {pid} · {state}", "success", "运行中")
            self.client_pid.set_value(str(pid))
        else:
            self.client_card.set_state("未运行", "等待启动", "info", "空闲")
            self.client_pid.set_value("—")
        self.client_mode.set_value("同 GUI 权限" if running else "—")
        self.client_exec.set_value(Path(execution).name if execution else "—")

    def update_game(self, window: WindowInfo | None, integrity: str = "") -> None:
        if window is None:
            self.game_card.set_state("未检测", "打开游戏后自动识别", "warning", "未检测")
            self.game_process.set_value("—")
            self.game_title.set_value("—")
            self.game_integrity.set_value("—")
            return
        self.game_card.set_state(window.process or "已检测", window.title[:54], "accent", "已检测")
        self.game_process.set_value(window.process or "—")
        self.game_title.set_value(window.title or "—")
        self.game_integrity.set_value(integrity or "—")

    def append_step(self, event: StepEvent) -> None:
        self.table.insertRow(0)
        step_item = QTableWidgetItem(str(event.step))
        step_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        status_item = QTableWidgetItem(event.status)
        status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        action_item = QTableWidgetItem(event.summary)
        action_item.setToolTip(event.action)
        self.table.setItem(0, 0, step_item)
        self.table.setItem(0, 1, status_item)
        self.table.setItem(0, 2, action_item)
        if self.table.rowCount() > 60:
            self.table.removeRow(self.table.rowCount() - 1)
        if event.thought:
            self.thought.setPlainText(event.thought)


class GamePage(QWidget):
    start_requested = Signal()
    stop_requested = Signal()
    elevate_requested = Signal()
    open_folder_requested = Signal()

    def __init__(self, games: list[GameInfo], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Page")
        self.games = games
        self._windows = []
        self._selected_window = None
        self._selected_window = None
        self._syncing = False
        self._window_title = ""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        form_card = SectionCard("启动配置", "参数会传给 run.py")
        form = QGridLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        form.setColumnStretch(1, 1)
        self.game_combo = _combo(games)
        self.window_combo = QComboBox()
        self.window_combo.addItem("（自动匹配进程名）", None)
        refresh_windows = QPushButton("刷新")
        refresh_windows.setObjectName("Ghost")
        refresh_windows.setToolTip("枚举当前所有可见窗口，可选中选单之外的任意游戏")
        refresh_windows.clicked.connect(self.refresh_windows)
        window_row = QHBoxLayout()
        window_row.setContentsMargins(0, 0, 0, 0)
        window_row.setSpacing(8)
        window_row.addWidget(self.window_combo, 1)
        window_row.addWidget(refresh_windows)
        window_widget = QWidget()
        window_widget.setLayout(window_row)
        self.process_edit = QLineEdit()
        self.process_edit.setPlaceholderText("例如 GenshinImpact.exe / YuanShen.exe")
        self.focus_check = QCheckBox("锁定焦点到游戏")
        self.input_check = QCheckBox("拦截键鼠（Ctrl+F12 解除）")
        self.instruction = QTextEdit()
        self.instruction.setPlaceholderText("任务指令，例如：向前走，探索周围环境")
        self.instruction.setMinimumHeight(72)
        self.delay = QDoubleSpinBox()
        self.delay.setRange(0, 120)
        self.delay.setDecimals(1)
        self.delay.setSuffix(" 秒")
        self.frame_combo = QComboBox()
        self.frame_combo.addItems(FRAME_SIZES)
        self.monitor = QSpinBox()
        self.monitor.setRange(1, 16)
        self.max_steps = QSpinBox()
        self.max_steps.setRange(0, 2**31 - 1)
        self.max_steps.setSpecialValueText("无限")
        self.capture = QComboBox()
        self.capture.addItem("WGC（默认）", "wgc")
        self.capture.addItem("DXGI（SYSTEM / 管理员推荐）", "dxgi")
        self.execution_dir = QLineEdit()
        self.execution_dir.setPlaceholderText("execution_data")
        browse_exec = QPushButton("浏览")
        browse_exec.setObjectName("Ghost")
        browse_exec.clicked.connect(self._browse_execution)
        exec_row = QHBoxLayout()
        exec_row.setContentsMargins(0, 0, 0, 0)
        exec_row.addWidget(self.execution_dir, 1)
        exec_row.addWidget(browse_exec)
        exec_widget = QWidget()
        exec_widget.setLayout(exec_row)

        form.setColumnStretch(1, 1)
        form.setColumnStretch(3, 1)
        form.addWidget(field_label("游戏"), 0, 0)
        form.addWidget(self.game_combo, 0, 1)
        form.addWidget(field_label("进程名"), 0, 2)
        form.addWidget(self.process_edit, 0, 3)
        form.addWidget(field_label("窗口"), 1, 0)
        form.addWidget(window_widget, 1, 1, 1, 3)
        form.addWidget(field_label("启动延迟"), 2, 0)
        form.addWidget(self.delay, 2, 1)
        form.addWidget(field_label("显示器"), 2, 2)
        form.addWidget(self.monitor, 2, 3)
        form.addWidget(field_label("模型帧尺寸"), 3, 0)
        form.addWidget(self.frame_combo, 3, 1)
        form.addWidget(field_label("最大步数"), 3, 2)
        form.addWidget(self.max_steps, 3, 3)
        form.addWidget(field_label("捕获后端"), 4, 0)
        form.addWidget(self.capture, 4, 1)
        form.addWidget(field_label("日志目录"), 4, 2)
        form.addWidget(exec_widget, 4, 3)
        form.addWidget(field_label("任务指令"), 5, 0, Qt.AlignmentFlag.AlignTop)
        form.addWidget(self.instruction, 5, 1, 1, 3)
        lock_row = QHBoxLayout()
        lock_row.setContentsMargins(0, 0, 0, 0)
        lock_row.setSpacing(14)
        lock_row.addWidget(self.focus_check)
        lock_row.addWidget(self.input_check)
        lock_row.addStretch(1)
        form.addLayout(lock_row, 6, 0, 1, 4)
        form_card.add_layout(form)

        actions = QHBoxLayout()
        self.start_btn = QPushButton("启动 Client")
        self.start_btn.setObjectName("Primary")
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setObjectName("Danger")
        self.open_btn = QPushButton("打开日志目录")
        self.open_btn.setObjectName("Ghost")
        for button in (self.start_btn, self.stop_btn, self.open_btn):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        actions.addWidget(self.start_btn)
        actions.addWidget(self.stop_btn)
        actions.addWidget(self.open_btn)
        actions.addStretch(1)
        form_card.add_layout(actions)
        self.status_label = muted("Client 未运行")
        form_card.add_widget(self.status_label)

        self.admin_note = QLabel("")
        self.admin_note.setWordWrap(True)
        self.admin_note.setStyleSheet(
            "background:#2a2113;color:#f6c177;border:1px solid #4a3a1c;"
            "border-radius:8px;padding:9px 11px;font-size:11px;")
        self.admin_note.hide()
        form_card.add_widget(self.admin_note)
        layout.addWidget(form_card, 3)

        side = QVBoxLayout()
        side.setSpacing(14)
        command_card = SectionCard("将执行的命令", "可复制到终端复验")
        self.preview = QPlainTextEdit()
        self.preview.setObjectName("Console")
        self.preview.setReadOnly(True)
        self.preview.setMinimumHeight(170)
        command_card.add_widget(self.preview)
        copy_btn = QPushButton("复制命令")
        copy_btn.setObjectName("Ghost")
        copy_btn.clicked.connect(self._copy_command)
        command_card.add_widget(copy_btn)
        side.addWidget(command_card, 1)

        info_card = SectionCard("当前状态", "其余信息在「环境」「设置」页")
        self.info_admin = info_card.add_widget(InfoRow("GUI 权限", "—"))
        self.info_game = info_card.add_widget(InfoRow("游戏窗口", "—"))
        side.addWidget(info_card)
        layout.addLayout(side, 2)

        self.start_btn.clicked.connect(self.start_requested)
        self.stop_btn.clicked.connect(self.stop_requested)
        self.open_btn.clicked.connect(self.open_folder_requested)
        self.game_combo.currentIndexChanged.connect(self._game_changed)
        self.window_combo.currentIndexChanged.connect(self._window_changed)
        for widget in (self.process_edit, self.execution_dir):
            widget.textChanged.connect(self._update_preview)
        self.instruction.textChanged.connect(self._update_preview)
        for widget in (self.delay, self.monitor, self.max_steps):
            widget.valueChanged.connect(self._update_preview)
        for widget in (self.frame_combo, self.capture):
            widget.currentIndexChanged.connect(self._update_preview)
        self.set_running(False)

    def _browse_execution(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "选择日志目录",
                                                     self.execution_dir.text() or ".")
        if directory:
            self.execution_dir.setText(directory)

    def _game_changed(self) -> None:
        if self._syncing:
            return
        info = game_info(self.games, self.game_combo.currentData() or "")
        if info is None:
            return
        if info.process_name:
            self.process_edit.setText(info.process_name)
        if info.instruction:
            self.instruction.setPlainText(info.instruction)
        self._update_preview()

    def refresh_windows(self) -> None:
        """Enumerate every visible window so any game can be picked."""
        from lumine2_client.gui import game_window

        try:
            windows = game_window.list_windows()
        except Exception as exc:  # noqa: BLE001 - enumeration is best effort
            self._windows = []
            self.window_combo.clear()
            self.window_combo.addItem(f"（无法枚举窗口：{exc}）", None)
            return
        self._windows = windows
        self._syncing = True
        try:
            self.window_combo.clear()
            self.window_combo.addItem("（自动匹配进程名）", None)
            for index, target in enumerate(windows):
                self.window_combo.addItem(target.label(), index)
            chosen = game_window.choose(windows, self.process_edit.text(), self._window_title)
            if chosen is not None:
                self.window_combo.setCurrentIndex(windows.index(chosen) + 1)
                self._selected_window = chosen
        finally:
            self._syncing = False

    def _window_changed(self) -> None:
        if self._syncing:
            return
        index = self.window_combo.currentData()
        if not isinstance(index, int) or not 0 <= index < len(self._windows):
            self._selected_window = None
            return
        target = self._windows[index]
        self._selected_window = target
        self._window_title = target.title
        self.process_edit.setText(target.process)
        self._update_preview()

    def _current_settings(self, settings: GuiSettings) -> GuiSettings:
        return settings.copy(
            game=self.game_combo.currentData() or settings.game,
            process_name=self.process_edit.text().strip(),
            window_title=self._window_title,
            instruction=self.instruction.toPlainText().strip(),
            start_delay=float(self.delay.value()),
            frame_size=self.frame_combo.currentText(),
            monitor_index=int(self.monitor.value()),
            max_steps=int(self.max_steps.value()),
            capture_backend=self.capture.currentData() or "wgc",
            execution_dir=self.execution_dir.text().strip() or "execution_data",
            focus_lock=self.focus_check.isChecked(),
            input_lock=self.input_check.isChecked(),
        )

    def _update_preview(self) -> None:
        try:
            settings = self._current_settings(GuiSettings())
            launch = build_launch(settings)
            self.preview.setPlainText(launch.command_line)
        except Exception as exc:
            self.preview.setPlainText(f"# 参数未就绪\n# {exc}")

    def _copy_command(self) -> None:
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.preview.toPlainText())

    def sync_from_settings(self, settings: GuiSettings) -> None:
        self._syncing = True
        try:
            index = self.game_combo.findData(settings.game)
            if index >= 0:
                self.game_combo.setCurrentIndex(index)
            self.process_edit.setText(settings.process_name)
            self.instruction.setPlainText(settings.instruction)
            self.delay.setValue(settings.start_delay)
            frame_index = self.frame_combo.findText(settings.frame_size)
            self.frame_combo.setCurrentIndex(frame_index if frame_index >= 0 else 0)
            self.monitor.setValue(settings.monitor_index)
            self.max_steps.setValue(settings.max_steps)
            capture_index = self.capture.findData(settings.capture_backend)
            self.capture.setCurrentIndex(capture_index if capture_index >= 0 else 0)
            self.execution_dir.setText(settings.execution_dir)
            self.focus_check.setChecked(bool(settings.focus_lock))
            self.input_check.setChecked(bool(settings.input_lock))
            self._window_title = settings.window_title
        finally:
            self._syncing = False
        self._update_preview()

    def apply_to(self, settings: GuiSettings) -> GuiSettings:
        return self._current_settings(settings)

    def set_running(self, running: bool, state: str = "stopped") -> None:
        self.start_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running or state == "stopping")
        if state == "stopping":
            self.status_label.setText("正在停止 Client…")
        elif running:
            self.status_label.setText("Client 运行中 · 模型输出会显示在日志页")
        else:
            self.status_label.setText("Client 未运行")

    def set_window(self, window: WindowInfo | None) -> None:
        self.info_game.set_value(
            f"{window.process} · {window.title[:40]}" if window else "未检测")

    def set_paused(self, paused: bool) -> None:
        if paused:
            self.status_label.setText("已暂停 · Ctrl+F12 继续 · 输入锁已解除")
        elif not self.start_btn.isEnabled():
            self.status_label.setText("Client 运行中 · 模型输出会显示在日志页")

    def set_admin(self, admin: bool) -> None:
        self.info_admin.set_value("管理员" if admin else "普通权限")
        if admin:
            self.admin_note.hide()
        else:
            self.admin_note.setText(
                "提示：若游戏以管理员（High）运行，普通权限 Client 的键鼠会被 Windows UIPI 丢弃。"
                "请用 client\\run_gui.ps1 -Admin 启动 GUI，并选择 DXGI 捕获。")
            self.admin_note.show()



class _MetricCard(QFrame):
    """Task-Manager-style metric card with a history graph."""

    def __init__(self, title: str, color: str = "#6b8cff", tone: str = "cpu",
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumHeight(205)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(8)
        label = QLabel(title)
        label.setObjectName("SectionTitle")
        top.addWidget(label)
        top.addStretch(1)
        self.badge = Badge("等待", "info")
        top.addWidget(self.badge)
        layout.addLayout(top)

        value_row = QHBoxLayout()
        value_row.setSpacing(8)
        self.value = QLabel("—")
        self.value.setObjectName("MetricValue")
        value_row.addWidget(self.value)
        value_row.addStretch(1)
        self.temp = Badge("温度 N/A", "info")
        value_row.addWidget(self.temp)
        layout.addLayout(value_row)
        self.caption = QLabel("")
        self.caption.setObjectName("MetricCaption")
        self.caption.setWordWrap(True)
        layout.addWidget(self.caption)
        self.spark = Sparkline(color)
        layout.addWidget(self.spark)
        self.bar = QProgressBar()
        self.bar.setObjectName("MetricBar")
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setProperty("tone", tone)
        self.bar.setFixedHeight(8)
        layout.addWidget(self.bar)
        self.info = QVBoxLayout()
        self.info.setSpacing(1)
        layout.addLayout(self.info)
        layout.addStretch(1)

    def add_info(self, label: str, value: str = "—") -> InfoRow:
        row = InfoRow(label, value)
        self.info.addWidget(row)
        return row

    def add_widget(self, widget: QWidget) -> QWidget:
        self.info.addWidget(widget)
        return widget

    def set_metric(self, value: str, caption: str = "", percent: float | None = None) -> None:
        self.value.setText(value)
        self.caption.setText(caption)
        if percent is not None:
            self.bar.setValue(int(max(0.0, min(100.0, percent))))

    def set_temperature(self, value: float | None, label: str = "温度") -> None:
        if value is None:
            self.temp.set_status(f"{label} N/A", "info")
            self.temp.setToolTip("当前系统没有暴露该温度传感器")
            return
        tone = "success" if value < 70 else "warning" if value < 85 else "danger"
        self.temp.set_status(f"{label} {value:.0f}°C", tone)


class PerformancePage(QWidget):
    """Live Task-Manager-like CPU / memory / GPU dashboard."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Page")
        self._cpu_history: list[float] = []
        self._memory_history: list[float] = []
        self._gpu_history: dict[int, list[float]] = {}
        self._gpu_cards: dict[int, _MetricCard] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(11)

        top = QHBoxLayout()
        top.setSpacing(12)
        self.cpu_card = _MetricCard("CPU 处理器", "#6b8cff", "cpu")
        self.memory_card = _MetricCard("内存", "#58d5c0", "memory")
        top.addWidget(self.cpu_card, 1)
        top.addWidget(self.memory_card, 1)
        layout.addLayout(top)

        self.cpu_freq = self.cpu_card.add_info("当前频率")
        self.cpu_cores = self.cpu_card.add_info("核心 / 线程")
        self.cpu_card.add_widget(tiny("逻辑核心负载"))
        self.core_bars = CoreBars()
        self.cpu_card.add_widget(self.core_bars)
        self.swap = self.memory_card.add_info("交换空间")
        self.memory_available = self.memory_card.add_info("可用")

        gpu_header = QHBoxLayout()
        gpu_label = QLabel("GPU 显卡")
        gpu_label.setObjectName("SectionTitle")
        gpu_header.addWidget(gpu_label)
        self.gpu_badge = Badge("nvidia-smi", "info")
        gpu_header.addWidget(self.gpu_badge)
        gpu_header.addStretch(1)
        self.updated = QLabel("等待采样")
        self.updated.setObjectName("Tiny")
        gpu_header.addWidget(self.updated)
        layout.addLayout(gpu_header)
        self.gpu_row = QHBoxLayout()
        self.gpu_row.setSpacing(12)
        self.gpu_empty = SectionCard("未检测到 NVIDIA GPU", "需要可用的 nvidia-smi")
        self.gpu_empty.setMinimumHeight(150)
        self.gpu_row.addWidget(self.gpu_empty, 1)
        layout.addLayout(self.gpu_row)

        model_row = QHBoxLayout()
        model_row.setSpacing(12)
        recent_card = SectionCard("最近动作", "最近 8 步（步骤 / 状态 / 动作）")
        self.recent_table = QTableWidget(0, 3)
        self.recent_table.setHorizontalHeaderLabels(["步骤", "状态", "动作"])
        self.recent_table.verticalHeader().setVisible(False)
        self.recent_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.recent_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.recent_table.setFixedHeight(150)
        recent_header = self.recent_table.horizontalHeader()
        recent_header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        recent_header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        recent_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        recent_card.body.addWidget(self.recent_table)
        layout.addWidget(recent_card)

        thought_card = SectionCard("模型思考", "最近一步 reasoning")
        self.thought_badge = Badge("等待", "info")
        thought_card.header.addWidget(self.thought_badge)
        self.thought = QTextEdit()
        self.thought.setObjectName("Thought")
        self.thought.setReadOnly(True)
        self.thought.setPlaceholderText("模型触发 reasoning 时，思考内容会显示在这里。")
        self.thought.setMinimumHeight(108)
        thought_card.add_widget(self.thought)
        model_row.addWidget(thought_card, 2)

        action_card = SectionCard("键鼠操作", "最近一步 6×33ms")
        self.action_badge = Badge("空闲", "info")
        action_card.header.addWidget(self.action_badge)
        self.action_visual = InputVisualizer()
        action_card.add_widget(self.action_visual)
        self.action_label = QLabel("等待 Client 输出动作")
        self.action_label.setObjectName("Muted")
        self.action_label.setWordWrap(True)
        action_card.add_widget(self.action_label)
        model_row.addWidget(action_card, 3)
        layout.addLayout(model_row)
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        process_card = SectionCard("占用最高的进程", "按 CPU 排序")
        self.process_table = QTableWidget(0, 4)
        self.process_table.setHorizontalHeaderLabels(["PID", "进程", "CPU", "内存"])
        self.process_table.verticalHeader().setVisible(False)
        self.process_table.setShowGrid(False)
        self.process_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.process_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.process_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.process_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.process_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.process_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.process_table.setMinimumHeight(150)
        process_card.add_widget(self.process_table)
        bottom.addWidget(process_card, 3)

        system_card = SectionCard("系统", "宿主机概览")
        self.disk = system_card.add_widget(InfoRow("磁盘 C:", "—"))
        self.process_count = system_card.add_widget(InfoRow("进程", "—"))
        self.uptime = system_card.add_widget(InfoRow("运行时间", "—"))
        self.sampled = system_card.add_widget(InfoRow("采样时间", "—"))
        note = QLabel("CPU 温度由 psutil / WMI 提供；Windows 无标准传感器时显示 N/A。"
                      "GPU 指标来自 nvidia-smi。")
        note.setObjectName("TinyNote")
        note.setWordWrap(True)
        system_card.add_widget(note)
        bottom.addWidget(system_card, 2)
        layout.addLayout(bottom, 1)

    def apply_snapshot(self, snapshot: SystemSnapshot) -> None:
        self._cpu_history.append(float(snapshot.cpu_percent))
        self._cpu_history = self._cpu_history[-60:]
        self.cpu_card.spark.set_values(self._cpu_history)
        freq = f"{snapshot.cpu_freq_mhz:.0f} MHz" if snapshot.cpu_freq_mhz else "N/A"
        self.cpu_card.set_metric(f"{snapshot.cpu_percent:.0f}%",
                                 f"{snapshot.cpu_cores} 核 / {snapshot.cpu_threads} 线程",
                                 snapshot.cpu_percent)
        self.cpu_card.set_temperature(snapshot.cpu_temp_c, "CPU")
        self.cpu_freq.set_value(freq)
        self.cpu_cores.set_value(f"{snapshot.cpu_cores} / {snapshot.cpu_threads}")
        self.core_bars.set_values(snapshot.cpu_per_core)
        self.cpu_card.badge.set_status("实时", "success")

        self._memory_history.append(float(snapshot.ram_percent))
        self._memory_history = self._memory_history[-60:]
        self.memory_card.spark.set_values(self._memory_history)
        self.memory_card.set_metric(
            format_bytes(snapshot.ram_used),
            f"{snapshot.ram_percent:.1f}% · 共 {format_bytes(snapshot.ram_total)}",
            snapshot.ram_percent)
        self.memory_card.set_temperature(None, "温度")
        self.swap.set_value(f"{format_bytes(snapshot.swap_used)} / {format_bytes(snapshot.swap_total)}")
        self.memory_available.set_value(format_bytes(snapshot.ram_available))
        self.memory_card.badge.set_status("实时", "success")

        active = {gpu.index for gpu in snapshot.gpus}
        for index, card in self._gpu_cards.items():
            card.setVisible(index in active)
        self.gpu_empty.setVisible(not snapshot.gpus)
        for gpu in snapshot.gpus:
            card = self._gpu_cards.get(gpu.index)
            if card is None:
                card = _MetricCard(f"GPU {gpu.index}", "#f6c177", "gpu")
                card.vram = card.add_info("显存")
                card.power = card.add_info("功耗")
                card.clock = card.add_info("核心频率")
                self.gpu_row.addWidget(card, 1)
                self._gpu_cards[gpu.index] = card
            history = self._gpu_history.setdefault(gpu.index, [])
            history.append(float(gpu.utilization or 0.0))
            del history[:-60]
            card.spark.set_values(history)
            card.set_metric(format_percent(gpu.utilization), gpu.name,
                            gpu.utilization or 0.0)
            card.set_temperature(gpu.temperature_c, "温度")
            card.vram.set_value(
                f"{format_bytes((gpu.memory_used_mb or 0) * 1024 * 1024)} / "
                f"{format_bytes((gpu.memory_total_mb or 0) * 1024 * 1024)}")
            card.power.set_value(f"{gpu.power_w:.0f} W" if gpu.power_w is not None else "N/A")
            card.clock.set_value(f"{gpu.clock_mhz:.0f} MHz" if gpu.clock_mhz is not None else "N/A")
            card.badge.set_status("实时", "success")
        if snapshot.gpus:
            self.gpu_badge.set_status(f"{len(snapshot.gpus)} 张 · nvidia-smi", "success")
        else:
            self.gpu_badge.set_status("未检测", "warning")

        self.process_table.setRowCount(len(snapshot.top_processes))
        for row, process in enumerate(snapshot.top_processes):
            values = (str(process.pid), process.name, f"{process.cpu_percent:.0f}%",
                      f"{process.memory_mb:.0f} MB")
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column >= 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.process_table.setItem(row, column, item)

        self.disk.set_value(f"{snapshot.disk_percent:.0f}% · "
                            f"{format_bytes(snapshot.disk_used)} / {format_bytes(snapshot.disk_total)}")
        self.process_count.set_value(f"{snapshot.process_count} 个")
        self.uptime.set_value(format_uptime(snapshot.uptime_seconds))
        self.sampled.set_value(time.strftime("%H:%M:%S", time.localtime(snapshot.timestamp)))
        self.updated.setText(f"最后更新 {time.strftime('%H:%M:%S', time.localtime(snapshot.timestamp))}")
    def append_recent_action(self, step: StepEvent) -> None:
        self.recent_table.insertRow(0)
        number = QTableWidgetItem(str(step.step))
        number.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        status = QTableWidgetItem(step.status)
        status.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        action = QTableWidgetItem(step.summary)
        action.setToolTip(step.action)
        self.recent_table.setItem(0, 0, number)
        self.recent_table.setItem(0, 1, status)
        self.recent_table.setItem(0, 2, action)
        while self.recent_table.rowCount() > 8:
            self.recent_table.removeRow(self.recent_table.rowCount() - 1)

    def apply_step(self, step: StepEvent) -> None:
        self.thought_badge.set_status(f"Step {step.step}", "accent")
        self.thought.setPlainText(step.thought or "（本步没有 reasoning 文本）")
        details = parse_action_details(step.action)
        self.action_visual.set_action(details)
        self.action_label.setText(f"Step {step.step} · {step.status} · {step.summary}")
        tone = ("success" if step.status == "executed"
                else "warning" if step.status == "cancelled" else "danger")
        self.action_badge.set_status(step.status, tone)
        self.append_recent_action(step)

    def reset_model(self) -> None:
        self.thought.clear()
        self.thought_badge.set_status("等待", "info")
        self.action_visual.set_action(None)
        self.action_label.setText("等待 Client 输出动作")
        self.action_badge.set_status("空闲", "info")


class LogsPage(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Page")
        self._execution_path: Path | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        toolbar = QHBoxLayout()
        self.filter_combo = QComboBox()
        self.filter_combo.addItem("全部输出", "all")
        self.filter_combo.addItem("仅步骤", "steps")
        self.filter_combo.addItem("仅错误", "errors")
        self.auto_scroll = QCheckBox("自动滚动")
        self.auto_scroll.setChecked(True)
        self.clear_btn = QPushButton("清空")
        self.clear_btn.setObjectName("Ghost")
        self.open_btn = QPushButton("打开日志目录")
        self.open_btn.setObjectName("Ghost")
        toolbar.addWidget(self.filter_combo)
        toolbar.addWidget(self.auto_scroll)
        toolbar.addStretch(1)
        toolbar.addWidget(self.clear_btn)
        toolbar.addWidget(self.open_btn)
        layout.addLayout(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.console = QTextEdit()
        self.console.setObjectName("Console")
        self.console.setReadOnly(True)
        self.console.document().setMaximumBlockCount(5000)
        self.console.setPlaceholderText("启动 Client 后，实时输出会显示在这里。")
        splitter.addWidget(self.console)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)
        right_layout.addWidget(field_label("动作时间线"))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["步骤", "状态", "动作"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        right_layout.addWidget(self.table, 1)
        right_layout.addWidget(field_label("最近思考"))
        self.thought = QTextEdit()
        self.thought.setObjectName("Thought")
        self.thought.setReadOnly(True)
        self.thought.setMinimumHeight(90)
        right_layout.addWidget(self.thought)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

        self.clear_btn.clicked.connect(self.clear)
        self.open_btn.clicked.connect(self.open_folder)

    def set_execution_path(self, path: Path | None) -> None:
        self._execution_path = path

    def append_event(self, event: LogEvent) -> None:
        choice = self.filter_combo.currentData()
        if choice == "steps" and event.kind != "step":
            return
        if choice == "errors" and event.kind != "error":
            return
        colour = {"step": "#9db5cc", "error": "#ff8b97", "success": "#6ee7a8",
                  "info": "#8195aa"}.get(event.kind, "#b9c9d8")
        text = html.escape(event.text).replace("\t", "    ")
        self.console.append(f'<span style="color:{colour}">{text}</span>')
        if self.auto_scroll.isChecked():
            self.console.moveCursor(QTextCursor.MoveOperation.End)
        if event.step is not None:
            self.table.insertRow(0)
            step_item = QTableWidgetItem(str(event.step.step))
            step_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            status_item = QTableWidgetItem(event.step.status)
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            action_item = QTableWidgetItem(event.step.summary)
            action_item.setToolTip(event.step.action)
            self.table.setItem(0, 0, step_item)
            self.table.setItem(0, 1, status_item)
            self.table.setItem(0, 2, action_item)
            if self.table.rowCount() > 100:
                self.table.removeRow(self.table.rowCount() - 1)
            if event.step.thought:
                self.thought.setPlainText(event.step.thought)

    def append_note(self, text: str, kind: str = "info") -> None:
        self.append_event(LogEvent(kind, text))

    def clear(self) -> None:
        self.console.clear()
        self.table.setRowCount(0)
        self.thought.clear()

    def open_folder(self) -> None:
        folder = self._execution_path.parent if self._execution_path else CLIENT_ROOT / "execution_data"
        if not folder.exists():
            folder = CLIENT_ROOT / "execution_data"
        if folder.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder.resolve())))


class SettingsPage(QWidget):
    save_requested = Signal()
    test_requested = Signal()
    open_config_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Page")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(14)

        connection = SectionCard("模型服务", "Client 与 /health 共用此地址")
        form = QFormLayout()
        form.setSpacing(9)
        self.server_url = QLineEdit()
        self.server_url.setPlaceholderText("http://127.0.0.1:8000/v1/chat/completions")
        self.timeout = QSpinBox()
        self.timeout.setRange(1, 3600)
        self.timeout.setSuffix(" 秒")
        self.poll = QSpinBox()
        self.poll.setRange(250, 60000)
        self.poll.setSingleStep(250)
        self.poll.setSuffix(" ms")
        form.addRow(field_label("Server URL"), self.server_url)
        form.addRow(field_label("请求超时"), self.timeout)
        form.addRow(field_label("状态轮询"), self.poll)
        connection.add_layout(form)
        test_row = QHBoxLayout()
        self.test_btn = QPushButton("测试连接")
        self.test_btn.setObjectName("Ghost")
        self.test_status = muted("尚未测试")
        test_row.addWidget(self.test_btn)
        test_row.addWidget(self.test_status)
        test_row.addStretch(1)
        connection.add_layout(test_row)
        left.addWidget(connection)

        runtime = SectionCard("运行环境")
        form2 = QFormLayout()
        form2.setSpacing(9)
        self.python = QLineEdit()
        self.python.setPlaceholderText("留空使用 client/.venv/Scripts/python.exe")
        python_row = QHBoxLayout()
        python_row.setContentsMargins(0, 0, 0, 0)
        python_row.addWidget(self.python, 1)
        browse_python = QPushButton("浏览")
        browse_python.setObjectName("Ghost")
        browse_python.clicked.connect(self._browse_python)
        python_row.addWidget(browse_python)
        python_widget = QWidget()
        python_widget.setLayout(python_row)
        self.psexec = QLineEdit()
        self.psexec.setPlaceholderText("可选：PsExec64.exe 路径")
        exec_row = QHBoxLayout()
        exec_row.setContentsMargins(0, 0, 0, 0)
        exec_row.addWidget(self.psexec, 1)
        browse_psexec = QPushButton("浏览")
        browse_psexec.setObjectName("Ghost")
        browse_psexec.clicked.connect(self._browse_psexec)
        exec_row.addWidget(browse_psexec)
        psexec_widget = QWidget()
        psexec_widget.setLayout(exec_row)
        self.execution_dir = QLineEdit()
        self.execution_dir.setPlaceholderText("execution_data")
        self.capture = QComboBox()
        self.capture.addItem("WGC（默认）", "wgc")
        self.capture.addItem("DXGI（SYSTEM / 管理员推荐）", "dxgi")
        form2.addRow(field_label("Python"), python_widget)
        form2.addRow(field_label("PsExec"), psexec_widget)
        form2.addRow(field_label("日志目录"), self.execution_dir)
        form2.addRow(field_label("捕获后端"), self.capture)
        runtime.add_layout(form2)
        left.addWidget(runtime)
        left.addStretch(1)

        right = QVBoxLayout()
        right.setSpacing(14)
        appearance = SectionCard("界面与文件")
        self.auto_scroll = QCheckBox("日志自动滚动")
        appearance.add_widget(self.auto_scroll)
        self.auto_place = QCheckBox("双屏时最大化到游戏之外的屏幕")
        self.auto_place.setToolTip("检测到两块以上显示器时，把 GUI 放到游戏未占用的屏幕并最大化")
        appearance.add_widget(self.auto_place)
        config_btn = QPushButton("打开 GUI 配置位置")
        config_btn.setObjectName("Ghost")
        config_btn.clicked.connect(self.open_config_requested)
        appearance.add_widget(config_btn)
        right.addWidget(appearance)
        discord = SectionCard("Discord 远程控制", "Bot + 频道 ID：手机发指令、看思考与状态")
        form3 = QFormLayout()
        form3.setSpacing(9)
        self.discord_token = QLineEdit()
        self.discord_token.setEchoMode(QLineEdit.EchoMode.Password)
        self.discord_token.setPlaceholderText("Bot token（仅保存在本机 gui_settings.json）")
        self.discord_channel = QLineEdit()
        self.discord_channel.setPlaceholderText("频道 ID（右键频道 → 复制 ID）")
        self.discord_owner = QLineEdit()
        self.discord_owner.setPlaceholderText("可选：只接受此用户 ID 的指令")
        self.discord_enabled = QCheckBox("保存后自动连接")
        form3.addRow(field_label("Token"), self.discord_token)
        form3.addRow(field_label("频道"), self.discord_channel)
        form3.addRow(field_label("所有者"), self.discord_owner)
        form3.addRow("", self.discord_enabled)
        discord.add_layout(form3)
        self.discord_state = muted("未连接 · 需要 Bot token 与频道 ID")
        discord.add_widget(self.discord_state)
        right.addWidget(discord)
        save_card = SectionCard("保存", "写入 client/gui_settings.json")
        self.save_btn = QPushButton("保存设置")
        self.save_btn.setObjectName("Primary")
        save_card.add_widget(self.save_btn)
        save_note = QLabel("设置只影响 GUI，不修改 config.json 中的游戏默认值。")
        save_note.setWordWrap(True)
        save_note.setObjectName("Muted")
        save_card.add_widget(save_note)
        right.addWidget(save_card)
        right.addStretch(1)
        layout.addLayout(left, 3)
        layout.addLayout(right, 2)

        self.save_btn.clicked.connect(self.save_requested)
        self.test_btn.clicked.connect(self.test_requested)

    def _browse_python(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择 Python", "", "python.exe (python.exe)")
        if path:
            self.python.setText(path)

    def _browse_psexec(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择 PsExec64.exe", "",
                                              "PsExec64.exe (PsExec64.exe)")
        if path:
            self.psexec.setText(path)

    def sync_from_settings(self, settings: GuiSettings) -> None:
        self.server_url.setText(settings.server_url)
        self.timeout.setValue(settings.model_timeout)
        self.poll.setValue(settings.poll_interval_ms)
        self.python.setText(settings.python_path)
        self.psexec.setText(settings.psexec_path)
        self.execution_dir.setText(settings.execution_dir)
        index = self.capture.findData(settings.capture_backend)
        self.capture.setCurrentIndex(index if index >= 0 else 0)
        self.auto_scroll.setChecked(settings.auto_scroll)
        self.auto_place.setChecked(settings.auto_place_window)
        self.discord_token.setText(settings.discord_token)
        self.discord_channel.setText(settings.discord_channel)
        self.discord_owner.setText(settings.discord_owner)
        self.discord_enabled.setChecked(settings.discord_enabled)

    def apply_to(self, settings: GuiSettings) -> GuiSettings:
        return settings.copy(
            server_url=self.server_url.text().strip() or settings.server_url,
            model_timeout=int(self.timeout.value()),
            poll_interval_ms=int(self.poll.value()),
            python_path=self.python.text().strip(),
            psexec_path=self.psexec.text().strip(),
            execution_dir=self.execution_dir.text().strip() or "execution_data",
            capture_backend=self.capture.currentData() or "wgc",
            auto_scroll=self.auto_scroll.isChecked(),
            auto_place_window=self.auto_place.isChecked(),
            discord_enabled=self.discord_enabled.isChecked(),
            discord_token=self.discord_token.text().strip(),
            discord_channel=self.discord_channel.text().strip(),
            discord_owner=self.discord_owner.text().strip(),
        )

    def set_discord_state(self, text: str, ok: bool = True) -> None:
        colour = "#6ee7a8" if ok else "#f6c177"
        self.discord_state.setStyleSheet(f"color:{colour};")
        self.discord_state.setText(text)

    def set_test_result(self, ok: bool, message: str) -> None:
        colour = "#6ee7a8" if ok else "#ff8b97"
        self.test_status.setText(message)
        self.test_status.setStyleSheet(f"color:{colour};")


class MemoryPage(QWidget):
    """Long-term memory browser plus the server's context budget."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store: MemoryStore | None = None
        self._settings = self._load_settings()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self._build_stats())
        layout.addWidget(self._build_context())
        layout.addWidget(self._build_browser(), 1)
        self.refresh()

    # -- construction -----------------------------------------------------

    @staticmethod
    def _load_settings() -> MemorySettings:
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig")).get("memory")
            return MemorySettings.read(raw)
        except (OSError, ValueError):
            return MemorySettings()

    def _build_stats(self) -> SectionCard:
        card = SectionCard("长期记忆库", "SQLite + FTS5 落盘，RAM 缓存热查询")
        self.db_path = muted(str(self._settings.resolve_db_path()))
        card.body.addWidget(self.db_path)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        self.stat_records = InfoRow("记录数")
        self.stat_size = InfoRow("占用空间")
        self.stat_games = InfoRow("游戏数")
        self.stat_kinds = InfoRow("类型")
        self.stat_newest = InfoRow("最近写入")
        self.stat_fts = InfoRow("检索")
        for index, row in enumerate((self.stat_records, self.stat_size, self.stat_games,
                                     self.stat_kinds, self.stat_newest, self.stat_fts)):
            grid.addWidget(row, index // 3, index % 3)
        card.body.addLayout(grid)
        self.hint = muted("")
        card.body.addWidget(self.hint)
        return card

    def _build_context(self) -> SectionCard:
        card = SectionCard("模型上下文", "Server /health 的窗口与压缩状态")
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        self.ctx: dict[str, InfoRow] = {}
        for index, (key, label) in enumerate((
            ("max_len", "上下文上限"),
            ("capacity_left", "剩余容量"),
            ("kv_seq", "KV 序列长度"),
            ("cached_turns", "缓存轮次"),
            ("total_turns", "累计轮次"),
            ("action_window_frames", "动作窗口（帧）"),
            ("reasoning_history_rounds", "思考历史（轮）"),
            ("async_context_compact", "异步压缩"),
            ("force_thinking_steps", "强制思考间隔"),
        )):
            row = InfoRow(label)
            self.ctx[key] = row
            grid.addWidget(row, index // 4, index % 4)
        card.body.addLayout(grid)
        self.compact_error = muted("last_compact_error: —")
        card.body.addWidget(self.compact_error)
        return card

    def _build_browser(self) -> SectionCard:
        card = SectionCard("记忆检索", "搜索、压缩或删除历史记录")
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("关键词，例如 璃月港 七天神像")
        self.search.returnPressed.connect(self.refresh)
        bar.addWidget(self.search, 1)
        self.game_filter = QComboBox()
        self.game_filter.addItem("全部游戏", "")
        self.game_filter.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.game_filter)
        self.limit = QSpinBox()
        self.limit.setRange(1, 500)
        self.limit.setValue(50)
        self.limit.setSuffix(" 条")
        bar.addWidget(self.limit)
        for label, slot, ghost in (("搜索", self.refresh, False),
                                   ("刷新", self.refresh, True),
                                   ("压缩", self.compact_now, True),
                                   ("删除选中", self.delete_selected, True)):
            button = QPushButton(label)
            if ghost:
                button.setObjectName("Ghost")
            button.clicked.connect(slot)
            bar.addWidget(button)
        card.body.addLayout(bar)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["时间", "游戏", "类型", "重要度", "内容"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.table.horizontalHeader()
        for column in range(4):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        card.body.addWidget(self.table, 1)
        return card

    # -- data -------------------------------------------------------------

    def _open(self) -> MemoryStore | None:
        if self._store is not None:
            return self._store
        try:
            self._store = MemoryStore(self._settings.resolve_db_path(),
                                      cache_entries=self._settings.cache_entries)
        except Exception as exc:  # noqa: BLE001 - show it, do not crash the GUI
            self.hint.setText(f"记忆库不可用：{type(exc).__name__}: {exc}")
            return None
        return self._store

    def refresh(self) -> None:
        store = self._open()
        if store is None:
            return
        try:
            stats = store.stats()
            self.stat_records.set_value(str(stats.records))
            self.stat_size.set_value(format_bytes(stats.db_bytes))
            self.stat_games.set_value(str(stats.games))
            kinds = ", ".join(f"{kind} {count}" for kind, count in sorted(stats.kinds.items()))
            self.stat_kinds.set_value(kinds or "—")
            newest = (datetime.fromtimestamp(stats.newest).strftime("%Y-%m-%d %H:%M")
                      if stats.newest else "—")
            self.stat_newest.set_value(newest)
            self.stat_fts.set_value("FTS5 trigram" if store.fts_enabled else "LIKE 回退")
            self.db_path.setText(str(store.path))
            self._sync_games(store)
            query = self.search.text().strip()
            game = self.game_filter.currentData() or ""
            limit = self.limit.value()
            records = (store.search(query, game=game, limit=limit) if query
                       else store.recent(limit, game=game or None))
        except Exception as exc:  # noqa: BLE001
            self.hint.setText(f"检索失败：{type(exc).__name__}: {exc}")
            return
        self._fill(records)
        cache = store.cache_info()
        self.hint.setText(f"显示 {len(records)} 条 · RAM 缓存 {cache['queries']} 个查询 / "
                          f"{cache['rows']} 条记录")

    def _sync_games(self, store: MemoryStore) -> None:
        current = self.game_filter.currentData() or ""
        names = ["全部游戏"] + store.games()
        existing = [self.game_filter.itemText(index) for index in range(self.game_filter.count())]
        if existing == names:
            return
        blocker = QSignalBlocker(self.game_filter)
        self.game_filter.clear()
        self.game_filter.addItem("全部游戏", "")
        for name in names[1:]:
            self.game_filter.addItem(name, name)
        index = self.game_filter.findData(current)
        self.game_filter.setCurrentIndex(max(0, index))
        del blocker

    def _fill(self, records) -> None:
        self.table.setRowCount(0)
        for record in records:
            row = self.table.rowCount()
            self.table.insertRow(row)
            when = datetime.fromtimestamp(record.created_at).strftime("%m-%d %H:%M")
            values = (when, record.game or "—", record.kind, f"{record.importance:.2f}", record.text)
            for column, value in enumerate(values):
                item = QTableWidgetItem(" ".join(str(value).split()))
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, record.id)
                elif column == 3:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                elif column == 4:
                    item.setToolTip(record.text)
                self.table.setItem(row, column, item)

    def delete_selected(self) -> None:
        store = self._open()
        row = self.table.currentRow()
        if store is None or row < 0:
            self.hint.setText("先在表格中选择一条记录")
            return
        item = self.table.item(row, 0)
        memory_id = int(item.data(Qt.ItemDataRole.UserRole)) if item else 0
        if store.delete(memory_id):
            self.hint.setText(f"已删除 #{memory_id}")
        self.refresh()

    def compact_now(self) -> None:
        store = self._open()
        if store is None:
            return
        try:
            result = store.compact(max_records=self._settings.max_records,
                                   max_text_chars=self._settings.max_text_chars)
        except Exception as exc:  # noqa: BLE001
            self.hint.setText(f"压缩失败：{type(exc).__name__}: {exc}")
            return
        self.hint.setText(f"已压缩：合并 {result.merged} 条相似、截断 {result.truncated} 条、"
                          f"移除 {result.removed} 条，保留 {result.after} 条")
        self.refresh()

    # -- health -----------------------------------------------------------

    def update_health(self, data: dict) -> None:
        for key, row in self.ctx.items():
            value = data.get(key)
            row.set_value("—" if value is None else str(value))
        self.compact_error.setText(
            f"last_compact_error: {data.get('last_compact_error') or '—'}")

    def set_health_error(self, message: str) -> None:
        for row in self.ctx.values():
            row.set_value("—")
        self.compact_error.setText(f"服务不可用：{message[:120]}")


class EnvironmentPage(QWidget):
    """WSL2 environment checks plus start/stop of the model service."""

    results_ready = Signal(object)
    start_requested = Signal()
    stop_requested = Signal()
    settings_changed = Signal()
    server_env_apply = Signal(dict, bool)
    server_env_reset = Signal()
    paths_ready = Signal(object)
    path_checks_ready = Signal(object)

    def __init__(self, settings: GuiSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._busy = False
        self.results_ready.connect(self._render_results)
        self.paths_ready.connect(self._apply_detected_paths)
        self.path_checks_ready.connect(self._apply_path_problems)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)
        outer.addWidget(self._build_service())
        outer.addWidget(self._build_checks(), 1)
        outer.addWidget(self._build_server_env())
        outer.addWidget(self._build_paths())

    # -- construction -----------------------------------------------------

    def _build_service(self) -> SectionCard:
        card = SectionCard("模型服务（WSL2）", "通过 systemd 单元在发行版内启动 / 停止")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.service_state = Badge("未检测", "info")
        row.addWidget(self.service_state)
        row.addStretch(1)
        self.start_btn = QPushButton("启动模型服务")
        self.start_btn.clicked.connect(self.start_requested)
        self.stop_btn = QPushButton("停止模型服务")
        self.stop_btn.setObjectName("Ghost")
        self.stop_btn.clicked.connect(self.stop_requested)
        self.check_btn = QPushButton("重新检测")
        self.check_btn.setObjectName("Ghost")
        self.check_btn.clicked.connect(self.refresh)
        for button in (self.start_btn, self.stop_btn, self.check_btn):
            row.addWidget(button)
        card.body.addLayout(row)
        self.service_hint = muted("启动会先拉起 WSL 会话，再执行 systemctl start；"
                                  "模型加载约 40 秒。")
        card.body.addWidget(self.service_hint)
        return card

    def _build_checks(self) -> SectionCard:
        card = SectionCard("环境自检", "WSL2 / 发行版 / 源码 / venv / 模型 / GPU / 服务 / 健康")
        self.summary = muted("尚未检测")
        card.body.addWidget(self.summary)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["状态", "项目", "详情与建议"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        card.body.addWidget(self.table, 1)
        return card

    def _build_server_env(self) -> SectionCard:
        card = SectionCard("模型服务参数", "写入 systemd drop-in 后重启服务（加载约 40 秒）")
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        self.env_edits: dict[str, QLineEdit] = {}
        for index, (key, label, default, hint) in enumerate(server_env.SERVER_ENV_FIELDS):
            field = QLineEdit(self._settings.server_env.get(key, default))
            field.setPlaceholderText(default)
            if hint:
                field.setToolTip(f"{key} · {hint}")
            edit = QLabel(label)
            edit.setObjectName("Muted")
            grid.addWidget(edit, index, 0)
            grid.addWidget(field, index, 1)
            self.env_edits[key] = field
        card.body.addLayout(grid)
        row = QHBoxLayout()
        row.setSpacing(8)
        apply_btn = QPushButton("应用并重启")
        apply_btn.clicked.connect(self._apply_server_env)
        reset_btn = QPushButton("恢复默认")
        reset_btn.setObjectName("Ghost")
        reset_btn.clicked.connect(self._reset_server_env)
        row.addWidget(apply_btn)
        row.addWidget(reset_btn)
        row.addStretch(1)
        card.body.addLayout(row)
        reason_row = QHBoxLayout()
        reason_row.setSpacing(10)
        self.reasoning_check = QCheckBox("思考模式（reasoning）")
        self.reasoning_check.setChecked(bool(self._settings.reasoning))
        self.reasoning_check.setToolTip(
            "关闭后用 --no-reasoning 启动：每步只输出动作，不产生思考\n"
            "开启后模型会先思考再动作，可用「强制思考间隔」控制频率")
        self.reasoning_state = muted("服务端实际：—")
        reason_row.addWidget(self.reasoning_check)
        reason_row.addWidget(self.reasoning_state)
        reason_row.addStretch(1)
        card.body.addLayout(reason_row)
        self.env_hint = muted("修改会重启 lumine2-server；正在运行的游戏会短暂失去模型。")
        card.body.addWidget(self.env_hint)
        return card

    def _collect_server_env(self) -> dict:
        values = {}
        for key, field in self.env_edits.items():
            text = field.text().strip()
            if text:
                values[key] = text
        return server_env.validate_env(values)

    def _apply_server_env(self) -> None:
        try:
            values = self._collect_server_env()
        except ValueError as exc:
            QMessageBox.warning(self, "参数无效", str(exc))
            return
        self.env_hint.setText("已提交，服务重启中…")
        self.server_env_apply.emit(values, self.reasoning_check.isChecked())

    def _reset_server_env(self) -> None:
        answer = QMessageBox.question(
            self, "恢复默认参数",
            "将删除 GUI 写入的 systemd drop-in 并重启服务，继续吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.env_hint.setText("正在恢复默认…")
        self.server_env_reset.emit()


    def apply_health(self, data: dict) -> None:
        """Show the reasoning mode the server actually reports."""
        value = (data or {}).get("reasoning")
        if isinstance(value, bool):
            self.reasoning_state.setText("服务端实际：开启" if value else "服务端实际：关闭（只出动作）")
        else:
            self.reasoning_state.setText("服务端实际：—")
    def _build_paths(self) -> SectionCard:
        card = SectionCard("WSL 路径", "与 packaging/install_server.sh 中的位置保持一致")
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.distro_edit = QLineEdit(self._settings.wsl_distro)
        self.server_edit = QLineEdit(self._settings.wsl_server_dir)
        self.model_edit = QLineEdit(self._settings.wsl_model_dir)
        form.addRow("发行版", self.distro_edit)
        form.addRow("Server 目录", self.server_edit)
        form.addRow("模型目录", self.model_edit)
        card.body.addLayout(form)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.detect_btn = QPushButton("从 systemd 检测")
        self.detect_btn.setToolTip("读取 lumine2-server 单元的 WorkingDirectory 与 MODEL_PATH")
        self.detect_btn.clicked.connect(self.detect_paths)
        self.verify_btn = QPushButton("校验")
        self.verify_btn.setObjectName("Ghost")
        self.verify_btn.clicked.connect(self.verify_paths)
        save = QPushButton("保存路径")
        row.addWidget(self.detect_btn)
        row.addWidget(self.verify_btn)
        row.addWidget(save)
        row.addStretch(1)
        save.clicked.connect(self._save_paths)
        card.body.addLayout(row)
        self.path_state = muted("点「从 systemd 检测」读取服务真实路径")
        card.body.addWidget(self.path_state)
        return card

    def detect_paths(self) -> None:
        self.path_state.setText("正在读取 systemd 单元…")
        distro = self.distro_edit.text().strip() or self._settings.wsl_distro
        threading.Thread(target=lambda: self.paths_ready.emit(
            environment.detect_paths(distro)), daemon=True, name="detect-paths").start()

    def verify_paths(self) -> None:
        distro = self.distro_edit.text().strip() or self._settings.wsl_distro
        server = self.server_edit.text().strip()
        model = self.model_edit.text().strip()
        threading.Thread(target=lambda: self.path_checks_ready.emit(
            environment.verify_paths(distro, server, model)),
            daemon=True, name="verify-paths").start()
        self.path_state.setText("正在校验目录…")

    def _apply_detected_paths(self, detected) -> None:
        if detected.server_dir:
            self.server_edit.setText(detected.server_dir)
        if detected.model_dir:
            self.model_edit.setText(detected.model_dir)
        self.path_state.setText(detected.summary())

    def _apply_path_problems(self, problems) -> None:
        self.path_state.setText("校验通过" if not problems else "；".join(problems))

    # -- behaviour --------------------------------------------------------

    def sync_from_settings(self, settings: GuiSettings) -> None:
        self._settings = settings
        self.distro_edit.setText(settings.wsl_distro)
        self.server_edit.setText(settings.wsl_server_dir)
        self.model_edit.setText(settings.wsl_model_dir)
        for key, field in getattr(self, "env_edits", {}).items():
            field.setText(settings.server_env.get(key, server_env.DEFAULTS[key]))
        if hasattr(self, "reasoning_check"):
            self.reasoning_check.setChecked(bool(settings.reasoning))

    def _spec(self) -> WslSpec:
        return WslSpec(self.distro_edit.text().strip() or self._settings.wsl_distro,
                       self.server_edit.text().strip() or self._settings.wsl_server_dir,
                       self.model_edit.text().strip() or self._settings.wsl_model_dir)

    def _save_paths(self) -> None:
        spec = self._spec()
        self._settings = self._settings.copy(wsl_distro=spec.distro,
                                             wsl_server_dir=spec.server_dir,
                                             wsl_model_dir=spec.model_dir)
        self.settings_changed.emit()
        self.refresh()

    def current_settings(self, settings: GuiSettings) -> GuiSettings:
        spec = self._spec()
        return settings.copy(wsl_distro=spec.distro, wsl_server_dir=spec.server_dir,
                             wsl_model_dir=spec.model_dir)

    def set_busy(self, text: str) -> None:
        self.service_state.set_status(text, "info")
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)

    def set_service_result(self, ok: bool, message: str) -> None:
        self.service_state.set_status("运行中" if ok else "操作失败",
                                      "success" if ok else "danger")
        self.service_hint.setText(message[:300])
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(True)
        self.refresh()

    def refresh(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.summary.setText("检测中…")
        self.check_btn.setEnabled(False)
        settings = self._settings
        spec = self._spec()

        def worker() -> None:
            try:
                results = environment.check_all(settings, spec)
            except Exception as exc:  # noqa: BLE001 - surface, never crash the panel
                results = [environment.CheckResult(
                    "error", "自检", environment.FAIL, f"{type(exc).__name__}: {exc}")]
            self._busy = False
            self.results_ready.emit(results)

        threading.Thread(target=worker, name="gui-env-checks", daemon=True).start()

    def _render_results(self, results) -> None:
        self.table.setRowCount(0)
        for item in results:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(item.symbol))
            self.table.setItem(row, 1, QTableWidgetItem(item.label))
            detail = item.detail if not item.hint else f"{item.detail} · 建议：{item.hint}"
            cell = QTableWidgetItem(detail)
            cell.setToolTip(detail)
            self.table.setItem(row, 2, cell)
        ok, warn, fail = environment.summarize(results)
        self.summary.setText(f"通过 {ok} · 警告 {warn} · 失败 {fail}")
        self.check_btn.setEnabled(True)
        health = next((item for item in results if item.key == "health"), None)
        service = next((item for item in results if item.key == "service"), None)
        if health is not None and health.status == environment.OK:
            self.service_state.set_status("模型在线", "success")
        elif service is not None and service.status == environment.OK:
            self.service_state.set_status("服务启动中", "warning")
        else:
            self.service_state.set_status("未运行", "danger")
