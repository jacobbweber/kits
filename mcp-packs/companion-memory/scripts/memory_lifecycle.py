#!/usr/bin/env python3
"""Markdown <-> SQLite synchronization, telemetry preservation, Turn-0 pulse, and lifecycle curation."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from memory_markdown import (
    atomic_write_markdown,
    parse_soul_markdown,
    parse_tier_markdown,
    render_archive_markdown,
    render_memory_markdown,
    render_soul_markdown,
)
from memory_schema import (
    DEFAULT_SPARK_SOUL,
    VALID_ENTRY_TYPES,
    VALID_LIFECYCLE_ACTIONS,
    VALID_VOLATILITIES,
    max_iso,
    redact_secrets,
    short_id,
    slugify_id,
    utc_now_iso,
)
from memory_search import TABLE_SPEC, run_salience_sweep
from memory_store import MemoryStore


def load_souls_from_disk(store: MemoryStore, memory_root: Path, changed_paths: set[str] | None = None) -> None:
    c = store.conn
    chg = changed_paths or set()
    souls_dir = memory_root / "souls"
    identity_path = memory_root / "IDENTITY.md"
    prev_tones = {str(r["soul_id"]): str(r["tone"]) for r in c.execute("SELECT soul_id, tone FROM souls")}
    row_act = c.execute("SELECT value FROM mem_meta WHERE key = 'active_soul'").fetchone()
    prev_active = str(row_act["value"]) if row_act else ""

    souls_by_id: dict[str, dict[str, Any]] = {}
    if souls_dir.is_dir():
        for sfile in sorted(souls_dir.glob("*.md")):
            p = parse_soul_markdown(sfile, prev_tone=prev_tones.get(sfile.stem, ""))
            souls_by_id[p["soul_id"]] = p

    active_id = prev_active or "spark"
    if identity_path.is_file():
        ident = parse_soul_markdown(identity_path, prev_tone=prev_tones.get(active_id, ""))
        soul_rel = f"souls/{ident['soul_id']}.md"
        if ("IDENTITY.md" in chg and soul_rel not in chg) or ident["soul_id"] not in souls_by_id:
            souls_by_id[ident["soul_id"]] = ident
            active_id = ident["soul_id"]
        elif not prev_active:
            active_id = ident["soul_id"]

    if not souls_by_id:
        souls_by_id["spark"] = {**DEFAULT_SPARK_SOUL, "updated_at": utc_now_iso()}
    if active_id not in souls_by_id:
        active_id = "spark" if "spark" in souls_by_id else next(iter(souls_by_id))

    c.execute("DELETE FROM souls")
    for s in souls_by_id.values():
        c.execute(
            """INSERT INTO souls(soul_id, display_name, tone, ethos, traits_json, rules_json, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                s["soul_id"], s["display_name"], s["tone"], s["ethos"],
                json.dumps(s["traits"], ensure_ascii=False), json.dumps(s["rules"], ensure_ascii=False), s["updated_at"],
            ),
        )
    c.execute("INSERT OR REPLACE INTO mem_meta(key, value) VALUES ('active_soul', ?)", (active_id,))


