#!/usr/bin/env python3
"""Zero-dependency cross-OS `stdio` -> Streamable HTTP MCP bridge with Bearer auth."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


def _load_env_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        ln = raw.strip()
        if not ln or ln.startswith("#") or "=" not in ln:
            continue
        k, _, v = ln.partition("=")
        out[k.strip()] = v.strip().strip("'\"")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Relay MCP JSON-RPC 2.0 from stdio to a Streamable HTTP /mcp URL.")
    ap.add_argument("--url", required=True, help="Remote Streamable HTTP MCP endpoint (e.g. http://127.0.0.1:8791/mcp).")
    ap.add_argument("--token-env", default="BROKER_MCP_TOKEN", help="Env var holding Bearer token.")
    ap.add_argument("--env-file", default="", help="Optional KEY=VALUE file containing token.")
    ap.add_argument("--timeout", type=float, default=30.0)
    ns = ap.parse_args()

    file_vars = _load_env_file(Path(ns.env_file).expanduser()) if ns.env_file else {}
    token = (os.environ.get(ns.token_env) or file_vars.get(ns.token_env) or "").strip()
    session_id = ""

    for raw_ln in sys.stdin:
        ln = raw_ln.strip()
        if not ln:
            continue
        msg = json.loads(ln)
        expect_reply = isinstance(msg, dict) and "id" in msg
        hdrs = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if token:
            hdrs["Authorization"] = f"Bearer {token}"
        if session_id:
            hdrs["Mcp-Session-Id"] = session_id
        req = urllib.request.Request(ns.url, data=ln.encode("utf-8"), headers=hdrs, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=ns.timeout) as resp:
                if sid := resp.headers.get("Mcp-Session-Id"):
                    session_id = sid.strip()
                body = resp.read().decode("utf-8", errors="replace").strip()
                if expect_reply and body:
                    if body.startswith("event:") or "\ndata:" in body or body.startswith("data:"):
                        dlines = [x[5:].strip() for x in body.splitlines() if x.startswith("data:")]
                        body = dlines[-1] if dlines else body
                    sys.stdout.write(body + "\n")
                    sys.stdout.flush()
        except (OSError, urllib.error.URLError) as exc:
            if isinstance(exc, urllib.error.HTTPError):
                with contextlib.suppress(OSError):
                    exc.close()
            if expect_reply:
                err_resp = {"jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": -32000, "message": f"HTTP bridge error: {exc}"}}
                sys.stdout.write(json.dumps(err_resp) + "\n")
                sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
