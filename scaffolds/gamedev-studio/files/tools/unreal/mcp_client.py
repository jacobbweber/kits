"""Single-writer Python Streamable HTTP client for Unreal Engine 5.8 native MCP (:8000/mcp)."""
from __future__ import annotations

import json
import re
import urllib.request
import urllib.error
from typing import Any


class UnrealMCP:
    def __init__(self, url: str = "http://127.0.0.1:8000/mcp", timeout: int = 120):
        self.url = url
        self.timeout = timeout
        self.session_id: str | None = None
        self._id = 0
        self._init_session()

    def _post(self, payload: dict[str, Any]) -> tuple[str, dict[str, str]]:
        data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(self.url, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return raw, resp_headers

    def _expand(self, raw: str) -> dict[str, Any]:
        m = re.search(r"data:\s*(\{.*\})", raw, re.DOTALL)
        text = m.group(1) if m else raw
        return json.loads(text)

    def _init_session(self) -> None:
        self._id += 1
        raw, hdrs = self._post({
            "jsonrpc": "2.0",
            "id": self._id,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "studio-mcp-py", "version": "1.0.0"},
            },
        })
        self.session_id = hdrs.get("mcp-session-id")
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except Exception:
            pass

    def _rpc(self, name: str, arguments: dict[str, Any]) -> Any:
        self._id += 1
        raw, _ = self._post({
            "jsonrpc": "2.0",
            "id": self._id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        })
        parsed = self._expand(raw)
        if "error" in parsed:
            raise RuntimeError(f"MCP RPC error: {json.dumps(parsed['error'])}")
        res = parsed.get("result", {})
        if res.get("isError"):
            texts = [c.get("text", "") for c in res.get("content", []) if c.get("text")]
            raise RuntimeError(f"MCP tool error ({name}): " + "\n".join(texts))
        texts = [c.get("text", "") for c in res.get("content", []) if c.get("text")]
        joined = "\n".join(texts)
        try:
            return json.loads(joined)
        except Exception:
            return joined

    def list_toolsets(self) -> str:
        return str(self._rpc("list_toolsets", {}))

    def describe(self, toolset: str) -> Any:
        return self._rpc("describe_toolset", {"toolset_name": toolset})

    def call(self, toolset: str, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        return self._rpc("call_tool", {
            "toolset_name": toolset,
            "tool_name": tool,
            "arguments": arguments or {},
        })