def load_markdown_into_db(store: MemoryStore, memory_root: Path, changed_paths: set[str] | None = None) -> None:
    """Parse `IDENTITY.md`, `souls/*.md`, `MEMORY.md`, and `ARCHIVE.md` while preserving `read_telemetry`."""
    c = store.conn
    telemetry = store.get_telemetry_map()
    load_souls_from_disk(store, memory_root, changed_paths=changed_paths)

    hot_parsed = parse_tier_markdown(memory_root / "MEMORY.md", default_tier="hot")
    cold_parsed = parse_tier_markdown(memory_root / "ARCHIVE.md", default_tier="archive")

    def _merge_tel(entry_id: str, etype: str, row: dict[str, Any]) -> None:
        if entry_id in telemetry:
            thits, tla = telemetry[entry_id]
            row["hit_count"] = max(int(row.get("hit_count", 1)), thits)
            row["last_accessed_at"] = max_iso(str(row.get("last_accessed_at") or ""), tla)
        store.upsert_telemetry(entry_id, etype, int(row["hit_count"]), str(row["last_accessed_at"]))

    c.execute("DELETE FROM facts")
    c.execute("DELETE FROM focus_items")
    c.execute("DELETE FROM lessons")
    c.execute("DELETE FROM episodes")
    now = utc_now_iso()

    seen_facts: dict[str, tuple[str, str, str, str]] = {}
    active_cat_keys: dict[tuple[str, str], str] = {}
    for idx, f in enumerate((*hot_parsed["facts"], *cold_parsed["facts"])):
        fid = str(f["fact_id"])
        sig_f = (str(f["category"]), str(f["key"]), str(f["value"]).lower(), str(f["status"]))
        reminted = False
        if fid in seen_facts:
            if seen_facts[fid] == sig_f:
                continue
            fid = short_id("fac", f"{f['category']}:{f['key']}:{f['value']}:{now}:{idx}")
            f["fact_id"], f["hit_count"], f["created_at"], f["updated_at"], f["last_accessed_at"], f["valid_from"] = fid, 1, now, now, now, now
            f["supersedes_id"], f["superseded_by"], reminted = None, None, True
        ck = (str(f["category"]), str(f["key"]))
        if f["status"] == "active" and ck in active_cat_keys:
            f["status"] = "superseded"
            f["tier"] = "archive"
            f["valid_until"] = f.get("valid_until") or f["updated_at"]
            if fid == active_cat_keys[ck]:
                fid = short_id("fac", f"{ck[0]}:{ck[1]}:{f['value']}:{f['created_at']}:{idx}")
                f["fact_id"] = fid
        elif f["status"] == "active":
            active_cat_keys[ck] = fid
        seen_facts[fid] = (str(f["category"]), str(f["key"]), str(f["value"]).lower(), str(f["status"]))
        if reminted:
            store.upsert_telemetry(fid, "fact", 1, now)
        else:
            _merge_tel(fid, "fact", f)
        c.execute(
            """INSERT INTO facts(
                fact_id, category, key, value, status, tier, volatility, pinned, tags_json,
                created_at, updated_at, last_accessed_at, hit_count, valid_from, valid_until, supersedes_id, superseded_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fid, f["category"], f["key"], f["value"], f["status"], f["tier"], f["volatility"], int(f["pinned"]),
                f["tags_json"], f["created_at"], f["updated_at"], f["last_accessed_at"], int(f["hit_count"]),
                f["valid_from"], f["valid_until"], f["supersedes_id"], f["superseded_by"],
            ),
        )

    seen_foc: dict[str, tuple[str, str, str, str]] = {}
    for idx, it in enumerate((*hot_parsed["focus_items"], *cold_parsed["focus_items"])):
        fid = str(it["focus_id"])
        sig_foc = (str(it["title"]).lower(), str(it["status"]), str(it["next_step"]).lower(), str(it["blocker"]).lower())
        reminted = False
        if fid in seen_foc:
            if seen_foc[fid] == sig_foc:
                continue
            fid = short_id("foc", f"{it['title'].lower()}:{now}:{idx}")
            it["focus_id"], it["hit_count"], it["created_at"], it["updated_at"], it["last_accessed_at"], reminted = fid, 1, now, now, now, True
        seen_foc[fid] = sig_foc
        if reminted:
            store.upsert_telemetry(fid, "focus", 1, now)
        else:
            _merge_tel(fid, "focus", it)
        c.execute(
            """INSERT INTO focus_items(
                focus_id, title, status, tier, volatility, pinned, next_step, blocker, tags_json,
                created_at, updated_at, last_accessed_at, hit_count, completed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fid, it["title"], it["status"], it["tier"], it["volatility"], int(it["pinned"]),
                it["next_step"], it["blocker"], it["tags_json"], it["created_at"], it["updated_at"],
                it["last_accessed_at"], int(it["hit_count"]), it["completed_at"],
            ),
        )

    seen_les: dict[str, tuple[str, str, str]] = {}
    for idx, ls in enumerate((*hot_parsed["lessons"], *cold_parsed["lessons"])):
        lid = str(ls["lesson_id"])
        sig_les = (str(ls["kind"]), str(ls["summary"]).lower(), str(ls["status"]))
        reminted = False
        if lid in seen_les:
            if seen_les[lid] == sig_les:
                continue
            lid = short_id("les", f"{ls['kind']}:{ls['summary']}:{now}:{idx}")
            ls["lesson_id"], ls["hit_count"], ls["created_at"], ls["updated_at"], ls["last_accessed_at"], ls["valid_from"] = lid, 1, now, now, now, now
            ls["supersedes_id"], ls["superseded_by"], reminted = None, None, True
        seen_les[lid] = sig_les
        if reminted:
            store.upsert_telemetry(lid, "lesson", 1, now)
        else:
            _merge_tel(lid, "lesson", ls)
        c.execute(
            """INSERT INTO lessons(
                lesson_id, kind, summary, context, status, tier, volatility, pinned, tags_json,
                created_at, updated_at, last_accessed_at, hit_count, valid_from, valid_until, supersedes_id, superseded_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                lid, ls["kind"], ls["summary"], ls["context"], ls["status"], ls["tier"], ls["volatility"],
                int(ls["pinned"]), ls["tags_json"], ls["created_at"], ls["updated_at"], ls["last_accessed_at"],
                int(ls["hit_count"]), ls["valid_from"], ls["valid_until"], ls["supersedes_id"], ls["superseded_by"],
            ),
        )

    seen_epi: dict[str, tuple[str, str, str]] = {}
    for idx, ep in enumerate((*hot_parsed["episodes"], *cold_parsed["episodes"])):
        eid = str(ep["episode_id"])
        sig_epi = (str(ep["outcome"]), str(ep["summary"]).lower(), str(ep["status"]))
        reminted = False
        if eid in seen_epi:
            if seen_epi[eid] == sig_epi:
                continue
            eid = short_id("epi", f"{ep['outcome']}:{ep['summary']}:{now}:{idx}")
            ep["episode_id"], ep["hit_count"], ep["created_at"], ep["updated_at"], ep["last_accessed_at"], ep["valid_from"] = eid, 1, now, now, now, now
            ep["supersedes_id"], ep["superseded_by"], reminted = None, None, True
        seen_epi[eid] = sig_epi
        if reminted:
            store.upsert_telemetry(eid, "episode", 1, now)
        else:
            _merge_tel(eid, "episode", ep)
        c.execute(
            """INSERT INTO episodes(
                episode_id, outcome, summary, next_step, active_soul, status, tier, volatility, pinned, tags_json,
                created_at, updated_at, last_accessed_at, hit_count, valid_from, valid_until, supersedes_id, superseded_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                eid, ep["outcome"], ep["summary"], ep["next_step"], ep["active_soul"], ep["status"], ep["tier"],
                ep["volatility"], int(ep["pinned"]), ep["tags_json"], ep["created_at"], ep["updated_at"],
                ep["last_accessed_at"], int(ep["hit_count"]), ep["valid_from"], ep["valid_until"],
                ep["supersedes_id"], ep["superseded_by"],
            ),
        )
    c.commit()
    store.refresh_fts()


