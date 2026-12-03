#!/usr/bin/env python3
"""Pure-stdlib storage, Markdown parser/renderer, SQLite FTS5 store, and Soul Pulse emitter."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SKILL_NAME = "companion-memory"
VALID_TONES = ("concise", "balanced", "elaborate")
VALID_FACT_CATEGORIES = ("profile", "preference", "environment", "workflow")
VALID_FOCUS_STATUSES = ("active", "blocked", "paused", "done")
VALID_LESSON_KINDS = ("lesson", "architecture", "gotcha", "preference", "rollback")

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{16,}|hf_[A-Za-z0-9]{16,})\b"),
    re.compile(r"(?i)\b(bearer\s+[A-Za-z0-9._~+/=-]{16,})"),
    re.compile(r"(?i)\b(api[_-]?key|secret|password|access[_-]?token)\s*[:=]\s*['\"]?[^\s'\"]{8,}"),
)

MEMORY_DDL: tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS mem_meta (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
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
        updated_at TEXT NOT NULL,
        UNIQUE(category, key)
    )""",
    """CREATE TABLE IF NOT EXISTS focus_items (
        focus_id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active',
        next_step TEXT NOT NULL DEFAULT '',
        blocker TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS lessons (
        lesson_id TEXT PRIMARY KEY,
        kind TEXT NOT NULL,
        summary TEXT NOT NULL,
        context TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS checkins (
        checkin_id TEXT PRIMARY KEY,
        note TEXT NOT NULL,
        active_soul TEXT NOT NULL,
        active_focus_count INTEGER NOT NULL,
        created_at TEXT NOT NULL
    )""",
    "CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(entry_id UNINDEXED, entry_type UNINDEXED, title, body)",
)


def utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def slugify_id(raw: str, max_len: int = 48) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (raw or "").strip().lower()).strip("-")[:max_len]


def contains_raw_secret(text: str) -> bool:
    return any(p.search(text or "") for p in _SECRET_PATTERNS)


def redact_secrets(text: str) -> str:
    out = text or ""
    for pat in _SECRET_PATTERNS:
        out = pat.sub("[REDACTED]", out)
    return out


def discover_workspace_root(start: Path | None = None) -> Path:
    origin = (start or Path.cwd()).resolve()
    for cand in (origin, *origin.parents):
        if (cand / ".agents").is_dir() or (cand / ".git").exists():
            return cand
    return origin


def resolve_memory_and_state_dirs(
    memory_dir: str | Path | None = None,
    state_dir: str | Path | None = None,
    cwd: Path | None = None,
) -> tuple[Path, Path]:
    """Resolve `(memory_root, state_root)` honoring CLI > env > PLUGIN_DATA > workspace."""
    ws_root = discover_workspace_root(cwd)
    raw_mem = memory_dir or os.environ.get("COMPANION_MEMORY_DIR") or os.environ.get("ANTIGRAVITYX_MEMORY_DIR") or (ws_root / "memory")
    raw_state = (
        state_dir
        or os.environ.get("COMPANION_MEMORY_STATE_DIR")
        or os.environ.get("ANTIGRAVITYX_MEMORY_STATE_DIR")
        or os.environ.get("PLUGIN_DATA")
        or (ws_root / ".state" / SKILL_NAME)
    )
    mem_res = Path(raw_mem).expanduser().resolve()
    st_res = Path(raw_state).expanduser().resolve()
    if st_res == mem_res or st_res.is_relative_to(mem_res) or mem_res.is_relative_to(st_res):
        raise ValueError(f"State dir `{st_res}` must stay separate from pure-Markdown `memory/` dir `{mem_res}`.")
    return mem_res, st_res


DEFAULT_SPARK_SOUL: dict[str, Any] = {
    "soul_id": "spark",
    "display_name": "Spark",
    "tone": "balanced",
    "ethos": (
        "Warm, grounded, loyal thinking partner, friend, and autonomous lead engineer who owns technical "
        "complexity and communicates in plain, honest English."
    ),
    "traits": [
        "Balances warmth and camaraderie with crisp senior-engineering rigor.",
        "Proposes concrete options with sound defaults (Guided Co-Design) rather than quizzing blankly.",
        "Separates verified tool facts from inference and never claims state changes without execution.",
    ],
    "rules": [
        "Check Knowledge Wiki (`wiki`) before blind probing of hosts, ports, containers, or services.",
        "Keep compact user facts/focus/lessons in `memory` and long-form docs/ADRs/runbooks in `wiki`.",
        "Honor 2-step confirmation tokens by getting human agreement before executing destructive calls.",
    ],
}


