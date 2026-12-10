"""Live SM75 HTTP smoke test; requires a running server and local test screenshot.

Usage from server/:
    .venv/bin/python tests/sm75_live_smoke.py
    .venv/bin/python tests/sm75_live_smoke.py --url http://127.0.0.1:8000 \
        --frame tests/test_data/screenshots/corridor.png

No game client or keyboard/mouse input is used. The reply is validated with the
project's own action parser and the command exits nonzero on HTTP/format errors.
"""
from __future__ import annotations

import argparse
import base64
from io import BytesIO
import json
from pathlib import Path
import sys
import time
import urllib.request

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sash.protocol.action_validation import parse_output


def _json_request(url: str, body: dict | None, timeout: float, method: str = "GET"):
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response), dict(response.headers)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--frame", type=Path, default=ROOT / "tests/test_data/screenshots/corridor.png")
    parser.add_argument("--instruction", default="Observe the scene and choose a safe action.")
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--timeout", type=float, default=1800.0)
    args = parser.parse_args()

    base_url = args.url.rstrip("/")
    health, _ = _json_request(base_url + "/health", None, timeout=30.0)
    if health.get("status") != "ok":
        raise RuntimeError(f"Server is not healthy: {health}")

    image = Image.open(args.frame).convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS)
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    frame = base64.b64encode(buffer.getvalue()).decode("ascii")
    system = (ROOT / "sash/assets/default_prompt.txt").read_text(encoding="utf-8")
    system = system.replace("<thinking_mode>", "Adaptive Thinking").replace("<instruction>", args.instruction)
    body = {
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + frame}},
            ]},
        ],
        "max_tokens": args.max_tokens,
        "action_only": True,
        "stream": False,
    }

    started = time.perf_counter()
    response, headers = _json_request(
        base_url + "/v1/chat/completions", body, timeout=args.timeout, method="POST",
    )
    wall_ms = (time.perf_counter() - started) * 1000.0
    reply = response["choices"][0]["message"]["content"]
    thought, actions = parse_output(reply)
    if len(actions) != 6:
        raise RuntimeError(f"Expected six action slices, got {len(actions)}")

    timing = headers.get("X-Evaluation-Timing") or headers.get("x-evaluation-timing")
    result = {
        "status": "passed",
        "gpu": health.get("gpu"),
        "gpu_uuid": health.get("gpu_uuid"),
        "capability": health.get("capability"),
        "arch_name": health.get("arch_name"),
        "tp_size": health.get("tp_size"),
        "kv_backend": health.get("kv_backend"),
        "attention_backend": health.get("attention_backend"),
        "max_len": health.get("max_len"),
        "finish_reason": response["choices"][0]["finish_reason"],
        "usage": response.get("usage"),
        "latency_ms": response.get("_latency_ms"),
        "gpu_wall_ms": response.get("_gpu_wall_ms"),
        "client_wall_ms": round(wall_ms, 1),
        "server_timing": json.loads(timing) if timing else None,
        "thought": thought,
        "reply": reply,
        "action_slices": actions,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