def merge_v1_markdown_overlays(store: MemoryStore, memory_root: Path) -> None:
    """Reconcile any un-synced v1 `IDENTITY.md`, `souls/*.md`, or `MEMORY.md` edits without dropping SQLite #26+ rows."""
    if (memory_root / "IDENTITY.md").is_file() or any((memory_root / "souls").glob("*.md")):
        load_souls_from_disk(store, memory_root, changed_paths={"IDENTITY.md"})
    mem_md = memory_root / "MEMORY.md"
    if not mem_md.is_file():
        return
    parsed = parse_tier_markdown(mem_md, default_tier="hot")
    c = store.conn
    for f in parsed["facts"]:
        ex = c.execute("SELECT fact_id, value FROM facts WHERE category = ? AND key = ? AND status = 'active'", (f["category"], f["key"])).fetchone()
        if ex is None:
            c.execute(
                "INSERT OR IGNORE INTO facts(fact_id, category, key, value, status, tier, volatility, pinned, tags_json, created_at, updated_at, last_accessed_at, hit_count, valid_from, valid_until, supersedes_id, superseded_by) VALUES (?, ?, ?, ?, 'active', 'hot', ?, ?, ?, ?, ?, ?, 1, ?, NULL, NULL, NULL)",
                (f["fact_id"], f["category"], f["key"], f["value"], f["volatility"], int(f["pinned"]), f["tags_json"], f["created_at"], f["updated_at"], f["last_accessed_at"], f["valid_from"]),
            )
            store.upsert_telemetry(str(f["fact_id"]), "fact", 1, str(f["last_accessed_at"]))
        elif str(ex["value"]) != str(f["value"]):
            c.execute("UPDATE facts SET value = ?, updated_at = ? WHERE fact_id = ?", (f["value"], f["updated_at"], ex["fact_id"]))
    for it in parsed["focus_items"]:
        if c.execute("SELECT 1 FROM focus_items WHERE focus_id = ?", (it["focus_id"],)).fetchone() is None:
            c.execute(
                "INSERT INTO focus_items(focus_id, title, status, tier, volatility, pinned, next_step, blocker, tags_json, created_at, updated_at, last_accessed_at, hit_count, completed_at) VALUES (?, ?, ?, 'hot', ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)",
                (it["focus_id"], it["title"], it["status"], it["volatility"], int(it["pinned"]), it["next_step"], it["blocker"], it["tags_json"], it["created_at"], it["updated_at"], it["last_accessed_at"], it["completed_at"]),
            )
            store.upsert_telemetry(str(it["focus_id"]), "focus", 1, str(it["last_accessed_at"]))
    for ls in parsed["lessons"]:
        if c.execute("SELECT 1 FROM lessons WHERE lesson_id = ? OR LOWER(summary) = ?", (ls["lesson_id"], str(ls["summary"]).lower())).fetchone() is None:
            c.execute(
                "INSERT INTO lessons(lesson_id, kind, summary, context, status, tier, volatility, pinned, tags_json, created_at, updated_at, last_accessed_at, hit_count, valid_from, valid_until, supersedes_id, superseded_by) VALUES (?, ?, ?, ?, 'active', 'hot', ?, ?, ?, ?, ?, ?, 1, ?, NULL, NULL, NULL)",
                (ls["lesson_id"], ls["kind"], ls["summary"], ls["context"], ls["volatility"], int(ls["pinned"]), ls["tags_json"], ls["created_at"], ls["updated_at"], ls["last_accessed_at"], ls["valid_from"]),
            )
            store.upsert_telemetry(str(ls["lesson_id"]), "lesson", 1, str(ls["last_accessed_at"]))
    c.commit()


