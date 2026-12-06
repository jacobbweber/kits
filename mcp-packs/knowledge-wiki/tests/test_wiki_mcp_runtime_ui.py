"""Unit tests for MCP Apps `_meta`, protocol `2025-06-18`, and Tailscale HTTP guard in `wiki_mcp_runtime`."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import wiki_mcp_runtime as rt  # noqa: E402


class TestWikiMcpRuntimeUi(unittest.TestCase):
    def _build_server(self, tmp_dir: Path) -> rt.StdlibMcpServer:
        audit = rt.McpAuditLog(tmp_dir / "audit.jsonl")
        ui_meta = {
            "ui": {"resourceUri": "ui://knowledge-wiki/explorer.html", "visibility": ["model", "app"]},
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "aux_pane", "title": "Knowledge Wiki"},
                    {"type": "global", "title": "Knowledge Wiki"},
                ]
            },
        }
        tools = [
            rt.ToolSpec(
                name="open_wiki",
                tier="read",
                description="Open Knowledge Wiki UI.",
                input_schema={"type": "object", "properties": {}},
                annotations={"readOnlyHint": True},
                handler=lambda _a: {"ok": True, "greeting": "hello"},
                meta=ui_meta,
            ),
            rt.ToolSpec(
                name="plain_tool",
                tier="read",
                description="Plain tool without UI metadata.",
                input_schema={"type": "object", "properties": {}},
                annotations={"readOnlyHint": True},
                handler=lambda _a: {"ok": True},
            ),
        ]
        resources = [
            rt.ResourceSpec(
                uri="ui://knowledge-wiki/explorer.html",
                name="Knowledge Wiki Explorer",
                title="Knowledge Wiki",
                description="Self-contained MCP App HTML.",
                mime_type="text/html;profile=mcp-app",
                reader=lambda: "<!doctype html><html><body>Wiki</body></html>",
                meta={"ui": {"prefersBorder": False}},
            ),
            rt.ResourceSpec(
                uri="wiki://guide",
                name="Guide",
                title="Guide",
                description="Plain guide.",
                mime_type="text/markdown",
                reader=lambda: "# Guide",
            ),
        ]
        return rt.StdlibMcpServer(
            name="wiki-ui-mcp",
            title="Knowledge Wiki UI",
            version="1.0.0",
            instructions="Read-only Knowledge Wiki UI server.",
            mode="read_only",
            guide_uri="wiki://guide",
            tools=tools,
            resources=resources,
            prompts=[],
            audit=audit,
        )

    def test_protocol_version_and_meta_serialization(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            srv = self._build_server(Path(tmp))

            init_resp = srv.handle_jsonrpc(
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}
            )
            self.assertIsNotNone(init_resp)
            assert init_resp is not None
            self.assertEqual(init_resp["result"]["protocolVersion"], "2025-06-18")
            self.assertIn("resources", init_resp["result"]["capabilities"])

            t_resp = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
            assert t_resp is not None
            tools_by_name = {t["name"]: t for t in t_resp["result"]["tools"]}
            self.assertEqual(
                tools_by_name["open_wiki"]["_meta"]["ui"]["resourceUri"],
                "ui://knowledge-wiki/explorer.html",
            )
            self.assertNotIn("_meta", tools_by_name["plain_tool"])

            r_resp = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 3, "method": "resources/list", "params": {}})
            assert r_resp is not None
            res_by_uri = {r["uri"]: r for r in r_resp["result"]["resources"]}
            self.assertEqual(res_by_uri["ui://knowledge-wiki/explorer.html"]["_meta"], {"ui": {"prefersBorder": False}})
            self.assertNotIn("_meta", res_by_uri["wiki://guide"])

            read_resp = srv.handle_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "resources/read",
                    "params": {"uri": "ui://knowledge-wiki/explorer.html"},
                }
            )
            assert read_resp is not None
            content_item = read_resp["result"]["contents"][0]
            self.assertEqual(content_item["mimeType"], "text/html;profile=mcp-app")
            self.assertEqual(content_item["_meta"], {"ui": {"prefersBorder": False}})

    def test_is_loopback_or_tailscale_ip_helper(self) -> None:
        self.assertTrue(rt.is_loopback_or_tailscale_ip("127.0.0.1"))
        self.assertTrue(rt.is_loopback_or_tailscale_ip("::1"))
        self.assertTrue(rt.is_loopback_or_tailscale_ip("100.64.10.20"))
        self.assertTrue(rt.is_loopback_or_tailscale_ip("::ffff:100.100.1.2"))
        self.assertTrue(rt.is_loopback_or_tailscale_ip("fd7a:115c:a1e0::1"))
        self.assertFalse(rt.is_loopback_or_tailscale_ip("192.168.1.50"))
        self.assertFalse(rt.is_loopback_or_tailscale_ip("8.8.8.8"))
        self.assertFalse(rt.is_loopback_or_tailscale_ip("not-an-ip"))

    def test_tailscale_and_origin_http_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            srv = self._build_server(Path(tmp))
            http_srv = srv.create_http_server(
                host="127.0.0.1",
                port=0,
                bearer_token="test-tok",
                trust_loopback_and_tailscale=True,
            )
            port = http_srv.server_address[1]
            thread = threading.Thread(target=http_srv.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{port}/mcp"
                payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}).encode("utf-8")

                # 1. Trusted peer IP (loopback/Tailscale) with non-loopback Host header + Origin: null -> 200
                req_ok = urllib.request.Request(
                    url,
                    data=payload,
                    headers={
                        "Content-Type": "application/json",
                        "Host": f"100.64.1.5:{port}",
                        "Origin": "null",
                        "Authorization": "Bearer test-tok",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req_ok, timeout=2.0) as resp:
                    self.assertEqual(resp.status, 200)

                # 2. Cross-site Origin header -> 403 Forbidden
                req_bad_origin = urllib.request.Request(
                    url,
                    data=payload,
                    headers={
                        "Content-Type": "application/json",
                        "Origin": "https://evil.example",
                        "Authorization": "Bearer test-tok",
                    },
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_origin:
                    urllib.request.urlopen(req_bad_origin, timeout=2.0)
                self.assertEqual(ctx_origin.exception.code, 403)

                # 3. Missing/wrong bearer token -> 401 Unauthorized
                req_unauth = urllib.request.Request(
                    url,
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_auth:
                    urllib.request.urlopen(req_unauth, timeout=2.0)
                self.assertEqual(ctx_auth.exception.code, 401)
            finally:
                http_srv.shutdown()
                http_srv.server_close()

            # 4. Untrusted non-Tailscale client IP rejected with 403 when binding 0.0.0.0 without allowed_hosts
            self.assertFalse(
                rt.check_http_request_guard(
                    bind_host="0.0.0.0",
                    client_ip="192.168.1.50",
                    host_header="192.168.1.10:8795",
                    origin_header="",
                    allowed_hosts=set(),
                    trust_loopback_and_tailscale=True,
                )[0]
            )
            # 5. Tailscale client IP allowed when binding 0.0.0.0 under trust_loopback_and_tailscale=True
            self.assertTrue(
                rt.check_http_request_guard(
                    bind_host="0.0.0.0",
                    client_ip="100.64.10.20",
                    host_header="100.64.1.5:8795",
                    origin_header="",
                    allowed_hosts=set(),
                    trust_loopback_and_tailscale=True,
                )[0]
            )

    def test_ipv6_loopback_host_and_non_loopback_bind_fail_closed(self) -> None:
        # IPv6 loopback Host header `[::1]:8795` must be accepted on loopback bind
        self.assertTrue(
            rt.check_http_request_guard(
                bind_host="::1",
                client_ip="::1",
                host_header="[::1]:8795",
                origin_header="",
                allowed_hosts=set(),
                trust_loopback_and_tailscale=False,
            )[0]
        )
        # Binding 0.0.0.0 WITHOUT trust_loopback_and_tailscale must NOT fail open to arbitrary LAN/WAN IPs
        self.assertFalse(
            rt.check_http_request_guard(
                bind_host="0.0.0.0",
                client_ip="192.168.1.50",
                host_header="192.168.1.10:8795",
                origin_header="",
                allowed_hosts=set(),
                trust_loopback_and_tailscale=False,
            )[0]
        )


if __name__ == "__main__":
    unittest.main()
