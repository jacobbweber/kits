#!/usr/bin/env python3
"""Companion Soul, Bi-Temporal Memory & Check-In Engine (`MemoryEngine` v2)."""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from memory_lifecycle import (  # noqa: E402
    apply_forget_entry,
    apply_lifecycle_action,
    emit_soul_pulse,
    format_overlap_refusal,
    load_markdown_into_db,
    merge_v1_markdown_overlays,
    resolve_entry_row,
    resolve_supersede_target,
    sync_markdown_and_pulse,
)
from memory_markdown import atomic_write_markdown, render_soul_markdown  # noqa: E402
from memory_schema import (  # noqa: E402
    COOLING_THRESHOLD,
    DEFAULT_SPARK_SOUL,
    VALID_EPISODE_OUTCOMES,
    VALID_FACT_CATEGORIES,
    VALID_FOCUS_STATUSES,
    VALID_LESSON_KINDS,
    VALID_TONES,
    VALID_VOLATILITIES,
    collapse_single_line,
    compute_salience,
    content_similarity,
    extract_anchor_signature,
    normalize_focus_id,
    normalize_tags,
    resolve_memory_and_state_dirs,
    safe_bool,
    safe_int,
    short_id,
    slugify_id,
    topical_overlap_score,
    utc_now_iso,
    validate_clean_text,
)
from memory_search import (  # noqa: E402
    TABLE_SPEC,
    build_checkin_snapshot,
    build_context_snapshot,
    execute_hybrid_search,
    run_salience_sweep,
)
from memory_store import MemoryStore  # noqa: E402