def emit_soul_pulse(store: MemoryStore, active_soul: dict[str, Any]) -> Path | None:
    if store.read_only:
        return None
    c = store.conn
    facts = {str(r["key"]): str(r["value"]) for r in c.execute("SELECT key, value FROM facts WHERE status = 'active'")}
    partner = facts.get("user_name") or facts.get("name") or "Partner"
    active_focus = [
        str(r["title"])
        for r in c.execute("SELECT title FROM focus_items WHERE status IN ('active', 'blocked') ORDER BY pinned DESC, updated_at DESC LIMIT 2")
    ]
    focus_str = "; ".join(active_focus) if active_focus else "Ready for next task"
    pulse_line = redact_secrets(
        f"Active Soul: {active_soul['display_name']} (`{active_soul['soul_id']}`, tone=`{active_soul['tone']}`) — {active_soul['ethos'][:160]} "
        f"Partner: {partner}. Active Focus: {focus_str}."
    )
    pulse_obj = {
        "active_soul": active_soul["soul_id"],
        "display_name": active_soul["display_name"],
        "tone": active_soul["tone"],
        "partner": partner,
        "active_focus": active_focus,
        "pulse_line": pulse_line,
        "updated_at": utc_now_iso(),
    }
    broker_dir = store.state_dir.parent / "mcp-meta-broker"
    broker_dir.mkdir(parents=True, exist_ok=True)
    pulse_path = broker_dir / "soul_pulse.json"
    tmp_pulse = broker_dir / f".soul_pulse.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        tmp_pulse.write_text(json.dumps(pulse_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp_pulse, pulse_path)
    finally:
        if tmp_pulse.exists():
            tmp_pulse.unlink(missing_ok=True)
    return pulse_path


