#!/usr/bin/env python3
"""5-Rule Self-Documenting MCP Server for `local-gpu-worker` v2.0 (`gpu-worker://guide`, stdio + HTTP + async `--run-job`)."""

from __future__ import annotations

import argparse
import hmac
import json
import os
import secrets
import sys
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

SCRIPT_DIR = Path(__file__).resolve().parent
PACK_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from worker_adapters import StateStoreAdapter  # noqa: E402
from worker_coordinator import GpuWorkerCoordinator  # noqa: E402
from worker_evals import run_eval_suite  # noqa: E402

PACK_ID = "gpu-worker"
SERVER_NAME = "gpu-worker-mcp"
SERVER_TITLE = "Local GPU Worker Fleet v2.1 (vLLM + Ollama)"
SERVER_VERSION = "2.1.0"
PACK_SUMMARY = (
    "Deterministic state-machine workflows, Pass-by-Path recon, git-diff review, multimodal vision QA, "
    "Cross-Host Judging, verified drafting, async jobs, Golden Evals, and usage/cost dashboard across configured vLLM & Ollama endpoints."
)
GUIDE_URI = "gpu-worker://guide"
DASHBOARD_URI = "ui://gpu-worker/dashboard.html"
DASHBOARD_MIME = "text/html;profile=mcp-app"

HANDSHAKE_INSTRUCTIONS = (
    "Local GPU Worker v2.1: deterministic Pass-by-Path recon, OODA/critique, diff review, vision, verified drafting, "
    "dual-GPU batch & GPU Fleet dashboard. Read gpu-worker://guide (or call get_gpu_worker_guide) first."
)

MODE_TIERS = {
    "read_only": frozenset({"read"}),
    "standard": frozenset({"read", "standard"}),
    "full": frozenset({"read", "standard", "destructive"}),
}


class ConfirmationStore:
    """Single-use, TTL-bounded confirmation tokens locked to canonical `(action, args)` JSON."""

    def __init__(self, ttl_seconds: float = 120.0) -> None:
        self.ttl = ttl_seconds
        self._lock = threading.Lock()
        self._pending: dict[str, tuple[str, str, float]] = {}

    @staticmethod
    def _key(action: str, args: dict[str, Any]) -> str:
        clean = {k: v for k, v in args.items() if k != "confirmation_token"}
        return json.dumps({"action": action, "args": clean}, sort_keys=True, separators=(",", ":"), default=str)

    def issue(self, action: str, args: dict[str, Any]) -> str:
        now = time.monotonic()
        tok = secrets.token_urlsafe(24)
        with self._lock:
            self._pending = {t: v for t, v in self._pending.items() if v[2] > now}
            self._pending[tok] = (action, self._key(action, args), now + self.ttl)
        return tok

    def consume(self, token: str, action: str, args: dict[str, Any]) -> str | None:
        now = time.monotonic()
        with self._lock:
            entry = self._pending.pop((token or "").strip(), None)
        if entry is None:
            return "Unknown or already-used confirmation_token. Call once without confirmation_token first."
        if entry[2] <= now:
            return "Expired confirmation_token. Call again without confirmation_token for a fresh summary."
        if entry[0] != action or entry[1] != self._key(action, args):
            return "confirmation_token was issued for different arguments and was discarded."
        return None


@dataclass(frozen=True)
class ToolDef:
    name: str
    tier: str
    description: str
    input_schema: dict[str, Any]
    annotations: dict[str, bool]
    fn: Callable[[dict[str, Any]], dict[str, Any]]
    title: str = ""
    meta: dict[str, Any] | None = None


def load_dashboard_html() -> str:
    """Load the self-contained MCP App HTML bundle from installed `ui/dashboard.html` or repo `ui/dist/dashboard.html`."""
    for candidate in (PACK_ROOT / "ui" / "dashboard.html", PACK_ROOT / "ui" / "dist" / "dashboard.html"):
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8", errors="replace")
    return "<!DOCTYPE html><html><body><h3>GPU Fleet Dashboard bundle not found. Run npm run build in ui/.</h3></body></html>"


