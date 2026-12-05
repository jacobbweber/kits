#!/usr/bin/env python3
"""Deterministic CLI & Python API to scaffold, verify, and register Self-Documenting MCP Packs."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shlex
import subprocess
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = SKILL_DIR / "references" / "server_template.py"


def _slugify_pack_id(raw: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (raw or "").strip().lower()).strip("-")[:48]


def discover_workspace_root(start: Path | None = None) -> Path:
    origin = (start or Path.cwd()).resolve()
    for cand in (origin, *origin.parents):
        if (cand / ".agents").is_dir() or (cand / ".git").exists():
            return cand
    return origin


def resolve_packs_file(packs_file: str | Path | None = None, cwd: Path | None = None) -> Path:
    if packs_file:
        return Path(packs_file).expanduser().resolve()
    if env_file := (os.environ.get("COMPANION_PACKS_FILE") or os.environ.get("ANTIGRAVITYX_PACKS_FILE")):
        return Path(env_file).expanduser().resolve()
    if plugin_data := os.environ.get("PLUGIN_DATA"):
        return (Path(plugin_data).expanduser().resolve() / "packs.json")
    ws_root = discover_workspace_root(cwd)
    if (ws_root / "wiki").exists() and Path(ws_root / ".state").is_relative_to(ws_root / "wiki"):
        raise ValueError("State path cannot overlap wiki/ Markdown root.")
    return (ws_root / ".state" / "mcp-meta-broker" / "packs.json").resolve()


class _StdioMcpProbe:
    """Short-lived JSON-RPC 2.0 client driving a child MCP server over stdio."""

    def __init__(self, cmd_args: Sequence[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> None:
        self._proc = subprocess.Popen(
            list(cmd_args),
            cwd=str(cwd) if cwd else None,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self._next_id = 1

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        assert self._proc.stdin is not None and self._proc.stdout is not None
        req_id = self._next_id
        self._next_id += 1
        msg = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
        self._proc.stdin.write(json.dumps(msg) + "\n")
        self._proc.stdin.flush()
        line = self._proc.stdout.readline()
        if not line:
            stderr_out = self._proc.stderr.read() if self._proc.stderr else ""
            raise RuntimeError(f"MCP stdio server exited prematurely on `{method}`: {stderr_out[:400]}")
        return json.loads(line)

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        assert self._proc.stdin is not None
        msg: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self._proc.stdin.write(json.dumps(msg) + "\n")
        self._proc.stdin.flush()

    def close(self) -> None:
        if self._proc.stdin:
            with contextlib.suppress(OSError):
                self._proc.stdin.close()
        try:
            self._proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait(timeout=2)
        for pipe in (self._proc.stdout, self._proc.stderr):
            if pipe:
                with contextlib.suppress(OSError):
                    pipe.close()


class _HttpMcpProbe:
    """Stateless Streamable HTTP JSON-RPC 2.0 probe for remote/local `/mcp` endpoints."""

    def __init__(self, url: str, bearer_token: str = "", timeout: float = 5.0) -> None:
        self.url = url
        self.token = (bearer_token or "").strip()
        self.timeout = timeout
        self._next_id = 1

    def _headers(self) -> dict[str, str]:
        hdrs = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.token:
            hdrs["Authorization"] = f"Bearer {self.token}"
        return hdrs

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        req_id = self._next_id
        self._next_id += 1
        payload = json.dumps({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}).encode("utf-8")
        req = urllib.request.Request(self.url, data=payload, headers=self._headers(), method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace").strip()
            if raw.startswith("event:") or "data:" in raw[:64]:
                data_lines = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")]
                raw = data_lines[-1] if data_lines else raw
            return json.loads(raw)

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        msg: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        req = urllib.request.Request(self.url, data=json.dumps(msg).encode("utf-8"), headers=self._headers(), method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            _ = resp.read()

    def close(self) -> None:
        return


def _open_probe(
    *, stdio_cmd: str | Sequence[str] | None = None, http_url: str = "", bearer_token: str = "", cwd: Path | None = None,
) -> _StdioMcpProbe | _HttpMcpProbe:
    if http_url:
        return _HttpMcpProbe(http_url, bearer_token=bearer_token)
    if not stdio_cmd:
        raise ValueError("Either `stdio_cmd` or `http_url` is required to probe an MCP server.")
    cmd_list = shlex.split(stdio_cmd) if isinstance(stdio_cmd, str) else [str(x) for x in stdio_cmd]
    return _StdioMcpProbe(cmd_list, cwd=cwd)


def scaffold_mcp_pack(
    *, pack_id: str, output_path: str | Path, title: str = "", summary: str = "", overwrite: bool = False,
) -> dict[str, Any]:
    """Generate a new pure-stdlib 5-Rule Self-Documenting MCP server module from `server_template.py`."""
    clean_id = _slugify_pack_id(pack_id)
    if not clean_id:
        err = "Valid kebab-case `pack_id` is required (e.g. `docker-ops`)."
        return {"ok": False, "action": "scaffold", "error": err, "violations": [err]}
    dst = Path(output_path).expanduser().resolve()
    if dst.exists() and not overwrite:
        err = f"Output file `{dst}` already exists. Pass `--overwrite` to replace it."
        return {"ok": False, "action": "scaffold", "error": err, "violations": [err]}
    eff_title = (title or clean_id.replace("-", " ").title()).strip()
    eff_sum = (summary or f"Manages {eff_title} operations with deterministic validation.").strip()
    if not eff_sum.endswith("."):
        eff_sum += "."
    src = TEMPLATE_PATH.read_text(encoding="utf-8")
    rendered = (
        src.replace("__PACK_ID__", clean_id)
        .replace("__PACK_TITLE__", eff_title.replace('"', "'"))
        .replace("__PACK_SUMMARY__", eff_sum.replace('"', "'"))
    )
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(rendered, encoding="utf-8", newline="\n")
    dst.chmod(0o755)
    return {
        "ok": True,
        "action": "scaffold",
        "pack_id": clean_id,
        "output_path": str(dst),
        "guide_uri": f"{clean_id}://guide",
        "summary": f"Scaffolded 5-Rule Self-Documenting MCP server `{clean_id}-mcp` at `{dst}`.",
    }


def verify_mcp_pack(
    *,
    pack_id: str,
    stdio_cmd: str | Sequence[str] | None = None,
    http_url: str = "",
    readonly_cmd: str | Sequence[str] | None = None,
    bearer_token: str = "",
    cwd: Path | None = None,
) -> dict[str, Any]:
    """Mechanically verify a live MCP server against Rules 1–4 of the Self-Documenting Pack Standard."""
    clean_id = _slugify_pack_id(pack_id)
    expected_guide_uri = f"{clean_id}://guide"
    violations: list[str] = []
    probe = None
    tools_list: list[dict[str, Any]] = []
    resources_list: list[dict[str, Any]] = []
    instructions = ""
    server_info: dict[str, Any] = {}

    try:
        probe = _open_probe(stdio_cmd=stdio_cmd, http_url=http_url, bearer_token=bearer_token, cwd=cwd)
        init_resp = probe.request("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "mcp-pack-verifier", "version": "1.0.0"}})
        if "error" in init_resp or "result" not in init_resp:
            violations.append(f"Rule 1: `initialize` failed: {init_resp}")
        else:
            res = init_resp["result"]
            server_info = res.get("serverInfo") or {}
            instructions = str(res.get("instructions") or "").strip()
            if not (10 <= len(instructions) <= 280):
                violations.append(f"Rule 1: `instructions` must be 10..280 chars (got {len(instructions)} chars).")
            if expected_guide_uri not in instructions:
                violations.append(f"Rule 1: `instructions` must direct agents to `{expected_guide_uri}`.")
        probe.notify("notifications/initialized")

        # Rule 2: <pack>://guide resource + fallback read-only guide tool
        r_resp = probe.request("resources/list")
        resources_list = (r_resp.get("result") or {}).get("resources") or []
        uris = {str(r.get("uri") or "") for r in resources_list if isinstance(r, dict)}
        if expected_guide_uri not in uris:
            violations.append(f"Rule 2: `resources/list` missing `{expected_guide_uri}` (found {sorted(uris)}).")
        else:
            rd_guide = probe.request("resources/read", {"uri": expected_guide_uri})
            contents = (rd_guide.get("result") or {}).get("contents") or []
            guide_txt = str(contents[0].get("text") or "") if contents else ""
            if len(guide_txt.strip()) < 80:
                violations.append(f"Rule 2: `{expected_guide_uri}` text is too short (<80 chars).")

        t_resp = probe.request("tools/list")
        tools_list = [t for t in ((t_resp.get("result") or {}).get("tools") or []) if isinstance(t, dict)]
        if not tools_list:
            violations.append("Rule 3: `tools/list` returned zero tools.")
        guide_tools = [t for t in tools_list if "guide" in str(t.get("name") or "").lower()]
        if not guide_tools:
            violations.append("Rule 2: Missing fallback read-only `*guide*` tool in `tools/list` for tool-only MCP clients.")
        else:
            gt = guide_tools[0]
            raw_gt_ann = gt.get("annotations")
            gt_ann: dict[str, Any] = raw_gt_ann if isinstance(raw_gt_ann, dict) else {}
            if not gt_ann.get("readOnlyHint"):
                violations.append(f"Rule 2: Fallback guide tool `{gt.get('name')}` must set `annotations.readOnlyHint=true`.")
            gt_call = probe.request("tools/call", {"name": gt["name"], "arguments": {}})
            gt_res = gt_call.get("result") or {}
            gt_text = str(((gt_res.get("content") or [{}])[0]).get("text") or "")
            if gt_res.get("isError") or len(gt_text.strip()) < 80:
                violations.append(f"Rule 2: Calling fallback guide tool `{gt.get('name')}` failed or returned <80 chars.")

        # Rule 3 & Rule 4: Tool schema quality + destructive confirmation_token contract
        for t in tools_list:
            tname = str(t.get("name") or "<unnamed>")
            desc = str(t.get("description") or "").strip()
            if len(desc) < 25:
                violations.append(f"Rule 3: Tool `{tname}` description is too brief ({len(desc)} chars; require >=25 chars).")
            schema = t.get("inputSchema")
            if not isinstance(schema, dict) or schema.get("type") != "object":
                violations.append(f"Rule 3: Tool `{tname}` must declare `inputSchema` with `type: 'object'`.")
            ann = t.get("annotations")
            if not isinstance(ann, dict) or "readOnlyHint" not in ann or "destructiveHint" not in ann:
                violations.append(f"Rule 3: Tool `{tname}` must declare boolean `annotations` (`readOnlyHint`, `destructiveHint`).")
            elif bool(ann.get("destructiveHint")):
                props = schema.get("properties") if isinstance(schema, dict) else {}
                if not isinstance(props, dict) or "confirmation_token" not in props:
                    violations.append(f"Rule 4: Destructive tool `{tname}` (`destructiveHint=true`) must accept `confirmation_token` in `inputSchema.properties`.")
    except (OSError, RuntimeError, ValueError, urllib.error.URLError, json.JSONDecodeError) as exc:
        violations.append(f"Transport/Handshake failure: {exc}")
    finally:
        if probe is not None:
            probe.close()

    # Optional Rule 4 read_only isolation check
    if readonly_cmd and not violations:
        ro_probe = None
        try:
            ro_probe = _open_probe(stdio_cmd=readonly_cmd, cwd=cwd)
            ro_probe.request("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "ro-check", "version": "1.0.0"}})
            ro_tools = ((ro_probe.request("tools/list").get("result") or {}).get("tools") or [])
            leaked = [
                str(t.get("name"))
                for t in ro_tools
                if isinstance(t, dict) and (not (t.get("annotations") or {}).get("readOnlyHint") or (t.get("annotations") or {}).get("destructiveHint"))
            ]
            if leaked:
                violations.append(f"Rule 4: `read_only` mode leaked non-read-only or destructive tools: {leaked}")
        except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
            violations.append(f"Rule 4 `read_only` verification failed: {exc}")
        finally:
            if ro_probe is not None:
                ro_probe.close()

    ok = len(violations) == 0
    return {
        "ok": ok,
        "action": "verify",
        "pack_id": clean_id,
        "server_info": server_info,
        "guide_uri": expected_guide_uri,
        "instructions_length": len(instructions),
        "tool_count": len(tools_list),
        "tools": [str(t.get("name")) for t in tools_list],
        "resources": [str(r.get("uri")) for r in resources_list if isinstance(r, dict)],
        **({"error": "MCP Pack Compliance FAILED:\n- " + "\n- ".join(violations), "violations": violations} if not ok else {}),
        "summary": (
            f"MCP Pack `{clean_id}` PASSED all 5-Rule compliance checks ({len(tools_list)} tools, resource `{expected_guide_uri}`)."
            if ok
            else f"MCP Pack `{clean_id}` FAILED compliance with {len(violations)} violation(s)."
        ),
    }


def register_pack_manifest(
    *,
    pack_id: str,
    title: str,
    when_to_use: str,
    transport: str,
    command: str = "",
    args: Sequence[str] = (),
    url: str = "",
    token_env: str = "",
    guide_uri: str = "",
    enabled: bool = True,
    packs_file: str | Path | None = None,
) -> dict[str, Any]:
    """Validate and upsert a Rule-5 `packs.json` manifest entry for the 3-Tool MCP Meta-Broker."""
    clean_id = _slugify_pack_id(pack_id)
    violations: list[str] = []
    if not clean_id:
        violations.append("Valid kebab-case `pack_id` is required.")
    if len((when_to_use or "").strip()) < 15:
        violations.append("`when_to_use` trigger description must be >=15 chars so the Meta-Broker can route requests.")
    tp = (transport or "").strip().lower()
    if tp not in ("stdio", "http"):
        violations.append("`transport` must be `'stdio'` or `'http'`.")
    if tp == "stdio" and not (command or "").strip():
        violations.append("`command` is required when `transport='stdio'`.")
    if tp == "http" and not (url or "").strip().startswith(("http://", "https://")):
        violations.append("Valid `http(s)://` `url` is required when `transport='http'`.")
    if violations:
        err = "Invalid `packs.json` entry: " + "; ".join(violations)
        return {"ok": False, "action": "register_pack", "error": err, "violations": violations}

    p_file = resolve_packs_file(packs_file)
    data: dict[str, Any] = {"version": 1, "packs": {}}
    if p_file.is_file():
        try:
            loaded = json.loads(p_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("packs"), dict):
                data = loaded
        except json.JSONDecodeError:
            pass
    eff_guide = (guide_uri or f"{clean_id}://guide").strip()
    entry: dict[str, Any] = {
        "id": clean_id,
        "title": (title or clean_id).strip(),
        "when_to_use": when_to_use.strip(),
        "guide_uri": eff_guide,
        "transport": tp,
        "enabled": bool(enabled),
    }
    if tp == "stdio":
        entry["command"] = command.strip()
        entry["args"] = [str(x) for x in args]
        entry["env"] = {}
    else:
        entry["url"] = url.strip()
        if token_env.strip():
            entry["token_env"] = token_env.strip()
    data["packs"][clean_id] = entry
    p_file.parent.mkdir(parents=True, exist_ok=True)
    p_file.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {
        "ok": True,
        "action": "register_pack",
        "pack_id": clean_id,
        "packs_file": str(p_file),
        "entry": entry,
        "total_packs": len(data["packs"]),
        "summary": f"Registered `{clean_id}` ({tp}) in `{p_file}` ({len(data['packs'])} pack(s) total).",
    }


def list_registered_packs(*, packs_file: str | Path | None = None) -> dict[str, Any]:
    p_file = resolve_packs_file(packs_file)
    if not p_file.is_file():
        return {"ok": True, "action": "list_packs", "packs_file": str(p_file), "packs": [], "summary": "No packs registered yet."}
    raw = json.loads(p_file.read_text(encoding="utf-8"))
    packs = list((raw.get("packs") or {}).values()) if isinstance(raw, dict) else []
    return {
        "ok": True,
        "action": "list_packs",
        "packs_file": str(p_file),
        "packs": packs,
        "summary": f"Registered MCP Packs ({len(packs)}): " + (", ".join(f"`{p['id']}` ({p['transport']})" for p in packs) or "none"),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mcp_pack_manage.py", description="Scaffold, verify, and register 5-Rule Self-Documenting MCP Packs.")
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_scaf = sub.add_parser("scaffold", help="Generate a starter pure-stdlib MCP server module.")
    p_scaf.add_argument("--pack-id", required=True)
    p_scaf.add_argument("--output", required=True)
    p_scaf.add_argument("--title", default="")
    p_scaf.add_argument("--summary", default="")
    p_scaf.add_argument("--overwrite", action="store_true")

    p_ver = sub.add_parser("verify", help="Run mechanical 5-Rule compliance checks against a live stdio or HTTP MCP server.")
    p_ver.add_argument("--pack-id", required=True)
    p_ver.add_argument("--stdio-cmd", default="")
    p_ver.add_argument("--http-url", default="")
    p_ver.add_argument("--readonly-cmd", default="")
    p_ver.add_argument("--token-env", default="")

    p_reg = sub.add_parser("register_pack", aliases=["register-pack"], help="Register or update a pack in `packs.json`.")
    p_reg.add_argument("--pack-id", required=True)
    p_reg.add_argument("--title", required=True)
    p_reg.add_argument("--when-to-use", required=True)
    p_reg.add_argument("--transport", required=True, choices=("stdio", "http"))
    p_reg.add_argument("--command", default="")
    p_reg.add_argument("--arg", dest="args_list", action="append", default=[])
    p_reg.add_argument("--url", default="")
    p_reg.add_argument("--token-env", default="")
    p_reg.add_argument("--guide-uri", default="")
    p_reg.add_argument("--packs-file", default=None)

    p_ls = sub.add_parser("list_packs", aliases=["list-packs"], help="List registered packs in `packs.json`.")
    p_ls.add_argument("--packs-file", default=None)

    ns = parser.parse_args(argv)
    cmd = str(ns.subcommand).replace("-", "_")
    if cmd == "scaffold":
        res = scaffold_mcp_pack(pack_id=ns.pack_id, output_path=ns.output, title=ns.title, summary=ns.summary, overwrite=ns.overwrite)
    elif cmd == "verify":
        tok = os.environ.get(ns.token_env, "") if ns.token_env else ""
        res = verify_mcp_pack(pack_id=ns.pack_id, stdio_cmd=ns.stdio_cmd or None, http_url=ns.http_url, readonly_cmd=ns.readonly_cmd or None, bearer_token=tok)
    elif cmd == "register_pack":
        res = register_pack_manifest(
            pack_id=ns.pack_id, title=ns.title, when_to_use=ns.when_to_use, transport=ns.transport,
            command=ns.command, args=ns.args_list, url=ns.url, token_env=ns.token_env,
            guide_uri=ns.guide_uri, packs_file=ns.packs_file,
        )
    else:
        res = list_registered_packs(packs_file=ns.packs_file)

    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
