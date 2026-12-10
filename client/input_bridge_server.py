"""SYSTEM input bridge: accepts key/mouse events over loopback and injects them.

Run as SYSTEM in the interactive desktop session (PsExec -s -i 1), while the
Client stays at Medium integrity for Windows Graphics Capture. This bypasses
UIPI when the game runs at High integrity.
"""
import json
import socket
import threading
import time
from pathlib import Path

from lumine2_client.env.windows_input import _send_mouse, set_key

HOST = "127.0.0.1"
PORT = 8765
LOG = Path(__file__).with_name("input_bridge.log")


def log(message):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")


def handle(conn):
    with conn:
        reader = conn.makefile("r", encoding="utf-8")
        for line in reader:
            try:
                msg = json.loads(line)
                if msg.get("op") == "key":
                    ok = set_key(str(msg["key"]), bool(msg["pressed"]))
                elif msg.get("op") == "mouse":
                    ok = _send_mouse(int(msg["dx"]), int(msg["dy"]),
                                     int(msg.get("data", 0)), int(msg["flags"]))
                else:
                    ok = False
            except (ValueError, KeyError, TypeError) as exc:
                log(f"bad request {line!r}: {exc}")
                ok = False
            conn.sendall((json.dumps({"ok": ok}) + "\n").encode("utf-8"))


def main():
    LOG.write_text("", encoding="utf-8")
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen(8)
    log(f"listening {HOST}:{PORT}")
    while True:
        conn, _ = server.accept()
        threading.Thread(target=handle, args=(conn,), daemon=True).start()


if __name__ == "__main__":
    main()
