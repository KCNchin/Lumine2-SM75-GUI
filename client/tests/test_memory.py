import sqlite3
import tempfile
import unittest
from pathlib import Path

from lumine2_client.memory import (
    CompactResult,
    MemorySettings,
    MemoryStore,
    normalize_text,
)


class MemoryStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "memory.sqlite3"
        self.store = MemoryStore(self.path, cache_entries=4)
        self.addCleanup(self.store.close)

    def test_add_and_dedupe_normalized_text(self):
        first = self.store.add("探索璃月港，找到七天神像。", game="genshin", kind="fact", importance=0.4)
        second = self.store.add("探索璃月港 找到七天神像", game="genshin", kind="fact", importance=0.8)
        self.assertEqual(first, second)
        self.assertEqual(self.store.stats().records, 1)
        self.assertAlmostEqual(self.store.get(first).importance, 0.8)

    def test_rejects_empty_and_bad_kind(self):
        with self.assertRaises(ValueError):
            self.store.add("   ")
        with self.assertRaises(ValueError):
            self.store.add("有效内容", kind="unknown")
        with self.assertRaises(ValueError):
            self.store.add("!!!", kind="note")

    def test_fts_search_finds_chinese_substring(self):
        self.store.add("在璃月港的七天神像附近解锁了传送锚点", game="genshin", kind="fact")
        self.store.add("击败了无相之风并取得突破材料", game="genshin", kind="fact")
        hits = self.store.search("璃月港 传送锚点", game="genshin", limit=5)
        self.assertEqual(len(hits), 1)
        self.assertIn("七天神像", hits[0].text)
        self.assertTrue(self.store.fts_enabled)

    def test_short_query_falls_back_to_like(self):
        self.store.add("风起地的大树附近有宝箱", game="genshin")
        hits = self.store.search("宝箱", game="genshin", limit=5)
        self.assertEqual(len(hits), 1)

    def test_game_filter_and_other_game_records(self):
        self.store.add("同一个关键词 关键线索 出现在这里", game="genshin", importance=0.6)
        self.store.add("同一个关键词 关键线索 出现在别处", game="cyberpunk", importance=0.6)
        genshin = self.store.search("关键线索", game="genshin", limit=5)
        self.assertEqual({hit.game for hit in genshin}, {"genshin"})
        every = self.store.search("关键线索", limit=5)
        self.assertEqual(len(every), 2)

    def test_search_touch_updates_usage_counters(self):
        memory_id = self.store.add("解锁了蒙德城的七天神像", game="genshin")
        self.store.search("蒙德城 七天神像", game="genshin", limit=3)
        record = self.store.get(memory_id)
        self.assertEqual(record.use_count, 1)
        self.assertIsNotNone(record.last_used_at)

    def test_query_cache_hit_and_invalidation(self):
        self.store.add("记录一条缓存测试内容", game="genshin")
        self.store.search("缓存测试", game="genshin", limit=3)
        self.assertEqual(self.store.cache_info()["queries"], 1)
        self.store.search("缓存测试", game="genshin", limit=3)
        self.assertEqual(self.store.cache_info()["queries"], 1)
        self.store.add("另一条缓存测试内容", game="genshin")
        self.assertEqual(self.store.cache_info()["queries"], 0)

    def test_recent_orders_newest_first(self):
        first = self.store.add("第一条记录", game="a")
        second = self.store.add("第二条记录", game="a")
        recent = self.store.recent(10)
        self.assertEqual([record.id for record in recent], [second, first])

    def test_render_respects_budget(self):
        for index in range(6):
            self.store.add(f"第 {index} 条很长的记忆内容 " + "细节" * 30, game="genshin", importance=0.5)
        records = self.store.recent(6)
        block = self.store.render(records, max_chars=300)
        self.assertLessEqual(len(block), 300)
        self.assertTrue(block.startswith("<long_term_memory>"))
        self.assertTrue(block.endswith("</long_term_memory>"))
        self.assertEqual(self.store.render([], 300), "")

    def test_compact_merges_near_duplicates_truncates_and_caps(self):
        base = "在璃月港的码头附近反复搜索宝箱但没有发现任何东西"
        self.store.add(base + "，第一次", game="genshin", kind="episode", importance=0.3)
        self.store.add(base + "，第二次", game="genshin", kind="episode", importance=0.6)
        self.store.add("很长" * 200, game="genshin", kind="episode")
        for index in range(8):
            self.store.add(f"第 {index} 号独立记录内容不同 {index ** 2}", game="genshin", kind="note")
        result = self.store.compact(max_records=5, max_text_chars=120)
        self.assertIsInstance(result, CompactResult)
        self.assertGreaterEqual(result.merged, 1)
        self.assertGreaterEqual(result.truncated, 1)
        self.assertLessEqual(result.after, 5)
        self.assertGreaterEqual(result.digests, 1)
        texts = [record.text for record in self.store.recent(50)]
        self.assertTrue(any("[压缩摘要]" in text for text in texts))
        self.assertTrue(all(len(text) <= 130 for text in texts))

    def test_record_episode_is_deterministic_digest(self):
        memory_id = self.store.record_episode(
            game="genshin", instruction="推进主线", steps=42, duration_s=600,
            key_counts={"W": 30, "LMB": 10}, outcome="正常停止")
        text = self.store.get(memory_id).text
        self.assertIn("推进主线", text)
        self.assertIn("42 步 / 10.0 分钟 / 正常停止", text)
        self.assertIn("W 75%, LMB 25%", text)
        self.assertNotIn("模型总结", text)

    def test_delete_and_clear(self):
        first = self.store.add("待删除的记录甲", game="a")
        self.store.add("保留的记录乙", game="b")
        self.assertTrue(self.store.delete(first))
        self.assertFalse(self.store.delete(first))
        self.assertEqual(self.store.clear("b"), 1)
        self.assertEqual(self.store.stats().records, 0)

    def test_stats_reports_size_and_kinds(self):
        self.store.add("一条事实", game="a", kind="fact")
        self.store.add("一条笔记", game="a", kind="note")
        stats = self.store.stats()
        self.assertEqual(stats.records, 2)
        self.assertEqual(stats.games, 1)
        self.assertEqual(stats.kinds, {"fact": 1, "note": 1})
        self.assertGreater(stats.db_bytes, 0)
        self.assertIsNotNone(stats.newest)

    def test_reopen_keeps_rows_and_fts(self):
        self.store.add("关闭后仍然可以搜索的记录", game="a")
        self.store.close()
        reopened = MemoryStore(self.path)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.stats().records, 1)
        self.assertEqual(len(reopened.search("仍然可以搜索", game="a")), 1)


