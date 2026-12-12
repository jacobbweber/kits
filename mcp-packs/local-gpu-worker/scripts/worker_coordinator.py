#!/usr/bin/env python3
"""Coordinator layer for `local-gpu-worker` v2.0: orchestrates StateMachineRunner, Diff Review, Drafting, Batch & Async Jobs."""

from __future__ import annotations

import concurrent.futures
import shlex
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

from worker_adapters import (
    OllamaAdapter,
    StateStoreAdapter,
    VllmAdapter,
    WorkspaceIoAdapter,
    load_fleet_config,
    probe_fleet,
)
from worker_models import (
    FleetConfig,
    FleetSnapshot,
    InferenceRequest,
    InferenceResult,
    RouteDecision,
)
from worker_policy import (
    aggregate_telemetry_dashboard,
    clamp_for_frontier_context,
    clean_model_text,
    extract_code_payload,
    parse_and_validate_json,
    parse_git_diff_to_slices,
    select_cross_family_judge_route,
    select_dual_pool_routes,
    select_route,
    validate_verify_command,
)
from worker_workflows import NodeSemaphorePool, StateMachineRunner, format_slices_corpus


class GpuWorkerCoordinator:
    """v2.0 Coordinator connecting StateMachineRunner, Verifier, Cross-Host Judge, Async Jobs & Telemetry."""

    def __init__(
        self,
        vllm: VllmAdapter | None = None,
        ollama: OllamaAdapter | None = None,
        io_adapter: WorkspaceIoAdapter | None = None,
        state_store: StateStoreAdapter | None = None,
        snapshot_ttl_sec: float = 45.0,
        fleet_config: FleetConfig | None = None,
    ) -> None:
        self.io = io_adapter or WorkspaceIoAdapter()
        self.store = state_store or StateStoreAdapter()
        self.fleet_config = fleet_config or load_fleet_config(self.store.root)
        self.vllm = vllm if vllm is not None else VllmAdapter(
            self.fleet_config.vllm.urls,
            display_label=self.fleet_config.vllm.label,
            concurrency_limit=self.fleet_config.vllm.concurrency,
            enabled=self.fleet_config.vllm.enabled,
        )
        self.ollama = ollama if ollama is not None else OllamaAdapter(
            self.fleet_config.ollama.urls,
            display_label=self.fleet_config.ollama.label,
            concurrency_limit=self.fleet_config.ollama.concurrency,
            enabled=self.fleet_config.ollama.enabled,
        )
        self.snapshot_ttl_sec = snapshot_ttl_sec
        self.semaphores = NodeSemaphorePool(
            {"vllm": self.vllm.concurrency_limit, "ollama": self.ollama.concurrency_limit}
        )
        self._lock = threading.Lock()
        self._cached_snapshot: FleetSnapshot | None = None
        self._cached_at: float = 0.0
        self.runner = StateMachineRunner(
            dispatch_fn=self._dispatch_with_semaphore,
            io_adapter=self.io,
            ollama_anchor_model=self.fleet_config.ollama.anchor_model,
        )

    def get_snapshot(self, refresh: bool = False) -> FleetSnapshot:
        now = time.monotonic()
        with self._lock:
            if not refresh and self._cached_snapshot is not None and (now - self._cached_at) < self.snapshot_ttl_sec:
                return self._cached_snapshot
        snap = probe_fleet(self.vllm, self.ollama)
        with self._lock:
            self._cached_snapshot = snap
            self._cached_at = time.monotonic()
        return snap

    def _call_single_node(self, route: RouteDecision, req: InferenceRequest) -> InferenceResult:
        sem = self.semaphores.acquire_for(route.node_id)
        with sem:
            adapter = self.vllm if route.node_id == "vllm" else self.ollama
            return adapter.complete(route.base_url, route.model_id, req)

    def _dispatch_with_semaphore(self, route: RouteDecision, req: InferenceRequest) -> InferenceResult:
        res = self._call_single_node(route, req)
        if not res.ok and route.fallback_route is not None:
            fb = route.fallback_route
            fb_req = InferenceRequest(
                system_prompt=req.system_prompt,
                user_prompt=req.user_prompt,
                image_b64_list=req.image_b64_list,
                max_tokens=req.max_tokens,
                temperature=req.temperature,
                enable_thinking=fb.enable_thinking,
                context_window_hint=req.context_window_hint,
                timeout_seconds=req.timeout_seconds,
                keep_alive=req.keep_alive,
            )
            res = self._call_single_node(fb, fb_req)
        return res

    def _record_trace(self, tool_name: str, result: dict[str, Any]) -> dict[str, Any]:
        tr = result.get("workflow_trace") or {}
        worker_model = str(tr.get("worker_model") or result.get("model_used") or "")
        judge_model = str(tr.get("judge_model") or "")
        w_host = str(tr.get("worker_host") or result.get("worker_host") or worker_model.split("/")[0] if "/" in worker_model else "")
        j_host = str(judge_model.split("/")[0] if "/" in judge_model else "")
        self.store.log_telemetry(
            {
                "tool": tool_name,
                "ok": bool(result.get("ok")),
                "rigor": tr.get("rigor", ""),
                "terminal_status": tr.get("terminal_status", "DONE" if result.get("ok") else "ERROR"),
                "worker_model": worker_model,
                "worker_host": w_host,
                "judge_model": judge_model,
                "judge_host": j_host,
                "judge_verdict": tr.get("judge_verdict", ""),
                "tokens_offloaded": int(tr.get("source_tokens_offloaded") or result.get("estimated_source_tokens_offloaded") or 0),
                "local_prompt_tokens": int(tr.get("local_prompt_tokens") or result.get("local_prompt_tokens") or 0),
                "local_completion_tokens": int(tr.get("local_completion_tokens") or result.get("local_completion_tokens") or 0),
                "judge_prompt_tokens": int(tr.get("judge_prompt_tokens") or 0),
                "judge_completion_tokens": int(tr.get("judge_completion_tokens") or 0),
                "false_positives_caught": int(tr.get("false_positives_caught") or 0),
                "images_inspected": int(tr.get("images_inspected") or result.get("images_inspected") or 0),
                "repairs_used": int(tr.get("repairs_used") or result.get("repairs_used") or 0),
                "probes_used": int(tr.get("probes_used") or 0),
                "citations_verified": int(tr.get("citations_verified") or 0),
                "elapsed_ms": int(tr.get("elapsed_ms") or result.get("elapsed_ms") or 0),
            }
        )
        return result

    def fleet_status(self, refresh: bool = True) -> dict[str, Any]:
        snap = self.get_snapshot(refresh=refresh)
        out: dict[str, Any] = {
            "ok": True,
            "fleet": snap.to_dict(),
            "fleet_config_path": self.fleet_config.config_path,
            "configured": self.fleet_config.configured,
        }
        if len(snap.healthy_nodes()) == 0:
            out["setup_required"] = True
            out["setup_hint"] = (
                "No local GPU endpoints responded. Run `python plugin/scripts/install_plugin.py --setup` "
                "or configure `<state_dir>/fleet.json` (see `fleet.example.json`) or set "
                "`GPU_WORKER_VLLM_URL` / `GPU_WORKER_OLLAMA_URL` to your Ollama and/or vLLM URL(s). "
                "Models are auto-discovered from `/api/tags` and `/v1/models`."
            )
        return out

    def job_status(self, job_id: str = "", limit: int = 15) -> dict[str, Any]:
        if job_id.strip():
            rec = self.store.get_job(job_id.strip())
            if rec is None:
                return {"ok": False, "error": f"Unknown job_id '{job_id}'.", "violations": ["unknown_job_id"]}
            return {"ok": True, "job": rec.to_dict()}
        return {"ok": True, "jobs": self.store.list_jobs(limit=limit)}

    def enqueue_async_job(self, server_script: Path, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        rec = self.store.create_job(tool_name, arguments)
        self.store.spawn_detached_worker(server_script, rec.job_id)
        return {
            "ok": True,
            "async_job": True,
            "status": "queued",
            "job_id": rec.job_id,
            "poll_with": {"tool": "worker_job_status", "arguments": {"job_id": rec.job_id}},
        }

    def inspect_files(
        self,
        *,
        paths: list[str],
        question: str,
        rigor: str = "fast",
        output_format: str = "brief",
        required_json_keys: list[str] | None = None,
        profile: str = "auto",
        thinking: str = "off",
        prefer_node: str = "auto",
        max_lines_per_file: int = 450,
        log_mode: bool = False,
        on_stage: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        if not paths:
            return {"ok": False, "error": "`paths` must contain at least one file, folder, or glob.", "violations": ["empty_paths"]}
        if not question.strip():
            return {"ok": False, "error": "`question` must be non-empty.", "violations": ["empty_question"]}
        if rigor not in ("fast", "verified", "judged"):
            return {"ok": False, "error": f"Invalid rigor '{rigor}'. Allowed: ['fast', 'verified', 'judged'].", "violations": ["invalid_rigor"]}

        resolved = self.io.resolve_paths(paths, max_files=40)
        if not resolved:
            return {"ok": False, "error": f"No readable text files matched paths: {paths}", "violations": ["no_matching_files"]}

        slices = [self.io.read_file_slice(p, max_lines=max_lines_per_file, log_mode=log_mode) for p in resolved]
        _, est_tokens = format_slices_corpus(slices)

        snap = self.get_snapshot()
        try:
            route = select_route(
                snap,
                profile=profile,
                thinking=thinking,
                estimated_tokens=est_tokens + 1500,
                prefer_node=prefer_node,
                allow_swap=False,
                ollama_anchor_model=self.fleet_config.ollama.anchor_model,
            )
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "violations": [str(exc)]}

        out = self.runner.execute(
            snapshot=snap,
            worker_route=route,
            mode="inspect_files",
            rigor=rigor,
            problem=question,
            initial_slices=slices,
            output_format=output_format,
            extra_required_keys=required_json_keys or [],
            on_stage=on_stage,
        )
        out["files_read"] = len(slices)
        out["estimated_source_tokens_offloaded"] = est_tokens
        out["model_used"] = out.get("workflow_trace", {}).get("worker_model", "")
        return self._record_trace("worker_inspect_files", out)

    def reason(
        self,
        *,
        problem: str,
        context_paths: list[str] | None = None,
        mode: str = "critique",
        rigor: str = "judged",
        output_format: str = "json",
        prefer_node: str = "auto",
        explicit_model: str = "",
        allow_swap: bool = False,
        on_stage: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        allowed_modes = ("ooda", "critique", "root_cause", "algorithm", "test_matrix")
        if mode not in allowed_modes:
            return {"ok": False, "error": f"Invalid mode '{mode}'. Allowed: {list(allowed_modes)}.", "violations": ["invalid_mode"]}
        if rigor not in ("fast", "verified", "judged"):
            return {"ok": False, "error": f"Invalid rigor '{rigor}'. Allowed: ['fast', 'verified', 'judged'].", "violations": ["invalid_rigor"]}
        if not problem.strip():
            return {"ok": False, "error": "`problem` must be non-empty.", "violations": ["empty_problem"]}

        slices = []
        if context_paths:
            resolved = self.io.resolve_paths(context_paths, max_files=25)
            slices = [self.io.read_file_slice(p, max_lines=400) for p in resolved]
        _, est_tokens = format_slices_corpus(slices)
        est_tokens += max(500, len(problem) // 4)

        snap = self.get_snapshot()
        try:
            route = select_route(
                snap,
                profile="reasoning",
                thinking="on" if rigor != "fast" else "off",
                estimated_tokens=est_tokens + 4096,
                prefer_node=prefer_node,
                explicit_model=explicit_model,
                allow_swap=allow_swap,
                ollama_anchor_model=self.fleet_config.ollama.anchor_model,
            )
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "violations": [str(exc)]}

        out = self.runner.execute(
            snapshot=snap,
            worker_route=route,
            mode=mode,
            rigor=rigor,
            problem=problem,
            initial_slices=slices,
            output_format=output_format,
            on_stage=on_stage,
        )
        out["context_files_read"] = len(slices)
        out["model_used"] = out.get("workflow_trace", {}).get("worker_model", "")
        if "brief" in out and "answer" not in out:
            out["answer"] = out["brief"]
        return self._record_trace("worker_reason", out)

    def review_diff(
        self,
        *,
        repo_path: str = ".",
        base_ref: str = "HEAD",
        staged_only: bool = False,
        paths: list[str] | None = None,
        focus: str = "",
        rigor: str = "judged",
        raw_diff_override: str = "",
        prefer_node: str = "auto",
        on_stage: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        if rigor not in ("fast", "verified", "judged"):
            return {"ok": False, "error": f"Invalid rigor '{rigor}'. Allowed: ['fast', 'verified', 'judged'].", "violations": ["invalid_rigor"]}

        if raw_diff_override.strip():
            raw_diff = raw_diff_override
        else:
            ok_git, raw_diff = self.io.capture_git_diff(
                repo_path,
                base_ref=base_ref,
                staged_only=staged_only,
                paths=paths,
            )
            if not ok_git:
                return {"ok": False, "error": raw_diff, "violations": ["git_diff_failed"]}

        if not raw_diff.strip():
            return {
                "ok": True,
                "changed_files": 0,
                "data": {"checked_dimensions": ["empty_diff"], "findings": [], "clean_summary": "Working tree diff is empty."},
                "workflow_trace": {"terminal_status": "DONE", "rigor": rigor, "states_visited": ["OBSERVE", "DONE"]},
            }

        slices = parse_git_diff_to_slices(raw_diff, max_files=25)
        if not slices:
            return {
                "ok": True,
                "changed_files": 0,
                "data": {"checked_dimensions": ["binary_or_deleted_only"], "findings": [], "clean_summary": "No added/modified text hunks in diff."},
                "workflow_trace": {"terminal_status": "DONE", "rigor": rigor, "states_visited": ["OBSERVE", "DONE"]},
            }

        _, est_tokens = format_slices_corpus(slices)
        snap = self.get_snapshot()
        try:
            route = select_route(
                snap,
                profile="reasoning",
                thinking="on" if rigor != "fast" else "off",
                estimated_tokens=est_tokens + 4096,
                prefer_node=prefer_node,
                allow_swap=False,
                ollama_anchor_model=self.fleet_config.ollama.anchor_model,
            )
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "violations": [str(exc)]}

        goal = "Audit this git diff for real bugs, off-by-one errors, null/None hazards, concurrency flaws, or security regressions."
        if focus.strip():
            goal += f" Specific focus: {focus.strip()}"

        out = self.runner.execute(
            snapshot=snap,
            worker_route=route,
            mode="diff_review",
            rigor=rigor,
            problem=goal,
            initial_slices=slices,
            output_format="json",
            on_stage=on_stage,
        )
        out["changed_files"] = len(slices)
        out["model_used"] = out.get("workflow_trace", {}).get("worker_model", "")
        return self._record_trace("worker_review_diff", out)

    def inspect_visual(
        self,
        *,
        image_paths: list[str],
        prompt: str,
        output_format: str = "brief",
        required_json_keys: list[str] | None = None,
        prefer_node: str = "auto",
        allow_swap: bool = False,
    ) -> dict[str, Any]:
        if not image_paths:
            return {"ok": False, "error": "`image_paths` must contain 1..4 local image paths.", "violations": ["empty_image_paths"]}
        try:
            images = tuple(self.io.load_images_b64(image_paths, max_images=4))
        except FileNotFoundError as exc:
            return {"ok": False, "error": str(exc), "violations": ["missing_image_file"]}

        snap = self.get_snapshot()
        try:
            route = select_route(
                snap,
                profile="vision",
                require_vision=True,
                thinking="off",
                prefer_node=prefer_node,
                allow_swap=allow_swap,
                ollama_anchor_model=self.fleet_config.ollama.anchor_model,
            )
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "violations": [str(exc)]}

        req_keys = required_json_keys or []
        sys_prompt = (
            f"Return ONLY valid JSON analyzing the image(s). Required keys: {req_keys}"
            if output_format == "json"
            else "Inspect the image(s) carefully and report concrete visual facts, geometry/alignment, lighting, and UI readability in <= 25 lines."
        )
        res = self._dispatch_with_semaphore(
            route,
            InferenceRequest(
                system_prompt=sys_prompt,
                user_prompt=prompt.strip(),
                image_b64_list=images,
                max_tokens=1600,
                temperature=0.0,
                enable_thinking=False,
                timeout_seconds=240 if route.will_swap_weights else 120,
            ),
        )
        if not res.ok:
            return self._record_trace("worker_inspect_visual", {"ok": False, "error": res.error, "route": route.to_dict()})

        pricing = self.store.load_pricing_config()
        vis_tok_per_img = int(pricing.get("vision_tokens_per_image") or 1200)
        est_vis_tokens = len(images) * vis_tok_per_img + max(100, len(prompt) // 4)

        if output_format == "json":
            valid, parsed, err = parse_and_validate_json(res.content, req_keys)
            if not valid:
                return self._record_trace("worker_inspect_visual", {"ok": False, "error": err, "raw_preview": res.content[:800]})
            return self._record_trace(
                "worker_inspect_visual",
                {
                    "ok": True,
                    "images_inspected": len(images),
                    "model_used": f"{res.node_id}/{res.model_id}",
                    "estimated_source_tokens_offloaded": est_vis_tokens,
                    "local_prompt_tokens": res.prompt_tokens,
                    "local_completion_tokens": res.completion_tokens,
                    "elapsed_ms": res.elapsed_ms,
                    "data": parsed,
                },
            )

        clamped, _ = clamp_for_frontier_context(clean_model_text(res.content), max_chars=4500)
        return self._record_trace(
            "worker_inspect_visual",
            {
                "ok": True,
                "images_inspected": len(images),
                "model_used": f"{res.node_id}/{res.model_id}",
                "estimated_source_tokens_offloaded": est_vis_tokens,
                "local_prompt_tokens": res.prompt_tokens,
                "local_completion_tokens": res.completion_tokens,
                "elapsed_ms": res.elapsed_ms,
                "analysis": clamped,
            },
        )

    def draft_file(
        self,
        *,
        target_path: str,
        spec: str,
        reference_paths: list[str] | None = None,
        overwrite: bool = False,
        verify_cmd: list[str] | str | None = None,
        verify_cwd: str = "",
        max_repairs: int = 2,
        rigor: str = "verified",
        prefer_node: str = "auto",
        on_stage: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        t0 = time.monotonic()
        if not target_path.strip() or not spec.strip():
            return {"ok": False, "error": "Both `target_path` and `spec` are required.", "violations": ["missing_target_or_spec"]}

        parsed_cmd: list[str] = []
        if isinstance(verify_cmd, list):
            parsed_cmd = [str(x) for x in verify_cmd]
        elif isinstance(verify_cmd, str) and verify_cmd.strip():
            parsed_cmd = shlex.split(verify_cmd, posix=(sys.platform != "win32"))

        if parsed_cmd:
            allowed, policy_err = validate_verify_command(parsed_cmd)
            if not allowed:
                return {"ok": False, "error": policy_err, "violations": [policy_err]}

        dest = Path(target_path).expanduser().resolve()
        actual_dest = dest if (not dest.exists() or overwrite) else dest.with_name(dest.name + ".draft")
        staged_as_draft = actual_dest != dest

        ref_corpus = ""
        est_tokens = max(500, len(spec) // 4)
        if reference_paths:
            refs = self.io.resolve_paths(reference_paths, max_files=15)
            slices = [self.io.read_file_slice(p, max_lines=450) for p in refs]
            ref_corpus, ref_toks = format_slices_corpus(slices)
            est_tokens += ref_toks

        snap = self.get_snapshot()
        try:
            route = select_route(
                snap,
                profile="code",
                thinking="off",
                estimated_tokens=est_tokens + 4096,
                prefer_node=prefer_node,
                allow_swap=False,
                ollama_anchor_model=self.fleet_config.ollama.anchor_model,
            )
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "violations": [str(exc)]}

        sys_prompt = (
            "You are a senior software engineer drafting a complete, production-ready file. "
            "Output ONLY the exact file contents inside a single fenced code block with zero commentary."
        )
        base_prompt = f"TARGET FILE: {dest.name}\n\nSPECIFICATION:\n{spec.strip()}"
        if ref_corpus:
            base_prompt += f"\n\nREFERENCE FILES TO MATCH:\n{ref_corpus}"

        if on_stage:
            on_stage("DRAFT_INITIAL")
        res = self._dispatch_with_semaphore(
            route,
            InferenceRequest(
                system_prompt=sys_prompt,
                user_prompt=base_prompt,
                max_tokens=4096,
                temperature=0.0,
                enable_thinking=False,
                context_window_hint=max(32768, est_tokens + 5000),
                timeout_seconds=180,
            ),
        )
        if not res.ok:
            return self._record_trace("worker_draft_file", {"ok": False, "error": res.error, "route": route.to_dict()})

        loc_in_tokens = res.prompt_tokens
        loc_out_tokens = res.completion_tokens
        j_in_tokens = 0
        j_out_tokens = 0

        code_text = extract_code_payload(res.content)
        diff_preview, line_count = self.io.write_text_and_diff(actual_dest, code_text)

        verify_passed: bool | None = None
        verify_log = ""
        repairs_used = 0
        states = ["DRAFT_INITIAL"]

        if parsed_cmd:
            cmd_exec = [tok.replace("{target}", str(actual_dest)) for tok in parsed_cmd]
            cwd_path = Path(verify_cwd).expanduser().resolve() if verify_cwd.strip() else actual_dest.parent
            states.append("VERIFY_CMD")
            verify_passed, verify_log = self.io.run_verify_command(cmd_exec, cwd=cwd_path)

            while not verify_passed and repairs_used < max(0, min(max_repairs, 3)):
                repairs_used += 1
                states.append(f"SELF_REPAIR_{repairs_used}")
                if on_stage:
                    on_stage(f"SELF_REPAIR_{repairs_used}")
                fix_prompt = (
                    f"{base_prompt}\n\nPREVIOUS DRAFT:\n```\n{code_text}\n```\n\n"
                    f"VERIFICATION FAILED (`{' '.join(cmd_exec)}`):"
                    f"\n{verify_log}\n\nFix all errors and output ONLY the complete corrected file in one code block."
                )
                fix_res = self._dispatch_with_semaphore(
                    route,
                    InferenceRequest(
                        system_prompt=sys_prompt,
                        user_prompt=fix_prompt,
                        max_tokens=4096,
                        temperature=0.0,
                        enable_thinking=False,
                        context_window_hint=max(32768, est_tokens + 7000),
                        timeout_seconds=180,
                    ),
                )
                loc_in_tokens += fix_res.prompt_tokens
                loc_out_tokens += fix_res.completion_tokens
                if not fix_res.ok:
                    break
                code_text = extract_code_payload(fix_res.content)
                diff_preview, line_count = self.io.write_text_and_diff(actual_dest, code_text)
                states.append("VERIFY_CMD")
                verify_passed, verify_log = self.io.run_verify_command(cmd_exec, cwd=cwd_path)

        judge_model = ""
        judge_verdict = "SKIPPED"
        if rigor == "judged" and (verify_passed in (None, True)):
            j_route = select_cross_family_judge_route(
                snap,
                route,
                estimated_tokens=est_tokens + 3000,
                ollama_anchor_model=self.fleet_config.ollama.anchor_model,
            )
            if j_route is not None:
                states.append("CROSS_HOST_JUDGE")
                j_res = self._dispatch_with_semaphore(
                    j_route,
                    InferenceRequest(
                        system_prompt='Review the drafted file against SPECIFICATION. Output ONLY JSON with analysis first: {"analysis":"1-2 sentences","critique":"","verdict":"PASS"|"REJECT"}.',
                        user_prompt=f"{base_prompt}\n\nDRAFTED CODE:\n{code_text[:12000]}",
                        max_tokens=900,
                        temperature=0.0,
                        enable_thinking=False,
                        timeout_seconds=90,
                    ),
                )
                judge_model = f"{j_route.node_id}/{j_route.model_id}"
                j_in_tokens += j_res.prompt_tokens
                j_out_tokens += j_res.completion_tokens
                if j_res.ok:
                    ok_j, pj, _ = parse_and_validate_json(j_res.content, ["verdict"])
                    if ok_j and isinstance(pj, dict):
                        judge_verdict = str(pj.get("verdict") or "PASS").upper()

        elapsed_ms = int((time.monotonic() - t0) * 1000)
        overall_ok = (verify_passed in (None, True)) and (judge_verdict != "REJECT")
        states.append("DONE" if overall_ok else "HONEST_PARTIAL")
        return self._record_trace(
            "worker_draft_file",
            {
                "ok": overall_ok,
                "written_path": str(actual_dest),
                "staged_as_draft_to_protect_existing": staged_as_draft,
                "line_count": line_count,
                "model_used": f"{res.node_id}/{res.model_id}",
                "verify_passed": verify_passed,
                "repairs_used": repairs_used,
                "verify_output": verify_log[:1200] if verify_log else "",
                "diff_preview": diff_preview,
                "elapsed_ms": elapsed_ms,
                "workflow_trace": {
                    "terminal_status": "DONE" if overall_ok else "HONEST_PARTIAL",
                    "rigor": rigor,
                    "states_visited": states,
                    "worker_model": f"{res.node_id}/{res.model_id}",
                    "judge_model": judge_model,
                    "judge_verdict": judge_verdict,
                    "repairs_used": repairs_used,
                    "source_tokens_offloaded": est_tokens,
                    "local_prompt_tokens": loc_in_tokens,
                    "local_completion_tokens": loc_out_tokens,
                    "judge_prompt_tokens": j_in_tokens,
                    "judge_completion_tokens": j_out_tokens,
                    "false_positives_caught": 1 if judge_verdict == "REJECT" else 0,
                    "elapsed_ms": elapsed_ms,
                },
            },
        )

    def batch_map(
        self,
        *,
        paths: list[str],
        task_prompt: str,
        concurrency: int = 3,
        output_format: str = "brief",
        max_lines_per_file: int = 350,
    ) -> dict[str, Any]:
        t0 = time.monotonic()
        resolved = self.io.resolve_paths(paths, max_files=50)
        if not resolved:
            return {"ok": False, "error": f"No files matched paths: {paths}", "violations": ["no_matching_files"]}

        snap = self.get_snapshot()
        pool_routes = select_dual_pool_routes(snap, ollama_anchor_model=self.fleet_config.ollama.anchor_model)
        if not pool_routes:
            return {"ok": False, "error": "No ready GPU nodes available for batch_map.", "violations": ["no_healthy_nodes"]}

        # Build weighted slot ring matching each node's configured concurrency cap
        slot_ring: list[RouteDecision] = []
        for r in pool_routes:
            nd = snap.get_node(r.node_id)
            weight = max(1, nd.concurrency_limit) if nd is not None else (2 if r.node_id == "vllm" else 1)
            slot_ring.extend([r] * weight)

        bounded_workers = max(1, min(int(concurrency), len(slot_ring), 4))

        def _process_one(idx_and_path: tuple[int, Path]) -> tuple[dict[str, Any], int, int, int, str]:
            idx, file_path = idx_and_path
            route = slot_ring[idx % len(slot_ring)]
            sl = self.io.read_file_slice(file_path, max_lines=max_lines_per_file)
            sl_tokens = max(1, len(sl.content) // 4)
            sys_p = (
                "Return ONLY compact valid JSON for this file."
                if output_format == "json"
                else "Respond in <= 5 concise lines with exact L<num> line citations."
            )
            res = self._dispatch_with_semaphore(
                route,
                InferenceRequest(
                    system_prompt=sys_p,
                    user_prompt=f"TASK:\n{task_prompt.strip()}\n\nFILE: {sl.path}\n{sl.content}",
                    max_tokens=600,
                    temperature=0.0,
                    enable_thinking=False,
                    timeout_seconds=120,
                ),
            )
            if not res.ok:
                return (
                    {"path": str(file_path), "ok": False, "model": f"{route.node_id}/{route.model_id}", "error": res.error},
                    sl_tokens,
                    res.prompt_tokens,
                    res.completion_tokens,
                    route.node_id,
                )
            if output_format == "json":
                valid, parsed, err = parse_and_validate_json(res.content)
                return (
                    {
                        "path": str(file_path),
                        "ok": valid,
                        "model": f"{res.node_id}/{res.model_id}",
                        "result": parsed if valid else clean_model_text(res.content)[:400],
                        "validation_error": err,
                    },
                    sl_tokens,
                    res.prompt_tokens,
                    res.completion_tokens,
                    res.node_id,
                )
            return (
                {
                    "path": str(file_path),
                    "ok": True,
                    "model": f"{res.node_id}/{res.model_id}",
                    "summary": clean_model_text(res.content)[:500],
                },
                sl_tokens,
                res.prompt_tokens,
                res.completion_tokens,
                res.node_id,
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=bounded_workers) as pool:
            batch_rows = list(pool.map(_process_one, enumerate(resolved)))

        items = [r[0] for r in batch_rows]
        batch_offloaded = sum(r[1] for r in batch_rows)
        batch_loc_in = sum(r[2] for r in batch_rows)
        batch_loc_out = sum(r[3] for r in batch_rows)
        hosts_used = {r[4] for r in batch_rows if r[4]}
        worker_summary = "+".join(sorted(hosts_used)) if len(hosts_used) > 1 else (
            f"{pool_routes[0].node_id}/{pool_routes[0].model_id}" if pool_routes else ""
        )

        elapsed_ms = int((time.monotonic() - t0) * 1000)
        return self._record_trace(
            "worker_batch_map",
            {
                "ok": True,
                "files_processed": len(items),
                "nodes_utilized": [f"{r.node_id}/{r.model_id}" for r in pool_routes],
                "estimated_source_tokens_offloaded": batch_offloaded,
                "elapsed_ms": elapsed_ms,
                "workflow_trace": {
                    "terminal_status": "DONE",
                    "rigor": "fast",
                    "states_visited": ["OBSERVE", "BATCH_MAP", "DONE"],
                    "worker_model": worker_summary,
                    "worker_host": "multi" if len(hosts_used) > 1 else next(iter(hosts_used), ""),
                    "source_tokens_offloaded": batch_offloaded,
                    "local_prompt_tokens": batch_loc_in,
                    "local_completion_tokens": batch_loc_out,
                    "elapsed_ms": elapsed_ms,
                },
                "results": items,
            },
        )

    def swap_vllm_model(
        self,
        model_id: str,
        *,
        timeout_seconds: int = 900,
        on_stage: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        snap = self.get_snapshot(refresh=True)
        vllm_node = snap.get_node("vllm")
        if vllm_node is None or vllm_node.state == "offline":
            return {"ok": False, "error": "vLLM endpoint is offline or disabled.", "violations": ["vllm_unreachable"]}
        known = [m.model_id for m in vllm_node.models]
        if known and model_id not in known:
            return {
                "ok": False,
                "error": f"Unknown vLLM model '{model_id}'. Allowed: {known}",
                "violations": [f"Allowed models: {known}"],
            }
        res = self.vllm.swap_and_poll(
            vllm_node.base_url,
            model_id,
            timeout_seconds=max(360, min(int(timeout_seconds), 1200)),
            on_stage=on_stage,
        )
        self.get_snapshot(refresh=True)
        if not res.ok:
            return self._record_trace("worker_swap_vllm_model", {"ok": False, "error": res.error})
        return self._record_trace(
            "worker_swap_vllm_model",
            {
                "ok": True,
                "swapped_to": model_id,
                "elapsed_ms": res.elapsed_ms,
                "base_url": vllm_node.base_url,
            },
        )

    def dashboard_data(
        self,
        *,
        window: str = "all",
        include_fleet: bool = True,
        refresh_fleet: bool = False,
    ) -> dict[str, Any]:
        """Aggregate telemetry usage, cost-savings estimates, live fleet snapshot, and recent async jobs."""
        events = self.store.read_telemetry_events(limit=5000)
        pricing = self.store.load_pricing_config()
        agg = aggregate_telemetry_dashboard(events, pricing, window=window)
        payload: dict[str, Any] = {
            "ok": True,
            **agg,
            "state_dir": str(self.store.root),
            "host_labels": {
                "vllm": self.fleet_config.vllm.label,
                "ollama": self.fleet_config.ollama.label,
            },
            "configured": self.fleet_config.configured,
            "jobs": self.store.list_jobs(limit=10),
        }
        if include_fleet:
            snap = self.get_snapshot(refresh=refresh_fleet)
            payload["fleet"] = snap.to_dict()
            payload["setup_required"] = len(snap.healthy_nodes()) == 0
        return payload

    def update_pricing_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Persist reference frontier pricing rates and return the updated dashboard snapshot."""
        saved = self.store.save_pricing_config(payload)
        window = str(payload.get("window") or "all")
        data = self.dashboard_data(window=window, include_fleet=True, refresh_fleet=False)
        data["pricing"] = saved
        return data