def render_guide(mode: str, tool_names: Sequence[str], ttl: int = 120) -> str:
    return (
        f"# {SERVER_TITLE} — Operational Guide (`{SERVER_NAME}`)\n\n"
        f"## Scope\n{PACK_SUMMARY}\n\n"
        f"## Active Mode: `{mode}`\nEnabled tools ({len(tool_names)}): {', '.join(tool_names)}.\n\n"
        "## First-Time Setup (Endpoints & Model Discovery)\n"
        "- Call `worker_fleet_status()` first. Models and capabilities (vision, thinking, context length) are auto-discovered from `/v1/models` (vLLM/OpenAI-compatible) and `/api/tags` + `/api/show` (Ollama).\n"
        "- If `worker_fleet_status` returns `setup_required: true`, ask the user for their Ollama and/or vLLM endpoint URL(s), guide them to run `python plugin/scripts/install_plugin.py --setup` or write `<state_dir>/fleet.json` (see `fleet.example.json`), or set `GPU_WORKER_VLLM_URL` / `GPU_WORKER_OLLAMA_URL`, then re-run `worker_fleet_status`.\n\n"
        "## Rigor Gears & State-Machine Guarantees\n"
        "- **`rigor='fast'`:** Single-pass extraction (`~1.5–3s`), ideal for quick multi-file lookups.\n"
        "- **`rigor='verified'`:** Enforces JSON completeness + `NFKC` verbatim quote grounding (`CODE_VERIFIER`), "
        "triggering targeted repair on Strike 1 and automatic local file window expansion (`EXPAND_PROBE`) on Strike 2.\n"
        "- **`rigor='judged'` *(Default on `worker_reason` & `worker_review_diff`)*:** Adds `CROSS_HOST_JUDGE` pairing "
        "two distinct model families/nodes across real code windows.\n\n"
        "## Zero-Thrash Residency & Async Jobs\n"
        "1. Routing prefers already-loaded resident models (and any configured `anchor_model` on Ollama) to avoid GPU weight eviction.\n"
        "2. Pass `async_job=true` on long batches, deep OODA runs, or `worker_swap_vllm_model` (`600-900s` swap window) and poll "
        "`worker_job_status(job_id=...)`.\n"
        f"3. In `full` mode, `worker_swap_vllm_model` requires a 2-step `confirmation_token` (valid `{ttl}`s).\n"
    )


