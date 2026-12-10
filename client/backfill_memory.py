"""Import past execution logs into the long-term memory database.

Only metadata is imported: the instruction, the number of steps, the wall-clock
span and the run's own start time. Frames are never read into memory and the
script invents no summary text -- each row is the same deterministic digest the
client writes at the end of a run, with "回填" as the outcome.

Usage:
    python backfill_memory.py --dry-run
    python backfill_memory.py --limit 20
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import re

from lumine2_client.memory import MemorySettings, MemoryStore
from lumine2_client.paths import CLIENT_ROOT


NAME_PATTERN = re.compile(r"_(?P<stamp>\d{8}_\d{6})(?:_\d+)?\.jsonl$")


def parse_start(path: Path) -> datetime | None:
    match = NAME_PATTERN.search(path.name)
    if not match:
        return None
    try:
        return datetime.strptime(match.group("stamp"), "%Y%m%d_%H%M%S")
    except ValueError:
        return None


def read_instruction(path: Path, limit: int = 1 << 20) -> str:
    """Instruction from the first record, without loading its frame into memory."""
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            head = handle.read(limit)
    except OSError:
        return ""
    match = re.search(r'"instruction"\s*:\s*"((?:[^"\\]|\\.)*)"', head)
    if not match:
        return ""
    try:
        return json.loads(f'"{match.group(1)}"').strip()
    except json.JSONDecodeError:
        return match.group(1).strip()


def count_steps(path: Path) -> int:
    count = 0
    with path.open("rb") as handle:
        for _ in handle:
            count += 1
    return count


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=CLIENT_ROOT / "execution_data")
    parser.add_argument("--game", default="genshin_impact_cn")
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=20, help="Most recent N logs (0 = all)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    logs = sorted((path for path in args.dir.glob("*.jsonl")
                   if not path.name.endswith(".server.jsonl")),
                  key=lambda path: path.stat().st_mtime, reverse=True)
    if args.limit:
        logs = logs[:args.limit]
    if not logs:
        print(f"No execution logs in {args.dir}")
        return 1

    settings = MemorySettings()
    db_path = args.db or settings.resolve_db_path()
    store = None if args.dry_run else MemoryStore(db_path, cache_entries=settings.cache_entries)
    imported = 0
    try:
        for path in logs:
            started = parse_start(path)
            instruction = read_instruction(path)
            steps = count_steps(path)
            if started is None or not instruction or steps <= 0:
                print(f"skip {path.name}: missing timestamp/instruction/steps")
                continue
            duration = max(0.0, path.stat().st_mtime - started.timestamp())
            if args.dry_run:
                print(f"[dry-run] {path.name}: {steps} steps, {duration / 60:.1f} min, "
                      f"{instruction[:40]}")
                continue
            memory_id = store.record_episode(
                game=args.game, instruction=instruction, steps=steps, duration_s=duration,
                notes=f"由执行日志 {path.name} 回填（无按键统计）", outcome="回填",
                clock=started, source="backfill")
            imported += 1
            print(f"#{memory_id} {path.name}: {steps} steps, {duration / 60:.1f} min")
        if store is not None:
            stats = store.stats()
            result = store.compact(max_records=settings.max_records,
                                   max_text_chars=settings.max_text_chars)
            print(f"Imported {imported} episode(s); {stats.records} record(s), "
                  f"{stats.db_bytes / 1024:.1f} KiB, compacted {result.merged} duplicate(s)")
            print(f"Database: {store.path}")
    finally:
        if store is not None:
            store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
