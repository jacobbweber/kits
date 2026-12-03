#!/usr/bin/env python3
"""Hybrid FTS5 + Trigram + Petrov Salience search, bi-temporal `as_of` context, and sweep helpers."""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from memory_markdown import render_memory_markdown, strip_mem_comments
from memory_schema import (
    COOLING_THRESHOLD,
    HOT_PROSE_CHAR_CAP,
    HOT_SECTION_CAPS,
    SYNONYM_CLUSTERS,
    compute_salience,
    delta_days,
    expand_compound_shadows,
    iso_sort_ts,
    parse_iso_utc,
    query_token_coverage,
    slugify_id,
    utc_now_iso,
)
from memory_store import MemoryStore

TABLE_SPEC: dict[str, tuple[str, str]] = {
    "fact": ("facts", "fact_id"),
    "focus": ("focus_items", "focus_id"),
    "lesson": ("lessons", "lesson_id"),
    "episode": ("episodes", "episode_id"),
}


def row_to_dict(row: sqlite3.Row | dict[str, Any], now_dt: datetime | None = None) -> dict[str, Any]:
    d = dict(row)
    if "tags_json" in d:
        d["tags"] = json.loads(d.pop("tags_json") or "[]")
    if "pinned" in d:
        d["pinned"] = bool(d["pinned"])
    if "volatility" in d and "created_at" in d:
        d["salience"] = compute_salience(
            created_at=str(d.get("created_at") or ""),
            last_accessed_at=str(d.get("last_accessed_at") or d.get("updated_at") or ""),
            hit_count=int(d.get("hit_count", 1)),
            volatility=str(d.get("volatility") or "durable"),
            pinned=bool(d.get("pinned", False)),
            now_dt=now_dt,
        )
    return d


def is_valid_at(row: dict[str, Any], as_of_dt: datetime, *, include_done_focus: bool = False) -> bool:
    vf = parse_iso_utc(str(row.get("valid_from") or row.get("created_at") or row.get("updated_at") or ""))
    if vf is not None and vf > as_of_dt:
        return False
    if row.get("valid_until"):
        vu = parse_iso_utc(str(row["valid_until"]))
        return vu is None or as_of_dt < vu
    if row.get("completed_at") and not include_done_focus:
        done_dt = parse_iso_utc(str(row["completed_at"]))
        return done_dt is None or as_of_dt < done_dt
    return True


