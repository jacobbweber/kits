#!/usr/bin/env python3
"""Starter template for a 5-Rule Self-Documenting MCP Pack (100% Python 3.12+ stdlib)."""

from __future__ import annotations

import argparse
import hmac
import json
import os
import secrets
import sys
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

PACK_ID = "__PACK_ID__"
SERVER_NAME = f"{PACK_ID}-mcp"
SERVER_TITLE = "__PACK_TITLE__"
SERVER_VERSION = "0.1.0"
PACK_SUMMARY = "__PACK_SUMMARY__"
GUIDE_URI = f"{PACK_ID}://guide"

HANDSHAKE_INSTRUCTIONS = (
    f"{SERVER_TITLE}: {PACK_SUMMARY} "
    f"Read resource {GUIDE_URI} (or call get_{PACK_ID.replace('-', '_')}_guide) first. "
    "Destructive tools require two-step confirmation."
)
MODE_TIERS = {
    "read_only": frozenset({"read"}),
    "standard": frozenset({"read", "standard"}),
    "full": frozenset({"read", "standard", "destructive"}),
}


class ConfirmationStore:
    """Single-use, TTL-bounded confirmation tokens locked to canonical `(action, args)` JSON."""

    def __init__(self, ttl_seconds: float = 120.0) -> None:
        self.ttl = ttl_seconds
        self._lock = threading.Lock()
        self._pending: dict[str, tuple[str, str, float]] = {}

    @staticmethod
    def _key(action: str, args: dict[str, Any]) -> str:
        clean = {k: v for k, v in args.items() if k != "confirmation_token"}
        return json.dumps({"action": action, "args": clean}, sort_keys=True, separators=(",", ":"), default=str)

    def issue(self, action: str, args: dict[str, Any]) -> str:
        now = time.monotonic()
        tok = secrets.token_urlsafe(24)
        with self._lock:
            self._pending = {t: v for t, v in self._pending.items() if v[2] > now}
            self._pending[tok] = (action, self._key(action, args), now + self.ttl)
        return tok

    def consume(self, token: str, action: str, args: dict[str, Any]) -> str | None:
        now = time.monotonic()
        with self._lock:
            entry = self._pending.pop((token or "").strip(), None)
        if entry is None:
            return "Unknown or already-used confirmation_token. Call once without confirmation_token first."
        if entry[2] <= now:
            return "Expired confirmation_token. Call again without confirmation_token for a fresh summary."
        if entry[0] != action or entry[1] != self._key(action, args):
            return "confirmation_token was issued for different arguments and was discarded."
        return None


@dataclass(frozen=True)
class ToolDef:
    name: str
    tier: str
    description: str
    input_schema: dict[str, Any]
    annotations: dict[str, bool]
    fn: Callable[[dict[str, Any]], dict[str, Any]]


def render_guide(mode: str, tool_names: Sequence[str], ttl: int = 120) -> str:
    return (
        f"# {SERVER_TITLE} — AI Agent Guide (`{SERVER_NAME}`)\n\n"
        f"## Scope\n{PACK_SUMMARY}\n\n"
        f"## Active Mode: `{mode}`\nEnabled tools ({len(tool_names)}): {', '.join(tool_names)}.\n\n"
        "## Operating Rules\n"
        "1. Inspect current state with read-only tools before mutating state.\n"
        "2. Respect structured `violations` returned on invalid parameters — never guess undocumented values.\n"
        f"3. In `full` mode, destructive tools require a 2-step `confirmation_token` (valid `{ttl}`s) after human approval.\n"
    )


