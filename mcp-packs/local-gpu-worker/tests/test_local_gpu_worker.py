#!/usr/bin/env python3
"""Comprehensive Gate-A unit & adversarial mock suite (>= 28 tests) for `local-gpu-worker` v2.0."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

PACK_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PACK_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from gpu_worker_mcp_server import GUIDE_URI, PackMcpDispatcher  # noqa: E402
from worker_adapters import StateStoreAdapter, WorkspaceIoAdapter  # noqa: E402
from worker_coordinator import GpuWorkerCoordinator  # noqa: E402
from worker_evals import run_eval_suite  # noqa: E402
from worker_models import (  # noqa: E402
    FileSlice,
    FleetSnapshot,
    InferenceRequest,
    InferenceResult,
    NodeStatus,
    TransitionBudget,
)
from worker_policy import (  # noqa: E402
    classify_model_capability,
    clean_model_text,
    extract_balanced_json,
    extract_code_payload,
    parse_and_validate_json,
    parse_git_diff_to_slices,
    select_cross_family_judge_route,
    select_dual_pool_routes,
    select_route,
    validate_verify_command,
    verify_citation,
    verify_structured_output,
)


def _make_snapshot(
    *,
    vllm_state: str = "ready",
    ollama_loaded: tuple[str, ...] = ("qwen4:latest",),
    include_vllm: bool = True,
) -> FleetSnapshot:
    vllm_models = (
        classify_model_capability(
            node_id="vllm",
            provider="vllm",
            model_id="nemotron-3.5-lightning",
            loaded=(vllm_state == "ready"),
            description="Nemotron Lightning NVFP4",
            max_context=262144,
        ),
        classify_model_capability(
            node_id="vllm",
            provider="vllm",
            model_id="qwen4-35b-a3b",
            loaded=False,
            description="Qwen4 35B-A3B FP8 — multimodal, tools, reasoning, 262k",
            max_context=262144,
        ),
    )
    ollama_models = (
        classify_model_capability(
            node_id="ollama",
            provider="ollama",
            model_id="qwen4:latest",
            loaded=("qwen4:latest" in ollama_loaded),
            raw_capabilities=["completion", "vision", "tools", "thinking"],
            max_context=131072,
        ),
        classify_model_capability(
            node_id="ollama",
            provider="ollama",
            model_id="qwen3-coder:latest",
            loaded=("qwen3-coder:latest" in ollama_loaded),
            raw_capabilities=["completion", "tools"],
            max_context=65536,
        ),
    )
    nodes = []
    if include_vllm:
        nodes.append(
            NodeStatus(
                node_id="vllm",
                display_label="vllm-primary",
                provider="vllm",
                base_url="http://127.0.0.1:8099",
                healthy=(vllm_state == "ready"),
                state=vllm_state,
                concurrency_limit=2,
                active_loaded_models=("nemotron-3.5-lightning",) if vllm_state == "ready" else (),
                models=vllm_models,
            )
        )
    nodes.append(
        NodeStatus(
            node_id="ollama",
            display_label="ollama-secondary",
            provider="ollama",
            base_url="http://127.0.0.1:11434",
            healthy=True,
            state="ready",
            concurrency_limit=1,
            active_loaded_models=ollama_loaded,
            models=ollama_models,
        )
    )
    return FleetSnapshot(nodes=tuple(nodes), timestamp_utc="2026-12-07T01:00:00Z")


class FakeNodeAdapter:
    def __init__(self, node_id: str, status: NodeStatus, responses: list[str | InferenceResult]) -> None:
        self.node_id = node_id
        self.status = status
        self.enabled = True
        self.concurrency_limit = status.concurrency_limit
        self.responses = list(responses)
        self.calls: list[tuple[str, InferenceRequest]] = []

    def probe(self) -> NodeStatus:
        return self.status

    def complete(self, base_url: str, model_id: str, req: InferenceRequest) -> InferenceResult:
        self.calls.append((model_id, req))
        if not self.responses:
            return InferenceResult(ok=True, node_id=self.node_id, model_id=model_id, content='{"verdict": "PASS"}', elapsed_ms=10)
        nxt = self.responses.pop(0)
        if isinstance(nxt, InferenceResult):
            return nxt
        return InferenceResult(ok=True, node_id=self.node_id, model_id=model_id, content=nxt, elapsed_ms=10)

    def swap_and_poll(self, base_url: str, model_id: str, **kwargs: object) -> InferenceResult:
        return InferenceResult(ok=True, node_id=self.node_id, model_id=model_id, content="READY", elapsed_ms=120)


class TestRoutingAndPolicy(unittest.TestCase):
    def test_01_fast_prefers_loaded_vllm_nemotron(self) -> None:
        snap = _make_snapshot()
        r = select_route(snap, profile="fast", allow_swap=False)
        self.assertEqual((r.node_id, r.model_id), ("vllm", "nemotron-3.5-lightning"))
        self.assertFalse(r.will_swap_weights)

    def test_02_reasoning_prefers_resident_ollama_qwen4(self) -> None:
        snap = _make_snapshot(ollama_loaded=("qwen4:latest",))
        r = select_route(snap, profile="reasoning", thinking="on", allow_swap=False)
        self.assertEqual((r.node_id, r.model_id), ("ollama", "qwen4:latest"))
        self.assertTrue(r.enable_thinking)

    def test_03_ollama_residency_prevents_qwen3_coder_evicting_qwen4(self) -> None:
        snap = _make_snapshot(include_vllm=False, ollama_loaded=("qwen4:latest",))
        r = select_route(snap, profile="code", allow_swap=False)
        self.assertEqual(r.model_id, "qwen4:latest")

    def test_04_mid_swap_vllm_fails_over_cleanly_to_ollama(self) -> None:
        snap = _make_snapshot(vllm_state="swapping")
        r = select_route(snap, profile="fast", allow_swap=False)
        self.assertEqual(r.node_id, "ollama")

    def test_05_explicit_unloaded_vllm_refuses_without_allow_swap(self) -> None:
        snap = _make_snapshot()
        with self.assertRaises(ValueError):
            select_route(snap, explicit_model="qwen4-35b-a3b", allow_swap=False)

    def test_06_cross_family_judge_pairs_qwen4_with_nemotron(self) -> None:
        snap = _make_snapshot()
        w_route = select_route(snap, profile="reasoning", thinking="on")
        j_route = select_cross_family_judge_route(snap, w_route)
        self.assertIsNotNone(j_route)
        assert j_route is not None
        self.assertEqual((w_route.node_id, j_route.node_id), ("ollama", "vllm"))
        self.assertEqual(j_route.model_id, "nemotron-3.5-lightning")

    def test_07_single_node_judge_refuses_evicting_resident_ollama(self) -> None:
        snap = _make_snapshot(include_vllm=False, ollama_loaded=("qwen4:latest",))
        w_route = select_route(snap, profile="reasoning")
        j_route = select_cross_family_judge_route(snap, w_route)
        self.assertIsNone(j_route)

    def test_08_dual_pool_keeps_anchor_model_on_ollama(self) -> None:
        snap = _make_snapshot(ollama_loaded=())
        routes = select_dual_pool_routes(snap, ollama_anchor_model="qwen4:latest")
        by_node = {r.node_id: r.model_id for r in routes}
        self.assertEqual(by_node["vllm"], "nemotron-3.5-lightning")
        self.assertEqual(by_node["ollama"], "qwen4:latest")

    def test_09_balanced_json_scanner_handles_escaped_braces_and_prose(self) -> None:
        txt = '<think>plan</think>Here is output:\n```json\n{"msg": "brace } inside string", "n": 2}\n```\nDone!'
        cands = extract_balanced_json(txt)
        self.assertTrue(cands)
        ok, parsed, err = parse_and_validate_json(txt, ["msg", "n"])
        self.assertTrue(ok, err)
        self.assertEqual(parsed["n"], 2)

    def test_10_clean_and_code_payload_extraction(self) -> None:
        raw = "<think>t</think>\n```python\nx = 1\n```\n"
        self.assertIn("```python", clean_model_text(raw))
        self.assertEqual(extract_code_payload(raw), "x = 1\n")


class TestGroundingVerifierAndDiffs(unittest.TestCase):
    def _sample_slice(self) -> FileSlice:
        lines = [
            "def apply_damage(hp: int, dmg: int) -> int:",
            "    if dmg < 0:",
            "        raise ValueError('negative dmg')",
            "    return max(0, hp - dmg)",
        ]
        return FileSlice(
            path="/src/combat.py",
            total_lines=4,
            included_lines=4,
            truncated=False,
            mode="full",
            content="\n".join(f"L{i}: {l}" for i, l in enumerate(lines, start=1)),
            start_line=1,
            end_line=4,
            line_map=tuple((i, l) for i, l in enumerate(lines, start=1)),
        )

    def test_11_citation_auto_heals_minor_line_drift(self) -> None:
        sl = self._sample_slice()
        chk = verify_citation("combat.py", 1, "return max(0, hp - dmg)", [sl])
        self.assertEqual(chk.status, "VERIFIED")
        self.assertEqual(chk.verified_line, 4)

    def test_12_citation_rejects_short_quote(self) -> None:
        sl = self._sample_slice()
        chk = verify_citation("combat.py", 2, "if", [sl])
        self.assertEqual(chk.status, "QUOTE_TOO_SHORT")

    def test_13_citation_rejects_missing_file(self) -> None:
        sl = self._sample_slice()
        chk = verify_citation("invented.py", 2, "return max(0, hp - dmg)", [sl])
        self.assertEqual(chk.status, "FILE_NOT_IN_CONTEXT")

    def test_14_citation_rejects_fabricated_code_with_nearby_hint(self) -> None:
        sl = self._sample_slice()
        chk = verify_citation("combat.py", 3, "hp = float('inf')", [sl])
        self.assertEqual(chk.status, "QUOTE_NOT_FOUND")
        self.assertIn("L3:", chk.hint)

    def test_15_crlf_git_diff_hunk_line_mapping(self) -> None:
        diff_txt = (
            "diff --git a/pkg/auth.py b/pkg/auth.py\r\n"
            "--- a/pkg/auth.py\r\n"
            "+++ b/pkg/auth.py\r\n"
            "@@ -10,3 +10,5 @@\r\n"
            " def login(u):\r\n"
            "-    return True\r\n"
            "+    tok = u.token.strip()\r\n"
            "+    return bool(tok)\r\n"
        )
        slices = parse_git_diff_to_slices(diff_txt)
        self.assertEqual(len(slices), 1)
        chk = verify_citation("pkg/auth.py", 11, "tok = u.token.strip()", slices)
        self.assertEqual(chk.status, "VERIFIED")
        self.assertEqual(chk.verified_line, 11)

    def test_16_verify_cmd_allowlist_blocks_shells_and_allows_unittest(self) -> None:
        ok1, _ = validate_verify_command([sys.executable, "-m", "unittest", "tests/t.py"])
        self.assertTrue(ok1)
        ok2, reason2 = validate_verify_command(["pwsh", "-Command", "Remove-Item foo"])
        self.assertFalse(ok2)
        self.assertIn("blocked", reason2)
        ok3, _ = validate_verify_command([sys.executable, "-c", "import os; os.system('whoami')"])
        self.assertFalse(ok3)

    def test_17_monotonic_transition_budget_never_underflows_or_resets(self) -> None:
        b = TransitionBudget(orient_remaining=2, probe_remaining=1, judge_remaining=1, transitions_remaining=3)
        self.assertTrue(b.spend_orient())
        self.assertTrue(b.spend_probe())
        self.assertTrue(b.spend_orient())
        # Transitions remaining is now 0 -> even judge_remaining=1 must refuse!
        self.assertFalse(b.spend_judge())


class TestStateMachineAndCoordinator(unittest.TestCase):
    def setUp(self) -> None:
        self._state_tmp = tempfile.TemporaryDirectory()
        self.state_store = StateStoreAdapter(state_dir=Path(self._state_tmp.name))

    def tearDown(self) -> None:
        self._state_tmp.cleanup()

    def test_18_fast_rigor_single_pass_brief(self) -> None:
        snap = _make_snapshot()
        vllm = FakeNodeAdapter("vllm", snap.nodes[0], ["- `a.py:L1` defines `X = 1`"])
        ollama = FakeNodeAdapter("ollama", snap.nodes[1], [])
        coord = GpuWorkerCoordinator(vllm=vllm, ollama=ollama, state_store=self.state_store)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "a.py"
            p.write_text("X = 1\n", encoding="utf-8")
            res = coord.inspect_files(paths=[str(p)], question="What is X?", rigor="fast")
            self.assertTrue(res["ok"])
            self.assertIn("FAST_SINGLE_PASS", res["workflow_trace"]["states_visited"])

    def test_19_strike_one_repair_fixes_fabricated_quote(self) -> None:
        snap = _make_snapshot()
        bad_resp = json.dumps(
            {
                "checked_dimensions": ["bounds", "state"],
                "findings": [
                    {
                        "severity": "tiger",
                        "file": "cap.py",
                        "line": 2,
                        "quote": "self.invented_call()",
                        "trigger": "x=1",
                        "failure": "crash",
                        "minimal_fix": "fix",
                    }
                ],
            }
        )
        good_resp = json.dumps(
            {
                "checked_dimensions": ["bounds", "state"],
                "findings": [
                    {
                        "severity": "tiger",
                        "file": "cap.py",
                        "line": 2,
                        "quote": "return items[idx + 1]",
                        "trigger": "idx == len(items) - 1",
                        "failure": "IndexError",
                        "minimal_fix": "clamp idx",
                    }
                ],
            }
        )
        vllm = FakeNodeAdapter("vllm", snap.nodes[0], ['{"verdict": "PASS", "false_positive_indices": [], "critique": ""}'])
        ollama = FakeNodeAdapter("ollama", snap.nodes[1], [bad_resp, good_resp])
        coord = GpuWorkerCoordinator(vllm=vllm, ollama=ollama, state_store=self.state_store)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "cap.py"
            p.write_text("def nxt(items, idx):\n    return items[idx + 1]\n", encoding="utf-8")
            res = coord.reason(problem="Check bounds", context_paths=[str(p)], mode="critique", rigor="judged")
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["workflow_trace"]["repairs_used"], 1)
            self.assertEqual(res["workflow_trace"]["judge_verdict"], "PASS")

    def test_20_truncated_slice_triggers_expand_probe_and_recovers(self) -> None:
        snap = _make_snapshot()
        # Line 30 is initially truncated when max_lines_per_file=5 -> EXPAND_PROBE widens slice and succeeds!
        quote_at_30 = "secret_bug_value = 1 / 0"
        good_json = json.dumps(
            {
                "summary": "Zero division on line 30",
                "citations": [{"claim": "div by zero", "file": "long.py", "line": 30, "quote": quote_at_30}],
            }
        )
        vllm = FakeNodeAdapter("vllm", snap.nodes[0], [good_json, good_json])
        ollama = FakeNodeAdapter("ollama", snap.nodes[1], [])
        coord = GpuWorkerCoordinator(vllm=vllm, ollama=ollama, state_store=self.state_store)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "long.py"
            lines = [f"x_{i} = {i}" for i in range(1, 40)]
            lines[29] = quote_at_30
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            res = coord.inspect_files(
                paths=[str(p)],
                question="Find division by zero",
                rigor="verified",
                output_format="json",
                max_lines_per_file=5,
            )
            self.assertTrue(res["ok"], res)
            self.assertIn("EXPAND_PROBE", res["workflow_trace"]["states_visited"])
            self.assertEqual(res["workflow_trace"]["probes_used"], 1)

    def test_21_judge_reject_loops_back_to_worker_and_passes(self) -> None:
        snap = _make_snapshot()
        first_worker = json.dumps(
            {
                "checked_dimensions": ["concurrency", "bounds"],
                "findings": [
                    {
                        "severity": "warning",
                        "file": "safe.py",
                        "line": 2,
                        "quote": "with lock: count += 1",
                        "trigger": "2 threads",
                        "failure": "race",
                        "minimal_fix": "none",
                    }
                ],
            }
        )
        second_worker = json.dumps(
            {
                "checked_dimensions": ["concurrency", "bounds"],
                "findings": [],
                "clean_summary": "Protected by lock; no race condition exists.",
            }
        )
        judge_reject = '{"verdict": "REJECT", "false_positive_indices": [0], "critique": "Line 2 is inside `with lock:`."}'
        judge_pass = '{"verdict": "PASS", "false_positive_indices": [], "critique": ""}'
        vllm = FakeNodeAdapter("vllm", snap.nodes[0], [judge_reject, judge_pass])
        ollama = FakeNodeAdapter("ollama", snap.nodes[1], [first_worker, second_worker])
        coord = GpuWorkerCoordinator(vllm=vllm, ollama=ollama, state_store=self.state_store)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "safe.py"
            p.write_text("def inc(lock):\n    with lock: count += 1\n", encoding="utf-8")
            res = coord.reason(problem="Audit races", context_paths=[str(p)], mode="critique", rigor="judged")
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["data"]["findings"], [])
            self.assertEqual(res["workflow_trace"]["repairs_used"], 1)

    def test_22_judge_network_error_returns_verified_unjudged_without_failing(self) -> None:
        snap = _make_snapshot()
        valid_ooda = json.dumps(
            {
                "observe_facts": [{"claim": "timeout is 5", "file": "cfg.py", "line": 1, "quote": "TIMEOUT_SEC = 5"}],
                "invalidated_assumptions": ["Assumed timeout was 60s"],
                "hypotheses": [{"id": "H1", "root_cause_or_lever": "Short timeout", "confidence": "high", "falsifiable_test": "raise to 30"}],
                "recommended_act_mode": "execute",
                "next_concrete_action": "Increase TIMEOUT_SEC to 30",
            }
        )
        vllm_err = InferenceResult(ok=False, node_id="vllm", model_id="nemotron-3.5-lightning", error="HTTP 503 mid-swap")
        # Disable fallback route hitting ollama on judge by returning error on vllm
        vllm = FakeNodeAdapter("vllm", snap.nodes[0], [vllm_err])
        ollama = FakeNodeAdapter("ollama", snap.nodes[1], [valid_ooda])
        coord = GpuWorkerCoordinator(vllm=vllm, ollama=ollama, state_store=self.state_store)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "cfg.py"
            p.write_text("TIMEOUT_SEC = 5\n", encoding="utf-8")
            res = coord.reason(problem="Why fast timeout?", context_paths=[str(p)], mode="ooda", rigor="judged")
            self.assertTrue(res["ok"])
            self.assertEqual(res["workflow_trace"]["terminal_status"], "VERIFIED_UNJUDGED")

    def test_23_budget_exhaustion_returns_honest_partial(self) -> None:
        snap = _make_snapshot()
        vllm = FakeNodeAdapter("vllm", snap.nodes[0], [])
        ollama = FakeNodeAdapter("ollama", snap.nodes[1], ["not json 1", "not json 2", "not json 3", "not json 4"])
        coord = GpuWorkerCoordinator(vllm=vllm, ollama=ollama, state_store=self.state_store)
        res = coord.reason(problem="Explain X", mode="algorithm", rigor="verified")
        self.assertFalse(res["ok"])
        self.assertEqual(res["workflow_trace"]["terminal_status"], "HONEST_PARTIAL")

    def test_24_draft_file_stages_draft_and_repairs_compile_error(self) -> None:
        snap = _make_snapshot()
        bad_code = "```python\ndef oops(:\n    pass\n```"
        good_code = "```python\ndef ok_fn() -> int:\n    return 7\n```"
        vllm = FakeNodeAdapter("vllm", snap.nodes[0], [bad_code, good_code])
        ollama = FakeNodeAdapter("ollama", snap.nodes[1], [bad_code, good_code])
        coord = GpuWorkerCoordinator(vllm=vllm, ollama=ollama, state_store=self.state_store)
        with tempfile.TemporaryDirectory() as tmp:
            tfile = Path(tmp) / "svc.py"
            tfile.write_text("# existing\n", encoding="utf-8")
            res = coord.draft_file(
                target_path=str(tfile),
                spec="Write ok_fn returning 7",
                overwrite=False,
                verify_cmd=[sys.executable, "-m", "py_compile", "{target}"],
            )
            self.assertTrue(res["ok"], res)
            self.assertTrue(res["staged_as_draft_to_protect_existing"])
            self.assertEqual(res["repairs_used"], 1)

    def test_25_review_diff_catches_crlf_regression(self) -> None:
        snap = _make_snapshot()
        diff_txt = (
            "diff --git a/app.py b/app.py\r\n"
            "--- a/app.py\r\n"
            "+++ b/app.py\r\n"
            "@@ -1,2 +1,3 @@\r\n"
            " def run(x):\r\n"
            "+    return x.strip()\r\n"
            "     return ''\r\n"
        )
        w_json = json.dumps(
            {
                "checked_dimensions": ["correctness", "boundaries"],
                "findings": [
                    {
                        "severity": "tiger",
                        "file": "app.py",
                        "line": 2,
                        "quote": "return x.strip()",
                        "trigger": "x is None",
                        "failure": "AttributeError",
                        "minimal_fix": "guard None",
                    }
                ],
            }
        )
        vllm = FakeNodeAdapter("vllm", snap.nodes[0], ['{"verdict": "PASS", "false_positive_indices": [], "critique": ""}'])
        ollama = FakeNodeAdapter("ollama", snap.nodes[1], [w_json])
        coord = GpuWorkerCoordinator(vllm=vllm, ollama=ollama, state_store=self.state_store)
        res = coord.review_diff(raw_diff_override=diff_txt, rigor="judged")
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["data"]["findings"][0]["line"], 2)

    def test_26_batch_map_uses_weighted_dual_gpu_slots(self) -> None:
        snap = _make_snapshot()
        vllm = FakeNodeAdapter("vllm", snap.nodes[0], ["s1", "s2", "s3"])
        ollama = FakeNodeAdapter("ollama", snap.nodes[1], ["n1", "n2"])
        coord = GpuWorkerCoordinator(vllm=vllm, ollama=ollama, state_store=self.state_store)
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(3):
                (Path(tmp) / f"f{i}.py").write_text(f"V = {i}\n", encoding="utf-8")
            res = coord.batch_map(paths=[str(Path(tmp) / "*.py")], task_prompt="Summarize", concurrency=3)
            self.assertTrue(res["ok"])
            self.assertEqual(res["files_processed"], 3)
            self.assertEqual(len(vllm.calls), 2)
            self.assertEqual(len(ollama.calls), 1)


class TestAsyncJobsMcpAndHttp(unittest.TestCase):
    def test_27a_spawn_detached_worker_propagates_dont_write_bytecode(self) -> None:
        import os
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            store = StateStoreAdapter(state_dir=Path(tmp))
            server_py = SCRIPTS_DIR / "gpu_worker_mcp_server.py"

            for dwb in (True, False):
                captured: dict[str, Any] = {}

                class _DummyProc:
                    def wait(self) -> int:
                        return 0

                def _fake_popen(cmd: list[str], **kwargs: Any) -> _DummyProc:
                    captured["cmd"] = cmd
                    captured["env"] = kwargs.get("env", {})
                    return _DummyProc()

                clean_env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
                with (
                    mock.patch.object(sys, "dont_write_bytecode", dwb),
                    mock.patch.dict(os.environ, clean_env, clear=True),
                    mock.patch("subprocess.Popen", side_effect=_fake_popen),
                ):
                    store.spawn_detached_worker(server_py, "job_test_dwb")

                self.assertEqual("-B" in captured["cmd"], dwb)
                if dwb:
                    self.assertEqual(captured["env"].get("PYTHONDONTWRITEBYTECODE"), "1")
                else:
                    self.assertNotIn("PYTHONDONTWRITEBYTECODE", captured["env"])
                self.assertEqual(captured["env"].get("GPU_WORKER_STATE_DIR"), str(store.root))

    def test_27_detached_async_job_executes_and_persists_on_disk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = StateStoreAdapter(state_dir=Path(tmp))
            coord = GpuWorkerCoordinator(state_store=store)
            server_py = SCRIPTS_DIR / "gpu_worker_mcp_server.py"
            enq = coord.enqueue_async_job(server_py, "worker_run_evals", {"offline": True, "async_job": True})
            jid = enq["job_id"]
            deadline = time.monotonic() + 15.0
            final_status = ""
            while time.monotonic() < deadline:
                st = coord.job_status(job_id=jid)
                final_status = st["job"]["status"]
                if final_status in ("succeeded", "failed"):
                    break
                time.sleep(0.25)
            self.assertEqual(final_status, "succeeded")
            self.assertTrue(coord.job_status(job_id=jid)["job"]["result"]["ok"])

    def test_28_offline_eval_suite_passes(self) -> None:
        out = run_eval_suite(live_gpu=False)
        self.assertTrue(out["ok"], out)
        self.assertGreaterEqual(out["total"], 8)

    def test_29_mcp_tiers_and_two_step_confirmation_security(self) -> None:
        ro = PackMcpDispatcher(mode="read_only")
        ro_tools = {t["name"] for t in ro.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]}
        self.assertIn("worker_review_diff", ro_tools)
        self.assertNotIn("worker_draft_file", ro_tools)
        self.assertNotIn("worker_swap_vllm_model", ro_tools)

        full = PackMcpDispatcher(mode="full")
        g = full.handle({"jsonrpc": "2.0", "id": 2, "method": "resources/read", "params": {"uri": GUIDE_URI}})
        self.assertIn("Rigor Gears", g["result"]["contents"][0]["text"])

        c1 = full.handle(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "worker_swap_vllm_model", "arguments": {"model_id": "qwen4-35b-a3b"}},
            }
        )
        tok = c1["result"]["structuredContent"]["confirmation_token"]

        # Argument tampering must fail and consume token
        bad = full.handle(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "worker_swap_vllm_model", "arguments": {"model_id": "other", "confirmation_token": tok}},
            }
        )
        self.assertTrue(bad["result"]["isError"])

        # Replay of consumed token must also fail
        replay = full.handle(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "worker_swap_vllm_model", "arguments": {"model_id": "qwen4-35b-a3b", "confirmation_token": tok}},
            }
        )
        self.assertTrue(replay["result"]["isError"])

    def test_30_streamable_http_health_and_mcp_handshake(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        http_cmd = [sys.executable]
        if sys.dont_write_bytecode:
            http_cmd.append("-B")
        http_cmd.extend(
            [str(SCRIPTS_DIR / "gpu_worker_mcp_server.py"), "--http", "--port", str(port), "--mode", "read_only"]
        )
        proc = subprocess.Popen(
            http_cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 8.0
            healthy = False
            while time.monotonic() < deadline:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.0) as r:
                        data = json.loads(r.read().decode("utf-8"))
                        if data.get("ok") and data.get("version") == "2.1.0":
                            healthy = True
                            break
                except Exception:  # noqa: BLE001
                    time.sleep(0.15)
            self.assertTrue(healthy, "HTTP /health did not come up in time")

            init_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp",
                data=b'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26"}}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(init_req, timeout=3.0) as r:
                rpc = json.loads(r.read().decode("utf-8"))
                self.assertEqual(rpc["result"]["serverInfo"]["version"], "2.1.0")
        finally:
            proc.terminate()
            proc.wait(timeout=5)

    def test_31_in_place_plugin_installer_preserves_state(self) -> None:
        installer_dir = PACK_ROOT / "plugin" / "scripts"
        if str(installer_dir) not in sys.path:
            sys.path.insert(0, str(installer_dir))
        import install_plugin as inst

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "local-gpu-worker"
            state_marker = dest / ".state" / "keep.txt"
            state_marker.parent.mkdir(parents=True, exist_ok=True)
            state_marker.write_text("alive", encoding="utf-8")
            inst.install_plugin(dest, mode="standard")
            self.assertTrue((dest / "mcp_config.json").is_file())
            self.assertTrue((dest / "scripts" / "worker_workflows.py").is_file())
            self.assertTrue((dest / "ui" / "dashboard.html").is_file())
            cfg_txt = (dest / "mcp_config.json").read_text(encoding="utf-8")
            self.assertIn("${PLUGIN_DATA}", cfg_txt)
            self.assertEqual(state_marker.read_text(encoding="utf-8"), "alive")


class TestDashboardAndUsageTelemetry(unittest.TestCase):
    def test_32_aggregate_telemetry_handles_legacy_and_v21_rows(self) -> None:
        from datetime import datetime, timezone
        from worker_policy import aggregate_telemetry_dashboard, normalize_pricing_config

        now = datetime(2026, 12, 7, 18, 0, 0, tzinfo=timezone.utc)
        events = [
            # Legacy v2.0 vision row with tokens_offloaded=0
            {
                "ts": "2026-12-07T15:52:15Z",
                "tool": "worker_inspect_visual",
                "ok": True,
                "rigor": "",
                "worker_model": "ollama/qwen4:latest",
                "tokens_offloaded": 0,
                "elapsed_ms": 21000,
            },
            # Modern v2.1 judged reason row with token accounting + FP caught
            {
                "ts": "2026-12-07T16:30:00Z",
                "tool": "worker_reason",
                "ok": True,
                "rigor": "judged",
                "terminal_status": "DONE",
                "worker_model": "vllm/nemotron-3.5-lightning",
                "judge_model": "ollama/qwen4:latest",
                "tokens_offloaded": 10000,
                "local_prompt_tokens": 11200,
                "local_completion_tokens": 1000,
                "judge_prompt_tokens": 1400,
                "judge_completion_tokens": 250,
                "false_positives_caught": 2,
                "repairs_used": 1,
                "citations_verified": 4,
                "elapsed_ms": 12000,
            },
            # Old event outside 24h window
            {
                "ts": "2026-11-20T10:00:00Z",
                "tool": "worker_inspect_files",
                "ok": True,
                "rigor": "fast",
                "worker_model": "vllm/nemotron-3.5-lightning",
                "tokens_offloaded": 5000,
                "local_completion_tokens": 200,
                "elapsed_ms": 2000,
            },
        ]
        pricing = normalize_pricing_config({"preset": "frontier_pro"})
        dash_all = aggregate_telemetry_dashboard(events, pricing, window="all", now_utc=now)
        self.assertEqual(dash_all["summary"]["total_runs"], 3)
        self.assertEqual(dash_all["summary"]["images_inspected"], 1)
        # 1200 (legacy vision est) + 10000 + 5000 = 16200
        self.assertEqual(dash_all["summary"]["tokens_offloaded"], 16200)
        self.assertEqual(dash_all["summary"]["local_completion_tokens"], 1200)
        self.assertEqual(dash_all["summary"]["false_positives_caught"], 2)
        self.assertEqual(dash_all["summary"]["judge_tokens"], 1650)

        dash_24h = aggregate_telemetry_dashboard(events, pricing, window="24h", now_utc=now)
        self.assertEqual(dash_24h["summary"]["total_runs"], 2)
        self.assertEqual(dash_24h["summary"]["tokens_offloaded"], 11200)

    def test_33_state_store_pricing_and_legacy_migration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            legacy = Path(tmp) / "legacy_state"
            target = Path(tmp) / "plugin_data"
            legacy.mkdir()
            (legacy / "telemetry.jsonl").write_text(
                '{"ts":"2026-12-07T06:00:00Z","tool":"worker_reason","ok":true,"tokens_offloaded":420}\n',
                encoding="utf-8",
            )
            store = StateStoreAdapter(state_dir=target)
            self.assertTrue(store.migrate_legacy_telemetry(legacy))
            self.assertFalse(store.migrate_legacy_telemetry(legacy))  # Idempotent once migrated
            events = store.read_telemetry_events()
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]["tokens_offloaded"], 420)

            saved = store.save_pricing_config({"preset": "frontier_flagship", "vision_tokens_per_image": 1500})
            self.assertEqual(saved["preset"], "frontier_flagship")
            self.assertEqual(saved["input_per_1m_usd"], 5.0)
            self.assertEqual(store.load_pricing_config()["vision_tokens_per_image"], 1500)

    def test_34_mcp_app_dashboard_resource_and_tool_metadata(self) -> None:
        from gpu_worker_mcp_server import DASHBOARD_MIME, DASHBOARD_URI

        ro = PackMcpDispatcher(mode="read_only")
        ro_tools = ro.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
        ro_by_name = {t["name"]: t for t in ro_tools}
        self.assertIn("open_gpu_dashboard", ro_by_name)
        self.assertIn("app_get_dashboard_data", ro_by_name)
        self.assertNotIn("app_update_pricing_config", ro_by_name)  # Rule 4: non-readOnly excluded in read_only
        self.assertEqual(ro_by_name["open_gpu_dashboard"]["_meta"]["ui"]["resourceUri"], DASHBOARD_URI)
        self.assertEqual(ro_by_name["app_get_dashboard_data"]["_meta"]["ui"]["visibility"], ["app"])

        std = PackMcpDispatcher(mode="standard")
        std_names = {t["name"] for t in std.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]}
        self.assertIn("app_update_pricing_config", std_names)

        rlist = std.handle({"jsonrpc": "2.0", "id": 3, "method": "resources/list"})["result"]["resources"]
        uris = {r["uri"]: r for r in rlist}
        self.assertIn(DASHBOARD_URI, uris)
        self.assertEqual(uris[DASHBOARD_URI]["mimeType"], DASHBOARD_MIME)

        rread = std.handle({"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": DASHBOARD_URI}})
        html = rread["result"]["contents"][0]["text"]
        self.assertIn("GPU Fleet Usage", html)
        self.assertIn("<script>", html)

    def test_35_open_gpu_dashboard_empty_args_and_pricing_update(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = StateStoreAdapter(state_dir=Path(tmp))
            snap = _make_snapshot()
            vllm = FakeNodeAdapter("vllm", snap.nodes[0], [])
            ollama = FakeNodeAdapter("ollama", snap.nodes[1], [])
            coord = GpuWorkerCoordinator(vllm=vllm, ollama=ollama, state_store=store)
            store.log_telemetry(
                {
                    "tool": "worker_reason",
                    "ok": True,
                    "rigor": "judged",
                    "worker_model": "vllm/nemotron-3.5-lightning",
                    "tokens_offloaded": 2000,
                    "local_completion_tokens": 500,
                    "elapsed_ms": 1000,
                }
            )
            disp = PackMcpDispatcher(mode="standard", coordinator=coord)
            opened = disp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "open_gpu_dashboard", "arguments": {}}})
            self.assertFalse(opened["result"]["isError"])
            sc = opened["result"]["structuredContent"]
            self.assertEqual(sc["summary"]["total_runs"], 1)
            self.assertEqual(sc["summary"]["tokens_offloaded"], 2000)

            upd = disp.handle(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "app_update_pricing_config",
                        "arguments": {"preset": "custom", "input_per_1m_usd": 10.0, "output_per_1m_usd": 20.0},
                    },
                }
            )
            self.assertFalse(upd["result"]["isError"])
            # (2000 / 1M * 10) + (500 / 1M * 20) = 0.02 + 0.01 = 0.03
            self.assertAlmostEqual(upd["result"]["structuredContent"]["summary"]["estimated_cost_saved_usd"], 0.03, places=4)


class TestFleetConfigAndSetup(unittest.TestCase):
    def test_36_load_fleet_config_defaults_json_env_and_disable(self) -> None:
        import os
        from unittest import mock
        from worker_adapters import OllamaAdapter, VllmAdapter, load_fleet_config, probe_fleet

        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp)
            with mock.patch.dict(os.environ, {}, clear=True):
                cfg_default = load_fleet_config(state_dir)
                self.assertFalse(cfg_default.configured)
                self.assertEqual(cfg_default.vllm.urls, ("http://127.0.0.1:8099",))
                self.assertEqual(cfg_default.ollama.urls, ("http://127.0.0.1:11434",))

                (state_dir / "fleet.json").write_text(
                    json.dumps(
                        {
                            "vllm": {
                                "enabled": True,
                                "label": "gpu-box",
                                "urls": ["http://198.51.100.10:8099", "http://127.0.0.1:8099"],
                                "concurrency": 3,
                            },
                            "ollama": {
                                "enabled": True,
                                "label": "workstation",
                                "urls": ["http://198.51.100.20:11434"],
                                "concurrency": 1,
                                "anchor_model": "qwen3:32b",
                            },
                        }
                    ),
                    encoding="utf-8",
                )
                cfg_file = load_fleet_config(state_dir)
                self.assertTrue(cfg_file.configured)
                self.assertEqual(cfg_file.vllm.label, "gpu-box")
                self.assertEqual(cfg_file.vllm.concurrency, 3)
                self.assertEqual(cfg_file.ollama.anchor_model, "qwen3:32b")

            with mock.patch.dict(
                os.environ,
                {"GPU_WORKER_VLLM_URL": "off", "GPU_WORKER_OLLAMA_URL": "http://198.51.100.30:11434"},
                clear=True,
            ):
                cfg_env = load_fleet_config(state_dir)
                self.assertTrue(cfg_env.configured)
                self.assertFalse(cfg_env.vllm.enabled)
                self.assertTrue(cfg_env.ollama.enabled)
                self.assertEqual(cfg_env.ollama.urls, ("http://198.51.100.30:11434",))

                snap = probe_fleet(
                    VllmAdapter(enabled=False),
                    OllamaAdapter(("http://127.0.0.1:1",), enabled=True),
                )
                self.assertEqual([n.node_id for n in snap.nodes], ["ollama"])

    def test_37_fleet_status_returns_setup_hint_when_offline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = StateStoreAdapter(state_dir=Path(tmp))
            offline_vllm = FakeNodeAdapter(
                "vllm",
                NodeStatus(node_id="vllm", display_label="vllm", provider="vllm", base_url="http://127.0.0.1:8099", healthy=False, state="offline"),
                [],
            )
            offline_ollama = FakeNodeAdapter(
                "ollama",
                NodeStatus(node_id="ollama", display_label="ollama", provider="ollama", base_url="http://127.0.0.1:11434", healthy=False, state="offline"),
                [],
            )
            coord = GpuWorkerCoordinator(vllm=offline_vllm, ollama=offline_ollama, state_store=store)
            st = coord.fleet_status(refresh=True)
            self.assertTrue(st["ok"])
            self.assertTrue(st.get("setup_required"))
            self.assertIn("install_plugin.py --setup", st.get("setup_hint", ""))

    def test_38_installer_writes_and_preserves_fleet_config(self) -> None:
        installer_dir = PACK_ROOT / "plugin" / "scripts"
        if str(installer_dir) not in sys.path:
            sys.path.insert(0, str(installer_dir))
        import install_plugin as inst

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "local-gpu-worker"
            cfg_file = dest / ".state" / "fleet.json"
            rc = inst.main(
                [
                    "--target-dir",
                    str(dest),
                    "--disable-vllm",
                    "--ollama-url",
                    "http://198.51.100.40:11434",
                    "--ollama-anchor-model",
                    "qwen3:32b",
                ]
            )
            self.assertEqual(rc, 0)
            self.assertTrue((dest / "fleet.example.json").is_file())
            self.assertTrue(cfg_file.is_file())
            doc = json.loads(cfg_file.read_text(encoding="utf-8"))
            self.assertFalse(doc["vllm"]["enabled"])
            self.assertEqual(doc["ollama"]["urls"], ["http://198.51.100.40:11434"])
            self.assertEqual(doc["ollama"]["anchor_model"], "qwen3:32b")

            # Re-running plain installer without --setup or URL flags must preserve existing fleet.json
            rc2 = inst.main(["--target-dir", str(dest)])
            self.assertEqual(rc2, 0)
            doc2 = json.loads(cfg_file.read_text(encoding="utf-8"))
            self.assertEqual(doc2["ollama"]["urls"], ["http://198.51.100.40:11434"])


if __name__ == "__main__":
    unittest.main()
