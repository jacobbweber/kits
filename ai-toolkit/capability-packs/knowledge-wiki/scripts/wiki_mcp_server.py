#!/usr/bin/env python3
"""Self-Documenting MCP Server (`wiki-mcp`) wrapping the Co-Owned Knowledge Wiki 3.0 engine."""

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

from wiki_frontmatter import REFERENCES_DIR, resolve_wiki_and_state_dirs  # noqa: E402
from wiki_manage import execute_wiki_action  # noqa: E402
from wiki_mcp_runtime import (  # noqa: E402
    MODE_TIERS,
    ConfirmationError,
    ConfirmationStore,
    McpAuditLog,
    PromptSpec,
    ResourceSpec,
    StdlibMcpServer,
    ToolSpec,
)

SERVER_NAME = "wiki-mcp"
SERVER_VERSION = "1.0.0"
GUIDE_URI = "wiki://guide"
TEMPLATES_URI = "wiki://templates"
AUTHORITY_URI = "wiki://tag-authority"

HANDSHAKE_INSTRUCTIONS = (
    "Knowledge Wiki 3.0 manages the co-owned 4-folder Markdown warehouse (01_inbox..04_archive). "
    "Read resource wiki://guide (or call get_wiki_guide) first. Destructive tools require two-step confirmation."
)

MODE_SUMMARY: dict[str, str] = {
    "read_only": "Read-only: search, read notes/templates/tag-authority, inspect overlaps, browse tree/graph/stale notes, and preview diffs. No mutations are enabled.",
    "standard": "Standard: all read tools plus inbox staging, deliberate multi-step curation (validate_curation -> commit_curation), governed note updates, freshness verification, and asset/template management. Destructive tools (trash, revert_curation) are omitted.",
    "full": "Full: everything in Standard plus destructive/rollback tools (wiki_trash_note, wiki_revert_curation), each gated behind a 2-step single-use confirmation_token.",
}


def render_wiki_guide(mode: str, tool_names: Sequence[str], ttl_seconds: int) -> str:
    """Render the progressive-disclosure operational runbook for `wiki://guide` and `get_wiki_guide`."""
    return f"""# Knowledge Wiki 3.0 — AI Agent Operational Guide (`wiki-mcp`)

## 1. Warehouse Model & Core Laws
- **4-Folder Pure Markdown Warehouse**: `01_inbox/` (staging), `02_knowledge/` (governed domain notes, max depth `02_knowledge/<domain>[/<topic>]/<slug>.md`), `03_resources/` (`templates/`, `assets/`, `tag-authority.md`), and `04_archive/` (never-delete revision & inbox lineage).
- **One-Door Inbox Rule**: New Companion notes MUST be staged in `01_inbox/` first (`wiki_capture_inbox`), never written directly as brand-new files in `02_knowledge/`.
- **Deliberate 4-Step Curation (`inspect -> read -> validate -> commit`)**:
  1. Call `wiki_inspect_graduation` on staged `01_inbox/<note>.md` to obtain `curation_id`, `required_reads`, `ontology_bridges`, and `recommended_templates`.
  2. Call `wiki_read` on **every** path in `required_reads` (and any existing `02_knowledge/` note you plan to merge into). Skipping reads fails validation mechanically.
  3. Call `wiki_validate_curation` (`CREATE_NEW`, `MERGE_AND_REFINE`, `SPLIT_MULTI`, or `KEEP_SEPARATE`). Fix any returned `violations` (missing template `## <Section>`, unfilled `TODO`/`${{PLACEHOLDER}}`, missing `[[wikilink]]` when domain already has notes, or `>25%` word shrinkage on merge).
  4. If `requires_confirm_user_edit` is `true` (`author: user` note), show `diff.unified_diff` to the human and wait for explicit approval before calling `wiki_commit_curation(..., confirm_user_edit=True)`.
- **DomainMOC Hub Rule**: Once a domain reaches `>=3` notes, curate a `concept-map-system-hub` MOC note indexing the domain.

## 2. Active Mode: `{mode}`
{MODE_SUMMARY.get(mode, "")}
Enabled tools ({len(tool_names)}): {", ".join(tool_names)}.
Read `wiki://templates` for the 12 governed templates and `wiki://tag-authority` for canonical `ontology` bridge slugs.

## 3. Destructive Tools: Two-Step Confirmation (`full` mode only)
`wiki_trash_note` and `wiki_revert_curation` never mutate state on the first call:
1. Call without `confirmation_token` -> returns `status: "confirmation_required"`, an impact `summary`, and a single-use `confirmation_token` valid for `{ttl_seconds}` seconds.
2. Present `summary` to the human and obtain explicit agreement.
3. Re-call with the **exact** same arguments plus `confirmation_token`.
"""


