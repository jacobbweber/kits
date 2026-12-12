#!/usr/bin/env python3
"""Deterministic State-Machine Workflow Engine (`worker_workflows.py`) with Verifier, Probe & Cross-Host Judge."""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable

from worker_adapters import WorkspaceIoAdapter
from worker_models import (
    FileSlice,
    FleetSnapshot,
    InferenceRequest,
    InferenceResult,
    JudgeOutcome,
    RouteDecision,
    TransitionBudget,
    VerificationReport,
    WorkflowTrace,
)
from worker_policy import (
    clamp_for_frontier_context,
    clean_model_text,
    extract_judge_evidence_windows,
    parse_and_validate_json,
    select_cross_family_judge_route,
    verify_structured_output,
)

MODE_SCHEMA_INSTRUCTIONS: dict[str, str] = {
    "ooda": (
        "Return ONLY a single valid JSON object matching this exact OODA schema:\n"
        "{\n"
        '  "observe_facts": [{"claim": "string", "file": "filename", "line": 1, "quote": "verbatim code line (>=8 non-space chars)"}],\n'
        '  "invalidated_assumptions": ["assumption checked and why it is false or risky"],\n'
        '  "hypotheses": [{"id": "H1", "root_cause_or_lever": "string", "confidence": "high|medium|low", "falsifiable_test": "string"}],\n'
        '  "recommended_act_mode": "probe|surface|document|propose_and_gate|execute",\n'
        '  "next_concrete_action": "single highest-leverage next step"\n'
        "}"
    ),
    "critique": (
        "Return ONLY a single valid JSON object matching this exact adversarial critique schema:\n"
        "{\n"
        '  "checked_dimensions": ["correctness", "boundaries", "concurrency_and_state", "security_and_blast_radius"],\n'
        '  "findings": [\n'
        '    {"severity": "tiger|warning|nit", "file": "filename", "line": 1, "quote": "verbatim code line", '
        '"trigger": "exact input/state trigger", "failure": "observable failure", "minimal_fix": "string"}\n'
        "  ],\n"
        '  "clean_summary": "populate when findings is []"\n'
        "}\n"
        "CRITICAL: Do NOT report speculative TODO comments or code that is already properly guarded/locked! "
        "Only report defects where `trigger` genuinely causes `failure` in the executable statements."
    ),
    "diff_review": (
        "Audit ONLY bugs, regressions, security flaws, or broken edge cases introduced in the unified git diff. "
        "Cite exact `+L<num>` post-change line numbers and verbatim code (without the `+L<num>:` prefix). "
        "Return ONLY a valid JSON object:\n"
        "{\n"
        '  "checked_dimensions": ["correctness", "boundaries", "concurrency_and_state", "security_and_blast_radius"],\n'
        '  "findings": [\n'
        '    {"severity": "tiger|warning|nit", "file": "path", "line": 1, "quote": "verbatim code line", '
        '"trigger": "exact trigger", "failure": "observable regression", "minimal_fix": "string"}\n'
        "  ],\n"
        '  "clean_summary": "populate if diff introduces zero defects"\n'
        "}"
    ),
    "root_cause": (
        "Return ONLY a single valid JSON object:\n"
        "{\n"
        '  "ranked_causes": [{"cause": "string", "probability": "high|medium|low", "falsifiable_check": "string", '
        '"file": "filename", "line": 1, "quote": "verbatim code/log line"}],\n'
        '  "recommended_check": "fastest check to run first"\n'
        "}"
    ),
    "algorithm": (
        "Return ONLY a single valid JSON object:\n"
        "{\n"
        '  "invariants": ["invariant 1"],\n'
        '  "steps": ["step 1", "step 2"],\n'
        '  "complexity": "time and space bounds"\n'
        "}"
    ),
    "test_matrix": (
        "Return ONLY a single valid JSON object:\n"
        "{\n"
        '  "test_cases": [{"name": "test_...", "layer": "unit|integration|edge", '
        '"input_scenario": "string", "expected_outcome": "string"}]\n'
        "}"
    ),
    "inspect_files": (
        "Return ONLY a single valid JSON object answering the question with verbatim line citations:\n"
        "{\n"
        '  "summary": "concise direct answer",\n'
        '  "citations": [{"claim": "specific fact", "file": "filename", "line": 1, "quote": "verbatim line from file"}]\n'
        "}"
    ),
}