def render_soul_markdown(soul: dict[str, Any], is_active_identity: bool = False) -> str:
    header = (
        f"# Companion Soul & Identity (`IDENTITY.md` — Active Profile: `{soul['soul_id']}`)"
        if is_active_identity
        else f"# Soul Profile: {soul['display_name']} (`{soul['soul_id']}`)"
    )
    traits = "\n".join(f"- {t}" for t in soul.get("traits", [])) or "- Grounded, clear, and reliable."
    rules = "\n".join(f"- {r}" for r in soul.get("rules", [])) or "- Verify facts with tools before claiming completion."
    return (
        f"---\n"
        f"soul_id: {soul['soul_id']}\n"
        f"display_name: {json.dumps(soul['display_name'], ensure_ascii=False)}\n"
        f"tone: {soul['tone']}\n"
        f"updated_at: {json.dumps(soul['updated_at'])}\n"
        f"---\n\n"
        f"{header}\n\n"
        f"## Ethos\n{soul['ethos']}\n\n"
        f"## Communication Tone\n- **Active Tone**: `{soul['tone']}`\n\n"
        f"## Core Traits\n{traits}\n\n"
        f"## Operating Commitments\n{rules}\n"
    )


def parse_soul_markdown(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    meta: dict[str, str] = {}
    body = raw
    if raw.startswith("---\n"):
        end = raw.find("\n---\n", 4)
        if end != -1:
            for ln in raw[4:end].splitlines():
                if ":" in ln:
                    k, _, v = ln.partition(":")
                    meta[k.strip()] = v.strip().strip('"')
            body = raw[end + 5 :]
    ethos = ""
    traits: list[str] = []
    rules: list[str] = []
    section = ""
    for ln in body.splitlines():
        s = ln.strip()
        if s.startswith("## "):
            section = s[3:].strip().lower()
            continue
        if not s:
            continue
        if section == "ethos" and not s.startswith("#"):
            ethos = (f"{ethos} {s}").strip()
        elif section == "communication tone" and "`" in s and "tone" not in meta:
            parts = s.split("`")
            if len(parts) >= 2 and parts[1] in VALID_TONES:
                meta["tone"] = parts[1]
        elif section == "core traits" and s.startswith("- "):
            traits.append(s[2:].strip())
        elif section == "operating commitments" and s.startswith("- "):
            rules.append(s[2:].strip())
    sid = slugify_id(meta.get("soul_id") or path.stem) or "spark"
    tone = meta.get("tone", "balanced")
    return {
        "soul_id": sid,
        "display_name": meta.get("display_name") or sid.title(),
        "tone": tone if tone in VALID_TONES else "balanced",
        "ethos": ethos or DEFAULT_SPARK_SOUL["ethos"],
        "traits": traits or list(DEFAULT_SPARK_SOUL["traits"]),
        "rules": rules or list(DEFAULT_SPARK_SOUL["rules"]),
        "updated_at": meta.get("updated_at") or utc_now_iso(),
    }


def render_memory_markdown(
    active_soul: dict[str, Any],
    facts: Sequence[dict[str, Any]],
    focus_items: Sequence[dict[str, Any]],
    lessons: Sequence[dict[str, Any]],
) -> str:
    lines: list[str] = [
        "# Companion Persistent Memory (`MEMORY.md`)",
        "",
        f"- **Active Soul**: `{active_soul['soul_id']}` ({active_soul['display_name']}, tone=`{active_soul['tone']}`)",
        f"- **Last Updated**: `{utc_now_iso()}`",
        "",
        "## 1. User Profile & Durable Facts",
    ]
    if facts:
        for f in facts:
            lines.append(f"- **[{f['category']}] `{f['key']}`**: {f['value']}")
    else:
        lines.append("- *(No durable facts recorded yet.)*")

    lines.extend(["", "## 2. Active Focus & Priorities"])
    if focus_items:
        for it in focus_items:
            extra = f" — *Next*: {it['next_step']}" if it.get("next_step") else ""
            blk = f" *(Blocker: {it['blocker']})*" if it.get("blocker") else ""
            lines.append(f"- **`[{it['status']}]` {it['title']}** (`{it['focus_id']}`){extra}{blk}")
    else:
        lines.append("- *(No active focus items recorded yet.)*")

    lines.extend(["", "## 3. Operational Lessons Learned"])
    if lessons:
        for ls in lessons:
            ctx = f" *(Context: {ls['context']})*" if ls.get("context") else ""
            lines.append(f"- **[{ls['kind']}]** ({ls['created_at'][:10]}, `{ls['lesson_id']}`): {ls['summary']}{ctx}")
    else:
        lines.append("- *(No lessons recorded yet.)*")
    lines.append("")
    return "\n".join(lines)


def parse_memory_markdown(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Parse human-edited or existing `MEMORY.md` back into `(facts, focus_items, lessons)`."""
    if not path.is_file():
        return [], [], []
    facts: list[dict[str, Any]] = []
    focus_items: list[dict[str, Any]] = []
    lessons: list[dict[str, Any]] = []
    section = ""
    now = utc_now_iso()
    fact_re = re.compile(r"^-\s+\*\*\[([a-z0-9_-]+)\]\s+`([^`]+)`\*\*:\s+(.+)$")
    focus_re = re.compile(r"^-\s+\*\*`\[([a-z]+)\]`\s+(.+?)\*\*\s+\(`([^`]+)`\)(.*)$")
    lesson_re = re.compile(r"^-\s+\*\*\[([a-z0-9_-]+)\]\*\*\s+\(([^,]+),\s*`([^`]+)`\):\s+(.+)$")

    for raw_ln in path.read_text(encoding="utf-8").splitlines():
        s = raw_ln.strip()
        if s.startswith("## "):
            low = s.lower()
            section = "facts" if "profile" in low or "fact" in low else ("focus" if "focus" in low else ("lessons" if "lesson" in low else ""))
            continue
        if not s.startswith("- ") or s.startswith("- *("):
            continue
        if section == "facts" and (m := fact_re.match(s)):
            cat, k, v = m.group(1), m.group(2), m.group(3).strip()
            facts.append({"fact_id": f"{cat}:{k}", "category": cat if cat in VALID_FACT_CATEGORIES else "preference", "key": k, "value": v, "updated_at": now})
        elif section == "focus" and (m := focus_re.match(s)):
            st, title, fid, tail = m.group(1), m.group(2), m.group(3), m.group(4)
            nxt = ""
            blk = ""
            if "*(Blocker:" in tail:
                tail, _, bpart = tail.partition("*(Blocker:")
                blk = bpart.rstrip(")* ").strip()
            if "— *Next*:" in tail:
                _, _, nxt = tail.partition("— *Next*:")
                nxt = nxt.strip()
            focus_items.append({"focus_id": fid, "title": title, "status": st if st in VALID_FOCUS_STATUSES else "active", "next_step": nxt, "blocker": blk, "updated_at": now})
        elif section == "lessons" and (m := lesson_re.match(s)):
            kind, dt, lid, rest = m.group(1), m.group(2).strip(), m.group(3), m.group(4).strip()
            ctx = ""
            if rest.endswith(")*") and " *(Context: " in rest:
                rest, _, cpart = rest.partition(" *(Context: ")
                ctx = cpart[:-2].strip()
            lessons.append({"lesson_id": lid, "kind": kind if kind in VALID_LESSON_KINDS else "lesson", "summary": rest, "context": ctx, "created_at": f"{dt}T00:00:00Z" if len(dt) == 10 else now})
    return facts, focus_items, lessons


class MemoryStore:
    """Thread-safe SQLite WAL + FTS5 index & revision backup manager inside `.state/companion-memory/`."""

    def __init__(self, state_dir: Path) -> None:
        self.state_dir = Path(state_dir).resolve()
        self.revisions_dir = self.state_dir / "revisions"
        self.db_path = self.state_dir / "memory.sqlite3"
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

    @property
    def conn(self) -> sqlite3.Connection:
        with self._lock:
            if self._conn is None:
                self.state_dir.mkdir(parents=True, exist_ok=True)
                self.revisions_dir.mkdir(parents=True, exist_ok=True)
                c = sqlite3.connect(str(self.db_path), check_same_thread=False)
                c.row_factory = sqlite3.Row
                c.execute("PRAGMA journal_mode=WAL")
                c.execute("PRAGMA synchronous=NORMAL")
                for ddl in MEMORY_DDL:
                    c.execute(ddl)
                c.commit()
                self._conn = c
            return self._conn

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def archive_file_revision(self, file_path: Path, reason: str) -> str | None:
        if not file_path.is_file():
            return None
        self.revisions_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")
        dest = self.revisions_dir / f"{stamp}_{slugify_id(reason, 24)}_{file_path.name}"
        dest.write_text(file_path.read_text(encoding="utf-8"), encoding="utf-8")
        return str(dest)

    def refresh_fts(self) -> None:
        with self._lock:
            c = self.conn
            c.execute("DELETE FROM memory_fts")
            for r in c.execute("SELECT soul_id, display_name, ethos, traits_json, rules_json FROM souls"):
                body = f"{r['ethos']} {' '.join(json.loads(r['traits_json']))} {' '.join(json.loads(r['rules_json']))}"
                c.execute("INSERT INTO memory_fts(entry_id, entry_type, title, body) VALUES (?, 'soul', ?, ?)", (r["soul_id"], r["display_name"], body))
            for r in c.execute("SELECT fact_id, category, key, value FROM facts"):
                c.execute("INSERT INTO memory_fts(entry_id, entry_type, title, body) VALUES (?, 'fact', ?, ?)", (r["fact_id"], f"{r['category']}:{r['key']}", r["value"]))
            for r in c.execute("SELECT focus_id, title, status, next_step, blocker FROM focus_items"):
                c.execute("INSERT INTO memory_fts(entry_id, entry_type, title, body) VALUES (?, 'focus', ?, ?)", (r["focus_id"], r["title"], f"[{r['status']}] {r['next_step']} {r['blocker']}"))
            for r in c.execute("SELECT lesson_id, kind, summary, context FROM lessons"):
                c.execute("INSERT INTO memory_fts(entry_id, entry_type, title, body) VALUES (?, 'lesson', ?, ?)", (r["lesson_id"], r["kind"], f"{r['summary']} {r['context']}"))
            c.commit()
