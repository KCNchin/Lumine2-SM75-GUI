import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from lumine2_client.gui.controller import (
    action_summary, build_launch, health_url, parse_action_details,
)
from lumine2_client.gui.settings import GuiSettings
from lumine2_client.gui.system_metrics import (
    format_bytes, format_temp, format_uptime, parse_nvidia_smi,
)

class GuiBackendTests(unittest.TestCase):
    def test_health_url_from_base_and_chat_endpoint(self):
        self.assertEqual(health_url("http://127.0.0.1:8000"),
                         "http://127.0.0.1:8000/health")
        self.assertEqual(health_url("http://127.0.0.1:8000/v1"),
                         "http://127.0.0.1:8000/health")
        self.assertEqual(health_url("http://127.0.0.1:8000/v1/chat/completions"),
                         "http://127.0.0.1:8000/health")
        self.assertEqual(health_url("http://host:9000/api/chat/completions"),
                         "http://host:9000/api/health")

    def test_build_launch_uses_run_py_and_dxgi_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = GuiSettings(
                server_url="http://127.0.0.1:8000/v1/chat/completions",
                model_timeout=123,
                game="genshin_impact_cn",
                process_name="GenshinImpact.exe",
                instruction="按住 W 向前走",
                start_delay=4.5,
                frame_size="960x540",
                monitor_index=1,
                max_steps=0,
                capture_backend="dxgi",
                execution_dir=directory,
                python_path=sys.executable,
            )
            launch = build_launch(settings, when=datetime(2026, 1, 2, 3, 4, 5))
            self.assertEqual(launch.program, Path(sys.executable))
            self.assertIn("--game", launch.arguments)
            self.assertIn("genshin_impact_cn", launch.arguments)
            self.assertIn("--process-name", launch.arguments)
            self.assertIn("GenshinImpact.exe", launch.arguments)
            self.assertIn("按住 W 向前走", launch.arguments)
            self.assertIn("--frame-size", launch.arguments)
            self.assertIn("960x540", launch.arguments)
            self.assertEqual(launch.environment["LUMINE_CAPTURE_BACKEND"], "dxgi")
            self.assertEqual(launch.environment["MODEL_TIMEOUT"], "123")
            self.assertEqual(launch.execution_path.name, "gui_20260102_030405.jsonl")
            self.assertEqual(launch.execution_path.parent, Path(directory))

    def test_build_launch_prefers_packaged_client_exe(self):
        from lumine2_client.gui import controller

        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory) / "app"
            client_dir = app / "client"
            client_dir.mkdir(parents=True)
            exe = client_dir / "Lumine2-client.exe"
            exe.write_bytes(b"")
            settings = GuiSettings(instruction="向前走", execution_dir=directory)
            original = controller.CLIENT_ROOT
            controller.CLIENT_ROOT = app
            try:
                launch = controller.build_launch(settings)
            finally:
                controller.CLIENT_ROOT = original
            self.assertEqual(launch.program, exe)
            self.assertEqual(launch.working_directory, client_dir)
            self.assertEqual(launch.arguments[0], "--game")
            self.assertNotIn("run.py", launch.command_line)

    def test_mouse_vector_matches_direction_and_clamps(self):
        from lumine2_client.gui.widgets import mouse_vector

        x, y = mouse_vector(60, 0, 50, 120)
        self.assertAlmostEqual(x, 25.0)
        self.assertAlmostEqual(y, 0.0)
        x, y = mouse_vector(0, -120, 40)
        self.assertAlmostEqual(x, 0.0)
        self.assertAlmostEqual(y, -40.0)
        self.assertAlmostEqual(mouse_vector(1000, 0, 30)[0], 30.0)
        self.assertEqual(mouse_vector(0, 0, 30), (0.0, 0.0))

    def test_keyboard_layout_is_complete(self):
        from lumine2_client.gui.widgets import InputVisualizer

        labels = {label.upper() for row in InputVisualizer.KEYBOARD_ROWS for label, _ in row}
        for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            self.assertIn(letter, labels)
        for digit in "0123456789":
            self.assertIn(digit, labels)
        for name in ("SPACE", "ENTER", "SHIFT", "CTRL", "ALT", "TAB", "BACKSPACE", "ESC"):
            self.assertIn(name, labels)
        nav = {label for row in InputVisualizer.NAV_ROWS for label, _ in row}
        self.assertTrue({"↑", "↓", "←", "→"} <= nav)

    def test_key_rects_fit_without_overlap(self):
        from PySide6.QtCore import QRectF
        from lumine2_client.gui.widgets import InputVisualizer

        area = QRectF(0, 0, 900, 180)
        rects = InputVisualizer.key_rects(area)
        self.assertGreaterEqual(len(rects), 85)
        for label, rect in rects:
            self.assertTrue(area.contains(rect), f"{label} outside area: {rect}")
            self.assertGreater(rect.width(), 0)
            self.assertGreater(rect.height(), 0)
        for index, (_label, first) in enumerate(rects):
            for _other, second in rects[index + 1:]:
                self.assertFalse(first.intersects(second), f"overlap: {first} / {second}")

    def test_decode_client_line_handles_utf8_and_gbk(self):
        from lumine2_client.gui.qt_controller import decode_client_line

        line = "Step: 1, reasoning=True, Thought: 我刚才打开了菜单，不要按 M。"
        self.assertEqual(decode_client_line(line.encode("utf-8") + b"\r\n"), line)
        self.assertEqual(decode_client_line(line.encode("gbk") + b"\r\n"), line)
        self.assertEqual(decode_client_line(b"\r\n"), "")

    def test_server_env_validation_and_override(self):
        from lumine2_client.gui import server_env

        clean = server_env.validate_env({"MAX_LEN": "40960", "FORCE_THINKING_STEPS": "60",
                                         "KV_CACHE_DTYPE": "BF16"})
        self.assertEqual(clean["MAX_LEN"], "40960")
        self.assertEqual(clean["KV_CACHE_DTYPE"], "bf16")
        for bad in ({"MAX_LEN": "abc"}, {"MAX_LEN": "10"}, {"TP_SIZE": "2"},
                    {"KV_CACHE_DTYPE": "fp8"}, {"CUDA_VISIBLE_DEVICES": "7"},
                    {"1BAD": "1"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                server_env.validate_env(bad)
        text = server_env.build_override({"MAX_LEN": "32768", "FORCE_THINKING_STEPS": "60"})
        self.assertIn("[Service]", text)
        self.assertIn("Environment=MAX_LEN=32768", text)
        self.assertIn("Environment=FORCE_THINKING_STEPS=60", text)

    def test_reasoning_toggle_rebuilds_exec_start(self):
        from lumine2_client.gui import server_env

        unit = "[Service]\nExecStart=/opt/py -m sash.server --port 8000\n"
        base = server_env.parse_exec_start(unit)
        off = server_env.build_override({}, reasoning=False, exec_start=base)
        self.assertIn("ExecStart=\n", off)
        self.assertIn("--no-reasoning", off)
        on = server_env.build_override({}, reasoning=True, exec_start=base)
        self.assertIn("--reasoning", on)
        self.assertNotIn("--no-reasoning", on)
        twice = server_env.build_override(
            {}, reasoning=False, exec_start="/opt/py --no-reasoning -m sash.server")
        self.assertEqual(twice.count("--no-reasoning"), 1)
        with self.assertRaises(ValueError):
            server_env.build_override({}, reasoning=False)
        with self.assertRaises(ValueError):
            server_env.parse_exec_start("ExecStart=\n")

    def test_server_env_commands_write_dropin_and_restart(self):
        from lumine2_client.gui import server_env

        command = " ".join(server_env.apply_command("Ubuntu-24.04", {"MAX_LEN": "32768"}))
        self.assertIn("override.conf", command)
        self.assertIn("daemon-reload", command)
        self.assertIn("systemctl restart lumine2-server", command)
        reset = " ".join(server_env.reset_command("Ubuntu-24.04"))
        self.assertIn("rm -f", reset)
        self.assertIn("systemctl restart lumine2-server", reset)

    def test_wgc_launch_does_not_force_dxgi(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = GuiSettings(execution_dir=directory, python_path=sys.executable,
                                   capture_backend="wgc")
            with patch.dict("os.environ", {"LUMINE_CAPTURE_BACKEND": "dxgi"}, clear=False):
                launch = build_launch(settings)
            self.assertNotIn("LUMINE_CAPTURE_BACKEND", launch.environment)

    def test_action_details_keyboard_and_mouse(self):
        action = ("[((18, 1, 0), ['w']), ((18, 1, 0), ['w']), "
                  "((18, 1, 0), ['LMB']), ((18, 1, 0), ['RMB', 'Shift']), "
                  "((18, 1, 0), ['space']), ((18, 1, 0), ['Left'])]")
        details = parse_action_details(action)
        self.assertIn("W", details.keys)
        self.assertIn("Shift", details.keys)
        self.assertIn("Space", details.keys)
        self.assertIn("←", details.keys)
        self.assertEqual(details.buttons, frozenset({"LMB", "RMB"}))
        self.assertEqual((details.dx, details.dy, details.wheel), (18, 1, 0))
        self.assertEqual(details.slices, 6)
        self.assertIn("W", action_summary(action))
        self.assertIn("LMB", action_summary(action))

    def test_nvidia_smi_parser(self):
        text = ("0, NVIDIA GeForce RTX 2080 Ti, 39, 19073, 22528, 57, 173.16, 1755\n"
                "1, NVIDIA GeForce RTX 2080 Ti, [N/A], 0, 22528, 55, [N/A], 1800\n")
        gpus = parse_nvidia_smi(text)
        self.assertEqual(len(gpus), 2)
        self.assertEqual(gpus[0].index, 0)
        self.assertEqual(gpus[0].utilization, 39.0)
        self.assertEqual(gpus[0].temperature_c, 57.0)
        self.assertIsNone(gpus[1].utilization)
        self.assertIsNone(gpus[1].power_w)
        self.assertAlmostEqual(gpus[0].memory_percent, 19073 / 22528 * 100)

    def test_format_helpers(self):
        self.assertEqual(format_bytes(1024 ** 3), "1.0 GB")
        self.assertEqual(format_temp(57.4), "57°C")
        self.assertEqual(format_temp(None), "N/A")
        self.assertEqual(format_uptime(3660), "1小时 1分")
        self.assertEqual(format_uptime(90061), "1天 1小时")

    def test_settings_roundtrip_and_invalid_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            settings = GuiSettings(server_url="http://example:8000/v1/chat/completions",
                                   capture_backend="dxgi", instruction="测试",
                                   window_height=940)
            settings.save(path)
            self.assertEqual(GuiSettings.load(path).capture_backend, "dxgi")
            self.assertEqual(GuiSettings.load(path).instruction, "测试")
            path.write_text("{not-json", encoding="utf-8")
            self.assertEqual(GuiSettings.load(path).server_url,
                             GuiSettings().server_url)


if __name__ == "__main__":
    unittest.main()
