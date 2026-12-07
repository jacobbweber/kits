#!/usr/bin/env python3
"""Coordinator layer for `local-gpu-worker`: deterministic Pass-by-Path, Vision, Reasoning, Draft & Dual-GPU Batch recipes."""

from __future__ import annotations

import concurrent.futures
import json
import shlex
import sys
import threading
import time
from pathlib import Path
from typing import Any

from worker_adapters import (
    NimoOllamaAdapter,
    SparkVllmAdapter,
    WorkspaceIoAdapter,
    probe_fleet,
)
from worker_models import (
    FileSlice,
    FleetSnapshot,
    InferenceRequest,
    InferenceResult,
    RouteDecision,
)
from worker_policy import (
    clamp_for_frontier_context,
    clean_model_text,
    extract_code_payload,
    parse_and_validate_json,
    select_dual_pool_routes,
    select_route,
)


class GpuWorkerCoordinator:
    """Orchestrates `Data Model`, `Core / Policy`, and `Adapters` into bounded token-saving workflows."""

    def __init__(
        self,
        spark: SparkVllmAdapter | None = None,
        nimo: NimoOllamaAdapter | None = None,
        io_adapter: WorkspaceIoAdapter | None = None,
        snapshot_ttl_sec: float = 45.0,
    ) -> None:
        self.spark = spark or SparkVllmAdapter()
        self.nimo = nimo or NimoOllamaAdapter()
        self.io = io_adapter or WorkspaceIoAdapter()
        self.snapshot_ttl_sec = snapshot_ttl_sec
        self._lock = threading.Lock()
        self._cached_snapshot: FleetSnapshot | None = None
        self._cached_at: float = 0.0

    def get_snapshot(self, refresh: bool = False) -> FleetSnapshot:
        now = time.monotonic()
        with self._lock:
            if not refresh and self._cached_snapshot is not None and (now - self._cached_at) < self.snapshot_ttl_sec:
                return self._cached_snapshot
        snap = probe_fleet(self.spark, self.nimo)
        with self._lock:
            self._cached_snapshot = snap
            self._cached_at = time.monotonic()
        return snap

    def _dispatch(self, route: RouteDecision, req: InferenceRequest) -> InferenceResult:
        adapter = self.spark if route.node_id == "spark" else self.nimo
        res = adapter.complete(route.base_url, route.model_id, req)
        if not res.ok and route.fallback_route is not None:
            fb = route.fallback_route
            fb_adapter = self.spark if fb.node_id == "spark" else self.nimo
            fb_req = InferenceRequest(
                system_prompt=req.system_prompt,
                user_prompt=req.user_prompt,
                image_b64_list=req.image_b64_list,
                max_tokens=req.max_tokens,
                temperature=req.temperature,
                enable_thinking=fb.enable_thinking,
                context_window_hint=req.context_window_hint,
                timeout_seconds=req.timeout_seconds,
            )
            res = fb_adapter.complete(fb.base_url, fb.model_id, fb_req)
        return res

    @staticmethod
    def _format_slices_prompt(slices: list[FileSlice]) -> tuple[str, int]:
        blocks: list[str] = []
        total_chars = 0
        for sl in slices:
            hdr = f"=== FILE: {sl.path} (mode={sl.mode}, lines={sl.included_lines}/{sl.total_lines}) ==="
            block = f"{hdr}\n{sl.content}"
            blocks.append(block)
            total_chars += len(block)
        # Rough 4 chars/token heuristic
        return "\n\n".join(blocks), max(512, total_chars // 4)

    def fleet_status(self, refresh: bool = True) -> dict[str, Any]:
        snap = self.get_snapshot(refresh=refresh)
        return {"ok": True, "fleet": snap.to_dict()}

    def inspect_files(
        self,
        *,
        paths: list[str],
        question: str,
        output_format: str = "brief",
        required_json_keys: list[str] | None = None,
        profile: str = "auto",
        thinking: str = "off",
        prefer_node: str = "auto",
        max_lines_per_file: int = 450,
        log_mode: bool = False,
    ) -> dict[str, Any]:
        if not paths:
            return {"ok": False, "error": "`paths` must contain at least one file, folder, or glob.", "violations": ["empty_paths"]}
        if not question.strip():
            return {"ok": False, "error": "`question` must be non-empty.", "violations": ["empty_question"]}

        resolved = self.io.resolve_paths(paths, max_files=40)
        if not resolved:
            return {
                "ok": False,
                "error": f"No readable text files matched paths: {paths}",
                "violations": ["no_matching_files"],
            }

        slices = [
            self.io.read_file_slice(p, max_lines=max_lines_per_file, log_mode=log_mode)
            for p in resolved
        ]
        corpus, est_tokens = self._format_slices_prompt(slices)

        snap = self.get_snapshot()
        try:
            route = select_route(
                snap,
                profile=profile,
                thinking=thinking,
                estimated_tokens=est_tokens + 600,
                prefer_node=prefer_node,
                allow_swap=False,
            )
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "violations": [str(exc)]}

        req_keys = required_json_keys or []
        if output_format == "json":
            key_hint = f" Required top-level keys: {req_keys}." if req_keys else ""
            sys_prompt = (
                "You are a precise code and log analysis worker. Return ONLY valid JSON with exact file paths "
                f"and line numbers (`L<num>`) supporting every claim.{key_hint}"
            )
        else:
            sys_prompt = (
                "You are a concise senior engineering recon worker. Answer the question directly in <= 35 lines "
                "using bullet points and exact `path:L<line>` citations. Omit filler."
            )

        user_prompt = f"QUESTION / GOAL:\n{question.strip()}\n\nLOCAL FILES ({len(slices)}):\n{corpus}"
        max_toks = 4096 if route.enable_thinking else 1800
        res = self._dispatch(
            route,
            InferenceRequest(
                system_prompt=sys_prompt,
                user_prompt=user_prompt,
                max_tokens=max_toks,
                temperature=0.1,
                enable_thinking=route.enable_thinking,
                context_window_hint=max(16384, est_tokens + max_toks + 1024),
                timeout_seconds=150,
            ),
        )
        if not res.ok:
            return {"ok": False, "error": res.error, "route": route.to_dict()}

        if output_format == "json":
            valid, parsed, err = parse_and_validate_json(res.content, req_keys)
            if not valid:
                # 1 bounded local self-repair pass ($0 frontier tokens)
                repair_res = self._dispatch(
                    route,
                    InferenceRequest(
                        system_prompt="Fix the malformed JSON below and output ONLY valid JSON.",
                        user_prompt=f"Validation error: {err}\nRequired keys: {req_keys}\nRaw output:\n{res.content}",
                        max_tokens=1500,
                        temperature=0.0,
                        enable_thinking=False,
                        timeout_seconds=60,
                    ),
                )
                if repair_res.ok:
                    valid, parsed, err = parse_and_validate_json(repair_res.content, req_keys)
            if not valid:
                return {"ok": False, "error": err, "raw_preview": res.content[:800], "route": route.to_dict()}
            return {
                "ok": True,
                "files_read": len(slices),
                "estimated_source_tokens_offloaded": est_tokens,
                "model_used": f"{res.node_id}/{res.model_id}",
                "elapsed_ms": res.elapsed_ms,
                "data": parsed,
            }

        cleaned = clean_model_text(res.content)
        clamped, was_clamped = clamp_for_frontier_context(cleaned, max_chars=5500)
        return {
            "ok": True,
            "files_read": len(slices),
            "estimated_source_tokens_offloaded": est_tokens,
            "model_used": f"{res.node_id}/{res.model_id}",
            "elapsed_ms": res.elapsed_ms,
            "clamped": was_clamped,
            "brief": clamped,
        }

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
            )
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "violations": [str(exc)]}

        req_keys = required_json_keys or []
        sys_prompt = (
            "Return ONLY valid JSON analyzing the provided image(s)."
            if output_format == "json"
            else "Inspect the image(s) carefully and report concrete visual facts, defects, alignment, lighting, and UI/mesh readability in <= 25 lines."
        )
        res = self._dispatch(
            route,
            InferenceRequest(
                system_prompt=sys_prompt,
                user_prompt=prompt.strip(),
                image_b64_list=images,
                max_tokens=1600,
                temperature=0.1,
                enable_thinking=False,
                timeout_seconds=180 if route.will_swap_weights else 120,
            ),
        )
        if not res.ok:
            return {"ok": False, "error": res.error, "route": route.to_dict()}

        if output_format == "json":
            valid, parsed, err = parse_and_validate_json(res.content, req_keys)
            if not valid:
                return {"ok": False, "error": err, "raw_preview": res.content[:800], "route": route.to_dict()}
            return {
                "ok": True,
                "images_inspected": len(images),
                "model_used": f"{res.node_id}/{res.model_id}",
                "elapsed_ms": res.elapsed_ms,
                "data": parsed,
            }

        clamped, _ = clamp_for_frontier_context(clean_model_text(res.content), max_chars=4500)
        return {
            "ok": True,
            "images_inspected": len(images),
            "model_used": f"{res.node_id}/{res.model_id}",
            "elapsed_ms": res.elapsed_ms,
            "analysis": clamped,
        }

    def reason(
        self,
        *,
        problem: str,
        context_paths: list[str] | None = None,
        mode: str = "critique",
        prefer_node: str = "auto",
        explicit_model: str = "",
        allow_swap: bool = False,
    ) -> dict[str, Any]:
        if not problem.strip():
            return {"ok": False, "error": "`problem` must be non-empty.", "violations": ["empty_problem"]}

        corpus = ""
        est_tokens = max(500, len(problem) // 4)
        files_count = 0
        if context_paths:
            resolved = self.io.resolve_paths(context_paths, max_files=20)
            slices = [self.io.read_file_slice(p, max_lines=400) for p in resolved]
            files_count = len(slices)
            if slices:
                corpus, slice_toks = self._format_slices_prompt(slices)
                est_tokens += slice_toks

        snap = self.get_snapshot()
        try:
            route = select_route(
                snap,
                profile="reasoning",
                thinking="on",
                estimated_tokens=est_tokens + 4096,
                prefer_node=prefer_node,
                explicit_model=explicit_model,
                allow_swap=allow_swap,
            )
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "violations": [str(exc)]}

        mode_prompts = {
            "critique": "Find concrete failure modes, edge cases, race conditions, and boundary leaks. Be blunt and specific.",
            "root_cause": "Formulate ranked root-cause hypotheses with exact falsifiable checks for each.",
            "algorithm": "Derive the cleanest deterministic algorithm, invariants, and complexity bounds.",
            "test_matrix": "Design a minimal high-signal unit and integration test matrix covering happy paths, boundaries, and failures.",
        }
        directive = mode_prompts.get(mode, mode_prompts["critique"])
        user_prompt = f"MODE: {mode}\nPROBLEM:\n{problem.strip()}"
        if corpus:
            user_prompt += f"\n\nCONTEXT FILES ({files_count}):\n{corpus}"

        res = self._dispatch(
            route,
            InferenceRequest(
                system_prompt=f"{directive} Keep your final answer concise (<= 45 lines) and structured.",
                user_prompt=user_prompt,
                max_tokens=6144 if route.enable_thinking else 2048,
                temperature=0.2,
                enable_thinking=route.enable_thinking,
                context_window_hint=max(32768, est_tokens + 7000),
                timeout_seconds=240 if route.will_swap_weights else 180,
            ),
        )
        if not res.ok:
            return {"ok": False, "error": res.error, "route": route.to_dict()}

        answer, clamped = clamp_for_frontier_context(clean_model_text(res.content), max_chars=5500)
        return {
            "ok": True,
            "mode": mode,
            "context_files_read": files_count,
            "model_used": f"{res.node_id}/{res.model_id}",
            "thinking_enabled": route.enable_thinking,
            "elapsed_ms": res.elapsed_ms,
            "clamped": clamped,
            "answer": answer,
        }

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
        prefer_node: str = "auto",
    ) -> dict[str, Any]:
        if not target_path.strip() or not spec.strip():
            return {
                "ok": False,
                "error": "Both `target_path` and `spec` are required.",
                "violations": ["missing_target_or_spec"],
            }

        dest = Path(target_path).expanduser().resolve()
        actual_dest = dest
        staged_as_draft = False
        if dest.exists() and not overwrite:
            actual_dest = dest.with_name(dest.name + ".draft")
            staged_as_draft = True

        ref_corpus = ""
        est_tokens = max(500, len(spec) // 4)
        if reference_paths:
            refs = self.io.resolve_paths(reference_paths, max_files=15)
            slices = [self.io.read_file_slice(p, max_lines=450) for p in refs]
            if slices:
                ref_corpus, ref_toks = self._format_slices_prompt(slices)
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

        res = self._dispatch(
            route,
            InferenceRequest(
                system_prompt=sys_prompt,
                user_prompt=base_prompt,
                max_tokens=4096,
                temperature=0.1,
                enable_thinking=False,
                context_window_hint=max(32768, est_tokens + 5000),
                timeout_seconds=180,
            ),
        )
        if not res.ok:
            return {"ok": False, "error": res.error, "route": route.to_dict()}

        code_text = extract_code_payload(res.content)
        diff_preview, line_count = self.io.write_text_and_diff(actual_dest, code_text)

        parsed_cmd: list[str] = []
        if isinstance(verify_cmd, list):
            parsed_cmd = [str(x).replace("{target}", str(actual_dest)) for x in verify_cmd]
        elif isinstance(verify_cmd, str) and verify_cmd.strip():
            raw_cmd = verify_cmd.replace("{target}", str(actual_dest))
            parsed_cmd = shlex.split(raw_cmd, posix=(sys.platform != "win32"))

        verify_passed: bool | None = None
        verify_log = ""
        repairs_used = 0

        if parsed_cmd:
            cwd_path = Path(verify_cwd).expanduser().resolve() if verify_cwd.strip() else actual_dest.parent
            verify_passed, verify_log = self.io.run_verify_command(parsed_cmd, cwd=cwd_path)
            while not verify_passed and repairs_used < max(0, min(max_repairs, 3)):
                repairs_used += 1
                fix_prompt = (
                    f"{base_prompt}\n\nPREVIOUS DRAFT:\n```\n{code_text}\n```\n\n"
                    f"VERIFICATION FAILED (`{' '.join(parsed_cmd)}`):"
                    f"\n{verify_log}\n\nFix all errors and output ONLY the complete corrected file in one code block."
                )
                fix_res = self._dispatch(
                    route,
                    InferenceRequest(
                        system_prompt=sys_prompt,
                        user_prompt=fix_prompt,
                        max_tokens=4096,
                        temperature=0.1,
                        enable_thinking=False,
                        context_window_hint=max(32768, est_tokens + 7000),
                        timeout_seconds=180,
                    ),
                )
                if not fix_res.ok:
                    break
                code_text = extract_code_payload(fix_res.content)
                diff_preview, line_count = self.io.write_text_and_diff(actual_dest, code_text)
                verify_passed, verify_log = self.io.run_verify_command(parsed_cmd, cwd=cwd_path)

        return {
            "ok": True if verify_passed in (None, True) else False,
            "written_path": str(actual_dest),
            "staged_as_draft_to_protect_existing": staged_as_draft,
            "line_count": line_count,
            "model_used": f"{res.node_id}/{res.model_id}",
            "verify_passed": verify_passed,
            "repairs_used": repairs_used,
            "verify_output": verify_log[:1200] if verify_log else "",
            "diff_preview": diff_preview,
        }

    def batch_map(
        self,
        *,
        paths: list[str],
        task_prompt: str,
        concurrency: int = 3,
        output_format: str = "brief",
        max_lines_per_file: int = 350,
    ) -> dict[str, Any]:
        resolved = self.io.resolve_paths(paths, max_files=50)
        if not resolved:
            return {"ok": False, "error": f"No files matched paths: {paths}", "violations": ["no_matching_files"]}

        snap = self.get_snapshot()
        pool_routes = select_dual_pool_routes(snap, profile="fast")
        if not pool_routes:
            return {"ok": False, "error": "No healthy GPU nodes available for batch_map.", "violations": ["no_healthy_nodes"]}

        bounded_workers = max(1, min(int(concurrency), 4))

        def _process_one(idx_and_path: tuple[int, Path]) -> dict[str, Any]:
            idx, file_path = idx_and_path
            route = pool_routes[idx % len(pool_routes)]
            sl = self.io.read_file_slice(file_path, max_lines=max_lines_per_file)
            sys_p = (
                "Return ONLY compact valid JSON for this file."
                if output_format == "json"
                else "Respond in <= 5 concise lines with exact L<num> line citations."
            )
            res = self._dispatch(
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
                return {"path": str(file_path), "ok": False, "model": f"{route.node_id}/{route.model_id}", "error": res.error}
            if output_format == "json":
                valid, parsed, err = parse_and_validate_json(res.content)
                return {
                    "path": str(file_path),
                    "ok": valid,
                    "model": f"{res.node_id}/{res.model_id}",
                    "result": parsed if valid else clean_model_text(res.content)[:400],
                    "validation_error": err,
                }
            return {
                "path": str(file_path),
                "ok": True,
                "model": f"{res.node_id}/{res.model_id}",
                "summary": clean_model_text(res.content)[:500],
            }

        with concurrent.futures.ThreadPoolExecutor(max_workers=bounded_workers) as pool:
            items = list(pool.map(_process_one, enumerate(resolved)))

        return {
            "ok": True,
            "files_processed": len(items),
            "nodes_utilized": [f"{r.node_id}/{r.model_id}" for r in pool_routes],
            "results": items,
        }

    def swap_spark_model(self, model_id: str) -> dict[str, Any]:
        snap = self.get_snapshot(refresh=True)
        spark_node = snap.get_node("spark")
        if spark_node is None or not spark_node.healthy:
            return {"ok": False, "error": "spark-0452 vLLM gateway is not reachable.", "violations": ["spark_unreachable"]}
        known = [m.model_id for m in spark_node.models]
        if model_id not in known:
            return {
                "ok": False,
                "error": f"Unknown spark-0452 model '{model_id}'. Allowed: {known}",
                "violations": [f"Allowed models: {known}"],
            }
        res = self.spark.complete(
            spark_node.base_url,
            model_id,
            InferenceRequest(
                system_prompt="",
                user_prompt="Reply with READY.",
                max_tokens=16,
                temperature=0.0,
                enable_thinking=False,
                timeout_seconds=240,
            ),
        )
        self.get_snapshot(refresh=True)
        if not res.ok:
            return {"ok": False, "error": res.error}
        return {
            "ok": True,
            "swapped_to": model_id,
            "elapsed_ms": res.elapsed_ms,
            "base_url": spark_node.base_url,
        }
