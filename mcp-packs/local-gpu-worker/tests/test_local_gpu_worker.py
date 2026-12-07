#!/usr/bin/env python3
"""Isolated unit tests for `local-gpu-worker` (Policy, Adapters, Coordinator, and 5-Rule MCP Server)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

PACK_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PACK_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from gpu_worker_mcp_server import GUIDE_URI, PackMcpDispatcher  # noqa: E402
from worker_adapters import WorkspaceIoAdapter  # noqa: E402
from worker_coordinator import GpuWorkerCoordinator  # noqa: E402
from worker_models import (  # noqa: E402
    FleetSnapshot,
    InferenceRequest,
    InferenceResult,
    NodeStatus,
)
from worker_policy import (  # noqa: E402
    classify_model_capability,
    clean_model_text,
    extract_code_payload,
    parse_and_validate_json,
    select_dual_pool_routes,
    select_route,
)


def _sample_snapshot() -> FleetSnapshot:
    spark_models = (
        classify_model_capability(
            node_id="spark",
            provider="vllm",
            model_id="nemotron-3.5-lightning",
            loaded=True,
            description="Nemotron Lightning NVFP4",
            max_context=262144,
        ),
        classify_model_capability(
            node_id="spark",
            provider="vllm",
            model_id="qwen4-35b-a3b",
            loaded=False,
            description="Qwen4 35B-A3B FP8 — multimodal, tools, reasoning, 262k",
            max_context=262144,
        ),
    )
    nimo_models = (
        classify_model_capability(
            node_id="nimopc",
            provider="ollama",
            model_id="qwen4:latest",
            loaded=False,
            raw_capabilities=["completion", "vision", "tools", "thinking"],
            max_context=131072,
        ),
        classify_model_capability(
            node_id="nimopc",
            provider="ollama",
            model_id="qwen3-coder:latest",
            loaded=False,
            raw_capabilities=["completion", "tools"],
            max_context=65536,
        ),
    )
    return FleetSnapshot(
        nodes=(
            NodeStatus(
                node_id="spark",
                provider="vllm",
                base_url="http://192.168.1.218:8099",
                healthy=True,
                active_loaded_models=("nemotron-3.5-lightning",),
                models=spark_models,
            ),
            NodeStatus(
                node_id="nimopc",
                provider="ollama",
                base_url="http://192.168.1.29:11434",
                healthy=True,
                active_loaded_models=(),
                models=nimo_models,
            ),
        ),
        timestamp_utc="2026-12-07T00:00:00Z",
    )


class FakeAdapter:
    def __init__(self, node_id: str, status: NodeStatus, responses: list[str]) -> None:
        self.node_id = node_id
        self.status = status
        self.responses = list(responses)
        self.calls: list[tuple[str, InferenceRequest]] = []

    def probe(self) -> NodeStatus:
        return self.status

    def complete(self, base_url: str, model_id: str, req: InferenceRequest) -> InferenceResult:
        self.calls.append((model_id, req))
        out = self.responses.pop(0) if self.responses else '{"ok": true}'
        return InferenceResult(ok=True, node_id=self.node_id, model_id=model_id, content=out, elapsed_ms=12)


class TestWorkerPolicy(unittest.TestCase):
    def test_zero_thrash_prefers_loaded_spark_model(self) -> None:
        snap = _sample_snapshot()
        route = select_route(snap, profile="fast", allow_swap=False)
        self.assertEqual(route.node_id, "spark")
        self.assertEqual(route.model_id, "nemotron-3.5-lightning")
        self.assertFalse(route.will_swap_weights)

    def test_vision_routes_to_nimopc_qwen4_without_spark_swap(self) -> None:
        snap = _sample_snapshot()
        route = select_route(snap, profile="vision", require_vision=True, allow_swap=False)
        self.assertEqual(route.node_id, "nimopc")
        self.assertEqual(route.model_id, "qwen4:latest")
        self.assertFalse(route.will_swap_weights)

    def test_explicit_unloaded_vllm_refuses_when_swap_disallowed(self) -> None:
        snap = _sample_snapshot()
        with self.assertRaises(ValueError):
            select_route(snap, explicit_model="qwen4-35b-a3b", allow_swap=False)

    def test_dual_pool_selects_both_hosts(self) -> None:
        snap = _sample_snapshot()
        routes = select_dual_pool_routes(snap)
        self.assertEqual({r.node_id for r in routes}, {"spark", "nimopc"})

    def test_clean_extract_and_json_validation(self) -> None:
        raw = "<think>internal</think>\n```python\ndef add(a, b):\n    return a + b\n```\n"
        self.assertEqual(clean_model_text(raw), "```python\ndef add(a, b):\n    return a + b\n```")
        self.assertEqual(extract_code_payload(raw), "def add(a, b):\n    return a + b\n")

        ok, obj, err = parse_and_validate_json('```json\n{"errors": ["e1"], "count": 1}\n```', ["errors", "count"])
        self.assertTrue(ok, err)
        self.assertEqual(obj["count"], 1)

        bad_ok, _, bad_err = parse_and_validate_json('{"errors": []}', ["errors", "missing_key"])
        self.assertFalse(bad_ok)
        self.assertIn("missing_key", bad_err)


class TestCoordinatorAndMcp(unittest.TestCase):
    def test_inspect_files_repairs_invalid_json_once(self) -> None:
        snap = _sample_snapshot()
        spark_fake = FakeAdapter("spark", snap.nodes[0], ["not valid json", '{"root_cause": "missing import"}'])
        nimo_fake = FakeAdapter("nimopc", snap.nodes[1], [])
        coord = GpuWorkerCoordinator(spark=spark_fake, nimo=nimo_fake)

        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "app.log"
            f.write_text("INFO boot\nERROR missing import foo\n", encoding="utf-8")
            res = coord.inspect_files(
                paths=[str(f)],
                question="Find root cause",
                output_format="json",
                required_json_keys=["root_cause"],
                log_mode=True,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["data"]["root_cause"], "missing import")
            self.assertEqual(len(spark_fake.calls), 2)

    def test_draft_file_protects_existing_and_runs_self_repair(self) -> None:
        snap = _sample_snapshot()
        # Code profile prefers nimopc/qwen3-coder or spark/nemotron; supply responses on both fakes
        bad_py = "```python\ndef broken(:\n    pass\n```"
        good_py = "```python\ndef fixed() -> int:\n    return 42\n```"
        spark_fake = FakeAdapter("spark", snap.nodes[0], [bad_py, good_py])
        nimo_fake = FakeAdapter("nimopc", snap.nodes[1], [bad_py, good_py])
        coord = GpuWorkerCoordinator(spark=spark_fake, nimo=nimo_fake, io_adapter=WorkspaceIoAdapter())

        with tempfile.TemporaryDirectory() as tmp:
            existing = Path(tmp) / "mod.py"
            existing.write_text("# original\n", encoding="utf-8")
            res = coord.draft_file(
                target_path=str(existing),
                spec="Write fixed() returning 42",
                overwrite=False,
                verify_cmd=[sys.executable, "-m", "py_compile", "{target}"],
                max_repairs=2,
            )
            self.assertTrue(res["ok"], res)
            self.assertTrue(res["staged_as_draft_to_protect_existing"])
            self.assertTrue(res["verify_passed"])
            self.assertEqual(res["repairs_used"], 1)
            self.assertEqual(existing.read_text(encoding="utf-8"), "# original\n")
            self.assertIn("return 42", Path(res["written_path"]).read_text(encoding="utf-8"))

    def test_mcp_modes_guide_and_two_step_confirmation(self) -> None:
        ro = PackMcpDispatcher(mode="read_only")
        ro_names = {t["name"] for t in ro.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]}
        self.assertNotIn("worker_draft_file", ro_names)
        self.assertNotIn("worker_swap_spark_model", ro_names)

        full = PackMcpDispatcher(mode="full")
        g = full.handle({"jsonrpc": "2.0", "id": 2, "method": "resources/read", "params": {"uri": GUIDE_URI}})
        self.assertIn("Operational Guide", g["result"]["contents"][0]["text"])

        # Step 1: no token -> confirmation_required
        c1 = full.handle(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "worker_swap_spark_model", "arguments": {"model_id": "qwen4-35b-a3b"}},
            }
        )
        sc1 = c1["result"]["structuredContent"]
        self.assertEqual(sc1["status"], "confirmation_required")
        tok = sc1["confirmation_token"]

        # Tampered argument with same token must fail
        tampered = full.handle(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "worker_swap_spark_model",
                    "arguments": {"model_id": "deepseek-r1-distill-32b", "confirmation_token": tok},
                },
            }
        )
        self.assertTrue(tampered["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
