"""Lumine2 Desktop: a PySide6 shell around the existing CLI client."""
from __future__ import annotations

import subprocess
import sys
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from lumine2_client.discord_bridge import DiscordBridge, DiscordConfig
from lumine2_client.env.input_lock import InputLock
from lumine2_client.gui import game_window
from lumine2_client.gui.controller import (
    WindowInfo, build_launch, fetch_health, find_game_window, integrity_label, is_admin,
    load_games, parse_log_line,
)
from lumine2_client.gui.hotkeys import GlobalHotkeys, resume_process, suspend_process
from lumine2_client.gui.pages import (
    DashboardPage, EnvironmentPage, GamePage, LogsPage, MemoryPage, PerformancePage,
    SettingsPage,
)
from lumine2_client.gui.qt_controller import (
    HealthMonitor, ProcessController, ServerController, SystemMonitor, WslKeepalive,
)
from lumine2_client.gui.screen_placement import (
    ScreenInfo, choose_free_screen, choose_target,
)
from lumine2_client.gui.settings import GuiSettings
from lumine2_client.gui.theme import apply_theme
from lumine2_client.gui.widgets import Badge, Divider, NavButton
from lumine2_client.paths import CLIENT_ROOT


APP_NAME = "Lumine2-SM75-GUI"
APP_VERSION = "0.1.4"
# Community port. The UI deliberately carries no upstream artwork or wordmark.
UPSTREAM_CREDIT = ("非官方社区移植 · 上游 LumineResearch/Lumine2（Apache-2.0）"
                   " · 界面思路参考 zaodonganqi/Lumine2-desktop")


