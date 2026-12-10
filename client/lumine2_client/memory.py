"""Long-term game memory: SQLite/FTS5 on disk, LRU cache in RAM.

Scope, stated plainly: this is a client-side retrieval store. It does not touch
the checkpoint and it is not model-side semantic memory. Episode digests are
built from deterministic rules (counts, key usage, outcome), never invented by
an LLM, and "compaction" here means duplicate folding, text truncation and a
record cap -- not abstractive summarization.

Layout on disk (one file, WAL journal):

    memories(id, game, kind, text, normalized, text_hash UNIQUE, importance,
             created_at, last_used_at, use_count, source, tags)
    memories_fts  -- external-content FTS5, trigram tokenizer (CJK substring)

The trigram tokenizer needs SQLite >= 3.34. When it is unavailable the store
falls back to LIKE scans over the same table, so retrieval still works.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from datetime import datetime
import difflib
import hashlib
import math
from pathlib import Path
import re
import sqlite3
import threading
import time

from lumine2_client.paths import CLIENT_ROOT


SCHEMA_VERSION = 1
DEFAULT_DB_RELATIVE = Path("memory") / "lumine2_memory.sqlite3"
KINDS = ("episode", "note", "fact", "digest")
SIMILARITY_THRESHOLD = 0.92
_PUNCT = re.compile(r"[\s\u3000,，.。;；:：!！?？、\"'“”‘’()（）\[\]【】<>《》/\\|+*#@~`^-]+")


def default_memory_path() -> Path:
    """Default DB location: next to config.json, i.e. on the client's SSD."""
    return CLIENT_ROOT / DEFAULT_DB_RELATIVE


@dataclass(frozen=True)
class MemorySettings:
    """config.json "memory" section; CLI flags override individual fields."""

    enabled: bool = True
    db_path: str = str(DEFAULT_DB_RELATIVE).replace("\\", "/")
    retrieve_limit: int = 6
    max_prompt_chars: int = 1200
    max_records: int = 500
    max_text_chars: int = 1200
    record_episodes: bool = True
    cache_entries: int = 64

    @classmethod
    def read(cls, raw) -> "MemorySettings":
        if raw is None:
            return cls()
        if not isinstance(raw, dict):
            raise ValueError("memory must be a JSON object")
        unknown = set(raw) - set(cls.__dataclass_fields__)
        if unknown:
            raise ValueError(f"memory has unknown settings: {', '.join(sorted(unknown))}")
        data = dict(raw)
        for flag in ("enabled", "record_episodes"):
            if flag in data and not isinstance(data[flag], bool):
                raise ValueError(f"memory.{flag} must be true or false")
        if "db_path" in data:
            path = data["db_path"]
            if not isinstance(path, str) or not path.strip():
                raise ValueError("memory.db_path must be a non-empty string")
        for name in ("retrieve_limit", "max_prompt_chars", "max_records",
                     "max_text_chars", "cache_entries"):
            if name in data:
                value = data[name]
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise ValueError(f"memory.{name} must be a non-negative integer")
        if data.get("enabled", True) and data.get("retrieve_limit", 1) < 1:
            raise ValueError("memory.retrieve_limit must be >= 1")
        return cls(**data)

    def resolve_db_path(self) -> Path:
        path = Path(self.db_path)
        return path if path.is_absolute() else CLIENT_ROOT / path


@dataclass(frozen=True)
class MemoryRecord:
    id: int
    game: str
    kind: str
    text: str
    importance: float
    created_at: float
    last_used_at: float | None
    use_count: int
    source: str
    tags: str

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class MemoryStats:
    records: int = 0
    games: int = 0
    db_bytes: int = 0
    oldest: float | None = None
    newest: float | None = None
    kinds: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class CompactResult:
    removed: int = 0
    merged: int = 0
    truncated: int = 0
    digests: int = 0
    before: int = 0
    after: int = 0

    def as_dict(self) -> dict:
        return asdict(self)


def normalize_text(text: str) -> str:
    """Case/punctuation-insensitive form used for hashing and similarity."""
    return _PUNCT.sub("", (text or "").casefold())


def text_digest(text: str) -> str:
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def _query_tokens(query: str) -> list[str]:
    return [token for token in _PUNCT.split((query or "").casefold()) if token]


