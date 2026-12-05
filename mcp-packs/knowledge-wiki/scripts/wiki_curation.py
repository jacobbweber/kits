"""Deliberate multi-step Wiki curation, overlap synthesis, diff preview, and reversible lineage."""

from __future__ import annotations

import difflib
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from wiki_engine import WikiEngine, is_user_actor, is_user_authored
from wiki_frontmatter import (
    as_slug_list,
    compute_body_metrics,
    extract_wikilinks,
    parse_frontmatter,
    redact_secrets,
    render_frontmatter,
    scrub_conversational_chatter,
    sha16_bytes,
    slugify_wiki,
)
from wiki_search import find_ontology_bridges, list_notes
from wiki_store import semantic_similarity
from wiki_templates import (
    canonicalize_ontology,
    hydrate_note_meta,
    list_templates,
    load_tag_authority,
    recommend_templates,
    register_authority_terms,
    validate_curated_note,
)

CURATION_STRATEGIES: tuple[str, ...] = ("CREATE_NEW", "MERGE_AND_REFINE", "SPLIT_MULTI", "KEEP_SEPARATE")
_LAZY_DUMP_HEADING_RE = re.compile(
    r"^#{1,4}\s*(?:appended\s+update|new\s+notes?\s+dump|inbox\s+dump|raw\s+append|merged\s+appendix)\b",
    re.IGNORECASE | re.MULTILINE,
)


def build_diff_file(title: str, old_label: str, new_label: str, old_text: str, new_text: str) -> dict[str, Any]:
    old_lines = (old_text or "").replace("\r\n", "\n").splitlines()
    new_lines = (new_text or "").replace("\r\n", "\n").splitlines()
    uni = "\n".join(difflib.unified_diff(old_lines, new_lines, fromfile=old_label, tofile=new_label, lineterm="", n=3))
    rows: list[dict[str, Any]] = []
    add_cnt = del_cnt = 0
    for group in difflib.SequenceMatcher(None, old_lines, new_lines).get_grouped_opcodes(3):
        if not group:
            continue
        i_start, i_end = group[0][1] + 1, max(group[-1][2] - group[0][1], 0)
        j_start, j_end = group[0][3] + 1, max(group[-1][4] - group[0][3], 0)
        rows.append({"kind": "hunk", "old_ln": None, "new_ln": None, "old_text": f"@@ -{i_start},{i_end} +{j_start},{j_end} @@", "new_text": ""})
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                for k in range(i2 - i1):
                    rows.append({"kind": "context", "old_ln": i1 + k + 1, "new_ln": j1 + k + 1, "old_text": old_lines[i1 + k], "new_text": new_lines[j1 + k]})
            elif tag == "delete":
                del_cnt += i2 - i1
                for k in range(i1, i2):
                    rows.append({"kind": "del", "old_ln": k + 1, "new_ln": None, "old_text": old_lines[k], "new_text": ""})
            elif tag == "insert":
                add_cnt += j2 - j1
                for k in range(j1, j2):
                    rows.append({"kind": "add", "old_ln": None, "new_ln": k + 1, "old_text": "", "new_text": new_lines[k]})
            elif tag == "replace":
                del_cnt += i2 - i1
                add_cnt += j2 - j1
                paired = min(i2 - i1, j2 - j1)
                for k in range(paired):
                    rows.append({"kind": "change", "old_ln": i1 + k + 1, "new_ln": j1 + k + 1, "old_text": old_lines[i1 + k], "new_text": new_lines[j1 + k]})
                for k in range(i1 + paired, i2):
                    rows.append({"kind": "del", "old_ln": k + 1, "new_ln": None, "old_text": old_lines[k], "new_text": ""})
                for k in range(j1 + paired, j2):
                    rows.append({"kind": "add", "old_ln": None, "new_ln": k + 1, "old_text": "", "new_text": new_lines[k]})
    return {"title": title, "old_label": old_label, "new_label": new_label, "additions": add_cnt, "deletions": del_cnt, "identical": add_cnt == 0 and del_cnt == 0, "unified_diff": uni, "rows": rows[:400]}


def _normalize_inbox_list(raw: Any) -> list[str]:
    items = raw if isinstance(raw, (list, tuple)) else [x.strip() for x in str(raw or "").split(",") if x.strip()]
    out: list[str] = []
    for p in items:
        clean = str(p).replace("\\", "/").strip("/")
        if clean.lower() in ("", "01_inbox", "all", "*"):
            continue
        if not clean.startswith("01_inbox/"):
            clean = f"01_inbox/{Path(clean).name}"
        if not clean.lower().endswith(".md"):
            clean += ".md"
        if clean not in out:
            out.append(clean)
    return out


