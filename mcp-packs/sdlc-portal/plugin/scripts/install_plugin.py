#!/usr/bin/env python3
"""Cross-platform in-place installer packaging `sdlc-portal` into `~/.gemini/config/plugins/sdlc-portal`."""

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
    return _home_dir() / ".gemini" / "config" / "plugins" / "sdlc-portal"


def install_plugin(target_dir: Path, *, mode: str = "standard", python_cmd: str = "") -> Path:
    """Sync plugin files in-place (`dirs_exist_ok=True`) so active Windows/POSIX MCP servers never hit directory lock errors."""
    plugin_src = Path(__file__).resolve().parent.parent
    pack_root = plugin_src.parent
    dest = target_dir.expanduser().resolve()
    dest.mkdir(parents=True, exist_ok=True)

    if dest != plugin_src:
        shutil.copytree(
            plugin_src,
            dest,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store", ".state"),
        )

    dest_scripts = dest / "scripts"
    dest_scripts.mkdir(parents=True, exist_ok=True)
    expected_py: set[str] = set()
    for py_file in (pack_root / "scripts").glob("*.py"):
        expected_py.add(py_file.name)
        shutil.copy2(py_file, dest_scripts / py_file.name)

    for existing in dest_scripts.glob("*.py"):
        if existing.name not in expected_py and existing.name != "install_plugin.py":
            try:
                existing.unlink()
            except OSError:
                pass

    templates_src = pack_root / "templates"
    if templates_src.is_dir():
        shutil.copytree(
            templates_src,
            dest / "templates",
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
        )

    ui_bundle = pack_root / "ui" / "portal.html"
    if not ui_bundle.is_file():
        # Build on the fly if portal.html was not pre-built
        build_script = pack_root / "ui" / "build_ui.py"
        if build_script.is_file():
            import runpy

            runpy.run_path(str(build_script), run_name="__main__")

    if ui_bundle.is_file():
        (dest / "ui").mkdir(parents=True, exist_ok=True)
        shutil.copy2(ui_bundle, dest / "ui" / "portal.html")

    resolved_python = python_cmd.strip() or sys.executable
    server_script = str((dest_scripts / "sdlc_portal_mcp_server.py").resolve())

    mcp_cfg = {
        "mcpServers": {
            "sdlc-portal": {
                "command": resolved_python,
                "args": [server_script, "--mode", mode, "--state-dir", "${PLUGIN_DATA}"],
            }
        }
    }
    (dest / "mcp_config.json").write_text(json.dumps(mcp_cfg, indent=2) + "\n", encoding="utf-8", newline="\n")

    if os.name != "nt":
        for script in list(dest_scripts.glob("*.py")) + list(dest_scripts.glob("*.cmd")):
            st = script.stat().st_mode
            script.chmod(st | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    return dest


def main() -> int:
    ap = argparse.ArgumentParser(description="Install the Guided SDLC Doc Portal Antigravity plugin on this host.")
    ap.add_argument("--target-dir", type=Path, default=default_target_dir())
    ap.add_argument("--mode", default="standard", choices=["read_only", "standard", "full"])
    ap.add_argument("--python", default="", help="Optional explicit Python 3.11+ interpreter path.")
    args = ap.parse_args()
    installed = install_plugin(args.target_dir, mode=args.mode, python_cmd=args.python)
    print(f"Installed sdlc-portal v1.1.0 plugin to: {installed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
