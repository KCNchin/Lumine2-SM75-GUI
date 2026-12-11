"""Window picking, input policy and hotkey helpers."""
from __future__ import annotations

import unittest

from lumine2_client.env import input_lock
from lumine2_client.gui import game_window


class WindowMatchTest(unittest.TestCase):
    def setUp(self):
        self.targets = [
            game_window.WindowTarget(1, 10, "YuanShen.exe", "原神"),
            game_window.WindowTarget(2, 20, "GenshinImpact.exe", "Genshin Impact"),
            game_window.WindowTarget(3, 30, "Cyberpunk2077.exe", "Cyberpunk 2077"),
        ]

    def test_both_genshin_services_match(self):
        cn = game_window.choose(self.targets, "YuanShen.exe")
        en = game_window.choose(self.targets, "GenshinImpact.exe")
        self.assertEqual(cn.title, "原神")
        self.assertEqual(en.title, "Genshin Impact")

    def test_process_match_is_case_insensitive(self):
        found = game_window.choose(self.targets, "cyberpunk2077.EXE")
        self.assertIsNotNone(found)
        self.assertEqual(found.pid, 30)

    def test_title_hint_covers_unknown_process(self):
        found = game_window.choose(self.targets, "unknown.exe", "impact")
        self.assertEqual(found.pid, 20)

    def test_missing_returns_none(self):
        self.assertIsNone(game_window.choose(self.targets, "nope.exe", "nope"))
        self.assertIsNone(game_window.choose(self.targets, "", ""))

    def test_presets_cover_both_regions(self):
        processes = {process for _id, _label, process in game_window.GENSHIN_PRESETS}
        self.assertEqual(processes, {"YuanShen.exe", "GenshinImpact.exe"})

    def test_label_has_process_and_pid(self):
        text = self.targets[0].label()
        self.assertIn("YuanShen.exe", text)
        self.assertIn("pid 10", text)


class InputPolicyTest(unittest.TestCase):
    def test_nothing_is_blocked_without_lock_or_foreground(self):
        for locked, front in ((False, True), (True, False), (False, False)):
            with self.subTest(locked=locked, front=front):
                self.assertFalse(input_lock.should_block_key(
                    0x41, alt=False, ctrl=False, locked=locked,
                    foreground_is_target=front))

    def test_normal_keys_are_blocked_when_locked(self):
        self.assertTrue(input_lock.should_block_key(
            0x41, alt=False, ctrl=False, locked=True, foreground_is_target=True))

    def test_release_chord_and_escapes_pass(self):
        cases = [
            (input_lock.VK_F12, False, False),
            (input_lock.VK_LWIN, False, False),
            (input_lock.VK_TAB, True, False),
            (input_lock.VK_ESCAPE, False, True),
            (input_lock.VK_F4, True, False),
        ]
        for vk, alt, ctrl in cases:
            with self.subTest(vk=vk):
                self.assertFalse(input_lock.should_block_key(
                    vk, alt=alt, ctrl=ctrl, locked=True, foreground_is_target=True))

    def test_mouse_moves_but_presses_are_blocked(self):
        self.assertFalse(input_lock.should_block_mouse(
            input_lock.WM_MOUSEMOVE, locked=True, foreground_is_target=True))
        self.assertTrue(input_lock.should_block_mouse(
            input_lock.WM_LBUTTONDOWN, locked=True, foreground_is_target=True))
        self.assertFalse(input_lock.should_block_mouse(
            input_lock.WM_LBUTTONUP, locked=True, foreground_is_target=True))
        self.assertFalse(input_lock.should_block_mouse(
            input_lock.WM_LBUTTONDOWN, locked=False, foreground_is_target=True))


if __name__ == "__main__":
    unittest.main()