def _brand_icon() -> QIcon:
    """Original mark: three stacked tiles (SM75 tile motif). No third-party art."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#111a24"))
    painter.drawRoundedRect(2, 2, 60, 60, 14, 14)
    painter.setBrush(QColor("#3ad6b0"))
    painter.drawRoundedRect(13, 15, 38, 9, 3, 3)
    painter.setBrush(QColor("#2aa88c"))
    painter.drawRoundedRect(13, 28, 28, 9, 3, 3)
    painter.setBrush(QColor("#1f7f6b"))
    painter.drawRoundedRect(13, 41, 18, 9, 3, 3)
    painter.end()
    return QIcon(pixmap)


class MainWindow(QMainWindow):
    discord_task = Signal(str)
    discord_pause = Signal()
    discord_resume = Signal()
    discord_stop = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = GuiSettings.load()
        self.games = load_games()
        self.admin = is_admin()
        self.client_pid = 0
        self.client_state = "stopped"
        self._health: dict = {}
        self._server_online = False
        self._last_game_pid = 0
        self._last_game_integrity = ""
        self.process = ProcessController(self)
        self.server_controller = ServerController(self.settings, self)
        self.setWindowTitle(f"{APP_NAME} · 非官方社区移植")
        self.setWindowIcon(_brand_icon())
        self._target: WindowInfo | None = None
        self._paused = False
        self.input_lock = InputLock(
            lambda: self._target.pid if self._target is not None else 0)
        self.hotkeys = GlobalHotkeys(self)
        self.focus_timer = QTimer(self)
        self.focus_timer.setInterval(800)
        self.focus_timer.timeout.connect(self._keep_game_focus)
        self.discord = None
        self._pending_task = ""
        self._discord_last_post = 0.0
        self._auto_placed = False
        self.discord_task.connect(self._discord_apply_task)
        self.discord_pause.connect(self.toggle_pause)
        self.discord_resume.connect(self.toggle_pause)
        self.discord_stop.connect(self.stop_client)
        self.resize(self.settings.window_width, self.settings.window_height)
        self.setMinimumSize(1100, 700)
        self._build_ui()
        self._wire()
        self._apply_settings()
        self._update_admin_badges()
        self.health_monitor = HealthMonitor(self.settings, self)
        self.health_monitor.health_ready.connect(self._on_health)
        self.health_monitor.health_error.connect(self._on_health_error)
        self.health_monitor.start()
        # WSL2 tears the distro down when the last session exits; the keepalive
        # session is opened lazily when a client start needs the model service.
        self.keepalive = WslKeepalive(parent=self)
        self.system_monitor = SystemMonitor(1500, self)
        self.system_monitor.metrics_ready.connect(self.performance.apply_snapshot)
        self.system_monitor.start()
        self.game_timer = QTimer(self)
        self.game_timer.setInterval(2500)
        self.game_timer.timeout.connect(self.refresh_game)
        self.game_timer.start()
        self.refresh_game()
        self.statusBar().showMessage(f"就绪 · Client 目录 {CLIENT_ROOT}")
        credit = QLabel(UPSTREAM_CREDIT)
        credit.setObjectName("Tiny")
        self.statusBar().addPermanentWidget(credit)
        self._build_menu()
        self.set_page(0)
        self.hotkeys.pause_toggled.connect(self.toggle_pause)
        self.hotkeys.stop_requested.connect(self.stop_client)
        self.hotkeys.state_changed.connect(
            lambda text: self.statusBar().showMessage(text, 8000))
        self.hotkeys.register()
        # Placement runs from showEvent: the window must be visible first.

    # -- construction -----------------------------------------------------

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(232)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(18, 22, 18, 18)
        side.setSpacing(12)

        brand = QHBoxLayout()
        brand.setSpacing(11)
        mark = QLabel("▦")
        mark.setObjectName("BrandMark")
        mark.setFixedSize(44, 44)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand.addWidget(mark)
        names = QVBoxLayout()
        names.setSpacing(0)
        name = QLabel("SM75 GUI")
        name.setObjectName("BrandName")
        sub = QLabel("COMMUNITY · UNOFFICIAL")
        sub.setObjectName("BrandSub")
        names.addWidget(name)
        names.addWidget(sub)
        brand.addLayout(names)
        brand.addStretch(1)
        side.addLayout(brand)
        side.addSpacing(12)

        section = QLabel("工作区")
        section.setObjectName("SidebarSection")
        side.addWidget(section)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: list[NavButton] = []
        for index, (icon, title) in enumerate((
            ("◈", "总览"), ("▶", "游戏控制"), ("≡", "运行日志"),
            ("▤", "性能"), ("◇", "记忆"), ("✓", "环境"), ("⚙", "设置"),
        )):
            button = NavButton(f"{icon}   {title}")
            button.clicked.connect(lambda _checked=False, page=index: self.set_page(page))
            self.nav_group.addButton(button, index)
            self.nav_buttons.append(button)
            side.addWidget(button)
        side.addStretch(1)
        side.addWidget(Divider())

        service_row = QHBoxLayout()
        service_row.addWidget(QLabel("服务"))
        service_row.addStretch(1)
        self.sidebar_server = Badge("检测中", "info")
        service_row.addWidget(self.sidebar_server)
        side.addLayout(service_row)
        admin_row = QHBoxLayout()
        admin_row.addWidget(QLabel("权限"))
        admin_row.addStretch(1)
        self.sidebar_admin = Badge("普通权限", "warning")
        admin_row.addWidget(self.sidebar_admin)
        side.addLayout(admin_row)
        version = QLabel(f"v{APP_VERSION} · Windows")
        version.setObjectName("Tiny")
        side.addWidget(version)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(28, 22, 28, 18)
        content_layout.setSpacing(14)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.page_title = QLabel("总览")
        self.page_title.setObjectName("PageTitle")
        self.page_sub = QLabel("服务、Client 与游戏窗口的实时状态")
        self.page_sub.setObjectName("PageSub")
        title_box.addWidget(self.page_title)
        title_box.addWidget(self.page_sub)
        header.addLayout(title_box)
        header.addStretch(1)
        self.header_client = Badge("Client 空闲", "info")
        self.header_server = Badge("服务检测中", "info")
        self.header_admin = Badge("普通权限", "warning")
        header.addWidget(self.header_client)
        header.addWidget(self.header_server)
        header.addWidget(self.header_admin)
        self.refresh_btn = QPushButton("刷新")
        self.refresh_btn.setObjectName("Ghost")
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        header.addWidget(self.refresh_btn)
        content_layout.addLayout(header)

        self.stack = QStackedWidget()
        self.dashboard = DashboardPage(self.games)
        self.game_page = GamePage(self.games)
        self.logs = LogsPage()
        self.performance = PerformancePage()
        self.performance_scroll = QScrollArea()
        self.performance_scroll.setObjectName("PerformanceScroll")
        self.performance_scroll.setWidgetResizable(True)
        self.performance_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.performance_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.performance_scroll.setWidget(self.performance)
        self.settings_page = SettingsPage()
        self.memory_page = MemoryPage()
        self.memory_scroll = QScrollArea()
        self.memory_scroll.setObjectName("MemoryScroll")
        self.memory_scroll.setWidgetResizable(True)
        self.memory_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.memory_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.memory_scroll.setWidget(self.memory_page)
        self.environment_page = EnvironmentPage(self.settings)
        self.environment_scroll = QScrollArea()
        self.environment_scroll.setObjectName("EnvironmentScroll")
        self.environment_scroll.setWidgetResizable(True)
        self.environment_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.environment_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.environment_scroll.setWidget(self.environment_page)
        for page in (self.dashboard, self.game_page, self.logs, self.performance_scroll,
                     self.memory_scroll, self.environment_scroll, self.settings_page):
            self.stack.addWidget(page)
        content_layout.addWidget(self.stack, 1)
        layout.addWidget(sidebar)
        layout.addWidget(content, 1)

    def _wire(self) -> None:
        self.dashboard.start_requested.connect(self.start_from_dashboard)
        self.dashboard.open_control_requested.connect(lambda: self.set_page(1))
        self.game_page.start_requested.connect(self.start_from_game)
        self.game_page.stop_requested.connect(self.stop_client)
        self.game_page.open_folder_requested.connect(self.open_execution_folder)
        self.settings_page.save_requested.connect(self.save_settings)
        self.settings_page.test_requested.connect(self.test_connection)
        self.settings_page.open_config_requested.connect(self.open_config_location)
        self.refresh_btn.clicked.connect(self.refresh_all)
        self.environment_page.start_requested.connect(self.start_server)
        self.environment_page.server_env_apply.connect(self.apply_server_env)
        self.environment_page.server_env_reset.connect(self.reset_server_env)
        self.environment_page.stop_requested.connect(self.stop_server)
        self.environment_page.settings_changed.connect(self.save_settings)
        self.server_controller.finished.connect(self._on_server_finished)
        self.server_controller.state_changed.connect(self._on_server_state)
        self.process.started.connect(self._on_started)
        self.process.output.connect(self._on_output)
        self.process.finished.connect(self._on_finished)
        self.process.state_changed.connect(self._on_state_changed)
        self.process.error.connect(self._on_process_error)

    # -- settings ---------------------------------------------------------

    def _apply_settings(self) -> None:
        self.dashboard.sync_from_settings(self.settings)
        self.game_page.sync_from_settings(self.settings)
        self.settings_page.sync_from_settings(self.settings)
        self.environment_page.sync_from_settings(self.settings)
        self.logs.auto_scroll.setChecked(self.settings.auto_scroll)
        self.game_page.set_admin(self.admin)
        self._set_page_titles()

    def _set_page_titles(self) -> None:
        titles = (
            ("总览", "服务、Client 与游戏窗口的实时状态"),
            ("游戏控制", "配置并启动实时游戏代理"),
            ("运行日志", "Client 输出、模型动作与思考"),
            ("性能", "CPU、内存、GPU、思考与最近动作"),
            ("记忆", "长期记忆库、上下文窗口与压缩状态"),
            ("环境", "WSL2、模型、GPU 与服务的自检与启停"),
            ("设置", "连接、运行环境与界面偏好"),
        )
        index = self.stack.currentIndex() if hasattr(self, "stack") else 0
        self.page_title.setText(titles[index][0])
        self.page_sub.setText(titles[index][1])

    def save_settings(self) -> None:
        self._persist_settings()
        self.dashboard.sync_from_settings(self.settings)
        self.game_page.sync_from_settings(self.settings)
        self.settings_page.sync_from_settings(self.settings)
        self._configure_discord()
        self.statusBar().showMessage("设置已保存到 client/gui_settings.json", 5000)

    # -- discord ----------------------------------------------------------

    def _status_text(self) -> str:
        health = self._health or {}
        client = ("运行中 pid %s" % self.client_pid) if self.process.is_running else "未运行"
        if self._paused:
            client += "（已暂停）"
        window = self._target.title[:40] if self._target is not None else "未检测"
        return "\n".join([
            f"Client：{client}",
            f"模型服务：{'在线' if self._server_online else '离线'}",
            f"arch={health.get('arch_name', '?')} tp={health.get('tp_size', '?')} "
            f"reasoning={health.get('reasoning', '?')} "
            f"force_thinking={health.get('force_thinking_steps', '?')}",
            f"游戏窗口：{window}",
        ])

    def _health_text(self) -> str:
        if not self._health:
            return "服务离线或尚未轮询到 /health"
        import json

        return "```json\n" + json.dumps(self._health, ensure_ascii=False)[:1500] + "\n```"

    def _configure_discord(self) -> None:
        if self.discord is not None:
            self.discord.stop()
            self.discord = None
        if not self.settings.discord_enabled:
            self.settings_page.set_discord_state("未连接", False)
            return
        config = DiscordConfig(self.settings.discord_token, self.settings.discord_channel,
                               self.settings.discord_owner)
        handlers = {
            "task": lambda arg: (self.discord_task.emit(arg),
                                 f"收到任务：{arg[:120]}")[1],
            "pause": lambda: (self.discord_pause.emit(), "已发送暂停")[1],
            "resume": lambda: (self.discord_resume.emit(), "已发送继续")[1],
            "stop": lambda: (self.discord_stop.emit(), "已发送停止")[1],
            "status": self._status_text,
            "health": self._health_text,
        }
        bridge = DiscordBridge(
            config, handlers,
            log=lambda message: self.logs.append_note(f"Discord · {message}", "warn"))
        self.discord = bridge
        if bridge.start():
            self.settings_page.set_discord_state("已连接（REST 轮询）", True)
        else:
            self.settings_page.set_discord_state(f"未连接：{bridge.last_error}", False)

    def _discord_apply_task(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        self.settings = self.settings.copy(instruction=text)
        self.game_page.instruction.setPlainText(text)
        try:
            self._persist_settings()
        except OSError:
            pass
        self.logs.append_note(f"Discord 任务：{text[:120]}", "info")
        if self.process.is_running:
            self._pending_task = text
            self.stop_client()
            return
        self.start_from_game()

    def _persist_settings(self) -> None:
        self.settings = self.game_page.apply_to(self.settings)
        self.settings = self.settings_page.apply_to(self.settings)
        self.settings = self.environment_page.current_settings(self.settings)
        self.settings = self.settings.copy(window_width=self.width(),
                                           window_height=self.height())
        self.settings.save()
        if hasattr(self, "health_monitor"):
            self.health_monitor.set_settings(self.settings)
        if hasattr(self, "server_controller"):
            self.server_controller.set_settings(self.settings)
        self.logs.auto_scroll.setChecked(self.settings.auto_scroll)

    def test_connection(self) -> None:
        self.settings = self.settings_page.apply_to(self.settings)
        if hasattr(self, "health_monitor"):
            self.health_monitor.set_settings(self.settings)
            self.health_monitor.refresh()
        self.settings_page.test_status.setText("测试中…")
        self.settings_page.test_status.setStyleSheet("color:#f6c177;")

    # -- navigation -------------------------------------------------------

    def _build_menu(self) -> None:
        help_menu = self.menuBar().addMenu("帮助")
        action = help_menu.addAction("关于与致谢")
        action.triggered.connect(self._show_about)

    def _show_about(self) -> None:
        QMessageBox.information(
            self, "关于与致谢",
            f"{APP_NAME} v{APP_VERSION}\n\n"
            "非官方社区移植，与 LumineResearch 无隶属关系。\n\n"
            "硬件：双 GPU 卡，GPU0 游戏/桌面、GPU1 模型（CUDA_VISIBLE_DEVICES=1）。\n\n"
            "上游：LumineResearch/Lumine2（Apache-2.0）\n"
            "  server/ 与 client/ 派生自上游；SM75 补丁由本社区贡献。\n"
            "Ampere INT8 补丁：上游 PR #24 的作者。\n"
            "界面信息架构参考：zaodonganqi/Lumine2-desktop"
            "（仅参考思路，未复制其代码或素材）。\n\n"
            "本程序不含上游 logo、角色美术或游戏资源；图标为自绘几何图形。\n"
            "许可证 Apache-2.0；第三方组件见 THIRD_PARTY_NOTICES.md。")

    def set_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for position, button in enumerate(self.nav_buttons):
            button.setChecked(position == index)
        self._set_page_titles()
        if index == 1:
            self.game_page.set_admin(self.admin)
        if index == 3 and hasattr(self, "system_monitor"):
            self.system_monitor.refresh()
        if index == 4:
            self.memory_page.refresh()
        if index == 5:
            self.environment_page.refresh()

    def open_execution_folder(self) -> None:
        path = self.process.execution_path
        folder = path.parent if path is not None else self.settings.resolved_execution_dir()
        if not folder.exists():
            folder = CLIENT_ROOT / "execution_data"
        if folder.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder.resolve())))

    def open_config_location(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(CLIENT_ROOT.resolve())))

    # -- client -----------------------------------------------------------

    def start_from_dashboard(self) -> None:
        game, instruction, delay = self.dashboard.values()
        if not instruction:
            QMessageBox.warning(self, "缺少任务指令", "请先输入任务指令。")
            return
        self.settings = self.settings.copy(game=game, instruction=instruction,
                                           start_delay=delay)
        self.game_page.sync_from_settings(self.settings)
        self._start_client()

    def start_from_game(self) -> None:
        self._persist_settings()
        self._start_client()

    # -- model service (WSL2) ---------------------------------------------

    def apply_server_env(self, env: dict, reasoning: bool = True) -> None:
        self.settings = self.settings.copy(server_env=dict(env), reasoning=bool(reasoning))
        try:
            self._persist_settings()
        except OSError:
            pass
        self.environment_page.set_busy("应用参数…")
        self.server_controller.apply_environment(env, bool(reasoning))

    def reset_server_env(self) -> None:
        self.settings = self.settings.copy(server_env={})
        try:
            self._persist_settings()
        except OSError:
            pass
        self.environment_page.set_busy("恢复默认…")
        self.server_controller.reset_environment()

    def start_server(self) -> None:
        self.keepalive.ensure()
        self.environment_page.set_busy("正在启动…")
        self.statusBar().showMessage("正在启动 WSL 模型服务…")
        self.server_controller.start_service()

    def stop_server(self) -> None:
        answer = QMessageBox.question(
            self, "停止模型服务",
            "将停止 WSL 内的 lumine2-server 服务并释放显存；正在运行的 Client 会失去模型。\n\n继续吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.environment_page.set_busy("正在停止…")
        self.server_controller.stop_service()

    def _on_server_state(self, state: str) -> None:
        labels = {"starting": "启动", "stopping": "停止"}
        self.statusBar().showMessage(f"模型服务：{labels.get(state, state)}中…")

    def _on_server_finished(self, ok: bool, message: str) -> None:
        self.environment_page.set_service_result(ok, message)
        self.statusBar().showMessage(message, 8000)
        if ok:
            self.logs.append_note(f"模型服务：{message}", "info")

    def _wait_for_server(self, timeout: float = 150.0) -> bool:
        """Boot WSL through the keepalive session and wait for /health."""
        self.keepalive.ensure()
        self.server_controller.start_service()
        self.statusBar().showMessage("正在启动 WSL 模型服务（加载模型约 40 秒）…")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            QApplication.processEvents()
            try:
                data, latency = fetch_health(self.settings.server_url, 2.0)
            except Exception:  # noqa: BLE001 - server still loading
                time.sleep(1.5)
                continue
            self._on_health(data, latency)
            self.statusBar().showMessage("模型服务已就绪", 5000)
            return True
        return False

    def _start_client(self) -> None:
        if self.process.is_running:
            QMessageBox.information(self, "Client 已在运行", "请先停止当前 Client。")
            return
        if not self._server_online and not self._wait_for_server():
            answer = QMessageBox.question(
                self, "模型服务未就绪",
                "WSL 模型服务在 150 秒内没有响应。\n\n"
                "可以手动执行：wsl -d Ubuntu-24.04，等待加载完成后再启动。\n\n"
                "仍然启动 Client 吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            launch = build_launch(self.settings)
        except Exception as exc:
            QMessageBox.warning(self, "无法启动", str(exc))
            return
        if not self.admin and self.settings.game.startswith("genshin_impact"):
            answer = QMessageBox.question(
                self, "需要管理员权限",
                "当前 GUI 以普通权限运行。《原神》通常以 High 完整性运行，"
                "Windows UIPI 会丢弃 Client 的键鼠输入。\n\n"
                "建议关闭 GUI，右键用 client\\run_gui.ps1 -Admin 重新启动，"
                "并选择 DXGI 捕获。\n\n仍然以普通权限启动吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._focus_game_window()
        self.logs.clear()
        self.performance.reset_model()
        self.logs.set_execution_path(launch.execution_path)
        self.logs.append_note(f"$ {launch.command_line}", "info")
        self.logs.append_note("Client 启动中…", "info")
        if not self.process.start(launch):
            return
        self.set_page(2)

    def stop_client(self) -> None:
        if not self.process.is_running:
            self.statusBar().showMessage("Client 未运行", 3000)
            return
        self.logs.append_note("正在停止 Client（Ctrl+F12）…", "info")
        self.process.stop()

    def _on_started(self, pid: int) -> None:
        self.client_pid = int(pid)
        self.client_state = "running"
        self.dashboard.update_client(True, self.client_pid, "running",
                                     str(self.process.execution_path or ""))
        self.game_page.set_running(True, "running")
        self.header_client.set_status("Client 运行中", "success")
        self.logs.append_note(f"Client 已启动 · PID {pid}", "success")
        self.statusBar().showMessage(f"Client 运行中 · PID {pid}", 5000)
        if self.settings.input_lock:
            self.input_lock.start()
            self.input_lock.set_enabled(True)
        if self.settings.focus_lock:
            self.focus_timer.start()
        if self.discord is not None:
            self.discord.publish(f"Client 已启动 · PID {pid}")

    def _on_state_changed(self, state: str) -> None:
        self.client_state = state
        running = self.process.is_running or state in {"running", "stopping"}
        self.dashboard.update_client(running, self.process.pid, state,
                                     str(self.process.execution_path or ""))
        self.game_page.set_running(running, state)
        if state == "running":
            self.header_client.set_status("Client 运行中", "success")
        elif state == "stopping":
            self.header_client.set_status("正在停止", "warning")
        else:
            self.header_client.set_status("Client 空闲", "info")

    def _on_finished(self, code: int) -> None:
        self._paused = False
        self.input_lock.set_enabled(False)
        self.input_lock.stop()
        self.focus_timer.stop()
        self.game_page.set_paused(False)
        self.client_pid = 0
        self.client_state = "stopped"
        self.dashboard.update_client(False, 0, "stopped")
        self.game_page.set_running(False, "stopped")
        self.header_client.set_status("Client 空闲", "info")
        self.logs.append_note(f"Client 已退出 · code={code}", "success" if code == 0 else "error")
        self.statusBar().showMessage(f"Client 已退出 · code={code}", 6000)
        if hasattr(self, "health_monitor"):
            self.health_monitor.refresh()
            self.health_monitor.refresh()
        if self.discord is not None:
            self.discord.publish(f"Client 已退出 · code={code}")
        pending, self._pending_task = self._pending_task, ""
        if pending:
            QTimer.singleShot(1200, self.start_from_game)
    def _on_output(self, line: str) -> None:
        if not line.strip():
            return
        event = parse_log_line(line)
        self.logs.append_event(event)
        if event.step is not None:
            self.dashboard.append_step(event.step)
            self.performance.apply_step(event.step)
            self._publish_step(event.step)
        self.statusBar().showMessage(line[:180], 5000)

    def _publish_step(self, step) -> None:
        """Send thoughts/actions to Discord, at most one message per 5 s."""
        if self.discord is None:
            return
        now = time.monotonic()
        if now - self._discord_last_post < 5.0:
            return
        self._discord_last_post = now
        parts = [f"步骤 {step.step} · {step.status}"]
        if step.thought:
            parts.append(f"思考：{step.thought[:400]}")
        if step.action:
            parts.append(f"动作：{step.action[:300]}")
        self.discord.publish("\n".join(parts))

    def _on_process_error(self, message: str) -> None:
        self.logs.append_note(f"ERROR · {message}", "error")
        self.statusBar().showMessage(message, 6000)

    # -- health and game --------------------------------------------------

    # -- game focus, input lock, pause ------------------------------------

    def _focus_game_window(self) -> None:
        """Focus the selected window (or the configured process/title)."""
        try:
            target = game_window.resolve(self.settings.process_name,
                                         self.settings.window_title)
        except Exception:  # noqa: BLE001 - not on Windows / no window
            target = None
        if target is None:
            self._target = None
            return
        self._target = WindowInfo(target.hwnd, target.pid, target.process, target.title)
        error = game_window.focus(target)
        if error:
            self.logs.append_note(f"无法聚焦游戏窗口：{error}", "warn")
        else:
            self.logs.append_note(f"已聚焦 {target.title[:40]}", "info")

    def _keep_game_focus(self) -> None:
        if self._target is None or not self.process.is_running or self._paused:
            return
        try:
            game_window.keep_focus(game_window.WindowTarget(
                self._target.hwnd, self._target.pid,
                self._target.process, self._target.title))
        except Exception:  # noqa: BLE001 - window may close mid-run
            pass

    def toggle_pause(self) -> None:
        """Ctrl+F12: suspend/resume the client and release the input lock."""
        if not self.process.is_running or not self.client_pid:
            self.statusBar().showMessage("Client 未运行，无法暂停", 3000)
            return
        if self._paused:
            ok = resume_process(self.client_pid)
            self._paused = not ok
            self.logs.append_note("继续运行（Ctrl+F12）" if ok else "继续失败", "info")
        else:
            ok = suspend_process(self.client_pid)
            self._paused = ok
            if ok:
                self.input_lock.set_enabled(False)
                self.logs.append_note("已暂停（Ctrl+F12 继续）", "warn")
            else:
                self.logs.append_note("暂停失败（权限不足？）", "error")
        self.game_page.set_paused(self._paused)
        self.header_client.set_status("已暂停" if self._paused else "Client 运行中",
                                      "warning" if self._paused else "success")

    def _on_health(self, data: dict, latency: float) -> None:
        self._health = data
        self._server_online = True
        self.dashboard.update_health(data, latency)
        self.memory_page.update_health(data)
        self.environment_page.apply_health(data)
        self.header_server.set_status("服务在线", "success")
        self.sidebar_server.set_status("在线", "success")
        self.settings_page.set_test_result(True, f"在线 · {latency:.0f} ms")

    def _on_health_error(self, message: str) -> None:
        self._health = {}
        was_online = self._server_online
        self._server_online = False
        self.dashboard.set_health_error(message)
        self.memory_page.set_health_error(message)
        self.header_server.set_status("服务离线", "danger")
        self.sidebar_server.set_status("离线", "danger")
        self.settings_page.set_test_result(False, "离线")
        if was_online:
            self.logs.append_note(f"Model server 离线 · {message[:180]}", "error")


    # -- multi-monitor placement -----------------------------------------

    def auto_place_on_free_screen(self, *, force: bool = False, screens=None,
                                  game_rect=None) -> int | None:
        """Maximize on the screen the game is not using; without a game, on the
        largest secondary screen.  Single monitor or disabled setting: no move."""
        if not force and not self.settings.auto_place_window:
            return None
        if self._auto_placed and not force:
            return None
        if screens is None:
            screens = [ScreenInfo(screen.geometry().x(), screen.geometry().y(),
                                  screen.geometry().width(), screen.geometry().height(),
                                  screen is QApplication.primaryScreen())
                       for screen in QApplication.screens()]
        if len(screens) < 2:
            return None
        if game_rect is None:
            try:
                target = game_window.resolve(self.settings.process_name,
                                             self.settings.window_title)
                if target is not None:
                    game_rect = game_window.window_rect(target.hwnd)
            except Exception:  # noqa: BLE001 - placement must never break the UI
                game_rect = None
        index = choose_free_screen(game_rect, screens)
        if index is None:
            return None
        self._auto_placed = True
        target_screen = screens[index]
        rect = QRect(target_screen.x, target_screen.y,
                     target_screen.width, target_screen.height)
        current = self.screen()
        already_there = current is not None and current.geometry() == rect
        if not already_there:
            self.setGeometry(rect)
        self.showMaximized()
        side = "主屏" if target_screen.primary else "副屏"
        reason = "游戏在另一块屏幕" if game_rect is not None else "双屏布局"
        self.statusBar().showMessage(
            f"已最大化到{side}（{reason}）· {target_screen.width}×{target_screen.height}",
            7000)
        return index

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().showEvent(event)
        if getattr(self, "_first_show", False):
            return
        self._first_show = True
        QTimer.singleShot(0, self.auto_place_on_free_screen)

    def refresh_game(self) -> None:
        window = find_game_window(self.settings.process_name)
        if window is None and (self.settings.window_title or self.settings.process_name):
            try:
                target = game_window.resolve(self.settings.process_name,
                                             self.settings.window_title)
            except Exception:  # noqa: BLE001 - enumeration is optional
                target = None
            if target is not None:
                window = WindowInfo(target.hwnd, target.pid, target.process, target.title)
        if window is None:
            self.dashboard.update_game(None)
            self.game_page.set_window(None)
            self._last_game_pid = 0
            self._last_game_integrity = ""
            return
        if window.pid != self._last_game_pid:
            self._last_game_pid = window.pid
            self._last_game_integrity = integrity_label(window.pid)
        self.dashboard.update_game(window, self._last_game_integrity)
        self.game_page.set_window(window)
        if not self._auto_placed:
            try:
                rect = game_window.window_rect(window.hwnd)
            except Exception:  # noqa: BLE001 - window may close mid-refresh
                rect = None
            self.auto_place_on_free_screen(game_rect=rect)

    def refresh_all(self) -> None:
        if hasattr(self, "health_monitor"):
            self.health_monitor.refresh()
        if hasattr(self, "system_monitor"):
            self.system_monitor.refresh()
        self.refresh_game()
        self.statusBar().showMessage("正在刷新状态…", 2000)

    # -- admin ------------------------------------------------------------

    def _update_admin_badges(self) -> None:
        if self.admin:
            self.sidebar_admin.set_status("管理员", "success")
            self.header_admin.set_status("管理员", "success")
        else:
            self.sidebar_admin.set_status("普通权限", "warning")
            self.header_admin.set_status("普通权限", "warning")

    # -- close ------------------------------------------------------------

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.process.is_running:
            QMessageBox.information(self, "Client 正在运行",
                                    "请先点击“停止”或按 Ctrl+F12 停止 Client，再退出 GUI。")
            event.ignore()
            return
        if self.discord is not None:
            self.discord.stop()
        self.hotkeys.unregister()
        self.input_lock.set_enabled(False)
        self.input_lock.stop()
        self.focus_timer.stop()
        try:
            self._persist_settings()
        except Exception:
            pass
        if hasattr(self, "health_monitor"):
            self.health_monitor.stop()
        if hasattr(self, "system_monitor"):
            self.system_monitor.stop()
        if hasattr(self, "keepalive"):
            self.keepalive.stop()
        event.accept()


def self_test() -> int:
    """Headless environment report used by packaging/CI (``--self-test``)."""
    from lumine2_client.gui import environment

    settings = GuiSettings.load()
    spec = environment.WslSpec(settings.wsl_distro, settings.wsl_server_dir,
                               settings.wsl_model_dir)
    results = environment.check_all(settings, spec)
    for item in results:
        hint = f" | 建议：{item.hint}" if item.hint else ""
        print(f"[{item.status:4}] {item.label}: {item.detail}{hint}")
    ok, warn, fail = environment.summarize(results)
    print(f"summary: ok={ok} warn={warn} fail={fail}")
    return 0 if fail == 0 else 1


def main() -> None:
    if "--self-test" in sys.argv:
        raise SystemExit(self_test())
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("Lumine2-SM75-GUI contributors")
    app.setWindowIcon(_brand_icon())
    apply_theme(app)

    def exception_hook(exc_type, exc, tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        print(text, file=sys.stderr)
        QMessageBox.critical(None, APP_NAME, text[-2500:])

    sys.excepthook = exception_hook
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
