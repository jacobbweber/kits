#!/usr/bin/env python3
"""Pure-stdlib MCP JSON-RPC 2.0 runtime (stdio + Streamable HTTP), audit log, and 2-step confirmations."""

from __future__ import annotations

import hmac
import json
import secrets
import sys
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from memory_schema import redact_secrets

SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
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


class McpAuditLog:
    """Secret-redacted JSONL audit log stored inside `.state/companion-memory/`."""

    def __init__(self, audit_path: Path, read_only: bool = False) -> None:
        self.audit_path = Path(audit_path).resolve()
        self.read_only = bool(read_only)
        self._lock = threading.Lock()

    def record(self, mode: str, tool_name: str, args: Mapping[str, Any], ok: bool) -> None:
        if self.read_only:
            return
        safe = {str(k): ("[REDACTED]" if "token" in str(k).lower() else redact_secrets(str(v))[:180]) for k, v in args.items()}
        row = {"ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "mode": mode, "tool": tool_name, "ok": ok, "args": safe}
        with self._lock:
            self.audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self.audit_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")


@dataclass(frozen=True)
class ToolSpec:
    name: str
    tier: str
    description: str
    input_schema: dict[str, Any]
    annotations: dict[str, Any]
    handler: Callable[[dict[str, Any]], dict[str, Any]]


def serve_stdio_loop(dispatch_fn: Callable[[dict[str, Any]], dict[str, Any] | None], close_fn: Callable[[], None]) -> int:
    try:
        for raw in sys.stdin:
            ln = raw.strip()
            if not ln:
                continue
            try:
                msg = json.loads(ln)
            except json.JSONDecodeError as exc:
                sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}) + "\n")
                sys.stdout.flush()
                continue
            if isinstance(msg, dict) and (resp := dispatch_fn(msg)) is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
    finally:
        close_fn()
    return 0


def build_streamable_http_server(
    *,
    server_name: str,
    server_version: str,
    mode: str,
    dispatch_fn: Callable[[dict[str, Any]], dict[str, Any] | None],
    host: str = "127.0.0.1",
    port: int = 8796,
    bearer_token: str = "",
) -> ThreadingHTTPServer:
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
                self._send(200, {"ok": True, "name": server_name, "version": server_version, "mode": mode})
                return
            self._send(404, {"error": "Not found."})

        def do_POST(self) -> None:  # noqa: N802
            if self.path.rstrip("/") != "/mcp" or not self._guard():
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length <= 0 or length > 4 * 1024 * 1024:
                self._send(400, {"error": "Invalid Content-Length."})
                return
            try:
                msg = json.loads(self.rfile.read(length).decode("utf-8", errors="replace"))
            except json.JSONDecodeError as exc:
                self._send(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}})
                return
            resp = dispatch_fn(msg) if isinstance(msg, dict) else None
            self._send(202 if resp is None else 200, resp)

    return ThreadingHTTPServer((host, port), _Handler)
