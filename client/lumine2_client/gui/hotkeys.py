"""Global hotkeys and pause/resume for the managed client process.

Ctrl+F12 pauses or resumes the client (and releases the input lock); Ctrl+F11
stops it.  RegisterHotKey is used when Windows allows it, with a polling
fallback so the shortcut still works if another app owns the combination.
"""
from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QTimer, Signal

MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
VK_F11, VK_F12 = 0x7A, 0x7B
WM_HOTKEY = 0x0312
PROCESS_SUSPEND_RESUME = 0x0800

HOTKEY_PAUSE = 1
HOTKEY_STOP = 2


def suspend_process(pid: int) -> bool:
    """Suspend every thread of ``pid`` (Windows only)."""
    if sys.platform != "win32" or not pid:
        return False
    kernel32 = ctypes.windll.kernel32
    ntdll = ctypes.windll.ntdll
    handle = kernel32.OpenProcess(PROCESS_SUSPEND_RESUME, False, int(pid))
    if not handle:
        return False
    try:
        return ntdll.NtSuspendProcess(handle) == 0
    finally:
        kernel32.CloseHandle(handle)


def resume_process(pid: int) -> bool:
    """Resume every thread of ``pid`` (Windows only)."""
    if sys.platform != "win32" or not pid:
        return False
    kernel32 = ctypes.windll.kernel32
    ntdll = ctypes.windll.ntdll
    handle = kernel32.OpenProcess(PROCESS_SUSPEND_RESUME, False, int(pid))
    if not handle:
        return False
    try:
        return ntdll.NtResumeProcess(handle) == 0
    finally:
        kernel32.CloseHandle(handle)


def _pressed(vk: int) -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


class _MessageFilter(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self._callback = callback

    def nativeEventFilter(self, event_type, message):  # noqa: N802 - Qt API
        try:
            if event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                from ctypes import wintypes

                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY:
                    self._callback(int(msg.wParam))
                    return True, 0
        except Exception:  # noqa: BLE001 - never break the Qt event loop
            pass
        return False, 0


class GlobalHotkeys(QObject):
    """Register Ctrl+F12 (pause) and Ctrl+F11 (stop)."""

    pause_toggled = Signal()
    stop_requested = Signal()
    state_changed = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._filter: _MessageFilter | None = None
        self._registered = False
        self._timer: QTimer | None = None
        self._edges = {VK_F12: False, VK_F11: False}
        self.last_error = ""

    @property
    def registered(self) -> bool:
        return self._registered

    def _dispatch(self, hotkey_id: int) -> None:
        if hotkey_id == HOTKEY_PAUSE:
            self.pause_toggled.emit()
        elif hotkey_id == HOTKEY_STOP:
            self.stop_requested.emit()

    def register(self) -> bool:
        if sys.platform != "win32":
            self.last_error = "仅 Windows 支持全局热键"
            return False
        if self._registered:
            return True
        from PySide6.QtWidgets import QApplication

        user32 = ctypes.windll.user32
        ok_pause = user32.RegisterHotKey(None, HOTKEY_PAUSE, MOD_CONTROL | MOD_NOREPEAT, VK_F12)
        ok_stop = user32.RegisterHotKey(None, HOTKEY_STOP, MOD_CONTROL | MOD_NOREPEAT, VK_F11)
        self._registered = bool(ok_pause)
        if self._registered:
            self._filter = _MessageFilter(self._dispatch)
            QApplication.instance().installNativeEventFilter(self._filter)
            self.state_changed.emit("Ctrl+F12 暂停/继续 · Ctrl+F11 停止")
            if not ok_stop:
                self.state_changed.emit("Ctrl+F12 暂停/继续 · Ctrl+F11 被占用")
            return True
        self.last_error = "RegisterHotKey 失败，改用轮询"
        self._start_polling()
        return False

    def _start_polling(self) -> None:
        if self._timer is not None:
            return
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._poll)
        self._timer.start()
        self.state_changed.emit("Ctrl+F12 暂停/继续（轮询模式）")

    def _poll(self) -> None:
        for vk, hotkey in ((VK_F12, HOTKEY_PAUSE), (VK_F11, HOTKEY_STOP)):
            down = _pressed(vk) and _pressed(0x11)
            if down and not self._edges[vk]:
                self._dispatch(hotkey)
            self._edges[vk] = down

    def unregister(self) -> None:
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        if self._filter is not None:
            from PySide6.QtWidgets import QApplication

            QApplication.instance().removeNativeEventFilter(self._filter)
            self._filter = None
        if sys.platform == "win32" and self._registered:
            user32 = ctypes.windll.user32
            user32.UnregisterHotKey(None, HOTKEY_PAUSE)
            user32.UnregisterHotKey(None, HOTKEY_STOP)
        self._registered = False
