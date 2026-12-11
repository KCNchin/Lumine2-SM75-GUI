"""Qt-side workers: health polling and a non-blocking client process."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal

from lumine2_client.gui.controller import ClientLaunch, fetch_health
from lumine2_client.gui import environment, server_env
from lumine2_client.gui.environment import SERVICE_NAME, WSL_EXE, WslSpec
from lumine2_client.gui.settings import GuiSettings


CREATE_NO_WINDOW = 0x08000000


def decode_client_line(raw: bytes) -> str:
    """Decode one line of client output.

    Current clients print UTF-8 (the CLI reconfigures stdio). Older builds or
    console hosts can still emit the Windows ANSI code page, so fall back to GBK
    when UTF-8 produces replacement characters and GBK decodes cleanly.
    """
    payload = raw.rstrip(b"\r\n")
    if not payload:
        return ""
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError:
        return payload.decode("gbk", errors="replace")
    if "\ufffd" in text:
        try:
            alternative = payload.decode("gbk")
        except UnicodeDecodeError:
            return text
        if "\ufffd" not in alternative:
            return alternative
    return text
WSL_DISTRO = os.environ.get("LUMINE_WSL_DISTRO", "Ubuntu-24.04")


class WslKeepalive(QObject):
    """Hold one hidden WSL session so the distro is not torn down when idle.

    WSL2 stops the whole distro once the last session exits, which also stops the
    enabled ``lumine2-server`` systemd unit. A hidden ``sleep infinity`` keeps the
    VM alive while the GUI is open; systemd starts the model service on boot.
    """

    def __init__(self, distro: str | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._distro = distro or WSL_DISTRO
        self._process: subprocess.Popen | None = None

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def ensure(self) -> bool:
        """Start the keepalive session if it is not running. Never raises."""
        if sys.platform != "win32":
            return False
        if self.running:
            return True
        try:
            self._process = subprocess.Popen(
                ["wsl.exe", "-d", self._distro, "--", "sleep", "infinity"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
        except OSError:
            self._process = None
            return False
        return True

    def stop(self) -> None:
        process, self._process = self._process, None
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()


class ServerController(QObject):
    """Start/stop the WSL systemd unit that serves the model."""

    finished = Signal(bool, str)
    output = Signal(str)
    state_changed = Signal(str)

    def __init__(self, settings: GuiSettings, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._busy = False

    def set_settings(self, settings: GuiSettings) -> None:
        self._settings = settings

    @property
    def busy(self) -> bool:
        return self._busy

    def _unit_command(self, verb: str) -> list[str]:
        return [WSL_EXE, "-d", self._settings.wsl_distro, "-u", "root",
                "--", "systemctl", verb, SERVICE_NAME]

    def start_service(self) -> None:
        self._run("starting", self._unit_command("start"), "模型服务已启动")

    def stop_service(self) -> None:
        self._run("stopping", self._unit_command("stop"), "模型服务已停止")

    def apply_environment(self, env: dict, reasoning: bool | None = None) -> None:
        """Write the drop-in; a reasoning toggle rebuilds the unit ExecStart."""
        if self._busy:
            return
        self._busy = True
        self.state_changed.emit("applying")

        def worker() -> None:
            distro = self._settings.wsl_distro
            try:
                exec_start = None
                if reasoning is not None:
                    code, output = environment.run(
                        server_env.exec_start_command(distro), timeout=45)
                    if code != 0:
                        self.finished.emit(False, output[-400:] or f"exit {code}")
                        return
                    exec_start = server_env.parse_exec_start(output)
                command = server_env.apply_command(
                    distro, env, reasoning=reasoning, exec_start=exec_start)
            except ValueError as exc:
                self.finished.emit(False, str(exc))
                return
            code, output = environment.run(command, timeout=240)
            if output:
                self.output.emit(output)
            self.finished.emit(code == 0,
                               "模型参数已应用，服务重启中" if code == 0
                               else (output[-400:] or f"exit {code}"))

        threading.Thread(target=self._guarded(worker), name="server-env", daemon=True).start()

    def _guarded(self, worker):
        def run() -> None:
            try:
                worker()
            finally:
                self._busy = False
        return run

    def reset_environment(self) -> None:
        self._run("applying", server_env.reset_command(self._settings.wsl_distro),
                  "已恢复默认参数，服务重启中")

    def _run(self, state: str, command: list[str], success: str) -> None:
        if self._busy:
            return
        self._busy = True
        self.state_changed.emit(state)

        def worker() -> None:
            code, output = environment.run(command, timeout=180)
            self._busy = False
            if output:
                self.output.emit(output)
            self.finished.emit(code == 0,
                               success if code == 0 else (output[-400:] or f"exit {code}"))

        threading.Thread(target=worker, name="gui-wsl-service", daemon=True).start()


class HealthMonitor(QObject):
    """Poll /health without blocking the UI thread."""

    health_ready = Signal(dict, float)
    health_error = Signal(str)

    def __init__(self, settings: GuiSettings, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._busy = False
        self._closed = False
        self.set_interval(settings.poll_interval_ms)

    def set_interval(self, milliseconds: int) -> None:
        self._timer.setInterval(max(250, int(milliseconds)))

    def start(self) -> None:
        self._timer.start()
        self.refresh()

    def stop(self) -> None:
        self._closed = True
        self._timer.stop()

    def set_settings(self, settings: GuiSettings) -> None:
        self._settings = settings
        self.set_interval(settings.poll_interval_ms)

    def refresh(self) -> None:
        if self._closed or self._busy:
            return
        self._busy = True
        url = self._settings.server_url
        timeout = min(3.0, max(0.8, self._settings.model_timeout / 100.0))

        def worker() -> None:
            try:
                data, latency = fetch_health(url, timeout)
            except Exception as exc:  # network errors are expected while the server is down
                if not self._closed:
                    self.health_error.emit(str(exc))
            else:
                if not self._closed:
                    self.health_ready.emit(data, latency)
            finally:
                self._busy = False

        threading.Thread(target=worker, name="gui-health", daemon=True).start()


class ProcessController(QObject):
    """Run run.py with piped output and no extra console window."""

    started = Signal(int)
    output = Signal(str)
    finished = Signal(int)
    state_changed = Signal(str)
    error = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None
        self._stopping = False
        self._launch: ClientLaunch | None = None

    @property
    def is_running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    @property
    def pid(self) -> int:
        return self._process.pid if self._process is not None else 0

    @property
    def execution_path(self):
        return self._launch.execution_path if self._launch is not None else None

    def start(self, launch: ClientLaunch) -> bool:
        if self.is_running:
            self.error.emit("Client 已在运行")
            return False
        self._launch = launch
        self._stopping = False
        flags = CREATE_NO_WINDOW if sys.platform == "win32" else 0
        try:
            self._process = subprocess.Popen(
                [str(launch.program), *launch.arguments],
                cwd=str(launch.working_directory),
                env=launch.environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                bufsize=0,
                creationflags=flags,
            )
        except OSError as exc:
            self._process = None
            self.error.emit(f"启动 Client 失败: {exc}")
            self.state_changed.emit("stopped")
            return False
        self.started.emit(self._process.pid)
        self.state_changed.emit("running")
        self._reader = threading.Thread(target=self._read_output, name="gui-client-output",
                                        daemon=True)
        self._reader.start()
        return True

    def _read_output(self) -> None:
        process = self._process
        if process is None or process.stdout is None:
            return
        try:
            for raw in process.stdout:
                self.output.emit(decode_client_line(raw))
        finally:
            code = process.wait()
            self._stopping = False
            self.state_changed.emit("stopped")
            self.finished.emit(int(code))

    def stop(self) -> None:
        process = self._process
        if process is None or process.poll() is not None:
            return
        self._stopping = True
        self.state_changed.emit("stopping")
        threading.Thread(target=self._request_stop, name="gui-client-stop", daemon=True).start()

    def _request_stop(self) -> None:
        # The client's global Ctrl+F12 handler releases every held key; use it
        # before falling back to process termination.
        try:
            from lumine2_client.env.windows_input import set_key
            set_key("ctrl", True)
            time.sleep(0.2)
            set_key("f12", True)
            time.sleep(0.6)
            set_key("f12", False)
            set_key("ctrl", False)
        except Exception:
            pass
        deadline = time.monotonic() + 2.5
        while time.monotonic() < deadline:
            if self._process is None or self._process.poll() is not None:
                return
            time.sleep(0.1)
        process = self._process
        if process is None or process.poll() is not None:
            return
        try:
            process.terminate()
        except OSError:
            pass
        try:
            process.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except OSError:
                pass

    def shutdown(self) -> None:
        process = self._process
        if process is not None and process.poll() is None:
            try:
                process.kill()
            except OSError:
                pass


class SystemMonitor(QObject):
    """Sample CPU/RAM/GPU metrics in a worker thread for the performance page."""

    metrics_ready = Signal(object)

    def __init__(self, interval_ms: int = 1500, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.setInterval(max(750, int(interval_ms)))
        self._busy = False
        self._closed = False

    def start(self) -> None:
        self._timer.start()
        self.refresh()

    def stop(self) -> None:
        self._closed = True
        self._timer.stop()

    def set_interval(self, milliseconds: int) -> None:
        self._timer.setInterval(max(750, int(milliseconds)))

    def refresh(self) -> None:
        if self._closed or self._busy:
            return
        self._busy = True

        def worker() -> None:
            try:
                from lumine2_client.gui.system_metrics import collect_system_metrics
                snapshot = collect_system_metrics()
            except Exception:
                return
            finally:
                self._busy = False
            if not self._closed:
                self.metrics_ready.emit(snapshot)

        threading.Thread(target=worker, name="gui-metrics", daemon=True).start()
