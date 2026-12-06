#!/usr/bin/env python3
"""Read-only Antigravity MCP App server (`wiki-ui-mcp`) for browsing & reading Knowledge Wiki 3.0."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from wiki_engine import WikiEngine  # noqa: E402
from wiki_frontmatter import resolve_wiki_and_state_dirs  # noqa: E402
from wiki_mcp_runtime import (  # noqa: E402
    McpAuditLog,
    ResourceSpec,
    StdlibMcpServer,
    ToolSpec,
)
from wiki_search import build_wiki_directory_tree, list_notes, search_notes  # noqa: E402

SERVER_NAME = "wiki-ui-mcp"
SERVER_VERSION = "1.0.0"
APP_URI = "ui://knowledge-wiki/explorer.html"
GUIDE_URI = "wiki-ui://guide"
DEFAULT_UI_HTML = SCRIPTS_DIR.parent / "ui" / "explorer.html"
INITIAL_BODY_CHAR_LIMIT = 400_000

_FALLBACK_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Knowledge Wiki</title></head>
<body><p>Knowledge Wiki UI bundle not yet built. Run <code>python3 ui/build_ui.py</code>.</p></body></html>
"""

HANDSHAKE_INSTRUCTIONS = (
    "Read-only Knowledge Wiki Explorer MCP App (`open_wiki`). Opens an interactive folder tree, search bar, "
    "and Markdown reader in the Antigravity Side Panel or Full-Page view."
)


def _read_only_ann() -> dict[str, bool]:
    return {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }


def _first_markdown_path_in_tree(nodes: list[dict[str, Any]]) -> str | None:
    for node in nodes:
        if node.get("kind") == "file" and not node.get("is_asset") and str(node.get("rel_path") or "").endswith(".md"):
            return str(node["rel_path"])
        if node.get("kind") == "folder":
            found = _first_markdown_path_in_tree(node.get("children") or [])
            if found:
                return found
    return None


def _pick_default_landing_path(wk: WikiEngine, tree_nodes: list[dict[str, Any]]) -> str | None:
    knowledge_notes = list_notes(wk, folder="02_knowledge", limit=200)
    for note in knowledge_notes:
        if str(note.get("document_type") or "").lower() == "hub" or str(note.get("template") or "") == "concept-map-system-hub":
            return str(note["rel_path"])
    if knowledge_notes:
        return str(knowledge_notes[0]["rel_path"])
    return _first_markdown_path_in_tree(tree_nodes)


