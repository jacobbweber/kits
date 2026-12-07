# `local-gpu-worker` v2.1 — Deterministic Workflow, Verifier, Cross-Host Judge, Eval & Dashboard MCP Pack

Portable, 100%-Python-stdlib MCP capability pack and cross-host Antigravity plugin orchestrating **`spark-0452`** (`vLLM` `:8099`, `nemotron-3.5-lightning` 262k NVFP4) and **`nimopc`** (`Ollama` ROCm `:11434`, `qwen4:latest` Reasoning + Vision + Code, `keep_alive="24h"`) at **$0 marginal token cost**.

See [references/architecture-v2.md](references/architecture-v2.md) for the complete 4-block specification, state-transition diagram, and pre-mortem mitigations, and [references/eval-benchmark-report.md](references/eval-benchmark-report.md) for live Golden Eval benchmarks.

---

## Key v2.1 Capabilities (14 Tools, MCP App UI, 5-Rule Compliant)

- **Antigravity GPU Fleet Dashboard (`open_gpu_dashboard` / `ui://gpu-worker/dashboard.html`):** Built-in `SEP-1865` MCP App mounting in the **Left Sidebar** (`global`) and **Side Pane** (`aux_pane`). Tracks tokens offloaded, local output tokens, vision token equivalents, quality guardrails caught, host share (`spark-0452` vs `nimopc`), live fleet residency, recent runs, and editable reference frontier pricing presets persisted in `${PLUGIN_DATA}`.
- **Rigor Gears (`fast` | `verified` | `judged`):** Fast `~2s` lookups vs. deterministic `NFKC` quote-verified + 2-strike `EXPAND_PROBE` + Cross-Host Adversarial Judged (`Qwen4` <-> `Nemotron`) state machines (`worker_inspect_files`, `worker_reason`, `worker_review_diff`).
- **Pre-Commit Git Diff Auditor (`worker_review_diff`):** Runs `git diff` locally, maps CRLF-safe post-change `+L<line>` hunks, verifies quotes, and filters false alarms via Cross-Host Judge.
- **Multimodal Vision & Verified Drafting:** `worker_inspect_visual` (`nimopc/qwen4:latest` with zero `spark-0452` weight swaps) and `worker_draft_file` (`.draft` protection + allowlisted `verify_cmd` self-repair loop).
- **Semaphore-Paced Dual-GPU Batch & Detached Async Jobs:** `worker_batch_map` (`spark` x2 + `nimopc` x1) and `async_job=true` + `worker_job_status` backed by atomic `.state/jobs/<id>.json` files (+ `900s` `/health`-polled swap support in `full` mode).
- **Golden Evaluation Suite (`worker_run_evals` / `scripts/worker_evals.py`):** 8-case benchmark suite testing planted bugs, decoy comments, hallucination catches, CRLF diffs, log triage, unittest-verified code drafting, vision QA, and zero-eviction residency.

---

## Rebuilding the Dashboard UI (Optional — Prebuilt `ui/dist/dashboard.html` Included)

Target hosts do **not** need Node.js to install or run the server because `ui/dist/dashboard.html` is committed prebuilt. To rebuild after editing `ui/src/*`:

```bash
cd mcp-packs/local-gpu-worker/ui
npm install
npm run build
```

---

## Install & Verify on Any Host (`jarvis`, `spark-0452`, `nimopc`)

```bash
# Install or upgrade plugin
python mcp-packs/local-gpu-worker/plugin/scripts/install_plugin.py

# Gate A: Unit & Adversarial Mock Suite (>= 28 tests)
python -m unittest discover -s mcp-packs/local-gpu-worker/tests -v

# Gate B: 5-Rule MCP Pack Compliance Gate
python mcp-packs/mcp-pack-authoring/scripts/mcp_pack_manage.py verify \
  --pack-id gpu-worker \
  --stdio-cmd "python mcp-packs/local-gpu-worker/scripts/gpu_worker_mcp_server.py --mode full" \
  --readonly-cmd "python mcp-packs/local-gpu-worker/scripts/gpu_worker_mcp_server.py --mode read_only"

# Gate C: Live Dual-GPU Golden Evaluation Suite
python mcp-packs/local-gpu-worker/scripts/worker_evals.py
```
