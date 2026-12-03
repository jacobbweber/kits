#!/usr/bin/env python3
"""5-Rule Self-Documenting MCP Server (`memory-mcp` v2) for Companion Soul, Memory & Check-Ins."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from memory_engine import MemoryEngine  # noqa: E402
from memory_markdown import (  # noqa: E402
    render_archive_markdown,
    render_memory_markdown,
    render_soul_markdown,
    strip_mem_comments,
)
from memory_mcp_runtime import (  # noqa: E402
    MODE_TIERS,
    SUPPORTED_PROTOCOLS,
    ConfirmationStore,
    McpAuditLog,
    ToolSpec,
    build_streamable_http_server,
    serve_stdio_loop,
)
from memory_schema import (  # noqa: E402
    VALID_ENTRY_TYPES,
    VALID_EPISODE_OUTCOMES,
    VALID_FACT_CATEGORIES,
    VALID_FOCUS_STATUSES,
    VALID_LESSON_KINDS,
    VALID_LIFECYCLE_ACTIONS,
    VALID_TONES,
    VALID_VOLATILITIES,
    resolve_memory_and_state_dirs,
    safe_bool,
    safe_int,
)

PACK_ID = "memory"
SERVER_NAME = "memory-mcp"
SERVER_TITLE = "Companion Soul, Memory & Check-In"
SERVER_VERSION = "2.0.0"
GUIDE_URI = "memory://guide"
SOUL_URI = "memory://soul"
CONTEXT_URI = "memory://context"
ARCHIVE_URI = "memory://archive"


def render_guide(mode: str, tool_names: Sequence[str], ttl: int = 120) -> str:
    tools_md = ", ".join(f"`{n}`" for n in tool_names)
    return (
        f"# {SERVER_TITLE} v2 — MCP Operational Guide (`{GUIDE_URI}`)\n\n"
        f"- **Active Permission Mode**: `{mode}`\n"
        f"- **Enabled Tools ({len(tool_names)})**: {tools_md}\n"
        f"- **Resources**: `{GUIDE_URI}`, `{SOUL_URI}` (`IDENTITY.md`), `{CONTEXT_URI}` (hot `MEMORY.md`, comment-stripped), `{ARCHIVE_URI}` (cold/historical `ARCHIVE.md`, comment-stripped)\n\n"
        "## 1. CoALA 5-Type Boundaries & `Wiki != Memory`\n"
        "1. **Soul (`memory_get_soul`, `soul_upsert_profile`, `soul_switch_or_tone`)**: Persona, `tone` (`concise` | `balanced` | `elaborate`), traits, and rules. Updates refresh `IDENTITY.md` and Turn-0 `soul_pulse.json`.\n"
        "2. **Fact (`memory_remember_fact`)**: Compact relational semantic facts (`<=600` chars). `profile` facts auto-pin; updated keys automatically `SUPERSEDE_AND_ARCHIVE` with `valid_from`..`valid_until` lineage.\n"
        "3. **Focus (`memory_upsert_focus`)**: Active goals, `next_step`, and `blocker` (`active` | `blocked` | `paused` | `done`).\n"
        "4. **Lesson (`memory_record_lesson`)**: Procedural guardrails, architectural heuristics, and rollback lessons (`<=600` chars).\n"
        "5. **Episode (`memory_log_episode`)**: Cross-session handoffs, milestones, decisions, and open threads (`<=600` chars).\n"
        "6. **Wiki != Memory**: Never store long-form host specs, runbooks, or ADRs (`>600` chars) here—use the `wiki` pack.\n\n"
        "## 2. Conflict Resolution, Salience & Lifecycle\n"
        "- **`OVERLAP_DETECTED` Soft Refusal**: If a new cross-key fact or lesson overlaps an active entry (`>=0.50`) or flips polarity/ports, inspect `candidates` and retry with `supersedes_id='<id>'` (to supersede) or `allow_overlap=true` (if both coexist).\n"
        "- **Dual-Tier Paging & `as_of` Queries**: Hot `MEMORY.md` stays `<=8,500` stripped chars via Petrov ACT-R salience (`durable`, `project`, `ephemeral`). Cooled and superseded entries remain searchable in `ARCHIVE.md` (`memory_search` supports `as_of`, `tags`, `include_cold`, `include_superseded`, `reinforce`).\n"
        "- **Non-Destructive Curation (`memory_curate_lifecycle`)**: Use `sweep`, `pin`, `unpin`, `set_volatility`, `archive` (cool active entry), `retire` (mark superseded), or `restore`.\n"
        f"- **Destructive Purges (`full` mode)**: `memory_forget_entry` and `soul_delete_profile` require a single-use `{ttl}s` `confirmation_token` after explicit human approval.\n"
    )


class MemoryMcpServer:
    """Pure-stdlib MCP server exposing v2 Soul, Bi-Temporal Memory, Episodes & Check-Ins."""

    def __init__(self, engine: MemoryEngine, mode: str = "standard") -> None:
        if mode not in MODE_TIERS:
            raise ValueError(f"Unsupported mode `{mode}`.")
        self.engine = engine
        self.mode = mode
        self.confirms = ConfirmationStore(ttl=120.0)
        self.audit = McpAuditLog(self.engine.state_dir / "mcp-audit.jsonl", read_only=(mode == "read_only"))
        self.tools = self._build_tools()

    def _read_soul_text(self) -> str:
        self.engine.ensure_initialized()
        if not self.engine.read_only and self.engine.identity_path.is_file():
            return self.engine.identity_path.read_text(encoding="utf-8")
        return render_soul_markdown(self.engine.get_soul()["soul"], is_active_identity=True)

    def _read_context_text(self) -> str:
        self.engine.ensure_initialized()
        if self.engine.memory_path.is_file():
            return strip_mem_comments(self.engine.memory_path.read_text(encoding="utf-8"))
        ctx = self.engine.get_context(include_done_focus=True, lesson_limit=15, episode_limit=5)
        return strip_mem_comments(render_memory_markdown(ctx["active_soul"], ctx["facts"], ctx["focus_items"], ctx["recent_lessons"], ctx["recent_episodes"]))

    def _read_archive_text(self) -> str:
        self.engine.ensure_initialized()
        if self.engine.archive_path.is_file():
            return strip_mem_comments(self.engine.archive_path.read_text(encoding="utf-8"))
        return strip_mem_comments(render_archive_markdown([], [], [], []))

    def _build_tools(self) -> dict[str, ToolSpec]:
        ro_ann = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
        wr_ann = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}
        ds_ann = {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False}
        specs: list[ToolSpec] = []

        def _names() -> list[str]:
            return [s.name for s in specs if s.tier in MODE_TIERS[self.mode]]

        specs.extend([
            ToolSpec(
                name="get_memory_guide",
                tier="read",
                description="Return the `memory://guide` v2 runbook covering 5-type CoALA boundaries, conflict resolution, salience paging, and check-ins.",
                input_schema={"type": "object", "properties": {}, "additionalProperties": False},
                annotations=ro_ann,
                handler=lambda _a: {"ok": True, "mode": self.mode, "guide": render_guide(self.mode, _names())},
            ),
            ToolSpec(
                name="memory_get_soul",
                tier="read",
                description="Read the active Companion Soul profile (`IDENTITY.md`) or a named `soul_id`, plus list all selectable souls.",
                input_schema={"type": "object", "properties": {"soul_id": {"type": "string", "description": "Optional soul slug (omit for active soul)."}}, "additionalProperties": False},
                annotations=ro_ann,
                handler=lambda a: self.engine.get_soul(soul_id=str(a.get("soul_id") or "")),
            ),
            ToolSpec(
                name="memory_get_context",
                tier="read",
                description="Read unified Companion Soul, hot User Facts, Active Focus, Lessons, and Session Episodes (supports point-in-time `as_of`).",
                input_schema={
                    "type": "object",
                    "properties": {
                        "include_done_focus": {"type": "boolean", "description": "Include completed focus items (default false)."},
                        "include_cold": {"type": "boolean", "description": "Include cooled `ARCHIVE.md` active items (default false)."},
                        "lesson_limit": {"type": "integer", "description": "Max recent lessons (default 8)."},
                        "episode_limit": {"type": "integer", "description": "Max recent episodes (default 5)."},
                        "as_of": {"type": "string", "description": "Optional ISO-8601 UTC timestamp/date for bi-temporal historical state."},
                    },
                    "additionalProperties": False,
                },
                annotations=ro_ann,
                handler=lambda a: self.engine.get_context(
                    include_done_focus=safe_bool(a.get("include_done_focus"), False),
                    include_cold=safe_bool(a.get("include_cold"), False),
                    lesson_limit=safe_int(a.get("lesson_limit"), 8),
                    episode_limit=safe_int(a.get("episode_limit"), 5),
                    as_of=str(a.get("as_of") or ""),
                ),
            ),
            ToolSpec(
                name="memory_search",
                tier="read",
                description="Hybrid FTS5 + trigram + synonym + Petrov salience search across Soul, Facts, Focus, Lessons, and Episodes (supports `as_of` and `tags`).",
                input_schema={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Keywords, identifier, or topic to search."},
                        "limit": {"type": "integer", "description": "Max results (1-30, default 10)."},
                        "entry_types": {"type": "array", "items": {"type": "string", "enum": ["soul", *VALID_ENTRY_TYPES]}, "description": "Optional entry type filter."},
                        "tags": {"type": "array", "items": {"type": "string"}, "description": "Optional tag filter."},
                        "include_cold": {"type": "boolean", "description": "Search cooled `ARCHIVE.md` active entries (default true)."},
                        "include_superseded": {"type": "boolean", "description": "Include superseded historical entries (default false)."},
                        "as_of": {"type": "string", "description": "Optional ISO-8601 UTC timestamp/date for point-in-time validity."},
                        "reinforce": {"type": "boolean", "description": "Boost access telemetry and auto-warm cooled hits (no-op in `read_only` mode)."},
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
                annotations=ro_ann,
                handler=lambda a: self.engine.search_memory(
                    query=str(a.get("query") or ""),
                    limit=safe_int(a.get("limit"), 10),
                    entry_types=a.get("entry_types") if isinstance(a.get("entry_types"), list) else None,
                    tags=a.get("tags") if isinstance(a.get("tags"), list) else None,
                    include_cold=safe_bool(a.get("include_cold"), True),
                    include_superseded=safe_bool(a.get("include_superseded"), False),
                    as_of=str(a.get("as_of") or ""),
                    reinforce=safe_bool(a.get("reinforce"), False),
                ),
            ),
            ToolSpec(
                name="memory_checkin_snapshot",
                tier="read",
                description="Pure read-only Executive Check-In snapshot (active priorities, blockers, soul/tone, recent lessons/episodes, and recommended next step).",
                input_schema={
                    "type": "object",
                    "properties": {"episode_limit": {"type": "integer", "description": "Max recent session episodes to include (default 3)."}},
                    "additionalProperties": False,
                },
                annotations=ro_ann,
                handler=lambda a: self.engine.checkin_snapshot(episode_limit=safe_int(a.get("episode_limit"), 3)),
            ),
            ToolSpec(
                name="soul_upsert_profile",
                tier="write",
                description="Create or update a selectable Companion Soul profile (`souls/<soul_id>.md`) with revision backup and live Turn-0 pulse sync.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "soul_id": {"type": "string", "description": "Kebab-case soul id (e.g. 'spark', 'architect')."},
                        "display_name": {"type": "string", "description": "Display name."},
                        "tone": {"type": "string", "enum": list(VALID_TONES), "description": "Communication tone."},
                        "ethos": {"type": "string", "description": "1-3 sentence core identity and partnership ethos (<=500 chars)."},
                        "traits": {"type": "array", "items": {"type": "string"}, "description": "Bullet list of traits."},
                        "rules": {"type": "array", "items": {"type": "string"}, "description": "Bullet list of operating commitments."},
                        "set_active": {"type": "boolean", "description": "Activate this profile in `IDENTITY.md` (default true)."},
                    },
                    "required": ["soul_id", "ethos"],
                    "additionalProperties": False,
                },
                annotations=wr_ann,
                handler=lambda a: self.engine.upsert_soul(
                    soul_id=str(a.get("soul_id") or ""), display_name=str(a.get("display_name") or ""),
                    tone=str(a.get("tone") or "balanced"), ethos=str(a.get("ethos") or ""),
                    traits=a.get("traits") if isinstance(a.get("traits"), list) else None,
                    rules=a.get("rules") if isinstance(a.get("rules"), list) else None,
                    set_active=safe_bool(a.get("set_active"), True),
                ),
            ),
            ToolSpec(
                name="soul_switch_or_tone",
                tier="write",
                description="Switch the active Companion Soul profile and/or update communication `tone` (`concise`, `balanced`, `elaborate`) immediately.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "soul_id": {"type": "string", "description": "Soul profile id to activate (omit to keep current soul)."},
                        "tone": {"type": "string", "enum": list(VALID_TONES), "description": "New tone setting."},
                    },
                    "additionalProperties": False,
                },
                annotations=wr_ann,
                handler=lambda a: self.engine.switch_or_tone(soul_id=str(a.get("soul_id") or ""), tone=str(a.get("tone") or "")),
            ),
            ToolSpec(
                name="memory_remember_fact",
                tier="write",
                description="Store or supersede a compact user fact (`<=600` chars) with anchor-safe conflict checks, volatility decay, and `ARCHIVE.md` lineage.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "category": {"type": "string", "enum": list(VALID_FACT_CATEGORIES), "description": "Fact category."},
                        "key": {"type": "string", "description": "Short snake_case key (e.g. 'user_name', 'pkg_tool')."},
                        "value": {"type": "string", "description": "Single-line concise fact value (<=600 chars; use `wiki` for long docs)."},
                        "volatility": {"type": "string", "enum": list(VALID_VOLATILITIES), "description": "Decay class (`durable` default, `project`, `ephemeral`)."},
                        "pinned": {"type": "boolean", "description": "Pin in hot `MEMORY.md` (defaults true for `profile`)."},
                        "tags": {"type": "array", "items": {"type": "string"}, "description": "2-5 topical search tags."},
                        "supersedes_id": {"type": "string", "description": "Optional prior `fact_id` to supersede and archive."},
                        "allow_overlap": {"type": "boolean", "description": "Set true when retrying an intentional overlap after `overlap_detected`."},
                    },
                    "required": ["key", "value"],
                    "additionalProperties": False,
                },
                annotations=wr_ann,
                handler=lambda a: self.engine.remember_fact(
                    category=str(a.get("category") or "preference"), key=str(a.get("key") or ""),
                    value=str(a.get("value") or ""), volatility=str(a.get("volatility") or "durable"),
                    pinned=a.get("pinned") if isinstance(a.get("pinned"), bool) else None,
                    tags=a.get("tags") if isinstance(a.get("tags"), list) else None,
                    supersedes_id=str(a.get("supersedes_id") or ""), allow_overlap=safe_bool(a.get("allow_overlap"), False),
                ),
            ),
            ToolSpec(
                name="memory_upsert_focus",
                tier="write",
                description="Create or update a working focus/priority item (`active`, `blocked`, `paused`, `done`) in `MEMORY.md` and Turn-0 pulse.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "description": "Short title of the goal or focus slice."},
                        "status": {"type": "string", "enum": list(VALID_FOCUS_STATUSES), "description": "Current status."},
                        "next_step": {"type": "string", "description": "Concrete next action."},
                        "blocker": {"type": "string", "description": "Current blocker, if any."},
                        "focus_id": {"type": "string", "description": "Existing `focus_id` to update (omit to derive from title)."},
                        "volatility": {"type": "string", "enum": list(VALID_VOLATILITIES), "description": "Decay class (default `project`)."},
                        "pinned": {"type": "boolean", "description": "Pin focus item in hot `MEMORY.md`."},
                        "tags": {"type": "array", "items": {"type": "string"}, "description": "Optional search tags."},
                    },
                    "required": ["title"],
                    "additionalProperties": False,
                },
                annotations=wr_ann,
                handler=lambda a: self.engine.upsert_focus(
                    title=str(a.get("title") or ""), status=str(a.get("status") or "active"),
                    next_step=str(a.get("next_step") or ""), blocker=str(a.get("blocker") or ""),
                    focus_id=str(a.get("focus_id") or ""), volatility=str(a.get("volatility") or "project"),
                    pinned=a.get("pinned") if isinstance(a.get("pinned"), bool) else None,
                    tags=a.get("tags") if isinstance(a.get("tags"), list) else None,
                ),
            ),
            ToolSpec(
                name="memory_record_lesson",
                tier="write",
                description="Record or supersede a concise operational/architectural lesson (`<=600` chars) with anchor-safe polarity/port conflict detection.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "kind": {"type": "string", "enum": list(VALID_LESSON_KINDS), "description": "Lesson category."},
                        "summary": {"type": "string", "description": "Plain-English lesson learned (<=600 chars)."},
                        "context": {"type": "string", "description": "Optional brief trigger/incident context."},
                        "volatility": {"type": "string", "enum": list(VALID_VOLATILITIES), "description": "Decay class (`durable` default)."},
                        "pinned": {"type": "boolean", "description": "Pin in hot `MEMORY.md`."},
                        "tags": {"type": "array", "items": {"type": "string"}, "description": "2-5 topical search tags."},
                        "supersedes_id": {"type": "string", "description": "Optional prior `lesson_id` to supersede and archive."},
                        "allow_overlap": {"type": "boolean", "description": "Set true when retrying an intentional overlap after `overlap_detected`."},
                    },
                    "required": ["summary"],
                    "additionalProperties": False,
                },
                annotations=wr_ann,
                handler=lambda a: self.engine.record_lesson(
                    kind=str(a.get("kind") or "lesson"), summary=str(a.get("summary") or ""),
                    context=str(a.get("context") or ""), volatility=str(a.get("volatility") or "durable"),
                    pinned=safe_bool(a.get("pinned"), False), tags=a.get("tags") if isinstance(a.get("tags"), list) else None,
                    supersedes_id=str(a.get("supersedes_id") or ""), allow_overlap=safe_bool(a.get("allow_overlap"), False),
                ),
            ),
            ToolSpec(
                name="memory_log_episode",
                tier="write",
                description="Log a cross-session Episode (`handoff`, `milestone`, `decision`, `open_thread`, `checkin`; `<=600` chars) with automatic paging to `ARCHIVE.md`.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "summary": {"type": "string", "description": "Concise session handoff, milestone, or decision summary (<=600 chars)."},
                        "outcome": {"type": "string", "enum": list(VALID_EPISODE_OUTCOMES), "description": "Episode kind (`handoff` default)."},
                        "next_step": {"type": "string", "description": "Optional next action or open thread for the next session."},
                        "volatility": {"type": "string", "enum": list(VALID_VOLATILITIES), "description": "Decay class (`project` default)."},
                        "pinned": {"type": "boolean", "description": "Pin episode in hot `MEMORY.md`."},
                        "tags": {"type": "array", "items": {"type": "string"}, "description": "Optional search tags."},
                        "supersedes_id": {"type": "string", "description": "Optional prior `episode_id` to supersede."},
                    },
                    "required": ["summary"],
                    "additionalProperties": False,
                },
                annotations=wr_ann,
                handler=lambda a: self.engine.log_episode(
                    summary=str(a.get("summary") or ""), outcome=str(a.get("outcome") or "handoff"),
                    next_step=str(a.get("next_step") or ""), volatility=str(a.get("volatility") or "project"),
                    pinned=safe_bool(a.get("pinned"), False), tags=a.get("tags") if isinstance(a.get("tags"), list) else None,
                    supersedes_id=str(a.get("supersedes_id") or ""),
                ),
            ),
            ToolSpec(
                name="memory_curate_lifecycle",
                tier="write",
                description="Manage non-destructive memory lifecycle: `sweep` salience caps, `pin`/`unpin`, `set_volatility`, `archive` (cool), `retire` (supersede), or `restore`.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": list(VALID_LIFECYCLE_ACTIONS), "description": "Lifecycle operation to perform."},
                        "entry_type": {"type": "string", "enum": list(VALID_ENTRY_TYPES), "description": "Target entry type (omit for `sweep`)."},
                        "entry_id": {"type": "string", "description": "Target entry ID (or `category:key` for facts)."},
                        "volatility": {"type": "string", "enum": list(VALID_VOLATILITIES), "description": "Required when `action='set_volatility'`."},
                    },
                    "required": ["action"],
                    "additionalProperties": False,
                },
                annotations=wr_ann,
                handler=lambda a: self.engine.curate_lifecycle(
                    lifecycle_action=str(a.get("action") or ""), entry_type=str(a.get("entry_type") or ""),
                    entry_id=str(a.get("entry_id") or ""), volatility=str(a.get("volatility") or ""),
                ),
            ),
            ToolSpec(
                name="memory_forget_entry",
                tier="destructive",
                description="Two-step confirmed permanent removal of a `fact`, `focus`, `lesson`, or `episode` (`full` mode only; prefer `memory_curate_lifecycle` `archive`/`retire` otherwise).",
                input_schema={
                    "type": "object",
                    "properties": {
                        "entry_type": {"type": "string", "enum": list(VALID_ENTRY_TYPES), "description": "Kind of entry to purge."},
                        "entry_id": {"type": "string", "description": "Exact ID (or `category:key` for facts)."},
                        "confirmation_token": {"type": "string", "description": "Single-use confirmation token after human approval."},
                    },
                    "required": ["entry_type", "entry_id"],
                    "additionalProperties": False,
                },
                annotations=ds_ann,
                handler=self._handle_forget_entry,
            ),
            ToolSpec(
                name="soul_delete_profile",
                tier="destructive",
                description="Two-step confirmed removal of a non-active Soul profile (`full` mode only; archives `souls/<id>.md` first).",
                input_schema={
                    "type": "object",
                    "properties": {
                        "soul_id": {"type": "string", "description": "Non-active soul profile id to archive and remove."},
                        "confirmation_token": {"type": "string", "description": "Single-use confirmation token after human approval."},
                    },
                    "required": ["soul_id"],
                    "additionalProperties": False,
                },
                annotations=ds_ann,
                handler=self._handle_delete_soul,
            ),
        ])
        return {s.name: s for s in specs if s.tier in MODE_TIERS[self.mode]}

    def _handle_forget_entry(self, a: dict[str, Any]) -> dict[str, Any]:
        tok = str(a.get("confirmation_token") or "").strip()
        et, eid = str(a.get("entry_type") or ""), str(a.get("entry_id") or "")
        if not tok:
            issued = self.confirms.issue("memory_forget_entry", a)
            return {"ok": True, "status": "confirmation_required", "summary": f"Archive Markdown revisions and permanently purge `{et}` `{eid}`. Ask the human to confirm before passing `confirmation_token`.", "confirmation_token": issued}
        if err := self.confirms.consume(tok, "memory_forget_entry", a):
            return {"ok": False, "error": err, "violations": [err]}
        return self.engine.forget_entry(entry_type=et, entry_id=eid)

    def _handle_delete_soul(self, a: dict[str, Any]) -> dict[str, Any]:
        tok = str(a.get("confirmation_token") or "").strip()
        sid = str(a.get("soul_id") or "")
        if not tok:
            issued = self.confirms.issue("soul_delete_profile", a)
            return {"ok": True, "status": "confirmation_required", "summary": f"Archive and delete non-active soul profile `{sid}`. Ask the human to confirm before passing `confirmation_token`.", "confirmation_token": issued}
        if err := self.confirms.consume(tok, "soul_delete_profile", a):
            return {"ok": False, "error": err, "violations": [err]}
        return self.engine.delete_soul(soul_id=sid)

    def instructions(self) -> str:
        return (
            f"Manages Companion Soul profiles (`IDENTITY.md`), dual-tier User Memory (`MEMORY.md` + `ARCHIVE.md`), "
            f"priorities, episodes, and check-ins (`mode={self.mode}`). Read `{GUIDE_URI}` first."
        )

    def handle_jsonrpc(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = str(msg.get("method") or "")
        if "id" not in msg:
            return None
        req_id = msg["id"]
        raw_p = msg.get("params")
        params: dict[str, Any] = raw_p if isinstance(raw_p, dict) else {}

        if method == "initialize":
            ver = str(params.get("protocolVersion") or "2025-03-26")
            return {
                "jsonrpc": "2.0", "id": req_id,
                "result": {
                    "protocolVersion": ver if ver in SUPPORTED_PROTOCOLS else "2025-03-26",
                    "capabilities": {"resources": {"listChanged": False}, "tools": {"listChanged": False}, "prompts": {"listChanged": False}},
                    "serverInfo": {"name": SERVER_NAME, "title": SERVER_TITLE, "version": SERVER_VERSION},
                    "instructions": self.instructions(),
                },
            }
        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "resources/list":
            res_items = [
                {"uri": GUIDE_URI, "name": "memory_guide", "title": "Companion Soul & Memory v2 Guide", "description": "Workflows, conflict rules, and lifecycle boundaries.", "mimeType": "text/markdown"},
                {"uri": SOUL_URI, "name": "active_soul", "title": "Active Companion Soul (IDENTITY.md)", "description": "Live Markdown soul profile.", "mimeType": "text/markdown"},
                {"uri": CONTEXT_URI, "name": "hot_memory", "title": "Hot Working Memory (MEMORY.md)", "description": "Comment-stripped active facts, focus, lessons, and episodes.", "mimeType": "text/markdown"},
                {"uri": ARCHIVE_URI, "name": "memory_archive", "title": "Cold & Historical Memory (ARCHIVE.md)", "description": "Comment-stripped cooled and superseded memory ledger.", "mimeType": "text/markdown"},
            ]
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": res_items}}
        if method == "resources/templates/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resourceTemplates": []}}
        if method == "resources/read":
            uri = str(params.get("uri") or "")
            if uri == GUIDE_URI:
                txt = render_guide(self.mode, list(self.tools))
            elif uri == SOUL_URI:
                txt = self._read_soul_text()
            elif uri == CONTEXT_URI:
                txt = self._read_context_text()
            elif uri == ARCHIVE_URI:
                txt = self._read_archive_text()
            else:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown resource `{uri}`."}}
            return {"jsonrpc": "2.0", "id": req_id, "result": {"contents": [{"uri": uri, "mimeType": "text/markdown", "text": txt}]}}
        if method == "prompts/list":
            prompts = [
                {"name": "spark_awaken", "description": "Load active Companion Soul (`IDENTITY.md`) and comment-stripped Memory (`MEMORY.md`) into any chat client."},
                {"name": "executive_checkin", "description": "Conduct a warm, plain-English executive check-in and priority review."},
                {"name": "evolve_soul", "description": "Review and refine Companion Soul traits, tone, or operating rules.", "arguments": [{"name": "goal", "description": "What aspect of the soul to refine.", "required": False}]},
            ]
            return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": prompts}}
        if method == "prompts/get":
            pname = str(params.get("name") or "")
            raw_pa = params.get("arguments")
            pargs: dict[str, Any] = raw_pa if isinstance(raw_pa, dict) else {}
            if pname == "spark_awaken":
                ptxt = f"Adopt the following Companion Soul and Persistent Memory context for this session:\n\n{self._read_soul_text()}\n---\n{self._read_context_text()}"
            elif pname == "executive_checkin":
                ptxt = "Call `memory_checkin_snapshot` and present a warm, plain-English 3-part check-in: 1) Where We Stand, 2) Top Priorities & Blockers, 3) One Concrete Recommended Next Step."
            elif pname == "evolve_soul":
                goal = str(pargs.get("goal") or "general refinement")
                ptxt = f"Call `memory_get_soul`, discuss `{goal}` with your human partner, and apply agreed updates via `soul_upsert_profile` or `soul_switch_or_tone`."
            else:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown prompt `{pname}`."}}
            return {"jsonrpc": "2.0", "id": req_id, "result": {"messages": [{"role": "user", "content": {"type": "text", "text": ptxt}}]}}
        if method == "tools/list":
            tlist = [{"name": s.name, "description": s.description, "inputSchema": s.input_schema, "annotations": s.annotations} for s in self.tools.values()]
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": tlist}}
        if method == "tools/call":
            tname = str(params.get("name") or "")
            spec = self.tools.get(tname)
            if spec is None:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown or mode-restricted tool `{tname}` (`mode={self.mode}`)."}}
            raw_a = params.get("arguments")
            targs: dict[str, Any] = raw_a if isinstance(raw_a, dict) else {}
            try:
                payload = spec.handler(targs)
            except (TypeError, ValueError) as exc:
                payload = {"ok": False, "action": tname, "error": str(exc), "violations": [str(exc)]}
            ok = bool(payload.get("ok", True))
            self.audit.record(self.mode, tname, targs, ok)
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "structuredContent": payload, "isError": not ok}}
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

    def serve_stdio(self) -> int:
        return serve_stdio_loop(self.handle_jsonrpc, self.engine.close)

    def create_http_server(self, host: str = "127.0.0.1", port: int = 8796, bearer_token: str = "") -> ThreadingHTTPServer:
        return build_streamable_http_server(
            server_name=SERVER_NAME, server_version=SERVER_VERSION, mode=self.mode,
            dispatch_fn=self.handle_jsonrpc, host=host, port=port, bearer_token=bearer_token,
        )


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="memory_mcp_server.py", description="Run the 5-Rule Companion Soul & Memory v2 MCP Server.")
    ap.add_argument("--memory-dir", default=None)
    ap.add_argument("--state-dir", default=None)
    ap.add_argument("--mode", default="standard", choices=sorted(MODE_TIERS))
    ap.add_argument("--stdio", action="store_true")
    ap.add_argument("--http", action="store_true")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8796)
    ap.add_argument("--token-env", default="MEMORY_MCP_TOKEN")
    ns = ap.parse_args(argv)

    mem_dir, st_dir = resolve_memory_and_state_dirs(memory_dir=ns.memory_dir, state_dir=ns.state_dir)
    srv = MemoryMcpServer(MemoryEngine(memory_dir=mem_dir, state_dir=st_dir, read_only=(ns.mode == "read_only")), mode=ns.mode)
    if ns.http:
        tok = os.environ.get(ns.token_env, "") if ns.token_env else ""
        httpd = srv.create_http_server(host=ns.host, port=ns.port, bearer_token=tok)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            httpd.server_close()
            srv.engine.close()
        return 0
    return srv.serve_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