def _execute_tool_sync(
    tool_name: str,
    a: dict[str, Any],
    coordinator: GpuWorkerCoordinator,
    on_stage: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    if tool_name == "worker_inspect_files":
        return coordinator.inspect_files(
            paths=list(a.get("paths") or []),
            question=str(a.get("question") or ""),
            rigor=str(a.get("rigor") or "fast"),
            output_format=str(a.get("output_format") or "brief"),
            required_json_keys=list(a.get("required_json_keys") or []),
            profile=str(a.get("profile") or "auto"),
            thinking=str(a.get("thinking") or "off"),
            prefer_node=str(a.get("prefer_node") or "auto"),
            max_lines_per_file=int(a.get("max_lines_per_file") or 450),
            log_mode=bool(a.get("log_mode", False)),
            on_stage=on_stage,
        )
    if tool_name == "worker_reason":
        return coordinator.reason(
            problem=str(a.get("problem") or ""),
            context_paths=list(a.get("context_paths") or []),
            mode=str(a.get("mode") or "critique"),
            rigor=str(a.get("rigor") or "judged"),
            output_format=str(a.get("output_format") or "json"),
            prefer_node=str(a.get("prefer_node") or "auto"),
            explicit_model=str(a.get("explicit_model") or ""),
            allow_swap=bool(a.get("allow_swap", False)),
            on_stage=on_stage,
        )
    if tool_name == "worker_review_diff":
        return coordinator.review_diff(
            repo_path=str(a.get("repo_path") or "."),
            base_ref=str(a.get("base_ref") or "HEAD"),
            staged_only=bool(a.get("staged_only", False)),
            paths=list(a.get("paths") or []) or None,
            focus=str(a.get("focus") or ""),
            rigor=str(a.get("rigor") or "judged"),
            prefer_node=str(a.get("prefer_node") or "auto"),
            on_stage=on_stage,
        )
    if tool_name == "worker_draft_file":
        return coordinator.draft_file(
            target_path=str(a.get("target_path") or ""),
            spec=str(a.get("spec") or ""),
            reference_paths=list(a.get("reference_paths") or []),
            overwrite=bool(a.get("overwrite", False)),
            verify_cmd=a.get("verify_cmd"),
            verify_cwd=str(a.get("verify_cwd") or ""),
            max_repairs=int(a.get("max_repairs", 2)),
            rigor=str(a.get("rigor") or "verified"),
            prefer_node=str(a.get("prefer_node") or "auto"),
            on_stage=on_stage,
        )
    if tool_name == "worker_batch_map":
        return coordinator.batch_map(
            paths=list(a.get("paths") or []),
            task_prompt=str(a.get("task_prompt") or ""),
            concurrency=int(a.get("concurrency") or 3),
            output_format=str(a.get("output_format") or "brief"),
            max_lines_per_file=int(a.get("max_lines_per_file") or 350),
        )
    if tool_name == "worker_run_evals":
        live = not bool(a.get("offline", False))
        rep_str = str(a.get("report_path") or "").strip()
        rep_path = Path(rep_str).expanduser().resolve() if rep_str else None
        return run_eval_suite(live_gpu=live, report_path=rep_path, case_filter=str(a.get("case_filter") or ""))
    if tool_name == "worker_swap_vllm_model":
        return coordinator.swap_vllm_model(
            str(a.get("model_id") or "").strip(),
            timeout_seconds=int(a.get("timeout_seconds") or 900),
            on_stage=on_stage,
        )
    return {"ok": False, "error": f"Unsupported job tool: {tool_name}"}


def build_pack_tools(mode: str, confirms: ConfirmationStore, coordinator: GpuWorkerCoordinator) -> list[ToolDef]:
    server_file = Path(__file__).resolve()
    tools: list[ToolDef] = []

    def _active_names() -> list[str]:
        return [t.name for t in tools if t.tier in MODE_TIERS[mode]]

    def _maybe_async(tool_name: str, a: dict[str, Any]) -> dict[str, Any]:
        if bool(a.get("async_job", False)):
            return coordinator.enqueue_async_job(server_file, tool_name, a)
        return _execute_tool_sync(tool_name, a, coordinator)

    tools.extend(
        [
            ToolDef(
                name="get_gpu_worker_guide",
                tier="read",
                description="Return the `gpu-worker://guide` v2.0 operational runbook, rigor gears (`fast`|`verified`|`judged`), and zero-thrash rules.",
                input_schema={"type": "object", "properties": {}, "additionalProperties": False},
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda _a: {"ok": True, "mode": mode, "guide": render_guide(mode, _active_names())},
            ),
            ToolDef(
                name="worker_fleet_status",
                tier="read",
                description="Probe live health (`ready`|`swapping`|`offline`), resident VRAM models, concurrency caps, and capabilities across configured vLLM and Ollama nodes.",
                input_schema={
                    "type": "object",
                    "properties": {"refresh": {"type": "boolean", "description": "Bypass 45s cache and probe live (default true)."}},
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: coordinator.fleet_status(refresh=bool(a.get("refresh", True))),
            ),
            ToolDef(
                name="worker_job_status",
                tier="read",
                description="Inspect a disk-backed background job (`job_id`) started with `async_job=true`, or list recent jobs when `job_id` is omitted.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "job_id": {"type": "string", "description": "Job identifier returned by `async_job=true`."},
                        "limit": {"type": "integer", "description": "Max recent jobs when `job_id` is omitted (default 15)."},
                    },
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: coordinator.job_status(job_id=str(a.get("job_id") or ""), limit=int(a.get("limit") or 15)),
            ),
            ToolDef(
                name="open_gpu_dashboard",
                tier="read",
                title="GPU Fleet",
                description="Open the interactive Antigravity GPU Fleet usage, token-offload, cost-savings, and live residency dashboard (`ui://gpu-worker/dashboard.html`).",
                input_schema={
                    "type": "object",
                    "properties": {
                        "window": {"type": "string", "enum": ["24h", "7d", "30d", "all"], "description": "Time window (default 'all')."},
                        "refresh_fleet": {"type": "boolean", "description": "Probe live hosts before opening (default false)."},
                    },
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                meta={
                    "ui": {"resourceUri": DASHBOARD_URI},
                    "com.google.antigravity/ui": {
                        "entrypoints": [
                            {"type": "aux_pane", "title": "GPU Fleet"},
                            {"type": "global", "title": "GPU Fleet"},
                        ]
                    },
                },
                fn=lambda a: coordinator.dashboard_data(
                    window=str(a.get("window") or "all"),
                    include_fleet=True,
                    refresh_fleet=bool(a.get("refresh_fleet", False)),
                ),
            ),
            ToolDef(
                name="app_get_dashboard_data",
                tier="read",
                description="App-only telemetry, cost-savings, and fleet status query for the GPU Fleet MCP App.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "window": {"type": "string", "enum": ["24h", "7d", "30d", "all"]},
                        "refresh_fleet": {"type": "boolean"},
                    },
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                meta={"ui": {"visibility": ["app"]}},
                fn=lambda a: coordinator.dashboard_data(
                    window=str(a.get("window") or "all"),
                    include_fleet=True,
                    refresh_fleet=bool(a.get("refresh_fleet", False)),
                ),
            ),
            ToolDef(
                name="app_update_pricing_config",
                tier="standard",
                description="App-only reference pricing rate updater for the GPU Fleet MCP App (`standard` and `full` modes).",
                input_schema={
                    "type": "object",
                    "properties": {
                        "preset": {"type": "string"},
                        "input_per_1m_usd": {"type": "number"},
                        "output_per_1m_usd": {"type": "number"},
                        "vision_tokens_per_image": {"type": "integer"},
                        "window": {"type": "string"},
                    },
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                meta={"ui": {"visibility": ["app"]}},
                fn=lambda a: coordinator.update_pricing_config(a),
            ),
            ToolDef(
                name="worker_inspect_files",
                tier="read",
                description="Pass-by-Path multi-file recon and `log_mode` compiler/engine log triage (`rigor`: `fast`|`verified`|`judged`). Reads local files outside frontier context.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "paths": {"type": "array", "items": {"type": "string"}, "description": "Local file paths, folders, or globs."},
                        "question": {"type": "string", "description": "Specific question or extraction goal."},
                        "rigor": {"type": "string", "enum": ["fast", "verified", "judged"], "description": "Default 'fast'; use 'verified' or 'judged' to mechanically check line quotes."},
                        "output_format": {"type": "string", "enum": ["brief", "json"]},
                        "required_json_keys": {"type": "array", "items": {"type": "string"}},
                        "profile": {"type": "string", "enum": ["auto", "fast", "long_context", "reasoning", "code"]},
                        "thinking": {"type": "string", "enum": ["auto", "off", "on"]},
                        "prefer_node": {"type": "string", "enum": ["auto", "vllm", "ollama"]},
                        "max_lines_per_file": {"type": "integer"},
                        "log_mode": {"type": "boolean", "description": "Extract matched error windows + tail for multi-thousand-line logs."},
                        "async_job": {"type": "boolean", "description": "Run in background and return pollable `job_id`."},
                    },
                    "required": ["paths", "question"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: _maybe_async("worker_inspect_files", a),
            ),
            ToolDef(
                name="worker_inspect_visual",
                tier="read",
                description="Pass-by-Path multimodal vision QA (routes to a vision-capable model, e.g. Ollama or vLLM) on 1..4 local PNG/JPG/WEBP screenshots or 3D contact sheets.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "image_paths": {"type": "array", "items": {"type": "string"}, "description": "1..4 local image paths."},
                        "prompt": {"type": "string", "description": "Visual verification prompt."},
                        "output_format": {"type": "string", "enum": ["brief", "json"]},
                        "required_json_keys": {"type": "array", "items": {"type": "string"}},
                        "prefer_node": {"type": "string", "enum": ["auto", "vllm", "ollama"]},
                        "allow_swap": {"type": "boolean"},
                    },
                    "required": ["image_paths", "prompt"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: coordinator.inspect_visual(
                    image_paths=list(a.get("image_paths") or []),
                    prompt=str(a.get("prompt") or ""),
                    output_format=str(a.get("output_format") or "brief"),
                    required_json_keys=list(a.get("required_json_keys") or []),
                    prefer_node=str(a.get("prefer_node") or "auto"),
                    allow_swap=bool(a.get("allow_swap", False)),
                ),
            ),
            ToolDef(
                name="worker_reason",
                tier="read",
                description="Forced state-machine reasoning (`ooda`, `critique`, `root_cause`, `algorithm`, `test_matrix`) with deterministic quote verification, 2-strike Probe expansion, and Cross-Host Judge.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "problem": {"type": "string", "description": "Problem statement, architecture fork, or bug symptoms."},
                        "context_paths": {"type": "array", "items": {"type": "string"}, "description": "Optional local files/globs read as numbered evidence."},
                        "mode": {"type": "string", "enum": ["ooda", "critique", "root_cause", "algorithm", "test_matrix"]},
                        "rigor": {"type": "string", "enum": ["fast", "verified", "judged"], "description": "Default 'judged' (Worker + Code Verifier + Cross-Host Judge)."},
                        "output_format": {"type": "string", "enum": ["json", "brief"]},
                        "prefer_node": {"type": "string", "enum": ["auto", "vllm", "ollama"]},
                        "explicit_model": {"type": "string"},
                        "allow_swap": {"type": "boolean"},
                        "async_job": {"type": "boolean", "description": "Run detached and return `job_id` for strict-timeout clients."},
                    },
                    "required": ["problem"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: _maybe_async("worker_reason", a),
            ),
            ToolDef(
                name="worker_review_diff",
                tier="read",
                description="Run local `git diff` on disk, map exact post-change `+L<line>` hunks (CRLF-safe), and execute verified + Cross-Host-Judged pre-commit defect detection.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "repo_path": {"type": "string", "description": "Local Git repository path (default '.')."},
                        "base_ref": {"type": "string", "description": "Git ref to diff against (default 'HEAD')."},
                        "staged_only": {"type": "boolean", "description": "Diff staged index (`--staged`) only."},
                        "paths": {"type": "array", "items": {"type": "string"}, "description": "Optional path filters."},
                        "focus": {"type": "string", "description": "Optional review focus (e.g. concurrency, security, Unreal rules)."},
                        "rigor": {"type": "string", "enum": ["fast", "verified", "judged"], "description": "Default 'judged'."},
                        "prefer_node": {"type": "string", "enum": ["auto", "vllm", "ollama"]},
                        "async_job": {"type": "boolean"},
                    },
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: _maybe_async("worker_review_diff", a),
            ),
            ToolDef(
                name="worker_batch_map",
                tier="read",
                description="Semaphore-paced dual-GPU parallel map-reduce across configured vLLM and Ollama nodes simultaneously over up to 50 files.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "paths": {"type": "array", "items": {"type": "string"}},
                        "task_prompt": {"type": "string"},
                        "concurrency": {"type": "integer", "description": "1..4 (default 3, paced by configured node concurrency)."},
                        "output_format": {"type": "string", "enum": ["brief", "json"]},
                        "max_lines_per_file": {"type": "integer"},
                        "async_job": {"type": "boolean"},
                    },
                    "required": ["paths", "task_prompt"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: _maybe_async("worker_batch_map", a),
            ),
            ToolDef(
                name="worker_draft_file",
                tier="standard",
                description="Spec-to-file generator (`standard` & `full` modes). Stages `.draft` when `overwrite=false`, runs allowlisted `verify_cmd` with bounded self-repair, and optionally Cross-Host Judges.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "target_path": {"type": "string"},
                        "spec": {"type": "string"},
                        "reference_paths": {"type": "array", "items": {"type": "string"}},
                        "overwrite": {"type": "boolean"},
                        "verify_cmd": {"type": "array", "items": {"type": "string"}, "description": "Allowlisted test/compiler argv (`{target}` placeholder supported)."},
                        "verify_cwd": {"type": "string"},
                        "max_repairs": {"type": "integer"},
                        "rigor": {"type": "string", "enum": ["verified", "judged"]},
                        "prefer_node": {"type": "string", "enum": ["auto", "vllm", "ollama"]},
                        "async_job": {"type": "boolean"},
                    },
                    "required": ["target_path", "spec"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: _maybe_async("worker_draft_file", a),
            ),
            ToolDef(
                name="worker_run_evals",
                tier="standard",
                description="Execute the `local-gpu-worker` Golden Evaluation benchmark suite (`offline` deterministic or live dual-GPU) and optionally write a Markdown scorecard.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "offline": {"type": "boolean", "description": "Run deterministic verifier evals only without GPU calls."},
                        "case_filter": {"type": "string", "description": "Optional case ID substring filter."},
                        "report_path": {"type": "string", "description": "Optional Markdown report output path."},
                        "async_job": {"type": "boolean"},
                    },
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: _maybe_async("worker_run_evals", a),
            ),
            ToolDef(
                name="worker_swap_vllm_model",
                tier="destructive",
                description="Hot-swap the resident vLLM model via a vLLM gateway `/health` endpoint with forgiving 600-900s polling (`full` mode only). Call without `confirmation_token` first, get human approval, then pass `confirmation_token`.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "model_id": {"type": "string", "description": "Target catalog model ID on the vLLM endpoint."},
                        "timeout_seconds": {"type": "integer", "description": "Swap readiness timeout (360..1200, default 900s)."},
                        "async_job": {"type": "boolean", "description": "Run swap in background job so client never times out."},
                        "confirmation_token": {"type": "string", "description": "Single-use confirmation token after human approval."},
                    },
                    "required": ["model_id"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False},
                fn=lambda a: (
                    {"ok": False, "error": "`model_id` is required.", "violations": ["missing_model_id"]}
                    if not str(a.get("model_id") or "").strip()
                    else (
                        {
                            "ok": True,
                            "status": "confirmation_required",
                            "summary": f"Hot-swap resident vLLM model to `{a.get('model_id')}` (up to 6-15 min reload).",
                            "confirmation_token": confirms.issue("swap_vllm_model", a),
                            "expires_in_seconds": 120,
                        }
                        if not str(a.get("confirmation_token") or "").strip()
                        else (
                            {"ok": False, "error": err, "violations": [err]}
                            if (err := confirms.consume(str(a.get("confirmation_token") or ""), "swap_vllm_model", a))
                            else _maybe_async("worker_swap_vllm_model", a)
                        )
                    )
                ),
            ),
        ]
    )
    return [t for t in tools if t.tier in MODE_TIERS[mode]]