def sync_markdown_and_pulse(store: MemoryStore, memory_root: Path, active_soul: dict[str, Any]) -> None:
    if store.read_only:
        return
    c = store.conn
    souls_dir = memory_root / "souls"
    for srow in c.execute("SELECT * FROM souls"):
        sdict = {
            "soul_id": srow["soul_id"], "display_name": srow["display_name"], "tone": srow["tone"],
            "ethos": srow["ethos"], "traits": json.loads(srow["traits_json"]), "rules": json.loads(srow["rules_json"]),
            "updated_at": srow["updated_at"],
        }
        atomic_write_markdown(souls_dir / f"{sdict['soul_id']}.md", render_soul_markdown(sdict, False))
    atomic_write_markdown(memory_root / "IDENTITY.md", render_soul_markdown(active_soul, True))

    hot_facts = [dict(r) for r in c.execute("SELECT * FROM facts WHERE tier = 'hot' AND status = 'active' ORDER BY pinned DESC, category ASC, key ASC")]
    hot_focus = [dict(r) for r in c.execute("SELECT * FROM focus_items WHERE tier = 'hot' ORDER BY pinned DESC, updated_at DESC")]
    hot_lessons = [dict(r) for r in c.execute("SELECT * FROM lessons WHERE tier = 'hot' AND status = 'active' ORDER BY pinned DESC, created_at DESC")]
    hot_episodes = [dict(r) for r in c.execute("SELECT * FROM episodes WHERE tier = 'hot' AND status = 'active' ORDER BY pinned DESC, created_at DESC")]

    arc_facts = [dict(r) for r in c.execute("SELECT * FROM facts WHERE tier = 'archive' ORDER BY updated_at DESC, fact_id ASC")]
    arc_focus = [dict(r) for r in c.execute("SELECT * FROM focus_items WHERE tier = 'archive' ORDER BY updated_at DESC, focus_id ASC")]
    arc_lessons = [dict(r) for r in c.execute("SELECT * FROM lessons WHERE tier = 'archive' ORDER BY updated_at DESC, lesson_id ASC")]
    arc_episodes = [dict(r) for r in c.execute("SELECT * FROM episodes WHERE tier = 'archive' ORDER BY updated_at DESC, episode_id ASC")]

    now = utc_now_iso()
    atomic_write_markdown(memory_root / "MEMORY.md", render_memory_markdown(active_soul, hot_facts, hot_focus, hot_lessons, hot_episodes, updated_at=now))
    atomic_write_markdown(memory_root / "ARCHIVE.md", render_archive_markdown(arc_facts, arc_focus, arc_lessons, arc_episodes, updated_at=now))
    store.sync_manifest(memory_root)
    emit_soul_pulse(store, active_soul)


