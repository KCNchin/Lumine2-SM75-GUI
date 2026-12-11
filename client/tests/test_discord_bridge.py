"""Discord bridge: command parsing, routing and throttling."""
from __future__ import annotations

import unittest

from lumine2_client import discord_bridge
from lumine2_client.discord_bridge import (
    DiscordBridge, DiscordConfig, chunk_message, parse_command,
)


class FakeTransport:
    def __init__(self):
        self.sent: list[dict] = []
        self.inbox: list[dict] = []

    def request(self, method: str, path: str, payload: dict | None = None):
        if method == "GET":
            return list(self.inbox)
        self.sent.append(payload or {})
        return {"id": str(len(self.sent))}


def message(text: str, *, author="42", bot=False, ident="1") -> dict:
    return {"id": ident, "content": text,
            "author": {"id": author, "bot": bot}}


class ParseTest(unittest.TestCase):
    def test_bang_commands(self):
        self.assertEqual(parse_command("!task 向前走"), ("task", "向前走"))
        self.assertEqual(parse_command("!PAUSE"), ("pause", ""))
        self.assertEqual(parse_command("  !stop now  "), ("stop", "now"))

    def test_plain_text_is_task(self):
        self.assertEqual(parse_command("去打风魔龙"), ("task", "去打风魔龙"))
        self.assertEqual(parse_command(""), ("", ""))

    def test_chunking_keeps_limit(self):
        text = "\n".join("x" * 500 for _ in range(10))
        chunks = chunk_message(text)
        self.assertTrue(chunks)
        self.assertTrue(all(len(chunk) <= discord_bridge.MAX_MESSAGE for chunk in chunks))
        self.assertEqual("".join(chunks).replace("\n", ""), "x" * 5000)


class BridgeTest(unittest.TestCase):
    def build(self, config=None, **handlers):
        self.transport = FakeTransport()
        calls: dict = {}

        def task(argument):
            calls["task"] = argument
            return f"开始：{argument}"

        def pause():
            calls["pause"] = True
            return "已暂停"

        def status():
            calls["status"] = True
            return "Client 运行中"

        base = {"task": task, "pause": pause, "status": status}
        base.update(handlers)
        bridge = DiscordBridge(config or DiscordConfig("t", "c", "42"),
                               base, transport=self.transport, log=lambda _m: None)
        return bridge, calls

    def test_owner_only_and_bot_filter(self):
        bridge, calls = self.build()
        self.assertEqual(bridge.handle_message(message("!pause", author="9")), "")
        self.assertEqual(bridge.handle_message(message("!pause", bot=True)), "")
        self.assertNotIn("pause", calls)
        self.assertEqual(bridge.handle_message(message("!pause")), "已暂停")
        self.assertTrue(calls["pause"])

    def test_plain_text_runs_task(self):
        bridge, calls = self.build()
        reply = bridge.handle_message(message("去璃月港"))
        self.assertEqual(calls["task"], "去璃月港")
        self.assertIn("开始", reply)

    def test_unknown_and_help_return_help(self):
        bridge, _ = self.build()
        self.assertIn("!task", bridge.handle_message(message("!nope")))
        self.assertIn("!health", bridge.handle_message(message("!help")))

    def test_handler_exception_is_reported(self):
        def boom():
            raise RuntimeError("no window")
        bridge, _ = self.build(stop=boom)
        reply = bridge.handle_message(message("!stop"))
        self.assertIn("no window", reply)

    def test_poll_advances_cursor_and_replies(self):
        bridge, _ = self.build()
        self.transport.inbox = [message("!pause", ident="10"), message("hi", ident="11")]
        self.assertEqual(bridge.poll_once(), 2)
        self.assertEqual(len(self.transport.sent), 2)
        self.assertEqual(bridge._last_id, "11")
        self.transport.inbox = []
        self.assertEqual(bridge.poll_once(), 0)

    def test_not_ready_without_token(self):
        bridge = DiscordBridge(DiscordConfig("", "c"), {}, transport=FakeTransport(),
                               log=lambda _m: None)
        self.assertFalse(bridge.start())
        self.assertIn("token", bridge.last_error)


if __name__ == "__main__":
    unittest.main()
