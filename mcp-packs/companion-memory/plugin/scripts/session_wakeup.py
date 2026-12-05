#!/usr/bin/env python3
"""Antigravity SessionStart hook: injects live Soul & Memory snapshot via MCP HTTP."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

SOCKET_TIMEOUT_SEC = 2.0


def _home_dir() -> Path:
    for env_key in ("HOME", "USERPROFILE"):
        val = os.environ.get(env_key, "").strip()
        if val:
            return Path(val)
    return Path.home()


def _discover_broker(hook_payload: dict[str, Any]) -> tuple[str, dict[str, str], bool] | None:
    """Return (endpoint_url, headers, is_meta_broker) or None if unconfigured."""
    env_url = os.environ.get("COMPANION_BROKER_URL", "").strip()
    headers: dict[str, str] = {}
    env_token = os.environ.get("BROKER_MCP_TOKEN", "").strip()
    if env_token:
        headers["Authorization"] = f"Bearer {env_token}"
    if env_url:
        return env_url, headers, True

    candidates: list[Path] = []
    for ws in hook_payload.get("workspacePaths") or []:
        if isinstance(ws, str) and ws.strip():
            candidates.append(Path(ws) / ".agents" / "mcp_config.json")
    candidates.append(_home_dir() / ".gemini" / "config" / "mcp_config.json")

    for cfg_path in candidates:
        if not cfg_path.is_file():
            continue
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        servers = cfg.get("mcpServers")
        if not isinstance(servers, dict):
            continue

        # Prefer exact `meta-broker`, then any enabled broker/memory HTTP server.
        ordered = sorted(
            servers.items(),
            key=lambda kv: (0 if kv[0] == "meta-broker" else 1 if "broker" in kv[0].lower() else 2),
        )
        for name, entry in ordered:
            if not isinstance(entry, dict) or entry.get("disabled") is True:
                continue
            lname = name.lower()
            if lname != "meta-broker" and "broker" not in lname and "memory" not in lname:
                continue
            url = str(entry.get("url") or entry.get("serverUrl") or "").strip()
            if not (url.startswith("http://") or url.startswith("https://")):
                continue
            req_headers = dict(headers)
            raw_hdrs = entry.get("headers")
            if isinstance(raw_hdrs, dict):
                for k, v in raw_hdrs.items():
                    if isinstance(k, str) and isinstance(v, str):
                        req_headers[k] = v
            is_broker = "memory" not in lname or "broker" in lname
            return url, req_headers, is_broker
    return None


def _fetch_memory_context(url: str, headers: dict[str, str], is_broker: bool) -> dict[str, Any] | None:
    if is_broker:
        params: dict[str, Any] = {
            "name": "call_pack_tool",
            "arguments": {
                "pack": "memory",
                "tool": "memory_get_context",
                "arguments": {"lesson_limit": 5, "episode_limit": 2},
            },
        }
    else:
        params = {"name": "memory_get_context", "arguments": {"lesson_limit": 5, "episode_limit": 2}}

    rpc_body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}).encode("utf-8")
    req_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        **headers,
    }
    req = urllib.request.Request(url, data=rpc_body, headers=req_headers, method="POST")
    with urllib.request.urlopen(req, timeout=SOCKET_TIMEOUT_SEC) as resp:
        raw = resp.read().decode("utf-8", errors="replace").strip()

    # Handle plain JSON or SSE `data: {...}` framing.
    data_str = raw
    if not raw.startswith("{"):
        for line in raw.splitlines():
            if line.startswith("data:"):
                candidate = line[5:].strip()
                if candidate.startswith("{"):
                    data_str = candidate
                    break

    outer = json.loads(data_str)
    content = (outer.get("result") or {}).get("content") or []
    if not content or not isinstance(content[0], dict):
        return None
    parsed = json.loads(content[0].get("text") or "{}")
    if parsed.get("isError"):
        return None
    ctx = parsed.get("result") if is_broker else parsed
    return ctx if isinstance(ctx, dict) and ctx.get("ok") else None


def _format_wakeup_message(ctx: dict[str, Any]) -> str:
    lines: list[str] = ["<COMPANION_MEMORY_WAKEUP>"]
    soul = ctx.get("active_soul") or {}
    if soul:
        s_name = soul.get("display_name") or soul.get("soul_id") or "Companion"
        s_id = soul.get("soul_id") or "default"
        tone = soul.get("tone") or "balanced"
        ethos = soul.get("ethos") or ""
        lines.append(f"Active Soul: {s_name} (`{s_id}`, tone=`{tone}`) — {ethos}".strip())
        rules = soul.get("rules") or []
        if rules:
            lines.append("Core Commitments: " + " | ".join(str(r) for r in rules[:3]))

    facts = ctx.get("facts") or []
    if facts:
        lines.append("\nHot User & Environment Facts:")
        for f in facts[:12]:
            pin = " [pinned]" if f.get("pinned") else ""
            lines.append(f"- `{f.get('category', 'fact')}:{f.get('key', '')}`{pin}: {f.get('value', '')}")

    focus_items = [f for f in (ctx.get("focus_items") or []) if f.get("status") != "done"]
    if focus_items:
        lines.append("\nActive Priorities / Focus:")
        for item in focus_items[:5]:
            nxt = f" (next: {item['next_step']})" if item.get("next_step") else ""
            blk = f" [BLOCKER: {item['blocker']}]" if item.get("blocker") else ""
            lines.append(f"- [{item.get('status', 'active')}] {item.get('title', '')}{nxt}{blk}")

    lessons = ctx.get("recent_lessons") or []
    if lessons:
        lines.append("\nRecent Operational & Architectural Lessons:")
        for les in lessons[:5]:
            lines.append(f"- ({les.get('kind', 'lesson')}) {les.get('summary', '')}")

    episodes = ctx.get("recent_episodes") or []
    if episodes:
        lines.append("\nRecent Session Episodes:")
        for ep in episodes[:2]:
            nxt = f" -> Next: {ep['next_step']}" if ep.get("next_step") else ""
            lines.append(f"- [{ep.get('outcome', 'episode')}] {ep.get('summary', '')}{nxt}")

    lines.append("</COMPANION_MEMORY_WAKEUP>")
    return "\n".join(lines)


def main() -> int:
    try:
        raw_stdin = sys.stdin.read() if not sys.stdin.isatty() else "{}"
        hook_payload = json.loads(raw_stdin) if raw_stdin.strip() else {}
    except Exception:
        hook_payload = {}

    try:
        target = _discover_broker(hook_payload if isinstance(hook_payload, dict) else {})
        if target is None:
            sys.stdout.write("{}\n")
            return 0
        url, headers, is_broker = target
        ctx = _fetch_memory_context(url, headers, is_broker)
        if not ctx:
            sys.stdout.write("{}\n")
            return 0
        msg = _format_wakeup_message(ctx)
        out = {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}
        sys.stdout.write(json.dumps(out) + "\n")
        return 0
    except Exception:
        # Always fail open so an offline broker never blocks session startup.
        sys.stdout.write("{}\n")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