def run_salience_sweep(store: MemoryStore, active_soul: dict[str, Any], now_dt: datetime | None = None) -> dict[str, Any]:
    """Enforce Petrov `S < 0.20` cooling, `done > 24h` focus aging, section count caps, and `<=8,500` prose chars."""
    ref_now = now_dt or datetime.now(UTC)
    c = store.conn
    cooled_ids: list[str] = []

    def _sal(r: dict[str, Any]) -> float:
        return compute_salience(
            created_at=str(r["created_at"]),
            last_accessed_at=str(r["last_accessed_at"]),
            hit_count=int(r["hit_count"]),
            volatility=str(r["volatility"]),
            pinned=bool(r["pinned"]),
            now_dt=ref_now,
        )

    facts = [dict(r) for r in c.execute("SELECT * FROM facts")]
    focus = [dict(r) for r in c.execute("SELECT * FROM focus_items")]
    lessons = [dict(r) for r in c.execute("SELECT * FROM lessons")]
    episodes = [dict(r) for r in c.execute("SELECT * FROM episodes")]

    for r in (*facts, *lessons, *episodes):
        r["_sal"] = _sal(r)
        r["_new_pin"] = int(r["pinned"])
        if r["status"] == "superseded":
            r["_new_tier"] = "archive"
            r["_new_pin"] = 0
        elif r["pinned"]:
            r["_new_tier"] = "hot"
        elif r["tier"] == "hot" and r["_sal"] < COOLING_THRESHOLD:
            r["_new_tier"] = "archive"
        else:
            r["_new_tier"] = r["tier"]

    for it in focus:
        it["_sal"] = _sal(it)
        it["_new_pin"] = int(it["pinned"])
        done_age = delta_days(ref_now, str(it.get("completed_at") or it["updated_at"]))
        if it["pinned"]:
            it["_new_tier"] = "hot"
        elif it["tier"] == "hot":
            if (it["status"] == "done" and done_age > 1.0) or (it["status"] == "paused" and it["_sal"] < COOLING_THRESHOLD):
                it["_new_tier"] = "archive"
            else:
                it["_new_tier"] = it["tier"]
        else:
            it["_new_tier"] = it["tier"]

    status_prio = {"blocked": 3, "active": 2, "paused": 1, "done": 0}
    hot_facts = sorted([r for r in facts if r["_new_tier"] == "hot"], key=lambda x: (-int(x["_new_pin"]), -x["_sal"], -iso_sort_ts(str(x["updated_at"])), str(x["category"]), str(x["key"])))
    hot_focus = sorted([r for r in focus if r["_new_tier"] == "hot"], key=lambda x: (-int(x["_new_pin"]), -status_prio.get(str(x["status"]), 0), -x["_sal"], -iso_sort_ts(str(x["updated_at"])), str(x["focus_id"])))
    hot_lessons = sorted([r for r in lessons if r["_new_tier"] == "hot"], key=lambda x: (-int(x["_new_pin"]), -x["_sal"], -iso_sort_ts(str(x["created_at"])), str(x["lesson_id"])))
    hot_episodes = sorted([r for r in episodes if r["_new_tier"] == "hot"], key=lambda x: (-int(x["_new_pin"]), -x["_sal"], -iso_sort_ts(str(x["created_at"])), str(x["episode_id"])))

    for group, cap in (
        (hot_facts, HOT_SECTION_CAPS["facts"]),
        (hot_focus, HOT_SECTION_CAPS["focus"]),
        (hot_lessons, HOT_SECTION_CAPS["lessons"]),
        (hot_episodes, HOT_SECTION_CAPS["episodes"]),
    ):
        while len(group) > cap:
            ev = group.pop()
            ev["_new_tier"] = "archive"
            ev["_new_pin"] = 0

    while True:
        rendered = render_memory_markdown(active_soul, hot_facts, hot_focus, hot_lessons, hot_episodes)
        stripped_len = len(strip_mem_comments(rendered))
        if stripped_len <= HOT_PROSE_CHAR_CAP:
            break
        pool: list[tuple[tuple[int, int, float, float], list[dict[str, Any]], dict[str, Any]]] = []
        for grp, rank in ((hot_episodes, 0), (hot_lessons, 2), (hot_facts, 3)):
            for item in grp:
                pool.append(((int(item["_new_pin"]), rank, float(item["_sal"]), iso_sort_ts(str(item["last_accessed_at"]))), grp, item))
        for item in hot_focus:
            f_rank = 4 if item["status"] in ("active", "blocked") else 1
            pool.append(((int(item["_new_pin"]), f_rank, float(item["_sal"]), iso_sort_ts(str(item["last_accessed_at"]))), hot_focus, item))
        if not pool:
            break
        pool.sort(key=lambda t: t[0])
        _, target_grp, victim = pool[0]
        target_grp.remove(victim)
        victim["_new_tier"] = "archive"
        victim["_new_pin"] = 0

    for tbl, id_col, rows in (
        ("facts", "fact_id", facts),
        ("focus_items", "focus_id", focus),
        ("lessons", "lesson_id", lessons),
        ("episodes", "episode_id", episodes),
    ):
        for r in rows:
            if r["_new_tier"] != r["tier"] or r["_new_pin"] != int(r["pinned"]):
                c.execute(f"UPDATE {tbl} SET tier = ?, pinned = ? WHERE {id_col} = ?", (r["_new_tier"], r["_new_pin"], r[id_col]))
                if r["_new_tier"] == "archive" and r["tier"] != "archive":
                    cooled_ids.append(str(r[id_col]))
    c.commit()
    return {
        "stripped_chars": stripped_len,
        "cooled_ids": cooled_ids,
        "hot_counts": {"facts": len(hot_facts), "focus": len(hot_focus), "lessons": len(hot_lessons), "episodes": len(hot_episodes)},
    }