class MemorySettingsTest(unittest.TestCase):
    def test_defaults(self):
        settings = MemorySettings.read(None)
        self.assertTrue(settings.enabled)
        self.assertEqual(settings.retrieve_limit, 6)
        self.assertTrue(str(settings.resolve_db_path()).endswith("lumine2_memory.sqlite3"))

    def test_partial_override(self):
        settings = MemorySettings.read({"enabled": False, "retrieve_limit": 3, "db_path": "d:/mem.db"})
        self.assertFalse(settings.enabled)
        self.assertEqual(settings.retrieve_limit, 3)
        self.assertEqual(str(settings.resolve_db_path()), "d:\\mem.db")

    def test_rejects_bad_values(self):
        for raw in ({"enabled": "yes"}, {"retrieve_limit": -2}, {"db_path": ""},
                    {"unknown": 1}, {"retrieve_limit": True}):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                MemorySettings.read(raw)


class NormalizeTest(unittest.TestCase):
    def test_normalize_strips_punctuation_and_case(self):
        self.assertEqual(normalize_text("Hello, World!"), "helloworld")
        self.assertEqual(normalize_text("探索 璃月港。"), "探索璃月港")



class CliMemoryTest(unittest.TestCase):
    def test_build_system_prompt_appends_memory_block(self):
        from lumine2_client.cli import build_system_prompt

        template = "<history_rounds> rounds\ninstruction: <instruction>"
        block = "<long_term_memory>\n- [2026-01-01] 旧记录\n</long_term_memory>"
        prompt = build_system_prompt(template, "推进主线", 15, block)
        self.assertIn("15 rounds", prompt)
        self.assertIn("instruction: 推进主线", prompt)
        self.assertTrue(prompt.endswith(block))
        self.assertNotIn("<instruction>", prompt)
        self.assertEqual(build_system_prompt(template, "推进主线", 15), 
                         "15 rounds\ninstruction: 推进主线")

    def test_resolve_memory_settings_prefers_cli_flags(self):
        import argparse
        from lumine2_client.cli import resolve_memory_settings

        args = argparse.Namespace(memory_settings=MemorySettings(enabled=True, retrieve_limit=6),
                                  memory_enabled=False, memory_db=Path("d:/alt.sqlite3"),
                                  memory_limit=2, memory_chars=400)
        settings = resolve_memory_settings(args)
        self.assertFalse(settings.enabled)
        self.assertEqual(settings.retrieve_limit, 2)
        self.assertEqual(settings.max_prompt_chars, 400)
        self.assertEqual(settings.db_path, str(Path("d:/alt.sqlite3")))

    def test_parse_args_accepts_memory_flags(self):
        from lumine2_client.cli import parse_args

        args = parse_args(["--game", "genshin_impact_cn", "--memory-limit", "3",
                           "--memory-chars", "500", "--memory-db", "d:/mem.sqlite3"])
        self.assertEqual(args.memory_limit, 3)
        self.assertEqual(args.memory_chars, 500)
        self.assertIsNone(args.memory_enabled)

    def test_config_reads_memory_section(self):
        import json
        from lumine2_client.config import read_config

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps({
                "default_instruction": "推进主线",
                "default_handoff_release_keys": ["W"],
                "memory": {"enabled": True, "retrieve_limit": 4, "max_records": 50},
            }), encoding="utf-8")
            config = read_config(path, set())
        self.assertIsInstance(config["memory"], MemorySettings)
        self.assertEqual(config["memory"].retrieve_limit, 4)
        self.assertEqual(config["memory"].max_records, 50)

    def test_config_rejects_unknown_memory_key(self):
        import json
        from lumine2_client.config import read_config

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps({
                "default_instruction": "推进主线",
                "default_handoff_release_keys": ["W"],
                "memory": {"bogus": 1},
            }), encoding="utf-8")
            with self.assertRaises(ValueError):
                read_config(path, set())


if __name__ == "__main__":
    unittest.main()