def _score_candidate_overlap(
    inbox_title: str, inbox_stem: str, inbox_tags: list[str], inbox_ont: list[str], inbox_body: str, cand: dict[str, Any],
) -> float:
    c_title, c_stem = str(cand.get("title") or ""), str(cand.get("stem") or "")
    c_tags, c_ont = set(cand.get("tags") or []), set(cand.get("ontology") or [])
    c_text = f"{c_title} {cand.get('summary', '')} {' '.join(c_tags)} {cand.get('body_text', '')[:1800]}"
    sem = semantic_similarity(f"{inbox_title}\n{inbox_body[:1800]}", c_text)
    title_sim = semantic_similarity(inbox_title, c_title)
    tag_sim = (len(set(inbox_tags) & c_tags) / max(1, len(set(inbox_tags) | c_tags))) if (inbox_tags or c_tags) else 0.0
    ont_sim = (len(set(inbox_ont) & c_ont) / max(1, len(set(inbox_ont) | c_ont))) if (inbox_ont or c_ont) else 0.0
    exact_bonus = 0.35 if (inbox_stem == c_stem or slugify_wiki(inbox_title) == slugify_wiki(c_title)) else 0.0
    return round(min(1.0, 0.45 * sem + 0.25 * title_sim + 0.18 * tag_sim + 0.12 * ont_sim + exact_bonus), 3)


def inspect_graduation(engine: WikiEngine, inbox_paths: Any = "") -> dict[str, Any]:
    engine.ensure_synced_index()
    paths = _normalize_inbox_list(inbox_paths) or [str(n["rel_path"]) for n in list_notes(engine, folder="01_inbox", limit=50)]
    if not paths:
        err = "No staged notes exist in `01_inbox/` yet. Run `capture_inbox` first before `inspect_graduation`."
        return {"ok": False, "error": err, "violations": [err]}

    staged_notes: list[dict[str, Any]] = []
    combined_title: list[str] = []
    combined_body: list[str] = []
    combined_tags: list[str] = []
    combined_ont: list[str] = []
    for p in paths:
        rd = engine.read_note(p)
        if not rd.get("ok"):
            err = f"Inbox note `{p}` not found in `01_inbox/`."
            return {"ok": False, "error": err, "violations": [err]}
        staged_notes.append({"path": rd["path"], "title": rd["title"], "template": rd["template"], "tags": rd["tags"], "ontology": rd["ontology"], "word_count": compute_body_metrics(rd["body"])["word_count"]})
        combined_title.append(rd["title"])
        combined_body.append(rd["body"])
        combined_tags.extend(rd["tags"])
        combined_ont.extend(rd["ontology"])

    cols = ["rel_path", "stem", "domain", "topic", "title", "summary", "author", "template", "tags_json", "ontology_json", "body_text"]
    kb_rows = engine.store.fetch_dicts(cols, f"SELECT {', '.join(cols)} FROM wiki_notes_index WHERE folder = '02_knowledge' ORDER BY updated_at DESC LIMIT 300")
    candidates: list[dict[str, Any]] = []
    domain_stats: dict[str, dict[str, Any]] = {}
    q_title, q_body, primary_stem = " ".join(combined_title), "\n\n".join(combined_body), Path(paths[0]).stem.lower()

    for r in kb_rows:
        r["tags"] = json.loads(r.pop("tags_json") or "[]")
        r["ontology"] = json.loads(r.pop("ontology_json") or "[]")
        dom = str(r.get("domain") or "general")
        d_entry = domain_stats.setdefault(dom, {"note_count": 0, "has_hub": False, "sample_notes": []})
        d_entry["note_count"] += 1
        if r.get("template") == "concept-map-system-hub":
            d_entry["has_hub"] = True
        if len(d_entry["sample_notes"]) < 6:
            d_entry["sample_notes"].append(r["rel_path"])
        score = _score_candidate_overlap(q_title, primary_stem, combined_tags, combined_ont, q_body, r)
        if score >= 0.16:
            candidates.append({"path": r["rel_path"], "title": r["title"], "domain": dom, "author": r["author"], "template": r["template"], "overlap_score": score, "must_read": score >= 0.34, "tags": r["tags"], "ontology": r["ontology"], "summary": str(r["summary"])[:180]})

    candidates.sort(key=lambda c: c["overlap_score"], reverse=True)
    top_candidates = candidates[:8]
    required_reads = [c["path"] for c in top_candidates if c["must_read"]]
    ont_bridges = find_ontology_bridges(engine, paths, combined_ont, [*paths, *(c["path"] for c in top_candidates)], limit=6)
    rec_templates = recommend_templates(q_title, q_body, wiki_root=engine.root)
    all_tpls = [{"slug": t["slug"], "document_type": t["document_type"], "required_sections": t["required_sections"], "when_to_use": t["when_to_use"]} for t in list_templates(engine.root)]
    authority = load_tag_authority(engine.root)
    hub_nudges = [f"Domain `{d}` has {info['note_count']} notes without a `concept-map-system-hub` MOC." for d, info in domain_stats.items() if info["note_count"] >= 3 and not info["has_hub"]]

    now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    cid = f"cur_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}_{os.urandom(2).hex()}"
    with engine.store.write_tx() as cur:
        cur.execute(
            "INSERT INTO wiki_curation_sessions (curation_id, inbox_paths_json, candidate_paths_json, required_reads_json, read_paths_json, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 'open', ?, ?)",
            (cid, json.dumps(paths), json.dumps([c["path"] for c in top_candidates]), json.dumps(required_reads), json.dumps(paths), now_iso, now_iso),
        )
    lines = [
        f"=== Deliberate Curation Audit (`{cid}`) ===",
        "Staged Inbox : " + ", ".join(f"`{s['path']}` ({s['word_count']}w, tpl={s['template']})" for s in staged_notes),
        f"Must-Read Overlaps ({len(required_reads)}): " + (", ".join(f"`{c['path']}` (score={c['overlap_score']}, author={c['author']})" for c in top_candidates if c["must_read"]) or "none"),
    ]
    if hub_nudges:
        lines.append("Hub Opportunity: " + " ".join(hub_nudges))
    return {
        "ok": True, "curation_id": cid, "staged_notes": staged_notes, "overlap_candidates": top_candidates,
        "required_reads": required_reads, "ontology_bridges": ont_bridges, "recommended_templates": rec_templates,
        "available_templates": all_tpls, "domains": domain_stats, "hub_recommendations": hub_nudges,
        "approved_domains": authority["domains"], "approved_ontology": authority["ontology"],
        "strategies": list(CURATION_STRATEGIES), "summary": "\n".join(lines),
    }