def build_pack_tools(mode: str, confirms: ConfirmationStore) -> list[ToolDef]:
    guide_tool_name = f"get_{PACK_ID.replace('-', '_')}_guide"
    tools: list[ToolDef] = []

    def _active_names() -> list[str]:
        return [t.name for t in tools if t.tier in MODE_TIERS[mode]]

    tools.extend([
        ToolDef(
            name=guide_tool_name,
            tier="read",
            description=f"Return the `{GUIDE_URI}` operational runbook, active mode permissions, and workflow rules for {SERVER_TITLE}.",
            input_schema={"type": "object", "properties": {}, "additionalProperties": False},
            annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
            fn=lambda _a: {"ok": True, "mode": mode, "guide": render_guide(mode, _active_names())},
        ),
        ToolDef(
            name=f"{PACK_ID.replace('-', '_')}_status",
            tier="read",
            description=f"Inspect live read-only health and configuration status for {SERVER_TITLE} before making changes.",
            input_schema={"type": "object", "properties": {}, "additionalProperties": False},
            annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
            fn=lambda _a: {"ok": True, "pack": PACK_ID, "mode": mode, "status": "ready"},
        ),
        ToolDef(
            name=f"{PACK_ID.replace('-', '_')}_reset",
            tier="destructive",
            description=f"Example two-step confirmed destructive reset for {SERVER_TITLE} (`full` mode only). Call without `confirmation_token` first, get human approval, then pass `confirmation_token`.",
            input_schema={
                "type": "object",
                "properties": {
                    "target": {"type": "string", "description": "Target resource identifier to reset."},
                    "confirmation_token": {"type": "string", "description": "Single-use confirmation token after human approval."},
                },
                "required": ["target"],
                "additionalProperties": False,
            },
            annotations={"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False},
            fn=lambda a: (
                {
                    "ok": True,
                    "status": "confirmation_required",
                    "summary": f"Reset `{a.get('target')}` in {SERVER_TITLE}.",
                    "confirmation_token": confirms.issue("reset", a),
                }
                if not str(a.get("confirmation_token") or "").strip()
                else (
                    {"ok": False, "error": err, "violations": [err]}
                    if (err := confirms.consume(str(a.get("confirmation_token") or ""), "reset", a))
                    else {"ok": True, "reset": str(a.get("target") or "")}
                )
            ),
        ),
    ])
    return [t for t in tools if t.tier in MODE_TIERS[mode]]


class PackMcpDispatcher:
    """Minimal JSON-RPC 2.0 MCP dispatcher supporting stdio and Streamable HTTP `/mcp`."""

    def __init__(self, mode: str = "standard") -> None:
        self.mode = mode
        self.confirms = ConfirmationStore()
        self.tools = {t.name: t for t in build_pack_tools(mode, self.confirms)}

    def handle(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid JSON-RPC 2.0."}}
        method, req_id = str(msg.get("method") or ""), msg.get("id")
        if req_id is None or method.startswith("notifications/"):
            return None
        raw_p = msg.get("params")
        params: dict[str, Any] = raw_p if isinstance(raw_p, dict) else {}
        if method == "initialize":
            ver = str(params.get("protocolVersion") or "2025-03-26")
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": ver if ver in ("2025-03-26", "2024-11-05") else "2025-03-26",
                    "capabilities": {"tools": {"listChanged": False}, "resources": {"subscribe": False, "listChanged": False}, "prompts": {"listChanged": False}},
                    "serverInfo": {"name": SERVER_NAME, "title": SERVER_TITLE, "version": SERVER_VERSION},
                    "instructions": HANDSHAKE_INSTRUCTIONS,
                },
            }
        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": [{"name": t.name, "description": t.description, "inputSchema": t.input_schema, "annotations": t.annotations} for t in self.tools.values()]}}
        if method == "tools/call":
            t = self.tools.get(str(params.get("name") or ""))
            if t is None:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown tool `{params.get('name')}`."}}
            raw_a = params.get("arguments")
            res = t.fn(raw_a if isinstance(raw_a, dict) else {})
            ok = bool(res.get("ok", True))
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps(res, indent=2)}], "structuredContent": res, "isError": not ok}}
        if method == "resources/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": [{"uri": GUIDE_URI, "name": f"{PACK_ID}_guide", "title": f"{SERVER_TITLE} Guide", "description": "Operational guide and safety rules.", "mimeType": "text/markdown"}]}}
        if method == "resources/read":
            if params.get("uri") != GUIDE_URI:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32002, "message": f"Resource not found: {params.get('uri')}"}}
            return {"jsonrpc": "2.0", "id": req_id, "result": {"contents": [{"uri": GUIDE_URI, "mimeType": "text/markdown", "text": render_guide(self.mode, list(self.tools))}]}}
        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=f"{SERVER_TITLE} MCP Server")
    ap.add_argument("--mode", default="standard", choices=sorted(MODE_TIERS))
    ap.add_argument("--http", action="store_true")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8799)
    ap.add_argument("--token-env", default=f"{PACK_ID.upper().replace('-', '_')}_MCP_TOKEN")
    args = ap.parse_args(argv)
    disp = PackMcpDispatcher(mode=args.mode)

    if not args.http:
        for ln in sys.stdin:
            if ln.strip() and (resp := disp.handle(json.loads(ln))):
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()
        return 0

    tok = os.environ.get(args.token_env, "")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *a: Any) -> None:
            return

        def _auth(self) -> bool:
            if tok:
                hdr = (self.headers.get("Authorization") or "")[7:].strip()
                if not hdr or not hmac.compare_digest(hdr.encode(), tok.encode()):
                    self.send_response(401)
                    self.end_headers()
                    return False
            if (o := self.headers.get("Origin")) and (urlparse(o).hostname or "") not in ("127.0.0.1", "localhost"):
                self.send_response(403)
                self.end_headers()
                return False
            return True

        def do_GET(self) -> None:  # noqa: N802
            if self.path.rstrip("/") == "/health":
                raw = json.dumps({"ok": True, "name": SERVER_NAME, "mode": args.mode}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802
            if self.path.rstrip("/") != "/mcp" or not self._auth():
                return
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode())
            resp = disp.handle(body)
            if resp is None:
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            raw = json.dumps(resp).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    try:
        srv.serve_forever()
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