def execute_hybrid_search(
    store: MemoryStore,
    *,
    query: str,
    limit: int = 10,
    entry_types: Sequence[str] | None = None,
    tags: Sequence[str] | None = None,
    include_cold: bool = True,
    include_superseded: bool = False,
    as_of: str = "",
    reinforce: bool = False,
    read_only: bool = False,
) -> tuple[dict[str, Any], bool]:
    """Run hybrid lexical + trigram + synonym + Petrov salience search; return `(payload, warmed_any)`."""
    as_of_dt: datetime | None = None
    if as_of.strip():
        as_of_dt = parse_iso_utc(as_of, end_of_day_if_date=True)
        if as_of_dt is None:
            return {"ok": False, "action": "search_memory", "error": f"Invalid ISO timestamp `as_of`: `{as_of}`.", "violations": ["Invalid `as_of`."]}, False
    q_expanded = f"{query or ''} {expand_compound_shadows(query or '')}"
    tokens = list(dict.fromkeys(w.lower() for w in re.findall(r"[A-Za-z0-9]{2,}", q_expanded)))
    if not tokens:
        return {"ok": True, "action": "search_memory", "query": query, "hits": [], "summary": "Empty search query."}, False

    syn_terms = list(tokens)
    for t in tokens[:8]:
        for words in SYNONYM_CLUSTERS.values():
            if t in words:
                syn_terms.extend(w for w in sorted(words) if w not in syn_terms)
    fts_q = " OR ".join(f'"{t}"*' for t in syn_terms[:18])
    c = store.conn
    bm25_map: dict[tuple[str, str], float] = {}
    tri_hits: set[tuple[str, str]] = set()
    try:
        for r in c.execute("SELECT entry_id, entry_type, bm25(memory_fts, 0.0, 0.0, 3.0, 1.5, 2.5, 1.2) AS rk FROM memory_fts WHERE memory_fts MATCH ? LIMIT 80", (fts_q,)):
            bm25_map[(str(r["entry_type"]), str(r["entry_id"]))] = float(r["rk"])
    except sqlite3.OperationalError:
        pass
    tri_tokens = [t for t in tokens[:6] if len(t) >= 3]
    if tri_tokens:
        tri_q = " OR ".join(f'"{t}"' for t in tri_tokens)
        try:
            for r in c.execute("SELECT entry_id, entry_type FROM memory_trigram_fts WHERE memory_trigram_fts MATCH ? LIMIT 60", (tri_q,)):
                tri_hits.add((str(r["entry_type"]), str(r["entry_id"])))
        except sqlite3.OperationalError:
            pass

    allowed_types = {t.strip().lower() for t in entry_types} if entry_types else {"soul", "fact", "focus", "lesson", "episode"}
    req_tags = {slugify_id(t, 32) for t in (tags or ()) if slugify_id(t, 32)}
    ref_now = as_of_dt or datetime.now(UTC)
    scored: list[dict[str, Any]] = []

    for etype, eid in set(bm25_map) | tri_hits:
        if etype not in allowed_types:
            continue
        if etype == "soul":
            if req_tags:
                continue
            srow = c.execute("SELECT * FROM souls WHERE soul_id = ?", (eid,)).fetchone()
            if srow is None:
                continue
            title = str(srow["display_name"])
            body = f"{srow['ethos']} {' '.join(json.loads(srow['traits_json']))} {' '.join(json.loads(srow['rules_json']))}"
            etags: list[str] = []
            status, tier, sal = "active", "hot", 1.0
            valid_from, valid_until = str(srow["updated_at"]), None
        else:
            tbl, col = TABLE_SPEC[etype]
            erow = c.execute(f"SELECT * FROM {tbl} WHERE {col} = ?", (eid,)).fetchone()
            if erow is None:
                continue
            rd = dict(erow)
            status, tier = str(rd.get("status") or "active"), str(rd.get("tier") or "hot")
            if as_of_dt is not None:
                if not is_valid_at(rd, as_of_dt):
                    continue
            else:
                if status == "superseded" and not include_superseded:
                    continue
                if status != "superseded" and tier == "archive" and not include_cold:
                    continue
            etags = json.loads(str(rd.get("tags_json") or "[]"))
            if req_tags and not (req_tags & set(etags)):
                continue
            if etype == "fact":
                title, body = f"{rd['category']}:{rd['key']}", str(rd["value"])
            elif etype == "focus":
                title, body = str(rd["title"]), f"[{rd['status']}] {rd['next_step']} {rd['blocker']}".strip()
            elif etype == "lesson":
                title, body = str(rd["kind"]), f"{rd['summary']} {rd['context']}".strip()
            else:
                title, body = str(rd["outcome"]), f"{rd['summary']} {rd['next_step']}".strip()
            sal = compute_salience(
                created_at=str(rd["created_at"]), last_accessed_at=str(rd["last_accessed_at"]),
                hit_count=int(rd["hit_count"]), volatility=str(rd["volatility"]), pinned=bool(rd["pinned"]), now_dt=ref_now,
            )
            valid_from, valid_until = str(rd.get("valid_from") or rd["created_at"]), rd.get("valid_until")

        kappa, bonus = query_token_coverage(query, f"{title} {body}", etags)
        b_pos = max(0.0, -bm25_map.get((etype, eid), 0.0))
        is_tri = (etype, eid) in tri_hits and len(tokens) == 1
        if kappa <= 0.0 and not is_tri:
            continue
        s_bm25 = (b_pos / (b_pos + 1.5)) * (0.40 + 0.60 * kappa)
        eff_cov = max(kappa, 0.45 if is_tri else 0.0)
        rel = min(1.0, 0.55 * s_bm25 + 0.45 * eff_cov + bonus)
        if rel <= 0.0:
            continue
        gamma = 1.0 if (as_of_dt is not None or status != "superseded") else 0.55
        score = round(gamma * rel * (0.65 + 0.35 * sal), 6)
        scored.append({
            "entry_id": eid, "entry_type": etype, "title": title, "snippet": body[:280],
            "status": status, "tier": tier, "tags": etags, "salience": round(sal, 4),
            "score": score, "valid_from": valid_from, "valid_until": valid_until,
        })

    scored.sort(key=lambda h: (-float(h["score"]), h["entry_id"]))
    hits = scored[: max(1, min(limit, 30))]
    warmed = False

    if reinforce and hits and not read_only:
        now = utc_now_iso()
        for h in hits:
            et, eid = str(h["entry_type"]), str(h["entry_id"])
            if et in TABLE_SPEC and h["status"] != "superseded":
                tbl, col = TABLE_SPEC[et]
                r = c.execute(f"SELECT created_at, hit_count, volatility, pinned, tier FROM {tbl} WHERE {col} = ?", (eid,)).fetchone()
                if r is not None:
                    nh = int(r["hit_count"]) + 1
                    nsal = compute_salience(created_at=str(r["created_at"]), last_accessed_at=now, hit_count=nh, volatility=str(r["volatility"]), pinned=bool(r["pinned"]))
                    ntier = "hot" if (r["tier"] == "hot" or nsal >= COOLING_THRESHOLD) else "archive"
                    if ntier != r["tier"]:
                        warmed = True
                        h["tier"] = ntier
                    c.execute(f"UPDATE {tbl} SET hit_count = ?, last_accessed_at = ?, tier = ? WHERE {col} = ?", (nh, now, ntier, eid))
                    store.upsert_telemetry(eid, et, nh, now)
        c.commit()

    return {"ok": True, "action": "search_memory", "query": query, "as_of": as_of or None, "hits": hits, "summary": f"Memory search `{query}`: {len(hits)} hit(s)."}, warmed


