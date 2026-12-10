"""Pure-Python helpers behind the desktop panel.

Nothing in this module imports Qt, so command building, log parsing and window
discovery can be tested on a machine without PySide6 installed.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from datetime import datetime
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from lumine2_client import cli, config
from lumine2_client.paths import CLIENT_ROOT
from lumine2_client.gui.settings import GuiSettings


DEFAULT_GAME_TITLES = {
    "genshin_impact_cn": "原神（国服）",
    "genshin_impact_en": "Genshin Impact",
    "cyberpunk_2077_cn": "赛博朋克 2077（中文）",
    "cyberpunk_2077_en": "Cyberpunk 2077",
    "spider_man_2_cn": "漫威蜘蛛侠 2（中文）",
    "spider_man_2_en": "Marvel's Spider-Man 2",
    "other": "其它游戏",
}

_STEP_RE = re.compile(
    r"^\[(?P<timestamp>[^\]]+)\]\s+Step:\s*(?P<step>\d+),\s*"
    r"reasoning=(?P<reasoning>\w+),\s*status=(?P<status>[^,]+),\s*"
    r"Thought:\s*(?P<thought>.*?),\s*Action:\s*(?P<action>.*)$"
)


@dataclass(frozen=True)
class GameInfo:
    name: str
    title: str
    instruction: str
    process_name: str


@dataclass(frozen=True)
class ActionDetails:
    keys: frozenset[str] = frozenset()
    buttons: frozenset[str] = frozenset()
    dx: int = 0
    dy: int = 0
    wheel: int = 0
    slices: int = 0


_MOUSE_BUTTONS = {
    "LMB": "LMB", "LB": "LMB",
    "RMB": "RMB", "RB": "RMB",
    "MB": "MB", "MMB": "MB", "MIDDLE": "MB",
}
_KEY_LABELS = {
    "ESC": "Esc", "ESCAPE": "Esc", "SPACE": "Space", "TAB": "Tab",
    "CTRL": "Ctrl", "CONTROL": "Ctrl", "SHIFT": "Shift", "ALT": "Alt",
    "UP": "↑", "DOWN": "↓", "LEFT": "←", "RIGHT": "→",
}


def normalize_action_key(name: str) -> str | None:
    token = name.strip().upper()
    if not token:
        return None
    if token in _MOUSE_BUTTONS:
        return _MOUSE_BUTTONS[token]
    return _KEY_LABELS.get(token, token)


def parse_action_details(action: str) -> ActionDetails:
    """Split a six-slice model action into visual keyboard/mouse state."""
    raw = action.strip()
    if not raw:
        return ActionDetails()
    try:
        parsed = ast.literal_eval(raw)
    except (SyntaxError, ValueError):
        return ActionDetails()
    if not isinstance(parsed, (list, tuple)):
        return ActionDetails()
    keys: set[str] = set()
    buttons: set[str] = set()
    dx = dy = wheel = 0
    slices = 0
    for item in parsed:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            continue
        slices += 1
        delta, names = item
        if isinstance(delta, (list, tuple)) and len(delta) >= 2:
            try:
                current = (int(delta[0]), int(delta[1]),
                           int(delta[2]) if len(delta) > 2 else 0)
            except (TypeError, ValueError):
                current = (0, 0, 0)
            if current != (0, 0, 0) and (dx, dy, wheel) == (0, 0, 0):
                dx, dy, wheel = current
        if isinstance(names, (list, tuple)):
            for name in names:
                normalized = normalize_action_key(str(name))
                if normalized is None:
                    continue
                if normalized in {"LMB", "RMB", "MB"}:
                    buttons.add(normalized)
                else:
                    keys.add(normalized)
    return ActionDetails(frozenset(keys), frozenset(buttons), dx, dy, wheel, slices)
@dataclass(frozen=True)
class ClientLaunch:
    program: Path
    arguments: list[str]
    environment: dict[str, str]
    working_directory: Path
    execution_path: Path

    @property
    def command_line(self) -> str:
        return subprocess.list2cmdline([str(self.program), *self.arguments])


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    pid: int
    process: str
    title: str


@dataclass(frozen=True)
class StepEvent:
    step: int
    reasoning: bool
    status: str
    thought: str
    action: str
    summary: str
    timestamp: str


@dataclass(frozen=True)
class LogEvent:
    kind: str
    text: str
    step: StepEvent | None = None


def load_games() -> list[GameInfo]:
    """Read prompt names and their CLI defaults from config.json."""
    games = cli.list_games()
    try:
        raw = config.read_config(None, games)
    except (OSError, ValueError):
        raw = {"default_instruction": "推进游戏主线剧情", "games": {}}
    default_instruction = raw.get("default_instruction", "推进游戏主线剧情")
    result: list[GameInfo] = []
    for name in games:
        entry = raw.get("games", {}).get(name, {})
        title = DEFAULT_GAME_TITLES.get(name, name.replace("_", " ").title())
        result.append(GameInfo(
            name=name,
            title=title,
            instruction=entry.get("instruction", default_instruction),
            process_name=entry.get("process_name", ""),
        ))
    return result


def game_info(games: list[GameInfo], name: str) -> GameInfo | None:
    return next((game for game in games if game.name == name), None)


def health_url(server_url: str) -> str:
    """Turn a chat-completions URL or base URL into the matching /health URL."""
    raw = server_url.strip()
    if not raw:
        raise ValueError("Server URL 不能为空")
    if "://" not in raw:
        raw = "http://" + raw
    parts = urlsplit(raw)
    if not parts.scheme or not parts.netloc:
        raise ValueError("Server URL 需要包含主机与端口")
    path = parts.path.rstrip("/")
    for suffix in ("/v1/chat/completions", "/chat/completions"):
        if path.endswith(suffix):
            path = path[: -len(suffix)]
            break
    if path.endswith("/v1"):
        path = path[:-3]
    path = (path + "/health") if path else "/health"
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def fetch_health(server_url: str, timeout: float = 3.0) -> tuple[dict[str, Any], float]:
    """Fetch /health without inheriting system proxy settings."""
    import requests

    url = health_url(server_url)
    started = time.monotonic()
    session = requests.Session()
    session.trust_env = False
    try:
        response = session.get(url, timeout=max(0.5, min(float(timeout), 30.0)))
        response.raise_for_status()
        body = response.json()
    finally:
        session.close()
    if not isinstance(body, dict):
        raise ValueError("/health 返回的不是 JSON 对象")
    return body, (time.monotonic() - started) * 1000.0


CLIENT_EXE_NAME = "Lumine2-client.exe"


def resolve_client_entry(settings: GuiSettings) -> tuple[Path, list[str], Path]:
    """Locate the Client in a source checkout or in the packaged layout.

    Returns ``(program, leading_arguments, working_directory)``. Packaged
    releases ship ``client/Lumine2-client.exe``; source checkouts run
    ``client/run.py`` with the configured interpreter.
    """
    roots = [CLIENT_ROOT, CLIENT_ROOT / "client", CLIENT_ROOT.parent / "client"]
    for root in roots:
        exe = root / CLIENT_EXE_NAME
        if exe.is_file():
            return exe, [], root
    for root in roots:
        run_py = root / "run.py"
        if run_py.is_file():
            return settings.resolved_python(), [str(run_py)], root
    searched = ", ".join(str(root / CLIENT_EXE_NAME) for root in roots)
    raise FileNotFoundError(f"找不到 Client 入口（已查找: {searched}）")


def build_launch(settings: GuiSettings, *, when: datetime | None = None) -> ClientLaunch:
    """Build the exact Client invocation used by the CLI."""
    program, prefix, working_directory = resolve_client_entry(settings)
    instruction = settings.instruction.strip()
    if not instruction:
        raise ValueError("任务指令不能为空")
    execution_dir = settings.resolved_execution_dir()
    execution_dir.mkdir(parents=True, exist_ok=True)
    stamp = (when or datetime.now()).strftime("%Y%m%d_%H%M%S")
    execution_path = execution_dir / f"gui_{stamp}.jsonl"
    if execution_path.exists():
        execution_path = execution_dir / f"gui_{stamp}_{int(time.time() * 1000) % 1000:03d}.jsonl"

    arguments = [
        *prefix,
        "--game", settings.game,
        "--instruction", instruction,
        "--start-delay", f"{settings.start_delay:g}",
        "--max-steps", str(settings.max_steps),
        "--frame-size", settings.frame_size,
        "--monitor-index", str(settings.monitor_index),
        "--execution-data-path", str(execution_path),
    ]
    if settings.process_name.strip():
        arguments.extend(["--process-name", settings.process_name.strip()])

    environment = os.environ.copy()
    environment.update({
        "MODEL_API_URL": settings.server_url.strip(),
        "MODEL_TIMEOUT": str(settings.model_timeout),
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
    })
    if settings.capture_backend == "dxgi":
        environment["LUMINE_CAPTURE_BACKEND"] = "dxgi"
    else:
        environment.pop("LUMINE_CAPTURE_BACKEND", None)
    environment.pop("LUMINE_INPUT_BRIDGE", None)

    return ClientLaunch(
        program=program,
        arguments=arguments,
        environment=environment,
        working_directory=working_directory,
        execution_path=execution_path,
    )


def action_summary(action: str) -> str:
    """Compact a six-slice action list for the UI."""
    raw = action.strip()
    if not raw or raw in {"[]", "()"}:
        return "无动作"
    try:
        parsed = ast.literal_eval(raw)
    except (SyntaxError, ValueError):
        return raw[:120]
    if not isinstance(parsed, (list, tuple)) or not parsed:
        return raw[:120]
    move = None
    keys: list[str] = []
    buttons: list[str] = []
    for item in parsed:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            continue
        delta, names = item
        if move is None and isinstance(delta, (list, tuple)) and len(delta) >= 2:
            dx, dy = int(delta[0]), int(delta[1])
            wheel = int(delta[2]) if len(delta) > 2 else 0
            move = (dx, dy, wheel)
        if isinstance(names, (list, tuple)):
            for name in names:
                normalized = normalize_action_key(str(name))
                if normalized is None:
                    continue
                target = buttons if normalized in {"LMB", "RMB", "MB"} else keys
                if normalized not in target:
                    target.append(normalized)
    parts: list[str] = []
    if move and any(move):
        dx, dy, wheel = move
        parts.append(f"鼠标 {dx:+d},{dy:+d}" + (f" · 滚轮 {wheel:+d}" if wheel else ""))
    if keys:
        parts.append(" ".join(keys))
    if buttons:
        parts.append(" ".join(buttons))
    return " · ".join(parts) if parts else "无动作"


def parse_step_line(line: str) -> StepEvent | None:
    match = _STEP_RE.match(line.strip())
    if not match:
        return None
    action = match.group("action").strip()
    return StepEvent(
        step=int(match.group("step")),
        reasoning=match.group("reasoning").lower() == "true",
        status=match.group("status").strip(),
        thought=match.group("thought").strip(),
        action=action,
        summary=action_summary(action),
        timestamp=match.group("timestamp"),
    )


def parse_log_line(line: str) -> LogEvent:
    step = parse_step_line(line)
    if step is not None:
        return LogEvent("step", line, step)
    lowered = line.lower()
    if any(token in lowered for token in ("traceback", "exception", " error", "failed", "错误")):
        return LogEvent("error", line)
    if any(token in lowered for token in ("stopped.", "model ready", "attached to",
                                          "capture window", "listening")):
        return LogEvent("success", line)
    return LogEvent("info", line)


def list_windows() -> list[WindowInfo]:
    """Visible top-level windows with a title, on Windows."""
    if sys.platform != "win32":
        return []
    try:
        import psutil
        import win32gui
        import win32process
    except ImportError:
        return []
    processes: dict[int, str] = {}
    for process in psutil.process_iter(["pid", "name"]):
        try:
            processes[process.info["pid"]] = process.info["name"] or ""
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    windows: list[WindowInfo] = []

    def collect(hwnd: int, _extra: Any) -> bool:
        if not win32gui.IsWindowVisible(hwnd):
            return True
        title = win32gui.GetWindowText(hwnd).strip()
        if not title:
            return True
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
        except Exception:
            return True
        windows.append(WindowInfo(hwnd, pid, processes.get(pid, ""), title))
        return True

    try:
        win32gui.EnumWindows(collect, None)
    except Exception:
        return []
    return windows


def foreground_window() -> WindowInfo | None:
    if sys.platform != "win32":
        return None
    try:
        import win32gui
        import win32process
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return None
        title = win32gui.GetWindowText(hwnd).strip()
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        return WindowInfo(hwnd, pid, "", title)
    except Exception:
        return None


def find_game_window(process_name: str) -> WindowInfo | None:
    name = process_name.strip().casefold()
    if not name:
        return foreground_window()
    for window in list_windows():
        if window.process.casefold() == name:
            return window
    return None


def integrity_label(pid: int) -> str:
    """Return Low/Medium/High/System for a process token, or an empty string."""
    if sys.platform != "win32" or not pid:
        return ""
    import ctypes
    import ctypes.wintypes as wt

    process_query_limited_information = 0x1000
    token_query = 0x0008
    token_integrity_level = 25

    class SID_AND_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wt.DWORD)]

    class TOKEN_MANDATORY_LABEL(ctypes.Structure):
        _fields_ = [("Label", SID_AND_ATTRIBUTES)]

    kernel32 = ctypes.windll.kernel32
    advapi32 = ctypes.windll.advapi32
    handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
    if not handle:
        return ""
    try:
        token = wt.HANDLE()
        if not advapi32.OpenProcessToken(handle, token_query, ctypes.byref(token)):
            return ""
        try:
            size = wt.DWORD(0)
            advapi32.GetTokenInformation(token, token_integrity_level, None, 0,
                                         ctypes.byref(size))
            buffer = ctypes.create_string_buffer(size.value)
            if not advapi32.GetTokenInformation(token, token_integrity_level, buffer, size,
                                               ctypes.byref(size)):
                return ""
            label = ctypes.cast(buffer, ctypes.POINTER(TOKEN_MANDATORY_LABEL)).contents
            sid = label.Label.Sid
            auth_count = ctypes.cast(sid, ctypes.POINTER(ctypes.c_ubyte))[5]
            rid = ctypes.cast(sid, ctypes.POINTER(ctypes.c_ulong))[2 + auth_count]
            return {0x1000: "Low", 0x2000: "Medium", 0x3000: "High",
                    0x4000: "System"}.get(rid, "")
        finally:
            kernel32.CloseHandle(token)
    finally:
        kernel32.CloseHandle(handle)


def is_admin() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False