class PackMcpDispatcher:
    """JSON-RPC 2.0 MCP dispatcher supporting stdio and Streamable HTTP `/mcp`."""

    def __init__(self, mode: str = "standard", coordinator: GpuWorkerCoordinator | None = None) -> None:
        self.mode = mode
        self.confirms = ConfirmationStore()
        self.coordinator = coordinator or GpuWorkerCoordinator()
        self.tools = {t.name: t for t in build_pack_tools(mode, self.confirms, self.coordinator)}

    def handle(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid JSON-RPC 2.0."}}
        method, req_id = str(msg.get("method") or ""), msg.get("id")
        if req_id is None or method.startswith("notifications/"):
            return None
        raw_p = msg.get("params")
        params: dict[str, Any] = raw_p if isinstance(raw_p, dict) else {}

        if method == "initialize":
            ver = str(params.get("protocolVersion") or "2025-03-26")
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": ver if ver in ("2025-03-26", "2024-11-05") else "2025-03-26",
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                        "prompts": {"listChanged": False},
                    },
                    "serverInfo": {"name": SERVER_NAME, "title": SERVER_TITLE, "version": SERVER_VERSION},
                    "instructions": HANDSHAKE_INSTRUCTIONS,
                },
            }
        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "tools/list":
            serialized_tools: list[dict[str, Any]] = []
            for t in self.tools.values():
                entry: dict[str, Any] = {
                    "name": t.name,
                    "description": t.description,
                    "inputSchema": t.input_schema,
                    "annotations": t.annotations,
                }
                if t.title:
                    entry["title"] = t.title
                if t.meta:
                    entry["_meta"] = t.meta
                serialized_tools.append(entry)
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": serialized_tools}}
        if method == "tools/call":
            t = self.tools.get(str(params.get("name") or ""))
            if t is None:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown tool `{params.get('name')}`."}}
            raw_a = params.get("arguments")
            try:
                res = t.fn(raw_a if isinstance(raw_a, dict) else {})
            except Exception as exc:  # noqa: BLE001
                res = {"ok": False, "error": str(exc), "violations": [str(exc)]}
            ok = bool(res.get("ok", True))
            if t.name == "open_gpu_dashboard" and ok and isinstance(res.get("summary"), dict):
                s = res["summary"]
                compact_text = json.dumps(
                    {
                        "ok": True,
                        "window": res.get("window", "all"),
                        "summary": s,
                        "pricing": res.get("pricing"),
                        "ui_resource": DASHBOARD_URI,
                    },
                    indent=2,
                )
            else:
                compact_text = json.dumps(res, indent=2)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": compact_text}],
                    "structuredContent": res,
                    "isError": not ok,
                },
            }
        if method == "resources/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "resources": [
                        {
                            "uri": GUIDE_URI,
                            "name": "gpu_worker_guide",
                            "title": f"{SERVER_TITLE} Guide",
                            "description": "Operational guide, rigor gears, and state-machine verification rules.",
                            "mimeType": "text/markdown",
                        },
                        {
                            "uri": DASHBOARD_URI,
                            "name": "gpu_worker_dashboard",
                            "title": "GPU Fleet Usage & Cost-Savings Dashboard",
                            "description": "Interactive MCP App showing tokens offloaded, cost savings, host split, and recent local GPU runs.",
                            "mimeType": DASHBOARD_MIME,
                            "_meta": {"ui": {"prefersBorder": False}},
                        },
                    ]
                },
            }
        if method == "resources/read":
            uri = params.get("uri")
            if uri == GUIDE_URI:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"contents": [{"uri": GUIDE_URI, "mimeType": "text/markdown", "text": render_guide(self.mode, list(self.tools))}]},
                }
            if uri == DASHBOARD_URI:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "contents": [
                            {
                                "uri": DASHBOARD_URI,
                                "mimeType": DASHBOARD_MIME,
                                "text": load_dashboard_html(),
                                "_meta": {"ui": {"prefersBorder": False}},
                            }
                        ]
                    },
                }
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32002, "message": f"Resource not found: {uri}"}}
        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def _run_detached_job_cli(job_id: str) -> int:
    coord = GpuWorkerCoordinator()
    rec = coord.store.get_job(job_id)
    if rec is None:
        return 1
    coord.store.update_job(job_id, status="running", stage="starting")
    try:
        res = _execute_tool_sync(
            rec.tool_name,
            rec.arguments,
            coord,
            on_stage=lambda st: coord.store.update_job(job_id, status="running", stage=st),
        )
        final_status = "succeeded" if res.get("ok") else "failed"
        coord.store.update_job(
            job_id,
            status=final_status,
            stage="done",
            result=res,
            error=str(res.get("error") or ""),
        )
        return 0 if final_status == "succeeded" else 1
    except Exception as exc:  # noqa: BLE001
        coord.store.update_job(job_id, status="failed", stage="exception", error=str(exc))
        return 1


