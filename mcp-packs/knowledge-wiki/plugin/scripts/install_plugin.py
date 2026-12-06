#!/usr/bin/env python3
"""Cross-platform installer copying `knowledge-wiki/plugin` into Antigravity's plugins dir and configuring its HTTP endpoint."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


def _home_dir() -> Path:
    for env_key in ("USERPROFILE", "HOME"):
        val = os.environ.get(env_key, "").strip()
        if val:
            return Path(val)
    return Path.home()


def default_target_dir() -> Path:
    return _home_dir() / ".gemini" / "config" / "plugins" / "knowledge-wiki"


def default_user_mcp_config() -> Path:
    return _home_dir() / ".gemini" / "config" / "mcp_config.json"


def _format_host_for_url(hostname: str) -> str:
    clean = hostname.strip().strip("[]")
    return f"[{clean}]" if ":" in clean else clean


def derive_wiki_ui_endpoint(
    mcp_config_path: Path | None,
    *,
    explicit_url: str = "",
    explicit_token: str = "",
    default_port: int = 8795,
) -> tuple[str, dict[str, str]]:
    """Resolve `(endpoint_url, headers)` from CLI flags, env vars, or existing `meta-broker` config."""
    headers: dict[str, str] = {}
    tok = (
        explicit_token.strip()
        or os.environ.get("WIKI_UI_MCP_TOKEN", "").strip()
        or os.environ.get("BROKER_MCP_TOKEN", "").strip()
    )

    chosen_url = (explicit_url.strip() or os.environ.get("WIKI_UI_MCP_URL", "").strip()).rstrip("/")
    if not chosen_url and mcp_config_path is not None and mcp_config_path.is_file():
        try:
            cfg = json.loads(mcp_config_path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
        if not isinstance(cfg, dict):
            cfg = {}
        servers = cfg.get("mcpServers")
        if isinstance(servers, dict):
            ordered = sorted(
                servers.items(),
                key=lambda kv: (0 if kv[0] == "meta-broker" else 1 if "broker" in kv[0].lower() else 2),
            )
            for name, entry in ordered:
                if not isinstance(entry, dict) or entry.get("disabled") is True:
                    continue
                lname = name.lower()
                if lname != "meta-broker" and "broker" not in lname:
                    continue
                raw_url = str(entry.get("url") or entry.get("serverUrl") or "").strip()
                parsed = urlparse(raw_url)
                if parsed.scheme in ("http", "https") and parsed.hostname:
                    host_fmt = _format_host_for_url(parsed.hostname)
                    chosen_url = f"{parsed.scheme}://{host_fmt}:{int(default_port)}/mcp"
                    raw_hdrs = entry.get("headers")
                    if isinstance(raw_hdrs, dict):
                        for k, v in raw_hdrs.items():
                            if isinstance(k, str) and isinstance(v, str):
                                headers[k] = v
                    break

    if not chosen_url:
        chosen_url = f"http://127.0.0.1:{int(default_port)}/mcp"

    if tok:
        headers["Authorization"] = f"Bearer {tok}"

    return chosen_url, headers


def install_plugin(
    target_dir: Path,
    *,
    mcp_config_path: Path | None = None,
    explicit_url: str = "",
    explicit_token: str = "",
    default_port: int = 8795,
) -> dict[str, Any]:
    """Copy `plugin/` to `target_dir` and stamp the resolved `mcp_config.json`."""
    plugin_src = Path(__file__).resolve().parent.parent
    dest = target_dir.expanduser().resolve()
    cfg_source = mcp_config_path if mcp_config_path is not None else default_user_mcp_config()

    endpoint_url, headers = derive_wiki_ui_endpoint(
        cfg_source,
        explicit_url=explicit_url,
        explicit_token=explicit_token,
        default_port=default_port,
    )

    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest != plugin_src:
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(
            plugin_src,
            dest,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
        )

    server_entry: dict[str, Any] = {"url": endpoint_url}
    if headers:
        server_entry["headers"] = headers
    stamped_cfg = {"mcpServers": {"ui": server_entry}}
    (dest / "mcp_config.json").write_text(json.dumps(stamped_cfg, indent=2) + "\n", encoding="utf-8", newline="\n")

    if os.name != "nt":
        for script in (dest / "scripts").glob("*"):
            if script.is_file():
                mode = script.stat().st_mode
                script.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    return {
        "target_dir": str(dest),
        "endpoint_url": endpoint_url,
        "has_auth_header": "Authorization" in headers,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Install the Knowledge Wiki Antigravity MCP App plugin locally.")
    parser.add_argument(
        "--target-dir",
        type=Path,
        default=default_target_dir(),
        help="Destination plugin directory (default: ~/.gemini/config/plugins/knowledge-wiki)",
    )
    parser.add_argument(
        "--mcp-config",
        type=Path,
        default=default_user_mcp_config(),
        help="Path to local mcp_config.json used to auto-discover the meta-broker host.",
    )
    parser.add_argument("--url", default="", help="Explicit Streamable HTTP URL for wiki-ui-mcp (e.g. http://<host>:8795/mcp).")
    parser.add_argument("--token", default="", help="Optional Bearer token for wiki-ui-mcp.")
    parser.add_argument("--port", type=int, default=8795, help="Default wiki-ui-mcp port when deriving from meta-broker host (default: 8795).")
    args = parser.parse_args()

    res = install_plugin(
        args.target_dir,
        mcp_config_path=args.mcp_config,
        explicit_url=args.url,
        explicit_token=args.token,
        default_port=args.port,
    )
    print(f"Installed knowledge-wiki plugin to: {res['target_dir']}")
    print(f"Configured Wiki UI MCP endpoint   : {res['endpoint_url']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
