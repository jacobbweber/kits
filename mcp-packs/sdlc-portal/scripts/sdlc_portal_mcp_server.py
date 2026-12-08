#!/usr/bin/env python3
"""Coordinator & Antigravity MCP App Server (`sdlc-portal`) for the Guided SDLC Doc Portal."""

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

from portal_adapters import PortalStateStore, WorkspaceDocsAdapter  # noqa: E402
from portal_mcp_runtime import McpAuditLog, ResourceSpec, StdlibMcpServer, ToolSpec  # noqa: E402
from portal_models import find_section_index, serialize_schemas  # noqa: E402
from portal_policy import (  # noqa: E402
    build_spike_fact_options,
    build_starter_draft_options,
    compute_stage_gate_audit,
)

SERVER_NAME = "sdlc-portal-mcp"
SERVER_VERSION = "1.3.1"
APP_URI = "ui://sdlc-portal/app.html"
GUIDE_URI = "sdlc-portal://guide"
DEFAULT_UI_HTML = SCRIPTS_DIR.parent / "ui" / "portal.html"
DEFAULT_TEMPLATES_DIR = SCRIPTS_DIR.parent / "templates"

_FALLBACK_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>SDLC Doc Portal</title></head>
<body><p>SDLC Doc Portal UI bundle not found. Run <code>python3 ui/build_ui.py</code>.</p></body></html>
"""

HANDSHAKE_INSTRUCTIONS = (
    "Guided SDLC Doc Portal MCP App (`open_sdlc_portal`). Slices governed project Markdown docs into calm, "
    "section-by-section views with live GFM/Mermaid SVG rendering, 3-Option Adopt/Append/Tweak AI cards "
    "(`sdlc_post_guidance_card`), project scaffolding (`sdlc_scaffold_project`), and a 4-point Stage-Gate check "
    "(`sdlc_stage_gate_check`)."
)

PORTAL_GUIDE_MD = """# Guided SDLC Doc Portal — Operational Guide (`sdlc-portal://guide`)

## 1. Purpose & Source-of-Truth Rule
- Plain Git-tracked Markdown files (`AGENTS.md`, `docs/product.md`, `docs/architecture.md`, `docs/features/00-backlog.md`, `docs/features/FXX-<slug>/{feature-overview,engineering-design}.md`) remain 100% the source of truth.
- The Portal slices each file by its governed `##` headings and reads/writes `docs/.sdlc-reviews.json` (`v1.2`) for interactive 3-option AI guidance cards.

## 2. Core Agent Workflows
1. **Open / Focus the Side-Pane UI:** Call `open_sdlc_portal(project_path="/abs/path/to/repo", doc_path="...", section_heading="...")`.
2. **Bootstrap a New Repo:** Call `sdlc_scaffold_project(project_path="/abs/path/to/repo", project_name="...", first_feature_slug="...")` (idempotent; never overwrites existing files).
3. **Post 3-Option AI Cards (`sdlc_post_guidance_card`):**
   - `card_type="draft"` (`mode="replace"`): Propose 3 scoped starters (`Minimal v1 (Recommended)`, `Standard`, `Strict`) for blank or rough sections instead of dumping walls of unreviewed prose.
   - `card_type="review"` (`mode="replace"`): Flag scope gaps, `[OPEN]` questions, Stage 1-3 implementation leaks, or Stage 4 boundary leaks with 3 concrete options + 1 `recommended: true`.
   - `card_type="spike_fact"` (`mode="append"`): After a terminal/API/SDK spike, post an `append`-mode card to `docs/architecture.md` -> `Verified External System Facts`.
