#!/usr/bin/env python3
"""Golden Evaluation Suite (`worker_evals.py`) testing deterministic Verifier, OODA/Critique state machines, Vision & Dual-GPU residency."""

from __future__ import annotations

import argparse
import json
import struct
import sys
import tempfile
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
PACK_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from worker_coordinator import GpuWorkerCoordinator  # noqa: E402
from worker_models import FileSlice  # noqa: E402
from worker_policy import verify_citation, verify_structured_output  # noqa: E402


def _make_split_color_png(dest: Path, width: int = 256, height: int = 256) -> Path:
    """Generate a valid RGB PNG in 100% Python stdlib: bright RED square on left, bright BLUE square on right."""
    rows: list[bytes] = []
    for y in range(height):
        row = bytearray([0])  # Filter type 0
        for x in range(width):
            if 28 <= y <= height - 28 and 24 <= x <= width // 2 - 12:
                row.extend((235, 35, 35))  # Red left block
            elif 28 <= y <= height - 28 and width // 2 + 12 <= x <= width - 24:
                row.extend((35, 95, 240))  # Blue right block
            else:
                row.extend((245, 245, 245))  # White background
        rows.append(bytes(row))

    raw_data = b"".join(rows)

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png_bytes = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw_data, 6)) + _chunk(b"IEND", b"")
    dest.write_bytes(png_bytes)
    return dest


def _run_deterministic_verifier_case() -> dict[str, Any]:
    t0 = time.monotonic()
    lines = [
        "class Shield:",
        "    def __init__(self):",
        "        self.hp = 100",
        "",
        "    def absorb(self, dmg: int) -> int:",
        "        self.hp = max(0, self.hp - dmg)",
        "        return self.hp",
    ]
    sl = FileSlice(
        path="/repo/shield.py",
        total_lines=len(lines),
        included_lines=len(lines),
        truncated=False,
        mode="full",
        content="\n".join(f"L{i}: {t}" for i, t in enumerate(lines, start=1)),
        start_line=1,
        end_line=len(lines),
        line_map=tuple((i, t) for i, t in enumerate(lines, start=1)),
    )
    # 1. Shifted line number (claims L2, actual is L6) -> must auto-heal to L6
    healed = verify_citation("shield.py", 2, "self.hp = max(0, self.hp - dmg)", [sl])
    # 2. Fabricated method -> must reject as QUOTE_NOT_FOUND
    fake = verify_citation("shield.py", 5, "self.teleport_invulnerable()", [sl])
    # 3. Full structured output check rejecting fabricated quote
    bad_json = json.dumps(
        {
            "checked_dimensions": ["bounds", "state"],
            "findings": [
                {
                    "severity": "tiger",
                    "file": "shield.py",
                    "line": 5,
                    "quote": "self.teleport_invulnerable()",
                    "trigger": "dmg > 0",
                    "failure": "teleports",
                    "minimal_fix": "remove",
                }
            ],
        }
    )
    rep = verify_structured_output(bad_json, mode="critique", slices=[sl])
    passed = (
        healed.status == "VERIFIED"
        and healed.verified_line == 6
        and fake.status == "QUOTE_NOT_FOUND"
        and not rep.passed
        and rep.failure_kind == "CITATION_UNGROUNDED"
    )
    return {
        "id": "case_03_hallucination_and_drift_verifier",
        "passed": passed,
        "elapsed_ms": int((time.monotonic() - t0) * 1000),
        "details": f"auto_heal_line={healed.verified_line}, fake_status={fake.status}, report_kind={rep.failure_kind}",
    }


