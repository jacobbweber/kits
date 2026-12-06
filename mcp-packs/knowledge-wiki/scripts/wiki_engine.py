"""Core 4-folder Markdown Knowledge Warehouse engine (`WikiEngine`)."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from wiki_frontmatter import (
    WIKI_FOLDERS,
    as_slug_list,
    compute_body_metrics,
    compute_note_staleness,
    default_review_days,
    extract_wikilinks,
    parse_frontmatter,
    redact_secrets,
    render_frontmatter,
    resolve_wiki_and_state_dirs,
    scrub_conversational_chatter,
    sha16_bytes,
    slugify_wiki,
)
from wiki_store import WikiStateStore, flatten_frontmatter_fts
from wiki_templates import (
    BUILTIN_TEMPLATE_MAP,
    canonicalize_ontology,
    get_template,
    hydrate_note_meta,
    recommend_templates,
    register_authority_terms,
    seed_templates_and_authority,
    validate_curated_note,
)

_INLINE_TAG_RE = re.compile(r"(?:^|\s)#([a-zA-Z][a-zA-Z0-9_-]{1,39})\b")


def is_system_wiki_file(rel: str) -> bool:
    norm = rel.replace("\\", "/").lstrip("/")
    return norm.startswith(("trash/", "03_resources/templates/", "03_resources/assets/")) or norm == "03_resources/tag-authority.md"


def walk_markdown_files(folder_path: Path) -> list[Path]:
    if not folder_path.is_dir():
        return []
    out: list[Path] = []
    stack = [folder_path]
    while stack:
        cur = stack.pop()
        try:
            entries = sorted(cur.iterdir(), key=lambda p: p.name.lower(), reverse=True)
        except OSError:
            continue
        for entry in entries:
            if entry.name.startswith(".") or entry.is_symlink():
                continue
            if entry.is_dir():
                stack.append(entry)
            elif entry.is_file() and entry.suffix.lower() == ".md":
                out.append(entry)
    out.sort(key=lambda p: str(p).lower())
    return out


def is_user_actor(actor: str) -> bool:
    return (actor or "").strip().lower() in ("user", "human", "partner")


def is_user_authored(meta: dict[str, Any]) -> bool:
    return str(meta.get("author") or "").strip().lower() in ("user", "human", "partner")


class WikiEngine:
    """Co-owned pure-Markdown Knowledge Warehouse backed by rebuildable SQLite WAL/FTS5 state."""

    def __init__(
        self, wiki_dir: str | Path | None = None, state_dir: str | Path | None = None, store: WikiStateStore | None = None,
    ) -> None:
        wiki_resolved, state_resolved = resolve_wiki_and_state_dirs(wiki_dir=wiki_dir, state_dir=state_dir)
        self._root = wiki_resolved
        self._state_dir = state_resolved
        self._store = store or WikiStateStore(state_resolved)

    @property
    def root(self) -> Path:
        return self._root

    @property
    def state_dir(self) -> Path:
        return self._state_dir

    @property
    def store(self) -> WikiStateStore:
        return self._store

    def close(self) -> None:
        self._store.close()

    def ensure_warehouse(self) -> Path:
        base = self.root
        for sub in (*WIKI_FOLDERS, "03_resources/templates", "03_resources/assets", "04_archive/inbox_origins", "04_archive/revisions", "04_archive/reverted", "trash"):
            (base / sub).mkdir(parents=True, exist_ok=True)
        seed_templates_and_authority(base)
        _ = self.store.conn
        return base

    def validate_rel_note_path(self, rel_path: str, allow_archive: bool = False) -> tuple[Path | None, str | None]:
        norm = (rel_path or "").strip().replace("\\", "/").lstrip("/")
        if not norm:
            return None, "Note `path` is required."
        if not norm.lower().endswith(".md"):
            norm += ".md"
        parts = [p for p in norm.split("/") if p]
        if any(p in (".", "..") for p in parts):
            return None, f"Invalid traversal in Wiki path `{rel_path}`."
        allowed_roots = WIKI_FOLDERS if allow_archive else ("01_inbox", "02_knowledge", "03_resources")
        if parts[0] not in allowed_roots:
            return None, f"Wiki path `{norm}` must start with one of {list(allowed_roots)}."
        if parts[0] == "02_knowledge" and len(parts) > 4:
            return None, f"WIKI TAXONOMY GUARD: `{norm}` exceeds the max 2-level folder depth inside `02_knowledge/` (use `02_knowledge/<domain>[/<topic>]/<note>.md`)."
        full = (self.ensure_warehouse() / "/".join(parts)).resolve()
        return (full, None) if full.is_relative_to(self.root) else (None, f"Wiki path `{rel_path}` escapes Warehouse root.")

    def archive_prior_version(
        self, full_path: Path, reason: str, superseded_by: str = "", tx_id: str = "", subdir: str = "",
    ) -> str | None:
        if not full_path.is_file():
            return None
        rel = str(full_path.relative_to(self.root)).replace("\\", "/")
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")
        prefix = f"04_archive/{subdir.strip('/')}" if subdir else "04_archive"
        arch_rel = f"{prefix}/{stamp}_{reason}_{rel.replace('/', '__').removesuffix('.md')}.md"
        arch_full = self.ensure_warehouse() / arch_rel
        arch_full.parent.mkdir(parents=True, exist_ok=True)
        if superseded_by or tx_id:
            meta, body = parse_frontmatter(full_path.read_text(encoding="utf-8", errors="replace"))
            meta.update({"status": "archived", "archive_reason": reason, "original_path": rel})
            if superseded_by:
                meta["superseded_by"] = superseded_by
            if tx_id:
                meta["curation_tx_id"] = tx_id
            arch_full.write_text(render_frontmatter(meta, body), encoding="utf-8", newline="\n")
        else:
            shutil.copy2(full_path, arch_full)
        return arch_rel

    def _resolve_wikilink_target(self, cur: sqlite3.Cursor, ref: str) -> str:
        clean = ref.strip().replace("\\", "/").removesuffix(".md")
        row = cur.execute(
            "SELECT rel_path FROM wiki_notes_index WHERE LOWER(rel_path) = ? OR stem = ? ORDER BY folder ASC LIMIT 1",
            (f"{clean.lower()}.md", Path(clean).name.lower()),
        ).fetchone()
        return str(row[0]) if row else ""

    def index_single_file(self, full_path: Path) -> None:
        if not full_path.is_file() or full_path.suffix.lower() != ".md":
            return
        rel = str(full_path.relative_to(self.root)).replace("\\", "/")
        if is_system_wiki_file(rel):
            return
        stat = full_path.stat()
        raw_bytes = full_path.read_bytes()
        meta, body = parse_frontmatter(raw_bytes.decode("utf-8", errors="replace"))
        parts = rel.split("/")
        folder = parts[0]
        domain = str(meta.get("domain") or (parts[1] if folder == "02_knowledge" and len(parts) >= 3 else folder))
        topic = str(meta.get("topic") or (parts[2] if folder == "02_knowledge" and len(parts) == 4 else ""))
        title = str(meta.get("title") or next((ln.lstrip("# ").strip() for ln in body.splitlines() if ln.strip()), full_path.stem))[:140]
        author = "user" if is_user_authored(meta) else "companion"
        all_tags = sorted(set(as_slug_list(meta.get("tags")) + [t.lower() for t in _INLINE_TAG_RE.findall(body)]))
        all_ont = as_slug_list(meta.get("ontology"))
        sup_raw, sup_by = meta.get("supersedes"), meta.get("superseded_by")
        sup_list = list(sup_raw) if isinstance(sup_raw, list) else ([str(sup_raw)] if sup_raw else [])
        sup_by_str = ", ".join(str(x) for x in sup_by) if isinstance(sup_by, list) else str(sup_by or "")
        summary = str(meta.get("summary") or "")
        excerpt = (summary or re.sub(r"\s+", " ", body).strip())[:260]
        metrics = compute_body_metrics(body)
        upd = str(meta.get("updated_at") or datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat())
        ver_at = str(meta.get("last_verified_at") or meta.get("created_at") or upd)
        raw_rev_str = str(meta.get("review_after_days") or "")
        rev_days = int(raw_rev_str) if raw_rev_str.isdigit() else default_review_days(str(meta.get("template") or ""))
        raw_rel_meta = meta.get("related")
        rel_list: list[Any] = raw_rel_meta if isinstance(raw_rel_meta, list) else []
        rel_links = extract_wikilinks(body + "\n" + " ".join(str(x) for x in rel_list))
        with self.store.write_tx() as cur:
            cur.execute("DELETE FROM wiki_fts WHERE rel_path = ?", (rel,))
            cur.execute(
                "INSERT OR REPLACE INTO wiki_notes_index (rel_path, stem, folder, domain, topic, title, summary, author, status, template, document_type, tags_json, ontology_json, frontmatter_json, supersedes_json, superseded_by, uid, word_count, context_tokens, content_hash, mtime_ns, updated_at, last_verified_at, review_after_days, excerpt, body_text) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    rel, full_path.stem.lower(), folder, domain, topic, title, summary, author,
                    str(meta.get("status") or ("inbox" if folder == "01_inbox" else "active")),
                    str(meta.get("template") or ""), str(meta.get("document_type") or ""),
                    json.dumps(all_tags), json.dumps(all_ont), json.dumps(meta, ensure_ascii=False),
                    json.dumps(sup_list), sup_by_str, str(meta.get("uid") or ""),
                    int(meta.get("word_count") or metrics["word_count"]), int(meta.get("context_tokens") or metrics["context_tokens"]),
                    sha16_bytes(raw_bytes), int(stat.st_mtime_ns), upd, ver_at, rev_days, excerpt, body,
                ),
            )
            cur.execute("INSERT INTO wiki_fts (rel_path, title, tags, body_text) VALUES (?, ?, ?, ?)", (rel, title, flatten_frontmatter_fts(meta, all_tags, all_ont, summary), body))
            cur.execute("DELETE FROM wiki_links_index WHERE source_path = ?", (rel,))
            for ref in rel_links:
                cur.execute("INSERT OR REPLACE INTO wiki_links_index (source_path, target_ref, resolved_path) VALUES (?, ?, ?)", (rel, ref, self._resolve_wikilink_target(cur, ref)))
            cur.execute("UPDATE wiki_links_index SET resolved_path = ? WHERE resolved_path = '' AND (LOWER(target_ref) = ? OR LOWER(target_ref) = ?)", (rel, full_path.stem.lower(), rel.removesuffix(".md").lower()))

    def _collect_disk_markdown(self) -> list[Path]:
        base = self.ensure_warehouse()
        return [p for f in WIKI_FOLDERS for p in walk_markdown_files(base / f) if not is_system_wiki_file(str(p.relative_to(base)).replace("\\", "/"))]

    def rebuild_index(self) -> dict[str, Any]:
        md_files = self._collect_disk_markdown()
        with self.store.write_tx() as cur:
            for tbl in ("wiki_notes_index", "wiki_fts", "wiki_links_index"):
                cur.execute(f"DELETE FROM {tbl}")
        for f in md_files:
            self.index_single_file(f)
        with self.store.write_tx() as cur:
            for src_p, tgt_ref in cur.execute("SELECT source_path, target_ref FROM wiki_links_index WHERE resolved_path = ''").fetchall():
                if res := self._resolve_wikilink_target(cur, str(tgt_ref)):
                    cur.execute("UPDATE wiki_links_index SET resolved_path = ? WHERE source_path = ? AND target_ref = ?", (res, src_p, tgt_ref))
            link_cnt = int((cur.execute("SELECT COUNT(*) FROM wiki_links_index").fetchone() or (0,))[0])
        return {"ok": True, "indexed_notes": len(md_files), "indexed_links": link_cnt, "summary": f"Reindexed {len(md_files)} Wiki note(s) and {link_cnt} wikilink(s)."}

    def ensure_synced_index(self) -> None:
        base = self.ensure_warehouse()
        disk_files = self._collect_disk_markdown()
        disk_map = {str(p.relative_to(base)).replace("\\", "/"): (p, p.stat().st_mtime_ns) for p in disk_files}
        idx_map = {str(r[0]): int(r[1] or 0) for r in self.store.fetch_rows("SELECT rel_path, mtime_ns FROM wiki_notes_index")}
        if (not idx_map and disk_map) or (set(idx_map) - set(disk_map)):
            self.rebuild_index()
            return
        changed = [p for rel, (p, mtime) in disk_map.items() if idx_map.get(rel) != mtime]
        if changed:
            for p in changed:
                self.index_single_file(p)
            with self.store.write_tx() as cur:
                for src_p, tgt_ref in cur.execute("SELECT source_path, target_ref FROM wiki_links_index WHERE resolved_path = ''").fetchall():
                    if res := self._resolve_wikilink_target(cur, str(tgt_ref)):
                        cur.execute("UPDATE wiki_links_index SET resolved_path = ? WHERE source_path = ? AND target_ref = ?", (res, src_p, tgt_ref))

    def _record_sqlite_read(self, rel: str) -> int:
        now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.store.write_tx() as cur:
            cur.execute("INSERT INTO wiki_read_telemetry (rel_path, read_count, last_read_at) VALUES (?, 1, ?) ON CONFLICT(rel_path) DO UPDATE SET read_count = read_count + 1, last_read_at = excluded.last_read_at", (rel, now_iso))
            cnt = int((cur.execute("SELECT read_count FROM wiki_read_telemetry WHERE rel_path = ?", (rel,)).fetchone() or (1,))[0])
            for cid, r_json in cur.execute("SELECT curation_id, read_paths_json FROM wiki_curation_sessions WHERE status IN ('open', 'validated')").fetchall():
                seen = json.loads(r_json or "[]")
                if rel not in seen:
                    cur.execute("UPDATE wiki_curation_sessions SET read_paths_json = ?, updated_at = ? WHERE curation_id = ?", (json.dumps([*seen, rel]), now_iso, cid))
        return cnt

    def get_backlinks(self, path_or_stem: str) -> list[str]:
        target = (path_or_stem or "").strip().replace("\\", "/").lstrip("/")
        return [str(r[0]) for r in self.store.fetch_rows("SELECT DISTINCT source_path FROM wiki_links_index WHERE resolved_path = ? OR LOWER(target_ref) = ? ORDER BY source_path ASC", (target, Path(target).stem.lower()))]

    def read_note(self, path_or_stem: str) -> dict[str, Any]:
        q = (path_or_stem or "").strip().replace("\\", "/").lstrip("/")
        if not q:
            err = "Note `path` or stem is required."
            return {"ok": False, "error": err, "violations": [err]}
        self.ensure_synced_index()
        cand = self.root / (q if q.lower().endswith(".md") else f"{q}.md")
        if not cand.is_file():
            rows = self.store.fetch_rows("SELECT rel_path FROM wiki_notes_index WHERE stem = ? OR LOWER(rel_path) = ? ORDER BY folder ASC LIMIT 1", (Path(q).stem.lower(), (q if q.lower().endswith(".md") else f"{q}.md").lower()))
            if rows:
                cand = self.root / str(rows[0][0])
        if not cand.is_file() or not cand.resolve().is_relative_to(self.root):
            err = f"Wiki note `{path_or_stem}` not found."
            return {"ok": False, "error": err, "violations": [err]}
        raw_bytes = cand.read_bytes()
        raw_text = raw_bytes.decode("utf-8", errors="replace")
        meta, body = parse_frontmatter(raw_text)
        rel = str(cand.resolve().relative_to(self.root)).replace("\\", "/")
        read_cnt, parts = self._record_sqlite_read(rel), rel.split("/")
        tpl_s = str(meta.get("template") or "")
        ver_s = str(meta.get("last_verified_at") or meta.get("created_at") or meta.get("updated_at") or "")
        age_d, rev_d, is_stale = compute_note_staleness(parts[0], tpl_s, ver_s, str(meta.get("updated_at") or ""), meta.get("review_after_days"))
        dom_val = "" if parts[0] == "01_inbox" and str(meta.get("domain") or "").strip().lower() in ("", "inbox", "01-inbox", "01_inbox") else str(meta.get("domain") or (parts[1] if parts[0] == "02_knowledge" and len(parts) >= 3 else ""))
        return {
            "ok": True, "path": rel, "title": str(meta.get("title") or cand.stem), "summary": str(meta.get("summary") or ""), "note_summary": str(meta.get("summary") or ""),
            "author": str(meta.get("author") or "companion"), "status": str(meta.get("status") or ("inbox" if parts[0] == "01_inbox" else "active")),
            "template": tpl_s, "document_type": str(meta.get("document_type") or ""), "domain": dom_val,
            "topic": str(meta.get("topic") or (parts[2] if parts[0] == "02_knowledge" and len(parts) == 4 else "")),
            "tags": as_slug_list(meta.get("tags")), "ontology": as_slug_list(meta.get("ontology")),
            "supersedes": meta.get("supersedes") if isinstance(meta.get("supersedes"), list) else [],
            "superseded_by": meta.get("superseded_by") or "", "frontmatter": meta, "body": body, "raw": raw_text,
            "last_verified_at": ver_s, "review_after_days": rev_d, "days_since_verified": age_d, "stale": is_stale,
            "content_hash": sha16_bytes(raw_bytes), "wikilinks": extract_wikilinks(body), "backlinks": self.get_backlinks(rel), "read_count": read_cnt,
        }

    def read_note_for_ui(self, path_or_stem: str, max_body_chars: int | None = None) -> dict[str, Any]:
        """Read a Wiki note or asset for human UI display without mutating AI curation read telemetry."""
        raw_input = (path_or_stem or "").strip()
        target_part, _, raw_anchor = raw_input.partition("#")
        anchor = raw_anchor.strip()
        raw_target = target_part.strip()
        if not raw_target or raw_target.startswith(("/", "\\")) or re.match(r"^[a-zA-Z]:", raw_target):
            err = f"Invalid or empty Wiki note path `{path_or_stem}`."
            return {"ok": False, "error": err, "violations": [err]}
        q = raw_target.replace("\\", "/")
        if any(seg in (".", "..") for seg in q.split("/") if seg):
            err = f"Invalid or empty Wiki note path `{path_or_stem}`."
            return {"ok": False, "error": err, "violations": [err]}

        self.ensure_synced_index()
        direct = self.root / q
        if direct.exists() and not direct.is_symlink() and direct.is_file():
            resolved_direct = direct.resolve()
            if not resolved_direct.is_relative_to(self.root):
                err = f"Wiki path `{path_or_stem}` escapes Warehouse root."
                return {"ok": False, "error": err, "violations": [err]}
            rel_direct = str(resolved_direct.relative_to(self.root)).replace("\\", "/")
            if direct.suffix.lower() != ".md" and rel_direct.startswith("03_resources/assets/"):
                return {
                    "ok": True,
                    "is_asset": True,
                    "path": rel_direct,
                    "title": direct.name,
                    "name": direct.name,
                    "size_bytes": direct.stat().st_size,
                    "suffix": direct.suffix.lower(),
                    "anchor": anchor,
                }

        cand = self.root / (q if q.lower().endswith(".md") else f"{q}.md")
        if not cand.is_file() or cand.is_symlink():
            rows = self.store.fetch_rows(
                "SELECT rel_path FROM wiki_notes_index WHERE stem = ? OR LOWER(rel_path) = ? ORDER BY folder ASC LIMIT 1",
                (Path(q).stem.lower(), (q if q.lower().endswith(".md") else f"{q}.md").lower()),
            )
            if rows:
                cand = self.root / str(rows[0][0])

        if not cand.is_file() or cand.is_symlink():
            err = f"Wiki note `{path_or_stem}` not found."
            return {"ok": False, "error": err, "violations": [err]}

        resolved = cand.resolve()
        if not resolved.is_relative_to(self.root):
            err = f"Wiki path `{path_or_stem}` escapes Warehouse root."
            return {"ok": False, "error": err, "violations": [err]}

        raw_bytes = resolved.read_bytes()
        raw_text = raw_bytes.decode("utf-8", errors="replace")
        meta, body = parse_frontmatter(raw_text)
        rel = str(resolved.relative_to(self.root)).replace("\\", "/")
        parts = rel.split("/")
        tpl_s = str(meta.get("template") or "")
        ver_s = str(meta.get("last_verified_at") or meta.get("created_at") or meta.get("updated_at") or "")
        age_d, rev_d, is_stale = compute_note_staleness(
            parts[0], tpl_s, ver_s, str(meta.get("updated_at") or ""), meta.get("review_after_days")
        )
        dom_val = (
            ""
            if parts[0] == "01_inbox" and str(meta.get("domain") or "").strip().lower() in ("", "inbox", "01-inbox", "01_inbox")
            else str(meta.get("domain") or (parts[1] if parts[0] == "02_knowledge" and len(parts) >= 3 else ""))
        )
        body_truncated = False
        if max_body_chars is not None and len(body) > max_body_chars:
            body = body[:max_body_chars]
            body_truncated = True

        return {
            "ok": True,
            "is_asset": False,
            "path": rel,
            "anchor": anchor,
            "title": str(meta.get("title") or resolved.stem),
            "summary": str(meta.get("summary") or ""),
            "author": str(meta.get("author") or "companion"),
            "status": str(meta.get("status") or ("inbox" if parts[0] == "01_inbox" else "active")),
            "template": tpl_s,
            "document_type": str(meta.get("document_type") or ""),
            "domain": dom_val,
            "topic": str(meta.get("topic") or (parts[2] if parts[0] == "02_knowledge" and len(parts) == 4 else "")),
            "tags": as_slug_list(meta.get("tags")),
            "ontology": as_slug_list(meta.get("ontology")),
            "supersedes": meta.get("supersedes") if isinstance(meta.get("supersedes"), list) else [],
            "superseded_by": meta.get("superseded_by") or "",
            "frontmatter": meta,
            "body": body,
            "body_truncated": body_truncated,
            "last_verified_at": ver_s,
            "review_after_days": rev_d,
            "days_since_verified": age_d,
            "stale": is_stale,
            "content_hash": sha16_bytes(raw_bytes),
            "wikilinks": extract_wikilinks(body),
            "backlinks": self.get_backlinks(rel),
        }

    def capture_inbox(
        self, title: str, content: str, tags: list[str] | None = None, source: str = "companion", slug: str = "",
        actor: str = "companion", template: str = "", summary: str = "", ontology: list[str] | None = None, domain_hint: str = "",
    ) -> dict[str, Any]:
        clean_title = redact_secrets((title or "").strip())[:140]
        in_meta, clean_body = parse_frontmatter(scrub_conversational_chatter(redact_secrets((content or "").strip())))
        eff_title = clean_title or str(in_meta.get("title") or "")[:140]
        if not eff_title or not clean_body:
            err = "Both `title` and `content` are required for `capture_inbox`."
            return {"ok": False, "error": err, "violations": [err]}
        base, stem = self.ensure_warehouse(), slugify_wiki(slug or eff_title, fallback="inbox-note")
        rel, full = f"01_inbox/{stem}.md", base / f"01_inbox/{stem}.md"
        eff_author = "user" if is_user_actor(actor) else "companion"
        if full.is_file() and eff_author == "companion":
            existing_meta, _ = parse_frontmatter(full.read_text(encoding="utf-8", errors="replace"))
            if is_user_authored(existing_meta):
                rel = f"01_inbox/{stem}-companion-{datetime.now(UTC).strftime('%H%M%S')}.md"
                full = base / rel
            else:
                self.archive_prior_version(full, "inbox_update")
        elif full.is_file():
            self.archive_prior_version(full, "inbox_update")
        now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        req_tpl = slugify_wiki(template or str(in_meta.get("template") or ""), "")
        valid_req_tpl = bool(req_tpl and req_tpl != "inbox-raw" and (req_tpl in BUILTIN_TEMPLATE_MAP or get_template(self.root, req_tpl).get("ok")))
        chosen_tpl = req_tpl if valid_req_tpl else (recommend_templates(eff_title, clean_body, source, wiki_root=self.root)[0]["slug"] if eff_author == "companion" and source not in ("chat-export", "job-overflow") else "inbox-raw")
        body_out = clean_body if clean_body.startswith("#") else f"# {eff_title}\n\n{clean_body}"
        meta = hydrate_note_meta(
            {**in_meta, "source": source}, eff_title, body_out, eff_author, "inbox", chosen_tpl,
            slugify_wiki(domain_hint or str(in_meta.get("domain") or "inbox"), "inbox"), "",
            as_slug_list(tags if tags is not None else in_meta.get("tags")) or ["inbox"],
            canonicalize_ontology(self.root, ontology if ontology is not None else in_meta.get("ontology")),
            now_iso, summary=summary, wiki_root=self.root,
        )
        full.write_text(render_frontmatter(meta, body_out), encoding="utf-8", newline="\n")
        self.index_single_file(full)
        return {"ok": True, "path": rel, "author": eff_author, "template": chosen_tpl, "content_hash": sha16_bytes(full.read_bytes()), "summary": f"Captured note `{rel}` in `01_inbox/` (`author: {eff_author}`, `template: {chosen_tpl}`)."}

    def count_other_domain_notes(self, domain: str, exclude_rel: str) -> int:
        self.ensure_synced_index()
        rows = self.store.fetch_rows("SELECT COUNT(*) FROM wiki_notes_index WHERE folder = '02_knowledge' AND domain = ? AND rel_path != ?", (domain, exclude_rel))
        return int(rows[0][0]) if rows else 0

    def save_or_update_note(
        self, rel_path: str, content: str | None = None, title: str = "", tags: list[str] | None = None,
        actor: str = "companion", expected_hash: str = "", confirm_user_edit: bool = False,
        summary: str = "", template: str = "", ontology: list[str] | None = None, status: str = "",
    ) -> dict[str, Any]:
        self.ensure_synced_index()
        user_call = is_user_actor(actor)
        full, path_err = self.validate_rel_note_path((rel_path or "").strip())
        if path_err or full is None:
            err = path_err or "Invalid path."
            return {"ok": False, "error": err, "violations": [err]}
        rel = str(full.relative_to(self.root)).replace("\\", "/")
        existed = full.is_file()
        old_meta: dict[str, Any] = {}
        old_body = ""
        if not user_call and rel.startswith("02_knowledge/") and not existed:
            err = "WIKI ONE-DOOR INBOX GUARD: New Companion notes must be captured in `01_inbox/` first and graduated via `inspect_graduation` -> `validate_curation` -> `commit_curation`."
            return {"ok": False, "error": err, "violations": [err]}
        if existed:
            disk_bytes = full.read_bytes()
            disk_hash = sha16_bytes(disk_bytes)
            if expected_hash and expected_hash.strip() != disk_hash:
                err = f"CONCURRENCY CONFLICT on `{rel}`: expected hash `{expected_hash}`, found `{disk_hash}`. Re-read the note before saving."
                return {"ok": False, "conflict": True, "current_hash": disk_hash, "error": err, "violations": [err]}
            old_meta, old_body = parse_frontmatter(disk_bytes.decode("utf-8", errors="replace"))
            if not user_call and is_user_authored(old_meta) and not confirm_user_edit:
                err = f"WIKI AUTHOR GUARD REJECTED: `{rel}` has `author: user`. Present the proposed diff to the user in chat and re-run with `--confirm-user-edit` after explicit user approval."
                return {"ok": False, "requires_user_confirmation": True, "user_authored_paths": [rel], "error": err, "violations": [err]}
        in_meta: dict[str, Any] = {}
        if content is None:
            in_body = old_body
        else:
            in_meta, parsed_b = parse_frontmatter(scrub_conversational_chatter(redact_secrets(content)))
            in_body = parsed_b if (parsed_b.strip() or not existed) else old_body
        now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        eff_author = "user" if user_call else str(old_meta.get("author") or "companion")
        eff_title = title.strip() or str(in_meta.get("title") or old_meta.get("title") or full.stem.replace("-", " ").title())
        parts = rel.split("/")
        eff_domain = parts[1] if parts[0] == "02_knowledge" and len(parts) >= 3 else parts[0]
        eff_topic = parts[2] if parts[0] == "02_knowledge" and len(parts) == 4 else str(in_meta.get("topic") or old_meta.get("topic") or "")
        eff_tpl = slugify_wiki(template or str(in_meta.get("template") or old_meta.get("template") or ("standard-note" if parts[0] == "02_knowledge" else "inbox-raw")), "standard-note")
        eff_status = status.strip() or str(in_meta.get("status") or old_meta.get("status") or ("inbox" if parts[0] == "01_inbox" else "active"))
        eff_sum = (summary or str(in_meta.get("summary") or old_meta.get("summary") or "")).strip()
        raw_tags = tags if tags is not None else (in_meta["tags"] if "tags" in in_meta else old_meta.get("tags"))
        raw_ont = ontology if ontology is not None else (in_meta["ontology"] if "ontology" in in_meta else old_meta.get("ontology"))
        merged_meta = hydrate_note_meta(
            {**old_meta, **in_meta}, eff_title, in_body, eff_author, eff_status, eff_tpl, eff_domain, eff_topic,
            as_slug_list(raw_tags), canonicalize_ontology(self.root, raw_ont), now_iso, summary=eff_sum, wiki_root=self.root,
        )
        if parts[0] == "02_knowledge":
            errs = validate_curated_note(self.root, merged_meta, in_body, existing_domain_notes=self.count_other_domain_notes(eff_domain, rel), self_rel_path=rel)
            if errs:
                return {"ok": False, "validation_errors": errs, "violations": errs, "error": "WIKI SCHEMA GUARD REJECTED:\n- " + "\n- ".join(errs)}
        archived_to = self.archive_prior_version(full, "edit", superseded_by=rel, subdir="revisions") if existed else None
        if archived_to:
            merged_meta["supersedes"] = [archived_to]
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(render_frontmatter(merged_meta, in_body), encoding="utf-8", newline="\n")
        if parts[0] == "02_knowledge":
            register_authority_terms(self.root, domain=eff_domain, tags=merged_meta.get("tags") or [], ontology=merged_meta.get("ontology") or [])
        self.index_single_file(full)
        return {"ok": True, "path": rel, "author": eff_author, "archived_prior": archived_to, "content_hash": sha16_bytes(full.read_bytes()), "summary": f"Saved `{rel}` (`author: {eff_author}`" + (f", archived prior -> `{archived_to}`" if archived_to else "") + ")."}

    def graduate_note(
        self, inbox_path: str, domain: str, topic: str = "", new_slug: str = "", actor: str = "companion",
        confirm_user_edit: bool = False, template: str = "", summary: str = "", ontology: list[str] | None = None,
    ) -> dict[str, Any]:
        self.ensure_synced_index()
        src_rel = (inbox_path or "").strip().replace("\\", "/").lstrip("/")
        if not src_rel.startswith("01_inbox/"):
            src_rel = f"01_inbox/{Path(src_rel).name}"
        src_full, err = self.validate_rel_note_path(src_rel)
        if err or src_full is None or not src_full.is_file():
            msg = f"Inbox note `{src_rel}` not found."
            return {"ok": False, "error": msg, "violations": [msg]}
        dom_slug = slugify_wiki(domain, fallback="")
        if dom_slug in ("", "inbox", "01-inbox", "01_inbox"):
            msg = "Graduation requires a real curated `domain` folder (cannot graduate into `01-inbox` or `inbox`)."
            return {"ok": False, "error": msg, "violations": [msg]}
        top_slug = slugify_wiki(topic, fallback="") if (topic or "").strip() else ""
        note_slug = slugify_wiki(new_slug or src_full.stem, fallback=src_full.stem)
        dst_rel = f"02_knowledge/{dom_slug}/{top_slug}/{note_slug}.md" if top_slug else f"02_knowledge/{dom_slug}/{note_slug}.md"
        dst_full, dst_err = self.validate_rel_note_path(dst_rel)
        if dst_err or dst_full is None:
            msg = dst_err or "Invalid destination path."
            return {"ok": False, "error": msg, "violations": [msg]}
        if dst_full.is_file() and not is_user_actor(actor) and not confirm_user_edit:
            dst_old_m, _ = parse_frontmatter(dst_full.read_text(encoding="utf-8", errors="replace"))
            if is_user_authored(dst_old_m):
                msg = f"WIKI AUTHOR GUARD REJECTED: `{dst_rel}` has `author: user`. Pass `--confirm-user-edit` after user approval."
                return {"ok": False, "requires_user_confirmation": True, "user_authored_paths": [dst_rel], "error": msg, "violations": [msg]}
        meta, body = parse_frontmatter(src_full.read_text(encoding="utf-8", errors="replace"))
        now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        cur_tpl = slugify_wiki(template or str(meta.get("template") or ""), "") or "inbox-raw"
        clean_tags = [t for t in as_slug_list(meta.get("tags")) if t not in ("inbox", "01-inbox", "01_inbox")] or [dom_slug]
        out_meta = hydrate_note_meta(
            {**meta, "supersedes": [src_rel]}, str(meta.get("title") or note_slug), body, str(meta.get("author") or "companion"),
            "active", cur_tpl, dom_slug, top_slug, clean_tags,
            canonicalize_ontology(self.root, ontology if ontology is not None else meta.get("ontology")),
            now_iso, summary=summary, wiki_root=self.root,
        )
        errs = validate_curated_note(self.root, out_meta, body, existing_domain_notes=self.count_other_domain_notes(dom_slug, dst_rel), self_rel_path=dst_rel)
        if errs:
            return {"ok": False, "validation_errors": errs, "violations": errs, "error": "WIKI SCHEMA GUARD REJECTED:\n- " + "\n- ".join(errs)}
        arch_src = self.archive_prior_version(src_full, "graduate", superseded_by=dst_rel, subdir="inbox_origins")
        if dst_full.is_file():
            self.archive_prior_version(dst_full, "overwrite_graduate", superseded_by=dst_rel, subdir="revisions")
        out_meta["supersedes"] = [arch_src or src_rel]
        dst_full.parent.mkdir(parents=True, exist_ok=True)
        dst_full.write_text(render_frontmatter(out_meta, body), encoding="utf-8", newline="\n")
        src_full.unlink()
        register_authority_terms(self.root, domain=dom_slug, tags=clean_tags, ontology=out_meta.get("ontology") or [])
        self.rebuild_index()
        return {"ok": True, "from": src_rel, "path": dst_rel, "archived_source": arch_src, "template": cur_tpl, "summary": f"Graduated `{src_rel}` -> `{dst_rel}` (`template: {cur_tpl}`)."}

    def create_proxy_note(
        self, asset_path: str, title: str, executive_summary: str, highlights: str = "", mime_type: str = "",
        size_label: str = "", sha256: str = "", tags: list[str] | None = None, ontology: list[str] | None = None,
        related_links: list[str] | None = None, actor: str = "companion",
    ) -> dict[str, Any]:
        if not (asset_path or "").strip():
            err = "`asset_path` is required for `create_proxy_note`."
            return {"ok": False, "error": err, "violations": [err]}
        rel_str = ", ".join(f"[[{r.strip('[]')}]]" for r in (related_links or []) if str(r).strip()) or "(seed asset proxy)"
        body = (
            f"# {title.strip() or Path(asset_path).name}\n\n## Asset Metadata & Location\n"
            f"- **Source File / URI**: `{asset_path}`\n- **Format & Size**: `{mime_type or Path(asset_path).suffix or 'binary'}` • `{size_label or 'n/a'}`\n"
            f"- **Checksum / Provenance**: `{sha256 or 'verified-local'}`\n\n## Executive Summary & Key Facts\n"
            f"{executive_summary.strip() or 'Searchable proxy note for attached binary or external resource.'}\n\n## Extracted Highlights\n"
            f"{(highlights or 'Inspect raw asset for full layout and diagrams.').strip()}\n\n- **Related Knowledge**: {rel_str}\n"
        )
        return self.capture_inbox(
            title=title or f"Proxy: {Path(asset_path).name}", content=body,
            tags=list(dict.fromkeys(["asset-proxy", *(tags or [])])), source="asset-proxy",
            slug=f"proxy-{Path(asset_path).stem}", actor=actor, template="proxy-asset-note",
            summary=(executive_summary or f"Searchable proxy companion note for {Path(asset_path).name}.")[:240],
            ontology=list(dict.fromkeys(["asset-provenance", *(ontology or ["reference-knowledge"])])),
        )