4. **Verify Stage 5 Readiness:** Call `sdlc_stage_gate_check(project_path="/abs/path/to/repo")` before generating implementation code.
"""


def _read_ann() -> dict[str, bool]:
    return {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def _write_ann() -> dict[str, bool]:
    return {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def build_sdlc_portal_mcp_server(
    *,
    mode: str = "standard",
    state_dir: str | Path | None = None,
    templates_dir: str | Path | None = None,
    ui_html_path: str | Path | None = None,
) -> StdlibMcpServer:
    resolved_state = (
        Path(state_dir).expanduser().resolve()
        if state_dir
        else Path(os.environ.get("SDLC_PORTAL_STATE_DIR") or (Path.home() / ".gemini" / "state" / "sdlc-portal")).resolve()
    )
    resolved_templates = Path(templates_dir).expanduser().resolve() if templates_dir else DEFAULT_TEMPLATES_DIR
    env_html = os.environ.get("SDLC_PORTAL_UI_HTML", "").strip()
    html_file = Path(ui_html_path or env_html or DEFAULT_UI_HTML).expanduser().resolve()

    state_store = PortalStateStore(resolved_state)
    docs_adapter = WorkspaceDocsAdapter(resolved_templates)
    audit = McpAuditLog(resolved_state / "mcp-audit.jsonl")

    def _read_portal_html() -> str:
        if html_file.is_file():
            return html_file.read_text(encoding="utf-8")
        return _FALLBACK_HTML

    def _assemble_ui_payload(
        project_root: Path | None,
        *,
        focus_doc_path: str = "",
        focus_section: str = "",
        expand_card_id: str = "",
        show_stage_gate: bool = False,
        browse_dir: Path | None = None,
        show_picker: bool = False,
        toast: str = "",
    ) -> dict[str, Any]:
        st = state_store.load()
        ws_root = Path(st["workspace_root"]).resolve() if st.get("workspace_root") else None
        schemas_dict = serialize_schemas()
        browser_info = docs_adapter.browse_directory(browse_dir or project_root or ws_root, workspace_root=ws_root)

        if project_root is None:
            return {
                "ok": True,
                "has_project": False,
                "initialized": False,
                "project_path": "",
                "project_name": "",
                "workspace_root": st.get("workspace_root") or "",
                "theme": st.get("theme") or "dark-slate",
                "recent_projects": st["recent_projects"],
                "browser": browser_info,
                "show_picker": True,
                "schemas": schemas_dict,
                "docs": [],
                "cards": [],
                "audit": {"all_passed": False, "blocker_count": 0, "checks": []},
                "_content_text": "Opened Guided SDLC Doc Portal (select or initialize a project folder in the Side Pane).",
            }

        snap = docs_adapter.inspect_project(project_root)
        st = state_store.remember_project(project_root) if snap["dir_exists"] else state_store.load()
        if browse_dir is None:
            browser_info = docs_adapter.browse_directory(project_root, workspace_root=ws_root)
        audit_res = (
            compute_stage_gate_audit(snap["docs"], snap["cards"])
            if snap["initialized"]
            else {"all_passed": False, "blocker_count": 0, "checks": []}
        )

        focus_doc_idx = 0
        focus_sec_idx = 0
        norm_doc = focus_doc_path.replace("\\", "/").strip()
        if snap["docs"]:
            if norm_doc:
                for idx, d in enumerate(snap["docs"]):
                    if d["path"] == norm_doc or d["id"] == norm_doc.lower():
                        focus_doc_idx = idx
                        break
            elif len(snap["docs"]) > 1:
                focus_doc_idx = 1  # Default to Stage 1 `docs/product.md`
            if focus_section:
                focus_sec_idx = find_section_index(snap["docs"][focus_doc_idx]["schema"], focus_section)

        if not snap["initialized"]:
            summary_txt = (
                f"Opened SDLC Doc Portal bound to `{snap['project_path']}` (governed SDLC docs not initialized yet). "
                "Click 'Initialize Guided SDLC Docs' in the Side Pane or select a subfolder."
            )
        else:
            cur_doc = snap["docs"][focus_doc_idx]
            gate_str = "READY" if audit_res["all_passed"] else f"{audit_res['blocker_count']} gate item(s) open"
            summary_txt = (
                f"Opened SDLC Doc Portal on `{snap['project_path']}` "
                f"({len(snap['docs'])} docs, {len(snap['cards'])} open AI card(s), Stage 5 Gate: {gate_str}). "
                f"Focused: `{cur_doc['path']}`."
            )

        return {
            "ok": True,
            "has_project": True,
            "dir_exists": snap["dir_exists"],
            "initialized": snap["initialized"],
            "project_path": snap["project_path"],
            "project_name": snap["project_name"],
            "workspace_root": st.get("workspace_root") or snap["project_path"],
            "theme": st.get("theme") or "dark-slate",
            "recent_projects": st["recent_projects"],
            "browser": browser_info,
            "show_picker": show_picker,
            "schemas": schemas_dict,
            "docs": snap["docs"],
            "cards": snap["cards"],
            "audit": audit_res,
            "focus_doc_idx": focus_doc_idx,
            "focus_sec_idx": focus_sec_idx,
            "expand_card_id": expand_card_id,
            "show_stage_gate": show_stage_gate,
            "toast": toast,
            "_content_text": summary_txt,
        }

    def _handle_guide(_args: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, "guide": PORTAL_GUIDE_MD, "_content_text": PORTAL_GUIDE_MD}

    def _handle_open_portal(args: dict[str, Any]) -> dict[str, Any]:
        req_proj = str(args.get("project_path") or "").strip()
        req_doc = str(args.get("doc_path") or "").strip()
        req_sec = str(args.get("section_heading") or "").strip()
        show_gate = bool(args.get("show_stage_gate", False))
        p_root = state_store.resolve_project_path(req_proj)
        return _assemble_ui_payload(p_root, focus_doc_path=req_doc, focus_section=req_sec, show_stage_gate=show_gate)

    def _handle_scaffold_project(args: dict[str, Any]) -> dict[str, Any]:
        req_proj = str(args.get("project_path") or "").strip()
        if not req_proj:
            raise ValueError("`project_path` is required to scaffold governed SDLC docs.")
        p_root = Path(req_proj).expanduser().resolve()
        res = docs_adapter.scaffold_project(
            p_root,
            project_name=str(args.get("project_name") or "").strip(),
            first_feature_slug=str(args.get("first_feature_slug") or "first-feature").strip(),
        )
        state_store.remember_project(p_root)
        summary = (
            f"Scaffolded Guided SDLC docs in `{res['project_path']}` "
            f"(created {len(res['created'])} file(s), preserved {len(res['skipped'])} existing file(s))."
        )
        return {"ok": True, **res, "_content_text": summary}

    def _handle_post_card(args: dict[str, Any]) -> dict[str, Any]:
        req_proj = str(args.get("project_path") or "").strip()
        p_root = state_store.resolve_project_path(req_proj)
        if p_root is None or not p_root.is_dir():
            raise ValueError("Valid `project_path` is required to post an AI guidance card.")
        saved = docs_adapter.upsert_card(
            p_root,
            {
                "id": args.get("card_id") or "",
                "card_type": args.get("card_type") or "review",
                "doc_path": args.get("doc_path") or "",
                "section_heading": args.get("section_heading") or "",
                "kind": args.get("kind") or "",
                "title": args.get("title") or "",
                "message": args.get("message") or "",
                "options": args.get("options") or [],
            },
        )
        state_store.remember_project(p_root)
        summary = (
            f"Posted `{saved['card_type']}` card `{saved['id']}` (3 options) onto "
            f"`{saved['doc_path']} › ## {saved['section_heading']}`."
        )
        return {"ok": True, "card": saved, "project_path": str(p_root), "_content_text": summary}

    def _handle_stage_gate(args: dict[str, Any]) -> dict[str, Any]:
        req_proj = str(args.get("project_path") or "").strip()
        p_root = state_store.resolve_project_path(req_proj)
        if p_root is None or not docs_adapter.is_initialized_project(p_root):
            raise ValueError("Target `project_path` does not contain initialized Guided SDLC docs yet.")
        snap = docs_adapter.inspect_project(p_root)
        audit_res = compute_stage_gate_audit(snap["docs"], snap["cards"])
        verdict = (
            "PASSED — Ready for Stage 5 Implementation"
            if audit_res["all_passed"]
            else f"BLOCKED — {audit_res['blocker_count']} item(s) require resolution before Stage 5 coding"
        )
        lines = [f"Stage-Gate Readiness Check for `{snap['project_path']}`: **{verdict}**"]
        for chk in audit_res["checks"]:
            status_lbl = "PASS" if chk["passed"] else f"OPEN ({len(chk['items'])})"
            lines.append(f"- {chk['name']}: `{status_lbl}`")
        return {
            "ok": True,
            "project_path": snap["project_path"],
            **audit_res,
            "_content_text": "\n".join(lines),
        }

    def _handle_ui_action(args: dict[str, Any]) -> dict[str, Any]:
        action = str(args.get("action") or "load_project").strip().lower()
        req_proj = str(args.get("project_path") or "").strip()
        p_root = state_store.resolve_project_path(req_proj)

        if action == "set_theme":
            state_store.set_theme(str(args.get("theme") or "dark-slate"))
            return _assemble_ui_payload(
                p_root,
                focus_doc_path=str(args.get("doc_path") or ""),
                focus_section=str(args.get("section_heading") or ""),
            )

        if action == "load_project":
            return _assemble_ui_payload(
                p_root,
                focus_doc_path=str(args.get("doc_path") or ""),
                focus_section=str(args.get("section_heading") or ""),
            )

        if action == "browse_dir":
            b_raw = str(args.get("browse_path") or "").strip()
            b_dir = Path(b_raw).expanduser().resolve() if b_raw else p_root
            return _assemble_ui_payload(
                p_root,
                focus_doc_path=str(args.get("doc_path") or ""),
                focus_section=str(args.get("section_heading") or ""),
                browse_dir=b_dir,
                show_picker=True,
            )

        if action == "scaffold_project":
            if not req_proj and p_root is None:
                raise ValueError("Enter a project directory path to initialize.")
            target = Path(req_proj).expanduser().resolve() if req_proj else p_root
            assert target is not None
            docs_adapter.scaffold_project(
                target,
                project_name=str(args.get("project_name") or target.name),
                first_feature_slug=str(args.get("first_feature_slug") or "first-feature"),
            )
            state_store.remember_project(target)
            return _assemble_ui_payload(target, focus_doc_path="docs/product.md", toast="Initialized Docs ✓")

        if p_root is None or not p_root.is_dir():
            raise ValueError("No active project directory found on disk.")

        if action == "save_section":
            doc_path = str(args.get("doc_path") or "").strip()
            sec_heading = str(args.get("section_heading") or "").strip()
            content = str(args.get("content") or "")
            write_mode = str(args.get("mode") or "replace").strip().lower()
            docs_adapter.write_section(
                p_root,
                doc_path=doc_path,
                section_heading=sec_heading,
                content=content,
                mode=write_mode,
            )
            return _assemble_ui_payload(p_root, focus_doc_path=doc_path, focus_section=sec_heading, toast="Saved ✓")

        if action == "adopt_option":
            card_id = str(args.get("card_id") or "").strip()
            opt_idx = int(args.get("option_index") or 0)
            tweak_only = bool(args.get("tweak_only", False))
            cards = docs_adapter.load_open_cards(p_root)
            card = next((c for c in cards if c["id"] == card_id), None)
            if card is None:
                raise ValueError(f"Guidance card `{card_id}` not found or already resolved.")
            options = card["options"]
            if opt_idx < 0 or opt_idx >= len(options):
                raise ValueError(f"Invalid option index `{opt_idx}`.")
            chosen = options[opt_idx]
            docs_adapter.write_section(
                p_root,
                doc_path=card["doc_path"],
                section_heading=card["section_heading"],
                content=chosen["proposed_markdown"],
                mode=chosen["mode"],
            )
            if not tweak_only:
                docs_adapter.resolve_card(p_root, card_id)
            toast_msg = "Loaded in Edit" if tweak_only else ("Appended ✓" if chosen["mode"] == "append" else "Adopted ✓")
            return _assemble_ui_payload(
                p_root,
                focus_doc_path=card["doc_path"],
                focus_section=card["section_heading"],
                expand_card_id=card_id if tweak_only else "",
                toast=toast_msg,
            )

        if action == "dismiss_card":
            card_id = str(args.get("card_id") or "").strip()
            docs_adapter.resolve_card(p_root, card_id)
            return _assemble_ui_payload(
                p_root,
                focus_doc_path=str(args.get("doc_path") or ""),
                focus_section=str(args.get("section_heading") or ""),
                toast="Dismissed",
            )

        if action == "add_feature":
            res = docs_adapter.add_feature_slice(
                p_root,
                slug=str(args.get("slug") or ""),
                title=str(args.get("title") or ""),
            )
            return _assemble_ui_payload(p_root, focus_doc_path=res["overview_path"], toast=f"Added {res['feature_code']} ✓")

        if action == "propose_starters":
            doc_path = str(args.get("doc_path") or "").strip()
            sec_heading = str(args.get("section_heading") or "").strip()
            rough_idea = str(args.get("rough_idea") or "").strip()
            schema_key, _ = docs_adapter.infer_schema_for_doc_path(doc_path)
            sec_idx = find_section_index(schema_key, sec_heading)
            opts = build_starter_draft_options(schema_key, sec_idx, rough_idea)
            saved = docs_adapter.upsert_card(
                p_root,
                {
                    "card_type": "draft",
                    "doc_path": doc_path,
                    "section_heading": sec_heading,
                    "kind": "Starter Drafts",
                    "title": f'3 Scoped Starters for "{rough_idea[:42]}"' if rough_idea else f"3 Scoped Starters for {sec_heading}",
                    "message": "Choose a scope to adopt onto disk immediately, or click Tweak to customize in Edit mode.",
                    "options": opts,
                },
            )
            return _assemble_ui_payload(
                p_root,
                focus_doc_path=doc_path,
                focus_section=sec_heading,
                expand_card_id=saved["id"],
            )

        if action == "capture_spike_fact":
            raw_fact = str(args.get("raw_fact") or "").strip()
            opts = build_spike_fact_options(raw_fact)
            headline = raw_fact[:54] + ("..." if len(raw_fact) > 54 else "") if raw_fact else "External System Quirk"
            saved = docs_adapter.upsert_card(
                p_root,
                {
                    "card_type": "spike_fact",
                    "doc_path": "docs/architecture.md",
                    "section_heading": "Verified External System Facts",
                    "kind": "Spike Fact",
                    "title": f"Verified Spike: {headline}",
                    "message": "Non-destructive append mode: adopting appends cleanly onto Verified External System Facts on disk.",
                    "options": opts,
                },
            )
            return _assemble_ui_payload(
                p_root,
                focus_doc_path="docs/architecture.md",
                focus_section="Verified External System Facts",
                expand_card_id=saved["id"],
            )

        if action == "stage_gate_check":
            return _assemble_ui_payload(
                p_root,
                focus_doc_path=str(args.get("doc_path") or ""),
                focus_section=str(args.get("section_heading") or ""),
                show_stage_gate=True,
            )

        raise ValueError(f"Unsupported `sdlc_ui_action`: `{action}`.")

    pane_meta: dict[str, Any] = {
        "ui": {
            "resourceUri": APP_URI,
            "visibility": ["model", "app"],
        },
        "com.google.antigravity/ui": {
            "entrypoints": [
                {"type": "aux_pane", "title": "SDLC Doc Portal"},
            ]
        },
    }

    tools = [
        ToolSpec(
            name="get_sdlc_portal_guide",
            tier="read",
            description="Return the `sdlc-portal://guide` operational instructions covering governed `##` sections, 3-Option AI cards, and the 4-point Stage-Gate check.",
            input_schema={"type": "object", "properties": {}, "additionalProperties": False},
            annotations=_read_ann(),
            handler=_handle_guide,
        ),
        ToolSpec(
            name="open_sdlc_portal",
            tier="read",
            description="Open or update the Guided SDLC Doc Portal UI in the Antigravity Side Pane or Full-Page view for `project_path`, optionally jumping directly to a specific `doc_path` and `section_heading`.",
            input_schema={
                "type": "object",
                "properties": {
                    "project_path": {
                        "type": "string",
                        "description": "Optional absolute path to the project repository root (defaults to the most recently active SDLC project).",
                    },
                    "doc_path": {
                        "type": "string",
                        "description": "Optional relative governed doc path to focus (e.g. 'docs/product.md' or 'docs/features/F01-health/engineering-design.md').",
                    },
                    "section_heading": {
                        "type": "string",
                        "description": "Optional `##` section heading to focus immediately (e.g. '1. Core / Policy Rules').",
                    },
                    "show_stage_gate": {
                        "type": "boolean",
                        "description": "Optional flag to open the 4-point Stage-Gate Readiness report immediately.",
                    },
                },
                "additionalProperties": False,
            },
            annotations=_read_ann(),
            handler=_handle_open_portal,
            meta=pane_meta,
        ),
        ToolSpec(
            name="sdlc_scaffold_project",
            tier="standard",
            description="Idempotently initialize governed Stage 1-4 SDLC Markdown templates (`AGENTS.md`, `docs/product.md`, `docs/architecture.md`, `docs/features/00-backlog.md`, `F01-<slug>/`, and `docs/.sdlc-reviews.json`) inside `project_path` without overwriting existing files.",
            input_schema={
                "type": "object",
                "properties": {
                    "project_path": {"type": "string", "description": "Absolute path to the target project root directory."},
                    "project_name": {"type": "string", "description": "Optional human-readable project name."},
                    "first_feature_slug": {
                        "type": "string",
                        "description": "Optional kebab-case slug for `F01-<slug>` (default: 'first-feature').",
                    },
                },
                "required": ["project_path"],
                "additionalProperties": False,
            },
            annotations=_write_ann(),
            handler=_handle_scaffold_project,
        ),
        ToolSpec(
            name="sdlc_post_guidance_card",
            tier="standard",
            description="Post a validated 3-Option + `(Recommended)` AI guidance card (`draft`, `review`, or append-mode `spike_fact`) anchored to `(doc_path, section_heading)` in `<project_path>/docs/.sdlc-reviews.json` for 1-click Adopt/Append/Tweak in the Portal UI.",
            input_schema={
                "type": "object",
                "properties": {
                    "project_path": {"type": "string", "description": "Absolute path to the project root directory."},
                    "card_type": {
                        "type": "string",
                        "enum": ["draft", "review", "spike_fact"],
                        "description": "'draft' (3 scoped starters), 'review' (gap/leak/decision audit), or 'spike_fact' (append proven external quirk).",
                    },
                    "doc_path": {
                        "type": "string",
                        "description": "Relative governed Markdown path (e.g. 'docs/architecture.md' or 'docs/features/F01-slug/engineering-design.md').",
                    },
                    "section_heading": {
                        "type": "string",
                        "description": "Target `##` section heading (e.g. 'Verified External System Facts' or '1. Core / Policy Rules').",
                    },
                    "kind": {"type": "string", "description": "Short 2-3 word badge (e.g. 'Scope Gap', 'Starter Drafts', 'Spike Fact')."},
                    "title": {"type": "string", "description": "Concise 5-10 word card headline."},
                    "message": {"type": "string", "description": "1-2 sentence explanation of the finding, draft context, or spike discovery."},
                    "card_id": {"type": "string", "description": "Optional stable card ID (upserts if matching ID exists)."},
                    "options": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "description": "Exactly 3 concrete options, with Option 1 typically marked `recommended: true`.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "label": {"type": "string"},
                                "recommended": {"type": "boolean"},
                                "rationale": {"type": "string"},
                                "mode": {"type": "string", "enum": ["replace", "append"]},
                                "proposed_markdown": {"type": "string"},
                            },
                            "required": ["label", "recommended", "rationale", "proposed_markdown"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["project_path", "card_type", "doc_path", "section_heading", "title", "message", "options"],
                "additionalProperties": False,
            },
            annotations=_write_ann(),
            handler=_handle_post_card,
        ),
        ToolSpec(
            name="sdlc_stage_gate_check",
            tier="read",
            description="Run the deterministic 4-point Stage 5 Implementation Gate across `project_path` (0 empty sections, 0 `[OPEN]` questions, 0 Stage 1-3 code/SDK leaks, 0 open review blockers).",
            input_schema={
                "type": "object",
                "properties": {
                    "project_path": {"type": "string", "description": "Absolute path to the project root directory."},
                },
                "additionalProperties": False,
            },
            annotations=_read_ann(),
            handler=_handle_stage_gate,
        ),
        ToolSpec(
            name="sdlc_ui_action",
            tier="standard",
            description="App-only UI callback saving section edits, adopting/appending 3-option cards, adding features, scaffolding docs, and running stage-gate checks.",
            input_schema={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": [
                            "load_project",
                            "browse_dir",
                            "set_theme",
                            "scaffold_project",
                            "save_section",
                            "adopt_option",
                            "dismiss_card",
                            "add_feature",
                            "propose_starters",
                            "capture_spike_fact",
                            "stage_gate_check",
                        ],
                    },
                    "project_path": {"type": "string"},
                    "browse_path": {"type": "string"},
                    "theme": {"type": "string", "enum": ["dark-slate", "midnight-blue", "paper-on-dark"]},
                    "project_name": {"type": "string"},
                    "first_feature_slug": {"type": "string"},
                    "doc_path": {"type": "string"},
                    "section_heading": {"type": "string"},
                    "content": {"type": "string"},
                    "mode": {"type": "string", "enum": ["replace", "append"]},
                    "card_id": {"type": "string"},
                    "option_index": {"type": "integer"},
                    "tweak_only": {"type": "boolean"},
                    "slug": {"type": "string"},
                    "title": {"type": "string"},
                    "rough_idea": {"type": "string"},
                    "raw_fact": {"type": "string"},
                },
                "required": ["action"],
                "additionalProperties": False,
            },
            annotations=_write_ann(),
            handler=_handle_ui_action,
            meta={"ui": {"visibility": ["app"]}},
        ),
    ]

    resources = [
        ResourceSpec(
            uri=GUIDE_URI,
            name="SDLC Doc Portal Guide",
            title="Guided SDLC Doc Portal Operational Guide",
            description="Governed `##` headings, 3-Option card contract (`draft`, `review`, `spike_fact`), and 4-point Stage-Gate rules.",
            mime_type="text/markdown",
            reader=lambda: PORTAL_GUIDE_MD,
        ),
        ResourceSpec(
            uri=APP_URI,
            name="SDLC Doc Portal App",
            title="Guided SDLC Doc Portal",
            description="Grounded Minimalist Side-Pane & Full-Page SDLC Project Builder UI.",
            mime_type="text/html;profile=mcp-app",
            reader=_read_portal_html,
            meta={"ui": {"prefersBorder": False}},
        ),
    ]

    def _on_roots_updated(root_paths: list[str]) -> None:
        for raw_p in root_paths:
            cand = Path(raw_p).expanduser()
            if cand.is_dir():
                state_store.sync_workspace_root(cand.resolve())
                break

    return StdlibMcpServer(
        name=SERVER_NAME,
        title="Guided SDLC Doc Portal",
        version=SERVER_VERSION,
        instructions=HANDSHAKE_INSTRUCTIONS,
        mode=mode,
        guide_uri=GUIDE_URI,
        tools=tools,
        resources=resources,
        audit=audit,
        on_roots_updated=_on_roots_updated,
    )


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run the Guided SDLC Doc Portal MCP App server over stdio.")
    ap.add_argument("--mode", default="standard", choices=["read_only", "standard", "full"])
    ap.add_argument("--state-dir", default="", help="Persistent state directory (e.g. ${PLUGIN_DATA}).")
    ap.add_argument("--templates-dir", default="", help="Optional path to governed Markdown templates.")
    ap.add_argument("--ui-html", default="", help="Optional path to built portal.html bundle.")
    args = ap.parse_args(argv)

    server = build_sdlc_portal_mcp_server(
        mode=args.mode,
        state_dir=args.state_dir or None,
        templates_dir=args.templates_dir or None,
        ui_html_path=args.ui_html or None,
    )
    return server.serve_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