def load_curation_session(engine: WikiEngine, curation_id: str) -> dict[str, Any] | None:
    cols = ["curation_id", "inbox_paths_json", "candidate_paths_json", "required_reads_json", "read_paths_json", "status", "validated_plan_json"]
    rows = engine.store.fetch_dicts(cols, f"SELECT {', '.join(cols)} FROM wiki_curation_sessions WHERE curation_id = ?", ((curation_id or "").strip(),))
    if not rows:
        return None
    r = rows[0]
    return {
        "curation_id": str(r["curation_id"]), "status": str(r["status"]),
        "inbox_paths": json.loads(r["inbox_paths_json"] or "[]"), "candidate_paths": json.loads(r["candidate_paths_json"] or "[]"),
        "required_reads": json.loads(r["required_reads_json"] or "[]"), "read_paths": json.loads(r["read_paths_json"] or "[]"),
        "validated_plan": json.loads(r["validated_plan_json"]) if r["validated_plan_json"] else None,
    }


def _parse_outputs_arg(outputs_raw: Any, fallback: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
    if isinstance(outputs_raw, str) and outputs_raw.strip():
        try:
            parsed = json.loads(outputs_raw)
            outputs_raw = parsed if isinstance(parsed, list) else [parsed]
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            return [], f"Invalid JSON in `outputs_json`: {exc}"
    if isinstance(outputs_raw, list) and outputs_raw:
        return [dict(x) for x in outputs_raw if isinstance(x, dict)], None
    fb_content = fallback.get("content") or fallback.get("body") or fallback.get("markdown") or fallback.get("text")
    fb_path_raw = str(fallback.get("target_path") or "").strip()
    if not fb_path_raw and str(fallback.get("path") or "").strip().replace("\\", "/").lstrip("/").startswith("02_knowledge/"):
        fb_path_raw = str(fallback.get("path") or "").strip()
    if fb_path_raw or fb_content:
        dom = slugify_wiki(str(fallback.get("domain") or "general"), "general")
        top = slugify_wiki(str(fallback.get("topic") or ""), "") if fallback.get("topic") else ""
        slug = slugify_wiki(str(fallback.get("new_slug") or fallback.get("title") or "curated-note"))
        default_p = f"02_knowledge/{dom}/{top}/{slug}.md" if top else f"02_knowledge/{dom}/{slug}.md"
        return [{"path": fb_path_raw or default_p, "title": str(fallback.get("title") or ""), "summary": str(fallback.get("summary") or ""), "template": str(fallback.get("template") or ""), "domain": dom, "topic": top, "tags": fallback.get("tags"), "ontology": fallback.get("ontology"), "content": str(fb_content or "")}], None
    return [], "Provide `outputs_json` (array of curated output note specs) or target note fields (`target_path`, `template`, `summary`, `content`)."


def _validate_single_output(
    engine: WikiEngine, item: dict[str, Any], idx: int, read_set: set[str], allow_condense: bool, split_count: int, now_iso: str,
) -> tuple[dict[str, Any] | None, list[str]]:
    errs: list[str] = []
    raw_p = str(item.get("path") or "").strip().replace("\\", "/").lstrip("/")
    if not raw_p.startswith("02_knowledge/"):
        dom_f = slugify_wiki(str(item.get("domain") or "general"), "general")
        top_f = slugify_wiki(str(item.get("topic") or ""), "") if item.get("topic") else ""
        stem_f = slugify_wiki(Path(raw_p).stem if raw_p else str(item.get("title") or f"note-{idx + 1}"))
        raw_p = f"02_knowledge/{dom_f}/{top_f}/{stem_f}.md" if top_f else f"02_knowledge/{dom_f}/{stem_f}.md"
    full_p, p_err = engine.validate_rel_note_path(raw_p)
    if p_err or full_p is None:
        return None, [p_err or f"Invalid output path `{raw_p}`."]
    rel_p = str(full_p.relative_to(engine.root)).replace("\\", "/")
    parts = rel_p.split("/")
    dom, top = (parts[1] if len(parts) >= 3 else "general"), (parts[2] if len(parts) == 4 else "")
    if dom.lower() in ("", "inbox", "01-inbox", "01_inbox"):
        errs.append(f"`{rel_p}`: Curated domain folder cannot be `{dom}` — choose a descriptive domain.")

    in_meta, body = parse_frontmatter(scrub_conversational_chatter(redact_secrets(str(item.get("content") or item.get("body") or ""))))
    if _LAZY_DUMP_HEADING_RE.search(body):
        errs.append(f"`{rel_p}`: Lazy bottom-dump heading detected. Synthesize facts cleanly into governed template sections.")

    old_meta: dict[str, Any] = {}
    disk_hash = ""
    if full_p.is_file():
        if rel_p not in read_set:
            errs.append(f"MANDATORY FULL-READ GATE: Target merge note `{rel_p}` MUST be read via `read --path {rel_p}` before merging.")
        raw_bytes = full_p.read_bytes()
        disk_hash = sha16_bytes(raw_bytes)
        old_meta, old_body = parse_frontmatter(raw_bytes.decode("utf-8", errors="replace"))
        old_m, new_m = compute_body_metrics(old_body), compute_body_metrics(body)
        if not allow_condense and (new_m["word_count"] < int(old_m["word_count"] * 0.75) or new_m["code_blocks"] < old_m["code_blocks"]):
            errs.append(f"ANTI-LOSS GUARD on `{rel_p}`: Merged note shrinks existing content ({old_m['word_count']}w/{old_m['code_blocks']} code blocks -> {new_m['word_count']}w/{new_m['code_blocks']} code blocks). Preserve technical detail or pass `--allow-condense`.")

    title = str(item.get("title") or in_meta.get("title") or old_meta.get("title") or full_p.stem).strip()
    if body and not body.lstrip().startswith("#"):
        body = f"# {title}\n\n{body}"
    tpl = slugify_wiki(str(item.get("template") or in_meta.get("template") or old_meta.get("template") or ""), "")
    raw_tags = as_slug_list(item.get("tags") if item.get("tags") is not None else (in_meta.get("tags") or old_meta.get("tags")))
    tags = [t for t in raw_tags if t not in ("inbox", "01-inbox", "01_inbox")]
    ont = canonicalize_ontology(engine.root, item.get("ontology") if item.get("ontology") is not None else (in_meta.get("ontology") or old_meta.get("ontology")))
    rel_in = item.get("related") if item.get("related") is not None else (in_meta.get("related") or old_meta.get("related"))
    meta = hydrate_note_meta(
        {**old_meta, **in_meta, "related": rel_in, "confidence": item.get("confidence", in_meta.get("confidence", 0.95)), "sensitivity": str(item.get("sensitivity") or in_meta.get("sensitivity") or "internal")},
        title, body, str(old_meta.get("author") or in_meta.get("author") or "companion"),
        str(item.get("status") or in_meta.get("status") or "active"), tpl, dom, top, tags, ont, now_iso,
        summary=str(item.get("summary") or in_meta.get("summary") or ""), wiki_root=engine.root,
    )
    errs.extend(f"`{rel_p}`: {e}" for e in validate_curated_note(engine.root, meta, body, existing_domain_notes=engine.count_other_domain_notes(dom, rel_p), split_sibling_count=split_count, self_rel_path=rel_p))
    return {"path": rel_p, "meta": meta, "body": body, "existed": full_p.is_file(), "old_author": str(old_meta.get("author") or ""), "expected_disk_hash": disk_hash}, errs


def build_curation_plan_diff(engine: WikiEngine, inbox_paths: list[str], outputs: list[dict[str, Any]]) -> dict[str, Any]:
    in_raw = (engine.root / inbox_paths[0]).read_text(encoding="utf-8", errors="replace") if inbox_paths and (engine.root / inbox_paths[0]).is_file() else ""
    files: list[dict[str, Any]] = []
    for out in outputs:
        dst_rel = str(out["path"])
        dst_full = engine.root / dst_rel
        old_raw = dst_full.read_text(encoding="utf-8", errors="replace") if dst_full.is_file() else in_raw
        old_lbl = f"{dst_rel} (existing)" if dst_full.is_file() else f"{inbox_paths[0] if inbox_paths else '01_inbox'} (staged)"
        files.append(build_diff_file(dst_rel, old_lbl, f"{dst_rel} (curated)", old_raw, render_frontmatter(out["meta"], str(out["body"]))))
    tot_add, tot_del = sum(f["additions"] for f in files), sum(f["deletions"] for f in files)
    return {"mode": "curation_preview", "files": files, "total_additions": tot_add, "total_deletions": tot_del, "unified_diff": "\n\n".join(f["unified_diff"] for f in files if f["unified_diff"])}


def validate_curation_plan(
    engine: WikiEngine, curation_id: str, strategy: str, outputs: Any = None,
    rationale: str = "", allow_condense: bool = False, fallback_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    engine.ensure_synced_index()
    sess = load_curation_session(engine, curation_id)
    if sess is None:
        err = f"Curation session `{curation_id}` not found. Run `inspect_graduation` first."
        return {"ok": False, "error": err, "violations": [err]}
    if sess["status"] == "committed":
        err = f"Curation session `{curation_id}` has already been committed."
        return {"ok": False, "error": err, "violations": [err]}
    strat = (strategy or "CREATE_NEW").strip().upper()
    if strat not in CURATION_STRATEGIES:
        err = f"Invalid curation `strategy='{strategy}'` (must be one of {list(CURATION_STRATEGIES)})."
        return {"ok": False, "error": err, "violations": [err]}

    parsed_outputs, parse_err = _parse_outputs_arg(outputs, fallback_fields or {})
    if parse_err or not parsed_outputs:
        err = parse_err or "At least one curated output note is required."
        return {"ok": False, "error": err, "violations": [err]}
    if strat == "SPLIT_MULTI" and len(parsed_outputs) < 2:
        err = "Strategy `SPLIT_MULTI` requires at least 2 cross-linked output notes in `outputs_json`."
        return {"ok": False, "error": err, "violations": [err]}
    if strat == "KEEP_SEPARATE" and len((rationale or "").strip()) < 20:
        err = "Strategy `KEEP_SEPARATE` requires a >=20-char `rationale` explaining why the note stays separate from overlapping notes."
        return {"ok": False, "error": err, "violations": [err]}

    read_set = set(sess["read_paths"])
    unread_req = [p for p in sess["required_reads"] if p not in read_set]
    if unread_req:
        err = f"MANDATORY FULL-READ GATE: Read high-overlap candidate(s) {unread_req} via `read --path ...` before validating your curation plan."
        return {"ok": False, "unread_paths": unread_req, "error": err, "violations": [err]}

    now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    normalized_outputs: list[dict[str, Any]] = []
    all_errors: list[str] = []
    for idx, item in enumerate(parsed_outputs):
        norm_item, item_errs = _validate_single_output(engine, item, idx, read_set, allow_condense, len(parsed_outputs), now_iso)
        all_errors.extend(item_errs)
        if norm_item is not None:
            normalized_outputs.append(norm_item)

    seen_out_paths: set[str] = set()
    for o in normalized_outputs:
        if o["path"] in seen_out_paths:
            all_errors.append(f"Duplicate output path `{o['path']}` in curation plan; each output must have a unique path.")
        seen_out_paths.add(o["path"])
    if strat == "MERGE_AND_REFINE" and not any(o["existed"] for o in normalized_outputs):
        all_errors.append("Strategy `MERGE_AND_REFINE` requires at least one output `path` to target an existing `02_knowledge/...` note.")
    if strat == "SPLIT_MULTI" and len(normalized_outputs) >= 2:
        out_stems = {Path(o["path"]).stem.lower() for o in normalized_outputs}
        for o in normalized_outputs:
            links = {Path(ref).name.lower() for ref in extract_wikilinks(o["body"])}
            if not links.intersection(out_stems - {Path(o["path"]).stem.lower()}):
                all_errors.append(f"`{o['path']}`: `SPLIT_MULTI` notes must cross-link to at least one sibling split note via `[[wikilink]]`.")

    if all_errors:
        return {"ok": False, "curation_id": sess["curation_id"], "validation_errors": all_errors, "violations": all_errors, "error": "CURATION VALIDATION FAILED:\n- " + "\n- ".join(all_errors)}

    validated_plan = {"curation_id": sess["curation_id"], "strategy": strat, "rationale": rationale.strip(), "inbox_paths": sess["inbox_paths"], "outputs": normalized_outputs}
    with engine.store.write_tx() as cur:
        cur.execute("UPDATE wiki_curation_sessions SET status = 'validated', validated_plan_json = ?, updated_at = ? WHERE curation_id = ?", (json.dumps(validated_plan), now_iso, sess["curation_id"]))
    user_targets = [o["path"] for o in normalized_outputs if is_user_authored({"author": o.get("old_author")})]
    diff_preview = build_curation_plan_diff(engine, sess["inbox_paths"], normalized_outputs)
    return {
        "ok": True, "curation_id": sess["curation_id"], "strategy": strat, "output_paths": [o["path"] for o in normalized_outputs],
        "touches_user_notes": bool(user_targets), "user_authored_paths": user_targets, "requires_confirm_user_edit": bool(user_targets),
        "diff": diff_preview,
        "summary": f"Curation plan `{sess['curation_id']}` (`{strat}`) VALIDATED across {len(normalized_outputs)} note(s): {[o['path'] for o in normalized_outputs]} (+{diff_preview['total_additions']}/-{diff_preview['total_deletions']} lines).",
    }


def _repoint_vault_wikilinks(engine: WikiEngine, stem_map: dict[str, str], tx_id: str) -> list[str]:
    if not stem_map:
        return []
    repointed: list[str] = []
    for row in list_notes(engine, folder="02_knowledge", limit=400):
        full_p = engine.root / str(row["rel_path"])
        if not full_p.is_file():
            continue
        raw = full_p.read_text(encoding="utf-8", errors="replace")
        updated = raw
        for old_stem, new_stem in stem_map.items():
            if old_stem != new_stem:
                updated = re.sub(rf"\[\[{re.escape(old_stem)}(?=[\]|#])", f"[[{new_stem}", updated, flags=re.IGNORECASE)
        if updated != raw:
            engine.archive_prior_version(full_p, "link_repoint", superseded_by=str(row["rel_path"]), tx_id=tx_id, subdir="revisions")
            full_p.write_text(updated, encoding="utf-8", newline="\n")
            repointed.append(str(row["rel_path"]))
    return repointed


def commit_curation_plan(
    engine: WikiEngine, curation_id: str, actor: str = "companion", confirm_user_edit: bool = False,
) -> dict[str, Any]:
    engine.ensure_synced_index()
    sess = load_curation_session(engine, curation_id)
    if sess is None or not sess.get("validated_plan"):
        err = f"Curation session `{curation_id}` has no validated plan. Run `validate_curation` first."
        return {"ok": False, "error": err, "violations": [err]}
    if sess["status"] == "committed":
        err = f"Curation session `{curation_id}` was already committed."
        return {"ok": False, "error": err, "violations": [err]}

    plan = sess["validated_plan"]
    out_paths = [str(o["path"]) for o in plan["outputs"]]
    inbox_paths = [str(p) for p in plan["inbox_paths"]]
    missing_inbox = [p for p in inbox_paths if not (engine.root / p).is_file()]
    if missing_inbox:
        err = f"Staged inbox note(s) {missing_inbox} no longer exist on disk; re-run `inspect_graduation`."
        return {"ok": False, "error": err, "violations": [err]}
    user_targets: list[str] = []
    for o in plan["outputs"]:
        dst_rel = str(o["path"])
        dst_full = engine.root / dst_rel
        exp_hash = str(o.get("expected_disk_hash") or "")
        if dst_full.is_file():
            cur_bytes = dst_full.read_bytes()
            cur_hash = sha16_bytes(cur_bytes)
            if exp_hash and cur_hash != exp_hash:
                err = f"CONCURRENCY CONFLICT on `{dst_rel}`: file changed since `validate_curation` (`{exp_hash}` -> `{cur_hash}`). Re-read and re-validate."
                return {"ok": False, "conflict": True, "current_hash": cur_hash, "error": err, "violations": [err]}
            disk_meta = parse_frontmatter(cur_bytes.decode("utf-8", errors="replace"))[0]
        elif exp_hash:
            err = f"CONCURRENCY CONFLICT on `{dst_rel}`: target merge note was removed after `validate_curation`."
            return {"ok": False, "conflict": True, "error": err, "violations": [err]}
        else:
            disk_meta = {}
        if is_user_authored({"author": o.get("old_author")}) or is_user_authored(disk_meta):
            user_targets.append(dst_rel)

    if user_targets and not is_user_actor(actor) and not confirm_user_edit:
        err = f"WIKI AUTHOR GUARD REJECTED: Curation `{curation_id}` modifies user-authored note(s) {user_targets}. Show the diff preview to the user in chat and re-run `commit_curation` with `--confirm-user-edit` after approval."
        return {"ok": False, "curation_id": curation_id, "requires_user_confirmation": True, "user_authored_paths": user_targets, "error": err, "violations": [err]}

    now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    tx_id = f"ctx_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}_{os.urandom(2).hex()}"
    sup_by_label = ", ".join(out_paths)
    inbox_archives: list[dict[str, str]] = []
    kb_archives: list[dict[str, str]] = []
    stem_repoint: dict[str, str] = {}
    primary_new_stem = Path(out_paths[0]).stem

    for in_rel in inbox_paths:
        in_full = engine.root / in_rel
        if in_full.is_file():
            arch_p = engine.archive_prior_version(in_full, "inbox_curated", superseded_by=sup_by_label, tx_id=tx_id, subdir="inbox_origins")
            inbox_archives.append({"original_path": in_rel, "archive_path": arch_p or ""})
            stem_repoint[in_full.stem] = primary_new_stem
            in_full.unlink()

    for out in plan["outputs"]:
        dst_rel = str(out["path"])
        dst_full = engine.root / dst_rel
        prior_arch = ""
        if dst_full.is_file():
            prior_arch = engine.archive_prior_version(dst_full, "curation_merge", superseded_by=dst_rel, tx_id=tx_id, subdir="revisions") or ""
            kb_archives.append({"original_path": dst_rel, "archive_path": prior_arch})
        supersedes = [x["archive_path"] for x in inbox_archives if x["archive_path"]] + ([prior_arch] if prior_arch else [])
        meta = {**out["meta"], "supersedes": supersedes, "curation_tx_id": tx_id, "updated_at": now_iso}
        dst_full.parent.mkdir(parents=True, exist_ok=True)
        dst_full.write_text(render_frontmatter(meta, str(out["body"])), encoding="utf-8", newline="\n")
        register_authority_terms(engine.root, domain=str(meta.get("domain") or ""), tags=meta.get("tags") or [], ontology=meta.get("ontology") or [])

    repointed = _repoint_vault_wikilinks(engine, stem_repoint, tx_id)
    engine.rebuild_index()
    summary = f"Committed curation `{tx_id}` (`{plan['strategy']}`): {', '.join(inbox_paths)} -> {', '.join(out_paths)} (archived {len(inbox_archives)} inbox + {len(kb_archives)} prior revision(s))."
    with engine.store.write_tx() as cur:
        cur.execute("UPDATE wiki_curation_sessions SET status = 'committed', updated_at = ? WHERE curation_id = ?", (now_iso, curation_id))
        cur.execute(
            "INSERT INTO wiki_curation_history (tx_id, curation_id, strategy, actor, summary, inbox_archives_json, knowledge_archives_json, output_paths_json, repointed_links_json, reverted, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)",
            (tx_id, curation_id, plan["strategy"], actor, summary, json.dumps(inbox_archives), json.dumps(kb_archives), json.dumps(out_paths), json.dumps(repointed), now_iso),
        )
    return {"ok": True, "tx_id": tx_id, "curation_id": curation_id, "strategy": plan["strategy"], "output_paths": out_paths, "inbox_archives": inbox_archives, "knowledge_archives": kb_archives, "repointed_links": repointed, "summary": summary}


def list_curation_history(engine: WikiEngine, limit: int = 25) -> dict[str, Any]:
    engine.ensure_warehouse()
    cols = ["tx_id", "curation_id", "strategy", "actor", "summary", "inbox_archives_json", "knowledge_archives_json", "output_paths_json", "repointed_links_json", "reverted", "created_at"]
    rows = engine.store.fetch_dicts(cols, f"SELECT {', '.join(cols)} FROM wiki_curation_history ORDER BY created_at DESC LIMIT ?", (max(1, int(limit)),))
    for r in rows:
        r["inbox_archives"] = json.loads(r.pop("inbox_archives_json") or "[]")
        r["knowledge_archives"] = json.loads(r.pop("knowledge_archives_json") or "[]")
        r["output_paths"] = json.loads(r.pop("output_paths_json") or "[]")
        r["repointed_links"] = json.loads(r.pop("repointed_links_json") or "[]")
        r["reverted"] = bool(r["reverted"])
    lines = [f"=== Wiki Curation Lineage ({len(rows)}) ==="] + ([f"  * `{r['tx_id']}` [{'REVERTED' if r['reverted'] else r['strategy']}] {r['summary']}" for r in rows] or ["  (No curations recorded yet.)"])
    return {"ok": True, "history": rows, "summary": "\n".join(lines)}


def revert_curation(engine: WikiEngine, tx_id_or_path: str, actor: str = "user", confirm_user_edit: bool = False) -> dict[str, Any]:
    q = (tx_id_or_path or "").strip().replace("\\", "/").lstrip("/")
    hist = list_curation_history(engine, limit=100)["history"]
    target = next((h for h in hist if not h["reverted"] and (h["tx_id"] == q or q in h["output_paths"] or any(q in (a.get("archive_path"), a.get("original_path")) for a in (*h["inbox_archives"], *h["knowledge_archives"])))), None)
    if target is None:
        err = f"Active curation transaction matching `{tx_id_or_path}` not found."
        return {"ok": False, "error": err, "violations": [err]}

    tx_id = str(target["tx_id"])
    if not is_user_actor(actor) and not confirm_user_edit:
        user_paths = [out_rel for out_rel in target["output_paths"] if (engine.root / out_rel).is_file() and is_user_authored(parse_frontmatter((engine.root / out_rel).read_text(encoding="utf-8", errors="replace"))[0])]
        if user_paths:
            err = f"WIKI AUTHOR GUARD REJECTED: Reverting `{tx_id}` modifies user-authored note(s) {user_paths}. Pass `--confirm-user-edit` after user approval."
            return {"ok": False, "requires_user_confirmation": True, "user_authored_paths": user_paths, "error": err, "violations": [err]}

    prior_kb_map = {a["original_path"]: a["archive_path"] for a in target["knowledge_archives"] if a.get("archive_path")}
    for out_rel in target["output_paths"]:
        out_full = engine.root / out_rel
        if out_full.is_file():
            engine.archive_prior_version(out_full, "reverted_curation", tx_id=tx_id, subdir="reverted")
            if out_rel not in prior_kb_map:
                out_full.unlink()

    restored_kb: list[str] = []
    for orig_rel, arch_rel in prior_kb_map.items():
        arch_full = engine.root / arch_rel
        if arch_full.is_file():
            meta, body = parse_frontmatter(arch_full.read_text(encoding="utf-8", errors="replace"))
            for k_drop in ("archive_reason", "superseded_by", "original_path", "curation_tx_id"):
                meta.pop(k_drop, None)
            meta["status"] = "active"
            dst = engine.root / orig_rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(render_frontmatter(meta, body), encoding="utf-8", newline="\n")
            restored_kb.append(orig_rel)

    restored_inbox: list[str] = []
    for item in target["inbox_archives"]:
        orig_in, arch_in = str(item.get("original_path") or ""), str(item.get("archive_path") or "")
        arch_full = engine.root / arch_in
        if orig_in and arch_full.is_file():
            meta, body = parse_frontmatter(arch_full.read_text(encoding="utf-8", errors="replace"))
            for k_drop in ("archive_reason", "superseded_by", "original_path", "curation_tx_id"):
                meta.pop(k_drop, None)
            meta["status"] = "inbox"
            dst = engine.root / orig_in
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(render_frontmatter(meta, body), encoding="utf-8", newline="\n")
            restored_inbox.append(orig_in)

    repointed_set = {str(p) for p in (target.get("repointed_links") or []) if p}
    if repointed_set and (engine.root / "04_archive" / "revisions").is_dir():
        for rev_file in sorted((engine.root / "04_archive" / "revisions").glob("*_link_repoint_*.md")):
            r_meta, r_body = parse_frontmatter(rev_file.read_text(encoding="utf-8", errors="replace"))
            orig_p = str(r_meta.get("original_path") or "")
            if r_meta.get("curation_tx_id") == tx_id and orig_p in repointed_set and orig_p not in prior_kb_map:
                for k_drop in ("archive_reason", "superseded_by", "original_path", "curation_tx_id"):
                    r_meta.pop(k_drop, None)
                r_meta["status"] = "active"
                dst_r = engine.root / orig_p
                dst_r.parent.mkdir(parents=True, exist_ok=True)
                dst_r.write_text(render_frontmatter(r_meta, r_body), encoding="utf-8", newline="\n")

    with engine.store.write_tx() as cur:
        cur.execute("UPDATE wiki_curation_history SET reverted = 1 WHERE tx_id = ?", (tx_id,))
    engine.rebuild_index()
    return {"ok": True, "tx_id": tx_id, "restored_inbox": restored_inbox, "restored_knowledge": restored_kb, "summary": f"Reverted curation `{tx_id}`: re-staged {restored_inbox} into `01_inbox/` and restored {len(restored_kb)} prior `02_knowledge/` note(s)."}