def main(argv: Sequence[str] | None = None) -> int:
    env_mode = os.environ.get("GPU_WORKER_MCP_MODE", "standard").strip() or "standard"
    ap = argparse.ArgumentParser(description=f"{SERVER_TITLE} MCP Server")
    ap.add_argument("--mode", default=env_mode if env_mode in MODE_TIERS else "standard", choices=sorted(MODE_TIERS))
    ap.add_argument("--http", action="store_true")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8798)
    ap.add_argument("--token-env", default="GPU_WORKER_MCP_TOKEN")
    ap.add_argument("--state-dir", default="", help="Persistent state directory for telemetry, pricing, and async jobs.")
    ap.add_argument("--run-job", default="", help="Internal detached async job runner.")
    args = ap.parse_args(argv)

    if args.run_job.strip():
        return _run_detached_job_cli(args.run_job.strip())

    state_store: StateStoreAdapter | None = None
    if args.state_dir.strip():
        resolved_state = Path(args.state_dir).expanduser().resolve()
        os.environ["GPU_WORKER_STATE_DIR"] = str(resolved_state)
        state_store = StateStoreAdapter(resolved_state)
        state_store.migrate_legacy_telemetry(PACK_ROOT / ".state")

    disp = PackMcpDispatcher(mode=args.mode, coordinator=GpuWorkerCoordinator(state_store=state_store))

    if not args.http:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
            msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
            sys.stdin = open(sys.stdin.fileno(), mode="r", encoding="utf-8", buffering=1, closefd=False)
            sys.stdout = open(sys.stdout.fileno(), mode="w", encoding="utf-8", newline="\n", buffering=1, closefd=False)
        for ln in sys.stdin:
            if ln.strip() and (resp := disp.handle(json.loads(ln))):
                sys.stdout.write(json.dumps(resp, separators=(",", ":")) + "\n")
                sys.stdout.flush()
        return 0

    tok = os.environ.get(args.token_env, "")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *a: Any) -> None:
            return

        def _auth(self) -> bool:
            if tok:
                hdr = (self.headers.get("Authorization") or "")[7:].strip()
                if not hdr or not hmac.compare_digest(hdr.encode(), tok.encode()):
                    self.send_response(401)
                    self.end_headers()
                    return False
            if (o := self.headers.get("Origin")) and (urlparse(o).hostname or "") not in ("127.0.0.1", "localhost"):
                self.send_response(403)
                self.end_headers()
                return False
            return True

        def do_GET(self) -> None:  # noqa: N802
            p = self.path.rstrip("/")
            if p == "/health":
                raw = json.dumps({"ok": True, "name": SERVER_NAME, "version": SERVER_VERSION, "mode": args.mode}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if p == "/api/mcp/info":
                raw = json.dumps(
                    {"ok": True, "mode": args.mode, "guide_resource": GUIDE_URI, "tools": list(disp.tools), "confirmation_ttl_seconds": 120}
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802
            if self.path.rstrip("/") != "/mcp" or not self._auth():
                return
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8"))
            resp = disp.handle(body)
            if resp is None:
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            raw = json.dumps(resp).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    try:
        srv.serve_forever()
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
