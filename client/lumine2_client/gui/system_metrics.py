"""Hardware metrics for the desktop performance page.

The sampler is deliberately independent of Qt so it can be unit-tested with
plain Python.  CPU and memory come from psutil; NVIDIA metrics come from
``nvidia-smi`` (present on the Windows driver installation).  CPU temperature is
best-effort: psutil sensors on Linux, or the optional ``wmi`` package on Windows.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
import os
import shutil
import subprocess
import sys
import time
from typing import Any


_FIRST_SAMPLE = True

@dataclass(frozen=True)
class GpuMetrics:
    index: int
    name: str
    utilization: float | None
    memory_used_mb: float | None
    memory_total_mb: float | None
    temperature_c: float | None
    power_w: float | None
    clock_mhz: float | None

    @property
    def memory_percent(self) -> float | None:
        if not self.memory_total_mb:
            return None
        used = self.memory_used_mb or 0.0
        return min(100.0, max(0.0, used / self.memory_total_mb * 100.0))


@dataclass(frozen=True)
class ProcessMetric:
    pid: int
    name: str
    cpu_percent: float
    memory_mb: float


@dataclass(frozen=True)
class SystemSnapshot:
    timestamp: float
    cpu_percent: float
    cpu_per_core: tuple[float, ...]
    cpu_freq_mhz: float | None
    cpu_temp_c: float | None
    cpu_cores: int
    cpu_threads: int
    ram_used: int
    ram_total: int
    ram_percent: float
    ram_available: int
    swap_used: int
    swap_total: int
    gpus: tuple[GpuMetrics, ...]
    top_processes: tuple[ProcessMetric, ...]
    process_count: int
    disk_percent: float
    disk_used: int
    disk_total: int
    uptime_seconds: float


def _float(value: Any) -> float | None:
    text = str(value).strip()
    if not text or text.upper() in {"N/A", "[N/A]", "NA", "NONE"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_nvidia_smi(text: str) -> tuple[GpuMetrics, ...]:
    """Parse ``--format=csv,noheader,nounits`` output."""
    gpus: list[GpuMetrics] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            fields = next(csv.reader([line], skipinitialspace=True))
        except csv.Error:
            continue
        if len(fields) < 8:
            continue
        try:
            index = int(fields[0].strip())
        except ValueError:
            continue
        gpus.append(GpuMetrics(
            index=index,
            name=fields[1].strip(),
            utilization=_float(fields[2]),
            memory_used_mb=_float(fields[3]),
            memory_total_mb=_float(fields[4]),
            temperature_c=_float(fields[5]),
            power_w=_float(fields[6]),
            clock_mhz=_float(fields[7]),
        ))
    return tuple(gpus)


def collect_gpus(timeout: float = 2.5) -> tuple[GpuMetrics, ...]:
    executable = shutil.which("nvidia-smi")
    if not executable:
        return ()
    command = [
        executable,
        "--query-gpu=index,name,utilization.gpu,memory.used,memory.total,"
        "temperature.gpu,power.draw,clocks.sm",
        "--format=csv,noheader,nounits",
    ]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                                creationflags=flags, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ()
    if result.returncode != 0:
        return ()
    return parse_nvidia_smi(result.stdout)


def cpu_temperature() -> float | None:
    """Best-effort package temperature; None when Windows exposes no sensor."""
    try:
        import psutil
    except ImportError:
        return None
    try:
        sensors = psutil.sensors_temperatures()  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        sensors = {}
    for key in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz"):
        entries = sensors.get(key) if isinstance(sensors, dict) else None
        if entries:
            values = [entry.current for entry in entries if entry.current is not None]
            if values:
                return float(max(values))
    # Optional LibreHardwareMonitor/OpenHardwareMonitor WMI providers expose CPU
    # package temperatures without a custom driver in this process.
    for namespace in (r"root\LibreHardwareMonitor", r"root\OpenHardwareMonitor"):
        try:
            import wmi  # type: ignore[import-not-found]
            connection = wmi.WMI(namespace=namespace)
            values = [
                float(sensor.Value)
                for sensor in connection.Sensor()
                if str(getattr(sensor, "SensorType", "")) == "Temperature"
                and "cpu" in str(getattr(sensor, "Name", "")).casefold()
                and getattr(sensor, "Value", None) is not None
            ]
            if values:
                return max(values)
        except Exception:
            continue
    # Windows: optional WMI thermal zone.  wmi is not a required dependency.
    try:
        import wmi  # type: ignore[import-not-found]
        connection = wmi.WMI(namespace=r"root\WMI")
        zones = connection.MSAcpi_ThermalZoneTemperature()
        values = []
        for zone in zones:
            raw = getattr(zone, "CurrentTemperature", None)
            if raw:
                values.append(raw / 10.0 - 273.15)
        return max(values) if values else None
    except Exception:
        return None


def _top_processes(limit: int = 6) -> tuple[ProcessMetric, ...]:
    import psutil

    rows: list[ProcessMetric] = []
    for process in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            name = process.info["name"] or ""
            if name.casefold() in {"system idle process", "idle"}:
                continue
            memory = process.info["memory_info"]
            memory_mb = (memory.rss / (1024 * 1024)) if memory is not None else 0.0
            rows.append(ProcessMetric(
                pid=process.info["pid"],
                name=name,
                cpu_percent=float(process.cpu_percent(interval=None)),
                memory_mb=memory_mb,
            ))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    rows.sort(key=lambda row: (row.cpu_percent, row.memory_mb), reverse=True)
    return tuple(rows[:limit])


def collect_system_metrics() -> SystemSnapshot:
    """Take one non-blocking-ish sample of the host."""
    import psutil

    global _FIRST_SAMPLE
    if _FIRST_SAMPLE:
        cpu_percent = float(psutil.cpu_percent(interval=0.1))
        per_core = tuple(float(value) for value in
                         psutil.cpu_percent(interval=0.1, percpu=True))
        _FIRST_SAMPLE = False
    else:
        cpu_percent = float(psutil.cpu_percent(interval=None))
        per_core = tuple(float(value) for value in
                         psutil.cpu_percent(interval=None, percpu=True))
    try:
        frequency = psutil.cpu_freq()
        freq_mhz = float(frequency.current) if frequency else None
    except (AttributeError, OSError):
        freq_mhz = None
    memory = psutil.virtual_memory()
    swap = psutil.swap_memory()
    root = os.environ.get("SystemDrive", "C:") + "\\" if sys.platform == "win32" else "/"
    try:
        disk = psutil.disk_usage(root)
    except OSError:
        disk = None
    return SystemSnapshot(
        timestamp=time.time(),
        cpu_percent=cpu_percent,
        cpu_per_core=per_core,
        cpu_freq_mhz=freq_mhz,
        cpu_temp_c=cpu_temperature(),
        cpu_cores=int(psutil.cpu_count(logical=False) or 0),
        cpu_threads=int(psutil.cpu_count(logical=True) or 0),
        ram_used=int(memory.used),
        ram_total=int(memory.total),
        ram_percent=float(memory.percent),
        ram_available=int(memory.available),
        swap_used=int(swap.used),
        swap_total=int(swap.total),
        gpus=collect_gpus(),
        top_processes=_top_processes(),
        process_count=len(psutil.pids()),
        disk_percent=float(disk.percent) if disk else 0.0,
        disk_used=int(disk.used) if disk else 0,
        disk_total=int(disk.total) if disk else 0,
        uptime_seconds=max(0.0, time.time() - psutil.boot_time()),
    )


def format_bytes(value: int | float | None) -> str:
    if value is None:
        return "N/A"
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(size) < 1024.0 or unit == "TB":
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} TB"


def format_mb(value: float | None) -> str:
    if value is None:
        return "N/A"
    return format_bytes(value * 1024 * 1024)


def format_temp(value: float | None) -> str:
    return "N/A" if value is None else f"{value:.0f}°C"


def format_percent(value: float | None) -> str:
    return "N/A" if value is None else f"{value:.0f}%"


def format_uptime(seconds: float) -> str:
    total = max(0, int(seconds))
    days, remainder = divmod(total, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, _ = divmod(remainder, 60)
    if days:
        return f"{days}天 {hours}小时"
    if hours:
        return f"{hours}小时 {minutes}分"
    return f"{minutes}分"
