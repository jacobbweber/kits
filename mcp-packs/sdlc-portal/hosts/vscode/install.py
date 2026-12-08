#!/usr/bin/env python3
"""Cross-platform VS Code installer copying shared `sdlc-portal` core + `hosts/vscode` into `~/.copilot/plugins/sdlc-portal` (and optionally wiring `<workspace>/.vscode/mcp.json`)."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import sys
from pathlib import Path


def _home_dir() -> Path:
    for key in ("USERPROFILE", "HOME"):
        val = os.environ.get(key, "").strip()
        if val:
            return Path(val)
    return Path.home()


def default_target_dir() -> Path:
    return _home_dir() / ".copilot" / "plugins" / "sdlc-portal"


def install_vscode_plugin(
    target_dir: Path,
    *,
    mode: str = "standard",
    python_cmd: str = "",
    workspace_dir: Path | None = None,
) -> dict[str, str]:
    """Install the VS Code Agent Plugin bundle (`plugin.json` + `mcp.json` + `skills/`) and optional `.vscode/mcp.json`."""
    host_src = Path(__file__).resolve().parent
    pack_root = host_src.parent.parent
    dest = target_dir.expanduser().resolve()
    dest.mkdir(parents=True, exist_ok=True)
    state_dir = dest / ".state"
    state_dir.mkdir(parents=True, exist_ok=True)

    # 1. Copy VS Code host wrapper files (plugin.json, README.md, assets/)
    if dest != host_src:
        shutil.copytree(
            host_src,
            dest,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("install.py", "__pycache__", "*.pyc", ".DS_Store", ".state"),
        )

    # 2. Copy single source-of-truth SKILL.md -> skills/sdlc-portal/SKILL.md
    skill_dest = dest / "skills" / "sdlc-portal"
    skill_dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pack_root / "SKILL.md", skill_dest / "SKILL.md")

    # 3. Copy shared Python MCP server scripts (excluding Antigravity-only hook helper if desired, or keeping clean)
    dest_scripts = dest / "scripts"
    dest_scripts.mkdir(parents=True, exist_ok=True)
    expected_py: set[str] = set()
    for py_file in (pack_root / "scripts").glob("*.py"):
        if py_file.name == "sync_workspace.py":
            continue
        expected_py.add(py_file.name)
        shutil.copy2(py_file, dest_scripts / py_file.name)

    for existing in dest_scripts.glob("*.py"):
        if existing.name not in expected_py:
            try:
                existing.unlink()
            except OSError:
                pass

    # 4. Copy shared governed Stage 1-4 templates
    templates_src = pack_root / "templates"
    if templates_src.is_dir():
        shutil.copytree(
            templates_src,
            dest / "templates",
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
        )

    # 5. Copy (or build on the fly) shared UI bundle
    ui_bundle = pack_root / "ui" / "portal.html"
    if not ui_bundle.is_file():
        build_script = pack_root / "ui" / "build_ui.py"
        if build_script.is_file():
            import runpy

            runpy.run_path(str(build_script), run_name="__main__")

    if ui_bundle.is_file():
        (dest / "ui").mkdir(parents=True, exist_ok=True)
        shutil.copy2(ui_bundle, dest / "ui" / "portal.html")

    resolved_python = python_cmd.strip() or sys.executable
    server_script = str((dest_scripts / "sdlc_portal_mcp_server.py").resolve())

    # 6. Write User-plugin `mcp.json` (used when registered via `chat.pluginLocations`).
    # IMPORTANT: Never put `${workspaceFolder}` or external `$schema` URLs inside a User-level plugin `mcp.json`—
    # VS Code throws `Variable workspaceFolder can not be resolved` on User-scoped configs and blocks untrusted schema URLs.
    # Instead, `sdlc_portal_mcp_server.py` dynamically queries VS Code's active workspace via standard MCP `roots/list`!
    agent_plugin_mcp = {
        "mcpServers": {
            "sdlc-portal": {
                "command": resolved_python,
                "args": [server_script, "--mode", mode, "--state-dir", str(state_dir)],
            }
        },
    }
    (dest / "mcp.json").write_text(json.dumps(agent_plugin_mcp, indent=2) + "\n", encoding="utf-8", newline="\n")

    if os.name != "nt":
        for script in dest_scripts.glob("*.py"):
            st = script.stat().st_mode
            script.chmod(st | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    result: dict[str, str] = {"plugin_dir": str(dest)}

    # 7. Optional per-workspace `.vscode/mcp.json` + `.github/skills/sdlc-portal/SKILL.md`
    if workspace_dir is not None:
        ws = workspace_dir.expanduser().resolve()
        ws.mkdir(parents=True, exist_ok=True)
        vscode_dir = ws / ".vscode"
        vscode_dir.mkdir(parents=True, exist_ok=True)
        ws_mcp_file = vscode_dir / "mcp.json"
        existing_ws_mcp: dict = {}
        if ws_mcp_file.is_file():
            try:
                loaded = json.loads(ws_mcp_file.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    existing_ws_mcp = loaded
            except (OSError, json.JSONDecodeError):
                existing_ws_mcp = {}
        servers_map = existing_ws_mcp.setdefault("servers", {})
        servers_map["sdlc-portal"] = {
            "type": "stdio",
            "command": resolved_python,
            "args": [server_script, "--mode", mode, "--state-dir", str(state_dir)],
            "cwd": "${workspaceFolder}",
            "env": {
                "SDLC_PORTAL_DEFAULT_PROJECT": "${workspaceFolder}",
            },
        }
        ws_mcp_file.write_text(json.dumps(existing_ws_mcp, indent=2) + "\n", encoding="utf-8", newline="\n")

        ws_skill_dir = ws / ".github" / "skills" / "sdlc-portal"
        ws_skill_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pack_root / "SKILL.md", ws_skill_dir / "SKILL.md")
        result["workspace_mcp_json"] = str(ws_mcp_file)
        result["workspace_skill"] = str(ws_skill_dir / "SKILL.md")

    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="Install the Guided SDLC Doc Portal plugin for VS Code.")
    ap.add_argument("--target-dir", type=Path, default=default_target_dir())
    ap.add_argument("--mode", default="standard", choices=["read_only", "standard", "full"])
    ap.add_argument("--python", default="", help="Optional explicit Python 3.11+ interpreter path.")
    ap.add_argument(
        "--workspace",
        type=Path,
        default=None,
        help="Optional target repository path to also stamp `.vscode/mcp.json` and `.github/skills/sdlc-portal/SKILL.md`.",
    )
    args = ap.parse_args()
    res = install_vscode_plugin(
        args.target_dir,
        mode=args.mode,
        python_cmd=args.python,
        workspace_dir=args.workspace,
    )
    posix_path = res["plugin_dir"].replace("\\", "/")
    print(f"Installed sdlc-portal v1.2.1 (VS Code host) to: {res['plugin_dir']}")
    if "workspace_mcp_json" in res:
        print(f"Wired workspace MCP config: {res['workspace_mcp_json']}")
        print(f"Wired workspace skill:      {res['workspace_skill']}")
    else:
        print("\nAdd to VS Code User settings.json (Ctrl+Shift+P -> Preferences: Open User Settings (JSON)):")
        print(
            json.dumps(
                {
                    "chat.mcp.apps.enabled": True,
                    "chat.plugins.enabled": True,
                    "chat.pluginLocations": {posix_path: True},
                },
                indent=2,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