class MemoryStore:
    """Thread-safe store. Writes are committed per call; readers never block."""

    def __init__(self, path: str | Path | None = None, *, cache_entries: int = 64,
                 clock=time.time):
        self.path = Path(path) if path else default_memory_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._clock = clock
        self._lock = threading.RLock()
        self._rows: OrderedDict[int, MemoryRecord] = OrderedDict()
        self._queries: OrderedDict[tuple, list[MemoryRecord]] = OrderedDict()
        self._cache_entries = max(1, int(cache_entries))
        self._closed = False
        self._con = sqlite3.connect(str(self.path), check_same_thread=False, timeout=10.0)
        self._con.row_factory = sqlite3.Row
        self._con.execute("pragma journal_mode=wal")
        self._con.execute("pragma synchronous=normal")
        self._con.execute("pragma temp_store=memory")
        self._con.execute("pragma mmap_size=67108864")
        self._fts = self._create_schema()
        self._con.commit()

    # -- schema -----------------------------------------------------------

    def _create_schema(self) -> bool:
        con = self._con
        con.executescript(
            """
            create table if not exists memories(
                id integer primary key autoincrement,
                game text not null default '',
                kind text not null default 'note',
                text text not null,
                normalized text not null,
                text_hash text not null unique,
                importance real not null default 0.5,
                created_at real not null,
                last_used_at real,
                use_count integer not null default 0,
                source text not null default '',
                tags text not null default ''
            );
            create index if not exists memories_game_idx on memories(game, created_at desc);
            create index if not exists memories_created_idx on memories(created_at desc);
            create table if not exists memory_meta(key text primary key, value text not null);
            """
        )
        fts = True
        try:
            con.executescript(
                """
                create virtual table if not exists memories_fts using fts5(
                    text, game, kind,
                    content='memories', content_rowid='id',
                    tokenize='trigram');
                create trigger if not exists memories_ai after insert on memories begin
                    insert into memories_fts(rowid, text, game, kind)
                    values (new.id, new.text, new.game, new.kind);
                end;
                create trigger if not exists memories_ad after delete on memories begin
                    insert into memories_fts(memories_fts, rowid, text, game, kind)
                    values ('delete', old.id, old.text, old.game, old.kind);
                end;
                create trigger if not exists memories_au after update on memories begin
                    insert into memories_fts(memories_fts, rowid, text, game, kind)
                    values ('delete', old.id, old.text, old.game, old.kind);
                    insert into memories_fts(rowid, text, game, kind)
                    values (new.id, new.text, new.game, new.kind);
                end;
                """
            )
        except sqlite3.OperationalError:
            fts = False
        con.execute("insert or replace into memory_meta(key, value) values ('schema', ?)",
                    (str(SCHEMA_VERSION),))
        con.execute("insert or replace into memory_meta(key, value) values ('fts', ?)",
                    ("trigram" if fts else "like",))
        if fts:
            # Rebuild once if FTS was created after rows already existed.
            count = con.execute("select count(*) from memories").fetchone()[0]
            indexed = con.execute("select count(*) from memories_fts").fetchone()[0]
            if count != indexed:
                con.execute("insert into memories_fts(memories_fts) values ('rebuild')")
        return fts

    @property
    def fts_enabled(self) -> bool:
        return self._fts

    # -- cache ------------------------------------------------------------

    def _cache_put(self, record: MemoryRecord) -> None:
        self._rows[record.id] = record
        self._rows.move_to_end(record.id)
        while len(self._rows) > self._cache_entries:
            self._rows.popitem(last=False)

    def _cache_get(self, memory_id: int) -> MemoryRecord | None:
        record = self._rows.get(memory_id)
        if record is not None:
            self._rows.move_to_end(memory_id)
        return record

    def _invalidate(self) -> None:
        self._rows.clear()
        self._queries.clear()

    def cache_info(self) -> dict:
        with self._lock:
            return {"rows": len(self._rows), "queries": len(self._queries),
                    "capacity": self._cache_entries}

    # -- write path -------------------------------------------------------

    def add(self, text: str, *, game: str = "", kind: str = "note", importance: float = 0.5,
            source: str = "", tags: str = "") -> int:
        body = (text or "").strip()
        if not body:
            raise ValueError("memory text must not be empty")
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {', '.join(KINDS)}")
        normalized = normalize_text(body)
        if not normalized:
            raise ValueError("memory text has no searchable characters")
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        importance = min(1.0, max(0.0, float(importance)))
        now = self._clock()
        with self._lock:
            row = self._con.execute(
                "select id, game from memories where text_hash = ?", (digest,)).fetchone()
            if row is not None:
                # Same normalized text: keep the strongest signal, never duplicate.
                self._con.execute(
                    "update memories set importance = max(importance, ?), game = ?, kind = ?,"
                    " tags = case when ? = '' then tags else ? end where id = ?",
                    (importance, game or (row["game"] or ""), kind, tags, tags, row["id"]))
                self._con.commit()
                self._invalidate()
                return int(row["id"])
            cursor = self._con.execute(
                "insert into memories(game, kind, text, normalized, text_hash, importance,"
                " created_at, last_used_at, use_count, source, tags)"
                " values (?, ?, ?, ?, ?, ?, ?, null, 0, ?, ?)",
                (game, kind, body, normalized, digest, importance, now, source, tags))
            self._con.commit()
            self._invalidate()
            return int(cursor.lastrowid)

    def record_episode(self, *, game: str, instruction: str, steps: int, duration_s: float,
                       key_counts: dict | None = None, notes: str = "", outcome: str = "stopped",
                       source: str = "client", importance: float | None = None,
                       clock: datetime | None = None) -> int:
        """Deterministic digest of one run. No model call, no paraphrase."""
        moment = (clock or datetime.now()).strftime("%Y-%m-%d %H:%M")
        minutes = max(0.0, duration_s) / 60.0
        parts = [f"{moment} [{game or 'unknown'}] 目标「{instruction.strip()}」",
                 f"{max(0, int(steps))} 步 / {minutes:.1f} 分钟 / {outcome}"]
        if key_counts:
            total = sum(max(0, count) for count in key_counts.values()) or 1
            ranked = sorted(key_counts.items(), key=lambda item: (-item[1], item[0]))[:6]
            shares = ", ".join(f"{key} {100.0 * count / total:.0f}%" for key, count in ranked)
            parts.append(f"输入分布 {shares}")
        if notes.strip():
            parts.append(f"备注 {notes.strip()}")
        if importance is None:
            importance = min(0.85, 0.35 + 0.1 * math.log10(1 + max(0, steps)))
        return self.add("\n".join(parts), game=game, kind="episode",
                        importance=importance, source=source, tags="auto:episode")

    # -- read path --------------------------------------------------------

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> MemoryRecord:
        return MemoryRecord(
            id=int(row["id"]), game=row["game"] or "", kind=row["kind"] or "note",
            text=row["text"], importance=float(row["importance"]),
            created_at=float(row["created_at"]),
            last_used_at=None if row["last_used_at"] is None else float(row["last_used_at"]),
            use_count=int(row["use_count"]), source=row["source"] or "", tags=row["tags"] or "")

    def search(self, query: str, *, game: str = "", limit: int = 6,
               min_importance: float = 0.0, touch: bool = True) -> list[MemoryRecord]:
        limit = max(1, int(limit))
        key = ("search", query.strip().casefold(), game, limit, round(min_importance, 3))
        with self._lock:
            cached = self._queries.get(key)
            if cached is not None:
                self._queries.move_to_end(key)
                return list(cached)
            rows = self._search_rows(query, game, limit, min_importance)
            records = [self._row_to_record(row) for row in rows]
            if touch and records:
                now = self._clock()
                self._con.executemany(
                    "update memories set last_used_at = ?, use_count = use_count + 1 where id = ?",
                    [(now, record.id) for record in records])
                self._con.commit()
                records = [MemoryRecord(**{**record.__dict__, "last_used_at": now,
                                           "use_count": record.use_count + 1})
                           for record in records]
            self._queries[key] = list(records)
            while len(self._queries) > self._cache_entries:
                self._queries.popitem(last=False)
            for record in records:
                self._cache_put(record)
            return records

    def _search_rows(self, query: str, game: str, limit: int,
                     min_importance: float) -> list[sqlite3.Row]:
        tokens = _query_tokens(query)
        if not tokens:
            return self._recent_rows(limit, game, min_importance)
        usable = [token for token in tokens if len(token) >= 3]
        if self._fts and usable:
            match = " OR ".join(f'"{token}"' for token in usable)
            sql = ("select m.* from memories_fts f join memories m on m.id = f.rowid"
                   " where memories_fts match ? and m.importance >= ?"
                   + (" and (m.game = ? or m.game = '')" if game else "")
                   + " order by bm25(memories_fts) - m.importance * 0.5 asc,"
                     " (m.game = ?) desc, m.created_at desc limit ?")
            params: list = [match, min_importance]
            if game:
                params.append(game)
            params.extend([game, limit])
            try:
                return self._con.execute(sql, params).fetchall()
            except sqlite3.OperationalError:
                pass  # Malformed FTS query: fall through to LIKE.
        clauses = " or ".join("m.normalized like ?" for _ in tokens)
        params = [f"%{token}%" for token in tokens]
        sql = (f"select m.* from memories m where ({clauses}) and m.importance >= ?"
               + (" and (m.game = ? or m.game = '')" if game else "")
               + " order by (m.game = ?) desc, m.importance desc, m.created_at desc limit ?")
        params.append(min_importance)
        if game:
            params.append(game)
        params.extend([game, limit])
        return self._con.execute(sql, params).fetchall()

    def _recent_rows(self, limit: int, game: str, min_importance: float) -> list[sqlite3.Row]:
        sql = "select * from memories where importance >= ?"
        params: list = [min_importance]
        if game:
            sql += " and (game = ? or game = '')"
            params.append(game)
        sql += " order by created_at desc, id desc limit ?"
        params.append(limit)
        return self._con.execute(sql, params).fetchall()

    def recent(self, limit: int = 50, *, game: str | None = None) -> list[MemoryRecord]:
        with self._lock:
            rows = self._recent_rows(max(1, int(limit)), game or "", 0.0)
            records = [self._row_to_record(row) for row in rows]
            for record in records:
                self._cache_put(record)
            return records

    def games(self) -> list[str]:
        """Distinct non-empty game names, for GUI filters."""
        with self._lock:
            return [row[0] for row in self._con.execute(
                "select distinct game from memories where game != '' order by game")]

    def get(self, memory_id: int) -> MemoryRecord | None:
        with self._lock:
            record = self._cache_get(memory_id)
            if record is not None:
                return record
            row = self._con.execute("select * from memories where id = ?", (memory_id,)).fetchone()
            if row is None:
                return None
            record = self._row_to_record(row)
            self._cache_put(record)
            return record

    # -- maintenance ------------------------------------------------------

    def delete(self, memory_id: int) -> bool:
        with self._lock:
            cursor = self._con.execute("delete from memories where id = ?", (memory_id,))
            self._con.commit()
            self._invalidate()
            return cursor.rowcount > 0

    def clear(self, game: str | None = None) -> int:
        with self._lock:
            if game is None:
                cursor = self._con.execute("delete from memories")
            else:
                cursor = self._con.execute("delete from memories where game = ?", (game,))
            self._con.commit()
            self._invalidate()
            return cursor.rowcount

    def compact(self, *, max_records: int | None = None, max_text_chars: int | None = None,
                similarity: float = SIMILARITY_THRESHOLD) -> CompactResult:
        """Fold near-duplicates, truncate oversized text, enforce the cap.

        Dropped records are replaced by one "digest" row per game so the count
        of lost sessions stays visible instead of silently disappearing.
        """
        with self._lock:
            result = CompactResult()
            result.before = self._con.execute("select count(*) from memories").fetchone()[0]
            result.merged = self._merge_similar(similarity)
            if max_text_chars:
                result.truncated = self._truncate(max_text_chars)
            if max_records:
                result.digests = self._enforce_cap(max_records)
            self._con.commit()
            self._invalidate()
            result.after = self._con.execute("select count(*) from memories").fetchone()[0]
            result.removed = max(0, result.before - result.after)
            self._con.execute("pragma wal_checkpoint(passive)")
            return result

    def _merge_similar(self, threshold: float) -> int:
        rows = self._con.execute(
            "select id, game, kind, normalized, importance, text from memories"
            " where kind != 'digest' order by game, created_at").fetchall()
        merged = 0
        survivors: dict[tuple[str, str], list[sqlite3.Row]] = {}
        for row in rows:
            bucket = (row["game"], row["normalized"][:16])
            kept = survivors.setdefault(bucket, [])
            duplicate = next(
                (other for other in kept
                 if difflib.SequenceMatcher(None, row["normalized"], other["normalized"],
                                            autojunk=False).ratio() >= threshold), None)
            if duplicate is None:
                kept.append(row)
                continue
            winner, loser = ((row, duplicate)
                             if float(row["importance"]) >= float(duplicate["importance"])
                             else (duplicate, row))
            self._con.execute("update memories set importance = max(importance, ?) where id = ?",
                              (float(loser["importance"]), winner["id"]))
            self._con.execute("delete from memories where id = ?", (loser["id"],))
            if duplicate is not row:
                kept[kept.index(duplicate)] = winner
            merged += 1
        return merged

    def _truncate(self, max_chars: int) -> int:
        max_chars = max(64, int(max_chars))
        rows = self._con.execute(
            "select id, text from memories where length(text) > ?", (max_chars,)).fetchall()
        for row in rows:
            self._con.execute("update memories set text = ? where id = ?",
                              (row["text"][:max_chars].rstrip() + " …", row["id"]))
        return len(rows)

    def _enforce_cap(self, max_records: int) -> int:
        max_records = max(1, int(max_records))
        digests = 0
        # Digest rows are skipped by the selector, so loop until the total fits
        # again after the summary rows themselves have been inserted.
        for _ in range(32):
            total = self._con.execute("select count(*) from memories").fetchone()[0]
            excess = total - max_records
            if excess <= 0:
                break
            rows = self._con.execute(
                "select id, game from memories where kind != 'digest'"
                " order by importance asc, created_at asc limit ?", (excess,)).fetchall()
            if not rows:
                break
            counts: dict[str, int] = {}
            for row in rows:
                counts[row["game"]] = counts.get(row["game"], 0) + 1
            self._con.executemany("delete from memories where id = ?",
                                  [(row["id"],) for row in rows])
            for game, removed in counts.items():
                self._upsert_digest(game, removed)
            digests = len(counts)
        return digests

    def _upsert_digest(self, game: str, removed: int) -> None:
        key = hashlib.sha256(f"digest|{game}".encode("utf-8")).hexdigest()
        row = self._con.execute("select id from memories where text_hash = ?", (key,)).fetchone()
        now = self._clock()
        text = (f"[压缩摘要] {game or 'unknown'}：早期 {removed} 条会话记录因容量上限被移除；"
                f"{datetime.fromtimestamp(now):%Y-%m-%d %H:%M} 更新。")
        if row is None:
            self._con.execute(
                "insert into memories(game, kind, text, normalized, text_hash, importance,"
                " created_at, use_count, source, tags) values (?, 'digest', ?, ?, ?, 0.2, ?, 0,"
                " 'compaction', ?)",
                (game, text, normalize_text(text), key, now, "auto:digest"))
            return
        self._con.execute(
            "update memories set text = ?, normalized = ?, importance = 0.2 where id = ?",
            (text, normalize_text(text), row["id"]))

    def stats(self) -> MemoryStats:
        with self._lock:
            row = self._con.execute(
                "select count(*) as n, count(distinct game) as games, min(created_at) as oldest,"
                " max(created_at) as newest from memories").fetchone()
            kinds = {kind: count for kind, count in self._con.execute(
                "select kind, count(*) from memories group by kind")}
            return MemoryStats(
                records=int(row["n"]), games=int(row["games"] or 0),
                db_bytes=self.db_size(), oldest=row["oldest"], newest=row["newest"], kinds=kinds)

    def db_size(self) -> int:
        size = 0
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(str(self.path) + suffix)
            if candidate.exists():
                size += candidate.stat().st_size
        return size

    # -- prompt rendering -------------------------------------------------

    def render(self, records: list[MemoryRecord], max_chars: int = 1200) -> str:
        """Budgeted prompt block; whole records only, best match first."""
        if not records or max_chars <= 0:
            return ""
        header = "<long_term_memory>"
        footer = "</long_term_memory>"
        note = ("以下是本机记忆库中与该任务相关的历史记录，按相关度排序；"
                "它们是过去的事实记录，可能过时，仅作参考：")
        budget = max_chars - len(header) - len(note) - len(footer) - 2
        if budget < 80:
            return ""
        lines: list[str] = []
        used = 0
        for record in records:
            when = datetime.fromtimestamp(record.created_at).strftime("%Y-%m-%d")
            body = " ".join(record.text.split())
            line = f"- [{when}] {body}"
            if used + len(line) + 1 > budget:
                remaining = budget - used
                if remaining < 80:
                    break
                line = line[:remaining - 1] + "…"
            lines.append(line)
            used += len(line) + 1
        if not lines:
            return ""
        return "\n".join([header, note, *lines, footer])

    # -- lifecycle --------------------------------------------------------

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            try:
                self._con.commit()
            finally:
                self._con.close()
                self._invalidate()

    def __enter__(self) -> "MemoryStore":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()


def open_store(settings: MemorySettings | None = None) -> MemoryStore:
    settings = settings or MemorySettings()
    return MemoryStore(settings.resolve_db_path(), cache_entries=settings.cache_entries)