def format_slices_corpus(slices: list[FileSlice]) -> tuple[str, int]:
    if not slices:
        return "", 0
    blocks: list[str] = []
    total_chars = 0
    for sl in slices:
        hdr = f"=== FILE: {sl.path} (mode={sl.mode}, lines={sl.start_line}..{sl.end_line} of {sl.total_lines}) ==="
        blk = f"{hdr}\n{sl.content}"
        blocks.append(blk)
        total_chars += len(blk)
    return "\n\n".join(blocks), max(256, total_chars // 4)


class NodeSemaphorePool:
    """Enforces per-node hardware concurrency caps configured for `vllm` and `ollama`."""

    def __init__(self, limits: dict[str, int] | None = None) -> None:
        self._lock = threading.Lock()
        eff = {"vllm": 2, "ollama": 1}
        if limits:
            for k, v in limits.items():
                eff[k] = max(1, int(v))
        self._sems: dict[str, threading.Semaphore] = {
            k: threading.Semaphore(v) for k, v in eff.items()
        }

    def acquire_for(self, node_id: str) -> threading.Semaphore:
        with self._lock:
            if node_id not in self._sems:
                self._sems[node_id] = threading.Semaphore(1)
            return self._sems[node_id]


class StateMachineRunner:
    """Executes `OBSERVE -> ORIENT_JSON -> CODE_VERIFIER -> [EXPAND_PROBE] -> CROSS_HOST_JUDGE` deterministically."""

    def __init__(
        self,
        dispatch_fn: Callable[[RouteDecision, InferenceRequest], InferenceResult],
        io_adapter: WorkspaceIoAdapter,
        ollama_anchor_model: str = "",
    ) -> None:
        self._dispatch = dispatch_fn
        self._io = io_adapter
        self._ollama_anchor_model = ollama_anchor_model.strip()

    def _run_judge_stage(
        self,
        *,
        judge_route: RouteDecision,
        problem: str,
        mode: str,
        worker_data: dict[str, Any],
        slices: list[FileSlice],
        report: VerificationReport,
    ) -> tuple[JudgeOutcome, int, int]:
        windows = extract_judge_evidence_windows(slices, report.citations, radius=12)
        sys_prompt = (
            "You are an independent adversarial code & logic Judge. You receive a Worker's structured JSON claims "
            "AND the REAL surrounding source-code windows from disk.\n"
            "Rules:\n"
            "1. First trace the code facts in `analysis` (1-2 concise sentences): if the Worker's bug/hypothesis genuinely "
            "happens in the executable statements, set `verdict` to `PASS`. Only set `verdict` to `REJECT` if the Worker "
            "misread the code or flagged a comment/TODO where the executable code is already safe/locked.\n"
            "2. Output ONLY valid JSON with keys in this exact order (reasoning BEFORE verdict):\n"
            '{"analysis": "1-2 sentence code trace", "false_positive_indices": [], '
            '"critique": "empty if PASS, else concrete flaw", "verdict": "PASS" or "REJECT"}'
        )
        user_prompt = (
            f"TASK MODE: {mode}\nORIGINAL GOAL:\n{problem.strip()}\n\n"
            f"WORKER CLAIMS (JSON):\n{json.dumps(worker_data, indent=2)}\n\n"
            f"GROUND-TRUTH CODE WINDOWS:\n{windows}"
        )
        res = self._dispatch(
            judge_route,
            InferenceRequest(
                system_prompt=sys_prompt,
                user_prompt=user_prompt,
                max_tokens=1200,
                temperature=0.0,
                enable_thinking=False,
                context_window_hint=32768,
                timeout_seconds=90,
            ),
        )
        if not res.ok:
            return (
                JudgeOutcome(
                    status="JUDGE_UNAVAILABLE",
                    judge_model=f"{judge_route.node_id}/{judge_route.model_id}",
                    critique=f"Judge HTTP error: {res.error}",
                    elapsed_ms=res.elapsed_ms,
                ),
                res.prompt_tokens,
                res.completion_tokens,
            )

        valid, parsed, err = parse_and_validate_json(res.content, ["verdict"])
        if not valid or not isinstance(parsed, dict):
            return (
                JudgeOutcome(
                    status="JUDGE_UNAVAILABLE",
                    judge_model=f"{judge_route.node_id}/{judge_route.model_id}",
                    critique=f"Judge returned unparseable verdict ({err})",
                    elapsed_ms=res.elapsed_ms,
                ),
                res.prompt_tokens,
                res.completion_tokens,
            )

        verdict_raw = str(parsed.get("verdict") or "").strip().upper()
        fp_raw = parsed.get("false_positive_indices") or []
        fps = tuple(int(x) for x in fp_raw if isinstance(x, int) or (isinstance(x, str) and x.isdigit()))
        critique = str(parsed.get("critique") or "").strip()

        if verdict_raw not in ("PASS", "REJECT"):
            return (
                JudgeOutcome(
                    status="JUDGE_UNAVAILABLE",
                    judge_model=f"{judge_route.node_id}/{judge_route.model_id}",
                    critique=f"Unknown judge verdict '{verdict_raw}'",
                    elapsed_ms=res.elapsed_ms,
                ),
                res.prompt_tokens,
                res.completion_tokens,
            )

        return (
            JudgeOutcome(
                status=verdict_raw,
                judge_model=f"{res.node_id}/{res.model_id}",
                false_positive_indices=fps,
                critique=critique,
                elapsed_ms=res.elapsed_ms,
            ),
            res.prompt_tokens,
            res.completion_tokens,
        )

    def execute(
        self,
        *,
        snapshot: FleetSnapshot,
        worker_route: RouteDecision,
        mode: str,
        rigor: str,
        problem: str,
        initial_slices: list[FileSlice],
        output_format: str = "json",
        extra_required_keys: list[str] | None = None,
        on_stage: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        t0 = time.monotonic()
        states: list[str] = ["OBSERVE"]
        if on_stage:
            on_stage("OBSERVE")

        slices = list(initial_slices)
        corpus, source_toks = format_slices_corpus(slices)
        worker_label = f"{worker_route.node_id}/{worker_route.model_id}"
        extra_keys = list(extra_required_keys or [])

        # Fast single-pass gear when rigor == "fast" and freeform brief is requested
        if rigor == "fast" and output_format == "brief":
            states.append("FAST_SINGLE_PASS")
            if on_stage:
                on_stage("FAST_SINGLE_PASS")
            sys_p = (
                "You are a concise senior engineering worker. Answer in <= 35 lines with bullet points and exact "
                "`filename:L<line>` citations. Omit filler."
            )
            u_p = f"GOAL:\n{problem.strip()}" + (f"\n\nFILES ({len(slices)}):\n{corpus}" if corpus else "")
            res = self._dispatch(
                worker_route,
                InferenceRequest(
                    system_prompt=sys_p,
                    user_prompt=u_p,
                    max_tokens=2048 if worker_route.enable_thinking else 1600,
                    temperature=0.0,
                    enable_thinking=worker_route.enable_thinking,
                    context_window_hint=max(16384, source_toks + 3000),
                    timeout_seconds=120,
                ),
            )
            elapsed = int((time.monotonic() - t0) * 1000)
            if not res.ok:
                states.append("HONEST_PARTIAL")
                trace = WorkflowTrace(
                    terminal_status="HONEST_PARTIAL",
                    rigor=rigor,
                    states_visited=tuple(states),
                    worker_model=worker_label,
                    source_tokens_offloaded=source_toks,
                    local_prompt_tokens=res.prompt_tokens,
                    local_completion_tokens=res.completion_tokens,
                    elapsed_ms=elapsed,
                    failure_reason=res.error,
                )
                return {"ok": False, "error": res.error, "workflow_trace": trace.to_dict()}

            states.append("DONE")
            brief, clamped = clamp_for_frontier_context(clean_model_text(res.content), max_chars=5500)
            trace = WorkflowTrace(
                terminal_status="DONE",
                rigor=rigor,
                states_visited=tuple(states),
                worker_model=worker_label,
                source_tokens_offloaded=source_toks,
                local_prompt_tokens=res.prompt_tokens,
                local_completion_tokens=res.completion_tokens,
                elapsed_ms=elapsed,
            )
            return {
                "ok": True,
                "brief": brief,
                "clamped": clamped,
                "workflow_trace": trace.to_dict(),
            }

        # Deterministic State Machine (`rigor="verified" | "judged"` or `output_format="json"`)
        budget = TransitionBudget(
            orient_remaining=3 if rigor != "fast" else 2,
            probe_remaining=1 if rigor != "fast" else 0,
            judge_remaining=2 if rigor == "judged" else 0,
            transitions_remaining=10,
            deadline_monotonic=t0 + 300.0,
        )

        schema_instr = MODE_SCHEMA_INSTRUCTIONS.get(mode, MODE_SCHEMA_INSTRUCTIONS["inspect_files"])
        if extra_keys:
            schema_instr += f"\nAlso include these required top-level JSON keys: {extra_keys}."

        repair_notes = ""
        repairs_used = 0
        probes_used = 0
        consecutive_verify_fails = 0
        last_report: VerificationReport | None = None
        last_judge: JudgeOutcome | None = None
        judge_model_used = ""
        local_prompt_tokens = 0
        local_completion_tokens = 0
        judge_prompt_tokens = 0
        judge_completion_tokens = 0
        false_positives_caught = 0

        state = "ORIENT_JSON"
        terminal_status = "HONEST_PARTIAL"
        failure_reason = ""

        while state not in ("DONE", "VERIFIED_UNJUDGED", "HONEST_PARTIAL"):
            if state == "ORIENT_JSON":
                if not budget.spend_orient():
                    failure_reason = failure_reason or "Orient transition budget exhausted."
                    state = "HONEST_PARTIAL"
                    break
                states.append("ORIENT_JSON")
                if on_stage:
                    on_stage(f"ORIENT_JSON (repairs={repairs_used})")

                corpus, source_toks = format_slices_corpus(slices)
                # Use thinking on initial pass if route supports it; disable thinking on syntax/quote repair passes for speed!
                use_think = worker_route.enable_thinking and (repairs_used == 0) and (rigor != "fast")
                think_note = " Keep internal thinking focused and concise before outputting JSON." if use_think else ""
                sys_prompt = (
                    "You are a deterministic software analysis worker. Every code quote MUST be copied verbatim from "
                    f"the provided `L<num>:` lines (omit the `L<num>:` prefix itself).{think_note}\n\n{schema_instr}"
                )
                user_prompt = f"PROBLEM / GOAL:\n{problem.strip()}"
                if corpus:
                    user_prompt += f"\n\nLOCAL EVIDENCE SLICES ({len(slices)}):\n{corpus}"
                if repair_notes:
                    user_prompt += f"\n\nMANDATORY REPAIR CORRECTIONS:\n{repair_notes}"

                max_toks = 4096 if use_think else 2200
                res = self._dispatch(
                    worker_route,
                    InferenceRequest(
                        system_prompt=sys_prompt,
                        user_prompt=user_prompt,
                        max_tokens=max_toks,
                        temperature=0.0,
                        enable_thinking=use_think,
                        context_window_hint=max(16384, source_toks + max_toks + 1024),
                        timeout_seconds=180,
                    ),
                )
                local_prompt_tokens += res.prompt_tokens
                local_completion_tokens += res.completion_tokens
                if not res.ok:
                    failure_reason = f"Worker inference error: {res.error}"
                    state = "HONEST_PARTIAL"
                    break
                worker_label = f"{res.node_id}/{res.model_id}"
                raw_worker_output = res.content
                state = "CODE_VERIFIER"

            elif state == "CODE_VERIFIER":
                if not budget.spend_transition():
                    failure_reason = "Transition ceiling reached at CODE_VERIFIER."
                    state = "HONEST_PARTIAL"
                    break
                states.append("CODE_VERIFIER")
                if on_stage:
                    on_stage("CODE_VERIFIER")

                last_report = verify_structured_output(
                    raw_worker_output,
                    mode=mode,
                    slices=slices,
                    extra_required_keys=extra_keys,
                )
                if last_report.passed:
                    consecutive_verify_fails = 0
                    if rigor == "judged":
                        state = "CROSS_HOST_JUDGE"
                    else:
                        terminal_status = "DONE"
                        state = "DONE"
                else:
                    consecutive_verify_fails += 1
                    viol_bullet = "\n".join(f"- {v}" for v in last_report.violations[:8])
                    if (
                        consecutive_verify_fails >= 1
                        and last_report.failure_kind == "CITATION_UNGROUNDED"
                        and budget.probe_remaining > 0
                        and any(s.truncated for s in slices)
                    ):
                        state = "EXPAND_PROBE"
                    elif budget.orient_remaining > 0:
                        repairs_used += 1
                        repair_notes = (
                            "Your previous JSON failed deterministic verification:\n"
                            f"{viol_bullet}\n"
                            "Fix every violation above using ONLY exact verbatim lines from the slices."
                        )
                        state = "ORIENT_JSON"
                    else:
                        failure_reason = f"Verification failed after {repairs_used} repair(s): {viol_bullet}"
                        state = "HONEST_PARTIAL"

            elif state == "EXPAND_PROBE":
                if not budget.spend_probe():
                    state = "HONEST_PARTIAL"
                    break
                states.append("EXPAND_PROBE")
                if on_stage:
                    on_stage("EXPAND_PROBE")
                anchors = last_report.failed_anchors if last_report else ()
                slices, did_expand = self._io.expand_slices_for_probe(slices, anchors, radius=110)
                probes_used += 1
                repairs_used += 1
                viol_bullet = "\n".join(f"- {v}" for v in (last_report.violations[:8] if last_report else ()))
                repair_notes = (
                    f"Context slices were expanded (`expanded={did_expand}`) to expose additional lines. "
                    f"Fix previous verification errors:\n{viol_bullet}"
                )
                state = "ORIENT_JSON"

            elif state == "CROSS_HOST_JUDGE":
                judge_route = select_cross_family_judge_route(
                    snapshot,
                    worker_route,
                    estimated_tokens=min(source_toks + 2500, 32000),
                    ollama_anchor_model=self._ollama_anchor_model,
                )
                if judge_route is None or not budget.spend_judge():
                    terminal_status = "VERIFIED_UNJUDGED"
                    state = "VERIFIED_UNJUDGED"
                    break

                states.append("CROSS_HOST_JUDGE")
                if on_stage:
                    on_stage(f"CROSS_HOST_JUDGE ({judge_route.node_id}/{judge_route.model_id})")

                assert last_report is not None and isinstance(last_report.parsed_data, dict)
                last_judge, j_in, j_out = self._run_judge_stage(
                    judge_route=judge_route,
                    problem=problem,
                    mode=mode,
                    worker_data=last_report.parsed_data,
                    slices=slices,
                    report=last_report,
                )
                judge_prompt_tokens += j_in
                judge_completion_tokens += j_out
                judge_model_used = last_judge.judge_model

                if last_judge.status == "JUDGE_UNAVAILABLE":
                    terminal_status = "VERIFIED_UNJUDGED"
                    state = "VERIFIED_UNJUDGED"
                elif last_judge.status == "PASS":
                    # If Judge identified specific false-positive findings while passing overall, prune them cleanly
                    if last_judge.false_positive_indices:
                        false_positives_caught += len(last_judge.false_positive_indices)
                    if last_judge.false_positive_indices and isinstance(last_report.parsed_data.get("findings"), list):
                        drop = set(last_judge.false_positive_indices)
                        kept = [f for idx, f in enumerate(last_report.parsed_data["findings"]) if idx not in drop]
                        last_report.parsed_data["findings"] = kept
                        if not kept and not last_report.parsed_data.get("clean_summary"):
                            last_report.parsed_data["clean_summary"] = "All candidate findings filtered as non-defects by Cross-Host Judge."
                    terminal_status = "DONE"
                    state = "DONE"
                else:  # REJECT
                    false_positives_caught += max(1, len(last_judge.false_positive_indices))
                    if budget.orient_remaining > 0:
                        repairs_used += 1
                        fp_note = (
                            f" False-positive finding indices to remove or prove: {list(last_judge.false_positive_indices)}."
                            if last_judge.false_positive_indices
                            else ""
                        )
                        repair_notes = (
                            f"Cross-Host Judge ({last_judge.judge_model}) REJECTED your analysis:\n"
                            f"- Critique: {last_judge.critique}{fp_note}\n"
                            "Re-evaluate carefully against the exact code lines and emit corrected JSON."
                        )
                        state = "ORIENT_JSON"
                    else:
                        failure_reason = f"Cross-Host Judge rejected analysis: {last_judge.critique}"
                        state = "HONEST_PARTIAL"

        states.append(state)
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        cits_ok = sum(1 for c in (last_report.citations if last_report else ()) if c.status == "VERIFIED")
        cits_tot = len(last_report.citations) if last_report else 0
        j_verdict = last_judge.status if last_judge else ("SKIPPED" if rigor != "judged" else "UNAVAILABLE")

        trace = WorkflowTrace(
            terminal_status=terminal_status if state in ("DONE", "VERIFIED_UNJUDGED") else "HONEST_PARTIAL",
            rigor=rigor,
            states_visited=tuple(states),
            worker_model=worker_label,
            judge_model=judge_model_used,
            repairs_used=repairs_used,
            probes_used=probes_used,
            citations_verified=cits_ok,
            citations_total=cits_tot,
            judge_verdict=j_verdict,
            source_tokens_offloaded=source_toks,
            local_prompt_tokens=local_prompt_tokens,
            local_completion_tokens=local_completion_tokens,
            judge_prompt_tokens=judge_prompt_tokens,
            judge_completion_tokens=judge_completion_tokens,
            false_positives_caught=false_positives_caught,
            elapsed_ms=elapsed_ms,
            failure_reason=failure_reason,
        )

        is_ok = trace.terminal_status in ("DONE", "VERIFIED_UNJUDGED")
        payload_data = last_report.parsed_data if last_report else None
        out: dict[str, Any] = {
            "ok": is_ok,
            "mode": mode,
            "data": payload_data,
            "workflow_trace": trace.to_dict(),
        }
        if last_report and not last_report.passed:
            out["verification_report"] = last_report.to_dict()
        if last_judge is not None:
            out["judge_report"] = last_judge.to_dict()
        if not is_ok:
            out["error"] = failure_reason or "Workflow finished in HONEST_PARTIAL state."
        elif output_format == "brief" and isinstance(payload_data, dict):
            out["brief"] = _render_structured_as_brief(mode, payload_data)
        return out


def _render_structured_as_brief(mode: str, data: dict[str, Any]) -> str:
    """Render verified structured JSON into a clean scannable Markdown summary when `output_format='brief'`."""
    lines: list[str] = []
    if mode == "inspect_files":
        lines.append(str(data.get("summary") or "").strip())
        for c in (data.get("citations") or [])[:12]:
            if isinstance(c, dict):
                lines.append(f"- `{c.get('file')}:L{c.get('line')}` — {c.get('claim')} (`{str(c.get('quote') or '')[:80]}`)")
    elif mode in ("critique", "diff_review"):
        findings = data.get("findings") or []
        if not findings:
            lines.append(f"Clean check ({', '.join(data.get('checked_dimensions') or [])}): {data.get('clean_summary', 'No defects found.')}")
        for f in findings[:12]:
            if isinstance(f, dict):
                lines.append(
                    f"- **[{str(f.get('severity', 'issue')).upper()}] `{f.get('file')}:L{f.get('line')}`** — "
                    f"Trigger: {f.get('trigger')} -> Failure: {f.get('failure')} | Fix: {f.get('minimal_fix', '')}"
                )
    elif mode == "ooda":
        lines.append(f"**Recommended Act Mode:** `{data.get('recommended_act_mode')}` — {data.get('next_concrete_action')}")
        for h in (data.get("hypotheses") or [])[:5]:
            if isinstance(h, dict):
                lines.append(f"- **{h.get('id', 'H')} ({h.get('confidence')}):** {h.get('root_cause_or_lever')} (Test: {h.get('falsifiable_test')})")
    else:
        lines.append(json.dumps(data, indent=2))
    clamped, _ = clamp_for_frontier_context("\n".join(lines), max_chars=5000)
    return clamped