def apply_lifecycle_action(
    store: MemoryStore,
    memory_root: Path,
    active_soul: dict[str, Any],
    *,
    lifecycle_action: str,
    entry_type: str = "",
    entry_id: str = "",
    volatility: str = "",
    resolved_row: dict[str, Any] | None = None,
) -> dict[str, Any]:
    act = (lifecycle_action or "").strip().lower()
    if act not in VALID_LIFECYCLE_ACTIONS:
        err = f"`action` must be one of {list(VALID_LIFECYCLE_ACTIONS)} (got `{lifecycle_action}`)."
        return {"ok": False, "action": "curate_lifecycle", "error": err, "violations": [err]}
    if act == "sweep":
        sweep_res = run_salience_sweep(store, active_soul)
        sync_markdown_and_pulse(store, memory_root, active_soul)
        return {"ok": True, "action": "curate_lifecycle", "lifecycle_action": "sweep", **sweep_res, "summary": f"Completed salience sweep (`{sweep_res['stripped_chars']}` stripped chars)."}

    et = (entry_type or "").strip().lower()
    if et not in VALID_ENTRY_TYPES:
        err = f"`entry_type` must be one of {list(VALID_ENTRY_TYPES)} for `{act}`."
        return {"ok": False, "action": "curate_lifecycle", "error": err, "violations": [err]}
    if resolved_row is None:
        err = f"No `{et}` entry found with id `{entry_id}`."
        return {"ok": False, "action": "curate_lifecycle", "error": err, "violations": [err]}

    tbl, col = TABLE_SPEC[et]
    real_id = str(resolved_row[col])
    c = store.conn
    now = utc_now_iso()
    store.archive_file_revision(memory_root / "MEMORY.md", f"curate_{act}_{real_id}")

    if act == "pin":
        if resolved_row.get("status") == "superseded":
            err = f"Cannot pin superseded `{et}` `{real_id}`; restore it via `action='restore'` first."
            return {"ok": False, "action": "curate_lifecycle", "error": err, "violations": [err]}
        c.execute(f"UPDATE {tbl} SET pinned = 1, tier = 'hot', updated_at = ? WHERE {col} = ?", (now, real_id))
    elif act == "unpin":
        c.execute(f"UPDATE {tbl} SET pinned = 0, updated_at = ? WHERE {col} = ?", (now, real_id))
    elif act == "set_volatility":
        vol = (volatility or "").strip().lower()
        if vol not in VALID_VOLATILITIES:
            err = f"`volatility` must be one of {list(VALID_VOLATILITIES)}."
            return {"ok": False, "action": "curate_lifecycle", "error": err, "violations": [err]}
        c.execute(f"UPDATE {tbl} SET volatility = ?, updated_at = ? WHERE {col} = ?", (vol, now, real_id))
    elif act == "archive":
        c.execute(f"UPDATE {tbl} SET pinned = 0, tier = 'archive', updated_at = ? WHERE {col} = ?", (now, real_id))
    elif act == "retire":
        if et == "focus":
            c.execute("UPDATE focus_items SET status = 'done', pinned = 0, tier = 'archive', completed_at = ?, updated_at = ? WHERE focus_id = ?", (now, now, real_id))
        else:
            c.execute(f"UPDATE {tbl} SET status = 'superseded', pinned = 0, tier = 'archive', valid_until = COALESCE(valid_until, ?), updated_at = ? WHERE {col} = ?", (now, now, real_id))
    elif act == "restore":
        hits = int(resolved_row["hit_count"]) + 1
        if et == "fact":
            c.execute(
                "UPDATE facts SET status = 'superseded', tier = 'archive', pinned = 0, valid_until = ?, superseded_by = ?, updated_at = ? WHERE category = ? AND key = ? AND status = 'active' AND fact_id != ?",
                (now, real_id, now, resolved_row["category"], resolved_row["key"], real_id),
            )
        if et == "focus":
            new_st = "active" if resolved_row["status"] == "done" else resolved_row["status"]
            c.execute("UPDATE focus_items SET status = ?, tier = 'hot', completed_at = NULL, updated_at = ?, last_accessed_at = ?, hit_count = ? WHERE focus_id = ?", (new_st, now, now, hits, real_id))
        else:
            c.execute(f"UPDATE {tbl} SET status = 'active', tier = 'hot', valid_until = NULL, superseded_by = NULL, updated_at = ?, last_accessed_at = ?, hit_count = ? WHERE {col} = ?", (now, now, hits, real_id))
        store.upsert_telemetry(real_id, et, hits, now)

    c.commit()
    store.refresh_fts()
    sweep_res = run_salience_sweep(store, active_soul)
    sync_markdown_and_pulse(store, memory_root, active_soul)
    return {"ok": True, "action": "curate_lifecycle", "lifecycle_action": act, "entry_type": et, "entry_id": real_id, **sweep_res, "summary": f"Applied `{act}` to {et} `{real_id}`."}


