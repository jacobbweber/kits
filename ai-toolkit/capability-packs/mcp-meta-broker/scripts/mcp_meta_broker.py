#!/usr/bin/env python3
"""3-Tool MCP Meta-Broker Server (`stdio` + Streamable HTTP) and direct Skill CLI."""

from __future__ import annotations

import argparse
import hmac
import ipaddress
import json
import sys
from collections.abc import Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from broker_client import BrokerEngine  # noqa: E402

SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
BROKER_VERSION = "1.0.0"
_TAILSCALE_V4 = ipaddress.ip_network("100.64.0.0/10")
_TAILSCALE_V6 = ipaddress.ip_network("fd7a:115c:a1e0::/48")


def _is_loopback_or_tailscale_ip(ip_str: str) -> bool:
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

BROKER_TOOLS: tuple[dict[str, Any], ...] = (
    {
        "name": "list_packs",
        "description": "List registered MCP packs from hot-reloaded `packs.json` (`id`, `when_to_use`, `transport`, optional `probe_health`).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "probe_health": {"type": "boolean", "description": "Probe live reachability of enabled packs."},
            },
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
    },
    {
        "name": "open_pack",
        "description": "Load `<pack>://guide` and compact tool signatures (or a specific `resource_uri`) before calling unfamiliar tools in `pack`.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pack": {"type": "string", "description": "Pack id (e.g. 'wiki', 'memory')."},
                "include_schemas": {"type": "boolean", "description": "Include verbose raw JSON inputSchemas (default false; compact signatures are returned by default)."},
                "resource_uri": {"type": "string", "description": "Optional sub-resource URI to read."},
            },
            "required": ["pack"],
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
    },
    {
        "name": "call_pack_tool",
        "description": "Call `tool` on `pack` with `arguments` (injects auth, scrubs secrets, preserves 2-step `confirmation_token` replies).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pack": {"type": "string", "description": "Pack id."},
                "tool": {"type": "string", "description": "Tool name from `open_pack`."},
                "arguments": {"type": "object", "description": "Tool arguments object."},
            },
            "required": ["pack", "tool"],
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
    },
)


