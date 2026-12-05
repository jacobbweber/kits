"""Note listing, FTS5 + RRF + 2-hop ontology search, mind-map graph, and 4-folder directory tree."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from wiki_engine import WikiEngine
from wiki_frontmatter import (
    WIKI_FOLDERS,
    as_slug_list,
    compute_note_staleness,
    parse_frontmatter,
)
from wiki_store import (
    SUMMARY_COLS,
    hybrid_rrf_rank,
    match_frontmatter_row,
    parse_frontmatter_query,
)
from wiki_templates import canonicalize_ontology

_ASSET_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def list_notes(engine: WikiEngine, folder: str = "", limit: int = 100) -> list[dict[str, Any]]:
    engine.ensure_synced_index()
    clean_f = (folder or "").strip().replace("\\", "/").strip("/")
    sel = ", ".join(SUMMARY_COLS)
    if clean_f and "/" in clean_f:
        rows = engine.store.fetch_dicts(
            SUMMARY_COLS,
            f"SELECT {sel} FROM wiki_notes_index WHERE rel_path LIKE ? ORDER BY updated_at DESC, rel_path ASC LIMIT ?",
            (f"{clean_f}/%", max(1, int(limit))),
        )
    elif clean_f:
        rows = engine.store.fetch_dicts(
            SUMMARY_COLS,
            f"SELECT {sel} FROM wiki_notes_index WHERE folder = ? ORDER BY updated_at DESC, rel_path ASC LIMIT ?",
            (clean_f, max(1, int(limit))),
        )
    else:
        rows = engine.store.fetch_dicts(
            SUMMARY_COLS,
            f"SELECT {sel} FROM wiki_notes_index WHERE folder != '04_archive' ORDER BY folder ASC, rel_path ASC LIMIT ?",
            (max(1, int(limit)),),
        )
    for r in rows:
        r["tags"] = json.loads(r.pop("tags_json") or "[]")
        r["ontology"] = json.loads(r.pop("ontology_json") or "[]")
        r["frontmatter"] = json.loads(r.pop("frontmatter_json", "") or "{}")
        age_d, rev_d, is_stale = compute_note_staleness(
            str(r.get("folder") or ""), str(r.get("template") or ""),
            str(r.get("last_verified_at") or ""), str(r.get("updated_at") or ""), r.get("review_after_days"),
        )
        r["review_after_days"], r["days_since_verified"], r["stale"] = rev_d, age_d, is_stale
    return rows


def find_ontology_bridges(
    engine: WikiEngine, seed_paths: list[str], seed_ontology: list[str], exclude_paths: list[str], limit: int = 6,
) -> list[dict[str, Any]]:
    ont_set = set(canonicalize_ontology(engine.root, seed_ontology))
    if not ont_set or limit <= 0:
        return []
    excl, via_label = set(exclude_paths), (seed_paths[0] if seed_paths else "query-ontology")
    rows = engine.store.fetch_dicts(
        SUMMARY_COLS,
        f"SELECT {', '.join(SUMMARY_COLS)} FROM wiki_notes_index WHERE folder != '04_archive' ORDER BY updated_at DESC LIMIT 250",
    )
    scored: list[tuple[int, dict[str, Any]]] = []
    for r in rows:
        if str(r["rel_path"]) in excl:
            continue
        r_ont = canonicalize_ontology(engine.root, json.loads(r.pop("ontology_json") or "[]"))
        if shared := sorted(ont_set.intersection(r_ont)):
            age_d, rev_d, is_stale = compute_note_staleness(
                str(r.get("folder") or ""), str(r.get("template") or ""),
                str(r.get("last_verified_at") or ""), str(r.get("updated_at") or ""), r.get("review_after_days"),
            )
            r.update({
                "tags": json.loads(r.pop("tags_json") or "[]"), "ontology": r_ont,
                "frontmatter": json.loads(r.pop("frontmatter_json", "") or "{}"),
                "review_after_days": rev_d, "days_since_verified": age_d, "stale": is_stale,
                "match_kind": "ontology_bridge", "shared_ontology": shared, "bridge_via": via_label,
            })
            scored.append((len(shared), r))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:limit]]


def search_notes(
    engine: WikiEngine, query: str, limit: int = 12, include_archive: bool = False, include_ontology_bridges: bool = True,
) -> list[dict[str, Any]]:
    engine.ensure_synced_index()
    clean_q = (query or "").strip()
    if not clean_q:
        return list_notes(engine, limit=limit)
    fm_filters, free_q = parse_frontmatter_query(clean_q)
    eff_arch = include_archive or any(
        (k == "folder" and "04_archive" in v.lower()) or (k == "status" and "archive" in v.lower())
        for k, v in fm_filters
    )
    cols = [*SUMMARY_COLS, "body_text"]
    arch_sql = "" if eff_arch else "WHERE folder != '04_archive' "
    raw_rows = engine.store.fetch_dicts(cols, f"SELECT {', '.join(cols)} FROM wiki_notes_index {arch_sql}ORDER BY updated_at DESC, rel_path ASC LIMIT 400")
    by_path: dict[str, dict[str, Any]] = {}
    matched_map: dict[str, list[str]] = {}
    for r in raw_rows:
        r["tags"] = json.loads(r.get("tags_json") or "[]")
        r["ontology"] = json.loads(r.get("ontology_json") or "[]")
        r["frontmatter"] = json.loads(r.get("frontmatter_json") or "{}")
        age_d, rev_d, is_stale = compute_note_staleness(
            str(r.get("folder") or ""), str(r.get("template") or ""),
            str(r.get("last_verified_at") or ""), str(r.get("updated_at") or ""), r.get("review_after_days"),
        )
        r["review_after_days"], r["days_since_verified"], r["stale"] = rev_d, age_d, is_stale
        if fm_filters:
            ok_fm, labels = match_frontmatter_row(r, fm_filters)
            if not ok_fm:
                continue
            matched_map[str(r["rel_path"])] = labels
        by_path[str(r["rel_path"])] = r
    if not by_path:
        return []
    if not free_q:
        ranked_paths = list(by_path.keys())[: max(1, int(limit))]
    else:
        tokens = [t for t in re.findall(r"[a-zA-Z0-9_-]+", free_q) if t.lower() not in ("and", "or", "not", "near")]
        lex_paths: list[str] = []
        if tokens:
            for joiner in (" AND ", " OR "):
                try:
                    hits = engine.store.fetch_rows(
                        "SELECT rel_path FROM wiki_fts WHERE wiki_fts MATCH ? ORDER BY rank LIMIT ?",
                        (joiner.join(f'"{t}"*' for t in tokens), max(int(limit) * 2, 30)),
                    )
                except sqlite3.OperationalError:
                    hits = []
                if hits:
                    lex_paths = [str(h[0]) for h in hits if str(h[0]) in by_path]
                    if lex_paths:
                        break
        ranked_paths = hybrid_rrf_rank(
            free_q,
            [
                (
                    p,
                    f"{r['title']} {r['summary']} {r['domain']} {r['topic']} {r['template']} {r['document_type']} "
                    f"{r['author']} {r['status']} {r['tags_json']} {r['ontology_json']} {r['frontmatter_json']} {r['body_text'][:1200]}",
                )
                for p, r in by_path.items()
            ],
            lexical_ids=lex_paths,
            limit=max(1, int(limit)),
        )
    out: list[dict[str, Any]] = []
    seed_ont: list[str] = []
    for p in ranked_paths:
        if p in by_path:
            raw_r = by_path[p]
            seed_ont.extend(raw_r.get("ontology") or [])
            item = {**raw_r, "match_kind": "frontmatter" if (fm_filters and not free_q) else "direct", "matched_fields": matched_map.get(p, [])}
            for k_drop in ("tags_json", "ontology_json", "frontmatter_json", "body_text"):
                item.pop(k_drop, None)
            out.append(item)
    if include_ontology_bridges and not fm_filters and seed_ont and len(out) < int(limit):
        out.extend(find_ontology_bridges(engine, [x["rel_path"] for x in out[:3]], seed_ont, [x["rel_path"] for x in out], limit=int(limit) - len(out)))
    return out


def export_mindmap_graph(engine: WikiEngine) -> dict[str, Any]:
    notes = list_notes(engine, limit=500)
    nodes = [
        {"id": n["rel_path"], "label": n["title"], "folder": n["folder"], "domain": n["domain"], "author": n["author"], "template": n.get("template", ""), "tags": n["tags"], "ontology": n.get("ontology", [])}
        for n in notes
    ]
    node_ids = {n["id"] for n in nodes}
    raw_edges = engine.store.fetch_rows("SELECT source_path, target_ref, resolved_path FROM wiki_links_index")
    edges = [{"source": str(s), "target": str(r), "ref": str(t)} for s, t, r in raw_edges if str(s) in node_ids and str(r) in node_ids]
    direct_pairs = {(e["source"], e["target"]) for e in edges} | {(e["target"], e["source"]) for e in edges}
    ontology_edges = [
        {"source": a["id"], "target": b["id"], "shared_ontology": shared}
        for idx, a in enumerate(nodes)
        if a.get("ontology")
        for b in nodes[idx + 1 :]
        if (a["id"], b["id"]) not in direct_pairs and (shared := sorted(set(a["ontology"]).intersection(b.get("ontology") or [])))
    ]
    connected = {e["source"] for e in edges} | {e["target"] for e in edges}
    domains = sorted({n["domain"] for n in nodes if n["domain"]})
    return {
        "ok": True, "nodes": nodes, "edges": edges, "ontology_edges": ontology_edges[:250], "domains": domains,
        "orphan_notes": sorted(node_ids - connected),
        "unresolved_links": [{"source": str(s), "missing_ref": str(t)} for s, t, r in raw_edges if str(s) in node_ids and not str(r)],
        "stats": {"note_count": len(nodes), "edge_count": len(edges), "ontology_edge_count": len(ontology_edges), "domain_count": len(domains)},
    }


def _collect_frontmatter_facets(active_rows: list[dict[str, Any]]) -> dict[str, Any]:
    buckets: dict[str, dict[str, int]] = {"domains": {}, "tags": {}, "ontology": {}, "templates": {}, "document_types": {}, "authors": {}, "statuses": {}}
    key_set: set[str] = set()
    scalar_map = (("domains", "domain"), ("templates", "template"), ("document_types", "document_type"), ("authors", "author"), ("statuses", "status"))
    for r in active_rows:
        for b_name, field in scalar_map:
            if val := str(r.get(field) or "").strip():
                buckets[b_name][val] = buckets[b_name].get(val, 0) + 1
        for tg in r.get("tags") or []:
            if s := str(tg).strip():
                buckets["tags"][s] = buckets["tags"].get(s, 0) + 1
        for ont in r.get("ontology") or []:
            if s := str(ont).strip():
                buckets["ontology"][s] = buckets["ontology"].get(s, 0) + 1
        raw_fm = r.get("frontmatter")
        fm: dict[str, Any] = raw_fm if isinstance(raw_fm, dict) else {}
        for k, v in fm.items():
            if v not in (None, "", []):
                key_set.add(str(k).strip().lower())
    return {
        **{k: [{"value": val, "count": cnt} for val, cnt in sorted(d.items(), key=lambda kv: (-kv[1], kv[0]))[:30]] for k, d in buckets.items()},
        "keys": sorted(key_set),
    }


def _walk_wiki_dir_node(base: Path, cur_dir: Path, by_rel: dict[str, dict[str, Any]], include_system: bool) -> dict[str, Any]:
    rel_dir = str(cur_dir.relative_to(base)).replace("\\", "/")
    root_folder = rel_dir.split("/", 1)[0]
    children: list[dict[str, Any]] = []
    total_files = 0
    entries = sorted(cur_dir.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())) if cur_dir.is_dir() else []
    for entry in entries:
        if entry.name.startswith(".") or entry.is_symlink():
            continue
        rel_entry = str(entry.relative_to(base)).replace("\\", "/")
        if entry.is_dir():
            if not include_system and rel_entry in ("03_resources/templates", "03_resources/assets"):
                continue
            sub_node = _walk_wiki_dir_node(base, entry, by_rel, include_system)
            total_files += int(sub_node["file_count"])
            children.append(sub_node)
            continue
        is_sys = rel_entry.startswith(("03_resources/templates/", "03_resources/assets/")) or rel_entry == "03_resources/tag-authority.md"
        if not include_system and is_sys:
            continue
        suffix = entry.suffix.lower()
        if suffix == ".md":
            idx = by_rel.get(rel_entry)
            if idx:
                node: dict[str, Any] = {
                    "kind": "file", "name": entry.name, "rel_path": rel_entry, "folder": root_folder,
                    "title": idx["title"], "domain": idx["domain"], "topic": idx.get("topic") or "",
                    "author": idx["author"], "template": idx.get("template") or "",
                    "document_type": idx.get("document_type") or "", "status": idx.get("status") or "",
                    "tags": idx["tags"], "ontology": idx["ontology"], "stale": bool(idx.get("stale")), "system_file": False,
                }
            else:
                meta, body = parse_frontmatter(entry.read_text(encoding="utf-8", errors="replace"))
                title = str(meta.get("title") or next((ln.lstrip("# ").strip() for ln in body.splitlines() if ln.strip()), entry.stem))[:120]
                node = {
                    "kind": "file", "name": entry.name, "rel_path": rel_entry, "folder": root_folder,
                    "title": title, "domain": str(meta.get("domain") or root_folder), "topic": "",
                    "author": str(meta.get("author") or "system"), "template": str(meta.get("template") or ""),
                    "document_type": str(meta.get("document_type") or ("template" if "/templates/" in rel_entry else "authority")),
                    "status": "system", "tags": as_slug_list(meta.get("tags")), "ontology": as_slug_list(meta.get("ontology")),
                    "stale": False, "system_file": True,
                }
            children.append(node)
            total_files += 1
        elif suffix in _ASSET_EXTS and rel_entry.startswith("03_resources/assets/"):
            children.append({
                "kind": "file", "name": entry.name, "rel_path": rel_entry, "folder": root_folder,
                "title": entry.name, "domain": "assets", "topic": "", "author": "user", "template": "",
                "document_type": "asset", "status": "asset", "tags": [], "ontology": [], "stale": False, "system_file": True, "is_asset": True,
            })
            total_files += 1
    return {"kind": "folder", "name": cur_dir.name, "rel_path": rel_dir, "folder": root_folder, "file_count": total_files, "children": children}


def build_wiki_directory_tree(engine: WikiEngine, include_archive: bool = True, include_system: bool = True) -> dict[str, Any]:
    base = engine.ensure_warehouse()
    active_notes = list_notes(engine, limit=500)
    arch_notes = list_notes(engine, folder="04_archive", limit=500) if include_archive else []
    by_rel = {str(r["rel_path"]): r for r in [*active_notes, *arch_notes]}
    roots = [f for f in WIKI_FOLDERS if include_archive or f != "04_archive"]
    tree = [_walk_wiki_dir_node(base, base / f, by_rel, include_system=include_system) for f in roots if (base / f).is_dir()]
    facets = _collect_frontmatter_facets(active_notes)
    total_files = sum(int(n["file_count"]) for n in tree)
    lines = [f"=== Knowledge Wiki Directory Tree ({total_files} file(s)) ==="] + [f"  * `{n['rel_path']}/` ({n['file_count']} file(s))" for n in tree]
    return {"ok": True, "tree": tree, "facets": facets, "total_files": total_files, "active_note_count": len(active_notes), "summary": "\n".join(lines)}
