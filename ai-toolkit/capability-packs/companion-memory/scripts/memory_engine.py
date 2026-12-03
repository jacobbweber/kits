#!/usr/bin/env python3
"""Companion Soul, Memory & Executive Check-In engine (`MemoryEngine`)."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from memory_store import (  # noqa: E402
    DEFAULT_SPARK_SOUL,
    VALID_FACT_CATEGORIES,
    VALID_FOCUS_STATUSES,
    VALID_LESSON_KINDS,
    VALID_TONES,
    MemoryStore,
    contains_raw_secret,
    parse_memory_markdown,
    parse_soul_markdown,
    redact_secrets,
    render_memory_markdown,
    render_soul_markdown,
    resolve_memory_and_state_dirs,
    slugify_id,
    utc_now_iso,
)

_PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME|XXX)\b")


def _short_id(prefix: str, seed: str) -> str:
    h = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8]
    return f"{prefix}_{h}"


def _validate_clean_text(field_name: str, text: str, max_chars: int = 600, suggest_wiki: bool = False) -> list[str]:
    errs: list[str] = []
    val = (text or "").strip()
    if not val:
        errs.append(f"`{field_name}` cannot be empty.")
        return errs
    if len(val) > max_chars:
        hint = " Store long-form writeups, ADRs, or host specs in the `wiki` pack instead (Wiki != Memory)." if suggest_wiki else ""
        errs.append(f"`{field_name}` exceeds {max_chars} chars ({len(val)}).{hint}")
    if contains_raw_secret(val):
        errs.append(f"`{field_name}` appears to contain a raw secret or token; never store credentials in Memory.")
    if _PLACEHOLDER_RE.search(val):
        errs.append(f"`{field_name}` contains an unfinished placeholder (TODO/TBD/FIXME).")
    return errs


class MemoryEngine:
    """Deterministic engine managing `IDENTITY.md`, `souls/*.md`, `MEMORY.md`, and SQLite FTS5 state."""

    def __init__(
        self,
        memory_dir: str | Path | None = None,
        state_dir: str | Path | None = None,
        cwd: Path | None = None,
    ) -> None:
        self.root, self.state_dir = resolve_memory_and_state_dirs(memory_dir=memory_dir, state_dir=state_dir, cwd=cwd)
        self.souls_dir = self.root / "souls"
        self.identity_path = self.root / "IDENTITY.md"
        self.memory_path = self.root / "MEMORY.md"
        self.store = MemoryStore(self.state_dir)
        self.ensure_initialized()

    def close(self) -> None:
        self.store.close()

    def ensure_initialized(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.souls_dir.mkdir(parents=True, exist_ok=True)
        c = self.store.conn

        # Seed default `spark` soul on disk if no soul profiles exist yet
        soul_files = sorted(self.souls_dir.glob("*.md"))
        if not soul_files:
            seed = {**DEFAULT_SPARK_SOUL, "updated_at": utc_now_iso()}
            (self.souls_dir / "spark.md").write_text(render_soul_markdown(seed, False), encoding="utf-8")
            soul_files = [self.souls_dir / "spark.md"]

        count_row = c.execute("SELECT COUNT(*) AS n FROM souls").fetchone()
        mem_mtime = str(self.memory_path.stat().st_mtime_ns) if self.memory_path.is_file() else ""
        saved_mtime_row = c.execute("SELECT value FROM mem_meta WHERE key = 'memory_md_mtime_ns'").fetchone()
        saved_mtime = str(saved_mtime_row["value"]) if saved_mtime_row else ""

        if (not count_row or int(count_row["n"]) == 0) or (mem_mtime and mem_mtime != saved_mtime):
            self.rebuild_from_markdown()
        elif not self.identity_path.is_file() or not self.memory_path.is_file():
            self._sync_markdown_and_pulse()
        else:
            self._emit_soul_pulse()

    def rebuild_from_markdown(self) -> dict[str, Any]:
        c = self.store.conn
        for sfile in sorted(self.souls_dir.glob("*.md")):
            parsed = parse_soul_markdown(sfile)
            c.execute(
                """INSERT INTO souls(soul_id, display_name, tone, ethos, traits_json, rules_json, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(soul_id) DO UPDATE SET
                   display_name=excluded.display_name, tone=excluded.tone, ethos=excluded.ethos,
                   traits_json=excluded.traits_json, rules_json=excluded.rules_json, updated_at=excluded.updated_at""",
                (
                    parsed["soul_id"],
                    parsed["display_name"],
                    parsed["tone"],
                    parsed["ethos"],
                    json.dumps(parsed["traits"], ensure_ascii=False),
                    json.dumps(parsed["rules"], ensure_ascii=False),
                    parsed["updated_at"],
                ),
            )

        active_id = "spark"
        if self.identity_path.is_file():
            ident = parse_soul_markdown(self.identity_path)
            active_id = ident["soul_id"]
            if not (self.souls_dir / f"{active_id}.md").is_file():
                (self.souls_dir / f"{active_id}.md").write_text(render_soul_markdown(ident, False), encoding="utf-8")
                c.execute(
                    """INSERT OR REPLACE INTO souls(soul_id, display_name, tone, ethos, traits_json, rules_json, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        ident["soul_id"], ident["display_name"], ident["tone"], ident["ethos"],
                        json.dumps(ident["traits"]), json.dumps(ident["rules"]), ident["updated_at"],
                    ),
                )
        row_act = c.execute("SELECT value FROM mem_meta WHERE key = 'active_soul'").fetchone()
        if not row_act:
            c.execute("INSERT OR REPLACE INTO mem_meta(key, value) VALUES ('active_soul', ?)", (active_id,))

        if self.memory_path.is_file():
            facts, focus_items, lessons = parse_memory_markdown(self.memory_path)
            c.execute("DELETE FROM facts")
            c.execute("DELETE FROM focus_items")
            c.execute("DELETE FROM lessons")
            for f in facts:
                c.execute(
                    "INSERT OR REPLACE INTO facts(fact_id, category, key, value, updated_at) VALUES (?, ?, ?, ?, ?)",
                    (f["fact_id"], f["category"], f["key"], f["value"], f["updated_at"]),
                )
            for it in focus_items:
                c.execute(
                    "INSERT OR REPLACE INTO focus_items(focus_id, title, status, next_step, blocker, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (it["focus_id"], it["title"], it["status"], it["next_step"], it["blocker"], it["updated_at"]),
                )
            for ls in lessons:
                c.execute(
                    "INSERT OR REPLACE INTO lessons(lesson_id, kind, summary, context, created_at) VALUES (?, ?, ?, ?, ?)",
                    (ls["lesson_id"], ls["kind"], ls["summary"], ls["context"], ls["created_at"]),
                )
        c.commit()
        self.store.refresh_fts()
        self._sync_markdown_and_pulse()
        return {"ok": True, "action": "reindex", "summary": f"Rebuilt Memory SQLite index from `{self.root}`."}

    def _active_soul_dict(self) -> dict[str, Any]:
        c = self.store.conn
        row = c.execute("SELECT value FROM mem_meta WHERE key = 'active_soul'").fetchone()
        aid = str(row["value"]) if row else "spark"
        srow = c.execute("SELECT * FROM souls WHERE soul_id = ?", (aid,)).fetchone()
        if srow is None:
            srow = c.execute("SELECT * FROM souls ORDER BY soul_id LIMIT 1").fetchone()
        assert srow is not None
        return {
            "soul_id": srow["soul_id"],
            "display_name": srow["display_name"],
            "tone": srow["tone"],
            "ethos": srow["ethos"],
            "traits": json.loads(srow["traits_json"]),
            "rules": json.loads(srow["rules_json"]),
            "updated_at": srow["updated_at"],
        }

    def _all_facts(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.store.conn.execute("SELECT * FROM facts ORDER BY category, key")]

    def _all_focus(self, include_done: bool = True) -> list[dict[str, Any]]:
        sql = "SELECT * FROM focus_items" + ("" if include_done else " WHERE status != 'done'") + " ORDER BY updated_at DESC"
        return [dict(r) for r in self.store.conn.execute(sql)]

    def _all_lessons(self, limit: int = 20) -> list[dict[str, Any]]:
        return [dict(r) for r in self.store.conn.execute("SELECT * FROM lessons ORDER BY created_at DESC LIMIT ?", (limit,))]

    def _sync_markdown_and_pulse(self) -> None:
        soul = self._active_soul_dict()
        (self.souls_dir / f"{soul['soul_id']}.md").write_text(render_soul_markdown(soul, False), encoding="utf-8")
        self.identity_path.write_text(render_soul_markdown(soul, True), encoding="utf-8")
        mem_md = render_memory_markdown(soul, self._all_facts(), self._all_focus(True), self._all_lessons(25))
        self.memory_path.write_text(mem_md, encoding="utf-8")
        mtime_ns = str(self.memory_path.stat().st_mtime_ns)
        self.store.conn.execute("INSERT OR REPLACE INTO mem_meta(key, value) VALUES ('memory_md_mtime_ns', ?)", (mtime_ns,))
        self.store.conn.commit()
        self._emit_soul_pulse()

    def _emit_soul_pulse(self) -> Path:
        soul = self._active_soul_dict()
        facts = {f["key"]: f["value"] for f in self._all_facts()}
        partner = facts.get("user_name") or facts.get("name") or "Partner"
        active_focus = [it["title"] for it in self._all_focus(include_done=False) if it["status"] in ("active", "blocked")][:2]
        focus_str = "; ".join(active_focus) if active_focus else "Ready for next task"
        pulse_line = redact_secrets(
            f"Active Soul: {soul['display_name']} (`{soul['soul_id']}`, tone=`{soul['tone']}`) — {soul['ethos'][:160]} "
            f"Partner: {partner}. Active Focus: {focus_str}."
        )
        pulse_obj = {
            "active_soul": soul["soul_id"],
            "display_name": soul["display_name"],
            "tone": soul["tone"],
            "partner": partner,
            "active_focus": active_focus,
            "pulse_line": pulse_line,
            "updated_at": utc_now_iso(),
        }
        broker_dir = self.state_dir.parent / "mcp-meta-broker"
        broker_dir.mkdir(parents=True, exist_ok=True)
        pulse_path = broker_dir / "soul_pulse.json"
        pulse_path.write_text(json.dumps(pulse_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return pulse_path

    # ------------------------------------------------------------------
    # Soul Profile Operations
    # ------------------------------------------------------------------
    def get_soul(self, soul_id: str = "") -> dict[str, Any]:
        if not soul_id.strip():
            active = self._active_soul_dict()
            souls = [r["soul_id"] for r in self.store.conn.execute("SELECT soul_id FROM souls ORDER BY soul_id")]
            return {"ok": True, "action": "get_soul", "active": True, "soul": active, "available_souls": souls, "summary": f"Active soul `{active['soul_id']}` ({active['display_name']}, tone={active['tone']})."}
        sid = slugify_id(soul_id)
        row = self.store.conn.execute("SELECT * FROM souls WHERE soul_id = ?", (sid,)).fetchone()
        if row is None:
            known = [r["soul_id"] for r in self.store.conn.execute("SELECT soul_id FROM souls ORDER BY soul_id")]
            return {"ok": False, "action": "get_soul", "error": f"Unknown soul `{sid}`. Available: {known}.", "violations": [f"Unknown soul `{sid}`."]}
        active_id = self._active_soul_dict()["soul_id"]
        soul = {
            "soul_id": row["soul_id"], "display_name": row["display_name"], "tone": row["tone"],
            "ethos": row["ethos"], "traits": json.loads(row["traits_json"]), "rules": json.loads(row["rules_json"]),
            "updated_at": row["updated_at"],
        }
        return {"ok": True, "action": "get_soul", "active": sid == active_id, "soul": soul, "summary": f"Loaded soul `{sid}`."}

    def list_souls(self) -> dict[str, Any]:
        active_id = self._active_soul_dict()["soul_id"]
        rows = [
            {"soul_id": r["soul_id"], "display_name": r["display_name"], "tone": r["tone"], "active": r["soul_id"] == active_id, "ethos": r["ethos"]}
            for r in self.store.conn.execute("SELECT * FROM souls ORDER BY soul_id")
        ]
        return {"ok": True, "action": "list_souls", "active_soul": active_id, "souls": rows, "summary": f"{len(rows)} soul profile(s); active=`{active_id}`."}

    def upsert_soul(
        self,
        *,
        soul_id: str,
        display_name: str = "",
        tone: str = "balanced",
        ethos: str,
        traits: Sequence[str] | None = None,
        rules: Sequence[str] | None = None,
        set_active: bool = True,
    ) -> dict[str, Any]:
        sid = slugify_id(soul_id)
        violations: list[str] = []
        if not sid:
            violations.append("Valid `soul_id` slug is required.")
        clean_tone = (tone or "").strip().lower()
        if clean_tone not in VALID_TONES:
            violations.append(f"`tone` must be one of {list(VALID_TONES)} (got `{tone}`).")
        violations.extend(_validate_clean_text("ethos", ethos, max_chars=500))
        clean_traits = [t.strip() for t in (traits or DEFAULT_SPARK_SOUL["traits"]) if t and t.strip()]
        clean_rules = [r.strip() for r in (rules or DEFAULT_SPARK_SOUL["rules"]) if r and r.strip()]
        for item in (*clean_traits, *clean_rules):
            violations.extend(_validate_clean_text("trait/rule", item, max_chars=300))
        if violations:
            return {"ok": False, "action": "upsert_soul", "error": "; ".join(violations), "violations": violations}

        sfile = self.souls_dir / f"{sid}.md"
        self.store.archive_file_revision(sfile, f"upsert_soul_{sid}")
        if set_active:
            self.store.archive_file_revision(self.identity_path, "identity_update")
        now = utc_now_iso()
        dname = (display_name or sid.title()).strip()
        soul_dict = {"soul_id": sid, "display_name": dname, "tone": clean_tone, "ethos": ethos.strip(), "traits": clean_traits, "rules": clean_rules, "updated_at": now}
        sfile.write_text(render_soul_markdown(soul_dict, False), encoding="utf-8")

        c = self.store.conn
        c.execute(
            """INSERT OR REPLACE INTO souls(soul_id, display_name, tone, ethos, traits_json, rules_json, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (sid, dname, clean_tone, ethos.strip(), json.dumps(clean_traits, ensure_ascii=False), json.dumps(clean_rules, ensure_ascii=False), now),
        )
        if set_active:
            c.execute("INSERT OR REPLACE INTO mem_meta(key, value) VALUES ('active_soul', ?)", (sid,))
        c.commit()
        self.store.refresh_fts()
        self._sync_markdown_and_pulse()
        return {"ok": True, "action": "upsert_soul", "soul": soul_dict, "active": set_active, "summary": f"Saved soul `{sid}` (tone=`{clean_tone}`, active={set_active})."}

    def switch_or_tone(self, *, soul_id: str = "", tone: str = "") -> dict[str, Any]:
        c = self.store.conn
        target_id = slugify_id(soul_id) if soul_id.strip() else self._active_soul_dict()["soul_id"]
        row = c.execute("SELECT * FROM souls WHERE soul_id = ?", (target_id,)).fetchone()
        if row is None:
            known = [r["soul_id"] for r in c.execute("SELECT soul_id FROM souls ORDER BY soul_id")]
            return {"ok": False, "action": "switch_or_tone", "error": f"Unknown soul `{target_id}`. Available: {known}.", "violations": [f"Unknown soul `{target_id}`."]}
        new_tone = (tone or row["tone"]).strip().lower()
        if new_tone not in VALID_TONES:
            return {"ok": False, "action": "switch_or_tone", "error": f"`tone` must be one of {list(VALID_TONES)}.", "violations": [f"Invalid tone `{tone}`."]}
        self.store.archive_file_revision(self.identity_path, "switch_or_tone")
        c.execute("UPDATE souls SET tone = ?, updated_at = ? WHERE soul_id = ?", (new_tone, utc_now_iso(), target_id))
        c.execute("INSERT OR REPLACE INTO mem_meta(key, value) VALUES ('active_soul', ?)", (target_id,))
        c.commit()
        self._sync_markdown_and_pulse()
        return {"ok": True, "action": "switch_or_tone", "active_soul": target_id, "tone": new_tone, "summary": f"Active soul is now `{target_id}` with tone=`{new_tone}`."}

    def delete_soul(self, *, soul_id: str) -> dict[str, Any]:
        sid = slugify_id(soul_id)
        active_id = self._active_soul_dict()["soul_id"]
        if sid == active_id:
            return {"ok": False, "action": "delete_soul", "error": f"Cannot delete currently active soul `{sid}`; switch to another soul first.", "violations": ["Cannot delete active soul."]}
        sfile = self.souls_dir / f"{sid}.md"
        row = self.store.conn.execute("SELECT soul_id FROM souls WHERE soul_id = ?", (sid,)).fetchone()
        if row is None and not sfile.is_file():
            return {"ok": False, "action": "delete_soul", "error": f"Soul `{sid}` not found.", "violations": [f"Unknown soul `{sid}`."]}
        archived = self.store.archive_file_revision(sfile, f"deleted_soul_{sid}")
        if sfile.is_file():
            sfile.unlink()
        self.store.conn.execute("DELETE FROM souls WHERE soul_id = ?", (sid,))
        self.store.conn.commit()
        self.store.refresh_fts()
        return {"ok": True, "action": "delete_soul", "deleted_soul": sid, "archived_revision": archived, "summary": f"Archived and removed soul `{sid}`."}

    # ------------------------------------------------------------------
    # Memory, Focus, Lessons & Check-In Operations
    # ------------------------------------------------------------------
    def get_context(self, *, include_done_focus: bool = False, lesson_limit: int = 8) -> dict[str, Any]:
        soul = self._active_soul_dict()
        facts = self._all_facts()
        focus = self._all_focus(include_done=include_done_focus)
        lessons = self._all_lessons(limit=max(1, min(lesson_limit, 50)))
        return {
            "ok": True,
            "action": "get_context",
            "memory_dir": str(self.root),
            "active_soul": soul,
            "facts": facts,
            "focus_items": focus,
            "recent_lessons": lessons,
            "summary": f"Soul `{soul['soul_id']}` (tone={soul['tone']}), {len(facts)} fact(s), {len(focus)} focus item(s), {len(lessons)} lesson(s).",
        }

    def remember_fact(self, *, category: str = "preference", key: str, value: str) -> dict[str, Any]:
        cat = (category or "preference").strip().lower()
        k = slugify_id(key, 48).replace("-", "_")
        violations: list[str] = []
        if cat not in VALID_FACT_CATEGORIES:
            violations.append(f"`category` must be one of {list(VALID_FACT_CATEGORIES)} (got `{category}`).")
        if not k:
            violations.append("Valid `key` identifier is required.")
        violations.extend(_validate_clean_text("value", value, max_chars=600, suggest_wiki=True))
        if violations:
            return {"ok": False, "action": "remember_fact", "error": "; ".join(violations), "violations": violations}

        self.store.archive_file_revision(self.memory_path, f"fact_{k}")
        fid = f"{cat}:{k}"
        now = utc_now_iso()
        self.store.conn.execute(
            "INSERT OR REPLACE INTO facts(fact_id, category, key, value, updated_at) VALUES (?, ?, ?, ?, ?)",
            (fid, cat, k, value.strip(), now),
        )
        self.store.conn.commit()
        self.store.refresh_fts()
        self._sync_markdown_and_pulse()
        return {"ok": True, "action": "remember_fact", "fact_id": fid, "category": cat, "key": k, "value": value.strip(), "summary": f"Saved durable fact `{fid}`."}

    def upsert_focus(self, *, title: str, status: str = "active", next_step: str = "", blocker: str = "", focus_id: str = "") -> dict[str, Any]:
        st = (status or "active").strip().lower()
        violations: list[str] = []
        if st not in VALID_FOCUS_STATUSES:
            violations.append(f"`status` must be one of {list(VALID_FOCUS_STATUSES)} (got `{status}`).")
        violations.extend(_validate_clean_text("title", title, max_chars=200))
        if next_step.strip():
            violations.extend(_validate_clean_text("next_step", next_step, max_chars=300))
        if blocker.strip():
            violations.extend(_validate_clean_text("blocker", blocker, max_chars=300))
        if violations:
            return {"ok": False, "action": "upsert_focus", "error": "; ".join(violations), "violations": violations}

        self.store.archive_file_revision(self.memory_path, "upsert_focus")
        fid = slugify_id(focus_id) if focus_id.strip() else _short_id("foc", title.strip().lower())
        now = utc_now_iso()
        self.store.conn.execute(
            "INSERT OR REPLACE INTO focus_items(focus_id, title, status, next_step, blocker, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (fid, title.strip(), st, next_step.strip(), blocker.strip(), now),
        )
        self.store.conn.commit()
        self.store.refresh_fts()
        self._sync_markdown_and_pulse()
        return {"ok": True, "action": "upsert_focus", "focus_id": fid, "status": st, "title": title.strip(), "summary": f"Updated focus `{fid}` (`{st}`)."}

    def record_lesson(self, *, kind: str = "lesson", summary: str, context: str = "") -> dict[str, Any]:
        k = (kind or "lesson").strip().lower()
        violations: list[str] = []
        if k not in VALID_LESSON_KINDS:
            violations.append(f"`kind` must be one of {list(VALID_LESSON_KINDS)} (got `{kind}`).")
        violations.extend(_validate_clean_text("summary", summary, max_chars=600, suggest_wiki=True))
        if context.strip():
            violations.extend(_validate_clean_text("context", context, max_chars=300))
        if violations:
            return {"ok": False, "action": "record_lesson", "error": "; ".join(violations), "violations": violations}

        self.store.archive_file_revision(self.memory_path, f"lesson_{k}")
        now = utc_now_iso()
        lid = _short_id("les", f"{k}:{summary.strip()}")
        self.store.conn.execute(
            "INSERT OR REPLACE INTO lessons(lesson_id, kind, summary, context, created_at) VALUES (?, ?, ?, ?, ?)",
            (lid, k, summary.strip(), context.strip(), now),
        )
        self.store.conn.commit()
        self.store.refresh_fts()
        self._sync_markdown_and_pulse()
        return {"ok": True, "action": "record_lesson", "lesson_id": lid, "kind": k, "summary": f"Recorded [{k}] lesson `{lid}`."}

    def search_memory(self, *, query: str, limit: int = 10) -> dict[str, Any]:
        tokens = re.findall(r"[a-zA-Z0-9_]{2,}", query or "")
        if not tokens:
            return {"ok": True, "action": "search_memory", "query": query, "hits": [], "summary": "Empty search query."}
        fts_q = " OR ".join(f'"{t}"*' for t in tokens[:8])
        lim = max(1, min(limit, 30))
        try:
            rows = self.store.conn.execute(
                "SELECT entry_id, entry_type, title, body, bm25(memory_fts) AS rank FROM memory_fts WHERE memory_fts MATCH ? ORDER BY rank LIMIT ?",
                (fts_q, lim),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []
        hits = [{"entry_id": r["entry_id"], "entry_type": r["entry_type"], "title": r["title"], "snippet": r["body"][:260]} for r in rows]
        return {"ok": True, "action": "search_memory", "query": query, "hits": hits, "summary": f"Memory search `{query}`: {len(hits)} hit(s)."}

    def checkin_snapshot(self, *, note: str = "") -> dict[str, Any]:
        soul = self._active_soul_dict()
        focus = self._all_focus(include_done=False)
        active = [f for f in focus if f["status"] == "active"]
        blocked = [f for f in focus if f["status"] == "blocked"]
        lessons = self._all_lessons(limit=5)
        facts = self._all_facts()
        if note.strip():
            cid = _short_id("chk", f"{utc_now_iso()}:{note}")
            self.store.conn.execute(
                "INSERT INTO checkins(checkin_id, note, active_soul, active_focus_count, created_at) VALUES (?, ?, ?, ?, ?)",
                (cid, redact_secrets(note.strip())[:400], soul["soul_id"], len(active), utc_now_iso()),
            )
            self.store.conn.commit()
        recent_checkins = [dict(r) for r in self.store.conn.execute("SELECT * FROM checkins ORDER BY created_at DESC LIMIT 3")]
        rec = active[0]["next_step"] or active[0]["title"] if active else "Review goals or capture today's top priority via `memory_upsert_focus`."
        return {
            "ok": True,
            "action": "checkin_snapshot",
            "soul": {"soul_id": soul["soul_id"], "display_name": soul["display_name"], "tone": soul["tone"]},
            "where_we_stand": {
                "active_count": len(active),
                "blocked_count": len(blocked),
                "facts_count": len(facts),
                "recent_checkins": recent_checkins,
            },
            "active_priorities": active,
            "blockers": blocked,
            "recent_lessons": lessons,
            "recommended_next_step": rec,
            "summary": f"Check-In: {len(active)} active priority(s), {len(blocked)} blocker(s), soul=`{soul['soul_id']}` ({soul['tone']}).",
        }

    def forget_entry(self, *, entry_type: str, entry_id: str) -> dict[str, Any]:
        et = (entry_type or "").strip().lower()
        eid = (entry_id or "").strip()
        table_map = {"fact": ("facts", "fact_id"), "focus": ("focus_items", "focus_id"), "lesson": ("lessons", "lesson_id")}
        if et not in table_map:
            return {"ok": False, "action": "forget_entry", "error": f"`entry_type` must be one of {list(table_map)}.", "violations": [f"Invalid entry_type `{et}`."]}
        tbl, col = table_map[et]
        cur = self.store.conn.execute(f"SELECT 1 FROM {tbl} WHERE {col} = ?", (eid,)).fetchone()
        if cur is None:
            return {"ok": False, "action": "forget_entry", "error": f"No `{et}` entry with id `{eid}`.", "violations": [f"Not found: `{eid}`."]}
        archived = self.store.archive_file_revision(self.memory_path, f"forget_{et}_{eid}")
        self.store.conn.execute(f"DELETE FROM {tbl} WHERE {col} = ?", (eid,))
        self.store.conn.commit()
        self.store.refresh_fts()
        self._sync_markdown_and_pulse()
        return {"ok": True, "action": "forget_entry", "entry_type": et, "deleted_id": eid, "archived_revision": archived, "summary": f"Archived `MEMORY.md` and removed {et} `{eid}`."}


def execute_memory_action(
    action: str,
    *,
    memory_dir: str | Path | None = None,
    state_dir: str | Path | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    eng = MemoryEngine(memory_dir=memory_dir, state_dir=state_dir)
    try:
        act = action.strip().lower().replace("-", "_")
        if act == "get_soul":
            return eng.get_soul(soul_id=str(kwargs.get("soul_id") or ""))
        if act == "list_souls":
            return eng.list_souls()
        if act == "upsert_soul":
            return eng.upsert_soul(
                soul_id=str(kwargs.get("soul_id") or ""),
                display_name=str(kwargs.get("display_name") or ""),
                tone=str(kwargs.get("tone") or "balanced"),
                ethos=str(kwargs.get("ethos") or ""),
                traits=kwargs.get("traits"),
                rules=kwargs.get("rules"),
                set_active=bool(kwargs.get("set_active", True)),
            )
        if act in ("switch_soul", "set_tone", "switch_or_tone"):
            return eng.switch_or_tone(soul_id=str(kwargs.get("soul_id") or ""), tone=str(kwargs.get("tone") or ""))
        if act == "delete_soul":
            return eng.delete_soul(soul_id=str(kwargs.get("soul_id") or ""))
        if act == "get_context":
            return eng.get_context(include_done_focus=bool(kwargs.get("include_done_focus", False)), lesson_limit=int(kwargs.get("lesson_limit", 8)))
        if act in ("remember", "remember_fact"):
            return eng.remember_fact(category=str(kwargs.get("category") or "preference"), key=str(kwargs.get("key") or ""), value=str(kwargs.get("value") or ""))
        if act == "upsert_focus":
            return eng.upsert_focus(
                title=str(kwargs.get("title") or ""),
                status=str(kwargs.get("status") or "active"),
                next_step=str(kwargs.get("next_step") or ""),
                blocker=str(kwargs.get("blocker") or ""),
                focus_id=str(kwargs.get("focus_id") or ""),
            )
        if act == "record_lesson":
            return eng.record_lesson(kind=str(kwargs.get("kind") or "lesson"), summary=str(kwargs.get("summary") or ""), context=str(kwargs.get("context") or ""))
        if act in ("search", "search_memory"):
            return eng.search_memory(query=str(kwargs.get("query") or ""), limit=int(kwargs.get("limit", 10)))
        if act in ("checkin", "checkin_snapshot"):
            return eng.checkin_snapshot(note=str(kwargs.get("note") or ""))
        if act == "forget_entry":
            return eng.forget_entry(entry_type=str(kwargs.get("entry_type") or ""), entry_id=str(kwargs.get("entry_id") or ""))
        if act == "reindex":
            return eng.rebuild_from_markdown()
        return {"ok": False, "action": act, "error": f"Unknown memory action `{action}`.", "violations": [f"Unknown action `{action}`."]}
    finally:
        eng.close()