class MemoryEngine:
    """Deterministic v2 engine managing `IDENTITY.md`, `souls/*.md`, `MEMORY.md`, `ARCHIVE.md`, and SQLite FTS5."""

    def __init__(
        self,
        memory_dir: str | Path | None = None,
        state_dir: str | Path | None = None,
        cwd: Path | None = None,
        read_only: bool = False,
    ) -> None:
        self.root, self.state_dir = resolve_memory_and_state_dirs(memory_dir=memory_dir, state_dir=state_dir, cwd=cwd)
        self.read_only = bool(read_only)
        self.souls_dir = self.root / "souls"
        self.identity_path = self.root / "IDENTITY.md"
        self.memory_path = self.root / "MEMORY.md"
        self.archive_path = self.root / "ARCHIVE.md"
        self.store = MemoryStore(self.state_dir, memory_dir=self.root, read_only=self.read_only)
        self.ensure_initialized()

    def close(self) -> None:
        self.store.close()

    def ensure_initialized(self) -> None:
        with self.store.operation_lock():
            self._sync_external_changes(initial=True)

    def _sync_external_changes(self, *, initial: bool = False) -> None:
        c = self.store.conn
        if self.read_only:
            changed = self.store.detect_changed_paths(self.root)
            if changed:
                if not self.store.ephemeral_readonly:
                    self.store.switch_to_ephemeral_readonly()
                load_markdown_into_db(self.store, self.root, changed_paths=changed)
                self.store.sync_manifest(self.root)
            return

        self.root.mkdir(parents=True, exist_ok=True)
        self.souls_dir.mkdir(parents=True, exist_ok=True)
        if not any(self.souls_dir.glob("*.md")) and not self.identity_path.is_file():
            seed = {**DEFAULT_SPARK_SOUL, "updated_at": utc_now_iso()}
            atomic_write_markdown(self.souls_dir / "spark.md", render_soul_markdown(seed, False))

        if self.store.just_migrated_v1:
            self.store.just_migrated_v1 = False
            merge_v1_markdown_overlays(self.store, self.root)
            self.store.refresh_fts()
            self._sweep_and_sync()
            return

        soul_cnt = int((c.execute("SELECT COUNT(*) FROM souls").fetchone() or (0,))[0])
        changed = self.store.detect_changed_paths(self.root)
        if soul_cnt == 0 or changed:
            load_markdown_into_db(self.store, self.root, changed_paths=changed)
            self._sweep_and_sync()
        elif not (self.identity_path.is_file() and self.memory_path.is_file() and self.archive_path.is_file()):
            sync_markdown_and_pulse(self.store, self.root, self._active_soul_dict())
        elif initial:
            emit_soul_pulse(self.store, self._active_soul_dict())

    def _sweep_and_sync(self) -> None:
        soul = self._active_soul_dict()
        run_salience_sweep(self.store, soul)
        sync_markdown_and_pulse(self.store, self.root, soul)

    def rebuild_from_markdown(self, *, changed_paths: set[str] | None = None) -> dict[str, Any]:
        if self.read_only:
            return {"ok": False, "action": "reindex", "error": "Cannot rebuild index in `read_only` mode.", "violations": ["Read-only mode."]}
        with self.store.operation_lock():
            load_markdown_into_db(self.store, self.root, changed_paths=changed_paths)
            self._sweep_and_sync()
            return {"ok": True, "action": "reindex", "summary": f"Rebuilt Memory v2 SQLite index from `{self.root}`."}

    def _active_soul_dict(self) -> dict[str, Any]:
        c = self.store.conn
        row = c.execute("SELECT value FROM mem_meta WHERE key = 'active_soul'").fetchone()
        aid = str(row["value"]) if row else "spark"
        srow = c.execute("SELECT * FROM souls WHERE soul_id = ?", (aid,)).fetchone() or c.execute("SELECT * FROM souls ORDER BY soul_id LIMIT 1").fetchone()
        if srow is None:
            return {**DEFAULT_SPARK_SOUL, "updated_at": utc_now_iso()}
        return {
            "soul_id": srow["soul_id"], "display_name": srow["display_name"], "tone": srow["tone"],
            "ethos": srow["ethos"], "traits": json.loads(srow["traits_json"]), "rules": json.loads(srow["rules_json"]),
            "updated_at": srow["updated_at"],
        }

    # Soul Profile Operations
    def get_soul(self, soul_id: str = "") -> dict[str, Any]:
        with self.store.operation_lock():
            self._sync_external_changes()
            if not soul_id.strip():
                active = self._active_soul_dict()
                souls = [str(r["soul_id"]) for r in self.store.conn.execute("SELECT soul_id FROM souls ORDER BY soul_id")]
                return {"ok": True, "action": "get_soul", "active": True, "soul": active, "available_souls": souls, "summary": f"Active soul `{active['soul_id']}` ({active['display_name']}, tone={active['tone']})."}
            sid = slugify_id(soul_id)
            row = self.store.conn.execute("SELECT * FROM souls WHERE soul_id = ?", (sid,)).fetchone()
            if row is None:
                known = [str(r["soul_id"]) for r in self.store.conn.execute("SELECT soul_id FROM souls ORDER BY soul_id")]
                return {"ok": False, "action": "get_soul", "error": f"Unknown soul `{sid}`. Available: {known}.", "violations": [f"Unknown soul `{sid}`."]}
            active_id = self._active_soul_dict()["soul_id"]
            soul = {
                "soul_id": row["soul_id"], "display_name": row["display_name"], "tone": row["tone"],
                "ethos": row["ethos"], "traits": json.loads(row["traits_json"]), "rules": json.loads(row["rules_json"]),
                "updated_at": row["updated_at"],
            }
            return {"ok": True, "action": "get_soul", "active": sid == active_id, "soul": soul, "summary": f"Loaded soul `{sid}`."}

    def list_souls(self) -> dict[str, Any]:
        with self.store.operation_lock():
            self._sync_external_changes()
            active_id = self._active_soul_dict()["soul_id"]
            rows = [
                {"soul_id": r["soul_id"], "display_name": r["display_name"], "tone": r["tone"], "active": r["soul_id"] == active_id, "ethos": r["ethos"]}
                for r in self.store.conn.execute("SELECT * FROM souls ORDER BY soul_id")
            ]
            return {"ok": True, "action": "list_souls", "active_soul": active_id, "souls": rows, "summary": f"{len(rows)} soul profile(s); active=`{active_id}`."}

    def upsert_soul(
        self, *, soul_id: str, display_name: str = "", tone: str = "balanced",
        ethos: str, traits: Sequence[str] | None = None, rules: Sequence[str] | None = None, set_active: bool = True,
    ) -> dict[str, Any]:
        sid = slugify_id(soul_id)
        dname = collapse_single_line(display_name or sid.title())
        violations: list[str] = []
        if not sid:
            violations.append("Valid `soul_id` slug is required.")
        clean_tone = (tone or "").strip().lower()
        if clean_tone not in VALID_TONES:
            violations.append(f"`tone` must be one of {list(VALID_TONES)} (got `{tone}`).")
        if sid:
            violations.extend(validate_clean_text("display_name", dname, max_chars=120))
        violations.extend(validate_clean_text("ethos", ethos, max_chars=500))
        clean_traits = [collapse_single_line(t) for t in (traits or DEFAULT_SPARK_SOUL["traits"]) if t and collapse_single_line(t)]
        clean_rules = [collapse_single_line(r) for r in (rules or DEFAULT_SPARK_SOUL["rules"]) if r and collapse_single_line(r)]
        for item in (*clean_traits, *clean_rules):
            violations.extend(validate_clean_text("trait/rule", item, max_chars=300))
        if violations:
            return {"ok": False, "action": "upsert_soul", "error": "; ".join(violations), "violations": violations}

        with self.store.operation_lock():
            self._sync_external_changes()
            sfile = self.souls_dir / f"{sid}.md"
            self.store.archive_file_revision(sfile, f"upsert_soul_{sid}")
            if set_active:
                self.store.archive_file_revision(self.identity_path, "identity_update")
            now = utc_now_iso()
            clean_ethos = collapse_single_line(ethos)
            soul_dict = {"soul_id": sid, "display_name": dname, "tone": clean_tone, "ethos": clean_ethos, "traits": clean_traits, "rules": clean_rules, "updated_at": now}

            c = self.store.conn
            c.execute(
                "INSERT OR REPLACE INTO souls(soul_id, display_name, tone, ethos, traits_json, rules_json, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (sid, dname, clean_tone, clean_ethos, json.dumps(clean_traits, ensure_ascii=False), json.dumps(clean_rules, ensure_ascii=False), now),
            )
            if set_active:
                c.execute("INSERT OR REPLACE INTO mem_meta(key, value) VALUES ('active_soul', ?)", (sid,))
            c.commit()
            self.store.refresh_fts()
            sync_markdown_and_pulse(self.store, self.root, self._active_soul_dict())
            return {"ok": True, "action": "upsert_soul", "soul": soul_dict, "active": set_active, "summary": f"Saved soul `{sid}` (tone=`{clean_tone}`, active={set_active})."}

    def switch_or_tone(self, *, soul_id: str = "", tone: str = "") -> dict[str, Any]:
        with self.store.operation_lock():
            self._sync_external_changes()
            c = self.store.conn
            target_id = slugify_id(soul_id) if soul_id.strip() else self._active_soul_dict()["soul_id"]
            row = c.execute("SELECT * FROM souls WHERE soul_id = ?", (target_id,)).fetchone()
            if row is None:
                known = [str(r["soul_id"]) for r in c.execute("SELECT soul_id FROM souls ORDER BY soul_id")]
                return {"ok": False, "action": "switch_or_tone", "error": f"Unknown soul `{target_id}`. Available: {known}.", "violations": [f"Unknown soul `{target_id}`."]}
            new_tone = (tone or str(row["tone"])).strip().lower()
            if new_tone not in VALID_TONES:
                return {"ok": False, "action": "switch_or_tone", "error": f"`tone` must be one of {list(VALID_TONES)}.", "violations": [f"Invalid tone `{tone}`."]}
            self.store.archive_file_revision(self.identity_path, "switch_or_tone")
            c.execute("UPDATE souls SET tone = ?, updated_at = ? WHERE soul_id = ?", (new_tone, utc_now_iso(), target_id))
            c.execute("INSERT OR REPLACE INTO mem_meta(key, value) VALUES ('active_soul', ?)", (target_id,))
            c.commit()
            sync_markdown_and_pulse(self.store, self.root, self._active_soul_dict())
            return {"ok": True, "action": "switch_or_tone", "active_soul": target_id, "tone": new_tone, "summary": f"Active soul is now `{target_id}` with tone=`{new_tone}`."}

    def delete_soul(self, *, soul_id: str) -> dict[str, Any]:
        with self.store.operation_lock():
            self._sync_external_changes()
            sid = slugify_id(soul_id)
            if sid == self._active_soul_dict()["soul_id"]:
                return {"ok": False, "action": "delete_soul", "error": f"Cannot delete currently active soul `{sid}`; switch to another soul first.", "violations": ["Cannot delete active soul."]}
            sfile = self.souls_dir / f"{sid}.md"
            if self.store.conn.execute("SELECT 1 FROM souls WHERE soul_id = ?", (sid,)).fetchone() is None and not sfile.is_file():
                return {"ok": False, "action": "delete_soul", "error": f"Soul `{sid}` not found.", "violations": [f"Unknown soul `{sid}`."]}
            archived = self.store.archive_file_revision(sfile, f"deleted_soul_{sid}")
            sfile.unlink(missing_ok=True)
            self.store.conn.execute("DELETE FROM souls WHERE soul_id = ?", (sid,))
            self.store.conn.commit()
            self.store.refresh_fts()
            self.store.sync_manifest(self.root)
            return {"ok": True, "action": "delete_soul", "deleted_soul": sid, "archived_revision": archived, "summary": f"Archived and removed soul `{sid}`."}

    # Anchor-Safe Write State Machine
    def remember_fact(
        self, *, category: str = "preference", key: str, value: str, volatility: str = "durable",
        pinned: bool | None = None, tags: Sequence[str] | None = None, supersedes_id: str = "", allow_overlap: bool = False,
    ) -> dict[str, Any]:
        cat = (category or "preference").strip().lower()
        k = slugify_id(key, 48).replace("-", "_")
        vol = (volatility or "durable").strip().lower()
        clean_val = collapse_single_line(value)
        violations = (
            ([f"`category` must be one of {list(VALID_FACT_CATEGORIES)} (got `{category}`)."] if cat not in VALID_FACT_CATEGORIES else [])
            + (["Valid `key` identifier is required."] if not k else [])
            + ([f"`volatility` must be one of {list(VALID_VOLATILITIES)} (got `{volatility}`)."] if vol not in VALID_VOLATILITIES else [])
            + validate_clean_text("value", clean_val, max_chars=600, suggest_wiki=True)
        )
        if violations:
            return {"ok": False, "action": "remember_fact", "error": "; ".join(violations), "violations": violations}

        with self.store.operation_lock():
            self._sync_external_changes()
            c, now, new_sig = self.store.conn, utc_now_iso(), extract_anchor_signature(clean_val)
            sup_target, sup_err = resolve_supersede_target(self.store, "remember_fact", "fact", supersedes_id)
            if sup_err is not None:
                return sup_err

            same_key_row = c.execute("SELECT * FROM facts WHERE category = ? AND key = ? AND status = 'active'", (cat, k)).fetchone()
            if same_key_row is not None and sup_target is None:
                ex = dict(same_key_row)
                sim = content_similarity(str(ex["value"]), clean_val)
                if str(ex["value"]).lower() == clean_val.lower() or (sim >= 0.92 and extract_anchor_signature(str(ex["value"])) == new_sig):
                    nh = int(ex["hit_count"]) + 1
                    eff_pin = int(bool(pinned)) if pinned is not None else int(ex["pinned"])
                    eff_tags = json.dumps(normalize_tags(tags, clean_val, cat), ensure_ascii=False) if tags is not None else str(ex["tags_json"])
                    nsal = compute_salience(created_at=str(ex["created_at"]), last_accessed_at=now, hit_count=nh, volatility=vol, pinned=bool(eff_pin))
                    ntier = "hot" if (ex["tier"] == "hot" or eff_pin or nsal >= COOLING_THRESHOLD) else "archive"
                    c.execute("UPDATE facts SET volatility = ?, pinned = ?, tags_json = ?, updated_at = ?, last_accessed_at = ?, hit_count = ?, tier = ? WHERE fact_id = ?", (vol, eff_pin, eff_tags, now, now, nh, ntier, ex["fact_id"]))
                    self.store.upsert_telemetry(str(ex["fact_id"]), "fact", nh, now)
                    c.commit()
                    self.store.refresh_fts()
                    self._sweep_and_sync()
                    return {"ok": True, "action": "remember_fact", "write_outcome": "NOOP_REINFORCE", "fact_id": ex["fact_id"], "category": cat, "key": k, "value": clean_val, "hit_count": nh, "summary": f"Reinforced existing fact `{ex['fact_id']}` (`hits={nh}`)."}
                sup_target = ex

            if sup_target is None and not allow_overlap:
                overlaps: list[dict[str, Any]] = []
                for r in c.execute("SELECT * FROM facts WHERE status = 'active'"):
                    if r["category"] == cat and r["key"] == k:
                        continue
                    cand_sig = extract_anchor_signature(str(r["value"]))
                    ov = topical_overlap_score(str(r["value"]), clean_val, extra_a=str(r["key"]), extra_b=k)
                    sim = content_similarity(str(r["value"]), clean_val)
                    eff_ov = max(ov, sim if cand_sig != new_sig and sim >= 0.65 else 0.0)
                    if eff_ov >= 0.50:
                        overlaps.append({"id": str(r["fact_id"]), "category": str(r["category"]), "key": str(r["key"]), "value": str(r["value"]), "overlap_score": round(eff_ov, 3), "anchor_mismatch": cand_sig != new_sig})
                if overlaps:
                    overlaps.sort(key=lambda x: -float(x["overlap_score"]))
                    return format_overlap_refusal("remember_fact", overlaps[:3])

            self.store.archive_file_revision(self.memory_path, f"fact_{k}")
            fid = short_id("fac", f"{cat}:{k}:{clean_val}:{now}")
            eff_pin = int(bool(pinned)) if pinned is not None else (int(sup_target["pinned"]) if sup_target is not None else (1 if cat == "profile" else 0))
            tags_json = json.dumps(normalize_tags(tags, clean_val, cat), ensure_ascii=False)
            outcome, sup_id = "INSERT", None
            if sup_target is not None:
                sup_id, outcome = str(sup_target["fact_id"]), "SUPERSEDE_AND_ARCHIVE"
                self.store.archive_file_revision(self.archive_path, f"supersede_{k}")
                c.execute("UPDATE facts SET status = 'superseded', tier = 'archive', pinned = 0, valid_until = ?, superseded_by = ?, updated_at = ? WHERE fact_id = ?", (now, fid, now, sup_id))
                if same_key_row is not None and str(same_key_row["fact_id"]) != sup_id:
                    c.execute("UPDATE facts SET status = 'superseded', tier = 'archive', pinned = 0, valid_until = ?, superseded_by = ?, updated_at = ? WHERE fact_id = ?", (now, fid, now, str(same_key_row["fact_id"])))

            c.execute(
                "INSERT INTO facts(fact_id, category, key, value, status, tier, volatility, pinned, tags_json, created_at, updated_at, last_accessed_at, hit_count, valid_from, valid_until, supersedes_id, superseded_by) VALUES (?, ?, ?, ?, 'active', 'hot', ?, ?, ?, ?, ?, ?, 1, ?, NULL, ?, NULL)",
                (fid, cat, k, clean_val, vol, eff_pin, tags_json, now, now, now, now, sup_id),
            )
            self.store.upsert_telemetry(fid, "fact", 1, now)
            c.commit()
            self.store.refresh_fts()
            self._sweep_and_sync()
            return {"ok": True, "action": "remember_fact", "write_outcome": outcome, "fact_id": fid, "category": cat, "key": k, "value": clean_val, "valid_from": now, "superseded_id": sup_id, "summary": f"Saved durable fact `{fid}` (`{cat}:{k}`, outcome={outcome})."}

    def upsert_focus(
        self, *, title: str, status: str = "active", next_step: str = "", blocker: str = "",
        focus_id: str = "", volatility: str = "project", pinned: bool | None = None, tags: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        st, vol = (status or "active").strip().lower(), (volatility or "project").strip().lower()
        clean_title, clean_next, clean_blk = collapse_single_line(title), collapse_single_line(next_step), collapse_single_line(blocker)
        violations = (
            ([f"`status` must be one of {list(VALID_FOCUS_STATUSES)} (got `{status}`)."] if st not in VALID_FOCUS_STATUSES else [])
            + ([f"`volatility` must be one of {list(VALID_VOLATILITIES)} (got `{volatility}`)."] if vol not in VALID_VOLATILITIES else [])
            + validate_clean_text("title", clean_title, max_chars=200)
            + (validate_clean_text("next_step", clean_next, max_chars=300) if clean_next else [])
            + (validate_clean_text("blocker", clean_blk, max_chars=300) if clean_blk else [])
        )
        if violations:
            return {"ok": False, "action": "upsert_focus", "error": "; ".join(violations), "violations": violations}

        with self.store.operation_lock():
            self._sync_external_changes()
            self.store.archive_file_revision(self.memory_path, "upsert_focus")
            now, c = utc_now_iso(), self.store.conn
            if focus_id.strip():
                fid = normalize_focus_id(focus_id)
                if not fid:
                    return {"ok": False, "action": "upsert_focus", "error": "Valid `focus_id` is required.", "violations": ["Invalid `focus_id`."]}
                ex = c.execute("SELECT * FROM focus_items WHERE focus_id = ?", (fid,)).fetchone()
            else:
                fid = short_id("foc", clean_title.lower())
                ex = c.execute("SELECT * FROM focus_items WHERE focus_id = ?", (fid,)).fetchone()
                if ex is None:
                    ex = c.execute("SELECT * FROM focus_items WHERE LOWER(title) = ? ORDER BY CASE WHEN status != 'done' THEN 0 ELSE 1 END, updated_at DESC LIMIT 1", (clean_title.lower(),)).fetchone()
                    if ex is not None:
                        fid = str(ex["focus_id"])
            ca = str(ex["created_at"]) if ex else now
            hits = int(ex["hit_count"]) + 1 if ex else 1
            eff_pin = int(bool(pinned)) if pinned is not None else (int(ex["pinned"]) if ex else 0)
            done_at = (str(ex["completed_at"]) if (ex and ex["completed_at"] and st == "done") else now) if st == "done" else None
            tags_json = json.dumps(normalize_tags(tags, clean_title, st), ensure_ascii=False)
            c.execute(
                "INSERT OR REPLACE INTO focus_items(focus_id, title, status, tier, volatility, pinned, next_step, blocker, tags_json, created_at, updated_at, last_accessed_at, hit_count, completed_at) VALUES (?, ?, ?, 'hot', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (fid, clean_title, st, vol, eff_pin, clean_next, clean_blk, tags_json, ca, now, now, hits, done_at),
            )
            self.store.upsert_telemetry(fid, "focus", hits, now)
            c.commit()
            self.store.refresh_fts()
            self._sweep_and_sync()
            return {"ok": True, "action": "upsert_focus", "focus_id": fid, "status": st, "title": clean_title, "summary": f"Updated focus `{fid}` (`{st}`)."}

    def record_lesson(
        self, *, kind: str = "lesson", summary: str, context: str = "", volatility: str = "durable",
        pinned: bool = False, tags: Sequence[str] | None = None, supersedes_id: str = "", allow_overlap: bool = False,
    ) -> dict[str, Any]:
        k, vol = (kind or "lesson").strip().lower(), (volatility or "durable").strip().lower()
        clean_sum, clean_ctx = collapse_single_line(summary), collapse_single_line(context)
        violations = (
            ([f"`kind` must be one of {list(VALID_LESSON_KINDS)} (got `{kind}`)."] if k not in VALID_LESSON_KINDS else [])
            + ([f"`volatility` must be one of {list(VALID_VOLATILITIES)} (got `{volatility}`)."] if vol not in VALID_VOLATILITIES else [])
            + validate_clean_text("summary", clean_sum, max_chars=600, suggest_wiki=True)
            + (validate_clean_text("context", clean_ctx, max_chars=300) if clean_ctx else [])
        )
        if violations:
            return {"ok": False, "action": "record_lesson", "error": "; ".join(violations), "violations": violations}

        with self.store.operation_lock():
            self._sync_external_changes()
            c, now, new_sig = self.store.conn, utc_now_iso(), extract_anchor_signature(clean_sum)
            sup_target, sup_err = resolve_supersede_target(self.store, "record_lesson", "lesson", supersedes_id)
            if sup_err is not None:
                return sup_err

            if sup_target is None:
                overlaps: list[dict[str, Any]] = []
                for r in c.execute("SELECT * FROM lessons WHERE status = 'active'"):
                    cand_sum = str(r["summary"])
                    cand_sig = extract_anchor_signature(cand_sum)
                    sim = content_similarity(cand_sum, clean_sum)
                    if sim >= 0.92 and cand_sig == new_sig:
                        nh = int(r["hit_count"]) + 1
                        eff_pin = int(bool(pinned)) or int(r["pinned"])
                        eff_ctx = clean_ctx or str(r["context"])
                        eff_tags = json.dumps(normalize_tags(tags, clean_sum, k), ensure_ascii=False) if tags is not None else str(r["tags_json"])
                        nsal = compute_salience(created_at=str(r["created_at"]), last_accessed_at=now, hit_count=nh, volatility=vol, pinned=bool(eff_pin))
                        ntier = "hot" if (r["tier"] == "hot" or eff_pin or nsal >= COOLING_THRESHOLD) else "archive"
                        c.execute("UPDATE lessons SET context = ?, volatility = ?, pinned = ?, tags_json = ?, updated_at = ?, last_accessed_at = ?, hit_count = ?, tier = ? WHERE lesson_id = ?", (eff_ctx, vol, eff_pin, eff_tags, now, now, nh, ntier, r["lesson_id"]))
                        self.store.upsert_telemetry(str(r["lesson_id"]), "lesson", nh, now)
                        c.commit()
                        self.store.refresh_fts()
                        self._sweep_and_sync()
                        return {"ok": True, "action": "record_lesson", "write_outcome": "NOOP_REINFORCE", "lesson_id": r["lesson_id"], "kind": k, "hit_count": nh, "summary": f"Reinforced existing lesson `{r['lesson_id']}` (`hits={nh}`)."}
                    if not allow_overlap:
                        ov = topical_overlap_score(cand_sum, clean_sum)
                        eff_ov = max(ov, sim if cand_sig != new_sig and sim >= 0.65 else 0.0)
                        if eff_ov >= 0.50:
                            overlaps.append({"id": str(r["lesson_id"]), "kind": str(r["kind"]), "summary": cand_sum, "overlap_score": round(eff_ov, 3), "anchor_mismatch": cand_sig != new_sig})
                if overlaps:
                    overlaps.sort(key=lambda x: -float(x["overlap_score"]))
                    return format_overlap_refusal("record_lesson", overlaps[:3])

            self.store.archive_file_revision(self.memory_path, f"lesson_{k}")
            lid = short_id("les", f"{k}:{clean_sum}")
            if sup_target or c.execute("SELECT 1 FROM lessons WHERE lesson_id = ?", (lid,)).fetchone() is not None:
                lid = short_id("les", f"{k}:{clean_sum}:{now}")
            tags_json = json.dumps(normalize_tags(tags, clean_sum, k), ensure_ascii=False)
            outcome, sup_id = "INSERT", None
            if sup_target is not None:
                sup_id, outcome = str(sup_target["lesson_id"]), "SUPERSEDE_AND_ARCHIVE"
                self.store.archive_file_revision(self.archive_path, f"supersede_les_{sup_id}")
                c.execute("UPDATE lessons SET status = 'superseded', tier = 'archive', pinned = 0, valid_until = ?, superseded_by = ?, updated_at = ? WHERE lesson_id = ?", (now, lid, now, sup_id))
            c.execute(
                "INSERT INTO lessons(lesson_id, kind, summary, context, status, tier, volatility, pinned, tags_json, created_at, updated_at, last_accessed_at, hit_count, valid_from, valid_until, supersedes_id, superseded_by) VALUES (?, ?, ?, ?, 'active', 'hot', ?, ?, ?, ?, ?, ?, 1, ?, NULL, ?, NULL)",
                (lid, k, clean_sum, clean_ctx, vol, int(bool(pinned)), tags_json, now, now, now, now, sup_id),
            )
            self.store.upsert_telemetry(lid, "lesson", 1, now)
            c.commit()
            self.store.refresh_fts()
            self._sweep_and_sync()
            return {"ok": True, "action": "record_lesson", "write_outcome": outcome, "lesson_id": lid, "kind": k, "valid_from": now, "superseded_id": sup_id, "summary": f"Recorded [{k}] lesson `{lid}` ({outcome})."}

    def log_episode(
        self, *, summary: str, outcome: str = "handoff", next_step: str = "",
        volatility: str = "project", pinned: bool = False, tags: Sequence[str] | None = None, supersedes_id: str = "",
    ) -> dict[str, Any]:
        oc, vol = (outcome or "handoff").strip().lower(), (volatility or "project").strip().lower()
        clean_sum, clean_nxt = collapse_single_line(summary), collapse_single_line(next_step)
        violations = (
            ([f"`outcome` must be one of {list(VALID_EPISODE_OUTCOMES)} (got `{outcome}`)."] if oc not in VALID_EPISODE_OUTCOMES else [])
            + ([f"`volatility` must be one of {list(VALID_VOLATILITIES)} (got `{volatility}`)."] if vol not in VALID_VOLATILITIES else [])
            + validate_clean_text("summary", clean_sum, max_chars=600, suggest_wiki=True)
            + (validate_clean_text("next_step", clean_nxt, max_chars=300) if clean_nxt else [])
        )
        if violations:
            return {"ok": False, "action": "log_episode", "error": "; ".join(violations), "violations": violations}

        with self.store.operation_lock():
            self._sync_external_changes()
            c, now, new_sig = self.store.conn, utc_now_iso(), extract_anchor_signature(clean_sum)
            sup_target, sup_err = resolve_supersede_target(self.store, "log_episode", "episode", supersedes_id)
            if sup_err is not None:
                return sup_err
            if sup_target is None:
                for r in c.execute("SELECT * FROM episodes WHERE status = 'active'"):
                    if content_similarity(str(r["summary"]), clean_sum) >= 0.94 and extract_anchor_signature(str(r["summary"])) == new_sig:
                        nh = int(r["hit_count"]) + 1
                        c.execute("UPDATE episodes SET next_step = ?, updated_at = ?, last_accessed_at = ?, hit_count = ?, tier = 'hot' WHERE episode_id = ?", (clean_nxt or str(r["next_step"]), now, now, nh, r["episode_id"]))
                        self.store.upsert_telemetry(str(r["episode_id"]), "episode", nh, now)
                        c.commit()
                        self.store.refresh_fts()
                        self._sweep_and_sync()
                        return {"ok": True, "action": "log_episode", "write_outcome": "NOOP_REINFORCE", "episode_id": r["episode_id"], "hit_count": nh, "summary": f"Reinforced episode `{r['episode_id']}`."}

            self.store.archive_file_revision(self.memory_path, f"episode_{oc}")
            eid = short_id("epi", f"{oc}:{clean_sum}:{now}")
            active_soul = self._active_soul_dict()["soul_id"]
            tags_json = json.dumps(normalize_tags(tags, clean_sum, oc), ensure_ascii=False)
            write_out, sup_id = "INSERT", None
            if sup_target is not None:
                sup_id, write_out = str(sup_target["episode_id"]), "SUPERSEDE_AND_ARCHIVE"
                c.execute("UPDATE episodes SET status = 'superseded', tier = 'archive', pinned = 0, valid_until = ?, superseded_by = ?, updated_at = ? WHERE episode_id = ?", (now, eid, now, sup_id))
            c.execute(
                "INSERT INTO episodes(episode_id, outcome, summary, next_step, active_soul, status, tier, volatility, pinned, tags_json, created_at, updated_at, last_accessed_at, hit_count, valid_from, valid_until, supersedes_id, superseded_by) VALUES (?, ?, ?, ?, ?, 'active', 'hot', ?, ?, ?, ?, ?, ?, 1, ?, NULL, ?, NULL)",
                (eid, oc, clean_sum, clean_nxt, active_soul, vol, int(bool(pinned)), tags_json, now, now, now, now, sup_id),
            )
            self.store.upsert_telemetry(eid, "episode", 1, now)
            c.commit()
            self.store.refresh_fts()
            self._sweep_and_sync()
            return {"ok": True, "action": "log_episode", "write_outcome": write_out, "episode_id": eid, "outcome": oc, "valid_from": now, "superseded_id": sup_id, "summary": f"Logged [{oc}] episode `{eid}`."}

    def curate_lifecycle(self, *, lifecycle_action: str, entry_type: str = "", entry_id: str = "", volatility: str = "") -> dict[str, Any]:
        with self.store.operation_lock():
            self._sync_external_changes()
            et = (entry_type or "").strip().lower()
            resolved = resolve_entry_row(self.store, et, (entry_id or "").strip()) if et in TABLE_SPEC and entry_id.strip() else None
            return apply_lifecycle_action(
                self.store, self.root, self._active_soul_dict(),
                lifecycle_action=lifecycle_action, entry_type=et, entry_id=entry_id, volatility=volatility, resolved_row=resolved,
            )

    def forget_entry(self, *, entry_type: str, entry_id: str) -> dict[str, Any]:
        with self.store.operation_lock():
            self._sync_external_changes()
            return apply_forget_entry(self.store, self.root, self._active_soul_dict(), entry_type=entry_type, entry_id=entry_id)

    # Pure Read Operations
    def get_context(self, *, include_done_focus: bool = False, include_cold: bool = False, lesson_limit: int = 8, episode_limit: int = 5, as_of: str = "") -> dict[str, Any]:
        with self.store.operation_lock():
            self._sync_external_changes()
            return build_context_snapshot(
                self.store, str(self.root), self._active_soul_dict(),
                include_done_focus=include_done_focus, include_cold=include_cold,
                lesson_limit=lesson_limit, episode_limit=episode_limit, as_of=as_of,
            )

    def search_memory(
        self, *, query: str, limit: int = 10, entry_types: Sequence[str] | None = None, tags: Sequence[str] | None = None,
        include_cold: bool = True, include_superseded: bool = False, as_of: str = "", reinforce: bool = False,
    ) -> dict[str, Any]:
        with self.store.operation_lock():
            self._sync_external_changes()
            payload, warmed = execute_hybrid_search(
                self.store, query=query, limit=limit, entry_types=entry_types, tags=tags,
                include_cold=include_cold, include_superseded=include_superseded, as_of=as_of,
                reinforce=reinforce, read_only=self.read_only,
            )
            if warmed and not self.read_only:
                self._sweep_and_sync()
            return payload

    def checkin_snapshot(self, *, note: str = "", episode_limit: int = 3) -> dict[str, Any]:
        with self.store.operation_lock():
            self._sync_external_changes()
            return build_checkin_snapshot(self.store, self._active_soul_dict(), note=note, episode_limit=episode_limit)


def execute_memory_action(action: str, *, memory_dir: str | Path | None = None, state_dir: str | Path | None = None, read_only: bool = False, **kwargs: Any) -> dict[str, Any]:
    act = action.strip().lower().replace("-", "_")
    try:
        eng = MemoryEngine(memory_dir=memory_dir, state_dir=state_dir, read_only=read_only)
    except ValueError as exc:
        return {"ok": False, "action": act, "error": str(exc), "violations": [str(exc)]}
    try:
        if act == "get_soul":
            return eng.get_soul(soul_id=str(kwargs.get("soul_id") or ""))
        if act == "list_souls":
            return eng.list_souls()
        if act == "get_context":
            return eng.get_context(include_done_focus=safe_bool(kwargs.get("include_done_focus"), False), include_cold=safe_bool(kwargs.get("include_cold"), False), lesson_limit=safe_int(kwargs.get("lesson_limit"), 8), episode_limit=safe_int(kwargs.get("episode_limit"), 5), as_of=str(kwargs.get("as_of") or ""))
        if act in ("search", "search_memory"):
            return eng.search_memory(query=str(kwargs.get("query") or ""), limit=safe_int(kwargs.get("limit"), 10), entry_types=kwargs.get("entry_types"), tags=kwargs.get("tags"), include_cold=safe_bool(kwargs.get("include_cold"), True), include_superseded=safe_bool(kwargs.get("include_superseded"), False), as_of=str(kwargs.get("as_of") or ""), reinforce=safe_bool(kwargs.get("reinforce"), False))
        if act in ("checkin", "checkin_snapshot"):
            return eng.checkin_snapshot(note=str(kwargs.get("note") or ""), episode_limit=safe_int(kwargs.get("episode_limit"), 3))
        if read_only:
            return {"ok": False, "action": act, "error": f"Action `{act}` is disabled in `read_only` mode.", "violations": ["Read-only mode."]}
        if act == "upsert_soul":
            return eng.upsert_soul(soul_id=str(kwargs.get("soul_id") or ""), display_name=str(kwargs.get("display_name") or ""), tone=str(kwargs.get("tone") or "balanced"), ethos=str(kwargs.get("ethos") or ""), traits=kwargs.get("traits"), rules=kwargs.get("rules"), set_active=safe_bool(kwargs.get("set_active"), True))
        if act in ("switch_soul", "set_tone", "switch_or_tone"):
            return eng.switch_or_tone(soul_id=str(kwargs.get("soul_id") or ""), tone=str(kwargs.get("tone") or ""))
        if act == "delete_soul":
            return eng.delete_soul(soul_id=str(kwargs.get("soul_id") or ""))
        if act in ("remember", "remember_fact"):
            return eng.remember_fact(category=str(kwargs.get("category") or "preference"), key=str(kwargs.get("key") or ""), value=str(kwargs.get("value") or ""), volatility=str(kwargs.get("volatility") or "durable"), pinned=kwargs.get("pinned") if isinstance(kwargs.get("pinned"), bool) else None, tags=kwargs.get("tags"), supersedes_id=str(kwargs.get("supersedes_id") or ""), allow_overlap=safe_bool(kwargs.get("allow_overlap"), False))
        if act == "upsert_focus":
            return eng.upsert_focus(title=str(kwargs.get("title") or ""), status=str(kwargs.get("status") or "active"), next_step=str(kwargs.get("next_step") or ""), blocker=str(kwargs.get("blocker") or ""), focus_id=str(kwargs.get("focus_id") or ""), volatility=str(kwargs.get("volatility") or "project"), pinned=kwargs.get("pinned") if isinstance(kwargs.get("pinned"), bool) else None, tags=kwargs.get("tags"))
        if act == "record_lesson":
            return eng.record_lesson(kind=str(kwargs.get("kind") or "lesson"), summary=str(kwargs.get("summary") or ""), context=str(kwargs.get("context") or ""), volatility=str(kwargs.get("volatility") or "durable"), pinned=safe_bool(kwargs.get("pinned"), False), tags=kwargs.get("tags"), supersedes_id=str(kwargs.get("supersedes_id") or ""), allow_overlap=safe_bool(kwargs.get("allow_overlap"), False))
        if act == "log_episode":
            return eng.log_episode(summary=str(kwargs.get("summary") or ""), outcome=str(kwargs.get("outcome") or "handoff"), next_step=str(kwargs.get("next_step") or ""), volatility=str(kwargs.get("volatility") or "project"), pinned=safe_bool(kwargs.get("pinned"), False), tags=kwargs.get("tags"), supersedes_id=str(kwargs.get("supersedes_id") or ""))
        if act in ("curate", "curate_lifecycle"):
            return eng.curate_lifecycle(lifecycle_action=str(kwargs.get("lifecycle_action") or kwargs.get("action_kind") or ""), entry_type=str(kwargs.get("entry_type") or ""), entry_id=str(kwargs.get("entry_id") or ""), volatility=str(kwargs.get("volatility") or ""))
        if act == "forget_entry":
            return eng.forget_entry(entry_type=str(kwargs.get("entry_type") or ""), entry_id=str(kwargs.get("entry_id") or ""))
        if act == "reindex":
            return eng.rebuild_from_markdown()
        return {"ok": False, "action": act, "error": f"Unknown memory action `{action}`.", "violations": [f"Unknown action `{action}`."]}
    finally:
        eng.close()
