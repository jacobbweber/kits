#!/usr/bin/env python3
"""BrokerEngine implementing `list_packs`, `open_pack`, and `call_pack_tool`."""

from __future__ import annotations

import contextlib
import json
import sys
import threading
import urllib.error
from collections.abc import Mapping
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from broker_transports import (  # noqa: E402
    BrokerAuditLog,
    HttpPackClient,
    PackRegistry,
    SecretResolver,
    StdioPackSession,
    discover_workspace_root,
    resolve_broker_paths,
)

__all__ = [
    "BrokerAuditLog",
    "BrokerEngine",
    "HttpPackClient",
    "PackRegistry",
    "SecretResolver",
    "StdioPackSession",
    "discover_workspace_root",
    "resolve_broker_paths",
]


def _compact_tool_entry(pack_id: str, t: Mapping[str, Any], include_schemas: bool) -> dict[str, Any]:
    tname = str(t.get("name") or "")
    desc = " ".join(str(t.get("description") or "").split())
    raw_schema = t.get("inputSchema")
    schema: dict[str, Any] = raw_schema if isinstance(raw_schema, dict) else {}
    raw_props = schema.get("properties")
    props: dict[str, Any] = raw_props if isinstance(raw_props, dict) else {}
    req_set = {str(x) for x in (schema.get("required") or [])}
    sig_parts: list[str] = []
    for pname, pdef in props.items():
        pdata = pdef if isinstance(pdef, dict) else {}
        ptype = str(pdata.get("type") or "any")
        if isinstance(pdata.get("enum"), list):
            ptype = "|".join(repr(x) for x in pdata["enum"][:8])
        marker = "*" if pname in req_set else "?"
        sig_parts.append(f"{pname}{marker}: {ptype}")
    entry: dict[str, Any] = {
        "name": tname,
        "signature": f"{tname}({', '.join(sig_parts)})",
        "description": desc[:260],
    }
    if include_schemas:
        entry["inputSchema"] = schema
    if isinstance(t.get("annotations"), dict) and t["annotations"].get("destructiveHint"):
        entry["destructive_two_step"] = True
    return entry


