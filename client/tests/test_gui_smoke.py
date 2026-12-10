import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HAS_QT = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(HAS_QT, "PySide6 is not installed")
class GuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from lumine2_client.gui.theme import apply_theme

        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app)

    def _snapshot(self):
        from lumine2_client.gui.system_metrics import (
            GpuMetrics, ProcessMetric, SystemSnapshot,
        )

        return SystemSnapshot(
            timestamp=time.time(),
            cpu_percent=42.0,
            cpu_per_core=(10.0,) * 22,
            cpu_freq_mhz=2201.0,
            cpu_temp_c=None,
            cpu_cores=22,
            cpu_threads=44,
            ram_used=26 * 1024**3,
            ram_total=128 * 1024**3,
            ram_percent=20.5,
            ram_available=101 * 1024**3,
            swap_used=1024**3,
            swap_total=8 * 1024**3,
            gpus=(
                GpuMetrics(0, "NVIDIA GeForce RTX 2080 Ti", 39.0, 19073, 22528,
                           57.0, 173.0, 1755.0),
                GpuMetrics(1, "NVIDIA GeForce RTX 2080 Ti", 36.0, 19073, 22528,
                           59.0, 26.0, 1815.0),
            ),
            top_processes=(ProcessMetric(1234, "GenshinImpact.exe", 12.0, 2048.0),),
            process_count=321,
            disk_percent=61.0,
            disk_used=600 * 1024**3,
            disk_total=1000 * 1024**3,
            uptime_seconds=90061,
        )

    def test_performance_page_metrics_and_input_visual(self):
        from PySide6.QtGui import QColor
        from lumine2_client.gui.controller import StepEvent
        from lumine2_client.gui.pages import PerformancePage

        page = PerformancePage()
        page.resize(1000, 900)
        page.apply_snapshot(self._snapshot())
        action = ("[((18, 1, 0), ['w']), ((18, 1, 0), ['w']), "
                  "((18, 1, 0), ['LMB']), ((18, 1, 0), ['w']), "
                  "((18, 1, 0), ['w']), ((18, 1, 0), ['w'])]")
        page.apply_step(StepEvent(10, False, "executed", "我正在向前走。", action,
                                  "鼠标 +18,+1 · W / LMB", "t"))
        self.assertEqual(page.cpu_card.value.text(), "42%")
        self.assertEqual(page.memory_card.value.text(), "26.0 GB")
        self.assertEqual(len(page._gpu_cards), 2)
        self.assertEqual(page._gpu_cards[0].temp.text(), "温度 57°C")
        self.assertIn("18.6 GB", page._gpu_cards[0].vram.value.text())
        self.assertEqual(page.process_table.rowCount(), 1)
        self.assertEqual(page.thought.toPlainText(), "我正在向前走。")
        self.assertEqual(page.action_visual._details.keys, frozenset({"W"}))
        self.assertEqual(page.action_visual._details.buttons, frozenset({"LMB"}))
        page.action_visual.resize(544, 150)
        image = page.action_visual.grab().toImage()
        accent = QColor("#6b8cff")
        found = 0
        for y in range(0, image.height(), 3):
            for x in range(0, image.width(), 3):
                colour = QColor(image.pixel(x, y))
                if (abs(colour.red() - accent.red()) < 12
                        and abs(colour.green() - accent.green()) < 12
                        and abs(colour.blue() - accent.blue()) < 12):
                    found += 1
        self.assertGreater(found, 20, "pressed key/button should be drawn in accent color")

    def test_main_window_has_seven_pages_and_recent_actions(self):
        from lumine2_client.gui.app import MainWindow
        from lumine2_client.gui.settings import GuiSettings

        with tempfile.TemporaryDirectory() as directory:
            settings = GuiSettings(execution_dir=directory, window_width=1000,
                                   window_height=800)
            with patch.object(GuiSettings, "load", return_value=settings), \
                    patch.object(GuiSettings, "save", return_value=Path(directory) / "settings.json"):
                window = MainWindow()
                window.resize(1000, 800)
                self.assertEqual(window.stack.count(), 7)
                self.assertIs(window.stack.widget(3), window.performance_scroll)
                self.assertIs(window.stack.widget(4), window.memory_scroll)
                self.assertIs(window.stack.widget(5), window.environment_scroll)
                self.assertEqual(len(window.nav_buttons), 7)
                self.assertIsNotNone(window.performance.recent_table)
                self.assertEqual(window.performance.recent_table.columnCount(), 3)
                self.assertTrue(window.performance.thought.isReadOnly())
                self.assertIsNotNone(window.performance.action_visual)
                self.assertIsNotNone(window.environment_page.table)
                window.close()
        self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
