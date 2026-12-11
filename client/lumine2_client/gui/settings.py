"""Persistent desktop-panel settings.

Kept separate from ``config.json`` so the GUI cannot accidentally rewrite the
CLI's game defaults.  The file lives next to the client checkout and is safe to
delete; missing or malformed values fall back to defaults.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
import json
import os
from pathlib import Path
import sys
from typing import Any

from lumine2_client.paths import CLIENT_ROOT


SETTINGS_PATH = CLIENT_ROOT / "gui_settings.json"
DEFAULT_SERVER_URL = "http://127.0.0.1:8000/v1/chat/completions"
CAPTURE_BACKENDS = ("wgc", "dxgi")
FRAME_SIZES = ("1280x720", "960x540", "864x480", "640x360", "auto")


def _as_bool(value: Any, fallback: bool) -> bool:
    return value if isinstance(value, bool) else fallback


def _as_int(value: Any, fallback: int, minimum: int = 0, maximum: int = 10**9) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return fallback
    return max(minimum, min(maximum, int(value)))


def _as_float(value: Any, fallback: float, minimum: float = 0.0,
              maximum: float = 10**9) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return fallback
    return max(minimum, min(maximum, float(value)))


def _as_text(value: Any, fallback: str) -> str:
    return value.strip() if isinstance(value, str) and value.strip() else fallback


@dataclass
class GuiSettings:
    """All mutable GUI preferences."""

    server_url: str = DEFAULT_SERVER_URL
    model_timeout: int = 300
    game: str = "genshin_impact_cn"
    process_name: str = "GenshinImpact.exe"
    window_title: str = ""
    instruction: str = "向前走，探索周围环境"
    start_delay: float = 6.0
    frame_size: str = "1280x720"
    monitor_index: int = 1
    max_steps: int = 0
    capture_backend: str = "wgc"
    execution_dir: str = "execution_data"
    python_path: str = ""
    psexec_path: str = ""
    poll_interval_ms: int = 2000
    auto_scroll: bool = True
    window_width: int = 1280
    window_height: int = 940
    wsl_distro: str = "Ubuntu-24.04"
    wsl_server_dir: str = "~/Lumine2/server"
    wsl_model_dir: str = "~/model/Lumine2"
    server_env: dict = field(default_factory=dict)
    reasoning: bool = True
    focus_lock: bool = False
    input_lock: bool = False
    discord_enabled: bool = False
    discord_token: str = ""
    discord_channel: str = ""
    discord_owner: str = ""
    auto_place_window: bool = True

    @classmethod
    def load(cls, path: Path | None = None) -> "GuiSettings":
        defaults = cls()
        target = Path(path) if path is not None else SETTINGS_PATH
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return defaults
        if not isinstance(raw, dict):
            return defaults
        backend = str(raw.get("capture_backend", defaults.capture_backend)).lower()
        if backend not in CAPTURE_BACKENDS:
            backend = defaults.capture_backend
        frame_size = str(raw.get("frame_size", defaults.frame_size))
        if frame_size not in FRAME_SIZES:
            frame_size = defaults.frame_size
        return cls(
            server_url=_as_text(raw.get("server_url"), defaults.server_url),
            model_timeout=_as_int(raw.get("model_timeout"), defaults.model_timeout, 1, 3600),
            game=_as_text(raw.get("game"), defaults.game),
            process_name=_as_text(raw.get("process_name"), defaults.process_name),
            window_title=str(raw.get("window_title") or ""),
            instruction=_as_text(raw.get("instruction"), defaults.instruction),
            start_delay=_as_float(raw.get("start_delay"), defaults.start_delay, 0.0, 120.0),
            frame_size=frame_size,
            monitor_index=_as_int(raw.get("monitor_index"), defaults.monitor_index, 1, 16),
            max_steps=_as_int(raw.get("max_steps"), defaults.max_steps, 0, 10**9),
            capture_backend=backend,
            execution_dir=_as_text(raw.get("execution_dir"), defaults.execution_dir),
            python_path=str(raw.get("python_path") or ""),
            psexec_path=str(raw.get("psexec_path") or ""),
            poll_interval_ms=_as_int(raw.get("poll_interval_ms"), defaults.poll_interval_ms,
                                     250, 60000),
            auto_scroll=_as_bool(raw.get("auto_scroll"), defaults.auto_scroll),
            window_width=_as_int(raw.get("window_width"), defaults.window_width, 900, 10000),
            window_height=_as_int(raw.get("window_height"), defaults.window_height, 600, 10000),
            wsl_distro=_as_text(raw.get("wsl_distro"), defaults.wsl_distro),
            wsl_server_dir=_as_text(raw.get("wsl_server_dir"), defaults.wsl_server_dir),
            wsl_model_dir=_as_text(raw.get("wsl_model_dir"), defaults.wsl_model_dir),
            server_env={str(k): str(v) for k, v in raw.get("server_env", {}).items()}
            if isinstance(raw.get("server_env"), dict) else {},
            reasoning=_as_bool(raw.get("reasoning"), defaults.reasoning),
            focus_lock=_as_bool(raw.get("focus_lock"), defaults.focus_lock),
            input_lock=_as_bool(raw.get("input_lock"), defaults.input_lock),
            discord_enabled=_as_bool(raw.get("discord_enabled"), defaults.discord_enabled),
            discord_token=str(raw.get("discord_token") or ""),
            discord_channel=str(raw.get("discord_channel") or ""),
            discord_owner=str(raw.get("discord_owner") or ""),
            auto_place_window=_as_bool(raw.get("auto_place_window"), defaults.auto_place_window),
        )

    def save(self, path: Path | None = None) -> Path:
        target = Path(path) if path is not None else SETTINGS_PATH
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n"
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_text(payload, encoding="utf-8")
        os.replace(temporary, target)
        return target

    def copy(self, **changes: Any) -> "GuiSettings":
        return replace(self, **changes)

    def resolved_python(self) -> Path:
        """Return an existing Python interpreter for the client."""
        candidates: list[Path] = []
        if self.python_path:
            candidates.append(Path(self.python_path))
        candidates.append(CLIENT_ROOT / ".venv" / "Scripts" / "python.exe")
        candidates.append(Path(sys.executable))
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        return Path(sys.executable)

    def resolved_execution_dir(self) -> Path:
        path = Path(self.execution_dir)
        return path if path.is_absolute() else CLIENT_ROOT / path