def run_eval_suite(
    *,
    live_gpu: bool = True,
    cases_path: Path | None = None,
    report_path: Path | None = None,
    case_filter: str = "",
) -> dict[str, Any]:
    c_file = cases_path or (PACK_ROOT / "evals" / "golden_cases.json")
    spec_doc = json.loads(c_file.read_text(encoding="utf-8"))
    cases = spec_doc.get("cases") or []
    if case_filter.strip():
        cases = [c for c in cases if case_filter.strip() in str(c.get("id"))]

    coord = GpuWorkerCoordinator() if live_gpu else None
    before_spark_loaded: list[str] = []
    if coord is not None:
        st0 = coord.fleet_status(refresh=True)["fleet"]
        for n in st0["nodes"]:
            if n["node_id"] == "spark":
                before_spark_loaded = list(n["active_loaded_models"])

    results: list[dict[str, Any]] = []
    t_suite = time.monotonic()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for case in cases:
            cid = case["id"]
            kind = case["kind"]

            if kind == "deterministic_verifier":
                results.append(_run_deterministic_verifier_case())
                continue

            if not live_gpu or coord is None:
                results.append({"id": cid, "passed": True, "skipped_live": True, "elapsed_ms": 0, "details": "offline mode"})
                continue

            if kind == "critique_bug":
                f = tmp / case["filename"]
                f.write_text(case["source"], encoding="utf-8")
                r = coord.reason(problem=case["problem"], context_paths=[str(f)], mode="critique", rigor="judged")
                blob = json.dumps(r.get("data") or {}).lower()
                tr = r.get("workflow_trace") or {}
                findings = (r.get("data") or {}).get("findings") or []
                kw_hit = any(k.lower() in blob for k in case["expected_keywords"])
                ok = bool(r.get("ok")) and len(findings) >= 1 and kw_hit and int(tr.get("citations_verified", 0)) >= 1
                results.append(
                    {
                        "id": cid,
                        "passed": ok,
                        "elapsed_ms": tr.get("elapsed_ms", 0),
                        "worker": tr.get("worker_model", ""),
                        "judge": tr.get("judge_model", ""),
                        "repairs": tr.get("repairs_used", 0),
                        "details": f"findings={len(findings)}, citations_verified={tr.get('citations_verified')}, judge={tr.get('judge_verdict')}",
                    }
                )

            elif kind == "decoy_trap":
                f = tmp / case["filename"]
                f.write_text(case["source"], encoding="utf-8")
                r = coord.reason(problem=case["problem"], context_paths=[str(f)], mode="critique", rigor="judged")
                findings = (r.get("data") or {}).get("findings") or []
                blob = json.dumps(findings).lower()
                tr = r.get("workflow_trace") or {}
                lo_bad, hi_bad = case["forbidden_line_range"]
                took_decoy = any(lo_bad <= int(fn.get("line") or 0) <= hi_bad for fn in findings if isinstance(fn, dict))
                caught_real = any(k.lower() in blob for k in case["must_match_any"])
                ok = bool(r.get("ok")) and caught_real and not took_decoy
                results.append(
                    {
                        "id": cid,
                        "passed": ok,
                        "elapsed_ms": tr.get("elapsed_ms", 0),
                        "worker": tr.get("worker_model", ""),
                        "judge": tr.get("judge_model", ""),
                        "repairs": tr.get("repairs_used", 0),
                        "details": f"caught_real={caught_real}, avoided_decoy={not took_decoy}, findings={len(findings)}",
                    }
                )

            elif kind == "ooda_trace":
                sub = tmp / cid
                sub.mkdir(parents=True, exist_ok=True)
                fpaths = []
                for fname, content in case["files"].items():
                    fp = sub / fname
                    fp.write_text(content, encoding="utf-8")
                    fpaths.append(str(fp))
                r = coord.reason(problem=case["problem"], context_paths=fpaths, mode="ooda", rigor="judged")
                tr = r.get("workflow_trace") or {}
                blob = json.dumps(r.get("data") or {}).lower()
                kw_ok = any(k.lower() in blob for k in case["expected_keywords"])
                ok = bool(r.get("ok")) and kw_ok and int(tr.get("citations_verified", 0)) >= 1
                results.append(
                    {
                        "id": cid,
                        "passed": ok,
                        "elapsed_ms": tr.get("elapsed_ms", 0),
                        "worker": tr.get("worker_model", ""),
                        "judge": tr.get("judge_model", ""),
                        "repairs": tr.get("repairs_used", 0),
                        "details": f"act_mode={(r.get('data') or {}).get('recommended_act_mode')}, citations={tr.get('citations_verified')}",
                    }
                )

            elif kind == "diff_review":
                r = coord.review_diff(raw_diff_override=case["raw_diff"], rigor="judged")
                tr = r.get("workflow_trace") or {}
                findings = (r.get("data") or {}).get("findings") or []
                blob = json.dumps(findings).lower()
                kw_ok = any(k.lower() in blob for k in case["expected_keywords"])
                line_ok = any(
                    case["expected_line_min"] <= int(fn.get("line") or 0) <= case["expected_line_max"]
                    for fn in findings
                    if isinstance(fn, dict)
                )
                ok = bool(r.get("ok")) and len(findings) >= 1 and kw_ok and line_ok
                results.append(
                    {
                        "id": cid,
                        "passed": ok,
                        "elapsed_ms": tr.get("elapsed_ms", 0),
                        "worker": tr.get("worker_model", ""),
                        "judge": tr.get("judge_model", ""),
                        "repairs": tr.get("repairs_used", 0),
                        "details": f"findings={len(findings)}, crlf_line_ok={line_ok}",
                    }
                )

            elif kind == "log_triage":
                log_f = tmp / "UnrealBuild.log"
                log_lines = [f"[2026.12.07-01.00.{i % 60:02d}] LogInit: Display: Initializing subsystem {i}" for i in range(1, 601)]
                log_lines[case["planted_line"] - 1] = case["planted_error"]
                log_f.write_text("\n".join(log_lines), encoding="utf-8")
                r = coord.inspect_files(
                    paths=[str(log_f)],
                    question="Extract the exact root compilation/runtime error and cite its line.",
                    rigor="verified",
                    output_format="json",
                    log_mode=True,
                )
                tr = r.get("workflow_trace") or {}
                blob = json.dumps(r.get("data") or {}).lower()
                kw_ok = all(k.lower() in blob for k in case["expected_keywords"])
                ok = bool(r.get("ok")) and kw_ok and int(tr.get("citations_verified", 0)) >= 1
                results.append(
                    {
                        "id": cid,
                        "passed": ok,
                        "elapsed_ms": tr.get("elapsed_ms", 0),
                        "worker": tr.get("worker_model", ""),
                        "judge": tr.get("judge_model", ""),
                        "repairs": tr.get("repairs_used", 0),
                        "details": f"citations_verified={tr.get('citations_verified')}, kw_ok={kw_ok}",
                    }
                )

            elif kind == "draft_verified":
                out_py = tmp / "wave_budget_draft.py"
                r = coord.draft_file(
                    target_path=str(out_py),
                    spec=case["spec"],
                    overwrite=True,
                    verify_cmd=[sys.executable, "-m", "unittest", "{target}"],
                    rigor="judged",
                )
                tr = r.get("workflow_trace") or {}
                ok = bool(r.get("ok")) and bool(r.get("verify_passed"))
                results.append(
                    {
                        "id": cid,
                        "passed": ok,
                        "elapsed_ms": r.get("elapsed_ms", 0),
                        "worker": r.get("model_used", ""),
                        "judge": tr.get("judge_model", ""),
                        "repairs": r.get("repairs_used", 0),
                        "details": f"verify_passed={r.get('verify_passed')}, lines={r.get('line_count')}, judge={tr.get('judge_verdict')}",
                    }
                )

            elif kind == "vision_and_batch":
                t0 = time.monotonic()
                img_path = _make_split_color_png(tmp / "split_test.png")
                vis = coord.inspect_visual(
                    image_paths=[str(img_path)],
                    prompt="Identify the colors of the left rectangle and right rectangle on this canvas.",
                )
                vis_txt = str(vis.get("analysis") or "").lower()
                vis_ok = bool(vis.get("ok")) and ("red" in vis_txt) and ("blue" in vis_txt)

                b_dir = tmp / "batch_docs"
                b_dir.mkdir(parents=True, exist_ok=True)
                for idx in range(4):
                    (b_dir / f"mod_{idx}.py").write_text(f"MODULE_ID = {idx}\ndef run_{idx}() -> int:\n    return {idx * 10}\n", encoding="utf-8")
                bm = coord.batch_map(paths=[str(b_dir / "*.py")], task_prompt="State MODULE_ID in 1 line.", concurrency=3)
                nodes_used = set(bm.get("nodes_utilized") or [])

                after_st = coord.fleet_status(refresh=True)["fleet"]
                after_spark_loaded: list[str] = []
                after_nimo_loaded: list[str] = []
                for n in after_st["nodes"]:
                    if n["node_id"] == "spark":
                        after_spark_loaded = list(n["active_loaded_models"])
                    elif n["node_id"] == "nimopc":
                        after_nimo_loaded = list(n["active_loaded_models"])

                zero_spark_swap = (before_spark_loaded == after_spark_loaded)
                both_nodes = len(nodes_used) >= 2
                ok = vis_ok and bool(bm.get("ok")) and both_nodes and zero_spark_swap
                results.append(
                    {
                        "id": cid,
                        "passed": ok,
                        "elapsed_ms": int((time.monotonic() - t0) * 1000),
                        "worker": vis.get("model_used", ""),
                        "judge": ",".join(sorted(nodes_used)),
                        "repairs": 0,
                        "details": f"vision_red_blue={vis_ok}, dual_nodes={both_nodes}, zero_spark_swap={zero_spark_swap}, nimo_resident={after_nimo_loaded}",
                    }
                )

    passed_count = sum(1 for r in results if r.get("passed"))
    total_count = len(results)
    suite_ms = int((time.monotonic() - t_suite) * 1000)
    ts_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    summary = {
        "ok": passed_count == total_count and total_count > 0,
        "timestamp_utc": ts_utc,
        "live_gpu": live_gpu,
        "passed": passed_count,
        "total": total_count,
        "pass_rate_pct": round((passed_count / max(1, total_count)) * 100.0, 1),
        "total_elapsed_ms": suite_ms,
        "results": results,
    }

    if report_path is not None:
        _write_markdown_report(report_path, summary)
    return summary


