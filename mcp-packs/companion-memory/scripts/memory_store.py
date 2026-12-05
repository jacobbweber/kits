#!/usr/bin/env python3
"""SQLite 3.45+ WAL + dual FTS5 store, v1->v2 migration, manifest sync, and telemetry ledger."""

from __future__ import annotations

import contextlib
import json
import sqlite3
import sys
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None  # type: ignore[assignment]

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from memory_markdown import (  # noqa: E402
    compute_file_fingerprint,
    parse_soul_markdown,
    parse_tier_markdown,
    render_archive_markdown,
    render_memory_markdown,
    render_soul_markdown,
    strip_mem_comments,
)
from memory_schema import (  # noqa: E402
    DEFAULT_SPARK_SOUL,
    SCHEMA_VERSION,
    SKILL_NAME,
    VALID_ENTRY_TYPES,
    VALID_EPISODE_OUTCOMES,
    VALID_FACT_CATEGORIES,
    VALID_FOCUS_STATUSES,
    VALID_LESSON_KINDS,
    VALID_LIFECYCLE_ACTIONS,
    VALID_TONES,
    VALID_VOLATILITIES,
    contains_raw_secret,
    expand_compound_shadows,
    normalize_tags,
    redact_secrets,
    resolve_memory_and_state_dirs,
    slugify_id,
    utc_now_iso,
)

__all__ = [
    "DEFAULT_SPARK_SOUL",
    "SCHEMA_VERSION",
    "SKILL_NAME",
    "VALID_ENTRY_TYPES",
    "VALID_EPISODE_OUTCOMES",
    "VALID_FACT_CATEGORIES",
    "VALID_FOCUS_STATUSES",
    "VALID_LESSON_KINDS",
    "VALID_LIFECYCLE_ACTIONS",
    "VALID_TONES",
    "VALID_VOLATILITIES",
    "MemoryStore",
    "contains_raw_secret",
    "parse_soul_markdown",
    "parse_tier_markdown",
    "redact_secrets",
    "render_archive_markdown",
    "render_memory_markdown",
    "render_soul_markdown",
    "resolve_memory_and_state_dirs",
    "slugify_id",
    "strip_mem_comments",
    "utc_now_iso",
]

