"""Pure-stdlib MCP JSON-RPC 2.0 runtime (stdio + Streamable HTTP), audit log, and 2-step confirmations."""

from __future__ import annotations

import hmac
import ipaddress
import json
import secrets
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from wiki_frontmatter import redact_secrets

SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
_TAILSCALE_V4 = ipaddress.ip_network("100.64.0.0/10")
_TAILSCALE_V6 = ipaddress.ip_network("fd7a:115c:a1e0::/48")


def is_loopback_or_tailscale_ip(ip_str: str) -> bool:
    """Return True if `ip_str` is loopback (`127.0.0.0/8`, `::1`) or Tailscale CGNAT/ULA."""
    try:
        addr = ipaddress.ip_address((ip_str or "").strip())
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    if addr.is_loopback:
        return True
    if isinstance(addr, ipaddress.IPv4Address):
        return addr in _TAILSCALE_V4
    return addr in _TAILSCALE_V6


def _extract_host_only(host_hdr: str) -> str:
    h = (host_hdr or "").strip().lower()
    if not h:
        return ""
    if h.startswith("[") or h.count(":") <= 1:
        return (urlparse(f"http://{h}").hostname or "").lower()
    return h.strip("[]")


def _is_loopback_ip(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address((ip_str or "").strip())
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return addr.is_loopback


def check_http_request_guard(
    *,
    bind_host: str,
    client_ip: str,
    host_header: str,
    origin_header: str,
    allowed_hosts: set[str],
    trust_loopback_and_tailscale: bool,
) -> tuple[bool, str]:
    """Validate client IP, Host header, and browser Origin header against DNS-rebinding & cross-site requests."""
    host_hdr = (host_header or "").strip().lower()
    host_only = _extract_host_only(host_hdr)
    is_loopback_bind = bind_host in ("127.0.0.1", "localhost", "::1")

    if trust_loopback_and_tailscale:
        if not is_loopback_or_tailscale_ip(client_ip) and host_hdr not in allowed_hosts and host_only not in allowed_hosts:
            return False, "Forbidden client IP on loopback/Tailscale-guarded MCP endpoint."
    elif is_loopback_bind:
        if host_only not in ("127.0.0.1", "localhost", "::1") and host_hdr not in allowed_hosts and host_only not in allowed_hosts:
            return False, "Forbidden Host header on loopback MCP endpoint."
    else:
        if not _is_loopback_ip(client_ip) and host_hdr not in allowed_hosts and host_only not in allowed_hosts:
            return False, "Forbidden non-loopback client IP on MCP endpoint."

    origin = (origin_header or "").strip()
    if origin and origin.lower() != "null":
        parsed_o = urlparse(origin)
        o_host = (parsed_o.hostname or "").lower()
        if o_host not in ("127.0.0.1", "localhost", "::1") and origin.lower() not in allowed_hosts:
            return False, "Forbidden browser Origin on MCP endpoint."
    return True, ""
MODE_TIERS: dict[str, frozenset[str]] = {
    "read_only": frozenset({"read"}),
    "standard": frozenset({"read", "standard"}),
    "full": frozenset({"read", "standard", "destructive"}),
}


class ConfirmationError(Exception):
    """Raised when a destructive tool's 2-step confirmation token is missing, expired, or mismatched."""


@dataclass
class _PendingConfirmation:
    action: str
    canonical_key: str
    expires_at: float


class ConfirmationStore:
    """Short-lived, single-use confirmation tokens bound to exact `(action, args)` JSON."""

    def __init__(self, ttl_seconds: float = 120.0, clock: Callable[[], float] = time.monotonic) -> None:
        self.ttl = float(ttl_seconds)
        self._clock = clock
        self._lock = threading.Lock()
        self._pending: dict[str, _PendingConfirmation] = {}

    @staticmethod
    def _make_key(action: str, args: dict[str, Any]) -> str:
        clean_args = {k: v for k, v in args.items() if k != "confirmation_token"}
        return json.dumps({"action": action, "args": clean_args}, sort_keys=True, separators=(",", ":"), default=str)

    def _purge(self, now: float) -> None:
        for tok in [t for t, item in self._pending.items() if item.expires_at <= now]:
            del self._pending[tok]
        while len(self._pending) >= 200:
            del self._pending[next(iter(self._pending))]

    def issue(self, action: str, args: dict[str, Any]) -> str:
        now = self._clock()
        token = secrets.token_urlsafe(24)
        with self._lock:
            self._purge(now)
            self._pending[token] = _PendingConfirmation(action, self._make_key(action, args), now + self.ttl)
        return token

    def consume(self, token: str, action: str, args: dict[str, Any]) -> None:
        now = self._clock()
        with self._lock:
            pending = self._pending.pop((token or "").strip(), None)
            self._purge(now)
        if pending is None:
            raise ConfirmationError(
                "Confirmation token is unknown, already used, or missing. Call the tool first without "
                "`confirmation_token` to obtain a fresh summary and single-use token."
            )
        if pending.expires_at <= now:
            raise ConfirmationError(
                f"Confirmation token expired (TTL is {int(self.ttl)}s). Call the tool again without "
                "`confirmation_token` to obtain a new token."
            )
        if pending.action != action or pending.canonical_key != self._make_key(action, args):
            raise ConfirmationError(
                "Confirmation token was issued for different arguments or a different tool, so it was "
                "discarded. Call the tool again without `confirmation_token` for a fresh summary and token."
            )


class McpAuditLog:
    """Append-only secret-redacted JSONL audit log stored inside `.state/`."""

    def __init__(self, log_path: Path) -> None:
        self.log_path = Path(log_path).resolve()
        self._lock = threading.Lock()

    def record(self, tool_name: str, args: dict[str, Any], ok: bool, mode: str) -> None:
        safe_args = {
            k: ("[REDACTED]" if "token" in k.lower() or "base64" in k.lower() else redact_secrets(str(v))[:200])
            for k, v in args.items()
        }
        entry = {
            "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "mode": mode,
            "tool": tool_name,
            "ok": bool(ok),
            "args": safe_args,
        }
        with self._lock:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


@dataclass(frozen=True)
class ToolSpec:
    name: str
    tier: str
    description: str
    input_schema: dict[str, Any]
    annotations: dict[str, bool]
    handler: Callable[[dict[str, Any]], dict[str, Any]]
    meta: dict[str, Any] | None = None


@dataclass(frozen=True)
class ResourceSpec:
    uri: str
    name: str
    title: str
    description: str
    mime_type: str
    reader: Callable[[], str]
    meta: dict[str, Any] | None = None


@dataclass(frozen=True)
class PromptSpec:
    name: str
    title: str
    description: str
    arguments: list[dict[str, Any]]
    renderer: Callable[[dict[str, Any]], str]


class StdlibMcpServer:
    """Spec-compliant MCP server supporting both Stdio and Streamable HTTP transports."""

    def __init__(
        self,
        *,
        name: str,
        title: str,
        version: str,
        instructions: str,
        mode: str,
        guide_uri: str,
        tools: list[ToolSpec],
        resources: list[ResourceSpec],
        prompts: list[PromptSpec],
        audit: McpAuditLog,
        confirm_ttl: int = 120,
    ) -> None:
        if mode not in MODE_TIERS:
            raise ValueError(f"Unsupported MCP mode `{mode}`. Expected one of {sorted(MODE_TIERS)}.")
        self.name = name
        self.title = title
        self.version = version
        self.instructions = instructions
        self.mode = mode
        self.guide_uri = guide_uri
        self.audit = audit
        self.confirm_ttl = confirm_ttl
        allowed_tiers = MODE_TIERS[mode]
        self._tools: dict[str, ToolSpec] = {t.name: t for t in tools if t.tier in allowed_tiers}
        self._resources: dict[str, ResourceSpec] = {r.uri: r for r in resources}
        self._prompts: dict[str, PromptSpec] = {p.name: p for p in prompts}

    @property
    def active_tool_names(self) -> list[str]:
        return list(self._tools.keys())

    def info(self, endpoint_url: str, token_set: bool = False) -> dict[str, Any]:
        return {
            "enabled": True,
            "name": self.name,
            "version": self.version,
            "mode": self.mode,
            "token_set": token_set,
            "endpoint_url": endpoint_url,
            "guide_resource": self.guide_uri,
            "resources": list(self._resources.keys()),
            "prompts": list(self._prompts.keys()),
            "tools": self.active_tool_names,
            "confirmation_ttl_seconds": self.confirm_ttl,
            "audit_log": str(self.audit.log_path),
        }

    def handle_jsonrpc(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        """Process a single JSON-RPC 2.0 message; returns `None` for notifications."""
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return {"jsonrpc": "2.0", "id": msg.get("id") if isinstance(msg, dict) else None, "error": {"code": -32600, "message": "Invalid JSON-RPC 2.0 request."}}
        method = str(msg.get("method") or "")
        has_id = "id" in msg and msg["id"] is not None
        req_id = msg.get("id")
        raw_params = msg.get("params")
        params: dict[str, Any] = raw_params if isinstance(raw_params, dict) else {}

        if not has_id or method.startswith("notifications/"):
            return None
        try:
            result = self._dispatch_method(method, params)
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except KeyError as exc:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32002, "message": str(exc)}}
        except ValueError as exc:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(exc)}}
        except NotImplementedError as exc:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": str(exc)}}

    def _dispatch_method(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if method == "initialize":
            req_ver = str(params.get("protocolVersion") or "")
            neg_ver = req_ver if req_ver in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]
            return {
                "protocolVersion": neg_ver,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                    "prompts": {"listChanged": False},
                },
                "serverInfo": {"name": self.name, "title": self.title, "version": self.version},
                "instructions": self.instructions,
            }
        if method == "ping":
            return {}
        if method == "tools/list":
            return {
                "tools": [
                    {
                        "name": t.name,
                        "description": t.description,
                        "inputSchema": t.input_schema,
                        "annotations": t.annotations,
                        **({"_meta": t.meta} if t.meta is not None else {}),
                    }
                    for t in self._tools.values()
                ]
            }
        if method == "tools/call":
            t_name = str(params.get("name") or "").strip()
            spec = self._tools.get(t_name)
            if spec is None:
                raise ValueError(f"Unknown or disabled MCP tool `{t_name}` in mode `{self.mode}`.")
            raw_args = params.get("arguments")
            call_args: dict[str, Any] = raw_args if isinstance(raw_args, dict) else {}
            res = dict(spec.handler(call_args))
            content_text = res.pop("_content_text", None)
            ok = bool(res.get("ok", True))
            self.audit.record(t_name, call_args, ok=ok, mode=self.mode)
            rendered_text = str(content_text) if content_text is not None else json.dumps(res, indent=2, ensure_ascii=False)
            return {
                "content": [{"type": "text", "text": rendered_text}],
                "structuredContent": res,
                "isError": not ok,
            }
        if method == "resources/list":
            return {
                "resources": [
                    {
                        "uri": r.uri,
                        "name": r.name,
                        "title": r.title,
                        "description": r.description,
                        "mimeType": r.mime_type,
                        **({"_meta": r.meta} if r.meta is not None else {}),
                    }
                    for r in self._resources.values()
                ]
            }
        if method == "resources/templates/list":
            return {"resourceTemplates": []}
        if method == "resources/read":
            uri = str(params.get("uri") or "").strip()
            r_spec = self._resources.get(uri)
            if r_spec is None:
                raise KeyError(f"Resource not found: {uri}")
            item: dict[str, Any] = {"uri": r_spec.uri, "mimeType": r_spec.mime_type, "text": r_spec.reader()}
            if r_spec.meta is not None:
                item["_meta"] = r_spec.meta
            return {"contents": [item]}
        if method == "prompts/list":
            return {
                "prompts": [
                    {"name": p.name, "title": p.title, "description": p.description, "arguments": p.arguments}
                    for p in self._prompts.values()
                ]
            }
        if method == "prompts/get":
            p_name = str(params.get("name") or "").strip()
            p_spec = self._prompts.get(p_name)
            if p_spec is None:
                raise ValueError(f"Unknown prompt `{p_name}`.")
            raw_pargs = params.get("arguments")
            p_args: dict[str, Any] = raw_pargs if isinstance(raw_pargs, dict) else {}
            return {
                "description": p_spec.description,
                "messages": [{"role": "user", "content": {"type": "text", "text": p_spec.renderer(p_args)}}],
            }
        raise NotImplementedError(f"Method not found: {method}")

    def serve_stdio(self) -> int:
        """Serve newline-delimited JSON-RPC 2.0 messages over stdin/stdout."""
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError as exc:
                err_resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
                sys.stdout.write(json.dumps(err_resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
                continue
            if isinstance(parsed, list):
                replies = [r for item in parsed if (r := self.handle_jsonrpc(item)) is not None]
                if replies:
                    sys.stdout.write(json.dumps(replies, ensure_ascii=False) + "\n")
                    sys.stdout.flush()
            else:
                resp = self.handle_jsonrpc(parsed)
                if resp is not None:
                    sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                    sys.stdout.flush()
        return 0

    def create_http_server(
        self,
        host: str = "127.0.0.1",
        port: int = 8795,
        bearer_token: str = "",
        allowed_hosts: tuple[str, ...] = (),
        trust_loopback_and_tailscale: bool = False,
    ) -> ThreadingHTTPServer:
        """Create a Streamable HTTP MCP server (`/mcp`, `/health`, `/api/mcp/info`) with token & Origin/Host guard."""
        mcp_srv = self
        expected_tok = (bearer_token or "").strip()
        extra_hosts = {h.lower() for h in allowed_hosts if h}

        class Handler(BaseHTTPRequestHandler):
            server_version = f"{mcp_srv.name}/{mcp_srv.version}"

            def log_message(self, fmt: str, *args: Any) -> None:
                return

            def _send_json(self, status: int, obj: Any) -> None:
                raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _check_guard(self) -> bool:
                client_ip = str(self.client_address[0]) if isinstance(self.client_address, tuple) and self.client_address else ""
                ok_guard, err_msg = check_http_request_guard(
                    bind_host=host,
                    client_ip=client_ip,
                    host_header=self.headers.get("Host") or "",
                    origin_header=self.headers.get("Origin") or "",
                    allowed_hosts=extra_hosts,
                    trust_loopback_and_tailscale=trust_loopback_and_tailscale,
                )
                if not ok_guard:
                    self._send_json(403, {"error": err_msg})
                    return False
                if expected_tok:
                    auth_hdr = (self.headers.get("Authorization") or "").strip()
                    provided = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else ""
                    if not provided or not hmac.compare_digest(provided.encode("utf-8"), expected_tok.encode("utf-8")):
                        self._send_json(401, {"error": "Unauthorized: valid Bearer token required."})
                        return False
                return True

            def do_GET(self) -> None:  # noqa: N802
                path = self.path.split("?", 1)[0].rstrip("/") or "/"
                if path == "/health":
                    self._send_json(200, {"ok": True, "name": mcp_srv.name, "version": mcp_srv.version, "mode": mcp_srv.mode})
                    return
                if path == "/api/mcp/info":
                    if not self._check_guard():
                        return
                    srv_addr = self.server.server_address
                    actual_port = srv_addr[1] if isinstance(srv_addr, tuple) else port
                    ep = f"http://{host}:{actual_port}/mcp"
                    self._send_json(200, mcp_srv.info(ep, token_set=bool(expected_tok)))
                    return
                if path == "/mcp":
                    self._send_json(405, {"error": "Use HTTP POST /mcp for stateless Streamable HTTP JSON-RPC."})
                    return
                self._send_json(404, {"error": "Not found."})

            def do_POST(self) -> None:  # noqa: N802
                path = self.path.split("?", 1)[0].rstrip("/")
                if path != "/mcp":
                    self._send_json(404, {"error": "Not found."})
                    return
                if not self._check_guard():
                    return
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0 or length > 10 * 1024 * 1024:
                    self._send_json(400, {"error": "Invalid Content-Length."})
                    return
                raw_body = self.rfile.read(length).decode("utf-8", errors="replace")
                try:
                    parsed = json.loads(raw_body)
                except json.JSONDecodeError as exc:
                    self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}})
                    return
                if isinstance(parsed, list):
                    replies = [r for item in parsed if (r := mcp_srv.handle_jsonrpc(item)) is not None]
                    if not replies:
                        self.send_response(202)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    self._send_json(200, replies)
                    return
                resp = mcp_srv.handle_jsonrpc(parsed)
                if resp is None:
                    self.send_response(202)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self._send_json(200, resp)

        return ThreadingHTTPServer((host, port), Handler)
