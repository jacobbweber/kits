#!/usr/bin/env python3
"""Cross-platform in-place installer and guided setup wizard for `local-gpu-worker` v2.1."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import sys
from pathlib import Path
from typing import Any


def _home_dir() -> Path:
    for key in ("USERPROFILE", "HOME"):
        val = os.environ.get(key, "").strip()
        if val:
            return Path(val)
    return Path.home()


def default_target_dir() -> Path:
    return _home_dir() / ".gemini" / "config" / "plugins" / "local-gpu-worker"


def _parse_urls(raw: str) -> list[str]:
    return list(dict.fromkeys(u.strip().rstrip("/") for u in raw.split(",") if u.strip()))


def build_fleet_dict(
    *,
    vllm_enabled: bool = True,
    vllm_label: str = "vllm",
    vllm_urls: list[str] | None = None,
    vllm_concurrency: int = 2,
    vllm_anchor_model: str = "",
    ollama_enabled: bool = True,
    ollama_label: str = "ollama",
    ollama_urls: list[str] | None = None,
    ollama_concurrency: int = 1,
    ollama_anchor_model: str = "",
) -> dict[str, Any]:
    return {
        "vllm": {
            "enabled": bool(vllm_enabled),
            "label": vllm_label.strip() or "vllm",
            "urls": vllm_urls if vllm_urls is not None else ["http://127.0.0.1:8099"],
            "concurrency": max(1, min(int(vllm_concurrency), 8)),
            "anchor_model": vllm_anchor_model.strip(),
            "supports_swap": True,
        },
        "ollama": {
            "enabled": bool(ollama_enabled),
            "label": ollama_label.strip() or "ollama",
            "urls": ollama_urls if ollama_urls is not None else ["http://127.0.0.1:11434"],
            "concurrency": max(1, min(int(ollama_concurrency), 8)),
            "anchor_model": ollama_anchor_model.strip(),
        },
    }


def write_fleet_config(dest_path: Path, fleet_doc: dict[str, Any]) -> Path:
    resolved = dest_path.expanduser().resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    tmp = resolved.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(fleet_doc, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, resolved)
    return resolved


def _probe_and_print(pack_scripts_dir: Path, fleet_doc: dict[str, Any]) -> tuple[list[str], list[str]]:
    if str(pack_scripts_dir) not in sys.path:
        sys.path.insert(0, str(pack_scripts_dir))
    from worker_adapters import OllamaAdapter, VllmAdapter  # noqa: E402

    v_models: list[str] = []
    o_models: list[str] = []

    v_cfg = fleet_doc["vllm"]
    if v_cfg["enabled"] and v_cfg["urls"]:
        st = VllmAdapter(tuple(v_cfg["urls"]), display_label=v_cfg["label"]).probe(timeout=3.0)
        v_models = [m.model_id for m in st.models]
        if st.healthy:
            print(f"  [OK] vLLM ({v_cfg['label']}) at {st.base_url} -> models: {', '.join(v_models)}")
        else:
            print(f"  [OFFLINE] vLLM ({v_cfg['label']}) -> {st.error}")

    o_cfg = fleet_doc["ollama"]
    if o_cfg["enabled"] and o_cfg["urls"]:
        st = OllamaAdapter(tuple(o_cfg["urls"]), display_label=o_cfg["label"]).probe(timeout=3.0)
        o_models = [m.model_id for m in st.models]
        if st.healthy:
            print(f"  [OK] Ollama ({o_cfg['label']}) at {st.base_url} -> models: {', '.join(o_models)}")
        else:
            print(f"  [OFFLINE] Ollama ({o_cfg['label']}) -> {st.error}")

    return v_models, o_models


def run_interactive_setup(pack_scripts_dir: Path, fleet_out: Path) -> Path:
    """Interactive endpoint & model discovery wizard writing `fleet.json`."""
    print("\n=== local-gpu-worker Fleet Setup ===")
    print("Enter comma-separated URLs (or type 'off' to disable a node; press Enter for localhost default).\n")

    v_raw = input("1. vLLM / OpenAI-compatible URL(s) [http://127.0.0.1:8099] (or 'off'): ").strip()
    if v_raw.lower() in ("off", "none", "skip", "no"):
        v_enabled = False
        v_urls: list[str] = []
        v_label = "vllm"
        v_conc = 2
    else:
        v_enabled = True
        v_urls = _parse_urls(v_raw) or ["http://127.0.0.1:8099"]
        v_label = input("   vLLM display label [vllm]: ").strip() or "vllm"
        conc_raw = input("   vLLM max concurrency [2]: ").strip()
        v_conc = int(conc_raw) if conc_raw.isdigit() else 2

    o_raw = input("\n2. Ollama URL(s) [http://127.0.0.1:11434] (or 'off'): ").strip()
    if o_raw.lower() in ("off", "none", "skip", "no"):
        o_enabled = False
        o_urls: list[str] = []
        o_label = "ollama"
        o_conc = 1
    else:
        o_enabled = True
        o_urls = _parse_urls(o_raw) or ["http://127.0.0.1:11434"]
        o_label = input("   Ollama display label [ollama]: ").strip() or "ollama"
        conc_raw = input("   Ollama max concurrency [1]: ").strip()
        o_conc = int(conc_raw) if conc_raw.isdigit() else 1

    fleet_doc = build_fleet_dict(
        vllm_enabled=v_enabled,
        vllm_label=v_label,
        vllm_urls=v_urls,
        vllm_concurrency=v_conc,
        ollama_enabled=o_enabled,
        ollama_label=o_label,
        ollama_urls=o_urls,
        ollama_concurrency=o_conc,
    )

    print("\nProbing configured endpoints...")
    _, o_models = _probe_and_print(pack_scripts_dir, fleet_doc)

    if o_enabled and o_models:
        default_anchor = o_models[0]
        anchor = input(f"\nOptional Ollama anchor model to keep warm (Enter for none, e.g. {default_anchor}): ").strip()
        fleet_doc["ollama"]["anchor_model"] = anchor

    saved = write_fleet_config(fleet_out, fleet_doc)
    print(f"\nSaved fleet config to: {saved}")
    return saved


def install_plugin(
    target_dir: Path,
    *,
    mode: str = "standard",
    python_cmd: str = "",
    fleet_doc: dict[str, Any] | None = None,
    fleet_config_out: Path | None = None,
) -> Path:
    """Sync plugin files in-place (`dirs_exist_ok=True`) so Windows cwd locks on active MCP servers never raise WinError 32."""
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
    expected_py = set()
    for py_file in (pack_root / "scripts").glob("*.py"):
        expected_py.add(py_file.name)
        shutil.copy2(py_file, dest_scripts / py_file.name)
    # Remove stale retired .py scripts without deleting the directory itself
    for existing in dest_scripts.glob("*.py"):
        if existing.name not in expected_py and existing.name != "install_plugin.py":
            try:
                existing.unlink()
            except OSError:
                pass

    for extra_dir in ("evals", "references"):
        src_d = pack_root / extra_dir
        if src_d.is_dir():
            shutil.copytree(
                src_d,
                dest / extra_dir,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )

    example_cfg = pack_root / "fleet.example.json"
    if example_cfg.is_file():
        shutil.copy2(example_cfg, dest / "fleet.example.json")

    ui_bundle = pack_root / "ui" / "dist" / "dashboard.html"
    if ui_bundle.is_file():
        (dest / "ui").mkdir(parents=True, exist_ok=True)
        shutil.copy2(ui_bundle, dest / "ui" / "dashboard.html")

    if fleet_doc is not None:
        cfg_dest = fleet_config_out or (dest / ".state" / "fleet.json")
        write_fleet_config(cfg_dest, fleet_doc)

    resolved_python = python_cmd.strip() or sys.executable
    server_script = str((dest_scripts / "gpu_worker_mcp_server.py").resolve())

    mcp_cfg = {
        "mcpServers": {
            "gpu-worker": {
                "command": resolved_python,
                "args": [server_script, "--mode", mode, "--state-dir", "${PLUGIN_DATA}"],
            }
        }
    }
    (dest / "mcp_config.json").write_text(json.dumps(mcp_cfg, indent=2) + "\n", encoding="utf-8", newline="\n")

    if os.name != "nt":
        for script in dest_scripts.glob("*.py"):
            st = script.stat().st_mode
            script.chmod(st | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    return dest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Install and configure the local-gpu-worker v2.1 Antigravity plugin.")
    ap.add_argument("--target-dir", type=Path, default=default_target_dir())
    ap.add_argument("--mode", default="standard", choices=["read_only", "standard", "full"])
    ap.add_argument("--python", default="", help="Optional explicit Python 3.11+ interpreter path.")
    ap.add_argument("--setup", action="store_true", help="Run interactive endpoint & model discovery wizard.")
    ap.add_argument("--vllm-url", default="", help="Comma-separated vLLM URL(s), e.g. http://127.0.0.1:8099")
    ap.add_argument("--vllm-label", default="vllm", help="Display label for the vLLM host.")
    ap.add_argument("--vllm-concurrency", type=int, default=2)
    ap.add_argument("--vllm-anchor-model", default="")
    ap.add_argument("--disable-vllm", action="store_true", help="Disable vLLM node in fleet.json.")
    ap.add_argument("--ollama-url", default="", help="Comma-separated Ollama URL(s), e.g. http://127.0.0.1:11434")
    ap.add_argument("--ollama-label", default="ollama", help="Display label for the Ollama host.")
    ap.add_argument("--ollama-concurrency", type=int, default=1)
    ap.add_argument("--ollama-anchor-model", default="", help="Optional Ollama model ID to prefer keeping warm.")
    ap.add_argument("--disable-ollama", action="store_true", help="Disable Ollama node in fleet.json.")
    ap.add_argument("--fleet-config-out", type=Path, default=None, help="Output path for fleet.json (default: <target-dir>/.state/fleet.json).")
    args = ap.parse_args(argv)

    has_url_flags = any(
        [
            bool(args.vllm_url.strip()),
            bool(args.ollama_url.strip()),
            args.disable_vllm,
            args.disable_ollama,
        ]
    )
    fleet_doc: dict[str, Any] | None = None
    if has_url_flags:
        fleet_doc = build_fleet_dict(
            vllm_enabled=not args.disable_vllm,
            vllm_label=args.vllm_label,
            vllm_urls=_parse_urls(args.vllm_url) if args.vllm_url.strip() else (["http://127.0.0.1:8099"] if not args.disable_vllm else []),
            vllm_concurrency=args.vllm_concurrency,
            vllm_anchor_model=args.vllm_anchor_model,
            ollama_enabled=not args.disable_ollama,
            ollama_label=args.ollama_label,
            ollama_urls=_parse_urls(args.ollama_url) if args.ollama_url.strip() else (["http://127.0.0.1:11434"] if not args.disable_ollama else []),
            ollama_concurrency=args.ollama_concurrency,
            ollama_anchor_model=args.ollama_anchor_model,
        )

    installed = install_plugin(
        args.target_dir,
        mode=args.mode,
        python_cmd=args.python,
        fleet_doc=fleet_doc,
        fleet_config_out=args.fleet_config_out,
    )
    print(f"Installed local-gpu-worker v2.1 plugin to: {installed}")

    fleet_out = args.fleet_config_out or (installed / ".state" / "fleet.json")
    if args.setup:
        run_interactive_setup(installed / "scripts", fleet_out)
    elif fleet_doc is not None:
        print(f"Wrote fleet config to: {fleet_out.expanduser().resolve()}")
    elif not fleet_out.is_file():
        print(
            "\nNext step — configure your local LLM endpoints:\n"
            f"  1. Interactive wizard: python \"{Path(__file__).resolve()}\" --setup\n"
            f"  2. Or copy {installed / 'fleet.example.json'} -> {fleet_out}\n"
            "  3. Or set env vars GPU_WORKER_VLLM_URL / GPU_WORKER_OLLAMA_URL"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