def build_context_snapshot(
    store: MemoryStore,
    memory_root: str,
    active_soul: dict[str, Any],
    *,
    include_done_focus: bool = False,
    include_cold: bool = False,
    lesson_limit: int = 8,
    episode_limit: int = 5,
    as_of: str = "",
) -> dict[str, Any]:
    as_of_dt = parse_iso_utc(as_of, end_of_day_if_date=True) if as_of.strip() else None
    if as_of.strip() and as_of_dt is None:
        return {"ok": False, "action": "get_context", "error": f"Invalid ISO timestamp `as_of`: `{as_of}`.", "violations": ["Invalid `as_of`."]}
    ref_now = as_of_dt or datetime.now(UTC)
    c = store.conn
    tier_clause = "" if (include_cold or as_of_dt) else " AND tier = 'hot'"

    raw_facts = [dict(r) for r in c.execute(f"SELECT * FROM facts WHERE 1=1{tier_clause} ORDER BY pinned DESC, category, key")]
    foc_where = " WHERE 1=1" if (include_done_focus or as_of_dt is not None) else " WHERE status != 'done'"
    raw_focus = [dict(r) for r in c.execute("SELECT * FROM focus_items" + foc_where + tier_clause + " ORDER BY pinned DESC, updated_at DESC")]
    raw_lessons = [dict(r) for r in c.execute(f"SELECT * FROM lessons WHERE 1=1{tier_clause} ORDER BY pinned DESC, created_at DESC")]
    raw_episodes = [dict(r) for r in c.execute(f"SELECT * FROM episodes WHERE 1=1{tier_clause} ORDER BY pinned DESC, created_at DESC")]

    facts = [row_to_dict(r, ref_now) for r in raw_facts if (is_valid_at(r, as_of_dt) if as_of_dt else r["status"] == "active")]
    focus: list[dict[str, Any]] = []
    for r in raw_focus:
        if as_of_dt is not None and not is_valid_at(r, as_of_dt, include_done_focus=include_done_focus):
            continue
        fd = row_to_dict(r, ref_now)
        if as_of_dt is not None and fd.get("status") == "done" and fd.get("completed_at"):
            done_dt = parse_iso_utc(str(fd["completed_at"]))
            if done_dt is not None and as_of_dt < done_dt:
                fd["status"] = "active"
        focus.append(fd)
    lessons = [row_to_dict(r, ref_now) for r in raw_lessons if (is_valid_at(r, as_of_dt) if as_of_dt else r["status"] == "active")][: max(1, min(lesson_limit, 50))]
    episodes = [row_to_dict(r, ref_now) for r in raw_episodes if (is_valid_at(r, as_of_dt) if as_of_dt else r["status"] == "active")][: max(1, min(episode_limit, 30))]
    return {
        "ok": True, "action": "get_context", "memory_dir": memory_root, "as_of": as_of or None,
        "active_soul": active_soul, "facts": facts, "focus_items": focus, "recent_lessons": lessons, "recent_episodes": episodes,
        "summary": f"Soul `{active_soul['soul_id']}` (tone={active_soul['tone']}), {len(facts)} fact(s), {len(focus)} focus, {len(lessons)} lesson(s), {len(episodes)} episode(s).",
    }


