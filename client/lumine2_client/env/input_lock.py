"""Swallow keyboard and mouse while the chosen game window is in front.

Only low-level input is intercepted, and only when the locked window owns the
foreground.  Ctrl+F12 always passes so the user can never be trapped, and
Alt+Tab / Ctrl+Esc / Alt+F4 / the Windows keys stay usable.
"""
from __future__ import annotations

import ctypes
import sys
import threading

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14
WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101
WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0104, 0x0105
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0201, 0x0202
WM_RBUTTONDOWN, WM_RBUTTONUP = 0x0204, 0x0205
WM_MBUTTONDOWN, WM_MBUTTONUP = 0x0207, 0x0208
WM_MOUSEWHEEL = 0x020A
WM_XBUTTONDOWN, WM_XBUTTONUP = 0x020B, 0x020C

VK_TAB, VK_ESCAPE, VK_F4, VK_F12 = 0x09, 0x1B, 0x73, 0x7B
VK_CONTROL, VK_MENU = 0x11, 0x12
VK_LWIN, VK_RWIN = 0x5B, 0x5C


def should_block_key(vk: int, *, alt: bool, ctrl: bool,
                     locked: bool, foreground_is_target: bool) -> bool:
    """Pure policy: True means the hook swallows the key."""
    if not (locked and foreground_is_target):
        return False
    if vk == VK_F12:            # release chord, never swallow
        return False
    if vk in (VK_LWIN, VK_RWIN):
        return False
    if vk == VK_TAB and alt:
        return False
    if vk == VK_ESCAPE and ctrl:
        return False
    if vk == VK_F4 and alt:
        return False
    return True


def should_block_mouse(message: int, *, locked: bool,
                       foreground_is_target: bool) -> bool:
    """Mouse movement and button release pass; presses and wheels are blocked."""
    if not (locked and foreground_is_target):
        return False
    if message == WM_MOUSEMOVE:
        return False
    if message in (WM_LBUTTONUP, WM_RBUTTONUP, WM_MBUTTONUP, WM_XBUTTONUP):
        return False
    return message in (WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN,
                       WM_XBUTTONDOWN, WM_MOUSEWHEEL)


class InputLock:
    """Install WH_KEYBOARD_LL / WH_MOUSE_LL hooks on their own thread."""

    def __init__(self, target_pid_getter):
        self._target_pid = target_pid_getter
        self._enabled = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.blocks = 0

    @property
    def enabled(self) -> bool:
        return self._enabled.is_set()

    def set_enabled(self, value: bool) -> None:
        if value:
            self._enabled.set()
        else:
            self._enabled.clear()

    def start(self) -> None:
        if sys.platform != "win32" or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="input-lock", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._enabled.clear()
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    # -- hook thread ------------------------------------------------------

    def _foreground_is_target(self) -> bool:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value) == int(self._target_pid() or 0)

    def _run(self) -> None:
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        LRESULT = ctypes.c_ssize_t
        HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

        class KBDLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_size_t)]

        class MSLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_size_t)]

        def keyboard_proc(code, wparam, lparam):
            if code >= 0 and self.enabled and self._foreground_is_target():
                info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                alt = bool(user32.GetAsyncKeyState(VK_MENU) & 0x8000)
                ctrl = bool(user32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
                if should_block_key(int(info.vkCode), alt=alt, ctrl=ctrl, locked=True,
                                    foreground_is_target=True):
                    self.blocks += 1
                    return 1
            return user32.CallNextHookEx(None, code, wparam, lparam)

        def mouse_proc(code, wparam, lparam):
            if code >= 0 and self.enabled and self._foreground_is_target():
                if should_block_mouse(int(wparam), locked=True, foreground_is_target=True):
                    self.blocks += 1
                    return 1
            return user32.CallNextHookEx(None, code, wparam, lparam)

        keyboard_cb, mouse_cb = HOOKPROC(keyboard_proc), HOOKPROC(mouse_proc)
        hooks = [
            user32.SetWindowsHookExW(WH_KEYBOARD_LL, keyboard_cb, kernel32.GetModuleHandleW(None), 0),
            user32.SetWindowsHookExW(WH_MOUSE_LL, mouse_cb, kernel32.GetModuleHandleW(None), 0),
        ]
        try:
            message = wintypes.MSG()
            while not self._stop.is_set():
                while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                    user32.TranslateMessage(ctypes.byref(message))
                    user32.DispatchMessageW(ctypes.byref(message))
                self._stop.wait(0.01)
        finally:
            for hook in hooks:
                if hook:
                    user32.UnhookWindowsHookEx(hook)