class MetaBrokerMcpServer:
    """JSON-RPC 2.0 MCP server exposing the frozen 3-tool Meta-Broker surface."""

    def __init__(self, engine: BrokerEngine) -> None:
        self.engine = engine
        self.name = "mcp-meta-broker"
        self.title = "3-Tool MCP Meta-Broker"
        self.version = BROKER_VERSION

    def instructions(self) -> str:
        pulse = self.engine.soul_pulse_line()
        prefix = f"{pulse} " if pulse else ""
        return (
            prefix
            + "Dynamic 3-tool MCP Meta-Broker (`list_packs`, `open_pack`, `call_pack_tool`). Call `open_pack(pack)` "
            "first, then ALWAYS invoke backend tools via `call_pack_tool(pack=..., tool=..., arguments={...})` "
            "(never call a backend tool name directly). " + self.engine.handshake_catalog_line()
        )

    def guide_markdown(self) -> str:
        listed = self.engine.list_packs(probe_health=False)
        pack_lines = "\n".join(
            f"- **`{p['id']}`** ({p['title']}, {p['transport']}) — {p['when_to_use']} *(guide: `{p['guide_uri']}`)*"
            for p in listed["packs"]
        ) or "- *(No packs registered yet in `packs.json`.)*"
        return (
            "# MCP Meta-Broker Guide (`broker://guide`)\n\n"
            "## How Progressive Tool Disclosure Works\n"
            "1. Call **`list_packs()`** whenever you want to check newly hot-registered packs or probe live health.\n"
            "2. Call **`open_pack(pack='<id>')`** to load that server's `<pack>://guide` runbook and tool JSON schemas "
            "at the tail of the conversation without mutating top-level `tools[]`.\n"
            "3. Call **`call_pack_tool(pack='<id>', tool='<tool>', arguments={...})`** to run tools. If a tool returns "
            "`status: 'confirmation_required'` and a `confirmation_token`, pause and ask the human before calling again.\n\n"
            f"## Currently Registered Packs (`{listed['packs_file']}`)\n{pack_lines}\n"
        )

    def handle_jsonrpc(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = str(msg.get("method") or "")
        if "id" not in msg:
            return None
        req_id = msg["id"]
        raw_params = msg.get("params")
        params: dict[str, Any] = raw_params if isinstance(raw_params, dict) else {}

        if method == "initialize":
            client_proto = str(params.get("protocolVersion") or SUPPORTED_PROTOCOLS[0])
            negotiated = client_proto if client_proto in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": negotiated,
                    "capabilities": {
                        "resources": {"listChanged": False},
                        "tools": {"listChanged": False},
                    },
                    "serverInfo": {"name": self.name, "title": self.title, "version": self.version},
                    "instructions": self.instructions(),
                },
            }
        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "resources/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "resources": [{
                        "uri": "broker://guide",
                        "name": "broker_guide",
                        "title": "MCP Meta-Broker Operating Guide",
                        "description": "How to discover, open, and invoke registered MCP Capability Packs.",
                        "mimeType": "text/markdown",
                    }]
                },
            }
        if method == "resources/templates/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"resourceTemplates": []}}
        if method == "resources/read":
            uri = str(params.get("uri") or "")
            if uri != "broker://guide":
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown resource `{uri}`."}}
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"contents": [{"uri": uri, "mimeType": "text/markdown", "text": self.guide_markdown()}]},
            }
        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": list(BROKER_TOOLS)}}
        if method == "tools/call":
            tname = str(params.get("name") or "")
            raw_args = params.get("arguments")
            if raw_args is not None and not isinstance(raw_args, dict):
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "`arguments` must be an object."}}
            targs = dict(raw_args or {})
            if tname == "list_packs":
                payload = self.engine.list_packs(probe_health=bool(targs.get("probe_health", False)))
            elif tname == "open_pack":
                payload = self.engine.open_pack(
                    pack=str(targs.get("pack") or ""),
                    include_schemas=bool(targs.get("include_schemas", False)),
                    resource_uri=str(targs.get("resource_uri") or ""),
                )
            elif tname == "call_pack_tool":
                nested = targs.get("arguments")
                if nested is not None and not isinstance(nested, dict):
                    payload = {"ok": False, "error": "`arguments` inside `call_pack_tool` must be a JSON object."}
                else:
                    payload = self.engine.call_pack_tool(
                        pack=str(targs.get("pack") or ""),
                        tool=str(targs.get("tool") or ""),
                        arguments=nested or {},
                    )
            else:
                payload = {
                    "ok": False,
                    "error": (
                        f"`{tname}` is a pack tool, NOT a top-level broker tool. Call `call_pack_tool` with "
                        f'{{"pack": "<pack_id>", "tool": "{tname}", "arguments": {json.dumps(targs)}}} instead.'
                    ),
                }
            is_err = not bool(payload.get("ok", True))
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
                    "structuredContent": payload,
                    "isError": is_err,
                },
            }
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

    def serve_stdio(self) -> int:
        try:
            for raw_line in sys.stdin:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError as exc:
                    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}) + "\n")
                    sys.stdout.flush()
                    continue
                if isinstance(msg, dict):
                    resp = self.handle_jsonrpc(msg)
                    if resp is not None:
                        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                        sys.stdout.flush()
        finally:
            self.engine.close()
        return 0

    def create_http_server(
        self,
        host: str = "127.0.0.1",
        port: int = 8791,
        bearer_token: str = "",
        trust_loopback_and_tailscale: bool = False,
    ) -> ThreadingHTTPServer:
        broker_srv = self
        expected_tok = (bearer_token or "").strip()
        is_loopback = host in ("127.0.0.1", "localhost", "::1")
        if not is_loopback and not expected_tok and not trust_loopback_and_tailscale:
            raise ValueError(f"Refusing to bind Meta-Broker HTTP server to non-loopback `{host}` without a Bearer token.")
        allowed_hosts = {"127.0.0.1", "localhost", "[::1]", host.lower()}

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: Any) -> None:
                return

            def _send_json(self, status: int, body: dict[str, Any] | None) -> None:
                raw = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else b""
                self.send_response(status)
                if body is not None:
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                if raw:
                    self.wfile.write(raw)

            def _check_guard(self) -> bool:
                host_hdr = (self.headers.get("Host") or "").strip().lower()
                host_only = host_hdr.rsplit(":", 1)[0] if ":" in host_hdr and not host_hdr.endswith("]") else host_hdr
                if is_loopback and host_only not in allowed_hosts:
                    self._send_json(403, {"error": f"Forbidden Host header `{host_hdr}`."})
                    return False
                origin = (self.headers.get("Origin") or "").strip()
                if origin:
                    orig_host = (urlparse(origin).hostname or "").lower()
                    same_non_loopback = (not is_loopback) and bool(orig_host) and orig_host == host_only
                    if orig_host not in allowed_hosts and not same_non_loopback:
                        self._send_json(403, {"error": f"Forbidden cross-site Origin `{origin}`."})
                        return False
                peer_ip = str(self.client_address[0]) if isinstance(self.client_address, tuple) and self.client_address else ""
                if trust_loopback_and_tailscale and _is_loopback_or_tailscale_ip(peer_ip):
                    return True
                if expected_tok:
                    auth_hdr = (self.headers.get("Authorization") or "").strip()
                    provided = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else ""
                    if not provided or not hmac.compare_digest(provided.encode("utf-8"), expected_tok.encode("utf-8")):
                        self._send_json(401, {"error": "Unauthorized: valid Bearer token required."})
                        return False
                elif not is_loopback:
                    self._send_json(401, {"error": "Unauthorized: untrusted peer without Bearer token."})
                    return False
                return True

            def do_GET(self) -> None:  # noqa: N802
                path = self.path.split("?", 1)[0].rstrip("/") or "/"
                if path == "/health":
                    self._send_json(200, {"ok": True, "name": broker_srv.name, "version": broker_srv.version})
                    return
                if path == "/api/mcp/info":
                    if not self._check_guard():
                        return
                    listed = broker_srv.engine.list_packs(probe_health=False)
                    self._send_json(200, {
                        "enabled": True,
                        "name": broker_srv.name,
                        "version": broker_srv.version,
                        "token_set": bool(expected_tok),
                        "tools": [t["name"] for t in BROKER_TOOLS],
                        "packs": [p["id"] for p in listed["packs"]],
                    })
                    return
                if path == "/mcp":
                    self._send_json(405, {"error": "Use HTTP POST /mcp for Streamable HTTP JSON-RPC."})
                    return
                self._send_json(404, {"error": "Not found."})

            def do_POST(self) -> None:  # noqa: N802
                if self.path.split("?", 1)[0].rstrip("/") != "/mcp":
                    self._send_json(404, {"error": "Not found."})
                    return
                if not self._check_guard():
                    return
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0 or length > 8 * 1024 * 1024:
                    self._send_json(400, {"error": "Invalid Content-Length."})
                    return
                try:
                    msg = json.loads(self.rfile.read(length).decode("utf-8", errors="replace"))
                except json.JSONDecodeError as exc:
                    self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}})
                    return
                resp = broker_srv.handle_jsonrpc(msg) if isinstance(msg, dict) else None
                if resp is None:
                    self._send_json(202, None)
                else:
                    self._send_json(200, resp)

        return ThreadingHTTPServer((host, port), _Handler)


