#!/usr/bin/env python3
"""CLI entrypoint and typed Python API for the Co-Owned Knowledge Wiki 3.0 (`knowledge-wiki`)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from wiki_curation import (  # noqa: E402
    CURATION_STRATEGIES,
    commit_curation_plan,
    inspect_graduation,
    list_curation_history,
    revert_curation,
    validate_curation_plan,
)
from wiki_engine import WikiEngine  # noqa: E402
from wiki_frontmatter import slugify_wiki  # noqa: E402
from wiki_maintenance import (  # noqa: E402
    compute_wiki_diff,
    consolidate_ontology,
    ingest_wiki_asset,
    list_stale_notes,
    list_trash,
    restore_note,
    trash_note,
    verify_note_freshness,
)
from wiki_search import (  # noqa: E402
    build_wiki_directory_tree,
    export_mindmap_graph,
    list_notes,
    search_notes,
)
from wiki_templates import (  # noqa: E402
    get_template,
    list_templates,
    load_tag_authority,
    save_template,
)

ACTION_ALIASES: dict[str, str] = {
    "list": "list", "tree": "tree", "directory_tree": "tree", "facets": "tree",
    "read": "read", "read_note": "read", "read-note": "read", "search": "search",
    "capture_inbox": "capture_inbox", "capture-inbox": "capture_inbox",
    "save": "save", "update": "save", "curate": "save", "graduate": "graduate",
    "inspect_graduation": "inspect_graduation", "inspect-graduation": "inspect_graduation",
    "validate_curation": "validate_curation", "validate-curation": "validate_curation",
    "commit_curation": "commit_curation", "commit-curation": "commit_curation",
    "curation_history": "curation_history", "curation-history": "curation_history",
    "revert_curation": "revert_curation", "revert-curation": "revert_curation",
    "list_templates": "list_templates", "list-templates": "list_templates",
    "read_template": "read_template", "read-template": "read_template",
    "save_template": "save_template", "save-template": "save_template",
    "tag_authority": "tag_authority", "tag-authority": "tag_authority",
    "create_proxy_note": "create_proxy_note", "create-proxy-note": "create_proxy_note",
    "diff": "diff", "diff_note": "diff",
    "consolidate_ontology": "consolidate_ontology", "consolidate-ontology": "consolidate_ontology",
    "verify_note": "verify_note", "verify-note": "verify_note",
    "list_stale": "list_stale", "list-stale": "list_stale", "stale": "list_stale",
    "upload_asset": "upload_asset", "upload-asset": "upload_asset",
    "trash": "trash", "list_trash": "list_trash", "list-trash": "list_trash",
    "restore": "restore", "graph": "graph", "reindex": "reindex",
}


def _as_list(val: Any) -> list[str] | None:
    if val is None:
        return None
    if isinstance(val, (list, tuple)):
        return [str(x).strip() for x in val if str(x).strip()]
    s = str(val).strip()
    if not s:
        return None
    if s.startswith("[") and s.endswith("]"):
        try:
            parsed = json.loads(s)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except (json.JSONDecodeError, TypeError, ValueError):
            pass
    return [x.strip() for x in s.split(",") if x.strip()]


def _as_bool(val: Any, default: bool = False) -> bool:
    if val is None:
        return default
    return val if isinstance(val, bool) else str(val).strip().lower() in ("1", "true", "yes", "on")


def _finalize_response(action: str, res: dict[str, Any]) -> dict[str, Any]:
    out = {"ok": bool(res.get("ok", True)), "action": action, **res}
    out["action"] = action
    if not out["ok"]:
        err = str(out.get("error") or "Wiki operation refused.")
        violations = out.get("violations") or out.get("validation_errors") or [err]
        out["error"] = err
        out["violations"] = [str(v) for v in violations] if isinstance(violations, list) else [str(violations)]
    return out


def execute_wiki_action(
    action: str, *, wiki_dir: str | Path | None = None, state_dir: str | Path | None = None,
    actor: str = "companion", confirm_user_edit: bool = False, **params: Any,
) -> dict[str, Any]:
    """Execute any `knowledge-wiki` action and return a structured JSON-serializable `dict`."""
    canonical = ACTION_ALIASES.get((action or "").strip().lower(), "")
    if not canonical:
        err = f"Unknown wiki action `{action}`. Supported actions: {sorted(set(ACTION_ALIASES.values()))}"
        return _finalize_response(str(action or "unknown"), {"ok": False, "error": err, "violations": [err]})
    try:
        wk = WikiEngine(wiki_dir=wiki_dir, state_dir=state_dir)
    except ValueError as exc:
        return _finalize_response(canonical, {"ok": False, "error": str(exc), "violations": [str(exc)]})
    try:
        res = _dispatch(wk, canonical, actor, confirm_user_edit, params)
    finally:
        wk.close()
    return _finalize_response(canonical, res)


def _dispatch(wk: WikiEngine, sub: str, actor: str, confirm_user_edit: bool, p: dict[str, Any]) -> dict[str, Any]:
    body_val = next((str(p[k]) for k in ("content", "body", "markdown", "text") if p.get(k) is not None), None)
    if sub == "list":
        notes = list_notes(wk, folder=str(p.get("folder") or p.get("path") or ""), limit=int(p.get("limit") or 40))
        lines = ["=== Co-Owned Knowledge Wiki Warehouse ==="] + (
            [f"  * `{n['rel_path']}` [tpl={n.get('template') or '-'} | author={n['author']} | #{','.join(n['tags'])}] {n['title']}" for n in notes]
            or ["  (Warehouse is empty — capture notes into `01_inbox/`.)"]
        )
        return {"ok": True, "wiki_dir": str(wk.root), "state_dir": str(wk.state_dir), "notes": notes, "summary": "\n".join(lines)}
    if sub == "tree":
        return build_wiki_directory_tree(wk, include_archive=_as_bool(p.get("include_archive"), True), include_system=_as_bool(p.get("include_system"), True))
    if sub == "read":
        return wk.read_note(str(p.get("path") or ""))
    if sub == "search":
        hits = search_notes(wk, str(p.get("query") or ""), limit=int(p.get("limit") or 12), include_archive=_as_bool(p.get("include_archive"), False), include_ontology_bridges=_as_bool(p.get("include_ontology_bridges"), True))
        lines = [f"Wiki Search (`{p.get('query') or ''}`): {len(hits)} hit(s)"] + [
            f"  * `{h['rel_path']}` [{'ONTOLOGY BRIDGE via ' + ','.join(h.get('shared_ontology', [])) if h.get('match_kind') == 'ontology_bridge' else h.get('match_kind', 'direct')} | author={h['author']}] {h['title']}"
            for h in hits
        ]
        return {"ok": True, "query": str(p.get("query") or ""), "hits": hits, "summary": "\n".join(lines)}
    if sub == "capture_inbox":
        return wk.capture_inbox(
            title=str(p.get("title") or ""), content=str(body_val or ""), tags=_as_list(p.get("tags")),
            source=str(p.get("source") or actor), slug=str(p.get("slug") or ""), actor=actor,
            template=str(p.get("template") or ""), summary=str(p.get("summary") or ""),
            ontology=_as_list(p.get("ontology")), domain_hint=str(p.get("domain") or ""),
        )
    if sub == "save":
        rel = str(p.get("path") or "").strip()
        if not rel and (p.get("domain") or p.get("title") or p.get("slug")):
            dom = slugify_wiki(str(p.get("domain") or "general"))
            top = slugify_wiki(str(p.get("topic") or ""), "") if p.get("topic") else ""
            sl = slugify_wiki(str(p.get("slug") or p.get("title") or "note"))
            rel = f"02_knowledge/{dom}/{top + '/' if top else ''}{sl}.md"
        return wk.save_or_update_note(
            rel_path=rel, content=body_val, title=str(p.get("title") or ""), tags=_as_list(p.get("tags")),
            actor=actor, expected_hash=str(p.get("expected_hash") or ""), confirm_user_edit=confirm_user_edit,
            summary=str(p.get("summary") or ""), template=str(p.get("template") or ""),
            ontology=_as_list(p.get("ontology")), status=str(p.get("status") or ""),
        )
    if sub == "graduate":
        return wk.graduate_note(
            inbox_path=str(p.get("path") or ""), domain=str(p.get("domain") or ""), topic=str(p.get("topic") or ""),
            new_slug=str(p.get("new_slug") or p.get("slug") or ""), actor=actor, confirm_user_edit=confirm_user_edit,
            template=str(p.get("template") or ""), summary=str(p.get("summary") or ""), ontology=_as_list(p.get("ontology")),
        )
    if sub == "inspect_graduation":
        return inspect_graduation(wk, p.get("inbox_paths") or p.get("path") or "")
    if sub == "validate_curation":
        return validate_curation_plan(
            wk, str(p.get("curation_id") or ""), str(p.get("strategy") or "CREATE_NEW"),
            outputs=p.get("outputs") if p.get("outputs") is not None else p.get("outputs_json"),
            rationale=str(p.get("rationale") or ""), allow_condense=_as_bool(p.get("allow_condense"), False),
            fallback_fields={**p, **({"content": body_val} if body_val is not None else {})},
        )
    if sub == "commit_curation":
        return commit_curation_plan(wk, str(p.get("curation_id") or ""), actor=actor, confirm_user_edit=confirm_user_edit)
    if sub == "curation_history":
        return list_curation_history(wk, limit=int(p.get("limit") or 25))
    if sub == "revert_curation":
        return revert_curation(wk, str(p.get("tx_id") or p.get("path") or ""), actor=actor, confirm_user_edit=confirm_user_edit)
    if sub == "list_templates":
        wk.ensure_warehouse()
        tpls = list_templates(wk.root)
        return {"ok": True, "templates": tpls, "summary": "\n".join([f"=== Governed Wiki Templates ({len(tpls)}) ==="] + [f"  * `{t['slug']}` [{t['document_type']}] sections={t['required_sections']} — {t['when_to_use']}" for t in tpls])}
    if sub == "read_template":
        wk.ensure_warehouse()
        return get_template(wk.root, str(p.get("template") or p.get("slug") or p.get("path") or ""))
    if sub == "save_template":
        wk.ensure_warehouse()
        return save_template(
            wk.root,
            str(p.get("slug") or p.get("template") or ""),
            str(p.get("title") or ""),
            str(p.get("document_type") or ""),
            str(p.get("when_to_use") or ""),
            _as_list(p.get("required_sections")) or [],
            str(body_val or p.get("skeleton") or ""),
            default_ontology=_as_list(p.get("default_ontology") or p.get("ontology")) or (),
        )
    if sub == "tag_authority":
        wk.ensure_warehouse()
        auth = load_tag_authority(wk.root)
        return {**auth, "summary": f"Tag & Ontology Authority: domains={auth['domains']}, ontology={auth['ontology']}"}
    if sub == "create_proxy_note":
        return wk.create_proxy_note(
            asset_path=str(p.get("asset_path") or p.get("path") or ""), title=str(p.get("title") or ""),
            executive_summary=str(p.get("summary") or body_val or ""), highlights=str(p.get("highlights") or ""),
            mime_type=str(p.get("mime_type") or ""), size_label=str(p.get("size_label") or ""), sha256=str(p.get("sha256") or ""),
            tags=_as_list(p.get("tags")), ontology=_as_list(p.get("ontology")), related_links=_as_list(p.get("related")), actor=actor,
        )
    if sub == "diff":
        return compute_wiki_diff(wk, path=str(p.get("path") or ""), compare_to=str(p.get("compare_to") or ""), curation_id=str(p.get("curation_id") or ""), proposed_content=str(p.get("proposed_content") or body_val or ""))
    if sub == "consolidate_ontology":
        return consolidate_ontology(wk, aliases=p.get("aliases"), dry_run=_as_bool(p.get("dry_run"), False), actor=actor, confirm_user_edit=confirm_user_edit)
    if sub == "verify_note":
        return verify_note_freshness(wk, path=str(p.get("path") or ""), review_after_days=int(p.get("review_after_days") or 0), actor=actor, verified_at_override=str(p.get("verified_at") or ""), audit_summary=str(p.get("audit_summary") or ""), flagged_claims=_as_list(p.get("flagged_claims")), confirm_user_edit=confirm_user_edit)
    if sub == "list_stale":
        return list_stale_notes(wk, as_of_iso=str(p.get("as_of") or ""), include_due_soon_days=int(p.get("due_soon_days") or 14))
    if sub == "upload_asset":
        return ingest_wiki_asset(wk, filename=str(p.get("filename") or "diagram.png"), data_base64=str(p.get("data_base64") or ""), alt_text=str(p.get("alt_text") or ""))
    if sub == "trash":
        return trash_note(wk, rel_path=str(p.get("path") or ""), actor=actor, confirm_user_edit=confirm_user_edit)
    if sub == "list_trash":
        return list_trash(wk)
    if sub == "restore":
        return restore_note(wk, str(p.get("trash_id") or p.get("path") or ""))
    if sub == "graph":
        g = export_mindmap_graph(wk)
        g["summary"] = f"Wiki Graph: {g['stats']['note_count']} notes, {g['stats']['edge_count']} wikilinks, {g['stats']['ontology_edge_count']} ontology bridges, orphans={len(g['orphan_notes'])}."
        return g
    return wk.rebuild_index()


# Typed library surface for tests & future Stdio MCP wrappers
def wiki_search(query: str, *, limit: int = 12, include_archive: bool = False, include_ontology_bridges: bool = True, **kw: Any) -> dict[str, Any]:
    return execute_wiki_action("search", query=query, limit=limit, include_archive=include_archive, include_ontology_bridges=include_ontology_bridges, **kw)


def wiki_read(path: str, **kw: Any) -> dict[str, Any]:
    return execute_wiki_action("read", path=path, **kw)


def wiki_list(folder: str = "", *, limit: int = 40, **kw: Any) -> dict[str, Any]:
    return execute_wiki_action("list", folder=folder, limit=limit, **kw)


def wiki_capture_inbox(title: str, content: str, **kw: Any) -> dict[str, Any]:
    return execute_wiki_action("capture_inbox", title=title, content=content, **kw)


def wiki_inspect_graduation(path: str | Sequence[str] = "", **kw: Any) -> dict[str, Any]:
    return execute_wiki_action("inspect_graduation", inbox_paths=path, **kw)


def wiki_validate_curation(curation_id: str, strategy: str, outputs: Any, **kw: Any) -> dict[str, Any]:
    return execute_wiki_action("validate_curation", curation_id=curation_id, strategy=strategy, outputs=outputs, **kw)


def wiki_commit_curation(curation_id: str, **kw: Any) -> dict[str, Any]:
    return execute_wiki_action("commit_curation", curation_id=curation_id, **kw)


def wiki_revert_curation(tx_id: str, **kw: Any) -> dict[str, Any]:
    return execute_wiki_action("revert_curation", tx_id=tx_id, **kw)


def wiki_diff(path: str = "", **kw: Any) -> dict[str, Any]:
    return execute_wiki_action("diff", path=path, **kw)


def _read_optional_file(file_arg: str | None) -> str | None:
    if not file_arg:
        return None
    return sys.stdin.read() if file_arg == "-" else Path(file_arg).expanduser().read_text(encoding="utf-8")


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--wiki-dir", "--content-dir", dest="wiki_dir", default=argparse.SUPPRESS, help="Override Pure Markdown wiki directory.")
    common.add_argument("--state-dir", dest="state_dir", default=argparse.SUPPRESS, help="Override SQLite machine-state directory.")
    common.add_argument("--actor", default=argparse.SUPPRESS, choices=("companion", "user"), help="Actor identity (`companion` or `user`).")
    common.add_argument("--confirm-user-edit", action="store_true", default=argparse.SUPPRESS, help="Confirm human approval to edit/merge/trash `author: user` notes.")

    parser = argparse.ArgumentParser(prog="wiki_manage.py", description="Deterministic CLI for the Co-Owned 4-Folder Knowledge Wiki 3.0 (`knowledge-wiki`).", parents=[common])
    sub = parser.add_subparsers(dest="subcommand", required=True)

    def add_cmd(name: str, aliases: Sequence[str] = (), help_txt: str = "") -> argparse.ArgumentParser:
        return sub.add_parser(name, aliases=list(aliases), parents=[common], help=help_txt)

    p_list = add_cmd("list", help_txt="List active notes or notes inside a specific folder.")
    p_list.add_argument("--folder", "--path", dest="folder", default="")
    p_list.add_argument("--limit", type=int, default=40)

    p_tree = add_cmd("tree", aliases=("facets",), help_txt="Build 4-folder directory tree and YAML frontmatter facets.")
    p_tree.add_argument("--no-archive", dest="include_archive", action="store_false", default=True)
    p_tree.add_argument("--no-system", dest="include_system", action="store_false", default=True)

    p_read = add_cmd("read", aliases=("read-note", "read_note"), help_txt="Read a note and record SQLite read telemetry.")
    p_read.add_argument("--path", required=True)

    p_search = add_cmd("search", help_txt="Hybrid FTS5 + RRF + YAML frontmatter + 2-hop ontology bridge search.")
    p_search.add_argument("--query", default="")
    p_search.add_argument("--limit", type=int, default=12)
    p_search.add_argument("--include-archive", action="store_true", default=False)
    p_search.add_argument("--no-ontology-bridges", dest="include_ontology_bridges", action="store_false", default=True)

    p_cap = add_cmd("capture_inbox", aliases=("capture-inbox",), help_txt="Stage a raw or structured note into `01_inbox/`.")
    p_cap.add_argument("--title", required=True)
    p_cap.add_argument("--content", "--body", dest="content", default="")
    p_cap.add_argument("--content-file", default=None)
    p_cap.add_argument("--tags", default="")
    p_cap.add_argument("--ontology", default="")
    p_cap.add_argument("--template", default="")
    p_cap.add_argument("--summary", default="")
    p_cap.add_argument("--domain", default="")
    p_cap.add_argument("--slug", default="")
    p_cap.add_argument("--source", default="")

    p_save = add_cmd("save", aliases=("update", "curate"), help_txt="Save or update a note with schema and concurrency checks.")
    p_save.add_argument("--path", default="")
    p_save.add_argument("--title", default="")
    p_save.add_argument("--summary", default="")
    p_save.add_argument("--template", default="")
    p_save.add_argument("--domain", default="")
    p_save.add_argument("--topic", default="")
    p_save.add_argument("--slug", default="")
    p_save.add_argument("--tags", default=None)
    p_save.add_argument("--ontology", default=None)
    p_save.add_argument("--status", default="")
    p_save.add_argument("--expected-hash", default="")
    p_save.add_argument("--content", "--body", dest="content", default=None)
    p_save.add_argument("--content-file", default=None)

    p_grad = add_cmd("graduate", help_txt="Directly graduate a structured `01_inbox/` note into `02_knowledge/`.")
    p_grad.add_argument("--path", required=True)
    p_grad.add_argument("--domain", required=True)
    p_grad.add_argument("--topic", default="")
    p_grad.add_argument("--new-slug", "--slug", dest="new_slug", default="")
    p_grad.add_argument("--template", default="")
    p_grad.add_argument("--summary", default="")
    p_grad.add_argument("--ontology", default=None)

    p_insp = add_cmd("inspect_graduation", aliases=("inspect-graduation",), help_txt="Audit inbox note(s) for overlaps, bridges, and templates.")
    p_insp.add_argument("--path", default="")

    p_val = add_cmd("validate_curation", aliases=("validate-curation",), help_txt="Validate a multi-step curation plan and generate diff preview.")
    p_val.add_argument("--curation-id", required=True)
    p_val.add_argument("--strategy", default="CREATE_NEW", choices=CURATION_STRATEGIES)
    p_val.add_argument("--outputs-json", default="")
    p_val.add_argument("--outputs-file", default=None)
    p_val.add_argument("--rationale", default="")
    p_val.add_argument("--allow-condense", action="store_true", default=False)
    p_val.add_argument("--target-path", "--path", dest="target_path", default="")
    p_val.add_argument("--title", default="")
    p_val.add_argument("--summary", default="")
    p_val.add_argument("--template", default="")
    p_val.add_argument("--domain", default="")
    p_val.add_argument("--topic", default="")
    p_val.add_argument("--tags", default=None)
    p_val.add_argument("--ontology", default=None)
    p_val.add_argument("--content", "--body", dest="content", default="")
    p_val.add_argument("--content-file", default=None)

    p_com = add_cmd("commit_curation", aliases=("commit-curation",), help_txt="Commit a validated curation plan with `04_archive/` lineage.")
    p_com.add_argument("--curation-id", required=True)

    p_hist = add_cmd("curation_history", aliases=("curation-history",), help_txt="List committed and reverted curation transactions.")
    p_hist.add_argument("--limit", type=int, default=25)

    p_rev = add_cmd("revert_curation", aliases=("revert-curation",), help_txt="Revert a curation transaction without deleting archive history.")
    p_rev.add_argument("--tx-id", "--path", dest="tx_id", required=True)

    add_cmd("list_templates", aliases=("list-templates",), help_txt="List all governed templates in `03_resources/templates/`.")

    p_rtpl = add_cmd("read_template", aliases=("read-template",), help_txt="Read a governed template specification and skeleton.")
    p_rtpl.add_argument("--template", "--slug", dest="template", required=True)

    p_stpl = add_cmd("save_template", aliases=("save-template",), help_txt="Create or update a custom governed template.")
    p_stpl.add_argument("--slug", required=True)
    p_stpl.add_argument("--title", required=True)
    p_stpl.add_argument("--document-type", default="")
    p_stpl.add_argument("--when-to-use", default="")
    p_stpl.add_argument("--required-sections", required=True)
    p_stpl.add_argument("--content", "--skeleton", dest="content", default="")
    p_stpl.add_argument("--content-file", default=None)

    add_cmd("tag_authority", aliases=("tag-authority",), help_txt="Read `03_resources/tag-authority.md` domains, tags, ontology, and aliases.")

    p_proxy = add_cmd("create_proxy_note", aliases=("create-proxy-note",), help_txt="Stage a searchable Markdown proxy note for a binary/PDF asset.")
    p_proxy.add_argument("--asset-path", "--path", dest="asset_path", required=True)
    p_proxy.add_argument("--title", required=True)
    p_proxy.add_argument("--summary", required=True)
    p_proxy.add_argument("--highlights", default="")
    p_proxy.add_argument("--mime-type", default="")
    p_proxy.add_argument("--size-label", default="")
    p_proxy.add_argument("--sha256", default="")
    p_proxy.add_argument("--tags", default="")
    p_proxy.add_argument("--ontology", default="")
    p_proxy.add_argument("--related", default="")

    p_diff = add_cmd("diff", help_txt="Compute unified + side-by-side diffs for lineage, drafts, or validated curations.")
    p_diff.add_argument("--path", default="")
    p_diff.add_argument("--compare-to", default="")
    p_diff.add_argument("--curation-id", default="")
    p_diff.add_argument("--proposed-content", default="")
    p_diff.add_argument("--proposed-file", default=None)

    p_cons = add_cmd("consolidate_ontology", aliases=("consolidate-ontology",), help_txt="Canonicalize ontology synonyms across active notes.")
    p_cons.add_argument("--aliases", default="")
    p_cons.add_argument("--dry-run", action="store_true", default=False)

    p_ver = add_cmd("verify_note", aliases=("verify-note",), help_txt="Stamp `last_verified_at` freshness verification on a note.")
    p_ver.add_argument("--path", required=True)
    p_ver.add_argument("--review-after-days", type=int, default=0)
    p_ver.add_argument("--verified-at", default="")
    p_ver.add_argument("--audit-summary", default="")
    p_ver.add_argument("--flagged-claims", default="")

    p_stale = add_cmd("list_stale", aliases=("list-stale", "stale"), help_txt="List curated `02_knowledge/` notes past their review cadence.")
    p_stale.add_argument("--as-of", default="")
    p_stale.add_argument("--due-soon-days", type=int, default=14)

    p_up = add_cmd("upload_asset", aliases=("upload-asset",), help_txt="Validate and store a base64 PNG/JPEG/WEBP/GIF asset in `03_resources/assets/`.")
    p_up.add_argument("--filename", default="diagram.png")
    p_up.add_argument("--data-base64", required=True)
    p_up.add_argument("--alt-text", default="")

    p_trash = add_cmd("trash", help_txt="Soft-delete a note into `wiki/trash/` as pure Markdown.")
    p_trash.add_argument("--path", required=True)

    add_cmd("list_trash", aliases=("list-trash",), help_txt="List restorable notes in `wiki/trash/`.")

    p_rest = add_cmd("restore", help_txt="Restore a soft-deleted note from `wiki/trash/`.")
    p_rest.add_argument("--trash-id", "--path", dest="trash_id", required=True)

    add_cmd("graph", help_txt="Export direct wikilinks, 2-hop ontology edges, and orphan statistics.")
    add_cmd("reindex", help_txt="Rebuild SQLite FTS5 + link index from `wiki/` Markdown files.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    ns = parser.parse_args(argv)
    params = vars(ns).copy()
    subcommand = str(params.pop("subcommand"))
    wiki_dir = params.pop("wiki_dir", None)
    state_dir = params.pop("state_dir", None)
    actor = str(params.pop("actor", "companion"))
    confirm_user_edit = bool(params.pop("confirm_user_edit", False))

    try:
        for file_key, target_key in (("content_file", "content"), ("outputs_file", "outputs_json"), ("proposed_file", "proposed_content")):
            if params.get(file_key):
                params[target_key] = _read_optional_file(params.pop(file_key))
            else:
                params.pop(file_key, None)
    except OSError as exc:
        err_obj = _finalize_response(ACTION_ALIASES.get(subcommand, subcommand), {"ok": False, "error": str(exc), "violations": [str(exc)]})
        print(json.dumps(err_obj, ensure_ascii=False))
        return 1

    result = execute_wiki_action(subcommand, wiki_dir=wiki_dir, state_dir=state_dir, actor=actor, confirm_user_edit=confirm_user_edit, **params)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
