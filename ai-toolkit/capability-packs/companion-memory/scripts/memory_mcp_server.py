#!/usr/bin/env python3
"""5-Rule Self-Documenting MCP Server (`memory-mcp`) for Companion Soul, Memory & Check-Ins."""

from __future__ import annotations

import argparse
import hmac
import json
import os
import secrets
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from memory_engine import MemoryEngine  # noqa: E402
from memory_store import (  # noqa: E402
    VALID_FACT_CATEGORIES,
    VALID_FOCUS_STATUSES,
    VALID_LESSON_KINDS,
    VALID_TONES,
    redact_secrets,
    resolve_memory_and_state_dirs,
)

PACK_ID = "memory"
SERVER_NAME = "memory-mcp"
SERVER_TITLE = "Companion Soul, Memory & Check-In"
SERVER_VERSION = "1.0.0"
GUIDE_URI = "memory://guide"
SOUL_URI = "memory://soul"
CONTEXT_URI = "memory://context"
MODE_TIERS: dict[str, frozenset[str]] = {
    "read_only": frozenset({"read"}),
    "standard": frozenset({"read", "write"}),
    "full": frozenset({"read", "write", "destructive"}),
}


@dataclass(frozen=True)
class _PendingToken:
    action: str
    canonical_key: str
    expires_at: float


class ConfirmationStore:
    """Single-use argument-bound 2-step confirmation store (`full` mode destructive tools)."""

    def __init__(self, ttl: float = 120.0) -> None:
        self.ttl = ttl
        self._lock = threading.Lock()
        self._items: dict[str, _PendingToken] = {}

    @staticmethod
    def _key(action: str, args: Mapping[str, Any]) -> str:
        clean = {k: v for k, v in args.items() if k != "confirmation_token"}
        return json.dumps({"action": action, "args": clean}, sort_keys=True, ensure_ascii=False)

    def issue(self, action: str, args: Mapping[str, Any]) -> str:
        now = time.monotonic()
        tok = f"cfm_{secrets.token_urlsafe(18)}"
        with self._lock:
            self._items = {k: v for k, v in self._items.items() if v.expires_at > now}
            self._items[tok] = _PendingToken(action=action, canonical_key=self._key(action, args), expires_at=now + self.ttl)
        return tok

    def consume(self, token: str, action: str, args: Mapping[str, Any]) -> str | None:
        now = time.monotonic()
        with self._lock:
            item = self._items.pop((token or "").strip(), None)
        if item is None:
            return "Unknown, missing, or already-used `confirmation_token`. Call first without `confirmation_token` to obtain a preview and fresh token."
        if item.expires_at <= now:
            return f"`confirmation_token` expired (TTL={int(self.ttl)}s). Call again without `confirmation_token`."
        if item.action != action or item.canonical_key != self._key(action, args):
            return "`confirmation_token` did not match `(tool, arguments)` and was discarded. Request a fresh token."
        return None


@dataclass(frozen=True)
class ToolSpec:
    name: str
    tier: str
    description: str
    input_schema: dict[str, Any]
    annotations: dict[str, Any]
    handler: Callable[[dict[str, Any]], dict[str, Any]]


def render_guide(mode: str, tool_names: Sequence[str], ttl: int = 120) -> str:
    tools_md = ", ".join(f"`{n}`" for n in tool_names)
    return (
        f"# {SERVER_TITLE} — MCP Operational Guide (`{GUIDE_URI}`)\n\n"
        f"- **Active Permission Mode**: `{mode}`\n"
        f"- **Enabled Tools ({len(tool_names)})**: {tools_md}\n"
        f"- **Resources**: `{GUIDE_URI}`, `{SOUL_URI}` (live `IDENTITY.md`), `{CONTEXT_URI}` (live `MEMORY.md`)\n\n"
        "## 1. Domain Boundaries (`Soul` vs. `Memory` vs. `Wiki`)\n"
        "1. **Soul (`memory_get_soul`, `soul_upsert_profile`, `soul_switch_or_tone`)**: Controls who the companion is "
        "(`spark` or custom selectable profiles), communication tone (`concise`, `balanced`, `elaborate`), traits, and "
        "operating commitments. Every update automatically refreshes `IDENTITY.md` and the Meta-Broker's Turn-0 `soul_pulse.json`.\n"
        "2. **Memory (`memory_remember_fact`, `memory_upsert_focus`, `memory_record_lesson`)**: Stores compact durable "
        "user preferences (`<= 600` chars), active work priorities (`active`/`blocked`/`paused`/`done`), and concise lessons.\n"
        "3. **Wiki != Memory**: Never store long-form host inventories, runbooks, or ADRs in `MEMORY.md`—use the `wiki` pack.\n\n"
        "## 2. Standard Workflows\n"
        "- **Morning / Session Check-In**: Call `memory_checkin_snapshot` and synthesize a warm, plain-English 3-part summary "
        "(**Where We Stand**, **Top Priorities**, **Concrete Recommendation**).\n"
        f"- **Destructive Removals (`full` mode)**: `memory_forget_entry` and `soul_delete_profile` require a 2-step "
        f"`confirmation_token` (valid `{ttl}s`) after explicit human agreement, and always archive a revision backup first.\n"
    )