class BrokerEngine:
    """Implements the 3-tool MCP Meta-Broker (`list_packs`, `open_pack`, `call_pack_tool`)."""

    def __init__(
        self,
        *,
        packs_file: str | Path | None = None,
        state_dir: str | Path | None = None,
        cwd: Path | None = None,
        http_timeout: float = 12.0,
    ) -> None:
        self.ws_root, self.state_dir, self.packs_file = resolve_broker_paths(
            packs_file=packs_file, state_dir=state_dir, cwd=cwd
        )
        self.secrets = SecretResolver(self.state_dir)
        self.registry = PackRegistry(self.packs_file)
        self.audit = BrokerAuditLog(self.state_dir / "broker-audit.jsonl", self.secrets)
        self.http_timeout = http_timeout
        self._pool_lock = threading.Lock()
        self._stdio_pool: dict[str, StdioPackSession] = {}

    def close(self) -> None:
        with self._pool_lock:
            sessions = list(self._stdio_pool.values())
            self._stdio_pool.clear()
        for sess in sessions:
            sess.close()

    def _connect(self, entry: Mapping[str, Any]) -> tuple[StdioPackSession | HttpPackClient, list[str]]:
        pid = str(entry["id"])
        tp = str(entry.get("transport") or "").lower()
        env_names: list[str] = []
        if tp == "stdio":
            cmd = str(entry.get("command") or "").strip()
            raw_args = entry.get("args")
            args = [str(a) for a in raw_args] if isinstance(raw_args, list) else []
            raw_env = entry.get("env")
            env_map = {str(k): str(v) for k, v in raw_env.items()} if isinstance(raw_env, dict) else {}
            with self._pool_lock:
                existing = self._stdio_pool.get(pid)
                desired_sig = (cmd, *args, *(f"{k}={v}" for k, v in sorted(env_map.items())))
                if existing is not None and existing.signature() != desired_sig:
                    existing.close()
                    existing = None
                if existing is None:
                    existing = StdioPackSession(pid, cmd, args, self.ws_root, env_map)
                    self._stdio_pool[pid] = existing
            return existing, env_names
        if tp == "http":
            url = str(entry.get("url") or "").strip()
            tok_env = str(entry.get("token_env") or "").strip()
            if tok_env:
                env_names.append(tok_env)
            tok = self.secrets.resolve(tok_env) if tok_env else ""
            return HttpPackClient(pid, url, bearer_token=tok, timeout=self.http_timeout), env_names
        raise ValueError(f"Pack `{pid}` has unsupported transport `{tp}`.")

    def soul_pulse_line(self) -> str:
        pulse_file = self.state_dir / "soul_pulse.json"
        if not pulse_file.is_file():
            return ""
        with contextlib.suppress(OSError, json.JSONDecodeError):
            raw = json.loads(pulse_file.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and raw.get("pulse_line"):
                return self.secrets.scrub_text(str(raw["pulse_line"]).strip())
        return ""

    def handshake_catalog_line(self) -> str:
        packs = [p for p in self.registry.get_all().values() if p.get("enabled", True)]
        if not packs:
            return "No packs registered yet; register packs in `.state/mcp-meta-broker/packs.json`."
        items = ", ".join(f"`{p['id']}` ({p.get('title', p['id'])})" for p in packs)
        return f"Active packs: {items}."

    def list_packs(self, *, probe_health: bool = False) -> dict[str, Any]:
        packs_map = self.registry.get_all()
        rows: list[dict[str, Any]] = []
        for pid, entry in packs_map.items():
            tp = str(entry.get("transport") or "")
            tok_env = str(entry.get("token_env") or "").strip()
            row: dict[str, Any] = {
                "id": pid,
                "title": str(entry.get("title") or pid),
                "when_to_use": str(entry.get("when_to_use") or ""),
                "transport": tp,
                "guide_uri": str(entry.get("guide_uri") or f"{pid}://guide"),
                "enabled": bool(entry.get("enabled", True)),
            }
            if tp == "http":
                row["endpoint"] = str(entry.get("url") or "")
                row["token_env"] = tok_env or None
                row["token_configured"] = bool(self.secrets.resolve(tok_env)) if tok_env else None
            if probe_health and row["enabled"]:
                try:
                    client, _env_names = self._connect(entry)
                    raw_init = client.request("initialize").get("result")
                    init_res: dict[str, Any] = raw_init if isinstance(raw_init, dict) else {}
                    raw_srv = init_res.get("serverInfo")
                    srv_info: dict[str, Any] = raw_srv if isinstance(raw_srv, dict) else {}
                    row["status"] = "reachable"
                    row["server_version"] = srv_info.get("version")
                except (OSError, RuntimeError, ValueError, urllib.error.URLError, json.JSONDecodeError, TimeoutError) as exc:
                    row["status"] = "unreachable"
                    row["error"] = self.secrets.scrub_text(str(exc), [tok_env] if tok_env else [])
            rows.append(row)
        return {
            "ok": True,
            "action": "list_packs",
            "packs_file": str(self.packs_file),
            "pack_count": len(rows),
            "packs": rows,
            "summary": f"{len(rows)} pack(s) in registry: " + (", ".join(f"`{r['id']}`" for r in rows) or "none"),
        }

    def open_pack(self, *, pack: str, include_schemas: bool = False, resource_uri: str = "") -> dict[str, Any]:
        pid = (pack or "").strip()
        entry = self.registry.get(pid)
        if entry is None:
            known = sorted(self.registry.get_all().keys())
            return {
                "ok": False,
                "action": "open_pack",
                "error": f"Unknown pack `{pid}`. Registered packs: {known}. Call `list_packs` first.",
                "violations": [f"Unknown pack `{pid}`."],
            }
        if not entry.get("enabled", True):
            return {"ok": False, "action": "open_pack", "error": f"Pack `{pid}` is disabled in `packs.json`.", "violations": [f"Pack `{pid}` disabled."]}

        env_names: list[str] = []
        try:
            client, env_names = self._connect(entry)
            raw_init = client.request("initialize").get("result")
            init_res: dict[str, Any] = raw_init if isinstance(raw_init, dict) else {}
            res_list_raw = (client.request("resources/list").get("result") or {}).get("resources") or []
            resources = [r for r in res_list_raw if isinstance(r, dict)]
            res_uris = [str(r.get("uri") or "") for r in resources if r.get("uri")]

            if resource_uri.strip():
                target_uri = resource_uri.strip()
                read_res = (client.request("resources/read", {"uri": target_uri}).get("result") or {}).get("contents") or []
                text = str(read_res[0].get("text") or "") if read_res and isinstance(read_res[0], dict) else ""
                out = {
                    "ok": True,
                    "action": "open_pack",
                    "pack": pid,
                    "resource_uri": target_uri,
                    "guide": text,
                    "available_resources": res_uris,
                    "summary": f"Read resource `{target_uri}` from pack `{pid}` ({len(text)} chars).",
                }
                self.audit.record("open_pack", pid, target_uri, {"resource_uri": target_uri}, True, env_names)
                return self.secrets.scrub_obj(out, env_names)

            tools_raw = (client.request("tools/list").get("result") or {}).get("tools") or []
            tools = [t for t in tools_raw if isinstance(t, dict)]

            guide_uri = str(entry.get("guide_uri") or f"{pid}://guide")
            guide_text = ""
            if guide_uri in res_uris:
                r_contents = (client.request("resources/read", {"uri": guide_uri}).get("result") or {}).get("contents") or []
                if r_contents and isinstance(r_contents[0], dict):
                    guide_text = str(r_contents[0].get("text") or "")
            if not guide_text:
                guide_tools = [t for t in tools if "guide" in str(t.get("name") or "").lower()]
                if guide_tools:
                    gt_res = client.request("tools/call", {"name": guide_tools[0]["name"], "arguments": {}}).get("result") or {}
                    gt_content = gt_res.get("content") or []
                    if gt_content and isinstance(gt_content[0], dict):
                        guide_text = str(gt_content[0].get("text") or "")
            if not guide_text:
                guide_text = str(init_res.get("instructions") or "")

            prompts: list[str] = []
            with contextlib.suppress(OSError, RuntimeError, ValueError, urllib.error.URLError, json.JSONDecodeError):
                p_raw = (client.request("prompts/list").get("result") or {}).get("prompts") or []
                prompts = [str(p.get("name")) for p in p_raw if isinstance(p, dict) and p.get("name")]

            formatted_tools = [_compact_tool_entry(pid, t, include_schemas) for t in tools]
            out = {
                "ok": True,
                "action": "open_pack",
                "pack": pid,
                "how_to_invoke": (
                    f"IMPORTANT: Do NOT call tool names below directly! Always call `call_pack_tool` with "
                    f'{{"pack": "{pid}", "tool": "<tool_name>", "arguments": {{...}}}}.'
                ),
                "server_info": init_res.get("serverInfo") or {},
                "instructions": init_res.get("instructions") or "",
                "guide_uri": guide_uri,
                "guide": guide_text,
                "available_resources": res_uris,
                "available_prompts": prompts,
                "tool_count": len(formatted_tools),
                "tools": formatted_tools,
                "summary": f"Opened pack `{pid}`: loaded `{guide_uri}` ({len(guide_text)} chars) and {len(formatted_tools)} tool signature(s).",
            }
            self.audit.record("open_pack", pid, guide_uri, {"include_schemas": include_schemas}, True, env_names)
            return self.secrets.scrub_obj(out, env_names)
        except (OSError, RuntimeError, ValueError, urllib.error.URLError, json.JSONDecodeError, TimeoutError) as exc:
            err_msg = self.secrets.scrub_text(str(exc), env_names)
            self.audit.record("open_pack", pid, "", {}, False, env_names)
            return {"ok": False, "action": "open_pack", "pack": pid, "error": err_msg, "violations": [err_msg]}

    def call_pack_tool(self, *, pack: str, tool: str, arguments: Mapping[str, Any] | None = None) -> dict[str, Any]:
        pid = (pack or "").strip()
        tname = (tool or "").strip()
        call_args = dict(arguments or {})
        entry = self.registry.get(pid)
        if entry is None:
            known = sorted(self.registry.get_all().keys())
            return {
                "ok": False,
                "action": "call_pack_tool",
                "error": f"Unknown pack `{pid}`. Registered packs: {known}.",
                "violations": [f"Unknown pack `{pid}`."],
            }
        if not entry.get("enabled", True):
            return {"ok": False, "action": "call_pack_tool", "error": f"Pack `{pid}` is disabled in `packs.json`.", "violations": [f"Pack `{pid}` disabled."]}
        if not tname:
            return {"ok": False, "action": "call_pack_tool", "error": "`tool` name is required.", "violations": ["Missing `tool`."]}

        env_names: list[str] = []
        try:
            client, env_names = self._connect(entry)
            rpc = client.request("tools/call", {"name": tname, "arguments": call_args})
            raw_res = rpc.get("result")
            res: dict[str, Any] = raw_res if isinstance(raw_res, dict) else {}
            is_err = bool(res.get("isError", False))
            raw_content = res.get("content")
            content_list: list[Any] = raw_content if isinstance(raw_content, list) else []
            texts = [str(c.get("text") or "") for c in content_list if isinstance(c, dict) and c.get("type") == "text"]
            joined_txt = "\n".join(t for t in texts if t)
            structured = res.get("structuredContent")
            if structured is None and joined_txt.startswith("{"):
                with contextlib.suppress(json.JSONDecodeError):
                    structured = json.loads(joined_txt)
            out: dict[str, Any] = {
                "ok": not is_err,
                "action": "call_pack_tool",
                "pack": pid,
                "tool": tname,
                "isError": is_err,
                "result": structured if structured is not None else joined_txt,
                "summary": f"`{pid}.{tname}` returned {'error' if is_err else 'ok'}.",
            }
            if structured is None:
                out["text"] = joined_txt
            if is_err:
                out["error"] = joined_txt or f"`{pid}.{tname}` reported isError=true."
            self.audit.record("call_pack_tool", pid, tname, call_args, not is_err, env_names)
            return self.secrets.scrub_obj(out, env_names)
        except (OSError, RuntimeError, ValueError, urllib.error.URLError, json.JSONDecodeError, TimeoutError) as exc:
            err_msg = self.secrets.scrub_text(str(exc), env_names)
            self.audit.record("call_pack_tool", pid, tname, call_args, False, env_names)
            return {"ok": False, "action": "call_pack_tool", "pack": pid, "tool": tname, "error": err_msg, "violations": [err_msg]}