def _ann(*, read: bool = False, destructive: bool = False, idempotent: bool = False) -> dict[str, bool]:
    return {
        "readOnlyHint": read,
        "destructiveHint": False if read else destructive,
        "idempotentHint": idempotent or read,
        "openWorldHint": False,
    }


def _obj_schema(props: dict[str, Any], required: Sequence[str] = ()) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "object", "properties": props, "additionalProperties": False}
    if required:
        schema["required"] = list(required)
    return schema


def build_wiki_mcp_server(
    *,
    wiki_dir: str | Path | None = None,
    state_dir: str | Path | None = None,
    mode: str = "standard",
    confirm_ttl: int = 120,
) -> StdlibMcpServer:
    """Construct a configured `StdlibMcpServer` over `(wiki_dir, state_dir)`."""
    w_root, s_root = resolve_wiki_and_state_dirs(wiki_dir=wiki_dir, state_dir=state_dir)
    confirms = ConfirmationStore(ttl_seconds=float(confirm_ttl))
    audit = McpAuditLog(s_root / "mcp-audit.jsonl")

    def run_wk(action: str, **kw: Any) -> dict[str, Any]:
        return execute_wiki_action(action, wiki_dir=w_root, state_dir=s_root, **kw)

    holder: dict[str, StdlibMcpServer] = {}

    def _guide_str() -> str:
        srv = holder.get("server")
        names = srv.active_tool_names if srv else []
        return render_wiki_guide(mode, names, confirm_ttl)

    def _templates_str() -> str:
        ref = REFERENCES_DIR / "curation-and-templates.md"
        base_doc = ref.read_text(encoding="utf-8") if ref.is_file() else ""
        live = run_wk("list_templates")
        return base_doc + "\n\n## Live Warehouse Templates\n" + str(live.get("summary") or "")

    def _authority_str() -> str:
        res = run_wk("tag_authority")
        return str(res.get("raw") or res.get("summary") or "")

    def _two_step_destructive(
        tool_name: str,
        args: dict[str, Any],
        summary_builder: Any,
        executor: Any,
    ) -> dict[str, Any]:
        tok = str(args.get("confirmation_token") or "").strip()
        if not tok:
            ok_pre, preview_or_err = summary_builder()
            if not ok_pre:
                return preview_or_err
            issued = confirms.issue(tool_name, args)
            return {
                "ok": True,
                "action": tool_name,
                "status": "confirmation_required",
                "summary": preview_or_err,
                "confirmation_token": issued,
                "expires_in_seconds": confirm_ttl,
            }
        try:
            confirms.consume(tok, tool_name, args)
        except ConfirmationError as exc:
            return {"ok": False, "action": tool_name, "error": str(exc), "violations": [str(exc)]}
        return executor()

    tools: list[ToolSpec] = [
        ToolSpec(
            name="get_wiki_guide",
            tier="read",
            description="Return the Knowledge Wiki 3.0 operational guide, active mode permissions, curation workflow, and confirmation rules. Call this first if your client cannot read resource `wiki://guide`.",
            input_schema=_obj_schema({}),
            annotations=_ann(read=True),
            handler=lambda _a: {"ok": True, "action": "get_wiki_guide", "mode": mode, "guide": _guide_str()},
        ),
        ToolSpec(
            name="wiki_search",
            tier="read",
            description="Search the Knowledge Wiki using hybrid SQLite FTS5, stem/n-gram RRF, structured YAML filters (`tag:vllm`, `domain:homelab`, `has:rack_unit`, `stale:true`), and 2-hop ontology bridges across domains.",
            input_schema=_obj_schema(
                {
                    "query": {"type": "string", "description": "Search keywords and/or `key:value` / `#tag` frontmatter filters."},
                    "limit": {"type": "integer", "description": "Max hits to return (default 12).", "default": 12},
                    "include_archive": {"type": "boolean", "description": "Include `04_archive/` snapshots.", "default": False},
                    "include_ontology_bridges": {"type": "boolean", "description": "Include 2-hop cross-domain ontology bridges.", "default": True},
                },
                required=("query",),
            ),
            annotations=_ann(read=True),
            handler=lambda a: run_wk(
                "search",
                query=str(a.get("query") or ""),
                limit=int(a.get("limit") or 12),
                include_archive=bool(a.get("include_archive", False)),
                include_ontology_bridges=bool(a.get("include_ontology_bridges", True)),
            ),
        ),
        ToolSpec(
            name="wiki_read",
            tier="read",
            description="Read a Wiki note by relative path (`02_knowledge/infra/gpu-node-spec.md`) or stem (`gpu-node-spec`), returning frontmatter, body, `content_hash`, backlinks, staleness, and recording read telemetry for active curation gates.",
            input_schema=_obj_schema({"path": {"type": "string", "description": "Relative note path or note stem."}}, required=("path",)),
            annotations=_ann(read=True),
            handler=lambda a: run_wk("read", path=str(a.get("path") or "")),
        ),
        ToolSpec(
            name="wiki_browse",
            tier="read",
            description="Inspect Wiki structure and governance metadata without mutating files. Subactions: `list`, `tree` (directory tree + YAML facets), `graph` (wikilinks, ontology edges, orphans), `list_templates`, `read_template`, `tag_authority`, `list_stale`, `curation_history`, `list_trash`.",
            input_schema=_obj_schema(
                {
                    "subaction": {
                        "type": "string",
                        "enum": ["list", "tree", "graph", "list_templates", "read_template", "tag_authority", "list_stale", "curation_history", "list_trash"],
                        "description": "Read-only inspection subaction.",
                    },
                    "folder": {"type": "string", "description": "Optional folder filter for `list` (e.g. `01_inbox`, `02_knowledge/homelab`)."},
                    "template": {"type": "string", "description": "Template slug when `subaction='read_template'`."},
                    "limit": {"type": "integer", "description": "Max items for `list` or `curation_history`.", "default": 40},
                },
                required=("subaction",),
            ),
            annotations=_ann(read=True),
            handler=lambda a: run_wk(
                str(a.get("subaction") or "list"),
                folder=str(a.get("folder") or ""),
                template=str(a.get("template") or ""),
                limit=int(a.get("limit") or 40),
            ),
        ),
        ToolSpec(
            name="wiki_inspect_graduation",
            tier="read",
            description="Step 1 of Deliberate Curation: audit staged `01_inbox/` note(s) for overlapping `02_knowledge/` notes (`required_reads`), 2-hop ontology bridges, recommended templates, and MOC hub opportunities. Opens a `curation_id` session.",
            input_schema=_obj_schema({"path": {"type": "string", "description": "Inbox note path (e.g. `01_inbox/my-note.md`) or comma-separated paths; omit to audit all staged inbox notes."}}),
            annotations=_ann(read=True),
            handler=lambda a: run_wk("inspect_graduation", path=str(a.get("path") or "")),
        ),
        ToolSpec(
            name="wiki_diff",
            tier="read",
            description="Compute unified and side-by-side Markdown diffs for a note's `04_archive/` lineage (`path`), a validated curation preview (`curation_id`), or an unsaved draft (`path` + `proposed_content`). Does not satisfy the mandatory `wiki_read` gate.",
            input_schema=_obj_schema(
                {
                    "path": {"type": "string", "description": "Target note path or stem."},
                    "compare_to": {"type": "string", "description": "Optional explicit archive path to diff against."},
                    "curation_id": {"type": "string", "description": "Validated curation session ID to preview."},
                    "proposed_content": {"type": "string", "description": "Optional draft Markdown to diff against on-disk `path`."},
                }
            ),
            annotations=_ann(read=True),
            handler=lambda a: run_wk(
                "diff",
                path=str(a.get("path") or ""),
                compare_to=str(a.get("compare_to") or ""),
                curation_id=str(a.get("curation_id") or ""),
                proposed_content=str(a.get("proposed_content") or ""),
            ),
        ),
        ToolSpec(
            name="wiki_capture_inbox",
            tier="standard",
            description="Stage a new raw or template-structured note into `01_inbox/` (One-Door Inbox Policy). Automatically scrubs secrets, heals ontology synonyms, and picks a recommended governed template if `template` is omitted.",
            input_schema=_obj_schema(
                {
                    "title": {"type": "string", "description": "Human-readable note title."},
                    "content": {"type": "string", "description": "Markdown body content."},
                    "summary": {"type": "string", "description": "Optional >=20-char executive summary."},
                    "template": {"type": "string", "description": "Optional governed template slug (e.g. `homelab-host-spec`, `adr-decision`, `sop-runbook`)."},
                    "domain": {"type": "string", "description": "Target domain hint (e.g. `homelab`, `software-dev`)."},
                    "tags": {"type": "string", "description": "Comma-separated kebab-case tags."},
                    "ontology": {"type": "string", "description": "Comma-separated canonical ontology bridge concepts."},
                    "slug": {"type": "string", "description": "Optional filename slug inside `01_inbox/`."},
                },
                required=("title", "content"),
            ),
            annotations=_ann(read=False, destructive=False, idempotent=False),
            handler=lambda a: run_wk(
                "capture_inbox",
                title=str(a.get("title") or ""),
                content=str(a.get("content") or ""),
                summary=str(a.get("summary") or ""),
                template=str(a.get("template") or ""),
                domain=str(a.get("domain") or ""),
                tags=a.get("tags"),
                ontology=a.get("ontology"),
                slug=str(a.get("slug") or ""),
            ),
        ),
        ToolSpec(
            name="wiki_validate_curation",
            tier="standard",
            description="Step 3 of Deliberate Curation: mechanically validate a curation plan (`CREATE_NEW`, `MERGE_AND_REFINE`, `SPLIT_MULTI`, `KEEP_SEPARATE`) against mandatory `wiki_read` checks, template `required_sections`, zero placeholders, anti-orphan `[[wikilinks]]`, and anti-loss guards. Returns unified `diff` preview and `requires_confirm_user_edit`.",
            input_schema=_obj_schema(
                {
                    "curation_id": {"type": "string", "description": "Session ID from `wiki_inspect_graduation`."},
                    "strategy": {"type": "string", "enum": ["CREATE_NEW", "MERGE_AND_REFINE", "SPLIT_MULTI", "KEEP_SEPARATE"]},
                    "outputs": {
                        "type": "array",
                        "description": "Curated target note object(s) (`path`, `title`, `summary`, `template`, `tags`, `ontology`, `content`).",
                        "items": {"type": "object"},
                    },
                    "rationale": {"type": "string", "description": "Required (>=20 chars) when `strategy='KEEP_SEPARATE'`."},
                    "allow_condense": {"type": "boolean", "description": "Permit >25% word reduction on intentional condensation.", "default": False},
                },
                required=("curation_id", "strategy", "outputs"),
            ),
            annotations=_ann(read=False, destructive=False, idempotent=True),
            handler=lambda a: run_wk(
                "validate_curation",
                curation_id=str(a.get("curation_id") or ""),
                strategy=str(a.get("strategy") or "CREATE_NEW"),
                outputs=a.get("outputs"),
                rationale=str(a.get("rationale") or ""),
                allow_condense=bool(a.get("allow_condense", False)),
            ),
        ),
        ToolSpec(
            name="wiki_commit_curation",
            tier="standard",
            description="Step 4 of Deliberate Curation: commit a validated `curation_id` into `02_knowledge/`, archiving `01_inbox/` origins and prior revisions into `04_archive/` and repointing `[[wikilinks]]`. If `requires_confirm_user_edit` was true (`author: user`), show the diff to the human first and set `confirm_user_edit=true` only after approval.",
            input_schema=_obj_schema(
                {
                    "curation_id": {"type": "string", "description": "Validated curation session ID."},
                    "confirm_user_edit": {"type": "boolean", "description": "Set true ONLY after human approves modifying an `author: user` note.", "default": False},
                },
                required=("curation_id",),
            ),
            annotations=_ann(read=False, destructive=False, idempotent=False),
            handler=lambda a: run_wk(
                "commit_curation",
                curation_id=str(a.get("curation_id") or ""),
                confirm_user_edit=bool(a.get("confirm_user_edit", False)),
            ),
        ),
        ToolSpec(
            name="wiki_maintain",
            tier="standard",
            description="Run governed non-destructive Wiki maintenance: `save` (update an existing note with `expected_hash`), `verify_note` (stamp freshness), `save_template`, `create_proxy_note`, `upload_asset`, `consolidate_ontology`, `restore` (from `trash/`), or `reindex`.",
            input_schema=_obj_schema(
                {
                    "subaction": {
                        "type": "string",
                        "enum": ["save", "verify_note", "save_template", "create_proxy_note", "upload_asset", "consolidate_ontology", "restore", "reindex"],
                    },
                    "path": {"type": "string", "description": "Target note or asset path."},
                    "expected_hash": {"type": "string", "description": "Optimistic concurrency hash from `wiki_read` when updating via `save`."},
                    "title": {"type": "string"},
                    "summary": {"type": "string"},
                    "template": {"type": "string"},
                    "tags": {"type": "string"},
                    "ontology": {"type": "string"},
                    "content": {"type": "string"},
                    "required_sections": {"type": "string", "description": "Comma-separated required headings for `save_template`."},
                    "aliases": {"type": "string", "description": "Alias rules (`old -> canonical`) for `consolidate_ontology`."},
                    "dry_run": {"type": "boolean", "default": False},
                    "audit_summary": {"type": "string", "description": "Verification note for `verify_note`."},
                    "filename": {"type": "string"},
                    "data_base64": {"type": "string"},
                    "trash_id": {"type": "string", "description": "Trash filename or original path for `restore`."},
                    "confirm_user_edit": {"type": "boolean", "default": False},
                },
                required=("subaction",),
            ),
            annotations=_ann(read=False, destructive=False, idempotent=False),
            handler=lambda a: run_wk(
                str(a.get("subaction") or "reindex"),
                confirm_user_edit=bool(a.get("confirm_user_edit", False)),
                **{k: v for k, v in a.items() if k not in ("subaction", "confirm_user_edit") and v is not None},
            ),
        ),
        ToolSpec(
            name="wiki_trash_note",
            tier="destructive",
            description="Soft-delete a note into `wiki/trash/` (`full` mode only). Requires two-step confirmation: call once without `confirmation_token` to preview, obtain human agreement, then call again with exact arguments and `confirmation_token`.",
            input_schema=_obj_schema(
                {
                    "path": {"type": "string", "description": "Relative note path to move to `trash/`."},
                    "confirmation_token": {"type": "string", "description": "Single-use token from step 1 after human confirmation."},
                },
                required=("path",),
            ),
            annotations=_ann(read=False, destructive=True, idempotent=False),
            handler=lambda a: _two_step_destructive(
                "wiki_trash_note",
                a,
                lambda: (
                    (True, f"Move note `{rd['path']}` (`{rd['title']}`, author=`{rd['author']}`) to undoable `wiki/trash/`.")
                    if (rd := run_wk("read", path=str(a.get("path") or ""))).get("ok")
                    else (False, rd)
                ),
                lambda: run_wk("trash", path=str(a.get("path") or ""), confirm_user_edit=True),
            ),
        ),
        ToolSpec(
            name="wiki_revert_curation",
            tier="destructive",
            description="Roll back a committed curation transaction (`ctx_...`) by re-staging `01_inbox/` origins and restoring prior `02_knowledge/` revisions (`full` mode only). Requires two-step `confirmation_token` after human approval.",
            input_schema=_obj_schema(
                {
                    "tx_id": {"type": "string", "description": "Transaction ID (`ctx_...`) from `curation_history`."},
                    "confirmation_token": {"type": "string", "description": "Single-use token from step 1 after human confirmation."},
                },
                required=("tx_id",),
            ),
            annotations=_ann(read=False, destructive=True, idempotent=False),
            handler=lambda a: _two_step_destructive(
                "wiki_revert_curation",
                a,
                lambda: (
                    True,
                    f"Revert curation transaction `{a.get('tx_id')}`: archive current output(s) to `04_archive/reverted/`, restore prior `02_knowledge/` revision(s), and re-stage `01_inbox/` note(s).",
                ),
                lambda: run_wk("revert_curation", tx_id=str(a.get("tx_id") or ""), confirm_user_edit=True),
            ),
        ),
    ]

    resources: list[ResourceSpec] = [
        ResourceSpec(
            uri=GUIDE_URI,
            name="wiki_guide",
            title="Knowledge Wiki 3.0 Guide for AI Agents",
            description="Warehouse model, active mode permissions, 4-step curation rules, and 2-step confirmation protocol.",
            mime_type="text/markdown",
            reader=_guide_str,
        ),
        ResourceSpec(
            uri=TEMPLATES_URI,
            name="wiki_templates",
            title="Governed Wiki Templates & Required Sections",
            description="The 12 built-in governed templates, custom templates, YAML schema, and curation strategies.",
            mime_type="text/markdown",
            reader=_templates_str,
        ),
        ResourceSpec(
            uri=AUTHORITY_URI,
            name="wiki_tag_authority",
            title="Tag & Canonical Ontology Authority",
            description="Approved domains, tags, canonical 2-hop ontology concepts, and synonym aliases.",
            mime_type="text/markdown",
            reader=_authority_str,
        ),
    ]

    prompts: list[PromptSpec] = [
        PromptSpec(
            name="wiki_overview",
            title="Knowledge Wiki overview",
            description="How Knowledge Wiki 3.0 works and how to curate notes safely.",
            arguments=[],
            renderer=lambda _a: _guide_str(),
        ),
        PromptSpec(
            name="curate_inbox_note",
            title="Curate a staged inbox note",
            description="Step-by-step instructions to graduate an `01_inbox/` note into `02_knowledge/`.",
            arguments=[{"name": "inbox_path", "description": "Path inside `01_inbox/` (e.g. `01_inbox/my-note.md`).", "required": True}],
            renderer=lambda a: (
                f"Curate `{a.get('inbox_path', '01_inbox/<note>.md')}` into `02_knowledge/`:\n"
                "1. Call `wiki_inspect_graduation` for that `path`.\n"
                "2. Call `wiki_read` on every note in `required_reads` and read `wiki://templates` if needed.\n"
                "3. Synthesize complete governed sections (zero `TODO` placeholders) and call `wiki_validate_curation`.\n"
                "4. If `requires_confirm_user_edit` is true, show `diff.unified_diff` to the human and wait for approval.\n"
                "5. Call `wiki_commit_curation` and report the resulting path and transaction ID."
            ),
        ),
        PromptSpec(
            name="inventory_homelab_host",
            title="Inventory a homelab host into the Wiki",
            description="Audit a host's hardware, network, LLM/Docker services, and curate a `homelab-host-spec` note.",
            arguments=[{"name": "hostname", "description": "Target host name or SSH alias.", "required": True}],
            renderer=lambda a: (
                f"Inventory homelab host `{a.get('hostname', '<host>')}` into `02_knowledge/homelab/`:\n"
                "1. Call `wiki_search(query='domain:homelab')` first to inspect existing host specs and `homelab-network-matrix`.\n"
                "2. Audit hardware, OS/kernel, memory/GPU pools, storage, network/Tailscale IPs, Docker containers, and services (never copy raw secrets).\n"
                "3. Stage via `wiki_capture_inbox` with `template='homelab-host-spec'`, then run `wiki_inspect_graduation` -> `wiki_validate_curation` (linking `[[homelab-hub]]` & `[[homelab-network-matrix]]`) -> `wiki_commit_curation`."
            ),
        ),
    ]

    server = StdlibMcpServer(
        name=SERVER_NAME,
        title="Knowledge Wiki 3.0",
        version=SERVER_VERSION,
        instructions=HANDSHAKE_INSTRUCTIONS,
        mode=mode,
        guide_uri=GUIDE_URI,
        tools=tools,
        resources=resources,
        prompts=prompts,
        audit=audit,
        confirm_ttl=confirm_ttl,
    )
    holder["server"] = server
    return server


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wiki_mcp_server.py", description="Self-Documenting MCP Server (`wiki-mcp`) for Knowledge Wiki 3.0.")
    parser.add_argument("--wiki-dir", default=None, help="Override Markdown `wiki/` root directory.")
    parser.add_argument("--state-dir", default=None, help="Override `.state/knowledge-wiki/` directory.")
    parser.add_argument("--mode", default=os.environ.get("WIKI_MCP_MODE", "standard"), choices=sorted(MODE_TIERS), help="Capability tier (`read_only`, `standard`, `full`).")
    parser.add_argument("--http", action="store_true", help="Serve Streamable HTTP on `/mcp` instead of stdio.")
    parser.add_argument("--host", default=os.environ.get("WIKI_MCP_HOST", "127.0.0.1"), help="Bind host for `--http` (default `127.0.0.1`).")
    parser.add_argument("--port", type=int, default=int(os.environ.get("WIKI_MCP_PORT", "8795")), help="Bind port for `--http` (default `8795`).")
    parser.add_argument("--token-env", default="WIKI_MCP_TOKEN", help="Environment variable holding optional HTTP Bearer token.")
    parser.add_argument("--allowed-hosts", default=os.environ.get("WIKI_MCP_ALLOWED_HOSTS", ""), help="Comma-separated extra `Host` headers allowed on `--http`.")
    args = parser.parse_args(argv)

    srv = build_wiki_mcp_server(wiki_dir=args.wiki_dir, state_dir=args.state_dir, mode=args.mode)
    if args.http:
        tok = os.environ.get(args.token_env, "") if args.token_env else ""
        extra = tuple(h.strip() for h in str(args.allowed_hosts).split(",") if h.strip())
        httpd = srv.create_http_server(host=args.host, port=args.port, bearer_token=tok, allowed_hosts=extra)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            httpd.server_close()
        return 0
    return srv.serve_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
