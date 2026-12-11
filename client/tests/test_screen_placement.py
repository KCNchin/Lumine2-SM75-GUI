"""Dual-monitor placement: pure geometry and MainWindow wiring."""
from __future__ import annotations

import unittest

from lumine2_client.gui.screen_placement import (
    ScreenInfo, choose_free_screen, choose_target, screen_for_rect,
)

PRIMARY = ScreenInfo(0, 0, 1920, 1080, True)
SECONDARY = ScreenInfo(1920, 0, 1920, 1080)


class ChooseTargetTest(unittest.TestCase):
    def test_game_on_primary_moves_to_secondary(self):
        self.assertEqual(choose_target((0, 0, 1920, 1080), [PRIMARY, SECONDARY]), 1)

    def test_game_on_secondary_moves_to_primary(self):
        self.assertEqual(choose_target((1920, 0, 1920, 1080), [PRIMARY, SECONDARY]), 0)

    def test_fullscreen_only_border_matches(self):
        # A 2560x1440 window on a 1920x1080 screen still belongs to it by centre.
        self.assertEqual(choose_target((0, 0, 2560, 1440), [PRIMARY, SECONDARY]), 1)

    def test_single_screen_never_moves(self):
        self.assertIsNone(choose_target((0, 0, 1920, 1080), [PRIMARY]))

    def test_no_game_window_never_moves(self):
        self.assertIsNone(choose_target(None, [PRIMARY, SECONDARY]))

    def test_negative_coordinates(self):
        left = ScreenInfo(-1920, 0, 1920, 1080)
        screens = [PRIMARY, left]
        self.assertEqual(choose_target((-1920, 0, 1920, 1080), screens), 0)
        self.assertEqual(choose_target((0, 0, 1920, 1080), screens), 1)

    def test_game_outside_every_screen(self):
        self.assertIsNone(choose_target((9000, 9000, 100, 100), [PRIMARY, SECONDARY]))

    def test_straddling_window_uses_its_centre(self):
        # Centre 2200 px is on the secondary screen even though it starts on the primary.
        self.assertEqual(choose_target((1200, 0, 2000, 1080), [PRIMARY, SECONDARY]), 0)

    def test_three_screens_prefers_the_largest_free_one(self):
        small = ScreenInfo(3840, 0, 1280, 720)
        screens = [PRIMARY, SECONDARY, small]
        self.assertEqual(choose_target((0, 0, 1920, 1080), screens), 1)
        self.assertEqual(choose_target((1920, 0, 1920, 1080), screens), 0)

    def test_screen_for_rect_returns_none_when_offscreen(self):
        self.assertIsNone(screen_for_rect((5000, 5000, 10, 10), [PRIMARY, SECONDARY]))


class ChooseFreeScreenTest(unittest.TestCase):
    def test_without_a_game_uses_the_secondary(self):
        self.assertEqual(choose_free_screen(None, [PRIMARY, SECONDARY]), 1)

    def test_with_a_game_on_the_secondary_uses_the_primary(self):
        self.assertEqual(choose_free_screen((1920, 0, 1920, 1080),
                                            [PRIMARY, SECONDARY]), 0)

    def test_single_screen_returns_none(self):
        self.assertIsNone(choose_free_screen(None, [PRIMARY]))
        self.assertIsNone(choose_free_screen((0, 0, 100, 100), [PRIMARY]))

    def test_no_secondary_flagged_screen_returns_none(self):
        screens = [ScreenInfo(0, 0, 1920, 1080, True),
                   ScreenInfo(1920, 0, 1920, 1080, True)]
        self.assertIsNone(choose_free_screen(None, screens))


class MainWindowPlacementTest(unittest.TestCase):
    """The GUI wiring, exercised on Qt's offscreen platform."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        if importlib.util.find_spec("PySide6") is None:
            raise unittest.SkipTest("PySide6 is not installed")
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def _window(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from lumine2_client.gui.app import MainWindow
        from lumine2_client.gui.settings import GuiSettings

        self._tmp = tempfile.TemporaryDirectory()
        settings = GuiSettings(execution_dir=self._tmp.name, window_width=1000,
                               window_height=800)
        patcher = patch.multiple(
            GuiSettings,
            load=lambda *a, **k: settings,
            save=lambda *a, **k: Path(self._tmp.name) / "settings.json")
        patcher.start()
        self.addCleanup(patcher.stop)
        window = MainWindow()
        self.addCleanup(window.close)
        self.addCleanup(self._tmp.cleanup)
        return window

    def test_moves_to_the_screen_without_the_game(self):
        window = self._window()
        index = window.auto_place_on_free_screen(
            screens=[PRIMARY, SECONDARY], game_rect=(0, 0, 1920, 1080))
        self.assertEqual(index, 1)
        self.assertTrue(window.isMaximized())
        self.assertEqual(window.geometry().x(), 1920)

    def test_no_game_still_maximizes_on_the_secondary(self):
        window = self._window()
        window.settings = window.settings.copy(process_name="NoSuchGame.exe",
                                               window_title="")
        index = window.auto_place_on_free_screen(screens=[PRIMARY, SECONDARY])
        self.assertEqual(index, 1)
        self.assertTrue(window.isMaximized())

    def test_only_places_once(self):
        window = self._window()
        first = window.auto_place_on_free_screen(
            screens=[PRIMARY, SECONDARY], game_rect=(0, 0, 1920, 1080))
        self.assertEqual(first, 1)
        again = window.auto_place_on_free_screen(
            screens=[PRIMARY, SECONDARY], game_rect=(0, 0, 1920, 1080))
        self.assertIsNone(again)

    def test_setting_off_disables_placement(self):
        window = self._window()
        window.settings = window.settings.copy(auto_place_window=False)
        index = window.auto_place_on_free_screen(
            screens=[PRIMARY, SECONDARY], game_rect=(0, 0, 1920, 1080))
        self.assertIsNone(index)

    def test_single_screen_is_a_no_op(self):
        window = self._window()
        index = window.auto_place_on_free_screen(
            screens=[PRIMARY], game_rect=(0, 0, 1920, 1080))
        self.assertIsNone(index)


if __name__ == "__main__":
    unittest.main()
