"""Environment probes for the desktop panel.

Everything here is plain Python so it can be unit-tested without Qt: the GUI
only renders the returned :class:`CheckResult` values.

Checks answer the question the panel must answer before a run starts:

* is WSL installed and is the expected distro registered?
* does the distro contain this project's server checkout, its virtualenv and
  the model directory?
* can the distro see a CUDA GPU?
* is the systemd unit installed/enabled/active, and does ``/health`` answer?

No check writes anything; missing pieces produce a ``fail``/``warn`` with a
concrete hint instead of raising.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import sys

from lumine2_client.gui.controller import fetch_health

OK = "ok"
WARN = "warn"
FAIL = "fail"
SKIP = "skip"

WSL_EXE = "wsl.exe"
SERVICE_NAME = "lumine2-server"


@dataclass(frozen=True)
class CheckResult:
    key: str
    label: str
    status: str
    detail: str
    hint: str = ""

    @property
    def symbol(self) -> str:
        return {"ok": "✅", "warn": "⚠", "fail": "❌", "skip": "—"}.get(self.status, "—")


@dataclass(frozen=True)
class WslSpec:
    """How to reach the Linux side of this project."""

    distro: str = "Ubuntu-24.04"
    server_dir: str = "~/Lumine2/server"
    model_dir: str = "~/model/Lumine2"

    def shell(self, command: str) -> list[str]:
        """Run ``command`` in the distro through a login shell (expands ~)."""
        return [WSL_EXE, "-d", self.distro, "--", "bash", "-lc", command]


def run(command: list[str], timeout: float = 25.0) -> tuple[int, str]:
    """Run a command and return (returncode, combined output). Never raises."""
    try:
        completed = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout,
            encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except FileNotFoundError:
        return 127, f"{command[0]} not found"
    except subprocess.TimeoutExpired:
        return 124, f"timeout after {timeout:g}s: {' '.join(command[:4])}"
    except OSError as exc:
        return 126, f"{type(exc).__name__}: {exc}"
    output = (completed.stdout or "") + (completed.stderr or "")
    return completed.returncode, output.strip()


def list_distros(timeout: float = 15.0) -> tuple[list[str], str]:
    """Registered WSL distributions, decoded from UTF-16LE output."""
    if sys.platform != "win32":
        return [], "not running on Windows"
    command = [WSL_EXE, "-l", "-q"]
    try:
        completed = subprocess.run(command, capture_output=True, timeout=timeout,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [], f"{type(exc).__name__}: {exc}"
    text = completed.stdout.decode("utf-16-le", errors="ignore")
    names = [line.strip().strip("\x00") for line in text.splitlines()]
    return [name for name in names if name], ""


def _short(output: str, limit: int = 160) -> str:
    lines = [line.strip() for line in (output or "").splitlines() if line.strip()]
    text = "; ".join(lines[:2]) if lines else "无输出"
    return text[:limit]


def check_wsl(spec: WslSpec) -> CheckResult:
    if sys.platform != "win32":
        return CheckResult("wsl", "WSL2", SKIP, "非 Windows 平台", "")
    if shutil.which(WSL_EXE) is None:
        return CheckResult("wsl", "WSL2", FAIL, "找不到 wsl.exe",
                           "以管理员运行 `wsl --install` 并重启")
    distros, error = list_distros()
    if not distros:
        return CheckResult("wsl", "WSL2", FAIL, f"没有已注册的发行版（{error or '空列表'}）",
                           "`wsl --install -d Ubuntu-24.04`")
    return CheckResult("wsl", "WSL2", OK, f"已注册 {len(distros)} 个发行版")


def check_distro(spec: WslSpec, distros: list[str] | None = None) -> CheckResult:
    if distros is None:
        distros, _ = list_distros()
    if spec.distro in distros:
        return CheckResult("distro", "Linux 发行版", OK, spec.distro)
    installed = ", ".join(distros) or "无"
    return CheckResult("distro", "Linux 发行版", FAIL,
                       f"未找到 {spec.distro}（已安装：{installed}）",
                       f"`wsl --install -d {spec.distro}`，或在设置里改成已有发行版")


def check_server_tree(spec: WslSpec) -> CheckResult:
    code, output = run(spec.shell(
        f'test -f "{spec.server_dir}/sash/server.py" && echo present || echo missing'))
    if "present" in output:
        return CheckResult("server", "Server 源码", OK, spec.server_dir)
    return CheckResult("server", "Server 源码", FAIL,
                       f"{spec.server_dir} 缺少 sash/server.py（{_short(output)}）",
                       "把本仓库 server/ 复制到该目录，或在设置里改路径")


def check_venv(spec: WslSpec) -> CheckResult:
    code, output = run(spec.shell(
        f'test -x "{spec.server_dir}/.venv/bin/python" && echo present || echo missing'))
    if "present" in output:
        return CheckResult("venv", "Server venv", OK, f"{spec.server_dir}/.venv")
    return CheckResult("venv", "Server venv", FAIL, "缺少 .venv/bin/python",
                       "在发行版内运行 packaging/install_server.sh 安装依赖")


def check_model(spec: WslSpec) -> CheckResult:
    code, output = run(spec.shell(
        f'if [ -f "{spec.model_dir}/config.json" ]; then '
        f'du -sh "{spec.model_dir}" 2>/dev/null | cut -f1; else echo missing; fi'))
    if "missing" in output or not output:
        return CheckResult("model", "模型权重", FAIL, f"{spec.model_dir} 不存在或不完整",
                           "从 Hugging Face 下载 Lumine2 权重到该目录")
    return CheckResult("model", "模型权重", OK, f"{spec.model_dir} · {_short(output, 40)}")


def check_gpu(spec: WslSpec) -> CheckResult:
    code, output = run(spec.shell("nvidia-smi -L 2>&1 | head -4"))
    if code != 0 or "GPU" not in output:
        return CheckResult("gpu", "CUDA GPU", FAIL, _short(output),
                           "确认 Windows 驱动正常；切换 SLI/驱动后执行 `wsl --shutdown`")
    gpus = [line for line in output.splitlines() if line.startswith("GPU")]
    return CheckResult("gpu", "CUDA GPU", OK, f"{len(gpus)} 张：" + " / ".join(
        line.split("(")[0].strip() for line in gpus))


def check_service(spec: WslSpec) -> CheckResult:
    code, output = run(spec.shell(
        f'systemctl is-enabled {SERVICE_NAME} 2>/dev/null; '
        f'systemctl is-active {SERVICE_NAME} 2>/dev/null'), timeout=20)
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    enabled = "enabled" in lines
    active = "active" in lines
    if active:
        return CheckResult("service", "systemd 服务", OK,
                           f"{SERVICE_NAME} 运行中" + ("" if enabled else "（未设置开机自启）"))
    if enabled:
        return CheckResult("service", "systemd 服务", WARN, f"{SERVICE_NAME} 已启用但未运行",
                           "点击“启动模型服务”，或在发行版执行 systemctl start")
    return CheckResult("service", "systemd 服务", FAIL, f"{SERVICE_NAME} 未安装",
                       "运行 packaging/install_server.sh 注册服务")


def check_health(server_url: str, timeout: float = 3.0) -> CheckResult:
    try:
        data, latency = fetch_health(server_url, timeout)
    except Exception as exc:  # noqa: BLE001 - offline is a normal state
        return CheckResult("health", "模型 /health", FAIL, f"{type(exc).__name__}: {exc}"[:160],
                           "启动模型服务后重试")
    arch = data.get("arch_name", "?")
    tp = data.get("tp_size", "?")
    max_len = data.get("max_len", "?")
    return CheckResult("health", "模型 /health", OK,
                       f"{latency:.0f} ms · arch={arch} · tp={tp} · max_len={max_len}")


def check_client_runtime(settings) -> CheckResult:
    python = Path(settings.resolved_python())
    if not python.is_file():
        return CheckResult("client", "Client 解释器", FAIL, str(python), "重新运行 install.ps1")
    return CheckResult("client", "Client 解释器", OK, str(python))


def check_all(settings, spec: WslSpec | None = None) -> list[CheckResult]:
    """Run every probe; order is the order shown in the panel."""
    spec = spec or WslSpec(settings.wsl_distro, settings.wsl_server_dir, settings.wsl_model_dir)
    results = [check_wsl(spec)]
    distros, _ = list_distros()
    results.append(check_distro(spec, distros))
    results.append(check_server_tree(spec))
    results.append(check_venv(spec))
    results.append(check_model(spec))
    results.append(check_gpu(spec))
    results.append(check_service(spec))
    results.append(check_health(settings.server_url))
    results.append(check_client_runtime(settings))
    return results


def summarize(results: list[CheckResult]) -> tuple[int, int, int]:
    """(ok, warn, fail) counts, skipping ``skip`` entries."""
    ok = sum(1 for item in results if item.status == OK)
    warn = sum(1 for item in results if item.status == WARN)
    fail = sum(1 for item in results if item.status == FAIL)
    return ok, warn, fail


@dataclass(frozen=True)
class DetectedPaths:
    """Where the running unit says the server and the model live."""

    distro: str
    server_dir: str
    model_dir: str
    source: str
    problems: tuple[str, ...] = ()
    raw: str = ""

    @property
    def ok(self) -> bool:
        return not self.problems

    def summary(self) -> str:
        state = "校验通过" if self.ok else "；".join(self.problems)
        return (f"来源：{self.source} · server={self.server_dir} · "
                f"model={self.model_dir} · {state}")


def parse_unit_paths(unit_text: str, distro: str = "") -> DetectedPaths:
    """Extract WorkingDirectory and MODEL_PATH from a systemd unit file."""
    server_dir = model_dir = ""
    for raw in (unit_text or "").splitlines():
        line = raw.strip()
        if line.startswith("WorkingDirectory="):
            server_dir = line.split("=", 1)[1].strip()
        elif line.startswith("Environment="):
            value = line.split("=", 1)[1].strip().strip('"')
            if value.startswith("MODEL_PATH="):
                model_dir = value.split("=", 1)[1].strip().strip('"')
    problems: list[str] = []
    if not server_dir:
        problems.append("单元里没有 WorkingDirectory")
    if not model_dir:
        problems.append("单元里没有 MODEL_PATH")
    return DetectedPaths(distro or "?", server_dir, model_dir,
                         f"systemd 单元 {SERVICE_NAME}", tuple(problems), unit_text or "")


def detect_paths(distro: str, *, runner=None) -> DetectedPaths:
    """Read the unit file the service actually runs from."""
    run = runner or globals()["run"]
    script = (f"p=$(systemctl show -p FragmentPath --value {SERVICE_NAME}); "
              f'[ -n "$p" ] && cat "$p"')
    code, output = run([WSL_EXE, "-d", distro, "-u", "root", "--", "bash", "-lc", script],
                       timeout=20)
    if code != 0 or "WorkingDirectory=" not in output:
        return DetectedPaths(distro, "", "", "未找到 systemd 单元",
                             (output[-160:] or f"exit {code}",))
    detected = parse_unit_paths(output, distro)
    return DetectedPaths(distro, detected.server_dir, detected.model_dir,
                         detected.source, detected.problems, output)


def verify_paths(distro: str, server_dir: str, model_dir: str, *, runner=None) -> list[str]:
    """Return human-readable problems for a chosen pair of directories."""
    run = runner or globals()["run"]
    command = (
        f"test -f {server_dir}/sash/server.py && echo server:ok || echo server:missing; "
        f"test -x {server_dir}/.venv/bin/python && echo venv:ok || echo venv:missing; "
        f"test -d {model_dir} && echo model:ok || echo model:missing"
    )
    code, output = run([WSL_EXE, "-d", distro, "--", "bash", "-lc", command], timeout=20)
    if code != 0:
        return [output[-160:] or f"exit {code}"]
    seen = set((output or "").split())
    problems: list[str] = []
    if "server:ok" not in seen:
        problems.append(f"{server_dir} 缺少 sash/server.py")
    if "venv:ok" not in seen:
        problems.append(f"{server_dir}/.venv 不可用")
    if "model:ok" not in seen:
        problems.append(f"{model_dir} 不存在")
    return problems