MEMORY_V2_DDL: tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS mem_meta (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS file_manifest (
        rel_path TEXT PRIMARY KEY,
        mtime_ns INTEGER NOT NULL,
        size_bytes INTEGER NOT NULL,
        sha256_16 TEXT NOT NULL,
        synced_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS read_telemetry (
        entry_id TEXT PRIMARY KEY,
        entry_type TEXT NOT NULL,
        hit_count INTEGER NOT NULL DEFAULT 1,
        last_accessed_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS souls (
        soul_id TEXT PRIMARY KEY,
        display_name TEXT NOT NULL,
        tone TEXT NOT NULL DEFAULT 'balanced',
        ethos TEXT NOT NULL,
        traits_json TEXT NOT NULL DEFAULT '[]',
        rules_json TEXT NOT NULL DEFAULT '[]',
        updated_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS facts (
        fact_id TEXT PRIMARY KEY,
        category TEXT NOT NULL,
        key TEXT NOT NULL,
        value TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active',
        tier TEXT NOT NULL DEFAULT 'hot',
        volatility TEXT NOT NULL DEFAULT 'durable',
        pinned INTEGER NOT NULL DEFAULT 0,
        tags_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        last_accessed_at TEXT NOT NULL,
        hit_count INTEGER NOT NULL DEFAULT 1,
        valid_from TEXT NOT NULL,
        valid_until TEXT,
        supersedes_id TEXT,
        superseded_by TEXT
    )""",
    """CREATE UNIQUE INDEX IF NOT EXISTS idx_facts_active_cat_key
        ON facts(category, key) WHERE status = 'active'""",
    """CREATE TABLE IF NOT EXISTS focus_items (
        focus_id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active',
        tier TEXT NOT NULL DEFAULT 'hot',
        volatility TEXT NOT NULL DEFAULT 'project',
        pinned INTEGER NOT NULL DEFAULT 0,
        next_step TEXT NOT NULL DEFAULT '',
        blocker TEXT NOT NULL DEFAULT '',
        tags_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        last_accessed_at TEXT NOT NULL,
        hit_count INTEGER NOT NULL DEFAULT 1,
        completed_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS lessons (
        lesson_id TEXT PRIMARY KEY,
        kind TEXT NOT NULL,
        summary TEXT NOT NULL,
        context TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'active',
        tier TEXT NOT NULL DEFAULT 'hot',
        volatility TEXT NOT NULL DEFAULT 'durable',
        pinned INTEGER NOT NULL DEFAULT 0,
        tags_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        last_accessed_at TEXT NOT NULL,
        hit_count INTEGER NOT NULL DEFAULT 1,
        valid_from TEXT NOT NULL,
        valid_until TEXT,
        supersedes_id TEXT,
        superseded_by TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS episodes (
        episode_id TEXT PRIMARY KEY,
        outcome TEXT NOT NULL DEFAULT 'handoff',
        summary TEXT NOT NULL,
        next_step TEXT NOT NULL DEFAULT '',
        active_soul TEXT NOT NULL DEFAULT 'spark',
        status TEXT NOT NULL DEFAULT 'active',
        tier TEXT NOT NULL DEFAULT 'hot',
        volatility TEXT NOT NULL DEFAULT 'project',
        pinned INTEGER NOT NULL DEFAULT 0,
        tags_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        last_accessed_at TEXT NOT NULL,
        hit_count INTEGER NOT NULL DEFAULT 1,
        valid_from TEXT NOT NULL,
        valid_until TEXT,
        supersedes_id TEXT,
        superseded_by TEXT
    )""",
    """CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
        entry_id UNINDEXED,
        entry_type UNINDEXED,
        title,
        body,
        tags,
        shadow,
        tokenize='porter unicode61'
    )""",
    """CREATE VIRTUAL TABLE IF NOT EXISTS memory_trigram_fts USING fts5(
        entry_id UNINDEXED,
        entry_type UNINDEXED,
        text_all,
        tokenize='trigram'
    )""",
)


class MemoryStore:
    """Thread-safe SQLite WAL + dual FTS5 index, v1->v2 upgrader, and revision backup manager."""

    def __init__(self, state_dir: Path, memory_dir: Path | None = None, read_only: bool = False) -> None:
        self.state_dir = Path(state_dir).resolve()
        self.memory_dir = Path(memory_dir).resolve() if memory_dir else None
        self.read_only = bool(read_only)
        self.revisions_dir = self.state_dir / "revisions"
        self.db_path = self.state_dir / "memory.sqlite3"
        self.lock_path = self.state_dir / ".memory.lock"
        self.just_migrated_v1 = False
        self.ephemeral_readonly = False
        self._lock = threading.RLock()
        self._lock_depth = 0
        self._lock_fh: Any = None
        self._conn: sqlite3.Connection | None = None

    @contextlib.contextmanager
    def operation_lock(self) -> Iterator[None]:
        with self._lock:
            is_outer = self._lock_depth == 0
            if is_outer and not self.read_only and fcntl is not None:
                self.state_dir.mkdir(parents=True, exist_ok=True)
                fh = self.lock_path.open("a+", encoding="utf-8")
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
                self._lock_fh = fh
            self._lock_depth += 1
            try:
                yield
            finally:
                self._lock_depth -= 1
                if is_outer and self._lock_fh is not None:
                    fh_done = self._lock_fh
                    self._lock_fh = None
                    try:
                        if fcntl is not None:
                            fcntl.flock(fh_done.fileno(), fcntl.LOCK_UN)
                    finally:
                        fh_done.close()

    @property
    def conn(self) -> sqlite3.Connection:
        with self._lock:
            if self._conn is None:
                self._conn = self._open_connection()
            return self._conn

    def _new_ephemeral_conn(self, seed_telemetry: dict[str, tuple[str, int, str]] | None = None) -> sqlite3.Connection:
        self.ephemeral_readonly = True
        mem_c = sqlite3.connect(":memory:", check_same_thread=False)
        mem_c.row_factory = sqlite3.Row
        for ddl in MEMORY_V2_DDL:
            mem_c.execute(ddl)
        if seed_telemetry:
            mem_c.executemany(
                "INSERT INTO read_telemetry(entry_id, entry_type, hit_count, last_accessed_at) VALUES (?, ?, ?, ?)",
                [(eid, et, hc, la) for eid, (et, hc, la) in seed_telemetry.items()],
            )
        mem_c.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        mem_c.commit()
        return mem_c

    def switch_to_ephemeral_readonly(self) -> None:
        """Switch a `read_only` store to `:memory:` (carrying over existing `read_telemetry`) when disk Markdown changed."""
        with self._lock:
            seed: dict[str, tuple[str, int, str]] = {}
            if self._conn is not None:
                with contextlib.suppress(sqlite3.Error):
                    seed = {
                        str(r["entry_id"]): (str(r["entry_type"]), int(r["hit_count"]), str(r["last_accessed_at"]))
                        for r in self._conn.execute("SELECT entry_id, entry_type, hit_count, last_accessed_at FROM read_telemetry")
                    }
                self._conn.close()
            self._conn = self._new_ephemeral_conn(seed)

    def _open_connection(self) -> sqlite3.Connection:
        if self.read_only:
            seed_tel: dict[str, tuple[str, int, str]] = {}
            if self.db_path.is_file():
                ro_uri = f"file:{self.db_path}?mode=ro"
                c = sqlite3.connect(ro_uri, uri=True, check_same_thread=False, timeout=3.0)
                c.row_factory = sqlite3.Row
                ver = int((c.execute("PRAGMA user_version").fetchone() or (0,))[0])
                if ver == SCHEMA_VERSION:
                    c.execute("PRAGMA query_only=ON")
                    return c
                with contextlib.suppress(sqlite3.Error):
                    seed_tel = {
                        str(r["entry_id"]): (str(r["entry_type"]), int(r["hit_count"]), str(r["last_accessed_at"]))
                        for r in c.execute("SELECT entry_id, entry_type, hit_count, last_accessed_at FROM read_telemetry")
                    }
                c.close()
            return self._new_ephemeral_conn(seed_tel)

        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.revisions_dir.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=5.0)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.execute("PRAGMA busy_timeout=5000")

        user_ver = int((c.execute("PRAGMA user_version").fetchone() or (0,))[0])
        has_v1_facts = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='facts'").fetchone() is not None
        if user_ver < SCHEMA_VERSION and has_v1_facts:
            self._migrate_v1_to_v2(c)
            self.just_migrated_v1 = True
        elif user_ver < SCHEMA_VERSION:
            for ddl in MEMORY_V2_DDL:
                c.execute(ddl)
            c.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            c.commit()
        else:
            for ddl in MEMORY_V2_DDL:
                c.execute(ddl)
            c.commit()
        return c

    def _migrate_v1_to_v2(self, c: sqlite3.Connection) -> None:
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")
        backup_db_path = self.revisions_dir / f"{stamp}_v1-pre-migration_memory.sqlite3"
        with sqlite3.connect(str(backup_db_path)) as bkp_conn:
            c.backup(bkp_conn)

        if self.memory_dir and self.memory_dir.is_dir():
            for md_cand in (self.memory_dir / "IDENTITY.md", self.memory_dir / "MEMORY.md", *sorted((self.memory_dir / "souls").glob("*.md"))):
                if md_cand.is_file():
                    self.archive_file_revision(md_cand, "v1-pre-migration")

        existing_tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        old_facts = [dict(r) for r in c.execute("SELECT * FROM facts").fetchall()] if "facts" in existing_tables else []
        old_focus = [dict(r) for r in c.execute("SELECT * FROM focus_items").fetchall()] if "focus_items" in existing_tables else []
        old_lessons = [dict(r) for r in c.execute("SELECT * FROM lessons").fetchall()] if "lessons" in existing_tables else []
        old_checkins = [dict(r) for r in c.execute("SELECT * FROM checkins").fetchall()] if "checkins" in existing_tables else []

        now = utc_now_iso()
        c.execute("BEGIN IMMEDIATE")
        try:
            for tbl in ("facts", "focus_items", "lessons", "checkins", "memory_fts", "memory_trigram_fts"):
                c.execute(f"DROP TABLE IF EXISTS {tbl}")
            for ddl in MEMORY_V2_DDL:
                c.execute(ddl)

            for f in old_facts:
                ts = str(f.get("updated_at") or now)
                cat = str(f.get("category") or "preference")
                val = str(f.get("value") or "")
                fid = str(f["fact_id"])
                pin = 1 if cat == "profile" else int(f.get("pinned", 0))
                tags = json.dumps(normalize_tags(None, val, cat), ensure_ascii=False)
                c.execute(
                    """INSERT INTO facts(
                        fact_id, category, key, value, status, tier, volatility, pinned, tags_json,
                        created_at, updated_at, last_accessed_at, hit_count, valid_from, valid_until, supersedes_id, superseded_by
                    ) VALUES (?, ?, ?, ?, 'active', 'hot', 'durable', ?, ?, ?, ?, ?, 1, ?, NULL, NULL, NULL)""",
                    (fid, cat, str(f["key"]), val, pin, tags, ts, ts, ts, ts),
                )
                c.execute(
                    "INSERT OR REPLACE INTO read_telemetry(entry_id, entry_type, hit_count, last_accessed_at) VALUES (?, 'fact', 1, ?)",
                    (fid, ts),
                )

            for it in old_focus:
                ts = str(it.get("updated_at") or now)
                st = str(it.get("status") or "active")
                title = str(it.get("title") or "")
                fid = str(it["focus_id"])
                tags = json.dumps(normalize_tags(None, title, st), ensure_ascii=False)
                done_at = ts if st == "done" else None
                c.execute(
                    """INSERT INTO focus_items(
                        focus_id, title, status, tier, volatility, pinned, next_step, blocker, tags_json,
                        created_at, updated_at, last_accessed_at, hit_count, completed_at
                    ) VALUES (?, ?, ?, 'hot', 'project', 0, ?, ?, ?, ?, ?, ?, 1, ?)""",
                    (fid, title, st, str(it.get("next_step") or ""), str(it.get("blocker") or ""), tags, ts, ts, ts, done_at),
                )
                c.execute(
                    "INSERT OR REPLACE INTO read_telemetry(entry_id, entry_type, hit_count, last_accessed_at) VALUES (?, 'focus', 1, ?)",
                    (fid, ts),
                )

            for ls in old_lessons:
                ts = str(ls.get("created_at") or now)
                kind = str(ls.get("kind") or "lesson")
                summ = str(ls.get("summary") or "")
                lid = str(ls["lesson_id"])
                tags = json.dumps(normalize_tags(None, summ, kind), ensure_ascii=False)
                c.execute(
                    """INSERT INTO lessons(
                        lesson_id, kind, summary, context, status, tier, volatility, pinned, tags_json,
                        created_at, updated_at, last_accessed_at, hit_count, valid_from, valid_until, supersedes_id, superseded_by
                    ) VALUES (?, ?, ?, ?, 'active', 'hot', 'durable', 0, ?, ?, ?, ?, 1, ?, NULL, NULL, NULL)""",
                    (lid, kind, summ, str(ls.get("context") or ""), tags, ts, ts, ts, ts),
                )
                c.execute(
                    "INSERT OR REPLACE INTO read_telemetry(entry_id, entry_type, hit_count, last_accessed_at) VALUES (?, 'lesson', 1, ?)",
                    (lid, ts),
                )

            for chk in old_checkins:
                ts = str(chk.get("created_at") or now)
                raw_cid = str(chk.get("checkin_id") or "")
                eid = f"epi_{raw_cid[4:]}" if raw_cid.startswith("chk_") else (f"epi_{raw_cid}" if raw_cid else f"epi_{stamp[-8:]}")
                note = str(chk.get("note") or "")[:600]
                if not note.strip():
                    continue
                soul_id = str(chk.get("active_soul") or "spark")
                tags = json.dumps(normalize_tags(["checkin"], note, "checkin"), ensure_ascii=False)
                c.execute(
                    """INSERT OR REPLACE INTO episodes(
                        episode_id, outcome, summary, next_step, active_soul, status, tier, volatility, pinned, tags_json,
                        created_at, updated_at, last_accessed_at, hit_count, valid_from, valid_until, supersedes_id, superseded_by
                    ) VALUES (?, 'checkin', ?, '', ?, 'active', 'hot', 'project', 0, ?, ?, ?, ?, 1, ?, NULL, NULL, NULL)""",
                    (eid, note, soul_id, tags, ts, ts, ts, ts),
                )
                c.execute(
                    "INSERT OR REPLACE INTO read_telemetry(entry_id, entry_type, hit_count, last_accessed_at) VALUES (?, 'episode', 1, ?)",
                    (eid, ts),
                )

            c.execute("DELETE FROM mem_meta WHERE key = 'memory_md_mtime_ns'")
            c.execute("INSERT OR REPLACE INTO mem_meta(key, value) VALUES ('migrated_v1_at', ?)", (now,))
            c.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            c.commit()
        except sqlite3.Error:
            c.rollback()
            raise

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def archive_file_revision(self, file_path: Path, reason: str) -> str | None:
        if self.read_only or not file_path.is_file():
            return None
        self.revisions_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")
        dest = self.revisions_dir / f"{stamp}_{slugify_id(reason, 24)}_{file_path.name}"
        dest.write_text(file_path.read_text(encoding="utf-8"), encoding="utf-8")
        return str(dest)

    def upsert_telemetry(self, entry_id: str, entry_type: str, hit_count: int, last_accessed_at: str) -> None:
        if self.read_only and not self.ephemeral_readonly:
            return
        with self._lock:
            self.conn.execute(
                """INSERT INTO read_telemetry(entry_id, entry_type, hit_count, last_accessed_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(entry_id) DO UPDATE SET
                   hit_count = MAX(read_telemetry.hit_count, excluded.hit_count),
                   last_accessed_at = CASE
                       WHEN excluded.last_accessed_at >= read_telemetry.last_accessed_at THEN excluded.last_accessed_at
                       ELSE read_telemetry.last_accessed_at
                   END""",
                (entry_id, entry_type, int(hit_count), last_accessed_at),
            )

    def get_telemetry_map(self) -> dict[str, tuple[int, str]]:
        with self._lock:
            return {
                str(r["entry_id"]): (int(r["hit_count"]), str(r["last_accessed_at"]))
                for r in self.conn.execute("SELECT entry_id, hit_count, last_accessed_at FROM read_telemetry")
            }

    def sync_manifest(self, memory_root: Path) -> None:
        if self.read_only and not self.ephemeral_readonly:
            return
        now = utc_now_iso()
        candidates = [
            memory_root / "IDENTITY.md",
            memory_root / "MEMORY.md",
            memory_root / "ARCHIVE.md",
            *sorted((memory_root / "souls").glob("*.md")),
        ]
        with self._lock:
            c = self.conn
            c.execute("DELETE FROM file_manifest")
            for p in candidates:
                if p.is_file():
                    rel = p.relative_to(memory_root).as_posix()
                    mtime_ns, size_b, sha16 = compute_file_fingerprint(p)
                    c.execute(
                        "INSERT INTO file_manifest(rel_path, mtime_ns, size_bytes, sha256_16, synced_at) VALUES (?, ?, ?, ?, ?)",
                        (rel, mtime_ns, size_b, sha16, now),
                    )
            c.commit()

    def detect_changed_paths(self, memory_root: Path) -> set[str]:
        """Return relative Markdown paths whose content changed, were added, or were deleted since last sync."""
        with self._lock:
            c = self.conn
            saved = {
                str(r["rel_path"]): (int(r["mtime_ns"]), int(r["size_bytes"]), str(r["sha256_16"]))
                for r in c.execute("SELECT rel_path, mtime_ns, size_bytes, sha256_16 FROM file_manifest")
            }
            if not saved:
                return {"__initial__"}

            disk_files: dict[str, Path] = {}
            for p in (
                memory_root / "IDENTITY.md",
                memory_root / "MEMORY.md",
                memory_root / "ARCHIVE.md",
                *sorted((memory_root / "souls").glob("*.md")),
            ):
                if p.is_file():
                    disk_files[p.relative_to(memory_root).as_posix()] = p

            changed: set[str] = set()
            for rel in set(saved) ^ set(disk_files):
                changed.add(rel)

            mtime_updates: list[tuple[int, str, str]] = []
            now = utc_now_iso()
            for rel, p in disk_files.items():
                if rel not in saved:
                    continue
                old_mtime, old_size, old_sha = saved[rel]
                st = p.stat()
                if st.st_mtime_ns == old_mtime and st.st_size == old_size:
                    continue
                mtime_ns, size_b, sha16 = compute_file_fingerprint(p)
                if size_b == old_size and sha16 == old_sha:
                    mtime_updates.append((mtime_ns, now, rel))
                else:
                    changed.add(rel)

            if mtime_updates and (not self.read_only or self.ephemeral_readonly):
                c.executemany("UPDATE file_manifest SET mtime_ns = ?, synced_at = ? WHERE rel_path = ?", mtime_updates)
                c.commit()
            return changed

    def refresh_fts(self) -> None:
        if self.read_only and not self.ephemeral_readonly:
            return
        with self._lock:
            c = self.conn
            c.execute("DELETE FROM memory_fts")
            c.execute("DELETE FROM memory_trigram_fts")

            def _index(eid: str, etype: str, title: str, body: str, tags_json: str) -> None:
                tags_str = " ".join(json.loads(tags_json)) if tags_json else ""
                combined = f"{title} {body} {tags_str}"
                shadow = expand_compound_shadows(combined)
                c.execute(
                    "INSERT INTO memory_fts(entry_id, entry_type, title, body, tags, shadow) VALUES (?, ?, ?, ?, ?, ?)",
                    (eid, etype, title, body, tags_str, shadow),
                )
                c.execute(
                    "INSERT INTO memory_trigram_fts(entry_id, entry_type, text_all) VALUES (?, ?, ?)",
                    (eid, etype, f"{combined} {shadow}"),
                )

            for r in c.execute("SELECT soul_id, display_name, ethos, traits_json, rules_json FROM souls"):
                body = f"{r['ethos']} {' '.join(json.loads(r['traits_json']))} {' '.join(json.loads(r['rules_json']))}"
                _index(str(r["soul_id"]), "soul", str(r["display_name"]), body, "[]")
            for r in c.execute("SELECT fact_id, category, key, value, tags_json FROM facts"):
                _index(str(r["fact_id"]), "fact", f"{r['category']} {r['key']}", str(r["value"]), str(r["tags_json"]))
            for r in c.execute("SELECT focus_id, title, status, next_step, blocker, tags_json FROM focus_items"):
                _index(str(r["focus_id"]), "focus", str(r["title"]), f"{r['status']} {r['next_step']} {r['blocker']}", str(r["tags_json"]))
            for r in c.execute("SELECT lesson_id, kind, summary, context, tags_json FROM lessons"):
                _index(str(r["lesson_id"]), "lesson", str(r["kind"]), f"{r['summary']} {r['context']}", str(r["tags_json"]))
            for r in c.execute("SELECT episode_id, outcome, summary, next_step, tags_json FROM episodes"):
                _index(str(r["episode_id"]), "episode", str(r["outcome"]), f"{r['summary']} {r['next_step']}", str(r["tags_json"]))
            c.commit()