def build_wiki_ui_mcp_server(
    *,
    wiki_dir: str | Path | None = None,
    state_dir: str | Path | None = None,
    ui_html_path: str | Path | None = None,
) -> StdlibMcpServer:
    """Build the read-only Knowledge Wiki MCP App server (`open_wiki` + app-only `wiki_ui_fetch`)."""
    w_root, s_root = resolve_wiki_and_state_dirs(wiki_dir=wiki_dir, state_dir=state_dir)
    html_file = Path(ui_html_path).expanduser().resolve() if ui_html_path else DEFAULT_UI_HTML
    audit = McpAuditLog(s_root / "mcp-ui-audit.jsonl")

    def _read_explorer_html() -> str:
        if html_file.is_file():
            return html_file.read_text(encoding="utf-8")
        return _FALLBACK_HTML

    def _handle_open_wiki(args: dict[str, Any]) -> dict[str, Any]:
        req_path = str(args.get("path") or "").strip()
        req_query = str(args.get("query") or "").strip()
        wk = WikiEngine(wiki_dir=w_root, state_dir=s_root)
        try:
            wk.ensure_synced_index()
            tree_res = build_wiki_directory_tree(wk, include_archive=True, include_system=True)
            hits: list[dict[str, Any]] = []
            if req_query:
                hits = search_notes(wk, req_query, limit=25, include_archive=False, include_ontology_bridges=True)

            target_path = req_path
            if not target_path and hits:
                target_path = str(hits[0]["rel_path"])
            if not target_path:
                target_path = _pick_default_landing_path(wk, tree_res.get("tree") or []) or ""

            selected_note: dict[str, Any] | None = None
            if target_path:
                read_res = wk.read_note_for_ui(target_path, max_body_chars=INITIAL_BODY_CHAR_LIMIT)
                if read_res.get("ok"):
                    selected_note = read_res
                elif req_path:
                    return {
                        "ok": False,
                        "error": str(read_res.get("error") or f"Wiki note `{req_path}` not found."),
                        "_content_text": str(read_res.get("error") or f"Wiki note `{req_path}` not found."),
                    }

            sel_summary = (
                f"Viewing `{selected_note['path']}` ({selected_note.get('title') or ''})."
                if selected_note
                else "Warehouse is currently empty."
            )
            q_summary = f" Query `{req_query}` matched {len(hits)} note(s)." if req_query else ""
            text_summary = (
                f"Opened Knowledge Wiki Explorer ({tree_res.get('total_files', 0)} file(s), "
                f"{tree_res.get('active_note_count', 0)} active note(s)). {sel_summary}{q_summary}"
            )
            return {
                "ok": True,
                "tree": tree_res.get("tree") or [],
                "total_files": int(tree_res.get("total_files") or 0),
                "active_note_count": int(tree_res.get("active_note_count") or 0),
                "initial_query": req_query,
                "hits": hits,
                "selected_note": selected_note,
                "_content_text": text_summary,
            }
        finally:
            wk.close()

    def _handle_ui_fetch(args: dict[str, Any]) -> dict[str, Any]:
        subaction = str(args.get("subaction") or "").strip().lower()
        wk = WikiEngine(wiki_dir=w_root, state_dir=s_root)
        try:
            if subaction == "tree":
                inc_arch = bool(args.get("include_archive", True))
                res = build_wiki_directory_tree(wk, include_archive=inc_arch, include_system=True)
                return {
                    "ok": True,
                    "subaction": "tree",
                    "tree": res.get("tree") or [],
                    "total_files": int(res.get("total_files") or 0),
                    "active_note_count": int(res.get("active_note_count") or 0),
                    "_content_text": str(res.get("summary") or "Loaded Wiki directory tree."),
                }
            if subaction == "read":
                target = str(args.get("path") or "").strip()
                note = wk.read_note_for_ui(target)
                if not note.get("ok"):
                    err = str(note.get("error") or f"Wiki note `{target}` not found.")
                    return {"ok": False, "subaction": "read", "error": err, "_content_text": err}
                label = f"# {note.get('title')}\n\n{note.get('body', '')}" if not note.get("is_asset") else f"Asset `{note.get('path')}` ({note.get('size_bytes')} bytes)"
                return {**note, "subaction": "read", "_content_text": label}
            if subaction == "search":
                query = str(args.get("query") or "").strip()
                inc_arch = bool(args.get("include_archive", False))
                limit = max(1, min(int(args.get("limit") or 30), 100))
                wk.ensure_synced_index()
                hits = search_notes(wk, query, limit=limit, include_archive=inc_arch, include_ontology_bridges=True) if query else []
                summary = f"Wiki UI search `{query}`: {len(hits)} hit(s)."
                return {
                    "ok": True,
                    "subaction": "search",
                    "query": query,
                    "hits": hits,
                    "_content_text": summary,
                }
            err = f"Unsupported `wiki_ui_fetch` subaction `{subaction}`. Expected `tree`, `read`, or `search`."
            return {"ok": False, "error": err, "_content_text": err}
        finally:
            wk.close()

    open_meta: dict[str, Any] = {
        "ui": {
            "resourceUri": APP_URI,
            "visibility": ["model", "app"],
        },
        "com.google.antigravity/ui": {
            "entrypoints": [
                {"type": "aux_pane", "title": "Knowledge Wiki"},
                {"type": "global", "title": "Knowledge Wiki"},
            ]
        },
    }

    tools = [
        ToolSpec(
            name="open_wiki",
            tier="read",
            description="Open the interactive Knowledge Wiki Explorer UI in the Side Panel or Full-Page view, optionally jumping to a specific note `path` or running an initial search `query`.",
            input_schema={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Optional relative Wiki note path or stem to open immediately (e.g. '02_knowledge/architecture/system-hub.md' or 'system-hub').",
                    },
                    "query": {
                        "type": "string",
                        "description": "Optional search query to pre-populate in the Explorer sidebar.",
                    },
                },
                "additionalProperties": False,
            },
            annotations=_read_only_ann(),
            handler=_handle_open_wiki,
            meta=open_meta,
        ),
        ToolSpec(
            name="wiki_ui_fetch",
            tier="read",
            description="App-only UI data helper fetching directory `tree`, note `read` content, or `search` results for the Knowledge Wiki Explorer view.",
            input_schema={
                "type": "object",
                "properties": {
                    "subaction": {
                        "type": "string",
                        "enum": ["tree", "read", "search"],
                        "description": "UI data action (`tree`, `read`, or `search`).",
                    },
                    "path": {
                        "type": "string",
                        "description": "Note relative path or stem for `subaction='read'` (supports optional `#section` anchor).",
                    },
                    "query": {
                        "type": "string",
                        "description": "Search query for `subaction='search'`.",
                    },
                    "include_archive": {
                        "type": "boolean",
                        "description": "Include `04_archive/` notes in `tree` or `search` results.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum search hits to return (default 30, max 100).",
                    },
                },
                "required": ["subaction"],
                "additionalProperties": False,
            },
            annotations=_read_only_ann(),
            handler=_handle_ui_fetch,
            meta={"ui": {"visibility": ["app"]}},
        ),
    ]

    resources = [
        ResourceSpec(
            uri=APP_URI,
            name="Knowledge Wiki Explorer",
            title="Knowledge Wiki",
            description="Self-contained MCP App HTML UI for browsing, searching, and reading Knowledge Wiki 3.0 notes.",
            mime_type="text/html;profile=mcp-app",
            reader=_read_explorer_html,
            meta={"ui": {"prefersBorder": False}},
        ),
        ResourceSpec(
            uri=GUIDE_URI,
            name="Knowledge Wiki UI Guide",
            title="Knowledge Wiki UI Guide",
            description="Overview of the read-only Knowledge Wiki MCP App server.",
            mime_type="text/markdown",
            reader=lambda: "# Knowledge Wiki UI Server\n\nCall `open_wiki` to launch the interactive Explorer panel.",
        ),
    ]

    return StdlibMcpServer(
        name=SERVER_NAME,
        title="Knowledge Wiki",
        version=SERVER_VERSION,
        instructions=HANDSHAKE_INSTRUCTIONS,
        mode="read_only",
        guide_uri=GUIDE_URI,
        tools=tools,
        resources=resources,
        prompts=[],
        audit=audit,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Knowledge Wiki MCP App UI server (stdio or Streamable HTTP).")
    parser.add_argument("--wiki-dir", default=os.environ.get("COMPANION_WIKI_DIR"), help="Wiki Markdown root directory.")
    parser.add_argument("--state-dir", default=os.environ.get("COMPANION_WIKI_STATE_DIR"), help="Rebuildable SQLite state directory.")
    parser.add_argument("--ui-html", default=os.environ.get("WIKI_UI_APP_HTML"), help="Optional override path to explorer.html.")
    parser.add_argument("--http", action="store_true", help="Serve Streamable HTTP on /mcp instead of stdio.")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind address (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8795, help="HTTP port (default: 8795).")
    parser.add_argument("--token", default="", help="Explicit Bearer token required on HTTP requests.")
    parser.add_argument("--token-env", default="", help="Environment variable holding optional HTTP Bearer token.")
    parser.add_argument(
        "--trust-loopback-and-tailscale",
        action="store_true",
        help="Accept HTTP requests from loopback (127.0.0.0/8, ::1) and Tailscale (100.64.0.0/10, fd7a:115c:a1e0::/48).",
    )
    parser.add_argument("--allowed-host", action="append", default=[], help="Additional allowed Host[:port] values.")
    args = parser.parse_args(argv)

    tok = (args.token or (os.environ.get(args.token_env, "") if args.token_env else "") or "").strip()
    server = build_wiki_ui_mcp_server(
        wiki_dir=args.wiki_dir,
        state_dir=args.state_dir,
        ui_html_path=args.ui_html,
    )
    if args.http:
        httpd = server.create_http_server(
            host=args.host,
            port=args.port,
            bearer_token=tok,
            allowed_hosts=tuple(args.allowed_host or ()),
            trust_loopback_and_tailscale=bool(args.trust_loopback_and_tailscale),
        )
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            httpd.server_close()
        return 0
    return server.serve_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
