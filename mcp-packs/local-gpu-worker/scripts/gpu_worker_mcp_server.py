#!/usr/bin/env python3
"""5-Rule Self-Documenting MCP Server for `local-gpu-worker` (`gpu-worker://guide`, stdio + HTTP)."""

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
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from worker_coordinator import GpuWorkerCoordinator  # noqa: E402

PACK_ID = "gpu-worker"
SERVER_NAME = "gpu-worker-mcp"
SERVER_TITLE = "Local GPU Worker Fleet (spark-0452 vLLM + nimopc Ollama)"
SERVER_VERSION = "1.0.0"
PACK_SUMMARY = "Offloads multi-file recon, log triage, multimodal vision checks, deep reasoning, verified file drafting, and dual-GPU batch map-reduce at $0 token cost."
GUIDE_URI = "gpu-worker://guide"

HANDSHAKE_INSTRUCTIONS = (
    "Local GPU Worker Fleet: offloads file/log recon, vision QA, reasoning, verified drafting, and batch tasks to spark-0452 & nimopc. "
    "Read resource gpu-worker://guide (or call get_gpu_worker_guide) first."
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


def render_guide(mode: str, tool_names: Sequence[str], ttl: int = 120) -> str:
    return (
        f"# {SERVER_TITLE} — Operational Guide (`{SERVER_NAME}`)\n\n"
        f"## Scope\n{PACK_SUMMARY}\n\n"
        f"## Active Mode: `{mode}`\nEnabled tools ({len(tool_names)}): {', '.join(tool_names)}.\n\n"
        "## Core Frontier Token-Saving Rules\n"
        "1. **Pass Paths, Never Raw File Contents:** Pass file paths, directories, or globs to `worker_inspect_files`, "
        "`worker_inspect_visual`, `worker_reason`, `worker_draft_file`, and `worker_batch_map` so local Python reads heavy "
        "data outside Antigravity's context window.\n"
        "2. **Zero-Thrash Routing Default:** `spark-0452` holds one 262k FP8/NVFP4 model hot in VRAM (`:8099`), while `nimopc` "
        "runs on-demand Ollama ROCm (`:11434`, including `qwen4:latest` reasoning+vision and `qwen3-coder:latest`). "
        "Automatic routing never swaps `spark-0452` weights unless explicitly requested.\n"
        "3. **Verified Drafting (`worker_draft_file`):** Pass a clear spec + `reference_paths` + optional `verify_cmd` "
        "(e.g. `python -m py_compile {target}`) so local GPUs write boilerplate/tests and repair syntax errors locally.\n"
        f"4. **Full Mode Hot-Swap Confirmation:** `worker_swap_spark_model` (`full` mode) requires a 2-step `confirmation_token` (valid `{ttl}`s).\n"
    )


def build_pack_tools(mode: str, confirms: ConfirmationStore, coordinator: GpuWorkerCoordinator) -> list[ToolDef]:
    tools: list[ToolDef] = []

    def _active_names() -> list[str]:
        return [t.name for t in tools if t.tier in MODE_TIERS[mode]]

    tools.extend(
        [
            ToolDef(
                name="get_gpu_worker_guide",
                tier="read",
                description="Return the `gpu-worker://guide` operational runbook, active mode permissions, and Pass-by-Path token-saving rules.",
                input_schema={"type": "object", "properties": {}, "additionalProperties": False},
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda _a: {"ok": True, "mode": mode, "guide": render_guide(mode, _active_names())},
            ),
            ToolDef(
                name="worker_fleet_status",
                tier="read",
                description="Probe live health, active VRAM models, and dynamic capabilities (vision, thinking, coder, context) across spark-0452 (:8099) and nimopc (:11434).",
                input_schema={
                    "type": "object",
                    "properties": {
                        "refresh": {"type": "boolean", "description": "Bypass 45s cache and probe nodes live (default true)."}
                    },
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: coordinator.fleet_status(refresh=bool(a.get("refresh", True))),
            ),
            ToolDef(
                name="worker_inspect_files",
                tier="read",
                description="Pass-by-Path multi-file recon, codebase Q&A, and large build/test log triage. Reads local files/globs outside frontier context and returns a cited brief or validated JSON.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "paths": {"type": "array", "items": {"type": "string"}, "description": "Local file paths, folders, or globs to inspect."},
                        "question": {"type": "string", "description": "Specific question or extraction goal."},
                        "output_format": {"type": "string", "enum": ["brief", "json"], "description": "Return <=35-line cited brief (default) or validated JSON."},
                        "required_json_keys": {"type": "array", "items": {"type": "string"}, "description": "Top-level keys enforced when output_format='json'."},
                        "profile": {"type": "string", "enum": ["auto", "fast", "long_context", "reasoning", "code"]},
                        "thinking": {"type": "string", "enum": ["auto", "off", "on"], "description": "Default 'off' for fast extraction; set 'on' for complex multi-file tracing."},
                        "prefer_node": {"type": "string", "enum": ["auto", "spark", "nimopc"]},
                        "max_lines_per_file": {"type": "integer", "description": "Max lines read per file (default 450)."},
                        "log_mode": {"type": "boolean", "description": "Extract error windows + log tail for multi-thousand-line logs."},
                    },
                    "required": ["paths", "question"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: coordinator.inspect_files(
                    paths=list(a.get("paths") or []),
                    question=str(a.get("question") or ""),
                    output_format=str(a.get("output_format") or "brief"),
                    required_json_keys=list(a.get("required_json_keys") or []),
                    profile=str(a.get("profile") or "auto"),
                    thinking=str(a.get("thinking") or "off"),
                    prefer_node=str(a.get("prefer_node") or "auto"),
                    max_lines_per_file=int(a.get("max_lines_per_file") or 450),
                    log_mode=bool(a.get("log_mode", False)),
                ),
            ),
            ToolDef(
                name="worker_inspect_visual",
                tier="read",
                description="Pass-by-Path multimodal vision inspection using local Qwen4 / Gemma4 vision models. Reads 1..4 local PNG/JPG/WEBP screenshots or 3D renders without spending frontier image tokens.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "image_paths": {"type": "array", "items": {"type": "string"}, "description": "1..4 local image file paths."},
                        "prompt": {"type": "string", "description": "What to verify or extract from the image(s)."},
                        "output_format": {"type": "string", "enum": ["brief", "json"]},
                        "required_json_keys": {"type": "array", "items": {"type": "string"}},
                        "prefer_node": {"type": "string", "enum": ["auto", "spark", "nimopc"]},
                        "allow_swap": {"type": "boolean", "description": "Allow swapping spark-0452 VRAM if needed (default false; uses nimopc Qwen4/Gemma4 first)."},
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
                description="Delegate deep second-opinion critique, root-cause hypothesis generation, algorithm design, or test-matrix enumeration to local thinking models (Qwen4 / Nemotron / DeepSeek-R1).",
                input_schema={
                    "type": "object",
                    "properties": {
                        "problem": {"type": "string", "description": "Problem statement, design proposal, or bug symptoms."},
                        "context_paths": {"type": "array", "items": {"type": "string"}, "description": "Optional local files read directly from disk as context."},
                        "mode": {"type": "string", "enum": ["critique", "root_cause", "algorithm", "test_matrix"]},
                        "prefer_node": {"type": "string", "enum": ["auto", "spark", "nimopc"]},
                        "explicit_model": {"type": "string", "description": "Optional exact model ID."},
                        "allow_swap": {"type": "boolean", "description": "Allow vLLM VRAM swap on spark-0452 (default false)."},
                    },
                    "required": ["problem"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: coordinator.reason(
                    problem=str(a.get("problem") or ""),
                    context_paths=list(a.get("context_paths") or []),
                    mode=str(a.get("mode") or "critique"),
                    prefer_node=str(a.get("prefer_node") or "auto"),
                    explicit_model=str(a.get("explicit_model") or ""),
                    allow_swap=bool(a.get("allow_swap", False)),
                ),
            ),
            ToolDef(
                name="worker_batch_map",
                tier="read",
                description="Dual-GPU parallel map-reduce across BOTH spark-0452 and nimopc simultaneously. Audits or extracts structured findings across up to 50 files in parallel.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "paths": {"type": "array", "items": {"type": "string"}, "description": "Files, folders, or globs to process in parallel."},
                        "task_prompt": {"type": "string", "description": "Per-file check or extraction instruction."},
                        "concurrency": {"type": "integer", "description": "Parallel workers across GPU fleet (1..4, default 3)."},
                        "output_format": {"type": "string", "enum": ["brief", "json"]},
                        "max_lines_per_file": {"type": "integer"},
                    },
                    "required": ["paths", "task_prompt"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: coordinator.batch_map(
                    paths=list(a.get("paths") or []),
                    task_prompt=str(a.get("task_prompt") or ""),
                    concurrency=int(a.get("concurrency") or 3),
                    output_format=str(a.get("output_format") or "brief"),
                    max_lines_per_file=int(a.get("max_lines_per_file") or 350),
                ),
            ),
            ToolDef(
                name="worker_draft_file",
                tier="standard",
                description="Spec-to-file code, test, DataTable, or Blender script generator (`standard` & `full` modes). Reads `reference_paths` locally, drafts file (staging `.draft` if overwrite=false), runs optional `verify_cmd` with up to 2 self-repairs, and returns a compact diff.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "target_path": {"type": "string", "description": "Destination file path."},
                        "spec": {"type": "string", "description": "Exact contract, signatures, and constraints for the file."},
                        "reference_paths": {"type": "array", "items": {"type": "string"}, "description": "Existing local files to align types/imports with."},
                        "overwrite": {"type": "boolean", "description": "Overwrite existing target_path in place (default false -> writes <target>.draft if target exists)."},
                        "verify_cmd": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Optional local verification command argv (use '{target}' placeholder for written file path).",
                        },
                        "verify_cwd": {"type": "string", "description": "Optional working directory for verify_cmd."},
                        "max_repairs": {"type": "integer", "description": "Bounded self-repair attempts if verify_cmd fails (0..3, default 2)."},
                        "prefer_node": {"type": "string", "enum": ["auto", "spark", "nimopc"]},
                    },
                    "required": ["target_path", "spec"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
                fn=lambda a: coordinator.draft_file(
                    target_path=str(a.get("target_path") or ""),
                    spec=str(a.get("spec") or ""),
                    reference_paths=list(a.get("reference_paths") or []),
                    overwrite=bool(a.get("overwrite", False)),
                    verify_cmd=a.get("verify_cmd"),
                    verify_cwd=str(a.get("verify_cwd") or ""),
                    max_repairs=int(a.get("max_repairs", 2)),
                    prefer_node=str(a.get("prefer_node") or "auto"),
                ),
            ),
            ToolDef(
                name="worker_swap_spark_model",
                tier="destructive",
                description="Evict the currently loaded 80GB model on spark-0452 (:8099) and hot-swap a different catalog model (`full` mode only). Call without `confirmation_token` first, obtain human approval, then re-call with `confirmation_token`.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "model_id": {"type": "string", "description": "Target model ID from spark-0452 catalog (e.g. 'qwen4-35b-a3b', 'nemotron-3.5-lightning')."},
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
                            "summary": f"Hot-swap spark-0452 (:8099) VRAM weights to `{a.get('model_id')}` (~45-90s reload).",
                            "confirmation_token": confirms.issue("swap_spark_model", a),
                            "expires_in_seconds": 120,
                        }
                        if not str(a.get("confirmation_token") or "").strip()
                        else (
                            {"ok": False, "error": err, "violations": [err]}
                            if (err := confirms.consume(str(a.get("confirmation_token") or ""), "swap_spark_model", a))
                            else coordinator.swap_spark_model(str(a.get("model_id") or "").strip())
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
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "tools": [
                        {
                            "name": t.name,
                            "description": t.description,
                            "inputSchema": t.input_schema,
                            "annotations": t.annotations,
                        }
                        for t in self.tools.values()
                    ]
                },
            }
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
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(res, indent=2)}],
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
                            "description": "Operational guide and Pass-by-Path token-saving rules.",
                            "mimeType": "text/markdown",
                        }
                    ]
                },
            }
        if method == "resources/read":
            if params.get("uri") != GUIDE_URI:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32002, "message": f"Resource not found: {params.get('uri')}"}}
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"contents": [{"uri": GUIDE_URI, "mimeType": "text/markdown", "text": render_guide(self.mode, list(self.tools))}]},
            }
        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main(argv: Sequence[str] | None = None) -> int:
    env_mode = os.environ.get("GPU_WORKER_MCP_MODE", "standard").strip() or "standard"
    ap = argparse.ArgumentParser(description=f"{SERVER_TITLE} MCP Server")
    ap.add_argument("--mode", default=env_mode if env_mode in MODE_TIERS else "standard", choices=sorted(MODE_TIERS))
    ap.add_argument("--http", action="store_true")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8798)
    ap.add_argument("--token-env", default="GPU_WORKER_MCP_TOKEN")
    args = ap.parse_args(argv)

    disp = PackMcpDispatcher(mode=args.mode)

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