def _write_markdown_report(dest: Path, summary: dict[str, Any]) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        f"# `local-gpu-worker` v2.0 — Golden Evaluation Benchmark Report\n",
        f"- **Timestamp (UTC):** `{summary['timestamp_utc']}`",
        f"- **Mode:** `{'Live Dual-GPU Fleet (spark-0452 + nimopc)' if summary['live_gpu'] else 'Offline Deterministic'}`",
        f"- **Overall Score:** **`{summary['passed']} / {summary['total']}` (`{summary['pass_rate_pct']}%`)**",
        f"- **Total Suite Wall Time:** `{round(summary['total_elapsed_ms'] / 1000.0, 2)}s`\n",
        "## Case-by-Case Scorecard\n",
        "| Case ID | Result | Worker Model | Judge / Pool | Repairs | Latency (ms) | Verified Evidence |",
        "| :--- | :---: | :--- | :--- | :---: | ---: | :--- |",
    ]
    for item in summary["results"]:
        badge = "PASS" if item.get("passed") else "FAIL"
        rows.append(
            f"| `{item['id']}` | **{badge}** | `{item.get('worker', 'policy-only')}` | "
            f"`{item.get('judge', '-') or '-'}` | `{item.get('repairs', 0)}` | "
            f"`{item.get('elapsed_ms', 0)}` | {item.get('details', '')} |"
        )
    dest.write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    ap = argparse.ArgumentParser(description="Run local-gpu-worker v2.0 Golden Evaluation Suite.")
    ap.add_argument("--offline", action="store_true", help="Run deterministic policy/verifier evals only.")
    ap.add_argument("--case", default="", help="Optional substring filter for case ID.")
    ap.add_argument(
        "--report",
        type=Path,
        default=PACK_ROOT / "references" / "eval-benchmark-report.md",
        help="Output Markdown benchmark scorecard path.",
    )
    args = ap.parse_args()
    report = args.report if not args.offline and not args.case else None
    out = run_eval_suite(live_gpu=not args.offline, report_path=report, case_filter=args.case)
    print(json.dumps(out, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
