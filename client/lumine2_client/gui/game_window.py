"""Any game window: enumerate, match, focus and keep it in front.

The GUI can pick a window that is not in ``config.json``: the list is built
from every visible top-level window, so unknown launchers and private-server
clients work as long as they expose a normal Windows window.
"""
from __future__ import annotations

from dataclasses import dataclass
import sys


# (game id, label, process) for the two official Genshin services.
GENSHIN_PRESETS = (
    ("genshin_impact_cn", "原神（国服）", "YuanShen.exe"),
    ("genshin_impact_en", "Genshin Impact（国际服）", "GenshinImpact.exe"),
)


@dataclass(frozen=True)
class WindowTarget:
    hwnd: int
    pid: int
    process: str
    title: str

    def label(self) -> str:
        return f"{self.title[:48]} · {self.process} (pid {self.pid})"


def _require_windows() -> None:
    if sys.platform != "win32":
        raise RuntimeError("窗口枚举只在 Windows 上可用")


def list_windows() -> list[WindowTarget]:
    """Visible top-level windows with a title, sorted by title."""
    _require_windows()
    import psutil
    import win32gui
    import win32process

    found: list[WindowTarget] = []
    seen: set[int] = set()

    def collect(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or hwnd in seen:
            return True
        title = (win32gui.GetWindowText(hwnd) or "").strip()
        if not title:
            return True
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if not pid:
            return True
        try:
            name = psutil.Process(pid).name() or ""
        except (psutil.Error, OSError):
            name = ""
        seen.add(hwnd)
        found.append(WindowTarget(int(hwnd), int(pid), name, title))
        return True

    win32gui.EnumWindows(collect, None)
    return sorted(found, key=lambda item: item.title.casefold())


def match_process(targets: list[WindowTarget], process_name: str) -> WindowTarget | None:
    key = (process_name or "").strip().casefold()
    if not key:
        return None
    for target in targets:
        if target.process.casefold() == key:
            return target
    return None


def match_title(targets: list[WindowTarget], title_hint: str) -> WindowTarget | None:
    hint = (title_hint or "").strip().casefold()
    if not hint:
        return None
    for target in targets:
        if hint in target.title.casefold():
            return target
    return None


def choose(targets: list[WindowTarget], process_name: str,
           title_hint: str = "") -> WindowTarget | None:
    """Exact process match first, then a substring match on the window title."""
    return match_process(targets, process_name) or match_title(targets, title_hint)


def resolve(process_name: str, title_hint: str = "") -> WindowTarget | None:
    return choose(list_windows(), process_name, title_hint)


def foreground_pid() -> int:
    _require_windows()
    import win32gui
    import win32process

    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        return 0
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    return int(pid)


def focus(target: WindowTarget) -> str:
    """Bring ``target`` to the foreground; return an error message or ""."""
    _require_windows()
    import win32con
    import win32gui

    if not win32gui.IsWindow(target.hwnd):
        return "窗口已关闭"
    if win32gui.IsIconic(target.hwnd):
        win32gui.ShowWindow(target.hwnd, win32con.SW_RESTORE)
    try:
        win32gui.SetForegroundWindow(target.hwnd)
    except Exception as exc:  # pywintypes.error without importing it
        return f"{type(exc).__name__}: {exc}"
    return ""


def keep_focus(target: WindowTarget) -> str:
    """Re-assert focus only when another window stole it."""
    if foreground_pid() == target.pid:
        return ""
    return focus(target)


def window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """Client window rectangle ``(x, y, w, h)`` or ``None`` if it is gone."""
    _require_windows()
    import win32gui

    if not win32gui.IsWindow(hwnd):
        return None
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    if right <= left or bottom <= top:
        return None
    return int(left), int(top), int(right - left), int(bottom - top)