class MemoryMcpServer:
    """Pure-stdlib MCP server exposing Soul, Memory & Check-In resources, prompts, and tools."""

    def __init__(self, engine: MemoryEngine, mode: str = "standard") -> None:
        if mode not in MODE_TIERS:
            raise ValueError(f"Unsupported mode `{mode}`.")
        self.engine = engine
        self.mode = mode
        self.confirms = ConfirmationStore(ttl=120.0)
        self.audit_path = self.engine.state_dir / "mcp-audit.jsonl"
        self._audit_lock = threading.Lock()
        self.tools = self._build_tools()

    def _audit(self, tool_name: str, args: Mapping[str, Any], ok: bool) -> None:
        safe = {str(k): ("[REDACTED]" if "token" in str(k).lower() else redact_secrets(str(v))[:180]) for k, v in args.items()}
        row = {"ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "mode": self.mode, "tool": tool_name, "ok": ok, "args": safe}
        with self._audit_lock:
            self.audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self.audit_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")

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
                description="Return the `memory://guide` runbook explaining Soul profiles, Memory vs Wiki boundaries, and check-in workflows.",
                input_schema={"type": "object", "properties": {}, "additionalProperties": False},
                annotations=ro_ann,
                handler=lambda _a: {"ok": True, "mode": self.mode, "guide": render_guide(self.mode, _names())},
            ),
            ToolSpec(
                name="memory_get_soul",
                tier="read",
                description="Read the active Companion Soul profile (`IDENTITY.md`) or a specific named `soul_id`, plus list all selectable souls.",
                input_schema={
                    "type": "object",
                    "properties": {"soul_id": {"type": "string", "description": "Optional soul slug (omit for active soul)."}},
                    "additionalProperties": False,
                },
                annotations=ro_ann,
                handler=lambda a: self.engine.get_soul(soul_id=str(a.get("soul_id") or "")),
            ),
            ToolSpec(
                name="memory_get_context",
                tier="read",
                description="Read unified Companion Soul, User Profile facts, Active Focus priorities, and Recent Lessons from `MEMORY.md`.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "include_done_focus": {"type": "boolean", "description": "Include completed focus items (default false)."},
                        "lesson_limit": {"type": "integer", "description": "Max recent lessons to return (default 8)."},
                    },
                    "additionalProperties": False,
                },
                annotations=ro_ann,
                handler=lambda a: self.engine.get_context(
                    include_done_focus=bool(a.get("include_done_focus", False)),
                    lesson_limit=int(a.get("lesson_limit", 8)),
                ),
            ),
            ToolSpec(
                name="memory_search",
                tier="read",
                description="Full-text FTS5 search across all Soul profiles, durable user facts, focus items, and operational lessons.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Keywords or topic to search in Memory."},
                        "limit": {"type": "integer", "description": "Max results (1-30, default 10)."},
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
                annotations=ro_ann,
                handler=lambda a: self.engine.search_memory(query=str(a.get("query") or ""), limit=int(a.get("limit", 10))),
            ),
            ToolSpec(
                name="memory_checkin_snapshot",
                tier="read",
                description="Generate an Executive Check-In snapshot (active priorities, blockers, active soul/tone, recent lessons, and recommended next step).",
                input_schema={
                    "type": "object",
                    "properties": {"note": {"type": "string", "description": "Optional check-in note to log."}},
                    "additionalProperties": False,
                },
                annotations=ro_ann,
                handler=lambda a: self.engine.checkin_snapshot(note=str(a.get("note") or "")),
            ),
            ToolSpec(
                name="soul_upsert_profile",
                tier="write",
                description="Create or update a selectable Companion Soul profile (`souls/<soul_id>.md`) with revision backup and live Turn-0 pulse sync.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "soul_id": {"type": "string", "description": "Kebab-case soul id (e.g. 'spark', 'architect')."},
                        "display_name": {"type": "string", "description": "Display name (e.g. 'Spark')."},
                        "tone": {"type": "string", "enum": list(VALID_TONES), "description": "Communication tone."},
                        "ethos": {"type": "string", "description": "1-3 sentence core identity and partnership ethos (<=500 chars)."},
                        "traits": {"type": "array", "items": {"type": "string"}, "description": "Bullet list of personality/engineering traits."},
                        "rules": {"type": "array", "items": {"type": "string"}, "description": "Bullet list of core operating commitments."},
                        "set_active": {"type": "boolean", "description": "Make this soul the active `IDENTITY.md` profile (default true)."},
                    },
                    "required": ["soul_id", "ethos"],
                    "additionalProperties": False,
                },
                annotations=wr_ann,
                handler=lambda a: self.engine.upsert_soul(
                    soul_id=str(a.get("soul_id") or ""),
                    display_name=str(a.get("display_name") or ""),
                    tone=str(a.get("tone") or "balanced"),
                    ethos=str(a.get("ethos") or ""),
                    traits=a.get("traits") if isinstance(a.get("traits"), list) else None,
                    rules=a.get("rules") if isinstance(a.get("rules"), list) else None,
                    set_active=bool(a.get("set_active", True)),
                ),
            ),
            ToolSpec(
                name="soul_switch_or_tone",
                tier="write",
                description="Switch the active Companion Soul profile and/or update communication `tone` (`concise`, `balanced`, `elaborate`) immediately across apps.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "soul_id": {"type": "string", "description": "Soul profile id to activate (omit to keep current soul)."},
                        "tone": {"type": "string", "enum": list(VALID_TONES), "description": "New tone setting (omit to keep soul's tone)."},
                    },
                    "additionalProperties": False,
                },
                annotations=wr_ann,
                handler=lambda a: self.engine.switch_or_tone(soul_id=str(a.get("soul_id") or ""), tone=str(a.get("tone") or "")),
            ),
            ToolSpec(
                name="memory_remember_fact",
                tier="write",
                description="Store or update a compact durable user fact or preference (`<=600` chars) in `MEMORY.md`. Long-form docs belong in `wiki`.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "category": {"type": "string", "enum": list(VALID_FACT_CATEGORIES), "description": "Fact category."},
                        "key": {"type": "string", "description": "Short snake_case key (e.g. 'user_name', 'homelab_lan')."},
                        "value": {"type": "string", "description": "Concise durable fact value (<=600 chars)."},
                    },
                    "required": ["key", "value"],
                    "additionalProperties": False,
                },
                annotations=wr_ann,
                handler=lambda a: self.engine.remember_fact(
                    category=str(a.get("category") or "preference"),
                    key=str(a.get("key") or ""),
                    value=str(a.get("value") or ""),
                ),
            ),
            ToolSpec(
                name="memory_upsert_focus",
                tier="write",
                description="Create or update an active priority / focus item (`active`, `blocked`, `paused`, `done`) in `MEMORY.md` and Turn-0 pulse.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "description": "Short title of the goal or focus slice."},
                        "status": {"type": "string", "enum": list(VALID_FOCUS_STATUSES), "description": "Current status."},
                        "next_step": {"type": "string", "description": "Concrete next action."},
                        "blocker": {"type": "string", "description": "What is blocking progress, if any."},
                        "focus_id": {"type": "string", "description": "Existing focus_id to update (omit to derive from title)."},
                    },
                    "required": ["title"],
                    "additionalProperties": False,
                },
                annotations=wr_ann,
                handler=lambda a: self.engine.upsert_focus(
                    title=str(a.get("title") or ""),
                    status=str(a.get("status") or "active"),
                    next_step=str(a.get("next_step") or ""),
                    blocker=str(a.get("blocker") or ""),
                    focus_id=str(a.get("focus_id") or ""),
                ),
            ),
            ToolSpec(
                name="memory_record_lesson",
                tier="write",
                description="Record a concise operational, architectural, or rollback lesson (`<=600` chars) in `MEMORY.md`.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "kind": {"type": "string", "enum": list(VALID_LESSON_KINDS), "description": "Lesson category."},
                        "summary": {"type": "string", "description": "Plain-English lesson learned (<=600 chars)."},
                        "context": {"type": "string", "description": "Optional brief trigger/incident context."},
                    },
                    "required": ["summary"],
                    "additionalProperties": False,
                },
                annotations=wr_ann,
                handler=lambda a: self.engine.record_lesson(
                    kind=str(a.get("kind") or "lesson"),
                    summary=str(a.get("summary") or ""),
                    context=str(a.get("context") or ""),
                ),
            ),
            ToolSpec(
                name="memory_forget_entry",
                tier="destructive",
                description="Two-step confirmed removal of a `fact`, `focus`, or `lesson` entry (`full` mode only; archives `MEMORY.md` first). Call without `confirmation_token` first, get human agreement, then pass `confirmation_token`.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "entry_type": {"type": "string", "enum": ["fact", "focus", "lesson"], "description": "Kind of entry to remove."},
                        "entry_id": {"type": "string", "description": "Exact `fact_id`, `focus_id`, or `lesson_id`."},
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
                description="Two-step confirmed removal of a non-active Soul profile (`full` mode only; archives `souls/<id>.md` first). Call without `confirmation_token` first, get human agreement, then pass `confirmation_token`.",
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
            return {
                "ok": True,
                "status": "confirmation_required",
                "summary": f"Archive `MEMORY.md` and remove `{et}` entry `{eid}`. Ask the human to confirm before passing `confirmation_token`.",
                "confirmation_token": issued,
            }
        if err := self.confirms.consume(tok, "memory_forget_entry", a):
            return {"ok": False, "error": err, "violations": [err]}
        return self.engine.forget_entry(entry_type=et, entry_id=eid)

    def _handle_delete_soul(self, a: dict[str, Any]) -> dict[str, Any]:
        tok = str(a.get("confirmation_token") or "").strip()
        sid = str(a.get("soul_id") or "")
        if not tok:
            issued = self.confirms.issue("soul_delete_profile", a)
            return {
                "ok": True,
                "status": "confirmation_required",
                "summary": f"Archive and delete non-active soul profile `{sid}`. Ask the human to confirm before passing `confirmation_token`.",
                "confirmation_token": issued,
            }
        if err := self.confirms.consume(tok, "soul_delete_profile", a):
            return {"ok": False, "error": err, "violations": [err]}
        return self.engine.delete_soul(soul_id=sid)

    def instructions(self) -> str:
        return (
            f"Manages portable Companion Soul profiles (`IDENTITY.md`), User Memory (`MEMORY.md`), active priorities, "
            f"and executive check-ins (`mode={self.mode}`). Read `{GUIDE_URI}` first."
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
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": ver if ver in ("2025-06-18", "2025-03-26", "2024-11-05") else "2025-03-26",
                    "capabilities": {"resources": {"listChanged": False}, "tools": {"listChanged": False}, "prompts": {"listChanged": False}},
                    "serverInfo": {"name": SERVER_NAME, "title": SERVER_TITLE, "version": SERVER_VERSION},
                    "instructions": self.instructions(),
                },
            }
        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "resources/list":
            res_items = [
                {"uri": GUIDE_URI, "name": "memory_guide", "title": "Companion Soul & Memory Guide", "description": "Workflows and boundaries for Soul, Memory, and Check-Ins.", "mimeType": "text/markdown"},
                {"uri": SOUL_URI, "name": "active_soul", "title": "Active Companion Soul (IDENTITY.md)", "description": "Live Markdown soul profile.", "mimeType": "text/markdown"},
                {"uri": CONTEXT_URI, "name": "persistent_memory", "title": "Persistent Memory (MEMORY.md)", "description": "Live Markdown profile, priorities, and lessons.", "mimeType": "text/markdown"},
            ]
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": res_items}}
        if method == "resources/templates/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resourceTemplates": []}}
        if method == "resources/read":
            uri = str(params.get("uri") or "")
            if uri == GUIDE_URI:
                txt = render_guide(self.mode, list(self.tools))
            elif uri == SOUL_URI:
                txt = self.engine.identity_path.read_text(encoding="utf-8")
            elif uri == CONTEXT_URI:
                txt = self.engine.memory_path.read_text(encoding="utf-8")
            else:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown resource `{uri}`."}}
            return {"jsonrpc": "2.0", "id": req_id, "result": {"contents": [{"uri": uri, "mimeType": "text/markdown", "text": txt}]}}
        if method == "prompts/list":
            prompts = [
                {"name": "spark_awaken", "description": "Load active Companion Soul (`IDENTITY.md`) and Memory (`MEMORY.md`) into any chat client."},
                {"name": "executive_checkin", "description": "Conduct a warm, plain-English executive check-in and priority review."},
                {"name": "evolve_soul", "description": "Review and refine Companion Soul traits, tone, or operating rules.", "arguments": [{"name": "goal", "description": "What aspect of the soul to refine.", "required": False}]},
            ]
            return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": prompts}}
        if method == "prompts/get":
            pname = str(params.get("name") or "")
            raw_pa = params.get("arguments")
            pargs: dict[str, Any] = raw_pa if isinstance(raw_pa, dict) else {}
            if pname == "spark_awaken":
                ptxt = f"Adopt the following Companion Soul and Persistent Memory context for this session:\n\n{self.engine.identity_path.read_text(encoding='utf-8')}\n---\n{self.engine.memory_path.read_text(encoding='utf-8')}"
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
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown or mode-restricted tool `{tname}` (`mode={self.mode}`)." }}
            raw_a = params.get("arguments")
            targs: dict[str, Any] = raw_a if isinstance(raw_a, dict) else {}
            payload = spec.handler(targs)
            ok = bool(payload.get("ok", True))
            self._audit(tname, targs, ok)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
                    "structuredContent": payload,
                    "isError": not ok,
                },
            }
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

    def serve_stdio(self) -> int:
        try:
            for raw in sys.stdin:
                ln = raw.strip()
                if not ln:
                    continue
                msg = json.loads(ln)
                if isinstance(msg, dict) and (resp := self.handle_jsonrpc(msg)) is not None:
                    sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                    sys.stdout.flush()
        finally:
            self.engine.close()
        return 0

    def create_http_server(self, host: str = "127.0.0.1", port: int = 8796, bearer_token: str = "") -> ThreadingHTTPServer:
        mcp_srv = self
        expected_tok = (bearer_token or "").strip()
        is_loopback = host in ("127.0.0.1", "localhost", "::1")
        if not is_loopback and not expected_tok:
            raise ValueError(f"Refusing non-loopback bind `{host}` without Bearer token.")
        allowed_hosts = {"127.0.0.1", "localhost", "[::1]", host.lower()}

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *a: Any) -> None:
                return

            def _send(self, code: int, body: dict[str, Any] | None) -> None:
                raw = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else b""
                self.send_response(code)
                if body is not None:
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                if raw:
                    self.wfile.write(raw)

            def _guard(self) -> bool:
                host_hdr = (self.headers.get("Host") or "").strip().lower()
                host_only = host_hdr.rsplit(":", 1)[0] if ":" in host_hdr and not host_hdr.endswith("]") else host_hdr
                if is_loopback and host_only not in allowed_hosts:
                    self._send(403, {"error": "Forbidden Host."})
                    return False
                if origin := (self.headers.get("Origin") or "").strip():
                    oh = (urlparse(origin).hostname or "").lower()
                    if oh not in allowed_hosts and not ((not is_loopback) and oh == host_only):
                        self._send(403, {"error": "Forbidden Origin."})
                        return False
                if expected_tok:
                    auth = (self.headers.get("Authorization") or "").strip()
                    cred = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
                    if not cred or not hmac.compare_digest(cred.encode("utf-8"), expected_tok.encode("utf-8")):
                        self._send(401, {"error": "Unauthorized."})
                        return False
                return True

            def do_GET(self) -> None:  # noqa: N802
                if self.path.rstrip("/") == "/health":
                    self._send(200, {"ok": True, "name": SERVER_NAME, "version": SERVER_VERSION, "mode": mcp_srv.mode})
                    return
                self._send(404, {"error": "Not found."})

            def do_POST(self) -> None:  # noqa: N802
                if self.path.rstrip("/") != "/mcp" or not self._guard():
                    return
                length = int(self.headers.get("Content-Length") or 0)
                msg = json.loads(self.rfile.read(length).decode("utf-8", errors="replace"))
                resp = mcp_srv.handle_jsonrpc(msg) if isinstance(msg, dict) else None
                self._send(202 if resp is None else 200, resp)

        return ThreadingHTTPServer((host, port), _Handler)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="memory_mcp_server.py", description="Run the 5-Rule Companion Soul & Memory MCP Server.")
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
    srv = MemoryMcpServer(MemoryEngine(memory_dir=mem_dir, state_dir=st_dir), mode=ns.mode)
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