def build_checkin_snapshot(store: MemoryStore, active_soul: dict[str, Any], *, note: str = "", episode_limit: int = 3) -> dict[str, Any]:
    c, now_dt = store.conn, datetime.now(UTC)
    focus = [row_to_dict(r, now_dt) for r in c.execute("SELECT * FROM focus_items WHERE status != 'done' ORDER BY pinned DESC, updated_at DESC")]
    active = [f for f in focus if f["status"] == "active"]
    blocked = [f for f in focus if f["status"] == "blocked"]
    lessons = [row_to_dict(r, now_dt) for r in c.execute("SELECT * FROM lessons WHERE status = 'active' AND tier = 'hot' ORDER BY pinned DESC, created_at DESC LIMIT 5")]
    facts_cnt = int((c.execute("SELECT COUNT(*) FROM facts WHERE status = 'active'").fetchone() or (0,))[0])
    arc_cnt = sum(int((c.execute(f"SELECT COUNT(*) FROM {t} WHERE tier = 'archive'").fetchone() or (0,))[0]) for t in ("facts", "focus_items", "lessons", "episodes"))
    episodes = [row_to_dict(r, now_dt) for r in c.execute("SELECT * FROM episodes WHERE status = 'active' ORDER BY created_at DESC LIMIT ?", (max(1, min(int(episode_limit), 15)),))]
    rec = active[0]["next_step"] or active[0]["title"] if active else "Review goals or capture today's top priority via `memory_upsert_focus`."
    return {
        "ok": True, "action": "checkin_snapshot",
        "soul": {"soul_id": active_soul["soul_id"], "display_name": active_soul["display_name"], "tone": active_soul["tone"]},
        "where_we_stand": {"active_count": len(active), "blocked_count": len(blocked), "facts_count": facts_cnt, "archive_count": arc_cnt, "recent_episodes": episodes, "recent_checkins": episodes[:3]},
        "active_priorities": active, "blockers": blocked, "recent_lessons": lessons, "recent_episodes": episodes, "recommended_next_step": rec,
        **({"note_hint": "Use `memory_log_episode` to persist session handoffs or notes."} if note.strip() else {}),
        "summary": f"Check-In: {len(active)} active priority(s), {len(blocked)} blocker(s), {len(episodes)} recent episode(s), soul=`{active_soul['soul_id']}` ({active_soul['tone']}).",
    }
