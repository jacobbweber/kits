"""Pure-stdlib MCP JSON-RPC 2.0 runtime (stdio) and secret-redacted audit log for `sdlc-portal`."""

from __future__ import annotations

import json
import re
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
MODE_TIERS: dict[str, frozenset[str]] = {
    "read_only": frozenset({"read"}),
    "standard": frozenset({"read", "standard"}),
    "full": frozenset({"read", "standard", "destructive"}),
}

_SECRET_PATTERNS = (
    re.compile(r"(hvs\.[A-Za-z0-9_-]{12,})"),
    re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,})"),
    re.compile(r"(sk-[A-Za-z0-9_-]{20,})"),
    re.compile(r"(?i)(bearer\s+[A-Za-z0-9._-]{16,})"),
)


def redact_secrets(text: str) -> str:
    out = text or ""
    for pat in _SECRET_PATTERNS:
        out = pat.sub("[REDACTED]", out)
    return out


def file_uri_to_path_str(uri_or_path: str) -> str:
    """Convert POSIX or Windows `file://` URIs (including `file:///c%3A/...`) into clean filesystem path strings."""
    raw = (uri_or_path or "").strip()
    if not raw:
        return ""
    if not raw.lower().startswith("file://"):
        return raw
    parsed = urlparse(raw)
    decoded_netloc = unquote(parsed.netloc or "")
    decoded_path = unquote(parsed.path or "")
    # Windows drive letter URI: `/c:/Users/...`, `/C:/Users/...`, or `/C:\Users\...`
    win_drive = re.match(r"^/([A-Za-z]:(?:[\\/].*)?)$", decoded_path)
    if win_drive:
        return win_drive.group(1).replace("\\", "/")
    # 2-slash Windows drive URI: `file://C:/Users/...` or `file://C:\Users\...`
    if re.fullmatch(r"[A-Za-z]:", decoded_netloc):
        return f"{decoded_netloc}{decoded_path}".replace("\\", "/")
    if re.match(r"^[A-Za-z]:\\", decoded_netloc):
        return f"{decoded_netloc}{decoded_path}".replace("\\", "/")
    if decoded_netloc and decoded_netloc.lower() != "localhost":
        return f"//{decoded_netloc}{decoded_path}"
    return decoded_path


class McpAuditLog:
    """Append-only secret-redacted JSONL audit log inside `${PLUGIN_DATA}`."""

    def __init__(self, log_path: Path) -> None:
        self.log_path = Path(log_path).expanduser().resolve()
        self._lock = threading.Lock()

    def record(self, tool_name: str, args: dict[str, Any], ok: bool, mode: str) -> None:
        safe_args = {
            k: ("[REDACTED]" if "token" in k.lower() or "secret" in k.lower() else redact_secrets(str(v))[:180])
            for k, v in args.items()
        }
        entry = {
            "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "mode": mode,
            "tool": tool_name,
            "ok": bool(ok),
            "args": safe_args,
        }
        try:
            with self._lock:
                self.log_path.parent.mkdir(parents=True, exist_ok=True)
                with self.log_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass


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


class StdlibMcpServer:
    """Spec-compliant MCP JSON-RPC 2.0 server with MCP App `ui://` resource metadata support."""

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
        audit: McpAuditLog,
        on_roots_updated: Callable[[list[str]], None] | None = None,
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
        self.on_roots_updated = on_roots_updated
        self._client_supports_roots = False
        self._roots_req_seq = 0
        self._outbound_queue: list[dict[str, Any]] = []
        allowed_tiers = MODE_TIERS[mode]
        self._tools: dict[str, ToolSpec] = {t.name: t for t in tools if t.tier in allowed_tiers}
        self._resources: dict[str, ResourceSpec] = {r.uri: r for r in resources}

    def _queue_roots_list_request(self) -> None:
        if not self._client_supports_roots or self.on_roots_updated is None:
            return
        self._roots_req_seq += 1
        self._outbound_queue.append(
            {
                "jsonrpc": "2.0",
                "id": f"sdlc-roots-{self._roots_req_seq}",
                "method": "roots/list",
            }
        )

    def drain_outbound_requests(self) -> list[dict[str, Any]]:
        pending = list(self._outbound_queue)
        self._outbound_queue.clear()
        return pending

    def handle_jsonrpc(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return {
                "jsonrpc": "2.0",
                "id": msg.get("id") if isinstance(msg, dict) else None,
                "error": {"code": -32600, "message": "Invalid JSON-RPC 2.0 request."},
            }

        # Handle client responses to server-initiated `roots/list` requests (no `method` field)
        if "method" not in msg:
            resp_id = str(msg.get("id") or "")
            if resp_id.startswith("sdlc-roots-") and self.on_roots_updated is not None:
                res_obj = msg.get("result")
                if isinstance(res_obj, dict) and isinstance(res_obj.get("roots"), list):
                    paths: list[str] = []
                    for r_item in res_obj["roots"]:
                        if isinstance(r_item, dict):
                            p_str = file_uri_to_path_str(str(r_item.get("uri") or ""))
                            if p_str:
                                paths.append(p_str)
                    if paths:
                        self.on_roots_updated(paths)
            return None

        method = str(msg.get("method") or "")
        has_id = "id" in msg and msg["id"] is not None
        req_id = msg.get("id")
        raw_params = msg.get("params")
        params: dict[str, Any] = raw_params if isinstance(raw_params, dict) else {}

        if not has_id or method.startswith("notifications/"):
            if method in ("notifications/initialized", "notifications/roots/list_changed"):
                self._queue_roots_list_request()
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
            caps = params.get("capabilities")
            if isinstance(caps, dict) and isinstance(caps.get("roots"), dict):
                self._client_supports_roots = True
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
            try:
                res = dict(spec.handler(call_args))
            except ValueError as exc:
                res = {"ok": False, "error": str(exc), "_content_text": f"Error: {exc}"}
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
            return {"prompts": []}
        raise NotImplementedError(f"Method not found: {method}")

    def serve_stdio(self) -> int:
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
            for outbound in self.drain_outbound_requests():
                sys.stdout.write(json.dumps(outbound, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        return 0
