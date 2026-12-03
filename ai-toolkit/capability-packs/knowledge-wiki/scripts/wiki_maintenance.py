"""Wiki maintenance operations: diffs, ontology consolidation, freshness cadences, assets, and soft-delete."""

from __future__ import annotations

import base64
import binascii
import difflib
import re
import shutil
import struct
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from wiki_curation import (
    build_curation_plan_diff,
    build_diff_file,
    load_curation_session,
)
from wiki_engine import WikiEngine, is_user_actor, is_user_authored, walk_markdown_files
from wiki_frontmatter import (
    as_slug_list,
    compute_note_staleness,
    default_review_days,
    parse_frontmatter,
    render_frontmatter,
    sha16_bytes,
    slugify_wiki,
)
from wiki_search import list_notes
from wiki_templates import load_tag_authority

MAX_ASSET_BYTES = 20 * 1024 * 1024
_MIME_EXT_MAP = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif"}


def inspect_image_bytes(raw: bytes) -> tuple[str, int, int] | None:
    """Validate PNG, GIF, WEBP, or JPEG magic bytes and return `(mime_type, width, height)`."""
    if raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) >= 24:
        w, h = struct.unpack(">II", raw[16:24])
        return "image/png", int(w), int(h)
    if raw.startswith((b"GIF87a", b"GIF89a")) and len(raw) >= 10:
        w, h = struct.unpack("<HH", raw[6:10])
        return "image/gif", int(w), int(h)
    if raw.startswith(b"RIFF") and raw[8:12] == b"WEBP" and len(raw) >= 30:
        if raw[12:16] == b"VP8X":
            return "image/webp", 1 + int.from_bytes(raw[24:27], "little"), 1 + int.from_bytes(raw[27:30], "little")
        return "image/webp", 0, 0
    if raw.startswith(b"\xff\xd8\xff"):
        idx = 2
        while idx + 9 < len(raw):
            if raw[idx] != 0xFF:
                idx += 1
                continue
            marker = raw[idx + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", raw[idx + 5 : idx + 9])
                return "image/jpeg", int(w), int(h)
            if marker in (0xD8, 0xD9) or idx + 4 > len(raw):
                break
            seg_len = struct.unpack(">H", raw[idx + 2 : idx + 4])[0]
            if seg_len < 2:
                break
            idx += 2 + seg_len
        return "image/jpeg", 0, 0
    return None


def _resolve_note_without_read_telemetry(engine: WikiEngine, path_or_stem: str) -> tuple[str, str, dict[str, Any]] | None:
    q = (path_or_stem or "").strip().replace("\\", "/").lstrip("/")
    if not q:
        return None
    engine.ensure_synced_index()
    cand = engine.root / (q if q.lower().endswith(".md") else f"{q}.md")
    if not cand.is_file():
        rows = engine.store.fetch_rows(
            "SELECT rel_path FROM wiki_notes_index WHERE stem = ? OR LOWER(rel_path) = ? ORDER BY folder ASC LIMIT 1",
            (Path(q).stem.lower(), (q if q.lower().endswith(".md") else f"{q}.md").lower()),
        )
        if rows:
            cand = engine.root / str(rows[0][0])
    if not cand.is_file() or not cand.resolve().is_relative_to(engine.root):
        return None
    raw = cand.read_text(encoding="utf-8", errors="replace")
    meta, _ = parse_frontmatter(raw)
    return str(cand.resolve().relative_to(engine.root)).replace("\\", "/"), raw, meta


def compute_wiki_diff(
    engine: WikiEngine, path: str = "", compare_to: str = "", curation_id: str = "", proposed_content: str = "",
) -> dict[str, Any]:
    """Compute unified and side-by-side Markdown diffs for lineage, drafts, or validated curation sessions."""
    engine.ensure_warehouse()
    if (curation_id or "").strip():
        sess = load_curation_session(engine, curation_id)
        if sess is None or not sess.get("validated_plan"):
            err = f"Validated curation plan for `{curation_id}` not found."
            return {"ok": False, "error": err, "violations": [err]}
        plan = sess["validated_plan"]
        diff_info = build_curation_plan_diff(engine, plan.get("inbox_paths") or [], plan.get("outputs") or [])
        return {
            "ok": True, "curation_id": sess["curation_id"], "strategy": plan.get("strategy"), **diff_info,
            "summary": f"Curation preview `{sess['curation_id']}` (`{plan.get('strategy')}`): +{diff_info['total_additions']} / -{diff_info['total_deletions']} lines across {len(diff_info['files'])} file(s).",
        }

    resolved = _resolve_note_without_read_telemetry(engine, path)
    if resolved is None:
        err = f"Wiki note `{path}` not found."
        return {"ok": False, "error": err, "violations": [err]}
    cur_rel, cur_raw, cur_meta = resolved

    if proposed_content:
        df = build_diff_file(cur_rel, f"{cur_rel} (on disk)", f"{cur_rel} (unsaved draft)", cur_raw, proposed_content)
        return {
            "ok": True, "mode": "draft_preview", "path": cur_rel, "files": [df],
            "total_additions": df["additions"], "total_deletions": df["deletions"], "unified_diff": df["unified_diff"],
            "summary": f"Draft diff for `{cur_rel}`: +{df['additions']} / -{df['deletions']} lines.",
        }

    other_rel = (compare_to or "").strip().replace("\\", "/").lstrip("/")
    direction = "prior_to_current"
    if not other_rel:
        sups = cur_meta.get("supersedes") if isinstance(cur_meta.get("supersedes"), list) else []
        if sups:
            other_rel = str(sups[-1])
        elif cur_meta.get("superseded_by"):
            other_rel = str(cur_meta["superseded_by"]).split(",")[0].strip()
            direction = "archive_to_successor"
        else:
            stem_tag = f"_{cur_rel.replace('/', '__').removesuffix('.md')}.md"
            arch_hits = sorted(p for p in walk_markdown_files(engine.root / "04_archive") if p.name.endswith(stem_tag))
            if arch_hits:
                other_rel = str(arch_hits[-1].relative_to(engine.root)).replace("\\", "/")
    if not other_rel:
        err = f"Note `{cur_rel}` has no archived prior revision or `supersedes` lineage yet."
        return {"ok": False, "error": err, "violations": [err]}
    other_resolved = _resolve_note_without_read_telemetry(engine, other_rel)
    if other_resolved is None:
        err = f"Comparison revision `{other_rel}` not found."
        return {"ok": False, "error": err, "violations": [err]}
    other_path, other_raw, _ = other_resolved
    old_lbl, new_lbl = (cur_rel, other_path) if direction == "archive_to_successor" else (other_path, cur_rel)
    old_txt, new_txt = (cur_raw, other_raw) if direction == "archive_to_successor" else (other_raw, cur_raw)
    df = build_diff_file(new_lbl, old_lbl, new_lbl, old_txt, new_txt)
    return {
        "ok": True, "mode": "lineage_diff", "path": cur_rel, "compare_to": other_path, "files": [df],
        "total_additions": df["additions"], "total_deletions": df["deletions"], "unified_diff": df["unified_diff"],
        "summary": f"Lineage diff `{old_lbl}` -> `{new_lbl}`: +{df['additions']} / -{df['deletions']} lines.",
    }


def _parse_alias_rules(raw_aliases: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    if isinstance(raw_aliases, dict):
        for k, v in raw_aliases.items():
            ks, vs = slugify_wiki(str(k), ""), slugify_wiki(str(v), "")
            if ks and vs and ks != vs:
                out[ks] = vs
    elif isinstance(raw_aliases, str) and raw_aliases.strip():
        for chunk in re.split(r"[,\n;]+", raw_aliases):
            sep = "->" if "->" in chunk else ("=" if "=" in chunk else "")
            if sep:
                lhs, _, rhs = chunk.partition(sep)
                ks, vs = slugify_wiki(lhs, ""), slugify_wiki(rhs, "")
                if ks and vs and ks != vs:
                    out[ks] = vs
    return out


def consolidate_ontology(
    engine: WikiEngine, aliases: Any = None, dry_run: bool = False, actor: str = "user", confirm_user_edit: bool = False,
) -> dict[str, Any]:
    """Canonicalize ontology synonyms across active notes with Never-Delete `04_archive/` snapshots."""
    engine.ensure_synced_index()
    allow_user_notes = is_user_actor(actor) or confirm_user_edit
    custom_map = _parse_alias_rules(aliases)
    auth = load_tag_authority(engine.root)
    merged_aliases = {**auth["aliases"], **custom_map}
    added_rules = {k: v for k, v in custom_map.items() if auth["aliases"].get(k) != v}
    if added_rules and not dry_run:
        raw_auth = str(auth["raw"]).rstrip() + "\n"
        rule_lines = "\n".join(f"- `{k}` -> `{v}`" for k, v in sorted(added_rules.items()))
        raw_auth += (f"\n## Ontology Synonym Aliases (alias -> canonical)\n{rule_lines}\n" if "## Ontology Synonym Aliases" not in raw_auth else f"{rule_lines}\n")
        (engine.root / "03_resources" / "tag-authority.md").write_text(raw_auth, encoding="utf-8", newline="\n")

    canon_set = set(auth["ontology"]) | set(merged_aliases.values())
    updated_notes: list[dict[str, Any]] = []
    skipped_user_notes: list[str] = []
    seen_unknown: set[str] = set()
    now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    for row in list_notes(engine, limit=500):
        rel = str(row["rel_path"])
        full = engine.root / rel
        if not full.is_file() or row["folder"] not in ("01_inbox", "02_knowledge"):
            continue
        meta, body = parse_frontmatter(full.read_text(encoding="utf-8", errors="replace"))
        old_ont = as_slug_list(meta.get("ontology"))
        new_ont: list[str] = []
        for s in old_ont:
            mapped = merged_aliases.get(s, s[:-1] if s.endswith("s") and s[:-1] in canon_set else s)
            if mapped and mapped not in new_ont:
                new_ont.append(mapped)
            if mapped not in canon_set:
                seen_unknown.add(mapped)
        if new_ont != old_ont:
            if not allow_user_notes and is_user_authored(meta):
                skipped_user_notes.append(rel)
                continue
            arch_p = ""
            if not dry_run:
                arch_p = engine.archive_prior_version(full, "ontology_consolidate", superseded_by=rel, subdir="revisions") or ""
                meta["ontology"], meta["updated_at"] = new_ont, now_iso
                full.write_text(render_frontmatter(meta, body), encoding="utf-8", newline="\n")
            updated_notes.append({"path": rel, "before": old_ont, "after": new_ont, "archived_prior": arch_p})

    if updated_notes and not dry_run:
        engine.rebuild_index()

    suggestions: list[dict[str, Any]] = []
    for unk in sorted(seen_unknown):
        best_c, best_score, unk_toks = "", 0.0, set(unk.split("-"))
        for can in canon_set:
            ratio = difflib.SequenceMatcher(None, unk, can).ratio()
            tok_overlap = len(unk_toks & set(can.split("-"))) / max(1, len(unk_toks | set(can.split("-"))))
            score = round(max(ratio, 0.55 * ratio + 0.45 * tok_overlap), 2)
            if score > best_score:
                best_c, best_score = can, score
        if best_c and best_score >= 0.68:
            suggestions.append({"alias": unk, "suggested_canonical": best_c, "similarity": best_score})

    mode_lbl = "DRY-RUN" if dry_run else "APPLIED"
    return {
        "ok": True, "dry_run": dry_run, "added_aliases": added_rules, "updated_notes": updated_notes,
        "skipped_user_notes": skipped_user_notes, "near_duplicate_suggestions": suggestions,
        "summary": f"Ontology Consolidation ({mode_lbl}): {len(updated_notes)} note(s) canonicalized, {len(added_rules)} alias rule(s) added, {len(suggestions)} near-duplicate suggestion(s).",
    }


def verify_note_freshness(
    engine: WikiEngine, path: str, review_after_days: int = 0, actor: str = "user", verified_at_override: str = "",
    audit_summary: str = "", flagged_claims: list[str] | None = None, confirm_user_edit: bool = False,
) -> dict[str, Any]:
    """Stamp `last_verified_at` and optional `last_audit_summary` while respecting Dual-Author ownership."""
    resolved = _resolve_note_without_read_telemetry(engine, path)
    if resolved is None:
        err = f"Wiki note `{path}` not found."
        return {"ok": False, "error": err, "violations": [err]}
    rel, raw, meta = resolved
    _, body = parse_frontmatter(raw)
    if not is_user_actor(actor) and is_user_authored(meta) and not confirm_user_edit:
        err = f"WIKI AUTHOR GUARD REJECTED: `{rel}` is user-authored. Ask the user before stamping verification and pass `--confirm-user-edit`."
        return {"ok": False, "requires_user_confirmation": True, "user_authored_paths": [rel], "error": err, "violations": [err]}
    eff_days = int(review_after_days) if int(review_after_days or 0) > 0 else int(meta.get("review_after_days") or default_review_days(str(meta.get("template") or "")))
    stamp = (verified_at_override or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")).strip()
    clean_audit = (audit_summary or "").strip()[:260]
    claims = [str(c).strip() for c in (flagged_claims or []) if str(c).strip()][:5]
    meta["last_verified_at"], meta["review_after_days"] = stamp, eff_days
    if clean_audit:
        meta["last_audit_summary"] = clean_audit
    full = engine.root / rel
    full.write_text(render_frontmatter(meta, body), encoding="utf-8", newline="\n")
    engine.index_single_file(full)
    age_d, _, is_stale = compute_note_staleness(rel.split("/")[0], str(meta.get("template") or ""), stamp, stamp, eff_days)
    return {
        "ok": True, "path": rel, "last_verified_at": stamp, "review_after_days": eff_days, "days_since_verified": age_d,
        "stale": is_stale, "audit_summary": clean_audit, "flagged_claims": claims, "content_hash": sha16_bytes(full.read_bytes()),
        "summary": f"Marked `{rel}` verified at `{stamp}` (next review in {eff_days} days).",
    }


def list_stale_notes(engine: WikiEngine, as_of_iso: str = "", include_due_soon_days: int = 14) -> dict[str, Any]:
    """List curated `02_knowledge/` notes past their template verification cadence."""
    ref_dt = datetime.now(UTC)
    if (as_of_iso or "").strip():
        try:
            ref_dt = datetime.fromisoformat(as_of_iso.strip().replace("Z", "+00:00"))
            if ref_dt.tzinfo is None:
                ref_dt = ref_dt.replace(tzinfo=UTC)
        except ValueError as exc:
            err = f"Invalid ISO-8601 timestamp `{as_of_iso}`: {exc}"
            return {"ok": False, "error": err, "violations": [err]}
    curated = list_notes(engine, folder="02_knowledge", limit=400)
    stale_items: list[dict[str, Any]] = []
    due_soon: list[dict[str, Any]] = []
    for n in curated:
        age_d, rev_d, is_stale = compute_note_staleness("02_knowledge", str(n.get("template") or ""), str(n.get("last_verified_at") or ""), str(n.get("updated_at") or ""), n.get("review_after_days"), now_dt=ref_dt)
        entry = {**n, "days_since_verified": age_d, "review_after_days": rev_d, "overdue_days": age_d - rev_d, "stale": is_stale}
        if is_stale:
            stale_items.append(entry)
        elif rev_d - age_d <= max(0, int(include_due_soon_days)):
            due_soon.append(entry)
    stale_items.sort(key=lambda x: x["overdue_days"], reverse=True)
    lines = [f"=== Wiki Freshness & Staleness Audit ({len(stale_items)} stale / {len(curated)} curated) ==="]
    lines.extend([f"  * [STALE +{s['overdue_days']}d] `{s['rel_path']}` (tpl={s['template']}, verified={s.get('last_verified_at') or 'n/a'}, cadence={s['review_after_days']}d)" for s in stale_items] or ["  (All curated `02_knowledge/` notes are within their verification cadence.)"])
    return {"ok": True, "stale_notes": stale_items, "due_soon": due_soon, "total_curated": len(curated), "summary": "\n".join(lines)}


def ingest_wiki_asset(engine: WikiEngine, filename: str, data_base64: str, alt_text: str = "") -> dict[str, Any]:
    """Validate and save a PNG/JPEG/WEBP/GIF diagram inside `03_resources/assets/`."""
    b64_clean = (data_base64 or "").strip()
    if "," in b64_clean[:256] and b64_clean.lower().startswith("data:"):
        b64_clean = b64_clean.split(",", 1)[1]
    try:
        raw = base64.b64decode(b64_clean, validate=False)
    except (binascii.Error, ValueError, TypeError) as exc:
        err = f"Invalid base64 image payload: {exc}"
        return {"ok": False, "error": err, "violations": [err]}
    if not raw or len(raw) > MAX_ASSET_BYTES:
        err = "Wiki image payload must be non-empty and <= 20 MB."
        return {"ok": False, "error": err, "violations": [err]}
    img_info = inspect_image_bytes(raw)
    if img_info is None:
        err = "Unsupported image bytes — only valid PNG, JPEG, WEBP, or GIF images are allowed."
        return {"ok": False, "error": err, "violations": [err]}
    mime_type, width, height = img_info
    ext = _MIME_EXT_MAP.get(mime_type, ".png")
    stem = slugify_wiki(Path((filename or "diagram").strip()).stem, fallback="diagram")[:40]
    asset_name = f"{datetime.now(UTC).strftime('%Y%m%d_%H%M%S_%f')}_{stem}{ext}"
    assets_dir = engine.ensure_warehouse() / "03_resources" / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    (assets_dir / asset_name).write_bytes(raw)
    rel_asset = f"03_resources/assets/{asset_name}"
    clean_alt = re.sub(r"[\[\]\r\n]+", " ", (alt_text or stem.replace("-", " ").title())).strip() or "Diagram"
    return {
        "ok": True, "asset_name": asset_name, "asset_rel_path": rel_asset, "mime_type": mime_type,
        "width": width, "height": height, "size_bytes": len(raw), "markdown": f"![{clean_alt}]({rel_asset})",
        "summary": f"Saved Wiki image `{rel_asset}` ({width}x{height} {mime_type}).",
    }


def trash_note(engine: WikiEngine, rel_path: str, actor: str = "companion", confirm_user_edit: bool = False) -> dict[str, Any]:
    """Soft-delete a note into `wiki/trash/` as pure Markdown (zero `.json` files in `wiki/`)."""
    full, err = engine.validate_rel_note_path(rel_path, allow_archive=True)
    if err or full is None or not full.is_file():
        msg = err or f"Note `{rel_path}` not found."
        return {"ok": False, "error": msg, "violations": [msg]}
    rel = str(full.relative_to(engine.root)).replace("\\", "/")
    meta, body = parse_frontmatter(full.read_text(encoding="utf-8", errors="replace"))
    if not is_user_actor(actor) and is_user_authored(meta) and not confirm_user_edit:
        msg = f"WIKI AUTHOR GUARD REJECTED: `{rel}` has `author: user`. Pass `--confirm-user-edit` after user approval before trashing."
        return {"ok": False, "requires_user_confirmation": True, "user_authored_paths": [rel], "error": msg, "violations": [msg]}
    trash_dir = engine.ensure_warehouse() / "trash"
    now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    trash_id = f"{datetime.now(UTC).strftime('%Y%m%d_%H%M%S_%f')}_{rel.replace('/', '__')}"
    meta = {
        **meta, "prior_status": str(meta.get("status") or ("inbox" if rel.startswith("01_inbox/") else "active")),
        "status": "trashed", "original_path": rel, "trashed_at": now_iso, "trashed_by": actor,
    }
    (trash_dir / trash_id).write_text(render_frontmatter(meta, body), encoding="utf-8", newline="\n")
    full.unlink()
    engine.rebuild_index()
    return {"ok": True, "trash_id": trash_id, "original_path": rel, "summary": f"Moved `{rel}` to undoable `trash/{trash_id}`."}


def list_trash(engine: WikiEngine) -> dict[str, Any]:
    trash_dir = engine.ensure_warehouse() / "trash"
    items: list[dict[str, Any]] = []
    for p in sorted(trash_dir.glob("*.md"), key=lambda f: f.name, reverse=True):
        meta, _ = parse_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
        orig = str(meta.get("original_path") or "") or (p.name.split("_", 3)[3].replace("__", "/") if len(p.name.split("_", 3)) == 4 else p.name)
        items.append({"trash_id": p.name, "original_path": orig, "trashed_at": str(meta.get("trashed_at") or ""), "by": str(meta.get("trashed_by") or ""), "title": str(meta.get("title") or p.stem)})
    return {"ok": True, "trash": items, "summary": f"Trash holds {len(items)} restorable note(s)."}


def restore_note(engine: WikiEngine, trash_id_or_path: str) -> dict[str, Any]:
    trash_dir = engine.ensure_warehouse() / "trash"
    key = (trash_id_or_path or "").strip().replace("\\", "/").lstrip("/")
    if not key:
        err = "Provide `trash_id` or `original_path` to restore."
        return {"ok": False, "error": err, "violations": [err]}
    chosen_file: Path | None = None
    orig_rel = ""
    for p in sorted(trash_dir.glob("*.md"), key=lambda f: f.name, reverse=True):
        meta, _ = parse_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
        cand_orig = str(meta.get("original_path") or "")
        if p.name == key or cand_orig == key or key in p.name:
            chosen_file = p
            orig_rel = cand_orig or (p.name.split("_", 3)[3].replace("__", "/") if len(p.name.split("_", 3)) == 4 else p.name)
            break
    if chosen_file is None or not chosen_file.is_file():
        err = f"Trashed note `{trash_id_or_path}` not found in `trash/`."
        return {"ok": False, "error": err, "violations": [err]}
    dst, path_err = engine.validate_rel_note_path(orig_rel, allow_archive=True)
    if path_err or dst is None:
        err = path_err or f"Invalid restore path `{orig_rel}`."
        return {"ok": False, "error": err, "violations": [err]}
    meta, body = parse_frontmatter(chosen_file.read_text(encoding="utf-8", errors="replace"))
    prior_status = str(meta.pop("prior_status", "") or ("inbox" if orig_rel.startswith("01_inbox/") else "active"))
    for k_drop in ("original_path", "trashed_at", "trashed_by"):
        meta.pop(k_drop, None)
    meta["status"] = prior_status
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_file():
        shutil.copy2(dst, trash_dir / f"pre_restore_{chosen_file.name}")
    dst.write_text(render_frontmatter(meta, body), encoding="utf-8", newline="\n")
    chosen_file.unlink()
    engine.index_single_file(dst)
    return {"ok": True, "path": orig_rel, "summary": f"Restored `{orig_rel}` from `trash/`."}
