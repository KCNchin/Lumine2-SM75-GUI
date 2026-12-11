"""Discord remote control over the REST API.

A bot *token* is used (not a webhook) because two-way chat needs to read
messages: webhooks can only post.  Instead of the Gateway websocket the bridge
long-polls ``GET /channels/{id}/messages`` and replies with ``POST /messages``;
that keeps the client dependency-free (stdlib ``urllib``), reconnects by
construction and needs no privileged intents.

Commands (plain text is treated as a task):

    !task <instruction>   set the instruction and start the client
    !pause / !resume      suspend or resume the client process
    !stop                 stop the client
    !status               client/server/GPU summary
    !health               raw /health fields
    !help                 this list
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://discord.com/api/v10"
USER_AGENT = "Lumine2-SM75-GUI (discord bridge, v1)"
MAX_MESSAGE = 1900

HELP_TEXT = (
    "Lumine2 远程指令：\n"
    "`!task <指令>` 设置任务并启动\n"
    "`!pause` / `!resume` 暂停 / 继续\n"
    "`!stop` 停止 Client\n"
    "`!status` 状态摘要\n"
    "`!health` 服务端 /health\n"
    "`!help` 本帮助\n"
    "直接发文字等同于 `!task`。"
)


@dataclass(frozen=True)
class DiscordConfig:
    token: str = ""
    channel_id: str = ""
    owner_id: str = ""
    poll_seconds: float = 2.5

    @property
    def ready(self) -> bool:
        return bool(self.token and self.channel_id)


class DiscordError(RuntimeError):
    pass


def parse_command(text: str) -> tuple[str, str]:
    """Return ``(command, argument)``; plain text becomes a task."""
    stripped = (text or "").strip()
    if not stripped:
        return "", ""
    if stripped.startswith("!"):
        head, _, rest = stripped[1:].partition(" ")
        return head.strip().lower(), rest.strip()
    return "task", stripped


def chunk_message(text: str, limit: int = MAX_MESSAGE) -> list[str]:
    """Split long text on line boundaries so Discord accepts it."""
    text = (text or "").strip()
    if not text:
        return []
    chunks: list[str] = []
    current = ""
    for line in text.splitlines():
        while len(line) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:limit])
            line = line[limit:]
        if len(current) + len(line) + 1 > limit:
            chunks.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        chunks.append(current)
    return chunks


class HttpTransport:
    """Minimal Discord REST client."""

    def __init__(self, token: str, timeout: float = 20.0) -> None:
        self.token = token
        self.timeout = timeout

    def request(self, method: str, path: str, payload: dict | None = None):
        url = path if path.startswith("http") else API + path
        data = None
        headers = {
            "Authorization": f"Bot {self.token}",
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            if exc.code == 429:
                raise DiscordError(f"rate limited: {detail}") from exc
            raise DiscordError(f"HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise DiscordError(f"network: {exc.reason}") from exc
        if not body:
            return {}
        try:
            return json.loads(body)
        except ValueError as exc:
            raise DiscordError("响应不是 JSON") from exc


class DiscordBridge:
    """Poll one channel, dispatch commands, post model output."""

    def __init__(self, config: DiscordConfig, handlers: dict, *,
                 transport=None, log=print) -> None:
        self.config = config
        self.handlers = handlers
        self.transport = transport or HttpTransport(config.token)
        self.log = log
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_id = ""
        self._sent_ids: set[str] = set()
        self.last_error = ""
        self.received = 0
        self.sent = 0

    # -- lifecycle --------------------------------------------------------

    def start(self) -> bool:
        if not self.config.ready:
            self.last_error = "缺少 bot token 或频道 ID"
            return False
        if self._thread is not None:
            return True
        self._thread = threading.Thread(target=self._run, name="discord-bridge", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    # -- transport helpers -------------------------------------------------

    def _messages(self, after: str) -> list[dict]:
        query = {"limit": "20"}
        if after:
            query["after"] = after
        path = (f"/channels/{self.config.channel_id}/messages?"
                + urllib.parse.urlencode(query))
        data = self.transport.request("GET", path)
        return data if isinstance(data, list) else []

    def send(self, text: str) -> None:
        for chunk in chunk_message(text):
            path = f"/channels/{self.config.channel_id}/messages"
            try:
                self.transport.request("POST", path, {"content": chunk})
                self.sent += 1
            except DiscordError as exc:
                self.last_error = str(exc)
                self.log(f"discord send failed: {exc}")

    def publish(self, text: str) -> None:
        """Post model output if the bridge is running (never blocks the caller)."""
        if not self.running or not (text or "").strip():
            return
        threading.Thread(target=self.send, args=(text,), daemon=True,
                         name="discord-publish").start()

    # -- command routing ---------------------------------------------------

    def handle_message(self, message: dict) -> str:
        author = message.get("author") or {}
        if author.get("bot") or message.get("webhook_id"):
            return ""
        owner = (self.config.owner_id or "").strip()
        if owner and str(author.get("id") or "") != owner:
            return ""
        message_id = str(message.get("id") or "")
        if message_id and message_id in self._sent_ids:
            return ""
        command, argument = parse_command(str(message.get("content") or ""))
        self.received += 1
        handler = self.handlers.get(command)
        if command in ("", "help") or handler is None:
            return HELP_TEXT
        try:
            reply = handler(argument) if argument else handler()
        except TypeError:
            reply = handler()
        except Exception as exc:  # noqa: BLE001 - report instead of dying
            return f"`{command}` 失败：{type(exc).__name__}: {exc}"
        return str(reply or f"`{command}` 完成")

    def poll_once(self) -> int:
        after = self._last_id
        messages = self._messages(after)
        if not messages:
            return 0
        handled = 0
        for message in sorted(messages, key=lambda item: int(item.get("id") or 0)):
            self._last_id = max(self._last_id, str(message.get("id") or ""),
                                key=lambda value: int(value or 0))
            reply = self.handle_message(message)
            if reply:
                self.send(reply)
                handled += 1
        return handled

    def _run(self) -> None:
        # Skip the backlog: only react to messages sent after the bridge starts.
        try:
            latest = self._messages("")
            if latest:
                self._last_id = max(str(item.get("id") or "0") for item in latest)
        except DiscordError as exc:
            self.last_error = str(exc)
        self.send("Lumine2 已连接 · 发送 `!help` 查看指令")
        while not self._stop.wait(max(1.0, self.config.poll_seconds)):
            try:
                self.poll_once()
            except DiscordError as exc:
                self.last_error = str(exc)
                self._stop.wait(3.0)
