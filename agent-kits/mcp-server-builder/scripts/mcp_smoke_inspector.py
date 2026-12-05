#!/usr/bin/env python3
"""
Zero-dependency, cross-platform MCP smoke inspector for stdio and Streamable HTTP servers.

Safely performs:
  1. Bounded initialize + notifications/initialized JSON-RPC 2.0 handshake (never hangs)
  2. Detection of illegal non-JSON stdout noise on stdio servers
  3. tools/list retrieval + ergonomic lint audit (snake_case prefix, descriptions, annotations)
  4. Optional read-only tools/call smoke invocation (--call 'tool_name={"arg": 1}')

Examples:
    python scripts/mcp_smoke_inspector.py --stdio "python server.py"
    python scripts/mcp_smoke_inspector.py --stdio "node dist/index.js" --call 'service_ping={}'
    python scripts/mcp_smoke_inspector.py --url "http://127.0.0.1:8000/mcp" --header "Authorization=Bearer dev"
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import re
import shlex
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Any

PROTOCOL_VERSION = "2025-03-26"
SNAKE_PREFIX_RE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)+$")
REQUIRED_ANNOTATIONS = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")


def parse_kv_list(items: list[str] | None, label: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"Invalid {label} '{item}' (expected KEY=VALUE)")
        k, v = item.split("=", 1)
        out[k.strip()] = v.strip()
    return out


class StdioJsonRpcClient:
    """Bounded line-delimited JSON-RPC client over subprocess stdio (works on Windows & POSIX)."""

    def __init__(self, command_str: str, extra_env: dict[str, str], timeout: float) -> None:
        self.timeout = timeout
        self.stdout_noise: list[str] = []
        self._msg_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self._stderr_lines: list[str] = []

        env = os.environ.copy()
        env.update(extra_env)
        cmd_parts = shlex.split(command_str, posix=(os.name != "nt"))
        if os.name == "nt":
            # Strip surrounding quotes left by non-posix shlex on Windows
            cmd_parts = [p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in ('"', "'") else p for p in cmd_parts]

        self.proc = subprocess.Popen(
            cmd_parts,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
        )
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()

    def _read_stdout(self) -> None:
        assert self.proc.stdout is not None
        for raw in self.proc.stdout:
            line = raw.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
                if isinstance(parsed, dict):
                    self._msg_queue.put(parsed)
                else:
                    self.stdout_noise.append(line[:200])
            except json.JSONDecodeError:
                self.stdout_noise.append(line[:200])

    def _read_stderr(self) -> None:
        assert self.proc.stderr is not None
        for raw in self.proc.stderr:
            if len(self._stderr_lines) < 50:
                self._stderr_lines.append(raw.rstrip())

    def send(self, payload: dict[str, Any]) -> None:
        if self.proc.poll() is not None:
            stderr_tail = "\n".join(self._stderr_lines[-10:])
            raise RuntimeError(f"Server exited prematurely (code {self.proc.returncode}). Stderr:\n{stderr_tail}")
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(payload) + "\n")
        self.proc.stdin.flush()

    def request(self, req_id: int, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        msg: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        self.send(msg)

        deadline = time.monotonic() + self.timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                stderr_tail = "\n".join(self._stderr_lines[-10:])
                raise TimeoutError(f"Timed out after {self.timeout}s waiting for '{method}'. Stderr:\n{stderr_tail}")
            if self.proc.poll() is not None and self._msg_queue.empty():
                stderr_tail = "\n".join(self._stderr_lines[-10:])
                raise RuntimeError(f"Server exited before replying to '{method}'. Stderr:\n{stderr_tail}")
            try:
                resp = self._msg_queue.get(timeout=min(0.25, remaining))
            except queue.Empty:
                continue
            if resp.get("id") == req_id:
                if "error" in resp:
                    raise RuntimeError(f"JSON-RPC error on '{method}': {resp['error']}")
                return resp.get("result", {})

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        msg: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self.send(msg)

    def close(self) -> None:
        if self.proc.poll() is None:
            try:
                if self.proc.stdin:
                    self.proc.stdin.close()
                self.proc.terminate()
                self.proc.wait(timeout=3)
            except Exception:
                self.proc.kill()


class StreamableHttpJsonRpcClient:
    """Minimal Streamable HTTP JSON-RPC client supporting both application/json and text/event-stream replies."""

    def __init__(self, url: str, headers: dict[str, str], timeout: float) -> None:
        self.url = url
        self.headers = headers
        self.timeout = timeout
        self.session_id: str | None = None
        self.stdout_noise: list[str] = []

    def _post(self, payload: dict[str, Any], expect_reply: bool) -> dict[str, Any]:
        req_headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            **self.headers,
        }
        if self.session_id:
            req_headers["Mcp-Session-Id"] = self.session_id

        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers=req_headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id")
                if sid:
                    self.session_id = sid
                if not expect_reply or resp.status == 202:
                    return {}
                ctype = resp.headers.get("Content-Type", "")
                body = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise RuntimeError(f"HTTP {exc.code} from {self.url}: {detail}") from exc

        if "text/event-stream" in ctype:
            for line in body.splitlines():
                if line.startswith("data:"):
                    data_str = line[5:].strip()
                    if data_str:
                        parsed = json.loads(data_str)
                        if parsed.get("id") == payload.get("id"):
                            if "error" in parsed:
                                raise RuntimeError(f"JSON-RPC error: {parsed['error']}")
                            return parsed.get("result", {})
            raise RuntimeError("No matching JSON-RPC frame found in SSE response stream.")

        parsed = json.loads(body)
        if "error" in parsed:
            raise RuntimeError(f"JSON-RPC error: {parsed['error']}")
        return parsed.get("result", {})

    def request(self, req_id: int, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        msg: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        return self._post(msg, expect_reply=True)

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        msg: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self._post(msg, expect_reply=False)

    def close(self) -> None:
        pass


def lint_tools(tools: list[dict[str, Any]]) -> list[str]:
    warnings: list[str] = []
    for tool in tools:
        name = tool.get("name", "<unnamed>")
        desc = (tool.get("description") or "").strip()
        annotations = tool.get("annotations") or {}

        if not SNAKE_PREFIX_RE.match(name):
            warnings.append(f"Tool '{name}': prefer '{{service}}_{{verb}}_{{resource}}' snake_case naming")
        if len(desc) < 20:
            warnings.append(f"Tool '{name}': description is missing or too short (<20 chars)")
        missing_ann = [k for k in REQUIRED_ANNOTATIONS if k not in annotations]
        if missing_ann:
            warnings.append(f"Tool '{name}': missing annotations {missing_ann}")
    return warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Bounded smoke inspector & linter for MCP servers.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--stdio", help="Command string to launch a local stdio MCP server (e.g. 'python server.py')")
    group.add_argument("--url", help="Streamable HTTP MCP endpoint URL (e.g. 'http://127.0.0.1:8000/mcp')")
    parser.add_argument("--env", action="append", help="Extra KEY=VALUE env var for --stdio (repeatable)")
    parser.add_argument("--header", action="append", help="Extra KEY=VALUE HTTP header for --url (repeatable)")
    parser.add_argument("--call", help="Optional tool smoke call formatted as tool_name={\"json\":\"args\"}")
    parser.add_argument("--timeout", type=float, default=10.0, help="Per-request timeout in seconds (default: 10)")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if ergonomic lint warnings are found")
    args = parser.parse_args()

    client: StdioJsonRpcClient | StreamableHttpJsonRpcClient | None = None
    try:
        if args.stdio:
            client = StdioJsonRpcClient(args.stdio, parse_kv_list(args.env, "--env"), args.timeout)
        else:
            client = StreamableHttpJsonRpcClient(args.url, parse_kv_list(args.header, "--header"), args.timeout)

        init_res = client.request(
            1,
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "mcp-smoke-inspector", "version": "1.0.0"},
            },
        )
        client.notify("notifications/initialized")
        srv_info = init_res.get("serverInfo", {})
        print(f"OK Handshake: {srv_info.get('name', 'unknown')} v{srv_info.get('version', '?')} (protocol {init_res.get('protocolVersion')})")

        tools_res = client.request(2, "tools/list", {})
        tools = tools_res.get("tools", [])
        print(f"OK Discovered {len(tools)} tool(s):")
        for t in tools:
            print(f"  - {t.get('name')}: {(t.get('description') or '').splitlines()[0][:90]}")

        if client.stdout_noise:
            print(f"ERROR: Detected {len(client.stdout_noise)} non-JSON line(s) leaked to stdout on stdio:", file=sys.stderr)
            for sample in client.stdout_noise[:5]:
                print(f"  stdout> {sample}", file=sys.stderr)
            return 1

        warnings = lint_tools(tools)
        if warnings:
            print(f"\nErgonomic Audit ({len(warnings)} warning(s)):")
            for w in warnings:
                print(f"  WARN: {w}")
            if args.strict:
                return 1
        else:
            print("\nErgonomic Audit: 0 warnings (naming, descriptions, and annotations clean).")

        if args.call:
            if "=" not in args.call:
                raise ValueError("--call must be formatted as tool_name={...json...}")
            t_name, raw_json = args.call.split("=", 1)
            call_res = client.request(3, "tools/call", {"name": t_name.strip(), "arguments": json.loads(raw_json)})
            print(f"\nOK Tool Call '{t_name.strip()}' (isError={call_res.get('isError', False)}):")
            print(json.dumps(call_res.get("content", []), indent=2)[:1000])

        return 0
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    raise SystemExit(main())