def main(argv: Sequence[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    subcommands = {"list-packs", "list_packs", "open-pack", "open_pack", "call-tool", "call_tool"}

    if any(tok in subcommands for tok in raw_argv):
        parser = argparse.ArgumentParser(prog="mcp_meta_broker.py", description="Direct CLI for the 3-Tool MCP Meta-Broker.")
        parser.add_argument("--packs-file", default=None)
        parser.add_argument("--state-dir", default=None)
        sub = parser.add_subparsers(dest="subcommand", required=True)

        p_ls = sub.add_parser("list-packs", aliases=["list_packs"])
        p_ls.add_argument("--probe-health", action="store_true")

        p_op = sub.add_parser("open-pack", aliases=["open_pack"])
        p_op.add_argument("--pack", required=True)
        p_op.add_argument("--include-schemas", action="store_true")
        p_op.add_argument("--no-schemas", action="store_true")
        p_op.add_argument("--resource-uri", default="")

        p_ct = sub.add_parser("call-tool", aliases=["call_tool"])
        p_ct.add_argument("--pack", required=True)
        p_ct.add_argument("--tool", required=True)
        p_ct.add_argument("--args", default="{}")

        ns = parser.parse_args(raw_argv)
        engine = BrokerEngine(packs_file=ns.packs_file, state_dir=ns.state_dir)
        try:
            cmd = str(ns.subcommand).replace("-", "_")
            if cmd == "list_packs":
                res = engine.list_packs(probe_health=ns.probe_health)
            elif cmd == "open_pack":
                res = engine.open_pack(pack=ns.pack, include_schemas=bool(ns.include_schemas and not ns.no_schemas), resource_uri=ns.resource_uri)
            else:
                parsed_args = json.loads(ns.args)
                if not isinstance(parsed_args, dict):
                    raise SystemExit("`--args` must decode to a JSON object.")
                res = engine.call_pack_tool(pack=ns.pack, tool=ns.tool, arguments=parsed_args)
            print(json.dumps(res, ensure_ascii=False))
            return 0 if res.get("ok") else 1
        finally:
            engine.close()

    srv_parser = argparse.ArgumentParser(prog="mcp_meta_broker.py", description="Run the 3-Tool MCP Meta-Broker server.")
    srv_parser.add_argument("--packs-file", default=None)
    srv_parser.add_argument("--state-dir", default=None)
    srv_parser.add_argument("--stdio", action="store_true", help="Serve MCP over stdio (default).")
    srv_parser.add_argument("--http", action="store_true", help="Serve stateless Streamable HTTP at POST /mcp.")
    srv_parser.add_argument("--host", default="127.0.0.1")
    srv_parser.add_argument("--port", type=int, default=8791)
    srv_parser.add_argument("--token-env", default="BROKER_MCP_TOKEN")
    srv_parser.add_argument("--trust-loopback-and-tailscale", action="store_true")
    ns_srv = srv_parser.parse_args(raw_argv)

    engine = BrokerEngine(packs_file=ns_srv.packs_file, state_dir=ns_srv.state_dir)
    mcp_srv = MetaBrokerMcpServer(engine)
    if ns_srv.http:
        tok = engine.secrets.resolve(ns_srv.token_env) if ns_srv.token_env else ""
        httpd = mcp_srv.create_http_server(
            host=ns_srv.host,
            port=ns_srv.port,
            bearer_token=tok,
            trust_loopback_and_tailscale=ns_srv.trust_loopback_and_tailscale,
        )
        srv_addr = httpd.server_address
        actual_port = srv_addr[1] if isinstance(srv_addr, tuple) else ns_srv.port
        sys.stderr.write(f"[mcp-meta-broker] Serving Streamable HTTP at http://{ns_srv.host}:{actual_port}/mcp\n")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            httpd.server_close()
            engine.close()
        return 0
    return mcp_srv.serve_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