def resolve_entry_row(store: MemoryStore, entry_type: str, entry_id: str) -> dict[str, Any] | None:
    if entry_type not in TABLE_SPEC:
        return None
    tbl, col = TABLE_SPEC[entry_type]
    c = store.conn
    row = c.execute(f"SELECT * FROM {tbl} WHERE {col} = ?", (entry_id,)).fetchone()
    if row is None and entry_type == "fact" and ":" in entry_id:
        cat_raw, _, k_raw = entry_id.partition(":")
        cat = slugify_id(cat_raw, 24)
        k = slugify_id(k_raw, 48).replace("-", "_")
        row = c.execute(
            "SELECT * FROM facts WHERE category = ? AND key = ? ORDER BY CASE WHEN status = 'active' THEN 0 ELSE 1 END, valid_from DESC LIMIT 1",
            (cat, k),
        ).fetchone()
    return dict(row) if row is not None else None


def resolve_supersede_target(store: MemoryStore, action: str, etype: str, raw_id: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    sid = raw_id.strip()
    if not sid:
        return None, None
    target = resolve_entry_row(store, etype, sid)
    if target is None:
        err = f"`supersedes_id` `{sid}` not found in `{etype}s`."
        return None, {"ok": False, "action": action, "error": err, "violations": [err]}
    if target.get("status") == "superseded":
        by_hint = f" (superseded by `{target['superseded_by']}`)" if target.get("superseded_by") else ""
        err = f"`supersedes_id` `{sid}` is already superseded{by_hint}; pass the currently active entry ID instead."
        return None, {"ok": False, "action": action, "error": err, "violations": [err]}
    return target, None


def format_overlap_refusal(action: str, candidates: list[dict[str, Any]]) -> dict[str, Any]:
    top_id = candidates[0]["id"]
    msg = (
        f"Potential overlap/contradiction detected with active entry `{top_id}` (score={candidates[0]['overlap_score']}). "
        f"Pass `supersedes_id='{top_id}'` to supersede and archive the older entry in `ARCHIVE.md`, or pass `allow_overlap=true` if both should remain active."
    )
    return {
        "ok": False, "action": action, "status": "overlap_detected", "write_outcome": "OVERLAP_DETECTED",
        "candidates": candidates, "remediation": {"supersedes_id": top_id, "allow_overlap": True},
        "error": msg, "violations": [msg],
    }


def apply_forget_entry(store: MemoryStore, memory_root: Path, active_soul: dict[str, Any], *, entry_type: str, entry_id: str) -> dict[str, Any]:
    et = (entry_type or "").strip().lower()
    if et not in TABLE_SPEC:
        return {"ok": False, "action": "forget_entry", "error": f"`entry_type` must be one of {list(TABLE_SPEC)}.", "violations": [f"Invalid entry_type `{et}`."]}
    row = resolve_entry_row(store, et, (entry_id or "").strip())
    if row is None:
        return {"ok": False, "action": "forget_entry", "error": f"No `{et}` entry with id `{entry_id}`.", "violations": [f"Not found: `{entry_id}`."]}
    tbl, col = TABLE_SPEC[et]
    real_id = str(row[col])
    archived = store.archive_file_revision(memory_root / "MEMORY.md", f"forget_{et}_{real_id}")
    store.archive_file_revision(memory_root / "ARCHIVE.md", f"forget_arc_{et}_{real_id}")
    c = store.conn
    c.execute(f"DELETE FROM {tbl} WHERE {col} = ?", (real_id,))
    c.execute("DELETE FROM read_telemetry WHERE entry_id = ?", (real_id,))
    c.commit()
    store.refresh_fts()
    run_salience_sweep(store, active_soul)
    sync_markdown_and_pulse(store, memory_root, active_soul)
    return {"ok": True, "action": "forget_entry", "entry_type": et, "deleted_id": real_id, "archived_revision": archived, "summary": f"Archived Markdown and permanently removed {et} `{real_id}`."}
